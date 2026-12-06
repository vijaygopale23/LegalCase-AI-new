from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field, StringConstraints
from sqlalchemy import select

from ..access import begin_write, find_case
from ..drafting.exports import DOCX_MEDIA, docx_file, pdf_file
from ..drafting.templates import ADVOCATE_TYPES, CITIZEN_TYPES, build_draft
from ..models import Case, Draft, Role, User
from ..models.workspace import DraftRevision, DraftShare, ShareAccess
from ..schemas import Input
from ..security import Database, audit
from ..workbench.service import current_state
from .cases import CaseUser

router = APIRouter(prefix="/drafts", tags=["Drafting"])


class DraftCreate(Input):
    case_id: UUID
    kind: Annotated[str, StringConstraints(max_length=50)]


class DraftEdit(Input):
    revision: int = Field(ge=0)
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=140)]
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30000)]


class Approval(Input):
    revision: int = Field(ge=1)
    reviewed: Literal[True]


def history(db: Database, draft: Draft) -> list[DraftRevision]:
    return list(db.scalars(select(DraftRevision).where(DraftRevision.draft_id == draft.id)
                           .order_by(DraftRevision.number.desc())))


def share_allowed(db: Database, item: Draft, case: Case, user: User) -> bool:
    if case.owner_id == user.id:
        return True
    grant = db.get(ShareAccess, (case.id, user.id))
    scope = db.get(DraftShare, item.id)
    return bool(scope and grant and scope.invitation_id == grant.invitation_id)


def authorized(db: Database, identifier: UUID, user: User) -> Draft:
    item = db.get(Draft, str(identifier))
    if not item or item.author_id != user.id:
        raise HTTPException(404, "Draft not found.")
    if item.case_id:
        case = find_case(item.case_id, user, db)
        if not share_allowed(db, item, case, user):
            raise HTTPException(404, "Draft not found.")
    return item


def output(db: Database, draft: Draft, include_history: bool = False) -> dict:
    revisions = history(db, draft)
    latest = revisions[0] if revisions else None
    return {
        "id": draft.id, "case_id": draft.case_id, "title": draft.title, "kind": draft.kind,
        "revision": latest.number if latest else 0, "approved": latest.approved if latest else False,
        "updated_at": latest.created_at if latest else draft.created_at,
    } | ({"body": draft.body, "history": [
        {"number": row.number, "title": row.title, "body": row.body, "approved": row.approved,
         "created_at": row.created_at} for row in revisions
    ]} if include_history else {})


@router.get("")
def list_drafts(user: CaseUser, db: Database, case_id: UUID | None = None):
    if case_id:
        find_case(case_id, user, db)
    query = select(Draft).where(Draft.author_id == user.id)
    if case_id:
        query = query.where(Draft.case_id == str(case_id))
    items = []
    for item in db.scalars(query):
        if item.case_id:
            try:
                case = find_case(item.case_id, user, db)
            except HTTPException as error:
                if error.status_code != 404:
                    raise
                continue
            if not share_allowed(db, item, case, user):
                continue
        items.append(output(db, item))
    return sorted(items, key=lambda item: item["updated_at"], reverse=True)


@router.post("", status_code=201)
def create_draft(payload: DraftCreate, user: CaseUser, db: Database, request: Request):
    types = CITIZEN_TYPES if user.role == Role.CITIZEN else ADVOCATE_TYPES
    if payload.kind not in types:
        raise HTTPException(422, "Choose a document type available in this portal.")
    begin_write(db)
    case = find_case(payload.case_id, user, db)
    grant = None
    if case.owner_id != user.id:
        grant = db.get(ShareAccess, (case.id, user.id))
        if not grant:
            raise HTTPException(403, "A current sharing invitation is required for shared-case drafts.")
    _, analysis = current_state(db, case, user, request.app.state.retrieval, request.app.state.settings)
    title, body = build_draft(payload.kind, case.title, analysis)
    draft = Draft(case_id=case.id, author_id=user.id, title=title, body=body, kind=payload.kind)
    db.add(draft)
    db.flush()
    if grant:
        db.add(DraftShare(draft_id=draft.id, invitation_id=grant.invitation_id))
    db.add(DraftRevision(draft_id=draft.id, number=1, title=title, body=body))
    audit(db, user.id, "draft.created", "draft", draft.id)
    db.commit()
    return output(db, draft, True)


@router.get("/{draft_id}")
def read(draft_id: UUID, user: CaseUser, db: Database):
    return output(db, authorized(db, draft_id, user), True)


@router.put("/{draft_id}")
def update(draft_id: UUID, payload: DraftEdit, user: CaseUser, db: Database):
    begin_write(db)
    item = authorized(db, draft_id, user)
    current = output(db, item)
    if payload.revision != current["revision"]:
        raise HTTPException(409, "A newer revision exists. Reload before saving.")
    item.title, item.body = payload.title, payload.body
    db.add(DraftRevision(draft_id=item.id, number=payload.revision + 1, title=item.title, body=item.body))
    audit(db, user.id, "draft.revised", "draft", item.id)
    db.commit()
    return output(db, item, True)


@router.post("/{draft_id}/approve")
def approve(draft_id: UUID, payload: Approval, user: CaseUser, db: Database):
    begin_write(db)
    item = authorized(db, draft_id, user)
    previous = history(db, item)
    if not previous or previous[0].number != payload.revision:
        raise HTTPException(409, "Review the current revision before approval.")
    if not previous[0].approved:
        db.add(DraftRevision(draft_id=item.id, number=payload.revision + 1, title=item.title, body=item.body, approved=True))
        audit(db, user.id, "draft.approved", "draft", item.id)
    db.commit()
    return output(db, item, True)


@router.get("/{draft_id}/export/{format}")
def export(draft_id: UUID, format: Literal["pdf", "docx"], user: CaseUser, db: Database, request: Request):
    item = authorized(db, draft_id, user)
    current = output(db, item)
    if not current["approved"]:
        raise HTTPException(409, "Review and approve the current revision before exporting.")
    if format == "pdf":
        data, media = pdf_file(item.title, item.body, request.app.state.settings.draft_font_path), "application/pdf"
    else:
        data, media = docx_file(item.title, item.body), DOCX_MEDIA
    return Response(data, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="legalcase-ai-{item.id[:8]}.{format}"',
    })

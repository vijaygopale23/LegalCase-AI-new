from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field, StringConstraints
from sqlalchemy import select

from ..access import access_for, begin_write, find_case
from ..db import utc_now
from ..drafting.advocate_studio import context_for, describe, sections_for
from ..drafting.exports import DOCX_MEDIA, docx_file, pdf_file
from ..drafting.filing import COMPONENTS, filing_component, working_packet
from ..drafting.templates import ADVOCATE_TYPES, CITIZEN_TYPES, build_draft
from ..intelligence.resolution.planning import format_amount
from ..models.resolution import ResolutionPreference
from ..models import Case, Document, Draft, ProfessionalDraftBasis, ProfessionalInvestigation, Role, StudioDraft, User
from ..models.connections import SharedDraftInputs
from ..models.workspace import DraftRevision, DraftShare, InvitationScope, ShareAccess
from ..schemas import Input
from ..security import Database, audit
from ..workbench.service import current_state
from ..workbench.inquiry import REPORT_TYPES, load_inquiry
from ..workbench.studio_scope import visible_scope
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
    studio = db.get(StudioDraft, item.id)
    if studio and not visible_scope(db, case.id, user, studio.scope):
        return False
    if case.owner_id == user.id:
        return True
    grant = db.get(ShareAccess, (case.id, user.id))
    scope = db.get(DraftShare, item.id)
    if not (scope and grant and scope.invitation_id == grant.invitation_id):
        return False
    permission = db.get(InvitationScope, grant.invitation_id)
    if not permission:
        return False
    basis = db.get(SharedDraftInputs, item.id)
    revision = permission.selection.get("narrowing_version", 0)
    if not basis:
        return revision == 0
    existing = set(db.scalars(select(Document.id).where(Document.case_id == case.id, Document.id.in_(basis.document_ids))))
    return basis.scope_version == revision and set(basis.document_ids) <= existing & set(permission.selection.get("document_ids", []))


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
    basis = db.get(ProfessionalDraftBasis, draft.id)
    studio = db.get(StudioDraft, draft.id)
    revision = studio.details.get("basis") if studio else basis.revision if basis else ""
    current = db.get(ProfessionalInvestigation, (draft.case_id, draft.author_id)) if draft.case_id and (studio or basis) else None
    return {
        "id": draft.id, "case_id": draft.case_id, "title": draft.title, "kind": draft.kind,
        "revision": latest.number if latest else 0, "approved": latest.approved if latest else False,
        "updated_at": latest.created_at if latest else draft.created_at,
        "investigation_changed": bool(current and current.revision != revision),
        "studio": studio is not None,
        "studio_review": studio.details.get("review") if studio else None,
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
    preferred_request = ""
    if user.role == Role.CITIZEN and case.owner_id == user.id:
        preference = db.get(ResolutionPreference, case.id)
        if preference and preference.remedy:
            preferred_request = "My current request is " + preference.remedy.replace("_", " ") + "."
            if preference.amount:
                preferred_request += " Claimed amount: " + format_amount(preference.amount) + ". " + preference.justification
    professional = None
    if user.role == Role.ADVOCATE and payload.kind in REPORT_TYPES:
        if not access_for(db, case, user).evidence:
            raise HTTPException(403, "Evidence analysis must be in scope to create an investigation report.")
        professional = load_inquiry(db, case, user, request.app.state)
        analysis = None
    else:
        _, analysis = current_state(db, case, user, request.app.state.retrieval, request.app.state.settings)
    title, body = build_draft(payload.kind, case.title, analysis, preferred_request, professional)
    draft = Draft(case_id=case.id, author_id=user.id, title=title, body=body, kind=payload.kind)
    db.add(draft)
    db.flush()
    if professional is not None:
        db.add(ProfessionalDraftBasis(draft_id=draft.id, revision=professional.revision))
    if grant:
        db.add(DraftShare(draft_id=draft.id, invitation_id=grant.invitation_id))
        permission = db.get(InvitationScope, grant.invitation_id)
        inputs = ([item.document_id for item in analysis.documents if item.document_id] if analysis is not None else
                  list(db.scalars(select(Document.id).where(Document.case_id == case.id,
                              Document.id.in_(access_for(db, case, user).documents or ())))))
        db.add(SharedDraftInputs(draft_id=draft.id, document_ids=inputs,
                                 scope_version=permission.selection.get("narrowing_version", 0)))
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
    if db.get(StudioDraft, item.id):
        raise HTTPException(409, "Use the Drafting Studio editor for this document.")
    current = output(db, item)
    if payload.revision != current["revision"]:
        raise HTTPException(409, "A newer revision exists. Reload before saving.")
    item.title, item.body = payload.title, payload.body
    db.add(DraftRevision(draft_id=item.id, number=payload.revision + 1, title=item.title, body=item.body))
    audit(db, user.id, "draft.revised", "draft", item.id)
    db.commit()
    return output(db, item, True)


def check_studio_current(db, item, studio, case, user, services):
    details = studio.details
    if item.kind != "analysis_report" and details.get("version", 1) < 2:
        return
    data = context_for(db, case, user, services, access_for(db, case, user))
    fields = details["fields"]
    if details.get("track_case_facts") and data["case_fields"].get("facts"):
        fields = fields | {"facts": data["case_fields"]["facts"]}
    sections, sources = sections_for(item.kind, fields, details["annexures"], details["tone"],
                                     data | {"handoff": details.get("handoff", {})}, describe(item.kind, services),
                                     omit=details.get("omit_sections", ()))
    if any(details["generated"].get(section["id"]) != section["text"] for section in sections) or sources != details["sources"]:
        raise HTTPException(409, "Review the changed investigation sections before approving or exporting this document.")


def check_annexures(db, studio, case):
    details = studio.details
    ordered = [row["id"] for row in details["annexures"]]
    available = set(db.scalars(select(Document.id).where(Document.case_id == case.id, Document.id.in_(ordered)))) if ordered else set()
    has_references = any(row["heading"] in ("Supporting documents", "13. Supporting documents and annexures", "Document inventory", "Annexure index")
                         for row in details["sections"])
    if set(ordered) - available or (has_references and details.get("rendered_annexures", ordered) != ordered):
        raise HTTPException(409, "Remove unavailable annexures and regenerate their references before approving or exporting.")


@router.post("/{draft_id}/approve")
def approve(draft_id: UUID, payload: Approval, user: CaseUser, db: Database, request: Request):
    begin_write(db)
    item = authorized(db, draft_id, user)
    previous = history(db, item)
    if not previous or previous[0].number != payload.revision:
        raise HTTPException(409, "Review the current revision before approval.")
    studio = db.get(StudioDraft, item.id)
    if studio and item.case_id:
        case = find_case(item.case_id, user, db)
        check_annexures(db, studio, case)
        check_studio_current(db, item, studio, case, user, request.app.state)
    if not previous[0].approved:
        db.add(DraftRevision(draft_id=item.id, number=payload.revision + 1, title=item.title, body=item.body, approved=True))
        if studio:
            review = {"revision": payload.revision + 1, "reviewer": user.name, "at": utc_now().isoformat()}
            studio.details = studio.details | {"review": review, "earlier_reviews": [
                *([studio.details["review"]] if studio.details.get("review") else []),
                *studio.details.get("earlier_reviews", [])
            ][:20]}
        audit(db, user.id, "draft.approved", "draft", item.id)
    db.commit()
    return output(db, item, True)


@router.get("/{draft_id}/export/{format}")
def export(draft_id: UUID, format: Literal["pdf", "docx"], user: CaseUser, db: Database, request: Request, working: bool = False,
           component: Annotated[str, StringConstraints(max_length=20)] = "", preview: bool = False, revision: int | None = None):
    begin_write(db)
    item = authorized(db, draft_id, user)
    studio = db.get(StudioDraft, item.id)
    if studio and item.case_id:
        case = find_case(item.case_id, user, db)
        check_annexures(db, studio, case)
        if not working:
            check_studio_current(db, item, studio, case, user, request.app.state)
    if db.get(ProfessionalDraftBasis, item.id):
        case = find_case(item.case_id, user, db)
        if case.owner_id != user.id:
            latest = load_inquiry(db, case, user, request.app.state, include_graph=False)
            if db.get(ProfessionalDraftBasis, item.id).revision != latest.revision:
                raise HTTPException(409, "The shared investigation changed. Generate a current report before exporting.")
    current = output(db, item)
    if revision is not None and current["revision"] != revision:
        raise HTTPException(409, "Reload the current saved revision before previewing it.")
    if working and not studio:
        raise HTTPException(422, "Working-draft download is available for Studio documents.")
    if not current["approved"] and not working:
        raise HTTPException(409, "Review and approve the current revision before exporting.")
    title, body = item.title, item.body
    if component == "packet" and studio and item.kind == "consumer_complaint" and working and format == "pdf":
        return Response(working_packet(studio.details, body, request.app.state.settings.draft_font_path), media_type="application/pdf",
                        headers={"Content-Disposition": 'attachment; filename="legalcase-ai-working-filing-packet.pdf"'})
    if component:
        if not studio or item.kind != "consumer_complaint" or component not in COMPONENTS:
            raise HTTPException(404, "Filing component not found.")
        title = COMPONENTS[component]
        body = "UNSIGNED FILING PREPARATION SPECIMEN\n\n" + filing_component(component, studio.details, body)
    if working:
        body = "WORKING DRAFT · For professional review\n\n" + body
    if format == "pdf":
        data, media = pdf_file(title, body, request.app.state.settings.draft_font_path), "application/pdf"
    else:
        data, media = docx_file(title, body), DOCX_MEDIA
    disposition = "inline" if preview and working and format == "pdf" and not component else "attachment"
    return Response(data, media_type=media, headers={
        "Content-Disposition": f'{disposition}; filename="legalcase-ai-{item.id[:8]}{("-" + component) if component else ""}.{format}"',
    })

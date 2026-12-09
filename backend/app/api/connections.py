from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field
from sqlalchemy import delete, func, select

from ..access import access_for, begin_write, find_case, verified_advocate
from ..db import utc_now
from ..drafting.case_context import case_version, load_context
from ..drafting.citizen_content import render_body
from ..intelligence.case_analysis import context_for
from ..models import AidConversation, AidExchange, Case, CitizenArtifact, Claim, ConnectionRequest, Document, Invitation, Message, ProfessionalObservation, Role, ThreadRead, User
from ..models.workspace import InvitationScope, MessageThread, ShareAccess, WorkbenchCache
from ..schemas import Input
from ..security import Database, audit
from .cases import CaseUser
from .sharing import TextInput, invitation_view, require_citizen, thread_for

router = APIRouter(tags=["Case connections"])


class SharedDocuments(Input):
    document_ids: list[UUID] = Field(max_length=100)


class PermissionsUpdate(Input):
    summary: bool
    description: bool
    interview: bool
    evidence_analysis: bool
    timeline: bool
    resolution: bool
    messages: bool
    evidence_requests: bool


class ObservationInput(TextInput):
    correction: bool = False


class CorrectionDecision(Input):
    decision: Literal["accept", "decline"]


def active_scope(db, case_id, invitation_id, user):
    case = find_case(case_id, user, db)
    grant = db.scalar(select(ShareAccess).where(ShareAccess.case_id == case.id, ShareAccess.invitation_id == str(invitation_id)))
    if not grant or user.id not in (case.owner_id, grant.advocate_id):
        raise HTTPException(404, "Active collaboration not found.")
    invitation = db.get(Invitation, grant.invitation_id)
    scope = db.get(InvitationScope, grant.invitation_id)
    if not scope or not invitation or invitation.status != "accepted" or (user.id != case.owner_id and invitation.invitee_email != user.email):
        raise HTTPException(404, "Active collaboration not found.")
    return case, grant, scope


def unread_messages(db, invite_id, user_id):
    read = db.get(ThreadRead, (invite_id, user_id))
    query = select(func.count()).select_from(MessageThread).join(Message).where(
        MessageThread.invitation_id == invite_id, Message.sender_id != user_id)
    if read:
        query = query.where(Message.created_at > read.read_at)
    return db.scalar(query) or 0


@router.get("/connections")
def connections(user: CaseUser, db: Database):
    require_citizen(user)
    rows = db.execute(select(Invitation, Case).join(Case).where(Case.owner_id == user.id)
                      .order_by(Invitation.created_at.desc()).limit(150))
    result = []
    for row, case in rows:
        current = invitation_view(db, row, case)
        if row.status == "accepted":
            grant = db.scalar(select(ShareAccess).where(ShareAccess.invitation_id == row.id))
            advocate = db.get(User, grant.advocate_id) if grant else None
            current["advocate_name"] = advocate.name if advocate else ""
            current["unread"] = unread_messages(db, row.id, user.id) if current["selection"].get("messages") else 0
        result.append(current)
    return result


@router.get("/cases/{case_id}/sharing/choices")
def share_choices(case_id: UUID, user: CaseUser, db: Database):
    require_citizen(user)
    case = find_case(case_id, user, db, write=True)
    artifacts = db.scalars(select(CitizenArtifact).where(CitizenArtifact.case_id == case.id,
                           CitizenArtifact.approved.is_(True)).order_by(CitizenArtifact.updated_at.desc()).limit(30))
    conversation = db.scalar(select(AidConversation).where(AidConversation.owner_id == user.id,
                             AidConversation.case_id == case.id).order_by(AidConversation.updated_at.desc()).limit(1))
    excerpts = list(reversed(list(db.scalars(select(AidExchange).where(AidExchange.conversation_id == conversation.id)
                     .order_by(AidExchange.created_at.desc()).limit(20))))) if conversation else []
    return {"drafts": [{"id": row.id, "title": row.state["title"]} for row in artifacts],
            "conversation": {"id": conversation.id, "title": conversation.title,
                             "turns": [{"id": item.id, "text": item.question} for item in excerpts]} if conversation else None}


@router.put("/cases/{case_id}/sharing/{invitation_id}/documents")
def manage_documents(case_id: UUID, invitation_id: UUID, payload: SharedDocuments, user: CaseUser, db: Database):
    require_citizen(user)
    begin_write(db)
    case, grant, scope = active_scope(db, case_id, invitation_id, user)
    selected = set(map(str, payload.document_ids))
    allowed = set(db.scalars(select(Document.id).where(Document.case_id == case.id, Document.id.in_(selected))))
    if selected != allowed:
        raise HTTPException(422, "Choose documents belonging to this case.")
    previous = set(scope.selection.get("document_ids", []))
    selection = scope.selection | {"document_ids": sorted(selected)}
    if previous - selected:
        selection["narrowing_version"] = selection.get("narrowing_version", 0) + 1
    scope.selection = selection
    db.execute(delete(WorkbenchCache).where(WorkbenchCache.case_id == case.id, WorkbenchCache.reader_id == grant.advocate_id))
    audit(db, user.id, "invitation.documents_changed", "invitation", grant.invitation_id)
    db.commit()
    return {"document_ids": sorted(selected)}


@router.put("/cases/{case_id}/sharing/{invitation_id}/permissions")
def change_permissions(case_id: UUID, invitation_id: UUID, payload: PermissionsUpdate, user: CaseUser, db: Database):
    require_citizen(user)
    begin_write(db)
    case, grant, scope = active_scope(db, case_id, invitation_id, user)
    if not scope.selection.get("scoped_output"):
        raise HTTPException(409, "Use a new scoped invitation to change legacy permissions.")
    changes = payload.model_dump()
    previous = scope.selection
    scope.selection = previous | changes
    if any(previous.get(key) and not value for key, value in changes.items()):
        scope.selection = scope.selection | {"narrowing_version": previous.get("narrowing_version", 0) + 1}
    db.execute(delete(WorkbenchCache).where(WorkbenchCache.case_id == case.id, WorkbenchCache.reader_id == grant.advocate_id))
    audit(db, user.id, "invitation.permissions_changed", "invitation", grant.invitation_id)
    db.commit()
    return changes


@router.put("/cases/{case_id}/threads/{invitation_id}/read")
def mark_read(case_id: UUID, invitation_id: UUID, user: CaseUser, db: Database, through: UUID | None = None):
    begin_write(db)
    _, grant, _ = thread_for(db, case_id, invitation_id, user, "messages")
    key = (grant.invitation_id, user.id)
    timestamp = utc_now()
    if through:
        message = db.scalar(select(Message).join(MessageThread).where(Message.id == str(through), MessageThread.invitation_id == key[0]))
        if not message:
            raise HTTPException(404, "Message not found.")
        timestamp = message.created_at
    marker = db.get(ThreadRead, key)
    if marker is None:
        db.add(ThreadRead(invitation_id=key[0], user_id=key[1], read_at=timestamp))
    elif marker.read_at < timestamp:
        marker.read_at = timestamp
    db.commit()
    return {"unread": unread_messages(db, key[0], user.id)}


def observation_view(db, item):
    author = db.get(User, item.author_id)
    return {"id": item.id, "body": item.body, "correction": item.correction, "status": item.status,
            "name": author.name if author else "Advocate", "created_at": item.created_at}


@router.get("/cases/{case_id}/threads/{invitation_id}/observations")
def observations(case_id: UUID, invitation_id: UUID, user: CaseUser, db: Database):
    _, grant, _ = thread_for(db, case_id, invitation_id, user, "messages")
    rows = db.scalars(select(ProfessionalObservation).where(ProfessionalObservation.invitation_id == grant.invitation_id)
                      .order_by(ProfessionalObservation.created_at).limit(200))
    return [observation_view(db, row) for row in rows]


@router.post("/cases/{case_id}/threads/{invitation_id}/observations", status_code=201)
def suggest(case_id: UUID, invitation_id: UUID, payload: ObservationInput, user: CaseUser, db: Database):
    if not verified_advocate(user):
        raise HTTPException(403, "Advocate verification is required.")
    begin_write(db)
    _, grant, _ = thread_for(db, case_id, invitation_id, user, "messages")
    row = ProfessionalObservation(invitation_id=grant.invitation_id, author_id=user.id, body=payload.body,
                                 correction=payload.correction, status="pending" if payload.correction else "shared")
    db.add(row)
    db.flush()
    audit(db, user.id, "connection.observation_shared", "invitation", grant.invitation_id)
    db.commit()
    return observation_view(db, row)


@router.put("/cases/{case_id}/threads/{invitation_id}/observations/{item_id}")
def decide_correction(case_id: UUID, invitation_id: UUID, item_id: UUID, payload: CorrectionDecision, user: CaseUser, db: Database):
    require_citizen(user)
    begin_write(db)
    case, grant, _ = thread_for(db, case_id, invitation_id, user, "messages")
    row = db.get(ProfessionalObservation, str(item_id))
    if not row or row.invitation_id != grant.invitation_id or not row.correction:
        raise HTTPException(404, "Correction not found.")
    if row.status != "pending":
        raise HTTPException(409, "This correction was already reviewed.")
    row.status = "accepted" if payload.decision == "accept" else "declined"
    if row.status == "accepted":
        db.add(Claim(case_id=case.id, statement=row.body, verification_status="reviewed",
                     source_location="professional:" + row.id))
        case.updated_at = utc_now()
    audit(db, user.id, "connection.correction_" + row.status, "invitation", grant.invitation_id)
    db.commit()
    return observation_view(db, row)


@router.get("/cases/{case_id}/threads/{invitation_id}/shared")
def shared_material(case_id: UUID, invitation_id: UUID, request: Request, user: CaseUser, db: Database):
    begin_write(db)
    case, grant, scope = active_scope(db, case_id, invitation_id, user)
    selection = scope.selection
    owner = db.get(User, case.owner_id)
    visible = set(selection.get("document_ids", []))
    all_files = set(db.scalars(select(Document.id).where(Document.case_id == case.id)))
    full = bool(selection.get("description") and selection.get("interview") and all_files <= visible)
    data = {"summary": "", "facts": [], "resolution": None, "documents": [], "conversation": [],
            "limited": bool(selection.get("resolution") or selection.get("artifact_ids")) and not full,
            "unread": unread_messages(db, grant.invitation_id, user.id) if selection.get("messages") else 0}
    if selection.get("summary"):
        # A description is an independent permission. Never include it implicitly in a summary.
        selected = db.scalars(select(Document.original_name).where(Document.case_id == case.id, Document.id.in_(visible))).all()
        data["summary"] = ("Shared record types: " + ", ".join(selected) + ".") if selected else "A case summary is available when relevant material has been shared."
    if selection.get("interview"):
        context = context_for(db, case, rank_questions=False, include_description=False, include_turns=True)
        data["facts"] = [{"question": turn.text, "answer": turn.answer} for turn in context.turns]
    data["conversation"] = selection.get("conversation_excerpt", [])
    if full and (selection.get("resolution") or selection.get("artifact_ids")):
        context = load_context(db, case, owner, request.app.state)
        if selection.get("resolution"):
            data["resolution"] = {"next_action": context.plan.immediate.title, "coverage": context.plan.coverage,
                                  "preference": context.fields()["relief"],
                                  "rights": [item.model_dump(mode="json") for item in context.plan.rights]}
        revision = case_version(context)
        if selection.get("artifact_ids"):
            rows = db.scalars(select(CitizenArtifact).where(CitizenArtifact.case_id == case.id, CitizenArtifact.approved.is_(True),
                              CitizenArtifact.id.in_(selection["artifact_ids"])))
            data["documents"] = [{"title": row.state["title"], "body": render_body(row.state, row.template == "report")} for row in rows
                                 if row.state["case_version"] == revision and set(row.state["inputs"]["annexures"]) <= visible]
            data["limited"] |= len(data["documents"]) != len(selection["artifact_ids"])
    db.commit()
    return data

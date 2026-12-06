from datetime import timedelta
import hashlib
import secrets
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import EmailStr, Field, StringConstraints
from sqlalchemy import delete, select

from ..access import begin_write, find_case, verified_advocate
from ..db import utc_now
from ..models import Case, CaseMembership, Document, EvidenceRequest, Invitation, Message, Role, User
from ..models.workspace import InvitationScope, MessageThread, PrivateCaseNote, RequestThread, ShareAccess
from ..schemas import Input
from ..security import Database, audit
from .cases import CaseUser

router = APIRouter(tags=["Collaboration"])
BriefText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class ShareInput(Input):
    email: EmailStr
    hours: int = Field(default=48, ge=1, le=168)
    description: bool = False
    interview: bool = False
    document_ids: list[UUID] = Field(default_factory=list, max_length=100)
    messages: bool = False
    evidence_requests: bool = False


class InvitationDecision(Input):
    token: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{43}$")]
    decision: Literal["accept", "decline"]


class TextInput(Input):
    body: BriefText


class NoteInput(Input):
    body: str = Field(max_length=20000)


class RequestResponse(Input):
    body: BriefText
    document_id: UUID | None = None


def require_citizen(user: User) -> None:
    if user.role != Role.CITIZEN:
        raise HTTPException(403, "This action requires a citizen account.")


def invitation_view(db: Database, row: Invitation, case: Case) -> dict:
    scope = db.get(InvitationScope, row.id)
    return {
        "id": row.id, "case_id": case.id, "case_title": case.title,
        "email": row.invitee_email, "status": "expired" if row.status == "pending" and row.expires_at <= utc_now() else row.status,
        "expires_at": row.expires_at, "selection": scope.selection if scope else {},
    }


@router.get("/cases/{case_id}/sharing")
def sent_invitations(case_id: UUID, user: CaseUser, db: Database):
    require_citizen(user)
    case = find_case(case_id, user, db, write=True)
    rows = db.scalars(select(Invitation).where(Invitation.case_id == case.id).order_by(Invitation.created_at.desc()))
    return [invitation_view(db, row, case) for row in rows]


@router.post("/cases/{case_id}/sharing", status_code=201)
def create_invitation(case_id: UUID, payload: ShareInput, user: CaseUser, db: Database):
    require_citizen(user)
    begin_write(db)
    case = find_case(case_id, user, db, write=True)
    email = str(payload.email).lower()
    if email == user.email:
        raise HTTPException(422, "Enter the advocate’s email address.")
    rows = db.scalars(select(Invitation).where(
        Invitation.case_id == case.id, Invitation.invitee_email == email, Invitation.status.in_(("pending", "accepted")),
    ))
    if any(row.status == "accepted" or row.expires_at > utc_now() for row in rows):
        raise HTTPException(409, "An active invitation already exists for this case and email.")
    docs = sorted({str(identifier) for identifier in payload.document_ids})
    visible = set(db.scalars(select(Document.id).where(Document.case_id == case.id, Document.id.in_(docs))))
    if set(docs) != visible:
        raise HTTPException(422, "Each selected document must belong to this case.")
    token = secrets.token_urlsafe(32)
    row = Invitation(
        case_id=case.id, invited_by_id=user.id, invitee_email=email,
        token_digest=hashlib.sha256(token.encode()).hexdigest(), status="pending",
        expires_at=utc_now() + timedelta(hours=payload.hours),
    )
    db.add(row)
    db.flush()
    selection = payload.model_dump(exclude={"email", "hours", "document_ids"}) | {"document_ids": docs}
    db.add(InvitationScope(invitation_id=row.id, selection=selection))
    audit(db, user.id, "invitation.created", "invitation", row.id)
    db.commit()
    return invitation_view(db, row, case) | {"token": token}


@router.get("/sharing/inbox")
def inbox(user: CaseUser, db: Database):
    if user.role != Role.ADVOCATE:
        raise HTTPException(403, "This inbox is for advocates.")
    rows = db.execute(select(Invitation, Case).join(Case).where(
        Invitation.invitee_email == user.email,
    ).order_by(Invitation.created_at.desc()))
    result = []
    for row, case in rows:
        if row.status == "accepted" and verified_advocate(user) and db.get(ShareAccess, (case.id, user.id)):
            result.append(invitation_view(db, row, case))
        else:
            # The token authenticates the grant. An email string alone exposes no case details.
            status = "expired" if row.status == "pending" and row.expires_at <= utc_now() else row.status
            result.append({"id": row.id, "case_id": "", "case_title": "Case invitation", "email": user.email,
                           "status": status, "expires_at": row.expires_at, "selection": {}})
    return result


@router.post("/sharing/decision")
def decide_invitation(payload: InvitationDecision, user: CaseUser, db: Database):
    if not verified_advocate(user):
        raise HTTPException(403, "Advocate verification is required.")
    begin_write(db)
    row = db.scalar(select(Invitation).where(
        Invitation.token_digest == hashlib.sha256(payload.token.encode()).hexdigest(),
        Invitation.invitee_email == user.email,
    ))
    if not row or not db.get(InvitationScope, row.id):
        raise HTTPException(404, "Invitation not found for this account.")
    if row.status != "pending" or row.expires_at <= utc_now():
        raise HTTPException(409, "This invitation is no longer active.")
    case = db.get(Case, row.case_id)
    if payload.decision == "accept":
        key = (case.id, user.id)
        if db.get(ShareAccess, key):
            raise HTTPException(409, "This case is already shared with you.")
        if not db.get(CaseMembership, key):
            db.add(CaseMembership(case_id=case.id, user_id=user.id))
        db.add(ShareAccess(case_id=case.id, advocate_id=user.id, invitation_id=row.id))
        row.status = "accepted"
    else:
        row.status = "declined"
    audit(db, user.id, "invitation." + row.status, "invitation", row.id)
    db.commit()
    return invitation_view(db, row, case)


@router.delete("/cases/{case_id}/sharing/{invitation_id}", status_code=204)
def revoke_invitation(case_id: UUID, invitation_id: UUID, user: CaseUser, db: Database):
    require_citizen(user)
    begin_write(db)
    case = find_case(case_id, user, db, write=True)
    row = db.get(Invitation, str(invitation_id))
    if not row or row.case_id != case.id:
        raise HTTPException(404, "Invitation not found.")
    if row.status not in ("pending", "accepted"):
        raise HTTPException(409, "This invitation has already ended.")
    grant = db.scalar(select(ShareAccess).where(ShareAccess.invitation_id == row.id))
    if grant:
        db.execute(delete(CaseMembership).where(CaseMembership.case_id == case.id, CaseMembership.user_id == grant.advocate_id))
        db.delete(grant)
    row.status = "revoked"
    audit(db, user.id, "invitation.revoked", "invitation", row.id)
    db.commit()


def thread_for(db: Database, case_id: UUID, invitation_id: UUID, user: User, action: str):
    case = find_case(case_id, user, db)
    grant = db.scalar(select(ShareAccess).where(ShareAccess.case_id == case.id, ShareAccess.invitation_id == str(invitation_id)))
    if not grant or user.id not in (case.owner_id, grant.advocate_id):
        raise HTTPException(404, "Active collaboration not found.")
    scope = db.get(InvitationScope, grant.invitation_id)
    if not scope or not scope.selection.get(action, False):
        raise HTTPException(403, "This action is outside the sharing permissions.")
    return case, grant, scope


@router.get("/cases/{case_id}/threads")
def threads(case_id: UUID, user: CaseUser, db: Database):
    case = find_case(case_id, user, db)
    query = select(ShareAccess, Invitation, InvitationScope, User).join(
        Invitation, Invitation.id == ShareAccess.invitation_id
    ).join(InvitationScope, InvitationScope.invitation_id == Invitation.id).join(User, User.id == ShareAccess.advocate_id)
    query = query.where(ShareAccess.case_id == case.id)
    if user.id != case.owner_id:
        query = query.where(ShareAccess.advocate_id == user.id)
    return [{
        "id": row.id, "name": advocate.name if user.id == case.owner_id else db.get(User, case.owner_id).name,
        "messages": scope.selection["messages"], "evidence_requests": scope.selection["evidence_requests"],
    } for _, row, scope, advocate in db.execute(query)]


def message_view(row: Message) -> dict:
    return {"id": row.id, "sender_id": row.sender_id, "body": row.body, "created_at": row.created_at}


@router.get("/cases/{case_id}/threads/{invitation_id}/messages")
def messages(case_id: UUID, invitation_id: UUID, user: CaseUser, db: Database):
    thread_for(db, case_id, invitation_id, user, "messages")
    rows = db.scalars(select(Message).join(MessageThread).where(
        MessageThread.invitation_id == str(invitation_id), Message.case_id == str(case_id),
    ).order_by(Message.created_at, Message.id))
    return [message_view(row) for row in rows]


@router.post("/cases/{case_id}/threads/{invitation_id}/messages", status_code=201)
def post_message(case_id: UUID, invitation_id: UUID, payload: TextInput, user: CaseUser, db: Database):
    begin_write(db)
    case, _, _ = thread_for(db, case_id, invitation_id, user, "messages")
    row = Message(case_id=case.id, sender_id=user.id, body=payload.body)
    db.add(row)
    db.flush()
    db.add(MessageThread(message_id=row.id, invitation_id=str(invitation_id)))
    audit(db, user.id, "message.posted", "message", row.id)
    db.commit()
    return message_view(row)


def request_view(row: EvidenceRequest, detail: RequestThread) -> dict:
    return {"id": row.id, "description": row.description, "status": row.status, "created_at": row.created_at,
            "response": detail.response, "document_id": detail.document_id}


@router.get("/cases/{case_id}/threads/{invitation_id}/requests")
def evidence_requests(case_id: UUID, invitation_id: UUID, user: CaseUser, db: Database):
    thread_for(db, case_id, invitation_id, user, "evidence_requests")
    rows = db.execute(select(EvidenceRequest, RequestThread).join(RequestThread).where(
        RequestThread.invitation_id == str(invitation_id), EvidenceRequest.case_id == str(case_id),
    ).order_by(EvidenceRequest.created_at.desc()))
    return [request_view(row, detail) for row, detail in rows]


@router.post("/cases/{case_id}/threads/{invitation_id}/requests", status_code=201)
def post_request(case_id: UUID, invitation_id: UUID, payload: TextInput, user: CaseUser, db: Database):
    if not verified_advocate(user):
        raise HTTPException(403, "A verified advocate is required.")
    begin_write(db)
    case, _, _ = thread_for(db, case_id, invitation_id, user, "evidence_requests")
    row = EvidenceRequest(case_id=case.id, requested_by_id=user.id, description=payload.body)
    db.add(row)
    db.flush()
    detail = RequestThread(request_id=row.id, invitation_id=str(invitation_id))
    db.add(detail)
    audit(db, user.id, "evidence.requested", "evidence_request", row.id)
    db.commit()
    return request_view(row, detail)


@router.post("/cases/{case_id}/threads/{invitation_id}/requests/{request_id}/response")
def respond(case_id: UUID, invitation_id: UUID, request_id: UUID, payload: RequestResponse, user: CaseUser, db: Database):
    require_citizen(user)
    begin_write(db)
    case, _, scope = thread_for(db, case_id, invitation_id, user, "evidence_requests")
    row = db.get(EvidenceRequest, str(request_id))
    detail = db.get(RequestThread, str(request_id))
    if not row or not detail or row.case_id != case.id or detail.invitation_id != str(invitation_id):
        raise HTTPException(404, "Evidence request not found.")
    if row.status != "open":
        raise HTTPException(409, "A response has already been recorded.")
    if payload.document_id:
        document = db.get(Document, str(payload.document_id))
        if not document or document.case_id != case.id:
            raise HTTPException(422, "The attached document must belong to this case.")
        selected = set(scope.selection["document_ids"])
        scope.selection = scope.selection | {"document_ids": sorted(selected | {document.id})}
        detail.document_id = document.id
    detail.response, row.status = payload.body, "responded"
    audit(db, user.id, "evidence.responded", "evidence_request", row.id)
    db.commit()
    return request_view(row, detail)


@router.get("/cases/{case_id}/private-note")
def private_note(case_id: UUID, user: CaseUser, db: Database):
    if user.role != Role.ADVOCATE:
        raise HTTPException(403, "Private notes belong to the advocate who writes them.")
    case = find_case(case_id, user, db)
    note = db.get(PrivateCaseNote, (case.id, user.id))
    return {"body": note.body if note else ""}


@router.put("/cases/{case_id}/private-note")
def save_private_note(case_id: UUID, payload: NoteInput, user: CaseUser, db: Database):
    if user.role != Role.ADVOCATE:
        raise HTTPException(403, "Private notes belong to the advocate who writes them.")
    begin_write(db)
    case = find_case(case_id, user, db)
    note = db.get(PrivateCaseNote, (case.id, user.id))
    if note:
        note.body = payload.body
    else:
        db.add(PrivateCaseNote(case_id=case.id, author_id=user.id, body=payload.body))
    db.commit()
    return {"body": payload.body}

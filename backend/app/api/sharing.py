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
from ..intelligence.provider import fingerprint
from ..models import AidConversation, AidExchange, Case, CaseMembership, CitizenArtifact, ConnectionRequest, Document, EvidenceRequest, Invitation, Message, MessageAttachment, ProfessionalProfile, Role, ThreadRead, User
from ..models.workspace import InvitationScope, MessageThread, PrivateCaseNote, RequestThread, ShareAccess, WorkbenchCache
from ..models.connections import ConversationSubmission, EvidenceChecklist
from ..schemas import Input
from ..security import Database, audit
from .cases import CaseUser

router = APIRouter(tags=["Collaboration"])
BriefText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class SharingSelection(Input):
    hours: int = Field(default=48, ge=1, le=168)
    description: bool = False
    interview: bool = False
    document_ids: list[UUID] = Field(default_factory=list, max_length=100)
    messages: bool = False
    evidence_requests: bool = False
    consent: bool | None = None
    purpose: str = Field(default="Review the case", min_length=1, max_length=120)
    introduction: str = Field(default="", max_length=1200)
    share_identity: bool = False
    summary: bool = False
    evidence_analysis: bool = False
    timeline: bool = False
    resolution: bool = False
    artifact_ids: list[UUID] = Field(default_factory=list, max_length=30)
    conversation_id: UUID | None = None
    exchange_ids: list[UUID] = Field(default_factory=list, max_length=20)


class ShareInput(SharingSelection):
    email: EmailStr


class DirectoryInvitation(SharingSelection):
    consent: Literal[True]


class InvitationDecision(Input):
    token: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{43}$")]
    decision: Literal["accept", "decline"]


class TextInput(Input):
    body: BriefText


class MessageInput(TextInput):
    document_id: UUID | None = None
    client_id: UUID | None = None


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
    connection = db.get(ConnectionRequest, row.id)
    recipient = db.get(User, connection.recipient_id) if connection else None
    selected = {key: value for key, value in (scope.selection if scope else {}).items() if key != "conversation_excerpt"}
    return {
        "id": row.id, "case_id": case.id, "case_title": case.title,
        "email": "" if selected.get("academic_request") else row.invitee_email,
        "status": "expired" if row.status == "pending" and row.expires_at <= utc_now() else row.status,
        "expires_at": row.expires_at, "selection": selected, "created_at": row.created_at,
        "category": case.category, "purpose": connection.purpose if connection else "",
        "introduction": connection.introduction if connection else "", "identity": connection.identity if connection else "",
        "advocate_name": recipient.name if recipient else "", "advocate_id": recipient.id if recipient else None,
        "in_app": connection is not None,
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
    recipient = db.scalar(select(User).where(User.email == email)) if payload.consent is not None else None
    return build_invitation(db, case, user, payload, email, recipient)


def receiving_requests(db, user):
    if not user or not verified_advocate(user):
        return False
    professional = db.get(ProfessionalProfile, user.id)
    return not professional or (professional.accepts_requests and not professional.suspended)


def build_invitation(db, case, user, payload, email, recipient):
    if email == user.email:
        raise HTTPException(422, "Enter the advocate’s email address.")
    modern = payload.consent is not None
    if payload.consent is False:
        raise HTTPException(422, "Confirm which information this request will share.")
    if modern and not payload.purpose.strip():
        raise HTTPException(422, "Add the purpose of the consultation.")
    if modern and not receiving_requests(db, recipient):
        raise HTTPException(422, "Use the registered email of a verified advocate accepting requests.")
    if not modern and (payload.artifact_ids or payload.conversation_id or payload.exchange_ids or payload.resolution):
        raise HTTPException(422, "Confirm sharing permissions before sharing case material.")
    rows = db.scalars(select(Invitation).where(
        Invitation.case_id == case.id, Invitation.invitee_email == email, Invitation.status.in_(("pending", "accepted")),
    ))
    if any(row.status == "accepted" or row.expires_at > utc_now() for row in rows):
        raise HTTPException(409, "An active invitation already exists for this case and email.")
    docs = sorted({str(identifier) for identifier in payload.document_ids})
    visible = set(db.scalars(select(Document.id).where(Document.case_id == case.id, Document.id.in_(docs))))
    if set(docs) != visible:
        raise HTTPException(422, "Each selected document must belong to this case.")
    artifact_ids = sorted(set(map(str, payload.artifact_ids)))
    if artifact_ids and set(artifact_ids) != set(db.scalars(select(CitizenArtifact.id).where(
        CitizenArtifact.case_id == case.id, CitizenArtifact.approved.is_(True), CitizenArtifact.id.in_(artifact_ids),
    ))):
        raise HTTPException(422, "Select reviewed drafts or reports belonging to this case.")
    excerpt = []
    if payload.exchange_ids or payload.conversation_id:
        conversation = db.get(AidConversation, str(payload.conversation_id))
        if conversation is None or conversation.owner_id != user.id or conversation.case_id != case.id or not payload.exchange_ids:
            raise HTTPException(422, "Select messages from a conversation converted into this case.")
        wanted = set(map(str, payload.exchange_ids))
        items = db.scalars(select(AidExchange).where(AidExchange.conversation_id == conversation.id,
                           AidExchange.id.in_(wanted)).order_by(AidExchange.created_at)).all()
        if {item.id for item in items} != wanted:
            raise HTTPException(422, "The selected messages must belong to this conversation.")
        excerpt = [item.question for item in items]
    token = secrets.token_urlsafe(32)
    row = Invitation(
        case_id=case.id, invited_by_id=user.id, invitee_email=email,
        token_digest=hashlib.sha256(token.encode()).hexdigest(), status="pending",
        expires_at=utc_now() + timedelta(hours=payload.hours),
    )
    db.add(row)
    db.flush()
    selection = payload.model_dump(include={"description", "interview", "messages", "evidence_requests", "summary", "evidence_analysis", "timeline", "resolution"}) | {
        "document_ids": docs, "artifact_ids": artifact_ids, "conversation_shared": bool(excerpt), "conversation_excerpt": excerpt,
    }
    if modern:
        selection |= {"scoped_output": True}
        if isinstance(payload, DirectoryInvitation):
            selection["academic_request"] = True
        db.add(ConnectionRequest(invitation_id=row.id, recipient_id=recipient.id, title=case.title, category=case.category,
                                  identity=user.name if payload.share_identity else "", purpose=payload.purpose.strip(), introduction=payload.introduction.strip()))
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
        connection = db.get(ConnectionRequest, row.id)
        grant = db.get(ShareAccess, (case.id, user.id)) if row.status == "accepted" else None
        if grant and grant.invitation_id == row.id and verified_advocate(user) and (
            not connection or connection.recipient_id == user.id
        ):
            from .connections import unread_messages

            entry = invitation_view(db, row, case)
            entry["unread"] = unread_messages(db, row.id, user.id) if entry["selection"].get("messages") else 0
            result.append(entry)
        elif row.status == "pending" and row.expires_at > utc_now() and connection and connection.recipient_id == user.id and verified_advocate(user):
            scope = db.get(InvitationScope, row.id)
            selection = {key: value for key, value in scope.selection.items() if key not in ("conversation_excerpt", "document_ids", "artifact_ids")}
            result.append(invitation_view(db, row, case) | {"case_id": "", "case_title": connection.title,
                "category": connection.category, "selection": selection,
                "document_count": len(scope.selection.get("document_ids", [])), "artifact_count": len(scope.selection.get("artifact_ids", []))})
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
    return decide(db, user, row, payload.decision)


def decide(db, user, row, decision):
    connection = db.get(ConnectionRequest, row.id) if row else None
    if not row or not db.get(InvitationScope, row.id) or (connection and connection.recipient_id != user.id):
        raise HTTPException(404, "Invitation not found for this account.")
    if row.status != "pending" or row.expires_at <= utc_now():
        raise HTTPException(409, "This invitation is no longer active.")
    case = db.get(Case, row.case_id)
    if decision == "accept":
        if not receiving_requests(db, user):
            raise HTTPException(409, "Enable availability before accepting a connection request.")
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
    return invitation_view(db, row, case) if decision == "accept" or not connection else {
        "id": row.id, "status": row.status, "case_id": "", "case_title": connection.title,
    }


class InboxDecision(Input):
    decision: Literal["accept", "decline"]


@router.post("/sharing/inbox/{invitation_id}/decision")
def decide_from_inbox(invitation_id: UUID, payload: InboxDecision, user: CaseUser, db: Database):
    if not verified_advocate(user):
        raise HTTPException(403, "Advocate verification is required.")
    begin_write(db)
    connection = db.get(ConnectionRequest, str(invitation_id))
    row = db.get(Invitation, str(invitation_id)) if connection and connection.recipient_id == user.id else None
    return decide(db, user, row, payload.decision)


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
    end_invitation(db, case, row, user, "cancelled" if row.status == "pending" and db.get(ConnectionRequest, row.id) else "revoked")


def end_invitation(db, case, row, user, status):
    grant = db.scalar(select(ShareAccess).where(ShareAccess.invitation_id == row.id))
    if grant:
        db.execute(delete(CaseMembership).where(CaseMembership.case_id == case.id, CaseMembership.user_id == grant.advocate_id))
        db.execute(delete(WorkbenchCache).where(WorkbenchCache.case_id == case.id, WorkbenchCache.reader_id == grant.advocate_id))
        db.delete(grant)
    row.status = status
    audit(db, user.id, "invitation." + row.status, "invitation", row.id)
    db.commit()


def thread_for(db: Database, case_id: UUID, invitation_id: UUID, user: User, action: str):
    case = find_case(case_id, user, db)
    grant = db.scalar(select(ShareAccess).where(ShareAccess.case_id == case.id, ShareAccess.invitation_id == str(invitation_id)))
    if not grant or user.id not in (case.owner_id, grant.advocate_id):
        raise HTTPException(404, "Active collaboration not found.")
    if user.id == case.owner_id and not verified_advocate(db.get(User, grant.advocate_id)):
        raise HTTPException(404, "Active collaboration not found.")
    invitation = db.get(Invitation, grant.invitation_id)
    if not invitation or invitation.status != "accepted" or (
        user.id != case.owner_id and invitation.invitee_email != user.email
    ):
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
    result = []
    for _, row, scope, advocate in db.execute(query):
        connection = db.get(ConnectionRequest, row.id)
        name = advocate.name if user.id == case.owner_id else (connection.identity or "Citizen" if connection else db.get(User, case.owner_id).name)
        result.append({"id": row.id, "name": name, "messages": scope.selection.get("messages", False),
                       "evidence_requests": scope.selection.get("evidence_requests", False)})
    return result


def message_view(row: Message, document_id=None) -> dict:
    return {"id": row.id, "sender_id": row.sender_id, "body": row.body, "created_at": row.created_at, "document_id": document_id}


@router.get("/cases/{case_id}/threads/{invitation_id}/messages")
def messages(case_id: UUID, invitation_id: UUID, user: CaseUser, db: Database):
    case, _, scope = thread_for(db, case_id, invitation_id, user, "messages")
    rows = db.execute(select(Message, MessageAttachment.document_id).join(MessageThread).outerjoin(MessageAttachment).where(
        MessageThread.invitation_id == str(invitation_id), Message.case_id == str(case_id),
    ).order_by(Message.created_at, Message.id))
    return [message_view(row, document if user.id == case.owner_id or document in scope.selection.get("document_ids", []) else None)
            for row, document in rows]


@router.post("/cases/{case_id}/threads/{invitation_id}/messages", status_code=201)
def post_message(case_id: UUID, invitation_id: UUID, payload: MessageInput, user: CaseUser, db: Database):
    begin_write(db)
    case, _, scope = thread_for(db, case_id, invitation_id, user, "messages")
    document = str(payload.document_id) if payload.document_id else None
    basis = fingerprint(payload.body, document)
    previous = prior_message(db, invitation_id, user, payload.client_id, basis)
    if previous:
        attachment = db.get(MessageAttachment, previous.id)
        visible = attachment and (user.id == case.owner_id or attachment.document_id in scope.selection.get("document_ids", []))
        return message_view(previous, attachment.document_id if visible else None)
    if document:
        selected = set(scope.selection.get("document_ids", []))
        file = db.get(Document, document)
        if not file or file.case_id != case.id or (user.id != case.owner_id and document not in selected):
            raise HTTPException(422, "Choose an accessible document from this case.")
        if user.id == case.owner_id:
            scope.selection = scope.selection | {"document_ids": sorted(selected | {document})}
    row = insert_message(db, case, invitation_id, user, payload.body, payload.client_id, basis)
    if document:
        db.add(MessageAttachment(message_id=row.id, document_id=document))
    db.commit()
    return message_view(row, document)


def prior_message(db, invitation_id, user, client_id, basis):
    if client_id:
        record = db.scalar(select(ConversationSubmission).where(ConversationSubmission.invitation_id == str(invitation_id),
            ConversationSubmission.sender_id == user.id, ConversationSubmission.client_id == str(client_id)))
        if record:
            if record.fingerprint != basis:
                raise HTTPException(409, "This submission identifier belongs to an earlier message.")
            return db.get(Message, record.message_id)
    return None


def insert_message(db, case, invitation_id, user, body, client_id, basis):
    row = Message(case_id=case.id, sender_id=user.id, body=body)
    db.add(row)
    db.flush()
    db.add(MessageThread(message_id=row.id, invitation_id=str(invitation_id)))
    if client_id:
        db.add(ConversationSubmission(message_id=row.id, invitation_id=str(invitation_id), sender_id=user.id,
                                      client_id=str(client_id), fingerprint=basis))
    audit(db, user.id, "message.posted", "message", row.id)
    return row


def request_view(row: EvidenceRequest, detail: RequestThread) -> dict:
    return {"id": row.id, "description": row.description, "status": row.status, "created_at": row.created_at,
            "response": detail.response, "document_id": detail.document_id}


@router.get("/cases/{case_id}/threads/{invitation_id}/requests")
def evidence_requests(case_id: UUID, invitation_id: UUID, user: CaseUser, db: Database):
    case, _, scope = thread_for(db, case_id, invitation_id, user, "evidence_requests")
    rows = db.execute(select(EvidenceRequest, RequestThread).join(RequestThread).outerjoin(EvidenceChecklist).where(
        RequestThread.invitation_id == str(invitation_id), EvidenceRequest.case_id == str(case_id),
        EvidenceChecklist.request_id.is_(None),
    ).order_by(EvidenceRequest.created_at.desc()))
    return [request_view(row, detail) | {"document_id": detail.document_id if user.id == case.owner_id or
             detail.document_id in scope.selection.get("document_ids", []) else None} for row, detail in rows]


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
    if not row or not detail or db.get(EvidenceChecklist, str(request_id)) or row.case_id != case.id or detail.invitation_id != str(invitation_id):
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

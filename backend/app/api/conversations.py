from datetime import datetime
from hashlib import sha256
from urllib.parse import quote, unquote
from uuid import UUID, uuid4

from fastapi import APIRouter, Header, HTTPException, Query, Request, Response
from sqlalchemy import func, or_, select
from starlette.concurrency import run_in_threadpool

from ..access import begin_write, verified_advocate
from ..documents.extraction import InvalidDocument, extract_file
from ..documents.schemas import EvidenceKind
from ..documents.storage import queue_file, storage_path
from ..intelligence.case_diff import track
from ..intelligence.provider import fingerprint
from ..models import Case, ConnectionRequest, Document, EvidenceRequest, Invitation, Message, MessageAttachment, Role, ThreadRead, User
from ..models.connections import ConversationFile, EvidenceChecklist
from ..models.workspace import InvitationScope, MessageThread, RequestThread, ShareAccess
from ..security import Database, audit, current_user
from .cases import CaseUser
from .documents import accept_upload, original_bytes, read_upload
from .sharing import end_invitation, insert_message, message_view, prior_message, thread_for

router = APIRouter(tags=["Case conversations"])


@router.get("/case-conversations")
def conversation_list(user: CaseUser, db: Database):
    if user.role == Role.ADVOCATE and not verified_advocate(user):
        return []
    permitted = or_(Case.owner_id == user.id, ShareAccess.advocate_id == user.id)
    rows = db.execute(select(Case, ShareAccess, InvitationScope, Invitation, ConnectionRequest).select_from(Case)
                      .join(ShareAccess, ShareAccess.case_id == Case.id)
                      .join(Invitation, Invitation.id == ShareAccess.invitation_id)
                      .join(InvitationScope, InvitationScope.invitation_id == Invitation.id)
                      .outerjoin(ConnectionRequest, ConnectionRequest.invitation_id == Invitation.id)
                      .where(permitted, Invitation.status == "accepted").order_by(Invitation.created_at.desc()).limit(150))
    result = []
    for case, grant, scope, invitation, card in rows:
        owner = case.owner_id == user.id
        if not owner and (invitation.invitee_email != user.email or card and card.recipient_id != user.id):
            continue
        flags = scope.selection
        if not (flags.get("messages") or flags.get("evidence_requests")):
            continue
        counterpart = db.get(User, grant.advocate_id if owner else case.owner_id)
        if not counterpart or owner and not verified_advocate(counterpart):
            continue
        latest, unread = None, 0
        if flags.get("messages"):
            query = select(Message).join(MessageThread).where(MessageThread.invitation_id == invitation.id)
            latest = db.scalar(query.order_by(Message.created_at.desc(), Message.id.desc()).limit(1))
            read = db.get(ThreadRead, (invitation.id, user.id))
            counts = query.where(Message.sender_id != user.id)
            if read:
                counts = counts.where(Message.created_at > read.read_at)
            unread = db.scalar(select(func.count()).select_from(counts.subquery())) or 0
        requested, request_preview = request_activity(db, invitation.id) if flags.get("evidence_requests") else (None, "")
        latest_time = latest.created_at if latest else invitation.created_at
        request_is_latest = requested is not None and requested > latest_time
        result.append({"id": invitation.id, "case_id": case.id, "case_title": case.title,
                       "name": counterpart.name if owner or not card else card.identity or "Citizen",
                       "status": "accepted", "messages": bool(flags.get("messages")), "evidence_requests": bool(flags.get("evidence_requests")),
                       "scope_version": flags.get("narrowing_version", 0),
                       "preview": request_preview if request_is_latest else (latest.body[:150] or "Document attachment") if latest else "", "unread": unread,
                       "activity_at": requested if request_is_latest else latest_time})
    return sorted(result, key=lambda item: (item["activity_at"], item["id"]), reverse=True)


def request_activity(db, invitation_id):
    rows = db.execute(select(EvidenceRequest, EvidenceChecklist).select_from(EvidenceRequest).join(RequestThread)
        .outerjoin(EvidenceChecklist).where(RequestThread.invitation_id == invitation_id)
        .order_by(EvidenceRequest.created_at.desc()).limit(50))
    latest, preview = None, ""
    for request, checklist in rows:
        entries = [datetime.fromisoformat(item["history"][-1]["at"]) for item in checklist.items if item["history"]] if checklist else []
        event = max(entries, default=request.created_at)
        if latest is None or event > latest:
            latest = event
            preview = "Evidence request updated" if entries else "Evidence requested"
    return latest, preview


@router.get("/cases/{case_id}/threads/{invitation_id}/recent")
def recent(case_id: UUID, invitation_id: UUID, user: CaseUser, db: Database, before: UUID | None = None):
    case, _, scope = thread_for(db, case_id, invitation_id, user, "messages")
    query = select(Message, MessageAttachment.document_id, ConversationFile).select_from(Message).join(MessageThread).outerjoin(MessageAttachment).outerjoin(
        ConversationFile, ConversationFile.message_id == Message.id).where(MessageThread.invitation_id == str(invitation_id), Message.case_id == case.id)
    if before:
        cursor = db.scalar(query.where(Message.id == str(before)))
        if not cursor:
            raise HTTPException(404, "Message history position not found.")
        query = query.where(or_(Message.created_at < cursor.created_at,
                                (Message.created_at == cursor.created_at) & (Message.id < cursor.id)))
    visible = set(scope.selection.get("document_ids", []))
    rows = list(db.execute(query.order_by(Message.created_at.desc(), Message.id.desc()).limit(51)))
    output = []
    for row, document, attachment in reversed(rows[:50]):
        exact = db.get(Document, document) if document and (user.id == case.owner_id or document in visible) else None
        entry = message_view(row, exact.id if exact else None)
        if exact:
            entry["attachment"] = {"id": exact.id, "name": exact.original_name, "type": exact.mime_type, "size": exact.byte_size, "case_record": True}
        elif attachment:
            linked = attachment.document_id if user.id == case.owner_id or attachment.document_id in visible else None
            entry["attachment"] = {"id": attachment.id, "name": attachment.name, "type": attachment.mime_type,
                                   "size": attachment.byte_size, "case_record": False, "document_id": linked}
        output.append(entry)
    return {"messages": output, "has_older": len(rows) > 50}


@router.post("/cases/{case_id}/threads/{invitation_id}/files", status_code=201)
async def send_file(case_id: UUID, invitation_id: UUID, request: Request, user: CaseUser, db: Database,
                    client_id: UUID, name: str = Query(min_length=1, max_length=180),
                    x_legalcase_caption: str = Header(default="", max_length=20000)):
    caption = unquote(x_legalcase_caption).strip()
    if len(caption) > 5000:
        raise HTTPException(422, "Use a shorter attachment caption.")
    await run_in_threadpool(thread_for, db, case_id, invitation_id, user, "messages")
    name, contents = await read_upload(request, name)
    return await run_in_threadpool(save_file, db, request, case_id, invitation_id, client_id, name, caption, contents)


def save_file(db, request, case_id, invitation_id, client_id, name, body, contents):
    settings = request.app.state.settings
    try:
        media, _ = extract_file(name, contents, settings.tesseract_path)
    except InvalidDocument as error:
        raise HTTPException(422, str(error)) from error
    digest = sha256(contents).hexdigest()
    basis = fingerprint(body, name, digest)
    begin_write(db)
    user = current_user(request, db)
    db.refresh(user)
    case, _, _ = thread_for(db, case_id, invitation_id, user, "messages")
    if previous := prior_message(db, invitation_id, user, client_id, basis):
        return message_view(previous)
    bytes_in_thread = db.scalar(select(func.coalesce(func.sum(ConversationFile.byte_size), 0)).select_from(ConversationFile)
        .join(Message, Message.id == ConversationFile.message_id).join(MessageThread, MessageThread.message_id == Message.id)
        .where(MessageThread.invitation_id == str(invitation_id)))
    if bytes_in_thread + len(contents) > settings.max_upload_bytes * 20:
        raise HTTPException(413, "This conversation has reached its attachment storage limit.")
    row = insert_message(db, case, invitation_id, user, body, client_id, basis)
    ref = ConversationFile(message_id=row.id, name=name, mime_type=media, byte_size=len(contents), sha256=digest, storage_key=uuid4().hex)
    db.add(ref)
    path = storage_path(settings, ref.storage_key)
    wrote = False
    try:
        with path.open("xb") as destination:
            wrote = True
            destination.write(contents)
        audit(db, user.id, "conversation.file_sent", "message", row.id)
        db.commit()
    except Exception as error:
        db.rollback()
        if wrote:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                queue_file(db, ref.storage_key)
                db.commit()
        if isinstance(error, OSError):
            raise HTTPException(503, "Private attachment storage is unavailable.") from error
        raise
    return message_view(row)


def attachment_for(db, case_id, invitation_id, file_id):
    row = db.scalar(select(ConversationFile).join(Message).join(MessageThread).where(
        ConversationFile.id == str(file_id), Message.case_id == str(case_id), MessageThread.invitation_id == str(invitation_id)))
    if not row:
        raise HTTPException(404, "Conversation attachment not found.")
    return row


@router.get("/cases/{case_id}/threads/{invitation_id}/files/{file_id}")
def download_file(case_id: UUID, invitation_id: UUID, file_id: UUID, request: Request, user: CaseUser, db: Database, preview: bool = False):
    thread_for(db, case_id, invitation_id, user, "messages")
    row = attachment_for(db, case_id, invitation_id, file_id)
    inline = preview and row.mime_type in ("application/pdf", "image/png", "image/jpeg", "text/plain")
    disposition = "inline" if inline else "attachment"
    return Response(original_bytes(request.app.state.settings, row), media_type=row.mime_type,
                    headers={"Content-Disposition": disposition + "; filename*=UTF-8''" + quote(row.name, safe=""),
                             "Content-Security-Policy": "sandbox; default-src 'none'"})


@router.post("/cases/{case_id}/threads/{invitation_id}/files/{file_id}/case-evidence")
def add_case_evidence(case_id: UUID, invitation_id: UUID, file_id: UUID, request: Request, user: CaseUser, db: Database,
                      share: bool = False, kind: EvidenceKind = "other"):
    if user.role != Role.CITIZEN:
        raise HTTPException(403, "The citizen case owner decides which files become case evidence.")
    track(request, str(case_id), "Evidence uploaded", before=True)
    begin_write(db)
    case, _, scope = thread_for(db, case_id, invitation_id, user, "messages")
    row = attachment_for(db, case_id, invitation_id, file_id)

    def link(file):
        row.document_id = file.id
        if share:
            scope.selection = scope.selection | {"document_ids": sorted(set(scope.selection["document_ids"]) | {file.id})}
        audit(db, user.id, "conversation.file_added_to_case", "document", file.id)

    known = db.scalar(select(Document).where(Document.case_id == case.id, Document.sha256 == row.sha256).order_by(Document.created_at).limit(1))
    if known:
        link(known)
        db.commit()
        identifier = known.id
    else:
        settings = request.app.state.settings
        identifier = accept_upload(settings, user, db, case_id, row.name, kind, original_bytes(settings, row), link=link).id
    track(request, str(case_id), "Evidence uploaded")
    return {"document_id": identifier, "shared": share}


@router.delete("/cases/{case_id}/threads/{invitation_id}", status_code=204)
def disconnect(case_id: UUID, invitation_id: UUID, user: CaseUser, db: Database):
    begin_write(db)
    case = db.get(Case, str(case_id))
    row = db.get(Invitation, str(invitation_id))
    if not case or not row or row.case_id != case.id or row.status != "accepted":
        raise HTTPException(404, "Active collaboration not found.")
    grant = db.scalar(select(ShareAccess).where(ShareAccess.invitation_id == row.id))
    if not grant or user.id not in (case.owner_id, grant.advocate_id):
        raise HTTPException(404, "Active collaboration not found.")
    end_invitation(db, case, row, user, "revoked")

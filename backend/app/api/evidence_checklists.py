from datetime import date
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from pydantic import Field, StringConstraints
from sqlalchemy import select

from ..access import begin_write, verified_advocate
from ..db import utc_now
from ..models import Document, EvidenceRequest
from ..models.connections import EvidenceChecklist
from ..models.workspace import RequestThread
from ..schemas import Input
from ..security import Database, audit
from .cases import CaseUser
from .conversations import attachment_for
from .sharing import thread_for

router = APIRouter(prefix="/cases/{case_id}/threads/{invitation_id}/checklists", tags=["Evidence checklists"])
ItemText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=180)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1200)]


class ChecklistInput(Input):
    items: list[ItemText] = Field(min_length=1, max_length=8)
    purpose: Note = ""
    issue: ItemText | None = None
    gap: ItemText | None = None
    due: date | None = None


class ItemInput(Input):
    action: Literal["submit", "unavailable", "clarify", "accept"]
    document_id: UUID | None = None
    file_id: UUID | None = None
    note: Note = ""


def output(row, checklist, scope, owner):
    allowed = set(scope.selection.get("document_ids", []))
    messages = scope.selection.get("messages", False)
    items = []
    for item in checklist.items:
        events = [event | {"document_id": event.get("document_id") if owner or event.get("document_id") in allowed else None,
                          "file_id": event.get("file_id") if messages else None} for event in item["history"]]
        items.append(item | {"history": events})
    return {"id": row.id, "status": row.status, "created_at": row.created_at, "items": items} | checklist.details


@router.get("")
def list_checklists(case_id: UUID, invitation_id: UUID, user: CaseUser, db: Database):
    case, _, scope = thread_for(db, case_id, invitation_id, user, "evidence_requests")
    rows = db.execute(select(EvidenceRequest, EvidenceChecklist).join(EvidenceChecklist).join(RequestThread).where(
        EvidenceRequest.case_id == case.id, RequestThread.invitation_id == str(invitation_id)
    ).order_by(EvidenceRequest.created_at.desc()).limit(50))
    return [output(row, checklist, scope, user.id == case.owner_id) for row, checklist in rows]


@router.post("", status_code=201)
def create_checklist(case_id: UUID, invitation_id: UUID, payload: ChecklistInput, user: CaseUser, db: Database):
    if not verified_advocate(user):
        raise HTTPException(403, "A verified advocate is required.")
    begin_write(db)
    case, _, scope = thread_for(db, case_id, invitation_id, user, "evidence_requests")
    unique = {label.casefold(): label for label in payload.items}
    if len(unique) != len(payload.items):
        raise HTTPException(422, "List each evidence item once.")
    row = EvidenceRequest(case_id=case.id, requested_by_id=user.id, description="\n".join(payload.items))
    db.add(row)
    db.flush()
    checklist = EvidenceChecklist(request_id=row.id, details=payload.model_dump(mode="json", exclude={"items"}),
        items=[{"id": str(uuid4()), "label": label, "status": "open", "history": []} for label in payload.items])
    db.add_all([RequestThread(request_id=row.id, invitation_id=str(invitation_id)), checklist])
    audit(db, user.id, "evidence.checklist_created", "evidence_request", row.id)
    db.commit()
    return output(row, checklist, scope, False)


def find_checklist(db, case_id, invitation_id, request_id, user):
    case, _, scope = thread_for(db, case_id, invitation_id, user, "evidence_requests")
    row = db.get(EvidenceRequest, str(request_id))
    detail = db.get(RequestThread, str(request_id))
    checklist = db.get(EvidenceChecklist, str(request_id))
    if not row or not detail or not checklist or row.case_id != case.id or detail.invitation_id != str(invitation_id):
        raise HTTPException(404, "Evidence checklist not found.")
    return case, scope, row, checklist


def aggregate(items):
    states = [item["status"] for item in items]
    if all(state == "accepted" for state in states):
        return "completed"
    if "clarification" in states:
        return "additional_information_requested"
    if all(state == "unavailable" for state in states):
        return "unavailable"
    if all(state in ("submitted", "accepted") for state in states):
        return "submitted_for_review"
    return "partially_submitted" if any(state != "open" for state in states) else "open"


@router.post("/{request_id}/items/{item_id}")
def update_item(case_id: UUID, invitation_id: UUID, request_id: UUID, item_id: UUID, payload: ItemInput, user: CaseUser, db: Database):
    begin_write(db)
    case, scope, row, checklist = find_checklist(db, case_id, invitation_id, request_id, user)
    owner = user.id == case.owner_id
    item = next((value for value in checklist.items if value["id"] == str(item_id)), None)
    if not item:
        raise HTTPException(404, "Evidence item not found.")
    if row.status in ("completed", "cancelled"):
        raise HTTPException(409, "This request is closed.")
    citizen_action = payload.action in ("submit", "unavailable")
    if owner != citizen_action or (not owner and row.requested_by_id != user.id):
        raise HTTPException(403, "This action is for the other participant.")
    if item["status"] == "accepted" or (not citizen_action and item["status"] not in ("submitted", "unavailable")):
        raise HTTPException(409, "Review the current item state before continuing.")
    if payload.document_id and payload.file_id or (payload.action != "submit" and (payload.document_id or payload.file_id)):
        raise HTTPException(422, "Select one attachment when submitting evidence.")
    document, attachment = None, None
    if payload.document_id:
        document = db.get(Document, str(payload.document_id))
        if not document or document.case_id != case.id:
            raise HTTPException(422, "Select a document from this case.")
        scope.selection = scope.selection | {"document_ids": sorted(set(scope.selection.get("document_ids", [])) | {document.id})}
    if payload.file_id:
        thread_for(db, case_id, invitation_id, user, "messages")
        attachment = attachment_for(db, case_id, invitation_id, payload.file_id)
    if payload.action in ("submit", "clarify") and not (payload.note or document or attachment):
        raise HTTPException(422, "Add an explanation or a document.")
    if payload.action == "accept" and item["status"] != "submitted":
        raise HTTPException(409, "The citizen has not submitted this item for review.")
    if payload.action == "accept" and item["history"]:
        latest = item["history"][-1]
        if ((latest.get("document_id") and latest["document_id"] not in scope.selection.get("document_ids", []))
                or (latest.get("file_id") and not scope.selection.get("messages"))):
            raise HTTPException(409, "The submitted record is no longer available in this sharing selection.")
    status = {"submit": "submitted", "unavailable": "unavailable", "clarify": "clarification", "accept": "accepted"}[payload.action]
    event = {"status": status, "note": payload.note, "document_id": document.id if document else None,
             "file_id": attachment.id if attachment else None}
    if item["history"] and all(item["history"][-1].get(key) == value for key, value in event.items()):
        return output(row, checklist, scope, owner)
    updated = item | {"status": status, "history": [*item["history"], event | {"at": utc_now().isoformat()}]}
    checklist.items = [updated if value["id"] == item["id"] else value for value in checklist.items]
    row.status = aggregate(checklist.items)
    audit(db, user.id, "evidence.item_" + status, "evidence_request", row.id)
    db.commit()
    return output(row, checklist, scope, owner)


@router.delete("/{request_id}")
def cancel(case_id: UUID, invitation_id: UUID, request_id: UUID, user: CaseUser, db: Database):
    begin_write(db)
    _, scope, row, checklist = find_checklist(db, case_id, invitation_id, request_id, user)
    if row.requested_by_id != user.id:
        raise HTTPException(403, "Only the requesting advocate can cancel this request.")
    if row.status in ("completed", "cancelled"):
        raise HTTPException(409, "This request is already closed.")
    row.status = "cancelled"
    audit(db, user.id, "evidence.checklist_cancelled", "evidence_request", row.id)
    db.commit()
    return output(row, checklist, scope, False)

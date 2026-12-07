from uuid import UUID, uuid5

from sqlalchemy import select

from ..models import Draft, StudioDraft
from ..models.workspace import DraftRevision, DraftShare
from ..models.connections import SharedDraftInputs
from ..security import audit


def render_sections(sections):
    return "\n\n".join("## " + section["heading"] + "\n" + section["text"] for section in sections)


def append_revision(db, draft, number):
    db.add(DraftRevision(draft_id=draft.id, number=number, title=draft.title, body=draft.body))


def attach(db, draft, case, scope):
    draft.case_id = case.id
    if scope.get("invitation"):
        db.add(DraftShare(draft_id=draft.id, invitation_id=scope["invitation"]))
        db.add(SharedDraftInputs(draft_id=draft.id, scope_version=scope["version"], document_ids=scope["documents"]))


def draft_for_request(db, user, request_id):
    return db.execute(select(Draft, StudioDraft).join(StudioDraft).where(
        StudioDraft.request_id == str(uuid5(UUID(user.id), str(request_id))), Draft.author_id == user.id)).first()


def create_studio_draft(db, user, request_id, request_hash, kind, title, details, case=None, scope=None):
    draft = Draft(author_id=user.id, kind=kind, title=title, body=render_sections(details["sections"]))
    db.add(draft)
    db.flush()
    if case:
        attach(db, draft, case, scope)
    row = StudioDraft(draft_id=draft.id, request_id=str(uuid5(UUID(user.id), str(request_id))),
                      request_hash=request_hash, scope=scope or {}, details=details)
    db.add(row)
    append_revision(db, draft, 1)
    audit(db, user.id, "studio.draft_created", "draft", draft.id)
    db.flush()
    return draft, row

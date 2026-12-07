from fastapi import HTTPException
from sqlalchemy import select

from ..access import access_for, find_case
from ..models import Document, Invitation
from ..models.workspace import InvitationScope, ShareAccess


def case_scope(db, case, user):
    access = access_for(db, case, user)
    if not access.evidence:
        raise HTTPException(403, "Evidence analysis must be included in the current case scope.")
    if access.owner:
        return {"owner": True}
    grant = db.get(ShareAccess, (case.id, user.id))
    permission = db.get(InvitationScope, grant.invitation_id) if grant else None
    if not permission:
        raise HTTPException(403, "A current case invitation is required.")
    return {"invitation": grant.invitation_id, "version": permission.selection.get("narrowing_version", 0),
            "description": access.description, "interview": access.interview, "summary": access.summary,
            "timeline": access.timeline, "documents": list(db.scalars(select(Document.id).where(
                Document.case_id == case.id, Document.id.in_(access.documents or ())).order_by(Document.id)))}


def visible_scope(db, case_id, user, saved):
    if not case_id:
        return not saved
    try:
        case = find_case(case_id, user, db)
        current = case_scope(db, case, user)
    except HTTPException as error:
        if error.status_code not in (403, 404):
            raise
        return False
    if saved.get("owner"):
        return bool(current.get("owner"))
    if not saved.get("invitation") or any(saved[key] and not current.get(key) for key in (
        "description", "interview", "summary", "timeline"
    )):
        return False
    invitation = db.get(Invitation, saved["invitation"])
    return bool(invitation and invitation.status == "accepted" and saved["invitation"] == current.get("invitation")
                and saved["version"] == current.get("version")
                and set(saved["documents"]) <= set(current.get("documents", ())))

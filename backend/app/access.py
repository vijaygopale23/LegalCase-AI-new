from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session

from .models import Case, CaseMembership, Invitation, Role, User, VerificationStatus
from .models.workspace import InvitationScope, ShareAccess


def verified_advocate(user: User | None) -> bool:
    return bool(
        user and user.role == Role.ADVOCATE and user.advocate_profile
        and user.advocate_profile.verification_status == VerificationStatus.VERIFIED
    )


def accessible_cases(user: User):
    owned = Case.owner_id == user.id
    if verified_advocate(user):
        member = exists().where(CaseMembership.case_id == Case.id, CaseMembership.user_id == user.id)
        return select(Case).where(or_(owned, member))
    return select(Case).where(owned)


def find_case(case_id: UUID | str, user: User, db: Session, *, write: bool = False) -> Case:
    case = db.scalar(accessible_cases(user).where(Case.id == str(case_id)))
    if not case:
        raise HTTPException(404, "Case not found.")
    if write and case.owner_id != user.id:
        raise HTTPException(403, "Only the case owner can make changes.")
    return case


@dataclass(frozen=True)
class Access:
    owner: bool
    description: bool
    interview: bool
    documents: tuple[str, ...] | None
    summary: bool = True
    evidence: bool = True
    timeline: bool = True

    def allows_document(self, identifier: str) -> bool:
        return self.documents is None or identifier in self.documents


def access_for(db: Session, case: Case, user: User) -> Access:
    if case.owner_id == user.id:
        return Access(True, True, True, None)
    grant = db.get(ShareAccess, (case.id, user.id))
    if grant is None:
        # Phase 1 memberships granted legacy read access.
        return Access(False, True, True, None)
    scope = db.get(InvitationScope, grant.invitation_id)
    invitation = db.get(Invitation, grant.invitation_id)
    if not scope or not invitation or invitation.status != "accepted" or invitation.invitee_email != user.email:
        raise HTTPException(404, "Case not found.")
    selection = scope.selection
    restricted = selection.get("scoped_output", False)
    return Access(False, bool(selection.get("description")), bool(selection.get("interview")),
                  tuple(selection.get("document_ids", ())),
                  not restricted or bool(selection.get("summary")),
                  not restricted or bool(selection.get("evidence_analysis")),
                  not restricted or bool(selection.get("timeline")))


def begin_write(db: Session) -> None:
    db.connection().exec_driver_sql("BEGIN IMMEDIATE")

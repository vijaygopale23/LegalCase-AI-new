from typing import Annotated, Literal
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import StringConstraints
from sqlalchemy import select, update

from ..access import begin_write
from ..db import utc_now
from ..models import AdvocateProfile, AuditLog, DiscoveryFixtureAccount, ProfessionalProfile, Role, User, VerificationStatus
from ..models.workspace import AdvocateRejection
from ..models.discovery import VerificationMaterial
from ..schemas import AdvocateReview, Input
from ..security import Database, admin_user, audit
from ..verification import decision

router = APIRouter(prefix="/admin", tags=["Administration"])
Administrator = Annotated[User, Depends(admin_user)]


class Rejection(Input):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=1000)]


class ReviewAction(Rejection):
    action: Literal["corrections_requested", "suspended"]


def review_view(db: Database, user: User, profile: AdvocateProfile) -> AdvocateReview:
    status, reason = decision(db, profile)
    professional = db.get(ProfessionalProfile, user.id)
    return AdvocateReview(
        id=user.id, name=user.name, email=user.email,
        enrolment_number=profile.enrolment_number, bar_council=profile.bar_council,
        verification_status=status, verified_at=profile.verified_at, verification_reason=reason,
        academic_fixture=db.get(DiscoveryFixtureAccount, user.id) is not None,
        professional_review=professional.review_state if professional else "",
        practice_details=professional.details if professional else {},
        has_verification_material=db.get(VerificationMaterial, user.id) is not None,
    )


@router.get("/advocates")
def advocates(_admin: Administrator, db: Database) -> list[AdvocateReview]:
    rows = db.execute(
        select(User, AdvocateProfile).join(AdvocateProfile, AdvocateProfile.user_id == User.id)
        .where(User.role == Role.ADVOCATE).order_by(AdvocateProfile.verification_status, User.name)
    )
    return [review_view(db, user, profile) for user, profile in rows]


def candidate(db: Database, target_id: UUID, admin: User) -> User:
    if str(target_id) == admin.id:
        raise HTTPException(403, "You cannot review your own account.")
    user = db.get(User, str(target_id))
    if not user or user.role != Role.ADVOCATE or not user.advocate_profile:
        raise HTTPException(404, "Advocate profile not found.")
    return user


@router.get("/advocates/{user_id}/verification-material")
def verification_material(user_id: UUID, admin: Administrator, db: Database):
    user = candidate(db, user_id, admin)
    row = db.get(VerificationMaterial, user.id)
    if not row:
        raise HTTPException(404, "Verification material not found.")
    audit(db, admin.id, "advocate.verification_material_inspected", "user", user.id)
    db.commit()
    return Response(row.contents, media_type=row.mime_type, headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(row.name, safe="")})


@router.post("/advocates/{user_id}/verify")
def verify_advocate(user_id: UUID, admin: Administrator, db: Database) -> AdvocateReview:
    begin_write(db)
    user = candidate(db, user_id, admin)
    result = db.execute(
        update(AdvocateProfile).where(
            AdvocateProfile.user_id == user.id, AdvocateProfile.verification_status == VerificationStatus.PENDING,
        ).values(verification_status=VerificationStatus.VERIFIED, verified_by_id=admin.id, verified_at=utc_now())
    )
    if not result.rowcount:
        raise HTTPException(409, "This advocate has already been verified.")
    professional = db.get(ProfessionalProfile, user.id)
    if professional:
        professional.review_state, professional.review_reason, professional.suspended = "", "", False
    audit(db, admin.id, "advocate.verified", "user", user.id)
    db.commit()
    db.refresh(user.advocate_profile)
    return review_view(db, user, user.advocate_profile)


@router.post("/advocates/{user_id}/review")
def request_review(user_id: UUID, payload: ReviewAction, admin: Administrator, db: Database) -> AdvocateReview:
    begin_write(db)
    user = candidate(db, user_id, admin)
    row = db.get(ProfessionalProfile, user.id)
    if row is None:
        row = ProfessionalProfile(user_id=user.id)
        db.add(row)
    row.review_state, row.review_reason = payload.action, payload.reason
    row.suspended = payload.action == "suspended" or bool(row.suspended)
    profile = user.advocate_profile
    profile.verification_status, profile.verified_by_id, profile.verified_at = VerificationStatus.PENDING, None, None
    audit(db, admin.id, "advocate." + payload.action, "user", user.id)
    db.commit()
    return review_view(db, user, profile)


@router.post("/advocates/{user_id}/reject")
def reject_advocate(user_id: UUID, payload: Rejection, admin: Administrator, db: Database) -> AdvocateReview:
    begin_write(db)
    user = candidate(db, user_id, admin)
    if user.advocate_profile.verification_status != VerificationStatus.PENDING or db.get(AdvocateRejection, user.id):
        raise HTTPException(409, "This application already has a decision.")
    db.add(AdvocateRejection(user_id=user.id, reviewed_by_id=admin.id, reason=payload.reason))
    audit(db, admin.id, "advocate.rejected", "user", user.id)
    db.commit()
    return review_view(db, user, user.advocate_profile)


@router.get("/audit")
def verification_audit(_admin: Administrator, db: Database):
    rows = db.scalars(select(AuditLog).where(AuditLog.action.in_(
        ("advocate.verified", "advocate.rejected", "advocate.reverification_requested", "advocate.corrections_requested",
         "advocate.suspended", "advocate.academic_fixture_created", "advocate.verification_material_inspected", "admin.provisioned"),
    )).order_by(AuditLog.created_at.desc()).limit(100))
    return [{"id": row.id, "action": row.action, "actor_id": row.actor_id,
             "subject_id": row.subject_id, "created_at": row.created_at} for row in rows]

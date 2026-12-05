from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, update

from ..db import utc_now
from ..models import AdvocateProfile, Role, User, VerificationStatus
from ..schemas import AdvocateReview
from ..security import Database, admin_user, audit

router = APIRouter(prefix="/admin", tags=["Administration"])
Administrator = Annotated[User, Depends(admin_user)]


def review_view(user: User, profile: AdvocateProfile) -> AdvocateReview:
    return AdvocateReview(
        id=user.id, name=user.name, email=user.email,
        enrolment_number=profile.enrolment_number, bar_council=profile.bar_council,
        verification_status=profile.verification_status, verified_at=profile.verified_at,
    )


@router.get("/advocates")
def advocates(_admin: Administrator, db: Database) -> list[AdvocateReview]:
    rows = db.execute(
        select(User, AdvocateProfile).join(AdvocateProfile, AdvocateProfile.user_id == User.id)
        .where(User.role == Role.ADVOCATE).order_by(AdvocateProfile.verification_status, User.name)
    )
    return [review_view(user, profile) for user, profile in rows]


@router.post("/advocates/{user_id}/verify")
def verify_advocate(user_id: UUID, admin: Administrator, db: Database) -> AdvocateReview:
    target_id = str(user_id)
    if target_id == admin.id:
        raise HTTPException(403, "You cannot verify your own account.")
    user = db.get(User, target_id)
    if not user or user.role != Role.ADVOCATE or not user.advocate_profile:
        raise HTTPException(404, "Advocate profile not found.")
    result = db.execute(
        update(AdvocateProfile)
        .where(
            AdvocateProfile.user_id == target_id,
            AdvocateProfile.verification_status == VerificationStatus.PENDING,
        )
        .values(
            verification_status=VerificationStatus.VERIFIED,
            verified_by_id=admin.id,
            verified_at=utc_now(),
        )
    )
    if not result.rowcount:
        raise HTTPException(409, "This advocate has already been verified.")
    audit(db, admin.id, "advocate.verified", "user", target_id)
    db.commit()
    db.refresh(user.advocate_profile)
    return review_view(user, user.advocate_profile)

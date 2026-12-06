from sqlalchemy.orm import Session

from .models import AdvocateProfile, VerificationStatus
from .models.workspace import AdvocateRejection


def decision(db: Session, profile: AdvocateProfile | None) -> tuple[str | None, str | None]:
    if not profile:
        return None, None
    if profile.verification_status == VerificationStatus.VERIFIED:
        return "verified", None
    rejection = db.get(AdvocateRejection, profile.user_id)
    return ("rejected", rejection.reason) if rejection else ("pending", None)

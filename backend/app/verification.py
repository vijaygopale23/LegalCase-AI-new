from sqlalchemy.orm import Session

from .models import AdvocateProfile, ProfessionalProfile, VerificationStatus
from .models.workspace import AdvocateRejection


def decision(db: Session, profile: AdvocateProfile | None) -> tuple[str | None, str | None]:
    if not profile:
        return None, None
    if profile.verification_status == VerificationStatus.VERIFIED:
        return "verified", None
    professional = db.get(ProfessionalProfile, profile.user_id)
    if professional and professional.review_reason:
        return "pending", professional.review_reason
    rejection = db.get(AdvocateRejection, profile.user_id)
    return ("rejected", rejection.reason) if rejection else ("pending", None)

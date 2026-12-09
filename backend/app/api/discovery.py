from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import Field, StringConstraints, field_validator
from sqlalchemy import delete, select
from starlette.concurrency import run_in_threadpool

from ..access import begin_write, find_case, verified_advocate
from ..db import utc_now
from ..documents.extraction import InvalidDocument, extract_file
from ..intelligence.advocate_matching import PRACTICE, case_signals, rank
from ..models import AccountSettings, AdvocateProfile, ConnectionRequest, DiscoveryFixtureAccount, Invitation, ProfessionalProfile, Role, User
from ..models.intelligence import CasePreparation
from ..models.discovery import VerificationMaterial
from ..models import VerificationStatus
from ..models.workspace import AdvocateRejection
from ..schemas import Input
from ..security import Database, audit
from .account_settings import mutate
from .cases import CaseUser
from .documents import read_upload
from .sharing import DirectoryInvitation, build_invitation, require_citizen

router = APIRouter(tags=["Professional profiles and academic discovery"])
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Languages = Literal["English", "Hindi", "Marathi", "Gujarati", "Kannada", "Tamil", "Telugu", "Bengali", "Urdu", "Punjabi", "Malayalam"]


class ProfessionalFields(Input):
    jurisdiction: str = Field(default="", max_length=120)
    practice_areas: list[Short] = Field(default_factory=list, max_length=8)
    expertise: list[Short] = Field(default_factory=list, max_length=12)
    languages: list[Languages] = Field(default_factory=list, max_length=8)
    qualifications: list[Short] = Field(default_factory=list, max_length=8)
    accepts_requests: bool = True
    contact_preference: Literal["platform", "ask_after_acceptance"] = "platform"

    @field_validator("practice_areas")
    @classmethod
    def valid_area(cls, values):
        if set(values) - PRACTICE.keys():
            raise ValueError("Choose registered practice areas.")
        return list(dict.fromkeys(values))


def require_professional(user):
    if user.role != Role.ADVOCATE:
        raise HTTPException(403, "This action requires an advocate account.")


def profile_values(row):
    return ProfessionalFields().model_dump() | (row.details | {"accepts_requests": row.accepts_requests} if row else {})


@router.get("/account/professional-profile")
def professional_profile(user: CaseUser, db: Database):
    require_professional(user)
    row = db.get(ProfessionalProfile, user.id)
    return {"profile": profile_values(row), "review": row.review_state if row else "", "reason": row.review_reason if row else "",
            "practice_options": PRACTICE, "languages": list(Languages.__args__),
            "verification_material": db.get(VerificationMaterial, user.id) is not None}


@router.put("/account/professional-profile")
def save_professional(payload: ProfessionalFields, user: CaseUser, db: Database, request: Request):
    require_professional(user)
    mutate(db, user, request)
    row = db.get(ProfessionalProfile, user.id)
    if row is None:
        row = ProfessionalProfile(user_id=user.id)
        db.add(row)
    row.details = payload.model_dump(exclude={"accepts_requests"})
    row.accepts_requests = payload.accepts_requests
    audit(db, user.id, "advocate.professional_profile_updated", "user", user.id)
    db.commit()
    return professional_profile(user, db)


@router.put("/account/professional-profile/verification-material")
async def upload_verification(request: Request, user: CaseUser, db: Database, name: str = Query(min_length=1, max_length=180)):
    require_professional(user)
    filename, contents = await read_upload(request, name, maximum=2 * 1024 * 1024)
    return await run_in_threadpool(store_verification, request, db, user, filename, contents)


def store_verification(request, db, user, filename, contents):
    if not filename.lower().endswith((".pdf", ".png", ".jpg", ".jpeg")):
        raise HTTPException(422, "Choose a PDF or image for administrator review.")
    try:
        mime, _ = extract_file(filename, contents, request.app.state.settings.tesseract_path)
    except InvalidDocument as error:
        raise HTTPException(422, str(error)) from error
    mutate(db, user, request)
    row = db.get(VerificationMaterial, user.id)
    if not row:
        row = VerificationMaterial(user_id=user.id)
        db.add(row)
    row.name, row.mime_type, row.contents = filename, mime, contents
    profile = user.advocate_profile
    profile.verification_status, profile.verified_by_id, profile.verified_at = VerificationStatus.PENDING, None, None
    db.execute(delete(AdvocateRejection).where(AdvocateRejection.user_id == user.id))
    audit(db, user.id, "advocate.reverification_requested", "user", user.id)
    db.commit()
    return {"submitted": True}


def enabled(request, db, user):
    config = request.app.state.settings
    return bool(config.environment in ("development", "test") and config.academic_discovery and db.get(DiscoveryFixtureAccount, user.id))


def candidates(db):
    rows = db.execute(select(User, ProfessionalProfile, AccountSettings).join(DiscoveryFixtureAccount,
        User.id == DiscoveryFixtureAccount.user_id).join(AdvocateProfile, User.id == AdvocateProfile.user_id)
        .join(ProfessionalProfile, User.id == ProfessionalProfile.user_id).outerjoin(AccountSettings, User.id == AccountSettings.user_id)
        .where(User.role == Role.ADVOCATE, ProfessionalProfile.suspended.is_(False)).order_by(User.name, User.id).limit(100))
    return [
        {"id": user.id, "name": user.name, "practice_areas": row.details.get("practice_areas", []),
         "expertise": row.details.get("expertise", []), "languages": row.details.get("languages", []),
         "qualifications": row.details.get("qualifications", []), "jurisdiction": row.details.get("jurisdiction", ""),
         "location": account.location if account else "", "experience": account.experience if account else None,
         "introduction": account.introduction if account else "", "available": row.accepts_requests,
         "verification": "Fictional profile · reviewed in LegalCase-AI"}
        for user, row, account in rows if verified_advocate(user)
    ]


@router.get("/advocate-directory")
def directory(request: Request, user: CaseUser, db: Database, case_id: UUID | None = None,
              q: str = Query(default="", max_length=100), area: str = Query(default="", max_length=25),
              location: str = Query(default="", max_length=75), language: str = Query(default="", max_length=25),
              availability: Literal["available", "all", "unavailable"] = "available"):
    require_citizen(user)
    if not enabled(request, db, user):
        return {"mode": "private", "profiles": [], "filters": {}}
    if area and area not in PRACTICE:
        raise HTTPException(422, "Choose a registered practice area.")
    case = find_case(case_id, user, db, write=True) if case_id else None
    prepared = db.get(CasePreparation, case.id) if case else None
    account = db.get(AccountSettings, user.id)
    signals = case_signals(case.description if case else "", case.category if case else "",
                           prepared.location if prepared else "", account.language if account else "", area)
    all_profiles = candidates(db)
    search = q.strip().casefold()
    profiles = [item for item in all_profiles if (not area or area in item["practice_areas"])
                and (not location or location.casefold() == item["location"].casefold())
                and (not language or language in item["languages"])
                and search in " ".join((item["name"], *item["expertise"], *(PRACTICE[key] for key in item["practice_areas"]))).casefold()]
    connections = {}
    if case:
        for invite, metadata in db.execute(select(Invitation, ConnectionRequest).join(ConnectionRequest).where(
                Invitation.case_id == case.id, Invitation.status.in_(("pending", "accepted")))):
            if invite.status == "accepted" or invite.expires_at > utc_now():
                connections[metadata.recipient_id] = {"id": invite.id, "status": invite.status}
    profiles = [item | {"connection": connections.get(item["id"])} for item in profiles]
    ranked, _ = rank(signals, [item for item in profiles if item["available"]], request.app.state.settings.embedding_model_path)
    unavailable = [item | {"reasons": [], "relevant": False} for item in profiles if not item["available"]]
    return {"mode": "academic", "profiles": (ranked if availability != "unavailable" else []) + (unavailable if availability != "available" else []),
            "case_area": PRACTICE.get(signals.area, ""), "has_relevant": any(item["relevant"] for item in ranked),
            "filters": {"areas": PRACTICE, "locations": sorted({item["location"] for item in all_profiles if item["location"]}),
                        "languages": sorted({lang for item in all_profiles for lang in item["languages"]})}}


@router.post("/advocate-directory/{advocate_id}/requests/{case_id}", status_code=201)
def request_connection(advocate_id: UUID, case_id: UUID, payload: DirectoryInvitation,
                       request: Request, user: CaseUser, db: Database):
    require_citizen(user)
    if not enabled(request, db, user):
        raise HTTPException(404, "Academic advocate discovery is unavailable.")
    begin_write(db)
    case = find_case(case_id, user, db, write=True)
    recipient = db.get(User, str(advocate_id))
    row = db.get(ProfessionalProfile, str(advocate_id))
    if not (recipient and row and row.accepts_requests and not row.suspended and verified_advocate(recipient)
            and db.get(DiscoveryFixtureAccount, recipient.id)):
        raise HTTPException(404, "This demonstration advocate cannot receive the request.")
    result = build_invitation(db, case, user, payload, recipient.email, recipient)
    return {key: value for key, value in result.items() if key not in ("email", "token")} | {"advocate_name": recipient.name}

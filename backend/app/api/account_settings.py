from io import BytesIO
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import EmailStr, Field, StringConstraints
from sqlalchemy import delete, func, select, update
from starlette.concurrency import run_in_threadpool

from ..access import begin_write
from ..db import utc_now
from ..models import AccountSettings, AuthSession, ConnectionRequest, Invitation, User, VerificationStatus
from ..models.workspace import AdvocateRejection, ShareAccess
from ..schemas import Input, Name, Password
from ..security import Database, PASSWORDS, audit, claims_for, start_session
from .auth import account_for
from .cases import CaseUser

router = APIRouter(prefix="/account", tags=["Account settings"])
CurrentPassword = Annotated[str, StringConstraints(max_length=128)]
Language = Literal["auto", "en", "hi", "mr", "hinglish"]
MAX_PHOTO = 2 * 1024 * 1024


class ProfileInput(Input):
    name: Name
    email: EmailStr
    phone: Annotated[str, StringConstraints(strip_whitespace=True, max_length=35, pattern=r"^[+()0-9 .-]*$")] = ""
    language: Language = "auto"
    location: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""
    enrolment_number: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=80)] | None = None
    bar_council: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)] | None = None
    practice: Annotated[str, StringConstraints(strip_whitespace=True, max_length=250)] = ""
    experience: int | None = Field(default=None, ge=0, le=80)
    introduction: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1500)] = ""
    current_password: CurrentPassword = ""


class PasswordInput(Input):
    current_password: CurrentPassword
    new_password: Password


class LanguageInput(Input):
    language: Language


def settings_row(db, user):
    row = db.get(AccountSettings, user.id)
    if row is None:
        row = AccountSettings(user_id=user.id)
        db.add(row)
    return row


def output(db, user):
    row = db.get(AccountSettings, user.id)
    advocate = user.advocate_profile
    return {"account": account_for(db, user), "phone": row.phone if row else "", "language": row.language if row else "auto",
            "location": row.location if row else "", "practice": row.practice if row else "",
            "experience": row.experience if row else None, "introduction": row.introduction if row else "",
            "has_image": bool(row and row.image), "enrolment_number": advocate.enrolment_number if advocate else None,
            "bar_council": advocate.bar_council if advocate else None}


def mutate(db, user, request):
    begin_write(db)
    db.refresh(user)
    session_id = claims_for(request)["jti"]
    session = db.get(AuthSession, session_id, populate_existing=True)
    if session is None or session.user_id != user.id or session.expires_at <= utc_now():
        raise HTTPException(401, "Sign in to continue.")
    return session


def verify_password(user, current):
    if not current or not PASSWORDS.verify(current, user.password_hash):
        raise HTTPException(403, "Enter the current password to confirm this change.")


def move_invitations(db, user, email):
    # Only follow explicit account bindings. Old email-only pending invitations must be reissued.
    connected = select(ConnectionRequest.invitation_id).where(ConnectionRequest.recipient_id == user.id)
    accepted = select(ShareAccess.invitation_id).where(ShareAccess.advocate_id == user.id)
    db.execute(update(Invitation).where(Invitation.invitee_email == user.email).where(
        (Invitation.status == "pending") & Invitation.id.in_(connected)
        | (Invitation.status == "accepted") & Invitation.id.in_(accepted)).values(invitee_email=email))
    db.execute(update(Invitation).where(Invitation.invitee_email == user.email, Invitation.status == "pending",
                                       ~Invitation.id.in_(select(ConnectionRequest.invitation_id))).values(status="revoked"))


@router.get("/profile")
def profile(user: CaseUser, db: Database):
    return output(db, user)


@router.put("/profile")
def save_profile(payload: ProfileInput, user: CaseUser, db: Database, request: Request, response: Response):
    mutate(db, user, request)
    advocate = user.advocate_profile
    if advocate is None and (payload.enrolment_number or payload.bar_council or payload.practice or
                             payload.experience is not None or payload.introduction):
        raise HTTPException(422, "Professional fields are available to advocates.")
    email = str(payload.email).lower()
    email_changed = user.email != email
    enrolment = (payload.enrolment_number or advocate.enrolment_number) if advocate else None
    council = (payload.bar_council or advocate.bar_council) if advocate else None
    reverify = bool(advocate and (
        user.name != payload.name or email_changed or enrolment != advocate.enrolment_number or council != advocate.bar_council))
    if email_changed or reverify:
        verify_password(user, payload.current_password)
    if email_changed:
        if db.scalar(select(User.id).where(func.lower(User.email) == email, User.id != user.id)):
            raise HTTPException(409, "An account already uses this email address.")
        move_invitations(db, user, email)
        user.email = email
        db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
        audit(db, user.id, "account.email_changed", "user", user.id)
    if reverify:
        advocate.enrolment_number, advocate.bar_council = enrolment, council
        advocate.verification_status, advocate.verified_by_id, advocate.verified_at = VerificationStatus.PENDING, None, None
        db.execute(delete(AdvocateRejection).where(AdvocateRejection.user_id == user.id))
        audit(db, user.id, "advocate.reverification_requested", "user", user.id)
    user.name = payload.name
    row = settings_row(db, user)
    for key in ("phone", "location", "practice", "experience", "introduction"):
        setattr(row, key, getattr(payload, key))
    if "language" in payload.model_fields_set:
        row.language = payload.language
    audit(db, user.id, "account.profile_updated", "user", user.id)
    if email_changed:
        start_session(db, user, response, request.app.state.settings)
    else:
        db.commit()
    return output(db, user)


@router.put("/profile/language")
def save_language(payload: LanguageInput, user: CaseUser, db: Database, request: Request):
    mutate(db, user, request)
    settings_row(db, user).language = payload.language
    audit(db, user.id, "account.language_updated", "user", user.id)
    db.commit()
    return output(db, user)


@router.put("/password")
def change_password(payload: PasswordInput, user: CaseUser, db: Database, request: Request, response: Response):
    mutate(db, user, request)
    verify_password(user, payload.current_password)
    if payload.current_password == payload.new_password:
        raise HTTPException(422, "Choose a password different from your current password.")
    user.password_hash = PASSWORDS.hash(payload.new_password)
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    audit(db, user.id, "account.password_changed", "user", user.id)
    start_session(db, user, response, request.app.state.settings)
    return {"changed": True}


def active_sessions(db, user):
    return select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.expires_at > utc_now())


@router.get("/sessions")
def sessions(request: Request, user: CaseUser, db: Database):
    current = claims_for(request)["jti"]
    rows = db.scalars(active_sessions(db, user).order_by(AuthSession.expires_at)).all()
    return [{"current": row.id == current, "expires_at": row.expires_at} for row in rows]


@router.delete("/sessions/others")
def sign_out_others(user: CaseUser, db: Database, request: Request):
    current = mutate(db, user, request)
    result = db.execute(delete(AuthSession).where(AuthSession.user_id == user.id, AuthSession.id != current.id,
                                                AuthSession.expires_at > utc_now()))
    audit(db, user.id, "session.others_ended", "user", user.id)
    db.commit()
    return {"signed_out": result.rowcount}


@router.get("/photo")
def photo(user: CaseUser, db: Database):
    row = db.get(AccountSettings, user.id)
    if row is None or not row.image:
        raise HTTPException(404, "No profile image has been saved.")
    return Response(row.image, media_type="image/jpeg")


def normalized_photo(contents: bytes) -> bytes:
    try:
        with Image.open(BytesIO(contents), formats=("JPEG", "PNG")) as image:
            if image.width * image.height > 12_000_000 or getattr(image, "is_animated", False):
                raise HTTPException(422, "Use a still JPG or PNG under 12 megapixels.")
            thumbnail = ImageOps.exif_transpose(image).convert("RGB")
            thumbnail.thumbnail((360, 360))
            output_bytes = BytesIO()
            thumbnail.save(output_bytes, "JPEG", quality=86)
            return output_bytes.getvalue()
    except (OSError, UnidentifiedImageError, ValueError, Image.DecompressionBombError) as error:
        raise HTTPException(422, "Choose a readable JPG or PNG image.") from error


@router.put("/photo")
async def save_photo(request: Request, user: CaseUser, db: Database):
    contents = bytearray()
    async for chunk in request.stream():
        if len(contents) + len(chunk) > MAX_PHOTO:
            raise HTTPException(413, "Choose an image no larger than 2 MB.")
        contents.extend(chunk)
    image = await run_in_threadpool(normalized_photo, bytes(contents))
    mutate(db, user, request)
    settings_row(db, user).image = image
    db.commit()
    return {"has_image": True}


@router.delete("/photo", status_code=204)
def remove_photo(request: Request, user: CaseUser, db: Database):
    mutate(db, user, request)
    if row := db.get(AccountSettings, user.id):
        row.image = None
    db.commit()

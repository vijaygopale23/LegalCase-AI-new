from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from ..config import COOKIE_NAME
from ..models import AdvocateProfile, AuthSession, DiscoveryFixtureAccount, Role, User
from ..schemas import Account, AdvocateRegister, CitizenRegister, Login
from ..security import DUMMY_HASH, PASSWORDS, CurrentUser, Database, audit, claims_for, start_session

from ..verification import decision

router = APIRouter(prefix="/auth", tags=["Authentication"])


def account_for(db: Database, user: User) -> Account:
    status, reason = decision(db, user.advocate_profile)
    return Account(
        id=user.id, name=user.name, email=user.email, role=user.role,
        verification_status=status, verification_reason=reason,
    )


def register_user(
    payload: CitizenRegister | AdvocateRegister, role: Role, db: Database
) -> Account:
    user = User(name=payload.name, email=payload.email.lower(), password_hash=PASSWORDS.hash(payload.password), role=role)
    if isinstance(payload, AdvocateRegister):
        user.advocate_profile = AdvocateProfile(
            enrolment_number=payload.enrolment_number, bar_council=payload.bar_council
        )
    db.add(user)
    try:
        db.flush()
        audit(db, user.id, "account.registered", "user", user.id)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(409, "An account already uses this email address.") from error
    return account_for(db, user)


@router.post("/register/citizen", status_code=201)
def register_citizen(payload: CitizenRegister, db: Database) -> Account:
    return register_user(payload, Role.CITIZEN, db)


@router.post("/register/advocate", status_code=201)
def register_advocate(payload: AdvocateRegister, db: Database) -> Account:
    return register_user(payload, Role.ADVOCATE, db)


@router.post("/login/{role}")
def login(role: Role, payload: Login, request: Request, response: Response, db: Database) -> Account:
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    valid_password, refreshed_hash = PASSWORDS.verify_and_update(
        payload.password, user.password_hash if user else DUMMY_HASH
    )
    if not user or not valid_password or user.role != role:
        raise HTTPException(401, "The email or password is incorrect for this portal.")
    if request.app.state.settings.environment == "production" and db.get(DiscoveryFixtureAccount, user.id):
        raise HTTPException(401, "The email or password is incorrect for this portal.")
    if refreshed_hash:
        user.password_hash = refreshed_hash
    previous = claims_for(request)
    if previous:
        db.execute(delete(AuthSession).where(AuthSession.id == previous["jti"]))
    audit(db, user.id, "session.started", "user", user.id)
    start_session(db, user, response, request.app.state.settings)
    return account_for(db, user)


@router.post("/logout", status_code=204)
def logout(request: Request, db: Database) -> Response:
    claims = claims_for(request)
    if claims:
        result = db.execute(delete(AuthSession).where(AuthSession.id == claims["jti"]))
        if result.rowcount:
            audit(db, claims["sub"], "session.ended", "user", claims["sub"])
        db.commit()
    response = Response(status_code=204)
    response.delete_cookie(
        COOKIE_NAME, path="/api", httponly=True,
        secure=request.app.state.settings.cookie_secure, samesite="strict",
    )
    return response


@router.get("/me")
def me(user: CurrentUser, db: Database) -> Account:
    return account_for(db, user)

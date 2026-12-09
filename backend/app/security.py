from datetime import timedelta
from typing import Annotated
from uuid import uuid4

import jwt
from fastapi import Depends, HTTPException, Request, Response
from pwdlib import PasswordHash
from sqlalchemy import delete
from sqlalchemy.orm import Session

from .config import COOKIE_NAME, Settings
from .db import get_db, utc_now
from .models import AuditLog, AuthSession, DiscoveryFixtureAccount, Role, User

PASSWORDS = PasswordHash.recommended()
DUMMY_HASH = PASSWORDS.hash(str(uuid4()))
ISSUER = "legalcase-ai"
Database = Annotated[Session, Depends(get_db)]


def audit(db: Session, actor_id: str, action: str, subject_type: str, subject_id: str) -> None:
    db.add(AuditLog(actor_id=actor_id, action=action, subject_type=subject_type, subject_id=subject_id))


def start_session(db: Session, user: User, response: Response, settings: Settings) -> None:
    now = utc_now()
    expires_at = now + timedelta(minutes=settings.session_minutes)
    session_id = str(uuid4())
    token = jwt.encode(
        {"sub": user.id, "jti": session_id, "iat": now, "exp": expires_at, "iss": ISSUER},
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    db.execute(delete(AuthSession).where(AuthSession.expires_at <= now))
    db.add(AuthSession(id=session_id, user_id=user.id, expires_at=expires_at))
    db.commit()
    response.set_cookie(
        COOKIE_NAME, token, max_age=settings.session_minutes * 60, path="/api",
        httponly=True, secure=settings.cookie_secure, samesite="strict",
    )


def claims_for(request: Request) -> dict | None:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    try:
        return jwt.decode(
            token,
            request.app.state.settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer=ISSUER,
            options={"require": ["sub", "jti", "iat", "exp", "iss"]},
        )
    except jwt.InvalidTokenError:
        return None


def current_user(request: Request, db: Database) -> User:
    claims = claims_for(request)
    if claims:
        session = db.get(AuthSession, claims["jti"])
        if session and session.user_id == claims["sub"] and session.expires_at > utc_now():
            user = db.get(User, session.user_id)
            if user and not (request.app.state.settings.environment == "production" and db.get(DiscoveryFixtureAccount, user.id)):
                return user
    raise HTTPException(401, "Sign in to continue.")


CurrentUser = Annotated[User, Depends(current_user)]


def case_user(user: CurrentUser) -> User:
    if user.role not in (Role.CITIZEN, Role.ADVOCATE):
        raise HTTPException(403, "Only citizen and advocate accounts can access cases.")
    return user


def admin_user(user: CurrentUser) -> User:
    if user.role != Role.ADMIN:
        raise HTTPException(403, "Administrator access is required.")
    return user

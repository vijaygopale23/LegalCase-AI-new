from datetime import datetime
from enum import StrEnum

from sqlalchemy import Enum, ForeignKey, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base, Record, UtcTimestamp


def enum_column(enum_class):
    return Enum(
        enum_class,
        native_enum=False,
        create_constraint=True,
        values_callable=lambda members: [member.value for member in members],
    )


class Role(StrEnum):
    CITIZEN = "citizen"
    ADVOCATE = "advocate"
    ADMIN = "admin"


class VerificationStatus(StrEnum):
    PENDING = "pending"
    VERIFIED = "verified"


class User(Record, Base):
    __tablename__ = "users"

    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[Role] = mapped_column(enum_column(Role))
    advocate_profile: Mapped["AdvocateProfile | None"] = relationship(
        back_populates="user", cascade="all, delete-orphan", foreign_keys="AdvocateProfile.user_id"
    )


class AdvocateProfile(Base):
    __tablename__ = "advocate_profiles"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    enrolment_number: Mapped[str] = mapped_column(String(80))
    bar_council: Mapped[str] = mapped_column(String(120))
    verification_status: Mapped[VerificationStatus] = mapped_column(
        enum_column(VerificationStatus), default=VerificationStatus.PENDING
    )
    verified_by_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    verified_at: Mapped[datetime | None] = mapped_column(UtcTimestamp())
    user: Mapped[User] = relationship(back_populates="advocate_profile", foreign_keys=[user_id])


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(UtcTimestamp(), index=True)


class AccountSettings(Base):
    __tablename__ = "account_settings"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    phone: Mapped[str] = mapped_column(String(35), default="")
    language: Mapped[str] = mapped_column(String(10), default="auto")
    location: Mapped[str] = mapped_column(String(300), default="")
    practice: Mapped[str] = mapped_column(String(250), default="")
    experience: Mapped[int | None] = mapped_column()
    introduction: Mapped[str] = mapped_column(Text, default="")
    image: Mapped[bytes | None] = mapped_column(LargeBinary)


class AuditLog(Record, Base):
    __tablename__ = "audit_logs"

    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(80))
    subject_type: Mapped[str] = mapped_column(String(40))
    subject_id: Mapped[str] = mapped_column(String(36), index=True)

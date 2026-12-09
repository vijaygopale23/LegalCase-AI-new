from sqlalchemy import ForeignKey, JSON, LargeBinary, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base


class ProfessionalProfile(Base):
    __tablename__ = "professional_profiles"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    accepts_requests: Mapped[bool] = mapped_column(default=True)
    suspended: Mapped[bool] = mapped_column(default=False)
    review_state: Mapped[str] = mapped_column(String(20), default="")
    review_reason: Mapped[str] = mapped_column(Text, default="")


class DiscoveryFixtureAccount(Base):
    __tablename__ = "discovery_fixture_accounts"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)


class VerificationMaterial(Base):
    __tablename__ = "advocate_verification_material"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    name: Mapped[str] = mapped_column(String(180))
    mime_type: Mapped[str] = mapped_column(String(100))
    contents: Mapped[bytes] = mapped_column(LargeBinary)

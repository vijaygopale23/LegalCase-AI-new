from datetime import datetime

from sqlalchemy import ForeignKey, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base, UtcTimestamp, utc_now


class ProfessionalIntake(Base):
    __tablename__ = "professional_intakes"
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    mode: Mapped[str] = mapped_column(String(20))
    client: Mapped[str] = mapped_column(String(180), default="")
    location: Mapped[str] = mapped_column(String(180), default="")
    objective: Mapped[str] = mapped_column(String(1500), default="")
    fingerprint: Mapped[str] = mapped_column(String(64))


class ProfessionalReading(Base):
    __tablename__ = "professional_readings"
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    revision: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSON)


class ProfessionalReview(Base):
    __tablename__ = "professional_reviews"
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    reader_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    finding_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    state: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(UtcTimestamp(), default=utc_now, onupdate=utc_now)


class ProfessionalSnapshot(Base):
    __tablename__ = "professional_snapshots"
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    reader_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    revision: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSON)
    updates: Mapped[list] = mapped_column(JSON, default=list)
    changed_at: Mapped[datetime] = mapped_column(UtcTimestamp(), default=utc_now)


class ProfessionalInvestigation(Base):
    __tablename__ = "professional_investigations"
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    reader_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    revision: Mapped[str] = mapped_column(String(64))
    scope: Mapped[str] = mapped_column(String(64))
    scans: Mapped[dict] = mapped_column(JSON)
    findings: Mapped[dict] = mapped_column(JSON)
    projection: Mapped[dict] = mapped_column(JSON, default=dict)
    updates: Mapped[list] = mapped_column(JSON, default=list)
    metrics: Mapped[list] = mapped_column(JSON, default=list)


class ProfessionalDraftBasis(Base):
    __tablename__ = "professional_draft_bases"
    draft_id: Mapped[str] = mapped_column(ForeignKey("drafts.id", ondelete="CASCADE"), primary_key=True)
    revision: Mapped[str] = mapped_column(String(64))

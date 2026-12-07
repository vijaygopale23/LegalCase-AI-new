from sqlalchemy import ForeignKey, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base


class InvestigationSource(Base):
    __tablename__ = "investigation_sources"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    source_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    revision: Mapped[str] = mapped_column(String(64))
    atoms: Mapped[list] = mapped_column(JSON)


class InvestigationFinding(Base):
    __tablename__ = "investigation_findings"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    claim_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    revision: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSON)


class InvestigationReview(Base):
    __tablename__ = "investigation_reviews"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    claim_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    revision: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(Text)
    note: Mapped[str] = mapped_column(Text, default="")
    clarification: Mapped[str] = mapped_column(Text, default="")
    origin: Mapped[dict] = mapped_column(JSON, default=dict)


class InvestigationAssistance(Base):
    __tablename__ = "investigation_assistance"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    revision: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSON)

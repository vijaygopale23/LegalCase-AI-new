from sqlalchemy import ForeignKey, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base


class ResolutionPreference(Base):
    __tablename__ = "resolution_preferences"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    remedy: Mapped[str] = mapped_column(String(40), default="")
    alternatives: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    amount: Mapped[str] = mapped_column(String(24), default="")
    justification: Mapped[str] = mapped_column(Text, default="")
    outcome: Mapped[str] = mapped_column(String(40), default="unresolved")
    outcome_note: Mapped[str] = mapped_column(Text, default="")


class ResolutionProgress(Base):
    __tablename__ = "resolution_progress"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    step_key: Mapped[str] = mapped_column(String(70), primary_key=True)
    status: Mapped[str] = mapped_column(String(20))
    remedy: Mapped[str] = mapped_column(String(40), default="")


class ResolutionPlan(Base):
    __tablename__ = "resolution_plans"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    revision: Mapped[str] = mapped_column(String(64))
    snapshot: Mapped[dict] = mapped_column(JSON)

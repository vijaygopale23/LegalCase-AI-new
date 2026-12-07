from datetime import datetime

from sqlalchemy import ForeignKey, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base, Record, UtcTimestamp, utc_now


class CitizenArtifact(Record, Base):
    __tablename__ = "citizen_artifacts"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    template: Mapped[str] = mapped_column(String(46))
    revision: Mapped[int] = mapped_column(default=1)
    approved: Mapped[bool] = mapped_column(default=False)
    state: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(UtcTimestamp(), default=utc_now, onupdate=utc_now)


class CaseDiffBaseline(Base):
    __tablename__ = "case_diff_baselines"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    revision: Mapped[str] = mapped_column(String(64))
    state: Mapped[dict] = mapped_column(JSON)


class CaseDiffEntry(Record, Base):
    __tablename__ = "case_diff_entries"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    reason: Mapped[str] = mapped_column(String(120))
    changes: Mapped[list] = mapped_column(JSON)

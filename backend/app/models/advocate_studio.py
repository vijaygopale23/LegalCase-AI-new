from datetime import datetime

from sqlalchemy import ForeignKey, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base, Record, UtcTimestamp, utc_now


class ResearchConversation(Record, Base):
    __tablename__ = "advocate_research_conversations"
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120), default="")
    updated_at: Mapped[datetime] = mapped_column(UtcTimestamp(), default=utc_now)


class ResearchTurn(Record, Base):
    __tablename__ = "advocate_research_turns"
    __table_args__ = (UniqueConstraint("conversation_id", "request_id"),)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("advocate_research_conversations.id", ondelete="CASCADE"), index=True)
    case_id: Mapped[str | None] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    request_id: Mapped[str] = mapped_column(String(36))
    mode: Mapped[str] = mapped_column(String(12))
    question: Mapped[str] = mapped_column(Text)
    scope: Mapped[dict] = mapped_column(JSON, default=dict)
    response: Mapped[dict] = mapped_column(JSON, default=dict)
    revision: Mapped[str] = mapped_column(String(64), default="")


class SavedResearch(Record, Base):
    __tablename__ = "advocate_saved_research"
    __table_args__ = (UniqueConstraint("case_id", "reader_id", "origin", "selection"),)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    reader_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    origin: Mapped[str] = mapped_column(String(36))
    selection: Mapped[str] = mapped_column(String(80))
    scope: Mapped[dict] = mapped_column(JSON)
    revision: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSON)
    reviews: Mapped[list] = mapped_column(JSON, default=list)


class StudioDraft(Base):
    __tablename__ = "advocate_studio_drafts"
    draft_id: Mapped[str] = mapped_column(ForeignKey("drafts.id", ondelete="CASCADE"), primary_key=True)
    request_id: Mapped[str] = mapped_column(String(36), unique=True)
    request_hash: Mapped[str] = mapped_column(String(64))
    scope: Mapped[dict] = mapped_column(JSON, default=dict)
    details: Mapped[dict] = mapped_column(JSON)

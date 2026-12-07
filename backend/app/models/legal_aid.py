from datetime import datetime

from sqlalchemy import ForeignKey, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base, Record, UtcTimestamp, utc_now


class AidConversation(Record, Base):
    __tablename__ = "aid_conversations"

    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120), default="New conversation")
    language: Mapped[str] = mapped_column(String(10), default="auto")
    updated_at: Mapped[datetime] = mapped_column(UtcTimestamp(), default=utc_now)
    case_id: Mapped[str | None] = mapped_column(ForeignKey("cases.id", ondelete="SET NULL"))


class AidExchange(Record, Base):
    __tablename__ = "aid_exchanges"
    __table_args__ = (UniqueConstraint("conversation_id", "request_id"),)

    conversation_id: Mapped[str] = mapped_column(ForeignKey("aid_conversations.id", ondelete="CASCADE"), index=True)
    request_id: Mapped[str] = mapped_column(String(36))
    question: Mapped[str] = mapped_column(Text)
    fictional: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    attempt: Mapped[str] = mapped_column(String(36))
    response: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(UtcTimestamp(), default=utc_now)

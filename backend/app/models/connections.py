from datetime import datetime

from sqlalchemy import ForeignKey, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base, Record, UtcTimestamp


class ConnectionRequest(Base):
    __tablename__ = "connection_requests"

    invitation_id: Mapped[str] = mapped_column(ForeignKey("invitations.id", ondelete="CASCADE"), primary_key=True)
    recipient_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(140))
    category: Mapped[str] = mapped_column(String(60))
    identity: Mapped[str] = mapped_column(String(120), default="")
    purpose: Mapped[str] = mapped_column(String(120))
    introduction: Mapped[str] = mapped_column(Text, default="")


class ThreadRead(Base):
    __tablename__ = "connection_thread_reads"

    invitation_id: Mapped[str] = mapped_column(ForeignKey("invitations.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    read_at: Mapped[datetime] = mapped_column(UtcTimestamp())


class MessageAttachment(Base):
    __tablename__ = "connection_message_attachments"

    message_id: Mapped[str] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))


class ProfessionalObservation(Record, Base):
    __tablename__ = "connection_observations"

    invitation_id: Mapped[str] = mapped_column(ForeignKey("invitations.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    body: Mapped[str] = mapped_column(Text)
    correction: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(String(20), default="shared")


class SharedDraftInputs(Base):
    __tablename__ = "connection_draft_inputs"

    draft_id: Mapped[str] = mapped_column(ForeignKey("drafts.id", ondelete="CASCADE"), primary_key=True)
    document_ids: Mapped[list] = mapped_column(JSON)
    scope_version: Mapped[int] = mapped_column(default=0)


class ConversationSubmission(Base):
    __tablename__ = "conversation_submissions"
    __table_args__ = (UniqueConstraint("invitation_id", "sender_id", "client_id"),)

    message_id: Mapped[str] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True)
    invitation_id: Mapped[str] = mapped_column(ForeignKey("invitations.id", ondelete="CASCADE"))
    sender_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    client_id: Mapped[str] = mapped_column(String(36))
    fingerprint: Mapped[str] = mapped_column(String(64))


class ConversationFile(Record, Base):
    __tablename__ = "conversation_files"

    message_id: Mapped[str] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), unique=True)
    name: Mapped[str] = mapped_column(String(180))
    mime_type: Mapped[str] = mapped_column(String(100))
    byte_size: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(String(32), unique=True)
    document_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id", ondelete="SET NULL"))


class EvidenceChecklist(Base):
    __tablename__ = "connection_evidence_checklists"

    request_id: Mapped[str] = mapped_column(ForeignKey("evidence_requests.id", ondelete="CASCADE"), primary_key=True)
    details: Mapped[dict] = mapped_column(JSON)
    items: Mapped[list] = mapped_column(JSON)

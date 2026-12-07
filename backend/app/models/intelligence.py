from sqlalchemy import JSON, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base, Record


class DocumentExtraction(Base):
    __tablename__ = "document_extractions"

    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    evidence_kind: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(40))
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    decoder_key: Mapped[str | None] = mapped_column(String(64))
    decoder_result: Mapped[dict | None] = mapped_column(JSON)


class DocumentPassage(Record, Base):
    __tablename__ = "document_passages"
    __table_args__ = (UniqueConstraint("document_id", "kind", "position"),)

    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    position: Mapped[int]
    method: Mapped[str] = mapped_column(String(10))
    text: Mapped[str] = mapped_column(Text)


class FileDeletion(Base):
    __tablename__ = "file_deletions"

    storage_key: Mapped[str] = mapped_column(String(255), primary_key=True)


class CaseIntelligence(Base):
    __tablename__ = "case_intelligence"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    intake: Mapped[str | None] = mapped_column(Text)
    scope: Mapped[str | None] = mapped_column(String(40))
    missing_information: Mapped[list] = mapped_column(JSON, default=list)
    facts: Mapped[list] = mapped_column(JSON, default=list)
    facts_key: Mapped[str] = mapped_column(String(64), default="")
    report_key: Mapped[str | None] = mapped_column(String(64))
    report: Mapped[dict | None] = mapped_column(JSON)


class AssistantTurn(Base):
    __tablename__ = "assistant_turns"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    question_key: Mapped[str] = mapped_column(String(40), primary_key=True)
    answer_id: Mapped[str] = mapped_column(ForeignKey("interview_answers.id", ondelete="CASCADE"), unique=True)


class CasePreparation(Base):
    __tablename__ = "case_preparations"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    location: Mapped[str] = mapped_column(Text, default="")
    outcome: Mapped[str] = mapped_column(Text, default="")
    request_key: Mapped[str] = mapped_column(String(64), default="")
    source_key: Mapped[str] = mapped_column(String(64), default="")
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    assistance_key: Mapped[str | None] = mapped_column(String(64))
    assistance: Mapped[dict | None] = mapped_column(JSON)


class EvidenceReview(Base):
    __tablename__ = "evidence_reviews"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    evidence_kind: Mapped[str] = mapped_column(String(40), primary_key=True)
    status: Mapped[str] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(Text, default="")
    source_key: Mapped[str] = mapped_column(String(64))


class DocumentReading(Base):
    __tablename__ = "document_readings"

    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True)
    source_key: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSON)
    reviewed_key: Mapped[str | None] = mapped_column(String(64))
    review: Mapped[str | None] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(Text, default="")


class SkippedClarification(Base):
    __tablename__ = "skipped_clarifications"

    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), primary_key=True)
    question_key: Mapped[str] = mapped_column(String(40), primary_key=True)

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

EvidenceKind = Literal["agreement", "payment", "statement", "communication", "handover", "deductions", "other"]


class DocumentSummary(BaseModel):
    id: str
    original_name: str
    mime_type: str
    byte_size: int
    created_at: datetime
    evidence_kind: str
    status: str
    warnings: list[str]


class PassageView(BaseModel):
    id: str
    kind: str
    position: int
    method: str
    text: str


class DocumentDetail(DocumentSummary):
    passages: list[PassageView]
    can_use_gemini: bool


class DecoderFinding(BaseModel):
    kind: Literal["clause", "date", "amount", "obligation", "issue"]
    reference_id: str
    quote: str = Field(min_length=5, max_length=260)
    explanation: str = Field(min_length=5, max_length=320)


class DecoderOutput(BaseModel):
    summary: str = Field(min_length=8, max_length=500)
    findings: list[DecoderFinding] = Field(max_length=14)


class DecoderResult(DecoderOutput):
    mode: Literal["local", "gemini"]
    notice: str = ""
    cached: bool = False

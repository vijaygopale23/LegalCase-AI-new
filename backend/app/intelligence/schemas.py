from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl, StringConstraints
from typing_extensions import Annotated

from ..legal.retrieval import Mode
from ..schemas import Input

Scope = Literal["maharashtra_rental", "clarify", "unsupported", "urgent"]
FactKind = Literal["party", "location", "date", "amount", "claim", "legal_issue", "event"]
EvidenceStatus = Literal["available", "missing", "disputed", "unreviewed"]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2200)]


class StartIntake(Input):
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=12, max_length=10000)]
    request_id: UUID


class AnswerInput(Input):
    question_key: Annotated[str, StringConstraints(min_length=1, max_length=40)]
    answer: ShortText


class AnalysisInput(Input):
    fictional_for_gemini: bool = False


class Question(BaseModel):
    key: str
    text: str


class Turn(Question):
    answer: str
    answer_id: str


class Fact(BaseModel):
    kind: FactKind
    value: str = Field(min_length=1, max_length=300)
    source_id: str
    quote: str = Field(min_length=1, max_length=300)
    review_status: Literal["reported", "alleged"] = "reported"


class EvidenceReference(BaseModel):
    id: str
    label: str
    source_type: Literal["document", "interview"]


class ChecklistItem(BaseModel):
    key: str
    title: str
    detail: str
    status: EvidenceStatus
    references: list[EvidenceReference]
    note: str = ""
    reviewed: bool = False


class EvidenceInput(Input):
    status: EvidenceStatus
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""


class Citation(BaseModel):
    passage_id: str
    act: str
    section: str
    page: int
    jurisdiction: str
    version: str
    source_url: HttpUrl
    pdf_url: HttpUrl
    quote: str


class ProposedCitation(BaseModel):
    passage_id: str
    quote: str | None = Field(default=None, min_length=20, max_length=280)


class ProposedPoint(BaseModel):
    title: str = Field(min_length=3, max_length=90)
    text: str = Field(min_length=10, max_length=520)
    citations: list[ProposedCitation] = Field(min_length=1, max_length=2)


class GeneratedReport(BaseModel):
    insufficient: bool
    facts: list[Fact] = Field(max_length=15)
    explanation: list[ProposedPoint] = Field(max_length=4)
    roadmap: list[ProposedPoint] = Field(max_length=4)


class Point(BaseModel):
    title: str
    text: str
    citations: list[Citation] = Field(default_factory=list)


class Report(BaseModel):
    status: Literal["ready", "support_only", "insufficient"]
    message: str
    mode: Mode = "unavailable"
    model: str | None = None
    explanation: list[Point] = Field(default_factory=list)
    roadmap: list[Point] = Field(default_factory=list)
    sources: list[Citation] = Field(default_factory=list)
    cached: bool = False


class DocumentReference(BaseModel):
    id: str
    name: str
    kind: str
    extraction_status: str


class CaseWorkspace(BaseModel):
    case_id: str
    description: str
    scope: Scope
    guidance: str
    interview: list[Turn]
    next_question: Question | None
    missing_information: list[Question]
    facts: list[Fact]
    documents: list[DocumentReference]
    evidence: list[ChecklistItem]
    roadmap: list[Point]
    report: Report | None
    report_stale: bool

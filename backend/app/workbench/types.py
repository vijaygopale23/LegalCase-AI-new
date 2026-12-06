from typing import Literal

from pydantic import BaseModel, Field

from ..intelligence.schemas import Citation, Question

ClaimState = Literal["alleged", "unreviewed", "reviewed", "disputed"]
ConflictState = Literal["unresolved", "confirmed", "dismissed"]


class Source(BaseModel):
    id: str
    kind: Literal["document", "interview", "case", "legal"]
    title: str
    quote: str
    document_id: str | None = None
    passage_id: str | None = None
    locator: str | None = None
    url: str | None = None


class Statement(BaseModel):
    id: str
    party: str
    entity: str
    event: str
    attribute: str
    value: str
    normalized: str | None = None
    precision: str | None = None
    source: Source
    status: ClaimState = "unreviewed"
    correction: str = ""
    note: str = ""


class Conflict(BaseModel):
    id: str
    first: Statement
    second: Statement
    explanation: str
    method: Literal["rules", "gemini"]
    status: ConflictState = "unresolved"
    note: str = ""


class Event(BaseModel):
    id: str
    date: str
    precision: str
    description: str
    party: str
    status: ClaimState
    source: Source


class Gap(BaseModel):
    key: str
    title: str
    status: Literal["missing", "unreviewed", "disputed", "incomplete", "unresolved", "available"]
    suggestion: str
    sources: list[Source] = Field(default_factory=list)
    importance: float = 0.5


class RankedQuestion(Question):
    relevance: float
    gap: float
    urgency: float
    contradiction: float
    score: float


class MatrixRow(BaseModel):
    claim: Statement
    supporting: list[Source]
    conflicting: list[Source]
    missing: list[str]
    status: ClaimState


class Node(BaseModel):
    id: str
    kind: str
    label: str
    status: str
    sources: list[Source]
    x: float
    y: float


class Edge(BaseModel):
    id: str
    source: str
    target: str
    kind: str
    references: list[Source]


class Workbench(BaseModel):
    case_id: str
    background: str
    scope: str
    mode: Literal["local", "local_and_gemini"] = "local"
    notice: str = ""
    summary: str = ""
    parties: list[str]
    documents: list[Source]
    claims: list[Statement]
    events: list[Event]
    conflicts: list[Conflict]
    gaps: list[Gap]
    questions: list[RankedQuestion]
    matrix: list[MatrixRow]
    nodes: list[Node]
    edges: list[Edge]
    legal: list[Citation]


class SemanticComparison(BaseModel):
    index: int
    relation: Literal["possible_conflict", "compatible", "unclear"]


class SemanticAnalysis(BaseModel):
    comparisons: list[SemanticComparison] = Field(max_length=12)
    focus_indices: list[int] = Field(max_length=8)

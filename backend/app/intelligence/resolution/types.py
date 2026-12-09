from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from ...workbench.types import Source

State = Literal["pending", "in_progress", "completed", "not_applicable"]
Outcome = Literal["unresolved", "settlement", "repair", "replacement", "refund", "partial", "other"]


class Citation(BaseModel):
    id: str
    title: str
    section: str
    publisher: str
    jurisdiction: str
    version: str
    effective_on: date | None = None
    retrieved_on: date | None = None
    link: str
    page: int | None = None
    kind: Literal["legislation", "rules", "guidance"]
    excerpt: str


class Right(BaseModel):
    heading: str
    meaning: str
    relevance: str
    conditions: str
    applicability: Literal["potential", "unconfirmed"]
    sources: list[Citation]


class ResolutionOption(BaseModel):
    key: str
    label: str
    rationale: str
    conditions: str
    evidence: list[str]
    limitations: str
    review: str
    monetary: bool = False
    sources: list[Citation] = Field(default_factory=list)


class Authority(BaseModel):
    key: str
    title: str
    handles: str
    relevance: str
    jurisdiction: str
    website: str
    contact: str = ""
    instructions_link: str = ""
    instructions: list[str]
    documents: list[str] = Field(default_factory=list)
    fee: str = ""
    deadline: str = ""
    limitations: str
    sources: list[Citation] = Field(default_factory=list)


class Route(BaseModel):
    title: str
    purpose: str
    before: str
    authority: str
    requirement: str
    escalation: str
    limitations: str
    sources: list[Citation] = Field(default_factory=list)


class Action(BaseModel):
    target: Literal["documents", "preparation", "evidence", "drafts-report", "legal-aid", "authority", "step", "resolution-record", "emergency"]
    label: str
    key: str = ""


class Task(BaseModel):
    key: str
    title: str
    status: State = "pending"
    automatic: bool = False
    sources: list[Source] = Field(default_factory=list)
    action: Action | None = None


class Step(BaseModel):
    key: str
    title: str
    purpose: str
    instructions: list[str]
    documents: list[str] = Field(default_factory=list)
    output: str
    prerequisite: str = ""
    suggested_period: str = ""
    deadline: str = ""
    status: State = "pending"
    automatic: bool = False
    tasks: list[Task] = Field(default_factory=list)
    evidence: list[Source] = Field(default_factory=list)
    sources: list[Citation] = Field(default_factory=list)
    message: str = ""
    action: Action | None = None
    related_action: Action | None = None


class Preference(BaseModel):
    remedy: str = ""
    alternatives: list[str] = Field(default_factory=list)
    amount: str = ""
    justification: str = ""
    outcome: Outcome = "unresolved"
    outcome_note: str = ""
    archived: bool = False


class NextAction(BaseModel):
    title: str
    reason: str
    action: Action
    priority: Literal["urgent", "ordinary"] = "ordinary"


class Workspace(BaseModel):
    rights: list[Right]
    coverage: str
    options: list[ResolutionOption]
    preference: Preference
    pathway: list[Route]
    steps: list[Step]
    authorities: list[Authority]
    immediate: NextAction
    completed: int
    total: int

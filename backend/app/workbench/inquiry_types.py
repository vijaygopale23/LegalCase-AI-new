from pydantic import BaseModel, Field

from ..intelligence.investigation.types import Discrepancy, Finding, Gap, TimelineEvent
from ..intelligence.resolution.types import Citation
from .professional import ReviewState
from .types import Source


class ReviewTarget(BaseModel):
    id: str
    basis: str
    original: str
    sources: list[Source]
    review: ReviewState | None = None


class ClaimRecord(Finding):
    character: str
    issue_ids: list[str] = Field(default_factory=list)
    professional: ReviewTarget


class Comparison(Discrepancy):
    significance: str
    professional: ReviewTarget


class Event(TimelineEvent):
    id: str
    category: str
    professional: ReviewTarget | None = None


class CourtFinding(BaseModel):
    key: str
    label: str
    value: str
    status: str
    source: Source
    professional: ReviewTarget


class Requirement(BaseModel):
    topic: str
    heading: str
    explanation: str
    requirement: str
    assessment: str
    sources: list[Citation]
    claims: list[str] = Field(default_factory=list)
    support: list[Source] = Field(default_factory=list)
    conflict: list[Source] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)


class Issue(BaseModel):
    id: str
    question: str
    character: str
    claim_ids: list[str]
    supporting: list[Source]
    opposing: list[Source]
    requirements: list[Requirement]
    missing: list[str]
    assessment: str


class Argument(BaseModel):
    issue_id: str
    finding_id: str
    proposition: str
    party: str
    character: str
    supporting: list[Source]
    opposing: list[Source]
    qualifying: list[Source] = Field(default_factory=list)
    limitations: str
    missing: list[str]
    assessment: str
    alternative: str
    investigation: str


class Precedent(BaseModel):
    title: str
    citation: str
    court: str
    date: str
    legal_issue: str
    facts: str
    principle: str
    reasoning: str
    decision: str
    similarity: str
    difference: str
    relevance: str
    limitations: str
    sources: list[Source]


class Strategy(BaseModel):
    title: str
    objective: str
    weakness: str
    step: str
    issue_id: str
    sources: list[Source]
    law: list[Citation]


class Node(BaseModel):
    id: str
    kind: str
    label: str
    description: str
    status: str = ""
    sources: list[Source] = Field(default_factory=list)
    href: str = ""


class Edge(BaseModel):
    source: str
    target: str
    kind: str
    explanation: str
    sources: list[Source] = Field(default_factory=list)


class Branch(BaseModel):
    id: str
    label: str
    children: list[str]


class Graph(BaseModel):
    root: str
    branches: list[Branch]
    nodes: list[Node]
    edges: list[Edge]


class Inquiry(BaseModel):
    title: str
    shared: bool
    summary: str = ""
    findings: list[ClaimRecord] = Field(default_factory=list)
    comparisons: list[Comparison] = Field(default_factory=list)
    events: list[Event] = Field(default_factory=list)
    gaps: list[Gap] = Field(default_factory=list)
    issues: list[Issue] = Field(default_factory=list)
    arguments: list[Argument] = Field(default_factory=list)
    procedure: list[dict] = Field(default_factory=list)
    precedents: list[Precedent] = Field(default_factory=list)
    strategies: list[Strategy] = Field(default_factory=list)
    judgment: dict[str, list[CourtFinding]] = Field(default_factory=dict)
    graph: Graph | None = None
    prior_reviews: list[ReviewState] = Field(default_factory=list)
    changes: list[dict] = Field(default_factory=list)
    stale_drafts: list[dict] = Field(default_factory=list)
    coverage: str = ""
    notice: str = ""
    revision: str = ""

    def review_targets(self) -> list[ReviewTarget]:
        targets = [item.professional for item in (*self.findings, *self.comparisons, *self.events)]
        targets.extend(item.professional for group in self.judgment.values() for item in group)
        return [item for item in targets if item]

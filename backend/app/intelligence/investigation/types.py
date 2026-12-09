from typing import Literal

from pydantic import BaseModel, Field

from ...workbench.types import Source

Status = Literal["supported", "partially_supported", "conflicting", "unverified", "needs_clarification"]
DateStatus = Literal["reported", "document-supported", "approximate", "disputed", "unknown"]


class Atom(BaseModel):
    entity: str
    subject: str
    party: str
    event: str
    attribute: str
    value: str
    normalized: str | None = None
    qualifier: str = ""
    reference: str = ""
    source: Source
    record: str = ""
    approximate: bool = False
    reading_needs_review: bool = False


class Claim(BaseModel):
    id: str
    description: str
    atom: Atom
    sources: list[Source]


class EvidenceLink(BaseModel):
    claim_id: str = ""
    statement: str
    sources: list[Source]


class Finding(BaseModel):
    claim: Claim
    status: Status
    supports: list[EvidenceLink] = Field(default_factory=list)
    conflicts: list[EvidenceLink] = Field(default_factory=list)
    qualifying: list[EvidenceLink] = Field(default_factory=list)
    explanation: str
    action: str = ""
    revision: str = ""
    review: Literal["unreviewed", "reviewed", "reconsider"] = "unreviewed"
    review_note: str = ""
    clarification: str = ""


class Discrepancy(BaseModel):
    id: str
    title: str
    kind: Literal["direct_conflict", "unresolved_discrepancy"]
    comparison_type: Literal["numeric", "date", "direct", "scope", "ambiguity"] = "ambiguity"
    first: EvidenceLink
    second: EvidenceLink
    reason: str
    action: str
    assistance: str = ""


class TimelineEvent(BaseModel):
    title: str
    date: str
    sort_date: str = ""
    description: str
    parties: list[str]
    sources: list[Source]
    status: DateStatus


class Gap(BaseModel):
    title: str
    issue: str
    reason: str
    priority: Literal["Important", "Recommended"]
    action: str
    target: Literal["documents", "preparation"]
    claim_id: str | None = None
    sources: list[Source] = Field(default_factory=list)
    could_be_questioned: str = ""


class Investigation(BaseModel):
    findings: list[Finding]
    counts: dict[Status, int]
    discrepancies: list[Discrepancy]
    timeline: list[TimelineEvent]
    gaps: list[Gap]
    notice: str = ""
    assistance_notice: str = ""
    can_use_gemini: bool = False
    previous_reviews: list[str] = Field(default_factory=list)

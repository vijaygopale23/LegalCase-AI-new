import re
from typing import Annotated

from fastapi import APIRouter, HTTPException, Request
from pydantic import StringConstraints

from ..intelligence.grounding import generate_report, support_report
from ..intelligence.interview import OUTSIDE, RENTAL, UNRELATED, URGENT
from ..intelligence.provider import GenerationUnavailable
from ..intelligence.schemas import Report
from ..legal.retrieval import SearchResult
from ..models import Role
from ..schemas import Input
from .cases import CaseUser

router = APIRouter(tags=["Legal research"])
TOPICS = (
    (r"\b(regist\w*|agreement|licen[cs]e)\b", "Maharashtra rental agreement registration and scope", {"55"}),
    (r"\b(receipt\w*|payment|acknowledg\w*)\b", "Maharashtra rental deposit payment receipts", {"31"}),
    (r"\b(deposit|deduct\w*|refund\w*)\b", "Maharashtra rental deposit and lawful charges", {"56"}),
    (r"\b(court|jurisdiction|forum)\b", "Maharashtra Rent Control Act jurisdiction and applicability", {"33"}),
    (r"\b(water|electricity|services|supply)\b", "Maharashtra landlord essential services", {"29"}),
)


class ResearchInput(Input):
    query: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=1000)]
    explain: bool = False


@router.post("/research")
def search(payload: ResearchInput, user: CaseUser, request: Request) -> Report:
    if user.role != Role.ADVOCATE:
        raise HTTPException(403, "The research workspace is available to advocates.")
    query = payload.query
    topics = [(label, sections) for pattern, label, sections in TOPICS if re.search(pattern, query, re.I)]
    if URGENT.search(query):
        return support_report("urgent", SearchResult())
    if OUTSIDE.search(query) or UNRELATED.search(query) or not (
        topics and RENTAL.search(query)
    ):
        return support_report("unsupported", SearchResult(), "The current corpus cannot support this question. It covers selected Maharashtra rental provisions.")
    service = request.app.state
    # The original typed query stays local. Gemini receives allowlisted topic labels and public law only.
    labels = "; ".join(label for label, _ in topics)
    retrieval = service.retrieval.search(query + " " + labels)
    requested = set().union(*(sections for _, sections in topics))
    hits = tuple(item for item in retrieval.passages if item.source_key == "mh-rent" and item.section in requested)
    selected = SearchResult(hits, retrieval.mode, retrieval.version)
    if not hits:
        return support_report("unsupported", selected, "No relevant official passages were found. The assistant cannot give a reliable explanation.")
    if not payload.explain or service.settings.environment == "production":
        return support_report("maharashtra_rental", selected, "Review the official passages for applicability. The corpus does not establish case-specific rights, remedies, or deadlines.")
    try:
        report, _ = generate_report(service.gemini, {"intake": "Public research topic: " + labels}, selected)
    except GenerationUnavailable as error:
        return support_report("maharashtra_rental", selected, str(error))
    return report

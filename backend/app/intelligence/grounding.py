import re

from ..documents.decoder import normalized_text
from ..legal.retrieval import SearchResult
from ..legal.sources import Passage
from .interview import scope_guidance
from .provider import Gemini, GenerationUnavailable
from .schemas import Citation, Fact, GeneratedReport, Point, Report

PROMPT_VERSION = 3
NUMBERED_SECTION = re.compile(r"\b(?:section|sec\.)\s*(\d{1,3}[A-Z]?)\b", re.I)


def citation(passage: Passage, quote: str) -> Citation:
    return Citation(
        passage_id=passage.id, act=passage.act, section=passage.section, page=passage.page,
        jurisdiction=passage.jurisdiction, version=passage.version, source_url=passage.source_url,
        pdf_url=passage.pdf_url, quote=quote,
    )


def source_previews(search: SearchResult) -> list[Citation]:
    return [citation(item, item.text[:220].rsplit(" ", 1)[0]) for item in search.passages[:5]]


def verified_points(points, passages: dict[str, Passage]) -> list[Point]:
    verified = []
    for point in points:
        citations = []
        for reference in point.citations:
            passage = passages.get(reference.passage_id)
            quote = normalized_text(reference.quote or (passage.text if passage else ""))
            if not passage or len(quote.split()) < 5 or quote not in normalized_text(passage.text):
                raise GenerationUnavailable("The citation could not be checked against a retrieved official passage.")
            citations.append(citation(passage, quote))
        mentioned = {section.upper() for section in NUMBERED_SECTION.findall(point.title + " " + point.text)}
        if not mentioned.issubset({item.section.upper() for item in citations}):
            raise GenerationUnavailable("The generated explanation named a section that its citations did not support.")
        verified.append(Point(title=point.title, text=point.text, citations=citations))
    return verified


def validated_facts(proposals: list[Fact], records: dict[str, str]) -> list[Fact]:
    facts = []
    for fact in proposals:
        original = normalized_text(records.get(fact.source_id, ""))
        excerpt = normalized_text(fact.quote)
        if excerpt and excerpt in original and normalized_text(fact.value).casefold() in excerpt.casefold():
            status = "alleged" if fact.kind in ("claim", "event") else "reported"
            facts.append(fact.model_copy(update={"review_status": status}))
    return facts


def quote_catalog(search: SearchResult) -> dict[str, Passage]:
    excerpts = {}
    for passage in search.passages:
        words = normalized_text(passage.text).split()
        for offset in range(0, len(words), 32):
            start = max(0, offset - 6)
            quote = " ".join(words[start:offset + 32])
            if len(quote.split()) < 5:
                continue
            excerpt = passage.model_copy(update={"id": f"{passage.id}-q{offset // 32 + 1}", "text": quote})
            excerpts[f"S{len(excerpts) + 1}"] = excerpt
    return excerpts


def generate_report(gemini: Gemini, records: dict[str, str], search: SearchResult) -> tuple[Report, list[Fact]]:
    passages = quote_catalog(search)
    output = gemini.generate(
        "Explain educational Maharashtra rental-deposit information using only the supplied official passages. "
        "Each explanation and suggested legal step requires an ID from the provided official passages. "
        "For each citation set passage_id to its supplied S-number and omit quote. The server supplies the exact text. Avoid promises, invented rules about deposit limits or refund deadlines, "
        "and conclusions about which side is right. If sources do not address the reported issue, set insufficient=true. "
        "Only extract facts that appear in the case messages and use their message ID as source_id, a verbatim value and "
        "a directly copied quote. Return a few concise points and practical steps only if supported. Any source named "
        "in a point must be among that point's citations. No Markdown links. Only describe the reported question.",
        {"case_messages": records, "official_passages": [
            {"id": source_id, "act": item.act, "section": item.section, "text": item.text} for source_id, item in passages.items()
        ]}, GeneratedReport,
    )
    facts = validated_facts(output.facts, records)
    if output.insufficient or not output.explanation:
        return Report(
            status="insufficient", mode=search.mode, model=gemini.model, sources=source_previews(search),
            message="The retrieved statutes do not establish how the deposit dispute should be resolved. Ask a qualified adviser to review the agreement and facts.",
        ), facts
    return Report(
        status="ready", mode=search.mode, model=gemini.model, sources=source_previews(search),
        explanation=verified_points(output.explanation, passages),
        roadmap=verified_points(output.roadmap, passages),
        message="The quotations were checked against the retrieved texts. Verify which provisions apply with a qualified advocate.",
    ), facts


def support_report(scope, search: SearchResult, message: str = "") -> Report:
    return Report(
        status="support_only" if search.passages else "insufficient",
        message=message or scope_guidance(scope),
        mode=search.mode, sources=source_previews(search),
    )

from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi

from ...legal.retrieval import MiniLM, terms
from ..provider import fingerprint
from .types import Claim, EvidenceLink, Finding

COMPARABLE = {"amount", "agreed_amount", "date", "warranty", "onset", "refund_terms", "key_return",
              "obligation_amount", "obligation_window"}


def event_context(first: Claim, second: Claim, references: set[str]) -> bool:
    a, b = first.atom, second.atom
    if a.entity != b.entity or a.event != b.event:
        return False
    if a.qualifier != b.qualifier:
        return False
    if a.qualifier in ("separate payment", "unspecified deduction"):
        return False
    if a.reference and b.reference:
        return a.reference == b.reference
    return len(references) <= 1


def source_keys(claim: Claim) -> set[str]:
    return {item.document_id or item.id for item in claim.sources}


def independent(first: Claim, second: Claim) -> bool:
    return (any(item.document_id for item in first.sources + second.sources) and
            source_keys(first).isdisjoint(source_keys(second)))


def candidate_pool(claims: list[Claim]):
    groups = defaultdict(list)
    for claim in claims:
        groups[claim.atom.entity, claim.atom.event].append(claim)
    return groups


def dependencies(claim: Claim, group: list[Claim]) -> list[Claim]:
    references = {item.atom.reference for item in group if item.atom.attribute == claim.atom.attribute and item.atom.reference}
    attributes = {claim.atom.attribute}
    if claim.atom.attribute == "onset":
        attributes.add("fault")
    elif claim.atom.attribute in ("damage", "external_condition", "diagnostic_damage"):
        attributes.update(("damage", "external_condition", "diagnostic_damage"))
    return [item for item in group if item.id != claim.id and item.atom.attribute in attributes
            and event_context(claim, item, references) and independent(claim, item)]


@lru_cache(maxsize=4)
def encoder(directory: Path) -> MiniLM | None:
    if not all((directory / name).is_file() for name in ("tokenizer.json", "model_quint8_avx2.onnx")):
        return None
    try:
        return MiniLM(directory)
    except Exception:
        return None


def ranked_candidates(claim: Claim, candidates: list[Claim], directory: Path,
                      metrics: dict[str, int] | None = None) -> list[Claim]:
    if len(candidates) < 2:
        return candidates
    texts = [item.description + " " + item.atom.source.quote[:350] for item in candidates]
    query = claim.description + " " + claim.atom.source.quote[:350]
    lexical = BM25Okapi([terms(text) or ["record"] for text in texts]).get_scores(terms(query))
    scores = defaultdict(float)
    for position, index in enumerate(np.argsort(-lexical, kind="stable"), 1):
        scores[int(index)] += 1 / (60 + position)
    model = encoder(directory)
    if model is not None:
        try:
            if metrics is not None:
                metrics["local_model_calls"] += 1
            embeddings = model.encode([query, *texts])
            similarities = embeddings[1:] @ embeddings[0]
            for position, index in enumerate(np.argsort(-similarities, kind="stable"), 1):
                scores[int(index)] += 1 / (60 + position)
        except (RuntimeError, ValueError, OSError):
            pass
    return [candidates[index] for index in sorted(scores, key=lambda key: -scores[key])]


def compare(first: Claim, second: Claim) -> str:
    a, b = first.atom, second.atom
    if a.attribute == "onset" and b.attribute == "fault" and b.record in ("job", "diagnosis"):
        return "partial"
    if b.attribute != a.attribute or not a.normalized or not b.normalized:
        return ""
    if a.attribute == "damage":
        return ""
    if a.approximate or b.approximate:
        return "partial" if a.normalized == b.normalized else ""
    if a.attribute in ("amount", "agreed_amount", "obligation_amount") and a.normalized.partition(" ")[0] != b.normalized.partition(" ")[0]:
        return ""
    if a.attribute == "date" and a.event in ("service", "refund_request", "acknowledgement", "delivery_due") and not a.qualifier and a.normalized != b.normalized:
        return ""
    if a.attribute == "date" and any(len(value) != 10 for value in (a.normalized, b.normalized)):
        return "partial" if a.normalized == b.normalized else ""
    if a.attribute == "refund_terms" and (not a.normalized.startswith("handover:") or not b.normalized.startswith("handover:")):
        return ""
    if a.normalized == b.normalized:
        if b.source.document_id and b.record != "other" and a.party.casefold() != b.party.casefold():
            return "partial" if b.reading_needs_review else "support"
        return ""
    return "conflict" if a.attribute in COMPARABLE - {"onset"} else ""


def link(claim: Claim) -> EvidenceLink:
    return EvidenceLink(claim_id=claim.id, statement=claim.description, sources=claim.sources)


def verify(claim: Claim, candidates: list[Claim], directory: Path, metrics: dict[str, int] | None = None) -> Finding:
    categories = defaultdict(list)
    for item in candidates:
        categories[compare(claim, item)].append(item)

    def links(kind):
        return [link(item) for item in ranked_candidates(claim, categories[kind], directory, metrics)[:6]]

    support, partial, conflict = links("support"), links("partial"), links("conflict")
    a = claim.atom
    if a.attribute == "coverage":
        return Finding(claim=claim, status="needs_clarification",
                       explanation="The decision records a position. The applicable warranty terms and technical findings would be needed to assess any exclusion.",
                       action="Obtain the complete warranty terms and ask for the specific exclusion cited.")
    if a.attribute == "damage":
        diagnostics = [link(item) for item in candidates if item.atom.attribute == "diagnostic_damage"]
        if diagnostics:
            return Finding(claim=claim, status="unverified", qualifying=diagnostics[:6],
                           explanation="A technical record reports no damage within the examination described. It qualifies the damage allegation. The examination's scope, device identity and timing still require comparison.",
                           action="Check the signed diagnostic report and ask the provider to explain its position against those findings.")
        return Finding(claim=claim, status="unverified",
                       explanation="This source records a possible explanation or allegation. It does not establish that damage was present or caused the malfunction.",
                       action="Request the diagnostic findings and dated inspection photographs.")
    if a.attribute in ("diagnostic_damage", "diagnostic_cause"):
        return Finding(claim=claim, status="unverified",
                       explanation="The examiner recorded this observation or attribution. The available analysis does not independently establish the test result or its applicability beyond the recorded scope.",
                       action="Confirm the device identity, test method, examination date and limits.")
    if conflict:
        return Finding(claim=claim, status="conflicting", supports=support, conflicts=conflict,
                       explanation="Comparable records or accounts give different values for the same attribute. The sources do not establish which account is correct.",
                       action="Compare the original records and ask the sender to clarify the difference.")
    if support:
        message = ("The invoice or related record states the same warranty duration. Coverage and exclusions depend on the complete terms."
                   if a.attribute == "warranty" else "An independent source records the same specific detail. Review the original record and its context.")
        return Finding(claim=claim, status="supported", supports=support, explanation=message)
    if partial:
        message = ("The service record describes a reported fault. It does not establish how many days after purchase it began."
                   if a.attribute == "onset" else "A source records a related detail, but the full claim or exact date remains uncertain.")
        return Finding(claim=claim, status="partially_supported", supports=partial, explanation=message,
                       action="Find a dated record covering the detail that remains uncertain.")
    if a.attribute == "date" and (not a.normalized or a.approximate):
        return Finding(claim=claim, status="needs_clarification", explanation="This date is approximate, ambiguous or given as a range.",
                       action="Check the dated original or clarify the date in Preparation.")
    return Finding(claim=claim, status="unverified", explanation="The source records this account. There is no independent record matching this specific detail in the current case.",
                   action="Upload a matching record or clarify what is known.")


def revision(claim: Claim, candidates: list[Claim]) -> str:
    details = lambda item: item.model_dump(mode="json")
    return fingerprint(5, details(claim), [details(item) for item in sorted(candidates, key=lambda row: row.id)])

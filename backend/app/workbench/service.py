from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from ..access import access_for
from ..intelligence.case_analysis import context_for
from ..intelligence.grounding import source_previews
from ..intelligence.interview import scope_guidance
from ..intelligence.provider import Gemini, GenerationUnavailable, fingerprint
from ..models import Case, User
from ..models.workspace import WorkbenchCache, WorkbenchReview
from .contradictions import comparable, detect, make_conflict
from .extract import correction_fields
from .gaps import identify, matrix_for
from .graph import build_graph
from .inputs import load_material, material_scope
from .questions import ranked_case_questions
from .types import Event, SemanticAnalysis, Source, Statement, Workbench

WORKBENCH_VERSION = 2
RENTAL_SEARCH = "Maharashtra rental agreement deposit payment receipt registration key handover refund deductions official statute"


def apply_claim_reviews(claims: list[Statement], reviews: dict[str, WorkbenchReview]) -> list[Statement]:
    for index, claim in enumerate(claims):
        review = reviews.get(claim.id)
        if review and review.state in ("reviewed", "disputed", "unreviewed"):
            changes = correction_fields(claim, review.correction) if review.correction else {}
            claims[index] = claim.model_copy(update=changes | {
                "status": review.state, "note": review.note, "correction": review.correction,
            })
    return claims


def timeline(claims, conflicts):
    disputed = {claim.id for item in conflicts if item.status != "dismissed" for claim in (item.first, item.second)}
    dates = [claim for claim in claims if claim.attribute == "date"]
    return [
        Event(id=claim.id, date=claim.value, precision=claim.precision or "uncertain",
              description=claim.source.quote if claim.event == "reported statement" else claim.event.title(),
              party=claim.party,
              status="disputed" if claim.id in disputed else claim.status, source=claim.source)
        for claim in sorted(dates, key=lambda item: (item.normalized is None, item.normalized or "", item.id))
    ]


def current_state(db: Session, case: Case, user: User, retrieval, settings, *,
                  assistance: dict | None = None) -> tuple[WorkbenchCache, Workbench]:
    access = access_for(db, case, user)
    context = context_for(db, case, rank_questions=False, include_description=access.owner, include_turns=access.interview)
    description = context.description if access.owner else case.description if access.description else ""
    turns = context.turns if access.interview else []
    material = load_material(db, case, access, description, turns)
    scope = material_scope(material, description, turns)
    rental = scope == "maharashtra_rental"

    from ..legal.retrieval import SearchResult

    official = retrieval.search(RENTAL_SEARCH) if rental else SearchResult()
    review_rows = list(db.scalars(select(WorkbenchReview).where(
        WorkbenchReview.case_id == case.id, WorkbenchReview.reviewer_id == user.id,
    ).order_by(WorkbenchReview.item_id)))
    reviews = {entry.item_id: entry for entry in review_rows}

    evidence_states = {}
    if access.owner:
        from ..intelligence.case_analysis import case_documents, evidence_inventory

        evidence_states = {item.key: item.status for item in evidence_inventory(
            db, case.id, scope, case_documents(db, case.id), turns, description,
        ) if item.reviewed or item.status == "disputed"}
    basis = fingerprint(
        WORKBENCH_VERSION, scope, description, official.version, official.mode, settings.question_weights,
        access.summary, access.evidence, access.timeline,
        [(item.model_dump(mode="json"), kind) for item, kind in material.sources],
        {key: [item.id for item in items] for key, items in material.documents.items()},
        evidence_states, sorted(material.fictional),
    )
    key = fingerprint(basis, settings.gemini_model, [(entry.item_id, entry.state, entry.note, entry.correction) for entry in review_rows])
    row = db.get(WorkbenchCache, (case.id, user.id))
    aid_key = fingerprint(basis, settings.gemini_model)
    if row and row.source_key == key and assistance is None:
        return row, Workbench.model_validate(row.snapshot)
    if not row:
        db.execute(insert(WorkbenchCache).values(case_id=case.id, reader_id=user.id, snapshot={}, source_key=key)
                   .on_conflict_do_nothing())
        row = db.get(WorkbenchCache, (case.id, user.id))
    if row.assistance_key != aid_key:
        row.assistance = None
        row.assistance_key = None
    if assistance is not None:
        row.assistance_key, row.assistance = aid_key, assistance
    parties, extracted = material.statements(rental)
    claims = apply_claim_reviews(extracted, reviews)
    findings = {item.id: item for item in detect(claims)}
    claim_by_id = {item.id: item for item in claims}
    enhanced = row.assistance or {}
    for first_id, second_id in enhanced.get("pairs", ()):
        first, second = claim_by_id.get(first_id), claim_by_id.get(second_id)
        originals = enhanced.get("values", {})
        if first and second and first.value == originals.get(first_id) and second.value == originals.get(second_id):
            finding = make_conflict(first, second, "gemini")
            findings.setdefault(finding.id, finding)
    conflicts = []
    for finding in findings.values():
        review = reviews.get(finding.id)
        conflicts.append(finding.model_copy(update={"status": review.state, "note": review.note})
                         if review and review.state in ("unresolved", "confirmed", "dismissed") else finding)

    gaps = identify(material.documents, claims, conflicts, rental, evidence_states)
    ranked = ranked_case_questions(description, turns, scope, gaps, conflicts, settings.question_weights)
    matrix = matrix_for(claims, conflicts, gaps)
    citations = source_previews(official)
    legal = [Source(id=item.passage_id, kind="legal", title=item.act,
                    quote=item.quote, locator=f"Section {item.section}, PDF page {item.page}",
                    url=f"{item.pdf_url}#page={item.page}") for item in citations]
    nodes, edges = build_graph(matrix, legal, [item for items in material.documents.values() for item in items])
    themes = list(dict.fromkeys(item.event for item in claims if item.event != "reported statement"))
    summary = ("The supplied material addresses " + ", ".join(themes) + ".") if themes else (
        "The case file contains reported material awaiting review." if claims else "Add case details or a document to build the analysis."
    )
    highlight = [claim_by_id[key] for key in enhanced.get("focus", ()) if key in claim_by_id]
    if highlight:
        summary += " Gemini highlighted these source-linked details: " + "; ".join(
            f"{item.event} ({item.value[:100]})" for item in highlight[:4]
        ) + "."
    notice = (scope_guidance(scope) if not rental or citations else "The official corpus is unavailable for this matter.")
    if material.truncated or len(claims) >= 240:
        notice += " The analysis uses up to 400 passages and 240 extracted claims."
    value = Workbench(
        case_id=case.id, background=description, scope=scope, notice=notice, summary=summary,
        mode="local_and_gemini" if enhanced else "local", parties=parties,
        documents=[item.model_copy(update={"quote": item.quote[:500]}) for items in material.documents.values() for item in items if item.document_id],
        claims=claims, events=timeline(claims, conflicts), conflicts=conflicts, gaps=gaps, questions=ranked,
        matrix=matrix, nodes=nodes, edges=edges, legal=citations,
    )
    if not access.summary:
        value = value.model_copy(update={"summary": "The citizen has not shared a case summary.", "parties": []})
    if not access.evidence:
        value = value.model_copy(update={"claims": [], "conflicts": [], "gaps": [], "questions": [], "matrix": [],
                                         "nodes": [], "edges": [], "legal": [], "scope": "other", "mode": "local",
                                         "notice": "Evidence analysis is outside the current sharing permissions."})
    if not access.timeline:
        value.events = []
    row.source_key, row.snapshot = key, value.model_dump(mode="json")
    db.flush()
    return row, value


def prepare_assistance(db: Session, case: Case, user: User, value: Workbench, gemini: Gemini, settings) -> tuple[dict, str]:
    access = access_for(db, case, user)
    context = context_for(db, case, rank_questions=False, include_description=access.owner, include_turns=access.interview)
    description = context.description if access.owner else case.description if access.description else ""
    material = load_material(db, case, access, description, context.turns)
    eligible = [claim for claim in value.claims if claim.source.id in material.fictional and not claim.correction]
    eligible.sort(key=lambda claim: claim.attribute == "account")
    eligible = eligible[:28]
    if settings.environment == "production" or not eligible:
        raise GenerationUnavailable("Gemini is limited to unedited excerpts from bundled fictional documents in development.")
    positions = {item.id: offset for offset, item in enumerate(eligible)}
    pairs = comparable(eligible)[:12]
    answer = gemini.generate(
        "Use only these bundled fictional excerpts. Mark two selected same-entity, same-event attributes as possible "
        "conflict only if they are mutually incompatible. Mark contextual or qualified differences compatible or unclear. "
        "Select a few focus_indices of supplied excerpts for a case summary. Never infer truth or add text.",
        {"excerpts": [item.source.quote[:400] for item in eligible],
         "pairs": [{"index": index, "attribute": first.attribute, "event": first.event,
                    "first": positions[first.id], "second": positions[second.id]}
                   for index, (first, second) in enumerate(pairs)]},
        SemanticAnalysis,
    )
    findings = set()
    for comparison in answer.comparisons:
        if comparison.relation == "possible_conflict" and 0 <= comparison.index < len(pairs):
            first, second = pairs[comparison.index]
            if not first.normalized or not second.normalized or first.normalized != second.normalized:
                findings.add((first.id, second.id))
    return ({"pairs": sorted(findings),
             "values": {item.id: item.value for item in eligible},
             "focus": [eligible[index].id for index in answer.focus_indices if 0 <= index < len(eligible)]},
            gemini.model)

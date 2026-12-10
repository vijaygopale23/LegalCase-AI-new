import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import select

from ...documents.catalog import catalog
from ...documents.decoder import DATE
from ...models import CaseStatus
from ...models.intelligence import CasePreparation
from ...models.resolution import ResolutionPlan, ResolutionPreference, ResolutionProgress
from ...workbench.extract import normalize_date
from ..case_analysis import context_for
from ..investigation.service import investigations, scope_product
from ..matter import identify_matter
from ..preparation import OUTCOME, locate
from ..provider import fingerprint
from ..readiness import core_missing, fits_case
from .legal import legal_material
from .planning import Matter, build
from .types import Preference, Workspace

LOCAL_TIME = timezone(timedelta(hours=5, minutes=30))
KNOWN_DEADLINE = re.compile(r"\b(?:filing deadline|last date to file|hearing date|hearing is on|(?:court|commission) hearing)\b", re.I)
PAID = re.compile(r"\b(?:paid|payment (?:received|confirmed)|amount received|payment mode)\b", re.I)
CONTESTED = re.compile(r"\b(?:alleged damage|physical damage|warranty.{0,35}(?:denied|rejected|not approved)|(?:denied|rejected).{0,20}warranty)\b", re.I)
PRIOR_DIAGNOSTIC = re.compile(r"\b(?:requested|asked|sought|followed up).{0,50}\b(?:diagnostic(?: report| findings)?|inspection report|test findings)\b", re.I)


def reported_deadline(source_text: list[str], today) -> str:
    results = []
    for text in source_text:
        for part in re.split(r"(?<=[.!?])\s+|\n", text):
            if not KNOWN_DEADLINE.search(part):
                continue
            dates = DATE.findall(part)
            if len(dates) != 1:
                continue
            normalized, precision = normalize_date(dates[0])
            if normalized and precision == "day":
                value = datetime.strptime(normalized, "%Y-%m-%d").date()
                results.append((value, dates[0]))
    if results:
        value, label = min(results)
        if value <= today + timedelta(days=21):
            return f"The case records a filing or hearing date of {label}. Confirm it with the authority or an adviser before following the ordinary roadmap."
    return ""


def transaction_amount(investigation, kind: str, document_ids: set[str]) -> tuple[Decimal | None, bool, bool]:
    event = "purchase" if kind == "consumer" else "deposit"
    candidates = [row for row in investigation.findings if row.claim.atom.event == event and row.claim.atom.attribute == "amount"
                  and row.claim.atom.normalized and row.claim.atom.normalized.startswith("INR ")
                  and (any(source.document_id in document_ids for source in row.claim.sources) or row.claim.atom.party == "Citizen")]
    disputed = any(row.status == "conflicting" for row in candidates)
    recorded = [row for row in candidates if any(source.document_id in document_ids for source in row.claim.sources) or
                any(source.document_id in document_ids for link in row.supports for source in link.sources)]
    amounts = {Decimal(row.claim.atom.normalized.split()[1]) for row in recorded}
    if len(amounts) != 1:
        return None, disputed or len(amounts) > 1, False
    paid = any(PAID.search(source.quote) for row in recorded for source in row.claim.sources)
    return next(iter(amounts)), disputed, paid


def case_inputs(db, case, settings, today, *, files=None, investigation=None):
    context = context_for(db, case, rank_questions=False, current_description=True)
    meta = db.get(CasePreparation, case.id)
    description = context.description
    turns = context.turns
    if files is None:
        files = catalog(db, case.id)
    reported = " ".join([description, *(item.answer for item in turns)])
    category = identify_matter(reported).key
    if category == "other":
        category = identify_matter(" ".join(file.reading.source.quote for file in files if file.reading.source)).key
    kind = "consumer" if category in ("warranty", "consumer") else "rental" if category == "rental" else "other"
    place, jurisdiction = locate(reported, context.location or next((item.answer for item in turns if item.key == "location"), ""))
    location = "" if place == "Location to confirm" else place
    evidence = {}
    for file in files:
        if not fits_case(file, category, reported) or file.extraction != "complete" or file.review in ("needs_review", "changed"):
            continue
        for key in file.reading.matches:
            if not core_missing(file, key):
                evidence.setdefault(key, []).append(file)

    if investigation is None:
        investigation, _ = investigations(db, case, settings)
    important_event = "purchase" if kind == "consumer" else "deposit"
    docs = evidence.get("invoice" if kind == "consumer" else "deposit", [])
    doc_ids = {file.id for file in docs}
    amount, contested_amount, paid_confirmed = transaction_amount(investigation, kind, doc_ids)
    field_values = {item.key: item.value for file in docs[:1] for item in file.reading.findings}
    outcomes = [item.answer for item in turns if item.key in ("prep_resolution_details", "prep_resolution", "outcome")
                and item.answer not in ("Other", "Not sure")]
    stated = OUTCOME.search(description)
    outcome = (meta.outcome if meta else "") or (outcomes[-1] if outcomes else "") or (stated[1] if stated else "")
    links = {
        "timeline": [source for event in investigation.timeline if event.date for source in event.sources][:10],
        "handover_conflict": [source for item in investigation.discrepancies if "handover" in item.title.lower()
                             for source in (*item.first.sources, *item.second.sources)][:8],
        "remaining_questions": [source for gap in investigation.gaps if gap.priority == "Important"
                                for source in gap.sources][:8],
    }
    if kind == "rental" and not evidence.get("deposit") and amount is not None:
        links["deposit"] = [source for row in investigation.findings if row.claim.atom.event == important_event for source in row.claim.sources][:5]
    clarification_text = " ".join(item.clarification for item in investigation.findings if item.clarification)
    cited_deadlines = [source.quote for row in investigation.findings for source in row.claim.sources
                       if source.kind == "document" and KNOWN_DEADLINE.search(source.quote)][:25]
    deadline = reported_deadline([description, *(item.answer for item in context.turns), clarification_text, *cited_deadlines], today)
    known_dates = [event for event in investigation.timeline if event.sort_date and event.status in ("reported", "document-supported")]
    matter = Matter(kind=kind, subject="the " + scope_product(reported, "purchased item"),
                    location=location, outcome=outcome, amount=amount, urgent=context.scope == "urgent", late=deadline,
                    contested=bool(CONTESTED.search(reported) or any(
                        CONTESTED.search(source.quote) for row in investigation.findings for source in row.claim.sources)),
                    handover_disputed=bool(links["handover_conflict"]),
                    diagnostic_requested=bool(PRIOR_DIAGNOSTIC.search(reported) or
                        any(event.title == "Request for diagnostic findings" for event in investigation.timeline)),
                    communicated=bool(evidence.get("correspondence") or re.search(r"\b(?:emailed|contacted|wrote to|requested a refund)\b", reported, re.I)),
                    chronology_ready=len({event.sort_date for event in known_dates}) >= 2 and
                        not any(event.status == "disputed" for event in investigation.timeline),
                    source_refs=links, evidence=evidence, seller=field_values.get("seller", ""),
                    invoice_number=field_values.get("reference", ""), purchase_date=field_values.get("purchase_date", ""),
                    amount_disputed=contested_amount, paid_confirmed=paid_confirmed, warranty=category == "warranty",
                    gap_actions=list(dict.fromkeys(gap.action for gap in investigation.gaps if gap.priority == "Important"))[:3])
    inputs = fingerprint(context.records, context.location, outcome, case.updated_at.isoformat(),
                         [(file.id, file.revision, file.review, file.extraction) for file in files],
                         [(item.claim.id, item.revision, item.review, item.clarification) for item in investigation.findings])
    return matter, jurisdiction == "Maharashtra, India", inputs


def plan_for(db, case, settings, retrieval, *, files=None, investigation=None) -> Workspace:
    today = datetime.now(LOCAL_TIME).date()
    matter, maharashtra, inputs = case_inputs(db, case, settings, today, files=files, investigation=investigation)
    legal = legal_material(retrieval, matter.kind, maharashtra)
    saved = db.get(ResolutionPreference, case.id)
    preference = Preference(remedy=saved.remedy, alternatives=saved.alternatives, amount=saved.amount, justification=saved.justification,
                            outcome=saved.outcome, outcome_note=saved.outcome_note, archived=case.status == CaseStatus.CLOSED
                            ) if saved else Preference(archived=case.status == CaseStatus.CLOSED)
    progress = {item.step_key: (item.status, item.remedy) for item in db.scalars(select(ResolutionProgress)
                .where(ResolutionProgress.case_id == case.id).order_by(ResolutionProgress.step_key))}
    legal_basis = {key: [(item.id, item.checksum, item.version, item.retrieved_on.isoformat() if item.retrieved_on else "",
                         fingerprint(item.text)) for item in items] for key, items in legal.items()}
    key = fingerprint(6, today.isoformat(), inputs, legal_basis, progress, preference.model_dump(mode="json"))
    cached = db.get(ResolutionPlan, case.id)
    if cached and cached.revision == key:
        return Workspace.model_validate(cached.snapshot)
    value = build(matter, legal, preference, progress)
    snapshot = value.model_dump(mode="json")
    if cached is None:
        db.add(ResolutionPlan(case_id=case.id, revision=key, snapshot=snapshot))
    else:
        cached.revision = key
        cached.snapshot = snapshot
    return value

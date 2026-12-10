import re
from collections import defaultdict

from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert

from ...documents.catalog import catalog
from ...documents.decoder import is_demo_document
from ...models import Claim as StoredClaim, Document, DocumentPassage
from ...models.intelligence import CasePreparation
from ...models.investigation import InvestigationAssistance, InvestigationFinding, InvestigationReview, InvestigationSource
from ...workbench.types import Source
from ..case_analysis import context_for
from ..matter import PRODUCT, identify_matter
from ..preparation import OUTCOME
from ..provider import fingerprint
from ..readiness import fits_case
from .extract import CONTRACT_REFERENCE, Origin, extract, group_claims
from .presentation import build_timeline, discrepancies, evidence_gaps
from .types import Atom, Discrepancy, Finding, Investigation
from .verify import candidate_pool, dependencies, revision, verify

STATUSES = ("supported", "partially_supported", "conflicting", "unverified", "needs_clarification")


def rows_for(db, model, case_id: str, key: str) -> dict:
    return {getattr(item, key): item for item in db.scalars(select(model).where(model.case_id == case_id))}


def remove_stale(db, model, case_id, column, removed):
    if removed:
        db.execute(delete(model).where(model.case_id == case_id, column.in_(removed)))


def scope_product(text: str, fallback: str) -> str:
    match = PRODUCT.search(text)
    return match[0].lower().removeprefix("mobile ") if match else fallback


def document_actor(fields, snippets: str, record: str) -> str:
    if record == "invoice":
        return fields.get("seller") or "Seller"
    if record in ("job", "diagnosis", "technical"):
        return "Service centre"
    if record in ("correspondence", "decision"):
        return "Company" if record == "decision" else "Correspondence author"
    if re.search(r"\bI am\b.{0,55}\btenant\b", snippets, re.I):
        return "Citizen"
    if re.search(r"\b(?:the )?landlord (?:states?|claims?|reports?)\b", snippets, re.I):
        return "Landlord"
    return {"handover": "Handover record author", "agreement": "Rental agreement parties",
            "deposit": "Payment receipt issuer", "deduction": "Deduction record author"}.get(record, "Document author")


def gather(db, case, reviews, *, access=None, kind_hint="", scope_text="", excluded=()):
    professional = access is not None
    context = context_for(db, case, rank_questions=False, current_description=True,
                          include_description=not professional, include_turns=not professional or access.interview)
    description = case.description if professional and access.description else context.description if not professional else ""
    kind = kind_hint or identify_matter(description).key
    subject = scope_product(description + " " + scope_text, "device")
    actor = "Case account author" if professional and access.owner else "Citizen"
    if kind == "rental":
        entity, subject = "deposit", "rental deposit"
    else:
        entity = "product:" + subject if kind in ("warranty", "consumer") else "case"
        if entity == "case":
            subject = "reported matter"
    sources = []
    if description:
        contract_ref = CONTRACT_REFERENCE.search(description) if kind == "contract" else None
        sources.append(Origin(Source(id="intake", kind="case", title="Case description", quote=description),
                              entity, subject, actor, record="professional-contract" if kind == "contract" else "",
                              reference=contract_ref[1].casefold() if contract_ref else ""))
    for turn in context.turns:
        if turn.answer.casefold() in {"yes", "no", "not sure", "other"}:
            continue
        if turn.key == "prep_deposit":
            content = turn.answer if not turn.answer[:1].isdigit() else "INR " + turn.answer
            hint = "deposit"
        else:
            content, hint = turn.answer, {"prep_handover": "handover", "prep_incident_date": "incident"}.get(turn.key, "")
        # Preserve the exact recorded text. Currency for the amount control is supplied to the parser separately.
        source = Source(id=turn.answer_id, kind="interview", title=turn.text, quote=turn.answer, locator="Interview answer")
        if hint == "deposit" and content != turn.answer:
            from ...documents.reading import Entry

            sources.append(Origin(source, entity, subject, "Citizen", record="deposit", hint=hint,
                                  fields=(Entry(key="deposit_amount", label="Security deposit", value=content, source=source),)))
        else:
            sources.append(Origin(source, entity, subject, "Citizen", hint=hint))

    for review in reviews.values():
        if review.clarification.strip():
            source = Source(id="review:" + review.claim_id, kind="interview", title="Citizen clarification",
                            quote=review.clarification, locator="Evidence review")
            origin = review.origin
            sources.append(Origin(source, origin.get("entity", entity), origin.get("subject", subject), "Citizen",
                                  hint=origin.get("event", "")))

    selected = access.documents if professional else None
    if excluded and selected is None:
        selected = tuple(db.scalars(select(Document.id).where(Document.case_id == case.id, Document.id.not_in(excluded))))
    elif excluded:
        selected = tuple(identifier for identifier in selected if identifier not in excluded)
    files = catalog(db, case.id, selected)
    if professional:
        # A citizen's extraction review is distinct from a private professional review.
        files = [file.model_copy(update={"review": "unreviewed", "review_note": ""}) for file in files]
    file_map = {file.id: file for file in files}
    documents = {document.id: document for document in db.scalars(select(Document).where(
        Document.case_id == case.id, Document.id.in_(file_map)))}
    passages = db.scalars(select(DocumentPassage).where(DocumentPassage.document_id.in_(documents))
                          .order_by(DocumentPassage.position, DocumentPassage.document_id, DocumentPassage.id).limit(601)).all()
    excerpts = defaultdict(list)
    for item in passages[:600]:
        excerpts[item.document_id].append(item.text[:1300])
    fields = {file.id: {field.key: field.value for field in file.reading.findings} for file in files}
    authors = {file.id: document_actor(fields[file.id], " ".join(excerpts[file.id])[:7500], file.reading.kind) for file in files}
    demo_ids = {identifier for identifier, doc in documents.items() if is_demo_document(doc.sha256)}
    for passage in passages[:600]:
        file = file_map[passage.document_id]
        values = fields[file.id]
        brand = scope_product(values.get("product", ""), subject)
        belongs_to_product = entity.startswith("product:")
        doc_entity = "product:" + brand if belongs_to_product else entity
        doc_subject = brand if belongs_to_product else subject
        ref = ""
        if file.reading.kind == "invoice" and values.get("reference") and values.get("seller"):
            ref = (values["seller"] + "|" + values["reference"]).casefold()
        if kind == "rental" and values.get("address"):
            address = re.sub(r"[^a-z0-9]+", " ", values["address"].casefold())
            ref = " ".join(token for token in address.split() if token not in ("in", "at", "the"))
        if kind == "contract" and (contract_ref := CONTRACT_REFERENCE.search(" ".join(excerpts[file.id])[:3500])):
            ref = contract_ref[1].casefold()
        reference = Source(id=passage.id, kind="document", title=file.name, quote=passage.text,
                           document_id=file.id, passage_id=passage.id,
                           locator=f"{passage.kind.title()} {passage.position}" + (" (OCR)" if passage.method == "ocr" else ""))
        entries = tuple(field for field in file.reading.findings if field.source.passage_id == passage.id)
        record = "professional-contract" if kind == "contract" else file.reading.kind
        sources.append(Origin(reference, doc_entity, doc_subject, authors[file.id], record, entries, ref,
                              reading_needs_review=file.review in ("changed", "needs_review")))

    # Legacy confirmed claims without a document or existing interview passage remain visibly user-reported.
    recorded = {item.source.quote for item in sources}
    legacy = () if professional else db.scalars(select(StoredClaim).where(StoredClaim.case_id == case.id,
                                                   StoredClaim.source_document_id.is_(None)).limit(120))
    for row in legacy:
        if row.statement not in recorded and row.verification_status in ("confirmed", "reviewed", "verified"):
            title = "Advocate correction accepted by citizen" if (row.source_location or "").startswith("professional:") else "Citizen-confirmed account"
            sources.append(Origin(Source(id=row.id, kind="case", title=title, quote=row.statement),
                                  entity, subject, "Citizen"))
    settings = None if professional else db.get(CasePreparation, case.id)
    reported_outcome = OUTCOME.search(description)
    outcome = (settings.outcome if settings else "") or (reported_outcome[1] if reported_outcome else "")
    return sources, files, kind, outcome, demo_ids, len(passages) > 600


def investigations(db, case, settings) -> tuple[Investigation, set[str]]:
    saved_reviews = rows_for(db, InvestigationReview, case.id, "claim_id")
    origins, files, kind, outcome, demo_ids, truncated = gather(db, case, saved_reviews)
    scans = rows_for(db, InvestigationSource, case.id, "source_id")
    findings_cache = rows_for(db, InvestigationFinding, case.id, "claim_id")
    atoms = []
    for origin in origins:
        source_id = origin.source.id
        key = fingerprint(9, origin.entity, origin.subject, origin.party, origin.record, origin.reference, origin.hint, origin.reading_needs_review,
                          origin.source.model_dump(mode="json"), [field.model_dump(mode="json") for field in origin.fields])
        cached = scans.get(source_id)
        if cached and cached.revision == key:
            result = [Atom.model_validate(item) for item in cached.atoms]
        else:
            result = extract(origin)
            data = {"revision": key, "atoms": [item.model_dump(mode="json") for item in result]}
            db.execute(insert(InvestigationSource).values(case_id=case.id, source_id=source_id, **data)
                       .on_conflict_do_update(index_elements=["case_id", "source_id"], set_=data))
        atoms.extend(result)
    remove_stale(db, InvestigationSource, case.id, InvestigationSource.source_id, scans.keys() - {item.source.id for item in origins})
    groups = group_claims(atoms)
    claims = groups[:360]
    buckets = candidate_pool(claims)
    results = []
    for claim in claims:
        a = claim.atom
        candidates = dependencies(claim, buckets[a.entity, a.event])
        key = revision(claim, candidates)
        cached = findings_cache.get(claim.id)
        if cached and cached.revision == key:
            value = Finding.model_validate(cached.result)
        else:
            value = verify(claim, candidates, settings.embedding_model_path)
            data = {"revision": key, "result": value.model_dump(mode="json")}
            db.execute(insert(InvestigationFinding).values(case_id=case.id, claim_id=claim.id, **data)
                       .on_conflict_do_update(index_elements=["case_id", "claim_id"], set_=data))
        value.revision = key
        reviewed = saved_reviews.get(claim.id)
        if reviewed:
            value.review = "reviewed" if reviewed.revision == key else "reconsider"
            value.review_note = reviewed.note
            value.clarification = reviewed.clarification
        results.append(value)

    active_ids = {item.id for item in claims}
    remove_stale(db, InvestigationFinding, case.id, InvestigationFinding.claim_id, findings_cache.keys() - active_ids)
    issues = discrepancies(results)
    previous = [item for key, item in saved_reviews.items() if key not in active_ids]
    notice = ("Analysis covers up to 600 document passages and 360 distinct claims." if truncated or len(groups) > 360 else "")
    timeline = build_timeline(results)
    counts = {status: sum(item.status == status for item in results) for status in STATUSES}
    relevant = [file for file in files if fits_case(file, kind, case.description)]
    return Investigation(findings=results, counts=counts, discrepancies=issues, timeline=timeline,
                         gaps=evidence_gaps(kind, results, issues, relevant, outcome), notice=notice,
                         previous_reviews=[f"{item.description} — {item.note or item.clarification or 'Reviewed'}" for item in previous]), demo_ids


def eligible_issues(value: Investigation, demo_ids: set[str]) -> list[tuple[Discrepancy, Source, Source]]:
    result = []
    for item in value.discrepancies:
        first = next((source for source in item.first.sources if source.document_id in demo_ids and source.passage_id), None)
        second = next((source for source in item.second.sources if source.document_id in demo_ids and source.passage_id), None)
        if first and second:
            result.append((item, first, second))
    return result[:8]


def assistance_key(pairs, model: str) -> str:
    return fingerprint(1, model, [(item.id, first.id, first.quote, second.id, second.quote) for item, first, second in pairs])


def apply_assistance(db, case_id: str, value: Investigation, eligible, settings) -> Investigation:
    if settings.environment != "development" or not eligible:
        return value
    value.can_use_gemini = True
    saved = db.get(InvestigationAssistance, case_id)
    if saved and saved.revision == assistance_key(eligible, settings.gemini_model):
        suggestions = saved.result.get("suggestions", {})
        value.assistance_notice = saved.result.get("notice", "")
        for item in value.discrepancies:
            item.assistance = suggestions.get(item.id, "")
    return value

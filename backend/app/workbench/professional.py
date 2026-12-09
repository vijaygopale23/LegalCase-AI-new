import re
from collections import defaultdict
from datetime import datetime

from pydantic import BaseModel, Field
from sqlalchemy import select

from ..access import access_for
from ..documents.catalog import catalog, passages_for
from ..documents.decoder import AMOUNT
from ..documents.professional import Extracted, ProfessionalFile, analyze_two
from ..intelligence.matter import identify_matter
from ..intelligence.preparation import OUTCOME, clauses, locate, warranty_details
from ..intelligence.readiness import document_relationships
from ..intelligence.provider import fingerprint
from ..intelligence.resolution.legal import legal_material, references
from ..models import ConnectionRequest, Document, DocumentExtraction, ProfessionalIntake, ProfessionalReading, ProfessionalReview, ProfessionalSnapshot
from ..models.workspace import ShareAccess
from .extract import normalize_amount
from .service import current_state
from .types import Source

VERSION = 3


class Comparison(BaseModel):
    title: str
    status: str
    explanation: str
    sources: list[Source]


class ReviewState(BaseModel):
    state: str
    rationale: str
    correction: str
    reviewer: str
    reviewed_at: str
    reconsider: bool = False
    original: str
    source: Source
    references: list[Source] = Field(default_factory=list)


class Finding(Extracted):
    basis: str
    review: ReviewState | None = None


class Workspace(BaseModel):
    title: str
    category: str
    subtype: str
    stage: str
    procedural_position: str
    client: str = ""
    objective: str = ""
    location: str = ""
    summary: str = ""
    reported_account: str = ""
    shared: bool
    files: list[ProfessionalFile]
    findings: list[Finding] = Field(default_factory=list)
    comparisons: list[Comparison] = Field(default_factory=list)
    priorities: list[str] = Field(default_factory=list)
    legal: list[dict] = Field(default_factory=list)
    previous_reviews: list[ReviewState] = Field(default_factory=list)
    changes: list[dict] = Field(default_factory=list)
    stale_drafts: list[dict] = Field(default_factory=list)
    updated_at: datetime


def files_for(db, case, user, access):
    query = select(Document, DocumentExtraction).outerjoin(DocumentExtraction).where(Document.case_id == case.id)
    if access.documents is not None:
        query = query.where(Document.id.in_(access.documents))
    result = []
    for doc, meta in db.execute(query.order_by(Document.created_at, Document.id)).all():
        passages = passages_for(db, doc.id)
        basis = fingerprint(VERSION, doc.sha256, meta.status if meta else "", [(item.id, item.text, item.method) for item in passages])
        saved = db.get(ProfessionalReading, doc.id)
        origin = "Advocate-uploaded" if doc.uploaded_by_id == user.id else "Citizen-shared" if not access.owner else "Existing case document"
        if saved and saved.revision == basis:
            reading = ProfessionalFile.model_validate(saved.result).model_copy(update={"origin": origin})
        else:
            reading = analyze_two(doc, meta, passages, origin)
            payload = reading.model_dump(mode="json", exclude={"origin"}) | {"origin": ""}
            if saved:
                saved.revision, saved.result = basis, payload
            else:
                db.add(ProfessionalReading(document_id=doc.id, revision=basis, result=payload))
        result.append(reading)
    return result


def deposit_comparisons(files):
    entries = defaultdict(list)
    for file in files:
        if file.kind not in ("agreement", "financial"):
            continue
        chosen = next((f for f in file.findings if AMOUNT.search(f.value) and re.search(r"deposit", f.value, re.I)), None)
        if chosen:
            entries[file.kind].append(chosen)
    result = []
    for term in entries["agreement"]:
        for payment in entries["financial"]:
            first = normalize_amount(AMOUNT.search(term.value)[0])
            second = normalize_amount(AMOUNT.search(payment.value)[0])
            if not first or first != second:
                continue
            result.append(Comparison(title="Contractual deposit and recorded payment", status="Possible support",
                explanation="The agreement records a deposit obligation and the financial record shows the same amount. Confirm the parties, property and reference link them to the same transaction.",
                sources=[term.source, payment.source]))
    return result


def professional_title(files):
    for file in files:
        if file.kind not in ("judgment", "order"):
            continue
        roles = {item.label: item.value for item in file.findings if item.group == "Parties and roles"}
        if roles:
            left = roles.get("Appellant") or roles.get("Petitioner") or roles.get("Complainant")
            right = roles.get("Respondent")
            if left and right:
                return (left.title() + " v. " + right.title())[:140]
        reference = next((item.value for item in file.findings if item.label in ("Citation", "Case number")), "")
        if reference:
            return (file.category + " " + reference)[:140]
    if files:
        return files[0].category + " review"
    return ""


def identity(db, case, user, access):
    grant = db.get(ShareAccess, (case.id, user.id)) if not access.owner else None
    request = db.get(ConnectionRequest, grant.invitation_id) if grant else None
    return request


def related(item, groups):
    # Preserve independent findings. Only comparable claims attached to a shared event/attribute
    # or a recognized set of related document passages can alter the review basis.
    return groups.get((item.group, item.label), [])


def review_visible(review, access, available):
    if access.owner:
        return True
    scope = review.state.get("scope")
    return bool(scope and (not scope["description"] or access.description) and (not scope["interview"] or access.interview)
                and set(scope["documents"]) <= available)


def load(db, case, user, services):
    access = access_for(db, case, user)
    available = files_for(db, case, user, access)
    visible_ids = {item.id for item in available}
    review_rows = list(db.scalars(select(ProfessionalReview).where(ProfessionalReview.case_id == case.id,
                      ProfessionalReview.reader_id == user.id)))
    review_rows = [row for row in review_rows if not row.state.get("scope", {}).get("investigation")]
    meta = db.get(ProfessionalIntake, case.id) if access.owner else None
    request = identity(db, case, user, access)
    description = case.description if access.description else ""
    class_text = description + " " + " ".join(item.value for file in available[:8] for item in file.findings[:12])
    matter = identify_matter(class_text)
    judgment = next((file for file in available if file.kind in ("judgment", "order")), None)
    _, analysis = current_state(db, case, user, services.retrieval, services.settings)
    comparisons = []
    extracted = []
    if access.evidence:
        relationships = document_relationships(catalog(db, case.id, access.documents))
        comparisons.extend(Comparison(title=item.label, status="Complementary records" if item.state == "context" else "Matching recorded amount",
                                      explanation=item.detail, sources=item.sources) for item in relationships)
        extracted.extend(item for file in available for item in file.findings)
        if analysis.background:
            extracted.append(Extracted(key=fingerprint(case.id, "account"), group="Reported account", label="Case account",
                value=analysis.background[:1800], status="Reported account",
                source=Source(id="intake", kind="case", title="Case account", quote=analysis.background[:2000])))
        for row in analysis.matrix if matter.key in ("rental", "housing") else ():
            claim = row.claim
            extracted.append(Extracted(key=fingerprint("statement", claim.id), group="Material facts",
                label=claim.event + " · " + claim.attribute, value=claim.value, status="Document record" if claim.source.document_id else "Reported assertion", source=claim.source))
            if row.supporting and claim.source.document_id:
                peers = [item for item in row.supporting if item.document_id and item.document_id != claim.source.document_id]
                if peers:
                    comparisons.append(Comparison(title=claim.event + " · " + claim.attribute, status="Supporting records",
                        explanation="The workbench linked these statements. Confirm that the sources concern the same event and parties.",
                        sources=[claim.source, *peers[:3]]))
        for item in analysis.conflicts if matter.key in ("rental", "housing") else ():
            if item.first.source.document_id and item.second.source.document_id and item.first.source.document_id != item.second.source.document_id:
                comparisons.append(Comparison(title=item.first.event + " · " + item.first.attribute, status="Potential discrepancy",
                    explanation=item.explanation, sources=[item.first.source, item.second.source]))
        comparisons.extend(deposit_comparisons(available))
        for gap in analysis.gaps if matter.key in ("rental", "housing") else ():
            if gap.status == "available" or not gap.sources:
                continue
            extracted.append(Extracted(key=fingerprint(case.id, "research-issue", gap.key), group="Legal issues",
                label=gap.title, value=gap.suggestion, status="Investigation suggestion", source=gap.sources[0]))
        if not access.timeline:
            recorded_types = ("Procedural history", "Execution, duration and deadlines", "Transaction date", "Notice date")
            extracted = [item for item in extracted if item.group not in recorded_types]
    groups = defaultdict(list)
    for row in analysis.matrix:
        groups[("Material facts", row.claim.event + " · " + row.claim.attribute)].append(
            (fingerprint("statement", row.claim.id), [source.model_dump(mode="json") for source in (*row.supporting, *row.conflicting)]))
    findings_by_passage = defaultdict(list)
    for item in extracted:
        if item.source.passage_id:
            findings_by_passage[item.source.passage_id].append(item)
    for row in comparisons:
        comparison_sources = sorted((other.document_id or "", other.quote) for other in row.sources)
        for source in row.sources:
            for item in findings_by_passage[source.passage_id]:
                groups[item.group, item.label].append((item.key, comparison_sources))
    by_id = {row.finding_id: row for row in review_rows}
    findings = []
    for entry in extracted:
        depends = sorted({fingerprint(basis) for identifier, basis in related(entry, groups) if identifier == entry.key})
        # A narrow workbench claim compares only with its own admissible independent sources.
        basis = fingerprint(entry.key, entry.value, entry.source.model_dump(mode="json"), depends)
        recorded = by_id.get(entry.key)
        review = ReviewState.model_validate(recorded.state | {"reconsider": recorded.state["basis"] != basis}) if recorded and review_visible(recorded, access, visible_ids) else None
        findings.append(Finding(**entry.model_dump(), basis=basis, review=review))
    issue_titles = [gap.title + " — " + gap.suggestion for gap in analysis.gaps if gap.status not in ("available",)]
    issue_titles = list(dict.fromkeys(issue_titles))[:5]
    if judgment and access.evidence:
        issue_titles = ["Check the possible ratio against the operative paragraphs and later authority.",
                        "Confirm procedural roles and prior decisions from the original judgment.", *issue_titles[:3]]
    priorities = issue_titles if access.evidence else []
    if not available and access.owner:
        priorities.insert(0, "Add a source document to support the reported facts.")
    if any(file.extraction != "complete" for file in available):
        priorities.append("Review extraction warnings and retry incomplete documents.")
    judicial = [finding for finding in findings if judgment and finding.source.document_id == judgment.id]
    disposition = next((item for item in judicial if item.group == "Operative result" and item.label == "Final disposition"), None)
    disposed = disposition and re.search(r"\b(?:appeal|petition|suit|complaint)\b", disposition.value, re.I)
    pending = any(re.search(r"(?:listed|adjourned|returnable|next hearing)", item.value, re.I) for item in judicial if item.group == "Operative result")
    procedural = ("Decided proceeding recorded" if disposed else "Pending proceeding recorded" if pending else "Court record · procedural position to confirm" if judgment and access.evidence else
                 "Unresolved dispute" if description or available else "Case information to establish")
    stage = ("Archived" if case.status.value == "closed" else "Decision review" if disposed else
             "Professional review" if priorities or any(item.review and item.review.reconsider for item in findings) else "Investigation")
    label = professional_title(available) if judgment and access.owner else ""
    summary = analysis.summary if access.summary else ""
    if access.summary and judgment and access.evidence:
        def first(group):
            return next((re.split(r"(?<=[.!?])\s+(?=[A-Z])", item.value, maxsplit=1)[0] for item in judicial if item.group == group), "")
        background, issue, outcome = first("Material background"), first("Questions addressed"), first("Operative result")
        summary = " ".join(filter(None, (background, issue, outcome or "The available text leaves the disposition to confirm.")))
    if access.summary and not judgment:
        topics = list(dict.fromkeys(item.label.split(" · ")[0] for item in findings if item.group == "Material facts" and "reported statement" not in item.label))
        summary_parts = []
        if topics:
            summary_parts.append("The available records concern " + ", ".join(topics[:5]) + ".")
        if analysis.parties:
            summary_parts.append("The available material names " + ", ".join(analysis.parties[:5]) + ".")
        if analysis.conflicts:
            summary_parts.append("The records contain differing accounts that need review.")
        if summary_parts:
            summary = " ".join(summary_parts)
    if access.evidence and matter.key == "warranty" and not judgment:
        account = Source(id="intake", kind="case", title="Case account", quote=description)
        parts = clauses(([account] if description else []) + [item.source for item in extracted if item.source.document_id])
        facts, _, _, concise = warranty_details(description or class_text, parts)
        if access.summary:
            summary = concise
        for fact in facts:
            if fact.source and fact.state != "unknown":
                finding = Finding(key=fingerprint("overview-fact", fact.label, fact.source.id), group="Material indicators",
                                  label=fact.label, value=fact.value, status=fact.state.replace("_", " ").capitalize(),
                                  source=fact.source, basis="")
                findings.insert(0, finding)
    if access.evidence and matter.key == "rental" and not judgment:
        for file in catalog(db, case.id, access.documents):
            if file.reading.kind != "agreement":
                continue
            for fact in file.reading.findings:
                if fact.key in ("rent_amount", "deposit_amount"):
                    findings.insert(0, Finding(key=fingerprint("rental-overview", fact.key, fact.source.id),
                        group="Material indicators", label=fact.label, value=fact.value, status="Document record",
                        source=fact.source, basis=""))
    requested = OUTCOME.search(description) if access.description else None
    legal = []
    if access.evidence and not judgment and matter.key in ("consumer", "warranty", "rental"):
        kind = "rental" if matter.key == "rental" else "consumer"
        material = legal_material(services.retrieval, kind, bool(re.search(r"pune|mumbai|maharashtra|nagpur", class_text + (meta.location if meta else ""), re.I)))
        keys = ("rent_agreement", "rent_receipt", "contract", "contract_court") if kind == "rental" else ("defect", "deficiency", "complaint", "repair")
        legal = [cite.model_dump(mode="json") for cite in references(material, *keys)]
    current_ids = {item.key for item in findings}
    previous = [ReviewState.model_validate(row.state | {"reconsider": True}) for row in review_rows if row.finding_id not in current_ids
                and access.evidence and review_visible(row, access, visible_ids)]
    location, _ = locate(class_text, meta.location if meta else "")
    library = [item.model_copy(update={"findings": []}) for item in available]
    if not access.evidence:
        library = [item.model_copy(update={"missing": [], "summary": "Professional analysis is outside this sharing scope."}) for item in library]
    value = Workspace(title=label or (request.title if request else case.title),
        category=((request.category if request else case.category) if not access.owner else matter.category if matter.key != "other" else case.category),
        subtype=judgment.category if judgment else matter.subtype, stage=stage, procedural_position=procedural,
        client=meta.client if meta else request.identity if request else "", objective=(meta.objective if meta else "") or (requested[1] if requested else ""),
        location=location if location != "Location to confirm" and (access.owner or access.evidence) else "",
        summary=summary, reported_account=description, shared=not access.owner, files=library, findings=findings[:320], comparisons=comparisons[:40],
        priorities=priorities[:8], legal=legal, previous_reviews=previous[:30], updated_at=case.updated_at)
    return value

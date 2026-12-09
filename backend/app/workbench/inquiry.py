import re
from collections import defaultdict
from datetime import datetime
from time import perf_counter

from sqlalchemy import select

from ..access import access_for
from ..documents.catalog import passages_for
from ..intelligence.case_diff import compare, entry
from ..intelligence.investigation.extract import extract, group_claims
from ..intelligence.investigation.presentation import build_timeline, discrepancies, evidence_gaps, unique_sources
from ..intelligence.investigation.service import gather
from ..intelligence.investigation.types import Atom, Finding, Gap
from ..intelligence.investigation.verify import candidate_pool, dependencies, revision, verify
from ..intelligence.matter import identify_matter
from ..intelligence.provider import fingerprint
from ..intelligence.readiness import fits_case
from ..models import Draft, ProfessionalDraftBasis, ProfessionalIntake, ProfessionalInvestigation, ProfessionalReview, SavedResearch
from ..models.workspace import InvitationScope, ShareAccess
from .extract import TIMELINE_DATE, normalize_date
from .inquiry_graph import build
from .inquiry_research import precedent_research, research, strategy_options
from .inquiry_types import ClaimRecord, Comparison, CourtFinding, Event, Inquiry, Issue, ReviewTarget
from .professional import ReviewState, files_for, identity, professional_title
from .studio_scope import visible_scope

VERSION = 2
COURT_GROUPS = (
    "Material background", "Parties and roles", "Party submissions", "Questions addressed", "Procedural history",
    "Legislation discussed", "Court reasoning", "Judicial observations", "Operative result",
)
REPORT_TYPES = ("analysis_report", "client_report", "case_brief")
COURT_DATE = re.compile(
    rf"\b\d{{1,2}}\.\d{{1,2}}\.\d{{4}}\b|"
    rf"\b(?:January|February|March|April|May|June|July|August|September|October|November|December) "
    rf"\d{{1,2}},\s*\d{{4}}\b|{TIMELINE_DATE.pattern}", re.I)
HEARING_DATE = re.compile(rf"\b(?:next hearing|list the matter|listed|adjourned)\b.{{0,42}}?\bon\s+"
                          rf"({COURT_DATE.pattern})", re.I)


def court_date(text: str) -> tuple[str | None, str]:
    if re.fullmatch(r"\d{1,2}\.\d{1,2}\.\d{4}", text):
        return normalize_date(text.replace(".", "/"))
    try:
        return datetime.strptime(text.title(), "%B %d, %Y").date().isoformat(), "day"
    except ValueError:
        return normalize_date(text)


def verification(origins, cached, settings, scope):
    start = perf_counter()
    scans, results, evidence = {}, {}, []
    prev_scans = cached.scans if cached and cached.scope == scope else {}
    prev_findings = cached.findings if cached and cached.scope == scope else {}
    source_hits = finding_hits = 0
    models = {"local_model_calls": 0, "provider_calls": 0}
    atoms = []
    for origin in origins:
        source_id = origin.source.id
        key = fingerprint(5, VERSION, origin.entity, origin.subject, origin.party, origin.record, origin.reference,
                          origin.hint, origin.source.model_dump(mode="json"), [field.model_dump(mode="json") for field in origin.fields])
        previous = prev_scans.get(source_id)
        if previous and previous["revision"] == key:
            result = [Atom.model_validate(item) for item in previous["atoms"]]
            scans[source_id] = previous
            source_hits += 1
        else:
            result = extract(origin)
            scans[source_id] = {"revision": key, "atoms": [atom.model_dump(mode="json") for atom in result]}
        atoms.extend(result)
    claims = group_claims(atoms)
    buckets = candidate_pool(claims[:360])
    for claim in claims[:360]:
        atom = claim.atom
        peers = dependencies(claim, buckets[atom.entity, atom.event])
        key = revision(claim, peers)
        previous = prev_findings.get(claim.id)
        if previous and previous["revision"] == key:
            item = Finding.model_validate(previous)
            finding_hits += 1
        else:
            item = verify(claim, peers, settings.embedding_model_path, models)
            item.revision = key
        results[claim.id] = item.model_dump(mode="json")
        evidence.append(item)
    measurements = {"before": len(prev_findings), "after": len(results), "reprocessed": len(results) - finding_hits,
                    "affected": len(results) - finding_hits + len(prev_findings.keys() - results.keys()),
                    "reused": finding_hits, "source_cache_hits": source_hits, "source_scans": len(scans) - source_hits,
                    "verification_ms": round((perf_counter() - start) * 1000, 2), **models}
    return evidence, scans, results, measurements, len(claims) > 360


def scope_for(db, case, user, access):
    grant = db.get(ShareAccess, (case.id, user.id)) if not access.owner else None
    permission = db.get(InvitationScope, grant.invitation_id) if grant else None
    narrowing = permission.selection.get("narrowing_version", 0) if permission else 0
    basis = (VERSION, grant.invitation_id if grant else "", access.owner, access.description, access.interview,
             access.evidence, access.timeline, access.summary)
    return fingerprint(*basis, narrowing) if narrowing else fingerprint(*basis)


def material_for(db, case, access, files):
    description = case.description if access.description else ""
    meta = db.get(ProfessionalIntake, case.id) if access.owner else None
    court = [file for file in files if file.kind in ("judgment", "order")]
    material = description + " " + " ".join(
        item.value for file in files[:12] if file not in court for item in file.findings[:14])
    kind = identify_matter(material).key
    if kind == "other" and re.search(r"\b(?:contract|clause|breach|agreement|purchase order)\b", material, re.I):
        kind = "contract"
    if kind == "other" and files:
        doc_text = " ".join(passage.text[:850] for file in files[:12] if file not in court
                            for passage in passages_for(db, file.id)[:4])
        kind = identify_matter(material + " " + doc_text).key
        if kind != "other":
            material += " " + doc_text
    return court, material, kind, bool(re.search(r"\b(?:maharashtra|pune|mumbai|nagpur|nashik|thane)\b",
        description + " " + (meta.location if meta else "") + " " + " ".join(
            item.value for file in files if file.kind == "agreement" for item in file.findings
            if item.group == "Parties"
        )[:1000], re.I))


def recorded_events(files):
    types = {
        "Notice date": ("Factual", "Notice dated", r"\bdate(?:d)?\s*:"),
        "Participants and dates": ("Factual", "Communication dated", r"\b(?:sent|date|dated)\b"),
        "Execution, duration and deadlines": ("Factual", "Agreement execution recorded", r"\b(?:signed|executed)\b"),
        "Assertions and claims": ("Procedural", "Filing stated in pleading", r"\b(?:plaint|appeal|complaint|petition)\b.{0,65}\bfiled\b"),
    }
    for file in files:
        for item in file.findings:
            if item.group not in types:
                continue
            category, title, pattern = types[item.group]
            if not re.search(pattern, item.value, re.I):
                continue
            dates = list(dict.fromkeys(TIMELINE_DATE.findall(item.value)))
            if not dates:
                continue
            date = " / ".join(dates)
            sort_date, precision = normalize_date(date) if len(dates) == 1 else (None, "")
            yield Event(id=item.key, title=title, category=category, date=date, sort_date=sort_date or "",
                        description=item.value, parties=[], sources=[item.source],
                        status="document-supported" if precision == "day" and category == "Factual" else
                        "reported" if precision == "day" else "approximate")


def project(value, files):
    return {
        "Document": {file.id: entry(file.name, file.category + " · " + file.extraction)
                     for file in files},
        "Evidence finding": {row.claim.id: entry(row.claim.description, row.status.replace("_", " ") + " · " +
             row.explanation + (" · Professional review: " + row.professional.review.state + ". " +
                                ("Reconsideration requested. " if row.professional.review.reconsider else "") +
                                row.professional.review.rationale if row.professional.review else ""),
             unique_sources(row.claim.sources + [
                 source for link in row.supports + row.conflicts + row.qualifying for source in link.sources])) | {
                    "detail": row.revision} for row in value.findings},
        "Comparison": {row.id: entry(row.title, row.kind.replace("_", " ") + " · " + row.reason, row.first.sources + row.second.sources)
                       for row in value.comparisons},
        "Event": {row.id: entry(row.title, (row.date or "Date unconfirmed") + " · " + row.status + " · " + row.description,
                                 row.sources) for row in value.events},
        "Evidence gap": {fingerprint(row.title, row.issue): entry(row.title, row.reason + " " + row.action, row.sources) for row in value.gaps},
        "Legal issue": {item.id: entry(item.question, item.assessment + " " + " ".join(item.missing) + " " +
             ", ".join(cite.title + " " + cite.section + " " + cite.version for req in item.requirements for cite in req.sources),
             item.supporting + item.opposing) for item in value.issues},
        "Judgment finding": {item.key: entry(item.label, item.value + (
            " · Professional review: " + item.professional.review.state if item.professional.review else ""), [item.source])
            for group in value.judgment.values() for item in group},
        "Precedent": {item.citation: entry(item.title, item.relevance, item.sources) for item in value.precedents},
    }


def load_inquiry(db, case, user, services, *, include_graph=True):
    access = access_for(db, case, user)
    shared = identity(db, case, user, access)
    title = shared.title if shared else case.title
    value = Inquiry(title=title, shared=not access.owner)
    if not access.evidence and not access.timeline:
        value.notice = "Evidence analysis and chronology are outside the current sharing scope."
        return value
    files = files_for(db, case, user, access)
    court, material, kind, maharashtra = material_for(db, case, access, files)
    if court and access.owner:
        value.title = professional_title(court) or title
    if access.summary and access.description:
        value.summary = case.description[:1600]
    origins, readings, _, outcome, _, truncated = gather(db, case, {}, access=access, kind_hint=kind,
                                                        scope_text=material, excluded=tuple(file.id for file in court))
    scope = scope_for(db, case, user, access)
    cached = db.get(ProfessionalInvestigation, (case.id, user.id))
    verified, scans, findings, metrics, cap = verification(origins, cached, services.settings, scope)
    rows = {row.finding_id: row for row in db.scalars(select(ProfessionalReview).where(
        ProfessionalReview.case_id == case.id, ProfessionalReview.reader_id == user.id))}
    allowed = {file.id for file in files}
    active = set()

    def visible(state):
        recorded = state.get("scope", {})
        return recorded.get("investigation") == scope and (
            access.owner or set(recorded.get("documents", ())) <= allowed)

    def target(identifier, basis, original, sources):
        identifier = fingerprint("professional-investigation", identifier)
        active.add(identifier)
        saved = rows.get(identifier)
        review = (ReviewState.model_validate(saved.state | {"reconsider": saved.state["basis"] != basis})
                  if saved and visible(saved.state) else None)
        return ReviewTarget(id=identifier, basis=basis, original=original, sources=sources, review=review)

    if access.evidence:
        all_discrepancies = discrepancies(verified)
        qualifiers = defaultdict(list)
        for item in all_discrepancies:
            if item.kind == "unresolved_discrepancy":
                qualifiers[item.first.claim_id].append(item.second)
                qualifiers[item.second.claim_id].append(item.first)
        positions = {file.id for file in files if file.kind in ("notice", "pleading")}
        for item in verified:
            atom = item.claim.atom
            character = ("Party allegation" if atom.attribute in ("damage", "coverage") or
                         atom.source.document_id in positions else
                         "Reported account" if not atom.source.document_id else "Statement recorded in a document")
            links = list({link.claim_id: link for link in item.qualifying + qualifiers[item.claim.id]}.values())
            sources = unique_sources(item.claim.sources + [source for link in item.supports + item.conflicts + links for source in link.sources])
            value.findings.append(ClaimRecord(**item.model_dump(exclude={"qualifying"}), character=character,
                qualifying=links, professional=target(item.claim.id, fingerprint(item.revision,
                    [link.model_dump(mode="json") for link in links]), item.claim.description, sources)))
        for item in all_discrepancies:
            refs = unique_sources(item.first.sources + item.second.sources)
            matching = next((row for row in verified if row.claim.id == item.first.claim_id), None)
            event = matching.claim.atom.event if matching else ""
            significance = {
                "handover": "The date may affect possession and the operation of any agreed refund term. Confirm that both accounts refer to the same handover.",
                "deposit": "The amount may affect the balance due. Confirm the parties, transaction and any instalments.",
                "inspection": "The distinction may affect causation and the relevance of any warranty exclusion.",
                "purchase": "The difference may affect proof of the transaction, warranty timing or consideration.",
                "contract": "The discrepancy may affect the scope or timing of a contractual obligation.",
            }.get(event, "The difference may affect which account can support the material fact. Establish the context and independent record.")
            value.comparisons.append(Comparison(**item.model_dump(), significance=significance,
                professional=target(item.id, fingerprint(item.model_dump(mode="json", exclude={"comparison_type"})), item.reason, refs)))
        relevant = [file for file in readings if fits_case(file, kind, material)]
        value.gaps = evidence_gaps(kind, verified, all_discrepancies, relevant, outcome)
        if kind == "contract" and value.findings:
            terms = [row for row in value.findings if row.claim.atom.attribute == "obligation"]
            performance = [row for row in value.findings if row.claim.atom.attribute == "performance"]
            if not terms or not any(row.supports for row in performance):
                value.gaps.append(Gap(title="Contract term and performance record", issue="Alleged contractual breach",
                    reason="The reported obligation needs the signed term and independent proof of performance or non-performance.",
                    action="Obtain the signed agreement, amendments, delivery or acceptance records, and documented loss.",
                    priority="Important", target="documents",
                    claim_id=value.findings[0].claim.id, sources=value.findings[0].claim.sources,
                    could_be_questioned="Which signed clause describes the disputed obligation?"))
        if not court or value.findings:
            value.issues, value.arguments, value.procedure = research(kind, value.findings, value.gaps,
                                                                      services.retrieval, maharashtra)
            value.strategies = strategy_options(value.issues, value.arguments, value.gaps)
        for issue in value.issues:
            for claim in value.findings:
                if claim.claim.id in issue.claim_ids:
                    claim.issue_ids.append(issue.id)
        if not court:
            value.precedents = precedent_research(kind, value.findings, material, services.retrieval)
        for file in court:
            for finding in file.findings:
                if finding.group not in COURT_GROUPS or (finding.group == "Procedural history" and not access.timeline):
                    continue
                if finding.group == "Questions addressed":
                    value.issues.append(Issue(id=finding.key, question=finding.value, character="Issue framed in the judgment",
                        claim_ids=[], supporting=[finding.source], opposing=[], requirements=[], missing=[],
                        assessment="Compare the court’s framing with its reasons and operative decision in the same judgment."))
                result = value.judgment.setdefault(finding.group, [])
                if len(result) < 18:
                    result.append(CourtFinding(**finding.model_dump(exclude={"group"}), professional=target(
                        "judgment:" + finding.key, fingerprint(finding.model_dump(mode="json")),
                        finding.value, [finding.source])))
        if court:
            value.procedure.append({"title": "Judgment and further procedure", "assessment": (
                "Confirm the deciding court, operative order, service date and the applicable review or appeal rules before calculating a deadline."),
                "sources": []})

    if access.timeline:
        for event in build_timeline(verified):
            key = fingerprint(event.title, event.date, event.description, sorted(source.id for source in event.sources))
            value.events.append(Event(**event.model_dump(), id=key, category="Factual",
                professional=target(key, fingerprint(event.model_dump(mode="json")), event.description, event.sources)
                if access.evidence else None))
        for event in recorded_events([file for file in files if file not in court]):
            if access.evidence:
                event.professional = target(event.id, fingerprint(event.model_dump(mode="json")),
                                            event.description, event.sources)
            value.events.append(event)
        for file in court:
            parties = [item.value for item in file.findings if item.group == "Parties and roles" and item.label in
                       ("Appellant", "Respondent", "Petitioner", "Plaintiff", "Defendant")]
            decision = next((item for item in file.findings if item.label == "Decision date"), None)
            for row in file.findings:
                if row.group not in ("Procedural history", "Operative result") or row.label == "Earlier ruling quoted":
                    continue
                if row.group == "Operative result" and row.label != "Final disposition" and any(
                    item.label == "Final disposition" for item in file.findings
                ):
                    continue
                dates = list(dict.fromkeys(match[0] for match in COURT_DATE.finditer(row.value))) if row.group == "Procedural history" else []
                date = decision.value if row.group == "Operative result" and decision else dates[0] if len(dates) == 1 else ""
                sort_date, precision = court_date(date) if date else (None, "")
                sources = unique_sources([row.source, decision.source] if decision and row.group == "Operative result" else [row.source])
                value.events.append(Event(id=row.key, category="Procedural", title=row.label, date=date,
                    sort_date=sort_date or "", description=row.value, parties=parties, sources=sources,
                    status="document-supported" if precision == "day" else "approximate" if date else "unknown",
                    professional=target(row.key, fingerprint(row.value, [source.model_dump(mode="json") for source in sources]),
                                        row.value, sources) if access.evidence else None))
                hearing = HEARING_DATE.search(row.value) if file.kind == "order" and row.group == "Operative result" else None
                hearing_date = hearing[1] if hearing else ""
                hearing_sort, hearing_precision = court_date(hearing_date) if hearing_date else (None, "")
                if hearing_sort and hearing_date != date:
                    hearing_id = fingerprint(row.key, "scheduled-hearing")
                    value.events.append(Event(id=hearing_id, category="Procedural", title="Scheduled hearing",
                        date=hearing_date, sort_date=hearing_sort, description=row.value, parties=parties, sources=[row.source],
                        status="reported" if hearing_precision == "day" else "approximate",
                        professional=target(hearing_id, fingerprint(row.value, row.source.model_dump(mode="json")),
                                            row.value, [row.source]) if access.evidence else None))
        value.events.sort(key=lambda item: (not bool(item.date), not bool(item.sort_date), item.sort_date or item.title))
    if access.evidence:
        value.prior_reviews = [ReviewState.model_validate(row.state | {"reconsider": True})
                               for key, row in rows.items() if key not in active and visible(row.state)][:30]
        value.coverage = ("Research uses the validated public corpus. Check current law and subsequent treatment." if any(
            issue.requirements for issue in value.issues) or value.precedents else
            "Available public sources are insufficient to verify an applicable provision for the identified issues.")
    notices = []
    if not access.evidence:
        notices.append("Evidence analysis is outside the current sharing scope.")
    if not access.timeline:
        notices.append("The timeline is outside the current sharing scope.")
    if truncated or cap:
        notices.append("Atomic verification covers up to 600 authorized passages and 360 claims.")
    if any(file.extraction != "complete" for file in files):
        notices.append("Some records have incomplete extraction. Check the originals in Documents.")
    value.notice = " ".join(notices)
    current = project(value, files)
    report_facts = {key: rows for key, rows in current.items() if key != "Document"}
    basis = fingerprint(scope, value.title, value.summary, report_facts, [item.model_dump(mode="json") for item in value.issues],
                        value.model_dump(mode="json", include={"procedure"})["procedure"],
                        [item.model_dump(mode="json") for item in value.precedents],
                        [item.review.model_dump(mode="json") for item in value.review_targets() if item.review])
    value.revision = basis
    if cached is None:
        cached = ProfessionalInvestigation(case_id=case.id, reader_id=user.id, revision=basis, scope=scope,
                                          scans=scans, findings=findings, projection=current, updates=[], metrics=[metrics])
        db.add(cached)
    else:
        same_scope = cached.scope == scope
        same_history = same_scope and (access.owner or ("Document" in cached.projection and
                         set(cached.projection["Document"]) <= allowed))
        changes = compare(cached.projection, current) if same_scope and cached.projection != current else []
        if not same_history:
            cached.updates = []
        elif changes:
            from ..db import utc_now

            cached.updates = [{"at": utc_now().isoformat(), "changes": changes[:100]}, *cached.updates][:15]
        if cached.scans != scans or cached.findings != findings or not same_scope:
            cached.metrics = [metrics, *(cached.metrics if same_scope else [])][:30]
            cached.scans, cached.findings = scans, findings
        cached.revision, cached.scope, cached.projection = basis, scope, current
    value.changes = cached.updates
    for draft, saved in db.execute(select(Draft, ProfessionalDraftBasis).join(ProfessionalDraftBasis).where(
        Draft.case_id == case.id, Draft.author_id == user.id)):
        if saved.revision != basis and access.owner:
            value.stale_drafts.append({"id": draft.id, "title": draft.title})
    if include_graph and (access.evidence or access.timeline):
        saved = []
        if access.evidence:
            saved = [row for row in db.scalars(select(SavedResearch).where(
                SavedResearch.case_id == case.id, SavedResearch.reader_id == user.id,
            ).order_by(SavedResearch.created_at.desc()).limit(15)) if visible_scope(db, case.id, user, row.scope)]
        value.graph = build(value, files if access.evidence else [], saved)
    return value

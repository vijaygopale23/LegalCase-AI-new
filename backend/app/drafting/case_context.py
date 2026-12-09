import re
from dataclasses import dataclass

from ..documents.catalog import catalog
from ..intelligence.investigation.service import investigations
from ..intelligence.provider import fingerprint
from ..intelligence.resolution.legal import citation
from ..intelligence.resolution.service import plan_for
from ..legal.sources import checked_passage
from .registry import CONSUMER_FORMAT_REVIEW, FIELDS, GENERAL, GROUNDED, REGISTRY


@dataclass
class CaseContext:
    case: object
    overview: object
    files: list
    investigation: object
    plan: object
    kind: str
    local_sources: list
    existing_documents: tuple[str, ...] = ()

    def step(self, key):
        return next((step for step in self.plan.steps if step.key == key), None)

    def authority(self, key):
        return next((item for item in self.plan.authorities if item.key == key), None)

    def fields(self):
        preferred = next((item.label for item in self.plan.options if item.key == self.plan.preference.remedy), self.overview.outcome)
        alternatives = [item.label for item in self.plan.options if item.key in self.plan.preference.alternatives]
        if alternatives:
            preferred += ". If unavailable, please consider these alternatives: " + "; ".join(alternatives)
        return {"relief": preferred, "recipient": next((field.value for file in self.files
                if file.reading.kind == "invoice" and file.extraction == "complete" and file.review not in ("changed", "needs_review")
                for field in file.reading.findings if field.key == "seller"), "")}


def load_context(db, case, user, services):
    from ..api.preparation import snapshot

    _, overview = snapshot(db, case, user)
    files = catalog(db, case.id)
    investigation, _ = investigations(db, case, services.settings)
    plan = plan_for(db, case, services.settings, services.retrieval, files=files, investigation=investigation)
    kind = ("consumer" if any(item.key == "replacement" for item in plan.options) else
            "rental" if any(item.key == "deposit_return" for item in plan.options) else "other")
    sources = []
    if kind == "consumer" and overview.jurisdiction == "Maharashtra, India":
        for section, anchor in (("paper", r"A4/laser paper"), ("complaint-details", r"address|numbered paragraphs"),
                                ("verification", r"affidavits|representative must sign")):
            try:
                result = services.retrieval.search("consumer complaint " + section + " requirements", source_keys=("mh-consumer-preparation",), sections=(section,))
                sources.extend(citation(item, anchor).model_dump(mode="json") for item in result.passages
                               if item.source_key == "mh-consumer-preparation" and item.section == section and checked_passage(item)
                               and item.checksum and item.retrieved_on and re.search(anchor, item.text, re.I))
            except (OSError, ValueError, RuntimeError, TypeError):
                continue
    return CaseContext(case, overview, files, investigation, plan, kind, sources)


def recommendations(context: CaseContext):
    state = context.plan.preference.outcome
    active = state in ("unresolved", "partial")
    remedy = context.fields()["relief"]
    keys = []
    if active and context.kind == "consumer":
        diagnostic = context.step("technical_follow_up") or context.step("technical")
        if diagnostic and diagnostic.status in ("pending", "in_progress"):
            keys.append((diagnostic.key, "now", diagnostic.purpose))
        if diagnostic and diagnostic.status == "not_applicable" and any(file.reading.kind == "diagnosis" and
                file.extraction == "complete" and file.review not in ("needs_review", "changed") for file in context.files):
            keys.append(("reconsideration", "now", "A diagnostic record is available for the unresolved warranty issue."))
        keys.append(("complaint", "later" if context.step("written").status == "completed" else "now", "Your selected outcome is " + remedy.lower() + "."))
        keys.append(("complaint_email", "optional", "Send a concise written follow-up that records your requested outcome."))
        if context.authority("helpline"):
            keys.append(("grievance", "later" if context.step("helpline").status == "completed" else "now",
                         "The National Consumer Helpline can route the unresolved grievance."))
        if context.authority("commission"):
            for key in ("commission", "affidavit", "annexures", "chronology", "index"):
                keys.append((key, "later", "Available for review if you pursue the formal Commission route."))
        if diagnostic and diagnostic.status in ("pending", "in_progress"):
            keys.append(("inspection", "optional", "The cause of the reported malfunction remains open."))
    elif active and context.kind == "rental":
        keys.append(("refund_request", "now" if context.step("written").status != "completed" else "later",
                     "Your selected outcome is " + remedy.lower() + "."))
        deductions = context.step("deductions")
        if deductions.status in ("pending", "in_progress"):
            keys.append(("deductions", "now", deductions.purpose))
            if any(re.search(r"paint|clean|damage|repair", row.claim.description, re.I) for row in context.investigation.findings):
                keys.append(("repair_evidence", "now", "The evidence includes a claim about the condition of the property."))
        keys.append(("demand", "later", "Use the agreement and payment records before sending a formal demand."))
        if context.authority("rental-forum"):
            keys.append(("rental_review", "later", "Section 33 may help an adviser evaluate the forum for this particular relief."))
    elif active:
        keys.append(("written_request", "now", "A written request can clarify the other party’s position."))
    if active and context.kind != "other":
        keys.append(("settlement", "later" if context.kind == "rental" else "optional", "Use only if a written proposal suits your objective."))
    if context.files and not any(key == "annexures" for key, *_ in keys):
        keys.append(("annexures", "optional", "The case has records you can select for a supporting packet."))
    if context.investigation.timeline and not any(key == "chronology" for key, *_ in keys):
        keys.append(("chronology", "optional", "The case contains events with dates or distinct reported accounts."))
    return [describe(context, key) | {"stage": stage, "relevance": reason} for key, stage, reason in keys]


def describe(context, key):
    template = REGISTRY[key]
    authority = context.authority(template.official_topic)
    sources = [source.model_dump(mode="json") for source in authority.sources] if authority else []
    if key in ("commission", "affidavit", "annexures", "chronology", "index"):
        sources += context.local_sources
    grounded = bool(sources) and key in ("commission", "grievance")
    national_form = (key == "commission" and authority and authority.jurisdiction.startswith("National Consumer Commission"))
    fields = context.fields()
    return {
        "key": key, "title": template.name, "purpose": template.purpose, "when": template.when,
        "fields": [{"key": field, "label": FIELDS[field], "value": fields.get(field, "")} for field in template.fields],
        "status": "Information to confirm" if any(not fields.get(field) for field in template.fields) else "Available to prepare",
        "classification": GROUNDED if grounded else GENERAL, "authority": template.authority, "jurisdiction": template.jurisdiction,
        "version": template.version, "formatting": template.formatting + (" " + CONSUMER_FORMAT_REVIEW if key in ("commission", "affidavit") else ""),
        "sources": sources, "mandatory_sections": list(template.sections), "optional_sections": ["Selected supporting records"],
        "official_form": {"title": "National Commission complaint proforma", "classification": "Official prescribed form",
                          "link": "https://e-jagriti.gov.in/help-docs/cc"} if national_form else None,
    }


def reference(file):
    reading = file.reading
    date = next((row.value for row in reading.findings if row.key.endswith("_date") and row.value), "")
    source = reading.source
    return {"id": file.id, "name": file.name, "date": date, "description": reading.category,
            "location": source.locator if source else "", "revision": file.revision, "review": file.review,
            "extraction": file.extraction}


def case_version(context):
    return fingerprint(context.case.description, context.overview.model_dump(mode="json", exclude={"mode", "highlights", "notice"}),
                       [reference(file) for file in context.files], context.investigation.model_dump(mode="json"),
                       context.plan.model_dump(mode="json"))

import re
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel, Field

from ..documents.decoder import AMOUNT, DATE
from ..workbench.extract import normalize_date
from ..workbench.types import Source
from .interview import DEPOSIT, LOCAL, OUTSIDE, URGENT
from .investigation.extract import Origin, extract
from .matter import DEFECT, PRODUCT, PURCHASE, WARRANTY, identify_matter
from .numbers import monetary_facts


class Finding(BaseModel):
    label: str
    value: str
    state: Literal["reported", "document_record", "disputed", "unknown", "estimated"] = "reported"
    source: Source | None = None


class Action(BaseModel):
    title: str
    detail: str
    target: Literal["preparation", "documents", "legal-aid"]


class CrossFinding(BaseModel):
    label: str
    detail: str
    state: Literal["consistent", "potential_conflict", "uncertain", "context", "missing"]
    sources: list[Source]


class Overview(BaseModel):
    title: str
    category: str
    subtype: str
    location: str
    jurisdiction: str
    stage: str
    summary: str
    outcome: str
    facts: list[Finding]
    parties: list[Finding]
    events: list[Finding]
    issues: list[str]
    evidence: list[Source]
    questions: list[str]
    next_action: Action
    notice: str
    mode: Literal["local", "gemini", "fallback"] = "local"
    highlights: list[Source] = Field(default_factory=list)
    document_findings: list[CrossFinding] = Field(default_factory=list)
    records_available: int = 0
    records_required: int = 0
    supporting_documents: list[Source] = Field(default_factory=list)


class GeminiFocus(BaseModel):
    # The provider can select source excerpts only. It cannot introduce names, dates or conclusions.
    source_indices: list[int] = Field(max_length=3)


SENTENCES = re.compile(r"(?<=[.!?])\s+(?=[A-Z])|[\r\n]+")
WARRANTY_TERM = re.compile(r"\b\d{1,3}[- ](?:months?|years?)\b", re.I)
ELAPSED = re.compile(r"\b(after|within)\s+(\d{1,4})\s+days?\b", re.I)
VISITS = re.compile(r"\b(twice|once|\d{1,2}\s+(?:times?|visits?))\b", re.I)
SERVICE = re.compile(r"\b(?:service cent(?:re|er)|service visits?|job sheet|technician)\b", re.I)
DAMAGE = re.compile(r"\b(?:suspect\w*|alleg\w*|identified|because)\b.{0,45}\b(?:physical|impact|liquid|external)\s+damage\b", re.I)
SHEET = re.compile(r"\b(?:job sheet|service record)\b.*\b(?:does not|did not|no)\b.*\b(?:impact|damage)\b", re.I)
DENIED = re.compile(r"\b(?:has not approved|not (?:been )?approved|denied|declined|refused|rejected)\b", re.I)
OUTCOME = re.compile(r"\b(?:i|we)\s+(?:would like|want|seek|request|need|am asking for)\s+([^.!?\n]+)", re.I)
ANY_DATE = re.compile(DATE.pattern, re.I)


def clauses(sources: list[Source]) -> list[Source]:
    return [item.model_copy(update={"quote": text.strip()[:600]})
            for item in sources for text in SENTENCES.split(item.quote) if text.strip()]


def locate(text: str, supplied: str) -> tuple[str, str]:
    if supplied:
        place = supplied
    else:
        places = list(dict.fromkeys(match[0].title() for pattern in (LOCAL, OUTSIDE) for match in pattern.finditer(text)))
        if "Maharashtra" in places and len(places) == 2 and not OUTSIDE.search(text):
            places.remove("Maharashtra")
        if len(places) != 1:
            return "Location to confirm", "Jurisdiction to confirm"
        place = places[0]
    if LOCAL.search(place) and not OUTSIDE.search(place):
        return (place if "maharashtra" in place.lower() else place + ", Maharashtra"), "Maharashtra, India"
    return place, "Jurisdiction to confirm"


def first_match(sources, pattern, context=None):
    for item in sources:
        match = pattern.search(item.quote)
        if match and (context is None or context.search(item.quote)):
            return match[0], item
    return "", None


def recorded_amount(sources, context, excluded=None):
    for item in sources:
        for segment in re.split(r";\s*|,\s+", item.quote):
            if context.search(segment) and not (excluded and excluded.search(segment)):
                amounts = [value for value, _, purpose in monetary_facts(segment)
                           if purpose not in ("rent", "compensation", "tax", "repair")]
                if len(amounts) == 1:
                    return amounts[0], item
    return "", None


def finding(label, value, source=None, *, state=None) -> Finding:
    return Finding(label=label, value=value or "Unknown", source=source, state=state or (
        "document_record" if value and source and source.document_id else "reported" if value else "unknown"
    ))


def party(label: str, role: str, source=None, state=None) -> Finding:
    return finding(label, role, source, state=state)


def warranty_details(text: str, parts: list[Source]):
    product = PRODUCT.search(text)
    subject = product[0].lower() if product else "product"
    purchase, invoice = recorded_amount(parts, PURCHASE)
    warranty, policy = first_match(parts, WARRANTY_TERM, WARRANTY)
    defect = next((item for item in parts if DEFECT.search(item.quote)), None)
    elapsed = ELAPSED.search(defect.quote) if defect else None
    visits, visit_source = first_match(parts, VISITS, SERVICE)
    times = {"once": "1", "twice": "2"}.get(visits.lower(), visits.split()[0] if visits else "")
    visit_dates = {}
    for part in parts:
        if not SERVICE.search(part.quote):
            continue
        for item in extract(Origin(part, "product:" + subject, subject, "Citizen")):
            if (item.event, item.attribute) == ("service", "date") and len(item.normalized or "") == 10 and not item.approximate:
                visit_dates.setdefault(item.normalized, item)
    if not times and visit_dates:
        times = str(len(visit_dates))
        visit_source = next(iter(visit_dates.values())).source
    _, damage = first_match(parts, DAMAGE)
    _, denial = first_match(parts, DENIED, WARRANTY)
    _, sheet = first_match(parts, SHEET)
    warranty_value = ""
    if warranty:
        number, unit = warranty.lower().replace("-", " ").split()
        warranty_value = f"{number} {unit.rstrip('s')}{'s' if int(number) != 1 else ''}, subject to terms"
    facts = [
        finding("Purchase amount", purchase, invoice),
        finding("Reported warranty", warranty_value, policy),
        finding("Defect appeared within", elapsed[2] + " days" if elapsed else "", defect),
    ]
    if times or SERVICE.search(text):
        facts.append(finding("Service centre visits", times, visit_source))
    first_day, purchase_source = first_match(parts, ANY_DATE, PURCHASE)
    events = [finding("Purchase", first_day, purchase_source)]
    if defect:
        defect_day, _ = first_match([defect], ANY_DATE)
        start, precision = normalize_date(first_day)
        if defect_day:
            events.append(finding("Defect appeared", defect_day, defect))
        elif elapsed and start and precision == "day":
            try:
                estimated = date.fromisoformat(start) + timedelta(days=int(elapsed[2]))
                prefix = "By " if elapsed[1].lower() == "within" else ""
                events.append(finding("Defect appeared (calculated from purchase and elapsed time)",
                                      f"{prefix}{estimated.day} {estimated:%B %Y}", defect, state="estimated"))
            except OverflowError:
                events.append(finding("Defect appeared", "", defect))
        else:
            events.append(finding("Defect appeared", "", defect))
    if visit_dates:
        for item in visit_dates.values():
            events.append(finding("Service centre visit", item.value, item.source))
    elif times or visit_source:
        visit_date, _ = first_match([visit_source], ANY_DATE) if visit_source else ("", None)
        events.append(finding(f"Service centre visits ({times})", visit_date, visit_source))
    if denial:
        decision_date, _ = first_match([denial], ANY_DATE)
        events.append(finding("Warranty service not approved", decision_date, denial, state="disputed"))
    def date_key(item):
        parsed, _ = normalize_date(item.value.removeprefix("By "))
        return (parsed is None, parsed or "")

    events.sort(key=date_key)
    parties = [party("Citizen", f"Purchaser seeking help with the {subject}."), party("Retailer", f"Seller of the {subject}.")]
    if WARRANTY.search(text):
        parties.append(party("Company or warranty provider", damage.quote if damage else "Warranty coverage and decision to confirm.",
                             damage, "disputed" if damage else None))
    if SERVICE.search(text):
        parties.append(party("Service centre", "Inspected or serviced the product, as reported.", visit_source))
    problems = []
    for symptom, pattern in (("unexpected shutdowns", r"shut(?:ting)? down"), ("charging problems", r"charg"),
                             ("overheating", r"overheat"), ("leaking", r"leak")):
        if defect and re.search(pattern, defect.quote, re.I):
            problems.append(symptom)
    opening = f"The case concerns a purchased {subject}."
    if defect:
        opening = f"The citizen reports that the {subject} developed " + (
            " and ".join(problems) if problems else "a fault"
        ) + (f" {elapsed[1].lower()} {elapsed[2]} days." if elapsed else ".")
    unresolved = bool(re.search(r"not resolved|still (?:faulty|broken|shutting)|remains unresolved", text, re.I))
    summary = [opening]
    if times and unresolved:
        summary.append(f"The fault reportedly remained after {times} service visit{'s' if times != '1' else ''}.")
    if denial:
        summary.append("Warranty service was reportedly withheld" + (" because the company suspects damage." if damage else "."))
    if sheet:
        summary.append("The initial service record reportedly omits visible impact damage. The reason for the warranty decision remains to be checked.")
    summary.append("The written warranty and service findings can help clarify what happened and what remedy was offered.")
    return facts, parties, events, " ".join(summary)


def rental_details(text: str, parts: list[Source], claims, conflicts, timeline):
    facts = []
    retained = re.compile(r"\b(?:withh[eo]ld|kept|retained)\b", re.I)
    paid = re.compile(r"\b(?:paid|transferred|payment|receipt)\b", re.I)
    for label, event, attribute in (
        ("Security deposit", "deposit payment", "amount"),
        ("Amount withheld", "deposit refund", "amount"),
        ("Key handover date", "key handover", "date"),
    ):
        disputed = next((item for item in conflicts if item.first.event == event and item.first.attribute == attribute), None)
        selected = next((item for item in claims if item.event == event and item.attribute == attribute
                         and (label != "Amount withheld" or item.entity == "rental deposit:retained")), None)
        if disputed:
            facts.append(finding(label, f"{disputed.first.value} / {disputed.second.value}", disputed.first.source, state="disputed"))
        elif selected:
            facts.append(finding(label, selected.value, selected.source))
        else:
            context, excluded = (retained, paid) if label == "Amount withheld" else (paid, retained)
            value, source = recorded_amount(parts, context, excluded) if attribute == "amount" else ("", None)
            facts.append(finding(label, value, source))
    _, terms = first_match(parts, re.compile(r"refund|return", re.I), re.compile(r"clause|agreement|subject to|within", re.I))
    facts.append(finding("Reported refund terms", terms.quote if terms else "", terms))
    named = {}
    for role in ("Tenant", "Landlord"):
        match = re.search(r"\b" + role + r"\s*(?::\s*|\bis\s+)([^.;,\n]{2,65})", text, re.I)
        named[role] = match[1].strip() if match else role
    parties = [party(named["Tenant"], "Tenant requesting the return of the deposit."),
               party(named["Landlord"], "Rental provider. Check any stated reason for retaining the deposit.")]
    events = [finding(item.description, item.date, item.source, state=(
        "disputed" if item.status == "disputed" else "estimated" if item.precision != "day" else None
    )) for item in timeline[:6]]
    summary = "The case concerns the return of a rental security deposit."
    if facts[0].value != "Unknown":
        summary += f" The recorded deposit amount is {facts[0].value}."
    if conflicts:
        summary += " The records give different accounts. Compare the original payment and handover records before relying on a disputed value."
    summary += " The rental agreement, condition at handover and any written reasons for deductions can help clarify the unresolved refund."
    return facts, parties, events, summary


CONSUMER_DOCUMENTS = (
    ("Purchase invoice", re.compile(r"\b(?:invoice|tax receipt|purchase receipt)\b", re.I)),
    ("Written warranty terms", re.compile(r"\b(?:warranty (?:policy|terms|certificate|card)|limited warranty covers|coverage and exclusions)\b", re.I)),
    ("Service records", re.compile(r"\b(?:job sheet|service report|service record|repair order)\b", re.I)),
    ("Diagnostic report", re.compile(r"\b(?:diagnostic report|inspection report|technical assessment)\b", re.I)),
    ("Written warranty decision", re.compile(r"\b(?:final (?:written )?decision|warranty decision|warranty rejection)\b", re.I)),
)


def assess(context, material, location, outcome, evidence, timeline, claims, conflicts) -> Overview:
    sources = [item for item, _ in material.sources]
    parts = clauses(sources)
    account = "\n".join([context.description, *(turn.answer for turn in context.turns)])
    # Classify from the reported matter first. Use documents when the account has no recognizable topic.
    matter = identify_matter(account)
    if matter.key == "other":
        matter = identify_matter(material.scope_text)
    place, jurisdiction = locate(account or material.scope_text, location or next(
        (item.answer for item in context.turns if item.key == "location"), ""
    ))
    explicit_outcome = OUTCOME.search(account)
    desired = outcome or next((item.answer for item in context.turns if item.key == "outcome"), "")
    if not desired and explicit_outcome:
        objective = explicit_outcome[1][:500].strip()
        desired = objective[:1].upper() + objective[1:]
    questions = [item.text for item in context.questions][:5]
    known_documents = [item for group in material.documents.values() for item in group if item.document_id]
    if matter.key == "warranty":
        facts, parties, events, summary = warranty_details(account or material.scope_text, parts)
        document_text = "\n".join(f"{item.title}\n{item.quote}" for item in sources if item.document_id)
        missing = [label for label, pattern in CONSUMER_DOCUMENTS if not pattern.search(document_text)]
        issues = [f"Find the {label.lower()}." for label in missing]
        issues.extend(question for question in questions if question not in issues)
        reason = ("These records can document the purchase terms and the reported warranty decision."
                  if DENIED.search(account) else "These records can help explain the purchase terms and any diagnosis or service work.")
        action = Action(title="Collect or request the warranty records",
                        detail="Prioritize " + ", ".join(label.lower() for label in missing) + ". " + reason,
                        target="documents") if missing else Action(
            title="Compare the warranty and service findings",
            detail="Check the diagnosis against the written exclusions and record where the accounts differ.", target="preparation")
    elif matter.key == "rental":
        facts, parties, events, summary = rental_details(account, parts, claims, conflicts, timeline)
        missing = [item for item in evidence if item.status == "missing" and item.key != "statement"]
        issues = [item.detail for item in missing] + [item.explanation for item in conflicts[:2]] + questions
        action = (Action(title=f"Find {missing[0].title.lower()}", detail=missing[0].detail, target="documents")
                  if missing else Action(title="Check the refund and handover records",
                                      detail="Compare dates, amounts and the stated reasons for deductions.", target="preparation"))
    else:
        facts = []
        parties = []
        events = [finding(item.description, item.date, item.source, state="estimated" if item.precision != "day" else None)
                  for item in timeline[:6]]
        summary = context.description.strip()[:650] or f"The reported issue concerns {matter.subtype.lower()}."
        labels = {"purchase": "Purchase amount", "refund": "Refund mentioned", "compensation": "Compensation mentioned", "costs": "Expenses mentioned"}
        seen = set()
        for part in parts:
            for raw, normalized, purpose in monetary_facts(part.quote):
                if purpose in labels and (purpose, normalized) not in seen:
                    facts.append(finding(labels[purpose], raw, part))
                    seen.add((purpose, normalized))
        issues = questions or ["Identify the people or organizations involved and what each said or did."]
        action = Action(title="Clarify the sequence of events", detail=issues[0], target="preparation")
    if not desired:
        issues.append("Confirm what outcome you want.")
    if jurisdiction == "Jurisdiction to confirm":
        issues.append("Confirm where the incident happened.")
    notice = ("Factual preparation only. The verified legal corpus does not cover this issue or location."
              if context.scope != "maharashtra_rental" else
              "Reported details and document records require review. Selected Maharashtra rental sources are available in Resolution.")
    if URGENT.search(account):
        action = Action(title="Get urgent help", detail="Use the emergency and legal aid contacts for immediate assistance.",
                        target="legal-aid")
        notice = "The case description indicates a potentially urgent situation."
    stage = ("Archived" if context.case.status == "closed" else "Urgent help" if action.target == "legal-aid" else
             "Gather evidence" if action.target == "documents" else
             "Review evidence" if known_documents else "Clarify details")
    stored_title = context.case.title
    title = stored_title if stored_title and stored_title != identify_matter(context.description).title else matter.title
    return Overview(title=title,
                    category=matter.category if matter.key != "other" else context.case.category,
                    subtype=matter.subtype, location=place, jurisdiction=jurisdiction, stage=stage, summary=summary,
                    outcome=desired or "Outcome to confirm", facts=facts, parties=parties, events=events,
                    issues=list(dict.fromkeys(issues))[:8], evidence=known_documents, questions=questions,
                    next_action=action, notice=notice)

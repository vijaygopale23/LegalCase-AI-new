import re
from collections import defaultdict
from dataclasses import dataclass

from ..numbers import monetary_facts
from ...documents.reading import Entry
from ...workbench.extract import APPROXIMATE, TIMELINE_DATE, normalize_amount, normalize_date, party_names
from ...workbench.types import Source
from ..matter import PRODUCT
from ..provider import fingerprint
from .types import Atom, Claim

EVENTS = {
    "delivery_due": "Promised delivery date", "acknowledgement": "Acknowledgement of earlier request",
    "purchase": "Purchase", "defect": "Reported defect", "service": "Service visit",
    "inspection": "Inspection", "support": "Contact with support", "denial": "Warranty decision",
    "diagnostic_request": "Request for diagnostic findings", "deposit": "Deposit payment",
    "handover": "Key handover", "move_out": "Move-out", "refund_request": "Refund request",
    "deduction": "Deposit deduction", "refund": "Deposit refund", "agreement": "Rental agreement",
    "incident": "Reported event", "contract": "Contractual performance", "diagnosis": "Technical examination",
    "rent": "Rent", "compensation": "Compensation", "remedy": "Requested remedy", "warranty_terms": "Warranty terms",
}
PATTERNS = {
    "acknowledgement": r"(?:confirm\w*|acknowledg\w*).{0,55}(?:refund request|request (?:was|had been) sent|receipt of (?:the )?request)",
    "delivery_due": r"\b(?:delivery (?:was )?(?:due|deadline|promised|scheduled)|promised delivery|deliver(?:ed|y)? by|agreed delivery date)\b",
    "diagnostic_request": r"(?:requested?|ask(?:ed)?|seeking).{0,42}(?:diagnos\w*|inspection report|supporting evidence)",
    "denial": r"warranty.{0,38}(?:not (?:been )?approved|refus\w*|denied|declin\w*|reject\w*)|(?:not (?:been )?approved|denied|declined|refused|rejected).{0,32}warranty",
    "support": r"(?:contact\w*|wrote|called|emailed|messaged).{0,48}(?:support|manufacturer|customer care)",
    "service": r"(?:visited|visit|inspection|inspected|service centre|service center|job sheet|job card|repair attempt)",
    "defect": r"(?:charging problem|charging issue|charg\w* problem|shut(?:s|ting)? down|started malfunctioning|stopped working|overheat|defect|developed a fault)",
    "purchase": r"\b(?:bought|purchased|purchase date|invoice date|date of sale)\b",
    "handover": r"\b(?:keys?\s+(?:for\s+[^.;\n]{2,90}?\s+)?(?:were\s+)?(?:(?:not|never)\s+)?(?:returned|received)|(?:returned?|gave back)\s+(?:the\s+)?keys|hand(?:ed)?\s*over|handover)\b",
    "move_out": r"\b(?:mov(?:ed|ing)\s+out|vacat\w*)\b",
    "refund_request": r"(?:asked|requested?|demanded).{0,38}(?:refund|return.{0,25}deposit)|(?:refund|deposit) request",
    "deduction": r"\b(?:withheld|retained|deduct\w*|kept)\b",
    "refund": r"\b(?:refunded|returned (?:the )?deposit|repaid)\b",
    "deposit": r"\b(?:paid|pay(?:ment)?|received|transferred).{0,70}\b(?:deposit|security amount)\b|(?:deposit|security amount).{0,65}(?:paid|payment|received|receipt)",
}
FIELD_EVENT = {
    "purchase_date": ("purchase", "date"), "purchase_amount": ("purchase", "amount"),
    "warranty_period": ("purchase", "warranty"), "deposit_amount": ("deposit", "amount"),
    "payment_date": ("deposit", "date"), "handover_date": ("handover", "date"),
    "visit_date": ("service", "date"), "damage": ("inspection", "damage"),
    "refund": ("agreement", "refund_terms"),
    "rent_amount": ("rent", "amount"), "warranty_exclusion": ("warranty_terms", "exclusion"),
    "warranty_repair": ("warranty_terms", "repair_condition"), "warranty_replacement": ("warranty_terms", "replacement_condition"),
}
TOKENS = {
    "charging": r"charg\w* (?:problem|issue|fault|failure)|(?:would|does|did) not charge",
    "shutdown": r"shut(?:s|ting)? down|unexpected shutdown",
    "overheating": r"overheat\w*",
}
DURATION = re.compile(r"\b(\d{1,3})[- ](months?|years?)\b", re.I)
PAID_FOR_GOODS = re.compile(
    r"\bpaid\b.{0,40}\bfor\s+(?!(?:(?:the|some|an?)\s+)?"
    r"(?:repairs?|shipping|delivery|labou?r|installation|inspection|office fees?|rent|tax)\b)\w", re.I)
ONSET = re.compile(r"\b(after|within)\s+(\d{1,4})\s+days?\b", re.I)
POSSIBLE_DAMAGE = re.compile(r"(?:suspect\w*|possible|alleg\w*|may (?:have|be)|due to|caused by).{0,42}(?:physical|internal|liquid|impact)\s+damage", re.I)
EXTERNAL_DAMAGE = re.compile(r"\b(?:no|not|without)\b.{0,44}\b(?:visible|external|impact)\b.{0,36}\bdamage\b", re.I)
DIAGNOSTIC_NO_DAMAGE = re.compile(r"\bno\s+(?:evidence of\s+)?(?:internal(?:\s+(?:or|and)\s+external)?|external)\s+(?:physical\s+)?damage\b.{0,55}\b(?:detected|found|observed|identified)\b", re.I)
DIAGNOSTIC_CAUSE = re.compile(r"\b(?:attributed to|caused by|traced to|diagnosis\s*:)\s*.{4,145}", re.I)
SPLIT = re.compile(r"[;\n]+|(?<=[.!?])\s+(?=[A-Z])|,\s*(?:and|but|while)\s+|\s+(?:and|but)\s+"
                   r"(?=(?:it|the landlord|the keys|I|we|the company|returned|moved|contacted|paid)\s)", re.I)
VISIT = re.compile(r"\b(first|second|third|fourth)\s+(?:service\s+(?:centre\s+)?)?(?:visit|inspection)\b", re.I)
VARIANT = re.compile(r"\b(?:installment|instalment|partial payment|top.up|additional deposit|separate deposit)\b", re.I)
CONTRACT_REFERENCE = re.compile(r"\b(?:agreement|contract|purchase order)\s+(?:ref(?:erence)?\.?|no\.?|number)\s*[:#]?\s*([A-Z0-9][A-Z0-9/-]{2,35})\b", re.I)


@dataclass(frozen=True)
class Origin:
    source: Source
    entity: str
    subject: str
    party: str
    record: str = ""
    fields: tuple[Entry, ...] = ()
    reference: str = ""
    hint: str = ""
    reading_needs_review: bool = False


def normalize(attribute: str, value: str) -> str | None:
    if attribute in ("amount", "agreed_amount", "obligation_amount"):
        return normalize_amount(value)
    if attribute == "date":
        return normalize_date(value)[0]
    if attribute == "warranty":
        duration = DURATION.search(value)
        if duration:
            return str(int(duration[1]) * (12 if duration[2].lower().startswith("year") else 1))
        return None
    if attribute == "refund_terms":
        window = re.search(r"\bwithin\s+(\d{1,4})\s+days?\b", value, re.I)
        if window and re.search(PATTERNS["handover"], value, re.I):
            return f"handover:{int(window[1])}"
    return re.sub(r"\s+", " ", value).lower().strip(". ")


def field_event(field: Entry, record: str) -> tuple[str, str] | None:
    if field.key == "deposit_amount" and record != "deposit":
        return ("agreement", "agreed_amount") if record == "agreement" else None
    if field.key == "payment_date" and record != "deposit":
        return None
    if field.key == "refund" and record != "agreement":
        return None
    return FIELD_EVENT.get(field.key)


def extract(origin: Origin) -> list[Atom]:
    atoms: list[Atom] = []
    text = origin.source.quote
    rental = origin.entity.startswith("deposit")
    for fragment in re.split(r",?\s+(?:with|and|for)\s+(?=(?:an?\s+)?(?:agreed |promised |scheduled )?delivery (?:date|deadline|due|by))|" + SPLIT.pattern, text, flags=SPLIT.flags):
        fragment = fragment.strip()
        if len(fragment) < 3:
            continue
        citation = origin.source.model_copy(update={"quote": fragment[:650]})
        product = PRODUCT.search(fragment)
        entity = "product:" + product[0].lower().removeprefix("mobile ") if product and not rental else origin.entity
        subject = product[0].lower() if product and not rental else origin.subject
        party = origin.party
        if rental and re.search(r"\blandlord\b.{0,25}\b(?:claims?|says?|reports?)\b", fragment, re.I):
            party = "Landlord"
        elif rental and origin.source.document_id:
            actor = re.match(r"\s*(?:the\s+)?(tenant|landlord)\s+(?:states?|says?|reports?|claims?)\b", fragment, re.I)
            if actor:
                party = party_names(fragment).get(actor[1].casefold(), actor[1].title())

        def add(event, attribute, value, *, qualifier="", approximate=False, source=citation):
            if VARIANT.search(source.quote) and event == "deposit":
                qualifier = "separate payment"
            normalized = normalize(attribute, value)
            atoms.append(Atom(entity=entity, subject=subject, party=party, event=event, attribute=attribute, value=value,
                              normalized=normalized, qualifier=qualifier,
                              reference=origin.reference if rental or event in ("purchase", "contract") else "",
                              source=source, record=origin.record, approximate=approximate,
                              reading_needs_review=origin.reading_needs_review))

        possible = POSSIBLE_DAMAGE.search(fragment)
        visible = EXTERNAL_DAMAGE.search(fragment)
        dates = TIMELINE_DATE.findall(fragment)
        money = monetary_facts(fragment)
        amounts = [value for value, _, _ in money]
        event = next((key for key, pattern in PATTERNS.items() if re.search(pattern, fragment, re.I)), "")
        if not event and not rental and PAID_FOR_GOODS.search(fragment) and any(not purpose or purpose == "purchase" for _, _, purpose in money):
            event = "purchase"
        diagnostic = origin.record in ("diagnosis", "technical") and bool(origin.source.document_id)
        if diagnostic and dates and re.search(r"\b(?:(?:examined|examination|test(?:ed|ing)?|inspect\w*|report date)\b|date\s*:)", fragment, re.I):
            event = "diagnosis"
        elif event == "service" and (possible or visible) and not dates:
            event = "inspection"
        if not event and origin.record in ("invoice", "job", "decision", "handover", "deduction", "deposit"):
            event = {"invoice": "purchase", "job": "service", "decision": "denial"}.get(origin.record, origin.record) if dates else ""
        if not event and origin.hint in EVENTS and (dates or amounts):
            event = origin.hint
        if origin.record == "agreement" and event in ("deposit", "deduction", "refund", "handover"):
            event = ""
        if event == "deduction" and not rental:
            event = ""
        visit = VISIT.search(fragment)
        qualifier = visit[1].lower() if visit and event == "service" else ""
        if event == "deduction":
            charges = [key for key in ("painting", "cleaning", "repairs", "utilities") if re.search(key, fragment, re.I)]
            qualifier = charges[0] if len(charges) == 1 else "deduction total" if re.search(r"\btotal\b", fragment, re.I) else "unspecified deduction"
        if event == "purchase" and re.search(PATTERNS["purchase"], fragment, re.I):
            add(event, "occurred", "purchase reported")
        if event in ("handover", "move_out", "service", "support", "denial", "diagnostic_request", "refund_request") and re.search(
            PATTERNS[event], fragment, re.I
        ) and not (event == "handover" and re.search(r"\b(?:report|confirmation)\b.{0,20}\b(?:not attached|unavailable)\b", fragment, re.I)) and (
            event != "service" or bool(dates) or bool(re.search(r"\b(?:visit\w*|inspected|inspection|repair attempt)\b", fragment, re.I))
        ):
            add(event, "occurred", fragment[:230], qualifier=qualifier)
        if event == "handover" and len(dates) == 1:
            exact = normalize_date(dates[0])[0]
            if exact and len(exact) == 10 and re.search(r"\bkeys?\b", fragment, re.I) and re.search(
                r"\b(?:returned|received|gave back|not return|never return)\b", fragment, re.I
            ) and not APPROXIMATE.search(fragment):
                denied = re.search(r"\b(?:not|never)\s+(?:return\w*|receiv\w*)\b", fragment, re.I)
                add(event, "key_return", "Keys were not returned" if denied else "Keys were returned", qualifier=exact)
        if dates:
            distinct = list(dict.fromkeys(dates))
            if event or not origin.source.document_id:
                uncertain = bool(APPROXIMATE.search(fragment) or len(distinct) != 1 or
                                 re.search(r"\b(?:due|scheduled|would|should|will)\b", fragment, re.I))
                if event == "service" and len(distinct) == 2 and not qualifier and re.search(r"\band (?:again|then) on\b", fragment, re.I):
                    for day in distinct:
                        add(event, "date", day, approximate=bool(APPROXIMATE.search(fragment)))
                else:
                    add(event or origin.hint or "incident", "date", " / ".join(distinct), qualifier=qualifier, approximate=uncertain)
        for value, _, purpose in money:
            if purpose in ("tax", "repair") or not purpose and len(money) != 1:
                continue
            purpose = purpose or event
            if purpose == "deposit" and event == "deduction":
                purpose = event
            if purpose in ("deposit", "rent", "deduction") and not rental:
                continue
            if purpose == "purchase" and rental and event != "purchase":
                continue
            conditional = APPROXIMATE.search(fragment) or re.search(r"\b(?:requested?|due|estimated|seeks?|claiming|proposed|shall pay)\b", fragment, re.I)
            if purpose in ("purchase", "deposit", "refund", "deduction", "rent", "compensation"):
                agreement = origin.record == "agreement" and purpose == "deposit"
                add("agreement" if agreement else purpose, "agreed_amount" if agreement else "amount", value,
                    qualifier=qualifier if purpose == event else "", approximate=bool(conditional) and not agreement)
        if rental and origin.hint == "deposit" and len(amounts) == 1:
            add("deposit", "amount", amounts[0])
        duration = DURATION.search(fragment)
        if not rental and duration and re.search(r"warranty|guarantee", fragment, re.I):
            add("purchase", "warranty", duration[0])
        faults = [name for name, pattern in TOKENS.items() if re.search(pattern, fragment, re.I)]
        if faults and not rental:
            for fault in faults:
                add("defect", "fault", fault)
            onset = ONSET.search(fragment)
            if onset:
                add("defect", "onset", f"{onset[1].lower()} {onset[2]} days")
        if possible and not rental:
            add("inspection", "damage", "Physical damage may be present or may have caused the malfunction")
        if diagnostic and DIAGNOSTIC_NO_DAMAGE.search(fragment):
            add("inspection", "diagnostic_damage", fragment[:245])
        elif visible and not rental:
            add("inspection", "external_condition", "No visible external impact damage was recorded")
        if diagnostic and DIAGNOSTIC_CAUSE.search(fragment) and re.search(r"\b(?:malfunction|fault|failure|charging|shutdown|defect)\b", fragment, re.I):
            add("diagnosis", "diagnostic_cause", fragment[:245])
        if event == "denial" and not rental:
            add("denial", "coverage", "Whether a stated warranty exclusion applies")
        if re.search(r"\b(?:want|seek|request|demand)\b.{0,38}\b(?:replacement|refund|repair|compensation)\b", fragment, re.I):
            add("remedy", "requested_outcome", fragment[:240])
        if origin.hint == "handover" and dates:
            add("handover", "date", dates[0])
        if rental and re.search(r"\b(?:painting|cleaning|repairs)\b", fragment, re.I) and re.search(r"\b(?:damag|repair|deduct|cost)\w*", fragment, re.I):
            add("deduction", "reason", fragment[:180], qualifier=qualifier)
        if origin.record == "professional-contract":
            term = re.search(r"\b(?:clause|section)\s+([\d.]+)\b", fragment, re.I)
            qualifier = "clause " + term[1] if term else ""
            obligation = re.search(r"\b(?:shall|must|agreed to|undertook to|required to)\b", fragment, re.I)
            if obligation:
                add("contract", "obligation", fragment[:250], qualifier=qualifier)
                action = re.search(r"\b(deliver|pay|complete|refund)\b", fragment[obligation.end():], re.I)
                delay = re.search(r"\bwithin\s+(\d{1,3})\s+(calendar days?|business days?|working days?|days?)\s+(?:after|of|from)\s+(acceptance|delivery|execution|payment|receipt|signature)\b",
                                  fragment, re.I)
                if term and origin.reference and action and delay:
                    unit = delay[2].lower().rstrip("s")
                    format_key = f"{qualifier} {action[1].lower()} {unit} from {delay[3].lower()}"
                    add("contract", "obligation_window", delay[1], qualifier=format_key, approximate=bool(APPROXIMATE.search(fragment)))
                if term and origin.reference and action and action[1].lower() in ("pay", "refund") and len(amounts) == 1:
                    add("contract", "obligation_amount", amounts[0], qualifier=f"{qualifier} {action[1].lower()}",
                        approximate=bool(APPROXIMATE.search(fragment)))
            elif re.search(r"\b(?:breach\w*|failed to|did not deliver|performed|completed|delivered|due date)\b", fragment, re.I):
                add("contract", "performance", fragment[:250], qualifier=qualifier)

    for field in origin.fields:
        mapping = field_event(field, origin.record)
        if not mapping:
            continue
        event, attribute = mapping
        if field.key == "damage" and not POSSIBLE_DAMAGE.search(field.source.quote):
            continue
        value = "Physical damage may be present or may have caused the malfunction" if field.key == "damage" else field.value
        if any(atom.event == event and atom.attribute == attribute and atom.normalized == normalize(attribute, value) for atom in atoms):
            continue
        if field.key == "visit_date" and any(atom.event == event and atom.attribute == "date" for atom in atoms):
            continue
        atoms.append(Atom(entity=origin.entity, subject=origin.subject, party=origin.party, event=event, attribute=attribute,
                          value=value, normalized=normalize(attribute, value), reference=origin.reference if rental or event == "purchase" else "",
                          source=field.source, record=origin.record, reading_needs_review=origin.reading_needs_review))
    return atoms


def description(atom: Atom) -> str:
    if atom.attribute == "occurred":
        return f"The citizen purchased a {atom.subject}." if atom.event == "purchase" and atom.party == "Citizen" else (
            f"Purchase of {atom.subject}" if atom.event == "purchase" else atom.value)
    if (atom.event, atom.attribute) == ("purchase", "amount"):
        return f"The purchase price of the {atom.subject} was {atom.value}."
    if atom.attribute == "date":
        return f"{EVENTS[atom.event]} date: {atom.value}"
    if atom.attribute == "warranty":
        return f"The {atom.subject} was described as having a {atom.value} warranty."
    if atom.attribute == "fault":
        return f"The {atom.subject} reportedly developed {atom.value} problems."
    if atom.attribute == "onset":
        return f"The reported defect appeared {atom.value} of purchase."
    if atom.attribute in ("agreed_amount", "amount"):
        return f"{EVENTS[atom.event]} amount: {atom.value}"
    if atom.attribute == "obligation_window":
        return f"Recorded time allowance of {atom.value} ({atom.qualifier})"
    if atom.attribute == "obligation_amount":
        return f"Recorded contractual amount of {atom.value} ({atom.qualifier})"
    return atom.value


def group_claims(atoms: list[Atom]) -> list[Claim]:
    grouped = defaultdict(list)
    for atom in atoms:
        key = fingerprint(atom.entity, atom.event, atom.attribute, atom.qualifier, atom.reference,
                          atom.normalized or atom.value.casefold(), atom.party.casefold(), atom.approximate)
        grouped[key].append(atom)
    return [
        Claim(id=key, description=description(group[0]), atom=group[0],
              sources=list({(item.source.id, item.source.quote): item.source for item in group}.values()))
        for key, group in grouped.items()
    ]

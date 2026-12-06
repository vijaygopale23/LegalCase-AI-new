import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from ..documents.decoder import AMOUNT, DATE
from ..intelligence.provider import fingerprint
from .types import Source, Statement

NAMED_ROLE = re.compile(r"\b(tenant|landlord|licensee)\s*(?:is\s+|:\s*)([^.;:\n]{2,70})", re.I)
EVENTS = (
    ("key handover", re.compile(r"\b(?:hand(?:ed)?\s*over|handover|returned?\s+(?:the\s+)?keys|keys?\s+(?:were\s+)?(?:returned|received)|vacat\w*|mov(?:ed|ing) out)\b", re.I)),
    ("deposit payment", re.compile(r"\b(?:paid|pay(?:ment|able)|receiv(?:ed|e)|transferred|amount paid)\b", re.I)),
    ("deductions", re.compile(r"\b(?:deduct\w*|paint\w*|clean\w*|repair\w*|damages)\b", re.I)),
    ("deposit refund", re.compile(r"\b(?:refund\w*|withh[eo]ld\w*|return(?:ed)?\s+(?:the\s+)?deposit)\b", re.I)),
    ("rental agreement", re.compile(r"\b(?:agreement|rent(?:al)? term|registration)\b", re.I)),
)
DEPOSIT = re.compile(r"\b(?:deposit|security amount)\b", re.I)
INVOICE = re.compile(r"\b(?:invoice|itemised bill|itemized bill|receipt for repairs)\w*\b", re.I)
SENT = re.compile(r"\b(?:sent|provided|supplied|shared|received|given|attached)\b", re.I)
NEGATED_ACTION = re.compile(r"\b(?:never|not)\b.{0,24}\b(?:sent|provided|supplied|shared|received|given|attached|paid|returned|handed)\b", re.I)
SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z₹])|[\n;]+")
YEAR_FIRST = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MONTH_YEAR = re.compile(r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}\b", re.I)
TIMELINE_DATE = re.compile(
    rf"{DATE.pattern}|{MONTH_YEAR.pattern}|\b(?:yesterday|today|tomorrow|(?:last|next|this)\s+"
    r"(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|week|month|year))\b",
    re.I,
)
OTHER_CURRENCY = re.compile(r"(?:USD|EUR|GBP|\$|€|£)\s*\d[\d,.]*", re.I)
MULTIPLE = re.compile(r"\b(?:second|another|separate|additional|top.up|installment|instalment|partial|first instalment)\b", re.I)
APPROXIMATE = re.compile(r"\b(?:around|about|roughly|approximately|sometime|between|early|late)\b", re.I)
CONDITIONAL = re.compile(r"\b(?:if|will|would|should|may|due|scheduled|expected|by|before|until)\b", re.I)


def normalize_date(value: str) -> tuple[str | None, str]:
    cleaned = value.strip().rstrip(".")
    if YEAR_FIRST.fullmatch(cleaned):
        try:
            return date.fromisoformat(cleaned).isoformat(), "day"
        except ValueError:
            return None, "uncertain"
    if MONTH_YEAR.fullmatch(cleaned):
        try:
            return datetime.strptime(cleaned.title(), "%B %Y").date().isoformat()[:7], "month"
        except ValueError:
            return None, "uncertain"
    for pattern in ("%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(cleaned.title(), pattern).date().isoformat(), "day"
        except ValueError:
            continue
    if re.fullmatch(r"\d{1,2}[/-]\d{1,2}[/-]\d{4}", cleaned):
        day, month, year = map(int, re.split("[/-]", cleaned))
        if day <= 12 and month <= 12 and day != month:
            return None, "ambiguous"
        try:
            return date(year, month, day).isoformat(), "day"
        except ValueError:
            return None, "uncertain"
    return None, "uncertain"


def normalize_amount(value: str) -> str | None:
    compact = value.strip().upper()
    match = re.fullmatch(r"(₹|RS\.?|INR|USD|EUR|GBP|\$|€|£)\s*(\d[\d,]*(?:\.\d{1,2})?)", compact)
    if not match:
        return None
    marker, amount = match.groups()
    currency = {"₹": "INR", "RS": "INR", "RS.": "INR", "$": "USD", "€": "EUR", "£": "GBP"}.get(marker, marker)
    try:
        return f"{currency} {Decimal(amount.replace(',', '')):.2f}"
    except InvalidOperation:
        return None


def party_names(text: str) -> dict[str, str]:
    names = {}
    for match in NAMED_ROLE.finditer(text):
        name = re.split(r"\s+(?:and|who|in)\s+", match[2], maxsplit=1, flags=re.I)[0].strip()
        if name and name.casefold() not in ("the", "a", "my", "i"):
            names[match[1].lower()] = name
    return names


def attributed_party(text: str, kind: str, names: dict[str, str], fallback: str) -> str:
    explicit = re.search(r"^\s*(?:the\s+)?(tenant|landlord|licensee)\s+(?:states?|says?|reports?|claims?|alleges?)\b", text, re.I)
    role = explicit[1].lower() if explicit else {"statement": "tenant"}.get(kind)
    if role:
        return names.get(role, role.title())
    return fallback


def claims_for(source: Source, kind: str, names: dict[str, str], fallback: str, *, rental: bool) -> list[Statement]:
    claims = []
    for sentence in SENTENCE.split(source.quote):
        sentence = sentence.strip()
        if len(sentence) < 12:
            continue
        citation = source.model_copy(update={"quote": sentence[:600]})
        matches = [(event, pattern.search(sentence)) for event, pattern in EVENTS]
        events = [event for event, match in matches if match]
        # Mixed clauses cannot safely identify which amount or date belongs to which event.
        event = events[0] if len(events) == 1 else "reported statement"
        if kind == "payment" and event == "reported statement" and DEPOSIT.search(sentence) and len(events) <= 1:
            event = "deposit payment"
        # A generic paid amount could be rent, fees, or repairs. Require explicit deposit context.
        if event == "deposit payment" and not (DEPOSIT.search(sentence) or kind == "payment"):
            event = "reported statement"
        entity = "rental deposit" if rental and event != "reported statement" and not MULTIPLE.search(sentence) else source.id
        if entity == "rental deposit" and event == "deductions":
            categories = [key for key, pattern in (
                ("painting", r"paint"), ("cleaning", r"clean"), ("repairs", r"repair|damag"),
                ("utilities", r"utilit|water|electricity"), ("total", r"total|sum of"),
            ) if re.search(pattern, sentence, re.I)]
            entity = "rental deposit:" + categories[0] if len(categories) == 1 else source.id
        if entity == "rental deposit" and event == "deposit refund":
            direction = "retained" if re.search(r"\b(withh[eo]ld\w*|kept|retained)\b", sentence, re.I) else (
                "returned" if re.search(r"\b(refunded|returned)\b", sentence, re.I) else ""
            )
            entity = "rental deposit:" + direction if direction else source.id
        party = attributed_party(sentence, kind, names, fallback)
        values: list[tuple[str, str, str | None, str | None]] = []
        dates = list(dict.fromkeys(TIMELINE_DATE.findall(sentence)))
        if dates:
            normalized, precision = normalize_date(dates[0]) if len(dates) == 1 else (None, "uncertain")
            if APPROXIMATE.search(sentence) or CONDITIONAL.search(sentence) or NEGATED_ACTION.search(sentence):
                normalized, precision = None, "uncertain"
            values.append(("date", " / ".join(dates[:4]), normalized, precision))
        amounts = AMOUNT.findall(sentence) + OTHER_CURRENCY.findall(sentence)
        if len(amounts) == 1 and event in ("deposit payment", "deposit refund", "deductions"):
            normalized = normalize_amount(amounts[0])
            if APPROXIMATE.search(sentence) or CONDITIONAL.search(sentence) or NEGATED_ACTION.search(sentence):
                normalized = None
            values.append(("amount", amounts[0], normalized, None))
        if INVOICE.search(sentence) and (SENT.search(sentence) or re.search(r"\bno\s+invoices?\b", sentence, re.I)):
            denied = bool(NEGATED_ACTION.search(sentence) or re.search(r"\bno\s+invoices?\b", sentence, re.I))
            invoice_action = "receipt" if re.search(r"\breceived\b", sentence, re.I) else "dispatch"
            if rental and not MULTIPLE.search(sentence):
                invoice_subject = "painting" if re.search(r"paint", sentence, re.I) else ("cleaning" if re.search(r"clean", sentence, re.I) else "invoices")
                entity, event = "rental deposit:" + invoice_subject, "deductions"
            values.append(("invoice " + invoice_action, "Denied" if denied else "Reported", "no" if denied else "yes", None))
        if not values:
            values.append(("account", sentence[:300], None, None))
        for attribute, value, normalized, precision in values:
            claims.append(Statement(
                id=fingerprint(source.id, sentence, attribute), party=party, entity=entity, event=event,
                attribute=attribute, value=value, normalized=normalized, precision=precision, source=citation,
                status="unreviewed" if source.kind == "document" else "alleged",
            ))
    return claims


def correction_fields(claim: Statement, value: str) -> dict:
    if claim.attribute == "date":
        normalized, precision = normalize_date(value)
    elif claim.attribute == "amount":
        normalized, precision = normalize_amount(value), None
    elif claim.attribute.startswith("invoice "):
        normalized = {"yes": "yes", "reported": "yes", "no": "no", "denied": "no"}.get(value.casefold())
        precision = None
    else:
        normalized, precision = None, None
    return {"value": value, "normalized": normalized, "precision": precision}

"""Extract attributed drafting inputs while preserving the underlying account."""

import re
from datetime import date
from decimal import Decimal

from ..documents.decoder import DATE
from ..intelligence.numbers import monetary_facts
from ..workbench.extract import normalize_date
from .registry import ADVOCATE_FIELDS


LABELS = {label.casefold(): key for key, label in ADVOCATE_FIELDS.items()} | {
    key.replace("_", " "): key for key in ADVOCATE_FIELDS
} | {"landlord": "recipient", "tenant": "client", "respondent": "opposite_parties", "complainant": "complainant_name",
     "deponent": "client", "case number": "reference", "notice reference": "reference", "background": "facts",
     "chronology": "facts", "deadline": "response_days", "property location": "location", "preferred forum": "forum",
     "proposed notice response period": "response_days", "requested relief": "relief"}
LABELS_PATTERN = "|".join(re.escape(label) for label in sorted(LABELS, key=len, reverse=True))
LABEL = re.compile(rf"(?:^|[;,]\s*|(?<=\.)\s+|\n)\s*(?:\d+\.\s*)?({LABELS_PATTERN}|opposite party(?:\s*(?:no\.?\s*)?\d+)?)\s*:\s*", re.I)
PARTY_SUFFIX = r"(?:Pvt\.?\s*Ltd\.?|Private Limited|Ltd\.?|LLP|LLC|Co\.?|Inc\.?)"
NAME_WORD = r"[A-Z][\w’'-]*"
NAME = rf"{NAME_WORD}(?:\s+{NAME_WORD}){{0,5}}(?:\s+{PARTY_SUFFIX})?"
DAY_VALUE = re.compile(r"\b(\d{1,3})\s*(?:-\s*)?days?\b", re.I)
TRIGGERS = re.compile(r"\b(?:defects? (?:first )?reported|fault (?:appeared|reported)|refus\w*|denied|rejected|deduct\w*|withheld|refund (?:due|commitment))\b", re.I)
MENTION = re.compile(r"\b(?:invoice|receipt|warranty card|job sheets?|service (?:records?|tickets?)|(?:technical|diagnostic|inspection) reports?|rental agreement|bank (?:statement|transfer)|email thread|photographs?)\b", re.I)
REQUEST = re.compile(r"\b(?:seeking|requesting|demanding|asks? for|seeks?)\s+([^.;\n]{5,350})", re.I)
MONEY_LABELS = {"purchase": "Consideration paid", "rent": "Monthly rent stated", "deposit": "Security deposit stated",
                "principal": "Outstanding amount stated", "deduction": "Deduction stated", "refund": "Refund requested",
                "compensation": "Compensation requested", "costs": "Complaint costs requested", "interest": "Interest mentioned for review"}


def paragraphs(text):
    return [part.strip(" \t•") for part in re.split(r"\n+|(?<!\bPvt\.)(?<!\bLtd\.)(?<!\bMr\.)(?<!\bMs\.)(?<=[.!?])\s+(?=[A-Z\u0900-\u097f])", text) if part.strip()]


def section_table(columns, rows):
    return "\n".join("| " + " | ".join(str(value).replace("|", "/").replace("\n", " ") for value in row) + " |"
                     for row in (columns, *rows))


def extract(instruction):
    if not instruction:
        return {}
    data = {"objective": instruction}
    labels = list(LABEL.finditer(instruction))
    opposite = []
    for index, match in enumerate(labels):
        label = match[1].casefold()
        key = LABELS.get(label, "opposite_parties")
        segment = instruction[match.end():labels[index + 1].start() if index + 1 < len(labels) else len(instruction)]
        value = segment.strip().rstrip(";") if key in ("facts", "relief", "terms", "position", "verification") else segment.split("\n", 1)[0].strip()
        if key == "relief":
            value = re.split(r"\n(?:mentioned evidence|supporting documents|attachments?)\b", value, maxsplit=1, flags=re.I)[0].strip()
        if key in {"client", "recipient", "advocate", "complainant_name", "opposite_parties"}:
            value = re.split(r"(?<!Pvt)(?<!Ltd)\.\s+(?:The |I |On |Please |Draft |A |An )", value, maxsplit=1)[0].strip().rstrip(";,")
        if key == "response_days":
            match_days = re.match(r"(?:within\s+)?([1-9]\d{0,2})(?:\s+days?)?\b", value, re.I)
            value = match_days[1] if match_days else ""
        if value and key == "opposite_parties":
            opposite.append(value)
        elif value:
            data[key] = value[:3500]
    for key, pattern in (
        ("client", rf"(?i:\b(?:on behalf of\s+(?:my\s+)?client|my client|our client|(?:representing|acting for)\s+(?:the\s+)?(?:client\s+)?)\s*,?\s*)({NAME})"),
        ("recipient", rf"(?i:\b(?:against|to)\s+(?:(?:his|her|their|the)\s+)?(?:former\s+)?(?:landlord|seller|manufacturer|tenant|property manager)\s+)({NAME})"),
        ("complainant_name", rf"(?i:\b(?:who is the complainant|complaint (?:for|on behalf of)(?:\s+the complainant)?)\s+)({NAME})"),
    ):
        if key not in data and (found := re.search(pattern, instruction)):
            data[key] = found[1].strip().rstrip(".")
    if opposite:
        data["opposite_parties"] = "\n".join(dict.fromkeys(opposite))
        data.setdefault("recipient", data["opposite_parties"])
    if "complainant_name" in data:
        data.setdefault("client", data["complainant_name"])
    if "client" in data:
        data.setdefault("complainant_name", data["client"])
    if "response_days" not in data:
        response = re.search(r"\b(?:reply|respond|response |request a reply|notice response)\b[^.;\n]{0,42}?\bwithin\s+(\d{1,3})\s+days\b", instruction, re.I)
        if response:
            data["response_days"] = response[1]
    if "relief" not in data:
        requested = REQUEST.search(instruction) or re.search(r"\b(?:order|provide|return)\s+((?:replacement|refund|the deposit)\b[^.!?\n]{0,240})", instruction, re.I)
        if requested:
            data["relief"] = re.split(r"\s+(?:withheld|retained|because|after)\b", requested[1], maxsplit=1, flags=re.I)[0].strip()
        elif re.search(r"\boutstanding deposit\s*:", instruction, re.I):
            outstanding = next((raw for raw, _, purpose in monetary_facts(instruction) if purpose == "principal"), "")
            if outstanding:
                data["relief"] = "Return the stated outstanding security deposit of " + outstanding
    if "facts" not in data:
        material = []
        for part in paragraphs(instruction):
            if re.match(r"(?:draft|write|prepare|generate|please)\b", part, re.I):
                retained = re.search(r"\b(?:security deposit|rental deposit)\s+(?:withheld|retained)[^.;\n]{0,160}", part, re.I)
                if retained:
                    material.append("The instructions describe a " + retained[0].rstrip(" ,") + ".")
                continue
            if not re.match(r"(?:recipient|advocate|client|complainant|opposite part\w*|subject|reply|response|proposed notice response period|requested relief)\s*[:\d]|(?:compensation|complaint costs)\s+(?:of\b|₹|INR)", part, re.I):
                material.append(part)
        if material:
            data["facts"] = "\n".join(material)[:3500]
    if "valuation" not in data:
        account = money_account(instruction)
        if account["rows"]:
            data["valuation"] = financial_text(account)
    return data


def money_account(text):
    rows = {}
    material = re.sub(r"(?im)^Total monetary relief under the refund alternative\s*[—–:-].*$", "", text)
    material = re.sub(r"\brefundable (security )?deposit\b", r"\1deposit", material, flags=re.I)
    material = re.sub(r"\bRefund requested\b", "refund", material, flags=re.I)
    material = re.sub(r"\bOutstanding amount stated\b", "outstanding amount", material, flags=re.I)
    for raw, normalized, purpose in monetary_facts(material):
        if purpose in MONEY_LABELS:
            rows.setdefault(purpose, {})[normalized] = raw
    single = {purpose: next(iter(values)) for purpose, values in rows.items() if len(values) == 1}
    relief = [single[key] for key in ("refund", "compensation", "costs") if key in single]
    total = None
    if "refund" in single and all(len(rows.get(key, {})) <= 1 for key in ("refund", "compensation", "costs")):
        currencies = {value.split()[0] for value in relief}
        alternative = re.search(r"\bor\s+(?:alternatively[, ]*|claim |seek )*(?:compensation|(?:litigation |complaint )?(?:expenses|costs)|refund|₹|Rs\.?\s*\d|INR\s*\d)", text, re.I)
        if len(currencies) == 1 and not alternative:
            total = (next(iter(currencies)), sum(Decimal(value.split()[1]) for value in relief))
    return {"rows": rows, "unique": single, "total": total,
            "conflicts": [MONEY_LABELS[key] for key, values in rows.items() if len(values) > 1]}


def format_money(amount, currency="INR"):
    symbol = "₹" if currency == "INR" else currency + " "
    return symbol + (f"{amount:,.0f}" if amount == amount.to_integral_value() else f"{amount:,.2f}")


def financial_text(account):
    lines = [f"{MONEY_LABELS[field]} — {', '.join(values.values())}" for field, values in account["rows"].items()]
    if account["total"]:
        currency, total = account["total"]
        lines.append(f"Total monetary relief under the refund alternative — {format_money(total, currency)}. Replacement is an alternative remedy and has no added value in this calculation.")
    if account["conflicts"]:
        lines.append("Confirm the differing amounts for " + ", ".join(account["conflicts"]) + ".")
    if "interest" in account["rows"]:
        lines.append("Interest is excluded from the calculation. Confirm the requested basis, rate and period.")
    return "\n".join(lines)


def chronology_for(text):
    rows = []
    for line in paragraphs(text):
        matches = list(DATE.finditer(line))
        if not matches:
            continue
        # In a single coordinated list, retain each stated month and inherit the final year.
        first = matches[0]
        prefix = line[:first.start()]
        year = re.search(r"\b(19\d{2}|20\d{2})$", first[0])
        shorthand = re.search(r"\b((?:\d{1,2}\s+(?:Jan\w*|Feb\w*|Mar\w*|Apr\w*|May\w*|Jun\w*|Jul\w*|Aug\w*|Sep\w*|Oct\w*|Nov\w*|Dec\w*)\s*(?:,\s*|and\s+))+)$", prefix, re.I)
        if year and shorthand:
            for fragment in re.split(r",\s*|\s+and\s*", shorthand[1]):
                if fragment.strip():
                    rows.append((fragment.strip() + " " + year[0], line, "Year expanded from the stated list"))
        rows.extend((match[0], line, "Reported in instructions") for match in matches)
    unique = list(dict.fromkeys(rows))
    return sorted(unique, key=lambda row: normalize_date(row[0])[0] or "9999")


def trigger_dates(text):
    return list(dict.fromkeys(date_text for date_text, event, _ in chronology_for(text) if TRIGGERS.search(event)))


def limitation_status(dates, filing_date):
    planned, precision = normalize_date(filing_date) if filing_date else (None, "")
    if not planned or precision != "day" or not dates:
        return "Confirm the operative cause-of-action date and the proposed filing date before calculating the period."
    outcomes = []
    planned_date = date.fromisoformat(planned)
    for recorded in dates:
        normalized, precision = normalize_date(recorded)
        if normalized and precision == "day":
            trigger = date.fromisoformat(normalized)
            try:
                anniversary = trigger.replace(year=trigger.year + 2)
            except ValueError:
                continue
            if planned_date < trigger:
                outcomes.append(f"The proposed filing date precedes the reported event on {recorded}. Check both dates.")
            else:
                status = "later than" if planned_date > anniversary else "on or before"
                outcomes.append(f"If {recorded} is the operative date, the proposed filing date is {status} the two-year anniversary ({anniversary.isoformat()}).")
    return " ".join(outcomes) or "Confirm exact dates and any applicable computation or extension rules."

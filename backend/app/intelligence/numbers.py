"""Bounded parsing of explicit currency and the business purpose of each amount."""

import re
from decimal import Decimal, InvalidOperation


SMALL = dict(zip(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(),
    range(20), strict=True))
TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10), strict=True))
SCALES = {"hundred": 100, "thousand": 1_000, "lakh": 100_000, "crore": 10_000_000}
INDIAN = r"(?:₹|\b(?:INR|Rs\.?|rupees?)\s*)"
MONEY_DIGITS = r"\d+(?:,\d+)*(?:\.\d{1,2})?(?:[ \t]+(?:lakhs?|crores?|thousand)\b)?"
WORDS = r"(?:[ \t-]+(?:and|" + "|".join((*SMALL, *TENS, *SCALES)) + r")\b){1,16}"
AMOUNT = re.compile(INDIAN + r"(?:\s*" + MONEY_DIGITS + r"(?!\d|[,.]\d|[ \t]*[-–]?\s*(?:days?|months?|years?)\b)|" + WORDS + r")"
                    r"|(?<![\w.,])" + MONEY_DIGITS + r"\s+rupees?\b"
                    r"|\b(?:" + "|".join(SMALL.keys() | TENS.keys()) + r")\b" + WORDS +
                    r"\s+rupees?\b", re.I)
OTHER_CURRENCY = re.compile(r"(?:\b(?:USD|EUR|GBP)|\$|€|£)\s*\d[\d,]*(?:\.\d{1,2})?", re.I)
DIGITS = re.compile(MONEY_DIGITS, re.I)
GROUPS = re.compile(r"(?:\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?:\.\d{1,2})?")
PURPOSE = re.compile(
    r"(?P<purchase>\b(?:purchase (?:price|amount|consideration)|consideration paid|invoice total|(?:grand |purchase )?total(?: paid| purchase amount)?|paid for|purchased?|bought|sale price|purchase invoice)\b)"
    r"|(?P<principal>\b(?:outstanding (?:principal|balance|deposit|amount)|amount due|unpaid balance)\b)"
    r"|(?P<rent>\b(?:monthly rent|rent per month|rent|licen[cs]e fee)\b)"
    r"|(?P<deposit>\b(?:security deposit|rental deposit|deposit|security amount)\b)"
    r"|(?P<compensation>\b(?:compensation|damages claimed|damages of)\b)"
    r"|(?P<costs>\b(?:(?:complaint|litigation|filing|proceeding) (?:costs?|expenses?|fees?)|costs of (?:the )?(?:complaint|proceeding))\b)"
    r"|(?P<interest>\b(?:interest claimed|claimed interest|interest)\b)"
    r"|(?P<refund>\b(?:refund(?:ed|able)?|repaid|returned the deposit)\b)"
    r"|(?P<deduction>\b(?:deduct\w*|withheld|retained|painting charges)\b)"
    r"|(?P<repair>\b(?:repair cost|estimate|inspection fee|service charges?)\b)"
    r"|(?P<tax>\b(?:sub-?total|tax(?:able value)?|GST|discount|shipping)\b)", re.I)


def normalize_money(value: str) -> str | None:
    value = value.strip().casefold()
    match = AMOUNT.fullmatch(value) or OTHER_CURRENCY.fullmatch(value)
    if not match:
        return None
    currency = "INR"
    if OTHER_CURRENCY.fullmatch(value):
        marker = re.match(r"usd|eur|gbp|\$|€|£", value)[0]
        currency = {"$": "USD", "€": "EUR", "£": "GBP"}.get(marker, marker.upper())
        value = value[len(marker):].strip()
    else:
        value = re.sub(r"^\s*(?:₹|inr|rs\.?|rupees?)\s*|\s+rupees?$", "", value).strip()
    if DIGITS.fullmatch(value):
        numeral, *scale = value.split()
        if not GROUPS.fullmatch(numeral):
            return None
        try:
            amount = Decimal(numeral.replace(",", "")) * (SCALES[scale[0].rstrip("s")] if scale else 1)
        except InvalidOperation:
            return None
    else:
        total = current = last_scale = 0
        for word in re.split(r"[-\s]+", value):
            if word == "and":
                continue
            if word in SMALL or word in TENS:
                current += SMALL.get(word, TENS.get(word, 0))
            elif word == "hundred":
                current = (current or 1) * 100
            elif word in SCALES and (not last_scale or SCALES[word] < last_scale):
                last_scale = SCALES[word]
                total += (current or 1) * last_scale
                current = 0
            else:
                return None
        amount = Decimal(total + current)
    return f"{currency} {amount:.2f}" if 0 <= amount < 10**14 else None


def monetary_facts(text):
    """Return equivalent spellings with their local purpose, without guessing a currency."""
    matches = sorted((*AMOUNT.finditer(text), *OTHER_CURRENCY.finditer(text)), key=lambda item: item.start())
    result = []
    for index, match in enumerate(matches):
        normalized = normalize_money(match[0])
        if normalized is None:
            continue
        before = text[matches[index - 1].end() if index else 0:match.start()]
        after = text[match.end():matches[index + 1].start() if index + 1 < len(matches) else len(text)]
        left = list(PURPOSE.finditer(re.split(r"[;\n!?]|(?<!\bRs)\.|\b(?:and|plus)\b", before, flags=re.I)[-1][-95:]))
        right = PURPOSE.search(re.split(r"[;\n.!?]|\b(?:and|plus)\b", after)[0][:35])
        if left and left[-1].lastgroup == "deposit" and any(item.lastgroup in ("deduction", "refund") for item in left):
            purpose = next(item.lastgroup for item in reversed(left) if item.lastgroup in ("deduction", "refund"))
        elif right and re.fullmatch(r"\s*(?:in\s+|as\s+|for\s+)?", after[:right.start()], re.I):
            purpose = right.lastgroup
        elif left:
            purpose = left[-1].lastgroup
        else:
            purpose = right.lastgroup if right else None
        result.append((match[0], normalized, purpose))
    return result

"""Conditional arithmetic from explicitly stated rates, fees and periods."""

import re
from decimal import Decimal

from .numbers import AMOUNT, OTHER_CURRENCY, SMALL, normalize_money

COUNT = r"(\d{1,3}|" + "|".join(SMALL) + r")"
MONTHS = COUNT + r"[-\s]+months?\b"


def months(match):
    word = match[1].lower()
    return int(word) if word.isdigit() else SMALL[word]


def period_calculation(text, topic):
    if OTHER_CURRENCY.search(text):
        return ""
    clauses = re.split(r"(?<=[.!?])\s+|[;\n]", text)
    if topic == "employment":
        basis = r"\b(?:salary|wages?|pay rate|earn(?:ing)?s?)\b"
    elif topic == "consumer":
        basis = r"\b(?:fees?|paid|cost|charged)\b"
    else:
        return ""
    amounts = {normalize_money(match[0]) for clause in clauses if re.search(basis, clause, re.I)
               and not re.search(r"\b(?:claiming|compensation|refund of|asking for|bonus|damages)\b", clause, re.I)
               for match in AMOUNT.finditer(clause)}
    if len(amounts) != 1 or None in amounts:
        return ""
    amount = Decimal(amounts.pop().split()[1])
    if topic == "employment":
        if not re.search(r"per month|a month|monthly|/month", text, re.I) or re.search(r"part(?:ly|ial)|paid half|half (?:paid|pay)|received (?:some|an advance)", text, re.I):
            return ""
        period = re.search(MONTHS + r"\s+(?:(?:of|are|remain|still)\s+)*(?:unpaid|outstanding|overdue|owed)", text, re.I)
        if not period:
            period = re.search(r"(?:unpaid|outstanding|not (?:been )?paid|owed)\s+(?:for\s+)?(?:the (?:last|past)\s+)?" + MONTHS, text, re.I)
        if period and months(period):
            return f"₹{amount:,.2f} × {months(period)} = ₹{amount * months(period):,.2f}"
    if topic == "consumer":
        duration = re.search(MONTHS + r"\s+(?:course|programme|program|class|training)", text, re.I)
        used = re.search(r"(?:after|attended|completed)\s+(?:only\s+)?" + MONTHS, text, re.I)
        if duration and used and 0 <= months(used) < months(duration) and not re.search(r"(?:per month|monthly fee)", text, re.I):
            remaining = months(duration) - months(used)
            return f"₹{amount:,.2f} × {remaining}/{months(duration)} = ₹{amount * remaining / months(duration):,.2f}"
    return ""

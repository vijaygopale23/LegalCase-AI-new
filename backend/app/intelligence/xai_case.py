"""Read-only comparisons against the existing intake classifier."""

import re
from dataclasses import asdict
from hashlib import sha256

from ..workbench.types import Source
from . import matter
from .investigation.extract import Origin, extract
from .investigation.service import scope_product

SIGNALS = (
    ("Housing or tenancy", matter.RENTAL), ("Deposit", matter.DEPOSIT),
    ("Purchase", matter.PURCHASE), ("Product", matter.PRODUCT), ("Fault", matter.DEFECT),
    ("Warranty", matter.WARRANTY), ("Delivery", matter.DELIVERY), ("Parcel contents", matter.PARCEL_CONTENTS),
    ("Transit", matter.TRANSIT), ("Training", matter.COURSE), ("Interruption or refund", matter.INTERRUPTED),
)


def revision(description: str) -> str:
    return sha256(description.encode()).hexdigest()


def statements(description: str) -> list[tuple[int, int, str]]:
    spans = []
    for match in re.finditer(r".+?(?:[.!?](?=\s|$)|(?=\r?\n|$))", description):
        raw = match[0]
        if raw.strip():
            spans.append((match.start() + len(raw) - len(raw.lstrip()),
                          match.start() + len(raw.rstrip()), raw.strip()))
    return spans


def explain_classification(description: str, displayed: str) -> dict:
    finding = matter.identify_matter(description)
    triggers = [{"label": label, "text": matched[0]} for label, pattern in SIGNALS
                if (matched := pattern.search(description))]
    evidence = []
    for start, end, text in statements(description)[:16]:
        alternative = matter.identify_matter(description[:start] + " " + description[end:])
        if (alternative.category, alternative.subtype) != (finding.category, finding.subtype):
            evidence.append({"text": text, "category": alternative.category, "subtype": alternative.subtype})
    return {"category": finding.category, "subtype": finding.subtype, "signals": triggers,
            "decisive_statements": evidence, "matches_display": displayed in (finding.category, finding.subtype)}


def simulate(description: str, selection: tuple[int, int, str], replacement: str) -> dict:
    start, end, original = selection
    hypothetical = description[:start] + replacement + description[end:]
    original_matter = matter.identify_matter(description)
    hypothetical_matter = matter.identify_matter(hypothetical)
    before, after = asdict(original_matter), asdict(hypothetical_matter)
    fields = {"category": "Category", "subtype": "Subtype", "title": "Suggested title", "secondary": "Secondary topics"}
    return {"source": "Original reported case description", "original": original, "hypothetical": replacement,
            "comparisons": [{"field": label, "original": before[key], "hypothetical": after[key],
                             "changed": before[key] != after[key]} for key, label in fields.items()],
            "original_indicators": indicators(description, original, original_matter.key),
            "hypothetical_indicators": indicators(hypothetical, replacement, hypothetical_matter.key)}


def indicators(account: str, statement: str, kind: str) -> list[dict]:
    subject = scope_product(account, "device")
    if kind == "rental":
        entity, subject = "deposit", "rental deposit"
    elif kind in ("warranty", "consumer"):
        entity = "product:" + subject
    else:
        entity, subject = "case", "reported matter"
    source = Source(id="intake", kind="case", title="Case description", quote=statement)
    atoms = extract(Origin(source, entity, subject, "Case account author"))
    return [{"event": atom.event, "attribute": atom.attribute, "value": atom.value, "quote": atom.source.quote}
            for atom in atoms[:8]]

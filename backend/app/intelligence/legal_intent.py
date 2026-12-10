"""Select the questions, rather than the entire case narrative, for local reasoning."""

import re


INTENTS = {
    "proof": r"defect|deficien|diagnos|inspect|physical damage|causation|evidence|warranty|exclusion|proof",
    "forum": r"jurisdiction|territor|pecuniary|which (?:commission|forum|court)|where (?:do|can|should) I file|consideration",
    "time": r"limitation|deadline|time limit|cause of action|how long (?:do|can) I have to file",
    "filing": r"\bfil(?:e|ing)\b|e.jagriti|what documents|make a complaint",
    "remedy": r"refund|replacement|repair|relief|compensation|remed",
    "agreement": r"contract|agreement|deduction|clause|handover|vacat|key return",
    "compare": r"\bcompar\w*\b|difference between|which record",
    "draft": r"\b(?:draft|write|prepare)\s+(?:(?:a|an|the)\s+)?(?:(?:legal|demand|research)\s+)?(?:notice|letter|complaint|request|memo(?:randum)?)\b",
}
REFERENCED_SECTION = re.compile(r"\b(?:section|sec\.)\s*(\d{1,5}[A-Z]?)((?:\s*\([A-Z0-9]{1,4}\)){0,4})", re.I)
ISSUE_GROUPS = {
    "proof": {"purchase", "defect", "service", "inspection", "denial", "diagnosis", "warranty_terms", "contract"},
    "agreement": {"agreement", "deposit", "handover", "deduction", "rent", "contract", "warranty_terms"},
    "remedy": {"remedy", "refund", "refund_request", "denial", "deduction", "compensation"},
    "forum": {"purchase", "deposit"}, "time": {"purchase", "defect", "denial", "handover"},
}


def intents(question):
    # A contractual delivery date is a fact, not a request to calculate a filing limit.
    timing = re.sub(r"\b(?:delivery|dispatch|payment|repair|promised) deadline\b", "", question, flags=re.I)
    return {key for key, pattern in INTENTS.items() if re.search(pattern, timing if key == "time" else question, re.I)}


def referenced_sections(question):
    return {(match[1].upper(), ")(".join(re.findall(r"\(([A-Z0-9]+)\)", match[2].lower(), re.I)))
            for match in REFERENCED_SECTION.finditer(question)}


def choose_case_findings(question, requested, findings):
    events = set().union(*(ISSUE_GROUPS.get(item, ()) for item in requested))
    words = set(re.findall(r"\b[a-z]{4,}\b", question.casefold())) - {"what", "which", "about", "please", "does", "case"}
    if not events and not words:
        return []
    def rank(row):
        atom = row.claim.atom
        tokens = set(re.findall(r"\b[a-z]{4,}\b", (row.claim.description + " " + atom.event + " " + atom.attribute).casefold()))
        return (len(words & tokens) * 4 + (2 if atom.event in events else 0), bool(atom.source.document_id))
    candidates = sorted(findings, key=rank, reverse=True)
    chosen = {}
    for row in candidates:
        if rank(row)[0] == 0:
            break
        atom = row.claim.atom
        key = (atom.entity, atom.event, atom.attribute, atom.normalized or atom.value)
        chosen.setdefault(key, row)
        if len(chosen) >= 5:
            break
    return list(chosen.values())


def latest_report_status(messages):
    """Use the latest explicit report statement. Requests and quoted terms do not imply receipt."""
    for message in reversed(messages):
        for sentence in reversed(re.split(r"[.!?\n]+", message)):
            if not re.search(r"(?:diagnostic|inspection|technical) (?:report|findings)", sentence, re.I):
                continue
            if re.search(r"\b(?:no|not|never|haven.t|hasn.t|didn.t|without|waiting for)\b", sentence, re.I):
                return "missing"
            if re.search(r"\b(?:received|provided|sent|have|got)\b", sentence, re.I):
                return "reported"
    return ""

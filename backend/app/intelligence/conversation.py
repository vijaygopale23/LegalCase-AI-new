"""Bounded local conversation routing and attributed fact memory."""

import re
from dataclasses import dataclass

from ..documents.decoder import DATE
from .legal_intent import intents
from .numbers import monetary_facts


DOMAINS = {
    "insurance": r"\b(?:insurer|insurance policy|policyholder|insurance claim|बीमा|विमा)\b",
    "banking": r"\b(?:payments banks?|bank account|bank (?:debited|charged|refused)|banking ombudsman|rbi ombudsman|duplicate debit|(?:card|account) debit|bank complaint|bank grievance|net banking|mobile banking|upi|unified payments interface)\b|यूपीआई|यूपीआय",
    "foreign": r"\b(?:canadian|canada|united states|united kingdom|australia|singapore|california)\b",
    "criminal": r"\b(?:fir|bnss|crpc|zero fir|non[ -]cogni[sz]able|cogni[sz]able offence|nc complaint|police (?:report|complaint)|bharatiya nagarik suraksha sanhita)\b|एफआईआर|एफआयआर|अदखलपात्र",
    "employment": r"\b(?:labour court|unpaid (?:wages|salary)|employee|termination of employment|retrenchment|employment law|gratuity)\b|वेतन|नौकरी",
    "family": r"\b(?:divorce|child custody|domestic violence|maintenance after divorce|marital dispute)\b|तलाक|घटस्फोट",
    "financial": r"\b(?:loan recovery|debt recovery|cheque dishonou?r|promissory note|insolvency)\b",
    "rental": r"\b(?:landlord|tenant|tenancy|rental|rent deposit|deposit refund|rent agreement|security deposit|lessor|lessee|leave and licen[cs]e|kiray\w*|makaan|rent control)\b|मकान|किराय|भाडे|घरमालक|अनामत",
    "contract": r"\b(?:contract act|breach of contract|liquidated damages|section 73)\b",
    "consumer": r"\b(?:warrant\w*|consumer|laptop|defective|manufacturer|service cent(?:er|re)|refund for|charging (?:problem|controller)|e.jagriti)\b|वारंटी|वॉरंटी|उपभोक्ता|ग्राहक|खराब",
}
DEFINITION = re.compile(r"\baffidavit\b|\b(?:meaning of jurisdiction|jurisdiction mean|what is jurisdiction\s*[?.]?$)|शपथपत्र|प्रतिज्ञापत्र", re.I)
MODIFIER = re.compile(r"^(?:please\s+)?(?:explain|answer|say|summari[sz]e|make|translate|reply|respond|give)\b.{0,95}\b(?:shorter|briefly|more detail|simpler|in detail|english|marathi|hindi|hinglish|simple terms|short answer|detailed explanation)\b", re.I)
HYPOTHETICAL = re.compile(r"^\s*(?:what if|suppose|imagine|let(?:'s| us) say|in a hypothetical|hypothetically|assume)\b", re.I)
RECORD = re.compile(r"\b(?:(?:(?:diagnostic|diagnosis|inspection|technical|independent|manufacturer(?:[’']s)?|service cent(?:er|re)(?:[’']s)?|written)\s+){1,4}(?:report|results?)|photographs?|photos?|job sheets?|invoice|written (?:warranty|agreement|denial|decision)|receipts?)\b", re.I)
MISSING = re.compile(r"\b(?:not|never|haven[’']t|hasn[’']t|didn[’']t|don[’']t|no|without|missing|outstanding|withheld|still waiting|only mentioned)\b", re.I)
AVAILABLE = re.compile(r"\b(?:received|provided|supplied|shared|sent|gave|have|has|got|attached|obtained|shows?|identified|found)\b", re.I)
CORRECTION = re.compile(r"\b(?:correction|actually|to correct|i meant|rather than|instead of|wrong amount)\b", re.I)
SPECIFIC_DELIVERY = re.compile(r"\b(?:draft|compose|write|prepare)\b.{0,75}\b(?:email|e-mail|letter|notice|complaint|memo(?:randum)?|it)\b|(?:ईमेल|पत्र|तक्रार|शिकायत).{0,20}(?:लिहा|लिखो|बनाओ)", re.I)
NEW_EVIDENCE = re.compile(r"\b(?:independent|charging controller|bench test|technical (?:report|finding)|microscop\w+|corrosion|liquid ingress|faulty [\w -]{2,32})\b", re.I)
PARTY = re.compile(r"\b(?:manufacturer|seller|retailer|supplier|landlord|tenant|service cent(?:er|re)|company|technician|examiner|employer)\b", re.I)
USER_FACT = re.compile(r"\b(?:i|my|we|our|he|she|they|landlord|manufacturer|company|report|deposit|paid|visited|received|agreement|photos?)\b.{0,150}\b(?:am|is|are|paid|visited|bought|purchased|said|says|have|has|returned|received|charged|withheld|gave|refus\w*|claim\w*|identif\w*|found|show\w*)\b|\b(?:i paid|i visited|i bought|i received|i have)\b|माझ|मेरा|मेरी|मकान|भाडे|kiray|nahi", re.I)
VISITS = re.compile(r"\b(?:visited|visits? to|went to|took it to)\b[^.!?]{0,60}?\b(once|twice|three times|four times|\d{1,3} times)\b", re.I)
ELAPSED = re.compile(r"\b(?:within|after)\s+\d{1,3}\s+(?:days?|weeks?|months?)\b", re.I)
FAULT = re.compile(r"\b(?:faulty|failed|defective|damaged)\s+([\w-]+(?:\s+(?!and\b|but\b|or\b|was\b|is\b|within\b)[\w-]+){0,3})\b", re.I)


def explicit_topic(text):
    from .matter import COURSE, INTERRUPTED, equipment_hire, order_dispute
    if DEFINITION.search(text) and (not re.search(r"\b(?:consumer|rental|contract)\b", text, re.I) or "affidavit" in text.lower()):
        return "definition"
    if re.search(DOMAINS["foreign"], text, re.I):
        return "foreign"
    if re.search(r"\b(?:salary|wages?|paycheques?|paychecks?)\b", text, re.I) and re.search(r"\b(?:unpaid|outstanding|overdue|not (?:been )?paid|owed|withheld|monthly|employer|paid half|late|delay\w*|payroll|hasn.t paid)\b", text, re.I):
        return "employment"
    if order_dispute(text) or equipment_hire(text) or COURSE.search(text) and INTERRUPTED.search(text):
        return "consumer"
    # An explicit dispute with a landlord remains a rental matter even if UPI paid the deposit.
    if re.search(r"\b(?:landlord|tenancy|lease|rental|rent agreement)\b|घरमालक|भाडे", text, re.I) and not re.search(
        r"\b(?:rented?|renting) (?:a |an |the )?(?:car|bike|camera|equipment|projector)\b", text, re.I
    ):
        return "rental"
    return next((topic for topic, pattern in DOMAINS.items() if re.search(pattern, text, re.I)), "")


def components_for(text):
    requested = intents(text)
    if SPECIFIC_DELIVERY.search(text):
        requested.add("draft")
    if re.search(r"\b(?:right[s]?|entitled|statutory|what can i do|what should i do)\b", text, re.I):
        requested.add("rights")
    if re.search(r"\b(?:test report|technical report|diagnostic report|documents?|photographs)\b", text, re.I):
        requested.add("proof")
    if re.search(r"\b(?:where to complain|where can (?:i|we) complain|how (?:do|can) (?:i|we) complain)\b", text, re.I):
        requested.add("filing")
    if re.search(r"\b(?:judgment|judgement|precedent|case law|holding|ratio)\b", text, re.I):
        requested.add("judgment")
    if re.search(r"\b(?:arguments?|counterarguments?|opposing position)\b", text, re.I):
        requested.add("arguments")
    if MODIFIER.search(text):
        requested.add("presentation")
    return requested


def reported(text):
    return not (HYPOTHETICAL.search(text) or SPECIFIC_DELIVERY.search(text) or MODIFIER.search(text)) and bool(USER_FACT.search(text))


def consumer_subject(question, topic):
    if topic != "consumer" or not reported(question):
        return ""
    from .matter import identify_matter
    matter = identify_matter(question)
    if matter.key == "warranty":
        return "warranty"
    if matter.subtype in {"Order fulfilment dispute", "Interrupted education or training service", "Equipment hire dispute"}:
        return matter.subtype
    return ""


@dataclass(frozen=True)
class TurnPlan:
    topic: str
    history: tuple[dict, ...]
    requested: frozenset[str]
    modifier: bool
    short: bool
    detailed: bool


def plan_for(history, fallback=""):
    latest = history[-1]["question"]
    active = ""
    buckets = {}
    active_subject = ""
    def start_subject(question, topic):
        nonlocal active_subject
        if subject := consumer_subject(question, topic):
            if active_subject and subject != active_subject:
                buckets["consumer"] = []
            active_subject = subject

    for turn in history[:-1]:
        explicit = turn.get("response", {}).get("topic") or explicit_topic(turn["question"])
        if explicit and explicit != "definition":
            active = explicit
        target = "definition" if explicit == "definition" else active
        if target:
            start_subject(turn["question"], target)
            buckets.setdefault(target, []).append(turn)
    modifier = bool(MODIFIER.search(latest))
    previous_topic = history[-2].get("response", {}).get("topic") if len(history) > 1 else ""
    topic = explicit_topic(latest) or (previous_topic if modifier else "") or (fallback if reported(latest) else "") or active or fallback
    start_subject(latest, topic)
    relevant = (*buckets.get(topic, ())[-18:], history[-1])
    return TurnPlan(topic, relevant, frozenset(components_for(latest)), modifier,
                    bool(re.search(r"\b(?:shorter|briefly|concise|short answer)\b", latest, re.I)),
                    bool(re.search(r"\b(?:in detail|detailed|more detail)\b", latest, re.I)))


def document_updates(text):
    """Determine availability from the clause governing each record, not from its findings."""
    for sentence in re.split(r"[.!?;\n]+|\b(?:but|however|although|while)\b", text, flags=re.I):
        previous_end = 0
        previous_state = ""
        for match in RECORD.finditer(sentence):
            prefix = sentence[previous_end:match.start()]
            name = match[0].lower()
            kind = ("independent_report" if "independent" in name or "independent" in prefix[-40:].lower() else
                    "provider_report" if re.search(r"report|results?", name) else
                    "provider_photos" if re.search(r"photo", name) else name.replace(" ", "_"))
            state = "missing" if MISSING.search(prefix[-90:]) else "reported" if AVAILABLE.search(prefix[-90:]) else ""
            if not state and re.fullmatch(r"\s*(?:and|or|nor|,|and the|or any)\s*", prefix, re.I):
                state = previous_state
            if not state and previous_end == 0:
                tail = re.match(r"\s+(?:(?:was|is|were|are|has been|have been)\s+)?(?:still\s+)?(?:not provided|not received|missing|available|received|attached)\b", sentence[match.end():], re.I)
                if tail:
                    state = "missing" if MISSING.search(tail[0]) else "reported"
            previous_end, previous_state = match.end(), state
            if state and not re.match(r"\s*(?:do|does|did|can|could|should|have|has|what|where|is)\b", sentence, re.I):
                entry = {"state": state, "account": sentence.strip()[:410]}
                if kind == "independent_report" and state == "reported":
                    fault = FAULT.search(sentence[match.end():])
                    entry.update(fault=fault[1] if fault else "", no_damage=bool(re.search(r"\bno (?:visible |signs? of )?physical damage\b", sentence, re.I)))
                yield kind, entry


def memory_for(plan):
    memory = {"documents": {}, "amounts": {}, "dates": [], "parties": [], "facts": [], "objective": "", "visits": "", "elapsed": ""}
    for index, turn in enumerate(plan.history):
        text = turn["question"]
        prior = turn.get("response", {}).get("context")
        if index == 0 and prior and turn["response"].get("topic") == plan.topic:
            memory.update(prior)
        if HYPOTHETICAL.search(text) or MODIFIER.search(text):
            continue
        if SPECIFIC_DELIVERY.search(text):
            if re.search(r"\b(?:replacement|refund|repair|return|payment)\b", text, re.I):
                memory["objective"] = text[:360]
            continue
        if not reported(text):
            continue
        state = "corrected" if CORRECTION.search(text) else "reported"
        memory["documents"] = memory["documents"] | dict(document_updates(text))
        for raw, normalized, purpose in monetary_facts(text):
            if purpose:
                current = {"text": raw, "normalized": normalized, "state": state}
                previous = memory["amounts"].get(purpose)
                if previous and normalized != previous["normalized"] and state != "corrected":
                    current["alternative"] = previous["text"]
                memory["amounts"] = memory["amounts"] | {purpose: current}
        memory["dates"] = list(dict.fromkeys([*memory["dates"], *DATE.findall(text)]))[-10:]
        memory["parties"] = list(dict.fromkeys([*memory["parties"], *[item.lower() for item in PARTY.findall(text)]]))[-12:]
        memory["facts"] = [entry for entry in memory["facts"] if entry["account"] != text[:500]][-9:] + [{"account": text[:500], "state": state}]
        if match := VISITS.search(text):
            memory["visits"] = match[1].lower()
        if match := ELAPSED.search(text):
            memory["elapsed"] = match[0].lower()
    return memory

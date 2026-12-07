import re

from ..documents.decoder import AMOUNT, DATE
from .schemas import Fact, Question, Scope, Turn

QUESTIONS = (
    Question(key="matter", text="What kind of agreement or dispute is involved?"),
    Question(key="location", text="Where is the rented property? Please give the city and state."),
    Question(key="agreement", text="Do you have a written agreement or registration receipt? What does the deposit clause say?"),
    Question(key="payment", text="How much was the deposit, when did you pay it, and is there a payment record?"),
    Question(key="handover", text="When did you return the keys, and is there a message or handover record confirming it?"),
    Question(key="deductions", text="What reason did the landlord give for withholding the deposit? Which amounts do you dispute?"),
    Question(key="communication", text="When did you ask for the refund, and what response did you receive?"),
)
QUESTION_BY_KEY = {question.key: question for question in QUESTIONS}

RENTAL = re.compile(r"\b(rental|rent(?:ed|ing)?|landlord|tenant|tenancy|lease|leave and licen[cs]e|licensee)\b", re.I)
DEPOSIT = re.compile(r"\b(deposit|deduct\w*|refund\w*|withh[eo]ld\w*|key handover)\b", re.I)
LOCAL = re.compile(r"\b(Maharashtra|Pune|Mumbai|Thane|Nashik|Nagpur|Solapur|Kolhapur|Satara|Amravati|Aurangabad|Chhatrapati Sambhajinagar|Chandrapur|Palghar|Ratnagiri|Latur|Nanded|Sangli|Akola|Jalgaon|Wardha|Ahmednagar|Ahilyanagar)\b", re.I)
OUTSIDE = re.compile(r"\b(Delhi|Bengaluru|Bangalore|Chennai|Kolkata|Hyderabad|Gujarat|Goa|Karnataka|Kerala|Tamil Nadu|Telangana|Rajasthan|Uttar Pradesh|Bihar|Odisha|Punjab|Haryana|Assam|West Bengal|Madhya Pradesh)\b", re.I)
UNRELATED = re.compile(r"\b(divorce|custody|income tax|immigration|wrongful termination|motor accident|criminal charges|trademark|patent|consumer warranty)\b", re.I)
URGENT = re.compile(r"\b(immediate danger|threaten(?:ed|ing) to (?:kill|hurt)|being attacked|forcibly evict\w*|forced eviction today|violent threat|locked out right now)\b", re.I)
AGREEMENT = re.compile(r"\b((?:written|registered|signed) agreement|agreement (?:says|states)|registration receipt)\b", re.I)
HANDOVER = re.compile(r"\b(return(?:ed)? (?:the )?keys|handover|hand(?:ed)? over|vacat(?:ed|ing)|mov(?:ed|ing) out)\b", re.I)
DEDUCTION = re.compile(r"\b(painting|cleaning|repair\w*|damages|unpaid utilit\w*|no reason|without a reason|deduction of)\b", re.I)
CONTACT = re.compile(r"\b((?:asked|requested|demanded) (?:for )?(?:the |a )?refund|refund request|replied|response from|landlord (?:wrote|messaged|responded))\b", re.I)
ROLE_LABEL = re.compile(r"\b(tenant|landlord|licensee)\s*(?:is\s+|:\s*)([\w.'’-]+(?:[ \t]+[\w.'’-]+){0,2})", re.I)


def messages(description: str, turns: list[Turn]) -> dict[str, str]:
    return {"intake": description, **{turn.answer_id: turn.answer for turn in turns}}


def classify(description: str, turns: list[Turn]) -> Scope:
    text = " ".join(messages(description, turns).values())
    if URGENT.search(text):
        return "urgent"
    location_answer = next((turn.answer for turn in turns if turn.key == "location"), "")
    place = location_answer or text
    if OUTSIDE.search(place) or UNRELATED.search(description):
        return "unsupported"
    if RENTAL.search(text) and DEPOSIT.search(text):
        return "maharashtra_rental" if LOCAL.search(place) else "clarify"
    if description.strip():
        return "unsupported"
    return "clarify"


def missing_questions(description: str, turns: list[Turn], scope: Scope) -> list[Question]:
    if scope == "urgent":
        return []
    answered = {turn.key for turn in turns}
    if scope == "unsupported":
        from .matter import CONSUMER_QUESTIONS, identify_matter

        questions = CONSUMER_QUESTIONS if identify_matter(description).key in ("warranty", "consumer") else (
            Question(key="matter", text="What happened first, and who was involved?"),
            Question(key="outcome", text="What specific outcome do you want?"),
        )
        return [question for question in questions if question.key not in answered and (
            question.key != "outcome" or not re.search(r"\b(?:i|we)\s+(?:want|seek|request)\b", description, re.I)
        )]
    text = " ".join(messages(description, turns).values())
    needed = {
        "matter": not (RENTAL.search(text) and DEPOSIT.search(text)),
        "location": bool(RENTAL.search(text) and DEPOSIT.search(text) and not LOCAL.search(text)),
        "agreement": not AGREEMENT.search(text),
        "payment": not (AMOUNT.search(text) and DATE.search(text) and "receipt" in text.lower()),
        "handover": not any(HANDOVER.search(segment) and DATE.search(segment) for segment in re.split(r"[.!?\n]", text)),
        "deductions": not DEDUCTION.search(text),
        "communication": not CONTACT.search(text),
    }
    candidates = QUESTIONS if scope == "maharashtra_rental" else QUESTIONS[:2]
    return [question for question in candidates if question.key not in answered and needed[question.key]]


def local_facts(description: str, turns: list[Turn], scope: Scope) -> list[Fact]:
    facts = []
    for source, text in messages(description, turns).items():
        for kind, matcher in (
            ("location", LOCAL), ("location", OUTSIDE), ("date", DATE), ("amount", AMOUNT),
            ("party", ROLE_LABEL), ("event", HANDOVER),
        ):
            for match in list(matcher.finditer(text))[:4]:
                quote = match[0].strip()
                facts.append(Fact(kind=kind, value=quote, source_id=source, quote=quote))
        if text.strip():
            claim = text.strip()[:280]
            facts.append(Fact(kind="claim", value=claim, source_id=source, quote=claim, review_status="alleged"))
    if scope == "maharashtra_rental":
        for source, text in messages(description, turns).items():
            issue = DEPOSIT.search(text)
            if issue:
                facts.append(Fact(kind="legal_issue", value="Rental deposit", source_id=source, quote=issue[0]))
                break
    return facts


def scope_guidance(scope: Scope) -> str:
    return {
        "maharashtra_rental": "This assistant covers Maharashtra rental and security-deposit disputes. Treat case details as reported until reviewed.",
        "clarify": "More information is needed to identify whether this matter fits the available legal sources.",
        "unsupported": "The local legal corpus does not cover this issue or location. Use Legal Aid to find a qualified legal adviser.",
        "urgent": "If you are in immediate danger in India, contact emergency services on 112. Seek prompt help from a qualified advocate or Legal Aid.",
    }[scope]

from ..intelligence.interview import missing_questions
from ..intelligence.provider import fingerprint
from ..intelligence.schemas import Question, Turn
from .gaps import IMPORTANCE
from .priority import EVENT_QUESTION, rank
from .types import Conflict, Gap, RankedQuestion


def ranked_case_questions(description: str, turns: list[Turn], scope: str, gaps: list[Gap],
                          conflicts: list[Conflict], weights) -> list[RankedQuestion]:
    if scope == "urgent":
        return []
    questions = missing_questions(description, turns, scope)
    scores = IMPORTANCE | {gap.key: gap.importance if gap.status != "available" else 0 for gap in gaps}
    answered = {turn.key for turn in turns}
    impacted = set()
    clarified = set()
    for conflict in conflicts:
        if conflict.status != "unresolved" or scope == "unsupported":
            continue
        base = EVENT_QUESTION.get(conflict.first.event)
        if base:
            impacted.add(base)
        subject = (conflict.first.event, conflict.first.attribute)
        identity = fingerprint(subject, conflict.first.entity, sorted((conflict.first.value, conflict.second.value)))[:24]
        key = f"conflict-{identity}"
        prompt = f"Which original record clarifies the {conflict.first.attribute} for {conflict.first.event}?"
        if key in answered or any(turn.text == prompt for turn in turns) or subject in clarified or len(clarified) >= 6:
            continue
        clarified.add(subject)
        questions.append(Question(
            key=key, text=prompt,
        ))
        scores[key] = 1.0
    urgent_language = ("deadline", "tomorrow", "notice today", "next hearing")
    urgency = {"location": 1, "matter": 1, "communication": .9, "handover": .75, "agreement": .55, "payment": .5, "deductions": .45} if any(
        word in description.lower() for word in urgent_language
    ) else 0.0
    return rank(questions, scores, impacted, urgency=urgency, weights=weights)

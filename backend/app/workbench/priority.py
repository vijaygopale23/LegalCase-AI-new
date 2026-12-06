from ..intelligence.schemas import Question
from .types import RankedQuestion

DEFAULT_WEIGHTS = (0.35, 0.30, 0.15, 0.20)
RELEVANCE = {
    "matter": 1.0, "location": 1.0, "agreement": 0.95, "payment": 0.90,
    "handover": 0.82, "deductions": 0.72, "communication": 0.68,
}
EVENT_QUESTION = {"key handover": "handover", "deposit payment": "payment", "deductions": "deductions",
                  "deposit refund": "communication"}


def rank(questions: list[Question], gaps: dict[str, float], conflicts: set[str], *,
         urgency: float | dict[str, float] = 0.0, weights=DEFAULT_WEIGHTS, urgent: bool = False) -> list[RankedQuestion]:
    if urgent:
        return []
    ranked = []
    for question in questions:
        components = (
            RELEVANCE.get(question.key, 0.92), gaps.get(question.key, 0.65),
            urgency.get(question.key, 0.5) if isinstance(urgency, dict) else urgency,
            float(question.key in conflicts or question.key.startswith("conflict-")),
        )
        r, g, u, c = (min(1.0, max(0.0, value)) for value in components)
        score = sum(weight * value for weight, value in zip(weights, (r, g, u, c), strict=True))
        ranked.append(RankedQuestion(
            key=question.key, text=question.text, relevance=r, gap=g, urgency=u,
            contradiction=c, score=round(score, 4),
        ))
    return sorted(ranked, key=lambda item: -item.score)

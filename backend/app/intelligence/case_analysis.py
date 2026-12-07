import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from ..models import AssistantTurn, Case, CaseIntelligence, Document, DocumentExtraction, EvidenceReview, InterviewAnswer
from ..models.intelligence import CasePreparation
from .interview import classify, local_facts, messages, missing_questions, scope_guidance
from .provider import fingerprint
from .schemas import (
    CaseWorkspace, ChecklistItem, DocumentReference, EvidenceReference, Fact, Point, Report, Turn,
)

RENTAL_REQUIREMENTS = {
    "agreement": ("Rental agreement and registration", "Check for the signed agreement, deposit clause and any registration record."),
    "payment": ("Proof of deposit payment", "Look for a receipt, bank record or written acknowledgement linked to the deposit."),
    "statement": ("Citizen statement", "Keep a dated account of what happened. Mark recollections and allegations."),
    "handover": ("Key handover and condition", "Look for messages, photos, or a signed handover report."),
    "deductions": ("Itemized deductions", "Keep any explanation, invoice or photos and record specific charges you dispute."),
    "communication": ("Refund request and replies", "Keep dated copies of the request and any response from the landlord."),
}
GENERAL_REQUIREMENTS = {
    "statement": ("Your account of events", "Keep a dated account of what happened and how you know it."),
    "communication": ("Relevant communication", "Keep copies of the messages and identify who sent them and when."),
}
DENIAL = re.compile(r"\b(don.t have|do not have|no (?:record|receipt|agreement|report|message|proof)|none|not sure|unknown)\b", re.I)
POSSESSION = re.compile(r"\b(i have|we have|i can provide|we can provide|available|i kept|has been sent|i received|here is)\b", re.I)
DISPUTE = re.compile(r"\b(i dispute|we dispute|i disagree|we disagree|contested|in dispute)\b", re.I)


def stored_turns(db: Session, case_id: str) -> list[Turn]:
    rows = db.execute(
        select(AssistantTurn, InterviewAnswer).join(InterviewAnswer, AssistantTurn.answer_id == InterviewAnswer.id)
        .where(AssistantTurn.case_id == case_id, InterviewAnswer.case_id == case_id)
        .order_by(InterviewAnswer.created_at, InterviewAnswer.id)
    )
    return [Turn(key=turn.question_key, text=answer.question, answer=answer.answer, answer_id=answer.id)
            for turn, answer in rows]


def case_documents(db: Session, case_id: str) -> list[DocumentReference]:
    rows = db.execute(
        select(Document, DocumentExtraction).outerjoin(DocumentExtraction, DocumentExtraction.document_id == Document.id)
        .where(Document.case_id == case_id).order_by(Document.created_at, Document.id)
    )
    return [
        DocumentReference(
            id=document.id, name=document.original_name,
            kind=extraction.evidence_kind if extraction else "other",
            extraction_status=extraction.status if extraction else "unprocessed",
        ) for document, extraction in rows
    ]


def sources_key(item: ChecklistItem) -> str:
    return fingerprint([(reference.id, reference.source_type) for reference in item.references], item.status)


def evidence_inventory(
    db: Session, case_id: str, scope: str, documents: list[DocumentReference], turns: list[Turn],
    description: str, *, include_reviews: bool = True,
) -> list[ChecklistItem]:
    requirements = RENTAL_REQUIREMENTS if scope in ("maharashtra_rental", "clarify") else GENERAL_REQUIREMENTS
    user_reviews = {
        review.evidence_kind: review
        for review in db.scalars(select(EvidenceReview).where(EvidenceReview.case_id == case_id))
    } if include_reviews else {}
    result = []
    for key, (title, detail) in requirements.items():
        refs = [EvidenceReference(id=item.id, label=item.name, source_type="document") for item in documents if item.kind == key]
        relevant = [turn for turn in turns if turn.key == key]
        respondent = [turn for turn in relevant if POSSESSION.search(turn.answer) and not DENIAL.search(turn.answer)]
        disputed = key == "deductions" and any(DISPUTE.search(item.answer) for item in relevant)
        if key == "deductions" and DISPUTE.search(description):
            disputed = True
            refs.append(EvidenceReference(id="intake", label="Citizen intake", source_type="interview"))
        refs.extend(EvidenceReference(id=turn.answer_id, label="Interview answer", source_type="interview")
                    for turn in (relevant if disputed else respondent))
        if key == "statement" and description.strip():
            refs.append(EvidenceReference(id="intake", label="Citizen intake", source_type="interview"))
        status = "disputed" if disputed else "unreviewed" if refs else "missing"
        item = ChecklistItem(key=key, title=title, detail=detail, status=status, references=refs)
        review = user_reviews.get(key)
        if review and review.source_key == sources_key(item):
            item = item.model_copy(update={"status": review.status, "note": review.note, "reviewed": True})
        result.append(item)
    return result


def preparation(scope: str, evidence: list[ChecklistItem]) -> list[Point]:
    if scope in ("unsupported", "urgent"):
        return [Point(title="Find appropriate legal help", text=scope_guidance(scope))]
    steps = [Point(title="Write down the sequence of events", text="Record the payment, handover and reply dates you can support. Identify whose account each entry represents.")]
    for item in evidence:
        if item.status == "missing" and item.key not in ("statement",):
            steps.append(Point(title=f"Look for {item.title.lower()}", text=item.detail))
    if any(item.status == "disputed" for item in evidence):
        steps.append(Point(
            title="Separate the disputed amounts", text="List each claimed deduction, who made it, and the records either party has supplied.",
        ))
    steps.append(Point(
        title="Review unresolved questions with a qualified adviser",
        text="Bring the agreement, payment evidence, correspondence and your open questions to Legal Aid or an advocate.",
    ))
    return steps


@dataclass
class Context:
    case: Case
    saved: CaseIntelligence | None
    description: str
    turns: list[Turn]
    location: str = ""
    ranked: list | None = None

    @property
    def records(self) -> dict[str, str]:
        return messages(self.description, self.turns)

    @property
    def scope(self):
        return classify(f"{self.description}\n{self.location}", self.turns)

    @property
    def key(self) -> str:
        return fingerprint(self.records)

    @property
    def questions(self):
        return self.ranked if self.ranked is not None else missing_questions(self.description, self.turns, self.scope)

    def facts(self) -> list[Fact]:
        if self.saved and self.saved.facts_key == self.key:
            return [Fact.model_validate(value) for value in self.saved.facts]
        return local_facts(self.description, self.turns, self.scope)


def context_for(db: Session, case: Case, *, rank_questions: bool = True, include_description: bool = True,
                include_turns: bool = True, current_description: bool = False) -> Context:
    saved = db.get(CaseIntelligence, case.id) if include_description else None
    intake_details = db.get(CasePreparation, case.id) if include_description else None
    intake = case.description if include_description else ""
    if saved and saved.intake is not None and not current_description:
        intake = saved.intake
    context = Context(case, saved, intake, stored_turns(db, case.id) if include_turns else [],
                      location=intake_details.location if intake_details else "")
    if not rank_questions:
        return context
    from ..access import Access
    from ..workbench.contradictions import detect
    from ..workbench.gaps import identify
    from ..workbench.inputs import load_material
    from ..workbench.priority import DEFAULT_WEIGHTS
    from ..workbench.questions import ranked_case_questions

    material = load_material(db, case, Access(True, True, True, None), intake, context.turns)
    rental = context.scope == "maharashtra_rental"
    _, claims = material.statements(rental)
    conflicts = detect(claims)
    statuses = {item.key: item.status for item in evidence_inventory(
        db, case.id, context.scope, case_documents(db, case.id), context.turns, intake,
    ) if item.reviewed}
    gaps = identify(material.documents, claims, conflicts, rental, statuses)
    context.ranked = ranked_case_questions(f"{intake}\n{context.location}", context.turns, context.scope, gaps, conflicts,
                                            db.info.get("question_weights", DEFAULT_WEIGHTS))
    return context

def save_context(db: Session, context: Context, extra: list[Fact] | None = None) -> CaseIntelligence:
    if not context.saved:
        db.execute(insert(CaseIntelligence).values(case_id=context.case.id).on_conflict_do_nothing())
        context.saved = db.get(CaseIntelligence, context.case.id)
    state = context.saved
    if state.facts_key != context.key:
        state.report_key = None
    facts = local_facts(context.description, context.turns, context.scope)
    unique = {(fact.kind, fact.value.casefold(), fact.source_id): fact for fact in [*facts, *(extra or [])]}
    state.facts = [fact.model_dump(mode="json") for fact in unique.values()]
    state.facts_key = context.key
    state.scope = context.scope
    state.missing_information = [question.model_dump() for question in context.questions]
    return state


def invalidate_report(db: Session, case_id: str) -> None:
    saved = db.get(CaseIntelligence, case_id)
    if saved and saved.report_key:
        saved.report_key = None


def workspace(db: Session, context: Context) -> CaseWorkspace:
    documents = case_documents(db, context.case.id)
    evidence = evidence_inventory(db, context.case.id, context.scope, documents, context.turns, context.description)
    saved = context.saved
    stale = bool(saved and saved.report and (not saved.report_key or saved.facts_key != context.key))
    report = Report.model_validate(saved.report) if saved and saved.report and not stale else None
    questions = context.questions
    return CaseWorkspace(
        case_id=context.case.id, description=context.description, scope=context.scope,
        guidance=scope_guidance(context.scope), interview=context.turns, missing_information=questions,
        next_question=questions[0] if questions else None, facts=context.facts(), documents=documents,
        evidence=evidence, roadmap=[*preparation(context.scope, evidence), *(report.roadmap if report else [])],
        report=report, report_stale=stale,
    )

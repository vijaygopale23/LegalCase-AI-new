from typing import Annotated
from uuid import UUID, uuid5

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from ..intelligence.case_analysis import case_documents, context_for, evidence_inventory, save_context, sources_key, workspace
from ..intelligence.grounding import PROMPT_VERSION, generate_report, support_report
from ..intelligence.interview import QUESTION_BY_KEY, classify
from ..intelligence.provider import GenerationUnavailable, analysis_lock, fingerprint
from ..intelligence.schemas import AnalysisInput, AnswerInput, CaseWorkspace, EvidenceInput, Report, StartIntake
from ..models import AssistantTurn, Case, CaseStatus, Claim, EvidenceReview, InterviewAnswer, Role, User
from ..security import Database, audit
from .cases import CaseUser, find_case

router = APIRouter(tags=["Case intelligence"])
INTAKE_NAMESPACE = UUID("d867650a-fdd2-4b7d-ba90-a31a9596c2df")
LEGAL_QUERY = (
    "Maharashtra residential rental security deposit refund landlord tenant written agreement registered "
    "receipt payment lawful charges deductions proof breach compensation"
)


def citizen_only(user: CaseUser) -> User:
    if user.role != Role.CITIZEN:
        raise HTTPException(403, "This workflow is available in the citizen portal.")
    return user


Citizen = Annotated[User, Depends(citizen_only)]


@router.post("/assistant/cases", status_code=201)
def start_case(payload: StartIntake, user: Citizen, db: Database) -> CaseWorkspace:
    case_id = str(uuid5(INTAKE_NAMESPACE, f"{user.id}:{payload.request_id}"))
    with analysis_lock(case_id):
        case = db.get(Case, case_id)
        if case:
            context = context_for(db, case)
            if case.owner_id != user.id or context.description != payload.description:
                raise HTTPException(409, "This intake request was already used for another description.")
            return workspace(db, context)
        scope = classify(payload.description, [])
        title, category = (
            ("Rental deposit enquiry", "Housing & property")
            if scope == "maharashtra_rental" else ("Legal enquiry", "Other")
        )
        case = Case(
            id=case_id, owner_id=user.id, title=title, category=category,
            description=payload.description, status=CaseStatus.OPEN,
        )
        db.add(case)
        db.flush()
        state = save_context(db, context_for(db, case))
        state.intake = payload.description
        db.add(Claim(case_id=case.id, statement=payload.description, verification_status="alleged", source_location="intake"))
        audit(db, user.id, "case.created", "case", case.id)
        db.commit()
        return workspace(db, context_for(db, case))


@router.get("/cases/{case_id}/intelligence")
def read_case(case_id: UUID, user: Citizen, db: Database) -> CaseWorkspace:
    case = find_case(case_id, user, db, write=True)
    return workspace(db, context_for(db, case))


@router.post("/cases/{case_id}/intelligence/answers")
def save_answer(case_id: UUID, payload: AnswerInput, user: Citizen, db: Database) -> CaseWorkspace:
    with analysis_lock(str(case_id)):
        case = find_case(case_id, user, db, write=True)
        context = context_for(db, case)
        previous = next((turn for turn in context.turns if turn.key == payload.question_key), None)
        if previous and previous.answer == payload.answer:
            return workspace(db, context)
        if not context.questions or context.questions[0].key != payload.question_key:
            raise HTTPException(409, "Refresh the interview to answer its current question.")
        question = QUESTION_BY_KEY[payload.question_key]
        answer = InterviewAnswer(case_id=case.id, respondent_id=user.id, question=question.text, answer=payload.answer)
        db.add(answer)
        db.flush()
        db.add(AssistantTurn(case_id=case.id, question_key=question.key, answer_id=answer.id))
        db.add(Claim(case_id=case.id, statement=answer.answer, verification_status="alleged", source_location=f"interview:{answer.id}"))
        try:
            db.flush()
            context = context_for(db, case)
            save_context(db, context)
            audit(db, user.id, "interview.answered", "case", case.id)
            db.commit()
        except (IntegrityError, StaleDataError) as error:
            db.rollback()
            raise HTTPException(409, "The case changed. Refresh the interview and try again.") from error
        return workspace(db, context)


@router.put("/cases/{case_id}/intelligence/evidence/{kind}")
def review_evidence(case_id: UUID, kind: str, payload: EvidenceInput, user: Citizen, db: Database) -> CaseWorkspace:
    case = find_case(case_id, user, db, write=True)
    data = context_for(db, case)
    items = evidence_inventory(db, case.id, data.scope, case_documents(db, case.id),
                               data.turns, data.description, include_reviews=False)
    item = next((item for item in items if item.key == kind), None)
    if not item:
        raise HTTPException(404, "Evidence requirement not found.")
    if payload.status == "available" and not item.references and not payload.note:
        raise HTTPException(422, "Add an evidence source or a review note before marking this available.")
    values = {"status": payload.status, "note": payload.note, "source_key": sources_key(item)}
    db.execute(
        insert(EvidenceReview).values(case_id=case.id, evidence_kind=kind, **values)
        .on_conflict_do_update(index_elements=["case_id", "evidence_kind"], set_=values)
    )
    audit(db, user.id, "evidence.reviewed", "case", case.id)
    db.commit()
    return workspace(db, context_for(db, case))


@router.post("/cases/{case_id}/intelligence/analyze")
def analyze_case(case_id: UUID, payload: AnalysisInput, request: Request, user: Citizen, db: Database) -> Report:
    with analysis_lock(str(case_id)):
        case = find_case(case_id, user, db, write=True)
        context = context_for(db, case)
        if context.scope != "maharashtra_rental":
            from ..legal.retrieval import SearchResult

            return support_report(context.scope, SearchResult())

        service = request.app.state
        query = LEGAL_QUERY
        if any(turn.key == "deductions" for turn in context.turns):
            query += " withholding refund disputed repairs itemized deductions damage"
        search = service.retrieval.search(query)
        key = fingerprint(PROMPT_VERSION, context.key, search.version, search.mode, service.gemini.model)
        if payload.fictional_for_gemini and context.saved and context.saved.report_key == key and context.saved.report:
            return Report.model_validate(context.saved.report).model_copy(update={"cached": True})
        if not search.passages:
            return support_report(context.scope, search, "Verified source passages are unavailable. Intake and evidence tools remain available.")
        if not payload.fictional_for_gemini:
            return support_report(context.scope, search, "These are excerpts for review. Enable Gemini only when your case text and interview answers are entirely fictional.")
        if service.settings.environment == "production":
            return support_report(context.scope, search, "Cloud generation is available for fictional development cases.")

        # Only confirmed fictional interview text and public legislation enter the Gemini payload.
        clipped = {key: value[:2200] for key, value in context.records.items()}
        try:
            report, extra = generate_report(service.gemini, clipped, search)
        except GenerationUnavailable as error:
            return support_report(context.scope, search, str(error))
        try:
            state = save_context(db, context, extra)
            state.report = report.model_dump(mode="json")
            state.report_key = key
            audit(db, user.id, "analysis.generated", "case", case.id)
            db.commit()
        except (IntegrityError, StaleDataError) as error:
            db.rollback()
            raise HTTPException(409, "The case changed during analysis. Refresh the case and try again.") from error
        return report

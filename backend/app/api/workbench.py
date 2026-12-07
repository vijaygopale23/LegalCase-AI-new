from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field
from typing import Literal

from ..access import access_for, begin_write, find_case
from ..intelligence.provider import GenerationUnavailable, analysis_lock
from ..models import Role, User
from ..models.workspace import WorkbenchReview
from ..schemas import Input
from ..security import Database, audit
from ..workbench.service import current_state, prepare_assistance
from ..workbench.types import Workbench
from .cases import CaseUser

router = APIRouter(tags=["Case workbench"])


class ReviewInput(Input):
    state: Literal["reviewed", "disputed", "unreviewed", "unresolved", "confirmed", "dismissed"]
    note: str = Field(default="", max_length=3000)
    correction: str = Field(default="", max_length=300)


def advocate_only(user: User) -> None:
    if user.role != Role.ADVOCATE:
        raise HTTPException(403, "Advocate access is required for the workbench.")


def state(db: Database, case_id: UUID, user: User, request: Request, **options):
    case = find_case(case_id, user, db)
    return current_state(db, case, user, request.app.state.retrieval, request.app.state.settings, **options)


@router.get("/cases/{case_id}/workbench")
def view(case_id: UUID, user: CaseUser, db: Database, request: Request) -> Workbench:
    advocate_only(user)
    with analysis_lock("workbench:" + str(case_id)):
        _, value = state(db, case_id, user, request)
        db.commit()
    return value


@router.post("/cases/{case_id}/workbench/assist")
def assist(case_id: UUID, user: CaseUser, db: Database, request: Request) -> Workbench:
    advocate_only(user)
    with analysis_lock("workbench:" + str(case_id)):
        if not access_for(db, find_case(case_id, user, db), user).evidence:
            raise HTTPException(403, "Evidence analysis is outside the current sharing permissions.")
        cache, value = state(db, case_id, user, request)
        if cache.assistance:
            return value
        initial = cache.source_key
        case = find_case(case_id, user, db)
        db.commit()
        try:
            extra, _ = prepare_assistance(db, case, user, value, request.app.state.gemini, request.app.state.settings)
        except GenerationUnavailable as error:
            # The owner may change the accessible records while Gemini is working.
            db.rollback()
            begin_write(db)
            _, current = state(db, case_id, user, request)
            db.commit()
            return current.model_copy(update={"notice": f"{error} {current.notice}"})
        db.rollback()
        begin_write(db)
        refreshed, _ = state(db, case_id, user, request)
        if refreshed.source_key != initial:
            raise HTTPException(409, "Case information changed during analysis. Refresh and try again.")
        _, value = state(db, case_id, user, request, assistance=extra)
        audit(db, user.id, "workbench.assisted", "case", str(case_id))
        db.commit()
        return value


@router.put("/cases/{case_id}/workbench/reviews/{item_id}")
def review(case_id: UUID, item_id: str, payload: ReviewInput, user: CaseUser, db: Database, request: Request) -> Workbench:
    advocate_only(user)
    with analysis_lock("workbench:" + str(case_id)):
        begin_write(db)
        _, value = state(db, case_id, user, request)
        if any(item.id == item_id for item in value.claims):
            allowed = ("reviewed", "disputed", "unreviewed")
        elif any(item.id == item_id for item in value.conflicts):
            allowed = ("unresolved", "confirmed", "dismissed")
        else:
            raise HTTPException(404, "This finding is no longer available.")
        if payload.state not in allowed or (payload.correction and payload.state != "reviewed"):
            raise HTTPException(422, "Choose an appropriate review status. Record a correction as a reviewed claim.")
        key = (str(case_id), user.id, item_id)
        saved = db.get(WorkbenchReview, key)
        if saved:
            saved.state, saved.note, saved.correction = payload.state, payload.note, payload.correction
        else:
            db.add(WorkbenchReview(case_id=key[0], reviewer_id=key[1], item_id=key[2],
                                   state=payload.state, note=payload.note, correction=payload.correction))
        db.flush()
        _, value = state(db, case_id, user, request)
        audit(db, user.id, "workbench.reviewed", "case", str(case_id))
        db.commit()
        return value

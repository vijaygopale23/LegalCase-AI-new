from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field
from sqlalchemy.dialects.sqlite import insert

from ..access import begin_write, find_case
from ..db import utc_now
from ..intelligence.resolution.service import plan_for
from ..intelligence.resolution.types import Outcome, State, Workspace
from ..models import CaseStatus
from ..models.resolution import ResolutionPreference, ResolutionProgress
from ..schemas import Input
from ..security import Database, audit
from .intelligence import Citizen

router = APIRouter(prefix="/cases/{case_id}/resolution", tags=["Citizen resolution"])


class RemedyInput(Input):
    remedy: str = Field(min_length=1, max_length=40)
    alternatives: list[Annotated[str, Field(min_length=1, max_length=40)]] | None = Field(default=None, max_length=8)
    amount: Decimal | None = Field(default=None, gt=0, le=10_000_000_000, decimal_places=2)
    justification: str = Field(default="", max_length=1600)


class ProgressInput(Input):
    status: State


class OutcomeInput(Input):
    outcome: Outcome
    note: str = Field(default="", max_length=2500)
    archive: bool = False


def workspace(db, case, request):
    services = request.app.state
    return plan_for(db, case, services.settings, services.retrieval)


def save_preference(db, case_id: str, **changes):
    saved = db.get(ResolutionPreference, case_id)
    if saved is None:
        db.add(ResolutionPreference(case_id=case_id, **changes))
        return
    for key, value in changes.items():
        setattr(saved, key, value)


@router.get("")
def view(case_id: UUID, user: Citizen, db: Database, request: Request) -> Workspace:
    # A cold public index can load slowly. Finish loading it before taking the SQLite writer lock.
    request.app.state.retrieval.prepare()
    begin_write(db)
    case = find_case(case_id, user, db, write=True)
    result = workspace(db, case, request)
    db.commit()
    return result


@router.put("/remedy")
def set_remedy(case_id: UUID, payload: RemedyInput, user: Citizen, db: Database, request: Request) -> Workspace:
    begin_write(db)
    case = find_case(case_id, user, db, write=True)
    prior = workspace(db, case, request)
    selected = next((item for item in prior.options if item.key == payload.remedy), None)
    if not selected:
        raise HTTPException(422, "Choose a remedy available in this case.")
    alternatives = (payload.alternatives if payload.alternatives is not None else
                    [key for key in prior.preference.alternatives if key != payload.remedy])
    available = {option.key for option in prior.options} - {payload.remedy}
    if len(alternatives) != len(set(alternatives)) or any(key not in available for key in alternatives):
        raise HTTPException(422, "Choose distinct alternative remedies available in this case.")
    if payload.amount is not None and (not selected.monetary or not payload.justification.strip()):
        raise HTTPException(422, "A monetary request needs an eligible remedy and a written explanation of the amount.")
    if payload.amount is None and payload.justification.strip():
        raise HTTPException(422, "Enter the claimed amount or remove its explanation.")
    save_preference(db, case.id, remedy=payload.remedy, alternatives=alternatives,
                    amount=format(payload.amount, "f") if payload.amount is not None else "",
                    justification=payload.justification)
    case.updated_at = utc_now()
    audit(db, user.id, "resolution.remedy_updated", "case", case.id)
    db.flush()
    result = workspace(db, case, request)
    db.commit()
    return result


@router.put("/steps/{step_key}")
def update_step(case_id: UUID, step_key: str, payload: ProgressInput, user: Citizen, db: Database, request: Request) -> Workspace:
    begin_write(db)
    case = find_case(case_id, user, db, write=True)
    current = workspace(db, case, request)
    allowed = {key for step in current.steps if step.key != "record" for key in (step.key, *(item.key for item in step.tasks))}
    if step_key not in allowed:
        raise HTTPException(404, "This action is not in the current roadmap.")
    prior = next((step for step in current.steps if step.key == step_key), None)
    if prior and prior.status == "not_applicable" and current.preference.outcome not in ("unresolved", "partial") and payload.status != "not_applicable":
        raise HTTPException(409, "Update the recorded case outcome before resuming this escalation action.")
    values = {"status": payload.status, "remedy": current.preference.remedy}
    db.execute(insert(ResolutionProgress).values(case_id=case.id, step_key=step_key, **values).on_conflict_do_update(
        index_elements=["case_id", "step_key"], set_=values))
    case.updated_at = utc_now()
    audit(db, user.id, "resolution.step_updated", "case", case.id)
    db.flush()
    result = workspace(db, case, request)
    db.commit()
    return result


@router.put("/outcome")
def record_outcome(case_id: UUID, payload: OutcomeInput, user: Citizen, db: Database, request: Request) -> Workspace:
    begin_write(db)
    case = find_case(case_id, user, db, write=True)
    if payload.outcome != "unresolved" and not payload.note.strip():
        raise HTTPException(422, "Describe what actually happened before saving the outcome.")
    if payload.archive and payload.outcome in ("unresolved", "partial"):
        raise HTTPException(422, "Only archive from Resolution after recording a completed outcome.")
    save_preference(db, case.id, outcome=payload.outcome, outcome_note=payload.note)
    if payload.archive:
        case.status = CaseStatus.CLOSED
    case.updated_at = utc_now()
    audit(db, user.id, "resolution.archived" if payload.archive else "resolution.outcome_recorded", "case", case.id)
    db.flush()
    result = workspace(db, case, request)
    db.commit()
    return result

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field, StringConstraints

from ..access import access_for, find_case
from ..intelligence.xai_case import explain_classification, revision, simulate, statements
from ..schemas import Input
from ..security import Database
from .cases import CaseUser
from .professional import Advocate

router = APIRouter(prefix="/xai", tags=["Explainability"])


class SemanticInput(Input):
    query: Annotated[str, StringConstraints(min_length=1, max_length=512)]
    passage_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class Scenario(Input):
    revision: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]
    statement: Annotated[int, Field(strict=True, ge=0, lt=40)]
    replacement: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


def reported_description(case_id, user, db) -> str:
    case = find_case(case_id, user, db)
    if not access_for(db, case, user).description or not case.description.strip():
        raise HTTPException(404, "No reported case description is available within your access.")
    return case.description


@router.post("/semantic")
async def semantic(payload: SemanticInput, user: CaseUser, request: Request):
    if not payload.query.strip():
        raise HTTPException(422, "Enter a question for the local comparison.")
    return await request.app.state.xai.explain(user.id, payload.query, payload.passage_id)


@router.get("/cases/{case_id}/classification")
def classification(case_id: UUID, user: CaseUser, db: Database,
                   displayed: Annotated[str, StringConstraints(max_length=180)] = ""):
    return explain_classification(reported_description(case_id, user, db), displayed)


@router.get("/cases/{case_id}/what-if")
def what_if_options(case_id: UUID, user: Advocate, db: Database):
    description = reported_description(case_id, user, db)
    options = statements(description)
    return {"revision": revision(description), "statements": [
        {"id": index, "text": text} for index, (_, _, text) in enumerate(options[:40])
    ], "limited": len(options) > 40}


@router.post("/cases/{case_id}/what-if")
def what_if(case_id: UUID, payload: Scenario, user: Advocate, db: Database):
    description = reported_description(case_id, user, db)
    if payload.revision != revision(description):
        raise HTTPException(409, "The case description changed. Reopen the tool to choose a current statement.")
    options = statements(description)
    if payload.statement >= len(options):
        raise HTTPException(422, "Choose one of the available case statements.")
    selection = options[payload.statement]
    if payload.replacement == selection[2]:
        raise HTTPException(422, "Change the selected statement before running the comparison.")
    return simulate(description, selection, payload.replacement)

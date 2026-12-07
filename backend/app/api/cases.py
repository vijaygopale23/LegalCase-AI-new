from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import delete, update

from ..access import access_for, accessible_cases, find_case
from ..documents.storage import drain_deletions, queue_case_files
from ..models import Case, ConnectionRequest, User
from ..models.workspace import ShareAccess
from ..schemas import CaseCreate, CaseRead, CaseUpdate
from ..security import Database, audit, case_user

router = APIRouter(prefix="/cases", tags=["Cases"])
CaseUser = Annotated[User, Depends(case_user)]


def case_view(case: Case, user: User, db: Database) -> CaseRead:
    access = access_for(db, case, user)
    grant = db.get(ShareAccess, (case.id, user.id)) if not access.owner else None
    shared = db.get(ConnectionRequest, grant.invitation_id) if grant else None
    return CaseRead(
        id=case.id, title=shared.title if shared else case.title, category=shared.category if shared else case.category,
        description=case.description if access.description else "",
        status=case.status, created_at=case.created_at, updated_at=case.updated_at,
        can_edit=case.owner_id == user.id,
    )


@router.get("")
def list_cases(user: CaseUser, db: Database) -> list[CaseRead]:
    result = db.scalars(accessible_cases(user).order_by(Case.updated_at.desc(), Case.id))
    return [case_view(case, user, db) for case in result]


@router.post("", status_code=201)
def create_case(payload: CaseCreate, user: CaseUser, db: Database) -> CaseRead:
    case = Case(owner_id=user.id, **payload.model_dump())
    db.add(case)
    db.flush()
    audit(db, user.id, "case.created", "case", case.id)
    db.commit()
    return case_view(case, user, db)


@router.get("/{case_id}")
def get_case(case_id: UUID, user: CaseUser, db: Database) -> CaseRead:
    return case_view(find_case(case_id, user, db), user, db)


@router.patch("/{case_id}")
def edit_case(case_id: UUID, payload: CaseUpdate, user: CaseUser, db: Database) -> CaseRead:
    case = find_case(case_id, user, db, write=True)
    changes = {
        field: value for field, value in payload.model_dump(exclude_unset=True).items()
        if getattr(case, field) != value
    }
    if not changes:
        return case_view(case, user, db)

    result = db.execute(
        update(Case).where(Case.id == str(case_id), Case.owner_id == user.id).values(**changes)
    )
    if not result.rowcount:
        raise HTTPException(404, "Case not found.")
    db.refresh(case)
    view = case_view(case, user, db)
    audit(db, user.id, "case.updated", "case", case.id)
    db.commit()
    return view


@router.delete("/{case_id}", status_code=204)
def delete_case(case_id: UUID, user: CaseUser, db: Database, request: Request) -> None:
    case = find_case(case_id, user, db, write=True)
    queue_case_files(db, case.id)
    result = db.execute(delete(Case).where(Case.id == case.id, Case.owner_id == user.id))
    if not result.rowcount:
        raise HTTPException(404, "Case not found.")
    audit(db, user.id, "case.deleted", "case", case.id)
    db.commit()
    drain_deletions(db, request.app.state.settings)

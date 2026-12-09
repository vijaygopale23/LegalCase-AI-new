from typing import Annotated, Literal
from uuid import UUID, uuid5
import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..access import access_for, accessible_cases, begin_write, find_case
from ..db import utc_now
from ..intelligence.case_diff import compare, entry
from ..intelligence.matter import identify_matter
from ..intelligence.provider import fingerprint
from ..models import Case, Draft, ProfessionalDraftBasis, ProfessionalIntake, ProfessionalInvestigation, ProfessionalReview, ProfessionalSnapshot, Role, StudioDraft, User
from ..schemas import Input
from ..security import Database, audit, case_user, current_user
from ..workbench.professional import Workspace, load
from ..workbench.inquiry import load_inquiry, scope_for
from ..workbench.inquiry_types import Inquiry
from .cases import case_view
from .intelligence import INTAKE_NAMESPACE
from .sharing import inbox

router = APIRouter(tags=["Advocate professional workspace"])
logger = logging.getLogger(__name__)


def advocate(user: Annotated[User, Depends(case_user)]) -> User:
    if user.role != Role.ADVOCATE:
        raise HTTPException(403, "Advocate access is required.")
    return user


Advocate = Annotated[User, Depends(advocate)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=180)]


class CaseDetails(Input):
    client: ShortText = ""
    location: ShortText = ""
    objective: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1500)] = ""


class Intake(CaseDetails):
    request_id: UUID
    mode: Literal["dispute", "documents"]
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=10000)] = ""
    title: ShortText = ""


class Review(Input):
    basis: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    state: Literal["confirmed", "corrected", "challenged", "unresolved"]
    rationale: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    correction: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""


class InvestigationReview(Review):
    references: list[Annotated[str, StringConstraints(max_length=100)]] = Field(default_factory=list, max_length=12)


def projection(value):
    return {
        "Document": {doc.id: entry(doc.name, doc.category + " · " + doc.extraction) for doc in value.files},
        "Finding": {item.key: entry(item.label, item.value + " · " + item.status + (
            " · Professional review requires reconsideration." if item.review and item.review.reconsider else
            " · Professional review: " + item.review.state if item.review else ""), [item.source])
            for item in value.findings if item.group not in ("Legislation discussed", "Cases cited in the document")},
        "Priority": {value: entry(value, value) for value in value.priorities},
        "Case position": {"position": entry("Procedural position", value.procedural_position)},
        "Case details": {name: entry(label, current) for name, label, current in (
            ("client", "Client", value.client), ("location", "Location", value.location), ("objective", "Client objective", value.objective),
        ) if current},
    }


def save_snapshot(db, case, user, value):
    # Store only current accessible input. Shared readers never receive older scope history.
    current = projection(value)
    key = fingerprint(current)
    row = db.get(ProfessionalSnapshot, (case.id, user.id))
    if row is None:
        row = ProfessionalSnapshot(case_id=case.id, reader_id=user.id, revision=key, result=current, changed_at=case.updated_at)
        db.add(row)
    elif row.revision != key:
        differences = compare(row.result, current)
        now = utc_now()
        if differences and not value.shared:
            row.updates = [{"at": now.isoformat(), "changes": differences[:100]}, *(row.updates or [])][:15]
        row.revision, row.result, row.changed_at = key, current, now
    return row


def workspace(db, case, user, services):
    value = load(db, case, user, services)
    row = save_snapshot(db, case, user, value)
    value.changes = row.updates or []
    value.updated_at = max(row.changed_at, case.updated_at) if not value.shared else row.changed_at
    if not value.shared:
        from ..models.workspace import DraftRevision

        for draft in db.scalars(select(Draft).where(Draft.case_id == case.id, Draft.author_id == user.id).limit(30)):
            last = db.scalar(select(DraftRevision.created_at).where(DraftRevision.draft_id == draft.id)
                             .order_by(DraftRevision.number.desc()).limit(1)) or draft.created_at
            if row.changed_at > last and not db.get(ProfessionalDraftBasis, draft.id) and not db.get(StudioDraft, draft.id):
                value.stale_drafts.append({"id": draft.id, "title": draft.title})
    return value


def track_professional(request, case_id):
    services = request.app.state
    try:
        with Session(services.engine, expire_on_commit=False) as db:
            user = current_user(request, db)
            if user.role != Role.ADVOCATE:
                return
            db.rollback()
            begin_write(db)
            user = current_user(request, db)
            case = find_case(case_id, user, db, write=True)
            save_snapshot(db, case, user, load(db, case, user, services))
            if db.get(ProfessionalInvestigation, (case.id, user.id)):
                load_inquiry(db, case, user, services, include_graph=False)
            db.commit()
    except HTTPException:
        return
    except (ValueError, RuntimeError, OSError) as exc:
        logger.warning("Advocate case changes could not refresh (%s).", type(exc).__name__)


@router.post("/advocate/cases", status_code=201)
def create(payload: Intake, user: Advocate, db: Database):
    if payload.mode == "dispute" and len(payload.description) < 12:
        raise HTTPException(422, "Provide a short description of the dispute.")
    begin_write(db)
    key = str(uuid5(INTAKE_NAMESPACE, f"advocate-intake:{user.id}:{payload.request_id}"))
    fields = payload.model_dump(mode="json", exclude={"request_id"})
    if not payload.title:
        fields.pop("title")
    basis = fingerprint(fields)
    case = db.get(Case, key)
    if case:
        recorded = db.get(ProfessionalIntake, key)
        if not recorded or recorded.fingerprint != basis:
            raise HTTPException(409, "This intake belongs to a different set of case details.")
    else:
        matter = identify_matter(payload.description)
        title = payload.title or (matter.title if payload.description else "Document review")
        case = Case(id=key, owner_id=user.id, title=title, category=matter.category, description=payload.description)
        db.add(case)
        db.flush()
        db.add(ProfessionalIntake(case_id=key, mode=payload.mode, client=payload.client,
                                  location=payload.location, objective=payload.objective, fingerprint=basis))
        audit(db, user.id, "advocate.case_created", "case", key)
    value = case_view(case, user, db)
    db.commit()
    return value


@router.post("/advocate/cases/preview")
def preview(payload: Intake, user: Advocate):
    matter = identify_matter(payload.description)
    return {"title": matter.title if payload.description else "", "category": matter.category, "subtype": matter.subtype}


@router.get("/cases/{case_id}/professional")
def read(case_id: UUID, user: Advocate, db: Database, request: Request) -> Workspace:
    begin_write(db)
    case = find_case(case_id, user, db)
    value = workspace(db, case, user, request.app.state)
    db.commit()
    return value


@router.get("/cases/{case_id}/professional/investigation")
def investigation(case_id: UUID, user: Advocate, db: Database, request: Request, graph: bool = True) -> Inquiry:
    begin_write(db)
    case = find_case(case_id, user, db)
    value = load_inquiry(db, case, user, request.app.state, include_graph=graph)
    db.commit()
    return value


@router.put("/cases/{case_id}/professional/investigation/reviews/{finding_id}")
def investigation_review(case_id: UUID, finding_id: str, payload: InvestigationReview,
                         user: Advocate, db: Database, request: Request, graph: bool = True) -> Inquiry:
    if (payload.state == "corrected") != bool(payload.correction):
        raise HTTPException(422, "Provide a correction only when correcting the finding.")
    begin_write(db)
    case = find_case(case_id, user, db)
    value = load_inquiry(db, case, user, request.app.state, include_graph=False)
    target = next((item for item in value.review_targets() if item.id == finding_id), None)
    if not target or not target.sources:
        raise HTTPException(404, "This finding is unavailable in the current scope.")
    if payload.basis != target.basis:
        raise HTTPException(409, "Comparable evidence changed. Refresh the finding before reviewing.")
    sources = {source.id: source for source in target.sources}
    if set(payload.references) - sources.keys():
        raise HTTPException(422, "Choose references from the current finding.")
    access = access_for(db, case, user)
    state = payload.model_dump(exclude={"references"}) | {
        "reviewer": user.name, "reviewed_at": utc_now().isoformat(), "original": target.original,
        "source": target.sources[0].model_dump(mode="json"),
        "references": [sources[key].model_dump(mode="json") for key in dict.fromkeys(payload.references)],
        "scope": {"investigation": scope_for(db, case, user, access),
                  "documents": sorted({source.document_id for source in target.sources if source.document_id}),
                  "description": access.description, "interview": access.interview},
    }
    saved = db.get(ProfessionalReview, (case.id, user.id, finding_id))
    if saved:
        state["previous"] = [{key: value for key, value in saved.state.items() if key != "previous"},
                             *saved.state.get("previous", [])][:15]
        saved.state = state
    else:
        db.add(ProfessionalReview(case_id=case.id, reader_id=user.id, finding_id=finding_id, state=state))
    db.flush()
    audit(db, user.id, "professional.investigation_reviewed", "case", case.id)
    value = load_inquiry(db, case, user, request.app.state, include_graph=graph)
    db.commit()
    return value


@router.put("/cases/{case_id}/professional/details")
def update_details(case_id: UUID, payload: CaseDetails, user: Advocate, db: Database, request: Request) -> Workspace:
    begin_write(db)
    case = find_case(case_id, user, db, write=True)
    stored = db.get(ProfessionalIntake, case.id)
    fields = payload.model_dump()
    if not stored:
        db.add(ProfessionalIntake(case_id=case.id, mode="dispute", fingerprint="", **fields))
    else:
        stored.client, stored.location, stored.objective = payload.client, payload.location, payload.objective
    audit(db, user.id, "advocate.case_details_updated", "case", case.id)
    db.flush()
    value = workspace(db, case, user, request.app.state)
    db.commit()
    return value


@router.post("/cases/{case_id}/professional/identify")
def identify(case_id: UUID, user: Advocate, db: Database, request: Request) -> Workspace:
    begin_write(db)
    case = find_case(case_id, user, db, write=True)
    value = workspace(db, case, user, request.app.state)
    title = (value.title if value.title != case.title else value.files[0].category + " review" if value.files else "") if case.title == "Document review" else ""
    if title:
        case.title = title
        case.category = value.category
        value.title = title
        audit(db, user.id, "advocate.case_identified", "case", case.id)
    db.commit()
    return value


@router.put("/cases/{case_id}/professional/reviews/{finding_id}")
def review(case_id: UUID, finding_id: str, payload: Review, user: Advocate, db: Database, request: Request) -> Workspace:
    if (payload.state == "corrected") != bool(payload.correction):
        raise HTTPException(422, "Provide a correction only when correcting the finding.")
    begin_write(db)
    case = find_case(case_id, user, db)
    value = workspace(db, case, user, request.app.state)
    finding = next((item for item in value.findings if item.key == finding_id), None)
    if not finding:
        raise HTTPException(404, "This finding is unavailable in the current scope.")
    if finding.basis != payload.basis:
        raise HTTPException(409, "The related evidence changed. Refresh the finding and review its sources.")
    key = (case.id, user.id, finding_id)
    saved = db.get(ProfessionalReview, key)
    state = payload.model_dump() | {"reviewer": user.name, "reviewed_at": utc_now().isoformat(),
                                   "original": finding.value, "source": finding.source.model_dump(mode="json")}
    access = access_for(db, case, user)
    state["scope"] = {"description": access.description, "interview": access.interview, "documents": [item.id for item in value.files]}
    if saved:
        saved.state = state | {"previous": [
            {name: value for name, value in saved.state.items() if name != "previous"}, *saved.state.get("previous", [])
        ][:15]}
    else:
        db.add(ProfessionalReview(case_id=case.id, reader_id=user.id, finding_id=finding_id, state=state))
    db.flush()
    audit(db, user.id, "professional.finding_reviewed", "case", case.id)
    value = workspace(db, case, user, request.app.state)
    db.commit()
    return value


@router.get("/advocate/workspace")
def index(user: Advocate, db: Database, request: Request):
    begin_write(db)
    rows = db.scalars(accessible_cases(user).order_by(Case.updated_at.desc(), Case.id).limit(100)).all()
    entries = []
    recent = []
    scoped_cases = set()
    for case in rows:
        access = access_for(db, case, user)
        value = workspace(db, case, user, request.app.state)
        record = case_view(case, user, db)
        cached = db.get(ProfessionalInvestigation, (case.id, user.id))
        scoped = (cached and access.evidence and cached.scope == scope_for(db, case, user, access)
                  and (access.owner or ("Document" in cached.projection and
                       set(cached.projection["Document"]) <= {file.id for file in value.files})))
        if scoped:
            scoped_cases.add(case.id)
        findings = cached.projection.get("Evidence finding", {}) if scoped else {}
        comparisons = cached.projection.get("Comparison", {}) if scoped else {}
        reviews = sum("Reconsideration requested" in item["value"] for item in findings.values())
        money = [item for item in value.findings if item.group in ("Financial information", "Payment and financial terms")
                 or item.label in ("Purchase amount", "Security deposit", "Monthly rent", "Invoice total", "Amount paid")]
        affected = list(value.stale_drafts)
        if scoped and access.owner:
            affected.extend({"id": draft.id, "title": draft.title} for draft, basis in db.execute(
                select(Draft, ProfessionalDraftBasis).join(ProfessionalDraftBasis).where(
                    Draft.case_id == case.id, Draft.author_id == user.id, ProfessionalDraftBasis.revision != cached.revision)))
        entries.append({"id": case.id, "title": value.title, "category": value.category, "client": value.client,
                        "stage": value.stage, "subtype": value.subtype, "shared": value.shared, "updated_at": value.updated_at,
                        "issue": value.priorities[0] if value.priorities else "",
                        "needs_review": bool(reviews) or any(item.review and item.review.reconsider for item in value.findings),
                        "review_count": reviews, "discrepancy_count": len(comparisons) if scoped else None,
                        "financial": list(dict.fromkeys(f"{item.label} · {item.value}" for item in money))[:3],
                        "affected_drafts": affected,
                        "archived": record.status.value == "closed"})
        if value.stage != "Archived":
            recent.extend({"case_id": case.id, "case_title": value.title, "id": file.id, "name": file.name, "at": file.created_at}
                          for file in value.files)
    pending = [item for item in inbox(user, db) if item["status"] == "pending"]
    from .drafts import list_drafts

    recent_drafts = list_drafts(user, db)
    entries_by_id = {item["id"]: item for item in entries}
    for item in recent_drafts:
        case = entries_by_id.get(item["case_id"])
        if not case or not item["studio"] or not item["investigation_changed"] or item["case_id"] not in scoped_cases:
            continue
        case["affected_drafts"].append({"id": item["id"], "title": item["title"]})
    db.commit()
    return {"cases": entries, "evidence": sorted(recent, key=lambda row: row["at"], reverse=True)[:6],
            "requests": pending[:5], "pending_count": len(pending), "drafts": recent_drafts[:5]}

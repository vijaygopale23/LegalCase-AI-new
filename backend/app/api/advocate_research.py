from types import SimpleNamespace
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import Field, StringConstraints
from sqlalchemy import select

from ..access import begin_write, find_case
from ..db import utc_now
from ..drafting.studio_storage import create_studio_draft, draft_for_request
from ..intelligence.provider import fingerprint
from ..legal.advocate_research import respond
from ..legal.refresh import refresh_missing
from ..models import ResearchConversation, ResearchTurn, SavedResearch
from ..schemas import Input
from ..security import Database, audit
from ..workbench.inquiry import load_inquiry
from ..workbench.studio_scope import case_scope, visible_scope
from .professional import Advocate

router = APIRouter(prefix="/advocate/research", tags=["Advocate research conversations"])
Title = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=3000)]


class ConversationInput(Input):
    title: Title = ""


class Prompt(Input):
    request_id: UUID
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=3500)]
    mode: Literal["general", "case", "judgment"] = "general"
    case_id: UUID | None = None


class SaveFinding(Input):
    turn_id: UUID
    selection: Annotated[str, StringConstraints(max_length=80)]
    issue: Annotated[str, StringConstraints(max_length=100)] = ""
    comments: Text = ""


class ReviewFinding(Input):
    state: Literal["accepted", "challenged", "unresolved"]
    reasoning: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class Memo(Input):
    request_id: UUID
    turn_id: UUID
    title: Title = ""
    assumptions: Text = ""


def owned(db, identifier, user):
    row = db.get(ResearchConversation, str(identifier), populate_existing=True)
    if not row or row.owner_id != user.id:
        raise HTTPException(404, "Research conversation not found.")
    return row


def header(row, turns):
    first = next((turn.question for turn in turns if not turn.case_id), "")
    label = row.title or (" ".join(first.split())[:80] or "Case research" if turns else "New research")
    return {"id": row.id, "title": label, "updated_at": row.updated_at}


def visible_turns(db, row, user):
    turns = db.scalars(select(ResearchTurn).where(ResearchTurn.conversation_id == row.id)
                       .order_by(ResearchTurn.created_at.desc(), ResearchTurn.id.desc()).limit(80))
    return [turn for turn in reversed(list(turns)) if visible_scope(db, turn.case_id, user, turn.scope)]


def serialized(row):
    return {"id": row.id, "request_id": row.request_id, "question": row.question, "mode": row.mode,
            "case_id": row.case_id, "response": row.response, "created_at": row.created_at}


def valid_turn(db, turn_id, user):
    turn = db.get(ResearchTurn, str(turn_id))
    if not turn or not visible_scope(db, turn.case_id, user, turn.scope):
        raise HTTPException(404, "Research response not found.")
    owned(db, turn.conversation_id, user)
    return turn


@router.get("/conversations")
def conversations(user: Advocate, db: Database, q: str = ""):
    query = q[:100].strip().casefold()
    results = []
    for row in db.scalars(select(ResearchConversation).where(ResearchConversation.owner_id == user.id)
                          .order_by(ResearchConversation.updated_at.desc()).limit(100)):
        turns = visible_turns(db, row, user)
        item = header(row, turns)
        if not query or query in item["title"].casefold() or any(query in turn.question.casefold() for turn in turns):
            results.append(item)
    return results


@router.post("/conversations", status_code=201)
def create(payload: ConversationInput, user: Advocate, db: Database):
    row = ResearchConversation(owner_id=user.id, title=payload.title)
    db.add(row)
    db.flush()
    audit(db, user.id, "research.conversation_created", "conversation", row.id)
    value = header(row, [])
    db.commit()
    return value


@router.get("/conversations/{identifier}")
def read(identifier: UUID, user: Advocate, db: Database):
    row = owned(db, identifier, user)
    turns = visible_turns(db, row, user)
    return header(row, turns) | {"turns": [serialized(turn) for turn in turns]}


@router.patch("/conversations/{identifier}")
def rename(identifier: UUID, payload: ConversationInput, user: Advocate, db: Database):
    begin_write(db)
    row = owned(db, identifier, user)
    if not payload.title:
        raise HTTPException(422, "Enter a conversation title.")
    row.title, row.updated_at = payload.title, utc_now()
    value = header(row, [])
    db.commit()
    return value


@router.delete("/conversations/{identifier}", status_code=204)
def delete(identifier: UUID, user: Advocate, db: Database):
    begin_write(db)
    row = owned(db, identifier, user)
    audit(db, user.id, "research.conversation_deleted", "conversation", row.id)
    db.delete(row)
    db.commit()


@router.post("/conversations/{identifier}/turns", status_code=201)
def send(identifier: UUID, payload: Prompt, user: Advocate, db: Database, request: Request, background: BackgroundTasks):
    if (payload.mode == "case" and not payload.case_id) or (payload.mode == "general" and payload.case_id):
        raise HTTPException(422, "Select a case only in case or judgment research.")
    begin_write(db)
    row = owned(db, identifier, user)
    case_id = str(payload.case_id) if payload.case_id else None
    existing = db.scalar(select(ResearchTurn).where(ResearchTurn.conversation_id == row.id,
                         ResearchTurn.request_id == str(payload.request_id)))
    if existing:
        if (existing.question, existing.mode, existing.case_id) != (payload.question, payload.mode, case_id):
            raise HTTPException(409, "This request already belongs to another question.")
        return serialized(valid_turn(db, existing.id, user))
    case = find_case(payload.case_id, user, db) if payload.case_id else None
    scope = case_scope(db, case, user) if case else {}
    context = load_inquiry(db, case, user, request.app.state, include_graph=False) if case else None
    history = [turn.response | {"question": turn.question} for turn in visible_turns(db, row, user)
               if turn.case_id == case_id and turn.scope == scope][-35:]
    prior = [] if not case else [finding for finding in db.scalars(select(SavedResearch).where(
        SavedResearch.case_id == case.id, SavedResearch.reader_id == user.id,
    ).order_by(SavedResearch.created_at.desc()).limit(12)) if visible_scope(db, case.id, user, finding.scope)]
    prior = [SimpleNamespace(result=item.result, revision=item.revision, reviews=item.reviews) for item in prior]
    db.commit()
    response = respond(payload.question, payload.mode, history, context, request.app.state, prior)
    missing = response.pop("missing_source_keys")
    begin_write(db)
    row = owned(db, identifier, user)
    if case_id and not visible_scope(db, case_id, user, scope):
        raise HTTPException(403, "Case access changed while preparing the answer. Reselect the case before continuing.")
    existing = db.scalar(select(ResearchTurn).where(ResearchTurn.conversation_id == row.id,
                         ResearchTurn.request_id == str(payload.request_id)))
    if existing:
        if (existing.question, existing.mode, existing.case_id) != (payload.question, payload.mode, case_id):
            raise HTTPException(409, "This request already belongs to another question.")
        return serialized(valid_turn(db, existing.id, user))
    turn = ResearchTurn(conversation_id=row.id, request_id=str(payload.request_id), question=payload.question,
                        mode=payload.mode, case_id=case_id, response=response, scope=scope,
                        revision=context.revision if context else "")
    db.add(turn)
    row.updated_at = utc_now()
    db.flush()
    value = serialized(turn)
    db.commit()
    settings = request.app.state.settings
    if missing and settings.environment == "development":
        background.add_task(refresh_missing, settings, missing)
    return value


def finding_output(row, current):
    review_basis = row.reviews[0]["investigation_revision"] if row.reviews else row.revision
    return {"id": row.id, "created_at": row.created_at, **row.result, "reviews": row.reviews,
            "case_changed": bool(row.revision and current != row.revision),
            "reconsider": bool(review_basis and current != review_basis)}


@router.get("/cases/{case_id}/findings")
def findings(case_id: UUID, user: Advocate, db: Database, request: Request):
    begin_write(db)
    case = find_case(case_id, user, db)
    case_scope(db, case, user)
    rows = list(db.scalars(select(SavedResearch).where(SavedResearch.case_id == case.id,
                SavedResearch.reader_id == user.id).order_by(SavedResearch.created_at.desc()).limit(60)))
    if not rows:
        return []
    current = load_inquiry(db, case, user, request.app.state, include_graph=False).revision
    result = [finding_output(row, current) for row in rows if visible_scope(db, case.id, user, row.scope)]
    db.commit()
    return result


@router.post("/cases/{case_id}/findings", status_code=201)
def save(case_id: UUID, payload: SaveFinding, user: Advocate, db: Database, request: Request):
    begin_write(db)
    case = find_case(case_id, user, db)
    scope = case_scope(db, case, user)
    turn = valid_turn(db, payload.turn_id, user)
    if turn.case_id and turn.case_id != case.id:
        raise HTTPException(422, "A case-specific response can only be saved to that same case.")
    section = next((item for item in turn.response["sections"] if item["id"] == payload.selection), None)
    if section is None:
        raise HTTPException(422, "Select an available finding.")
    current = load_inquiry(db, case, user, request.app.state, include_graph=False)
    issue = next((item for item in current.issues if item.id == payload.issue), None)
    if payload.issue and not issue:
        raise HTTPException(422, "Choose a current case issue.")
    existing = db.scalar(select(SavedResearch).where(SavedResearch.case_id == case.id,
                         SavedResearch.reader_id == user.id, SavedResearch.origin == turn.id,
                         SavedResearch.selection == payload.selection))
    if existing:
        if not visible_scope(db, case.id, user, existing.scope):
            raise HTTPException(404, "Saved finding unavailable under the current scope.")
        return finding_output(existing, current.revision)
    sources = [item for item in turn.response["sources"] if item["id"] in section["sources"]]
    result = {"question": turn.question, "heading": section["heading"], "text": section["text"], "comments": payload.comments,
              "issue_id": issue.id if issue else "", "issue": issue.question if issue else "", "sources": sources,
              "research_date": turn.created_at.isoformat()}
    saved = SavedResearch(case_id=case.id, reader_id=user.id, origin=turn.id, selection=payload.selection,
                          scope=turn.scope or scope, revision=turn.revision or current.revision, result=result)
    db.add(saved)
    db.flush()
    audit(db, user.id, "research.finding_saved", "case", case.id)
    result = finding_output(saved, current.revision)
    db.commit()
    return result


@router.put("/cases/{case_id}/findings/{identifier}/review")
def review(case_id: UUID, identifier: UUID, payload: ReviewFinding, user: Advocate, db: Database, request: Request):
    begin_write(db)
    case = find_case(case_id, user, db)
    row = db.get(SavedResearch, str(identifier))
    if not row or row.case_id != case.id or row.reader_id != user.id or not visible_scope(db, case.id, user, row.scope):
        raise HTTPException(404, "Saved research finding not found.")
    current = load_inquiry(db, case, user, request.app.state, include_graph=False).revision
    row.reviews = [{"state": payload.state, "reasoning": payload.reasoning, "reviewer": user.name,
                    "at": utc_now().isoformat(), "investigation_revision": current}, *row.reviews][:20]
    audit(db, user.id, "research.finding_reviewed", "case", case.id)
    result = finding_output(row, current)
    db.commit()
    return result


@router.post("/memorandum", status_code=201)
def memorandum(payload: Memo, user: Advocate, db: Database):
    begin_write(db)
    turn = valid_turn(db, payload.turn_id, user)
    case = find_case(turn.case_id, user, db) if turn.case_id else None
    request_hash = fingerprint(payload.model_dump(mode="json"))
    existing = draft_for_request(db, user, payload.request_id)
    if existing:
        draft, row = existing
        if row.request_hash != request_hash or not visible_scope(db, draft.case_id, user, row.scope):
            raise HTTPException(409, "The request belongs to a different or unavailable draft.")
        return {"id": draft.id}
    sections = [{"id": "objective", "heading": "Research objective", "text": turn.question},
                {"id": "assumptions", "heading": "Material facts and assumptions", "text": payload.assumptions or
                 "[Confirm the material facts and assumptions before relying on this memorandum.]"}]
    sections.extend({key: item[key] for key in ("id", "heading", "text")} for item in turn.response["sections"])
    for position, item in enumerate(turn.response["judgments"]):
        sections.append({"id": "judgment-" + str(position), "heading": item["title"],
                         "text": "\n".join([*(item[key] for key in ("citation", "facts", "legal_issue", "reasoning", "decision", "difference", "limitations")),
                                            *(part["label"] + " · " + part["text"] for part in item.get("details", [])[:5])])})
    sources = turn.response["sources"]
    if sources:
        sections.append({"id": "sources", "heading": "Research sources",
                         "text": "\n".join(f"{source['title']} · {source.get('provision') or source['section']} {source['link']}".strip()
                                           for source in sources)[:6500]})
    sections.append({"id": "limitations", "heading": "Research limitations", "text": turn.response["limitations"]})
    details = {"fields": {}, "annexures": [], "sources": sources, "sections": sections,
               "generated": {item["id"]: item["text"] for item in sections}, "basis": turn.revision,
               "memo": True, "version": 1}
    draft, _ = create_studio_draft(db, user, payload.request_id, request_hash, "research_memo",
                                   payload.title or "Legal research memorandum", details, case, turn.scope)
    result = {"id": draft.id}
    db.commit()
    return result

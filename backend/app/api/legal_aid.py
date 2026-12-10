import re
from datetime import timedelta
from typing import Annotated
from uuid import UUID, uuid4, uuid5

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import Field, StringConstraints
from sqlalchemy import exists, select

from ..access import begin_write
from ..db import utc_now
from ..documents.decoder import AMOUNT, DATE
from ..intelligence.conversation import HYPOTHETICAL, SPECIFIC_DELIVERY, consumer_subject, reported
from ..intelligence.legal_aid import LANGUAGES, topic_for, respond
from ..intelligence.matter import identify_matter
from ..intelligence.preparation import OUTCOME, clauses, locate, rental_details, warranty_details
from ..models import AccountSettings, AidConversation, AidExchange
from ..schemas import Input
from ..security import Database, audit
from ..workbench.contradictions import detect
from ..workbench.inputs import Material
from ..workbench.service import timeline
from ..workbench.types import Source
from .intelligence import Citizen, INTAKE_NAMESPACE
from .preparation import PrepareInput, prepare_case

router = APIRouter(prefix="/legal-aid", tags=["Citizen Legal Aid"])
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3500)]


class SettingsInput(Input):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None
    language: LANGUAGES | None = None


class Prompt(Input):
    request_id: UUID
    question: Question
    fictional: bool = False


class Conversion(Input):
    request_id: UUID
    description: Annotated[str, StringConstraints(strip_whitespace=True, min_length=12, max_length=10000)]
    location: str = Field(default="", max_length=180)
    outcome: str = Field(default="", max_length=500)
    confirmed: bool


def owned(db, identifier, user):
    row = db.get(AidConversation, str(identifier), populate_existing=True)
    if row is None or row.owner_id != user.id:
        raise HTTPException(404, "Conversation not found.")
    return row


def header(row):
    return {"id": row.id, "title": row.title, "language": row.language, "updated_at": row.updated_at, "case_id": row.case_id}


def view(row):
    return {"id": row.id, "question": row.question, "status": row.status, "response": row.response,
            "created_at": row.created_at, "request_id": row.request_id, "fictional": row.fictional}


def turns(db, conversation_id, limit=150):
    return list(reversed(list(db.scalars(select(AidExchange).where(AidExchange.conversation_id == conversation_id)
                              .order_by(AidExchange.created_at.desc(), AidExchange.id.desc()).limit(limit)))))


@router.get("/conversations")
def conversations(user: Citizen, db: Database, q: str = ""):
    search = q.strip()[:100]
    rows = select(AidConversation).where(AidConversation.owner_id == user.id)
    if search:
        match = exists().where(AidExchange.conversation_id == AidConversation.id,
                               AidExchange.question.icontains(search, autoescape=True))
        rows = rows.where(AidConversation.title.icontains(search, autoescape=True) | match)
    return [header(row) for row in db.scalars(rows.order_by(AidConversation.updated_at.desc()).limit(100))]


@router.post("/conversations", status_code=201)
def create(payload: SettingsInput, user: Citizen, db: Database):
    settings = db.get(AccountSettings, user.id)
    row = AidConversation(owner_id=user.id, title=payload.title or "New conversation",
                          language=payload.language or (settings.language if settings else "auto"))
    db.add(row)
    db.flush()
    audit(db, user.id, "aid.conversation_created", "conversation", row.id)
    db.commit()
    return header(row)


@router.get("/conversations/{identifier}")
def detail(identifier: UUID, user: Citizen, db: Database):
    row = owned(db, identifier, user)
    return header(row) | {"turns": [view(item) for item in turns(db, row.id)]}


@router.patch("/conversations/{identifier}")
def settings(identifier: UUID, payload: SettingsInput, user: Citizen, db: Database):
    begin_write(db)
    row = owned(db, identifier, user)
    if payload.title:
        row.title = payload.title
    if payload.language:
        row.language = payload.language
    row.updated_at = utc_now()
    db.commit()
    return header(row)


@router.delete("/conversations/{identifier}", status_code=204)
def delete(identifier: UUID, user: Citizen, db: Database):
    begin_write(db)
    row = owned(db, identifier, user)
    audit(db, user.id, "aid.conversation_deleted", "conversation", row.id)
    db.delete(row)
    db.commit()


@router.post("/conversations/{identifier}/turns")
def send(identifier: UUID, payload: Prompt, request: Request, user: Citizen, db: Database):
    begin_write(db)
    row = owned(db, identifier, user)
    latest = db.scalar(select(AidExchange).where(AidExchange.conversation_id == row.id,
                        AidExchange.request_id == str(payload.request_id)))
    if latest and (latest.question != payload.question or latest.fictional != payload.fictional):
        raise HTTPException(409, "This message identifier was already used for a different question.")
    expired = utc_now() - timedelta(minutes=2)
    if latest and (latest.status == "complete" or latest.status == "pending" and latest.updated_at >= expired):
        return view(latest)
    pending = db.scalar(select(AidExchange).where(AidExchange.conversation_id == row.id, AidExchange.status == "pending",
                                                  AidExchange.updated_at >= expired))
    if pending:
        raise HTTPException(409, "Stop the active reply before sending a new question.")
    attempt = str(uuid4())
    if latest is None:
        latest = AidExchange(conversation_id=row.id, request_id=str(payload.request_id), question=payload.question,
                             fictional=payload.fictional, attempt=attempt)
        db.add(latest)
    else:
        latest.attempt, latest.status, latest.updated_at = attempt, "pending", utc_now()
    db.flush()
    recent = list(reversed(list(db.scalars(select(AidExchange).where(AidExchange.conversation_id == row.id,
        AidExchange.created_at <= latest.created_at,
        (AidExchange.status == "complete") | (AidExchange.id == latest.id),
    ).order_by(AidExchange.created_at.desc(), AidExchange.id.desc()).limit(100)))))
    all_fiction = not db.scalar(select(exists().where(AidExchange.conversation_id == row.id, AidExchange.fictional.is_(False))))
    history = [{"question": item.question, "fictional": all_fiction and item.fictional,
                "response": item.response or {}} for item in recent]
    if row.title == "New conversation":
        title = " ".join(payload.question.split())
        row.title = title[:75].rsplit(" ", 1)[0] + "…" if len(title) > 75 else title
    row.updated_at = utc_now()
    exchange_id, language = latest.id, row.language
    db.commit()

    service = request.app.state
    try:
        response = respond(service.retrieval, service.gemini, service.settings, history, language)
        status = "complete"
    except (ValueError, RuntimeError, OSError, TypeError, AttributeError):
        response, status = {}, "failed"
    begin_write(db)
    owned(db, identifier, user)
    latest = db.get(AidExchange, exchange_id, populate_existing=True)
    if latest.attempt == attempt and latest.status == "pending":
        latest.response, latest.status, latest.updated_at = response, status, utc_now()
    db.commit()
    return view(latest)


@router.put("/conversations/{identifier}/turns/{request_id}/stop")
def stop(identifier: UUID, request_id: UUID, user: Citizen, db: Database):
    begin_write(db)
    row = owned(db, identifier, user)
    turn = db.scalar(select(AidExchange).where(AidExchange.conversation_id == row.id,
                     AidExchange.request_id == str(request_id)))
    if turn is None:
        raise HTTPException(404, "Message not found.")
    if turn.status == "pending":
        turn.status, turn.updated_at = "stopped", utc_now()
    db.commit()
    return view(turn)


def proposed_case(db, row, selected=None):
    items = turns(db, row.id, 50)
    candidates, active, subject, consumer_group = [], "", "", 0
    groups = {}
    for item in items:
        if item.status != "complete":
            continue
        topic = (item.response or {}).get("topic") or topic_for(item.question)
        if topic and topic != "definition":
            active = topic
        if next_subject := consumer_subject(item.question, active):
            if subject and next_subject != subject:
                consumer_group += 1
            subject = next_subject
        group = (active, consumer_group if active == "consumer" else 0)
        groups[item.id] = group
        if active and topic != "definition" and reported(item.question):
            candidates.append({"id": item.id, "text": item.question, "topic": active})
    latest = groups[candidates[-1]["id"]] if candidates else None
    selected_ids = set(selected) if selected is not None else {item["id"] for item in candidates if groups[item["id"]] == latest}
    matches = [item for item in candidates if item["id"] in selected_ids]
    if selected is not None and (len({groups[item["id"]] for item in matches}) > 1 or selected_ids - {item["id"] for item in matches}):
        raise HTTPException(422, "Select reported facts about one topic from this conversation.")
    description = "\n".join(dict.fromkeys(item["text"] for item in matches))[:10000]
    matter = identify_matter(description)
    location, _ = locate(description, "")
    outcome = OUTCOME.search(description)
    outcome_text = outcome[1] if outcome else ""
    if not outcome and selected is None and latest:
        outcome_text = next((item.question for item in reversed(items) if groups.get(item.id) == latest
                            and not HYPOTHETICAL.search(item.question) and SPECIFIC_DELIVERY.search(item.question)
                            and re.search(r"\b(?:requesting|ask for|demanding)\b", item.question, re.I)), "")
        if outcome_text:
            outcome_text = re.split(r"\b(?:requesting|ask for|demanding)\b", outcome_text, maxsplit=1, flags=re.I)[-1].strip()
    facts, parties, events = [], [], []
    summary = "Review the reported events and identify what still needs confirmation."
    if description:
        source = Source(id=row.id, kind="case", title="Proposed facts from Legal Aid", quote=description)
        if matter.key == "warranty":
            facts, parties, events, summary = warranty_details(description, clauses([source]))
        elif matter.key == "rental":
            _, claims = Material([(source, "statement")], {}, set(), False).statements(rental=True)
            conflicts = detect(claims)
            facts, parties, events, summary = rental_details(description, clauses([source]), claims, conflicts, timeline(claims, conflicts))
    amounts = list(dict.fromkeys(match[0] for match in AMOUNT.finditer(description)))[:6]
    dates = list(dict.fromkeys(DATE.findall(description)))[:8]
    missing = ["Confirm the full names and roles of all parties", "Identify any disputed statements and relevant records"]
    if not dates:
        missing.append("Confirm the dates relevant to this dispute")
    return {"request_id": str(uuid5(INTAKE_NAMESPACE, "legal-aid:" + row.id)), "description": description,
            "title": matter.title, "category": matter.category, "location": "" if location == "Location to confirm" else location,
            "outcome": outcome_text[:500], "case_id": row.case_id, "candidates": candidates,
            "selected_ids": [item["id"] for item in matches],
            "summary": summary, "amounts": amounts, "reported_dates": dates, "missing": missing,
            "parties": [item.label for item in parties],
            "facts": [{"label": item.label, "value": item.value, "state": item.state} for item in (*facts, *events) if item.state != "unknown"]}


@router.get("/conversations/{identifier}/case-review")
def review(identifier: UUID, user: Citizen, db: Database, include: Annotated[list[UUID] | None, Query(max_length=50)] = None):
    return proposed_case(db, owned(db, identifier, user), [str(item) for item in include] if include is not None else None)


@router.post("/conversations/{identifier}/case-review", status_code=201)
def convert(identifier: UUID, payload: Conversion, user: Citizen, db: Database):
    begin_write(db)
    row = owned(db, identifier, user)
    expected = uuid5(INTAKE_NAMESPACE, "legal-aid:" + row.id)
    if not payload.confirmed or payload.request_id != expected:
        raise HTTPException(422, "Review the relevant case information and confirm before creating the case.")
    if row.case_id:
        return {"id": row.case_id}
    result = prepare_case(PrepareInput(request_id=expected, description=payload.description, location=payload.location,
                                       outcome=payload.outcome), user, db)
    row.case_id = result.id
    audit(db, user.id, "aid.case_created", "conversation", row.id)
    db.commit()
    return {"id": result.id}

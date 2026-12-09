import re
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field, StringConstraints
from sqlalchemy import select

from ..access import access_for, begin_write, find_case
from ..drafting.advocate_studio import context_for, describe, recommendations, sections_for, understood
from ..drafting.registry import ADVOCATE_REGISTRY
from ..drafting.instructions import MENTION
from ..drafting.studio_analysis import consumer_analysis, subject_for
from ..drafting.studio_storage import append_revision, attach, create_studio_draft, draft_for_request, render_sections
from ..intelligence.provider import fingerprint
from ..models import Draft, StudioDraft
from ..schemas import Input
from ..security import Database, audit
from ..workbench.studio_scope import case_scope, visible_scope
from .drafts import authorized, history, output
from .professional import Advocate

router = APIRouter(prefix="/advocate/studio", tags=["Advocate Drafting Studio"])
Instruction = Annotated[str, StringConstraints(strip_whitespace=True, max_length=3500)]
Value = Annotated[str, StringConstraints(strip_whitespace=True, max_length=3500)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=140)]
Fields = dict[Annotated[str, StringConstraints(max_length=40)], Value]
Tone = Literal["formal", "neutral", "settlement"]
OPTIONAL_REPORT_SECTIONS = ("Instructions and objective", "Chronology", "Supporting documents")
OPTIONAL_FIELDS = {"contact", "filing_date", "case_location", "payment_instructions", "advocate", "sender_address", "valuation", "position", "location", "verification"}
ANNEXURE_SECTIONS = {"Supporting documents", "13. Supporting documents and annexures", "Document inventory", "Annexure index"}


class Intake(Input):
    case_id: UUID | None = None
    kind: Short = ""
    instruction: Instruction = ""
    research_turn_id: UUID | None = None


class Create(Intake):
    request_id: UUID
    title: Short = ""
    fields: Fields = Field(default_factory=dict, max_length=30)
    annexures: list[UUID] = Field(default_factory=list, max_length=22)
    tone: Tone = "formal"
    omit_sections: list[Short] = Field(default_factory=list, max_length=6)


class Update(Input):
    revision: int = Field(ge=1)
    title: Short
    sections: dict[Annotated[str, StringConstraints(max_length=90)], Annotated[str, StringConstraints(max_length=6500)]] = Field(max_length=24)
    fields: Fields | None = Field(default=None, max_length=30)
    annexures: list[UUID] | None = Field(default=None, max_length=22)


class Regenerate(Input):
    revision: int = Field(ge=1)
    section: Annotated[str, StringConstraints(max_length=80)]
    replace_edit: bool = False


class LinkCase(Input):
    case_id: UUID
    revision: int = Field(ge=1)
    confirmed: Literal[True]


def context(db, case_id, user, service, text=""):
    case = find_case(case_id, user, db) if case_id else None
    scope = case_scope(db, case, user) if case else {}
    access = access_for(db, case, user) if case else None
    return case, scope, context_for(db, case, user, service, access, text)


def annexure_records(identifiers, files, *, strict):
    by_id = {item.id: item for item in files}
    ids = list(dict.fromkeys(str(value) for value in identifiers))
    if strict and any(identifier not in by_id for identifier in ids):
        raise HTTPException(422, "Select only supporting documents currently available in this case.")
    result = []
    for position, identifier in enumerate(ids, 1):
        file = by_id.get(identifier)
        if file:
            date = next((item.value for item in file.findings if item.label in ("Transaction date", "Decision date", "Notice date")), "")
            passage = next((item.source for item in file.findings if item.source.passage_id), None)
            result.append({"id": identifier, "label": "A" + str(position), "name": file.name,
                           "description": file.category, "reference": " · ".join(filter(None, (date, passage.locator if passage else "")))
                           or "Original record", "passage_id": passage.passage_id if passage else None})
    return result


def selection(payload):
    inferred = understood(payload.instruction)
    key = payload.kind or inferred
    if inferred == "unsupported" or (key and key not in ADVOCATE_REGISTRY):
        raise HTTPException(422, "This requested document is outside the supported professional template registry.")
    return key


def field_review(data, fields):
    states = {}
    for key, value in fields.items():
        explicit, case_value = data["instruction_fields"].get(key), data["case_fields"].get(key)
        states[key] = ("Conflicting information" if explicit and case_value and explicit.casefold() != case_value.casefold() else
                       "Extracted from instructions" if explicit else "Extracted from case records" if case_value else
                       "Taken from authorized profile" if key in data["profile_fields"] and value else "Requires confirmation" if value else "Missing")
    return states


def documents_for(data):
    return [{"id": item.id, "name": item.name, "type": item.category, "status": item.extraction,
             "date": next((row.value for row in item.findings if row.label.endswith("date")), ""),
             "relevance": next((row.value[:170] for row in item.findings if row.status != "missing"), item.summary[:170])}
            for item in data["files"]]


def prepared_fields(data, template, *, default_subject=True):
    fields = data["fields"]
    if default_subject and "subject" in template["fields"]:
        fields = fields | {"subject": subject_for(template["key"], data, template["name"])}
    return fields


def research_handoff(db, payload, user, data):
    if not payload.research_turn_id:
        return
    from .advocate_research import valid_turn
    turn = valid_turn(db, payload.research_turn_id, user)
    if turn.case_id != (str(payload.case_id) if payload.case_id else None):
        raise HTTPException(422, "Use the original research case selection for this handoff.")
    if data["inquiry"] and turn.revision != data["inquiry"].revision:
        raise HTTPException(409, "The investigation changed. Run the research again before using it in the draft.")
    data["handoff"] = turn.response


def merge_fields(current, supplied, template):
    allowed = set(template["fields"])
    if set(supplied) - allowed:
        raise HTTPException(422, "One or more fields do not belong to this template.")
    fields = {key: value for key, value in current.items() if key in allowed} | supplied
    days = fields.get("response_days")
    if days and (not re.fullmatch(r"[1-9]\d{0,2}", days) or int(days) > 365):
        raise HTTPException(422, "Enter a requested response period from 1 to 365 days.")
    return fields


def studio_record(db, draft_id, user):
    draft = authorized(db, draft_id, user)
    row = db.get(StudioDraft, draft.id)
    if not row or not visible_scope(db, draft.case_id, user, row.scope):
        raise HTTPException(404, "Studio draft not found.")
    return draft, row


def current_content(row, context, service, kind):
    details = row.details
    if details.get("memo"):
        return details["sections"], details["sources"], []
    annexures = annexure_records([item["id"] for item in details["annexures"]], context["files"], strict=False)
    legacy = details.get("version", 1) < 2 and kind != "analysis_report"
    fields = details["fields"] | ({"facts": context["case_fields"]["facts"]} if details.get("track_case_facts") and context["case_fields"].get("facts") else {})
    if not context["inquiry"] and details.get("matter_kind"):
        context = context | {"kind": details["matter_kind"]}
    generated, sources = sections_for(kind, fields, annexures, details["tone"], context | {"handoff": details.get("handoff", {})}, describe(kind, service, legacy=legacy),
                                      omit=details.get("omit_sections", ()))
    return generated, sources, annexures


def view(db, draft, row, context, service):
    details = row.details
    current_template = describe(draft.kind, service)
    template = (describe(draft.kind, service, legacy=True) if details.get("version", 1) < 2 and draft.kind != "analysis_report"
                and not details.get("memo") else current_template)
    new, sources, annexures = current_content(row, context, service, draft.kind)
    stale = [{"id": item["id"], "heading": item["heading"], "before": details["generated"].get(item["id"], ""),
              "after": item["text"]} for item in new if not details.get("memo") and
              details["generated"].get(item["id"]) != item["text"]]
    inquiry = context["inquiry"]
    state = details.get("field_states", {})
    validation = [{"item": label, "status": "Material inconsistency" if state.get(key) == "Conflicting information" else
                    "Included" if details["fields"].get(key) else "Missing information"}
                  for key, label in template["field_labels"].items() if key not in OPTIONAL_FIELDS or details["fields"].get(key)] if not details.get("memo") else []
    if draft.kind == "consumer_complaint" and not details.get("memo"):
        assessment = consumer_analysis(details["fields"], service.retrieval)
        validation += [{"item": "Conflicting figures for " + label, "status": "Material inconsistency"} for label in assessment["conflicts"]]
        validation.append({"item": "Completeness of each opposite party’s service address and contact", "status": "Requires review"})
    validation += [
        {"item": "Required sections", "status": "Missing information" if any(not item["text"] for item in details["sections"]) else "Included"},
        {"item": "Facts and manual assertions", "status": "Requires review"},
        {"item": "Citations edited by the advocate", "status": "Requires review"},
        {"item": "Source versions for generated material", "status": ("Requires review" if sources != details["sources"] else
                  "Included" if details["sources"] else "Unable to verify")},
        {"item": "Annexure availability", "status": "Missing information" if len(annexures) < len(details["annexures"]) else
         "Included" if annexures else "Not applicable"},
        {"item": "Forum, deadlines and filing requirements", "status": "Requires review" if template["official_topic"] else "Not applicable"},
    ]
    return output(db, draft) | {"body": draft.body, "template": template, "details": details,
        "validation": validation, "stale_sections": stale,
        "stale_research": bool(details.get("memo") and inquiry and details["basis"] != inquiry.revision),
        "template_changed": current_template["version"] != details["version"],
        "manual_sections": [item["id"] for item in details["sections"] if item["text"] != details["generated"].get(item["id"])],
        "available_documents": documents_for(context),
        "source_basis_changed": sources != details["sources"],
        "review": details.get("review")}


@router.get("/templates")
def templates(user: Advocate):
    from ..drafting.registry import TEMPLATE_CATEGORY
    return [{"key": key, "name": item.name, "purpose": item.purpose, "category": TEMPLATE_CATEGORY[key],
             "authority": item.authority, "classification": "Procedure-based specimen" if key in ("grievance", "consumer_complaint") else
             "Requires verification" if item.official_topic else "Professional template"} for key, item in ADVOCATE_REGISTRY.items()]


@router.post("/prepare")
def prepare(payload: Intake, user: Advocate, db: Database, request: Request):
    key = selection(payload)
    begin_write(db)
    _, _, data = context(db, payload.case_id, user, request.app.state, payload.instruction)
    research_handoff(db, payload, user, data)
    template = describe(key, request.app.state) if key else None
    if template and key == "analysis_report":
        template["optional_sections"] = [heading for heading in template["sections"] if heading in OPTIONAL_REPORT_SECTIONS]
    fields = ({name: prepared_fields(data, template).get(name, "") for name in template["fields"]} if template else {})
    assessment = consumer_analysis(fields, request.app.state.retrieval) if key == "consumer_complaint" else None
    mentioned = list(dict.fromkeys(item[0].lower() for item in MENTION.finditer(payload.instruction)))[:12]
    value = {"template": template, "fields": fields, "field_states": field_review(data, fields), "recommendations": recommendations(data),
             "suggested_title": subject_for(key, data, template["name"]) if template else "", "assessment": assessment,
             "mentioned": mentioned, "documents": documents_for(data), "handoff_sources": data.get("handoff", {}).get("sources", [])}
    db.commit()
    return value


@router.post("/drafts", status_code=201)
def create(payload: Create, user: Advocate, db: Database, request: Request):
    key = selection(payload)
    if not key:
        raise HTTPException(422, "Choose a template or describe a supported document.")
    begin_write(db)
    service = request.app.state
    case, scope, data = context(db, payload.case_id, user, service, payload.instruction)
    research_handoff(db, payload, user, data)
    inputs = payload.model_dump(mode="json")
    if not payload.omit_sections:
        inputs.pop("omit_sections")
    if not payload.research_turn_id:
        inputs.pop("research_turn_id")
    request_hash = fingerprint(inputs)
    existing = draft_for_request(db, user, payload.request_id)
    if existing:
        draft, row = existing
        if row.request_hash != request_hash or not visible_scope(db, draft.case_id, user, row.scope):
            raise HTTPException(409, "The request belongs to a different or unavailable draft.")
        return view(db, draft, row, data, service)
    template = describe(key, service)
    optional = set(template["sections"]) & set(OPTIONAL_REPORT_SECTIONS) if key == "analysis_report" else set()
    if set(payload.omit_sections) - optional:
        raise HTTPException(422, "Choose optional sections from the selected report template.")
    if payload.annexures and "Supporting documents" in payload.omit_sections:
        raise HTTPException(422, "Include supporting documents when selecting annexures.")
    fields = merge_fields(prepared_fields(data, template), payload.fields, template)
    records = annexure_records(payload.annexures, data["files"], strict=True)
    sections, sources = sections_for(key, fields, records, payload.tone, data, template, omit=payload.omit_sections)
    details = {"fields": fields, "field_states": field_review(data, fields), "tone": payload.tone, "annexures": records, "sources": sources, "sections": sections,
               "generated": {item["id"]: item["text"] for item in sections}, "version": template["version"],
               "track_case_facts": bool(data["case_fields"].get("facts") and data["case_fields"]["facts"] == fields.get("facts")),
               "handoff": data.get("handoff", {}), "matter_kind": data["kind"],
               "rendered_annexures": [item["id"] for item in records],
               "memo": False, "basis": data["inquiry"].revision if data["inquiry"] else "", "omit_sections": payload.omit_sections}
    generated_title = subject_for(key, data, template["name"])
    draft, row = create_studio_draft(db, user, payload.request_id, request_hash, key, payload.title or generated_title[:140], details, case, scope)
    value = view(db, draft, row, data, service)
    db.commit()
    return value


@router.get("/drafts/{draft_id}")
def read(draft_id: UUID, user: Advocate, db: Database, request: Request):
    begin_write(db)
    draft, row = studio_record(db, draft_id, user)
    _, _, data = context(db, draft.case_id, user, request.app.state)
    value = view(db, draft, row, data, request.app.state)
    db.commit()
    return value


def revise(db, draft, row, revision, details, title, user):
    latest = history(db, draft)
    if not latest or latest[0].number != revision:
        raise HTTPException(409, "A newer version of this draft exists. Reload before saving.")
    body = render_sections(details["sections"])
    if len(body) > 48000:
        raise HTTPException(422, "Shorten the document to 48,000 characters before saving.")
    row.details, draft.title, draft.body = details, title, body
    append_revision(db, draft, revision + 1)
    audit(db, user.id, "studio.draft_revised", "draft", draft.id)
    db.flush()


@router.put("/drafts/{draft_id}")
def update(draft_id: UUID, payload: Update, user: Advocate, db: Database, request: Request):
    begin_write(db)
    draft, row = studio_record(db, draft_id, user)
    service = request.app.state
    _, _, data = context(db, draft.case_id, user, service)
    details = row.details
    keys = {item["id"] for item in details["sections"]}
    if not payload.title or set(payload.sections) - keys:
        raise HTTPException(422, "Provide a title and select valid sections.")
    if details.get("memo") and (payload.fields is not None or payload.annexures is not None):
        raise HTTPException(422, "Edit this memorandum in its existing sections.")
    legacy = details.get("version", 1) < 2 and not details.get("memo")
    fields = details["fields"] if payload.fields is None else merge_fields(
        details["fields"], payload.fields, describe(draft.kind, service, legacy=legacy))
    annexures = details["annexures"] if payload.annexures is None else annexure_records(payload.annexures, data["files"], strict=True)
    if annexures and "Supporting documents" in details.get("omit_sections", []):
        raise HTTPException(422, "Generate a report with the supporting documents section to add annexures.")
    if row.scope.get("invitation") and {item["id"] for item in annexures} - set(row.scope["documents"]):
        raise HTTPException(409, "Create a new draft under the current case scope to include the additional records.")
    sections = [item | {"text": payload.sections.get(item["id"], item["text"])} for item in details["sections"]]
    track = details.get("track_case_facts", False) and fields.get("facts") == details["fields"].get("facts")
    revise(db, draft, row, payload.revision, details | {"sections": sections, "fields": fields, "annexures": annexures, "track_case_facts": track}, payload.title, user)
    value = view(db, draft, row, data, service)
    db.commit()
    return value


@router.post("/drafts/{draft_id}/regenerate")
def regenerate(draft_id: UUID, payload: Regenerate, user: Advocate, db: Database, request: Request):
    begin_write(db)
    draft, row = studio_record(db, draft_id, user)
    service = request.app.state
    _, scope, data = context(db, draft.case_id, user, service)
    details = row.details
    old = next((item for item in details["sections"] if item["id"] == payload.section), None)
    if not old:
        raise HTTPException(404, "Section not found.")
    if old["text"] != details["generated"].get(old["id"]) and not payload.replace_edit:
        raise HTTPException(409, "Confirm before replacing the manual edits to this section.")
    if details.get("memo"):
        refreshed = old | {"text": details["generated"][old["id"]]}
        generated, sources, annexures = [refreshed], details["sources"], details["annexures"]
    else:
        generated, sources, annexures = current_content(row, data, service, draft.kind)
        refreshed = next(item for item in generated if item["id"] == old["id"])
    saved = [refreshed if item["id"] == old["id"] else item for item in details["sections"]]
    basis = details["generated"] | {old["id"]: refreshed["text"]}
    complete = all(basis.get(item["id"]) == item["text"] for item in generated)
    next_details = details | {"sections": saved, "generated": basis}
    if refreshed["heading"] in ANNEXURE_SECTIONS:
        next_details["rendered_annexures"] = [item["id"] for item in annexures]
    if complete and not details.get("memo"):
        next_details |= {"sources": sources, "annexures": annexures,
                         "basis": data["inquiry"].revision if data["inquiry"] else ""}
    if scope.get("invitation") and scope != row.scope:
        # Existing material can still depend on all previously selected records.
        raise HTTPException(409, "Generate a new draft under the expanded case scope to include new material.")
    revise(db, draft, row, payload.revision, next_details, draft.title, user)
    value = view(db, draft, row, data, service)
    db.commit()
    return value


@router.post("/drafts/{draft_id}/link")
def link(draft_id: UUID, payload: LinkCase, user: Advocate, db: Database, request: Request):
    begin_write(db)
    draft, row = studio_record(db, draft_id, user)
    if draft.case_id:
        raise HTTPException(409, "This draft is already linked to a case.")
    service = request.app.state
    case, scope, data = context(db, payload.case_id, user, service)
    attach(db, draft, case, scope)
    row.scope = scope
    revise(db, draft, row, payload.revision, row.details, draft.title, user)
    value = view(db, draft, row, data, service)
    db.commit()
    return value

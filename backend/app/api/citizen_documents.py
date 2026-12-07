from typing import Annotated, Literal
import re
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select

from ..access import begin_write, find_case
from ..db import utc_now
from ..drafting.case_context import describe, load_context, recommendations, reference
from ..drafting.citizen_content import REPORT_SECTIONS, build_content, render_body
from ..drafting.exports import DOCX_MEDIA, docx_file, pdf_file
from ..drafting.registry import REGISTRY
from ..intelligence.case_diff import checkpoint
from ..intelligence.provider import fingerprint
from ..intelligence.resolution.service import LOCAL_TIME
from ..models import CaseDiffEntry, CitizenArtifact, Draft
from ..schemas import Input
from ..security import Database, audit
from .intelligence import Citizen

router = APIRouter(prefix="/cases/{case_id}", tags=["Citizen documents and case updates"])
SafeText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=38000)]
FieldValue = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1800)]


class Generate(Input):
    template: str = Field(max_length=50)
    fields: dict[str, FieldValue] = Field(default_factory=dict, max_length=10)
    annexures: list[UUID] = Field(default_factory=list, max_length=80)
    sections: list[str] = Field(default_factory=list, max_length=len(REPORT_SECTIONS))


class Section(BaseModel):
    title: str = Field(min_length=1, max_length=140)
    text: SafeText


class Edit(Input):
    revision: int = Field(ge=1)
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=140)]
    sections: list[Section] = Field(min_length=1, max_length=30)


class Configuration(Input):
    fields: dict[str, FieldValue] = Field(default_factory=dict, max_length=10)
    annexures: list[UUID] = Field(default_factory=list, max_length=80)


class Apply(Input):
    revision: int = Field(ge=1)
    replace: list[str] = Field(default_factory=list, max_length=30)
    basis: str = Field(min_length=64, max_length=64)
    configuration: Configuration | None = None


class Approve(Input):
    revision: int = Field(ge=1)
    reviewed: Literal[True]


def open_context(case_id, user, db, request):
    begin_write(db)
    case = find_case(case_id, user, db, write=True)
    context = load_context(db, case, user, request.app.state)
    titles = [row.state["title"] for row in artifact_rows(db, case.id) if row.template != "report"]
    titles.extend(db.scalars(select(Draft.title).where(Draft.case_id == case.id, Draft.author_id == user.id).order_by(Draft.title).limit(100)))
    context.existing_documents = tuple(sorted(set(titles), key=str.casefold))
    checkpoint(db, context)
    return context


def stored(db, case_id, identifier):
    row = db.get(CitizenArtifact, str(identifier))
    if row is None or row.case_id != case_id:
        raise HTTPException(404, "Saved document not found.")
    return row


def artifact_rows(db, case_id):
    return list(db.scalars(select(CitizenArtifact).where(CitizenArtifact.case_id == case_id)
                           .order_by(CitizenArtifact.updated_at.desc()).limit(100)))


def metadata(row):
    return {"id": row.id, "template": row.template, "revision": row.revision, "approved": row.approved,
            "title": row.state["title"], "updated_at": row.updated_at}


def current_content(row, context, instructions=None):
    instructions = instructions or row.state["inputs"]
    return build_content(context, row.template, instructions["fields"], instructions["annexures"], instructions["sections"],
                         row.state["prepared_at"], instructions.get("annexure_order"))


def configured(row, context, configuration):
    inputs = row.state["inputs"]
    if configuration is None:
        return inputs
    fields = {name: value for name, value in configuration.fields.items() if value.strip() and value != context.fields().get(name)}
    if set(configuration.fields) - set(REGISTRY[row.template].fields):
        raise HTTPException(422, "This template does not accept the supplied fields.")
    ids = list(dict.fromkeys(str(item) for item in configuration.annexures))
    if set(ids) - {file.id for file in context.files}:
        raise HTTPException(422, "Select annexures uploaded to this case.")
    history = list(dict.fromkeys([*inputs.get("annexure_order", inputs["annexures"]), *ids]))
    return inputs | {"fields": fields, "annexures": ids, "annexure_order": history}


def proposed(row, current):
    old = row.state["generated"]
    manual = {part["title"]: part["text"] for part in row.state["sections"]}
    original = {part["title"]: part["text"] for part in old["sections"]}
    now = {part["title"]: part["text"] for part in current["sections"]}
    affected = [{"title": key, "previous": original.get(key, ""), "proposed": now.get(key, ""),
                 "edited": manual.get(key, "") != original.get(key, "")}
                for key in dict.fromkeys((*original, *now)) if original.get(key) != now.get(key)]
    extras = []
    if old["annexures"] != current["annexures"]:
        extras.append("An attached record was removed, reprocessed, or reviewed. Check its references in your document.")
    if (old["sources"], old["classification"], old["version"]) != (current["sources"], current["classification"], current["version"]):
        extras.append("The available official source material or template version changed.")
    if old["missing"] != current["missing"] or old["missing_records"] != current["missing_records"]:
        extras.append("The missing information or evidence checklist changed.")
    return {"sections": affected, "notes": extras, "basis": fingerprint(current)}


def checklist(row, update):
    state = row.state
    if row.template != "commission":
        return []
    names = {part["title"] for part in state["sections"] if part["text"].strip()}
    edited = state["sections"] != state["generated"]["sections"]
    fields = state["generated"]["fields"]
    return [
        {"label": "Required party details", "status": "Included" if all(fields.get(key) for key in
         ("complainant_name", "complainant_address", "contact", "opposite_parties")) else "Missing information"},
        {"label": "Source-backed and qualified facts", "status": "Requires review"},
        {"label": "Official citations", "status": "Requires review" if state["generated"]["sources"] and edited else
         "Included" if state["generated"]["sources"] else "Unable to verify"},
        {"label": "Specimen sections", "status": "Included" if set(REGISTRY[row.template].sections) <= names else "Missing information"},
        {"label": "Jurisdiction and limitation", "status": "Requires review"},
        {"label": "Requested relief", "status": "Included" if fields.get("relief") else "Missing information"},
        {"label": "Annexures and gaps", "status": "Requires review" if state["generated"]["annexures"] or update["notes"] else "Missing information"},
        {"label": "Applicable registry formatting", "status": "Unable to verify"},
        {"label": "Verification and signature", "status": "Requires review" if "12. Verification" in names else "Missing information"},
    ]


def output(row, context):
    result = proposed(row, current_content(row, context))
    state = row.state
    return metadata(row) | {"sections": state["sections"], "body": render_body(state, row.template == "report"),
                            "case_version": state["case_version"], "prepared_at": state["prepared_at"],
                            "template_info": describe(context, row.template), "missing": state["generated"]["missing"],
                            "missing_records": state["generated"]["missing_records"], "annexures": state["generated"]["annexures"],
                            "field_values": state["generated"]["fields"], "available_files": [reference(file) for file in context.files],
                            "checklist": checklist(row, result), "update": result}


@router.get("/draft-workspace")
def list_documents(case_id: UUID, request: Request, user: Citizen, db: Database):
    context = open_context(case_id, user, db, request)
    data = {
        "recommendations": recommendations(context), "report": describe(context, "report"),
        "report_sections": REPORT_SECTIONS,
        "files": [reference(file) for file in context.files],
        "saved": [metadata(row) for row in artifact_rows(db, context.case.id)],
        "has_legacy": db.scalar(select(Draft.id).where(Draft.case_id == context.case.id, Draft.author_id == user.id).limit(1)) is not None,
    }
    db.commit()
    return data


@router.post("/draft-workspace", status_code=201)
def generate(case_id: UUID, payload: Generate, request: Request, user: Citizen, db: Database):
    context = open_context(case_id, user, db, request)
    template = REGISTRY.get(payload.template)
    if template is None or context.kind not in template.categories:
        raise HTTPException(422, "Choose a document for this case category.")
    if set(payload.fields) - set(template.fields):
        raise HTTPException(422, "This template does not accept the supplied fields.")
    if set(payload.sections) - REPORT_SECTIONS.keys():
        raise HTTPException(422, "Choose report sections available in this workspace.")
    if payload.template == "report" and not payload.sections:
        raise HTTPException(422, "Choose at least one report section.")
    ids = list(dict.fromkeys(str(identifier) for identifier in payload.annexures))
    if set(ids) - {file.id for file in context.files}:
        raise HTTPException(422, "Select annexures uploaded to this case.")
    defaults = context.fields()
    fields = {key: value for key, value in payload.fields.items() if value and value != defaults.get(key)}
    generated = build_content(context, payload.template, fields, ids, payload.sections)
    state = {"title": generated["title"], "sections": generated["sections"], "case_version": generated["case_version"],
             "prepared_at": generated["prepared_at"], "generated": generated,
             "inputs": {"fields": fields, "annexures": ids, "sections": payload.sections}}
    row = CitizenArtifact(case_id=context.case.id, template=payload.template, state=state)
    db.add(row)
    db.flush()
    audit(db, user.id, "citizen_document.generated", "case", context.case.id)
    result = output(row, context)
    db.commit()
    return result


@router.get("/draft-workspace/{document_id}")
def detail(case_id: UUID, document_id: UUID, request: Request, user: Citizen, db: Database):
    context = open_context(case_id, user, db, request)
    result = output(stored(db, context.case.id, document_id), context)
    db.commit()
    return result


def revision(row, expected):
    if row.revision != expected:
        raise HTTPException(409, "A saved version changed. Reopen the document and review your changes.")


@router.put("/draft-workspace/{document_id}")
def save(case_id: UUID, document_id: UUID, payload: Edit, request: Request, user: Citizen, db: Database):
    context = open_context(case_id, user, db, request)
    row = stored(db, context.case.id, document_id)
    revision(row, payload.revision)
    if [item.title for item in payload.sections] != [item["title"] for item in row.state["sections"]]:
        raise HTTPException(422, "Edit the text in the saved sections.")
    row.state = row.state | {"title": payload.title, "sections": [part.model_dump() for part in payload.sections]}
    row.revision += 1
    row.approved = False
    audit(db, user.id, "citizen_document.revised", "case", context.case.id)
    result = output(row, context)
    db.commit()
    return result


@router.put("/draft-workspace/{document_id}/refresh")
def refresh_document(case_id: UUID, document_id: UUID, payload: Apply, request: Request, user: Citizen, db: Database):
    context = open_context(case_id, user, db, request)
    row = stored(db, context.case.id, document_id)
    revision(row, payload.revision)
    inputs = configured(row, context, payload.configuration)
    current = current_content(row, context, inputs)
    update = proposed(row, current)
    if payload.basis != update["basis"]:
        raise HTTPException(409, "Case data changed while you were reviewing. Reload the proposed updates.")
    affected = {part["title"] for part in update["sections"]}
    selected = set(payload.replace)
    if selected - affected:
        raise HTTPException(422, "Select only the proposed changes you reviewed.")
    existing = {part["title"]: part["text"] for part in row.state["sections"]}
    new = {part["title"]: part["text"] for part in current["sections"]}
    sections = [{"title": title, "text": new[title] if title in selected and title in new else existing[title]}
                for title in dict.fromkeys((*existing, *new))
                if (title in selected and title in new) or (title in existing and title not in selected)]
    current["prepared_at"] = utc_now().astimezone(LOCAL_TIME).date().isoformat()
    row.state = row.state | {"sections": sections, "generated": current, "case_version": current["case_version"], "inputs": inputs,
                             "prepared_at": current["prepared_at"]}
    row.revision += 1
    row.approved = False
    audit(db, user.id, "citizen_document.updated_from_case", "case", context.case.id)
    result = output(row, context)
    db.commit()
    return result


@router.post("/draft-workspace/{document_id}/preview-configuration")
def preview_configuration(case_id: UUID, document_id: UUID, payload: Configuration, request: Request, user: Citizen, db: Database):
    context = open_context(case_id, user, db, request)
    row = stored(db, context.case.id, document_id)
    update = proposed(row, current_content(row, context, configured(row, context, payload)))
    db.commit()
    return update


def verify_annexures(row):
    annexures = row.state["generated"]["annexures"]
    known = {item["identifier"] for item in annexures}
    body = "\n".join(part["text"] for part in row.state["sections"])
    mentioned = set(re.findall(r"\bA-\d+(?=\s*[|·])", body))
    if mentioned - known:
        raise HTTPException(422, "Remove outdated annexure references or update their selected records before approving.")


@router.put("/draft-workspace/{document_id}/approve")
def approve(case_id: UUID, document_id: UUID, payload: Approve, request: Request, user: Citizen, db: Database):
    context = open_context(case_id, user, db, request)
    row = stored(db, context.case.id, document_id)
    revision(row, payload.revision)
    result = output(row, context)
    if result["update"]["sections"] or result["update"]["notes"]:
        raise HTTPException(409, "Review the relevant case changes before approving this document.")
    verify_annexures(row)
    row.approved = True
    audit(db, user.id, "citizen_document.reviewed", "case", context.case.id)
    db.commit()
    return result | {"approved": True}


@router.get("/draft-workspace/{document_id}/export/{format}")
def export(case_id: UUID, document_id: UUID, format: Literal["pdf", "docx"], request: Request, user: Citizen, db: Database):
    context = open_context(case_id, user, db, request)
    row = stored(db, context.case.id, document_id)
    result = output(row, context)
    if not row.approved or result["update"]["sections"] or result["update"]["notes"]:
        raise HTTPException(409, "Save and review the current document before exporting.")
    db.commit()
    if format == "pdf":
        data, media = pdf_file(result["title"], result["body"], request.app.state.settings.draft_font_path), "application/pdf"
    else:
        data, media = docx_file(result["title"], result["body"]), DOCX_MEDIA
    return Response(data, media_type=media, headers={"Content-Disposition": f'attachment; filename="LegalCase-AI.{format}"'})


@router.get("/living-updates")
def living_updates(case_id: UUID, request: Request, user: Citizen, db: Database):
    context = open_context(case_id, user, db, request)
    db.flush()
    recent = list(db.scalars(select(CaseDiffEntry).where(CaseDiffEntry.case_id == context.case.id)
                             .order_by(CaseDiffEntry.created_at.desc(), CaseDiffEntry.id.desc()).limit(30)))
    affected = []
    for row in artifact_rows(db, context.case.id):
        update = proposed(row, current_content(row, context))
        if update["sections"] or update["notes"]:
            affected.append(metadata(row) | {"sections": [section["title"] for section in update["sections"]], "notes": update["notes"]})
    data = {"updates": [{"id": row.id, "reason": row.reason, "date": row.created_at, "changes": row.changes} for row in recent],
            "affected": affected, "next_action": context.plan.immediate}
    db.commit()
    return data

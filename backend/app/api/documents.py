from dataclasses import asdict
from hashlib import sha256
from pathlib import PurePath
from typing import Literal
from urllib.parse import quote
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import Field
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from ..access import access_for, begin_write
from ..config import Settings
from ..db import utc_now
from ..documents.catalog import AnalyzedFile, analysis_for, passages_for
from ..documents.decoder import decode_demo, decoder_key, is_demo_document, local_decode
from ..documents.extraction import InvalidDocument, extract_file
from ..documents.schemas import DecoderResult, DocumentDetail, DocumentSummary, EvidenceKind, PassageView
from ..documents.storage import drain_deletions, queue_file, storage_path
from ..intelligence.provider import GenerationUnavailable, analysis_lock
from ..intelligence.case_analysis import invalidate_report
from ..models import Case, Document, DocumentExtraction, DocumentPassage, Role
from ..schemas import Input
from ..security import Database, audit
from .cases import CaseUser, find_case

router = APIRouter(prefix="/cases/{case_id}/documents", tags=["Documents"])


class DecodeRequest(Input):
    use_gemini: bool = False


class ReviewReading(Input):
    revision: str
    state: Literal["reviewed", "needs_review"]
    note: str = Field(default="", max_length=2200)


def summary(document: Document, extraction: DocumentExtraction | None) -> DocumentSummary:
    return DocumentSummary(
        id=document.id, original_name=document.original_name, mime_type=document.mime_type,
        byte_size=document.byte_size, created_at=document.created_at,
        evidence_kind=extraction.evidence_kind if extraction else "other",
        status=extraction.status if extraction else "unprocessed",
        warnings=extraction.warnings if extraction else [],
    )


def document_for(db: Database, case_id: UUID, document_id: UUID) -> Document:
    document = db.scalar(select(Document).where(Document.id == str(document_id), Document.case_id == str(case_id)))
    if not document:
        raise HTTPException(404, "Document not found.")
    return document


def document_passages(db: Database, document_id: str) -> list[PassageView]:
    return passages_for(db, document_id)


def accept_upload(settings: Settings, user: CaseUser, db: Database, case_id: UUID,
                  name: str, kind: EvidenceKind, data: bytes, link=None) -> DocumentSummary:
    try:
        mime_type, extraction = extract_file(name, data, settings.tesseract_path)
    except InvalidDocument as error:
        raise HTTPException(422, str(error)) from error

    document = Document(
        case_id=str(case_id), uploaded_by_id=user.id, original_name=name,
        storage_key=uuid4().hex, mime_type=mime_type, byte_size=len(data), sha256=sha256(data).hexdigest(),
    )
    path = storage_path(settings, document.storage_key)
    wrote_file = False
    try:
        db.add(document)
        db.flush()
        metadata = DocumentExtraction(
            document_id=document.id, evidence_kind=kind, status=extraction.status, warnings=extraction.warnings,
        )
        db.add(metadata)
        db.add_all(DocumentPassage(document_id=document.id, **asdict(passage)) for passage in extraction.passages)
        audit(db, user.id, "document.uploaded", "document", document.id)
        invalidate_report(db, document.case_id)
        db.execute(update(Case).where(Case.id == document.case_id).values(updated_at=utc_now()))
        if link:
            link(document)
        with path.open("xb") as handle:
            wrote_file = True
            handle.write(data)
        db.commit()
    except (OSError, IntegrityError) as error:
        db.rollback()
        if wrote_file:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                queue_file(db, document.storage_key)
                db.commit()
        if isinstance(error, IntegrityError):
            raise HTTPException(409, "The case changed before the file could be saved.") from error
        raise HTTPException(503, "Private storage is temporarily unavailable.") from error
    return summary(document, metadata)


@router.get("")
def list_documents(case_id: UUID, user: CaseUser, db: Database) -> list[DocumentSummary]:
    case = find_case(case_id, user, db)
    scope = access_for(db, case, user)
    rows = db.execute(
        select(Document, DocumentExtraction).outerjoin(DocumentExtraction, DocumentExtraction.document_id == Document.id)
        .where(Document.case_id == str(case_id)).order_by(Document.created_at.desc(), Document.id)
    )
    return [summary(document, extraction) for document, extraction in rows if scope.allows_document(document.id)]


@router.post("", status_code=201)
async def upload_document(
    case_id: UUID, request: Request, user: CaseUser, db: Database,
    name: str = Query(min_length=1, max_length=180),
    kind: EvidenceKind = "other",
) -> DocumentSummary:
    await run_in_threadpool(find_case, case_id, user, db, write=True)
    name, contents = await read_upload(request, name)
    return await run_in_threadpool(accept_upload, request.app.state.settings, user, db, case_id, name, kind, contents)


async def read_upload(request: Request, name: str, maximum: int | None = None):
    name = name.strip()
    if not name or name != PurePath(name).name or "/" in name or "\\" in name or any(ord(char) < 32 for char in name):
        raise HTTPException(422, "Use a plain filename without path separators.")
    limit = request.app.state.settings.max_upload_bytes
    if maximum is not None:
        limit = min(limit, maximum)
    declared_size = request.headers.get("content-length")
    if declared_size and declared_size.isdecimal() and int(declared_size) > limit:
        raise HTTPException(413, "This document exceeds the upload size limit.")
    data = bytearray()
    async for block in request.stream():
        if len(data) + len(block) > limit:
            raise HTTPException(413, "This document exceeds the upload size limit.")
        data.extend(block)
    if not data:
        raise HTTPException(422, "The uploaded file is empty.")
    return name, bytes(data)


@router.get("/{document_id}")
def document_detail(case_id: UUID, document_id: UUID, user: CaseUser, db: Database) -> DocumentDetail:
    case = find_case(case_id, user, db)
    if not access_for(db, case, user).allows_document(str(document_id)):
        raise HTTPException(404, "Document not found.")
    document = document_for(db, case_id, document_id)
    metadata = db.get(DocumentExtraction, document.id)
    return DocumentDetail(
        **summary(document, metadata).model_dump(),
        passages=document_passages(db, document.id),
        can_use_gemini=user.role == Role.CITIZEN and case.owner_id == user.id and is_demo_document(document.sha256),
    )


@router.get("/{document_id}/download")
def download_document(case_id: UUID, document_id: UUID, request: Request, user: CaseUser, db: Database) -> Response:
    case = find_case(case_id, user, db)
    if not access_for(db, case, user).allows_document(str(document_id)):
        raise HTTPException(404, "Document not found.")
    document = document_for(db, case_id, document_id)
    content = original_bytes(request.app.state.settings, document)
    return Response(
        content, media_type=document.mime_type,
        headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(document.original_name, safe="")},
    )


def original_bytes(settings: Settings, document: Document) -> bytes:
    try:
        path = storage_path(settings, document.storage_key)
        with path.open("rb") as handle:
            content = handle.read(document.byte_size + 1)
        if sha256(content).hexdigest() != document.sha256:
            raise ValueError("Document integrity check failed.")
    except (OSError, ValueError) as error:
        raise HTTPException(404, "The stored document is unavailable.") from error
    return content


@router.post("/{document_id}/extract")
def retry_extraction(case_id: UUID, document_id: UUID, request: Request, user: CaseUser, db: Database) -> DocumentSummary:
    with analysis_lock(str(document_id)):
        find_case(case_id, user, db, write=True)
        document = document_for(db, case_id, document_id)
        existing = db.get(DocumentExtraction, document.id)
        if existing and existing.status == "complete":
            return summary(document, existing)
        settings = request.app.state.settings
        try:
            _, extracted = extract_file(document.original_name, original_bytes(settings, document), settings.tesseract_path)
        except InvalidDocument as error:
            raise HTTPException(422, str(error)) from error
        db.rollback()
        begin_write(db)
        find_case(case_id, user, db, write=True)
        document = document_for(db, case_id, document_id)
        metadata = db.get(DocumentExtraction, document.id)
        if metadata and metadata.status == "complete":
            return summary(document, metadata)
        current = {(row.kind, row.position): row for row in db.scalars(
            select(DocumentPassage).where(DocumentPassage.document_id == document.id))}
        incoming = {(row.kind, row.position): row for row in extracted.passages}
        # A failed retry should retain usable passages from an earlier attempt.
        replace = bool(incoming) or not current
        next_status = extracted.status if replace else "partial"
        if metadata is None:
            metadata = DocumentExtraction(document_id=document.id, evidence_kind="other", status=next_status)
            db.add(metadata)
        metadata.status = next_status
        retain = extracted.status != "complete" and bool(current.keys() - incoming.keys())
        metadata.warnings = [*extracted.warnings, "Earlier usable passages were retained."] if retain else extracted.warnings
        if replace:
            changed = {key for key, row in incoming.items() if key not in current or
                       (row.text, row.method) != (current[key].text, current[key].method)}
            removed = current.keys() - incoming.keys() if not retain else set()
            if changed or removed:
                metadata.decoder_key = None
                metadata.decoder_result = None
            for key in removed | (changed & current.keys()):
                db.delete(current[key])
            db.flush()
            db.add_all(DocumentPassage(document_id=document.id, **asdict(incoming[key])) for key in sorted(changed))
        db.execute(update(Case).where(Case.id == str(case_id)).values(updated_at=utc_now()))
        invalidate_report(db, str(case_id))
        audit(db, user.id, "document.extraction_retried", "document", document.id)
        db.commit()
        return summary(document, metadata)


@router.put("/{document_id}/reading-review")
def review_reading(case_id: UUID, document_id: UUID, payload: ReviewReading, user: CaseUser, db: Database) -> AnalyzedFile:
    if user.role != Role.CITIZEN:
        raise HTTPException(403, "Reading review is available in the citizen portal.")
    begin_write(db)
    find_case(case_id, user, db, write=True)
    document = document_for(db, case_id, document_id)
    metadata = db.get(DocumentExtraction, document.id)
    row, reading = analysis_for(db, document, metadata)
    if payload.revision != reading.revision:
        raise HTTPException(409, "The extracted content changed. Open the current reading before reviewing it.")
    row.reviewed_key, row.review, row.note = reading.revision, payload.state, payload.note
    db.execute(update(Case).where(Case.id == str(case_id)).values(updated_at=utc_now()))
    audit(db, user.id, "document.reading_reviewed", "document", document.id)
    db.commit()
    return reading.model_copy(update={"review": payload.state, "review_note": payload.note})


@router.delete("/{document_id}", status_code=204)
def delete_document(case_id: UUID, document_id: UUID, request: Request, user: CaseUser, db: Database) -> None:
    find_case(case_id, user, db, write=True)
    document = document_for(db, case_id, document_id)
    queue_file(db, document.storage_key)
    result = db.execute(delete(Document).where(Document.id == str(document_id), Document.case_id == str(case_id)))
    if not result.rowcount:
        raise HTTPException(404, "Document not found.")
    audit(db, user.id, "document.deleted", "document", str(document_id))
    invalidate_report(db, str(case_id))
    db.execute(update(Case).where(Case.id == str(case_id)).values(updated_at=utc_now()))
    db.commit()
    drain_deletions(db, request.app.state.settings)


@router.post("/{document_id}/decode")
def decode_document(case_id: UUID, document_id: UUID, body: DecodeRequest,
                    request: Request, user: CaseUser, db: Database) -> DecoderResult:
    if user.role != Role.CITIZEN:
        raise HTTPException(403, "The Document Decoder is available in the citizen portal.")
    with analysis_lock(str(document_id)):
        find_case(case_id, user, db, write=True)
        document = document_for(db, case_id, document_id)
        passages = document_passages(db, document.id)
        if not body.use_gemini or not passages:
            return local_decode(passages)
        if request.app.state.settings.environment == "production" or not is_demo_document(document.sha256):
            return local_decode(passages, "Gemini accepts only the bundled fictional demo documents.")
        metadata = db.get(DocumentExtraction, document.id)
        gemini = request.app.state.gemini
        key = decoder_key(document.sha256, gemini.model)
        if metadata and metadata.decoder_key == key and metadata.decoder_result:
            return DecoderResult.model_validate(metadata.decoder_result).model_copy(update={"cached": True})
        try:
            result = decode_demo(gemini, passages)
        except GenerationUnavailable as error:
            return local_decode(passages, str(error))
        if metadata:
            metadata.decoder_key = key
            metadata.decoder_result = result.model_dump(mode="json")
            db.commit()
        return result

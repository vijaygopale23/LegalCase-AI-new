from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from ..intelligence.provider import fingerprint
from ..models import Document, DocumentExtraction, DocumentPassage
from ..models.intelligence import DocumentReading
from .reading import Reading, read_document
from .schemas import PassageView

READING_VERSION = 5


class AnalyzedFile(BaseModel):
    id: str
    name: str
    mime_type: str
    extraction: str
    warnings: list[str]
    reading: Reading
    revision: str
    review: Literal["unreviewed", "reviewed", "needs_review", "changed"]
    review_note: str = ""


def passages_for(db, document_id: str) -> list[PassageView]:
    rows = db.scalars(select(DocumentPassage).where(DocumentPassage.document_id == document_id)
                      .order_by(DocumentPassage.position, DocumentPassage.kind, DocumentPassage.id))
    return [PassageView(id=row.id, kind=row.kind, position=row.position, method=row.method, text=row.text) for row in rows]


def analysis_for(db, document, metadata) -> tuple[DocumentReading, AnalyzedFile]:
    passages = passages_for(db, document.id)
    extraction = metadata.status if metadata else "unprocessed"
    inputs = (document.sha256, extraction, [(p.id, p.text, p.method) for p in passages])
    key = fingerprint(READING_VERSION, *inputs)
    row = db.get(DocumentReading, document.id)
    if row is None or row.source_key != key:
        reading = read_document(document.id, document.original_name, passages)
        result = reading.model_dump(mode="json")
        data = {"source_key": key, "result": result}
        if row and row.reviewed_key == row.source_key and any(row.source_key == fingerprint(version, *inputs) for version in range(1, READING_VERSION)) and (
                row.result.get("findings") == result.get("findings") and row.result.get("missing") == result.get("missing")
                and row.result.get("kind") == result.get("kind")):
            data["reviewed_key"] = key
        db.execute(insert(DocumentReading).values(document_id=document.id, **data)
                   .on_conflict_do_update(index_elements=["document_id"], set_=data))
        if row:
            db.refresh(row)
        else:
            row = db.get(DocumentReading, document.id)
    else:
        reading = Reading.model_validate(row.result)
    review = row.review if row.reviewed_key == key else "changed" if row.reviewed_key else "unreviewed"
    return row, AnalyzedFile(id=document.id, name=document.original_name, mime_type=document.mime_type,
                             extraction=extraction, warnings=metadata.warnings if metadata else [], reading=reading,
                             revision=key, review=review or "unreviewed", review_note=row.note)


def catalog(db, case_id: str, document_ids: tuple[str, ...] | None = None) -> list[AnalyzedFile]:
    query = select(Document, DocumentExtraction).outerjoin(DocumentExtraction).where(Document.case_id == case_id)
    if document_ids is not None:
        query = query.where(Document.id.in_(document_ids))
    rows = db.execute(query.order_by(Document.created_at.desc(), Document.id)).all()
    return [analysis_for(db, document, extraction)[1] for document, extraction in rows]

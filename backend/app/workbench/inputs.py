from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..access import Access
from ..documents.decoder import is_demo_document
from ..intelligence.interview import classify
from ..intelligence.schemas import Turn
from ..models import Case, Claim, Document, DocumentExtraction, DocumentPassage
from ..models.investigation import InvestigationReview
from .extract import claims_for, party_names
from .types import Source, Statement


@dataclass
class Material:
    sources: list[tuple[Source, str]]
    documents: dict[str, list[Source]]
    fictional: set[str]
    truncated: bool

    @property
    def scope_text(self) -> str:
        return " ".join(source.quote for source, _ in self.sources)[:16000]

    def statements(self, rental: bool) -> tuple[list[str], list[Statement]]:
        names = party_names(self.scope_text)
        unique = {}
        for source, kind in self.sources:
            fallback = "Interview respondent" if source.kind == "interview" else (
                "Case author" if source.kind == "case" else "Document author"
            )
            for claim in claims_for(source, kind, names, fallback, rental=rental):
                unique.setdefault(claim.id, claim)
                if len(unique) >= 240:
                    return list(dict.fromkeys(names.values())), list(unique.values())
        return list(dict.fromkeys(names.values())), list(unique.values())


def load_material(db: Session, case: Case, access: Access, description: str, turns: list[Turn]) -> Material:
    sources: list[tuple[Source, str]] = []
    documents = defaultdict(list)
    fictional = set()
    if description:
        sources.append((Source(id="intake", kind="case", title="Case account", quote=description), "statement"))
    for turn in turns:
        sources.append((Source(id=turn.answer_id, kind="interview", title=turn.text, quote=turn.answer,
                               locator="Interview answer"), turn.key))
    if access.owner:
        for review in db.scalars(select(InvestigationReview).where(InvestigationReview.case_id == case.id).limit(50)):
            if review.clarification:
                sources.append((Source(id="review:" + review.claim_id, kind="interview", title="Citizen clarification",
                                       quote=review.clarification, locator="Evidence review"), "statement"))

    query = select(Document, DocumentExtraction).outerjoin(DocumentExtraction).where(Document.case_id == case.id)
    if access.documents is not None:
        query = query.where(Document.id.in_(access.documents))
    rows = db.execute(query.order_by(Document.created_at, Document.id)).all()
    entries = {doc.id: (doc, metadata.evidence_kind if metadata else "other") for doc, metadata in rows}
    passages = db.scalars(select(DocumentPassage).where(DocumentPassage.document_id.in_(entries))
                          .order_by(DocumentPassage.position, DocumentPassage.document_id).limit(401)).all()
    first_passages = {}
    for passage in passages[:400]:
        doc, kind = entries[passage.document_id]
        reference = Source(id=passage.id, kind="document", quote=passage.text, title=doc.original_name,
                           document_id=doc.id, passage_id=passage.id,
                           locator=f"{passage.kind.title()} {passage.position}" + (" (OCR)" if passage.method == "ocr" else ""))
        first_passages.setdefault(doc.id, reference)
        sources.append((reference, kind))
        if is_demo_document(doc.sha256):
            fictional.add(reference.id)
    for document, kind in entries.values():
        documents[kind].append(first_passages.get(document.id) or Source(
            id=document.id, kind="document", document_id=document.id, title=document.original_name,
            quote="", locator="No extracted text",
        ))

    turn_ids = {turn.answer_id for turn in turns}
    seen = {source.quote for source, _ in sources}
    for row in db.scalars(select(Claim).where(Claim.case_id == case.id).order_by(Claim.created_at).limit(150)):
        if row.statement in seen:
            continue
        if row.source_document_id:
            if row.source_document_id not in entries:
                continue
            doc, kind = entries[row.source_document_id]
            source = Source(id=row.id, kind="document", title=doc.original_name, document_id=doc.id,
                            locator=row.source_location or "Stored claim", quote=row.statement)
        elif row.source_location and row.source_location.startswith("interview:"):
            if row.source_location.removeprefix("interview:") not in turn_ids:
                continue
            source = Source(id=row.id, kind="interview", title="Stored interview claim", quote=row.statement)
            kind = "statement"
        elif access.description and (access.owner or row.statement == description):
            source = Source(id=row.id, kind="case", title="Stored case claim", quote=row.statement)
            kind = "statement"
        else:
            continue
        sources.append((source, kind))
        seen.add(row.statement)
    if description:
        documents["statement"].append(sources[0][0].model_copy(update={"quote": description[:500]}))
    return Material(sources, dict(documents), fictional, len(passages) > 400)


def material_scope(material: Material, description: str, turns: list[Turn]) -> str:
    scope = classify(description, turns)
    if scope in ("urgent", "maharashtra_rental"):
        return scope
    if scope == "unsupported" and description:
        return scope
    return classify(material.scope_text, turns)

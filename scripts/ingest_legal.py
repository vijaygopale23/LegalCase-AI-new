import argparse
import hashlib
import re
import sys
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import uuid4

import pymupdf

from backend.app.config import ROOT, load_settings
from backend.app.legal.sources import Corpus, MODEL_BASE, MODEL_FILES, OFFICIAL_SOURCES, OfficialSource, Passage, checked_passage
from scripts.resolution_sources import read_html, read_registered_pdf

SECTION = re.compile(r"^\s*(\d{1,3}[A-Z]?)\s*\.\s*(?:\^?\d*\[)?(?=[A-Za-z(])")
MODEL_SHA256 = {
    "tokenizer.json": "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    "model_quint8_avx2.onnx": "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
}


def write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    stage = path.with_name(f"{path.name}.{uuid4().hex}.tmp")
    try:
        stage.write_bytes(data)
        stage.replace(path)
    finally:
        stage.unlink(missing_ok=True)


def download(url: str, limit: int, *, timeout=20) -> bytes:
    with urlopen(Request(url, headers={"User-Agent": "LegalCase-AI/0.2"}), timeout=timeout) as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Download exceeds the configured size limit.")
    return data


def page_text(page) -> list[str]:
    return [
        line.strip().replace("\ufffd", "—")
        for line in page.get_text(sort=True).splitlines()
        if line.strip() and not line.strip().isdigit()
        and "Mah. XVIII" not in line and not re.fullmatch(
            r"(The Maharashtra Rent Control Act, 1999|THE INDIAN CONTRACT ACT, 1872)", line.strip(),
        )
    ]


def chunk(text: str) -> list[str]:
    words = text.split()
    return [" ".join(words[start:start + 175]) for start in range(0, len(words), 150)
            if start == 0 or len(words) - start >= 28]


def read_source(data: bytes, source: OfficialSource, retrieved_on: date | None = None) -> list[Passage]:
    if source.format == "html":
        return registered_passages(data, source, read_html(data, source), retrieved_on)
    if source.kind == "judgment":
        if b"%PDF-" not in data[:1024]:
            raise ValueError("Expected the official judgment PDF.")
        manifests = {
            "sci-maruti": ("susheel kumar gabgotra", {"background": (1, 2), "reasoning": (3, 4), "decision": (4,)}),
            "sci-yash-raj": ("2024 insc 328", {"background": (2, 3), "reasoning": (9, 10, 11, 12, 13), "decision": (14,)}),
        }
        identifier, pages = manifests[source.key]
        with pymupdf.open(stream=data, filetype="pdf") as document:
            header = " ".join(document[0].get_text().lower().split())
            if identifier not in header or "supreme court of india" not in header or len(document) < max(pages["decision"]):
                raise ValueError("Judgment identity does not match the registered source.")
            buckets = {(section, page): page_text(document[page - 1]) for section, numbers in pages.items() for page in numbers}
        return registered_passages(data, source, buckets, retrieved_on)
    if source.key not in ("mh-rent", "contract"):
        return registered_passages(data, source, read_registered_pdf(data, source), retrieved_on)
    if not data.startswith(b"%PDF-"):
        raise ValueError("Expected the official PDF file.")
    passages = []
    active = None
    buckets = {}
    with pymupdf.open(stream=data, filetype="pdf") as document:
        title = " ".join(document[0].get_text().lower().split())
        if not all(word in title for word in ("contract", "1872") if source.key == "contract") or (
            source.key == "mh-rent" and not all(word in title for word in ("rent", "control", "1999"))
        ):
            raise ValueError("PDF title does not match the source manifest.")
        for index, page in enumerate(document, 1):
            if index <= (4 if source.key == "mh-rent" else 8):
                continue
            for line in page_text(page):
                heading = SECTION.match(line)
                if heading:
                    active = heading[1]
                if active in source.sections:
                    buckets.setdefault((active, index), []).append(line)
    for (section, page), lines in buckets.items():
        for offset, text in enumerate(chunk(" ".join(lines)), 1):
            if len(text) < 55:
                continue
            passages.append(Passage(
                id=f"{source.key}-{section}-p{page}-{offset}", source_key=source.key, section=section,
                page=page, text=text, act=source.act, jurisdiction=source.jurisdiction, version=source.version,
                source_url=source.source_url, pdf_url=source.pdf_url, publisher=source.publisher, retrieved_on=retrieved_on,
                checksum=hashlib.sha256(data).hexdigest(),
            ))
    missing = set(source.sections) - {item.section for item in passages}
    if missing:
        raise ValueError("Source sections could not be checked: " + ", ".join(sorted(missing)))
    return passages


def registered_passages(data, source, buckets, retrieved_on):
    result = []
    checksum = hashlib.sha256(data).hexdigest()
    for (section, page), lines in buckets.items():
        if not lines:
            continue
        pieces = ([" ".join(lines)] if source.key == "consumer-fees" else chunk(" ".join(lines)))
        for index, text in enumerate(pieces, 1):
            result.append(Passage(id=f"{source.key}-{section}-p{page or 'html'}-{index}", source_key=source.key,
                section=section, page=page, text=text, act=source.act, jurisdiction=source.jurisdiction,
                version=source.version, source_url=source.source_url, pdf_url=source.pdf_url, publisher=source.publisher,
                retrieved_on=retrieved_on, effective_on=source.effective_on, kind=source.kind, checksum=checksum))
    if set(source.sections) - {row.section for row in result}:
        raise ValueError("Registered headings or paragraphs were not found.")
    return result


def ingest_missing_source(corpus_file: Path, pdf_dir: Path, source: OfficialSource) -> bool:
    corpus = Corpus.model_validate_json(corpus_file.read_bytes()) if corpus_file.is_file() else Corpus(version=2, checksums={}, passages=[])
    if source.key in corpus.checksums and any(
        item.source_key == source.key and item.checksum == corpus.checksums[source.key] and checked_passage(item)
        for item in corpus.passages
    ):
        return False
    path = pdf_dir / source.filename
    limit = (64 if source.key == "contract-court" else 25) * 1024 * 1024
    data = path.read_bytes() if path.is_file() and path.stat().st_size <= limit else download(source.pdf_url, limit, timeout=10)
    rows = read_source(data, source, date.today())
    if corpus_file.is_file():
        corpus = Corpus.model_validate_json(corpus_file.read_bytes())
    corpus.passages = [row for row in corpus.passages if row.source_key != source.key and checked_passage(row)] + rows
    corpus.checksums[source.key] = hashlib.sha256(data).hexdigest()
    write_atomic(path, data)
    write_atomic(corpus_file, corpus.model_dump_json(indent=2).encode())
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Refresh the local corpus from registered official HTML and PDF sources.")
    parser.add_argument("--pdf-dir", type=Path, default=ROOT / "data/legal-sources")
    parser.add_argument("--download", action="store_true", help="Download missing official documents.")
    parser.add_argument("--refresh", action="store_true", help="Retrieve a fresh copy even if the registered document is cached.")
    parser.add_argument("--only", action="append", choices=[source.key for source in OFFICIAL_SOURCES], help="Refresh one source key. Repeat to select several.")
    parser.add_argument("--embeddings", action="store_true", help="Download the pinned MiniLM ONNX model.")
    args = parser.parse_args()
    settings = load_settings()
    corpus_file = settings.legal_corpus_path / "corpus.json"
    report = Corpus(version=2, checksums={}, passages=[])
    if corpus_file.exists():
        try:
            previous = Corpus.model_validate_json(corpus_file.read_bytes())
            report.passages = [passage for passage in previous.passages if checked_passage(passage)]
            report.checksums = previous.checksums
        except (OSError, ValueError) as error:
            print(f"Existing corpus could not be read: {error}", file=sys.stderr)
            return 2
    unavailable = False
    for source in OFFICIAL_SOURCES:
        if args.only and source.key not in args.only:
            continue
        path = args.pdf_dir / source.filename
        try:
            if args.refresh or (not path.exists() and args.download):
                downloaded = download(source.pdf_url, (64 if source.key == "contract-court" else 25) * 1024 * 1024)
                sections = read_source(downloaded, source, date.today())
                write_atomic(path, downloaded)
            else:
                downloaded = path.read_bytes()
                sections = read_source(downloaded, source, date.fromtimestamp(path.stat().st_mtime))
        except (OSError, RuntimeError, ValueError) as error:
            unavailable = True
            print(f"{source.act}: {error}. Any previous validated passages remain available.", file=sys.stderr)
            continue
        report.passages = [item for item in report.passages if item.source_key != source.key] + sections
        report.checksums[source.key] = hashlib.sha256(downloaded).hexdigest()
        print(f"{source.act}: {len(sections)} passages.")
    if report.passages:
        write_atomic(corpus_file, report.model_dump_json(indent=2).encode())
    if args.embeddings:
        for name, relative in MODEL_FILES.items():
            path = settings.embedding_model_path / name
            try:
                data = path.read_bytes() if path.is_file() else download(
                    MODEL_BASE + relative + "?download=true", 30 * 1024 * 1024,
                )
                if hashlib.sha256(data).hexdigest() != MODEL_SHA256[name]:
                    raise ValueError("SHA-256 mismatch. Replace the local file with the official model artifact.")
                if not path.is_file():
                    write_atomic(path, data)
                print(f"Verified local embedding artifact {name}.")
            except (OSError, ValueError) as error:
                unavailable = True
                print(f"{name}: {error}", file=sys.stderr)
    return 2 if unavailable else 0


if __name__ == "__main__":
    sys.exit(main())

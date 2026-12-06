import argparse
import hashlib
import re
import sys
from pathlib import Path
from urllib.request import Request, urlopen
from uuid import uuid4

import pymupdf

from backend.app.config import ROOT, load_settings
from backend.app.legal.sources import Corpus, MODEL_BASE, MODEL_FILES, OFFICIAL_SOURCES, OfficialSource, Passage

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


def download(url: str, limit: int) -> bytes:
    with urlopen(Request(url, headers={"User-Agent": "LegalCase-AI/0.2"}), timeout=20) as handle:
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


def read_source(data: bytes, source: OfficialSource) -> list[Passage]:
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
                source_url=source.source_url, pdf_url=source.pdf_url,
            ))
    missing = set(source.sections) - {item.section for item in passages}
    if missing:
        raise ValueError("Source sections could not be checked: " + ", ".join(sorted(missing)))
    return passages


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the public Maharashtra rental corpus from official PDFs.")
    parser.add_argument("--pdf-dir", type=Path, default=ROOT / "data/legal-sources")
    parser.add_argument("--download", action="store_true", help="Download missing official PDFs.")
    parser.add_argument("--embeddings", action="store_true", help="Download the pinned MiniLM ONNX model.")
    args = parser.parse_args()
    settings = load_settings()
    report = Corpus(checksums={}, passages=[])
    unavailable = False
    for source in OFFICIAL_SOURCES:
        path = args.pdf_dir / source.filename
        try:
            if not path.exists() and args.download:
                downloaded = download(source.pdf_url, 25 * 1024 * 1024)
                sections = read_source(downloaded, source)
                write_atomic(path, downloaded)
            else:
                downloaded = path.read_bytes()
                sections = read_source(downloaded, source)
        except (OSError, RuntimeError, ValueError) as error:
            unavailable = True
            print(f"{source.act}: {error}. Save the official PDF as {path} from {source.pdf_url}", file=sys.stderr)
            continue
        report.passages.extend(sections)
        report.checksums[source.key] = hashlib.sha256(downloaded).hexdigest()
        print(f"{source.act}: {len(sections)} passages, sections {', '.join(source.sections)}.")
    if report.passages:
        write_atomic(settings.legal_corpus_path / "corpus.json", report.model_dump_json(indent=2).encode())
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

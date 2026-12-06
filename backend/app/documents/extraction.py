import io
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from zipfile import BadZipFile, ZipFile
from defusedxml import ElementTree

import pymupdf
from PIL import Image, UnidentifiedImageError

MIME_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}
MAX_PAGE_TEXT = 35_000
MAX_DOCUMENT_TEXT = 240_000


class InvalidDocument(ValueError):
    pass


@dataclass
class ExtractedPassage:
    kind: str
    position: int
    method: str
    text: str


@dataclass
class Extraction:
    passages: list[ExtractedPassage] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        if self.passages:
            return "partial" if self.warnings else "complete"
        return "unavailable" if self.warnings else "empty"

    def add(self, text: str, kind: str, position: int, method: str = "native") -> None:
        text = text.strip().replace("\x00", "")
        if text:
            self.passages.append(ExtractedPassage(kind, position, method, text))


def locate_tesseract(configured_path: str) -> str | None:
    if configured_path:
        return shutil.which(configured_path)
    located = shutil.which("tesseract")
    if located:
        return located
    default = Path("C:/Program Files/Tesseract-OCR/tesseract.exe")
    return str(default) if sys.platform == "win32" and default.is_file() else None


class OCR:
    def __init__(self, executable: str | None):
        self.executable = executable
        self.deadline = time.monotonic() + 35
        self.used = 0

    def text(self, image: bytes, label: str, result: Extraction) -> str:
        if not self.executable:
            result.warnings.append(f"{label} needs OCR. Tesseract is unavailable.")
            return ""
        remaining = self.deadline - time.monotonic()
        if self.used >= 12 or remaining <= 0:
            result.warnings.append(f"{label} was skipped because the OCR budget was reached.")
            return ""
        self.used += 1
        try:
            run = subprocess.run(
                [self.executable, "stdin", "stdout", "-l", "eng"],
                input=image, capture_output=True, timeout=min(remaining, 8),
                check=True, creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            )
        except (subprocess.SubprocessError, OSError):
            result.warnings.append(f"{label} could not be read by Tesseract.")
            return ""
        text = run.stdout.decode("utf-8", errors="replace").strip()
        if not text:
            result.warnings.append(f"{label} produced no OCR text.")
        return text


def read_pdf(data: bytes, ocr: OCR, result: Extraction) -> None:
    if not data.startswith(b"%PDF-"):
        raise InvalidDocument("The file does not contain a valid PDF header.")
    try:
        with pymupdf.open(stream=data, filetype="pdf") as document:
            if document.needs_pass:
                raise InvalidDocument("Password-protected PDFs are unsupported.")
            if not 1 <= document.page_count <= 100:
                raise InvalidDocument("PDFs must contain between 1 and 100 pages.")
            for page in document:
                number = page.number + 1
                native = page.get_text(sort=True).strip()
                if len(native) >= 20 or not (page.get_images() or not native):
                    result.add(native, "page", number)
                    continue
                label = f"Page {number}"
                if ocr.executable and ocr.used < 12 and time.monotonic() < ocr.deadline:
                    longest = max(page.rect.width, page.rect.height, 1)
                    scale = min(2400 / longest, 2.5)
                    bitmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY)
                    scanned = ocr.text(bitmap.tobytes("png"), label, result)
                else:
                    scanned = ocr.text(b"", label, result)
                result.add(scanned or native, "page", number, "ocr" if scanned else "native")
    except (pymupdf.FileDataError, RuntimeError) as error:
        raise InvalidDocument("The PDF could not be parsed.") from error


def word_paragraphs(data: bytes, xml: bytes):
    try:
        from docx import Document as WordDocument
        from docx.table import Table
    except ImportError:
        # Some Windows Application Control configurations block the lxml binary.
        root = ElementTree.fromstring(xml, forbid_dtd=True)
        namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        body = root.find(namespace + "body")
        if body is None:
            raise InvalidDocument("The DOCX package does not have a document body.")
        for paragraph in body.iter(namespace + "p"):
            tokens = []
            for node in paragraph.iter():
                if node.tag == namespace + "t":
                    tokens.append(node.text or "")
                elif node.tag == namespace + "tab":
                    tokens.append("\t")
                elif node.tag == namespace + "br":
                    tokens.append("\n")
            yield "".join(tokens)
        return

    document = WordDocument(io.BytesIO(data))
    for block in document.iter_inner_content():
        paragraphs = (
            (paragraph for row in block.rows for cell in row.cells for paragraph in cell.paragraphs)
            if isinstance(block, Table) else (block,)
        )
        yield from (paragraph.text for paragraph in paragraphs)


def read_word(data: bytes, result: Extraction) -> None:
    from defusedxml.common import DefusedXmlException
    from xml.etree.ElementTree import ParseError

    try:
        with ZipFile(io.BytesIO(data)) as package:
            entries = package.infolist()
            if len(entries) > 800 or sum(entry.file_size for entry in entries) > 40 * 1024 * 1024:
                raise InvalidDocument("The Word package exceeds the expanded-size limit.")
            names = package.namelist()
            if "word/document.xml" not in names or "[Content_Types].xml" not in names or any(
                "vbaproject" in name.lower() for name in names
            ):
                raise InvalidDocument("Upload a standard DOCX file.")
            types_xml = package.read("[Content_Types].xml")
            if b"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml" not in types_xml:
                raise InvalidDocument("The Office package is not a standard Word document.")
            xml = package.read("word/document.xml")
        ElementTree.fromstring(xml, forbid_dtd=True)
        for position, text in enumerate(word_paragraphs(data, xml), 1):
            if position > 1500:
                raise InvalidDocument("DOCX extraction supports up to 1,500 paragraphs and table cells.")
            result.add(text, "paragraph", position)
        if not result.passages:
            result.warnings.append("No Word text was found. For scanned pages use PDF or an image.")
    except InvalidDocument:
        raise
    except (BadZipFile, KeyError, RuntimeError, ParseError, DefusedXmlException, ValueError) as error:
        raise InvalidDocument("The DOCX package could not be parsed.") from error


def read_image(data: bytes, expected: str, ocr: OCR, result: Extraction) -> None:
    try:
        with Image.open(io.BytesIO(data), formats=[expected]) as picture:
            if picture.format != expected or picture.width * picture.height > 12_000_000:
                raise InvalidDocument("The image type must match its extension and contain at most 12 million pixels.")
            picture.thumbnail((2600, 2600))
            image_buffer = io.BytesIO()
            picture.convert("L").save(image_buffer, format="PNG")
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError) as error:
        if isinstance(error, InvalidDocument):
            raise
        raise InvalidDocument("The image could not be decoded as the stated file type.") from error
    result.add(ocr.text(image_buffer.getvalue(), "Image", result), "image", 1, "ocr")


def read_text(data: bytes, result: Extraction) -> None:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise InvalidDocument("Text uploads must use UTF-8.") from error
    if any(ord(character) < 32 and character not in "\n\r\t" for character in text):
        raise InvalidDocument("The TXT file includes binary data.")
    for number, paragraph in enumerate(text.splitlines(), 1):
        if number > 1500:
            raise InvalidDocument("TXT extraction supports up to 1,500 lines.")
        result.add(paragraph, "line", number)


def extract_file(name: str, data: bytes, tesseract_path: str) -> tuple[str, Extraction]:
    suffix = Path(name).suffix.lower()
    if suffix not in MIME_TYPES:
        raise InvalidDocument("Choose a PDF, DOCX, UTF-8 TXT, JPG or PNG file.")
    result = Extraction()
    ocr = OCR(locate_tesseract(tesseract_path))
    if suffix == ".pdf":
        read_pdf(data, ocr, result)
    elif suffix == ".docx":
        read_word(data, result)
    elif suffix == ".txt":
        read_text(data, result)
    else:
        read_image(data, "PNG" if suffix == ".png" else "JPEG", ocr, result)
    if any(len(passage.text) > MAX_PAGE_TEXT for passage in result.passages) or sum(
        len(passage.text) for passage in result.passages
    ) > MAX_DOCUMENT_TEXT:
        raise InvalidDocument("The extracted text is too long. Split the document into smaller files.")
    return MIME_TYPES[suffix], result

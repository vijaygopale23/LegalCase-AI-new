from io import BytesIO
import re
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from ..legal.sources import OFFICIAL_SOURCES

WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
CONTENT = "http://schemas.openxmlformats.org/package/2006/content-types"
RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
DOC_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
DOCX_MEDIA = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def clean(text: str) -> str:
    return "".join(character for character in text if character in "\n\t" or (
        ord(character) >= 32 and not 0xD800 <= ord(character) <= 0xDFFF and ord(character) not in (0xFFFE, 0xFFFF)
    ))


def pdf_file(title: str, body: str, font_path: str = "") -> bytes:
    stream = BytesIO()
    font = "Times-Roman"
    for candidate in (font_path, "C:/Windows/Fonts/times.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"):
        if candidate and Path(candidate).is_file():
            try:
                embedded = TTFont("CaseDraft", candidate)
                if ord("₹") in embedded.face.charWidths:
                    pdfmetrics.registerFont(embedded)
                    font = "CaseDraft"
                    break
            except (OSError, ValueError):
                continue

    def content(value: str) -> str:
        value = clean(value)
        if font == "Times-Roman":
            value = value.replace("₹", "INR ").replace("–", "-").replace("—", "-")
        return escape(value)

    def markup(line: str) -> str:
        caption, _, link = line.rpartition(" ")
        path, _, page = link.partition("#page=")
        if re.fullmatch(r"[1-9][0-9]{0,3}", page) and any(path == item.pdf_url for item in OFFICIAL_SOURCES):
            return content(caption) + ' <link href="' + escape(link) + '" color="#2e5040">Open source PDF</link>'
        return content(line)

    heading = ParagraphStyle("Document title", fontName=font, fontSize=18, leading=23, spaceAfter=18, alignment=TA_CENTER)
    regular = ParagraphStyle("Document text", fontName=font, fontSize=11.5, leading=15, spaceAfter=4, splitLongWords=True)
    doc = SimpleDocTemplate(stream, pagesize=A4, leftMargin=63, rightMargin=63, topMargin=58, bottomMargin=62,
                            title=clean(title), author="LegalCase-AI")
    story = [Paragraph(content(title), heading)]
    for line in body.splitlines():
        story.append(Paragraph(markup(line), regular) if line.strip() else Spacer(1, 4))

    def page_number(canvas, document):
        canvas.setFont(font, 9)
        canvas.drawCentredString(A4[0] / 2, 30, str(document.page))

    doc.build(story, onFirstPage=page_number, onLaterPages=page_number)
    return stream.getvalue()


def safe_docx(title: str, body: str) -> bytes:
    stream = BytesIO()
    ET.register_namespace("w", WORD)

    def q(name: str) -> str:
        return f"{{{WORD}}}{name}"

    def tag(parent, name: str, **attrs):
        return ET.SubElement(parent, q(name), {q(key): value for key, value in attrs.items()})

    content = ET.Element("Types", {"xmlns": CONTENT})
    ET.SubElement(content, "Default", Extension="rels", ContentType="application/vnd.openxmlformats-package.relationships+xml")
    ET.SubElement(content, "Default", Extension="xml", ContentType="application/xml")
    ET.SubElement(content, "Override", PartName="/word/document.xml",
                  ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml")
    relationships = ET.Element("Relationships", {"xmlns": RELS})
    ET.SubElement(relationships, "Relationship", Id="rId1", Type=DOC_REL, Target="word/document.xml")
    document = ET.Element(q("document"))
    page = tag(document, "body")
    for index, line in enumerate([title, *body.splitlines()]):
        para = tag(page, "p")
        properties = tag(para, "pPr")
        if index == 0:
            tag(properties, "keepNext")
        tag(properties, "spacing", after="240" if index == 0 else "120", line="264", lineRule="auto")
        if index == 0:
            tag(properties, "jc", val="center")
        run = tag(para, "r")
        run_style = tag(run, "rPr")
        tag(run_style, "rFonts", ascii="Times New Roman", hAnsi="Times New Roman", cs="Times New Roman")
        if index == 0:
            tag(run_style, "b")
        tag(run_style, "sz", val="36" if index == 0 else "24")
        text = tag(run, "t")
        text.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
        text.text = clean(line)
    section = tag(page, "sectPr")
    tag(section, "pgSz", w="11906", h="16838")
    tag(section, "pgMar", top="1440", right="1440", bottom="1440", left="1440",
        header="720", footer="720", gutter="0")
    with ZipFile(stream, "w", ZIP_DEFLATED) as archive:
        for name, xml in (("[Content_Types].xml", content), ("_rels/.rels", relationships), ("word/document.xml", document)):
            archive.writestr(name, ET.tostring(xml, encoding="utf-8", xml_declaration=True))
    return stream.getvalue()


def docx_file(title: str, body: str) -> bytes:
    try:
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Mm, Pt
    except ImportError:
        return safe_docx(title, body)

    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Mm(25.4)
    normal = document.styles["Normal"]
    normal.font.name, normal.font.size = "Times New Roman", Pt(12)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.1
    heading = document.add_paragraph()
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    heading.paragraph_format.keep_with_next = True
    run = heading.add_run(clean(title))
    run.bold, run.font.size = True, Pt(18)
    for paragraph in body.splitlines():
        document.add_paragraph(clean(paragraph))
    output = BytesIO()
    document.save(output)
    return output.getvalue()

from io import BytesIO
import re
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from reportlab.lib.enums import TA_CENTER
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from ..legal.sources import OFFICIAL_SOURCES

WORD = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
CONTENT = "http://schemas.openxmlformats.org/package/2006/content-types"
RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
DOC_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
OFFICE_RELS = DOC_REL.rsplit("/", 1)[0]
DOCX_MEDIA = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
DEVANAGARI = re.compile(r"[\u0900-\u097f]")
INLINE = re.compile(r"(\*\*[^*\n]+\*\*|\*[^*\n]+\*)")


def inline_parts(value):
    for index, part in enumerate(INLINE.split(clean(value))):
        if index % 2:
            marker = 2 if part.startswith("**") else 1
            yield part[marker:-marker], "bold" if marker == 2 else "italic"
        elif part:
            yield part, ""


def official_link(line):
    caption, _, link = line.rpartition(" ")
    path, _, page = link.partition("#page=")
    if any((path == item.pdf_url and re.fullmatch(r"[1-9][0-9]{0,3}", page)) or
           (item.format == "html" and link == item.source_url) for item in OFFICIAL_SOURCES):
        return caption, link
    return line, ""


def clean(text: str) -> str:
    return "".join(character for character in text if character in "\n\t" or (
        ord(character) >= 32 and not 0xD800 <= ord(character) <= 0xDFFF and ord(character) not in (0xFFFE, 0xFFFF)
    ))


def document_blocks(body: str):
    rows = []
    for line in body.splitlines():
        if line.startswith("| ") and line.endswith(" |"):
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if 2 <= len(cells) <= 5 and (not rows or len(cells) == len(rows[0])):
                rows.append(cells)
                continue
        if rows:
            yield "table", rows
            rows = []
        yield ("heading", line[3:]) if line.startswith("## ") else ("text", line)
    if rows:
        yield "table", rows


def pdf_file(title: str, body: str, font_path: str = "") -> bytes:
    if DEVANAGARI.search(title + body):
        return shaped_pdf(title, body)
    stream = BytesIO()
    font = "Times-Roman"
    for candidate in (font_path, "C:/Windows/Fonts/times.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"):
        if candidate and Path(candidate).is_file():
            try:
                embedded = TTFont("CaseDraft", candidate)
                if ord("₹") in embedded.face.charWidths:
                    pdfmetrics.registerFont(embedded)
                    for face, file in (("CaseDraftBold", "timesbd.ttf"), ("CaseDraftItalic", "timesi.ttf")):
                        matching = Path(candidate).with_name(file)
                        if matching.is_file():
                            pdfmetrics.registerFont(TTFont(face, str(matching)))
                    pdfmetrics.registerFontFamily("CaseDraft", normal="CaseDraft",
                        bold="CaseDraftBold" if "CaseDraftBold" in pdfmetrics.getRegisteredFontNames() else "CaseDraft",
                        italic="CaseDraftItalic" if "CaseDraftItalic" in pdfmetrics.getRegisteredFontNames() else "CaseDraft", boldItalic="CaseDraft")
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
        caption, link = official_link(line)
        tags = {"bold": "b", "italic": "i"}
        result = "".join(f"<{tags[style]}>{content(part)}</{tags[style]}>" if style else content(part) for part, style in inline_parts(caption))
        return result + (' <link href="' + escape(link) + '" color="#2e5040">Open source</link>' if link else "")

    heading = ParagraphStyle("Document title", fontName=font, fontSize=18, leading=23, spaceAfter=18, alignment=TA_CENTER)
    regular = ParagraphStyle("Document text", fontName=font, fontSize=11.5, leading=15, spaceAfter=4, splitLongWords=True)
    subheading = ParagraphStyle("Section heading", parent=regular, fontSize=13, leading=17, keepWithNext=True, spaceBefore=6)
    table_heading = ParagraphStyle("Table section heading", parent=subheading, keepWithNext=False)
    cell = ParagraphStyle("Table text", parent=regular, fontSize=9, leading=12)
    doc = SimpleDocTemplate(stream, pagesize=A4, leftMargin=63, rightMargin=63, topMargin=58, bottomMargin=62,
                            title=clean(title), author="LegalCase-AI")
    story = [Paragraph(content(title), heading)]
    blocks = list(document_blocks(body))
    for index, (kind, value) in enumerate(blocks):
        if kind == "table":
            width = doc.width / len(value[0])
            table = LongTable([[Paragraph(content(item), cell) for item in row] for row in value],
                              colWidths=[width] * len(value[0]), repeatRows=1, splitInRow=1)
            table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#edf3ee")),
                                      ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                      ("LINEBELOW", (0, 0), (-1, -1), .35, colors.lightgrey)]))
            story.append(table)
        else:
            followed_by_table = index + 1 < len(blocks) and blocks[index + 1][0] == "table"
            style = (table_heading if followed_by_table else subheading) if kind == "heading" else regular
            story.append(Paragraph(markup(value), style) if value.strip() else Spacer(1, 4))

    def page_number(canvas, document):
        canvas.setFont(font, 9)
        canvas.drawCentredString(A4[0] / 2, 30, str(document.page))

    doc.build(story, onFirstPage=page_number, onLaterPages=page_number)
    return stream.getvalue()


def shaped_pdf(title, body):
    # MuPDF uses its complex-text shaper. Its bundled font is available on hosts without Mangal.
    import pymupdf

    def html_text(line):
        caption, link = official_link(line)
        words = "".join(f"<b>{escape(part)}</b>" if style == "bold" else f"<i>{escape(part)}</i>" if style == "italic" else escape(part)
                        for part, style in inline_parts(caption))
        return words + (f'<a href="{escape(link)}">Open source</a>' if link else "")

    html = [f"<h1>{html_text(title)}</h1>"]
    for kind, value in document_blocks(body):
        if kind == "table":
            rows = []
            for index, row in enumerate(value):
                tag = "th" if index == 0 else "td"
                rows.append("<tr>" + "".join(f"<{tag}>{html_text(part)}</{tag}>" for part in row) + "</tr>")
            html.append("<table>" + "".join(rows) + "</table>")
        elif value.strip():
            tag = "h2" if kind == "heading" else "p"
            html.append(f"<{tag}>{html_text(value)}</{tag}>")
    mangal = Path("C:/Windows/Fonts/mangal.ttf")
    css = ("@font-face{font-family:devanagari;src:url(mangal.ttf)} body{font-family:devanagari;}" if mangal.is_file() else "")
    css += "body{font-size:12pt;line-height:1.28} h1{text-align:center;font-size:18pt} h2{font-size:13pt} p{margin:0 0 6pt} table{width:100%;border-collapse:collapse} th,td{border:1px solid #ccc;padding:4pt;}"
    story = pymupdf.Story(html="".join(html), user_css=css, archive=pymupdf.Archive(str(mangal.parent)) if mangal.is_file() else None)
    buffer = BytesIO()
    writer = pymupdf.DocumentWriter(buffer)
    page = pymupdf.paper_rect("a4")
    story.write(writer, lambda *_: (page, pymupdf.Rect(64, 59, page.width - 64, page.height - 62), None))
    writer.close()
    with pymupdf.open(stream=buffer.getvalue(), filetype="pdf") as pdf:
        pdf.set_metadata({"title": clean(title), "author": "LegalCase-AI"})
        for index, leaf in enumerate(pdf, 1):
            leaf.insert_textbox(pymupdf.Rect(0, page.height - 38, page.width, page.height - 18), str(index), fontsize=9, align=1)
        return pdf.tobytes(garbage=3, deflate=True)


def safe_docx(title: str, body: str) -> bytes:
    stream = BytesIO()
    ET.register_namespace("w", WORD)
    ET.register_namespace("r", OFFICE_RELS)

    def q(name: str) -> str:
        return f"{{{WORD}}}{name}"

    def tag(parent, name: str, **attrs):
        return ET.SubElement(parent, q(name), {q(key): value for key, value in attrs.items()})

    content = ET.Element("Types", {"xmlns": CONTENT})
    ET.SubElement(content, "Default", Extension="rels", ContentType="application/vnd.openxmlformats-package.relationships+xml")
    ET.SubElement(content, "Default", Extension="xml", ContentType="application/xml")
    ET.SubElement(content, "Override", PartName="/word/document.xml",
                  ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml")
    ET.SubElement(content, "Override", PartName="/word/footer1.xml",
                  ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml")
    relationships = ET.Element("Relationships", {"xmlns": RELS})
    ET.SubElement(relationships, "Relationship", Id="rId1", Type=DOC_REL, Target="word/document.xml")
    footer_relationship = ET.Element("Relationships", {"xmlns": RELS})
    ET.SubElement(footer_relationship, "Relationship", Id="rId1", Type=OFFICE_RELS + "/footer", Target="footer1.xml")
    document = ET.Element(q("document"))
    page = tag(document, "body")
    def paragraph(parent, line, kind):
        para = tag(parent, "p")
        properties = tag(para, "pPr")
        if kind == "heading":
            tag(properties, "outlineLvl", val="0")
        if kind in ("title", "heading"):
            tag(properties, "keepNext")
        tag(properties, "spacing", after="240" if kind == "title" else "120", line="264", lineRule="auto")
        if kind == "title":
            tag(properties, "jc", val="center")
        for part, style in inline_parts(line):
            run = tag(para, "r")
            run_style = tag(run, "rPr")
            tag(run_style, "rFonts", ascii="Times New Roman", hAnsi="Times New Roman", cs="Mangal" if DEVANAGARI.search(part) else "Times New Roman")
            if kind in ("title", "heading", "header") or style == "bold":
                tag(run_style, "b")
            if style == "italic":
                tag(run_style, "i")
            tag(run_style, "sz", val={"title": "36", "heading": "27", "header": "20", "cell": "20"}.get(kind, "24"))
            text = tag(run, "t")
            text.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            text.text = part

    paragraph(page, title, "title")
    for kind, value in document_blocks(body):
        if kind == "table":
            table = tag(page, "tbl")
            tag(tag(table, "tblPr"), "tblW", w="5000", type="pct")
            grid = tag(table, "tblGrid")
            for _ in value[0]:
                tag(grid, "gridCol", w=str(9026 // len(value[0])))
            for index, cells in enumerate(value):
                row = tag(table, "tr")
                row_properties = tag(row, "trPr")
                tag(row_properties, "cantSplit")
                if index == 0:
                    tag(row_properties, "tblHeader")
                for item in cells:
                    cell = tag(row, "tc")
                    paragraph(cell, item, "header" if index == 0 else "cell")
        else:
            paragraph(page, value, kind)
    section = tag(page, "sectPr")
    footer_ref = tag(section, "footerReference", type="default")
    footer_ref.set("{" + OFFICE_RELS + "}id", "rId1")
    tag(section, "pgSz", w="11906", h="16838")
    tag(section, "pgMar", top="1440", right="1440", bottom="1440", left="1440",
        header="720", footer="720", gutter="0")
    footer = ET.Element(q("ftr"))
    line = tag(footer, "p")
    tag(tag(line, "pPr"), "jc", val="center")
    tag(line, "fldSimple", instr="PAGE")
    with ZipFile(stream, "w", ZIP_DEFLATED) as archive:
        for name, xml in (("[Content_Types].xml", content), ("_rels/.rels", relationships), ("word/document.xml", document),
                          ("word/_rels/document.xml.rels", footer_relationship), ("word/footer1.xml", footer)):
            archive.writestr(name, ET.tostring(xml, encoding="utf-8", xml_declaration=True))
    return stream.getvalue()


def docx_file(title: str, body: str) -> bytes:
    try:
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Mm, Pt
    except ImportError:
        return safe_docx(title, body)

    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Mm(25.4)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)
    normal = document.styles["Normal"]
    normal.font.name, normal.font.size = "Times New Roman", Pt(12)
    normal.element.get_or_add_rPr().rFonts.set(qn("w:cs"), "Mangal")
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.1
    heading = document.add_paragraph()
    heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    heading.paragraph_format.keep_with_next = True
    run = heading.add_run(clean(title))
    run.bold, run.font.size = True, Pt(18)
    for kind, value in document_blocks(body):
        if kind == "table":
            table = document.add_table(rows=0, cols=len(value[0]))
            table.style = "Table Grid"
            for index, cells in enumerate(value):
                row = table.add_row()
                row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
                if index == 0:
                    row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
                for cell, entry in zip(row.cells, cells, strict=True):
                    cell.text = clean(entry)
        elif kind == "heading":
            document.add_heading(clean(value), level=1)
        else:
            automatic = value.startswith("1) ")
            bullet = value.startswith("- ")
            para = document.add_paragraph(style="List Number" if automatic else "List Bullet" if bullet else None)
            contents = value[3:] if automatic else value[2:] if bullet else value
            for part, emphasis in inline_parts(contents):
                run = para.add_run(part)
                if emphasis:
                    run.bold = emphasis == "bold"
                    run.italic = emphasis == "italic"
    output = BytesIO()
    document.save(output)
    return output.getvalue()

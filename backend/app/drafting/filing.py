"""Working components for consumer complaint preparation."""

from .instructions import section_table
from .exports import pdf_file

COMPONENTS = {
    "index": "Filing index", "proforma": "Filing information worksheet", "synopsis": "Synopsis", "dates": "List of dates and events",
    "parties": "Memo of parties", "complaint": "Main complaint", "verification": "Verification",
    "affidavit": "Supporting affidavit specimen", "annexures": "Annexure index",
}


def filing_component(key, details, body):
    sections = {item["heading"]: item["text"] for item in details["sections"]}
    parties = "\n\n".join(sections.get(heading, "") for heading in ("1. Particulars of the complainant", "2. Particulars of the opposite parties"))
    forum = sections.get("Forum and parties", "[Confirm the appropriate Commission]")
    verification = sections.get("12. Verification", "[Confirm the verification and signature requirements.] ")
    if key == "index":
        return section_table(("No.", "Component", "Running pages"), [(i, title, "After assembly") for i, title in enumerate(COMPONENTS.values(), 1)])
    if key == "proforma":
        return f"{forum}\n\n## Parties\n{parties}\n\n## Filing basis\n" + "\n".join(sections.get(heading, "") for heading in (
            "6. Cause of action", "7. Territorial jurisdiction", "8. Pecuniary jurisdiction", "9. Limitation")) + "\n\nUse the proforma applicable to the selected Commission, if required."
    if key == "synopsis":
        return "\n\n".join(sections.get(heading, "") for heading in ("3. Detailed facts of the case", "6. Cause of action", "11. Prayer for relief"))
    if key == "dates":
        return sections.get("4. Chronology of events", "[Confirm all material dates and sources.] ")
    if key == "parties":
        return f"{forum}\n\n{parties}\n\n[Complete service addresses and contact details for each party.]"
    if key == "verification":
        return f"{forum}\n\n{verification}"
    if key == "affidavit":
        return (f"{forum}\n\n## Deponent and capacity\n" + sections.get("1. Particulars of the complainant", "[Identify deponent]") +
                "\n\n## Numbered statements for review\n" + sections.get("3. Detailed facts of the case", "[Confirm material facts]") +
                "\n\n## Basis of knowledge\n[Identify each paragraph based on personal knowledge and its separate source if based on information or records.]" +
                f"\n\n## Verification\n{verification}\n\n## Attestation\n[Complete independently with the authorized officer if required. This specimen is unsigned.]")
    if key == "annexures":
        return section_table(("Annexure", "Document", "Date or locator", "Running pages"),
            [(item["label"], item["name"], item["reference"], "After assembly") for item in details["annexures"]]) if details["annexures"] else "No annexures were selected."
    return body


def working_packet(details, body, font_path):
    import pymupdf

    label = "WORKING DRAFT · Unsigned filing preparation only"

    def render(key, content):
        return pdf_file(COMPONENTS[key], label + "\n\n" + content, font_path)

    with pymupdf.open() as packet:
        rows = [(1, COMPONENTS["index"], "1")]
        for index, key in enumerate((name for name in COMPONENTS if name != "index"), 2):
            first = packet.page_count + 2
            with pymupdf.open(stream=render(key, filing_component(key, details, body)), filetype="pdf") as part:
                packet.insert_pdf(part)
            last = packet.page_count + 1
            rows.append((index, COMPONENTS[key], str(first) if first == last else f"{first}–{last}"))
        index = section_table(("No.", "Component", "Running pages"), rows)
        note = "\n\nAttach the selected original records separately. Before filing, confirm the accepted submission order and update the references after adding the original records."
        with pymupdf.open(stream=render("index", index + note), filetype="pdf") as first:
            packet.insert_pdf(first, start_at=0)
        for number, page in enumerate(packet, 1):
            width, height = page.rect.width, page.rect.height
            old_number = pymupdf.Rect(width / 2 - 19, height - 44, width / 2 + 19, height - 18)
            page.add_redact_annot(old_number, fill=(1, 1, 1), cross_out=False)
            page.apply_redactions(images=0, graphics=0)
            page.insert_textbox(pymupdf.Rect(0, height - 39, width, height - 18), str(number), fontsize=9, align=1)
        packet.set_metadata({"title": "Consumer complaint working packet", "author": "LegalCase-AI"})
        return packet.tobytes(garbage=3, deflate=True)

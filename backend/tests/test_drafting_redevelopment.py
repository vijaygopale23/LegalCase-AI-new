from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile

import pymupdf

from backend.app.drafting.exports import docx_file, pdf_file
from backend.app.drafting.filing import COMPONENTS
from backend.tests.test_advocate_studio import STUDIO
from backend.tests.test_foundation import login, register
from backend.tests.test_professional import payload


RENTAL = """Prepare a notice on behalf of my client Rohan Sharma against his former landlord Amit Patil.
Property location: Kothrud, Pune
Tenancy period: 1 July 2025 to 30 June 2026
Monthly rent: ₹15,000
Refundable deposit: ₹45,000
Key handover: 30 June 2026
Reported refund commitment: Within 15 days of handover
Outstanding deposit: ₹45,000
Proposed notice response period: 15 days.
"""

CONSUMER = """Prepare a consumer complaint.
Complainant: Priya Deshmukh
Opposite party 1: BrightHome Electronics
Opposite party 2: AquaPure Appliances Pvt. Ltd.
Purchase date: 5 August 2026
Purchase amount: ₹38,000
Warranty: Two years
Defects reported: 20 August 2026
Service complaints: 22 August, 5 September and 18 September 2026
Warranty service refused: 25 September 2026
Formal complaint sent: 5 October 2026
Filing date: 2026-12-08
Requested relief: Replacement or alternative refund of ₹38,000.
Compensation of ₹15,000.
Complaint costs of ₹5,000.
Mentioned evidence includes the invoice and service records.
"""


def author(client, username="drafting-fixture"):
    register(client, "advocate", username)
    login(client, "advocate", username)


def test_rental_notice_extracts_both_roles_and_separates_periods(client):
    author(client)
    draft = payload(client.post(STUDIO + "/drafts", json={"request_id": str(uuid4()), "instruction": RENTAL}), 201)
    assert draft["kind"] == "notice"
    fields = draft["details"]["fields"]
    assert fields["client"] == "Rohan Sharma" and fields["recipient"] == "Amit Patil"
    assert fields["advocate"] != fields["client"]
    assert fields["response_days"] == "15"
    assert "security deposit" in draft["title"].lower()
    assert all(text in draft["body"] for text in ("Kothrud, Pune", "₹15,000", "₹45,000", "1 July 2025", "30 June 2026", "Within 15 days of handover", "15 days of receipt"))
    assert "Recipient’s postal address" in str(draft["validation"])


def test_consumer_amounts_dates_and_each_saved_filing_component(client):
    author(client)
    preview = payload(client.post(STUDIO + "/prepare", json={"instruction": CONSUMER}))
    assert preview["field_states"]["complainant_name"] == "Extracted from instructions"
    assert preview["fields"]["opposite_parties"].splitlines() == ["BrightHome Electronics", "AquaPure Appliances Pvt. Ltd."]
    assert "₹58,000" in preview["assessment"]["calculation"] and "invoice" in preview["mentioned"]
    assert preview["documents"] == []
    draft = payload(client.post(STUDIO + "/drafts", json={"request_id": str(uuid4()), "instruction": CONSUMER,
                                                       "fields": preview["fields"]}), 201)
    for date in ("5 August 2026", "20 August 2026", "22 August 2026", "5 September 2026", "18 September 2026", "25 September 2026", "5 October 2026"):
        assert date in draft["body"]
    assert draft["details"]["annexures"] == []
    assert "Total monetary relief under the refund alternative — ₹58,000" in draft["body"]
    assert "Confirm the differing amounts for Refund requested" not in draft["body"]
    if preview["assessment"]["sources"]:
        for text in ("₹38,000 was paid as consideration", "District Consumer Commission", "Section 69", "Section 39(1)(b)"):
            assert text in draft["body"]
    endpoint = "/api/drafts/" + draft["id"] + "/export/"
    assert client.get(endpoint + "pdf?component=affidavit").status_code == 409
    for component in COMPONENTS:
        result = client.get(endpoint + "docx?working=true&component=" + component)
        assert result.status_code == 200
        with ZipFile(BytesIO(result.content)) as doc:
            assert doc.testzip() is None
            assert b"UNSIGNED FILING PREPARATION SPECIMEN" in doc.read("word/document.xml")
    affidavit = client.get(endpoint + "pdf?working=true&component=affidavit")
    with pymupdf.open(stream=affidavit.content) as doc:
        assert "Attestation" in "".join(page.get_text() for page in doc)
    packet = client.get(endpoint + "pdf?working=true&component=packet")
    assert packet.status_code == 200
    with pymupdf.open(stream=packet.content) as doc:
        index = doc[0].get_text()
        assert "Running pages" in index and "WORKING DRAFT" in index and "After assembly" not in index
        assert "Filing information worksheet" in doc[1].get_text()
        for index, page in enumerate(doc, 1):
            footer = pymupdf.Rect(0, page.rect.height - 45, page.rect.width, page.rect.height)
            assert page.get_text(clip=footer).strip() == str(index)
    author(client, "outsider-drafting")
    assert client.get(endpoint + "pdf?working=true&component=affidavit").status_code == 404


def test_devanagari_and_editable_inline_formatting_survive_export():
    source = "कृपया निर्णय लिखित रूप में दें। ₹38,000\n\n**Bold term**\n*Emphasis*"
    pdf = pdf_file("वारंटी सेवा", source)
    with pymupdf.open(stream=pdf) as document:
        assert document.page_count == 1 and "38,000" in document[0].get_text()
        assert len(document[0].get_fonts()) >= 1
    with ZipFile(BytesIO(docx_file("वारंटी सेवा", source))) as word:
        xml = word.read("word/document.xml").decode()
        assert "कृपया निर्णय लिखित रूप में दें।" in xml
        assert "**Bold term**" not in xml and "Bold term" in xml and "Emphasis" in xml

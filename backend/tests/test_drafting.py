from io import BytesIO
from zipfile import ZipFile

import pymupdf
import pytest
from defusedxml import ElementTree

from backend.app.drafting.exports import WORD, safe_docx
from backend.app.drafting.templates import ADVOCATE_TYPES, CITIZEN_TYPES
from backend.tests.test_foundation import login, register
from backend.tests.test_workbench import own_case


@pytest.mark.parametrize("role,types", [("citizen", CITIZEN_TYPES), ("advocate", ADVOCATE_TYPES)])
def test_all_document_types_have_useful_templates(client, role, types):
    path = own_case(client, role, "author")
    case_id = path.rsplit("/", 1)[-1]
    for kind, label in types.items():
        response = client.post("/api/drafts", json={"case_id": case_id, "kind": kind})
        assert response.status_code == 201, response.text
        assert response.json()["title"] == label
        assert "[insert date]" in response.json()["body"]
        assert "Reported background" in response.json()["body"]
    forbidden = next(iter(ADVOCATE_TYPES if role == "citizen" else CITIZEN_TYPES))
    assert client.post("/api/drafts", json={"case_id": case_id, "kind": forbidden}).status_code == 422


def test_review_revision_conflict_and_exports(client):
    path = own_case(client)
    created = client.post("/api/drafts", json={"case_id": path.rsplit("/", 1)[-1], "kind": "notice"}).json()
    endpoint = "/api/drafts/" + created["id"]
    assert client.get(endpoint + "/export/docx").status_code == 409
    assert client.post(endpoint + "/approve", json={"revision": 1, "reviewed": False}).status_code == 422
    body = "Fictional notice. Reviewed deposit amount was ₹30,000.\n\nSecond paragraph with <<escaped>> characters."
    revision = client.put(endpoint, json={"revision": 1, "title": "Fictional test notice", "body": body})
    assert revision.status_code == 200, revision.text
    assert revision.json()["revision"] == 2
    assert client.put(endpoint, json={"revision": 1, "title": "Stale edit", "body": "Old body"}).status_code == 409
    approved = client.post(endpoint + "/approve", json={"revision": 2, "reviewed": True})
    assert approved.json()["revision"] == 3 and approved.json()["approved"]
    assert [item["number"] for item in approved.json()["history"]] == [3, 2, 1]
    pdf = client.get(endpoint + "/export/pdf")
    assert pdf.status_code == 200, pdf.text
    with pymupdf.open(stream=pdf.content, filetype="pdf") as document:
        assert "Fictional test notice" in document[0].get_text()
        assert "30,000" in document[0].get_text()
    docx = client.get(endpoint + "/export/docx")
    assert docx.status_code == 200
    with ZipFile(BytesIO(docx.content)) as archive:
        assert archive.testzip() is None
        root = ElementTree.fromstring(archive.read("word/document.xml"))
        assert "₹30,000" in "".join(root.itertext())
    assert client.put(endpoint, json={"revision": 3, "title": "Later edit", "body": body}).status_code == 200
    assert client.get(endpoint + "/export/pdf").status_code == 409
    register(client, "advocate", "stranger")
    login(client, "advocate", "stranger")
    assert client.get(endpoint).status_code == 404


def test_safe_ooxml_fallback_is_readable_by_the_local_extractor():
    from backend.app.documents.extraction import extract_file

    data = safe_docx("Fictional report", "Payment ₹30,000\nA < B & C")
    media, output = extract_file("report.docx", data, "")
    assert "wordprocessingml" in media
    assert [passage.text for passage in output.passages] == ["Fictional report", "Payment ₹30,000", "A < B & C"]

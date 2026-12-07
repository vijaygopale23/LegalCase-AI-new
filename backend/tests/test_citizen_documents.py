import os
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pymupdf
from fastapi.testclient import TestClient

from backend.app.config import ROOT
from backend.app.drafting.exports import WORD, safe_docx
from backend.app.main import create_app
from backend.tests.test_citizen_readiness import EMAIL, INVOICE, JOB, rec
from backend.tests.test_foundation import HEADER
from backend.tests.test_preparation import LAPTOP, citizen, prepare

DIAGNOSIS = """Fictional Technical Diagnostic Report
Inspection date: 19 October 2026
Findings: A faulty charging controller caused the reported charging problem.
Observed damage: No internal or external physical damage was detected during the inspection.
Diagnostic findings: The charging controller failed the bench test.
"""


def get(client, path):
    result = client.get(path)
    assert result.status_code == 200, result.text
    return result.json()


def put(client, path, payload):
    result = client.put(path, json=payload)
    assert result.status_code == 200, result.text
    return result.json()


def generate(client, path, template, **payload):
    result = client.post(path, json={"template": template, **payload})
    assert result.status_code == 201, result.text
    return result.json()


def word_text(data):
    with ZipFile(BytesIO(data)) as archive:
        assert archive.testzip() is None
        root = ET.fromstring(archive.read("word/document.xml"))
    return "\n".join(node.text or "" for node in root.iter(f"{{{WORD}}}t")), root


def export_pair(client, path, document, expected, qa_name):
    put(client, path + "/approve", {"revision": document["revision"], "reviewed": True})
    output = {}
    for mode in ("pdf", "docx"):
        response = client.get(path + "/export/" + mode)
        assert response.status_code == 200, response.text
        output[mode] = response.content
        qa = os.environ.get("LEGALCASE_TEST_EXPORT_DIR")
        if qa:
            (Path(qa) / (qa_name + "." + mode)).write_bytes(response.content)
    with pymupdf.open(stream=output["pdf"], filetype="pdf") as pdf:
        assert all(abs(page.rect.width - 595.28) < 1 for page in pdf)
        pdf_text = "\n".join(page.get_text() for page in pdf)
        assert all(str(i) in page.get_text(clip=pymupdf.Rect(0, 800, 595, 842)) for i, page in enumerate(pdf, 1))
    xml_text, root = word_text(output["docx"])
    for term in expected:
        assert term in pdf_text and term in xml_text
    if qa_name == "complaint":
        assert root.find(f".//{{{WORD}}}tbl") is not None
        fallback_text, fallback = word_text(safe_docx(document["title"], document["body"]))
        assert "Supporting documents and annexures" in fallback_text
        assert fallback.find(f".//{{{WORD}}}tbl") is not None


def test_consumer_complaint_report_changes_and_exports(settings):
    with TestClient(create_app(settings), headers=HEADER) as client:
        citizen(client)
        case = prepare(client, LAPTOP, location="Pune")
        copied = rec(client, case, "laptop-invoice.txt", INVOICE)
        rec(client, case, "first-job.txt", JOB)
        rec(client, case, "second-job.txt", JOB.replace("4 October", "12 October"))
        letter = rec(client, case, "provider-email.txt", EMAIL)
        workspace = case + "/draft-workspace"
        recommendations = {row["key"]: row for row in get(client, workspace)["recommendations"]}
        assert recommendations["technical"]["stage"] == "now"
        assert recommendations["complaint"]["stage"] == "now"
        assert next(item for item in recommendations["complaint"]["fields"] if item["key"] == "recipient")["value"] == "Sample Electronics"
        letter_preview = generate(client, workspace, "complaint")
        assert "Chronology from the case records" in letter_preview["body"]
        assert all(day in letter_preview["body"] for day in ("4 October 2026", "12 October 2026"))
        assert "refund_request" not in recommendations
        if "commission" in recommendations:
            assert recommendations["commission"]["stage"] == "later"
            assert recommendations["commission"]["classification"] == "Procedurally grounded template"
            assert any(source["link"].startswith("https://e-jagriti.gov.in/") for source in recommendations["commission"]["sources"])
        formal = generate(client, workspace, "commission", annexures=[copied, letter])
        path = workspace + "/" + formal["id"]
        assert client.get(path + "/export/pdf").status_code == 409
        assert len(formal["sections"]) == 14
        assert [item["identifier"] for item in formal["annexures"]] == ["A-1", "A-2"]
        assert "To be assigned" in formal["body"] and "18 days" in formal["body"] and "12-month" in formal["body"]
        assert "A-1" in formal["body"] and "provider-email.txt" in formal["body"] and "A-3" not in formal["body"]
        assert "No visible external impact damage" in formal["body"]
        assert "physical damage was disproved" not in formal["body"]
        assert not any(item["label"] == "Applicable registry formatting" and item["status"] == "Included" for item in formal["checklist"])
        assert "[Complainant" in formal["body"] and "replacement" in formal["body"].lower()
        assert client.post(workspace, json={"template": "commission", "annexures": ["9012f050-cd13-4cd4-beac-fba44301b46e"]}).status_code == 422
        sections = formal["sections"]
        sections[3]["text"] += "\nCitizen’s review note retained."
        edit = {"revision": formal["revision"], "title": "Fictional laptop complaint", "sections": sections}
        edited = put(client, path, edit)
        assert client.put(path, json=edit).status_code == 409
        export_pair(client, path, edited, ["Fictional laptop complaint", "Supporting documents and annexures", "A-1", "18 days"], "complaint")
        report = generate(client, workspace, "report", sections=["summary", "timeline", "roadmap", "documents", "claims", "issues", "rights", "sources", "limits"])
        report_path = workspace + "/" + report["id"]
        assert "Case data version:" in report["body"] and "laptop-invoice.txt" in report["body"] and "18 days" in report["body"]
        assert "Parties and their positions" not in report["body"]
        export_pair(client, report_path, report, ["Case Preparation Report", "Chronological timeline", "laptop-invoice.txt", "Case data version"], "report")
        limited = generate(client, workspace, "report", sections=["summary"])
        initial_updates = get(client, case + "/living-updates")
        assert get(client, case + "/living-updates")["updates"] == initial_updates["updates"]
        technical = rec(client, case, "inspection.txt", DIAGNOSIS)
        changed = get(client, case + "/living-updates")
        assert changed["updates"][0]["reason"] == "Evidence uploaded"
        latest = changed["updates"][0]["changes"]
        assert any(item["group"] == "Evidence" and item["title"] == "inspection.txt" for item in latest)
        basis = next(item for item in latest if item["title"] == "Technical basis for the reported fault")
        assert "technical cause" in basis["before"] and "faulty charging controller" in basis["after"].lower()
        assert any(source["document_id"] == technical for source in basis["sources"])
        assert "reconsideration" in changed["next_action"]["title"].lower()
        assert any(item["group"] == "Gap" and item["action"] == "removed" for item in latest)
        affected = {item["id"] for item in changed["affected"]}
        assert {edited["id"], report["id"]} <= affected and limited["id"] not in affected
        outdated = get(client, path)
        assert "Citizen’s review note retained." in outdated["body"]
        assert client.get(path + "/export/docx").status_code == 409
        assert any(item["edited"] for item in outdated["update"]["sections"])
        updated = put(client, path + "/refresh", {"revision": outdated["revision"], "basis": outdated["update"]["basis"],
                                                 "replace": ["4. Chronology of events"] if any(
                                                     row["title"] == "4. Chronology of events" for row in outdated["update"]["sections"]) else []})
        assert "Citizen’s review note retained." in updated["body"]
        assert not updated["update"]["sections"]
        configuration = {"fields": {"opposite_parties": "Sample Electronics, full address supplied for the exercise"},
                         "annexures": [copied, letter, technical]}
        preview = client.post(path + "/preview-configuration", json=configuration)
        assert preview.status_code == 200, preview.text
        proposal = preview.json()
        assert get(client, path)["body"] == updated["body"]
        chosen = [row["title"] for row in proposal["sections"] if row["title"] in
                  {"Forum and parties", "2. Particulars of the opposite parties", "13. Supporting documents and annexures"}]
        configured = put(client, path + "/refresh", {"configuration": configuration, "replace": chosen,
                                                     "revision": updated["revision"], "basis": proposal["basis"]})
        assert "Citizen’s review note retained." in configured["body"]
        assert "full address supplied" in configured["body"]
        assert [item["identifier"] for item in configured["annexures"]] == ["A-1", "A-2", "A-3"]
        assert client.delete(case + "/documents/" + copied).status_code == 204
        after_removal = get(client, path)
        assert after_removal["update"]["notes"]
        list_update = next(row for row in after_removal["update"]["sections"] if row["title"] == "13. Supporting documents and annexures")
        assert "A-2" in list_update["proposed"] and "A-3" in list_update["proposed"] and "A-1" not in list_update["proposed"]
        assert get(client, case + "/living-updates")["updates"][0]["reason"] == "Evidence removed"
        token = client.cookies.get("legalcase_session")
    with TestClient(create_app(settings), headers=HEADER) as client:
        client.cookies.set("legalcase_session", token, path="/api")
        assert "Citizen’s review note retained." in get(client, path)["body"]
        citizen(client, "another")
        assert client.get(path).status_code == 404
        assert client.get(report_path + "/export/pdf").status_code == 404
        assert client.get(case + "/living-updates").status_code == 404


def test_rental_templates_and_updates_are_specific(client):
    citizen(client)
    case = prepare(client, (ROOT / "examples/pune-rental/citizen-statement.txt").read_text(encoding="utf-8"), location="Pune")
    agreement = rec(client, case, "agreement.txt", (ROOT / "examples/pune-rental/rental-agreement.txt").read_text(encoding="utf-8"))
    rec(client, case, "letter.txt", (ROOT / "examples/pune-rental/landlord-communication.txt").read_text(encoding="utf-8"))
    workspace = case + "/draft-workspace"
    keys = {item["key"] for item in get(client, workspace)["recommendations"]}
    assert {"refund_request", "deductions", "repair_evidence", "demand", "settlement"} <= keys
    assert not {"technical", "grievance", "commission"} & keys
    assert client.post(workspace, json={"template": "commission"}).status_code == 422
    evidence = generate(client, workspace, "refund_request", annexures=[agreement])
    assert "deposit" in evidence["body"].lower() and "agreement.txt" in evidence["body"]
    put(client, case + "/resolution/steps/written", {"status": "completed"})
    latest = get(client, case + "/living-updates")["updates"][0]
    assert latest["reason"] == "Roadmap action updated"
    assert any(item["group"] == "Roadmap" and "Completed" in item["after"] for item in latest["changes"])

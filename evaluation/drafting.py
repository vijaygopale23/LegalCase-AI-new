"""Exercise the current drafting endpoints with fictional and registered public records."""

import argparse
import importlib.util
import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from xml.etree import ElementTree
from zipfile import ZipFile

import pymupdf
from fastapi.testclient import TestClient

from backend.app.config import ROOT, Settings
from backend.app.drafting.citizen_content import REPORT_SECTIONS
from backend.app.drafting.registry import ADVOCATE_REGISTRY, LEGACY_ADVOCATE_REGISTRY, REGISTRY
from backend.app.main import create_app
from backend.tests.test_drafting_redevelopment import CONSUMER, RENTAL, author
from backend.tests.test_foundation import login, register
from backend.tests.test_professional import create, file, payload

STUDIO = "/api/advocate/studio"
QA = ROOT / "data/final-qa/drafting-phase5"
FIXTURES = ROOT / "data/final-qa/fixtures"
RENTAL_ACCOUNT = "I rented a flat in Pune. I paid a refundable security deposit of INR 52,000. I returned the keys on 4 May 2026. The landlord says cleaning costs INR 6,000. I request the deposit and receipts for any deductions."
UNSEEN = "My client, Isha Fictional, paid a refundable deposit of INR 52,000 to the landlord. She returned the keys on 4 May 2026. The landlord said that cleaning cost INR 6,000."


def exported(client, endpoint, directory, name):
    pdf, word = (client.get(f"{endpoint}/{extension}") for extension in ("pdf", "docx"))
    assert pdf.status_code == word.status_code == 200, (name, pdf.status_code, word.status_code)
    with pymupdf.open(stream=pdf.content) as doc:
        assert all(page.get_text().strip() for page in doc)
        assert all(590 <= page.rect.width <= 600 and 840 <= page.rect.height <= 845 for page in doc)
        text = "\n".join(page.get_text() for page in doc)
        pages = doc.page_count
    with ZipFile(BytesIO(word.content)) as archive:
        assert archive.testzip() is None
        xml = ElementTree.fromstring(archive.read("word/document.xml"))
        assert xml.find(".//{*}p") is not None and xml.find(".//{*}sectPr") is not None
        assert b"PAGE" in archive.read("word/footer1.xml")
        word_text = "".join(xml.itertext())
    (directory / f"{name}.pdf").write_bytes(pdf.content)
    (directory / f"{name}.docx").write_bytes(word.content)
    return {"pages": pages, "pdf_bytes": len(pdf.content), "docx_bytes": len(word.content)}, text, word_text


def draft(client, **values):
    return payload(client.post(STUDIO + "/drafts", json={"request_id": str(uuid4()), **values}), 201)


def advocate_samples(client, directory):
    author(client)
    judgment = create(client, mode="documents", title="Yash Raj Films Pvt. Ltd. v. Afreen Fatima Zaidi")
    public_pdf = ROOT / "data/legal-sources/sci-yash-raj.pdf"
    judgment_file = file(client, judgment, public_pdf.name, public_pdf.read_bytes())
    laptop_account = (FIXTURES / "laptop-account.txt").read_text(encoding="utf-8")
    laptop = create(client, mode="dispute", description=laptop_account, location="Pune", client="Arjun Demo",
                    objective="Replacement or alternative refund of INR 65,000.")
    records = [file(client, laptop, name, (FIXTURES / name).read_bytes()) for name in (
        "Purchase Invoice.pdf", "Warranty Terms.txt", "Service Job Sheet.docx")]
    ids = [record["id"] for record in records]
    case_id = laptop.rsplit("/", 1)[1]
    results = {}
    bodies = {}
    for key, template in ADVOCATE_REGISTRY.items():
        values = {"kind": key, "instruction": "Prepare a " + template.name + ".\n" + UNSEEN}
        if key == "notice":
            values = {"instruction": RENTAL}
        elif key == "consumer_complaint":
            values = {"instruction": CONSUMER}
        elif key == "judgment_brief":
            values = {"kind": key, "case_id": judgment.rsplit("/", 1)[1], "annexures": [judgment_file["id"]]}
        elif key in ("analysis_report", "annexure_index", "document_list", "chronology"):
            values = {"kind": key, "case_id": case_id, "annexures": ids}
        result = draft(client, **values)
        assert result["kind"] == key and not result["approved"]
        assert tuple(item["heading"] for item in result["details"]["sections"]) == template.sections
        assert all(item["text"].strip() for item in result["details"]["sections"])
        endpoint = "/api/drafts/" + result["id"]
        assert client.get(endpoint + "/export/pdf").status_code == 409
        payload(client.post(endpoint + "/approve", json={"revision": result["revision"], "reviewed": True}))
        results[key], text, _ = exported(client, endpoint + "/export", directory, "advocate-" + key)
        results[key]["sections"] = [item["heading"] for item in result["details"]["sections"]]
        bodies[key] = result
        if key == "consumer_complaint":
            packet = client.get(endpoint + "/export/pdf?working=true&component=packet")
            assert packet.status_code == 200
            (directory / "working-packet.pdf").write_bytes(packet.content)
        if key == "judgment_brief":
            assert "2024 INSC 328" in text
            parts = {item["heading"]: item["text"] for item in result["details"]["sections"]}
            assert "10,000" in parts["Procedural history and earlier awards"] and "5,000" in parts["Procedural history and earlier awards"]
            assert "allow the present appeal" in parts["Final operative result"]
            assert "Paragraph 20" in parts["Final operative result"]
    assert len({tuple(item["sections"]) for item in results.values()}) == len(results)
    laptop_result = draft(client, kind="notice", case_id=case_id, annexures=ids)
    detail_route = STUDIO + "/drafts/" + laptop_result["id"]
    endpoint = "/api/drafts/" + laptop_result["id"]
    signature = next(part for part in laptop_result["details"]["sections"] if part["heading"] == "Reservation and unsigned signature")
    updated = payload(client.put(detail_route, json={"revision": laptop_result["revision"], "title": laptop_result["title"],
        "sections": {signature["id"]: "Reviewed correspondence address. [Unsigned advocate signature]"}}))
    updated = payload(client.put(detail_route, json={"revision": updated["revision"], "title": updated["title"],
        "sections": {}, "annexures": ids[::-1]}))
    assert client.post(endpoint + "/approve", json={"revision": updated["revision"], "reviewed": True}).status_code == 409
    assert client.get(endpoint + "/export/pdf?working=true").status_code == 409
    annexures = next(part for part in updated["details"]["sections"] if part["heading"] == "Supporting documents")
    updated = payload(client.post(detail_route + "/regenerate", json={"revision": updated["revision"], "section": annexures["id"]}))
    assert "| A1 | Service Job Sheet.docx |" in updated["body"]
    payload(client.post(endpoint + "/approve", json={"revision": updated["revision"], "reviewed": True}))
    results["laptop_approved"], _, _ = exported(client, endpoint + "/export", directory, "laptop-approved")
    diagnostic = "Technical Diagnostic Report.pdf"
    file(client, laptop, diagnostic, (FIXTURES / diagnostic).read_bytes())
    reread = payload(client.get(detail_route))
    stale = [section["heading"] for section in reread["stale_sections"]]
    assert {"Chronology", "Material facts", "Obligation and alleged breach"} <= set(stale)
    assert signature["heading"] not in stale and reread["review"]
    assert "Reviewed correspondence address" in reread["body"]
    assert client.get(endpoint + "/export/pdf").status_code == 409
    assert client.post(endpoint + "/approve", json={"revision": reread["revision"], "reviewed": True}).status_code == 409
    results["laptop_approved"]["flagged_after_diagnostic"] = stale
    results["comparison"] = baseline(bodies)
    return results


def baseline(bodies):
    before = QA / "baseline_advocate_studio.py"
    original = None
    if before.exists():
        spec = importlib.util.spec_from_file_location("backend.app.drafting._baseline", before)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        original = module.instructions_for
    checks = {"notice": (RENTAL, ("Rohan Sharma", "Amit Patil", "15 days of receipt", "1 July 2025", "₹45,000")),
              "consumer_complaint": (CONSUMER, ("Priya Deshmukh", "BrightHome Electronics", "AquaPure Appliances Pvt. Ltd.", "₹58,000",
                                      "District Consumer Commission", "Section 69", "5 September 2026"))}
    result = {"original_distinct_outlines": len({template.sections for template in LEGACY_ADVOCATE_REGISTRY.values()}),
              "current_distinct_outlines": len(ADVOCATE_REGISTRY), "samples": {}}
    for key, (instruction, expected) in checks.items():
        current = bodies[key]["body"]
        assert all(term in current for term in expected), (key, [term for term in expected if term not in current])
        result["samples"][key] = {"expected_content": len(expected), "current_matches": sum(term in current for term in expected),
                                   "old_extraction_fields": original(instruction) if original else None}
    return result


def citizen_samples(client, directory):
    register(client, "citizen", "drafting-citizen")
    login(client, "citizen", "drafting-citizen")
    endpoints = {}
    for kind, account in {"consumer": (FIXTURES / "laptop-account.txt").read_text(encoding="utf-8"), "rental": RENTAL_ACCOUNT}.items():
        case = payload(client.post("/api/assistant/preparation", json={"request_id": str(uuid4()), "description": account,
                       "location": "Pune"}), 201)
        endpoints[kind] = f"/api/cases/{case['id']}/draft-workspace"
    reports = {}
    cases = [(key, "en") for key in REGISTRY] + [("complaint_email", "hi"), ("complaint_email", "mr")]
    for key, language in cases:
        template = REGISTRY[key]
        endpoint = endpoints[template.categories[0]]
        inputs = {"template": key}
        if key == "report":
            inputs["sections"] = list(REPORT_SECTIONS)
        if key == "complaint_email":
            inputs["fields"] = {"language": language, "sender": "Anaya Fictional", "recipient": "Fictional support team"}
        result = payload(client.post(endpoint, json=inputs), 201)
        route = f"{endpoint}/{result['id']}"
        assert result["sections"] and (key == "report" or set(template.sections) <= {item["title"] for item in result["sections"]})
        assert client.get(route + "/export/pdf").status_code == 409
        payload(client.put(route + "/approve", json={"revision": result["revision"], "reviewed": True}))
        name = key if language == "en" else key + "-" + language
        reports[name], pdf_text, word_text = exported(client, route + "/export", directory, "citizen-" + name)
        if language != "en":
            assert "65,000" in pdf_text and "65,000" in word_text and "Anaya Fictional" in word_text
            assert "धन्यवाद" in word_text
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=QA / "template-samples")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output, prefix="sandbox-") as temp:
        root = Path(temp)
        settings = Settings(environment="test", jwt_secret="fictional-drafting-evaluation-only-2026", database_path=root / "cases.sqlite3",
                            private_storage_path=root / "uploads")
        with TestClient(create_app(settings), headers={"X-LegalCase-Request": "1"}) as client:
            results = {"advocate": advocate_samples(client, args.output), "citizen": citizen_samples(client, args.output)}
    (args.output / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Generated and inspected {len(ADVOCATE_REGISTRY)} advocate and {len(REGISTRY)} citizen template types, with additional localized and case-linked exports.")


if __name__ == "__main__":
    main()

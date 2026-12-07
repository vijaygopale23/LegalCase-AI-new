from fastapi.testclient import TestClient

from backend.app.config import ROOT
from backend.app.intelligence.provider import GenerationUnavailable
from backend.app.main import create_app
from backend.tests.test_documents import image, upload
from backend.tests.test_foundation import HEADER
from backend.tests.test_preparation import LAPTOP, citizen, prepare

INVOICE = """Fictional purchase invoice
Seller: Sample Electronics
Invoice number: SYN-123
Purchase date: 10 September 2026
Product: Example laptop A1
Total INR 65,000
Warranty: 12-month limited warranty
"""
JOB = """Fictional service centre job sheet
Service visit date: 4 October 2026
Customer: Example Citizen
Reported fault: The device shuts down unexpectedly.
No visible external impact damage was recorded at intake.
Status: Awaiting diagnosis
"""
EMAIL = """From: Demo Warranty Provider
Subject: Warranty decision
Warranty service not approved because we suspect physical damage.
Request the diagnostic report from the service centre.
"""
TERMS = """Fictional warranty terms
Coverage: The limited warranty covers specified component defects for 12 months.
Exclusions: Accidental damage is excluded.
"""
PREP = "/preparation/workspace"
DOCS = "/document-intelligence"


def checklist(data):
    return {item["key"]: item for item in data["checklist"]}


def rec(client, path, name, text):
    response = upload(client, path, name, text.encode("utf-8"))
    assert response.status_code == 201, response.text
    return response.json()["id"]


def respond(client, path, key, action, answer="", previous=None):
    response = client.put(path + "/preparation/answers/" + key, json={"action": action, "answer": answer, "previous": previous})
    assert response.status_code == 200, response.text
    return response.json()


def test_consumer_questions_preference_correction_and_content_checklist(client):
    citizen(client)
    path = prepare(client, LAPTOP.rsplit(" I want", 1)[0], location="Pune")
    result = client.get(path + PREP).json()
    assert result["question"]["key"] == "prep_warranty"
    assert result["question"]["options"] == ["Yes", "No", "Not sure"]
    assert "agreement" not in checklist(result) and "expenses" not in checklist(result)
    result = respond(client, path, "prep_warranty", "answer", "No")
    assert result["question"]["key"] == "prep_diagnosis"
    result = respond(client, path, "prep_diagnosis", "answer", "Both")
    assert "you said you have" in checklist(result)["diagnosis"]["instruction"]
    assert checklist(result)["diagnosis"]["status"] == "missing"
    assert result["question"]["key"] == "prep_resolution"
    result = respond(client, path, "prep_resolution", "answer", "Other")
    assert result["question"]["key"] == "prep_resolution_details"
    result = respond(client, path, "prep_resolution_details", "skip")
    assert result["question"] is None and "prep_resolution_details" in result["skipped"]
    assert client.delete(path + "/preparation/skips").json()["question"]["key"] == "prep_resolution_details"
    respond(client, path, "prep_resolution", "correct", "Full refund", "Other")
    assert client.get(path + "/preparation").json()["outcome"] == "Full refund"

    rec(client, path, "purchase-invoice.txt", "Unrelated directions for cooking a meal.")
    rec(client, path, "phone-invoice.txt", INVOICE.replace("laptop", "phone"))
    assert checklist(client.get(path + PREP).json())["invoice"]["status"] == "missing"
    invoice = rec(client, path, "scan-4.txt", INVOICE)
    complete = client.get(path + PREP).json()
    matched = checklist(complete)["invoice"]
    assert matched["status"] == "available" and matched["sources"][0]["document_id"] == invoice
    assert complete["complete"] == 1
    reading = next(item for item in client.get(path + DOCS).json()["documents"] if item["id"] == invoice)
    assert client.put(path + "/documents/" + invoice + "/reading-review", json={
        "revision": reading["revision"], "state": "needs_review", "note": "Check the total on the original.",
    }).status_code == 200
    assert checklist(client.get(path + PREP).json())["invoice"]["status"] == "needs_review"
    assert "purchase invoice" not in client.get(path + "/preparation").json()["next_action"]["detail"]
    assert client.delete(path + "/documents/" + invoice).status_code == 204
    assert checklist(client.get(path + PREP).json())["invoice"]["status"] == "missing"


def test_document_types_passages_cross_document_discrepancy_and_review(client):
    citizen(client)
    path = prepare(client, LAPTOP)
    ids = {name: rec(client, path, name + ".txt", text)
           for name, text in {"purchase": INVOICE, "comparison": INVOICE.replace("65,000", "60,000"),
                              "inspection": JOB, "response": EMAIL, "policy": TERMS}.items()}
    result = client.get(path + DOCS).json()
    files = {item["id"]: item for item in result["documents"]}
    invoice = files[ids["purchase"]]
    values = {item["key"]: item for item in invoice["reading"]["findings"]}
    assert invoice["reading"]["kind"] == "invoice"
    assert values["purchase_amount"]["value"] == "INR 65,000"
    assert values["purchase_date"]["value"] == "10 September 2026"
    assert values["seller"]["value"] == "Sample Electronics"
    assert values["reference"]["value"] == "SYN-123"
    assert "Complete manufacturer’s warranty terms" in invoice["reading"]["missing"]
    for key in ("purchase_date", "purchase_amount", "reference"):
        source = values[key]["source"]
        detail = client.get(path + "/documents/" + invoice["id"]).json()
        passage = next(item for item in detail["passages"] if item["id"] == source["passage_id"])
        assert source["quote"] in passage["text"]
    assert files[ids["inspection"]]["reading"]["kind"] == "job"
    assert files[ids["response"]]["reading"]["kind"] == "decision"
    assert files[ids["policy"]]["reading"]["kind"] == "warranty"
    assert checklist(result)["warranty"]["status"] == "available"
    assert any(item["state"] == "uncertain" and len(item["sources"]) == 2 for item in result["findings"])
    assert any(item["state"] == "potential_conflict" and "same invoice" in item["label"] for item in result["findings"])
    assert any(item["state"] == "uncertain" for item in client.get(path + "/preparation").json()["document_findings"])
    target = path + "/documents/" + invoice["id"] + "/reading-review"
    payload = {"revision": invoice["revision"], "state": "reviewed", "note": "Checked the recorded total."}
    assert client.put(target, json=payload | {"revision": "old"}).status_code == 409
    assert client.put(target, json=payload).status_code == 200
    assert next(item for item in client.get(path + DOCS).json()["documents"] if item["id"] == invoice["id"])["review"] == "reviewed"
    assert client.delete(path + "/documents/" + ids["response"]).status_code == 204
    assert all(item["state"] != "uncertain" for item in client.get(path + "/preparation").json()["document_findings"])
    citizen(client, "other-reader")
    assert client.get(path + DOCS).status_code == 404
    assert client.get(path + "/documents/" + invoice["id"] + "/download").status_code == 404
    assert client.put(target, json=payload).status_code == 404


def test_rental_question_and_saved_analysis_survive_restart(settings):
    with TestClient(create_app(settings), headers=HEADER) as client:
        citizen(client)
        path = prepare(client, "I rented a flat in Pune and my landlord is holding the security deposit.", outcome="Return the deposit")
        result = client.get(path + PREP).json()
        assert result["question"]["key"] == "prep_agreement"
        assert "invoice" not in checklist(result) and "repairs" not in checklist(result)
        folder = ROOT / "examples/pune-rental"
        agreement = rec(client, path, "lease.txt", (folder / "rental-agreement.txt").read_text(encoding="utf8"))
        assert checklist(client.get(path + PREP).json())["agreement"]["status"] == "available"
        first = client.get(path + PREP).json()["question"]
        assert first["key"] == "prep_deposit" and first["control"] == "amount"
        respond(client, path, "prep_deposit", "answer", "30000")
        assert any(item["label"] == "Security deposit" for item in client.get(path + "/preparation").json()["facts"])
        catalog = client.get(path + DOCS).json()
        reading = next(item["reading"] for item in catalog["documents"] if item["id"] == agreement)
        assert {item["key"] for item in reading["findings"]} >= {"parties", "address", "term", "deposit_amount", "refund"}
        assert "does not establish actual payment" in reading["limits"]
        cookie = client.cookies.get("legalcase_session")
    with TestClient(create_app(settings), headers=HEADER) as client:
        client.cookies.set("legalcase_session", cookie, path="/api")
        assert client.get(path + PREP).json()["answers"][0]["answer"] == "30000"
        assert client.get(path + DOCS).json() == catalog


def test_private_ocr_retry_and_gemini_fallback(client, tmp_path):
    citizen(client)
    path = prepare(client, LAPTOP)
    client.app.state.settings = client.app.state.settings.model_copy(update={"tesseract_path": str(tmp_path / "unavailable")})
    response = upload(client, path, "device.png", image("PNG"))
    assert response.status_code == 201 and response.json()["status"] == "unavailable"
    target = path + "/documents/" + response.json()["id"]
    assert client.post(target + "/extract").json()["status"] == "unavailable"
    passport = client.get(path + DOCS).json()["documents"][0]
    assert passport["extraction"] == "unavailable" and passport["warnings"]
    assert passport["reading"]["matches"] == []
    file = ROOT / "examples/pune-rental/rental-agreement.txt"
    result = upload(client, path, file.name, file.read_bytes())
    document = path + "/documents/" + result.json()["id"]

    class Offline:
        model = "fixture-timeout"

        def generate(self, *args):
            raise GenerationUnavailable("Gemini timed out.")

    client.app.state.gemini = Offline()
    result = client.post(document + "/decode", json={"use_gemini": True}).json()
    assert result["mode"] == "local" and "Gemini timed out" in result["notice"]
    assert next(item for item in client.get(path + DOCS).json()["documents"] if item["id"] == document.rsplit("/", 1)[1])["reading"]["kind"] == "agreement"

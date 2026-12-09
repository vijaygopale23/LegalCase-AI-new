from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.config import ROOT
from backend.app.intelligence.provider import GenerationUnavailable
from backend.app.main import create_app
from backend.app.models.intelligence import CasePreparation
from backend.tests.test_documents import upload
from backend.tests.test_foundation import HEADER, login, register

LAPTOP = (
    "I purchased a laptop for ₹65,000 on 10 September 2026 from an electronics shop in Pune. "
    "It had a 12-month limited warranty. After 18 days, it started shutting down unexpectedly and having charging problems. "
    "I visited the authorized service centre twice, but the issue was not resolved. "
    "The company has not approved free warranty service because it suspects physical damage. "
    "The initial job sheet does not record visible external impact damage. I want a replacement laptop or refund."
)


def prepare(client, description, **fields):
    payload = {"request_id": str(uuid4()), "description": description, **fields}
    response = client.post("/api/assistant/preparation", json=payload)
    assert response.status_code == 201, response.text
    assert client.post("/api/assistant/preparation", json=payload).json()["id"] == response.json()["id"]
    assert client.post("/api/assistant/preparation", json=payload | {"description": "A different fictional case"}).status_code == 409
    return "/api/cases/" + response.json()["id"]


def citizen(client, name="reader"):
    register(client, "citizen", name)
    login(client, "citizen", name)


def test_intake_preview_is_private_and_read_only_and_title_is_persisted(client):
    route = "/api/assistant/preparation"
    payload = {"request_id": str(uuid4()), "description": LAPTOP, "location": "Pune"}
    assert client.post(route + "/preview", json=payload).status_code == 401
    citizen(client)
    preview = client.post(route + "/preview", json=payload)
    assert preview.status_code == 200
    assert preview.json()["category"] == "Consumer"
    assert "laptop" in preview.json()["title"]
    assert {item["label"]: item["value"] for item in preview.json()["facts"]}["Purchase amount"] == "₹65,000"
    assert client.get(route).json() == []
    customized = payload | {"title": "My warranty correspondence"}
    result = client.post(route, json=customized)
    assert result.status_code == 201
    data = result.json()
    assert data["title"] == customized["title"]
    assert data["records_available"] == 0 < data["records_required"]
    assert client.post(route, json=customized).json()["id"] == data["id"]
    assert client.get(f"/api/cases/{data['id']}/preparation").json()["title"] == customized["title"]


def test_rental_overview_keeps_rent_and_deposit_distinct(client):
    citizen(client)
    path = prepare(client, "I paid a rental security deposit of INR 30,000 and returned the keys in Pune.")
    agreement = b"Rental agreement\nMonthly rent: INR 18,000.\nSecurity deposit: INR 30,000."
    assert upload(client, path, "agreement.txt", agreement).status_code == 201
    data = client.get(path + "/preparation").json()
    facts = {item["label"]: item for item in data["facts"]}
    assert "18,000" in facts["Monthly rent"]["value"]
    assert "30,000" in facts["Security deposit"]["value"]
    assert facts["Monthly rent"]["source"]["locator"] == "Line 2"


def test_citizen_language_save_only_updates_the_selected_preference(client):
    route = "/api/account/profile"
    assert client.put(route + "/language", json={"language": "mr"}).status_code == 401
    citizen(client)
    profile = client.get(route).json()
    save = client.put(route, json={"name": profile["account"]["name"], "email": profile["account"]["email"],
                                  "location": "Pune", "phone": "0253 1234567", "language": "en"})
    assert save.status_code == 200
    assert client.put(route + "/language", json={"language": "invalid"}).status_code == 422
    selected = client.put(route + "/language", json={"language": "mr"})
    assert selected.status_code == 200
    assert selected.json()["language"] == "mr"
    assert selected.json()["location"] == "Pune"
    assert selected.json()["phone"] == "0253 1234567"


def test_laptop_intake_summary_evidence_updates_and_archive(client):
    citizen(client)
    path = prepare(client, LAPTOP)
    assert len(client.get("/api/assistant/preparation").json()) == 1
    value = client.get(path + "/preparation").json()
    assert value["title"] == "Defective laptop and disputed warranty service"
    assert (value["category"], value["location"], value["stage"]) == ("Consumer", "Pune, Maharashtra", "Gather evidence")
    assert [item["value"] for item in value["facts"]] == ["₹65,000", "12 months, subject to terms", "18 days", "2"]
    dates = {item["label"]: item for item in value["events"]}
    assert dates["Purchase"]["value"] == "10 September 2026"
    assert any(event["state"] == "estimated" and event["value"] == "28 September 2026" for event in dates.values())
    assert dates["Warranty service not approved"]["value"] == "Unknown"
    assert value["outcome"] == "A replacement laptop or refund"
    assert len(value["parties"]) == 4
    assert "shutdowns and charging problems" in value["summary"] and LAPTOP not in value["summary"]
    assert "does not cover" in value["notice"]
    assert "diagnostic report" in value["next_action"]["detail"]
    assert client.get(path + "/intelligence").json()["next_question"]["key"] in (
        "invoice", "warranty_terms", "diagnosis", "decision",
    )

    result = upload(client, path, "invoice.txt", b"Fictional purchase invoice for a laptop.")
    assert result.status_code == 201
    refreshed = client.get(path + "/preparation").json()
    assert refreshed["evidence"][0]["document_id"] == result.json()["id"]
    assert "purchase invoice" not in refreshed["next_action"]["detail"]
    assert client.patch(path, json={"status": "closed"}).status_code == 200
    assert client.get("/api/assistant/preparation").json()[0]["stage"] == "Archived"
    assert client.patch(path, json={"status": "open"}).status_code == 200
    assert client.get("/api/assistant/preparation").json()[0]["stage"] == "Gather evidence"
    citizen(client, "unrelated")
    assert client.get(path + "/preparation").status_code == 404
    assert client.get(path + "/documents/" + result.json()["id"]).status_code == 404


def test_preparation_rental_inputs_persist_across_restart(settings):
    with TestClient(create_app(settings), headers=HEADER) as client:
        citizen(client)
        path = prepare(client, "I paid a ₹30,000 security deposit for my rental flat. The landlord withheld the deposit after I returned the keys.",
                       location="Pune", outcome="Return the deposit")
        for name, kind in (("payment-receipt.txt", "payment"), ("key-log.txt", "handover")):
            data = (ROOT / "examples/pune-rental" / name).read_bytes()
            assert upload(client, path, name, data, kind).status_code == 201
        value = client.get(path + "/preparation").json()
        assert value["category"] == "Housing & property"
        assert any(item["label"] == "Security deposit" and item["value"] == "₹30,000" for item in value["facts"])
        assert all("Warranty" not in item["label"] for item in value["facts"])
        assert value["outcome"] == "Return the deposit"
        assert value["location"] == "Pune, Maharashtra"
        assert len(value["evidence"]) == 2
        with Session(client.app.state.engine) as db:
            row = db.get(CasePreparation, path.rsplit("/", 1)[1])
            assert row.snapshot["summary"] == value["summary"]
        cookie = client.cookies.get("legalcase_session")
    with TestClient(create_app(settings), headers=HEADER) as client:
        client.cookies.set("legalcase_session", cookie, path="/api")
        assert client.get(path + "/preparation").json() == value
        assert client.patch(path, json={
            "description": "Pune rental dispute. I paid a deposit of ₹30,000, and the landlord withheld an unconfirmed amount.",
        }).status_code == 200
        changed = client.get(path + "/preparation").json()
        assert next(item for item in changed["facts"] if item["label"] == "Amount withheld")["value"] == "Unknown"


def test_preparation_cloud_consent_grounding_and_fallback(client):
    citizen(client)
    path = prepare(client, LAPTOP)
    assert upload(client, path, "private.txt", b"PRIVATE_SYNTHETIC_MARKER").status_code == 201
    calls = []

    class Provider:
        def generate(self, prompt, data, schema):
            calls.append(data)
            assert "PRIVATE_SYNTHETIC_MARKER" not in str(data)
            if len(calls) == 1:
                raise GenerationUnavailable("Gemini timed out.")
            return schema(source_indices=[0])

    client.app.state.gemini = Provider()
    target = path + "/preparation/assist"
    assert client.post(target, json={"fictional_for_gemini": False}).json()["mode"] == "local"
    assert not calls
    result = client.post(target, json={"fictional_for_gemini": True}).json()
    assert result["mode"] == "fallback" and "Gemini timed out" in result["notice"]
    assert result["summary"] == client.get(path + "/preparation").json()["summary"]
    result = client.post(target, json={"fictional_for_gemini": True}).json()
    assert result["mode"] == "gemini" and result["highlights"][0]["quote"] in LAPTOP
    assert client.get(path + "/preparation").json()["highlights"] == result["highlights"]
    assert upload(client, path, "contact.txt", b"New fictional record").status_code == 201
    assert client.get(path + "/preparation").json()["mode"] == "local"

from pathlib import Path
import os
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.app.documents.professional import classify, judgment
from backend.app.main import create_app
from backend.tests.test_collaboration import accounts
from backend.tests.test_documents import upload
from backend.tests.test_foundation import HEADER, login, register

AGREEMENT = """Fictional Pune Rental Agreement
Landlord: Example Owner
Tenant: Example Occupant
Executed on 1 March 2026 for twelve months.
The tenant shall pay a security deposit of INR 30,000.
The deposit may be withheld for reasonable repairs after inspection.
Either party may terminate by giving 30 days' notice.
Disputes shall be referred to arbitration.
"""
PAYMENT = "Fictional deposit receipt\nThe tenant paid a security deposit of INR 30,000 on 1 March 2026.\nTransaction ID: SYN-111"
NOTICE = """Fictional legal notice
From: Example Owner
To: Example Occupant
Date: 5 April 2026
The owner alleges breach of the rental agreement.
Please reply within seven days and pay the outstanding amount.
We may initiate proceedings if the demand remains outstanding.
"""
ORDER = """IN THE DISTRICT COURT
CIVIL SUIT No. 18/2026
ORDER
The hearing is adjourned. List the matter for next hearing on 20 June 2026.
Dated: 05 June 2026
"""


def payload(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def create(connection, **values):
    case = payload(connection.post("/api/advocate/cases", json={"request_id": str(uuid4()), **values}), 201)
    return "/api/cases/" + case["id"]


def file(client, path, name, text, kind="other"):
    return payload(upload(client, path, name, text if isinstance(text, bytes) else text.encode(), kind), 201)


def test_independent_intake_comparison_review_lock_and_restart(settings):
    with TestClient(create_app(settings), headers=HEADER) as client:
        register(client, "advocate", "analyst")
        login(client, "advocate", "analyst")
        path = create(client, mode="dispute", description="The Pune landlord retained the security deposit after the tenant returned the keys.",
                      client="Example Occupant", location="Pune", objective="Review the basis for the deductions")
        initial = payload(client.get(path + "/professional"))
        assert not initial["shared"] and initial["client"] == "Example Occupant"
        agreement = file(client, path, "misleading-name.txt", AGREEMENT)
        result = payload(client.get(path + "/professional"))
        assert result["files"][0]["kind"] == "agreement"
        assert {"Termination and notice", "Dispute resolution", "Terms to clarify"} <= {item["group"] for item in result["findings"]}
        target = next(item for item in result["findings"] if item["source"]["document_id"] == agreement["id"]
                      and item["group"] == "Payments and financial duties" and "INR 30,000" in item["value"])
        review_url = path + "/professional/reviews/" + target["key"]
        body = {"basis": target["basis"], "state": "corrected", "rationale": "Check the signed payment schedule.",
                "correction": "Confirm payment using the bank receipt."}
        result = payload(client.put(review_url, json=body))
        assert next(item for item in result["findings"] if item["key"] == target["key"])["review"]["state"] == "corrected"
        file(client, path, "unrelated.txt", "Notes from a separate unrelated meeting.")
        stable = next(item for item in payload(client.get(path + "/professional"))["findings"] if item["key"] == target["key"])
        assert not stable["review"]["reconsider"]
        receipt = file(client, path, "receipt.txt", PAYMENT, "payment")
        file(client, path, "named-agreement.txt", NOTICE)
        result = payload(client.get(path + "/professional"))
        assert any(item["title"] == "Contractual deposit and recorded payment" for item in result["comparisons"])
        examined = next(item for item in result["findings"] if item["key"] == target["key"])
        assert examined["review"]["reconsider"] and examined["review"]["rationale"] == body["rationale"]
        assert examined["source"]["passage_id"] and examined["source"]["quote"] in AGREEMENT
        assert any(item["kind"] == "notice" for item in result["files"])
        assert any(item["group"] == "Demands and requested response" and "seven days" in item["value"] for item in result["findings"])
        assert result["changes"] and client.put(review_url, json=body).status_code == 409
        assert file(client, path, "order.txt", ORDER)["id"]
        assert payload(client.get(path + "/professional"))["procedural_position"] == "Pending proceeding recorded"
        final = payload(client.get("/api/advocate/workspace"))
        assert any(item["client"] == "Example Occupant" for item in final["cases"]) and final["evidence"]
        assert client.delete(path + "/documents/" + receipt["id"]).status_code == 204
        assert not any(row["title"] == "Contractual deposit and recorded payment"
                       for row in payload(client.get(path + "/professional"))["comparisons"])
    with TestClient(create_app(settings), headers=HEADER) as client:
        login(client, "advocate", "analyst")
        current = payload(client.get(path + "/professional"))
        assert next(row for row in current["findings"] if row["key"] == target["key"])["review"]["correction"] == body["correction"]


def test_scope_blocks_private_documents_and_new_analysis(client):
    accounts(client)
    case = payload(client.post("/api/cases", json={"title": "Test shared matter", "category": "Civil", "description": "REDACTED PRIVATE DESCRIPTION"}), 201)
    path = "/api/cases/" + case["id"]
    shared = file(client, path, "visible.txt", AGREEMENT)
    private = file(client, path, "private.txt", "INVOICE\nPrivate unique lines INR 12345678")
    invitation = payload(client.post(path + "/sharing", json={"email": "lawyer@example.com", "consent": True,
        "purpose": "Inspect agreement", "document_ids": [shared["id"]], "evidence_analysis": False}), 201)
    assert client.get(path + "/professional").status_code == 403
    login(client, "advocate", "lawyer")
    assert client.get(path + "/professional").status_code == 404
    decision = "/api/sharing/inbox/" + invitation["id"] + "/decision"
    payload(client.post(decision, json={"decision": "accept"}))
    value = payload(client.get(path + "/professional"))
    assert [item["id"] for item in value["files"]] == [shared["id"]]
    assert not value["findings"] and "12345678" not in str(value) and "REDACTED" not in str(value)
    assert client.get(path + "/documents/" + private["id"]).status_code == 404
    assert client.delete(path).status_code == 403
    assert client.delete(path + "/documents/" + shared["id"]).status_code == 403


def test_consolidated_caption_and_appellate_disposition():
    caption = "\n".join([
        "IN THE SUPREME COURT OF INDIA", "CIVIL APPELLATE JURISDICTION",
        "CIVIL APPEAL NO. 1200 OF 2020", "Example Products Ltd.", "\ufffdAppellant",
        "Versus", "Example Consumer", "\ufffdRespondent",
        "WITH", "CIVIL APPEAL NO. 1201 OF 2020", "Example Products Ltd.", "\ufffdAppellant",
        "Versus", "Another Consumer", "\ufffdRespondent", "REPORTABLE",
        "J U D G M E N T", "1. The appellant submitted that the earlier award should be reduced.",
    ])
    result = ("2. We also reject the submission that the earlier award lacked a basis.\n"
              "3. The Civil Appeals are accordingly dismissed, and the Final Judgment and Order dated "
              "1 January 2020 passed by the National Commission is affirmed.")
    pages = [SimpleNamespace(id=f"p{i}", position=i, kind="page", method="text", text=body)
             for i, body in enumerate((caption, result), 1)]
    assert classify(caption.splitlines()) == "judgment"
    findings = judgment(SimpleNamespace(id="synthetic", original_name="fictional.pdf", sha256=""), pages, "judgment")
    assert {row.value for row in findings if row.label == "Case number"} == {
        "CIVIL APPEAL NO. 1200 OF 2020", "CIVIL APPEAL NO. 1201 OF 2020",
    }
    assert any(row.group == "Parties and roles" and row.value == "Another Consumer" for row in findings)
    assert any(row.group == "Court reasoning" and row.source.locator.endswith("Paragraph 2") for row in findings)
    disposition = next(row for row in findings if row.label == "Final disposition")
    assert disposition.source.locator.endswith("Paragraph 3") and "is affirmed" in disposition.value


def test_official_supreme_court_document_analysis(client):
    source = os.environ.get("LEGALCASE_TEST_PUBLIC_JUDGMENT")
    if not source:
        pytest.skip("Set LEGALCASE_TEST_PUBLIC_JUDGMENT to the official public PDF to run this integration test.")
    register(client, "advocate", "researcher")
    login(client, "advocate", "researcher")
    path = create(client, mode="documents")
    file(client, path, "misc.pdf", Path(source).read_bytes())
    value = payload(client.post(path + "/professional/identify"))
    assert "Afreen Fatima Zaidi" in value["title"] and value["procedural_position"] == "Decided proceeding recorded"
    by_group = {name: [item for item in value["findings"] if item["group"] == name]
                for name in ("Identification", "Party submissions", "Procedural history", "Court reasoning",
                             "Operative result", "Financial relief", "Judicial observations")}
    assert all(by_group.values())
    assert any(item["value"] == "2024 INSC 328" for item in by_group["Identification"])
    outcome = next(item for item in by_group["Operative result"] if item["label"] == "Final disposition")
    assert outcome["source"]["url"].endswith("#page=14") and "Paragraph 20" in outcome["source"]["locator"]
    assert "allow the present appeal" in outcome["value"]
    assert {"Rs. 60,550", "Rs. 10,000", "Rs. 5,000"} <= {item["value"] for item in by_group["Financial relief"]}
    assert not any(item["label"] == "Operative monetary direction" for item in by_group["Financial relief"])

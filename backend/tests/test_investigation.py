from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.config import ROOT
from backend.app.intelligence.investigation import service
from backend.app.intelligence.provider import GenerationUnavailable
from backend.app.main import create_app
from backend.app.models.investigation import InvestigationFinding
from backend.tests.test_citizen_readiness import EMAIL, INVOICE, JOB, rec
from backend.tests.test_documents import upload
from backend.tests.test_foundation import HEADER
from backend.tests.test_preparation import citizen, prepare
from evaluation.fixtures import DOCUMENTS, RENTAL_ACCOUNT, WARRANTY_ACCOUNT, generate

LAPTOP = ("I bought a laptop for INR 65,000 on 10 September 2026, and it developed charging problems within 18 days. "
          "It had a 12-month warranty. I bought a laptop for INR 65,000 on 10 September 2026. "
          "The company has not approved free warranty service because it suspects physical damage. I want a replacement.")
TAB = "/investigation"


def evidence(client, path):
    result = client.get(path + TAB)
    assert result.status_code == 200, result.text
    return result.json()


def claim(result, event, attribute, party="Citizen"):
    return next(item for item in result["findings"] if item["claim"]["atom"]["event"] == event
                and item["claim"]["atom"]["attribute"] == attribute and item["claim"]["atom"]["party"] == party)


def test_order_payment_and_later_events_have_distinct_dates(client):
    citizen(client)
    path = prepare(client, "I paid INR 25,000 for furniture on 5 November 2026. The delivery deadline was 20 November 2026. "
                           "On 24 November 2026 I requested a refund. On 27 November 2026 the seller acknowledged the refund request.")
    assert client.get(path).json()["title"] == "Order delivery and refund dispute"
    result = evidence(client, path)
    for event, date in (("purchase", "2026-11-05"), ("delivery_due", "2026-11-20"),
                        ("refund_request", "2026-11-24"), ("acknowledgement", "2026-11-27")):
        assert claim(result, event, "date")["claim"]["atom"]["normalized"] == date
    assert claim(result, "purchase", "amount")["claim"]["atom"]["normalized"] == "INR 25000.00"


def test_laptop_claims_support_discrepancy_and_actual_dates(client):
    citizen(client)
    path = prepare(client, LAPTOP)
    local = evidence(client, path)
    assert claim(local, "purchase", "amount")["status"] == "unverified"
    assert claim(local, "purchase", "occurred")
    assert claim(local, "purchase", "date")["claim"]["atom"]["normalized"] == "2026-09-10"
    assert len([item for item in local["findings"] if item["claim"]["atom"]["party"] == "Citizen"
                and item["claim"]["atom"]["event"] == "purchase" and item["claim"]["atom"]["attribute"] == "amount"]) == 1
    assert claim(local, "defect", "onset")["claim"]["atom"]["value"] == "within 18 days"
    invoice = rec(client, path, "invoice.txt", INVOICE)
    job = rec(client, path, "job-sheet.txt", JOB)
    email = rec(client, path, "manufacturer-email.txt", EMAIL)
    value = evidence(client, path)
    amount = claim(value, "purchase", "amount")
    assert amount["status"] == "supported"
    source = amount["supports"][0]["sources"][0]
    assert source["document_id"] == invoice
    passages = {row["id"]: row["text"] for row in client.get(path + "/documents/" + invoice).json()["passages"]}
    assert source["quote"] in passages[source["passage_id"]]
    assert claim(value, "purchase", "warranty")["status"] == "supported"
    assert claim(value, "defect", "onset")["status"] == "partially_supported"
    assert claim(value, "inspection", "damage", "Company")["status"] == "unverified"
    assert claim(value, "denial", "coverage")["status"] == "needs_clarification"
    dispute = next(row for row in value["discrepancies"] if row["kind"] == "unresolved_discrepancy")
    assert {dispute[side]["sources"][0]["document_id"] for side in ("first", "second")} == {job, email}
    assert not any(row["kind"] == "direct_conflict" for row in value["discrepancies"])
    assert any(item["date"] == "10 September 2026" for item in value["timeline"])
    assert any(item["date"] == "By 28 September 2026" and item["status"] == "approximate" for item in value["timeline"])
    assert any(item["date"] == "4 October 2026" and item["status"] == "document-supported" for item in value["timeline"])
    assert any(item["title"] == "Warranty decision" and item["status"] == "unknown" for item in value["timeline"])
    assert any(gap["title"] == "Applicable warranty terms" for gap in value["gaps"])
    assert any("internal damage" in gap["could_be_questioned"] for gap in value["gaps"])
    priorities = [gap["priority"] for gap in value["gaps"]]
    assert priorities == sorted(priorities)
    assert value["counts"]["supported"] >= 2 and sum(value["counts"].values()) == len(value["findings"])
    assert all(item["claim"]["sources"] and all(source["quote"] for source in item["claim"]["sources"]) for item in value["findings"])


def test_address_qualified_handover_conflicts_but_move_out_stays_separate(client):
    citizen(client)
    path = prepare(client, RENTAL_ACCOUNT)
    for name in ("Rental Agreement.txt", "Deposit Receipt.txt", "Landlord Message.txt", "Key Receipt.txt"):
        rec(client, path, name, DOCUMENTS[name][2])
    result = evidence(client, path)
    differences = [row for row in result["discrepancies"] if row["kind"] == "direct_conflict"]
    assert len(differences) == 1
    difference = differences[0]
    assert {difference[side]["statement"].split(": ")[-1] for side in ("first", "second")} == {
        "30 June 2026", "10 July 2026"}
    assert any(row["date"] == "26 June 2026" and row["title"] == "Move-out" for row in result["timeline"])
    assert not {"Proof of deposit payment", "Agreed refund conditions"} & {row["title"] for row in result["gaps"]}
    assert any(row["claim"]["atom"]["attribute"] == "refund_terms" for row in result["findings"])


def test_diagnostic_qualification_updates_existing_damage_review(client, tmp_path):
    citizen(client)
    path = prepare(client, WARRANTY_ACCOUNT)
    generate(tmp_path)
    for name in ("Purchase Invoice.pdf", "Service Job Sheet.docx", "Email Conversation.txt"):
        response = upload(client, path, name, (tmp_path / name).read_bytes())
        assert response.status_code == 201, response.text
    initial = evidence(client, path)
    assert not any(row["date"] == "21 October 2026" and "visit" in row["title"].lower() for row in initial["timeline"])
    overview = client.get(path + "/preparation").json()
    assert any(row["label"] == "Service centre visits" and row["value"] == "2" for row in overview["facts"])
    alleged = next(row for row in initial["findings"] if row["claim"]["atom"]["attribute"] == "damage"
                   and any(source["document_id"] for source in row["claim"]["sources"]))
    assert not alleged["qualifying"]
    saved = client.put(path + TAB + "/reviews/" + alleged["claim"]["id"],
                       json={"revision": alleged["revision"], "note": "Reserve cause until technical review."})
    assert saved.status_code == 200, saved.text
    name = "Technical Diagnostic Report.pdf"
    response = upload(client, path, name, (tmp_path / name).read_bytes())
    assert response.status_code == 201, response.text
    technical = response.json()["id"]
    result = evidence(client, path)
    revised = next(row for row in result["findings"] if row["claim"]["id"] == alleged["claim"]["id"])
    assert revised["status"] == "unverified" and revised["review"] == "reconsider"
    assert revised["review_note"] == "Reserve cause until technical review."
    assert any(source["document_id"] == technical for item in revised["qualifying"] for source in item["sources"])
    assert any(row["claim"]["atom"]["attribute"] == "diagnostic_cause" for row in result["findings"])
    assert any(item["date"] == "4 November 2026" for item in result["timeline"])
    assert sum(row["title"] == "Physical damage allegation and technical examination" for row in result["discrepancies"]) == 1


def test_incremental_updates_saved_review_and_restart(settings, monkeypatch):
    with TestClient(create_app(settings), headers=HEADER) as client:
        citizen(client)
        path = prepare(client, LAPTOP)
        original = evidence(client, path)
        amount = claim(original, "purchase", "amount")
        warranty = claim(original, "purchase", "warranty")
        response = client.put(path + TAB + "/reviews/" + amount["claim"]["id"], json={
            "revision": amount["revision"], "note": "Check the invoice total.",
        })
        assert response.status_code == 200
        assert claim(response.json(), "purchase", "amount")["review"] == "reviewed"
        original_verify = service.verify
        processed = []

        def count(row, candidates, directory):
            processed.append(row.id)
            return original_verify(row, candidates, directory)

        monkeypatch.setattr(service, "verify", count)
        evidence(client, path)
        assert processed == []
        rec(client, path, "unrelated.txt", "Unrelated cooking instructions. Add flour.")
        evidence(client, path)
        assert processed == []
        invoice = rec(client, path, "price.txt", INVOICE.split("Warranty:")[0])
        revised = evidence(client, path)
        assert amount["claim"]["id"] in processed and warranty["claim"]["id"] not in processed
        row = claim(revised, "purchase", "amount")
        assert row["status"] == "supported" and row["review"] == "reconsider"
        assert row["review_note"] == "Check the invoice total."
        assert client.delete(path + "/documents/" + invoice).status_code == 204
        cleared = evidence(client, path)
        assert claim(cleared, "purchase", "amount")["status"] == "unverified"
        with Session(client.app.state.engine) as db:
            rows = list(db.scalars(select(InvestigationFinding)))
            assert len(rows) == len(cleared["findings"])
            assert invoice not in str([entry.result for entry in rows])
        cookie = client.cookies.get("legalcase_session")
        processed.clear()

    with TestClient(create_app(settings), headers=HEADER) as client:
        client.cookies.set("legalcase_session", cookie, path="/api")
        assert evidence(client, path) == cleared and processed == []
        citizen(client, "other-citizen")
        assert client.get(path + TAB).status_code == 404
        assert client.post(path + TAB + "/assist").status_code == 404
        assert client.put(path + TAB + "/reviews/" + amount["claim"]["id"], json={"revision": amount["revision"]}).status_code == 404


def test_rental_comparable_handover_conflict_and_guarded_gemini(client):
    client.app.state.settings = client.app.state.settings.model_copy(update={"environment": "development"})
    citizen(client)
    path = prepare(client, "I paid an INR 30,000 rental deposit in Pune. I moved out on 30 March 2026 and returned the keys on 31 March 2026.")
    filenames = ("key-log.txt", "landlord-counterstatement.txt", "payment-receipt.txt")
    for filename in filenames:
        item = ROOT / "examples/pune-rental" / filename
        assert upload(client, path, filename, item.read_bytes()).status_code == 201
    rec(client, path, "private.txt", "PRIVATE CASE MARKER. The tenant returned the keys on 5 April 2026.")
    result = evidence(client, path)
    assert any(item["title"] == "Move-out" and item["date"] == "30 March 2026" for item in result["timeline"])
    assert all("30 March" not in str(row["first"]) + str(row["second"]) for row in result["discrepancies"])
    assert any(row["kind"] == "direct_conflict" and "handover" in row["title"] for row in result["discrepancies"])
    assert any(row["kind"] == "direct_conflict" and "amount" in row["title"] for row in result["discrepancies"])
    assert all("warranty" not in gap["title"].lower() for gap in result["gaps"])
    assert result["can_use_gemini"]
    calls = []

    class Provider:
        def generate(self, _prompt, data, schema):
            calls.append(data)
            assert "PRIVATE CASE MARKER" not in str(data) and "5 April" not in str(data)
            if len(calls) == 1:
                raise GenerationUnavailable("Gemini timed out.")
            return schema(comparisons=[{"index": 0, "assessment": "compare_originals"}])

    client.app.state.gemini = Provider()
    fallback = client.post(path + TAB + "/assist").json()
    assert "Gemini timed out" in fallback["assistance_notice"]
    assert all(not item["assistance"] for item in fallback["discrepancies"])
    refined = client.post(path + TAB + "/assist").json()
    assert any("Gemini suggested" in item["assistance"] for item in refined["discrepancies"])
    assert refined == client.post(path + TAB + "/assist").json()
    assert len(calls) == 2


def test_citizen_clarification_is_separate_from_the_original(client):
    citizen(client)
    path = prepare(client, LAPTOP)
    first = evidence(client, path)
    amount = claim(first, "purchase", "amount")
    response = client.put(path + TAB + "/reviews/" + amount["claim"]["id"], json={
        "revision": amount["revision"], "clarification": "I purchased the laptop for INR 63,000 after checking my records.",
    })
    assert response.status_code == 200, response.text
    values = {item["claim"]["atom"]["normalized"] for item in response.json()["findings"]
              if item["claim"]["atom"]["event"] == "purchase" and item["claim"]["atom"]["attribute"] == "amount"}
    assert values == {"INR 65000.00", "INR 63000.00"}
    assert "65,000" in client.get(path).json()["description"]

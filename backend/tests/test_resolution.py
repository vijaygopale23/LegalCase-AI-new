from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app.config import ROOT
from backend.app.legal.retrieval import SearchResult
from backend.app.main import create_app
from backend.tests.test_citizen_readiness import EMAIL, INVOICE, JOB, rec
from backend.tests.test_foundation import HEADER
from backend.tests.test_preparation import LAPTOP, citizen, prepare


DIAGNOSIS = """Fictional diagnostic report
Inspection date: 19 October 2026
Observed damage: Charging connector was loose; inspection showed no exterior impact.
Diagnostic findings: The charging port failed the bench test.
"""


def view(client, path):
    result = client.get(path + "/resolution")
    assert result.status_code == 200, result.text
    return result.json()


def update(client, path, suffix, payload):
    result = client.put(path + "/resolution/" + suffix, json=payload)
    assert result.status_code == 200, result.text
    return result.json()


def steps(value):
    return {item["key"]: item for item in value["steps"]}


def laptop_case(client, note=""):
    citizen(client)
    path = prepare(client, LAPTOP + note, location="Pune")
    rec(client, path, "invoice.txt", INVOICE)
    rec(client, path, "job-first.txt", JOB)
    rec(client, path, "job-second.txt", JOB.replace("4 October", "12 October"))
    rec(client, path, "letter.txt", EMAIL)
    return path


def test_alternative_remedies_validate_and_persist_independently(client):
    citizen(client)
    path = prepare(client, LAPTOP, location="Pune")
    for alternatives in (["refund", "refund"], ["replacement"], ["deposit_return"]):
        result = client.put(path + "/resolution/remedy", json={"remedy": "replacement", "alternatives": alternatives})
        assert result.status_code == 422
    saved = update(client, path, "remedy", {"remedy": "replacement", "alternatives": ["refund", "repair"]})
    assert saved["preference"]["alternatives"] == ["refund", "repair"]
    assert saved["preference"]["amount"] == ""
    assert view(client, path)["preference"] == saved["preference"]
    updated = update(client, path, "remedy", {"remedy": "refund", "amount": "65000", "justification": "Purchase invoice"})
    assert updated["preference"]["alternatives"] == ["repair"]
    assert updated["preference"]["amount"] == "65000"


def test_laptop_progress_preference_evidence_and_actual_outcome(settings):
    with TestClient(create_app(settings), headers=HEADER) as client:
        path = laptop_case(client)
        initial = view(client, path)
        assert initial["preference"]["remedy"] == "replacement"
        assert initial["immediate"]["title"] == "Request the complete diagnostic report"
        plan = steps(initial)
        assert "7 days" in plan["technical"]["suggested_period"] and not plan["technical"]["deadline"]
        assert all(word in plan["technical"]["message"].lower() for word in ("photographs", "diagnostic report", "exclusion", "syn-123"))
        checklist = {item["key"]: item for item in plan["prepare"]["tasks"]}
        for key in ("invoice", "job", "correspondence"):
            assert checklist["prepare." + key]["status"] == "completed"
            assert checklist["prepare." + key]["automatic"]
        assert checklist["prepare.warranty"]["status"] == "pending"
        assert plan["written"]["status"] == "pending"
        assert plan["written"]["action"]["key"] == "complaint"
        assert client.put(path + "/resolution/remedy", json={"remedy": "refund", "amount": 65000}).status_code == 422
        assert client.put(path + "/resolution/remedy", json={"remedy": "replacement", "amount": 65000, "justification": "Invoice"}).status_code == 422
        assert client.put(path + "/resolution/steps/invalid", json={"status": "completed"}).status_code == 404
        update(client, path, "steps/prepare.warranty", {"status": "in_progress"})
        update(client, path, "steps/written", {"status": "completed"})
        following = update(client, path, "steps/technical", {"status": "completed"})
        assert "following up" in steps(following)["technical_follow_up"]["message"].lower()
        change = update(client, path, "remedy", {"remedy": "refund", "amount": "65000", "justification": "The amount on the purchase invoice."})
        assert change["preference"]["amount"] == "65000"
        assert steps(change)["written"]["status"] == "completed"
        assert "refund" in steps(change)["updated-request-refund"]["message"].lower()
        draft = client.post("/api/drafts", json={"case_id": path.rsplit("/", 1)[-1], "kind": "complaint"})
        assert draft.status_code == 201, draft.text
        assert "Claimed amount: ₹65,000" in draft.json()["body"] and "The amount on the purchase invoice." in draft.json()["body"]
        rec(client, path, "inspection.txt", DIAGNOSIS)
        fresh = view(client, path)
        assert steps(fresh)["technical"]["status"] == "completed"
        assert steps(fresh)["technical_follow_up"]["status"] == "not_applicable"
        assert fresh["immediate"]["action"]["key"] == "updated-request-refund"
        current_checklist = {item["key"]: item for item in steps(fresh)["prepare"]["tasks"]}
        assert current_checklist["prepare.warranty"]["status"] == "in_progress"
        assert client.put(path + "/resolution/outcome", json={"outcome": "partial", "note": "Partial payment.", "archive": True}).status_code == 422
        assert client.put(path + "/resolution/outcome", json={"outcome": "refund"}).status_code == 422
        saved = update(client, path, "outcome", {"outcome": "refund", "note": "Refund confirmed by bank receipt.", "archive": True})
        assert saved["preference"]["archived"]
        assert saved["immediate"]["title"] == "Review your recorded resolution"
        assert steps(saved)["written"]["status"] == "completed"
        assert steps(saved)["updated-request-refund"]["status"] == "not_applicable"
        assert client.get(path).json()["status"] == "closed"
        session = client.cookies.get("legalcase_session")
    with TestClient(create_app(settings), headers=HEADER) as client:
        client.cookies.set("legalcase_session", session, path="/api")
        assert view(client, path) == saved
        citizen(client, "unrelated")
        assert client.get(path + "/resolution").status_code == 404
        assert client.put(path + "/resolution/outcome", json={"outcome": "unresolved"}).status_code == 404
        assert client.put(path + "/resolution/steps/written", json={"status": "pending"}).status_code == 404


def test_rental_handover_and_deadline_priority(client):
    citizen(client)
    folder = ROOT / "examples/pune-rental"
    path = prepare(client, (folder / "citizen-statement.txt").read_text(encoding="utf-8"), location="Pune", outcome="Return my deposit")
    for name in ("rental-agreement.txt", "payment-receipt.txt", "key-log.txt", "landlord-communication.txt", "landlord-counterstatement.txt"):
        rec(client, path, name, (folder / name).read_text(encoding="utf-8"))
    result = view(client, path)
    assert result["preference"]["remedy"] == "deposit_return"
    assert result["immediate"]["title"] == "Clarify the disputed handover date"
    rental = steps(result)
    assert {"prepare", "handover", "deductions", "written", "record"} <= rental.keys()
    assert "technical" not in rental and "helpline" not in rental
    assert rental["written"]["action"]["key"] == "refund_request"
    assert all(word in rental["deductions"]["message"].lower() for word in ("30,000", "deductions", "invoices"))
    assert all(item["key"] not in ("helpline", "commission") for item in result["authorities"])
    assert all("Consumer Protection" not in source["title"] for right in result["rights"] for source in right["sources"])
    deadline = date.today() + timedelta(days=2)
    description = (folder / "citizen-statement.txt").read_text(encoding="utf-8") + f"\nThe filing deadline is {deadline:%d %B %Y}."
    assert client.patch(path, json={"description": description}).status_code == 200
    assert view(client, path)["immediate"]["priority"] == "urgent"
    assert view(client, path)["immediate"]["title"] == "Check the reported deadline now"


def test_corpus_absence_and_unsupported_source_never_invent_guidance(client, monkeypatch):
    captured = []

    def unavailable(query, **scope):
        captured.append((query, scope))
        raise RuntimeError("Public source temporarily unavailable.")

    monkeypatch.setattr(client.app.state.retrieval, "search", unavailable)
    path = laptop_case(client)
    result = view(client, path)
    assert not result["rights"] and not result["authorities"]
    assert "No verified provisions" in result["coverage"]
    assert steps(result)["technical"]["message"]
    assert ("consumer-act",) in [scope["source_keys"] for _, scope in captured if "source_keys" in scope]
    assert not any("SYN-123" in query or "65,000" in query or "Pune" in query for query, scope in captured if "sections" in scope)


def test_live_local_official_consumer_and_maharashtra_sources(client, monkeypatch):
    retrieval = client.app.state.retrieval
    official = retrieval.search("defect goods imperfection", source_keys=("consumer-act",), sections=("2",))
    if not official.passages:
        pytest.skip("Run scripts.ingest_legal with the registered official consumer sources for the local corpus integration test.")

    path = laptop_case(client, " I already requested the diagnostic report and am still waiting.")
    data = view(client, path)
    assert data["immediate"]["title"] == "Follow up on the diagnostic report"
    citation_sections = {source["section"] for right in data["rights"] for source in right["sources"]}
    assert {"2", "34", "35", "37", "39", "69"} <= citation_sections
    assert all(source["link"].startswith("https://consumeraffairs.gov.in/") and source["retrieved_on"]
               for right in data["rights"] for source in right["sources"])
    authority = {item["key"]: item for item in data["authorities"]}
    assert authority["helpline"]["contact"] == "1915" and authority["helpline"]["website"].startswith("https://www.consumerhelpline.gov.in/")
    assert "District Consumer Commission" in authority["commission"]["jurisdiction"]
    assert "Nil" in authority["commission"]["fee"] and "if actually paid" in authority["commission"]["jurisdiction"]
    assert "two years" in authority["commission"]["deadline"]
    assert any(source["kind"] == "rules" for source in authority["commission"]["sources"])
    assert any(source["kind"] == "guidance" and source["link"].startswith("https://e-jagriti.gov.in/")
               for source in authority["commission"]["sources"])

    unknown = prepare(client, LAPTOP, location="Pune")
    commission = next(item for item in view(client, unknown)["authorities"] if item["key"] == "commission")
    assert "tier remains unconfirmed" in commission["jurisdiction"] and "Check the current fee" in commission["fee"]
    rental = prepare(client, "My landlord retained my rental deposit after I returned the keys.", location="Pune")
    cited = {(source["title"], source["section"]) for right in view(client, rental)["rights"] for source in right["sources"]}
    assert any("Maharashtra Rent Control Act" in name and section == "33" for name, section in cited)
    assert any("Indian Contract Act" in name and section == "73" for name, section in cited)

    def unsupported(*args, **kwargs):
        passages = retrieval_search(*args, **kwargs).passages
        return SearchResult(tuple(item.model_copy(update={"source_url": "https://invalid.example/legal"}) for item in passages))

    retrieval_search = retrieval.search
    monkeypatch.setattr(retrieval, "search", unsupported)
    rejected = view(client, path)
    assert not rejected["rights"] and not rejected["authorities"]

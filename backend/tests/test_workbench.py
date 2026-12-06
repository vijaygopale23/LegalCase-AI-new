from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.config import ROOT
from backend.app.intelligence.provider import GenerationUnavailable
from backend.app.intelligence.schemas import Question
from backend.app.main import create_app
from backend.app.models.workspace import WorkbenchCache
from backend.app.workbench.contradictions import detect
from backend.app.workbench.extract import claims_for, normalize_amount, normalize_date
from backend.app.workbench.priority import rank
from backend.app.workbench.types import Source
from backend.tests.test_collaboration import accounts, invite
from backend.tests.test_documents import upload
from backend.tests.test_foundation import HEADER, login, register
from backend.tests.test_intelligence import Retrieval, start

FOLDER = ROOT / "examples/pune-rental"
DESCRIPTION = "Fictional Pune matter. Tenant: Asha Demo. Landlord: Ravi Demo. I rented the unit and paid a security deposit."


def own_case(client, role="advocate", email="advocate"):
    register(client, role, email)
    login(client, role, email)
    response = client.post("/api/cases", json={
        "title": "Fictional deposit review", "category": "Housing & property", "description": DESCRIPTION,
    })
    assert response.status_code == 201, response.text
    return "/api/cases/" + response.json()["id"]


def add_examples(client, path):
    files = {
        "payment-receipt.txt": "payment", "citizen-statement.txt": "statement",
        "landlord-counterstatement.txt": "communication", "key-log.txt": "handover",
    }
    for filename, kind in files.items():
        assert upload(client, path, filename, (FOLDER / filename).read_bytes(), kind).status_code == 201


def test_workbench_graph_timeline_matrix_reviews_and_updates(client):
    client.app.state.retrieval = Retrieval()
    path = own_case(client)
    add_examples(client, path)
    response = client.get(path + "/workbench")
    assert response.status_code == 200, response.text
    value = response.json()
    assert value["mode"] == "local"
    names = value["parties"]
    assert "Asha Demo" in names and "Ravi Demo" in names
    assert {item["first"]["attribute"] for item in value["conflicts"]} >= {"amount", "date"}
    assert any(item["key"] == "agreement" and item["status"] == "missing" for item in value["gaps"])
    assert {item["kind"] for item in value["nodes"]} >= {"party", "claim", "event", "document", "evidence", "issue", "provision"}
    assert all(edge["references"] for edge in value["edges"])
    parsed = [normalize_date(item["date"])[0] for item in value["events"] if item["precision"] == "day"]
    assert parsed == sorted(parsed)
    assert any(item["status"] == "disputed" for item in value["events"])
    assert any(item["supporting"] and item["conflicting"] for item in value["matrix"])

    finding = next(item for item in value["conflicts"] if item["first"]["attribute"] == "amount")
    reviewed = client.put(path + "/workbench/reviews/" + finding["id"], json={
        "state": "dismissed", "note": "Fictional review found different transactions.",
    })
    assert reviewed.status_code == 200, reviewed.text
    assert next(item for item in reviewed.json()["conflicts"] if item["id"] == finding["id"])["status"] == "dismissed"
    date = next(item for item in value["claims"] if item["value"] == "2 April 2026")
    saved = client.put(path + "/workbench/reviews/" + date["id"], json={"state": "reviewed", "correction": "31 March 2026"}).json()
    entry = next(item for item in saved["claims"] if item["id"] == date["id"])
    assert entry["value"] == "31 March 2026"
    assert "2 April" in entry["source"]["quote"]
    assert all(item["first"]["attribute"] != "date" for item in saved["conflicts"])

    new = upload(client, path, "agreement.txt", b"Fictional written rental agreement for Pune.", "agreement")
    assert new.status_code == 201
    changed = client.get(path + "/workbench").json()
    assert any(gap["key"] == "agreement" and gap["status"] == "unreviewed" for gap in changed["gaps"])
    assert any(claim["id"] == date["id"] and claim["status"] == "reviewed" for claim in changed["claims"])
    with Session(client.app.state.engine) as db:
        stored = db.get(WorkbenchCache, (path.rsplit("/", 1)[-1], client.get("/api/auth/me").json()["id"]))
        assert stored.snapshot["nodes"] and stored.snapshot["edges"]
    register(client, "advocate", "unrelated")
    login(client, "advocate", "unrelated")
    assert client.get(path + "/workbench").status_code == 404


def test_gemini_only_receives_allowlisted_excerpts_and_failure_falls_back(client):
    path = own_case(client)
    assert upload(client, path, "custom.txt", b"Fictional confidential marker in a custom rental deposit file.", "statement").status_code == 201

    class Reject:
        model = "test-model"

        def generate(self, instruction, data, schema):
            assert "confidential marker" not in str(data)
            raise GenerationUnavailable("Gemini timed out.")

    client.app.state.gemini = Reject()
    absent = client.post(path + "/workbench/assist")
    assert absent.json()["mode"] == "local"
    assert "bundled fictional" in absent.json()["notice"]
    add_examples(client, path)
    result = client.post(path + "/workbench/assist")
    assert result.json()["mode"] == "local" and "timed out" in result.json()["notice"]


def test_failed_assistance_uses_current_sharing_permissions(client):
    accounts(client)
    result = client.post("/api/cases", json={
        "title": "Fictional scope change", "category": "Housing & property", "description": "PRIVATE_ACCOUNT_EXAMPLE",
    })
    path = "/api/cases/" + result.json()["id"]
    attachment = upload(client, path, "key-log.txt", (FOLDER / "key-log.txt").read_bytes(), "handover").json()
    initial = invite(client, path, description=True, document_ids=[attachment["id"]])
    owner = TestClient(client.app, headers=HEADER)
    login(owner, "citizen", "citizen")
    login(client, "advocate", "lawyer")
    advocate = TestClient(client.app, headers=HEADER, cookies=client.cookies)

    def accept(actor, invitation):
        response = actor.post("/api/sharing/decision", json={"token": invitation["token"], "decision": "accept"})
        assert response.status_code == 200, response.text

    accept(client, initial)
    assert client.get(path + "/workbench").json()["background"] == "PRIVATE_ACCOUNT_EXAMPLE"

    class ScopeChange:
        model = "test-model"

        def generate(self, *_):
            assert owner.delete(path + "/sharing/" + initial["id"]).status_code == 204
            accept(advocate, invite(owner, path, messages=True))
            raise GenerationUnavailable("Gemini timed out.")

    client.app.state.gemini = ScopeChange()
    response = client.post(path + "/workbench/assist")
    assert response.status_code == 200, response.text
    assert "timed out" in response.json()["notice"]
    assert response.json()["background"] == "" and response.json()["documents"] == []
    assert "PRIVATE_ACCOUNT_EXAMPLE" not in response.text and attachment["id"] not in response.text


def test_timeline_preserves_general_and_uncertain_dates(client):
    path = own_case(client)
    assert client.patch(path, json={
        "description": "I reported the issue to the building manager on 9 April 2026. I called again last Friday.",
    }).status_code == 200
    assert upload(client, path, "contact-log.txt", (
        b"A meeting occurred sometime between 4 April 2026 and 6 April 2026.\n"
        b"This undated copy has an invalid date of March 0000."
    )).status_code == 201
    result = client.get(path + "/workbench")
    assert result.status_code == 200, result.text
    events = result.json()["events"]
    assert events[0]["date"] == "9 April 2026" and events[0]["precision"] == "day"
    assert "building manager" in events[0]["description"] and events[0]["source"]["kind"] == "case"
    assert {event["date"] for event in events if event["precision"] == "uncertain"} == {
        "last Friday", "4 April 2026 / 6 April 2026", "March 0000",
    }
    assert any(event["source"]["passage_id"] for event in events)
    assert result.json()["conflicts"] == []


def test_normalization_and_unrelated_claims_are_not_compared():
    assert normalize_amount("₹30,000") == normalize_amount("INR 30000.00")
    assert normalize_date("02/04/2026") == (None, "ambiguous")
    assert normalize_date("March 2026") == ("2026-03", "month")
    facts = [
        ("a", "The tenant paid an INR 30,000 security deposit.", "payment"),
        ("b", "The tenant paid a ₹30000 security deposit.", "payment"),
        ("c", "The tenant paid a USD 30000 security deposit.", "payment"),
        ("d", "Cleaning deductions were INR 800.", "deductions"),
        ("e", "Painting deductions were INR 1,200.", "deductions"),
        ("f", "The landlord withheld INR 30,000 from the deposit.", "communication"),
        ("g", "The landlord refunded INR 5,000 from the deposit.", "communication"),
        ("h", "The keys were returned around 2 April 2026.", "handover"),
        ("i", "The keys were returned on 31 March 2026.", "handover"),
    ]
    claims = []
    for identifier, quote, kind in facts:
        claims.extend(claims_for(Source(id=identifier, kind="document", title=identifier, quote=quote),
                                 kind, {}, "Author", rental=True))
    assert detect(claims) == []
    questions = [Question(key="payment", text="Payment?"), Question(key="handover", text="Handover?")]
    result = rank(questions, {"payment": .3, "handover": 1}, {"handover"}, urgency=.5)
    assert result[0].key == "handover"
    assert result[0].score == round(.35 * .82 + .30 * 1 + .15 * .5 + .20 * 1, 4)
    assert rank(questions, {}, set(), urgent=True) == []


def test_research_scope_and_citation_fallback(client):
    own_case(client)
    client.app.state.retrieval = Retrieval()
    unsupported = client.post("/api/research", json={"query": "Corporate income tax in Delhi", "explain": True})
    assert unsupported.json()["sources"] == []
    salaries = client.post("/api/research", json={"query": "How do I recover a late salary payment in Pune?"})
    assert salaries.json()["sources"] == []
    valid = client.post("/api/research", json={"query": "Written receipts for rental deposit payments in Pune"})
    assert valid.json()["sources"][0]["section"] == "31"

    class Offline:
        def generate(self, *args):
            raise GenerationUnavailable("Temporary failure.")

    client.app.state.gemini = Offline()
    failure = client.post("/api/research", json={"query": "Written receipts for rental deposit payments in Pune", "explain": True})
    assert failure.json()["sources"][0]["quote"]
    assert failure.json()["explanation"] == []


def test_citizen_questions_recompute_after_conflicting_evidence(client):
    register(client, "citizen", "citizen")
    login(client, "citizen", "citizen")
    case = start(client)
    path = "/api/cases/" + case["case_id"]
    add_examples(client, path)
    first = client.get(path + "/intelligence").json()["next_question"]
    assert first["key"].startswith("conflict-")
    answer = client.post(path + "/intelligence/answers", json={
        "question_key": first["key"], "answer": "The fictional original record needs manual review.",
    })
    assert answer.status_code == 200, answer.text
    next_question = answer.json()["next_question"]
    assert next_question is None or next_question["key"] != first["key"]


def test_workbench_reviews_remain_after_restart(settings):
    with TestClient(create_app(settings), headers=HEADER) as client:
        path = own_case(client)
        add_examples(client, path)
        row = client.get(path + "/workbench").json()["claims"][0]
        assert client.put(path + "/workbench/reviews/" + row["id"], json={"state": "reviewed", "note": "Checked"}).status_code == 200
        cookie = client.cookies.get("legalcase_session")
    with TestClient(create_app(settings), headers=HEADER) as client:
        client.cookies.set("legalcase_session", cookie, path="/api")
        value = client.get(path + "/workbench").json()
        assert any(item["id"] == row["id"] and item["note"] == "Checked" for item in value["claims"])

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.db import utc_now
from backend.app.legal.retrieval import SearchResult
from backend.app.main import create_app
from backend.app.models import Invitation
from backend.tests.test_collaboration import accounts
from backend.tests.test_documents import upload
from backend.tests.test_foundation import HEADER, login, register
from backend.tests.test_preparation import citizen, prepare

CHAT = "/api/legal-aid/conversations"


def data(response, expected=200):
    assert response.status_code == expected, response.text
    return response.json()


def ask(client, chat, text, fictional=False):
    turn = data(client.post(chat + "/turns", json={"request_id": str(uuid4()), "question": text, "fictional": fictional}))
    assert turn["status"] == "complete", turn
    return turn["response"]


def test_chat_context_languages_conversion_and_restart(settings):
    with TestClient(create_app(settings), headers=HEADER) as client:
        citizen(client)
        chat = CHAT + "/" + data(client.post(CHAT, json={}), 201)["id"]
        ask(client, chat, "My landlord is not returning my security deposit in Pune.")
        second = ask(client, chat, "The deposit is ₹30,000 and I have a written agreement.")
        assert "refund timing" in second["text"] and "What was the deposit amount?" not in second["text"]
        third = ask(client, chat, "He says I damaged the property.")
        assert "repair invoices" in third["text"]
        assert any("Maharashtra Rent Control Act" in source["title"] for source in third["sources"])
        assert not data(client.get("/api/cases"))
        assert len(data(client.get(CHAT + "?q=landlord"))) == 1
        assert data(client.patch(chat, json={"title": "Deposit questions"}))["title"] == "Deposit questions"
        assert ask(client, chat, "माझे घरमालक ठेव परत देत नाहीत.")["language"] == "mr"
        assert ask(client, chat, "मकान मालिक ने पैसे नहीं लौटाए।")["language"] == "hi"
        assert ask(client, chat, "Mera landlord deposit nahi de raha.")["language"] == "hinglish"
        assert ask(client, chat, "What does jurisdiction mean?")["language"] == "en"
        review = data(client.get(chat + "/case-review"))
        assert "₹30,000" in review["description"] and "jurisdiction mean" not in review["description"]
        payload = {key: review[key] for key in ("request_id", "location", "description", "outcome")}
        assert client.post(chat + "/case-review", json=payload | {"confirmed": False}).status_code == 422
        created = data(client.post(chat + "/case-review", json=payload | {"confirmed": True}), 201)
        assert data(client.post(chat + "/case-review", json=payload | {"confirmed": True}), 201) == created
        assert len(data(client.get("/api/cases"))) == 1
        assert data(client.get("/api/cases/" + created["id"] + "/preparation"))["location"] == "Pune, Maharashtra"
        citizen(client, "other-citizen")
        assert not data(client.get(CHAT))
        assert client.get(chat).status_code == 404 and client.delete(chat).status_code == 404
    with TestClient(create_app(settings), headers=HEADER) as client:
        login(client, "citizen", "reader")
        history = data(client.get(chat))
        assert len(history["turns"]) == 7 and history["case_id"] == created["id"]
        assert client.delete(chat).status_code == 204
        assert client.get("/api/cases/" + created["id"]).status_code == 200


def test_consumer_grounding_urgency_and_fictional_gate(client, monkeypatch):
    citizen(client)
    chat = CHAT + "/" + data(client.post(CHAT, json={}), 201)["id"]
    calls = []

    class StubGemini:
        available = True

        def generate(self, instruction, payload, schema):
            calls.append(payload)
            return schema(leading_option="remedies")

    client.app.state.gemini = StubGemini()
    first = ask(client, chat, "I purchased a laptop for ₹65,000. It had charging problems within 18 days. The warranty provider suspects physical damage. What can I do?", True)
    assert "diagnostic report" in first["text"] and "replacement" in first["text"] and "final written decision" in first["text"]
    assert any(cite["section"] == "39" and cite["link"].startswith("https://consumeraffairs.gov.in") for cite in first["sources"])
    assert first["mode"] == "gemini-assisted" and calls
    count = len(calls)
    received = ask(client, chat, "I have received the complete diagnostic report.")
    assert received["mode"] == "local" and "written reconsideration" in received["text"]
    assert ask(client, chat, "How can I file a consumer complaint?", True)["mode"] == "local"
    assert len(calls) == count
    urgent = ask(client, chat, "Someone is being attacked and is in immediate danger.")
    assert urgent["priority"] == "urgent" and "112" in urgent["text"]
    fraud = ask(client, chat, "I see a bank transaction I did not make after an online scam.")
    assert fraud["priority"] == "urgent"
    assert "1930" in fraud["text"] or "Contact your bank" in fraud["text"]
    monkeypatch.setattr(client.app.state.retrieval, "search", lambda *args, **kwargs: SearchResult())
    unsupported = ask(client, chat, "What about my laptop warranty?")
    assert not unsupported["sources"] and "couldn’t verify" in unsupported["text"]


def test_scoped_connection_messages_corrections_and_revocation(settings):
    with TestClient(create_app(settings), headers=HEADER) as client:
        _, lawyer, _ = accounts(client)
        register(client, "advocate", "unverified")
        login(client, "citizen", "citizen")
        path = prepare(client, "My landlord withheld my Pune deposit. PRIVATE_DESCRIPTION_MARKER.")
        case_id = path.rsplit("/", 1)[-1]
        selected = data(upload(client, path, "receipt.txt", b"The tenant paid deposit of INR 30,000 in Pune."), 201)
        hidden = data(upload(client, path, "private.txt", b"PRIVATE_DOCUMENT_SENTINEL"), 201)
        values = {"email": "lawyer@example.com", "consent": True, "purpose": "Review proof of deposit",
                  "summary": True, "evidence_analysis": True, "timeline": False,
                  "resolution": True, "messages": True, "evidence_requests": True, "document_ids": [selected["id"]]}
        assert client.post(path + "/sharing", json=values | {"email": "unverified@example.com"}).status_code == 422
        invitation = data(client.post(path + "/sharing", json=values), 201)
        decision = "/api/sharing/inbox/" + invitation["id"] + "/decision"
        lane = path + "/threads/" + invitation["id"]
        login(client, "advocate", "unverified")
        assert client.post(decision, json={"decision": "accept"}).status_code == 403
        login(client, "advocate", "other-lawyer")
        assert client.post(decision, json={"decision": "accept"}).status_code == 404
        login(client, "advocate", "lawyer")
        pending = data(client.get("/api/sharing/inbox"))[0]
        assert pending["purpose"] == "Review proof of deposit" and pending["case_id"] == "" and not pending["identity"]
        assert not pending["selection"].get("document_ids") and pending["document_count"] == 1
        assert client.get(path).status_code == 404 and client.get(lane + "/shared").status_code == 404
        assert data(client.post(decision, json={"decision": "accept"}))["status"] == "accepted"
        assert client.post(decision, json={"decision": "accept"}).status_code == 409
        assert any(row["id"] == case_id for row in data(client.get("/api/cases")))
        view = data(client.get(path + "/workbench"))
        assert not view["events"] and view["claims"] and "PRIVATE" not in str(view)
        visible = data(client.get(lane + "/shared"))
        assert not visible["resolution"] and visible["limited"]
        assert client.get(path + "/documents/" + hidden["id"] + "/download").status_code == 404
        assert client.post(lane + "/messages", json={"body": "Restricted record", "document_id": hidden["id"]}).status_code == 422
        data(client.post(lane + "/messages", json={"body": "I can see the receipt.", "document_id": selected["id"]}), 201)
        evidence = data(client.post(lane + "/requests", json={"body": "Please provide proof of key handover."}), 201)
        observation = data(client.post(lane + "/observations", json={"body": "The keys were returned on 20 March 2026.", "correction": True}), 201)
        generated = data(client.post("/api/drafts", json={"case_id": case_id, "kind": "case_brief"}), 201)
        login(client, "citizen", "citizen")
        assert data(client.get("/api/connections"))[0]["unread"] == 1
        assert data(client.put(lane + "/read"))["unread"] == 0
        added = data(upload(client, path, "handover.txt", b"Receipt: Keys returned 20 March 2026.", "handover"), 201)
        data(client.post(lane + "/requests/" + evidence["id"] + "/response", json={"body": "Shared key receipt.", "document_id": added["id"]}))
        corrected = data(client.put(lane + "/observations/" + observation["id"], json={"decision": "accept"}))
        assert corrected["status"] == "accepted"
        assert data(client.get(path + "/living-updates"))["updates"][0]["reason"] == "Shared advocate correction reviewed"
        data(client.put(path + "/sharing/" + invitation["id"] + "/documents", json={"document_ids": [added["id"]]}))
        login(client, "advocate", "lawyer")
        assert data(client.get(lane + "/messages"))[0]["document_id"] is None
        assert data(client.get(lane + "/requests"))[0]["document_id"] == added["id"]
        assert client.get(path + "/documents/" + added["id"] + "/download").status_code == 200
        assert client.get("/api/drafts/" + generated["id"]).status_code == 404
        token = client.cookies.get("legalcase_session")
    with TestClient(create_app(settings), headers=HEADER) as client:
        client.cookies.set("legalcase_session", token, path="/api")
        assert data(client.get(lane + "/messages"))[0]["sender_id"] == lawyer["id"]
        login(client, "citizen", "citizen")
        assert client.delete(path + "/sharing/" + invitation["id"]).status_code == 204
        login(client, "advocate", "lawyer")
        for url in (path, path + "/workbench", lane + "/messages", lane + "/shared", lane + "/observations",
                    path + "/documents/" + added["id"] + "/download"):
            assert client.get(url).status_code == 404
        assert client.post("/api/drafts", json={"case_id": case_id, "kind": "case_brief"}).status_code == 404


def test_cancel_expire_and_decline_new_connections(client):
    accounts(client)
    path = prepare(client, "I seek a refund for a disputed laptop warranty.")
    values = {"email": "lawyer@example.com", "consent": True, "purpose": "Review the dispute"}
    first = data(client.post(path + "/sharing", json=values), 201)
    assert client.delete(path + "/sharing/" + first["id"]).status_code == 204
    second = data(client.post(path + "/sharing", json=values), 201)
    with Session(client.app.state.engine) as db:
        db.get(Invitation, second["id"]).expires_at = utc_now() - timedelta(seconds=1)
        db.commit()
    third = data(client.post(path + "/sharing", json=values), 201)
    login(client, "advocate", "lawyer")
    for row in (first, second):
        assert client.post("/api/sharing/inbox/" + row["id"] + "/decision", json={"decision": "accept"}).status_code == 409
    assert data(client.post("/api/sharing/inbox/" + third["id"] + "/decision", json={"decision": "decline"}))["status"] == "declined"
    assert client.get(path).status_code == 404


def test_cancel_pending_chat_reply_without_saving_it(client, monkeypatch):
    citizen(client)
    chat = CHAT + "/" + data(client.post(CHAT, json={}), 201)["id"]
    entered, release = Event(), Event()
    from backend.app.api import legal_aid

    genuine = legal_aid.respond
    monkeypatch.setattr(client.app.state.retrieval, "search", lambda *args, **kwargs: SearchResult())

    def delayed(*args):
        entered.set()
        assert release.wait(10)
        return genuine(*args)

    monkeypatch.setattr(legal_aid, "respond", delayed)
    payload = {"request_id": str(uuid4()), "question": "What is an affidavit?"}
    with ThreadPoolExecutor(max_workers=1) as pool:
        response = pool.submit(client.post, chat + "/turns", json=payload)
        try:
            assert entered.wait(10)
            result = data(client.put(chat + "/turns/" + payload["request_id"] + "/stop"))
            assert result["status"] == "stopped" and not result["response"]
        finally:
            release.set()
        assert data(response.result(timeout=10))["status"] == "stopped"
    assert data(client.post(chat + "/turns", json=payload))["status"] == "complete"
    assert len(data(client.get(chat))["turns"]) == 1


def test_explicit_reviewed_artifact_and_resolution_are_withheld_after_private_upload(client):
    accounts(client)
    path = prepare(client, "My landlord withheld my Pune rental deposit of INR 30,000.")
    document = data(client.post(path + "/draft-workspace", json={"template": "report", "sections": ["summary"]}), 201)
    data(client.put(path + "/draft-workspace/" + document["id"] + "/approve",
                    json={"revision": document["revision"], "reviewed": True}))
    invitation = data(client.post(path + "/sharing", json={"email": "lawyer@example.com", "consent": True,
        "description": True, "interview": True, "resolution": True, "artifact_ids": [document["id"]]}), 201)
    login(client, "advocate", "lawyer")
    data(client.post("/api/sharing/inbox/" + invitation["id"] + "/decision", json={"decision": "accept"}))
    shared_url = path + "/threads/" + invitation["id"] + "/shared"
    visible = data(client.get(shared_url))
    assert visible["resolution"] and visible["documents"][0]["title"] == "Case Preparation Report"
    login(client, "citizen", "citizen")
    private = data(upload(client, path, "private.txt", b"Confidential fictional record not selected."), 201)
    login(client, "advocate", "lawyer")
    hidden = data(client.get(shared_url))
    assert hidden["limited"] and not hidden["resolution"] and not hidden["documents"]
    assert client.get(path + "/documents/" + private["id"]).status_code == 404

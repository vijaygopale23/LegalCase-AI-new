from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.app.api import advocate_research
from backend.app.intelligence.conversation import memory_for, plan_for
from backend.app.intelligence.provider import GenerationUnavailable
from backend.tests.test_advocate_studio import RESEARCH, question
from backend.tests.test_collaboration import accounts
from backend.tests.test_foundation import login, register
from backend.tests.test_legal_aid_connections import CHAT, ask, data
from backend.tests.test_preparation import citizen, prepare


def test_aid_reasons_about_changed_documents_and_creates_only_selected_facts(client):
    citizen(client)
    path = CHAT + "/" + data(client.post(CHAT, json={}), 201)["id"]
    ask(client, path, "I purchased an air purifier for ₹26,400. It stopped working within 12 days. The seller suspects physical damage and denied warranty service.")
    missing = ask(client, path, "I visited the service centre three times. The company has not provided a diagnostic report or photos.")
    assert "three times" in missing["text"] and "yet to provide" in missing["text"]
    assert missing["context"]["documents"]["provider_photos"]["state"] == "missing"
    draft = ask(client, path, "Explain my rights, tell me where to complain, and draft an email asking for replacement or a full refund of ₹26,400.")
    assert "e-Jagriti" in draft["text"] and "Commission finds" in draft["text"]
    assert all(part in draft["draft"] for part in ("Dear", "air purifier", "within 12 days", "three times", "full refund of ₹26,400", "Regards"))
    assert {item["id"] for item in draft["components"] if item["status"] == "answered"} >= {"rights", "filing", "draft"}
    independent = ask(client, path, "I received an independent technical report identifying a faulty power board and finding no physical damage within its inspection scope.")
    assert independent["context"]["documents"]["independent_report"]["state"] == "reported"
    assert independent["context"]["documents"]["provider_report"]["state"] == "missing"
    assert "power board" in independent["text"] and "untested areas" in independent["text"]
    mr = ask(client, path, "Explain this in simple Marathi.")
    assert mr["language"] == "mr" and "अजून खात्री नाही" in mr["text"] and "फेरविचार" in mr["text"]
    criminal = ask(client, path, "What is the difference between an FIR and an NC complaint?")
    assert criminal["topic"] == "criminal" and "warranty" not in criminal["text"]
    if criminal["sources"]:
        assert {s["section"] for s in criminal["sources"]} == {"173", "174", "531"}
        assert "Magistrate" in criminal["text"] and "July 2024" in criminal["text"]
    again = ask(client, path, "Back to the warranty issue. What about my test report?")
    assert "power board" in again["text"]
    hypothetical = ask(client, path, "What if I paid ₹90,000 for the warranty product?")
    assert hypothetical["context"]["amounts"]["purchase"]["text"] == "₹26,400"
    review = data(client.get(path + "/case-review"))
    first = review["candidates"][0]["id"]
    selected = data(client.get(path + "/case-review", params=[("include", first)]))
    assert "₹26,400" in selected["description"] and "three times" not in selected["description"]
    assert "₹90,000" not in review["description"] and "FIR" not in review["description"]
    assert client.get(path + "/case-review", params=[("include", str(uuid4()))]).status_code == 422


def test_case_review_keeps_consumer_matters_separate(client):
    citizen(client)
    path = CHAT + "/" + data(client.post(CHAT, json={}), 201)["id"]
    ask(client, path, "I bought a laptop for ₹65,000. It stopped working under warranty.")
    ask(client, path, "Write a complaint email asking for a replacement laptop.")
    ask(client, path, "I ordered a camera for ₹15,000 and received an empty parcel. I have the invoice.")
    review = data(client.get(path + "/case-review"))
    assert review["title"] == "Order delivery and refund dispute"
    assert "₹15,000" in review["description"] and "65,000" not in review["description"]
    assert "laptop" not in review["outcome"].lower()
    first, second = [item["id"] for item in review["candidates"]]
    assert review["selected_ids"] == [second]
    assert client.get(path + "/case-review", params=[("include", first), ("include", second)]).status_code == 422


def test_memory_carries_reported_values_through_a_long_history():
    history = []
    texts = ["I purchased a defective induction cooker for INR 8,250.", "Correction, I paid for the cooker INR 8,050."]
    texts += ["What records are useful for my warranty?"] * 35
    texts += ["What is an FIR?", "What about my warranty proof?"]
    for text in texts:
        turn = {"question": text, "response": {}}
        history.append(turn)
        plan = plan_for(history[-24:])
        turn["response"] = {"topic": plan.topic, "context": memory_for(plan)}
    assert history[-1]["response"]["context"]["amounts"]["purchase"]["text"] == "INR 8,050"
    assert history[-1]["response"]["context"]["amounts"]["purchase"]["state"] == "corrected"


def test_checked_box_does_not_authorize_private_queue_and_provider_failure_falls_back(client):
    citizen(client)
    calls = []

    class Provider:
        available = True

        def generate(self, instruction, payload, schema):
            calls.append(payload)
            raise GenerationUnavailable("simulated timeout")

    client.app.state.gemini = Provider()
    exact = "I purchased a laptop for ₹65,000. It had charging problems within 18 days. The warranty provider suspects physical damage. What can I do?"
    path = CHAT + "/" + data(client.post(CHAT, json={}), 201)["id"]
    private = ask(client, path, exact + " Private marker.", True)
    assert private["mode"] == "local" and not calls
    assert ask(client, path, exact, True)["mode"] == "local" and not calls
    isolated = CHAT + "/" + data(client.post(CHAT, json={}), 201)["id"]
    assert ask(client, isolated, exact, True)["mode"] == "local-fallback"
    assert len(calls) == 1 and calls[0]["questions"] == [exact]


def test_advocate_exact_and_multipart_answers_have_distinct_support(client):
    register(client, "advocate", "phase4-research")
    login(client, "advocate", "phase4-research")
    root = RESEARCH + "/conversations"
    path = root + "/" + data(client.post(root, json={}), 201)["id"]
    exact = question(client, path, "Explain Section 39(1)(c) of the Consumer Protection Act, 2019.")["response"]
    if exact["sources"]:
        assert {item["provision"] for item in exact["sources"]} == {"Section 39(1)(c)"}
        assert "price" in exact["sources"][0]["excerpt"]
    multi = question(client, path, "Explain consumer warranty limitation, pecuniary and territorial jurisdiction, relief and arguments on both sides.")["response"]
    if multi["sources"]:
        assert {item["id"] for item in multi["sections"]} >= {"jurisdiction-bands", "law-territory", "law-limit", "opposing-arguments"}
        assert "₹50 lakh" in str(multi) and "₹2 crore" in str(multi)
    unknown = question(client, path, "What does Section 39(1)(xyz) of the Consumer Protection Act, 2019 say?")["response"]
    assert not unknown["sources"] and "39(1)(xyz)" in str(unknown)
    unrelated = question(client, path, "How should I recover unpaid wages from my employer?")["response"]
    assert unrelated["domain"] == "employment"
    assert all("labour.gov.in" in item["link"] for item in unrelated["sources"])
    unknown_case = question(client, path, "Explain Imaginary Supplier v. Invented Buyer, 2099 INSC 9999.", "judgment")["response"]
    assert not unknown_case["judgments"] and not unknown_case["sources"]
    request = "Prepare a legal research memorandum on consumer warranty remedies and limitation."
    handoff = question(client, path, request)
    assert handoff["response"]["handoff"] == "research_memo"
    prepared = data(client.post("/api/advocate/studio/prepare", json={"kind": "research_memo", "instruction": request,
                                                                      "research_turn_id": handoff["id"]}))
    assert prepared["template"]["key"] == "research_memo"
    assert prepared["handoff_sources"] == handoff["response"]["sources"]


def test_research_rechecks_revocation_while_answer_is_being_prepared(client, monkeypatch):
    accounts(client)
    login(client, "citizen", "citizen")
    case = prepare(client, "I purchased a defective drill under warranty in Pune.")
    case_id = case.rsplit("/", 1)[-1]
    invitation = data(client.post(case + "/sharing", json={"email": "lawyer@example.com", "purpose": "Fictional evidence review",
                      "consent": True, "summary": True, "evidence_analysis": True, "document_ids": []}), 201)
    login(client, "advocate", "lawyer")
    data(client.post("/api/sharing/inbox/" + invitation["id"] + "/decision", json={"decision": "accept"}))
    root = RESEARCH + "/conversations"
    path = root + "/" + data(client.post(root, json={}), 201)["id"]
    entered, finish = Event(), Event()
    original = advocate_research.respond

    def delayed(*args, **kwargs):
        entered.set()
        assert finish.wait(45)
        return original(*args, **kwargs)

    monkeypatch.setattr(advocate_research, "respond", delayed)
    with ThreadPoolExecutor(1) as worker:
        running = worker.submit(client.post, path + "/turns", json={"request_id": str(uuid4()), "question": "What warranty findings can be used?", "mode": "case", "case_id": case_id})
        try:
            if not entered.wait(60):
                response = running.result(timeout=5)
                raise AssertionError(f"Research did not reach response preparation: {response.status_code} {response.text}")
            owner = TestClient(client.app, headers={"X-LegalCase-Request": "1"})
            try:
                login(owner, "citizen", "citizen")
                assert owner.delete(case + "/sharing/" + invitation["id"]).status_code == 204
            finally:
                owner.close()
        finally:
            finish.set()
        result = running.result(timeout=35)
    assert result.status_code == 403 and "access changed" in result.text
    assert data(client.get(path))["turns"] == []

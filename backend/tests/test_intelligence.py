from types import SimpleNamespace
from uuid import uuid4

import httpx2
import pytest
from fastapi.testclient import TestClient
from google.genai import errors
from pydantic import BaseModel, SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.db import Base, make_engine
from backend.app.intelligence.grounding import verified_points
from backend.app.intelligence.provider import Gemini, GenerationUnavailable
from backend.app.intelligence.schemas import GeneratedReport, ProposedCitation, ProposedPoint
from backend.app.legal.retrieval import SearchResult
from backend.app.legal.sources import SOURCE_BY_KEY, Passage
from backend.app.migrations import SCHEMA_VERSION
from backend.app.main import create_app
from backend.app.models import Case, Claim, InterviewAnswer, Role, User
from backend.app.security import PASSWORDS
from backend.tests.test_documents import upload
from backend.tests.test_foundation import HEADER, login, register

QUOTE = "Every landlord shall give a written receipt for any amount"
SOURCE = SOURCE_BY_KEY["mh-rent"]
PASSAGE = Passage(
    id="mh-rent-31-p24-1", source_key=SOURCE.key, act=SOURCE.act, section="31",
    page=24, jurisdiction=SOURCE.jurisdiction, version=SOURCE.version, source_url=SOURCE.source_url,
    pdf_url=SOURCE.pdf_url, text=QUOTE,
)
INTAKE = "Fictional case. I rented a flat in Pune and the landlord withheld a ₹30,000 security deposit."


class Retrieval:
    def search(self, query):
        assert "Maharashtra" in query
        return SearchResult((PASSAGE,), "hybrid_numpy", "verified-test-excerpt")


class ExampleGemini:
    model = "test-double"

    def __init__(self):
        self.requests = 0

    def generate(self, instruction, data, schema):
        self.requests += 1
        assert schema is GeneratedReport
        assert "Private document marker" not in str(data)
        assert "untrusted" not in str(data)
        cited = ProposedPoint(
            title="Review your payment record",
            text="Section 31 addresses written receipts. Check any receipt against your record of the payment.",
            citations=[ProposedCitation(passage_id=data["official_passages"][0]["id"])],
        )
        return schema(insufficient=False, facts=[], explanation=[cited], roadmap=[cited])


def start(client, description=INTAKE, request_id=None):
    response = client.post("/api/assistant/cases", json={"description": description, "request_id": str(request_id or uuid4())})
    assert response.status_code == 201, response.text
    return response.json()


def test_complete_intake_interview_evidence_and_grounding(client):
    register(client, "citizen", "citizen")
    login(client, "citizen", "citizen")
    request = uuid4()
    first = start(client, request_id=request)
    assert start(client, request_id=request)["case_id"] == first["case_id"]
    assert first["scope"] == "maharashtra_rental"
    assert any("30,000" in fact["value"] for fact in first["facts"] if fact["kind"] == "amount")
    assert all(fact["review_status"] in {"alleged", "reported"} for fact in first["facts"])
    case_url = "/api/cases/" + first["case_id"]
    path = case_url + "/intelligence"
    initial_evidence = {item["key"]: item for item in first["evidence"]}
    assert initial_evidence["payment"]["status"] == "missing"
    assert initial_evidence["statement"]["status"] == "unreviewed"

    assert upload(client, case_url, "proof.txt", b"Private document marker. Fictional INR 30,000 receipt.", "payment").status_code == 201
    items = {item["key"]: item for item in client.get(path).json()["evidence"]}
    assert items["payment"]["status"] == "unreviewed"
    assert items["payment"]["references"][0]["label"] == "proof.txt"
    reviewed = client.put(path + "/evidence/payment", json={"status": "available", "note": "Owner saw the fictional receipt."}).json()
    assert next(item for item in reviewed["evidence"] if item["key"] == "payment")["status"] == "available"

    answer = {"question_key": "agreement", "answer": "I have a written agreement. I dispute the painting costs."}
    assert first["next_question"]["key"] == answer["question_key"]
    submitted = client.post(path + "/answers", json=answer)
    assert submitted.status_code == 200, submitted.text
    assert len(submitted.json()["interview"]) == 1
    assert submitted.json()["next_question"]["key"] != "agreement"
    assert len(client.post(path + "/answers", json=answer).json()["interview"]) == 1
    assert client.post(path + "/answers", json={**answer, "answer": "Duplicate attempt"}).status_code == 409

    gemini = ExampleGemini()
    client.app.state.retrieval = Retrieval()
    client.app.state.gemini = gemini
    assert client.post(path + "/analyze", json={}).json()["status"] == "support_only"
    assert gemini.requests == 0
    response = client.post(path + "/analyze", json={"fictional_for_gemini": True})
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "ready"
    assert response.json()["explanation"][0]["citations"][0]["quote"] == QUOTE
    assert client.post(path + "/analyze", json={"fictional_for_gemini": True}).json()["cached"]
    assert gemini.requests == 1
    workspace = client.get(path).json()
    assert any(step["citations"] for step in workspace["roadmap"])

    next_question = workspace["next_question"]["key"]
    assert next_question != "payment"  # Reviewed payment evidence reduces priority.
    payment = {"question_key": next_question, "answer": "I returned the keys on 31 March 2026."}
    next_turn = client.post(path + "/answers", json=payment)
    assert next_turn.status_code == 200, next_turn.text
    assert next_turn.json()["report_stale"]
    assert next_turn.json()["report"] is None

    with Session(client.app.state.engine) as db:
        assert len(db.scalars(select(InterviewAnswer)).all()) == 2
        assert {claim.verification_status for claim in db.scalars(select(Claim))} == {"alleged"}

    register(client, "citizen", "other")
    login(client, "citizen", "other")
    assert client.get(path).status_code == 404
    assert client.post(path + "/analyze", json={"fictional_for_gemini": True}).status_code == 404


@pytest.mark.parametrize(("description", "scope"), [
    ("My fictional rent deposit for a rented room in Delhi has been withheld.", "unsupported"),
    ("This is a fictional income tax question.", "unsupported"),
    ("My Pune landlord kept a deposit and I am in immediate danger.", "urgent"),
    ("My landlord has withheld my deposit and I want it back.", "clarify"),
])
def test_scope_and_urgent_help_do_not_call_gemini(client, description, scope):
    register(client, "citizen", "citizen")
    login(client, "citizen", "citizen")
    value = start(client, description)
    assert value["scope"] == scope
    if scope == "urgent":
        assert "112" in value["guidance"]
    elif scope == "clarify":
        assert value["next_question"]["key"] == "location"
    client.app.state.gemini = ExampleGemini()
    result = client.post("/api/cases/" + value["case_id"] + "/intelligence/analyze",
                         json={"fictional_for_gemini": True}).json()
    assert result["status"] == "insufficient"
    assert result["explanation"] == []
    assert client.app.state.gemini.requests == 0


@pytest.mark.parametrize(("key", "excerpt", "text"), [
    ("fake", QUOTE, "Section 31 addresses written receipts."),
    (PASSAGE.id, "This quotation has never been in the Act.", "Section 31 addresses written receipts."),
    (PASSAGE.id, QUOTE, "Section 900 introduces this rule."),
])
def test_citations_reject_unretrieved_ids_unmatched_quotes_and_wrong_sections(key, excerpt, text):
    point = ProposedPoint(title="Payment record", text=text, citations=[ProposedCitation(passage_id=key, quote=excerpt)])
    with pytest.raises(GenerationUnavailable):
        verified_points([point], {PASSAGE.id: PASSAGE})


@pytest.mark.parametrize(("failure", "message", "expected_attempts"), [
    (errors.ClientError(429, {"error": {"status": "RESOURCE_EXHAUSTED"}}), "rate limit", 1),
    (httpx2.TimeoutException("private provider detail"), "timed out", 1),
    (httpx2.ConnectError("private provider detail"), "could not be reached", 2),
    (errors.ServerError(503, {"error": {"status": "UNAVAILABLE"}}), "temporarily unavailable", 2),
    (None, "could not be validated", 1),
])
def test_gemini_provider_failures_are_safe(settings, failure, message, expected_attempts):
    class Output(BaseModel):
        value: str

    attempts = 0

    def call(**kwargs):
        nonlocal attempts
        attempts += 1
        if failure is not None:
            raise failure
        return SimpleNamespace(text='{"unexpected":"private provider detail"}')

    gemini = Gemini(settings.model_copy(update={"gemini_api_key": SecretStr("test-only")}))
    gemini.__dict__["client"] = SimpleNamespace(models=SimpleNamespace(generate_content=call))
    with pytest.raises(GenerationUnavailable, match=message) as error:
        gemini.generate("Classify the fictional text.", {}, Output)
    assert attempts == expected_attempts
    assert "private provider detail" not in str(error.value)
    with pytest.raises(GenerationUnavailable, match="unconfigured"):
        Gemini(settings).generate("Classify the fictional text.", {}, Output)


def test_api_failure_leaves_official_sources_and_no_generated_claims(client):
    register(client, "citizen", "citizen")
    login(client, "citizen", "citizen")
    value = start(client)
    client.app.state.retrieval = Retrieval()

    class Broken(ExampleGemini):
        def generate(self, *args):
            raise GenerationUnavailable("Gemini timed out.")

    client.app.state.gemini = Broken()
    path = "/api/cases/" + value["case_id"] + "/intelligence"
    response = client.post(path + "/analyze", json={"fictional_for_gemini": True}).json()
    assert response["message"] == "Gemini timed out."
    assert response["explanation"] == [] and response["sources"]
    assert client.get(path).json()["report"] is None


def test_additive_migration_preserves_existing_database_and_intake_after_restart(settings):
    engine = make_engine(settings)
    phase2 = {"document_extractions", "document_passages", "file_deletions", "case_intelligence", "assistant_turns", "evidence_reviews"}
    Base.metadata.create_all(engine, tables=[table for table in Base.metadata.sorted_tables if table.name not in phase2])
    with Session(engine) as db:
        existing = User(name="Existing User", email="existing@example.com", password_hash=PASSWORDS.hash("Fictional-Test-2026!"), role=Role.CITIZEN)
        db.add(existing)
        db.flush()
        case = Case(owner_id=existing.id, title="Phase 1 matter", description="Existing data", category="Other")
        db.add(case)
        db.flush()
        identifier = case.id
        db.commit()
    engine.dispose()

    with TestClient(create_app(settings), headers=HEADER) as client:
        login(client, "citizen", "existing")
        assert client.get("/api/cases/" + identifier).json()["title"] == "Phase 1 matter"
        case = start(client)
        intake_id = case["case_id"]
        path = "/api/cases/" + intake_id
        assert upload(client, path, "receipt.txt", b"Fictional INR 30,000 receipt", "payment").status_code == 201
        assert client.post(path + "/intelligence/answers", json={"question_key": "agreement", "answer": "I have an agreement."}).status_code == 200
        cookie = client.cookies.get("legalcase_session")

    with TestClient(create_app(settings), headers=HEADER) as client:
        client.cookies.set("legalcase_session", cookie, path="/api")
        assert client.get("/api/cases").status_code == 200
        view = client.get(path + "/intelligence").json()
        assert view["description"] == INTAKE
        assert view["interview"][0]["answer"] == "I have an agreement."
        assert view["documents"][0]["name"] == "receipt.txt"
        with client.app.state.engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA user_version").scalar_one() == SCHEMA_VERSION

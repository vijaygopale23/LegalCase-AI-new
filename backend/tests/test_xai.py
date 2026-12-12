import asyncio
from pathlib import Path
from threading import Event
from time import monotonic
from uuid import uuid4

import numpy as np
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.intelligence.matter import identify_matter
from backend.app.intelligence.xai import ExplanationUnavailable, SemanticExplanations, attribute, feature_spans
from backend.app.intelligence.xai_case import statements
from backend.app.legal.retrieval import PublicRetrieval
from backend.app.models import AuditLog, Case, Claim, Document, ProfessionalInvestigation, ProfessionalReview
from backend.tests.test_collaboration import accounts
from backend.tests.test_foundation import login, register

ROOT = Path(__file__).resolve().parents[2]
SCENARIOS = (
    ("The Pune tenant paid INR 30,000 as a security deposit. The landlord retained INR 30,000 of the deposit.",
     "The landlord returned INR 30,000 of the deposit.", "Rental deposit dispute"),
    ("I ordered furniture from the seller. The order was never delivered.",
     "The seller delivered the furniture, but it was damaged.", "Purchase or service dispute"),
    ("I purchased a laptop under warranty. The manufacturer alleges physical damage.",
     "An independent diagnostic report says the laptop stopped working due to an internal defect.",
     "Defective product and warranty service"),
)


@pytest.mark.parametrize("description,replacement,expected", SCENARIOS)
def test_counterfactual_uses_production_classifier_without_writes(client, description, replacement, expected):
    assert client.post("/api/xai/semantic", json={"query": "Deposit", "passage_id": "unknown"}).status_code == 401
    advocate = register(client, "advocate", "xai-counsel")
    login(client, "advocate", "xai-counsel")
    created = client.post("/api/advocate/cases", json={"request_id": str(uuid4()), "mode": "dispute", "description": description})
    assert created.status_code == 201, created.text
    case = created.json()
    path = "/api/xai/cases/" + case["id"]
    why = client.get(path + "/classification", params={"displayed": identify_matter(description).subtype}).json()
    assert why["subtype"] == identify_matter(description).subtype and why["matches_display"]
    options = client.get(path + "/what-if").json()
    assert options["statements"][1]["text"] == statements(description)[1][2]
    payload = {"revision": options["revision"], "statement": 1, "replacement": replacement}
    tables = (AuditLog, Case, Claim, Document, ProfessionalInvestigation, ProfessionalReview)
    with Session(client.app.state.engine) as db:
        before = [db.scalar(select(func.count()).select_from(table)) for table in tables]
    response = client.post(path + "/what-if", json=payload)
    assert response.status_code == 200, response.text
    result = response.json()
    subtype = result["comparisons"][1]
    assert subtype["original"] == identify_matter(description).subtype
    assert subtype["hypothetical"] == expected
    assert subtype["changed"] == (subtype["original"] != expected)
    assert result["hypothetical"] == replacement
    assert all(item["quote"] in replacement for item in result["hypothetical_indicators"])
    assert client.post(path + "/what-if", json={**payload, "revision": "0" * 64}).status_code == 409
    assert client.get("/api/cases/" + case["id"]).json() == case
    with Session(client.app.state.engine) as db:
        assert [db.scalar(select(func.count()).select_from(table)) for table in tables] == before
        assert db.get(Case, case["id"]).owner_id == advocate["id"]
    register(client, "citizen", "xai-other")
    login(client, "citizen", "xai-other")
    assert client.get(path + "/classification").status_code == 404
    assert client.post(path + "/what-if", json=payload).status_code == 403


def test_shared_scope_controls_xai(client):
    accounts(client)
    description = "The fictional tenant paid a rental deposit. The landlord retained INR 30,000."
    case = client.post("/api/cases", json={"title": "Fictional deposit", "category": "Civil", "description": description}).json()
    path = "/api/xai/cases/" + case["id"]
    sharing = "/api/cases/" + case["id"] + "/sharing"

    invite = client.post(sharing, json={"email": "lawyer@example.com", "messages": True, "consent": True}).json()
    login(client, "advocate", "lawyer")
    assert client.post("/api/sharing/inbox/" + invite["id"] + "/decision", json={"decision": "accept"}).status_code == 200
    assert client.get(path + "/classification").status_code == 404
    assert client.get(path + "/what-if").status_code == 404

    login(client, "citizen", "citizen")
    assert client.delete(sharing + "/" + invite["id"]).status_code == 204
    invite = client.post(sharing, json={"email": "lawyer@example.com", "description": True, "consent": True}).json()
    login(client, "advocate", "lawyer")
    assert client.post("/api/sharing/inbox/" + invite["id"] + "/decision", json={"decision": "accept"}).status_code == 200
    options = client.get(path + "/what-if")
    assert options.status_code == 200
    assert options.json()["statements"][1]["text"] in description
    assert client.get(path + "/classification").json()["subtype"] == "Rental deposit dispute"

    login(client, "citizen", "citizen")
    assert client.delete(sharing + "/" + invite["id"]).status_code == 204
    login(client, "advocate", "lawyer")
    assert client.get(path + "/classification").status_code == 404
    assert client.post(path + "/what-if", json={"revision": options.json()["revision"], "statement": 1,
                       "replacement": "The deposit was returned."}).status_code == 404


@pytest.fixture(scope="module")
def local_retrieval():
    retrieval = PublicRetrieval(ROOT / "data/legal-corpus", ROOT / "data/embedding-model")
    retrieval.prepare()
    if not retrieval.index or retrieval.index.vectors is None:
        pytest.skip("Local registered corpus and MiniLM are needed for real-model evaluation.")
    return retrieval


@pytest.mark.parametrize("question,source_key,section", (
    ("My landlord withheld my rental security deposit after handover.", "mh-rent", "55"),
    ("The laptop stopped working and the seller refused a warranty refund.", "consumer-act", "39"),
    ("Which Consumer Commission hears complaints based on consideration paid?", "consumer-jurisdiction", "3"),
))
def test_real_semantic_attribution(local_retrieval, question, source_key, section):
    index = local_retrieval.index
    candidates = [i for i, item in enumerate(index.passages)
                  if item.source_key == source_key and item.section == section]
    assert candidates
    vector = index.encoder.encode([question])[0]
    actual = index.vectors @ vector
    position = max(candidates, key=lambda i: actual[i])
    passage_id = index.passages[position].id
    ordering_before = index._search(question, (source_key,), (section,))
    service = SemanticExplanations(local_retrieval)

    async def run():
        result = await service.explain("reader-a", question, passage_id)
        cached = await service.explain("reader-a", question, passage_id)
        other = await service.explain("reader-b", question, passage_id)
        return result, cached, other

    try:
        result, cached, other = asyncio.run(run())
    finally:
        service.close()
    assert result["status"] == other["status"] == "complete", result
    assert result["score"] == pytest.approx(float(actual[position]), abs=1e-7)
    assert result["baseline"] == pytest.approx(float((index.vectors @ index.encoder.encode([""])[0])[position]), abs=1e-7)
    assert abs(result["residual"]) < 1e-7
    assert 0 < result["model_evaluations"] <= 83
    assert cached["cached"] and not other["cached"]
    assert result["features"] == cached["features"] == other["features"]
    assert ordering_before == index._search(question, (source_key,), (section,))
    values = result["features"]
    highest = max(values, key=lambda item: item["value"])
    removed = " ".join(item["text"] for item in values if item is not highest)
    single = float((index.vectors @ index.encoder.encode([removed])[0])[position])
    assert highest["removal_delta"] == pytest.approx(result["score"] - single, abs=1e-7)
    comparable = [item["removal_delta"] for item in values if item != highest]
    print(f"{source_key}/{section}: score={result['score']:.6f} baseline={result['baseline']:.6f} "
          f"residual={result['residual']:.2g} embeddings={result['model_evaluations']} ms={result['elapsed_ms']} "
          f"positive={sum(item['value'] > 0 for item in values)} negative={sum(item['value'] < 0 for item in values)} "
          f"largest-phi removal={highest['removal_delta']:.6f} random-group mean={np.mean(comparable):.6f}")


def test_budget_and_single_flight(local_retrieval):
    service = SemanticExplanations(local_retrieval)
    release = Event()
    started = Event()
    calls = []
    index = local_retrieval.index
    with pytest.raises(ExplanationUnavailable, match="time budget"):
        attribute(index, 0, "rental deposit", monotonic() - 1)
    assert feature_spans("  security  deposit  ") == [(2, 10), (12, 19)]

    def compute(version, query, passage_id, deadline):
        calls.append(passage_id)
        started.set()
        assert release.wait(3)
        return {"status": "complete"}

    service.compute = compute

    async def run():
        first = asyncio.create_task(service.explain("reader-a", "test", "public"))
        assert await asyncio.to_thread(started.wait, 3)
        same = asyncio.create_task(service.explain("reader-a", "test", "public"))
        assert (await service.explain("reader-b", "test", "public"))["status"] == "busy"
        await asyncio.sleep(0)
        release.set()
        assert [job["status"] for job in await asyncio.gather(first, same)] == ["complete", "complete"]
        assert (await service.explain("reader-a", "test", "public"))["cached"]
    try:
        asyncio.run(run())
        assert calls == ["public"]
    finally:
        release.set()
        service.close()


def test_saved_source_loads_index_on_first_explicit_request(tmp_path):
    from types import SimpleNamespace
    from threading import Lock

    corpus = tmp_path / "corpus.json"
    corpus.touch()

    class ColdRetrieval:
        lock = Lock()
        model_dir = tmp_path
        last_version = None
        index = None
        prepared = 0

        def prepare(self):
            self.prepared += 1
            self.last_version = (self.corpus.stat().st_mtime_ns, 0, 0)
            self.index = SimpleNamespace(encoder=object(), vectors=object(), passages=[])

    retrieval = ColdRetrieval()
    retrieval.corpus = corpus
    service = SemanticExplanations(retrieval)
    try:
        assert retrieval.prepared == 0
        result = asyncio.run(service.explain("fictional-user", "deposit", "old-passage"))
        assert retrieval.prepared == 1
        assert result["status"] == "unavailable"
        assert "no matching passage" in result["message"]
    finally:
        service.close()

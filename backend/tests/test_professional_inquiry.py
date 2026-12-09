from pathlib import Path
import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.main import create_app
from backend.app.models import ProfessionalInvestigation
from backend.tests.test_collaboration import accounts
from backend.tests.test_foundation import HEADER, login, register
from backend.tests.test_professional import ORDER, create, file, payload


def read(client, path):
    return payload(client.get(path + "/professional/investigation"))


def test_warranty_scope_qualified_evidence_report_and_real_public_research(client):
    register(client, "advocate", "reviewer")
    login(client, "advocate", "reviewer")
    path = create(client, mode="dispute", description=(
        "Our client purchased a laptop on 5 March 2026 for INR 65,000 with a 12-month warranty. "
        "Charging problems and shutdown developed within 18 days. An advertisement promoted the product. "
        "The manufacturer did not approve warranty service due to possible physical damage."))
    invoice = file(client, path, "purchase.txt", "Invoice SYN-333\nSeller: Fictional Computers\n"
                   "Purchase date: 5 March 2026\nLaptop purchased for INR 65,000\nWarranty: 12 months", "payment")
    file(client, path, "intake.txt", "Service job sheet\nThe laptop was inspected on 26 March 2026. "
         "The customer reported charging problems. No visible external impact damage was recorded.", "other")
    file(client, path, "response.txt", "Manufacturer email: Warranty not approved due to possible physical damage.", "other")
    value = read(client, path)
    findings = value["findings"]
    onset = next(row for row in findings if row["claim"]["atom"]["attribute"] == "onset")
    damage = [row for row in findings if row["claim"]["atom"]["attribute"] == "damage"]
    assert onset["status"] == "partially_supported" and onset["supports"]
    assert damage and all(row["status"] == "unverified" and row["character"] == "Party allegation" for row in damage)
    assert any(row["kind"] == "unresolved_discrepancy" for row in value["comparisons"])
    assert not any("disproved" in row["explanation"] for row in damage)
    assert any(row["title"] == "Cause of the malfunction" for row in value["gaps"])
    assert {"defect", "exclusion", "remedy"} <= {row["id"] for row in value["issues"]}
    assert all(row["finding_id"] in {item["claim"]["id"] for item in findings} for row in value["arguments"])
    assert any(row["supporting"] for row in value["arguments"])
    assert {"Disputed claims", "Evidence gaps", "Supporting evidence"} <= {row["label"] for row in value["graph"]["branches"]}
    assert all(row["explanation"] for row in value["graph"]["edges"])
    assert any(row["kind"] == "qualifies" and row["sources"] for row in value["graph"]["edges"])
    assert not any(row["kind"] == "contradicts" for row in value["graph"]["edges"])
    no_graph = payload(client.get(path + "/professional/investigation?graph=false"))
    assert no_graph["graph"] is None and no_graph["findings"] == findings
    assert not any(row["issue_id"] == "defect" and "65,000" in row["proposition"] for row in value["arguments"])
    assert any(row["kind"] == "passage" for row in value["graph"]["nodes"])
    for node in value["graph"]["nodes"]:
        for source in node["sources"]:
            if source["document_id"] == invoice["id"] and source["passage_id"]:
                detail = payload(client.get(path + "/documents/" + invoice["id"]))
                assert any(item["id"] == source["passage_id"] for item in detail["passages"])
    if Path(client.app.state.settings.legal_corpus_path, "corpus.json").is_file():
        sources = [source for row in value["issues"] for item in row["requirements"] for source in item["sources"]]
        assert sources and all(source["link"].startswith("https://") and source["retrieved_on"] for source in sources)
    if os.environ.get("LEGALCASE_TEST_PUBLIC_PRECEDENTS"):
        assert {"Civil Appeal 3734 of 2000", "2024 INSC 328"} == {row["citation"] for row in value["precedents"]}, value["precedents"]
        assert all(len(row["sources"]) == 3 and "Subsequent treatment" in row["limitations"] for row in value["precedents"])
    report = payload(client.post("/api/drafts", json={"case_id": path.split("/")[-1], "kind": "analysis_report"}), 201)
    assert all(word in report["body"] for word in ("Evidence verification", "Argument–Evidence Matrix",
                                                    "Cause of the malfunction", "Evidence map summary"))
    draft = "/api/drafts/" + report["id"]
    assert client.get(draft + "/export/pdf").status_code == 409
    payload(client.post(draft + "/approve", json={"revision": report["revision"], "reviewed": True}))
    assert client.get(draft + "/export/pdf").content.startswith(b"%PDF")
    assert client.get(draft + "/export/docx").content.startswith(b"PK")


def test_rental_event_comparison_review_lock_metrics_and_restart(settings):
    with TestClient(create_app(settings), headers=HEADER) as client:
        user = register(client, "advocate", "investigator")
        login(client, "advocate", "investigator")
        path = create(client, mode="dispute", location="Pune", description=(
            "The Pune tenant paid a security deposit of INR 30,000 on 3 March 2026. "
            "The tenant moved out on 26 June 2026. The keys were returned on 30 June 2026."))
        value = read(client, path)
        claim = next(row for row in value["findings"] if row["claim"]["atom"]["event"] == "handover"
                     and row["claim"]["atom"]["attribute"] == "date")
        target = claim["professional"]
        review_path = path + "/professional/investigation/reviews/" + target["id"]
        review = {"basis": target["basis"], "state": "corrected", "rationale": "Check the signed handover acknowledgment.",
                  "correction": "Confirm the key collection date with both parties.", "references": [target["sources"][0]["id"]]}
        assert client.put(review_path, json=review | {"references": ["arbitrary-document"]}).status_code == 422
        payload(client.put(review_path, json=review))
        report = payload(client.post("/api/drafts", json={"case_id": path.split("/")[-1], "kind": "case_brief"}), 201)
        file(client, path, "notes.txt", "An unrelated entry about printer supplies.")
        stable = read(client, path)
        assert not stable["stale_drafts"]
        assert any(item["professional"]["id"] == target["id"] and not item["professional"]["review"]["reconsider"]
                   for item in stable["findings"])
        receipt = file(client, path, "keys.txt", "Handover receipt: The keys were returned on 10 July 2026.", "handover")
        file(client, path, "order.txt", ORDER)
        current = read(client, path)
        assert {"payment", "handover"} <= {row["id"] for row in current["issues"]}
        assert {"Factual", "Procedural"} <= {item["category"] for item in current["events"]}
        assert any(item["title"] == "Scheduled hearing" and item["sort_date"] == "2026-06-20"
                   for item in current["events"])
        assert any(item["kind"] == "direct_conflict" and "handover" in item["title"] for item in current["comparisons"])
        assert all("move-out" not in row["title"].lower() for row in current["comparisons"])
        assert {"30 June 2026", "10 July 2026"} <= {item["date"] for item in current["events"] if item["status"] == "disputed"}
        affected = next(item for item in current["findings"] if item["professional"]["id"] == target["id"])
        assert affected["professional"]["review"]["reconsider"] and affected["professional"]["review"]["correction"] == review["correction"]
        assert affected["professional"]["review"]["references"] and any(
            source["document_id"] == receipt["id"] for link in affected["conflicts"] for source in link["sources"])
        assert client.put(review_path, json=review).status_code == 409
        assert current["changes"] and {item["id"] for item in current["stale_drafts"]} == {report["id"]}
        with Session(client.app.state.engine) as db:
            saved = db.get(ProfessionalInvestigation, (path.split("/")[-1], user["id"]))
            affected_run = next(item for item in saved.metrics if item["reused"] and item["reprocessed"])
            assert affected_run["after"] == affected_run["reused"] + affected_run["reprocessed"]
            assert affected_run["provider_calls"] == 0 and affected_run["verification_ms"] >= 0
            assert affected_run["source_cache_hits"] > 0
    with TestClient(create_app(settings), headers=HEADER) as client:
        login(client, "advocate", "investigator")
        value = read(client, path)
        assert value["changes"] and value["stale_drafts"]
        assert next(row["professional"]["review"]["rationale"] for row in value["findings"]
                    if row["professional"]["id"] == target["id"]) == review["rationale"]


def test_inquiry_selective_sharing_and_revocation(client):
    accounts(client)
    case = payload(client.post("/api/cases", json={"title": "Fictional rental", "category": "Civil",
                   "description": "SECRET_ACCOUNT landlord deposit of INR 99999999."}), 201)
    path = "/api/cases/" + case["id"]
    assert client.get(path + "/professional/investigation").status_code == 403
    allowed = file(client, path, "public-record.txt", "Fictional Pune tenant paid a security deposit of INR 30000.", "payment")
    hidden = file(client, path, "hidden.txt", "SECRET_RECORD: The tenant paid a deposit of INR 99999999.", "payment")
    invite = payload(client.post(path + "/sharing", json={"email": "lawyer@example.com", "consent": True,
        "purpose": "Inspect deposit", "document_ids": [allowed["id"]], "evidence_analysis": True, "timeline": False}), 201)
    login(client, "advocate", "other-lawyer")
    assert client.get(path + "/professional/investigation").status_code == 404

    login(client, "advocate", "lawyer")
    payload(client.post("/api/sharing/inbox/" + invite["id"] + "/decision", json={"decision": "accept"}))
    current = read(client, path)
    assert current["findings"] and not current["events"] and not current["changes"]
    assert all(secret not in str(current) for secret in (hidden["id"], "SECRET_RECORD", "SECRET_ACCOUNT", "99999999"))
    target = current["findings"][0]["professional"]
    path_review = path + "/professional/investigation/reviews/" + target["id"]
    payload(client.put(path_review, json={"basis": target["basis"], "state": "unresolved", "rationale": "Private reasoning"}))
    login(client, "citizen", "citizen")
    payload(client.put(path + "/sharing/" + invite["id"] + "/documents", json={"document_ids": []}))
    login(client, "advocate", "lawyer")
    assert "Private reasoning" not in str(read(client, path))
    assert client.get(path + "/documents/" + allowed["id"]).status_code == 404
    login(client, "citizen", "citizen")
    assert client.delete(path + "/sharing/" + invite["id"]).status_code == 204
    login(client, "advocate", "lawyer")
    assert client.get(path + "/professional/investigation").status_code == 404

def test_shared_activity_and_unread_counts_follow_current_invitation(client):
    accounts(client)
    case = payload(client.post("/api/cases", json={"title": "Synthetic tenancy", "category": "Civil",
                   "description": "A tenant reports a disputed deposit payment."}), 201)
    path = "/api/cases/" + case["id"]
    original = file(client, path, "known.txt", "Tenant paid a security deposit of INR 30000.", "payment")
    invite = payload(client.post(path + "/sharing", json={"email": "lawyer@example.com", "consent": True,
        "purpose": "Review payment", "document_ids": [original["id"]], "messages": True, "evidence_analysis": True}), 201)
    login(client, "advocate", "lawyer")
    payload(client.post("/api/sharing/inbox/" + invite["id"] + "/decision", json={"decision": "accept"}))
    assert not read(client, path)["changes"]
    login(client, "citizen", "citizen")
    new_file = file(client, path, "new-proof.txt", "Rental agreement. Monthly rent: INR 18000. Deposit: INR 30000.", "agreement")
    payload(client.put(path + "/sharing/" + invite["id"] + "/documents", json={"document_ids": [original["id"], new_file["id"]]}))
    assert client.post(path + "/threads/" + invite["id"] + "/messages", json={"body": "New fictional agreement uploaded."}).status_code == 201
    login(client, "advocate", "lawyer")
    assert next(row for row in payload(client.get("/api/sharing/inbox")) if row["id"] == invite["id"])["unread"] == 1
    assert "new-proof.txt" in str(read(client, path)["changes"])
    login(client, "citizen", "citizen")
    payload(client.put(path + "/sharing/" + invite["id"] + "/documents", json={"document_ids": [original["id"]]}))
    login(client, "advocate", "lawyer")
    reopened = read(client, path)
    assert not reopened["changes"] and "new-proof.txt" not in str(reopened)

    login(client, "citizen", "citizen")
    full = {"document_ids": [original["id"], new_file["id"]]}
    payload(client.put(path + "/sharing/" + invite["id"] + "/documents", json=full))
    login(client, "advocate", "lawyer")
    assert read(client, path)["changes"]
    login(client, "citizen", "citizen")
    payload(client.put(path + "/sharing/" + invite["id"] + "/documents", json={"document_ids": [original["id"]]}))
    payload(client.put(path + "/sharing/" + invite["id"] + "/documents", json=full))
    login(client, "advocate", "lawyer")
    assert not read(client, path)["changes"]


def test_judgment_projects_court_reasoning_and_prior_procedure(client):
    source = os.environ.get("LEGALCASE_TEST_PUBLIC_JUDGMENT")
    if not source:
        pytest.skip("Set LEGALCASE_TEST_PUBLIC_JUDGMENT to exercise the official judgment.")
    register(client, "advocate", "court")
    login(client, "advocate", "court")
    path = create(client, mode="documents")
    file(client, path, "decision.pdf", Path(source).read_bytes())
    value = read(client, path)
    assert {"Party submissions", "Court reasoning", "Operative result", "Procedural history"} <= set(value["judgment"])
    assert value["issues"] and all(item["character"] == "Issue framed in the judgment" for item in value["issues"])
    assert any(item["category"] == "Procedural" and "allow the present appeal" in item["description"]
               and item["sort_date"] == "2024-04-22" for item in value["events"])
    assert any(item["category"] == "Procedural" and item["sort_date"] == "2016-04-29" for item in value["events"])
    assert any(node["kind"] == "judicial" for node in value["graph"]["nodes"])
    assert not value["precedents"]


def test_contract_comparisons_require_matching_reference_clause_and_terms(client):
    register(client, "advocate", "contract-reader")
    login(client, "advocate", "contract-reader")
    path = create(client, mode="dispute", description="Agreement ref SYN-101. Our client reports breach of the signed service contract.")
    file(client, path, "first.txt", "Service agreement\nAgreement ref SYN-101.\n"
         "Under Clause 4 the supplier shall deliver within 10 business days of payment.")
    file(client, path, "second.txt", "Service agreement\nAgreement ref SYN-101.\n"
         "Under Clause 4 the supplier shall deliver within 20 business days of payment.")
    file(client, path, "other-reference.txt", "Service agreement\nAgreement ref SYN-102.\n"
         "Under Clause 4 the supplier shall deliver within 30 business days of payment.")
    file(client, path, "other-trigger.txt", "Service agreement\nAgreement ref SYN-101.\n"
         "Under Clause 4 the supplier shall deliver within 40 business days of signature.")
    value = read(client, path)
    relevant = [row for row in value["comparisons"] if "time allowance" in row["first"]["statement"]]
    assert len(relevant) == 1
    assert {source["title"] for side in ("first", "second") for source in relevant[0][side]["sources"]} == {
        "first.txt", "second.txt"}
    assert any(row["id"] == "obligation" for row in value["issues"])

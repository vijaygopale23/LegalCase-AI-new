from io import BytesIO
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile
import os

from defusedxml import ElementTree
import pymupdf
from fastapi.testclient import TestClient

from backend.app.main import create_app
from backend.tests.test_collaboration import accounts
from backend.tests.test_foundation import HEADER, login, register
from backend.tests.test_professional import create, file, payload

RESEARCH = "/api/advocate/research"
STUDIO = "/api/advocate/studio"
WARRANTY = ("A manufacturer refused warranty service for a laptop because it suspects physical damage. "
            "The initial service centre job sheet does not record visible external damage.")


def test_investigation_report_section_selection_preserves_required_material(client):
    register(client, "advocate", "report-author")
    login(client, "advocate", "report-author")
    prepared = payload(client.post(STUDIO + "/prepare", json={"kind": "analysis_report"}))
    assert "Chronology" in prepared["template"]["optional_sections"]
    request = {"kind": "analysis_report", "request_id": str(uuid4())}
    invalid = client.post(STUDIO + "/drafts", json=request | {"omit_sections": ["Evidence and competing positions"]})
    assert invalid.status_code == 422
    selected = payload(client.post(STUDIO + "/drafts", json=request | {"omit_sections": ["Chronology"]}), 201)
    sections = {item["heading"] for item in selected["details"]["sections"]}
    assert "Chronology" not in sections and "Evidence and competing positions" in sections
    assert not selected["stale_sections"]
    reopened = payload(client.get(STUDIO + "/drafts/" + selected["id"]))
    assert reopened["details"]["sections"] == selected["details"]["sections"]
    case = create(client, mode="dispute", description=WARRANTY)
    linked = payload(client.post(STUDIO + "/drafts", json=request | {"request_id": str(uuid4()),
                     "case_id": case.split("/")[-1], "omit_sections": ["Chronology"]}), 201)
    route = "/api/drafts/" + linked["id"]
    assert client.get(route + "/export/pdf").status_code == 409
    payload(client.post(route + "/approve", json={"revision": linked["revision"], "reviewed": True}))
    assert client.get(route + "/export/pdf").content.startswith(b"%PDF")
    assert client.get(route + "/export/docx").content.startswith(b"PK")


def question(client, conversation, text, mode="general", case_id=None):
    return payload(client.post(conversation + "/turns", json={"request_id": str(uuid4()), "question": text,
                   "mode": mode, "case_id": case_id}), 201)


def test_independent_research_followup_sources_judgment_comparison_and_memo(client):
    register(client, "advocate", "librarian")
    login(client, "advocate", "librarian")
    conv = payload(client.post(RESEARCH + "/conversations", json={}), 201)
    path = RESEARCH + "/conversations/" + conv["id"]
    first = question(client, path, WARRANTY + " What legal issues should I investigate?")
    assert first["case_id"] is None
    assert "diagnostic evidence" in str(first["response"]["sections"])
    sources = first["response"]["sources"]
    if Path(client.app.state.settings.legal_corpus_path, "corpus.json").exists():
        assert any(source["section"] == "2" and source["context"] and source["verification"] for source in sources)
    follow = question(client, path, "Can the initial inspection record alone disprove the company's allegation?")
    assert follow["response"]["domain"] == "consumer"
    assert any("Internal damage can remain possible" in item["text"] for item in follow["response"]["sections"])
    rent = question(client, path, "What is needed to recover a rental security deposit in Pune?")
    assert rent["response"]["domain"] == "rental" and "handover" in str(rent["response"]["sections"])
    historical = question(client, path, "Research deficiency of service under the Consumer Protection Act 1986.")
    assert any(item["id"] == "version" for item in historical["response"]["sections"])
    assert not any("2019" in item["title"] for item in historical["response"]["sources"])
    if os.environ.get("LEGALCASE_TEST_HISTORICAL_ACT"):
        assert any("1986" in item["title"] and item["section"] == "2" for item in historical["response"]["sources"])
    unsupported = question(client, path, "What are the rules for patents in Canada?")
    assert not unsupported["response"]["sources"]
    first_case = question(client, path, "Find Maruti Udyog v Susheel Kumar Gabgotra.", "judgment")
    second_case = question(client, path, "Find 2024 INSC 328.", "judgment")
    comparison = question(client, path, "Compare both judgments and their material distinctions.", "judgment")
    if os.environ.get("LEGALCASE_TEST_PUBLIC_PRECEDENTS"):
        assert first_case["response"]["judgments"] and second_case["response"]["judgments"]
        assert len(comparison["response"]["judgments"]) == 2
        assert any(item["id"] == "comparison" and len(item["sources"]) == 2 for item in comparison["response"]["sections"])
    assert len(payload(client.get(path))["turns"]) == 8
    assert payload(client.get(RESEARCH + "/conversations?q=inspection"))
    payload(client.patch(path, json={"title": "Warranty authorities"}))
    memo = payload(client.post(RESEARCH + "/memorandum", json={"request_id": str(uuid4()), "turn_id": first["id"]}), 201)
    draft = payload(client.get(STUDIO + "/drafts/" + memo["id"]))
    assert draft["details"]["memo"] and "Research objective" in draft["body"]
    export = "/api/drafts/" + memo["id"]
    assert client.get(export + "/export/pdf").status_code == 409
    pdf = client.get(export + "/export/pdf?working=true")
    assert pdf.status_code == 200
    with pymupdf.open(stream=pdf.content) as document:
        assert "WORKING DRAFT" in document[0].get_text()
    payload(client.post(export + "/approve", json={"revision": draft["revision"], "reviewed": True}))
    word = client.get(export + "/export/docx")
    assert word.content.startswith(b"PK")
    if sample := os.environ.get("LEGALCASE_STUDIO_EXPORT_QA"):
        folder = Path(sample)
        folder.mkdir(exist_ok=True, parents=True)
        (folder / "research-memo.pdf").write_bytes(pdf.content)
        (folder / "research-memo.docx").write_bytes(word.content)
    register(client, "advocate", "outsider")
    login(client, "advocate", "outsider")
    assert client.get(path).status_code == 404
    assert client.get(export + "/export/pdf").status_code == 404


def test_independent_notice_edit_regeneration_approved_and_linked_case(settings):
    with TestClient(create_app(settings), headers=HEADER) as client:
        register(client, "advocate", "drafter")
        login(client, "advocate", "drafter")
        instruction = ("Draft a legal notice seeking return of INR 30,000 security deposit withheld by a landlord after key handover. "
                       "Please request a reply within 15 days.")
        prepared = payload(client.post(STUDIO + "/prepare", json={"instruction": instruction}))
        assert prepared["template"]["key"] == "notice" and prepared["fields"]["response_days"] == "15"
        assert client.post(STUDIO + "/prepare", json={"instruction": "Draft a bail application."}).status_code == 422
        first = payload(client.post(STUDIO + "/drafts", json={"request_id": str(uuid4()), "instruction": instruction,
                        "fields": {"client": "Fictional Tenant", "recipient": "Fictional Owner"}}), 201)
        assert first["case_id"] is None and "INR 30,000" in first["body"]
        assert "Draft a legal notice" not in first["body"] and "security deposit withheld by a landlord" in first["body"]
        assert any(item["status"] == "Missing information" for item in first["validation"])
        endpoint = STUDIO + "/drafts/" + first["id"]
        saved = payload(client.put(endpoint, json={"title": "Deposit demand for review", "revision": 1,
                        "sections": {"2": "My reviewed chronology of the material facts."},
                        "fields": {"response_days": "21"}}))
        assert saved["manual_sections"] == ["2"]
        assert client.post(endpoint + "/regenerate", json={"revision": saved["revision"], "section": "2"}).status_code == 409
        regenerated = payload(client.post(endpoint + "/regenerate", json={"revision": saved["revision"], "section": "5"}))
        assert "21 days" in regenerated["body"] and "My reviewed chronology" in regenerated["body"]
        case = create(client, mode="dispute", description="The tenant paid a rental security deposit in Pune.")
        case_id = case.rsplit("/", 1)[-1]
        linked = payload(client.post(endpoint + "/link", json={"case_id": case_id, "revision": regenerated["revision"], "confirmed": True}))
        assert linked["case_id"] == case_id
        draft_path = "/api/drafts/" + first["id"]
        payload(client.post(draft_path + "/approve", json={"revision": linked["revision"], "reviewed": True}))
        pdf, word = (client.get(draft_path + "/export/" + item) for item in ("pdf", "docx"))
        assert pdf.status_code == word.status_code == 200
        with pymupdf.open(stream=pdf.content) as document:
            assert "21 days" in " ".join(page.get_text() for page in document)
        with ZipFile(BytesIO(word.content)) as archive:
            assert archive.testzip() is None
            assert "My reviewed chronology" in "".join(ElementTree.fromstring(archive.read("word/document.xml")).itertext())
        sample = os.environ.get("LEGALCASE_STUDIO_EXPORT_QA")
        if sample:
            folder = Path(sample)
            folder.mkdir(exist_ok=True, parents=True)
            (folder / "deposit-notice.pdf").write_bytes(pdf.content)
            (folder / "deposit-notice.docx").write_bytes(word.content)
    with TestClient(create_app(settings), headers=HEADER) as client:
        login(client, "advocate", "drafter")
        restarted = payload(client.get(endpoint))
        assert restarted["approved"] and restarted["review"]["reviewer"]
        assert restarted["case_id"] == case_id and "My reviewed chronology" in restarted["body"]


def test_scoped_case_research_finding_review_annexure_and_reconsideration(client):
    accounts(client)
    case = payload(client.post("/api/cases", json={"title": "Private warranty research", "category": "Consumer",
                   "description": "SECRET_ACCOUNT and warranty for a laptop."}), 201)
    case_path = "/api/cases/" + case["id"]
    visible = file(client, case_path, "authorized.txt", "Service job sheet: The laptop was inspected on 5 May 2026. Charging issues reported.")
    hidden = file(client, case_path, "hidden.txt", "SECRET_RECORD. Confidential diagnostic test.")
    shared = payload(client.post(case_path + "/sharing", json={"email": "lawyer@example.com", "consent": True,
        "purpose": "Inspect service record", "document_ids": [visible["id"]], "evidence_analysis": True, "timeline": True}), 201)
    login(client, "advocate", "lawyer")
    payload(client.post("/api/sharing/inbox/" + shared["id"] + "/decision", json={"decision": "accept"}))
    conv = payload(client.post(RESEARCH + "/conversations", json={}), 201)
    chat = RESEARCH + "/conversations/" + conv["id"]
    turn = question(client, chat, "Which warranty terms and evidence should we check?", "case", case["id"])
    assert "SECRET_ACCOUNT" not in str(turn) and "SECRET_RECORD" not in str(turn)
    assert any(item["id"].startswith("case-") for item in turn["response"]["sections"])
    find_url = RESEARCH + "/cases/" + case["id"] + "/findings"
    selected = turn["response"]["sections"][0]
    finding = payload(client.post(find_url, json={"turn_id": turn["id"], "selection": selected["id"],
                      "comments": "Review the contractual exclusion."}), 201)
    reviewed = payload(client.put(find_url + "/" + finding["id"] + "/review",
                                  json={"state": "unresolved", "reasoning": "Need the full warranty."}))
    assert reviewed["reviews"][0]["state"] == "unresolved"
    preview = payload(client.post(STUDIO + "/prepare", json={"case_id": case["id"], "kind": "consumer_complaint"}))
    assert preview["template"]["authority"] and [item["id"] for item in preview["documents"]] == [visible["id"]]
    body = {"case_id": case["id"], "kind": "consumer_complaint", "request_id": str(uuid4()), "annexures": [hidden["id"]]}
    assert client.post(STUDIO + "/drafts", json=body).status_code == 422
    draft = payload(client.post(STUDIO + "/drafts", json=body | {"annexures": [visible["id"]]}), 201)
    assert "Pecuniary jurisdiction" in draft["body"] and "12. Verification" in draft["body"]
    assert "authorized.txt" in draft["body"] and "hidden.txt" not in draft["body"]
    if sample := os.environ.get("LEGALCASE_STUDIO_EXPORT_QA"):
        for format in ("pdf", "docx"):
            export = client.get(f"/api/drafts/{draft['id']}/export/{format}?working=true")
            assert export.status_code == 200
            (Path(sample) / ("consumer-complaint." + format)).write_bytes(export.content)
    login(client, "citizen", "citizen")
    assert client.get(STUDIO + "/drafts/" + draft["id"]).status_code == 403
    payload(client.put(case_path + "/sharing/" + shared["id"] + "/documents", json={"document_ids": []}))
    login(client, "advocate", "lawyer")
    assert not payload(client.get(chat))["turns"]
    assert not payload(client.get(find_url))
    assert client.get(STUDIO + "/drafts/" + draft["id"]).status_code == 404
    assert client.get("/api/drafts/" + draft["id"] + "/export/pdf?working=true").status_code == 404


def test_updated_evidence_flags_case_draft_sections_without_replacing_edits(client):
    register(client, "advocate", "updates")
    login(client, "advocate", "updates")
    case_path = create(client, mode="dispute", description="A Pune tenant paid a security deposit of INR 30,000. The keys were returned on 30 June 2026.")
    case_id = case_path.rsplit("/", 1)[-1]
    draft = payload(client.post(STUDIO + "/drafts", json={"case_id": case_id, "request_id": str(uuid4()), "kind": "chronology"}), 201)
    path = STUDIO + "/drafts/" + draft["id"]
    saved = payload(client.put(path, json={"revision": draft["revision"], "title": draft["title"],
                        "sections": {"2": "Preserve this manual supporting-notes section."}}))
    file(client, case_path, "handover.txt", "Signed handover receipt: The keys were returned on 10 July 2026.", "handover")
    reread = payload(client.get(path))
    assert {item["id"] for item in reread["stale_sections"]} == {"1"}
    updated = payload(client.post(path + "/regenerate", json={"revision": saved["revision"], "section": "1"}))
    assert "10 July 2026" in updated["body"] and "Preserve this manual supporting-notes section." in updated["body"]

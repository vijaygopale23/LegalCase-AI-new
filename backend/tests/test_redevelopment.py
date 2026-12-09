from pathlib import Path
from uuid import uuid4

from backend.app.drafting.advocate_studio import instructions_for
from backend.app.intelligence.investigation.extract import Origin, extract
from backend.app.intelligence.legal_intent import latest_report_status
from backend.app.intelligence.matter import identify_matter
from backend.app.intelligence.numbers import monetary_facts, normalize_money
from backend.app.workbench.types import Source
from backend.tests.test_advocate_studio import question
from backend.tests.test_citizen_readiness import rec
from backend.tests.test_foundation import login, register
from backend.tests.test_investigation import evidence
from backend.tests.test_preparation import citizen, prepare
from backend.tests.test_professional import create, file, payload
from evaluation.fixtures import DOCUMENTS, WARRANTY_ACCOUNT, generate


def test_currencies_units_and_financial_purposes_are_distinct():
    assert normalize_money("₹1,45,233.70") == "INR 145233.70"
    assert normalize_money("one lakh seventy-five thousand rupees") == "INR 175000.00"
    assert normalize_money("INR 2.25 crore") == "INR 22500000.00"
    assert normalize_money("12 months") is None
    assert normalize_money("Rs. 12 months") is None
    assert normalize_money("INR 12,34") is None
    text = ("Monthly rent is ₹18,500 and the security deposit is INR 55,500. "
            "The tenant asks for compensation of ₹2 lakh. The response period is 15 days.")
    row = Origin(Source(id="case", kind="case", title="Test account", quote=text), "deposit", "rental property", "Tenant")
    typed = {(atom.event, atom.normalized) for atom in extract(row) if atom.attribute == "amount"}
    assert typed == {("rent", "INR 18500.00"), ("deposit", "INR 55500.00"), ("compensation", "INR 200000.00")}
    assert monetary_facts("Reference N14, 2 service visits, 18 days and a 12-month warranty.") == []
    assert identify_matter("My employer withheld wages").key == "employment"
    assert identify_matter("Boundary dispute involving a title deed").key == "property"
    assert identify_matter("An unpaid invoice and money recovery claim").key == "financial"


def test_new_warranty_terms_update_citizen_evidence_and_case_diff(client, tmp_path):
    citizen(client)
    path = prepare(client, WARRANTY_ACCOUNT, location="Pune")
    generate(tmp_path)
    from backend.tests.test_documents import upload
    for name in ("Purchase Invoice.pdf", "Service Job Sheet.docx", "Email Conversation.txt", "Technical Diagnostic Report.pdf"):
        payload(upload(client, path, name, (tmp_path / name).read_bytes()), 201)
    base = evidence(client, path)
    assert any(x["title"] == "Applicable warranty terms" for x in base["gaps"])
    assert not any(x["kind"] == "direct_conflict" for x in base["discrepancies"])
    assert any(x["claim"]["atom"]["normalized"] == "INR 65000.00" for x in base["findings"])
    terms = rec(client, path, "Warranty Terms.txt", DOCUMENTS["Warranty Terms.txt"][2])
    updated = evidence(client, path)
    assert not any(x["title"] == "Applicable warranty terms" for x in updated["gaps"])
    assert any(x["claim"]["atom"]["attribute"] == "exclusion" and
               x["claim"]["sources"][0]["document_id"] == terms for x in updated["findings"])
    assert not any(x["claim"]["atom"]["event"] in ("deposit", "rent") for x in updated["findings"])
    prepared = payload(client.get(path + "/document-intelligence"))
    assert next(x for x in prepared["checklist"] if x["key"] == "warranty")["status"] == "available"
    assert any("Warranty terms and the technical examination" in row["label"] for row in prepared["findings"])
    updates = client.get(path + "/living-updates")
    assert updates.status_code == 200 and "Recorded warranty terms" in updates.text


def test_scoped_professional_research_and_labelled_draft_fields(client):
    register(client, "advocate", "typed-law")
    login(client, "advocate", "typed-law")
    case = create(client, mode="dispute", description=WARRANTY_ACCOUNT + "\nPrivate unrelated note: DO_NOT_REPEAT_THIS.", location="Pune")
    for name in ("Purchase Invoice.pdf", "Warranty Terms.txt", "Technical Diagnostic Report.pdf"):
        file(client, case, name.rsplit(".", 1)[0] + ".txt", DOCUMENTS[name][2])
    chat = "/api/advocate/research/conversations"
    path = chat + "/" + payload(client.post(chat, json={}), 201)["id"]
    case_id = case.rsplit("/", 1)[1]
    answer = question(client, path, "Does the warranty exclude accidental physical damage, and which commission has jurisdiction?",
                      mode="case", case_id=case_id)["response"]
    assert "DO_NOT_REPEAT_THIS" not in str(answer)
    assert "faults caused by accidental physical damage" in str(answer)
    index = Path(client.app.state.settings.legal_corpus_path) / "corpus.json"
    if index.exists():
        assert any(row["id"] == "consideration-tier" for row in answer["sections"])
    unsupported = question(client, path, "Explain Section 999 of the Consumer Protection Act, 2019.")["response"]
    assert any(row["id"] == "unverified-provision" for row in unsupported["sections"])
    assert not unsupported["sources"]
    fields = instructions_for("Draft a legal notice. Recipient: Green Repairs; Client: Meera Sen; "
                              "Relief: Return the purchase price; Response days: 15 days; Valuation: INR 74,500")
    assert {key: fields[key] for key in ("recipient", "client", "relief", "response_days", "valuation")} == {
        "recipient": "Green Repairs", "client": "Meera Sen", "relief": "Return the purchase price",
        "response_days": "15", "valuation": "INR 74,500"}
    assert latest_report_status(["I received the technical report.", "I have not received the company’s diagnostic report."]) == "missing"

"""Prepare the fictional examiner accounts using development application workflows."""

import argparse
import secrets
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.config import ROOT, load_settings
from backend.app.main import create_app
from backend.app.models import DiscoveryFixtureAccount, User

ACCOUNTS = {
    "citizen": ("citizen.presentation@example.com", "Arjun Mehta · Demo"),
    "advocate": ("advocate.presentation@example.com", "Adv. Riya Sharma · Demo"),
}
HEADER = {"X-LegalCase-Request": "1"}
NS = uuid5(NAMESPACE_URL, "LegalCase-AI presentation fixtures v1")
RENT = "Rental Security Deposit Recovery Dispute"
LAPTOP = "Laptop Warranty Service Denial"
FURNITURE = "Furniture Non-Delivery and Refund Dispute"
ORIGINAL = "The furniture was never delivered."
HYPOTHETICAL = "The furniture was delivered, but the bed and wardrobe were damaged when they arrived."
GEMINI = ("I purchased a laptop for ₹65,000. It had charging problems within 18 days. "
          "The warranty provider suspects physical damage. What can I do?")

CASES = {
    RENT: ("Tenant: Arjun Mehta. Landlord: Kiran Desai. I rented a flat in Pune, Maharashtra. "
           "I paid a security deposit of INR 30,000 on 3 March 2026. I moved out on 26 June 2026. "
           "The keys were returned on 30 June 2026. The landlord has not returned the security deposit.",
           "Return the INR 30,000 security deposit and confirm any claimed deductions in writing."),
    LAPTOP: ("I purchased a laptop in Pune, Maharashtra on 10 September 2026 for INR 65,000 with a 12-month warranty. "
             "Charging problems and unexpected shutdowns began within 18 days. The manufacturer refused warranty service "
             "because it alleged possible physical damage. I dispute that explanation.",
             "Request reconsideration and a warranty repair or other appropriate remedy."),
    FURNITURE: ("I purchased a bed and wardrobe from Cedar Home Furnishings in Pune, Maharashtra on 5 November 2026. "
                "I paid INR 25,000 to the seller. " + ORIGINAL +
                " I followed up with the seller and requested a refund.",
                "Request return of the INR 25,000 paid for the furniture."),
}
FILES = {
    RENT: [
        ("Rental agreement", "agreement", "Landlord: Kiran Desai\nTenant: Arjun Mehta\nProperty: Cedar Flat, Pune, Maharashtra.\nAgreement signed on 3 March 2026.\nThe tenant shall pay a security deposit of INR 30,000. Refund is due within 30 days after key handover, subject to documented deductions."),
        ("Deposit receipt", "payment", "Security deposit receipt R-300.\nThe tenant paid a security deposit of INR 30,000 on 3 March 2026.\nTransaction ID: DEMO-R300."),
        ("Bank transfer record", "payment", "On 3 March 2026, Arjun Mehta paid a security deposit of INR 30,000 by bank transfer.\nTransaction ID: DEMO-R300. Beneficiary: Kiran Desai."),
        ("Tenant handover message", "handover", "Tenant: Arjun Mehta.\nThe tenant moved out on 26 June 2026.\nThe tenant states that the keys were returned on 30 June 2026.\nA jointly signed condition report is not attached."),
        ("Refund request", "communication", "From: Arjun Mehta. To: Kiran Desai.\nDated 12 August 2026. Please return my INR 30,000 security deposit or send a written breakdown of any claimed deductions."),
    ],
    LAPTOP: [
        ("Laptop invoice", "payment", "Invoice DEMO-L650\nSeller: Deccan Devices\nProduct: laptop\nPurchase date: 10 September 2026\nThe laptop was purchased for INR 65,000.\nWarranty: 12 months."),
        ("Warranty terms", "agreement", "Deccan Devices written warranty terms\n12-month limited warranty from date of purchase, covering manufacturing defects.\nPhysical damage caused after purchase is excluded."),
        ("Service centre job sheet", "other", "Service job sheet DEMO-L650\nThe laptop was inspected on 30 September 2026.\nThe customer reported charging problems and shutdowns. No visible external impact damage was recorded."),
        ("Warranty rejection", "communication", "Manufacturer email dated 7 October 2026: Warranty not approved due to possible physical damage. No photograph or bench-test report was attached."),
        ("Support correspondence", "communication", "On 9 October 2026 the customer requested written reconsideration and the specific exclusion relied on. The provider acknowledged the request without issuing a new decision."),
    ],
    FURNITURE: [
        ("Furniture purchase order", "agreement", "Cedar Home Furnishings purchase order DEMO-F250.\nOrder date: 5 November 2026. Items: one bed and one wardrobe.\nDelivery deadline: 20 November 2026.\nAgreed price: INR 25,000."),
        ("Furniture payment receipt", "payment", "Receipt DEMO-F250\nThe customer paid INR 25,000 on 5 November 2026 for the bed and wardrobe."),
        ("Furniture purchase invoice", "payment", "Cedar Home Furnishings invoice DEMO-F250, 5 November 2026.\nThe furniture was purchased for INR 25,000.\nItems: bed and wardrobe."),
        ("WhatsApp delivery correspondence", "communication", "Seller, 20 November 2026: The furniture has not been dispatched.\nCustomer, 23 November 2026: The order was not delivered. Please confirm a delivery date.\nSeller, 24 November 2026: We have no revised date."),
        ("Furniture refund request", "communication", "27 November 2026. The seller did not deliver the bed and wardrobe. Please refund the INR 25,000 already paid and confirm the payment date in writing."),
    ],
}
COUNTERSTATEMENT = ("Landlord handover statement", "handover",
                    "Landlord: Kiran Desai.\nThe tenant paid a security deposit of INR 30,000 on 3 March 2026.\n"
                    "The keys were returned on 10 July 2026.\nThe landlord confirms that no refund has been issued.")
DIAGNOSIS = ("Independent diagnostic report", "other",
             "Fictional Technical Diagnostic Report\nInspection date: 19 October 2026\nDevice: laptop DEMO-L650.\n"
             "Findings: A faulty charging controller caused the reported charging problem.\n"
             "Observed damage: No internal or external physical damage was detected during the inspection.\n"
             "Diagnostic findings: The charging controller failed the bench test.")
OPTIONAL_EVIDENCE = (
    "FICTIONAL ACADEMIC DEMONSTRATION\n"
    "From: Arjun Mehta\nTo: Kiran Desai\nDated: 28 June 2026\n"
    "Subject: Proposed handover appointment\n"
    "Could we meet at the Pune flat on 30 June 2026 at 5 p.m. for key handover? "
    "Please confirm. No reply or proof of the actual handover accompanies this record.\n"
)


def token(*parts):
    return str(uuid5(NS, "/".join(parts)))


def api(client, path, method="GET", **kwargs):
    reply = client.request(method, "/api" + path, **kwargs)
    if not reply.is_success:
        raise RuntimeError(f"{method} {path}: {reply.status_code} {reply.text[:420]}")
    if reply.headers.get("content-type", "").startswith("application/json"):
        return reply.json()
    return reply.content


def login(client, role, password):
    payload = {"email": ACCOUNTS[role][0], "password": password}
    return api(client, "/auth/login/" + role, "POST", json=payload)


def accounts(owner, counsel, engine, passwords):
    result = {}
    for role, client in (("citizen", owner), ("advocate", counsel)):
        email, name = ACCOUNTS[role]
        password = passwords[role]
        with Session(engine) as db:
            existing = db.scalar(select(User).where(User.email == email))
            if existing and (existing.name != name or not db.get(DiscoveryFixtureAccount, existing.id)):
                raise RuntimeError(f"An unmarked account already uses {email}.")
        if not existing:
            fields = {"name": name, "email": email, "password": password}
            if role == "advocate":
                fields.update(enrolment_number="FICTIONAL/PRESENTATION/2026", bar_council="Fictional academic fixture")
            account = api(client, "/auth/register/" + role, "POST", json=fields)
            with Session(engine) as db:
                db.add(DiscoveryFixtureAccount(user_id=account["id"]))
                db.commit()
        result[role] = login(client, role, password)
        profile = {"name": name, "email": email, "location": "Pune, Maharashtra", "language": "en"}
        if role == "advocate":
            profile.update(practice="Consumer protection, residential tenancies and civil disputes", experience=6,
                           introduction="Fictional academic demonstration profile.")
        api(client, "/account/profile", "PUT", json=profile)
    if result["advocate"]["verification_status"] == "pending":
        from scripts.seed_demo import ADMIN_PASSWORD
        admin = TestClient(owner.app, headers=HEADER)
        try:
            api(admin, "/auth/login/admin", "POST", json={"email": "admin.demo@example.com", "password": ADMIN_PASSWORD})
            api(admin, "/admin/advocates/" + result["advocate"]["id"] + "/verify", "POST")
        finally:
            admin.close()
    api(counsel, "/account/professional-profile", "PUT", json={
        "jurisdiction": "Maharashtra", "practice_areas": ["consumer", "rental", "property", "civil"],
        "expertise": ["product warranty", "rental deposit", "key handover", "consumer complaint"],
        "languages": ["English", "Marathi", "Hindi"], "qualifications": ["LL.B. (fictional academic profile)"],
        "accepts_requests": True,
    })
    return result["advocate"]["id"]


def make_case(client, role, title):
    description, outcome = CASES[title]
    fields = {"title": title, "description": description, "location": "Pune, Maharashtra",
              "request_id": token(role, title)}
    if role == "citizen":
        return api(client, "/assistant/preparation", "POST", json=fields | {"outcome": outcome})["id"]
    return api(client, "/advocate/cases", "POST", json=fields | {"mode": "dispute", "client": "Arjun Mehta",
                                                               "objective": outcome})["id"]


def upload(client, path, files):
    existing = {item["original_name"]: item["id"] for item in api(client, path + "/documents")}
    for title, kind, text in files:
        name = title + ".txt"
        if name not in existing:
            row = api(client, path + "/documents", "POST", params={"name": name, "kind": kind},
                      content=("FICTIONAL ACADEMIC DEMONSTRATION\n" + text + "\n").encode())
            existing[name] = row["id"]
    return existing


def share(owner, counsel, path, case_id, advocate_id, document_ids):
    directory = api(owner, "/advocate-directory", params={"case_id": case_id, "q": "Riya Sharma"})
    candidate = next(item for item in directory["profiles"] if item["id"] == advocate_id)
    linked = candidate["connection"]
    if not linked:
        linked = api(owner, f"/advocate-directory/{advocate_id}/requests/{case_id}", "POST", json={
            "consent": True, "purpose": "Fictional case review for an academic demonstration.",
            "share_identity": True, "description": True, "summary": True, "interview": True,
            "messages": True, "evidence_requests": True, "evidence_analysis": True, "timeline": True,
            "resolution": True, "document_ids": list(document_ids),
        })
    if linked["status"] == "pending":
        api(counsel, f"/sharing/inbox/{linked['id']}/decision", "POST", json={"decision": "accept"})
    assert api(counsel, path)["can_edit"] is False
    return linked["id"]


def chat(client, root, title, questions, role, case_id=None):
    existing = api(client, root)
    row = next((item for item in existing if item["title"] == title), None)
    if row is None:
        row = api(client, root, "POST", json={"title": title})
    for index, question in enumerate(questions):
        key = token(role, title, str(index))
        path = root + "/" + row["id"]
        turns = api(client, path)["turns"]
        if any(turn["request_id"] == key and turn.get("status", "complete") == "complete" for turn in turns):
            continue
        fields = {"fictional": question == GEMINI} if role == "citizen" else {
            "mode": "case" if case_id else "general", "case_id": case_id,
        }
        response = api(client, path + "/turns", "POST", json={"request_id": key, "question": question, **fields})
        assert response.get("status", "complete") == "complete" and response["response"], title
    final = api(client, root + "/" + row["id"])
    print(title, row["id"], [(turn["response"].get("mode", turn["response"].get("method")),
                               len(turn["response"].get("sources", [])), len(turn["response"].get("judgments", [])))
                              for turn in final["turns"]], flush=True)


def load_passwords(path: Path):
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("x", encoding="utf-8") as file:
            for role in ACCOUNTS:
                file.write(f"{role}={secrets.token_urlsafe(20)}\n")
    return dict(line.split("=", 1) for line in path.read_text(encoding="utf-8").splitlines())


def seed_cases(owner, counsel, advocate_id):
    paths = {}
    for title in CASES:
        case_id = make_case(owner, "citizen", title)
        path = "/cases/" + case_id
        paths[title] = path
        docs = upload(owner, path, FILES[title])
        api(owner, path + "/investigation")
        if title == FURNITURE:
            continue
        invite = share(owner, counsel, path, case_id, advocate_id, docs.values())
        thread = f"{path}/threads/{invite}"
        assert api(counsel, path + "/documents")
        professional = api(counsel, path + "/professional/investigation")
        late_file = COUNTERSTATEMENT if title == RENT else DIAGNOSIS
        if late_file[0] + ".txt" not in docs:
            if title == RENT:
                claim = next(row for row in professional["findings"]
                             if row["claim"]["atom"]["event"] == "handover" and row["claim"]["atom"]["attribute"] == "date")
                target = claim["professional"]
                if not target["review"]:
                    api(counsel, path + "/professional/investigation/reviews/" + target["id"], "PUT", json={
                        "basis": target["basis"], "state": "unresolved",
                        "references": [target["sources"][0]["id"]],
                        "rationale": "The tenant records 30 June. Confirm the date with both parties and obtain any signed handover acknowledgement.",
                    })
            docs = upload(owner, path, [late_file])
        invitation = next(row for row in api(owner, path + "/sharing") if row["id"] == invite)
        permitted = invitation["selection"]["document_ids"]
        late_id = docs[late_file[0] + ".txt"]
        if late_id not in permitted:
            api(owner, f"{path}/sharing/{invite}/documents", "PUT", json={"document_ids": [*permitted, late_id]})
        professional = api(counsel, path + "/professional/investigation")
        own_findings = api(owner, path + "/investigation")
        updates = api(owner, path + "/living-updates")
        print(title, case_id, "documents", len(docs), "findings", len(own_findings["findings"]), "professional", len(professional["findings"]),
              "comparisons", [(row["kind"], row["title"]) for row in professional["comparisons"]],
              "updates", len(updates["updates"]), "review reconsideration",
              sum(bool(row["professional"]["review"] and row["professional"]["review"]["reconsider"]) for row in professional["findings"]),
              flush=True)
        populate_thread(owner, counsel, thread, title, docs)
    independent = "/cases/" + make_case(counsel, "advocate", FURNITURE)
    upload(counsel, independent, FILES[FURNITURE])
    result = api(counsel, independent + "/professional/investigation")
    assert result["graph"]["nodes"] and result["findings"]
    model = api(counsel, "/xai" + independent + "/what-if")
    selection = next(item["id"] for item in model["statements"] if item["text"] == ORIGINAL)
    what_if = api(counsel, "/xai" + independent + "/what-if", "POST", json={
        "revision": model["revision"], "statement": selection, "replacement": HYPOTHETICAL,
    })
    print("Independent furniture", independent, "What-if", what_if["comparisons"], flush=True)
    assert any(item["field"] == "Subtype" and item["changed"] for item in what_if["comparisons"])
    for client, path in ((owner, paths[RENT]), (counsel, independent)):
        result = api(client, "/xai" + path + "/classification")
        print("Classification", result["subtype"], len(result["signals"]), flush=True)
    return paths, independent


MESSAGES = {
    RENT: (
        "I would like help recovering my INR 30,000 rental deposit. The landlord has not returned it.",
        "I can access the shared records. Which document records when the keys were returned?",
        "The tenant handover message records 30 June. I have also shared the deposit receipt and bank transfer record.",
        "The landlord's statement gives 10 July. Please keep the original messages and look for an acknowledgement signed by both parties.",
        "I have the dated refund request, but I do not have a jointly signed condition report.",
        "I will prepare a working refund demand that identifies the disputed date and requests a written explanation of any deduction.",
    ),
    LAPTOP: (
        "The warranty provider denied service on the laptop because it alleged possible physical damage.",
        "Please keep the written warranty decision and share the diagnostic report. A job sheet limited to external inspection leaves the internal cause open.",
        "The new report records a charging-controller fault. I have shared it for review.",
        "I will compare the two inspections and record their limits before preparing the working complaint.",
    ),
}


def populate_thread(owner, counsel, thread, title, docs):
    for index, message in enumerate(MESSAGES[title]):
        api(owner if index % 2 == 0 else counsel, thread + "/messages", "POST",
            json={"body": message, "client_id": token(title, "message", str(index))})
    if title != LAPTOP:
        return
    labels = ["Independent diagnostic report", "Any original inspection photographs"]
    request = next((row for row in api(counsel, thread + "/checklists")
                    if [item["label"] for item in row["items"]] == labels), None)
    if request is None:
        request = api(counsel, thread + "/checklists", "POST", json={
            "items": labels,
            "purpose": "Review what the available inspection establishes.",
            "issue": "Warranty exclusion", "gap": "Original inspection evidence",
        })
    diagnostic = request["items"][0]
    path = thread + f"/checklists/{request['id']}/items/{diagnostic['id']}"
    if diagnostic["status"] == "open":
        request = api(owner, path, "POST", json={"action": "submit", "document_id": docs["Independent diagnostic report.txt"],
                                                "note": "Fictional report shared for review."})
    if request["items"][0]["status"] == "submitted":
        api(counsel, path, "POST", json={"action": "accept", "note": "Received the diagnostic report."})


def export_pair(client, path, row, method):
    if not row["approved"]:
        api(client, path + "/approve", method, json={"revision": row["revision"], "reviewed": True})
    for suffix, signature in (("pdf", b"%PDF"), ("docx", b"PK")):
        assert api(client, path + "/export/" + suffix).startswith(signature), (path, suffix)


def seed_drafts(owner, counsel, cases, independent):
    for title, path in cases.items():
        api(owner, path + "/preparation/workspace")
        api(owner, path + "/resolution")
        workspace = path + "/draft-workspace"
        current = api(owner, workspace)
        kinds = ("refund_request", "report") if title == RENT else ("complaint", "commission", "report")
        recipient = {RENT: "Kiran Desai", LAPTOP: "Deccan Devices", FURNITURE: "Cedar Home Furnishings"}[title]
        for kind in kinds:
            row = next((item for item in current["saved"] if item["template"] == kind), None)
            if row is None:
                fields = ({"complainant_name": "Arjun Mehta", "opposite_parties": recipient,
                           "relief": CASES[title][1]} if kind == "commission" else
                          {} if kind == "report" else {"recipient": recipient, "sender": "Arjun Mehta"})
                row = api(owner, workspace, "POST", json={"template": kind, "fields": fields,
                    "sections": list(current["report_sections"]) if kind == "report" else [],
                    "annexures": [item["id"] for item in api(owner, path + "/documents")]})
            if kind == "report":
                export_pair(owner, workspace + "/" + row["id"], row, "PUT")
            print("Citizen draft", title, kind, row["id"], flush=True)
    for path, kind, title, recipient in (
        (cases[RENT], "notice", "Rental deposit notice", "Kiran Desai"),
        (cases[LAPTOP], "consumer_complaint", "Laptop warranty consumer complaint", "Deccan Devices"),
        (independent, "demand_notice", "Furniture non-delivery demand notice", "Cedar Home Furnishings"),
        (independent, "analysis_report", "Furniture evidence and case analysis report", ""),
    ):
        case_id = path.rsplit("/", 1)[1]
        fields = {"client": "Arjun Mehta", "recipient": recipient} if kind in ("notice", "demand_notice") else {}
        row = api(counsel, "/advocate/studio/drafts", "POST", json={"kind": kind, "title": title,
            "request_id": token(title, "draft"), "case_id": case_id, "fields": fields,
            "annexures": [item["id"] for item in api(counsel, path + "/documents")]})
        if kind == "analysis_report":
            export_pair(counsel, "/drafts/" + row["id"], row, "POST")
        print("Advocate draft", title, row["id"], flush=True)


def seed_chats(owner, counsel, cases):
    aid = "/legal-aid/conversations"
    research = "/advocate/research/conversations"
    chat(owner, aid, "Demo · Rental deposit and refund request", [
        "My landlord in Pune, Maharashtra, has not returned my security deposit of ₹30,000 even though I handed over the property. I have the rental agreement, payment receipt and handover messages. What should I do?",
        "Can you help me prepare a short formal refund request that I can send to my landlord?",
    ], "citizen")
    chat(owner, aid, "Demo · Laptop warranty (approved fictional question)", [GEMINI], "citizen")
    chat(owner, aid, "Demo · Airtel Payments Bank UPI setup", [
        "I opened an Airtel Payments Bank account by paying ₹200, but I am unable to create a UPI ID. Customer care keeps suggesting the same steps without resolving my issue. What should I do?",
    ], "citizen")
    chat(counsel, research, "Demo · Consumer Protection Act Section 39", [
        "What does Section 39(1)(c) provide under the Consumer Protection Act, 2019?",
    ], "advocate")
    chat(counsel, research, "Demo · Pune rental handover research", [
        "In a Pune, Maharashtra rental security deposit dispute involving ₹30,000, what relevant provisions and evidence requirements should an advocate consider when the tenant and landlord disagree about the property handover date?",
    ], "advocate", cases[RENT].rsplit("/", 1)[1])
    chat(counsel, research, "Demo · Yash Raj Films judgment", [
        "Explain the material facts, legal issue, reasoning, final decision and principle in Yash Raj Films Pvt. Ltd. v. Afreen Fatima Zaidi.",
    ], "advocate")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=("all", "cases", "outputs"), default="all")
    args = parser.parse_args()
    settings = load_settings()
    if settings.environment != "development" or not settings.academic_discovery:
        raise SystemExit("Use the local development database with ACADEMIC_DISCOVERY=true.")
    directory = ROOT / "data/presentation"
    passwords = load_passwords(directory / "credentials.txt")
    optional_file = directory / "Optional handover scheduling email.txt"
    if not optional_file.exists():
        optional_file.write_text(OPTIONAL_EVIDENCE, encoding="utf-8")
    app = create_app(settings)
    with TestClient(app, headers=HEADER) as owner:
        with TestClient(app, headers=HEADER) as counsel:
            advocate_id = accounts(owner, counsel, app.state.engine, passwords)
            if args.phase in ("all", "cases"):
                cases, independent = seed_cases(owner, counsel, advocate_id)
            else:
                cases = {title: "/cases/" + make_case(owner, "citizen", title) for title in CASES}
                independent = "/cases/" + make_case(counsel, "advocate", FURNITURE)
            if args.phase != "cases":
                seed_chats(owner, counsel, cases)
                seed_drafts(owner, counsel, cases, independent)


if __name__ == "__main__":
    main()

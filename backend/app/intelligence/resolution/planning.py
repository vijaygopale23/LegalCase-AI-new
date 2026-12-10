import re
from dataclasses import dataclass, field
from decimal import Decimal

from ...documents.catalog import AnalyzedFile
from ...workbench.types import Source
from .legal import commission_band, complaint_fee, references, rights_for
from .types import Action, Authority, NextAction, Preference, ResolutionOption, Route, Step, Task, Workspace


@dataclass
class Matter:
    kind: str
    subject: str
    location: str
    outcome: str
    amount: Decimal | None
    late: str
    urgent: bool
    contested: bool
    handover_disputed: bool
    diagnostic_requested: bool
    communicated: bool
    chronology_ready: bool
    source_refs: dict[str, list[Source]] = field(default_factory=dict)
    evidence: dict[str, list[AnalyzedFile]] = field(default_factory=dict)
    seller: str = ""
    invoice_number: str = ""
    purchase_date: str = ""
    amount_disputed: bool = False
    paid_confirmed: bool = False
    warranty: bool = False
    gap_actions: list[str] = field(default_factory=list)

    @property
    def needs_diagnostics(self) -> bool:
        return self.warranty and (self.contested or self.diagnostic_requested or self.has("job"))

    def has(self, name: str) -> bool:
        return bool(self.evidence.get(name))

    def sources(self, *keys: str) -> list[Source]:
        result = {}
        for key in keys:
            for doc in self.evidence.get(key, []):
                source = doc.reading.source
                if source:
                    result[(source.id, source.quote)] = source
            for source in self.source_refs.get(key, []):
                result[(source.id, source.quote)] = source
        return list(result.values())[:8]


def format_amount(amount: Decimal | str) -> str:
    value = Decimal(amount)
    return f"₹{value:,.0f}" if value == value.to_integral_value() else f"₹{value:,.2f}"


def chosen_remedy(kind: str, narrative: str) -> str:
    if kind == "rental":
        return ("deductions" if re.search(r"only.{0,25}(?:explanation|deduction)", narrative, re.I) else
                "settlement" if re.search(r"settle|negotiat", narrative, re.I) else "deposit_return")
    if kind == "consumer":
        options = (("replacement", r"replac\w*"), ("refund", r"refund"), ("repair", r"repair"),
                   ("compensation", r"compensat\w*"), ("expenses", r"expenses|costs"))
        matched = [(match.start(), key) for key, pattern in options if (match := re.search(pattern, narrative, re.I))]
        return min(matched)[1] if matched else "clarification"
    return "clarification"


def options_for(matter: Matter, legal: dict) -> list[ResolutionOption]:
    if matter.kind == "consumer":
        definitions = [
            ("replacement", "Replacement", "A replacement may address an ongoing defect.", "Check the defect, purchase terms, and service history.", ["Invoice", "Service records", "Warranty terms"], "A replacement can be requested from the seller or manufacturer. Any formal order depends on the Commission’s findings.", "replacement", False),
            ("refund", "Refund of the purchase price", "A refund may fit if you want to end the purchase dispute.", "Identify the amount paid and what return arrangements would apply.", ["Invoice and proof of payment", "Written warranty decision"], "Specify the price once. Treat refund and replacement as alternative requests for the same purchase.", "refund", True),
            ("repair", "Free warranty repair", "Repair may fit if you want to keep the item.", "Check which warranty terms apply and seek the diagnosis and any cited exclusion.", ["Warranty terms", "Job sheets", "Diagnostic report"], "Coverage depends on the terms and findings. Ask for the expected repair and timing in writing.", "repair", False),
        ]
        if legal.get("compensation"):
            definitions.append(("compensation", "Compensation for separate loss", "Consider this only for an identifiable loss connected to the dispute.",
                                "Explain each loss, its amount and its link to the incident.", ["Loss calculation", "Receipts or records"],
                                "An award depends on the applicable legal grounds and proof. Avoid counting the same loss as both a refund and compensation.", "compensation", True))
        if legal.get("expenses"):
            definitions.append(("expenses", "Eligible complaint costs", "Keep a record of any relevant expenses you wish to request.",
                                "Check which costs can be sought and explain the amount claimed.", ["Cost receipts", "Filing records"],
                                "Costs are subject to the Commission’s discretion and the applicable rules.", "expenses", True))
    elif matter.kind == "rental":
        definitions = [
            ("deposit_return", "Return of the security deposit", "Your account concerns a deposit still held by the landlord.",
             "Check the agreement, payment and condition at handover.", ["Agreement", "Proof of payment", "Handover evidence"],
             "The amount due depends on the agreement and the basis for any deductions.", "rent_agreement", True),
            ("deductions", "Written explanation of deductions", "A breakdown can show which part of the deposit remains disputed.",
             "Identify the original amount, any refund and any recorded deductions.", ["Deposit receipt", "Messages", "Condition records"],
             "An explanation records the landlord’s position. Review the supporting records separately.", "rent_receipt", False),
            ("settlement", "Negotiated settlement", "A written agreement may resolve part or all of the deposit dispute.",
             "Agree on the amount, timing and any terms with the other party.", ["Agreement", "Draft settlement terms", "Written acceptance"],
             "Read any release or waiver before accepting. A proposal alone leaves the dispute open.", "", False),
        ]
    else:
        definitions = [("clarification", "Written response", "A written response may clarify the other party’s position.",
                        "Identify the transaction, parties and the outcome you want.", ["Relevant correspondence", "Supporting records"],
                        "The available legal sources do not establish a specific remedy for this matter.", "", False)]
    if matter.kind == "consumer":
        definitions.append(("clarification", "Written decision and reasons", "A reasoned decision can clarify what is being disputed.",
                            "Identify the purchase and the decision or exclusion you want explained.", ["Invoice", "Company correspondence"],
                            "This request records the decision. Entitlement may require a separate review.", "", False))
    return [
        ResolutionOption(key=key, label=label, rationale=rationale, conditions=conditions, evidence=evidence, limitations=limitations,
                         review="Seek legal review before pursuing formal relief or agreeing to a release." if key != "clarification"
                         else "Consider legal review if the response leaves the applicable rights unclear.",
                         monetary=money, sources=references(legal, topic))
        for key, label, rationale, conditions, evidence, limitations, topic, money in definitions
    ]


def authorities_for(matter: Matter, legal: dict) -> list[Authority]:
    authorities = []
    if matter.kind == "consumer" and all(legal.get(key) for key in ("nch_role", "nch_contact", "nch_submit")):
        authorities.append(Authority(key="helpline", title="National Consumer Helpline",
            handles="Pre-litigation consumer grievances.", relevance="Use this optional route if the seller or service provider has left your complaint unresolved.",
            jurisdiction="India", website="https://www.consumerhelpline.gov.in/public/about",
            contact="1915", instructions_link="https://www.consumerhelpline.gov.in/",
            instructions=["Call the helpline or register on its official portal.", "Describe the transaction, company response and the remedy you request.",
                          "Attach the relevant records, submit the grievance yourself and keep the reference or response."],
            documents=["Purchase proof", "Complaint correspondence", "Relevant service records"],
            limitations="The helpline can receive and route grievances. It does not issue binding Consumer Commission orders.",
            sources=references(legal, "nch_role", "nch_contact", "nch_submit")))
    if matter.kind == "consumer" and legal.get("complaint") and legal.get("portal"):
        consideration = None if matter.amount_disputed else matter.amount
        band = commission_band(legal, consideration)
        fee, fee_sources = complaint_fee(legal, consideration)
        location = f"{matter.location} is reported. " if matter.location else ""
        payment_label = "recorded consideration paid" if matter.paid_confirmed else "recorded purchase amount, if actually paid"
        qualification = (f"{band} may be the relevant tier based on the {payment_label} ({format_amount(matter.amount)}). " if band else
                         "The appropriate Commission tier remains unconfirmed. ")
        authorities.append(Authority(key="commission", title="Consumer Commission through e-Jagriti", handles="Formal consumer complaints. The Commission considers the evidence and can make orders under the Act.",
            relevance="Consider this if the dispute remains unresolved and an appropriate formal order is needed.",
            jurisdiction=qualification + location + "Confirm territorial jurisdiction and the proper Commission before submission.",
            website="https://e-jagriti.gov.in/", instructions_link="https://e-jagriti.gov.in/help-docs",
            instructions=["Confirm the Commission and limitation date, then sign in to e-Jagriti.",
                          "Open the new-case workflow and choose Consumer Complaint. Enter the parties and claim details requested by the portal.",
                          "Check which forms, declarations and attachments your Commission requires. Review the filing before you submit it yourself, then keep the reference and check the scrutiny or payment status."],
            documents=["Party details", "Dated chronology", "Complaint and relief requested", "Invoice and available inspection records", "Applicable forms and declarations confirmed by the registry"],
            fee=fee or "Check the current fee using the consideration paid and the registry’s instructions.",
            deadline=TOPIC_LIMIT if legal.get("limit") else "Confirm the applicable time limit and starting date before filing.",
            limitations="This is general filing preparation. The selected forum and readiness for filing still require review.",
            sources=references(legal, "territory", "complaint", "limit", "district", "state", "national", "portal", "portal_documents", "commission") + fee_sources))
    if matter.kind == "rental" and legal.get("rent_forum"):
        authorities.append(Authority(key="rental-forum", title="Court or forum for the rental dispute",
            handles="Section 33 addresses the courts for certain disputes under the Maharashtra Rent Control Act.",
            relevance="A legal adviser can check whether the section covers this deposit claim or another forum is appropriate.",
            jurisdiction=(matter.location + " is reported. " if matter.location else "") + "Specific forum and local jurisdiction remain unconfirmed.",
            website="https://lj.maharashtra.gov.in/en/document/the-maharashtra-rent-control-act-1999-text-as-on-7th-march-2025-2/",
            instructions=["Take the signed agreement, proof of payment, possession or key records and requested relief to a qualified adviser.",
                          "Confirm the formal route, applicable fee, starting date and filing requirements before preparing a filing."],
            documents=["Rental agreement", "Deposit receipt", "Handover record", "Deduction explanation"],
            limitations="A deposit-only dispute requires case-specific review of the proper court or forum.",
            sources=references(legal, "rent_forum")))
    if legal.get("aid"):
        aid_text = " ".join(item.text for item in legal["aid"])
        authorities.append(Authority(key="legal-aid", title="National Legal Services Authority", handles="Applications for legal services and help finding the appropriate Legal Services Authority.",
            relevance="Seek assistance if the correct forum, the deadline, or the meaning of the agreement remains uncertain.",
            jurisdiction="India. The appropriate State or District Legal Services Authority depends on the matter.",
            website="https://nalsa.gov.in/legal-aid/", contact="15100" if re.search(r"\b15100\b", aid_text) else "",
            instructions_link="https://nalsa.gov.in/legal-aid/",
            instructions=["Use the official Legal Aid page to find the application route or contact the concerned Legal Services Authority.",
                          "Explain the dispute and ask about eligibility and local assistance."],
            documents=["Brief case history", "Available records", "Relevant dates"],
            limitations="Eligibility and the appropriate local office depend on the circumstances.", sources=references(legal, "aid")))
    return authorities


TOPIC_LIMIT = "Section 69 generally requires filing within two years of the cause of action. A later filing may be considered if sufficient cause is shown. Confirm the starting date."


def pathways(matter: Matter, authorities: list[Authority], legal: dict) -> list[Route]:
    routes = [Route(title="Direct written request", purpose="Ask the other party to explain its position and respond to the outcome you seek.",
                    before="Put the transaction, your request and the records you can provide in order.", authority="Seller, manufacturer or warranty provider" if matter.kind == "consumer" else
                    "Landlord or property manager" if matter.kind == "rental" else "The relevant other party",
                    requirement="Optional practical step.", escalation="Consider a formal written complaint or demand if the response leaves important issues unresolved.",
                    limitations="A private request does not establish a filing deadline or produce an enforceable order.")]
    if matter.kind in ("rental", "consumer"):
        routes.append(Route(title="Formal written " + ("complaint" if matter.kind == "consumer" else "deposit request"),
            purpose="State the exact remedy, key evidence and the written response you need.",
            before="Confirm the recipient and keep the dated complaint and proof of delivery.", authority=routes[0].authority,
            requirement="Optional in this roadmap. Check any case-specific requirement with an adviser.",
            escalation="Review available assistance or a formal forum if you cannot resolve the dispute.",
            limitations="Use the actual terms, dates and amounts. Review the draft before sending it."))
    if matter.kind == "rental" or legal.get("mediation"):
        routes.append(Route(title="Negotiation or mediation", purpose="See if both sides will agree on a documented resolution.",
            before="Identify the amount or terms you can accept, and review any proposed waiver.", authority="Both parties or a suitable mediation service",
            requirement="Voluntary in this roadmap. A formal Commission referral follows separate rules.",
            escalation="Seek advice if settlement fails or a deadline is approaching.",
            limitations="A proposal is not a settlement. Review any signed terms.", sources=references(legal, "mediation")))
    for authority in authorities:
        routes.append(Route(title=authority.title, purpose=authority.relevance, before="Prepare the records listed under filing guidance and verify any deadline.",
                            authority=authority.handles, requirement="Optional route in the roadmap. Confirm the requirements before choosing to file.",
                            escalation="Seek timely review if the route or factual requirements remain uncertain.", limitations=authority.limitations,
                            sources=authority.sources[:3]))
    return routes


def message_details(matter: Matter, preference: Preference, label: str, alternatives: list[str]) -> tuple[str, str, str]:
    item = matter.subject if matter.kind == "consumer" else "the rental deposit" if matter.kind == "rental" else "the matter described below"
    reported = f"My records refer to {item}"
    reported += f" (recorded amount {format_amount(matter.amount)})" if matter.amount is not None else ""
    reported += f" on {matter.purchase_date}" if matter.purchase_date else ""
    reported += f", invoice reference {matter.invoice_number}" if matter.invoice_number else ""
    reported += "."
    if matter.amount_disputed:
        reported += " The amount remains disputed."
    if matter.location and matter.location != "Location to confirm":
        reported += f" The reported location is {matter.location}."
    claimed = (f" I am requesting {format_amount(preference.amount)}. My basis is {preference.justification.strip().rstrip('.')}."
               if preference.amount else "")
    recipient = matter.seller or ("Customer service team" if matter.kind == "consumer" else
                                  "Landlord or property manager" if matter.kind == "rental" else "[recipient]")
    remedy = f"I request {label[:1].lower() + label[1:]}.{claimed}"
    if alternatives:
        remedy += " If my primary request is unavailable, please consider " + ", ".join(alternatives).lower() + " as alternatives."
    already = matter.diagnostic_requested
    tech = (f"To: {recipient}\n\n" + ("I am following up on my earlier request for the inspection findings. " if already else
            "I am writing to request the basis for the warranty decision. ") + reported +
            "\n\nPlease provide the complete diagnostic report, dated photographs of any alleged damage, its exact location and nature, "
            "the warranty exclusion you rely on, and your final written warranty decision. Please identify the service records you used."
            "\n\nPlease reply in writing. Thank you.")
    rent = (f"To: {recipient}\n\n" + ("I am following up on our earlier communication. " if matter.communicated else "") + reported +
            "\n\nPlease provide an itemized breakdown of any deductions, the agreement term relied on, "
            "dated handover records and any repair invoices or condition photographs. Please confirm the amount and date of any proposed refund."
            "\n\nPlease reply in writing. Thank you.")
    complaint = (reported + "\n\n" + ("The company has referred to possible physical damage; I request the evidence supporting that position.\n\n"
                if matter.warranty and matter.contested else "") + remedy +
                "\n\nAvailable records: [Attach the relevant records and describe any earlier request and response.]\n"
                "[Confirm the recipient, dates and amounts before sending or filing.]")
    return tech, rent, complaint


def task_state(key: str, title: str, matter: Matter, progress: dict, records: tuple[str, ...], ready: bool) -> Task:
    manual = progress.get(key, ("", ""))[0]
    status = manual or ("completed" if ready else "pending")
    return Task(key=key, title=title, status=status, automatic=ready and not manual,
                sources=matter.sources(*records), action=None if ready else
                Action(target="evidence" if key == "prepare.timeline" else "documents",
                       label="Check chronology" if key == "prepare.timeline" else "Add supporting record"))


def roadmap(matter: Matter, legal: dict, progress: dict, preference: Preference, label: str, authorities: list[Authority],
            alternatives: list[str]) -> list[Step]:
    technical, deduction, complaint = message_details(matter, preference, label, alternatives)
    steps = []
    resolved = preference.outcome not in ("unresolved", "partial")

    def add(step: Step, *, inactive=False):
        manual = progress.get(step.key, ("", ""))[0]
        if manual == "completed":
            step.status = "completed"
            step.automatic = False
        elif inactive or manual == "not_applicable":
            step.status = "not_applicable"
            step.automatic = False
        elif manual:
            step.status = manual
            step.automatic = False
        steps.append(step)

    if matter.warranty:
        checks = [("invoice", "Organize purchase invoice"), ("job", "Organize service records"),
                  ("correspondence", "Preserve correspondence"), ("warranty", "Review complete warranty terms")]
        prep_docs = ["Purchase invoice", "Service job sheets", "Warranty terms and written responses"]
    elif matter.kind == "consumer":
        checks = [("invoice", "Check transaction terms"), ("bank", "Confirm payment"), ("correspondence", "Review the request and response")]
        prep_docs = ["Order or service agreement", "Receipt or payment reference", "Dated correspondence"]
    elif matter.kind == "rental":
        checks = [("agreement", "Read the agreement and refund conditions"), ("deposit", "Verify deposit payment"),
                  ("handover", "Match the key handover record")]
        prep_docs = ["Rental agreement", "Deposit receipt or payment record", "Possession and handover records"]
    else:
        checks = [("correspondence", "Preserve relevant communication")]
        prep_docs = ["Dated correspondence and supporting documents"]
    tasks = [task_state("prepare." + key, title, matter, progress, (key,), matter.has(key)) for key, title in checks]
    tasks.append(task_state("prepare.timeline", "Confirm the dated chronology", matter, progress, ("timeline",), matter.chronology_ready))
    all_done = all(task.status in ("completed", "not_applicable") for task in tasks)
    add(Step(key="prepare", title="Organize the case evidence", purpose="Identify the records you can rely on and the details that still need checking.",
             instructions=["Open each source and compare names, amounts and dates with the reported account.", *matter.gap_actions,
                           "Work on missing records in parallel. You can check another route while gathering documents."],
             documents=prep_docs, output="A dated chronology and a set of records to attach to the request.",
             status="completed" if all_done else "in_progress" if any(task.status == "completed" for task in tasks) else "pending",
             automatic=all_done, tasks=tasks, evidence=matter.sources(*[key for key, _ in checks], "remaining_questions", "timeline"),
             action=Action(target="evidence", label="Open Evidence")))
    if matter.needs_diagnostics:
        already = matter.diagnostic_requested or progress.get("technical", ("", ""))[0] == "completed"
        if already and not matter.diagnostic_requested:
            technical = technical.replace("I am writing to request the basis for the warranty decision.",
                                          "I am following up on my earlier request for the inspection findings.")
        add(Step(key="technical_follow_up" if already else "technical",
                 title="Follow up on requested diagnostic findings" if already else "Request technical clarification",
                 purpose="Establish what damage was identified and what exclusion the company relied on.",
                 instructions=["Send the request to the warranty team or service centre named in your records.",
                               "Keep a dated copy and upload any diagnostic report or written decision you receive."],
                 documents=["Job sheets", "Warranty correspondence", "Photographs if available"], output="A written diagnosis, supporting images or a written explanation.",
                 suggested_period="Optional reminder: check for a reply about 7 days after sending, unless an applicable deadline requires earlier action.",
                 evidence=matter.sources("job", "decision", "diagnosis"), message=technical,
                 action=Action(target="documents", label="Upload diagnostic records")), inactive=resolved or matter.has("diagnosis"))
        if already and progress.get("technical", ("", ""))[0] == "completed":
            add(Step(key="technical", title="Original diagnostic request", purpose="Keep the recorded request in your action history.",
                     instructions=["Keep the sent message and any reference number."], output="Record of the original request."))
        if matter.has("diagnosis"):
            add(Step(key="reconsideration", title="Request reconsideration using the diagnostic findings",
                     purpose="Ask the provider to respond to the new report and identify the warranty terms it applies.",
                     instructions=["Review the report’s observations and limits. Include the relevant pages and ask for a written response."],
                     documents=["Diagnostic report", "Warranty terms", "Prior correspondence"], output="A written response to the new evidence.",
                     evidence=matter.sources("diagnosis", "decision", "warranty"),
                     action=Action(target="drafts-report", label="Prepare a reconsideration request", key="reconsideration")), inactive=resolved)
    if matter.kind == "rental":
        add(Step(key="handover", title="Clarify possession and key handover", purpose="Separate the move-out date from the date the keys were returned.",
                 instructions=["Compare the condition or key receipt with both accounts.", "Record which dates are still disputed in Evidence."],
                 documents=["Key acknowledgement", "Dated messages or inspection records"], output="A supported handover date or a clearly recorded discrepancy.",
                 evidence=matter.sources("handover", "handover_conflict"), action=Action(target="evidence", label="Review handover statements")),
            inactive=resolved or (matter.has("handover") and not matter.handover_disputed))
        add(Step(key="deductions", title="Request an itemized deduction explanation", purpose="Determine what was deducted, under which term, and what records support it.",
                 instructions=["Ask for the calculation, itemized invoices or damage records, and the remaining refund balance.", "Keep the response with the rental agreement."],
                 documents=["Deposit payment record", "Agreement", "Condition records"], output="A written explanation or a record that it remains outstanding.",
                 evidence=matter.sources("agreement", "deduction", "repairs"), message=deduction,
                 suggested_period="Optional reminder: check for a reply about 7 days after sending.",
                 action=Action(target="documents", label="Upload the deduction response")), inactive=resolved or (matter.has("deduction") and matter.has("repairs")))
    draft_kind = "refund_request" if matter.kind == "rental" else "complaint"
    if matter.kind == "consumer":
        title = "Prepare a formal written complaint"
    elif matter.kind == "rental":
        title = "Prepare a written deposit refund request"
    else:
        title = "Prepare a written request"
    add(Step(key="written", title=title, purpose=f"Ask for your preferred outcome: {label.lower()}.",
             instructions=["Open the existing draft generator, choose or review the document type, and edit the request.",
                           "Address it to the relevant recipient. Attach copies of the supporting records, send it yourself and keep proof of delivery."],
             documents=prep_docs, output="A reviewed written request, with a delivery record once you send it.",
             evidence=matter.sources("invoice", "agreement", "correspondence", "decision"), message=complaint,
             action=Action(target="drafts-report", label="Open complaint draft", key=draft_kind)), inactive=resolved)
    former = progress.get("written", ("", ""))[1]
    if former and former != preference.remedy and progress.get("written", ("", ""))[0] == "completed":
        add(Step(key="updated-request-" + preference.remedy, title="Update the requested outcome",
                 purpose="Your current preference differs from the request already recorded as complete.",
                 instructions=["Refer to the previous request and state which remedy you now seek. Keep both versions."],
                 output="A dated follow-up reflecting your current preference.", message=complaint,
                 action=Action(target="drafts-report", label="Open follow-up draft", key=draft_kind)), inactive=resolved)
    verified = {authority.key: authority for authority in authorities}
    if "helpline" in verified:
        authority = verified["helpline"]
        add(Step(key="helpline", title="Use the National Consumer Helpline if useful", purpose="Seek help routing the unresolved consumer grievance.",
                 instructions=authority.instructions, documents=authority.documents,
                 output="A grievance reference, if you submit through the helpline.",
                 prerequisite="Optional and independent of a formal complaint. Check any applicable filing deadline separately.",
                 sources=authority.sources, message=complaint, action=Action(target="authority", label="See helpline instructions", key="helpline")),
            inactive=resolved)
    if "commission" in verified or "rental-forum" in verified:
        key = "commission" if "commission" in verified else "rental-forum"
        authority = verified[key]
        add(Step(key="formal", title="Consider formal consumer proceedings" if key == "commission" else "Check the appropriate formal rental route",
                 purpose=authority.relevance, instructions=authority.instructions, documents=authority.documents,
                 output="A confirmed route and document list. Record submission only after you actually file.",
                 prerequisite="Confirm the forum, relevant documents and applicable deadline before filing. Informal resolution steps are optional.",
                 deadline=authority.deadline, sources=authority.sources,
                 action=Action(target="authority", label="Review filing guidance", key=key),
                 related_action=Action(target="drafts-report", label="Prepare a supporting draft", key=draft_kind)), inactive=resolved)
    elif "legal-aid" in verified:
        add(Step(key="formal", title="Ask for case-specific legal assistance", purpose="Check the forum, possible remedies and relevant deadlines.",
                 instructions=verified["legal-aid"].instructions, documents=prep_docs, output="A confirmed route or application reference, if available.",
                 sources=verified["legal-aid"].sources, action=Action(target="authority", label="Open legal aid guidance", key="legal-aid")), inactive=resolved)
    add(Step(key="record", title="Record what happened", purpose="Save any settlement, repair, replacement, refund or other actual outcome.",
             instructions=["Record the actual outcome, date and any terms or outstanding items.", "Archive the case only if you choose to close a resolved matter."],
             output="A saved resolution record or confirmation the matter remains open.", status="completed" if resolved else "in_progress" if preference.outcome == "partial" else "pending",
             automatic=resolved or preference.outcome == "partial", action=Action(target="resolution-record", label="Record resolution")))
    # Keep actions that were completed under an earlier plan without implying they are currently recommended.
    present = {step.key for step in steps}
    for key, (status, _) in progress.items():
        if key not in present and "." not in key and status == "completed":
            labels = {"technical_follow_up": "Diagnostic follow-up", "helpline": "Consumer helpline grievance", "formal": "Formal route review"}
            add(Step(key=key, title=labels.get(key, "Earlier completed action"), purpose="Keep a previously completed action in your case history.",
                     instructions=["Retain the original record or reference."], output="Saved completion."))
    return steps


def next_action(matter: Matter, legal: dict, preference: Preference, steps: list[Step]) -> NextAction:
    if matter.urgent:
        return NextAction(title="Get urgent help", reason="Your reported circumstances may need immediate assistance.",
                          action=Action(target="emergency" if legal.get("emergency") else "legal-aid",
                                        label="Call 112" if legal.get("emergency") else "Open Legal Aid"), priority="urgent")
    if preference.outcome not in ("unresolved", "partial"):
        return NextAction(title="Review your recorded resolution", reason="An outcome has been recorded. Check the details and archive the resolved case if appropriate.",
                          action=Action(target="resolution-record", label="View resolution record"))
    if matter.late:
        return NextAction(title="Check the reported deadline now", reason=matter.late,
                          action=Action(target="legal-aid", label="Open Legal Aid"), priority="urgent")
    active = {step.key: step for step in steps if step.status not in ("completed", "not_applicable")}
    if matter.kind == "consumer" and matter.has("invoice") and ("technical" in active or "technical_follow_up" in active):
        key = "technical_follow_up" if "technical_follow_up" in active else "technical"
        return NextAction(title="Follow up on the diagnostic report" if key.endswith("follow_up") else "Request the complete diagnostic report",
                          reason="The purchase record is available, while the technical cause or basis for non-approval needs clarification.",
                          action=Action(target="step", label="Open copyable request", key=key))
    if matter.kind == "rental" and matter.handover_disputed and "handover" in active:
        return NextAction(title="Clarify the disputed handover date", reason="The Evidence tab identifies different accounts of when the keys were returned.",
                          action=Action(target="evidence", label="Review the conflicting dates"))
    if (matter.kind == "consumer" and not matter.has("invoice") or matter.kind == "rental" and not matter.has("deposit")) and "prepare" in active:
        return NextAction(title="Find the purchase invoice" if matter.kind == "consumer" else "Collect proof of the deposit payment",
                          reason="The transaction amount and recipient need a supporting record.",
                          action=Action(target="documents", label="Open document upload"))
    for key in ("deductions", "technical", "technical_follow_up", "updated-request-" + preference.remedy, "reconsideration", "written", "helpline", "formal", "prepare", "record"):
        if key in active:
            step = active[key]
            return NextAction(title=step.title, reason=step.purpose, action=Action(target="step", label="Open suggested action", key=key))
    return NextAction(title="Review the recorded steps", reason="The current actions are complete or marked inapplicable.",
                      action=Action(target="resolution-record", label="Review outcome"))


def build(matter: Matter, legal: dict, preference: Preference, progress: dict) -> Workspace:
    options = options_for(matter, legal)
    valid = {option.key: option for option in options}
    if preference.remedy not in valid:
        preference = preference.model_copy(update={"remedy": chosen_remedy(matter.kind, matter.outcome), "amount": "", "justification": ""})
    if preference.remedy not in valid:
        preference = preference.model_copy(update={"remedy": valid[next(iter(valid))].key})
    preference = preference.model_copy(update={"alternatives": [
        key for key in preference.alternatives if key in valid and key != preference.remedy
    ]})
    authorities = authorities_for(matter, legal)
    steps = roadmap(matter, legal, progress, preference, valid[preference.remedy].label, authorities,
                    [valid[key].label for key in preference.alternatives])
    rights = rights_for(legal, matter, matter.contested)
    if not rights:
        coverage = "No verified provisions were retrieved for this issue or location. Practical preparation remains available."
    elif matter.kind == "consumer" and not any(item.key == "commission" for item in authorities):
        coverage = "Some consumer provisions are available. The current corpus does not verify the complete filing route for this case."
    elif matter.kind == "rental" and "rent_forum" not in legal:
        coverage = "Only limited contractual material is available for this location. The applicable rental law and forum remain unconfirmed."
    else:
        coverage = "Guidance uses the retrieved official versions. Case-specific eligibility, deadlines and forum still need confirmation."
    return Workspace(rights=rights, coverage=coverage, options=options, preference=preference, pathway=pathways(matter, authorities, legal),
                     steps=steps, authorities=authorities, immediate=next_action(matter, legal, preference, steps),
                     completed=sum(step.status == "completed" for step in steps),
                     total=sum(step.status != "not_applicable" for step in steps))

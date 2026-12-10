import re
from dataclasses import asdict

from sqlalchemy import select

from .instructions import extract as instructions_for, chronology_for, financial_text, money_account, section_table
from ..intelligence.matter import identify_matter
from ..intelligence.resolution.legal import TOPICS, citation, topic_material
from ..models import ProfessionalIntake, SavedResearch
from ..workbench.inquiry import load_inquiry
from .professional_context import investigation_sections
from ..workbench.professional import files_for
from ..workbench.studio_scope import visible_scope
from .registry import ADVOCATE_FIELDS, ADVOCATE_REGISTRY, GENERAL, GROUNDED, LEGACY_ADVOCATE_REGISTRY, TEMPLATE_CATEGORY, TEMPLATE_RESEARCH
from .studio_analysis import consumer_analysis

INTENT = (
    ("unsupported", r"\b(?:bail|writ petition|special leave petition|quashing|charge.?sheet|criminal complaint|divorce petition|succession certificate|specific performance suit|contempt petition)\b"),
    ("consumer_complaint", r"\b(?:consumer complaint|commission complaint|consumer forum complaint|file (?:a |my )?complaint (?:at|before|with) (?:the )?(?:district |state |national )?(?:consumer )?commission)\b"),
    ("grievance", r"\b(?:consumer grievance|helpline grievance)\b"),
    ("reply", r"\b(?:reply|respond|response)\b.{0,40}\bnotice\b"),
    ("demand_notice", r"\bdemand notice\b"),
    ("notice", r"\b(?:legal notice|deposit recovery notice|refund notice|warranty notice)\b|\b(?:draft|prepare|send) (?:a |the )?notice (?:on behalf of|to|against|seeking)\b"),
    ("settlement", r"\b(?:settlement (?:proposal|offer|letter|terms)|propose (?:a )?settlement)\b"),
    ("representation", r"\brepresentation letter\b"),
    ("document_request", r"\b(?:request for documents|request for clarification|request.{0,30}diagnostic report)\b"),
    ("affidavit", r"\baffidavit\b"),
    ("analysis_report", r"\b(?:evidence analysis|investigation) report\b"),
    ("client_report", r"\bclient (?:consultation )?report\b"),
    ("judgment_brief", r"\bjudgment (?:analysis|brief)\b|\bsummari[sz]e\b.{0,40}\bjudg(?:e)?ment\b"),
    ("case_brief", r"\bcase brief\b"),
    ("legal_opinion", r"\blegal opinion\b"),
    ("research_memo", r"\b(?:research memo(?:randum)?|legal memorandum)\b"),
    ("argument_summary", r"\bargument summary\b"),
    ("chronology", r"\b(?:timeline|chronology|list of dates)\b"),
    ("annexure_index", r"\bannexure index\b"),
    ("document_list", r"\b(?:list of documents|document list)\b"),
    ("fact_statement", r"\bstatement of (?:relevant |material )?facts\b"),
    ("financial_statement", r"\bfinancial claim statement\b"),
)
UNVERIFIED = "[Confirm applicable law and identify provisions supporting this position.]"


def understood(instruction):
    return next((key for key, pattern in INTENT if re.search(pattern, instruction, re.I)), "")


def context_for(db, case, user, service, access, instruction=""):
    supplied = instructions_for(instruction)
    if not case:
        fields = {"advocate": user.name} | supplied
        return {"title": "", "inquiry": None, "kind": identify_matter(instruction).key,
                "files": [], "saved": [], "fields": fields, "retrieval": service.retrieval,
                "instruction_fields": supplied, "case_fields": {}, "profile_fields": {"advocate": user.name}}
    inquiry = load_inquiry(db, case, user, service, include_graph=False)
    files = files_for(db, case, user, access)
    intake = db.get(ProfessionalIntake, case.id) if access.owner else None
    fields = {"objective": intake.objective if intake else "", "client": intake.client if intake else ""}
    if fields["client"]:
        fields["complainant_name"] = fields["client"]
    if inquiry.findings:
        facts = dict.fromkeys(f"{item.claim.description} ({item.character.lower()})" for item in inquiry.findings[:20])
        fields["facts"] = "\n".join(facts)[:3500]
    if not fields["objective"] and inquiry.issues:
        fields["objective"] = inquiry.issues[0].question
    if intake and intake.objective:
        fields["relief"] = intake.objective
    if intake and intake.location:
        fields["location"] = intake.location
        fields["jurisdiction"] = "Reported location: " + intake.location + ". Confirm the applicable forum and grounds."
    sellers = {item.value for record in files if record.extraction == "complete" for item in record.findings
               if item.group == "Recorded purchase details" and item.label == "Seller"}
    if len(sellers) == 1:
        fields["recipient"] = next(iter(sellers))
    filed = next((item for file in files if file.kind in ("judgment", "order")
                  for item in file.findings if item.label == "Case number"), None)
    if filed:
        fields["reference"] = filed.value
    case_text = " ".join([inquiry.title, inquiry.summary, *(row.claim.description for row in inquiry.findings[:20])])
    saved = [row for row in db.scalars(select(SavedResearch).where(SavedResearch.case_id == case.id,
             SavedResearch.reader_id == user.id).order_by(SavedResearch.created_at.desc()).limit(20))
             if visible_scope(db, case.id, user, row.scope)]
    return {"title": inquiry.title, "inquiry": inquiry, "kind": identify_matter(case_text).key,
            "files": files, "saved": saved, "fields": fields | {"advocate": user.name} | supplied,
            "retrieval": service.retrieval, "instruction_fields": supplied, "case_fields": fields, "profile_fields": {"advocate": user.name}}


def describe(key, service, *, legacy=False):
    spec = (LEGACY_ADVOCATE_REGISTRY if legacy else ADVOCATE_REGISTRY)[key]
    keys = ("complaint", "portal", "portal_documents", "territory", "district", "state", "national", "limit") if spec.official_topic == "commission" else (
        ("nch_role", "nch_submit", "nch_contact") if spec.official_topic == "helpline" else ())
    material = topic_material(service.retrieval, keys)
    sources = [citation(rows[0], TOPICS[topic].anchor).model_dump(mode="json") for topic, rows in material.items()]
    grounded = key == "consumer_complaint" and bool({"complaint", "portal_documents"} <= material.keys()) or (
        key == "grievance" and bool({"nch_role", "nch_submit"} <= material.keys()))
    classification = GROUNDED if grounded else "Review-required specimen" if spec.official_topic else GENERAL
    research = TEMPLATE_RESEARCH.get(key, {"basis": "Professional drafting convention for this purpose.", "verified_on": "",
        "signature": "Confirm the intended signatory and capacity where applicable.", "conditional": [], "accompanying": [],
        "format_review": "Confirm authority-specific requirements if filing is intended.", "format_sources": []})
    return asdict(spec) | {"key": key, "classification": classification,
                           "category": TEMPLATE_CATEGORY[key], "format_code": "B" if grounded else "D" if spec.official_topic else "C",
                           "research": research, "field_labels": {name: ADVOCATE_FIELDS[name] for name in spec.fields}, "sources": sources}


def recommendations(context):
    inquiry, kind = context["inquiry"], context["kind"]
    if not inquiry:
        return []
    if inquiry.judgment:
        return [{"key": key, "reason": "The authorized record contains a judgment. Organize its reasoning or assess its relevance."}
                for key in ("judgment_brief", "research_memo", "legal_opinion")]
    if kind in ("consumer", "warranty"):
        report_available = any(file.kind == "technical" or re.search(r"diagnos|technical|inspection", file.name, re.I) for file in context["files"])
        selected = [
            ("document_request", "Compare the existing technical report with any separate manufacturer findings or written refusal still outstanding." if report_available else
             "Request the diagnostic or decision records still needed to assess the warranty position."),
            ("demand_notice", "Set out the warranty response or remedy requested after reviewing the written terms."),
            ("consumer_complaint", "Prepare a conditional specimen if the advocate confirms the forum, dates and relief."),
            ("affidavit", "Prepare factual statements for review if the selected forum requires an affidavit."),
        ]
    elif kind == "rental":
        selected = [("demand_notice", "Set out the disputed deposit and ask for an itemized account of deductions."),
                    ("reply", "Use when a written demand or deduction notice has been received."),
                    ("settlement", "Record possible terms after checking the agreement and payment evidence."),
                    ("chronology", "Separate handover and other reported dates affecting the refund position.")]
    else:
        selected = [("case_brief", "Organize the authorized account and the unresolved issues."), (
            "document_request", "Request written confirmation of any material information still missing.")]
    if context["files"]:
        selected.append(("annexure_index", "Index documents selected from the current case scope."))
    selected.append(("analysis_report", "Document the evidence, competing positions, legal issues and investigation priorities."))
    if context["saved"]:
        selected.append(("research_memo", "The case has professional research findings available for review."))
    return [{"key": key, "reason": reason} for key, reason in selected]


def sections_for(key, fields, annexures, tone, context, template, *, omit=()):
    inquiry = context["inquiry"]
    legal_sources = {item["id"]: item for item in template["sources"]}
    law = []
    if fields.get("position"):
        law.append("Position provided for review: " + fields["position"])
    if template["version"] >= 2 and context["kind"] == "rental" and key in ("notice", "demand_notice", "reply", "legal_opinion", "research_memo"):
        location = " ".join((fields.get("location", ""), context["case_fields"].get("location", "")))
        if re.search(r"\b(?:maharashtra|pune|kothrud)\b", location, re.I):
            material = topic_material(context["retrieval"], ("rent_receipt", "rent_agreement"))
            statements = {
                "rent_receipt": "Section 31 of the Maharashtra Rent Control Act, 1999 concerns receipts for amounts received in respect of premises where applicable. Check the deposit payment record.",
                "rent_agreement": "Section 55 concerns written and registered tenancy or leave and licence agreements where applicable. Check the actual refund term, handover and any right to deduct amounts.",
            }
            for topic, passages in material.items():
                cite = citation(passages[0], TOPICS[topic].anchor).model_dump(mode="json")
                legal_sources[cite["id"]] = cite
                law.append(statements[topic])
    if context["kind"] in ("rental", "warranty", "consumer"):
        clause_terms = (r"deposit|deduct|handover|damage|refund" if context["kind"] == "rental" else r"warra|damag|repair|replac|diagnos|inspect|exclus|charg")
        clause_groups = {"Payments and financial duties", "Conditions and exceptions", "Termination and notice"}
        if template["version"] >= 2:
            clause_groups.add("Warranty coverage and exclusions")
        clauses = [item for record in context["files"] if record.kind not in ("judgment", "order") for item in record.findings
                   if item.group in clause_groups and re.search(clause_terms, item.value, re.I)]
        unique_clauses = {(item.value, item.source.document_id, item.source.passage_id): item for item in clauses}
        for item in list(unique_clauses.values())[:4]:
            law.append("Agreement excerpt for review · " + item.value + " (" + item.source.title + " · " +
                       (item.source.locator or "original document") + ")")
    if inquiry:
        statements = {}
        for issue in inquiry.issues[:6]:
            for requirement in issue.requirements[:3]:
                explanation = requirement.explanation.strip()
                condition = requirement.requirement.strip()
                text = explanation if condition in explanation else f"{explanation} {condition}".strip()
                statements.setdefault(requirement.topic, f"{requirement.heading}. {text}")
                for cite in requirement.sources:
                    legal_sources[cite.id] = cite.model_dump(mode="json")
        law.extend(statements.values())
    for saved in context["saved"][:5]:
        review = saved.reviews[0] if saved.reviews else None
        current = inquiry and saved.revision == inquiry.revision
        review_label = "Advocate reviewed" if review and review["state"] == "accepted" and current else (
            "Reconsider after investigation changes" if not current else "Saved research for review")
        law.append(f"{review_label} · {saved.result['heading']}. {saved.result['text'][:420]}")
        for cite in saved.result["sources"]:
            legal_sources[cite["id"]] = cite
    handoff = context.get("handoff", {})
    for part in handoff.get("sections", ()):
        if part["id"].startswith("law-") or part["id"] in {"opposing-arguments", "technical-follow-up"}:
            law.append(f"Research for review — {part['heading']}. {part['text'][:600]}")
            for cite in handoff.get("sources", ()):
                if cite["id"] in part["sources"]:
                    legal_sources[cite["id"]] = cite
    law.extend(f"{cite['title']} · {cite['section']} {cite['link']}" for cite in legal_sources.values())
    support = []
    if annexures:
        support.append("| Annexure | Document | Recorded date or location |")
        support.extend(f"| {item['label']} | {item['name'].replace('|', '/')} | {item['reference'].replace('|', '/')} |" for item in annexures)
    events = [f"{item.date or 'Date unconfirmed'} · {item.title} · {item.status}. {item.description[:220]} "
              f"({'; '.join(source.title + (' ' + source.locator if source.locator else '') for source in item.sources[:3])})"
              for item in inquiry.events[:14]] if inquiry else []
    evidence = [f"{row.claim.description} · {row.status.replace('_', ' ')}. {row.explanation} "
                f"({', '.join(source.title for source in row.claim.sources[:3])})" for row in inquiry.findings[:8]] if inquiry else []
    if inquiry:
        evidence.extend(row.title + ". " + row.reason for row in inquiry.comparisons[:5])
    priorities = [f"{row.title}. {row.action}" for row in inquiry.gaps[:6]] if inquiry else []
    court = [f"{group} · {item.value[:430]} ({item.source.title} · {item.source.locator or 'original record'})"
             for group, values in inquiry.judgment.items() for item in values[:2]] if inquiry else []
    get = lambda field: fields.get(field) or "[" + ADVOCATE_FIELDS[field] + "]"
    facts = get("facts")
    demand = get("relief")
    requested = fields.get("terms") if tone == "settlement" else ""
    requested = requested or demand
    if requested[-1] not in ".!?]":
        requested += "."
    requested = requested[:1].upper() + requested[1:]
    if tone == "settlement":
        request = "Our client proposes the following terms for discussion.\n" + requested
    elif tone == "neutral":
        request = "Please address the following request in writing.\n" + requested
    else:
        request = "On our client’s instructions, we make the following request.\n" + requested
    if fields.get("response_days"):
        request += f" Please respond within {fields['response_days']} days of receipt. This period is selected for this correspondence."
    elif "response_days" in template["fields"]:
        request += " [Confirm requested response period.]"
    proof = "\n".join(support) or "No supporting documents selected."
    numbered = "\n".join(f"{index}. {part}" for index, part in enumerate(facts.splitlines(), 1) if part.strip())
    values = {
        "Parties and instructions": f"From: {get('advocate') if key != 'grievance' else get('contact')}\n"
            f"On behalf of: {get('client')}\nTo: {get('recipient')}\nSubject: {fields.get('subject') or template['name']}\n[Confirm authority to act where applicable.]",
        "Notice under reply": get("reference") + "\nIdentify each allegation addressed below and verify the original notice and receipt date.",
        "Instructions and objective": (fields.get("subject") or context["title"]) + "\n" + get("objective"),
        "Material facts": numbered, "Material facts and assumptions": numbered,
        "Chronology": "\n".join(events) if events else "[Confirm the sequence, relevant dates and original records.]",
        "Legal and contractual position": "\n".join(law) or UNVERIFIED,
        "Applicable law and research": "\n".join(law) or UNVERIFIED,
        "Assessment and next steps": "\n".join(priorities) or "[Record the proposed next steps and any further review needed.]",
        "Evidence and competing positions": "\n".join(evidence) or fields.get("position") or "[Identify evidence and any opposing position.]",
        "Request and response period": request, "Further action and signature": (
            "All available rights and remedies are reserved. Please direct correspondence to the advocate listed above.\n[Advocate signature and date]"),
        "Forum and parties": get("forum") + "\nConsumer complaint no. [registry reference]\nAdvocate: " + get("advocate"),
        "1. Particulars of the complainant": "\n".join(get(field) for field in ("complainant_name", "complainant_address", "contact")),
        "2. Particulars of the opposite parties": get("opposite_parties"),
        "3. Detailed facts of the case": numbered, "4. Chronology of events": "\n".join(events) if events else
            "[List relevant dated events and their supporting records.]",
        "5. Relevant grounds of complaint": "\n".join(law) or UNVERIFIED,
        "6. Cause of action": get("cause_date"), "7. Territorial jurisdiction": get("jurisdiction"),
        "8. Pecuniary jurisdiction": "Consideration paid and applicable forum require verification. " + get("valuation"),
        "9. Limitation": get("limitation"), "10. Valuation and requested relief": get("valuation") + "\n" + demand,
        "Valuation and requested relief": get("valuation") + "\n" + demand,
        "11. Prayer for relief": "The complainant seeks the following relief, subject to the confirmed facts and legal basis. " + demand,
        "12. Verification": "[Confirm the statements, capacity, place, date and appropriate verification or affidavit.]\n[Complainant and advocate signatures]",
        "13. Supporting documents and annexures": proof, "Supporting documents": proof,
        "Forum and reference": get("forum") + "\n" + get("reference"), "Deponent": get("client") + "\n" + get("contact"),
        "Statements to verify": numbered, "Verification": get("verification") + "\n[Deponent signature and applicable attestation]",
        "Final packet pagination": "[Enter running page numbers after assembling the final filing packet.]",
        "Assumptions and reservations": "This opinion draft reflects the recorded instructions and sources available for review. Confirm factual assumptions, current authority and subsequent treatment. [Advocate approval and signature]",
        "Uploaded judgment": "\n".join(court) or "[Add the authorized judgment and identify findings by original paragraph.]",
    }
    if template["version"] >= 2:
        values.update(structured_sections(key, fields, annexures, context, template, values, law, evidence, priorities, proof, legal_sources))
    if key == "analysis_report" and inquiry:
        investigation = investigation_sections(inquiry)
        report_topics = {
            "Instructions and objective": ("Executive summary",),
            "Chronology": ("Factual and procedural chronology",),
            "Evidence and competing positions": ("Contradictions and discrepancies", "Argument–Evidence Matrix", "Evidence verification"),
            "Applicable law and research": ("Legal issues and verified research", "Jurisdiction and limitation", "Retrieved precedent"),
            "Assessment and next steps": ("Evidence gaps and investigation priorities", "Evidence map summary",
                                          "Private professional reviews", "Limitations", "Possible approaches"),
        }
        for heading, topics in report_topics.items():
            available = [(topic, investigation[topic]) for topic in topics if topic in investigation]
            if available:
                limit = 3200 // len(available)
                detail = "\n\n".join(topic + "\n" + text[:limit].rsplit("\n", 1)[0] + "\nSee the case workspace for the remaining findings."
                                     if len(text) > limit and "\n" in text[:limit] else topic + "\n" + text[:limit]
                                     for topic, text in available)
                values[heading] = (values[heading] + "\n\n" if heading == "Instructions and objective" else "") + detail
    sections = [{"id": str(index), "heading": title, "text": values[title][:3600]}
                for index, title in enumerate(template["sections"], 1) if title not in omit]
    return sections, list(legal_sources.values())


def structured_sections(key, fields, annexures, context, template, base, law, evidence, priorities, proof, legal_sources):
    inquiry = context["inquiry"]
    facts = fields.get("facts", "")
    relief = fields.get("relief") or "[Confirm the specific outcome requested.]"
    client = fields.get("client") or "[Confirm client or deponent name.]"
    signature = ("\n\n________________________\n" + (fields.get("advocate") or "[Confirm signatory]") + "\nDate: ____________________")
    timing = (f"Please reply within {fields['response_days']} days of receipt. This is a requested response period." if fields.get("response_days") else "[Confirm a suitable response period if needed.]")
    terms = fields.get("terms") or "[Record the proposed amount or performance, due dates and any conditions.]"
    subject = fields.get("subject") or template["name"]
    header = ("Sender: " + (fields.get("advocate") or "[Sender name]") + "\n" + (fields.get("sender_address") or "[Sender’s service address]") +
              "\nOn behalf of: " + client + "\nTo: " + (fields.get("recipient") or "[Recipient name]") + "\n" +
              (fields.get("recipient_address") or "[Full recipient address and PIN code]") + "\nSubject: " + subject + "\nDate: [Date of issue]")
    rows = [(item.date or "Date unconfirmed", item.title, item.status, "; ".join(source.title + (" " + source.locator if source.locator else "") for source in item.sources[:2]), item.description[:250])
            for item in inquiry.events[:18]] if inquiry else [(date, event, state, "Instructions", "Confirm original record") for date, event, state in chronology_for(facts)[:22]]
    chronology = section_table(("Date", "Event", "Status", "Source", "Notes"), rows) if rows else "[Confirm material dates and their original records.]"
    money = financial_text(money_account("\n".join((facts, fields.get("valuation", ""), relief)))) or fields.get("valuation") or "[Confirm the amount and its calculation.]"
    facts_for_review = base["Material facts"]
    grounds = "\n".join(law) or UNVERIFIED
    if key == "notice" and context["kind"] in ("warranty", "consumer"):
        diagnostic_records = [record for record in context["files"] if record.extraction == "complete" and any(
            item.group == "Diagnostic findings and limits" for item in record.findings)]
        for record in diagnostic_records[:2]:
            observations = [f"{item.value} ({record.name} · {item.source.locator or 'original record'})" for item in record.findings
                            if item.group == "Diagnostic findings and limits" and item.label != "Serial number"]
            facts_for_review += "\n\nReported technical findings for review\n" + "\n".join(dict.fromkeys(observations[:4]))
            grounds = "\n".join((f"{record.name} · {record.limitation}", grounds))
    next_steps = "\n".join(priorities) or "[Confirm missing records and the owner of the next action.]"
    file_rows = [(str(index), item.name, item.category, item.extraction) for index, item in enumerate(context["files"], 1)] if key == "client_report" else []
    if key == "consumer_complaint":
        legal = consumer_analysis(fields, context["retrieval"])
        for cite in legal["sources"]:
            legal_sources[cite["id"]] = cite
        sworn = "I, " + (fields.get("complainant_name") or "[Full legal name]") + ", will verify the numbered statements after checking each against my personal knowledge or the identified records.\n\n[Specify paragraph numbers, capacity and source of information.]\nPlace: __________    Date: __________\n\n________________________\nComplainant or authorized signatory. Confirm affidavit and attestation with the registry."
        links = [f"{source['title']} · {source['section']} {source['link']}" for source in legal["sources"]]
        return {"4. Chronology of events": chronology, "5. Relevant grounds of complaint": "\n\n".join([*legal["grounds"], *links]) or grounds,
                "6. Cause of action": fields.get("cause_date") or legal["cause"],
                "7. Territorial jurisdiction": fields.get("jurisdiction") or (("Reported location: " + fields["location"] + ". ") if fields.get("location") else "") + "Confirm an applicable territorial ground and enter the Commission’s location.",
                "8. Pecuniary jurisdiction": legal["forum"], "9. Limitation": fields.get("limitation") or legal["limitation"] or base["9. Limitation"],
                "10. Valuation and requested relief": legal["calculation"], "11. Prayer for relief": "The complainant requests the following orders, subject to proof and the Commission’s findings.\n" + relief,
                "12. Verification": sworn}
    court = inquiry.judgment if inquiry else {}
    identification = [item for record in context["files"] if record.kind in ("judgment", "order")
                      for item in record.findings if item.group == "Identification"]

    def court_entry(item, label=""):
        return f"{label}{item.value} ({item.source.title}, {item.source.locator or 'original record'})"

    def court_text(*groups):
        rows = [part for group in groups for part in court.get(group, ())]
        return "\n".join(court_entry(part) for part in rows[:10]) or "[Confirm from the original judgment.]"

    court_identity = "\n".join(court_entry(item, item.label + ": ") for item in identification[:10])
    return {
        "Notice particulars": header,
        "Material facts": facts_for_review,
        "Obligation and alleged breach": ("The following material is relied on for review of the alleged breach.\n" + grounds),
        "Formal demand": "We ask that you address the following on behalf of " + client + ".\n" + relief + "\n" + timing,
        "Reservation and unsigned signature": "Our client reserves any applicable remedies. Please send your written response to the sender above." + signature,
        "Origin of obligation": facts_for_review, "Payment and balance": money,
        "Demand and payment arrangements": relief + "\n" + timing + "\n" + (fields.get("payment_instructions") or "[Confirm an agreed payment method if required.]"),
        "Preliminary position": fields.get("position") or "[Record the position after checking the notice and instructions.]",
        "Response to allegations": fields.get("response") or "[Quote or identify the relevant notice paragraphs. Record each admission, denial, or clarification and its supporting material.]",
        "Response to the demand": relief + "\n" + timing,
        "Parties and proposal": f"From {client}\nTo {fields.get('recipient') or '[Other party]'}\nSubject: {subject}",
        "Background to settlement": facts_for_review,
        "Proposed settlement terms": terms,
        "Implementation and acceptance": timing + "\n[Confirm due dates, responsibilities and acceptance procedure.]\nThis proposal is for discussion and requires separate confirmation by both parties.",
        "Grievance and relevant background": facts_for_review,
        "Administrative action requested": (fields.get("authority_details") or "[Confirm the office and power relevant to the request.]") + "\n" + relief,
        "Contact and unsigned signature": (fields.get("contact") or "[Contact for correspondence]") + signature,
        "Records requested and purpose": (relief if fields.get("relief") else "[List each record sought and the point it will clarify.]") + "\n" + (fields.get("position") or "Identify the date range, transaction or case reference for each record."),
        "Reply method and timing": (fields.get("contact") or "[Reply address or email]") + "\n" + timing,
        "Consumer and business": f"Consumer: {client}\nBusiness: {fields.get('recipient') or '[Confirm the business]'}\nContact: {fields.get('contact') or '[Consumer contact]'}",
        "Transaction and grievance": facts_for_review + "\n" + (fields.get("valuation") or ""),
        "Previous resolution efforts": "\n".join(event for _, event, *_ in rows if re.search(r"visit|complain|request|contact|refus|service", event, re.I)) or "[Supply dates of earlier requests and replies.]",
        "Outcome sought": relief,
        "Basis of knowledge": fields.get("basis_of_knowledge") or "[Identify each paragraph based on personal knowledge and each based on information or records, naming its source.]",
        "Verification": (fields.get("verification") or "[Verify which numbered statements are true from personal knowledge and which are based on identified records.]\nPlace: __________    Date: __________") + "\n\n________________________\nDeponent",
        "Unsigned attestation": "[Complete only through the appropriate officer if required by the applicable rules.]\n\n________________________\nAttesting officer, date and place",
        "Case identification and objective": (context["title"] or subject) + "\n" + (fields.get("objective") or "[Confirm reason for preparing the brief.]"),
        "Executive assessment": "\n".join(f"{item.question} {item.assessment}" for item in inquiry.issues[:3]) if inquiry and inquiry.issues else "[Confirm the material issues and procedural posture.]",
        "Legal issues and posture": grounds, "Investigation priorities": next_steps,
        "Court and case identification": "\n".join(filter(None, (context["title"], court_identity,
            court_text("Parties and roles") if court.get("Parties and roles") else ""))) or "[Add the authorized judgment to verify its court, citation and date.]",
        "Material background": court_text("Material background", "Material facts"),
        "Procedural history and earlier awards": court_text("Procedural history", "Earlier awards"),
        "Questions and party submissions": court_text("Questions addressed", "Party submissions", "Parties' submissions"),
        "Legislation and reasoning": court_text("Legislation discussed", "Applicable law", "Court reasoning", "Judicial observations"),
        "Final operative result": court_text("Operative result"),
        "Professional relevance": (fields.get("objective") or "Identify which issue the reasoning may assist and compare the material facts.") + " Confirm applicability and subsequent treatment before relying on the decision.",
        "Instructions and questions": (fields.get("objective") or "[Confirm questions presented and scope of instructions.]"),
        "Analysis and alternatives": "\n".join(evidence) or fields.get("position") or "[Apply the verified rules to the stated facts and test alternative interpretations.]",
        "Conditional conclusions": next_steps,
        "Research objective": fields.get("objective") or "[Identify the legal question and relevant date or jurisdiction.]",
        "Short answer": fields.get("position") or ("\n".join(law[:2]) if law else "[Summarize what the verified authorities support and identify unresolved points.]"),
        "Issue and proposed position": (fields.get("objective") or "[Identify the issue]") + "\n" + (fields.get("position") or "[Confirm proposed position]"),
        "Supporting propositions": "\n".join(evidence) or "[Identify propositions and original evidentiary support.]",
        "Potential opposing arguments": "\n".join(row.title + ". " + row.reason for row in inquiry.comparisons[:5]) if inquiry and inquiry.comparisons else "[Identify the opposition’s possible position and supporting material.]",
        "Remaining weaknesses": next_steps,
        "Consultation scope": (fields.get("objective") or "[Confirm consultation instructions and scope]") + "\nClient: " + client,
        "Client's reported concern": facts_for_review,
        "Documents reviewed": section_table(("No.", "Document", "Type", "Status"), file_rows) if file_rows else "No reviewed documents identified in the current context.",
        "Preliminary legal information": grounds,
        "Options and action plan": next_steps,
        "Chronology": chronology, "Document inventory": section_table(("No.", "Record", "Type", "Date or locator", "Status"),
            [(i, row["name"], row.get("description", ""), row["reference"], "Selected case record") for i, row in enumerate(annexures, 1)]) if annexures else proof,
        "Annexure index": section_table(("No.", "Annexure", "Record", "Date or locator", "Running pages"),
            [(i, row["label"], row["name"], row["reference"], "After assembly") for i, row in enumerate(annexures, 1)]) if annexures else proof,
        "Material statements by source": "\n".join(evidence) or facts_for_review,
        "Transaction and basis of claim": facts_for_review, "Financial calculation": money, "Amounts requested": relief,
    }

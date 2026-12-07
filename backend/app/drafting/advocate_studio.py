import re
from dataclasses import asdict

from sqlalchemy import select

from ..documents.decoder import AMOUNT
from ..intelligence.matter import identify_matter
from ..intelligence.resolution.legal import TOPICS, citation, topic_material
from ..models import ProfessionalIntake, SavedResearch
from ..workbench.inquiry import load_inquiry
from .professional_context import investigation_sections
from ..workbench.professional import files_for
from ..workbench.studio_scope import visible_scope
from .registry import ADVOCATE_FIELDS, ADVOCATE_REGISTRY, GENERAL, GROUNDED

INTENT = (
    ("unsupported", r"\b(?:bail|writ petition|special leave petition|quashing|charge.?sheet|criminal complaint|divorce petition|succession certificate|specific performance suit|contempt petition)\b"),
    ("consumer_complaint", r"\b(?:consumer complaint|commission complaint|consumer forum complaint)\b"),
    ("grievance", r"\b(?:consumer grievance|helpline grievance)\b"),
    ("reply", r"\b(?:reply|respond|response)\b.{0,40}\bnotice\b"),
    ("demand_notice", r"\bdemand notice\b"),
    ("notice", r"\b(?:legal notice|deposit recovery notice|refund notice|warranty notice)\b"),
    ("settlement", r"\bsettlement (?:proposal|offer|letter)\b"),
    ("representation", r"\brepresentation letter\b"),
    ("document_request", r"\b(?:request for documents|request for clarification|request.{0,30}diagnostic report)\b"),
    ("affidavit", r"\baffidavit\b"),
    ("analysis_report", r"\b(?:evidence analysis|investigation) report\b"),
    ("client_report", r"\bclient (?:consultation )?report\b"),
    ("judgment_brief", r"\bjudgment (?:analysis|brief)\b"),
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


def instructions_for(instruction):
    data = {}
    if instruction:
        data["objective"] = instruction
    for field, label in (("client", "client"), ("recipient", "recipient|landlord|respondent"), ("subject", "subject"),
                         ("advocate", "advocate"), ("reference", "notice reference|case number")):
        match = re.search(rf"(?im)^\s*(?:{label})\s*:\s*([^\r\n]{{2,180}})", instruction)
        if match:
            data[field] = match[1].strip()
    deadline = re.search(r"\b(?:request|respond|response|reply)\b[^.;\n]{0,35}\bwithin\s+(\d{1,3})\s+days\b", instruction, re.I)
    if deadline:
        data["response_days"] = deadline[1]
    request = re.search(r"\b(?:seeking|requesting|demanding)\s+([^.;\n]{5,220})", instruction, re.I)
    if request:
        data["relief"] = re.split(r"\s+(?:withheld|retained|because|after)\b", request[1], maxsplit=1, flags=re.I)[0].strip()
    amount = AMOUNT.search(instruction)
    if amount:
        data["valuation"] = amount[0]
    reported = re.findall(r"(?m)^\s*(?:facts|background|chronology)\s*:\s*(.+)$", instruction, re.I)
    separate = re.split(r"(?<=[.!?])\s+|\n+", instruction)
    for sentence in separate:
        if re.match(r"\s*(?:draft|write|prepare|generate|please|request|subject\s*:|recipient\s*:)", sentence, re.I):
            continue
        if re.search(r"\b(?:withheld|paid|purchased|received|returned|signed|alleges?|refused|deducted)\b", sentence, re.I):
            reported.append(sentence.strip())
    retained = re.search(r"\b(security deposit|rental deposit)\s+(withheld|retained)([^.;\n]{0,110})", instruction, re.I)
    if not reported and retained:
        quoted = retained[0].strip().rstrip(" ,")
        reported.append("The instructions describe a " + quoted + ".")
        if amount:
            reported.append("The amount stated in the instructions is " + amount[0] + ".")
    if reported:
        data["facts"] = "\n".join(dict.fromkeys(reported))
    return data


def context_for(db, case, user, service, access, instruction=""):
    if not case:
        return {"title": "", "inquiry": None, "kind": identify_matter(instruction).key,
                "files": [], "saved": [], "fields": instructions_for(instruction)}
    inquiry = load_inquiry(db, case, user, service, include_graph=False)
    files = files_for(db, case, user, access)
    intake = db.get(ProfessionalIntake, case.id) if access.owner else None
    fields = {"subject": inquiry.title, "facts": inquiry.summary,
              "objective": intake.objective if intake else "", "client": intake.client if intake else "",
              "advocate": user.name}
    if not fields["facts"] and inquiry.findings:
        fields["facts"] = "\n".join(f"{item.claim.description} ({item.character.lower()})" for item in inquiry.findings[:8])
    if not fields["objective"] and inquiry.issues:
        fields["objective"] = inquiry.issues[0].question
    if intake and intake.objective:
        fields["relief"] = intake.objective
    if intake and intake.location:
        fields["jurisdiction"] = "Reported location: " + intake.location + ". Confirm the applicable forum and grounds."
    filed = next((item for file in files if file.kind in ("judgment", "order")
                  for item in file.findings if item.label == "Case number"), None)
    if filed:
        fields["reference"] = filed.value
    case_text = " ".join([inquiry.title, inquiry.summary, *(row.claim.description for row in inquiry.findings[:20])])
    saved = [row for row in db.scalars(select(SavedResearch).where(SavedResearch.case_id == case.id,
             SavedResearch.reader_id == user.id).order_by(SavedResearch.created_at.desc()).limit(20))
             if visible_scope(db, case.id, user, row.scope)]
    return {"title": inquiry.title, "inquiry": inquiry, "kind": identify_matter(case_text).key,
            "files": files, "saved": saved, "fields": fields | instructions_for(instruction)}


def describe(key, service):
    spec = ADVOCATE_REGISTRY[key]
    keys = ("complaint", "portal", "portal_documents", "territory", "district", "state", "national", "limit") if spec.official_topic == "commission" else (
        ("nch_role", "nch_submit", "nch_contact") if spec.official_topic == "helpline" else ())
    material = topic_material(service.retrieval, keys)
    sources = [citation(rows[0], TOPICS[topic].anchor).model_dump(mode="json") for topic, rows in material.items()]
    grounded = key == "consumer_complaint" and bool({"complaint", "portal_documents"} <= material.keys()) or (
        key == "grievance" and bool({"nch_role", "nch_submit"} <= material.keys()))
    return asdict(spec) | {"key": key, "classification": GROUNDED if grounded else "Review-required specimen" if spec.official_topic else GENERAL,
                           "field_labels": {name: ADVOCATE_FIELDS[name] for name in spec.fields}, "sources": sources}


def recommendations(context):
    inquiry, kind = context["inquiry"], context["kind"]
    if not inquiry:
        return []
    if inquiry.judgment:
        return [{"key": key, "reason": "The authorized record contains a judgment. Organize its reasoning or assess its relevance."}
                for key in ("judgment_brief", "research_memo", "legal_opinion")]
    if kind in ("consumer", "warranty"):
        selected = [
            ("document_request", "Request the diagnostic or decision records still needed to assess the warranty position."),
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


def sections_for(key, fields, annexures, tone, context, template):
    inquiry = context["inquiry"]
    legal_sources = {item["id"]: item for item in template["sources"]}
    law = []
    if fields.get("position"):
        law.append("Position provided for review: " + fields["position"])
    if context["kind"] == "rental":
        clauses = [item for record in context["files"] if record.kind == "agreement" for item in record.findings
                   if item.group in ("Payments and financial duties", "Conditions and exceptions", "Termination and notice")
                   and re.search(r"deposit|deduct|handover|damage|refund", item.value, re.I)]
        unique_clauses = {(item.value, item.source.document_id, item.source.passage_id): item for item in clauses}
        for item in list(unique_clauses.values())[:4]:
            law.append("Agreement excerpt for review · " + item.value + " (" + item.source.title + " · " +
                       (item.source.locator or "original document") + ")")
    if inquiry:
        for issue in inquiry.issues[:6]:
            for requirement in issue.requirements[:3]:
                law.append(requirement.heading + ". " + requirement.explanation + " " + requirement.requirement)
                for cite in requirement.sources:
                    legal_sources[cite.id] = cite.model_dump(mode="json")
    for saved in context["saved"][:5]:
        review = saved.reviews[0] if saved.reviews else None
        current = inquiry and saved.revision == inquiry.revision
        review_label = "Advocate reviewed" if review and review["state"] == "accepted" and current else (
            "Reconsider after investigation changes" if not current else "Saved research for review")
        law.append(f"{review_label} · {saved.result['heading']}. {saved.result['text'][:420]}")
        for cite in saved.result["sources"]:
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
                for index, title in enumerate(template["sections"], 1)]
    return sections, list(legal_sources.values())

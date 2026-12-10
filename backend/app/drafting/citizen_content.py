from ..db import utc_now
from ..intelligence.matter import identify_matter
from ..intelligence.resolution.planning import format_amount
from ..intelligence.resolution.service import LOCAL_TIME
from .case_context import case_version, describe, recommendations, reference
from .registry import FIELDS, REGISTRY


REPORT_SECTIONS = {
    "summary": "Case title, category and objective",
    "executive": "Executive case summary",
    "parties": "Parties and their positions",
    "facts": "Important facts",
    "timeline": "Chronological timeline",
    "documents": "Uploaded documents and findings",
    "claims": "Claim and evidence verification",
    "issues": "Unresolved discrepancies and missing evidence",
    "rights": "Potentially relevant legal provisions",
    "options": "Available resolution options",
    "roadmap": "Personalized action roadmap and progress",
    "drafts": "Recommended documents",
    "sources": "Official sources and citations",
    "limits": "Current limitations",
}


def text_items(items, empty=""):
    return "\n".join(items) or empty


def source_label(source, annexures):
    if not source:
        return ""
    identifier = annexures.get(source.document_id, {}).get("identifier", "")
    return " (" + " · ".join(filter(None, (identifier or source.title, source.locator))) + ")"


def chronology(context, annexures=None, max_events=80):
    ids = {row["id"]: row for row in (annexures or [])}
    return text_items([f"{event.date or 'Date to confirm'} | {event.title} | {event.status}. {event.description}"
                       + "".join(source_label(source, ids) for source in event.sources[:2])
                       for event in context.investigation.timeline[:max_events]], "No dated records available.")


def timeline_table(context):
    rows = [("Date", "Event", "Status and source")]
    rows.extend((event.date or "To confirm", event.title, event.status + ". " + event.description +
                 "".join(source_label(source, {}) for source in event.sources[:2])) for event in context.investigation.timeline)
    return table_text(rows) if len(rows) > 1 else "No dated records available."


def source_line(cite):
    return f"{cite.title} / {cite.section} ({cite.publisher}) {cite.link}"


def report_sections(context, included):
    overview, investigation, plan = context.overview, context.investigation, context.plan
    ids = {}
    citations = {cite.id: cite for right in plan.rights for cite in right.sources}
    citations.update({cite.id: cite for authority in plan.authorities for cite in authority.sources})
    positions = [f"{party.label}: {party.value} ({party.state.replace('_', ' ')})" + source_label(party.source, ids)
                 for party in overview.parties]
    positions.extend(f"{row.claim.atom.party}: {row.claim.description} ({row.status.replace('_', ' ')})"
                     for row in investigation.findings if row.claim.atom.event in ("denial", "deduction") and
                     row.claim.atom.party not in ("Citizen", "Unknown"))
    content = {
        "summary": f"{overview.title}\nCategory: {overview.category} / {overview.subtype}\nObjective: {context.fields()['relief'] or 'To confirm'}",
        "executive": overview.summary,
        "parties": text_items(list(dict.fromkeys(positions)), "Party details remain to be confirmed."),
        "facts": text_items([f"{item.label}: {item.value} ({item.state.replace('_', ' ')})" + source_label(item.source, ids)
                            for item in overview.facts]),
        "timeline": timeline_table(context),
        "documents": text_items([f"{file.name} | {file.reading.category} | {file.extraction}; reading review: {file.review}.\n"
                                 f"{file.reading.summary} {file.reading.limits}" + source_label(file.reading.source, ids)
                                 for file in context.files], "No documents uploaded."),
        "claims": text_items([f"{row.claim.atom.party} · {row.claim.description} — {row.status.replace('_', ' ')}. {row.explanation}"
                             + "".join(source_label(source, ids) for source in row.claim.sources[:2])
                             + text_items(["\n  Supporting: " + link.statement + "".join(source_label(source, ids) for source in link.sources[:2])
                                           for link in row.supports])
                             + text_items(["\n  Conflicting: " + link.statement + "".join(source_label(source, ids) for source in link.sources[:2])
                                           for link in row.conflicts])
                             + text_items(["\n  Qualifying: " + link.statement + "".join(source_label(source, ids) for source in link.sources[:2])
                                           for link in row.qualifying])
                             + (f"\n  Review: {row.review.replace('_', ' ')}. {row.clarification or row.review_note}" if row.review != "unreviewed" else "")
                             for row in investigation.findings], "No distinct claims extracted."),
        "issues": text_items([f"{item.title}: {item.reason} {item.action}" for item in investigation.discrepancies] +
                             [f"{gap.title}: {gap.reason} {gap.action}" for gap in investigation.gaps], "No gap identified in the available material."),
        "rights": text_items([f"{right.heading}: {right.meaning}\n{right.relevance} {right.conditions}"
                              + text_items(["\n  " + source_line(cite) for cite in right.sources])
                              for right in plan.rights], plan.coverage),
        "options": text_items([f"{option.label}: {option.rationale} {option.conditions} {option.limitations}" for option in plan.options]),
        "roadmap": text_items([f"Immediate next action: {plan.immediate.title}. {plan.immediate.reason}", *(
            f"{step.title} — {step.status.replace('_', ' ')}. {step.purpose}" for step in plan.steps)]),
        "drafts": text_items([*(f"{item['title']} ({item['stage']}): {item['purpose']}" for item in recommendations(context)),
                              *(f"Saved draft: {title}" for title in context.existing_documents)], "No current draft recommendation."),
        "sources": text_items([source_line(cite) for cite in citations.values()], "No official case-specific citations were retrieved."),
        "limits": text_items([investigation.notice, plan.coverage,
                              "This report is for preparation. Review the underlying records before sharing it."]),
    }
    return [(title, content[key]) for key, title in REPORT_SECTIONS.items() if key in included and content[key]]


def annexure_text(annexures):
    if not annexures:
        return "No uploaded records selected for attachment."
    rows = [("Annexure", "Document", "Date", "Description and location")]
    rows.extend((row["identifier"], row["name"], row["date"] or "Unconfirmed",
                 row["description"] + (f" / {row['location']}" if row["location"] else "")) for row in annexures)
    return table_text(rows)


def table_text(rows):
    return "\n".join("| " + " | ".join(value.replace("|", "/").replace("\n", " ") for value in row) + " |" for row in rows)


def facts(context, annexures):
    ids = {annexure["id"]: annexure for annexure in annexures}
    facts = [f"{item.label}: {item.value} ({item.state.replace('_', ' ')})." + source_label(item.source, ids)
             for item in (*context.overview.facts, *context.overview.events) if item.state != "unknown"]
    observations = [f"{file.name} records: {field.value}" + source_label(field.source, ids)
                    for file in context.files if file.reading.kind in ("job", "decision", "diagnosis") and file.extraction == "complete"
                    for field in file.reading.findings if field.key in ("observations", "status", "problem")]
    account = [f"Complainant’s account (reported): {context.case.description}"] if context.case.description else []
    return text_items([*(f"{i}. {item}" for i, item in enumerate((*account, *facts, *dict.fromkeys(observations)), 1)),
                       "An observation about visible damage does not establish the cause of the malfunction. Confirm the scope and reliability of any technical records."
                       if context.kind == "consumer" else "Compare the parties’ accounts with the original records before relying on them."])


def build_content(context, key, supplied, ids, included, prepared_at=None, annexure_order=None):
    template = REGISTRY[key]
    meta = describe(context, key)
    fields = context.fields() | supplied
    def field(name):
        return fields.get(name) or f"[{FIELDS[name]}]"
    files = {file.id: file for file in context.files}
    selected = set(ids)
    annexures = [reference(files[identifier]) | {"identifier": f"A-{i}"} for i, identifier in enumerate(annexure_order or ids, 1)
                 if identifier in selected and identifier in files]
    listing = annexure_text(annexures)
    missing_records = [gap.title for gap in context.investigation.gaps if gap.priority == "Important"]
    relief = field("relief")
    preference = context.plan.preference
    if preference.amount:
        relief += f". Claimed amount: {format_amount(preference.amount)}. Basis: {preference.justification}"
    if key == "commission":
        authority = context.authority("commission")
        rights = [right for right in context.plan.rights if any(cite.section in ("2", "34", "35", "39", "69") for cite in right.sources)]
        grounds = text_items([f"{right.heading}: {right.meaning} {right.conditions}" + text_items(
            ["\n" + source_line(cite) for cite in right.sources]) for right in rights], "[Applicable legal grounds to review]")
        values = (
            "BEFORE THE " + (fields.get("forum") or "APPROPRIATE CONSUMER DISPUTES REDRESSAL COMMISSION") +
            "\nConsumer Complaint No. [To be assigned]\nIN THE MATTER OF\n" + field("complainant_name") + "\nVERSUS\n" + field("opposite_parties"),
            field("complainant_name") + "\n" + field("complainant_address") + "\n" + field("contact"),
            field("opposite_parties") + "\nConfirm which parties were involved and the basis for including each one.",
            facts(context, annexures), chronology(context, annexures),
            grounds, field("cause_date") + "\n[Identify the event relied on and the records that establish it.]",
            (f"Reported location: {context.overview.location}.\n" if context.overview.location != "Location to confirm" else "") +
            "Confirm the relevant territorial facts with the Commission. " + field("forum"),
            authority.jurisdiction if authority else "[Consideration paid and proper Commission tier to confirm]",
            (authority.deadline if authority else "[Applicable filing requirements and time limit to confirm]") + "\nReported basis: " + field("cause_date"),
            relief + "\n[Any separate losses or expenses require your calculation and evidence.]",
            "I request that the Commission consider granting the following relief if supported by its findings:\n" + relief,
            "[Complete the applicable verification after reviewing the contents.]\nSignature: ____________________\nPlace: __________  Date: __________",
            listing)
        content = list(zip(template.sections, values, strict=True))
    elif key == "report":
        content = report_sections(context, included)
    elif key == "complaint_email":
        labels = {"Purchase amount", "Reported warranty", "Purchase"}
        facts_from_case = [f"{item.label}: {item.value}" for item in (*context.overview.facts, *context.overview.events)
                           if item.label in labels and item.state in ("reported", "document_record")]
        account = "\n".join((context.overview.summary, *facts_from_case))
        subject = "Warranty complaint about " + context.overview.title
        message = (f"Subject: {subject}\nTo: {field('recipient')}\n\nDear customer support team,\n\n" + account +
                   f"\n\nI ask that you address the following: {relief}\n\nPlease reply in writing and explain the warranty term and records supporting your decision." +
                   f"\n\nRegards,\n{field('sender')}\n{field('contact')}")
        if fields.get("language") in ("hi", "mr"):
            if fields["language"] == "hi":
                localized_relief = {"Replacement": "प्रतिस्थापन", "Refund": "धनवापसी", "Repair": "मरम्मत"}.get(relief, relief)
                message = (f"विषय: वारंटी सेवा के बारे में शिकायत\nप्रति: {field('recipient')}\n\nप्रिय ग्राहक सेवा टीम,\n\n"
                           f"मेरी वारंटी शिकायत का विवरण नीचे है। कृपया बिल और सेवा रिकॉर्ड की जाँच करें।\nमामले का विवरण मूल भाषा में दिया गया है।\n{account}\n\n"
                           f"मेरा अनुरोध: {localized_relief}\nकृपया निर्णय और लागू वारंटी शर्त लिखित रूप में भेजें।\n\nधन्यवाद,\n{field('sender')}\n{field('contact')}")
            else:
                localized_relief = {"Replacement": "बदली", "Refund": "परतावा", "Repair": "दुरुस्ती"}.get(relief, relief)
                message = (f"विषय: वॉरंटी सेवेसंबंधी तक्रार\nप्रति: {field('recipient')}\n\nप्रिय ग्राहक सेवा पथक,\n\n"
                           f"माझ्या वॉरंटी तक्रारीचा तपशील खाली दिला आहे. कृपया बिल आणि सेवा नोंदी तपासा.\nप्रकरणाचा तपशील मूळ भाषेत दिला आहे.\n{account}\n\n"
                           f"माझी विनंती: {localized_relief}\nकृपया निर्णय आणि लागू वॉरंटीची अट लेखी पाठवा.\n\nधन्यवाद,\n{field('sender')}\n{field('contact')}")
        if identify_matter(context.case.description).key != "warranty":
            language = fields.get("language")
            account = context.case.description.strip() or context.overview.summary
            if language == "hi":
                message = f"विषय: शिकायत और समाधान का अनुरोध\nप्रति: {field('recipient')}\n\nमामले का विवरण मूल भाषा में:\n{account}\n\nमेरा अनुरोध: {localized_relief}\nकृपया लिखित उत्तर दें।"
            elif language == "mr":
                message = f"विषय: तक्रार आणि निराकरणाची विनंती\nप्रति: {field('recipient')}\n\nमूळ भाषेत प्रकरणाचा तपशील:\n{account}\n\nमाझी विनंती: {localized_relief}\nकृपया लेखी उत्तर द्या."
            else:
                message = f"Subject: {context.overview.title}\nTo: {field('recipient')}\n\n{account}\n\nI request the following: {relief}. Please confirm your proposal and the expected date in writing."
            message += ("\n\nधन्यवाद," if language in ("hi", "mr") else "\n\nRegards,") + f"\n{field('sender')}\n{field('contact')}"
        content = [("Email", message), ("Supporting records", listing)]
    elif key in ("index", "annexures", "chronology", "rental_review", "affidavit"):
        values = {"Supporting records": listing, "Chronology": chronology(context, annexures),
                  "Final packet pagination": "[Enter continuous page references after assembling the final packet.]",
                  "Facts to verify": facts(context, annexures), "Items to confirm": template.review}
        content = [(part, values[part]) for part in template.sections]
    else:
        step_key = {"complaint": "written", "grievance": "helpline", "refund_request": "written",
                    "deductions": "deductions", "demand": "written"}.get(key, key)
        step = context.step(step_key)
        message = step.message if step else ""
        if not message and step_key == "written":
            message = context.overview.summary
        if key == "reconsideration":
            message = "Please consider the inspection findings and provide your written response, including the applicable warranty terms.\n" + text_items([
                file.name + ": " + file.reading.summary + " " + file.reading.limits for file in context.files
                if file.reading.kind == "diagnosis" and file.extraction == "complete" and file.review not in ("changed", "needs_review")])
        elif key == "inspection":
            message = "Please test the reported problem and record the method, observations and limits of your inspection in writing.\n" + context.overview.summary
        elif key == "repair_evidence":
            message = "Please send the itemized repair or cleaning invoices and the dated condition records used to calculate the withheld deposit."
        elif key == "settlement":
            message = "I propose the following terms for review and written agreement:\n" + field("terms")
        if key in ("complaint", "grievance", "refund_request", "demand", "written_request"):
            if (fields.get("relief") and fields["relief"] != context.fields()["relief"]) or key == "written_request":
                message = context.overview.summary + "\n\nRequested outcome: " + relief
            if "Available records:" in message:
                message = message.split("Available records:", 1)[0].strip()
        if key == "complaint":
            linked = {item["id"]: item for item in annexures}
            dates = [f"{event.date} · {event.title}" + source_label(next(iter(event.sources), None), linked)
                     for event in context.investigation.timeline if event.date and event.title != "Purchase"][:9]
            if dates:
                message += "\n\nChronology from the case records\n" + text_items(dates)
            if missing_records:
                message += "\n\nPlease address these outstanding matters in your written response\n" + text_items(
                    [f"- {item}" for item in missing_records])
        elif key in ("refund_request", "demand"):
            handover = [event.date for event in context.investigation.timeline if event.title == "Key handover" and event.status == "disputed"]
            if handover:
                message += "\n\nThe records differ on when the keys were returned (" + " and ".join(handover) + (
                    "). Please confirm the date and explain which agreement term and itemized records support any deduction.")
        if message.startswith("To: "):
            message = message.split("\n\n", 1)[-1]
        content = [("Request", ("To: " + field("recipient") + "\n\n" if "recipient" in template.fields else "") + message),
                   ("Supporting records", listing)]
        if "Signature" in template.sections:
            content.append(("Signature", field("sender") + "\n" + field("contact") + "\nDate: ____________________"))
        elif "sender" in template.fields:
            content[0] = ("Request", content[0][1] + "\n\nSubmitted by: " + field("sender") + "\n" + field("contact"))
    # Keep generated sections bounded. Users can review the case workspace for full source detail.
    sections = [{"title": name, "text": (body[:38000] + "\n[More detail available in the case workspace.]" if len(body) > 38000 else body)}
                for name, body in content]
    signatures = {
        "title": template.name, "sections": sections, "annexures": annexures,
        "fields": {name: fields.get(name, "") for name in template.fields},
        "missing": [FIELDS[name] for name in template.fields if not fields.get(name)],
        "missing_records": missing_records if key in ("commission", "rental_review") or key == "report" and "issues" in included else [],
        "sources": meta["sources"],
        "classification": meta["classification"], "version": template.version,
    }
    return signatures | {"case_version": case_version(context), "prepared_at": prepared_at or utc_now().astimezone(LOCAL_TIME).date().isoformat()}


def render_body(state, report=False):
    content = "\n\n".join("## " + part["title"] + "\n" + part["text"] for part in state["sections"])
    if report:
        content = (f"Prepared {state['prepared_at']}\nCase data version: {state['case_version'][:16]}\n\n" + content)
    return content

import re
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
from types import SimpleNamespace

import pymupdf

from ..config import ROOT
from ..documents.professional import judgment
from ..intelligence.conversation import FAULT, NEW_EVIDENCE, components_for, explicit_topic, plan_for
from ..intelligence.chat_triage import log_route, reporting_reference, safety_context, safety_steps, semantic_topic
from ..intelligence.criminal_procedure import complaint_comparison
from ..intelligence.interview import OUTSIDE
from ..intelligence.legal_intent import choose_case_findings, referenced_sections
from ..intelligence.matter import identify_matter
from ..intelligence.numbers import monetary_facts
from ..intelligence.resolution.legal import TOPICS, citation, commission_band, commission_thresholds, topic_material
from ..intelligence.service_complaints import banking_steps, current_bank_context, financial_fraud, wages_steps
from ..workbench.inquiry_research import precedents_for
from ..workbench.types import Source
from .sources import SOURCE_BY_KEY, checked_passage

CONSUMER = r"\b(?:consumer|e.jagriti|warranty|deficien\w*|defective goods|service cent(?:er|re)|laptop|manufacturer)\b"
RENTAL = r"\b(?:rental|rent control|rent agreement|rent deposit|landlord|tenant|tenancy|lessor|lessee|leave and licen[cs]e|security deposit)\b"
CONTRACT = r"\b(?:contract act|breach of contract|section 73|contractual damages|liquidated damages)\b"
MAHARASHTRA = r"\b(?:maharashtra|pune|mumbai|thane|nagpur|nashik|aurangabad)\b"
OTHER_STATES = r"\b(?:delhi|karnataka|bengaluru|bangalore|tamil nadu|chennai|gujarat|kolkata|kerala|rajasthan)\b"
FOLLOW_UP = r"\b(?:it|that|these|those|they|alone|initial inspection|company.s allegation|what about|other side|compare (?:them|both)|how so)\b"
JUDGMENT_KEYS = {
    "sci-maruti": r"\b(?:maruti|gabgotra|3734\s*(?:of|/)\s*2000|vehicle.{0,30}warranty|car.{0,30}clutch|automobile.{0,30}replacement)\b",
    "sci-yash-raj": r"\b(?:yash raj|afreen|2024\s+insc\s+328|4422\s*/\s*2024|(?:promotional |movie |film )trailer)\b",
}
CONSUMER_FOCUS = (
    (r"limitation|time limit|delay|deadline|cause.of.action", ("limit",)),
    (r"jurisdiction|territor|pecuniary|which (?:commission|forum)|consideration", ("territory", "district", "state", "national")),
    (r"file|filing|procedure|complaint|e.jagriti", ("complaint", "portal", "portal_documents")),
    (r"refund|replac|remed|compensation|repair", ("repair", "replacement", "refund")),
    (r"mediat|settlement", ("mediation",)),
    (r"warranty|defect|damage|deficien|service|inspection|diagnos", ("defect", "deficiency")),
)
SOURCE_EXPLANATIONS = {
    "district": "Compare the amount actually paid as consideration with the rule. The relief demanded is a separate amount.",
    "state": "Check the State Commission’s consideration band and territorial grounds independently.",
    "national": "Check the consideration band for original complaints. Appellate and revisional powers have separate requirements.",
    "replacement": "Section 39(1)(b) permits an order to replace defective goods with new goods of similar description that are free from defect once the Commission makes the required findings.",
    "refund": "Section 39(1)(c) permits an order returning the price or charges the complainant paid, with interest as the Commission decides, if it makes the findings required by section 39(1). Confirm what was paid and which relief is sought.",
    "compensation": "Section 39(1)(d) addresses compensation for loss or injury caused by the opposite party’s negligence. Connect the loss and claimed amount to the supporting evidence.",
    "expenses": "Section 39(1)(m) provides for an order for adequate costs to the parties.",
    "portal": "Check the latest electronic filing instructions and confirm the appropriate Commission.",
    "portal_documents": "Compare the required documents with the selected forum’s current registry instructions.",
}
EXACT_CONSUMER = {("2", "10"): ("defect",), ("2", "11"): ("deficiency",), ("34", "2"): ("territory",),
                  ("34", "2)(d"): ("territory",), ("39", "1"): ("repair", "replacement", "refund", "compensation", "expenses"),
                  ("39", "1)(a"): ("repair",), ("39", "1)(b"): ("replacement",), ("39", "1)(c"): ("refund",),
                  ("39", "1)(d"): ("compensation",), ("39", "1)(m"): ("expenses",), ("69", "1"): ("limit",), ("69", "2"): ("limit",)}
NAMED_JUDGMENT = r"\b(?:v\.?|vs\.?|versus)\s+\w|\b\d{4}\s+(?:INSC|SCC|AIR)\b|\bCivil Appeal\s+(?:No\.?\s*)?\d"
LIMIT = "This analysis uses selected official Indian sources. Confirm the applicable legal version, current authority and any local procedure."
FOREIGN = r"\b(?:canada|united states|united kingdom|australia|american law|english law|singapore)\b"


@lru_cache(maxsize=6)
def judgment_details(key, digest, modified):
    source = SOURCE_BY_KEY[key]
    path = ROOT / "data/legal-sources" / source.filename
    try:
        if path.stat().st_size > 25 * 1024 * 1024:
            return []
        data = path.read_bytes()
        if sha256(data).hexdigest() != digest or b"%PDF-" not in data[:1024]:
            return []
        with pymupdf.open(stream=data, filetype="pdf") as pdf:
            passages = [SimpleNamespace(id=f"{key}-detail-p{index}", position=index, text=page.get_text(),
                                        kind="page", method="text") for index, page in enumerate(pdf, 1) if index <= 40]
        details = judgment(SimpleNamespace(id=key, original_name=source.act, sha256=digest), passages, "judgment")
    except (OSError, RuntimeError, ValueError):
        return []
    groups = {"Identification": 2, "Party submissions": 3, "Legislation discussed": 5, "Judicial observations": 2}
    result = []
    for group, maximum in groups.items():
        rows = [item for item in details if item.group == group and (group != "Identification" or item.label in ("Bench", "Case number"))]
        for item in rows[:maximum]:
            page = next(passage.position for passage in passages if passage.id == item.source.passage_id)
            identifier = item.key
            reference = {"id": identifier, "title": source.act, "section": item.source.locator, "excerpt": item.source.quote[:500],
                         "context": "", "link": source.pdf_url + f"#page={page}", "publisher": source.publisher,
                         "version": source.version, "verification": "Extracted from the checksum-matched official judgment."}
            result.append({"group": group, "label": item.label, "text": item.value[:550], "citation": reference})
    return result


def matches(pattern, text):
    return bool(re.search(pattern, text, re.I))


def route(question, older, case_text):
    text = question.casefold()
    explicit = explicit_topic(question)
    recent = next((item for item in reversed(older) if (item.get("domain") or item.get("judgment_keys"))
                   and (not explicit or item.get("domain") == explicit)), {})
    banking_follow = older and older[-1].get("domain") == "banking" and matches(
        r"\b(?:complaint|service request|ticket|no reply|no response|escalat\w*|nodal officer|error code)\b", text)
    follow = not explicit and (banking_follow or matches(FOLLOW_UP, text) or NEW_EVIDENCE.search(text) or plan_for([{"question": question}]).modifier)
    if follow and recent:
        return recent.get("domain", ""), text, recent.get("maharashtra", False)
    if not explicit and case_text:
        matter = identify_matter(case_text).key
        explicit = "consumer" if matter in ("consumer", "warranty") else "rental" if matter in ("rental", "housing") else (
            "contract" if matches(CONTRACT, case_text) else "")
    return explicit, text, recent.get("maharashtra", False) if explicit and explicit == recent.get("domain") else False


def research_sources(retrieval, topics):
    material = topic_material(retrieval, topics)
    sources, sections = {}, []
    for key, passages in material.items():
        passage = passages[0]
        topic = TOPICS[key]
        cite = citation(passage, topic.anchor).model_dump(mode="json")
        anchor = re.search(topic.anchor, " ".join(passage.text.split()), re.I)
        context = " ".join(passage.text.split())
        index = anchor.start() if anchor else 0
        identifier = cite["id"] + "-" + key if key in {"defect", "deficiency", "repair", "replacement", "refund", "compensation", "expenses"} else cite["id"]
        sources[identifier] = cite | {
            "id": identifier,
            "passage_id": passage.id,
            "provision": {"defect": "Section 2(10)", "deficiency": "Section 2(11)", "repair": "Section 39(1)(a)",
                          "replacement": "Section 39(1)(b)", "refund": "Section 39(1)(c)",
                          "compensation": "Section 39(1)(d)", "expenses": "Section 39(1)(m)"}.get(key, topic.section),
            "context": context[max(0, index - 210):index + 420],
            "verification": "Matched the registered publisher, source version, provision and supporting text.",
        }
        body = " ".join(filter(None, (topic.meaning or SOURCE_EXPLANATIONS.get(key, "Review the published requirement and its scope."),
                                      topic.conditions)))
        sections.append({"id": "law-" + key, "heading": topic.heading or key.replace("_", " ").title(),
                         "text": body, "sources": [identifier]})
    return sources, sections, {TOPICS[key].source for key in topics} - {TOPICS[key].source for key in material}


def judgment_selection(question, mode, history):
    selected = [key for key, pattern in JUDGMENT_KEYS.items() if matches(pattern, question)]
    if matches(NAMED_JUDGMENT, question) and not selected:
        return []
    if matches(r"\bcompare\b|\bboth\b|\bdistinctions?\b|\b(?:that|this|previous|the second) (?:judg[em]+nt|case|decision|precedent)\b", question):
        previous = [key for turn in reversed(history[-4:]) for key in turn.get("judgment_keys", ())]
        selected = list(dict.fromkeys([*selected, *previous]))[:3]
    if not selected and mode == "judgment" and matches(r"\bwarranty\b|\bdefect\b", question):
        selected = ["sci-maruti"]
    return selected


def respond(question, mode, history, context, service, prior=()):
    analysis = context.summary if context else ""
    if context:
        analysis += " " + " ".join(issue.question for issue in context.issues[:8])
    domain, text, previous_state = route(question, history, analysis)
    explicit = explicit_topic(question)
    fraud = financial_fraud(question) and domain != "foreign" and not matches(FOREIGN, question)
    safety = safety_context(question, history if not (explicit or fraud) else ()) if domain != "foreign" and not matches(FOREIGN, question) else None
    if not domain and not safety and mode != "judgment" and not referenced_sections(question):
        domain = semantic_topic(service.retrieval, question)
    requested = components_for(question)
    if NEW_EVIDENCE.search(question):
        requested.add("proof")
    combined = text + " " + analysis
    maharashtra = (matches(MAHARASHTRA, combined) or previous_state) and not (matches(OTHER_STATES, text) or OUTSIDE.search(text))
    historical = matches(r"\b1986\b|\b1988\b|\bhistorical\b|before (?:july )?2020", text)
    sections = []

    def add(key, heading, content, sources=()):
        sections.append({"id": key, "heading": heading, "text": content, "sources": list(sources)})

    topics = ()
    keys = []
    sources = {}
    special = domain in {"criminal", "employment", "family", "financial", "foreign", "definition", "banking", "insurance"}
    unknown_judgment = matches(NAMED_JUDGMENT, question) and not any(matches(pattern, question) for pattern in JUDGMENT_KEYS.values())
    urgent = bool(safety or fraud)
    if safety:
        domain = safety.domain
        body, verified = safety_steps(service.retrieval, safety, question, professional=True)
        sources.update({item["id"]: item for item in verified})
        add("urgent", "Immediate steps and reporting", body, sources)
        if safety.domain in {"coercion", "physical-threat"}:
            from .grievances import grievance_sources
            provisions = grievance_sources(service.retrieval, "intimidation")
            if safety.domain == "coercion" and safety.demanded:
                extortion = grievance_sources(service.retrieval, "extortion")
                if extortion:
                    add("extortion", "Potential extortion issue",
                        "For conduct governed by the Bharatiya Nyaya Sanhita, Section 308 distinguishes dishonest inducement leading to delivery from putting or attempting to put someone in fear in order to extort. Verify the threat, purpose and any transfer separately.",
                        [item["id"] for item in extortion])
                    sources.update({item["id"]: item for item in extortion})
            if provisions:
                sources.update({item["id"]: item for item in provisions})
                add("intimidation", "Potential criminal intimidation issue",
                    "If the Bharatiya Nyaya Sanhita governs the incident, compare the original words and context with Section 351, including the alleged threat of harm and the intent to cause alarm or compel action.",
                    [item["id"] for item in provisions])
    elif matches(FOREIGN, question) or domain == "foreign":
        add("coverage", "Jurisdiction outside coverage", "The local Indian source collection cannot answer this jurisdiction reliably.")
    elif fraud:
        domain = "banking"
        verified = reporting_reference(service.retrieval, "fraud")
        sources.update({item["id"]: item for item in verified})
        reporting = " In India, call 1930 and file through the National Cybercrime Reporting Portal (cybercrime.gov.in)." if verified else ""
        add("fraud", "Report suspected financial fraud promptly",
            "Contact the bank through its official fraud channel now and ask it to secure the affected payment access. Keep the transaction reference, screenshots and reporting acknowledgement." + reporting, sources)
    elif domain == "criminal":
        body, verified = complaint_comparison(service.retrieval, question)
        sources.update({item["id"]: item for item in verified})
        add("criminal-procedure", "Police complaint procedure", body, sources)
    elif domain == "banking" and not unknown_judgment:
        body, verified = banking_steps(service.retrieval, question, current_bank_context(question, history))
        sources.update({item["id"]: item for item in verified})
        add("grievance", "Banking complaint and escalation", body, sources)
        if referenced_sections(question):
            add("unverified-provision", "Requested provision needs verification",
                "The linked complaint guidance establishes a procedure. Verify the exact provision and version separately before relying on it.")
    elif domain == "insurance" and not unknown_judgment:
        from .grievances import grievance_sources
        sources.update({source["id"]: source for source in grievance_sources(service.retrieval, domain)})
        if sources:
            add("grievance", "Document the first complaint", "Identify the decision, the precise charge or exclusion in dispute and the terms relied on. Reconcile the written complaint, acknowledgement and response with the official grievance procedure before selecting an escalation route.", sources)
        else:
            add("coverage", "Procedure requires verification", "The registered grievance guidance could not be retrieved. Preserve the dated complaint, reply and disputed transaction or policy clause.")
    elif special:
        if domain == "employment":
            from ..intelligence.periods import period_calculation
            estimate = period_calculation(text, domain)
            if estimate:
                add("pay", "Reported wage arrears", estimate + ". Assumes each stated month remains wholly unpaid. Reconcile payslips with employer credits and deductions.")
            body, verified = wages_steps(service.retrieval, question)
            if body:
                sources.update({item["id"]: item for item in verified})
                add("wage-complaint", "Document and escalate unpaid wages", body, sources)
        add("coverage", "Governing provision requires verification", "Identify the work location or relevant jurisdiction, applicable law and its version before relying on a provision.")
    elif unknown_judgment:
        add("judgments-unavailable", "Requested judgment could not be verified", "I could not verify the cited case in the registered collection. Check the party names, court and neutral citation before relying on the premise.")
    else:
        keys = judgment_selection(question, mode, history)
        if domain == "consumer" and historical:
            add("version", "Historical legislation", "Identify the disputed transaction date, filing date and applicable transitional provisions. The 2019 Act cannot establish the rule for proceedings governed by earlier legislation.")
            if not matches(r"\b1988\b|jammu and kashmir", text):
                topics = tuple(key for pattern, key in (
                    (r"deficien|defect|service|definition", "historical_deficiency"),
                    (r"forum|jurisdiction|territor", "historical_forum"),
                    (r"complaint|file|procedure", "historical_complaint"),
                    (r"refund|replac|remed|compensation", "historical_relief"),
                    (r"limitation|delay|cause.of.action", "historical_limit"),
                ) if matches(pattern, text)) or ("historical_deficiency",)
            else:
                add("historical-state", "Separate historical legislation",
                    "The Jammu and Kashmir consumer statute is distinct from the central Act. Verify the original state statute and its applicability to the case.")
        elif domain == "consumer" and (mode != "judgment" or matches(r"2019|current|modern", text)):
            matter = identify_matter(question + " " + analysis)
            timing_text = re.sub(r"\b(?:delivery|dispatch|payment|repair|promised) deadline\b", "", text, flags=re.I)
            topics = tuple(key for pattern, related in CONSUMER_FOCUS if matches(pattern, timing_text) for key in related)
            if matter.subtype == "Order fulfilment dispute":
                add("fulfilment", "Order performance and evidence", "Identify what was promised and when. Distinguish a dispatch scan, a recipient acknowledgement and evidence of package contents. Match any refund claim to the consideration paid and credits actually received.")
            elif matter.subtype == "Interrupted education or training service":
                from ..intelligence.periods import period_calculation
                estimate = period_calculation(combined, "consumer")
                add("service", "Instruction delivered and fees retained", "Compare the enrolment terms, fee receipts, timetable, attendance and cancellation notice. Determine the provider and nature of the service before assuming consumer jurisdiction." +
                    (" An equal-fee allocation gives " + estimate + " as a possible claim, subject to the agreement." if estimate else ""))
            elif matter.subtype == "Equipment hire dispute":
                add("hire", "Custody of hired equipment", "Compare delivery and return condition reports, the hire agreement, the claimed cause of damage and the repair invoice. Identify the basis and amount of any deduction separately.")
            if not topics:
                topics = ("defect", "deficiency", "repair") if matches(CONSUMER, combined) else ("complaint", "territory")
            if matter.key != "consumer" and matches(r"warranty|physical damage|inspection|diagnos|job sheet|exclusion", combined) and ("proof" in requested or not requested):
                if not NEW_EVIDENCE.search(question):
                    add("assessment", "Evidence and warranty assessment",
                        "Check the purchase and service record, the written exclusion relied on, and the technical link between the alleged damage and the recorded fault. A job sheet recording no visible external damage can support that observation. Internal damage can remain possible and requires separate diagnostic evidence.")
                if not context:
                    add("priorities", "Evidence to request",
                        "Ask for the applicable warranty terms and original diagnostic evidence if outstanding. Keep dated photographs, the final decision and purchase and service records.")
                topics = tuple(dict.fromkeys((*topics, "defect", "deficiency", "repair")))
                if not keys and not NEW_EVIDENCE.search(question) and (not history or "judgment" in requested):
                    keys = ["sci-maruti"]
        elif domain == "rental":
            topics = ("rent_agreement", "rent_receipt", "rent_forum", "contract", "contract_court") if maharashtra else ("contract", "contract_court")
            add("assessment", "Deposit payment and deductions",
                "Separate the agreed deposit from the amount actually paid. Match the refund term to the recorded handover, then compare each deduction with the agreement, condition records and invoices." +
                ("" if maharashtra else " Confirm the property location before relying on any state rental statute."))
        elif domain == "contract":
            topics = ("contract", "contract_court")
            add("assessment", "Contract, breach and loss", "Identify the operative term, the performance recorded, the alleged breach and the evidence connecting it to the asserted loss.")
        if not domain and not keys and mode != "judgment":
            add("coverage", "Insufficient verified coverage", "The current corpus cannot establish the governing Indian provision for this question. A known Act, section, jurisdiction or official citation may narrow the search.")
    cited = referenced_sections(question)
    if cited and not (urgent or unknown_judgment) and domain in ("consumer", "rental", "contract"):
        prefix = "consumer-1986" if domain == "consumer" and historical else "consumer-act" if domain == "consumer" else "mh-rent" if domain == "rental" else "contract"
        supported = {(topic.section, "") for topic in TOPICS.values() if topic.source.startswith(prefix)}
        exact = EXACT_CONSUMER if domain == "consumer" and not historical else {}
        supported.update(exact)
        unfound = cited - supported
        if unfound:
            add("unverified-provision", "Requested provision could not be verified",
                "The local collection does not verify " + ", ".join(number + ("(" + sub + ")" if sub else "")
                for number, sub in sorted(unfound)) + " for the requested Act and version.")
        controlled = [key for key, topic in TOPICS.items() if topic.source.startswith(prefix) and (topic.section, "") in cited]
        controlled.extend(key for reference in sorted(cited) for key in exact.get(reference, ()))
        if cited == unfound:
            topics = ()
            sections = [row for row in sections if row["id"] not in ("assessment", "priorities")]
            keys = []
        else:
            separate = tuple(key for key in topics if (("forum" in requested and key in {"district", "state", "national", "territory"})
                or ("time" in requested and key == "limit") or ("filing" in requested and key in {"complaint", "portal", "portal_documents"})))
            topics = tuple(dict.fromkeys((*controlled, *separate)))
    verified_sources, grounded, missing_sources = research_sources(service.retrieval, topics)
    sources.update(verified_sources)
    sections.extend(grounded)
    if "forum" in requested and domain == "consumer" and not historical and topics:
        paid = {value for _, value, purpose in monetary_facts(question)
                if purpose == "purchase" and value.startswith("INR ")}
        if not paid and context:
            amounts = [row for row in context.findings if row.claim.atom.event == "purchase" and
                       row.claim.atom.attribute == "amount" and (row.claim.atom.normalized or "").startswith("INR ")]
            if amounts and not any(row.status == "conflicting" for row in amounts):
                paid = {row.claim.atom.normalized for row in amounts if row.claim.atom.source.document_id}
        forum_rules = topic_material(service.retrieval, ("district", "state", "national"))
        forum_ids = [identifier for identifier, cite in sources.items() if "Jurisdiction" in cite["title"]]
        if thresholds := commission_thresholds(forum_rules):
            lower, upper = thresholds
            add("jurisdiction-bands", "Monetary jurisdiction for original complaints", f"Apply Rules 3–5 to the amount paid as consideration. Exclude requested compensation and other relief.\n\n| Commission | Consideration paid |\n| --- | --- |\n| District | Up to ₹{lower // 100_000} lakh, inclusive |\n| State | Above ₹{lower // 100_000} lakh and up to ₹{upper // 10_000_000} crore, inclusive |\n| National | Above ₹{upper // 10_000_000} crore |", forum_ids)
        band = commission_band(forum_rules,
                               Decimal(next(iter(paid)).split()[1]) if len(paid) == 1 else None)
        if band:
            value = Decimal(next(iter(paid)).split()[1])
            add("consideration-tier", "Conditional forum for the stated consideration", f"If ₹{value:,.2f} was paid as consideration, "
                f"the verified rules point to the {band} for an original complaint. Check territorial jurisdiction separately.",
                [identifier for identifier, cite in sources.items() if "Jurisdiction" in cite["title"]])
    if topics and not grounded:
        add("unavailable", "Official material unavailable", "The relevant registered excerpts could not be retrieved and verified. Check the current official text before relying on this analysis.")
    judgments = [item.model_dump(mode="json") for item in precedents_for(keys, service.retrieval)]
    for item in judgments:
        item["details"] = []
        read = getattr(service.retrieval, "passage", None)
        for part in item["sources"]:
            original = read(part["id"]) if read else None
            sources[part["id"]] = {
                "id": part["id"], "title": item["title"], "section": part["locator"], "excerpt": part["quote"],
                "context": " ".join(original.text.split())[:760] if original and checked_passage(original) else part["quote"],
                "version": item["date"] + " · " + item["citation"], "link": part["url"],
                "kind": "judgment", "publisher": item["court"], "verification": "Official PDF passage matched its registered text anchors.",
            }
        matched = read(item["sources"][0]["id"]) if read else None
        if matched and matched.source_key in keys and checked_passage(matched):
            path = ROOT / "data/legal-sources" / SOURCE_BY_KEY[matched.source_key].filename
            if path.is_file():
                for detail in judgment_details(matched.source_key, matched.checksum, path.stat().st_mtime_ns):
                    reference = detail["citation"]
                    sources[reference["id"]] = reference
                    item["details"].append({"group": detail["group"], "label": detail["label"], "text": detail["text"], "source_id": reference["id"]})
    missing_sources.update(key for key in keys if not any(item["sources"][0]["id"].startswith(key + "-") for item in judgments))
    if (mode == "judgment" or keys) and not judgments and not (special or unknown_judgment):
        add("judgments-unavailable", "Precedent coverage", "No matching judgment with verified supporting passages is available in the local corpus for this search.")
    if len(judgments) > 1:
        add("comparison", "Material distinction",
            "Compare the asserted undertaking, legislation, evidence and remedy in each decision. The registered warranty judgment turns on the wording of a vehicle parts warranty. The promotional-trailer decision addresses whether promotional material formed an offer and the statutory test for an unfair trade practice. Different results reflect distinct questions and records.",
            [source["id"] for item in judgments for source in item["sources"] if source["title"] == "Reasoning"])
    safe_case = not (urgent or special or unknown_judgment or (cited and not topics))
    if safe_case and domain == "consumer" and NEW_EVIDENCE.search(question):
        finding = FAULT.search(question)
        text = f"The report you describe identifies a faulty {finding[1]}. " if finding else "Assess the technical finding you describe against the scope and methods of the examination. "
        if matches(r"no (?:visible |signs? of )?physical damage", question):
            text += "Its reported finding of no physical damage is limited to the scope of the examination, including the parts and tests inspected. "
        text += "The consumer can argue that an independently reproduced fault undermines the stated exclusion. The supplier can question device identity, test conditions, intervening repairs or internal causes outside the examination. Apply the exact exclusion and ask what evidence connects the excluded event to this fault. A description in this conversation is not a case exhibit."
        add("technical-follow-up", "Effect of the reported technical finding", text)
    if safe_case and "arguments" in requested and domain in ("consumer", "rental", "contract"):
        content = {"consumer": "The consumer can rely on contemporaneous fault records, the warranty wording and a consistent technical diagnosis. The supplier may rely on a causal exclusion supported by inspection, or argue the contract provides a narrower remedy. Test both positions against the original clause, methods and chronology before selecting relief.",
                   "rental": "The tenant can rely on proof of payment, handover and any refund term. The landlord may rely on a permitted deduction, but compare its amount, condition evidence and invoiced work to the actual agreement. A possible repair cost does not establish a permitted deduction.",
                   "contract": "The claimant must link an applicable obligation and proved breach to a recoverable loss. The responding party may dispute performance, causation, remoteness, mitigation or the calculation. Compare the asserted loss with the contractual baseline and original records."}[domain]
        if domain == "consumer" and identify_matter(combined).key != "warranty":
            content = "Compare what the provider promised, what was paid and what was supplied. The purchaser may rely on the order terms and contemporaneous complaints. The provider may point to delivery, partial performance or an agreed condition. Identify which records support each position."
        add("opposing-arguments", "Arguments on both sides", content)
    if context and safe_case:
        def case_references(items: list[Source]):
            identifiers = []
            for source in items:
                identifier = "record-" + source.id
                sources.setdefault(identifier, {"id": identifier, "title": source.title, "section": source.locator or "Case record",
                    "excerpt": source.quote[:900], "link": "", "version": "Authorized case record",
                    "document_id": source.document_id, "passage_id": source.passage_id,
                    "verification": "Original case passage. The content requires professional assessment."})
                identifiers.append(identifier)
            return identifiers

        focus = choose_case_findings(question, requested, context.findings)
        selected_ids = {row.claim.id for row in focus}
        if focus and (not cited or topics):
            refs = case_references([src for row in focus for src in row.claim.sources[:1]])
            add("case-relevant-facts", "Case facts relevant to this question", "\n".join(
                row.claim.description + " · " + row.status.replace("_", " ") + ". " + row.explanation for row in focus), refs)
        matching_issues = [issue for issue in context.issues if selected_ids.intersection(issue.claim_ids)]
        for issue in matching_issues[:2] if (not cited or topics) and requested & {"proof", "agreement", "remedy", "compare"} else ():
            relevant_ids = {cite.id for req in issue.requirements for cite in req.sources}
            linked = [identifier for identifier, source in sources.items()
                      if identifier in relevant_ids or (not source.get("document_id") and source.get("passage_id") in relevant_ids)]
            facts = [item for item in focus if item.claim.id in issue.claim_ids]
            links = case_references([source for item in facts for source in item.claim.sources[:1]])
            reviewed = [item for item in facts if item.professional.review]
            review_summary = "\n".join("Professional assessment · " + item.professional.review.rationale +
                (" · Reconsideration requested" if item.professional.review.reconsider else "") for item in reviewed)
            content = "\n".join(filter(None, (issue.assessment, review_summary,
                "Information required: " + "; ".join(issue.missing) if issue.missing else "")))
            add("case-" + issue.id, issue.question, content, [*linked, *links])
        if context.comparisons and (not cited or topics) and requested & {"compare", "agreement", "proof"}:
            add("case-discrepancies", "Disputed case records", "\n".join(row.title + ". " + row.reason for row in context.comparisons[:3]))
        if context.gaps and (not cited or topics) and requested & {"proof", "agreement"}:
            add("case-gaps", "Investigation priorities", "\n".join(gap.title + ". " + gap.action for gap in context.gaps[:4]))
        if prior:
            allowed = set(sources)
            related = [row for row in prior if not row.result.get("issue_id") or any(
                issue.id == row.result["issue_id"] for issue in context.issues)]
            if related:
                add("previous-findings", "Prior research to review", "\n".join(
                    row.result["heading"] + " · " +
                    ("Case basis changed. " if row.revision != context.revision else "") +
                    (row.reviews[0]["reasoning"] if row.reviews else row.result["text"])[:450]
                    for row in related[:3]),
                    list(dict.fromkeys(cite["id"] for row in related[:3] for cite in row.result["sources"] if cite["id"] in allowed)))
        if context.judgment and (mode == "judgment" or "compare" in requested) and (not cited or topics):
            for group in ("Questions addressed", "Court reasoning", "Operative result"):
                items = context.judgment.get(group, [])
                if items:
                    add("uploaded-" + group.replace(" ", "-"), group + " in case record",
                        "\n".join(item.value + " (" + (item.source.locator or item.source.title) + ")" for item in items[:2]),
                        case_references([item.source for item in items[:2]]))
    handoff = ""
    if "draft" in requested and safe_case:
        handoff = next((kind for pattern, kind in (
            (r"research memo(?:randum)?|legal memo(?:randum)?", "research_memo"),
            (r"consultation (?:summary|report)|client (?:summary|report)", "client_report"),
            (r"demand notice|demand letter", "demand_notice"), (r"\bnotice\b", "notice"),
        ) if matches(pattern, question)), "")
        if handoff:
            add("drafting-handoff", "Prepare an editable document", "Open the selected template in Drafting Studio. Review the instructions, authorized case records and verified research before generating a draft.")
    ids = {row["id"] for row in sections}
    coverage = {"proof": bool(ids & {"assessment", "case-relevant-facts", "technical-follow-up"}), "rights": bool(grounded),
                "forum": bool(ids & {"jurisdiction-bands", "law-rent_forum"}), "time": bool(ids & {"law-limit", "law-historical_limit"}),
                "remedy": bool(ids & {"law-repair", "law-replacement", "law-refund", "law-compensation", "law-historical_relief"}),
                "filing": bool(ids & {"law-complaint", "law-portal", "law-historical_complaint", "criminal-procedure", "grievance", "fraud", "wage-complaint"}),
                "agreement": "assessment" in ids or "case-relevant-facts" in ids, "compare": bool(ids & {"comparison", "case-discrepancies"}),
                "judgment": bool(judgments), "arguments": bool(ids & {"opposing-arguments", "technical-follow-up"}), "draft": bool(handoff)}
    log_route(service.settings.environment, "advocate", domain, "urgent" if urgent else "ordinary",
              "local", "advocate_local_policy", False, sources.values())
    return {"sections": sections, "sources": list(sources.values()), "judgments": judgments, "domain": domain,
            "handoff": handoff, "components": [{"id": key, "status": "answered" if coverage.get(key) else "limited"} for key in sorted(requested)],
            "maharashtra": maharashtra, "judgment_keys": keys, "limitations": LIMIT, "method": "Local source analysis",
            "missing_source_keys": sorted(missing_sources)}

import re
from functools import lru_cache
from hashlib import sha256
from types import SimpleNamespace

import pymupdf

from ..config import ROOT
from ..documents.professional import judgment
from ..intelligence.interview import OUTSIDE, URGENT
from ..intelligence.matter import identify_matter
from ..intelligence.resolution.legal import TOPICS, citation, topic_material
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
    "replacement": "Identify the proven nonconformity and confirm the conditions for ordering replacement.",
    "refund": "Confirm payment, the applicable statutory conditions and the relief actually sought.",
    "portal": "Check the latest electronic filing instructions and confirm the appropriate Commission.",
    "portal_documents": "Compare the required documents with the selected forum’s current registry instructions.",
}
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
    domains = (("consumer", CONSUMER), ("rental", RENTAL), ("contract", CONTRACT))
    explicit = next((name for name, pattern in domains if matches(pattern, text)), "")
    recent = next((item for item in reversed(older) if item.get("domain")), {})
    if not explicit and case_text:
        matter = identify_matter(case_text).key
        explicit = "consumer" if matter in ("consumer", "warranty") else "rental" if matter in ("rental", "housing") else (
            "contract" if matches(CONTRACT, case_text) else "")
    follow = not explicit and matches(FOLLOW_UP, text)
    domain = explicit or (recent.get("domain", "") if follow else "")
    return domain, text, recent.get("maharashtra", False) if follow or domain == recent.get("domain") else False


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
        sources[cite["id"]] = cite | {
            "context": context[max(0, index - 210):index + 420],
            "verification": "Matched the registered publisher, source version, provision and supporting text.",
        }
        body = " ".join(filter(None, (topic.meaning or SOURCE_EXPLANATIONS.get(key, "Review the published requirement and its scope."),
                                      topic.conditions)))
        sections.append({"id": "law-" + key, "heading": topic.heading or key.replace("_", " ").title(),
                         "text": body, "sources": [cite["id"]]})
    return sources, sections, {TOPICS[key].source for key in topics} - {TOPICS[key].source for key in material}


def judgment_selection(question, mode, history):
    selected = [key for key, pattern in JUDGMENT_KEYS.items() if matches(pattern, question)]
    if matches(r"\bcompare\b|\bboth\b|\bdistinctions?\b", question):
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
    combined = text + " " + analysis
    maharashtra = (matches(MAHARASHTRA, combined) or previous_state) and not (matches(OTHER_STATES, text) or OUTSIDE.search(text))
    historical = matches(r"\b1986\b|\b1988\b|\bhistorical\b|before (?:july )?2020", text)
    sections = []

    def add(key, heading, content, sources=()):
        sections.append({"id": key, "heading": heading, "text": content, "sources": list(sources)})

    topics = ()
    keys = []
    sources = {}
    if URGENT.search(question):
        add("urgent", "Immediate safety", "Seek local emergency assistance if anyone is in immediate danger. Research can continue when it is safe.")
        topics = ("emergency",)
    elif matches(FOREIGN, question):
        add("coverage", "Jurisdiction outside coverage", "The local Indian source collection cannot answer this jurisdiction reliably.")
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
            topics = tuple(key for pattern, related in CONSUMER_FOCUS if matches(pattern, text) for key in related)
            if not topics:
                topics = ("defect", "deficiency", "repair") if matches(CONSUMER, combined) else ("complaint", "territory")
            if matches(r"warranty|physical damage|inspection|diagnos|job sheet|exclusion", combined) and (
                not matches(r"\blimitation\b|\bjurisdiction\b", text) or matches(r"damage|inspection|warranty", text)
            ):
                add("assessment", "Evidence and warranty assessment",
                    "Check the purchase and service record, the written exclusion relied on, and the technical link between the alleged damage and the recorded fault. A job sheet recording no visible external damage can support that observation. Internal damage can remain possible and requires separate diagnostic evidence.")
                add("priorities", "Evidence to request",
                    "Obtain the applicable warranty terms, complete diagnostics, dated inspection photographs, the final written warranty decision, and purchase and service records. Confirm which remedy was requested.")
                topics = tuple(dict.fromkeys((*topics, "defect", "deficiency", "repair")))
                if not keys:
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
    sources, grounded, missing_sources = research_sources(service.retrieval, topics)
    sections.extend(grounded)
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
    if (mode == "judgment" or keys) and not judgments:
        add("judgments-unavailable", "Precedent coverage", "No matching judgment with verified supporting passages is available in the local corpus for this search.")
    if len(judgments) > 1:
        add("comparison", "Material distinction",
            "Compare the asserted undertaking, legislation, evidence and remedy in each decision. The registered warranty judgment turns on the wording of a vehicle parts warranty. The promotional-trailer decision addresses whether promotional material formed an offer and the statutory test for an unfair trade practice. Different results reflect distinct questions and records.",
            [source["id"] for item in judgments for source in item["sources"] if source["title"] == "Reasoning"])
    if context:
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

        if context.summary:
            add("case-context", "Reported case context", context.summary)
        for issue in context.issues[:5]:
            linked = [cite.id for req in issue.requirements for cite in req.sources if cite.id in sources]
            facts = [item for item in context.findings if item.claim.id in issue.claim_ids][:4]
            links = case_references([source for item in facts for source in item.claim.sources[:1]])
            fact_summary = "\n".join(item.claim.description + " · " + item.status.replace("_", " ") for item in facts)
            reviewed = [item for item in facts if item.professional.review]
            review_summary = "\n".join("Professional assessment · " + item.professional.review.rationale +
                (" · Reconsideration requested" if item.professional.review.reconsider else "") for item in reviewed)
            content = "\n".join(filter(None, (issue.assessment, fact_summary, review_summary,
                "Information required: " + "; ".join(issue.missing) if issue.missing else "")))
            add("case-" + issue.id, issue.question, content, [*linked, *links])
        if context.comparisons:
            add("case-discrepancies", "Disputed case records", "\n".join(row.title + ". " + row.reason for row in context.comparisons[:3]))
        if context.gaps:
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
        if context.judgment:
            for group in ("Questions addressed", "Court reasoning", "Operative result"):
                items = context.judgment.get(group, [])
                if items:
                    add("uploaded-" + group.replace(" ", "-"), group + " in case record",
                        "\n".join(item.value + " (" + (item.source.locator or item.source.title) + ")" for item in items[:2]),
                        case_references([item.source for item in items[:2]]))
    return {"sections": sections, "sources": list(sources.values()), "judgments": judgments, "domain": domain,
            "maharashtra": maharashtra, "judgment_keys": keys, "limitations": LIMIT, "method": "Local source analysis",
            "missing_source_keys": sorted(missing_sources)}

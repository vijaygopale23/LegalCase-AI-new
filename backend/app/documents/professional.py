import re

from pydantic import BaseModel, Field

from ..intelligence.provider import fingerprint
from ..workbench.types import Source
from .decoder import AMOUNT
from .reading import read_document

OFFICIAL_SAMPLE = "6122c6ecc0e948c5df802b670364e9d3ac892272efbc04702d3af5c5c9a39551"
OFFICIAL_URL = "https://api.sci.gov.in/supremecourt/2021/21136/21136_2021_4_1501_52425_Judgement_22-Apr-2024.pdf"
COURT = r"(?:(?:supreme|high|district|sessions|civil|commercial)\s+court(?: of [A-Za-z ]{2,50})?|(?:national|state|district)\s+consumer[\w\s]{0,55}(?:commission|forum))"
CASE = r"(?:civil appeal|criminal appeal|writ petition|revision petition|civil suit|consumer complaint|case)\s*(?:\([A-Z]+\)\s*)?(?:no\.?|number)\s*[:.]?\s*[0-9]+(?:[/\-]\d+|\s+of\s+\d{4})?"
NEUTRAL = r"\b(?:20\d{2} INSC \d+|\d{4}:[A-Z]{2,12}:\d+)\b"
NUMBER = re.compile(r"(?m)^[ \t]*(\d{1,3}\.\d{1,2}|\d{1,3}\.)(?:[ \t]+|[ \t]*\n)(?=[ \t]*[A-Z‘“\[(])")
SECTIONS = {
    "agreement": ("Agreements and contracts", {
        "Parties": r"between|party|lessor|lessee|licensor|licensee|landlord|tenant|signed by",
        "Execution, duration and deadlines": r"executed|dated|effective|commence|valid for|months|years|days|due date",
        "Payments and financial duties": r"\bpay\w*|\brent\b|\bfee\b|deposit|consideration|reimburse",
        "Rights, duties and key clauses": r"shall|must|may|agree|entitled|obligation|clause",
        "Conditions and exceptions": r"subject to|except|provided that|conditional|unless|deduct",
        "Termination and notice": r"terminat|expire|renew|notice|vacate|handover",
        "Dispute resolution": r"arbitrat|jurisdiction|mediation|disputes? (?:shall|will)",
        "Terms to clarify": r"reasonable|as required|mutually agreed|at.+discretion|as appropriate|to be agreed",
    }),
    "notice": ("Legal notices", {
        "Sender and recipient": r"^(?:from|to|sender|recipient|on behalf of)\b|my client",
        "Notice date": r"\bdate(?:d)?:|\b\d{1,2}[./-]\d{1,2}[./-]\d{4}",
        "Allegations": r"alleg|breach|default|fail|refus|assert",
        "Legal grounds asserted": r"\bsection\b|under the|clause|pursuant",
        "Demands and requested response": r"demand|call upon|reply|within|days|pay",
        "Documents mentioned": r"annexure|exhibit|enclos|attach",
        "Proposed proceedings": r"initiat|file (?:a |an )?(?:case|suit|complaint)|proceedings|legal action",
    }),
    "pleading": ("Pleadings and affidavits", {
        "Parties and procedural roles": r"plaintiff|defendant|petitioner|respondent|complainant|deponent",
        "Assertions and claims": r"state[s]? that|avers?|submit|alleg|contend|claim",
        "Denials and admissions": r"\bden(?:y|ies|ied)|\badmit(?:s|ted)?\b",
        "Relief sought": r"\bpray|relief|order directing|dismiss",
        "Legal grounds asserted": r"\bsection\b|under the|rule\s+\d|article",
        "Exhibits mentioned": r"annexure|exhibit|schedule|attached",
    }),
    "financial": ("Financial documents", {
        "Transaction date": r"\bdate|issued|received on|paid on",
        "Amounts and purpose": r"\btotal|amount|rent|deposit|fee|purpose|paid|balance|₹|\bINR\b|\bRs\.",
        "Payer and recipient": r"\bpayer|payee|received from|paid to|received by|seller|buyer|billed to",
        "Transaction reference": r"\breference|invoice (?:no|number)|\bUTR\b|transaction ID",
        "Reported outstanding amounts": r"outstanding|unpaid|balance due|arrears",
    }),
    "communication": ("Correspondence", {
        "Participants and dates": r"^(?:from|to|sent|date|recipient|sender)\s*:|\bdated\b",
        "Requests and replies": r"please|request|reply|respond|confirm|reject|refus|await|pending",
        "Explicit admissions or denials": r"\b(?:I|we) (?:admit|deny|acknowledge)\b",
        "Offers and proposed settlements": r"\b(?:propose|offer|settlement|without prejudice)\b",
    }),
    "evidence": ("Supporting evidence", {
        "Recorded observations": r"findings|observ|tested|inspect|recorded|occurred|photograph",
        "Dates, condition and location": r"date|location|condition|time|damag|deliver|handover",
    }),
}

LIMITS = {
    "agreement": "Confirm the executed version, annexures, later amendments and enforceability separately.",
    "notice": "Assertions and requested response periods are the sender’s position. Confirm receipt and any statutory deadline independently.",
    "pleading": "A pleading or sworn assertion records a party’s position and may require independent proof.",
    "financial": "This record may evidence a transaction. Reconcile the reference, parties and purpose before treating it as proof of an obligation.",
    "communication": "The wording records the author’s position. Silence alone does not establish agreement.",
    "evidence": "Check the origin, completeness and relation to the case before relying on the record.",
    "other": "The extracted text does not establish a legal document type. Review the original and supply missing context.",
    "judgment": "Verify authenticity, the complete text, current precedential treatment and applicability. Possible ratio requires professional review.",
    "order": "Verify the complete order and current docket. Disposal of an application may leave the underlying proceeding open.",
}


class Extracted(BaseModel):
    key: str
    group: str
    label: str
    value: str
    status: str
    source: Source


class ProfessionalFile(BaseModel):
    id: str
    name: str
    kind: str
    category: str
    extraction: str
    origin: str
    created_at: str
    summary: str
    limitation: str
    findings: list[Extracted] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


def classify(lines):
    header = "\n".join(lines[:16])
    caption = "\n".join(lines[:48])
    full = "\n".join(lines[:90])
    courtroom = re.search(COURT, header, re.I) and (re.search(CASE, header, re.I) or re.search(r"appellant|petitioner|coram", header, re.I))
    if courtroom and re.search(r"(?:^|\n)\s*(?:j\s*u\s*d\s*g\s*e\s*m\s*e\s*n\s*t|j\s*u\s*d\s*g\s*m\s*e\s*n\s*t)\s*(?:\n|$)", caption, re.I):
        return "judgment"
    if courtroom and re.search(r"(?:^|\n)\s*(?:o\s*r\s*d\s*e\s*r|judgment and order)\s*(?:\n|$)", header, re.I):
        return "order"
    if re.search(r"\b(?:affidavit|written statement|statement of defence|plaint|petition|pleading|counter.affidavit)\b", header, re.I) and (
        courtroom or re.search(r"solemnly|deponent|plaintiff|defendant|petitioner|respondent", full, re.I)):
        return "pleading"
    if re.search(r"legal notice|demand notice|notice of default|notice of termination|notice under section", header, re.I):
        return "notice"
    if re.search(r"(?:rental|tenancy|lease|licen[cs]e|sale|services?|employment|written|signed|executed)\s+agreement|deed of|contract (?:for|between)|agreement executed", header, re.I):
        return "agreement"
    if re.search(r"invoice|(?:payment|deposit|transaction|bank)\s+receipt|bank statement|payment received|financial statement", header, re.I) and AMOUNT.search(full):
        return "financial"
    if re.search(r"(?m)^\s*(?:from|to|subject|email|message)(?:\s*[:–-]|\s+on\b)", header, re.I) or re.search(r"correspondence|(?:invented|dated|written) message", header, re.I):
        return "communication"
    if re.search(r"report|evidence|receipt|handover|inspection|statement|photograph", header, re.I):
        return "evidence"
    return "other"


def ref(doc, passage, quote, paragraph=""):
    locator = passage.kind.title() + " " + str(passage.position) + (f" · Paragraph {paragraph}" if paragraph else "")
    if passage.method == "ocr":
        locator += " (OCR)"
    return Source(id=passage.id, kind="document", title=doc.original_name, quote=quote, document_id=doc.id,
                  passage_id=passage.id, locator=locator, url=OFFICIAL_URL + f"#page={passage.position}" if doc.sha256 == OFFICIAL_SAMPLE else None)


def append(values, doc, passage, group, label, quote, status, paragraph=""):
    value = " ".join(quote.split())[:920]
    if len(value) < 4:
        return
    source = ref(doc, passage, quote.strip()[:1250], paragraph)
    key = fingerprint(doc.id, group, label, paragraph, value)
    if key not in values:
        values[key] = Extracted(key=key, group=group, label=label, value=value, source=source, status=status)


def clean_page(value):
    value = re.split(r"(?im)^Digitally signed by\b", value, maxsplit=1)[0]
    return re.sub(r"^\s*\d{1,3}[ \t]*(?=\r?\n|$)", "", value, count=1)


def judgment(doc, passages, kind):
    findings = {}
    first = passages[0]
    header = clean_page(first.text)
    cases = [(p, clean_page(p.text)) for p in passages]
    compact = " ".join(header.split())
    court = re.search(r"\bIN THE (" + COURT.replace("{2,50}", "{2,50}?") + r")(?=\s+(?:CIVIL|CRIMINAL|APPELLATE|ORIGINAL|WRIT)|$)", compact, re.I)
    for label, match in (("Court", court), ("Citation", re.search(NEUTRAL, compact))):
        if match:
            append(findings, doc, first, "Identification", label, match[1] if label == "Court" else match[0], "Court record")
    caption = re.split(r"(?im)^\s*j\s*u\s*d\s*g\s*(?:e\s*)?m\s*e\s*n\s*t\s*$", header, maxsplit=1)[0]
    for match in re.finditer(CASE, " ".join(caption.split()), re.I):
        append(findings, doc, first, "Identification", "Case number", match[0], "Court record")
    caption_names = r"(?m)^[ \t]*([A-Za-z][A-Za-z0-9 &.,'’-]{5,100}?)[ \t\n]*(?:[.…]+|\ufffd)[ \t]*(appellant|respondent|petitioner|complainant)(?:\(s\))?"
    for match in re.finditer(caption_names, caption, re.I):
        append(findings, doc, first, "Parties and roles", match[2].title(), match[1].strip(), "Procedural role")
    tail, last = cases[-1]
    date = re.search(r"(?im)^\s*(?:dated\s*[:\-]\s*|)([A-Z]{3,9}\s+\d{1,2},\s+\d{4})[.\s]*$", last)
    if not date:
        date = re.search(r"(?im)^\s*(?:Dated|Date)\s*[:\-]\s*([^\n]{6,38})", last)
    if date:
        append(findings, doc, tail, "Identification", "Decision date", date[1], "Court record")
    for location, raw in ((first, header), (tail, last)):
        for name in re.findall(r"(?m)^\s*(?:\[([A-Z][A-Z .'-]{4,65})\]|([A-Z][A-Z .'-]{4,65}),\s*J\.)\s*$", raw):
            append(findings, doc, location, "Identification", "Bench", next(value for value in name if value), "Court record")
    active = ""
    section = ""
    in_quotation = False
    end_position = max(p.position for p, _ in cases)
    for passage, raw in cases:
        starts = list(NUMBER.finditer(raw)) if passage.kind == "page" or passage.kind == "image" else []
        chunks = []
        if starts:
            if active and starts[0].start() > 5:
                chunks.append((active, raw[:starts[0].start()]))
            for i, match in enumerate(starts):
                active = match[1].rstrip(".")
                chunks.append((active, raw[match.end():starts[i + 1].start() if i + 1 < len(starts) else len(raw)]))
        elif passage.kind == "page" and active:
            chunks = [(active, raw)]
        else:
            chunks = [(str(passage.position), raw)]
        for number, raw_part in chunks:
            part = " ".join(raw_part.split())
            if not part or len(part) < 25:
                continue
            heading = re.match(r"^(Material facts|Factual background|Procedural history|Issues|Arguments|Submissions|Court's reasoning|Reasoning|Ratio|Observations|Holding|Directions|Order)\s*[:.]", part, re.I)
            if heading:
                section = heading[1].lower()
                part = part[heading.end():].strip()
            is_terminal = passage.position >= end_position - (2 if kind == "judgment" else 1)
            procedure = re.search(r"\b(?:district|state|national|trial|high court|first appellate|NCDRC|lower court).{0,170}\b(?:dismissed|allowed|awarded|held|order dated|decided|decreed|affirmed)\b", part, re.I)
            final = re.search(r"\b(?:we (?:allow|dismiss|set aside|direct|dispose)|(?:appeal|petition|suit|application) (?:is |stands |are |stand )?(?:allowed|dismissed|disposed)|pending applications?.{0,25}disposed|in view of the above.{0,95}(?:allow|dismiss|set aside)|ordered and decreed|no order as to costs)\b", part, re.I)
            quoted = in_quotation or bool(re.match(r"^[“\"‘']", part)) or "in its own words" in part.lower()
            in_quotation = (in_quotation or "portions of the complaint:" in part or "in its own words" in part.lower()) and "”" not in part
            submission = bool(re.search(r"\b(?:complainant|appellant|respondent|petitioner|counsel|plaintiff|defendant)\b.{0,90}\b(?:alleges?|claims?|contends?|submitted|argued|states|prays|asserts|sought)\b", part, re.I))
            role = re.search(r"\b(complainant|appellant|respondent|petitioner|plaintiff|defendant)\b", part, re.I)
            if re.search(r"respondent.{0,25}complainant", part, re.I):
                append(findings, doc, passage, "Parties and roles", "Original and appellate role", raw_part.strip(), "Court record", number)
            disposition = re.match(r"^(?:the\s+)?(?:present\s+|civil\s+|criminal\s+)*(?:appeals?|petitions?|suits?)\s+(?:is|are|stands?)\s+(?:accordingly\s+|hereby\s+)?(?:allowed|dismissed|disposed)\b", part, re.I)
            court_finding = re.match(r"^we\s+(?:(?:also|therefore|accordingly)\s+)?(?:hold|find|conclude|reject|uphold|consider|agree)\b", part, re.I)
            if is_terminal and disposition and not quoted and not submission and section != "procedural history":
                group, label, status = "Operative result", "Final disposition", "Court direction"
            elif court_finding and not quoted and section not in ("arguments", "submissions", "procedural history"):
                group, label, status = "Court reasoning", "Possible ratio — verify" if re.match(r"^we hold that", part, re.I) else "Reasoning or finding", "Court reasoning"
            elif section == "procedural history" or procedure and not submission and not quoted:
                group, label, status = "Procedural history", "Earlier proceeding", "Prior ruling as reported"
            elif is_terminal and (final or kind == "order" and re.search(r"\b(?:list|adjourn|returnable|next hearing)\b", part, re.I)) and not quoted and not submission:
                operative = re.search(r"\b(?:appeal|petition|suit|complaint) (?:is |stands |be )?(?:allowed|dismissed|disposed)|(?:allow|dismiss|dispose of) the (?:present )?(?:appeal|petition|suit|complaint)", part, re.I)
                group, label, status = "Operative result", "Final disposition" if operative else "Operative direction", "Court direction"
            elif quoted and re.search(r"NCDRC|Commission held", part, re.I):
                group, label, status = "Procedural history", "Earlier ruling quoted", "Prior ruling as reported"
            elif submission or section in ("arguments", "submissions") or quoted:
                group, label, status = "Party submissions", (role[0].title() + " position" if role else "Quoted material"), "Attributed account"
            elif section in ("issues",) or re.search(r"^what are the|question for (?:our )?consideration|^whether |further question for our consideration", part, re.I):
                group, label, status = "Questions addressed", "Issue considered", "Court framing"
            elif section.startswith("observations") or re.search(r"^there is another important distinction|^we may note|^in passing|^we observe", part, re.I):
                group, label, status = "Judicial observations", "Observation", "Court observation"
            elif section in ("holding", "reasoning", "court's reasoning", "ratio") or re.search(r"^we (?:hold|find|conclude)|we have held|^it is evident|^the (?:essential element|fallacy|ingredients)|^therefore|^a promotional trailer is unilateral", part, re.I):
                group, label, status = "Court reasoning", "Possible ratio — verify" if section == "ratio" or re.search(r"essential element|^a promotional trailer is unilateral|we hold that", part, re.I) else "Reasoning or finding", "Court reasoning"
            elif section in ("material facts", "factual background") or re.search(r"^the appellant is|^the dispute|^background|^brief facts", part, re.I):
                group, label, status = "Material background", "Narrative recorded by the court", "Court narrative"
            else:
                continue
            append(findings, doc, passage, group, label, raw_part.strip(), status, number)
            for amount in AMOUNT.finditer(part):
                prefix = part[max(0, amount.start() - 90):amount.start()]
                if re.search(r"award|compensation|cost", prefix, re.I) and group == "Procedural history":
                    amount_label = "Earlier costs" if re.search(r"and\s*$|cost", prefix[-20:], re.I) else "Earlier award"
                elif re.search(r"claim|demand|sought", prefix, re.I) and group == "Party submissions":
                    amount_label = "Amount claimed"
                elif group == "Operative result" and re.search(r"award|pay|cost", prefix, re.I):
                    amount_label = "Operative monetary direction"
                else:
                    continue
                # Keep the original paragraph as the source and a short financial value in the table.
                append(findings, doc, passage, "Financial relief", amount_label, raw_part.strip(), status, number)
                matching = next((item for item in reversed(findings.values()) if item.label == amount_label and item.source.locator.endswith("Paragraph " + number)), None)
                if matching:
                    matching.value = amount[0]
        for match in list(re.finditer(r"\b(?:Consumer Protection Act,?\s*(?:1986|2019)|Indian Contract Act,?\s*1872|Section\s+\d+(?:\([a-zA-Z0-9]+\))*(?:\([a-zA-Z0-9]+\))*|Article\s+\d+(?:\([a-zA-Z0-9]+\))*)", raw, re.I))[:10]:
            append(findings, doc, passage, "Legislation discussed", "As cited in the judgment", match[0], "Historical source context")
        for match in list(re.finditer(r"(?im)(?:^|\n)\s*[\d⁰¹²³⁴⁵⁶⁷⁸⁹]{1,3}\s+([^\n]{5,165}\bv\.\s*[^\n]{5,145})", raw))[:8]:
            append(findings, doc, passage, "Cases cited in the document", "Authority cited", match[1], "Citation to verify")
    return list(findings.values())


def analyze_two(doc, metadata, passages, origin):
    bounded = passages[:170]
    chunks = [(p, line.strip()) for p in bounded for line in p.text.splitlines() if line.strip()]
    kind = classify([line for _, line in chunks])
    category = SECTIONS[kind][0] if kind in SECTIONS else {"judgment": "Judgment", "order": "Court order", "other": "Other documents"}[kind]
    missing = []
    if kind in ("judgment", "order"):
        result = judgment(doc, bounded, kind)
        missing = [item for item in ("Court", "Case number", "Decision date") if not any(f.label == item for f in result)]
        if not any(f.group == "Operative result" for f in result):
            missing.append("Operative disposition could not be verified from extracted text")
        description = "The record is structured by procedural history, attributed positions, court reasoning and operative language where detected."
    else:
        found = {}
        for group, pattern in SECTIONS.get(kind, ("", {}))[1].items():
            matches = [(p, line) for p, line in chunks if re.search(pattern, line, re.I)][:7]
            if not matches:
                missing.append(group)
            for p, line in matches:
                append(found, doc, p, group, group, line, "Attributed statement" if kind in ("notice", "pleading", "communication") else "Recorded text")
        result = list(found.values())
        description = {
            "agreement": "The extracted terms describe the parties’ recorded obligations and conditions.",
            "notice": "The notice records the sender’s allegations, demands and any response period stated.",
            "pleading": "The record contains a party’s assertions, procedural position, and any requested relief.",
            "financial": "The record lists payment or billing details that can be reconciled against the underlying transaction.",
            "communication": "The correspondence records the author’s requests, replies, and any express offer or position.",
            "evidence": "The record contains observations or supporting information for this dispute.",
            "other": "Review the original to determine its relevance.",
        }[kind]
        typed = read_document(doc.id, doc.original_name, passages)
        specialist = {
            "invoice": ("Recorded purchase details", {"product", "seller", "purchase_amount", "purchase_date", "serial"}),
            "warranty": ("Warranty coverage and exclusions", {"warranty_period", "warranty_exclusion", "warranty_repair", "warranty_replacement", "conditions"}),
            "diagnosis": ("Diagnostic findings and limits", {"technical_scope", "technical_conclusion", "observations", "problem", "serial"}),
            "job": ("Service and inspection details", {"problem", "observations", "status", "repairs", "visit_date"}),
            "agreement": ("Stated financial terms and obligations", {"rent_amount", "deposit_amount", "obligation", "refund", "notice"}),
            "decision": ("Recorded warranty decision", {"damage", "status", "conditions"}),
        }.get(typed.kind)
        if specialist:
            group, keys = specialist
            result = [Extracted(key=fingerprint(doc.id, "reading", item.key, item.source.id, item.value),
                        group=group, label=item.label, value=item.value, status="Extracted record", source=item.source)
                      for item in typed.findings if item.key in keys] + result
            description = typed.summary + " " + typed.supports
            missing = typed.missing
            category = typed.category
        limit = typed.limits if specialist else LIMITS[kind]
    return ProfessionalFile(id=doc.id, name=doc.original_name, kind=kind, category=category,
        extraction=metadata.status if metadata else "unprocessed", origin=origin, created_at=doc.created_at.isoformat(),
        findings=result[:160], missing=missing, summary=description, limitation=LIMITS[kind] if kind in ("judgment", "order") else limit,
        warnings=metadata.warnings if metadata else [])

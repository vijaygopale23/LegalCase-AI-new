import re

from pydantic import BaseModel

from ..workbench.types import Source
from .decoder import AMOUNT, DATE
from ..intelligence.numbers import monetary_facts
from .schemas import PassageView


class Entry(BaseModel):
    key: str
    label: str
    value: str
    source: Source


class Reading(BaseModel):
    kind: str
    category: str
    summary: str
    supports: str
    limits: str
    follow_up: str
    findings: list[Entry]
    missing: list[str]
    source: Source | None
    matches: list[str]
    rental_context: bool = False


# The heading and body patterns inspect extracted content only.
TYPES = {
    "diagnosis": ("Diagnostic report", r"diagnostic report|technical inspection report|diagnostic findings",
                  "Records the tests or inspection findings described by its author.",
                  "The observations alone cannot establish when damage occurred or who caused it.", "Ask for test results, inspection photographs and the inspector’s explanation."),
    "decision": ("Written warranty decision", r"warranty decision|warranty claim (?:denied|declined|rejected)|warranty (?:service )?(?:(?:has |had |was )?not (?:been )?approved|refused|denied)|(?:we|claim) (?:have )?reject\w*",
                 "Records the company’s stated position on the warranty claim.",
                 "The recorded reason does not independently establish the cause of the fault.", "Request the stated exclusion and the supporting diagnostic evidence."),
    "job": ("Service centre job sheet", r"job sheet|job card|service (?:rep(?:air|ort)|centre record)|repair order|service record",
            "Records what was reported, observed or done during a service visit.",
            "A visual inspection alone cannot establish the presence or absence of internal damage.", "Obtain the complete diagnostic report if the cause remains disputed."),
    "invoice": ("Purchase invoice", r"(?:tax|purchase|sales|retail)\s+invoice|invoice\s*(?:number|no\.?|#|:)|^\s*invoice\s*$",
                "Records the purchase transaction and any warranty representation written on the invoice.",
                "It does not establish what caused a defect or whether warranty exclusions apply.", "Keep the full manufacturer’s warranty terms with the invoice."),
    "warranty": ("Warranty terms", r"warranty (?:certificate|terms|policy|conditions|coverage)|limited warranty covers|coverage and exclusions",
                 "Records the stated scope and conditions of the warranty.",
                 "It does not establish that a specific exclusion applies to this device.", "Check the full terms and the version that applied on the purchase date."),
    "agreement": ("Rental agreement", r"leave.and.licen[cs]e agreement|(?:rental|lease|tenancy) agreement|\binvented agreement\b",
                  "Records the parties’ stated rental terms, including deposit and refund conditions where present.",
                  "It does not establish actual payment, the property’s condition or whether a deduction is justified.", "Compare the deposit terms with proof of payment and the handover record."),
    "deposit": ("Security deposit receipt", r"deposit receipt|receipt.{0,200}security deposit|(?:payment received|payment confirmation).{0,160}security deposit",
                "Records an acknowledgement of a deposit payment.",
                "It does not establish the refund balance or whether deductions are justified.", "Compare the receipt with bank records and the agreement."),
    "handover": ("Property handover record", r"handover (?:confirmation|certificate|inspection)|(?:tenant|landlord|keys?).{0,35}(?:returned the keys|were returned|were received)|key return log",
                 "Records a reported handover or key return.",
                 "A key return alone does not show the condition of the property.", "Ask for a dated acknowledgement and any signed condition report."),
    "refund_request": ("Deposit refund request", r"(?:request|asking|asked|demand).{0,40}(?:refund|return).{0,35}deposit|(?:request|demand) for (?:the )?(?:security )?deposit refund",
                       "Records a request to return the deposit.", "It does not establish receipt of the request or the amount due.", "Keep a dated copy and proof it was delivered."),
    "deduction": ("Deduction or refund response", r"(?:deduction|refund) (?:explanation|response|breakdown)|(?:landlord|we|i).{0,40}(?:withheld|deducted|retained).{0,45}(?:deposit|rent)|deposit.{0,40}(?:withheld|deducted|retained)",
                  "Records a stated deduction or a position on the refund.",
                  "The stated charges do not establish that the costs were incurred or are justified.", "Ask for an itemized explanation, photos and invoices."),
    "repairs": ("Repair estimate or invoice", r"repair (?:estimate|invoice|quotation)|itemi[sz]ed repair costs",
                "Records quoted or invoiced repair work.", "It does not show who caused the damage or who is responsible.", "Compare the listed work with dated condition photos."),
    "bank": ("Bank or payment record", r"bank statement|bank transaction|transaction confirmation|upi (?:reference|transaction)|payment confirmation",
             "Records a transaction or payment reference.", "Check the payee and purpose before linking a transfer to the dispute.", "Keep the transaction reference and corroborating receipt."),
    "correspondence": ("Correspondence", r"^\s*(?:from:|to:|subject:)|customer (?:support|care)|invented message|email (?:from|to)|message (?:from|to)",
                       "Records what a sender said or requested.", "Statements in a message do not establish that the underlying events occurred.", "Keep the complete thread and the sender’s dated response."),
    "delivery": ("Complaint or delivery record", r"formal complaint|complaint acknowledgement|delivery acknowledgement|postal tracking|delivery receipt",
                 "Records the complaint or its delivery details.", "It does not establish that the recipient accepted the claim.", "Keep the complete complaint and acknowledgement together."),
    "condition": ("Condition or photograph record", r"photograph\s*(?:record|log)|(?:move.in|move.out) (?:photos|condition)|record of (?:external damage|device condition)",
                  "Records descriptions accompanying condition evidence.", "Captions and OCR do not establish the condition shown or when an image was taken.", "Review the original images and their dates."),
    "technical": ("Independent technical assessment", r"independent (?:technical assessment|inspection report|diagnosis)",
                  "Records an independent examiner’s stated observations.", "Check the examiner’s scope, method and supporting evidence.", "Keep the signed report and its attachments."),
    "expenses": ("Expense receipt", r"expense receipt|travel receipt|courier receipt",
                 "Records an expense that can be compared with the case account.", "It does not establish whether the expense is recoverable.", "Record why the expense was incurred."),
}

# Field selection varies with the document type. Findings always cite the exact source.
FIELDS = {
    "product": ("Product", r"(?:product|model|item|device)\s*(?:name|model)?\s*[:#-]\s*(.+)"),
    "seller": ("Seller", r"(?:seller|supplier|sold by|retailer|merchant)\s*:\s*(.+)"),
    "parties": ("Parties named", r"\b(?:tenant|landlord|licensee|licensor|customer|technician|manufacturer|service cent(?:re|er)|from|to)\s*:\s*.+"),
    "address": ("Property address", r"(?:property(?: address)?|premises|address)\s*:\s*(.+)"),
    "term": ("Agreement period", r"(?:agreement period|term|duration)\s*:\s*(.+)"),
    "reference": ("Reference or identification number", r"(?:invoice|reference|job(?: sheet)?|ticket|claim|serial|transaction)\s*(?:number|no\.?|id|#|:)\s*[:#]?\s*([A-Z0-9][A-Z0-9/-]{1,39})"),
    "warranty_period": ("Warranty period", r"\b(\d{1,3}[- ](?:months?|years?))\b"),
    "purchase_date": ("Purchase date", r"purchase(?:d| date)?|invoice date|date of sale|^\s*date\s*:"),
    "visit_date": ("Service visit date", r"service|visit|intake|received|^\s*date\s*:"),
    "handover_date": ("Handover date", r"handover|keys|key return"),
    "payment_date": ("Payment date", r"paid|payment|transaction|^\s*date\s*:"),
    "purchase_amount": ("Purchase amount", r"total|amount|price|purchase|paid"),
    "deposit_amount": ("Security deposit", r"deposit|payment received"),
    "rent_amount": ("Monthly rent", r"monthly rent|rent per month|rent\s*:"),
    "observations": ("Inspection observations", r"observ\w*|inspect\w*|no\s+visible|external impact|physical damage|diagnos\w*|test results"),
    "problem": ("Reported fault", r"reported|fault|shut(?:ting)? down|charging|overheat"),
    "repairs": ("Work attempted", r"repair(?:ed|s attempted)|replaced|tested|reset|cleaned|updated|performed"),
    "status": ("Service or claim status", r"status\s*:|pending|closed|unresolved|awaiting|rejected|denied|not (?:been )?approved"),
    "damage": ("Stated damage allegation", r"suspect\w*|possible physical damage|due to physical damage|damage (?:alleged|identified)"),
    "conditions": ("Coverage, exclusions or conditions", r"exclu\w*|terms apply|covers?|not cover\w*|subject to|void if|condition of"),
    "refund": ("Refund and deduction conditions", r"\brefund(?:able|ed)?\b|return the deposit|permitted deduction|may deduct"),
    "notice": ("Notice requirements", r"\bnotice\b"),
    "obligation": ("Stated obligations", r"\bshall\b|\bmust\b|responsible for|maintenance|is required to|has to|will return"),
    "date": ("Date recorded", DATE.pattern),
    "amount": ("Amount recorded", AMOUNT.pattern),
    "serial": ("Serial or product identifier", r"(?:serial|imei)\s*(?:number|no\.?|#)?\s*[:#]\s*([\w/-]{3,48})"),
    "warranty_exclusion": ("Warranty exclusion", r"\b(?:exclu\w*|does not cover|not covered|void)\b"),
    "warranty_repair": ("Repair condition", r"\brepair\w*\b"),
    "warranty_replacement": ("Replacement condition", r"\breplac\w*\b"),
    "technical_scope": ("Examination method or scope", r"\b(?:bench test|test(?:ed|ing)? using|examination scope|inspection scope|limited to|visual inspect\w*)\b"),
    "technical_conclusion": ("Recorded technical conclusion", r"\b(?:attributed to|caused by|traced to|identified a fault|failed the bench test)\b"),
}
BY_KIND = {
    "invoice": "product serial purchase_date purchase_amount seller reference warranty_period",
    "job": "visit_date problem observations repairs status parties reference",
    "diagnosis": "observations problem repairs date parties reference",
    "decision": "status damage conditions date parties reference",
    "warranty": "product serial warranty_period conditions warranty_exclusion warranty_repair warranty_replacement obligation",
    "agreement": "parties address term rent_amount deposit_amount refund notice obligation",
    "deposit": "deposit_amount payment_date reference parties",
    "handover": "handover_date address observations parties",
    "deduction": "amount refund damage parties date",
    "refund_request": "date amount refund parties",
    "bank": "amount payment_date reference parties",
    "correspondence": "parties damage status date",
}
REQUIRED = {
    "invoice": ("purchase_date", "purchase_amount", "seller"), "job": ("visit_date",),
    "diagnosis": ("observations",), "decision": ("status",), "warranty": ("conditions",),
    "agreement": ("parties", "deposit_amount", "refund"), "deposit": ("deposit_amount", "payment_date"),
    "handover": ("handover_date",), "deduction": ("amount",), "refund_request": ("date",),
}
VALUE_ONLY = {"product", "seller", "address", "term", "reference", "warranty_period", "serial"}
MONEY_FIELDS = {"purchase_amount": "purchase", "deposit_amount": "deposit", "rent_amount": "rent"}


def read_document(document_id: str, title: str, passages: list[PassageView]) -> Reading:
    sources = []
    for passage in passages:
        for phrase in re.split(r"\n+|(?<=[.!?])\s+(?=[A-Z])", passage.text):
            quote = phrase.strip()
            if quote:
                sources.append(Source(id=passage.id, kind="document", title=title, quote=quote[:650], document_id=document_id,
                                      passage_id=passage.id, locator=f"{passage.kind.title()} {passage.position}"))
    body = "\n".join(source.quote for source in sources)
    flat_body = " ".join(body.split())
    matches = [key for key, (_, pattern, *_rest) in TYPES.items()
               if re.search(pattern, body, re.I | re.M) or re.search(pattern, flat_body, re.I)]
    # A mention of another record in a letter or an agreement is not that record.
    heading = "\n".join(source.quote for source in sources[:4])
    kind = next((key for source in sources[:4] for key in matches if re.search(TYPES[key][1], source.quote, re.I)),
                matches[0] if matches else "other")
    if kind in ("diagnosis", "job", "warranty", "agreement", "invoice") and re.search(
        r"(?:request|need|obtain|missing|not attached|mention).{0,35}" + "(?:" + TYPES[kind][1] + ")", heading, re.I
    ):
        kind = "correspondence" if "correspondence" in matches else "other"
    if kind == "correspondence":
        kind = next((item for item in ("decision", "deduction", "refund_request") if item in matches), kind)
    category, _pattern, supports, limits, follow_up = TYPES.get(kind, (
        "Unclassified document", "", "The extracted passages can be inspected for relevant information.",
        "Relevance and completeness require review.", "Review the original and attach a clearer or more relevant record if necessary.",
    ))
    findings = []
    keys = BY_KIND.get(kind, "parties reference date amount conditions obligation")
    if kind in ("job", "diagnosis"):
        keys += " serial"
    if kind == "diagnosis":
        keys += " technical_scope technical_conclusion"
    for key in keys.split():
        label, pattern = FIELDS[key]
        seen = set()
        locations = (sorted(sources, key=lambda source: not bool(re.search(r"grand total|amount due|total paid|^total\b", source.quote, re.I)))
                     if key == "purchase_amount" else sources)
        for source in locations:
            match = re.search(pattern, source.quote, re.I)
            if not match:
                continue
            token = DATE.search(source.quote) if key.endswith("_date") or key == "date" else (
                AMOUNT.search(source.quote) if key.endswith("_amount") or key == "amount" else None
            )
            if key in MONEY_FIELDS:
                amounts = monetary_facts(source.quote)
                values = [value for value, _, purpose in amounts if purpose == MONEY_FIELDS[key]]
                if not values and len(amounts) == 1 and amounts[0][2] is None and (
                        key == "purchase_amount" or key == "deposit_amount" and kind == "deposit" and
                        re.search(r"\b(?:payment received|amount paid|amount received)\b", source.quote, re.I)):
                    values = [amounts[0][0]]
                if len(values) != 1:
                    continue
                value = values[0]
            elif key == "purchase_date":
                # Limit the date to the purchase clause, before delivery or later correspondence.
                clause = re.split(r"\b(?:deliver\w*|deadline|promised|dispatch\w*|refund|warranty)\b|[;\n]", source.quote[match.end():], maxsplit=1, flags=re.I)[0]
                token = DATE.search(clause)
                if not token:
                    continue
                value = token[0]
            else:
                value = token[0] if token else match[1].strip() if key in VALUE_ONLY else source.quote
            if key.endswith(("_date", "_amount")) and not token:
                continue
            if value.casefold() in seen:
                continue
            findings.append(Entry(key=key, label=label, value=value[:350], source=source))
            seen.add(value.casefold())
            if len(seen) >= (3 if key in ("parties", "observations", "refund", "conditions", "notice", "obligation", "visit_date") else 1):
                break
    present = {item.key for item in findings}
    missing = [FIELDS[key][0] for key in REQUIRED.get(kind, ()) if key not in present]
    if kind == "invoice" and re.search(r"\bwarranty\b", body, re.I) and not re.search(r"exclusions?|limited warranty covers", body, re.I):
        missing.append("Complete manufacturer’s warranty terms")
    if kind == "diagnosis" and "technical_conclusion" in present:
        missing = [label for label in missing if label != FIELDS["observations"][0]]
    if kind == "agreement" and "notice" not in present:
        missing.append("Notice terms to confirm in the full agreement")
    summary = f"The extracted text appears to be a {category.lower()}." if kind != "other" else (
        "Text was extracted, but the document type remains uncertain." if sources else "There is no readable text to analyze yet."
    )
    evidence = [kind] if kind != "other" else []
    selected = {item.key: item.value for item in findings}
    if kind == "invoice" and any(key in selected for key in ("product", "purchase_amount", "seller")):
        details = [selected.get("product"), selected.get("seller"), selected.get("purchase_amount")]
        recorded = [f"{label} {value}" for label, value in zip(("product", "seller", "total"), details) if value]
        summary = "The invoice records " + ", ".join(recorded) + "."
    elif kind == "job" and findings:
        summary = "The job sheet records " + ", ".join(word for key, word in (
            ("visit_date", "when the device was received"), ("problem", "a reported fault"), ("observations", "inspection observations"),
            ("repairs", "work attempted"), ("status", "the service status"),
        ) if key in selected) + "." if any(key in selected for key in ("visit_date", "problem", "observations", "repairs", "status")) else summary
    elif kind == "agreement" and "deposit_amount" in selected:
        summary = f"The agreement names a deposit of {selected['deposit_amount']}" + (" and includes refund terms." if "refund" in selected else ".")
    if kind in ("decision", "refund_request", "deduction") and "correspondence" in matches:
        evidence.append("correspondence")
    return Reading(kind=kind, category=category, summary=summary, supports=supports, limits=limits, follow_up=follow_up,
                   findings=findings, missing=missing, source=(next((item for item in sources if kind != "other" and
                   re.search(TYPES[kind][1], item.quote, re.I)), None) or (sources[0] if sources else None)), matches=evidence,
                   rental_context=bool(re.search(r"\b(?:rent(?:al)?|landlord|tenant|lease|security deposit)\b", flat_body, re.I)))

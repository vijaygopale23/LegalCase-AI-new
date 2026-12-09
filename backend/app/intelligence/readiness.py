import re
from dataclasses import dataclass
from itertools import combinations, product

from pydantic import BaseModel
from typing import Literal

from ..documents.catalog import AnalyzedFile
from ..documents.decoder import AMOUNT, DATE
from ..workbench.extract import normalize_amount, normalize_date
from ..workbench.priority import DEFAULT_WEIGHTS, rank
from .provider import fingerprint
from ..workbench.types import Conflict, Source
from .interview import HANDOVER
from .matter import DEFECT, PRODUCT
from .preparation import CrossFinding, DAMAGE, DENIED, OUTCOME, SERVICE
from .schemas import Question, Turn


class ChecklistItem(BaseModel):
    key: str
    title: str
    reason: str
    priority: Literal["important", "recommended", "optional"]
    status: Literal["available", "missing", "partial", "needs_review"]
    sources: list[Source]
    instruction: str


class Clarification(Question):
    why: str
    control: Literal["choice", "date", "amount", "text"]
    options: list[str]


class PreparationWorkspace(BaseModel):
    question: Clarification | None
    answers: list[Turn]
    skipped: list[str]
    checklist: list[ChecklistItem]
    complete: int
    total: int
    urgent: bool


class DocumentWorkspace(BaseModel):
    documents: list[AnalyzedFile]
    checklist: list[ChecklistItem]
    findings: list[CrossFinding]


@dataclass(frozen=True)
class Requirement:
    key: str
    title: str
    slot: str
    reason: str
    instruction: str
    priority: Literal["important", "recommended", "optional"] = "important"


def relevant_requirements(kind: str, text: str, outcome: str, answers: dict[str, str]) -> list[Requirement]:
    damage = bool(re.search(r"\bdamag\w*|repair charge|condition dispute|deduct\w* for repairs", text, re.I))
    service = bool(SERVICE.search(text) or DENIED.search(text) or re.search(r"\brepair\b", outcome, re.I) or
                   answers.get("prep_resolution") == "Free warranty repair")
    if kind == "warranty":
        items = [
            Requirement("invoice", "Purchase invoice", "invoice", "Shows when the device was bought, the amount and the seller.", "Ask the seller for a dated copy."),
            Requirement("warranty", "Complete warranty terms", "warranty", "Shows stated coverage, conditions and exclusions.", "Ask the warranty provider for the complete terms applicable on the purchase date."),
        ]
        if service:
            items.append(Requirement("job", "Service centre job sheets", "job", "Records each inspection and repair attempt.", "Request the job sheet for each visit."))
        if damage or (service and DEFECT.search(text)):
            guidance = ("Upload the report you said you have, including any attachments." if answers.get("prep_diagnosis") in ("Diagnostic report", "Both")
                        else "Request the inspection findings and test results in writing.")
            items.append(Requirement("diagnosis", "Diagnostic report", "diagnosis", "Can help explain the reported fault and the basis for any damage allegation.", guidance))
        if DENIED.search(text) or damage or "decision" in answers.get("prep_decision", "").lower():
            items.append(Requirement("decision", "Written warranty decision", "decision", "Records the company’s position and any exclusion cited.", "Request a written decision stating the reason and any coverage exclusion."))
        if service or re.search(r"support|contact|complain", text, re.I):
            items.append(Requirement("support", "Customer support correspondence", "correspondence", "Shows what was reported and how the company responded.", "Keep the full thread with dates and case references."))
        if damage:
            items.append(Requirement("photos", "Photographs of device condition", "condition", "Can give context to the reported damage.", "Ask for dated photos from the inspection and keep your own originals.", "recommended"))
        if DEFECT.search(text):
            items.append(Requirement("video", "Record of the recurring defect", "", "Can help describe an intermittent fault.", "Keep the original video. Upload a dated description or still images here.", "recommended"))
        items.append(Requirement("payment", "Payment confirmation", "bank", "Can corroborate the purchase amount and payee.", "Keep the matching bank, card or UPI record.", "recommended"))
        if re.search(r"\b(?:complaint filed|complaint sent|filed a complaint|sent a complaint|delivery acknowledgement)\b", text, re.I):
            items.append(Requirement("delivery", "Complaint and delivery acknowledgement", "delivery", "Shows the request and when it was sent.", "Keep a copy and the delivery or submission acknowledgement.", "recommended"))
        if damage:
            items.append(Requirement("technical", "Independent technical assessment", "technical", "May clarify competing accounts of the device’s condition.", "Keep the signed assessment if one is obtained.", "optional"))
        if re.search(r"\b(?:expenses?|travel cost|courier fee|shipping cost)\b", text + " " + outcome, re.I):
            items.append(Requirement("expenses", "Receipts for claimed expenses", "expenses", "Documents the specific costs you are recording.", "Keep itemized receipts for costs you wish to raise.", "optional"))
        return items
    if kind == "rental":
        items = [
            Requirement("agreement", "Rental or leave-and-license agreement", "agreement", "Shows the recorded deposit, refund terms and any deduction clauses.", "Keep the signed agreement and its attachments."),
            Requirement("deposit", "Security deposit payment receipt", "deposit", "Records payment of the deposit and to whom it was paid.", "Ask for a dated receipt or written acknowledgement."),
            Requirement("handover", "Property handover confirmation", "handover", "Helps establish when keys were returned and what condition was recorded.", "Request a dated acknowledgement or signed condition report."),
            Requirement("refund_request", "Written deposit refund request", "refund_request", "Records what refund you requested and when.", "Save a dated copy of your request and any proof of delivery."),
            Requirement("deduction", "Landlord’s response or deduction explanation", "deduction", "Records any reasons given for retaining the deposit.", "Request a written breakdown of deductions or the refund balance."),
        ]
        if HANDOVER.search(text) or damage:
            items.append(Requirement("condition", "Move-in and move-out photographs", "condition", "Give context to the recorded property condition.", "Keep the original dated images and identify the rooms or fixtures shown.", "recommended"))
        if damage:
            items.append(Requirement("repairs", "Repair estimates or invoices", "repairs", "Show the basis for any repair costs claimed against the deposit.", "Ask for itemized costs and the records they refer to.", "recommended"))
        return items + [
            Requirement("bank", "Relevant bank transaction records", "bank", "Can corroborate the deposit payment or refund.", "Keep the statement entry or transfer reference.", "recommended"),
            Requirement("communication", "Communication with the landlord", "correspondence", "Helps connect the request, replies and handover dates.", "Save the complete dated thread.", "recommended"),
        ]
    return [
        Requirement("communication", "Correspondence about the dispute", "correspondence", "Records the other party’s response and the dates of any requests.", "Keep the complete dated conversation."),
        *([Requirement("invoice", "Purchase invoice", "invoice", "Identifies the transaction.", "Ask for an invoice or dated receipt.")] if kind == "consumer" else []),
    ]


def fits_case(file: AnalyzedFile, kind: str, text: str) -> bool:
    if kind == "rental" and file.reading.kind == "bank":
        return file.reading.rental_context
    expected = PRODUCT.search(text) if kind == "warranty" else None
    product = next((item.value for item in file.reading.findings if item.key == "product"), "")
    observed = PRODUCT.search(product)
    return (not expected or not observed or
            expected[0].casefold().removeprefix("mobile ") == observed[0].casefold().removeprefix("mobile "))


def checklist_for(files: list[AnalyzedFile], requirements: list[Requirement]) -> list[ChecklistItem]:
    items = []
    for rule in requirements:
        matches = [file for file in files if rule.slot in file.reading.matches and file.reading.source]
        complete = any(file.extraction == "complete" and not core_missing(file, rule.slot)
                       and file.review not in ("needs_review", "changed") for file in matches)
        status = ("available" if complete else "needs_review" if matches and all(
            file.review in ("needs_review", "changed") for file in matches
        ) else "partial" if matches else "missing")
        instruction = rule.instruction
        if status == "needs_review":
            instruction = "Review the extracted reading against the original. Keep a note of any correction."
        elif status == "partial":
            missing = list(dict.fromkeys(label for file in matches for label in file.reading.missing))
            instruction = ("Check the uploaded record for " + ", ".join(missing[:4]) + "." if missing else
                           "Inspect the incomplete extraction or retry it with a clearer record.")
        items.append(ChecklistItem(key=rule.key, title=rule.title, reason=rule.reason, priority=rule.priority, status=status,
                                   sources=[file.reading.source for file in matches if file.reading.source], instruction=instruction))
    return items


def core_missing(file: AnalyzedFile, slot: str) -> bool:
    if slot != file.reading.kind:
        return False
    return any(text not in ("Complete manufacturer’s warranty terms", "Notice terms to confirm in the full agreement")
               for text in file.reading.missing)


def clarification(key, text, why, control="text", options=()):
    return Clarification(key=key, text=text, why=why, control=control, options=list(options))


YES = ("Yes", "No", "Not sure")


def next_question(context, kind, text, outcome, items, files, skipped, conflicts, cross, weights) -> Clarification | None:
    answered = {turn.key: turn.answer for turn in context.turns}
    handled = set(answered) | set(skipped)
    missing = {item.key for item in items if item.status != "available"}
    proposed = []
    if kind == "warranty":
        if "warranty" in missing and not {"warranty_terms", "prep_warranty"} & handled:
            proposed.append((1.0, clarification("prep_warranty", "Do you have the complete manufacturer’s warranty terms?",
                "The terms describe what is covered and which exclusions the manufacturer may rely on.", "choice", YES)))
        photos = any("condition" in file.reading.matches for file in files)
        if ("diagnosis" in missing or ("photos" in missing and not photos)) and not {"diagnosis", "prep_diagnosis"} & handled:
            relevant = (DAMAGE.search(text) or "photos" in missing)
            if relevant:
                options = (["Photographs", "Neither", "Not sure"] if "diagnosis" not in missing else
                           ["Diagnostic report", "Neither", "Not sure"] if photos else
                           ["Diagnostic report", "Photographs", "Both", "Neither", "Not sure"])
                proposed.append((.91, clarification("prep_diagnosis", "Has the company provided a written diagnostic report or photographs supporting its damage allegation?",
                    "The inspection findings may clarify what damage was observed and how it relates to the reported defect.", "choice", options)))
        if "decision" in missing and not DENIED.search(text) and not {"decision", "prep_decision"} & handled:
            proposed.append((.85, clarification("prep_decision", "Did the company give you its warranty decision in writing?",
                "A written response records the stated decision and any reason or exclusion.", "choice", YES)))
        if not outcome and not OUTCOME.search(text):
            proposed.append((.86, clarification("prep_resolution", "What resolution would you prefer?",
                "This helps you state a clear request when speaking to the seller or manufacturer.", "choice",
                ("Replacement", "Full refund", "Free warranty repair", "Other", "Not sure"))))
        if answered.get("prep_resolution") == "Other" and not outcome:
            proposed.append((.90, clarification("prep_resolution_details", "What outcome would you like instead?",
                "A specific request makes it easier to compare possible responses.")))
    elif kind == "rental":
        if "agreement" in missing and "agreement" not in handled:
            proposed.append((1, clarification("prep_agreement", "Do you have the signed rental agreement with the deposit and refund terms?",
                "The agreement may record the deposit, when it should be returned and which deductions were agreed.", "choice", YES)))
        if not {"payment", "prep_deposit"} & handled and not any(
            AMOUNT.search(part) and re.search(r"\b(?:paid|payment|deposit amount|deposit of|security deposit:)\b", part, re.I)
            for part in re.split(r"[\n.!?]", text)
        ) and "deposit" in missing:
            proposed.append((.92, clarification("prep_deposit", "How much did you pay as a security deposit?",
                "This is the amount to compare with your receipt, any refund and the landlord’s deductions.", "amount")))
        if not {"handover", "prep_handover"} & handled and "handover" in missing and not any(
            HANDOVER.search(part) and DATE.search(part) for part in re.split(r"[\n.!?]", text)
        ):
            proposed.append((.89, clarification("prep_handover", "When did you return the keys or hand over the property?",
                "The handover date helps match the condition report and the timing of the refund request.", "date")))
        if "deductions" not in handled and "deduction" in missing and not re.search(r"(?:reason|withheld|deducted).{0,65}(?:paint|clean|repairs?|damage|unpaid|utilit)", text, re.I):
            proposed.append((.88, clarification("prep_deductions", "What reason, if any, did the landlord give for holding back the deposit?",
                "The stated reason helps identify which receipts, photos or explanations to request.")))
        if "communication" not in handled and "refund_request" in missing and not re.search(r"(?:asked|sent|requested|wrote).{0,45}\brefund\b", text, re.I):
            proposed.append((.79, clarification("prep_refund_request", "Have you asked the landlord in writing to return the deposit?",
                "A dated request records the amount and remedy you asked for.", "choice", YES)))
    else:
        if not outcome and not OUTCOME.search(text):
            proposed.append((.90, clarification("prep_resolution_details", "What outcome do you want?",
                "A clear objective helps you decide which records to gather.")))
        if not DATE.search(text):
            proposed.append((.75, clarification("prep_incident_date", "When did the main incident happen?",
                "A date helps organize messages, payments and replies in the right order.", "date")))
    conflict_keys = set()
    for item in conflicts[:6]:
        key = "prep_conflict_" + item.id[:16]
        conflict_keys.add(key)
        proposed.append((.84, clarification(key, f"Which record clarifies the {item.first.attribute} for {item.first.event}?",
            "The records give different values. Identify the original source or say that it still needs to be checked.")))
    for item in cross:
        if item.state == "potential_conflict" and "same invoice reference" in item.label:
            key = "prep_invoice_" + fingerprint(item.label, sorted(source.id for source in item.sources))[:16]
            conflict_keys.add(key)
            proposed.append((.84, clarification(key, "Which copy of the invoice should be checked with the seller?",
                item.detail)))
    active = [(weight, item) for weight, item in proposed if item.key not in handled]
    is_urgent = context.scope == "urgent"
    urgency = .8 if re.search(r"\bdeadline|by tomorrow|last date\b", text, re.I) else 0
    ranked = rank([item for _, item in active], {item.key: weight for weight, item in active}, conflict_keys,
                  urgency=urgency, weights=weights or DEFAULT_WEIGHTS, urgent=is_urgent)
    return next((item for _, item in active if ranked and item.key == ranked[0].key), None)


def invoice_differences(files: list[AnalyzedFile]) -> list[CrossFinding]:
    invoices = [{item.key: item for item in file.reading.findings} for file in files if file.reading.kind == "invoice"]
    results = []
    for first, second in combinations(invoices[:20], 2):
        if not all("reference" in item and "seller" in item for item in (first, second)):
            continue
        if any(first[key].value.casefold() != second[key].value.casefold() for key in ("reference", "seller")):
            continue
        for key, normalize in (("purchase_amount", normalize_amount), ("purchase_date", lambda date: normalize_date(date)[0])):
            if key not in first or key not in second:
                continue
            a, b = first[key], second[key]
            first_value, second_value = normalize(a.value), normalize(b.value)
            if first_value and second_value and first_value != second_value:
                results.append(CrossFinding(label=f"Different {a.label.lower()} for the same invoice reference", state="potential_conflict",
                    detail=f"The records show {a.value} and {b.value}. Ask the seller which copy is current and whether an adjustment was made.",
                    sources=[a.source, b.source]))
            if len(results) >= 3:
                return results
    return results


def document_relationships(files: list[AnalyzedFile]) -> list[CrossFinding]:
    rules = (
        ("invoice", "job", "Purchase and service records", "One record shows the transaction. The other records the symptoms and service history."),
        ("invoice", "warranty", "Invoice and warranty terms", "The invoice records the purchase and any stated duration. Use the terms for conditions and exclusions."),
        ("job", "diagnosis", "Initial service and technical examination", "Compare the initial observations with the later tests and their recorded limits."),
        ("decision", "diagnosis", "Warranty decision and technical findings", "Compare the provider’s stated reason with the examiner’s observations and the examination scope."),
        ("correspondence", "diagnosis", "Correspondence and technical findings", "The correspondence records the exchange. The examination may address a technical question raised there."),
        ("warranty", "decision", "Exclusion and warranty decision", "Compare the written decision with the wording and conditions of the applicable exclusion."),
        ("warranty", "diagnosis", "Warranty terms and the technical examination", "Compare the recorded examination with the conditions of the exclusion. Check which warranty version applies."),
        ("agreement", "deposit", "Contractual deposit and recorded payment", "The agreement records the amount due and the receipt records payment. Confirm that both concern the same property."),
    )
    result = []
    for first, second, title, explanation in rules:
        left = [file for file in files if file.reading.kind == first and file.reading.source]
        right = [file for file in files if file.reading.kind == second and file.reading.source]
        for a, b in product(left[:6], right[:6]):
            fields = [{item.key: item for item in file.reading.findings} for file in (a, b)]
            serials = [row.get("serial") for row in fields]
            if all(serials) and serials[0].value.casefold() != serials[1].value.casefold():
                continue
            products = [PRODUCT.search(row["product"].value) if "product" in row else None for row in fields]
            if all(products) and products[0][0].casefold() != products[1][0].casefold():
                continue
            priorities = {
                "invoice": ("purchase_amount", "serial"), "job": ("observations", "visit_date"),
                "warranty": ("warranty_exclusion", "conditions"), "diagnosis": ("technical_conclusion", "observations"),
                "decision": ("damage", "status"), "correspondence": ("damage", "status"),
                "agreement": ("deposit_amount", "refund"), "deposit": ("deposit_amount", "payment_date"),
            }
            sources = []
            for kind, file, row in ((first, a, fields[0]), (second, b, fields[1])):
                sources.append(next((row[key].source for key in priorities[kind] if key in row), file.reading.source))
            if not all(serials) and not all(products) and first == "correspondence" and not any(key in fields[0] for key in ("damage", "status")):
                continue
            state = "context"
            if first == "agreement" and all("deposit_amount" in row for row in fields):
                values = [normalize_amount(row["deposit_amount"].value) for row in fields]
                if values[0] and values[0] == values[1]:
                    title_for_pair, state = "Matching recorded deposit amount", "consistent"
                else:
                    title_for_pair = title
            else:
                title_for_pair = title
            result.append(CrossFinding(label=title_for_pair, state=state, detail=explanation, sources=sources))
    return result


def compare_files(files: list[AnalyzedFile], items: list[ChecklistItem], conflicts: list[Conflict]) -> list[CrossFinding]:
    findings = []
    visible = [(file, field) for file in files if file.reading.kind == "job" for field in file.reading.findings
               if field.key == "observations" and re.search(r"\b(?:no|not|without)\b.{0,45}\b(?:visible|external|impact)\b.{0,35}\bdamage\b", field.value, re.I)]
    damage = [(file, field) for file in files if file.reading.kind in ("correspondence", "decision", "diagnosis")
              for field in file.reading.findings if field.key == "damage"]
    if visible and damage:
        findings.append(CrossFinding(label="Physical damage requires clarification", state="uncertain",
            detail="The service record does not describe visible external damage, while another record raises possible physical damage. "
                   "Both accounts could be compatible if damage was internal or observed later. Request photos, diagnostic findings and the specific warranty exclusion.",
            sources=[visible[0][1].source, damage[0][1].source]))
    findings.extend(invoice_differences(files))
    for item in conflicts[:6]:
        if item.first.source.document_id and item.second.source.document_id and item.first.source.document_id != item.second.source.document_id:
            findings.append(CrossFinding(label=f"Different {item.first.attribute} for {item.first.event}", state="potential_conflict",
                detail=f"The documents record {item.first.value} and {item.second.value}. Check that they concern the same event and compare the originals.",
                sources=[item.first.source, item.second.source]))
    findings.extend(document_relationships(files)[:12])
    missing = [item.title for item in items if item.priority == "important" and item.status != "available"]
    if len(files) > 1 and missing:
        findings.append(CrossFinding(label="Supporting records to complete", state="missing",
            detail="The current files leave these records missing or incomplete: " + ", ".join(missing) + ".", sources=[]))
    return findings[:9]

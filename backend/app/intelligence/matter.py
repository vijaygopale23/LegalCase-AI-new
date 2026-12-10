import re
from dataclasses import dataclass

from .interview import DEPOSIT, RENTAL
from .schemas import Question

PRODUCT = re.compile(r"\b(laptop|mobile phone|phone|tablet|washing machine|refrigerator|television|camera|air conditioner|headphones|printer|battery|scooter|car|shoes)\b", re.I)
DEFECT = re.compile(r"\b(?:defect\w*|fault\w*|stopped working|not working|shut(?:ting)? down|charging problems?|broke|broken|overheat\w*|leak\w*)\b", re.I)
WARRANTY = re.compile(r"\b(?:warranty|guarantee|service cent(?:re|er)s?)\b", re.I)
PURCHASE = re.compile(r"\b(?:purchased?|bought|ordered|paid for)\b", re.I)
DELIVERY = re.compile(r"\b(?:non[ -]delivery|undelivered|never (?:arrived|delivered)|not delivered|(?:goods|order|parcel|package|item|shipment) (?:was |were )?not received|delivery (?:deadline|promis\w*|overdue)|promised delivery|empty (?:box|parcel|package)|(?:box|parcel|package) (?:was |arrived )?empty)\b|खाली (?:डिब्बा|डब्बा|खोका)|रिकाम[ाे] (?:खोक[ेा]|पाकीट|बॉक्स)", re.I)
COURSE = re.compile(r"\b(?:course|tuition|coaching|training program(?:me)?|classes)\b", re.I)
INTERRUPTED = re.compile(r"\b(?:clos(?:ed|ure)|shut down|cancel\w*|discontinued|suspended|stopped|refund|non.refundable|band ho gayi)\b", re.I)
PARCEL_CONTENTS = re.compile(r"\b(?:empty (?:box|parcel|package)|(?:box|parcel|package) (?:was |arrived )?empty|wrong item|delivered only|partial delivery|unboxing)\b|(?:पार्सल|पैकेट) खाली|खाली (?:डिब्बा|डब्बा|खोका)|रिकाम[ाे] (?:खोक[ेा]|पाकीट|बॉक्स)", re.I)
TRANSIT = re.compile(r"\b(?:stolen|lost|damaged) (?:during|in) transit\b|\b(?:dispatch date|proof of delivery|delivery acknowledgement)\b", re.I)


def order_dispute(text):
    return bool(PARCEL_CONTENTS.search(text) or TRANSIT.search(text) or DELIVERY.search(text) and (
        PURCHASE.search(text) or re.search(r"seller|retailer|invoice|parcel|order|delivery|empty box|खरेदी|ऑर्डर", text, re.I)))


def equipment_hire(text):
    return bool(re.search(r"\b(?:rent(?:ed|ing)|hir(?:ed|ing))\s+(?:an?\s+|the\s+)?(?:projector|equipment|bike|car|camera|vehicle|tools?|machine|bicycle)\b", text, re.I))


@dataclass(frozen=True)
class Matter:
    key: str
    category: str
    subtype: str
    title: str
    secondary: tuple[str, ...] = ()


def identify_matter(text: str) -> Matter:
    if COURSE.search(text) and INTERRUPTED.search(text):
        return Matter("consumer", "Consumer", "Interrupted education or training service", "Course fees and interrupted instruction")
    if order_dispute(text):
        return Matter("consumer", "Consumer", "Order fulfilment dispute", "Order delivery and refund dispute")
    if equipment_hire(text):
        return Matter("consumer", "Consumer", "Equipment hire dispute", "Hired equipment and charges")
    purchase = bool(PURCHASE.search(text) and PRODUCT.search(text))
    rental = bool(RENTAL.search(text) and DEPOSIT.search(text))
    warranty = bool(WARRANTY.search(text) or purchase and DEFECT.search(text))
    if rental and not (warranty and purchase):
        return Matter("rental", "Housing & property", "Rental deposit dispute", "Rental deposit and refund dispute")
    if warranty:
        match = PRODUCT.search(text)
        product = match[0].lower() if match else "product"
        overlap = ("Rental deposit",) if rental else ()
        if DEFECT.search(text):
            return Matter("warranty", "Consumer", "Defective product and warranty service",
                          f"Defective {product} and disputed warranty service" if WARRANTY.search(text)
                          else f"Defective {product} after purchase", overlap)
        return Matter("warranty", "Consumer", "Product warranty service", f"Warranty service for {product}", overlap)
    if RENTAL.search(text):
        return Matter("housing", "Housing & property", "Rental or housing concern", "Rental or housing concern")
    if re.search(r"\b(?:employer|employment|salary|wages?|dismissal|workplace)\b", text, re.I):
        return Matter("employment", "Employment", "Workplace or pay concern", "Workplace or pay concern")
    if re.search(r"\b(?:divorce|custody|spouse|spousal maintenance|child support)\b", text, re.I):
        return Matter("family", "Family", "Family matter", "Family matter")
    if re.search(r"\b(?:boundary dispute|title deed|land title|property possession|encroachment|partition of property)\b", text, re.I):
        return Matter("property", "Housing & property", "Property rights or possession", "Property rights or possession")
    if re.search(r"\b(?:loan recovery|unpaid loan|unpaid invoice|outstanding debt|money recovery|promissory note)\b", text, re.I):
        return Matter("financial", "Other", "Financial recovery dispute", "Reported financial recovery dispute")
    if re.search(r"\b(?:breach of contract|contractual|contract (?:for|between)|signed agreement|purchase order)\b", text, re.I):
        return Matter("contract", "Other", "Contractual dispute", "Contractual terms and performance")
    if re.search(r"\b(?:seller|consumer|bought|purchase|refund|order number|non.delivery)\b", text, re.I):
        return Matter("consumer", "Consumer", "Purchase or service dispute", "Purchase or service dispute")
    return Matter("other", "Other", "Issue to clarify", "Legal problem to clarify")


CONSUMER_QUESTIONS = (
    Question(key="invoice", text="Do you have the invoice or payment record showing what you bought and when?"),
    Question(key="warranty_terms", text="What does the written warranty cover, and what exclusions does it list?"),
    Question(key="diagnosis", text="What fault or damage did the service centre identify in writing?"),
    Question(key="decision", text="What written decision has the company given about repair, replacement or refund?"),
)

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from ...legal.sources import SOURCE_BY_KEY, Passage, checked_passage
from .types import Citation, Right


@dataclass(frozen=True)
class Topic:
    source: str
    section: str
    query: str
    anchor: str
    heading: str = ""
    meaning: str = ""
    conditions: str = ""


TOPICS = {
    "historical_deficiency": Topic("consumer-1986", "2", "deficiency fault imperfection shortcoming service contract consumer",
        r"deficiency[^\w]{0,8}means any fault", "Historical definition of deficiency",
        "Under the 1986 Act, deficiency concerns shortcomings in performance required by law or undertaken in relation to a service.",
        "Confirm which Act governs the transaction and proceeding before applying the definition."),
    "historical_forum": Topic("consumer-1986", "11", "jurisdiction District Forum institution value compensation cause of action",
        r"district forum shall have jurisdiction", "Historical District Forum jurisdiction",
        "The historical provision used its own territorial criteria and valuation measures.",
        "Check the version in force for the proceeding and any relevant transitional provision."),
    "historical_complaint": Topic("consumer-1986", "12", "manner complaint filed consumer recognized association district forum",
        r"complaint.{0,80}(?:may be filed|shall be accompanied)", "Historical complaint procedure",
        "The historical Act separately addressed filing and eligibility.",
        "Confirm the procedure that applied at the relevant time."),
    "historical_relief": Topic("consumer-1986", "14", "findings District Forum defects proved order replace refund remove defect",
        r"(?:to remove the defect|to replace the goods|to return to the complainant)", "Historical relief",
        "The historical Act tied remedies to the findings of the District Forum.",
        "Review the findings and the operative order in the specific decision."),
    "historical_limit": Topic("consumer-1986", "24A", "District Forum limitation complaint two years cause of action delay sufficient cause",
        r"within two years from the date on which the cause of action has arisen", "Historical limitation provision",
        "The historical Act measured the general period from accrual of the cause of action and provided for condonation under stated conditions.",
        "Verify accrual, applicable law and the facts bearing on any delay."),
    "defect": Topic("consumer-act", "2", "defect deficiency fault imperfection quality goods service customer",
                    r"\bdefect[^\w]{0,5}means any fault",
                    "Defects in goods", "The Act defines a defect by reference to problems with goods and their required, agreed, or represented quality or standards.",
                    "The device fault, purchase terms and what was represented need evidence. The definition does not decide whether the particular warranty applies."),
    "deficiency": Topic("consumer-act", "2", "deficiency means fault inadequacy performance service contract consumer",
                        r"\bdeficiency[^\w]{0,5}means any fault",
                        "Deficiency in service", "A shortcoming in a service may fall within the Act’s definition of deficiency.",
                        "Identify the service undertaken, its terms and the alleged shortcoming. An unresolved repair alone does not establish liability."),
    "territory": Topic("consumer-act", "34", "complaint jurisdiction complainant resides personally works cause action district commission",
                       r"complainant resides or personally works for gain",
                       "Territorial jurisdiction", "The Act lists several territorial grounds for a District Commission complaint, including where the cause of action arose or where the complainant resides or personally works for gain.",
                       "Check the recorded addresses, where the dispute arose, the relevant Commission tier and any other statutory conditions."),
    "complaint": Topic("consumer-act", "35", "manner complaint filed electronically consumer fee District Commission section",
                       r"may be filed electronically",
                       "Making a complaint", "Eligible complainants can file a consumer complaint. Section 35 provides for electronic filing and a fee as prescribed.",
                       "Confirm eligibility, the proper Commission, the current process, and which documents it requires."),
    "mediation": Topic("consumer-act", "37", "consumer commission mediation parties agree settlement consent writing",
                       r"agree for settlement by mediation",
                       "Commission referral to mediation", "A Commission may refer a suitable matter to mediation when the parties give the required consent.",
                       "Referral depends on the Commission and the applicable rules. It is distinct from a voluntary request to the seller or helpline."),
    "repair": Topic("consumer-act", "39", "remove defect goods replace return price District Commission findings consumer",
                    r"to remove the defect",
                    "Orders for defective goods", "Where the Commission makes the necessary findings, section 39 provides for orders that can address a defect in goods.",
                    "Available relief depends on the findings and facts. A warranty request is a separate step you may take directly."),
    "refund": Topic("consumer-act", "39", "to return to the complainant price charges paid replacement goods",
                    r"return to the complainant the price"),
    "replacement": Topic("consumer-act", "39", "replace goods new goods similar description free from any defect",
                         r"replace the goods with new goods"),
    "compensation": Topic("consumer-act", "39", "compensation consumer loss injury negligence opposite party award loss",
                          r"compensation to the consumer for any loss or injury"),
    "expenses": Topic("consumer-act", "39", "adequate costs parties consumer commission order findings",
                      r"provide for adequate costs to parties"),
    "limit": Topic("consumer-act", "69", "limitation two years cause of action delay sufficient cause",
                   r"within two years from the date on which the cause of action has arisen",
                   "Limitation for a consumer complaint", "Section 69 generally requires filing within two years of the cause of action. A Commission may consider a later filing for sufficient cause and must record reasons for excusing delay.",
                   "The case record does not establish when the legal period began. Check that date promptly. Do not rely on an informal complaint to preserve a filing deadline."),
    "district": Topic("consumer-jurisdiction", "3", "District Commission consideration paid does not exceed fifty lakh rupees", r"paid as consideration does not exceed"),
    "state": Topic("consumer-jurisdiction", "4", "State Commission consideration exceeds fifty lakh not exceed two crore", r"paid as consideration exceeds"),
    "national": Topic("consumer-jurisdiction", "5", "National Commission paid consideration exceeds two crore rupees", r"paid as consideration,? exceeds"),
    "fees": Topic("consumer-fees", "7(2)", "Rupees lakh crore fee table Upto Above consideration Nil",
                  r"Upto Rupees Five Lakh\s+Nil|Above Rupees Four Crore"),
    "portal": Topic("consumer-filing", "filing", "File New Case choose Consumer Complaint list case types dashboard",
                    r"File New Case"),
    "portal_documents": Topic("consumer-filing", "filing", "Upload required documents index proforma synopsis memo affidavit annexures",
                              r"Upload the required documents"),
    "commission": Topic("consumer-unit", "commission", "Consumer Commissions e-jagriti three tier adjudication government",
                        r"Commission"),
    "nch_role": Topic("nch", "role", "National Consumer Helpline pre litigation grievance alternative dispute mechanism",
                      r"pre.litigation"),
    "nch_contact": Topic("nch", "contact", "National Consumer Helpline toll free 1915 grievance contact telephone",
                         r"\b1915\b"),
    "nch_submit": Topic("nch", "submission", "one time registration grievance attaching documents fill login portal",
                        r"registration|attaching"),
    "aid": Topic("nalsa", "application", "legal aid application eligibility legal services institution apply online 15100",
                 r"apply online|making an application|approach"),
    "emergency": Topic("emergency", "contact", "Emergency Response Support System single national number 112",
                       r"\b112\b"),
    "rent_receipt": Topic("mh-rent", "31", "landlord receipt amounts received tenant premises written receipt",
                          r"written receipt",
                          "Receipt for payment", "Where this Act applies, section 31 addresses receipts for amounts a landlord receives in respect of the premises.",
                          "Check whether the payment and tenancy fall under the Act. A receipt can identify what the payment was for."),
    "rent_agreement": Topic("mh-rent", "55", "tenancy leave licence agreement writing registered landlord tenant",
                            r"in writing.{0,100}registered",
                            "Written and registered agreement", "Section 55 addresses written and registered letting and leave-and-license agreements where the Act applies.",
                            "Read the actual agreement and registration record. The provision does not set a refund amount or a universal deposit deadline."),
    "rent_forum": Topic("mh-rent", "33", "Small Causes Court jurisdiction landlord tenant rent possession civil judge jurisdiction section",
                        r"Court of Small Causes",
                        "Forum for covered rental matters", "Section 33 identifies courts for certain matters under the Maharashtra Rent Control Act and distinguishes different local areas.",
                        "Whether a deposit-only claim falls within this provision or should proceed elsewhere depends on the agreement, relief, parties and territorial facts."),
    "contract": Topic("contract", "73", "compensation loss damage caused breach contract naturally arose",
                      r"when a contract has been broken",
                      "Loss caused by breach of contract", "Section 73 addresses compensation for loss that follows from a breach in the circumstances described by the Act.",
                      "A relevant agreement, breach, loss and causal connection would need review. A disputed deposit does not establish a separate damages claim."),
    "contract_court": Topic("contract-court", "73", "compensation loss damage caused breach contract naturally arose",
                      r"when a contract has been broken",
                      "Loss caused by breach of contract", "Section 73 addresses compensation for loss that follows from a breach in the circumstances described by the Act.",
                      "A relevant agreement, breach, loss and causal connection would need review. A disputed deposit does not establish a separate damages claim."),
}

CONSUMER_TOPICS = ("defect", "deficiency", "territory", "complaint", "mediation", "repair", "refund", "replacement",
                   "compensation", "expenses", "limit", "district", "state", "national", "fees", "portal", "portal_documents",
                   "commission", "nch_role", "nch_contact", "nch_submit")
RENTAL_TOPICS = ("rent_receipt", "rent_agreement", "rent_forum", "contract", "contract_court")


def citation(passage: Passage, anchor: str) -> Citation:
    published = SOURCE_BY_KEY[passage.source_key]
    text = " ".join(passage.text.split())
    match = re.search(anchor, text, re.I)
    begin = max(0, match.start() - 18) if match else 0
    next_space = text.find(" ", begin) if begin else -1
    if 0 <= next_space < match.start():
        begin = next_space + 1
    excerpt = " ".join(text[begin:].split()[:20])
    link = str(passage.pdf_url) + f"#page={passage.page}" if passage.page else str(passage.source_url)
    return Citation(id=passage.id, title=passage.act, section=passage.section, publisher=passage.publisher or published.publisher,
                    jurisdiction=passage.jurisdiction, version=passage.version, effective_on=passage.effective_on,
                    retrieved_on=passage.retrieved_on, link=link, page=passage.page, kind=passage.kind, excerpt=excerpt)


def legal_material(retrieval, kind: str, maharashtra: bool) -> dict[str, list[Passage]]:
    keys = (CONSUMER_TOPICS if kind == "consumer" else RENTAL_TOPICS if kind == "rental" and maharashtra
            else ("contract", "contract_court") if kind == "rental" else ())
    return topic_material(retrieval, (*keys, "aid", "emergency"))


def topic_material(retrieval, keys) -> dict[str, list[Passage]]:
    matches = {}
    for key in dict.fromkeys(keys):
        if key == "contract_court" and "contract" in matches:
            continue
        topic = TOPICS[key]
        try:
            result = retrieval.search(topic.query, source_keys=(topic.source,), sections=(topic.section,))
        except (OSError, RuntimeError, ValueError, TypeError, AttributeError):
            continue
        def supports(item):
            return (item.source_key == topic.source and item.section == topic.section and checked_passage(item)
                    and item.checksum and item.retrieved_on and (not item.effective_on or item.effective_on <= date.today())
                    and re.search(topic.anchor, " ".join(item.text.split()), re.I))

        passages = [item for item in result.passages if supports(item)]
        if not passages and getattr(result, "version", "") and hasattr(retrieval, "scoped_passages"):
            passages = [item for item in retrieval.scoped_passages(topic.source, topic.section) if supports(item)]
        if passages:
            matches[key] = passages
    return matches


def references(material: dict, *keys: str) -> list[Citation]:
    selected = {}
    for key in keys:
        if material.get(key):
            item = material[key][0]
            selected[item.id] = citation(item, TOPICS[key].anchor)
    return list(selected.values())


def rights_for(material: dict, profile, contested: bool) -> list[Right]:
    routes = {
        "defect": f"Use this definition to assess the reported problem with {profile.subject}. The cause still needs evidence.",
        "deficiency": ("The uploaded service records can help explain how the service centre handled the reported problem." if profile.has("job")
                       else "Obtain service records to establish how the reported inspection or repair was handled."),
        "territory": (f"Check whether the reported location in {profile.location} or the parties’ locations establish jurisdiction." if profile.location
                      else "Confirm where the parties are based and where the transaction or disputed events happened."),
        "complaint": "This may be relevant if you decide to bring a formal consumer complaint.",
        "mediation": "A negotiated resolution may remain possible if both sides are willing.",
        "repair": "One or more remedies may be considered if the Commission finds a defect or other relevant ground.",
        "limit": "Identify the relevant date before you decide when to file.",
        "rent_receipt": "Compare the receipt, any transfer record and the reported deposit.",
        "rent_agreement": ("Compare the uploaded agreement’s refund conditions with both accounts of handover." if profile.handover_disputed
                           else "Check the recorded deposit, handover and refund conditions in your agreement."),
        "rent_forum": "A local legal adviser can check the forum using your agreement and the specific relief.",
        "contract": "This may matter if you claim a separate loss caused by a breach of the agreement.",
        "contract_court": "This may matter if you claim a separate loss caused by a breach of the agreement.",
    }
    return [Right(heading=topic.heading, meaning=topic.meaning, relevance=routes[key], conditions=topic.conditions,
                  applicability="unconfirmed" if key in {"territory", "limit", "rent_forum", "contract", "contract_court"} or
                    (key == "repair" and contested) else "potential", sources=references(material, key))
            for key, topic in TOPICS.items() if key in material and topic.heading and key in routes]


WORDS = {"one": 1, "two": 2, "four": 4, "five": 5, "six": 6, "eight": 8, "ten": 10, "twenty": 20, "fifty": 50}
UNITS = {"lakh": 100_000, "crore": 10_000_000}
BAND = r"(one|two|four|five|six|eight|ten|twenty|fifty)\s+(lakh|crore)"
FEE_ROW = re.compile(r"\((\d+)\)\s+(Upto\s+Rupees|Above\s+Rupees)\s+" + BAND +
                     r"(?:\s+and upto Rupees\s+" + BAND + r")?\s+(Nil|Rs\.?\s*[\d,]+)", re.I)


def value_of(number, unit) -> int:
    return WORDS[number.lower()] * UNITS[unit.lower()]


def commission_thresholds(material: dict) -> tuple[int, int] | None:
    if not all(material.get(key) for key in ("district", "state", "national")):
        return None
    district = re.search(r"does not exceed\s+" + BAND, material["district"][0].text, re.I)
    national = re.search(r"consideration,?\s+exceeds\s+" + BAND, material["national"][0].text, re.I)
    state_bounds = list(re.finditer(BAND, material["state"][0].text, re.I))
    if not district or not national or len(state_bounds) != 2:
        return None
    lower, upper = value_of(*district.groups()), value_of(*national.groups())
    if [value_of(*item.groups()) for item in state_bounds] != [lower, upper] or lower >= upper:
        return None
    return lower, upper


def commission_band(material: dict, amount: Decimal | None) -> str:
    thresholds = commission_thresholds(material) if amount is not None else None
    if not thresholds:
        return ""
    lower, upper = thresholds
    return "District Consumer Commission" if amount <= lower else "State Consumer Commission" if amount <= upper else "National Consumer Commission"


def complaint_fee(material: dict, amount: Decimal | None) -> tuple[str, list[Citation]]:
    if amount is None:
        return "", []
    pages = material.get("fees", [])
    rows = {}
    for passage in pages:
        for matched in FEE_ROW.finditer(" ".join(passage.text.split())):
            index, prefix, lower, unit, upper, upper_unit, fee = matched.groups()
            initial = prefix.lower().startswith("upto")
            start = 0 if initial else value_of(lower, unit)
            end = value_of(lower, unit) if initial else value_of(upper, upper_unit) if upper else None
            rows[int(index)] = (start, end, fee, passage)
    if sorted(rows) != list(range(1, 12)):
        return "", []
    expected = 0
    verified = None
    for index in sorted(rows):
        start, end, fee, passage = rows[index]
        if start != expected or (end is None and index != 11) or (end is not None and end <= start):
            return "", []
        if amount > start and (end is None or amount <= end):
            verified = ("Nil" if fee.lower() == "nil" else "₹" + re.sub(r"\D", "", fee), passage)
        expected = end
    if not verified:
        return "", []
    fee, passage = verified
    return f"{fee} under the verified schedule for this amount paid, subject to confirmation by the filing registry.", [
        citation(passage, TOPICS["fees"].anchor)]

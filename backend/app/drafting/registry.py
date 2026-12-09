from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Template:
    name: str
    purpose: str
    when: str
    fields: tuple[str, ...]
    categories: tuple[str, ...]
    authority: str
    sections: tuple[str, ...]
    official_topic: str = ""
    jurisdiction: str = "Case-specific"
    version: int = 1
    formatting: str = "Professional A4 specimen. Confirm any registry requirements before filing."
    review: str = "Review the facts, recipient and supporting material before use."


CONSUMER = ("consumer",)
RENTAL = ("rental",)
ALL = ("consumer", "rental", "other")
LETTER = ("recipient", "sender", "contact")
REQUEST = ("Request", "Supporting records", "Signature")
FORMAL = ("complainant_name", "complainant_address", "contact", "opposite_parties", "forum", "cause_date", "relief")
REGISTRY = {
    "technical": Template("Request for technical diagnostic findings", "Obtain inspection results and warranty reasons.",
                          "When diagnostic evidence is outstanding.", LETTER, CONSUMER, "Warranty provider or service centre", REQUEST),
    "technical_follow_up": Template("Follow-up on technical diagnostic findings", "Follow up on a diagnostic request already made.",
                                    "When an earlier request remains unanswered.", LETTER, CONSUMER, "Warranty provider or service centre", REQUEST),
    "complaint_email": Template("Complaint email", "Prepare a concise email asking the business to address the warranty problem.",
                               "When you need a written response from the business.", LETTER + ("language",), CONSUMER, "Seller or warranty provider", ("Email", "Supporting records")),
    "reconsideration": Template("Request for warranty reconsideration", "Ask the provider to consider the new technical evidence.",
                                "After receiving an inspection report while the dispute remains open.", LETTER, CONSUMER, "Warranty provider", REQUEST),
    "complaint": Template("Formal warranty complaint or demand", "State the complaint and selected remedy in writing.",
                          "When the provider has not resolved the reported problem.", LETTER, CONSUMER, "Seller or warranty provider", REQUEST),
    "grievance": Template("Consumer grievance description", "Summarize the dispute for pre-litigation assistance.",
                          "If direct communication leaves the issue unresolved.", ("sender", "contact", "recipient"), CONSUMER,
                          "National Consumer Helpline", ("Request", "Supporting records"), "helpline", "India"),
    "commission": Template("Consumer Commission complaint", "Prepare a detailed complaint for professional review.",
                           "If the dispute remains open and the correct Commission is confirmed.", FORMAL, CONSUMER,
                           "Appropriate Consumer Disputes Redressal Commission",
                           ("Forum and parties", "1. Particulars of the complainant", "2. Particulars of the opposite parties",
                            "3. Detailed facts of the case", "4. Chronology of events", "5. Relevant grounds of complaint",
                            "6. Cause of action", "7. Territorial jurisdiction", "8. Pecuniary jurisdiction", "9. Limitation",
                            "10. Valuation and requested relief", "11. Prayer for relief", "12. Verification",
                            "13. Supporting documents and annexures"), "commission", "India",
                           review="Confirm the forum, deadline, parties, verification and applicable filing documents with the registry or an adviser."),
    "affidavit": Template("Affidavit preparation worksheet", "Organize facts and questions for an affidavit if the registry requires one.",
                          "After confirming applicable affidavit requirements.", (), CONSUMER, "Appropriate Consumer Commission",
                          ("Facts to verify", "Items to confirm"), "commission", "India",
                          review="Obtain the applicable form and complete verification and any swearing or notarization independently."),
    "annexures": Template("List of documents and annexures", "List the evidence actually selected from this case.",
                          "When assembling supporting records.", (), ALL, "Case preparation", ("Supporting records",)),
    "chronology": Template("Chronology of events", "Review dated events and source disagreements.",
                           "When preparing a complaint or discussing the case.", (), ALL, "Case preparation", ("Chronology",)),
    "index": Template("Index of supporting documents", "Create a working index for the final packet.",
                      "Once the complete packet can be paginated.", (), ALL, "Case preparation", ("Supporting records", "Final packet pagination")),
    "inspection": Template("Request for independent technical inspection", "Ask an independent technician to document the problem.",
                           "If the cause is disputed and an independent assessment may help.", LETTER, CONSUMER, "Independent technician", REQUEST),
    "refund_request": Template("Security deposit refund request", "Ask for the retained deposit and a written response.",
                               "If all or part of the deposit remains unresolved.", LETTER, RENTAL, "Landlord or property manager", REQUEST),
    "deductions": Template("Request for itemized deductions", "Ask for the calculation and the rental term relied on.",
                           "When the reason or amount withheld remains unclear.", LETTER, RENTAL, "Landlord or property manager", REQUEST),
    "repair_evidence": Template("Request for repair invoices and supporting evidence", "Ask for records supporting claimed damage or repairs.",
                                 "When deductions concern repair, cleaning or condition allegations.", LETTER, RENTAL, "Landlord or property manager", REQUEST),
    "demand": Template("Formal deposit demand", "Prepare a reviewed written demand for the outstanding rental issue.",
                       "After reviewing agreement terms, handover and payment records.", LETTER, RENTAL, "Landlord or property manager", REQUEST),
    "rental_review": Template("Rental forum and filing review brief", "Organize records for legal review of the proper route.",
                              "When the dispute is unresolved and a formal route needs confirmation.", (), RENTAL, "Legal adviser",
                              ("Facts to verify", "Chronology", "Items to confirm"), "rental-forum", "Maharashtra when applicable"),
    "settlement": Template("Settlement proposal", "Record an offer and proposed payment or performance terms.",
                           "If both parties are willing to consider a written settlement.", LETTER + ("terms",), ALL, "Other party", REQUEST),
    "written_request": Template("Written request for a response", "Ask the other party for its position in writing.",
                                "When you can identify the recipient and outcome.", LETTER + ("relief",), ALL, "Other party", REQUEST),
    "report": Template("Case Preparation Report", "Organize the case for personal preparation or selective sharing.",
                       "Whenever you need a reviewable snapshot of the case.", (), ALL, "Personal preparation", ()),
}

FIELDS = {
    "recipient": "Name and contact of the intended recipient", "sender": "Name for the signature",
    "contact": "Contact details to include", "complainant_name": "Complainant’s full legal name",
    "complainant_address": "Complainant’s full postal address and PIN code", "opposite_parties": "Confirmed opposite parties, roles and full addresses",
    "forum": "Confirmed Commission and location", "cause_date": "Cause-of-action date and basis for review",
    "relief": "Requested outcome", "terms": "Proposed terms, timing and conditions",
    "language": "Email language",
}
GENERAL = "General professional template"
GROUNDED = "Procedurally grounded template"


def professional(name, purpose, fields, sections, *, categories=ALL, authority="Case-specific", topic=""):
    return Template(name, purpose, purpose, fields, categories, authority, sections, topic,
                    jurisdiction="India" if topic else "Case-specific")


PROFESSIONAL_LETTER_FIELDS = ("advocate", "client", "recipient", "subject", "facts", "position", "relief", "response_days")
PROFESSIONAL_LETTER_SECTIONS = ("Parties and instructions", "Material facts", "Chronology", "Legal and contractual position",
                                "Request and response period", "Further action and signature", "Supporting documents")
PROFESSIONAL_REPORT = ("Instructions and objective", "Material facts and assumptions", "Chronology", "Evidence and competing positions",
                       "Applicable law and research", "Assessment and next steps", "Supporting documents")
ADVOCATE_REGISTRY = {
    "notice": professional("Legal notice", "Record a position and request a response.", PROFESSIONAL_LETTER_FIELDS, PROFESSIONAL_LETTER_SECTIONS),
    "demand_notice": professional("Demand notice", "State the demand supported by the instructions and records.", PROFESSIONAL_LETTER_FIELDS, PROFESSIONAL_LETTER_SECTIONS),
    "reply": professional("Reply to legal notice", "Respond to an identified notice and its allegations.", PROFESSIONAL_LETTER_FIELDS + ("reference",),
                          ("Parties and instructions", "Notice under reply", *PROFESSIONAL_LETTER_SECTIONS[1:])),
    "settlement": professional("Settlement proposal", "Record terms for discussion subject to confirmation.",
                               ("advocate", "client", "recipient", "facts", "terms", "response_days"), PROFESSIONAL_LETTER_SECTIONS),
    "representation": professional("Representation letter", "Present the client’s position to the relevant recipient.",
                                   PROFESSIONAL_LETTER_FIELDS, PROFESSIONAL_LETTER_SECTIONS),
    "document_request": professional("Request for documents or clarification", "Identify missing records and request copies.",
                                      PROFESSIONAL_LETTER_FIELDS, PROFESSIONAL_LETTER_SECTIONS),
    "consumer_complaint": professional("Consumer Commission complaint", REGISTRY["commission"].purpose,
        REGISTRY["commission"].fields + ("facts", "jurisdiction", "limitation", "valuation", "advocate"),
        REGISTRY["commission"].sections, categories=CONSUMER, authority=REGISTRY["commission"].authority, topic="commission"),
    "grievance": professional("Consumer grievance submission", REGISTRY["grievance"].purpose,
        ("client", "recipient", "contact", "facts", "relief"), ("Parties and instructions", "Material facts",
        "Request and response period", "Supporting documents"), categories=CONSUMER, authority=REGISTRY["grievance"].authority, topic="helpline"),
    "affidavit": professional("Supporting affidavit specimen", "Prepare statements for verification and applicable attestation.",
        ("forum", "reference", "client", "contact", "facts", "verification"),
        ("Forum and reference", "Deponent", "Statements to verify", "Verification", "Supporting documents"), topic="commission"),
    "case_brief": professional("Case brief", "Summarize the record and material issues.", ("subject", "facts", "objective"), PROFESSIONAL_REPORT),
    "judgment_brief": professional("Judgment brief", "Separate the deciding court’s reasons, submissions and disposition.",
                                  ("subject", "objective"), ("Instructions and objective", "Uploaded judgment", "Applicable law and research",
                                  "Assessment and next steps", "Supporting documents")),
    "legal_opinion": professional("Legal opinion for review", "Prepare a reasoned draft for the advocate’s own review.",
                                 ("client", "objective", "facts", "position"), PROFESSIONAL_REPORT + ("Assumptions and reservations",)),
    "research_memo": professional("Legal research memorandum", "Record the question, authorities and scope of research.",
                                 ("objective", "facts"), PROFESSIONAL_REPORT),
    "analysis_report": professional("Evidence analysis report", "Document the evidence basis, discrepancies and gaps.",
                                    ("objective", "facts"), PROFESSIONAL_REPORT),
    "argument_summary": professional("Argument summary", "Organize propositions, opposing positions and limits.",
                                      ("objective", "position"), ("Instructions and objective", "Evidence and competing positions",
                                      "Applicable law and research", "Assessment and next steps")),
    "client_report": professional("Client consultation report", "Record instructions, open questions and next actions.",
                                  ("client", "objective", "facts"), PROFESSIONAL_REPORT),
    "chronology": professional("Chronology of events", "Record dates, disagreements and their sources.", ("facts",), ("Chronology", "Supporting documents")),
    "document_list": professional("List of documents", "List selected supporting documents.", (), ("Supporting documents",)),
    "annexure_index": professional("Annexure index", "Index selected records for final packet pagination.", (), ("Supporting documents", "Final packet pagination")),
    "fact_statement": professional("Statement of relevant facts", "Separate reported facts and source references.", ("facts",), ("Material facts", "Supporting documents")),
    "financial_statement": professional("Financial claim statement", "Set out transaction amounts, deductions and the basis of the sum sought.",
                                        ("facts", "valuation", "relief"), ("Material facts", "Valuation and requested relief", "Supporting documents")),
}

ADVOCATE_FIELDS = FIELDS | {
    "advocate": "Advocate name, office and contact", "client": "Client or deponent details", "subject": "Subject",
    "facts": "Material facts and dated events", "position": "Legal position or agreed terms", "response_days": "Requested response period in days",
    "reference": "Notice or proceeding reference", "jurisdiction": "Territorial and pecuniary basis", "limitation": "Limitation and any delay",
    "valuation": "Consideration, amount claimed and calculation", "verification": "Place, date and capacity for verification",
    "objective": "Instructions or research question",
    "recipient_address": "Recipient’s postal address and PIN code", "sender_address": "Sender’s address for correspondence",
    "location": "Transaction or property location", "filing_date": "Proposed filing date (YYYY-MM-DD)",
    "basis_of_knowledge": "Paragraphs based on personal knowledge and on records", "payment_instructions": "Payment instructions, if authorized",
    "response": "Admissions, denials and response to the original notice", "authority_details": "Recipient authority and office",
}


# Old saved revisions keep their original section identifiers and generation rules.
LEGACY_ADVOCATE_REGISTRY = ADVOCATE_REGISTRY.copy()
STRUCTURES = {
    "notice": (("Notice particulars", "Material facts", "Chronology", "Obligation and alleged breach", "Formal demand", "Reservation and unsigned signature", "Supporting documents"),
               ("recipient_address", "sender_address", "location")),
    "demand_notice": (("Notice particulars", "Origin of obligation", "Payment and balance", "Demand and payment arrangements", "Reservation and unsigned signature", "Supporting documents"),
                      ("recipient_address", "valuation", "payment_instructions", "location")),
    "reply": (("Notice particulars", "Notice under reply", "Preliminary position", "Response to allegations", "Response to the demand", "Reservation and unsigned signature", "Supporting documents"),
              ("recipient_address", "response")),
    "settlement": (("Parties and proposal", "Background to settlement", "Proposed settlement terms", "Implementation and acceptance", "Supporting documents"), ("subject",)),
    "representation": (("Notice particulars", "Grievance and relevant background", "Administrative action requested", "Contact and unsigned signature", "Supporting documents"), ("recipient_address", "authority_details")),
    "document_request": (("Notice particulars", "Records requested and purpose", "Reply method and timing", "Supporting documents"), ("recipient_address", "contact")),
    "consumer_complaint": (REGISTRY["commission"].sections, ("location", "filing_date")),
    "grievance": (("Consumer and business", "Transaction and grievance", "Previous resolution efforts", "Outcome sought", "Supporting documents"), ("valuation",)),
    "affidavit": (("Forum and reference", "Deponent", "Statements to verify", "Basis of knowledge", "Verification", "Unsigned attestation", "Supporting documents"), ("basis_of_knowledge",)),
    "case_brief": (("Case identification and objective", "Executive assessment", "Material facts", "Chronology", "Legal issues and posture", "Investigation priorities", "Supporting documents"), ()),
    "judgment_brief": (("Court and case identification", "Material background", "Procedural history and earlier awards", "Questions and party submissions", "Legislation and reasoning", "Final operative result", "Professional relevance", "Supporting documents"), ()),
    "legal_opinion": (("Instructions and questions", "Material facts and assumptions", "Applicable law and research", "Analysis and alternatives", "Conditional conclusions", "Assumptions and reservations", "Supporting documents"), ()),
    "research_memo": (("Research objective", "Short answer", "Material facts and assumptions", "Applicable law and research", "Analysis and alternatives", "Conditional conclusions", "Supporting documents"), ()),
    "argument_summary": (("Issue and proposed position", "Supporting propositions", "Applicable law and research", "Potential opposing arguments", "Remaining weaknesses"), ()),
    "client_report": (("Consultation scope", "Client's reported concern", "Documents reviewed", "Preliminary legal information", "Options and action plan"), ()),
    "chronology": (("Chronology", "Supporting documents"), ()),
    "document_list": (("Document inventory",), ()),
    "annexure_index": (("Annexure index", "Final packet pagination"), ()),
    "fact_statement": (("Material statements by source", "Supporting documents"), ()),
    "financial_statement": (("Transaction and basis of claim", "Financial calculation", "Amounts requested", "Supporting documents"), ()),
}
for _key, (_sections, _fields) in STRUCTURES.items():
    _old = ADVOCATE_REGISTRY[_key]
    ADVOCATE_REGISTRY[_key] = replace(_old, sections=_sections, fields=_old.fields + _fields, version=2)

TEMPLATE_GROUPS = {
    "Notices and correspondence": ("notice", "demand_notice", "reply", "settlement", "representation", "document_request"),
    "Complaints and grievance submissions": ("consumer_complaint", "grievance"),
    "Affidavits and factual statements": ("affidavit", "fact_statement"),
    "Legal research and opinions": ("judgment_brief", "legal_opinion", "research_memo", "argument_summary"),
    "Case and evidence reports": ("case_brief", "analysis_report", "client_report"),
    "Chronology and schedules": ("chronology", "document_list", "annexure_index", "financial_statement"),
}
TEMPLATE_CATEGORY = {key: group for group, members in TEMPLATE_GROUPS.items() for key in members}

CONSUMER_FORMAT_REVIEW = (
    "The National Commission proforma concerns original National Commission complaints. Confirm the selected Commission and filing method before using a proforma. "
    "The online workflow lists a notarized affidavit. Maharashtra publishes separate preparation guidance and a historical section 12 specimen. "
    "Confirm local verification, attestation, page formatting, annexure order and whether counsel documents apply."
)
TEMPLATE_RESEARCH = {
    "consumer_complaint": {"basis": "Consumer Protection Act, 2019, sections 34, 35, 39 and 69 and the 2021 jurisdiction rules",
        "verified_on": "2026-12-08", "signature": "Confirm the appropriate signatories, verification and any sworn affidavit with the registry.",
        "conditional": ["Counsel authorization where represented", "Application for condonation if applicable", "Attestation and filing fee for the selected forum"],
        "accompanying": ["Index", "Applicable proforma", "Synopsis and dates", "Memo of parties", "Supporting affidavit", "Selected annexures"],
        "format_review": CONSUMER_FORMAT_REVIEW,
        "format_sources": [{"title": "Official e-Jagriti upload guide", "url": "https://e-jagriti.gov.in/static/media/CC_Filing.34e0fc5dd03b1d864cab.pdf#page=10", "version": "March 2025 guide, document upload stage"},
            {"title": "Maharashtra State Commission paper guidance", "url": "https://grahak.maharashtra.gov.in/en/grievance-redressal-2/", "version": "State preparation guidance"}]},
    "affidavit": {"basis": "Factual affidavit specimen. Follow current forum and filing-method requirements.", "verified_on": "2026-12-08",
        "signature": "Deponent and attesting officer must complete applicable formalities independently.",
        "conditional": ["Proceeding identification", "Basis of knowledge for each paragraph", "Local attestation requirement"],
        "accompanying": [], "format_review": "Unsigned specimen. Confirm the applicable form, oath and attestation.",
        "format_sources": [{"title": "Official online filing guide", "url": "https://e-jagriti.gov.in/static/media/CC_Filing.34e0fc5dd03b1d864cab.pdf#page=10", "version": "March 2025 guide, document upload stage"}]},
    "grievance": {"basis": "National Consumer Helpline pre-litigation guidance", "verified_on": "2026-12-08",
        "signature": "Enter the contact details requested by the selected grievance service.", "conditional": ["Business contact information"],
        "accompanying": ["Selected invoice and written exchanges where available"], "format_review": "Informal grievance specimen.",
        "format_sources": [{"title": "National Consumer Helpline", "url": "https://www.consumerhelpline.gov.in/public/about", "version": "Current portal guidance"}]},
}

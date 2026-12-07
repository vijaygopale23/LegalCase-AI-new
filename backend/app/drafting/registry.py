from dataclasses import dataclass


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
}

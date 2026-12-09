# LegalCase-AI drafting template audit

Official sources checked on 8 December 2026. Classification B identifies a procedure-based specimen, C a professional template, and D a specimen that needs confirmation for the selected filing authority and method. The application links to external prescribed material where applicable. It does not label any generated template as an official prescribed form.

## Filing sources

| Authority | Applicable scope and verification |
| --- | --- |
| Department of Consumer Affairs, Consumer Protection Act, 2019 | Sections 34 and 35 cover territorial bases and filing. Section 39 governs conditional remedies. Section 69 generally runs from accrual of the cause of action and allows a delay to be considered for sufficient cause with recorded reasons. Review the actual trigger and applicable legislation. [Act](https://consumeraffairs.gov.in/public/upload/files/CP%20Act%202019_1732700731.pdf) |
| Department of Consumer Affairs, jurisdiction rules, 2021 | Original complaints use the value paid as consideration. The District band is up to ₹50 lakh, the State band extends above ₹50 lakh through ₹2 crore, and the National band starts above ₹2 crore. The rules do not establish territorial jurisdiction. [Rules](https://consumeraffairs.gov.in/public/upload/files/232278_1732705181.pdf) |
| e-Jagriti and National Commission | The National Commission instructions and proforma are for original complaints before that Commission. The indexed material uses running page numbers beginning at 1. The upload guide shows the index, proforma, synopsis, memo of parties, affidavit and Vakalatnama upload fields. It describes a notarized affidavit at that step. A counsel upload field does not settle what a self-represented filer must provide. [National Commission guidance](https://e-jagriti.gov.in/help-docs/cc) · [Online complaint upload guide](https://e-jagriti.gov.in/static/media/CC_Filing.34e0fc5dd03b1d864cab.pdf#page=10) |
| Maharashtra State Consumer Commission | The state guidance discusses paper preparation, signatures and affidavit requirements separately. Its Marathi complaint specimen refers to the older Section 12 and was excluded from current form suggestions. The state’s current online filing page directs readers to e-Jagriti. Confirm the appropriate registry’s current proforma, signing, attestation, paper and electronic upload requirements. The generated worksheet leaves those decisions open. [State guidance](https://grahak.maharashtra.gov.in/en/grievance-redressal-2/) · [Historical complaint specimen](https://grahak.maharashtra.gov.in/en/document/complaint-form/) · [Online filing](https://grahak.maharashtra.gov.in/en/online-e-filling/) |
| National Consumer Helpline | The grievance template prepares the narrative, transactions and desired outcome for pre-litigation assistance. Use the official service’s fields and submission process. [Helpline](https://www.consumerhelpline.gov.in/public/about) |
| Supreme Court of India and India Code | Court-published forms and rules are specific to Supreme Court practice. The judgment brief uses the registered original judgment, retains page and paragraph locators, and leaves subsequent treatment for professional research. [Forms](https://www.sci.gov.in/forms/) · [Rules](https://www.sci.gov.in/supreme-court-rules/) · [Yash Raj Films judgment](https://api.sci.gov.in/supremecourt/2021/21136/21136_2021_4_1501_52425_Judgement_22-Apr-2024.pdf) · [India Code](https://indiacode.gov.in) |

## Advocate templates

The old letter outline used parties, facts, chronology, legal position, request, signature and records. The old report outline used instructions, facts, chronology, evidence, law, next steps and records. Version 1 drafts retain their original outline and section identifiers. The template registry stores the actual fields and headings. The table describes each purpose and the preparation changes. [Registry](../backend/app/drafting/registry.py)

| Template | Earlier shape | Phase 5 shape and field review | Class |
| --- | --- | --- | --- |
| Legal notice | Letter | Service particulars, material facts, chronology, alleged breach, formal demand, unsigned signature, records. Review addresses, authority, date of issue and response period. | C |
| Demand notice | Letter | Origin of obligation, payment and balance, demand and payment arrangements, unsigned signature and records. Check the balance and agreed payment details. | C |
| Reply to legal notice | Letter with reference | Notice reference, preliminary position, allegations answered, response to demand and unsigned signature. Confirm the original notice and paragraph-level instructions. | C |
| Settlement proposal | Letter | Parties, background, terms, implementation, acceptance and records. Confirm timing, responsibilities and acceptance independently. | C |
| Representation letter | Letter | Service particulars, background, administrative action and capacity of the recipient, contact and unsigned signature. Confirm the recipient’s powers. | C |
| Request for documents | Letter | Record list, purpose, reply method and timing. Confirm the records, period and reference. | C |
| Consumer Commission complaint | Thirteen complaint sections | Retains the form-specific outline and adds typed consideration and remedies, dated causes, verified conditional grounds, separate verification, and working filing components. Confirm parties, service addresses, territory, trigger, filing method and signatures. | B when verified |
| Consumer grievance | Parties, facts, request, records | Consumer and business, transaction, earlier efforts, requested outcome and records. Check contact and the selected Helpline workflow. | B when verified |
| Supporting affidavit | Forum, deponent, statements, verification, records | Adds the basis of knowledge and separate unsigned attestation. Confirm deponent, capacity, paragraph attribution and forum rules. | D |
| Case brief | Report | Executive assessment, factual chronology, issues and posture, investigation priorities and records. Review procedural posture and disputed facts. | C |
| Judgment brief | Judgment, law and next steps | Court, citation and date, material background, earlier proceedings, questions and submissions, reasoning, final operative result and professional relevance. Check applicability and subsequent treatment. | C |
| Legal opinion | Report with assumptions | Instructions and questions, stated assumptions, authorities, alternatives, conditional conclusions and reservations. Requires independent professional review. | C |
| Legal research memorandum | Report | Objective, short answer, factual assumptions, literature and verified authorities, analysis and conclusions. Review scope and authority status. | C |
| Evidence analysis report | Report | Keeps its existing investigation-backed structure, with authorized claims, timelines, comparisons, gaps and available reviews. Optional chronology and records. | C |
| Argument summary | Instructions, evidence, law and next steps | Issues, supporting propositions, verified law, potential opposition and remaining weaknesses. Review which propositions are actually supported. | C |
| Client consultation report | Report | Consultation scope, reported concern, documents reviewed, preliminary information and action plan. Confirm responsibility for each next step. | C |
| Chronology of events | Timeline and records | Dated event, status, original source, notes and selected records. Preserve uncertainty and conflicting dates. | C |
| List of documents | Single supporting-record section | Inventory with source type, recorded location or date, and selection status. Include currently authorized records. | C |
| Annexure index | Record list and pagination | Stable identifiers for the ordered selection, source locator and running-page placeholders. Final ranges require actual assembly. | C |
| Statement of relevant facts | Facts and records | Material statements by source, kept separate from supporting records. Distinguish allegations and corroborated records. | C |
| Financial claim statement | Facts, valuation, records | Transaction basis, typed calculation, amounts requested and records. Review separate remedies and conflicting values. | C |

## Citizen templates

Citizen workflows retain short correspondence and existing approvals. The receipt, warranty and rental requests use the current case account and available excerpts. The draft asks for a response or proof when the record is incomplete. [Citizen drafting service](../backend/app/drafting/citizen_content.py)

| Template | Earlier and current structure | Scope and review | Class |
| --- | --- | --- | --- |
| Technical diagnostic request | Request, records, signature | Initial request for examination findings and warranty reasons. | C |
| Technical follow-up | Request, records, signature | Follow up a prior request. Check the actual correspondence. | C |
| Complaint email | New concise email and supporting records | Warranty correspondence in English and localized Hindi or Marathi framing. Review original-language facts, recipient and requested remedy. | C |
| Warranty reconsideration | Request, records, signature | Review available technical findings and request a written position. | C |
| Formal warranty complaint | Request, records, signature | Chronology, priority gaps and selected documents. Review disputed damage separately from the defect. | C |
| Consumer grievance | Request and records | Helpline narrative and requested outcome. Confirm the latest portal’s input fields. | B when verified |
| Commission complaint | Thirteen sections, unchanged | Conditional issue, territory, consideration, timing, relief and verification. Use the correct filing authority. | B when verified |
| Affidavit worksheet | Facts and review points | Confirm affidavit requirements, capacity, signature and attestation. | D |
| List of documents and annexures | Supporting records | List citizen-selected case records only. | C |
| Chronology | Chronology | Date, event and source disagreements. | C |
| Index | Records and final pagination | Enter running pages after assembling original records. | C |
| Independent inspection request | Request, records, signature | Request method, observations and scope from the technician. | C |
| Deposit refund request | Request, records, signature | Refund and explanation of deductions, with disagreements attributed. | C |
| Itemized deductions request | Request, records, signature | Request calculation, agreement term and transaction records. | C |
| Repair evidence request | Request, records, signature | Obtain dated condition records and invoices for claimed work. | C |
| Formal deposit demand | Request, records, signature | Review agreement, payment and disputed handover. | C |
| Rental forum review brief | Facts, chronology and review points | Confirm local forum and applicability where Maharashtra sources are available. | D |
| Settlement proposal | Request, records, signature | Record chosen terms, payment conditions and timings. | C |
| Written response request | Request, records, signature | Recipient and requested outcome. | C |
| Case Preparation Report | User-selected case sections | Current account, evidence, uncertainty, resolution and optional sources. Approval applies to the saved case version. | C |

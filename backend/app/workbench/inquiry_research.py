from decimal import Decimal

from ..intelligence.investigation.presentation import unique_sources
from ..intelligence.resolution.legal import TOPICS, commission_band, legal_material, references
from ..intelligence.resolution.planning import format_amount
from ..legal.retrieval import terms
from ..legal.sources import SOURCE_BY_KEY, checked_passage
from .inquiry_types import Argument, Issue, Precedent, Requirement, Strategy
from .types import Source


ISSUES = {
    "warranty": (
        ("defect", "What malfunction was reported, and when did it first occur?", ("purchase", "defect", "service"),
         ("defect", "deficiency"), "A service record can document a reported symptom while leaving its onset and cause open.",
         "Compare the purchase date with the first dated report and the technician’s observations."),
        ("exclusion", "Does the available record support the stated reason for withholding warranty service?",
         ("inspection", "denial", "diagnostic_request", "diagnosis", "warranty_terms"), ("defect", "deficiency"),
         "An initial visual check can miss internal damage. A later allegation needs its own diagnostic basis.",
         "Obtain the complete warranty wording, inspection photographs and diagnostic findings."),
        ("remedy", "Which remedy can be investigated against the agreement and the evidence?",
         ("purchase", "defect", "denial", "refund_request", "warranty_terms", "remedy"), ("repair", "replacement", "refund"),
         "Repair, replacement and refund can depend on different provisions, operative terms and factual findings.",
         "Confirm the requested relief, complete warranty terms and written response before choosing a route."),
    ),
    "consumer": (
        ("performance", "What did the seller agree to supply, and what performance is recorded?",
         ("purchase", "service", "defect", "contract"), ("defect", "deficiency"),
         "Evidence of payment can establish the recorded transaction while leaving the scope of the undertaking open.",
         "Compare the payment, order terms and communications about performance."),
        ("remedy", "What relief is supported by the transaction and alleged shortcoming?",
         ("purchase", "defect", "refund_request", "contract"), ("repair", "refund"),
         "The remedy depends on the failure alleged, supporting evidence and the applicable statutory requirements.",
         "Confirm the outstanding request and verify the available remedy against the records."),
    ),
    "rental": (
        ("payment", "What deposit was agreed and what amount was actually paid?",
         ("agreement", "deposit"), ("rent_agreement", "rent_receipt"),
         "A signed agreement can evidence the stated amount without evidencing that the funds changed hands.",
         "Match the signed agreement and receipt or transfer to the same property, parties and payment."),
        ("handover", "Which event triggered any deposit refund obligation?",
         ("handover", "move_out", "refund_request", "agreement"), ("rent_agreement",),
         "Move-out, key return and acceptance of possession can occur on different dates.",
         "Check the operative clause and obtain dated acknowledgement of possession and key return."),
        ("deduction", "Can the retained amount be reconciled with the agreement and the condition at handover?",
         ("deduction", "refund", "deposit"), ("contract", "contract_court"),
         "An itemized cost needs a contractual basis and evidence connecting it to the condition or loss claimed.",
         "Request the calculation, condition records and invoices, and compare them with the deposit clause."),
    ),
    "contract": (
        ("obligation", "What obligation is recorded, and what evidence bears on performance or breach?",
         ("contract",), ("contract", "contract_court"),
         "A stated obligation, an asserted breach and proof of resulting loss are separate questions.",
         "Compare the signed term, any valid variation, performance records and the loss calculation."),
    ),
}


def requirements(material, keys, rows, missing=()):
    facts = {
        "defect": ("defect", "purchase", "inspection"),
        "deficiency": ("service", "denial", "inspection"),
        "repair": ("defect", "inspection", "service"),
        "replacement": ("defect", "inspection", "denial"),
        "refund": ("purchase", "refund_request", "denial"),
        "rent_agreement": ("agreement", "handover"),
        "rent_receipt": ("deposit",),
        "contract": ("agreement", "deduction", "contract"),
        "contract_court": ("agreement", "deduction", "contract"),
    }
    result = []
    for key in keys:
        sources = references(material, key)
        if not sources:
            continue
        topic = TOPICS[key]
        if key == "contract_court" and any(item.topic == "contract" for item in result):
            continue
        selected = [row for row in rows if row.claim.atom.event in facts.get(key, ())]
        status = ("Evidence available" if selected and all(row.status == "supported" for row in selected)
                  else "Partially established" if any(row.supports for row in selected) else
                  "Not established" if selected else "Requires legal review")
        labels = {
            "replacement": ("Replacement", "Verify the defect findings and the statutory conditions for a replacement order."),
            "refund": ("Return of price", "Verify the payment, the qualifying failure and the statutory conditions for a return of price."),
            "district": ("District Commission", "Verify the amount paid as consideration against the applicable rule."),
            "state": ("State Commission", "Verify the amount paid as consideration against the applicable rule."),
            "national": ("National Commission", "Verify the amount paid as consideration against the applicable rule."),
            "portal": ("Electronic filing instructions", "Check the current e-Jagriti workflow and the proper forum before filing."),
        }
        heading, fallback = labels.get(key, (sources[0].title, "Verify the current provision and factual conditions."))
        result.append(Requirement(topic=key, heading=topic.heading or heading, explanation=topic.meaning or fallback,
            requirement=topic.conditions or fallback, assessment=status, sources=sources,
            claims=[row.claim.description for row in selected[:5]], missing=list(missing) if status != "Evidence available" else [],
            support=unique_sources(source for row in selected for item in row.supports for source in item.sources)[:6],
            conflict=unique_sources(source for row in selected for item in row.conflicts for source in item.sources)[:6]))
    return result


def research(kind, rows, gaps, retrieval, maharashtra):
    lookup = "consumer" if kind in ("consumer", "warranty") else "rental" if kind in ("rental", "contract") else kind
    material = legal_material(retrieval, lookup, maharashtra and kind == "rental")
    issues, arguments = [], []
    for identifier, question, events, topics, alternative, action in ISSUES.get(kind, ()):
        relevant = [row for row in rows if row.claim.atom.event in events]
        if identifier == "defect":
            relevant = [row for row in relevant if not (
                row.claim.atom.event == "purchase" and row.claim.atom.attribute not in ("date", "occurred"))]
        if not relevant:
            continue
        linked = {row.claim.id for row in relevant}
        supporting = unique_sources(source for row in relevant for item in row.supports for source in item.sources)
        opposing = unique_sources(source for row in relevant for item in row.conflicts for source in item.sources)
        missing = list(dict.fromkeys(gap.title for gap in gaps if gap.claim_id in linked))
        if not missing and any(row.status != "supported" for row in relevant):
            missing = ["Confirm the authorship, applicability and scope of the relevant records."]
        if identifier == "exclusion" and any(row.claim.atom.attribute == "exclusion" for row in relevant):
            alternative = ("The recorded exclusion can be compared with the original inspection and any later diagnosis. "
                           "Verify that the same device, policy version and observation scope apply before assessing the refusal.")
        provisions = requirements(material, topics, relevant, missing)
        issues.append(Issue(id=identifier, question=question, character="Issue for investigation", claim_ids=list(
            dict.fromkeys(row.claim.id for row in relevant)), supporting=supporting[:8], opposing=opposing[:8],
            requirements=provisions, missing=missing, assessment=alternative))
        # Prioritize material propositions over secondary dates and records of administrative activity.
        selected = sorted(relevant, key=lambda row: row.claim.atom.attribute in ("date", "occurred"))[:12]
        for row in selected:
            arguments.append(Argument(issue_id=identifier, finding_id=row.claim.id, proposition=row.claim.description,
                party=row.claim.atom.party, character=row.character, supporting=unique_sources(
                    source for item in row.supports for source in item.sources),
                opposing=unique_sources(source for item in row.conflicts for source in item.sources),
                qualifying=unique_sources(source for item in row.qualifying for source in item.sources),
                limitations=row.explanation, missing=missing, assessment=row.status, alternative=alternative,
                investigation=row.action or action))
    if not issues and rows:
        rows = rows[:30]
        issues.append(Issue(id="record", question="Which reported facts can be tied to original records?",
            character="Factual inquiry", claim_ids=[row.claim.id for row in rows], supporting=[], opposing=[],
            requirements=[], missing=[gap.title for gap in gaps], assessment="The available legal corpus does not establish a governing rule for this matter."))
        arguments.extend(Argument(issue_id="record", finding_id=row.claim.id, proposition=row.claim.description,
            party=row.claim.atom.party, character=row.character, supporting=[source for link in row.supports for source in link.sources],
            opposing=[source for link in row.conflicts for source in link.sources], limitations=row.explanation, missing=[],
            assessment=row.status, alternative="Check whether the author observed the event directly or reported another person’s account.",
            investigation=row.action or "Compare the original source and any independent record.") for row in rows[:12])
    procedure = []
    if kind in ("warranty", "consumer"):
        purchases = [row for row in rows if row.claim.atom.event == "purchase" and row.claim.atom.attribute == "amount"
                     and row.claim.atom.normalized and row.claim.atom.normalized.startswith("INR ")]
        recorded = {Decimal(row.claim.atom.normalized.split()[1]) for row in purchases
                    if any(source.document_id for source in row.claim.sources)
                    or any(source.document_id for match in row.supports for source in match.sources)}
        amount = next(iter(recorded)) if len(recorded) == 1 and all(row.status != "conflicting" for row in purchases) else None
        forum = commission_band(material, amount)
        consideration = (f"If {format_amount(amount)} is the consideration actually paid, the verified monetary bands indicate "
                         f"the {forum}. Check payment, the territory and any special filing route." if forum else
                         "Verify the consideration actually paid before identifying a tier. The record or available rules leave the tier unresolved.")
        procedure = [
            {"title": title, "assessment": assessment, "sources": [cite for item in requirements(material, keys, []) for cite in item.sources]}
            for title, keys, assessment in (
                ("Territorial and subject-matter jurisdiction", ("territory", "complaint"),
                 "Confirm consumer status, the place of transaction or alleged failure, party addresses and the proper Commission."),
                ("Pecuniary jurisdiction", ("district", "state", "national"),
                 consideration),
                ("Limitation and filing", ("limit", "portal"),
                 "Identify and verify the legally relevant cause-of-action date. A recorded service visit or complaint date alone is insufficient to calculate a deadline."),
            )
        ]
    elif kind in ("rental", "contract"):
        procedure = [{"title": "Forum and limitation", "assessment": (
            "Verify the property or performance location, parties, agreement, relief and accrual date. The available sources do not establish a filing deadline for this case."),
            "sources": references(material, "rent_forum")}]
    return issues, arguments, procedure


PRECEDENTS = {
    "sci-maruti": {
        "citation": "Civil Appeal 3734 of 2000", "date": "29 March 2006",
        "legal_issue": "Whether the proved warranty obligation justified replacement of the entire vehicle.",
        "facts": "The buyer reported recurring clutch problems and requested a replacement vehicle after service attempts.",
        "principle": "Read the precise repair or replacement obligation and establish the nature of the defect.",
        "reasoning": "The Court distinguished an obligation to replace defective parts from a direction to replace the entire vehicle.",
        "decision": "The Court displaced the whole-vehicle replacement direction and gave case-specific repair and ancillary directions.",
        "similarity": "A claim about a malfunction during a warranty period raises a comparable question about the scope of the written undertaking.",
        "difference": "The decision involved a vehicle, a particular warranty clause and the Jammu and Kashmir consumer statute then in force.",
        "relevance": "Check whether the current written undertaking and statutory route support the specific remedy sought.",
        "anchors": {"background": ("maruti", "clutch"), "reasoning": ("warranty", "replacement", "defective"),
                    "decision": ("direct", "cost")},
        "queries": {"background": "maruti car clutch malfunction repair warranty buyer", "reasoning": "warranty replace defective parts replacement vehicle",
                    "decision": "relief directions costs defective part replacement ordered"},
    },
    "sci-yash-raj": {
        "citation": "2024 INSC 328", "date": "22 April 2024",
        "legal_issue": "Whether a film trailer created an enforceable promise and whether omitting its song amounted to an unfair trade practice.",
        "facts": "A viewer sought compensation after the film omitted a song featured in its promotional trailer.",
        "principle": "Examine whether the representation amounts to an enforceable undertaking and apply the relevant statutory test separately.",
        "reasoning": "The Court distinguished promotion from the ticket transaction and rejected treating the trailer as an offer on those facts.",
        "decision": "The Supreme Court allowed the appeal and set aside the findings of deficiency of service and unfair trade practice.",
        "similarity": "Both matters raise questions about the effect of a representation made before payment.",
        "difference": "The judgment concerns a film trailer and the 1986 Act. A product description, written warranty or technical defect presents distinct facts and potentially different legislation.",
        "relevance": "Compare the actual representation and asserted obligation. The decision has limited direct relevance to diagnosis or performance of an express warranty.",
        "anchors": {"background": ("trailer", "song"), "reasoning": ("offer", "trailer"), "decision": ("appeal", "set aside")},
        "queries": {"background": "promotional trailer song omitted film consumer complaint", "reasoning": "promotional trailer offer promise contractual relationship deficiency",
                    "decision": "appeal allowed set aside deficiency unfair trade practice"},
    },
}


def precedent_research(kind, rows, scope_text, retrieval):
    candidates = []
    if kind == "warranty" and any(row.claim.atom.event in ("inspection", "denial", "defect") for row in rows):
        candidates.append("sci-maruti")
    if kind in ("consumer", "warranty") and set(terms(scope_text)) & {
        "advertisement", "advertised", "advertising", "promotional", "promotion", "trailer",
    }:
        candidates.append("sci-yash-raj")
    return precedents_for(candidates, retrieval)


def precedents_for(candidates, retrieval):
    result = []
    for key in candidates:
        data = PRECEDENTS[key]
        found = []
        for section, query in data["queries"].items():
            try:
                search = retrieval.search(query, source_keys=(key,), sections=(section,))
            except (OSError, RuntimeError, ValueError):
                continue
            def supports(item):
                return (item.source_key == key and item.section == section and checked_passage(item) and
                        item.checksum and item.retrieved_on and
                        all(anchor in item.text.casefold() for anchor in data["anchors"][section]))

            hit = next((item for item in search.passages if supports(item)), None)
            if not hit and hasattr(retrieval, "scoped_passages"):
                hit = next((item for item in retrieval.scoped_passages(key, section) if supports(item)), None)
            if hit:
                excerpt = " ".join(hit.text.split()[:20])
                paragraph = " · paras. 13–14" if key == "sci-yash-raj" and section == "reasoning" and hit.page == 11 else (
                    " · para. 20" if key == "sci-yash-raj" and section == "decision" else "")
                found.append(Source(id=hit.id, kind="legal", title=section.title(), quote=excerpt,
                                    locator=f"Page {hit.page}" + paragraph, url=f"{hit.pdf_url}#page={hit.page}"))
        if len(found) != len(data["queries"]):
            continue
        result.append(Precedent(**{label: value for label, value in data.items() if label not in ("queries", "anchors")},
            title=SOURCE_BY_KEY[key].act, court=SOURCE_BY_KEY[key].publisher, sources=found,
            limitations="Historical statutory context. Subsequent treatment, current authority and applicability require professional verification."))
    return result


def strategy_options(issues, arguments, gaps):
    result = []
    for issue in issues:
        if not issue.claim_ids:
            continue
        relevant = next((gap for gap in gaps if gap.claim_id in issue.claim_ids), None)
        position = next((item for item in arguments if item.issue_id == issue.id), None)
        if not relevant and not position:
            continue
        title = ("Seek a written position on relief" if issue.id == "remedy"
                 else "Reconcile the competing records" if issue.opposing else "Obtain the missing source records")
        step = relevant.action if relevant else position.investigation
        result.append(Strategy(title=title, objective=issue.question, issue_id=issue.id,
            weakness=issue.assessment, step=step,
            sources=unique_sources(issue.supporting + issue.opposing + (relevant.sources if relevant else []))[:7],
            law=[source for requirement in issue.requirements for source in requirement.sources]))
    return result[:6]

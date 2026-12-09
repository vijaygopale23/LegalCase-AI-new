import networkx as nx

from ..intelligence.investigation.presentation import unique_sources
from ..intelligence.provider import fingerprint
from .inquiry_types import Branch, Edge, Graph, Node
from .types import Source


def build(value, files, saved=()):
    network = nx.MultiDiGraph()
    branches = {}

    def node(identifier, kind, label, description, sources=(), status="", href=""):
        if identifier not in network:
            network.add_node(identifier, item=Node(id=identifier, kind=kind, label=label, description=description,
                sources=list(sources), status=status, href=href))
        return identifier

    def relate(start, end, kind, reason, sources=()):
        network.add_edge(start, end, key=kind, item=Edge(source=start, target=end, kind=kind,
                                                        explanation=reason, sources=list(sources)))

    def child(branch, identifier):
        if branch not in branches:
            branch_id = node("branch:" + branch, "branch", branch, "Select a finding to inspect its evidence.")
            branches[branch] = Branch(id=branch_id, label=branch, children=[])
            relate("case", branch_id, "related to", "The branch groups findings from the same investigation.")
        if identifier not in branches[branch].children:
            branches[branch].children.append(identifier)
            relate(branches[branch].id, identifier, "groups", "The finding belongs to this analytical branch.")

    def source_nodes(identifier, sources):
        for source in sources:
            if source.kind != "document" or not source.passage_id:
                continue
            doc = node("document:" + source.document_id, "document", source.title, "Source document in this case scope.", [source])
            passage = node("passage:" + source.passage_id, "passage", source.title + " · " + (source.locator or "Passage"),
                           source.quote, [source])
            relate(identifier, passage, "extracted from", "The finding refers to this original passage.", [source])
            relate(passage, doc, "contained in", "This passage belongs to the referenced record.", [source])

    def review(item, target):
        if not target or not target.review:
            return
        saved = target.review
        identifier = node("review:" + target.id, "review", "Review by " + saved.reviewer,
                          saved.rationale + (" · Recorded correction: " + saved.correction if saved.correction else ""),
                          [saved.source], "Reconsideration requested" if saved.reconsider else saved.state)
        relate(item, identifier, "reviewed by", "The reviewer recorded a separate professional assessment.", [saved.source])

    headline = (f"{len(value.issues)} legal issues, {len(value.comparisons)} evidence comparisons, "
                f"and {len(value.gaps)} open evidence gaps in this scope.")
    if value.judgment:
        headline = f"{sum(len(rows) for rows in value.judgment.values())} source-linked findings in the court record."
    node("case", "case", value.title, headline)
    claims = {item.claim.id: item for item in value.findings}
    for item in value.findings:
        claim = item.claim
        disputed = item.status == "conflicting" or bool(item.qualifying) or claim.atom.attribute in ("damage", "coverage")
        identifier = node("claim:" + claim.id, "disputed claim" if disputed else "claim", claim.description, item.explanation,
                          claim.sources, item.status, "evidence-analysis#claim-" + claim.id)
        source_nodes(identifier, claim.sources)
        party = node("party:" + fingerprint(claim.atom.party), "party", claim.atom.party,
                     "Attribution recorded in the linked source.", claim.sources)
        relate(identifier, party, "made by", "The statement is attributed to this party or record author.", claim.sources)
        child("Parties and positions", party)
        if disputed:
            child("Disputed claims", identifier)
        if item.supports:
            child("Supporting evidence", identifier)
        if claim.atom.attribute == "amount":
            child("Financial information", identifier)
        elif claim.atom.attribute in ("observation", "diagnosis", "technical observation", "technical cause", "diagnostic_cause", "external_condition"):
            child("Technical findings", identifier)
        elif claim.atom.event in ("warranty", "warranty_terms") or claim.atom.attribute == "coverage":
            child("Warranty conditions", identifier)
        elif claim.atom.event in ("deduction", "handover", "agreement", "deposit"):
            child({"deduction": "Deposit deductions", "handover": "Key handover", "agreement": "Tenancy and contracts",
                   "deposit": "Deposit records"}[claim.atom.event], identifier)
        elif item.character == "Reported account" or claim.atom.event == "purchase":
            child("Case background", identifier)
        review(identifier, item.professional)
    for item in value.findings:
        for link in item.supports + item.conflicts + item.qualifying:
            if link.claim_id not in claims:
                continue
            relation = ("contradicts" if link in item.conflicts else "qualifies" if link in item.qualifying else "partially supports" if
                        item.status == "partially_supported" else "supports")
            relate("claim:" + link.claim_id, "claim:" + item.claim.id, relation, item.explanation, link.sources)
    for issue in value.issues:
        identifier = node("issue:" + issue.id, "issue", issue.question, issue.assessment,
                          unique_sources(issue.supporting + issue.opposing), issue.character, "investigation#issue-" + issue.id)
        child("Possible remedies" if issue.id == "remedy" else "Legal issues", identifier)
        for claim_id in issue.claim_ids:
            if claim_id in claims:
                relate("claim:" + claim_id, identifier, "related to", "The cited factual proposition bears on the issue.",
                       claims[claim_id].claim.sources)
        for requirement in issue.requirements:
            for cite in requirement.sources:
                source = Source(id=cite.id, kind="legal", title=cite.title, locator=cite.section, quote=cite.excerpt, url=cite.link)
                law = node("law:" + cite.id, "law", requirement.heading, requirement.requirement, [source], requirement.assessment)
                relate(identifier, law, "potentially governed by", requirement.explanation, [source])
                child("Applicable law", law)
    for argument in value.arguments:
        identifier = node("argument:" + argument.issue_id + ":" + argument.finding_id, "argument", argument.proposition,
                          argument.limitations, argument.supporting + argument.opposing, argument.assessment,
                          "evidence-analysis#claim-" + argument.finding_id)
        relate("claim:" + argument.finding_id, identifier, "grounds", argument.character,
               claims[argument.finding_id].claim.sources)
        relate(identifier, "issue:" + argument.issue_id, "related to", "The proposition is considered under this issue.")
    for item in value.comparisons:
        sources = unique_sources(item.first.sources + item.second.sources)
        identifier = node("conflict:" + item.id, "discrepancy", item.title, item.reason + " " + item.significance,
                          sources, item.kind, "evidence-analysis#contradictions")
        child("Disputed claims", identifier)
        for link in (item.first, item.second):
            if link.claim_id in claims:
                relate(identifier, "claim:" + link.claim_id, "compares", item.reason, link.sources)
        review(identifier, item.professional)
    for event in value.events:
        identifier = node("event:" + event.id, "event", event.title + (" · " + event.date if event.date else ""),
                          event.description, event.sources, event.status, "evidence-analysis#event-" + event.id)
        child("Procedural history" if event.category == "Procedural" else "Factual chronology", identifier)
        source_nodes(identifier, event.sources)
        review(identifier, event.professional)
    for gap in value.gaps:
        identifier = node("gap:" + fingerprint(gap.title, gap.issue), "gap", gap.title, gap.reason + " " + gap.action,
                          gap.sources, gap.priority, "evidence-analysis#gaps")
        child("Evidence gaps", identifier)
        if gap.claim_id in claims:
            relate("claim:" + gap.claim_id, identifier, "requires evidence", gap.reason, gap.sources)
        if gap.priority == "Important":
            child("Investigation priorities", identifier)
    for label, items in value.judgment.items():
        if label == "Legislation discussed":
            label = "Law discussed in the judgment"
        for item in items:
            source = item.source
            identifier = node("judicial:" + item.key, "judicial" if label in ("Court reasoning", "Operative result")
                              else "court record", item.label + " · " + (source.locator or source.title),
                              item.value, [source], item.status, "investigation#judgment-" + item.key)
            child(label, identifier)
            source_nodes(identifier, [source])
            review(identifier, item.professional)
    for file in files:
        identifier = "document:" + file.id
        node(identifier, "document", file.name, file.summary, href="documents?document=" + file.id)
        document = network.nodes[identifier]["item"]
        document.href = "documents?document=" + file.id
        child("Referenced documents", identifier)
    for finding in saved:
        result = finding.result
        references = [Source(id=item["id"], kind="document" if item.get("document_id") else "legal",
            title=item["title"], quote=item["excerpt"], locator=item["section"], url=item.get("link") or None,
            document_id=item.get("document_id"), passage_id=item.get("passage_id")) for item in result["sources"]]
        review = finding.reviews[0] if finding.reviews else None
        status = ("Reconsider after evidence changes" if finding.revision != value.revision else
                  "Professional assessment recorded" if review else "Awaiting professional review")
        identifier = node("research:" + finding.id, "research finding", result["heading"], result["text"], references,
                          status, "investigation#saved-research")
        child("Saved legal research", identifier)
        issue = "issue:" + result.get("issue_id", "")
        if issue in network:
            relate(identifier, issue, "related to", "The advocate attached this research finding to the legal issue.", references)
    return Graph(root="case", branches=list(branches.values()), nodes=[item["item"] for _, item in network.nodes(data=True)],
                 edges=[item["item"] for _, _, item in network.edges(data=True)])

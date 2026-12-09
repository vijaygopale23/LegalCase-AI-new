from collections import defaultdict

from ..workbench.inquiry_types import Inquiry


def investigation_sections(value: Inquiry) -> dict[str, str]:
    def refs(sources):
        return " · ".join(dict.fromkeys(
            source.title + (", " + source.locator if source.locator else "") +
            (" " + source.url if source.url else "") for source in sources[:5]))

    def add(title, lines, maximum=5000):
        selected, length = [], 0
        for line in lines:
            if length + len(line) + 1 > maximum:
                selected.append("Additional findings are available in the case workspace.")
                break
            selected.append(line)
            length += len(line) + 1
        if selected:
            sections[title] = "\n".join(selected)

    sections = {}
    decision = next((item for item in value.judgment.get("Operative result", []) if item.label == "Final disposition"), None)
    summary = []
    if decision:
        summary.append("Recorded disposition: " + decision.value + " (" + refs([decision.source]) + ")")
    elif value.issues:
        summary.append(value.issues[0].question + " " + value.issues[0].assessment)
    if value.gaps:
        summary.append("First investigation priority: " + value.gaps[0].title + ". " + value.gaps[0].action)
    add("Executive summary", summary or ["Review the source-linked findings and coverage below."])
    add("Reported background", [value.summary or "The current sharing scope or case record has no accessible reported background."], 1300)
    material = [row for row in value.findings if row.issue_ids or row.professional.review]
    material.sort(key=lambda row: (row.status != "conflicting", not bool(row.qualifying), not bool(row.professional.review),
                                  not bool(row.supports)))
    add("Evidence verification", (f"{row.claim.description} · {row.character} · {row.status.replace('_', ' ')}. "
        f"{row.explanation} Source: {refs(row.claim.sources)}"
        + (" Support: " + refs([source for item in row.supports for source in item.sources]) if row.supports else "")
        + (" Opposing: " + refs([source for item in row.conflicts for source in item.sources]) if row.conflicts else "")
        + (" Qualifying: " + refs([source for item in row.qualifying for source in item.sources]) if row.qualifying else "")
        for row in (material or value.findings)[:12]), 3500)
    arguments = defaultdict(list)
    for row in value.arguments:
        arguments[row.issue_id].append(row)

    def issue_rows():
        for issue in value.issues:
            rows = arguments[issue.id]
            if not rows:
                continue
            support = [source for row in rows for source in row.supporting]
            opposing = [source for row in rows for source in row.opposing]
            qualifying = [source for row in rows for source in row.qualifying]
            statements = " / ".join(dict.fromkeys(row.proposition for row in rows[:3]))
            yield (f"{issue.question} {statements}. {issue.assessment} "
                   f"Supporting: {refs(support) or 'No independent support identified'}. "
                   f"Opposing: {refs(opposing) or 'No opposing record identified'}. "
                   + ("Qualifying: " + refs(qualifying) + ". " if qualifying else "")
                   + f"Missing: {', '.join(issue.missing) or 'Review original sources'}.")

    add("Argument–Evidence Matrix", issue_rows(), 3600)
    add("Contradictions and discrepancies", (f"{row.title} · {row.kind.replace('_', ' ')}. "
        f"{row.first.statement} ({refs(row.first.sources)}) / {row.second.statement} ({refs(row.second.sources)}). "
        f"{row.significance} {row.action}" for row in value.comparisons), 2200)
    add("Evidence gaps and investigation priorities", (f"{row.priority} · {row.title}. {row.reason} "
        f"{row.action} {refs(row.sources)}" for row in value.gaps), 2200)
    add("Factual and procedural chronology", (f"{row.category} · {row.date or 'Date unknown'} · {row.status} · "
        f"{row.title}. {row.description[:320]} {refs(row.sources)}" for row in value.events), 2400)
    if value.graph:
        add("Evidence map summary", (branch.label + " · " + str(len(branch.children)) + " linked entries"
                                     for branch in value.graph.branches), 1100)
    else:
        add("Evidence map summary", [f"{len(value.issues)} issues, {len(value.findings)} findings, "
            f"{len(value.comparisons)} comparisons and {len(value.gaps)} evidence gaps in the current investigation."])
    add("Legal issues and verified research", (
        item.question + " " + item.assessment + "\n" +
        "\n".join(req.heading + " · " + req.assessment + ". " + req.requirement + " " + " ".join(
            f"{source.title}, {source.section} ({source.version}) {source.link}" for source in req.sources)
                  for req in item.requirements) for item in value.issues), 3600)
    add("Jurisdiction and limitation", (f"{row['title']}. {row['assessment']} " +
        " ".join(f"{cite['title']}, {cite['section']} {cite['link']}" for cite in row["sources"])
        for row in value.model_dump(mode="json", include={"procedure"})["procedure"]), 1700)
    add("Judgment analysis", (f"{group} · {item.label}. {item.value[:400]} "
        f"({item.source.title}, {item.source.locator})" for group, items in value.judgment.items()
        for item in items[:2]), 2100)
    add("Retrieved precedent", (f"{item.title} · {item.citation} · {item.court} · {item.date}. {item.principle} "
        f"{item.decision} {item.difference} {item.limitations} {refs(item.sources)}" for item in value.precedents), 1300)
    add("Possible approaches", (f"{item.title}. {item.objective} {item.step} {item.weakness}" for item in value.strategies), 1200)
    add("Private professional reviews", (f"{item.original} · {item.review.state} · {item.review.reviewer}. "
        f"{item.review.rationale} {item.review.correction} "
        + ("Reconsideration requested. " if item.review.reconsider else "") + refs(item.review.references)
        for item in value.review_targets() if item.review), 2300)
    add("Limitations", [value.coverage, value.notice,
        "Verify the original records and source versions. Professional review records a judgment about the evidence and does not independently prove an assertion."])
    return sections


def render_investigation(value: Inquiry) -> str:
    return "\n\n".join(heading + "\n" + text for heading, text in investigation_sections(value).items())

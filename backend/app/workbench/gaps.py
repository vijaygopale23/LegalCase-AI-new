from ..intelligence.case_analysis import GENERAL_REQUIREMENTS, RENTAL_REQUIREMENTS
from .types import Conflict, Gap, MatrixRow, Source, Statement

IMPORTANCE = {"agreement": 0.97, "payment": 0.94, "handover": 0.9, "deductions": 0.84,
              "communication": 0.72, "statement": 0.6}
EVENT_EVIDENCE = {
    "key handover": "handover", "deposit payment": "payment", "deductions": "deductions",
    "deposit refund": "communication", "rental agreement": "agreement",
}


def identify(documents: dict[str, list[Source]], claims: list[Statement], conflicts: list[Conflict],
             rental: bool, reviewed: dict[str, str]) -> list[Gap]:
    requirements = RENTAL_REQUIREMENTS if rental else GENERAL_REQUIREMENTS
    result = []
    for key, (title, detail) in requirements.items():
        sources = documents.get(key, [])
        status = reviewed.get(key, "unreviewed" if sources else "missing")
        if sources and all(source.locator == "No extracted text" for source in sources) and status == "unreviewed":
            status = "incomplete"
        result.append(Gap(key=key, title=title, status=status, suggestion=detail, sources=sources,
                          importance=IMPORTANCE.get(key, 0.65)))
    for finding in conflicts:
        if finding.status != "dismissed":
            result.append(Gap(
                key=f"conflict-{finding.id}", title=f"Clarify {finding.first.event}",
                status="unresolved" if finding.status == "unresolved" else "disputed",
                suggestion="Ask each party for the dated original record and record how the two accounts differ.",
                sources=[finding.first.source, finding.second.source], importance=1,
            ))
    for claim in (item for item in claims if item.attribute != "account" and item.status in ("unreviewed", "alleged")):
        result.append(Gap(key=f"claim-{claim.id}", title=f"Review the {claim.attribute} for {claim.event}",
                          status="unreviewed", suggestion="Compare the extracted value with the original passage.",
                          sources=[claim.source], importance=0.6))
    return result


def matrix_for(claims: list[Statement], conflicts: list[Conflict], gaps: list[Gap]) -> list[MatrixRow]:
    missing = {gap.key: gap.title for gap in gaps if gap.status in ("missing", "incomplete")}
    rows = []
    for claim in claims:
        supporting = {claim.source.id: claim.source}
        conflicting = {}
        for peer in claims:
            if (claim.normalized and peer.normalized == claim.normalized and peer.entity == claim.entity
                    and peer.event == claim.event and peer.attribute == claim.attribute):
                supporting[peer.source.id] = peer.source
        for finding in conflicts:
            if finding.status == "dismissed":
                continue
            if finding.first.id == claim.id or finding.second.id == claim.id:
                other = finding.second if finding.first.id == claim.id else finding.first
                conflicting[other.source.id] = other.source
        key = EVENT_EVIDENCE.get(claim.event)
        rows.append(MatrixRow(
            claim=claim, supporting=list(supporting.values()), conflicting=list(conflicting.values()),
            missing=[missing[key]] if key in missing else [],
            status="disputed" if conflicting else claim.status,
        ))
    return rows

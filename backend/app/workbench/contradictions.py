from collections import defaultdict
from itertools import combinations

from ..intelligence.provider import fingerprint
from .types import Conflict, Statement


def comparable(claims: list[Statement]) -> list[tuple[Statement, Statement]]:
    groups = defaultdict(list)
    for claim in claims:
        if not claim.entity.startswith("rental deposit") or claim.event == "reported statement" or claim.attribute == "account":
            continue
        groups[(claim.entity, claim.event, claim.attribute)].append(claim)

    result = []
    for candidates in groups.values():
        for first, second in combinations(candidates[:25], 2):
            if first.source.id == second.source.id or first.source.quote.casefold() == second.source.quote.casefold():
                continue
            if first.attribute == "amount" and (
                not first.normalized or not second.normalized
                or first.normalized.split()[0] != second.normalized.split()[0]
            ):
                continue
            result.append((first, second))
    return result


def make_conflict(first: Statement, second: Statement, method: str) -> Conflict:
    versions = sorted([(first.id, first.value), (second.id, second.value)])
    return Conflict(
        id=fingerprint(versions), first=first, second=second, method=method,
        explanation=f"The sources report different {first.attribute} values for {first.event}. Compare the original records and confirm that they concern the same event.",
    )


def detect(claims: list[Statement]) -> list[Conflict]:
    findings = []
    for first, second in comparable(claims):
        if not first.normalized or not second.normalized or first.normalized == second.normalized:
            continue
        if first.attribute == "date" and (first.precision != "day" or second.precision != "day"):
            continue
        findings.append(make_conflict(first, second, "rules"))
        if len(findings) == 30:
            break
    return findings

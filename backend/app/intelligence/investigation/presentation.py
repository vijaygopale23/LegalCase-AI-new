import re
from collections import defaultdict
from datetime import date, timedelta

from ...workbench.extract import normalize_date
from ..provider import fingerprint
from .extract import EVENTS
from .types import Claim, Discrepancy, Finding, Gap, Source, TimelineEvent
from .verify import link


def unique_sources(sources) -> list[Source]:
    return list({(source.id, source.quote): source for source in sources}.values())


def discrepancies(findings: list[Finding]) -> list[Discrepancy]:
    found: dict[str, Discrepancy] = {}
    claims = {row.claim.id: row.claim for row in findings}
    references = defaultdict(set)
    for claim in claims.values():
        atom = claim.atom
        if atom.reference:
            references[atom.entity, atom.event, atom.attribute, atom.qualifier].add(atom.reference)
    for row in findings:
        if row.claim.atom.attribute == "damage":
            for candidate in row.qualifying:
                key = fingerprint("diagnostic", row.claim.atom.entity, candidate.claim_id)
                if key in found:
                    found[key].first.sources = unique_sources([*found[key].first.sources, *row.claim.sources])
                else:
                    found[key] = Discrepancy(id=key, title="Physical damage allegation and technical examination", kind="unresolved_discrepancy",
                        comparison_type="scope",
                        first=link(row.claim), second=candidate,
                        reason="The examination reports a different observation within its stated scope. The suspicion and the reported condition do not establish the cause on their own.",
                        action="Compare device identification, examination dates, test scope and any supporting photographs.")
        for candidate in row.conflicts:
            a = row.claim.atom
            other = claims.get(candidate.claim_id)
            if not other:
                continue
            b = other.atom
            ordered = sorted([(a.normalized or a.value, link(row.claim)), (b.normalized or b.value, candidate)],
                             key=lambda item: item[0])
            context = (a.entity, a.event, a.attribute, a.qualifier)
            known = references[context]
            reference = next(iter(known)) if len(known) == 1 else a.reference or b.reference
            key = fingerprint(*context, reference, [value for value, _ in ordered])
            first, second = ordered[0][1], ordered[1][1]
            if key in found:
                issue = found[key]
                issue.first.sources = unique_sources([*issue.first.sources, *first.sources])
                issue.second.sources = unique_sources([*issue.second.sources, *second.sources])
            else:
                found[key] = Discrepancy(id=key, title=f"Different {a.attribute.replace('_', ' ')} for {EVENTS[a.event].lower()}",
                    kind="direct_conflict", comparison_type="date" if a.attribute == "date" else
                    "numeric" if a.attribute in ("amount", "agreed_amount", "obligation_amount", "obligation_window", "warranty") else "direct",
                    first=first.model_copy(deep=True), second=second.model_copy(deep=True),
                    reason="The sources give incompatible values for a comparable detail. Neither source establishes which account is correct.",
                    action="Check the original records and clarify whether they refer to the same transaction or occurrence.")
    external = [row.claim for row in findings if row.claim.atom.attribute == "external_condition"]
    for first in external:
        candidates = [row.claim for row in findings if row.claim.atom.attribute == "damage"
                      and row.claim.atom.entity == first.atom.entity
                      and row.claim.atom.source.document_id != first.atom.source.document_id]
        other = next(iter(sorted(candidates, key=lambda item: not bool(item.atom.source.document_id))), None)
        if other:
            key = fingerprint("damage", other.id)
            if key in found:
                found[key].first.sources = unique_sources([*found[key].first.sources, *first.sources])
            else:
                found[key] = Discrepancy(id=key, title="Visible condition and possible physical damage", kind="unresolved_discrepancy",
                    comparison_type="scope",
                    first=link(first), second=link(other),
                    reason="A visual inspection can miss internal damage. The two accounts could also describe different inspections.",
                    action="Ask for the location and nature of any damage, diagnostic findings, inspection dates and photographs.")
    return list(found.values())[:24]


def event_label(event: str, qualifier: str) -> str:
    return f"{qualifier.title()} service visit" if event == "service" and qualifier else EVENTS[event]


def build_timeline(findings: list[Finding]) -> list[TimelineEvent]:
    events = defaultdict(list)
    dated = defaultdict(set)
    amounts = {}
    for row in findings:
        a = row.claim.atom
        current = (a.entity, a.event, a.qualifier)
        if a.attribute == "amount" and row.status != "conflicting":
            amounts[current, a.source.document_id or a.source.id] = a.value
        if a.attribute == "date":
            normalized = normalize_date(a.value)[0]
            entry = (*current, normalized or a.value)
            events[entry].append(row)
            dated[current, a.source.document_id or a.source.id].add(entry)
    for row in findings:
        a = row.claim.atom
        current = (a.entity, a.event, a.qualifier)
        if a.attribute in ("warranty", "coverage", "agreed_amount", "refund_terms"):
            continue
        if a.attribute == "onset":
            purchases = {key[3] for key, rows in events.items() if key[:2] == (a.entity, "purchase") and
                         any(item.status != "conflicting" and item.claim.atom.normalized and
                             not item.claim.atom.approximate and len(item.claim.atom.normalized) == 10 for item in rows)}
            offset = re.fullmatch(r"(within|after) (\d+) days", a.value)
            if len(purchases) == 1 and offset:
                try:
                    day = (date.fromisoformat(next(iter(purchases))) + timedelta(days=int(offset[2]))).isoformat()
                except OverflowError:
                    continue
                events[(*current, day)].append(row)
                continue
        if a.attribute == "date":
            continue
        related = dated[current, a.source.document_id or a.source.id]
        if len(related) == 1:
            events[next(iter(related))].append(row)
        elif a.attribute in ("occurred", "fault", "damage", "external_condition", "diagnostic_cause", "amount", "onset"):
            events[(*current, "")].append(row)

    service_dates = defaultdict(list)
    for key in events:
        entity, event, qualifier, day = key
        if event == "service" and qualifier and day:
            service_dates[entity, day].append(key)
    for (entity, day), qualified in service_dates.items():
        general = (entity, "service", "", day)
        if len(qualified) == 1 and general in events:
            events[qualified[0]].extend(events.pop(general))

    result = []
    for (entity, event, qualifier, key), rows in events.items():
        date_row = next((item for item in rows if item.claim.atom.attribute == "date"), None)
        onset = next((item for item in rows if item.claim.atom.attribute == "onset"), None)
        atoms = [row.claim.atom for row in rows]
        participants = list(dict.fromkeys(item.party for item in atoms))
        evidence = unique_sources(source for row in rows for source in row.claim.sources)
        sort_date = normalize_date(key)[0] or ""
        description = next((item.claim.description for item in rows if item.claim.atom.attribute in ("occurred", "fault", "amount", "diagnostic_cause")),
                           rows[0].claim.description)
        if event == "purchase":
            paid = next((amounts.get(((entity, event, qualifier), item.document_id or item.id)) for item in evidence
                         if ((entity, event, qualifier), item.document_id or item.id) in amounts), None)
            description = f"Purchase of {atoms[0].subject}" + (f" for {paid}." if paid else ".")
        if date_row:
            label = date_row.claim.atom.value
            status = ("disputed" if any(item.status == "conflicting" and item.claim.atom.attribute == "date" for item in rows)
                      else "approximate" if date_row.claim.atom.approximate or not sort_date or len(sort_date) < 10
                      else "document-supported" if any(source.document_id for source in evidence) else "reported")
            if status == "disputed":
                description += " The sources give different dates for this event."
        elif onset and sort_date:
            day = date.fromisoformat(sort_date)
            label = ("By " if onset.claim.atom.value.startswith("within") else "Around ") + f"{day.day} {day:%B %Y}"
            status = "approximate"
            description = "Estimated from the reported purchase date and elapsed time. " + onset.claim.description
            purchase = next((item for related_key, related_rows in events.items() if related_key[:2] == (entity, "purchase")
                             for item in related_rows if item.claim.atom.attribute == "date"), None)
            if purchase:
                evidence = unique_sources([*evidence, *purchase.claim.sources])
        else:
            label, status = "", "unknown"
        result.append(TimelineEvent(title=event_label(event, qualifier), date=label, sort_date=sort_date,
                                    description=description, parties=participants, sources=evidence, status=status))
    return sorted(result, key=lambda entry: (not bool(entry.date), not bool(entry.sort_date), entry.sort_date or entry.title))[:80]


def evidence_gaps(kind: str, findings: list[Finding], issues: list[Discrepancy], files, outcome: str = "") -> list[Gap]:
    gaps = []
    decisive_fields = {"warranty": "conditions", "diagnosis": "observations", "decision": "status", "repairs": "amount",
                       "deposit": "deposit_amount"}
    reviewed_records = {file.reading.kind for file in files if file.extraction == "complete" and
        file.review not in ("changed", "needs_review") and any(
        item.key == decisive_fields.get(file.reading.kind) or
        (file.reading.kind == "diagnosis" and item.key == "technical_conclusion") for item in file.reading.findings
    )}
    rows = [row for row in findings if row.status in ("unverified", "needs_clarification", "partially_supported", "conflicting")]

    def find(event, *attributes):
        return next((row for row in rows if row.claim.atom.event == event and row.claim.atom.attribute in attributes), None)

    def add(title, issue, reason, action, row=None, *, question="", target="documents", priority="Important", sources=()):
        gaps.append(Gap(title=title, issue=issue, reason=reason, action=action, priority=priority, target=target,
                        claim_id=row.claim.id if row else None, sources=row.claim.sources if row else list(sources),
                        could_be_questioned=question))

    if kind == "warranty":
        coverage = find("denial", "coverage")
        damage = find("inspection", "damage")
        defect = find("defect", "onset", "fault")
        if coverage and "warranty" not in reviewed_records:
            add("Applicable warranty terms", "Reason for the warranty decision",
                "The recorded denial leaves the applicable exclusion and its wording unestablished.",
                "Obtain the complete warranty terms that applied when the device was purchased.", coverage,
                question="Which warranty exclusion did the company rely on?")
        if (damage or defect) and "diagnosis" not in reviewed_records:
            add("Cause of the malfunction", "Reported defect and inspection findings",
                "The current account or service record does not establish the technical cause of the fault.",
                "Request the complete diagnostic report and dated inspection photographs.", damage or defect,
                question="Could internal damage exist even if the initial inspection recorded no visible impact?" if issues else
                         "What did the technician find when testing the reported fault?")
        if damage and "diagnosis" in reviewed_records and not any(
                file.reading.kind == "diagnosis" and any(re.search(r"manufacturer|authori[sz]ed service|company inspection", field.value, re.I)
                for field in file.reading.findings if field.key in ("parties", "technical_scope")) for file in files):
            add("Provider’s original basis for the damage allegation", "Scope of the warranty decision",
                "A technical report is available. It may be separate from the inspection the company relied on.",
                "Ask the provider to identify the original inspection, the specific finding and any dated photographs.", damage)
        if defect and defect.claim.atom.attribute == "onset":
            add("When the defect began", "Reported defect onset",
                "The service visit shows when a problem was reported or inspected. The start date needs a separate dated source.",
                "Find the first dated service request or message describing the defect.", defect, priority="Recommended")
        final_decision = any(file.reading.kind == "decision" and any(
            field.key == "status" and re.search(r"\b(?:final decision|final determination|final denial|we have concluded)\b",
                                               field.value, re.I) for field in file.reading.findings) for file in files)
        if re.search(r"refund|replacement", outcome, re.I) and coverage and not final_decision:
            add("Written position on the requested remedy", coverage.claim.description,
                "The available account leaves the company’s written position on the requested remedy unclear.",
                "Ask for a dated response to the replacement or refund request.", coverage, priority="Recommended")
    if kind == "rental":
        deposit = find("deposit", "amount", "date")
        handover = find("handover", "date")
        retained = find("deduction", "amount", "reason")
        if deposit and ("deposit" not in reviewed_records or deposit.status == "conflicting"):
            add("Proof of deposit payment", "Payment and amount recorded",
                "The agreed amount in a rental agreement alone does not establish the amount actually paid.",
                "Compare the signed receipt or a transfer reference with the reported payment.", deposit)
        if handover:
            add("Confirmed key handover date", "Reported handover date",
                "Moving out and returning the keys may occur on different days.",
                "Locate a dated key acknowledgement or ask both parties to confirm the event.", handover)
        if retained and "repairs" not in reviewed_records:
            add("Basis for the claimed deduction", retained.claim.description,
                "The amount claimed does not establish what work was done or whether the deposit should cover it.",
                "Ask for the itemized calculation, related invoices and dated condition records.", retained,
                question="Do the costs correspond to the condition recorded at handover?")
        if (deposit or retained) and not any(row.claim.atom.attribute == "refund_terms" for row in findings):
            add("Agreed refund conditions", "Deposit refund and deduction terms",
                "The available material does not show the original agreement’s refund or deduction terms.",
                "Locate the signed agreement and check the deposit clause.", deposit or retained)
    for issue in issues[:6]:
        if issue.kind == "direct_conflict":
            add(issue.title, "Different values in comparable sources", issue.reason, issue.action,
                sources=unique_sources([*issue.first.sources, *issue.second.sources]), target="preparation")
    if len(gaps) < 3:
        for row in rows:
            if row.claim.atom.attribute not in ("date", "amount", "warranty") or any(gap.claim_id == row.claim.id for gap in gaps):
                continue
            add("Source for " + EVENTS[row.claim.atom.event].lower(), row.claim.description, row.explanation,
                row.action or "Locate the dated original record.", row, priority="Recommended")
            if len(gaps) >= 3:
                break
    return sorted(gaps, key=lambda gap: gap.priority != "Important")[:16]

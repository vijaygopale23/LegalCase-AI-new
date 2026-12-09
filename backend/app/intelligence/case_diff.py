from collections import defaultdict
import logging
import re
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..access import begin_write, find_case
from ..drafting.case_context import load_context, recommendations, reference
from ..models import CaseDiffBaseline, CaseDiffEntry, Role
from ..security import current_user
from .provider import fingerprint

logger = logging.getLogger(__name__)


def entry(title, value, sources=()):
    refs = {source.id: source.model_dump(mode="json") for source in sources}
    return {"title": title, "value": value, "sources": list(refs.values())[:8]}


def case_projection(context):
    investigation = context.investigation
    rights = {right.heading: entry(right.heading, right.meaning + " " + right.conditions)
              for right in context.plan.rights}
    files = {file.id: entry(file.name, f"{file.reading.category}. Extraction: {file.extraction}. "
                         f"Reading review: {file.review.replace('_', ' ')}. {file.reading.summary}",
                         [file.reading.source] if file.reading.source else ()) | {"revision": reference(file)["revision"]}
             for file in context.files}
    claims = {}
    for row in investigation.findings:
        related = (*row.supports, *row.conflicts, *row.qualifying)
        sources = [*row.claim.sources, *(source for link in related for source in link.sources)]
        claims[row.claim.id] = entry(row.claim.description,
            f"{row.status.replace('_', ' ').capitalize()}. {row.explanation}" +
            (f" Review: {row.review.replace('_', ' ')}. {row.clarification or row.review_note}" if row.review != "unreviewed" else ""),
            sources)
        if related:
            claims[row.claim.id]["detail"] = sorted((link.statement, source.document_id or source.id)
                                                   for link in related for source in link.sources)
    if context.kind == "consumer" and (context.step("technical") or context.step("technical_follow_up")):
        reports = [file for file in context.files if file.reading.kind == "diagnosis" and file.extraction == "complete" and
                   file.review not in ("changed", "needs_review") and "observations" not in file.reading.missing]
        values = [f"{file.name} records: {part.value}" for file in reports for part in file.reading.findings
                  if part.key in ("observations", "problem")]
        description = (" ".join(values) + " Compare these observations with any earlier damage allegation. Review the report’s scope, timing and reliability and ask whether the provider accepts its findings and how the warranty terms apply."
                       if reports else "The available records do not establish the technical cause. A complete diagnostic report is outstanding.")
        claims["technical-basis"] = entry("Technical basis for the reported fault", description,
            [part.source for file in reports for part in file.reading.findings if part.key in ("observations", "problem")])
    if context.kind == "consumer":
        terms = [item for file in context.files if file.extraction == "complete" and file.reading.kind == "warranty" and
                 file.review not in ("needs_review", "changed") for item in file.reading.findings
                 if item.key in ("warranty_exclusion", "warranty_repair", "warranty_replacement")]
        if terms:
            rights["Recorded warranty terms"] = entry("Recorded warranty terms",
                "The uploaded terms contain coverage conditions. Compare the applicable exclusion with the inspection findings and request a written decision.",
                [item.source for item in terms])
    timelines = defaultdict(dict)
    for event in investigation.timeline:
        group = fingerprint(event.title, sorted(event.parties))
        index = len(timelines[group])
        timelines[group][f"{group}-{index}"] = entry(event.title, f"{event.date or 'Date unconfirmed'} · {event.status}. {event.description}", event.sources)
    next_action = context.plan.immediate
    return {
        "Evidence": files, "Finding": claims,
        "Discrepancy": {item.id: entry(item.title, f"{item.kind.replace('_', ' ').capitalize()}. {item.reason}",
                                     [*item.first.sources, *item.second.sources]) for item in investigation.discrepancies},
        "Gap": {item.title: entry(item.title, item.reason + " " + item.action, item.sources) for item in investigation.gaps},
        "Timeline": {key: item for events in timelines.values() for key, item in events.items()},
        "Case fact": {fact.label: entry(fact.label, fact.value + f" ({fact.state.replace('_', ' ')})",
                                       [fact.source] if fact.source else ()) for fact in context.overview.facts},
        "Recommended document": {item["key"]: entry(item["title"], item["stage"].capitalize() + ". " + item["relevance"])
                                 for item in recommendations(context)},
        "Legal relevance": rights,
        "Roadmap": {key: value for step in context.plan.steps for key, value in (
            (step.key, entry(step.title, step.status.replace("_", " ").capitalize() + ". " + step.purpose, step.evidence)),
            *((task.key, entry(task.title, task.status.replace("_", " ").capitalize(), task.sources)) for task in step.tasks),
        )},
        "Next action": {"next": entry("Immediate next action", next_action.title + ". " + next_action.reason)},
        "Requested remedy": {"remedy": entry("Preferred remedy", context.fields()["relief"] +
                             (" / INR " + context.plan.preference.amount + ". " + context.plan.preference.justification
                              if context.plan.preference.amount else ""))},
    }


def compare(previous, current):
    changes = []
    for group, new in current.items():
        old = previous.get(group, {})
        for key in dict.fromkeys((*old, *new)):
            before, after = old.get(key), new.get(key)
            if before and after and all(before.get(field) == after.get(field) for field in ("title", "value", "detail", "revision")):
                continue
            action = "changed" if before and after else "added" if after else "removed"
            row = after or before
            changes.append({"group": group, "action": action, "title": row["title"],
                            "before": before["value"] if before else "", "after": after["value"] if after else "",
                            "sources": after["sources"] if after else []})
    return changes


def checkpoint(db, context, reason="Case intelligence refreshed"):
    projection = case_projection(context)
    revision = fingerprint(projection)
    baseline = db.get(CaseDiffBaseline, context.case.id)
    if baseline is None:
        db.add(CaseDiffBaseline(case_id=context.case.id, revision=revision, state=projection))
    elif baseline.revision != revision:
        changes = compare(baseline.state, projection)
        if changes:
            db.add(CaseDiffEntry(case_id=context.case.id, reason=reason, changes=changes))
        baseline.revision, baseline.state = revision, projection


CHANGES = (
    ("POST", r"/documents", "Evidence uploaded"), ("DELETE", r"/documents/[^/]+", "Evidence removed"),
    ("POST", r"/documents/[^/]+/extract", "Document extraction retried"),
    ("PUT", r"/documents/[^/]+/reading-review", "Document reading reviewed"),
    ("PUT", r"/preparation/answers/[^/]+", "Clarification updated"),
    ("DELETE", r"/preparation/skips", "Preparation questions revisited"),
    ("POST", r"/intelligence/answers", "Interview answer updated"),
    ("PUT", r"/intelligence/evidence/[^/]+", "Evidence checklist updated"),
    ("PUT", r"/(?:investigation|evidence-investigation)/reviews/[^/]+", "Finding reviewed or clarified"),
    ("PATCH", r"", "Case details changed"),
    ("PUT", r"/resolution/remedy", "Preferred remedy changed"),
    ("PUT", r"/resolution/steps/[^/]+", "Roadmap action updated"),
    ("PUT", r"/resolution/outcome", "Actual outcome updated"),
    ("PUT", r"/threads/[^/]+/observations/[^/]+", "Shared advocate correction reviewed"),
)


def mutation(request):
    match = re.fullmatch(r"/api/cases/([0-9a-fA-F-]{36})(/.*)?", request.url.path)
    if match:
        for method, pattern, reason in CHANGES:
            if request.method == method and re.fullmatch(pattern, match[2] or ""):
                try:
                    return UUID(match[1]), reason
                except ValueError:
                    break
    return None


def track(request, case_id, reason, before=False):
    services = request.app.state
    try:
        with Session(services.engine, expire_on_commit=False) as db:
            db.info["question_weights"] = services.settings.question_weights
            user = current_user(request, db)
            if user.role != Role.CITIZEN or (before and db.get(CaseDiffBaseline, str(case_id)) is not None):
                return
            db.rollback()
            begin_write(db)
            user = current_user(request, db)
            case = find_case(case_id, user, db, write=True)
            checkpoint(db, load_context(db, case, user, services), reason)
            db.commit()
    except HTTPException:
        return
    except Exception as error:
        logger.warning("Case update tracking could not refresh (%s).", type(error).__name__)

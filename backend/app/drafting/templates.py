from ..workbench.types import Workbench
from ..workbench.inquiry_types import Inquiry
from .professional_context import render_investigation

CITIZEN_TYPES = {
    "complaint": "Formal complaint letter",
    "refund_request": "Security deposit refund request",
    "grievance": "Grievance letter",
    "preliminary_report": "Preliminary case report",
}
ADVOCATE_TYPES = {
    "notice": "Legal notice",
    "reply": "Reply to a legal notice",
    "case_brief": "Case brief",
    "client_report": "Client report",
    "analysis_report": "Case analysis report",
}
PURPOSE = {
    "complaint": "I request that you review the matter recorded below and provide a written response.",
    "refund_request": "Please review the reported deposit and provide a written account of any itemized deduction. I request the return of any amount the records show is due.",
    "grievance": "I request review of this grievance and a written explanation of the proposed resolution.",
    "notice": "Our client requests that you review the matters set out below and respond in writing. [Confirm the requested action and response date before use.]",
    "reply": "We acknowledge receipt of [insert notice reference and date]. Our client’s account and the material requiring review are set out below.",
    "preliminary_report": "This preliminary record sets out the reported facts and evidence still to be collected.",
    "case_brief": "This brief records the case background, disputed issues, and matters requiring review.",
    "client_report": "This report explains the current state of the matter and the information needed for the next review.",
    "analysis_report": "This analysis records available material, conflicting accounts, and unresolved evidence gaps.",
}


def build_draft(kind: str, case_title: str, details: Workbench | None, preferred_request: str = "",
                professional: Inquiry | None = None) -> tuple[str, str]:
    title = (CITIZEN_TYPES | ADVOCATE_TYPES)[kind]
    if professional is not None:
        return title, "\n".join(("Prepared by  [insert name]", "Date  [insert date]",
                                 "Matter  " + professional.title, "", render_investigation(professional)))
    if details is None:
        raise ValueError("Draft generation requires case material.")
    letter = kind in ("complaint", "refund_request", "grievance", "notice", "reply")
    lines = ["Date  [insert date]", "From  [insert name and correspondence address]"] if letter else [
        "Prepared by  [insert name]", "Date  [insert date]",
    ]
    if letter:
        lines += ["To  [insert recipient and address]", f"Subject  {case_title}", "", "Dear [recipient],"]
    else:
        lines += [f"Matter  {case_title}"]
    lines += ["", PURPOSE[kind], "", "Reported background",
              details.background[:5000] or "[Add the background available to the author.]"]
    if details.parties:
        lines += ["", "Reported parties", ", ".join(details.parties)]
    lines += ["", "Reviewed material"]
    reviewed = [claim for claim in details.claims if claim.status == "reviewed"]
    for claim in reviewed[:10]:
        reference = f"{claim.source.title}, {claim.source.locator}" if claim.source.locator else claim.source.title
        lines.append(f"{claim.party} reported {claim.value} ({reference}).")
    if not reviewed:
        lines.append("[Add reviewed facts with references to original supporting material.]")
    if details.documents:
        lines += ["", "Documents available for review"]
        for item in details.documents[:10]:
            lines.append(f"{item.title} ({item.locator or 'original file'})")
    unresolved = [finding for finding in details.conflicts if finding.status != "dismissed"]
    if unresolved:
        lines += ["", "Disputed issues"]
        for item in unresolved[:6]:
            lines.append(f"{item.first.event.title()} — {item.first.party} reports {item.first.value} "
                         f"({item.first.source.title}), and {item.second.party} reports {item.second.value} ({item.second.source.title}).")
    lines += ["", "Outstanding information"]
    outstanding = list(dict.fromkeys(gap.title for gap in details.gaps if gap.status in ("missing", "incomplete", "unresolved")))
    lines.extend(outstanding[:10] or ["[Confirm any remaining evidence needs before use.]"])
    lines += ["", "Official material for review"]
    seen = set()
    for item in details.legal:
        key = (item.act, item.section)
        if key in seen:
            continue
        if letter and len(seen) >= 3:
            break
        seen.add(key)
        lines.append(f"{item.act}, section {item.section}, PDF page {item.page}. {item.pdf_url}#page={item.page}")
    if not seen:
        lines.append("[Add applicable law after review. Current corpus coverage is insufficient.]")
    lines += ["", "Proposed next step", preferred_request or "[Insert the specific request, follow-up date, or next review.]"]
    if letter:
        lines += ["", "Yours faithfully,", "", "[Name and signature]"]
    return title, "\n".join(lines)

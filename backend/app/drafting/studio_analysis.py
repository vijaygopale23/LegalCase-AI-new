"""Local drafting assumptions and verified consumer authority application."""

import re
from decimal import Decimal

from ..intelligence.resolution.legal import TOPICS, citation, commission_band, complaint_fee, topic_material
from .instructions import financial_text, format_money, limitation_status, money_account, trigger_dates


def subject_for(kind, context, name):
    fields = context["fields"]
    if fields.get("subject"):
        return fields["subject"]
    kind_hint = context["kind"]
    subject = ("Refund of security deposit" if kind_hint == "rental" else
               "Disputed warranty service and requested remedy" if kind_hint == "warranty" else "")
    if kind == "consumer_complaint":
        return f"{name} — {subject.lower()}" if subject else name
    if subject and kind in {"notice", "demand_notice", "representation", "consumer_complaint", "settlement"}:
        return subject + (" for " + fields["location"] if kind_hint == "rental" and fields.get("location") else "")
    if context["title"]:
        return f"{name} — {context['title']}" if kind != "judgment_brief" else context["title"]
    return name


def consumer_analysis(fields, retrieval):
    valuation = fields.get("valuation", "")
    facts = fields.get("facts", "")
    account = money_account("\n".join((facts, valuation, fields.get("relief", ""))))
    info = {"calculation": financial_text(account) or valuation or "[Confirm consideration and each amount requested.]",
            "conflicts": account["conflicts"], "forum": "", "limitation": "", "cause": "", "grounds": [], "sources": []}
    dates = trigger_dates(facts)
    info["cause"] = ("Reported events for cause-of-action review — " + ", ".join(dates) if dates else
                     "[Identify the event relied on and the evidence showing when it occurred.]")
    if re.search(r"\b(?:under (?:the )?(?:consumer protection act,? )?1986|historical complaint|before (?:july|20 july) 2020)\b", facts, re.I):
        info["forum"] = "Confirm the governing historical legislation and transitional provisions before applying current rules."
        return info
    requested = ["district", "state", "national", "territory", "limit", "complaint", "fees"]
    if re.search(r"\b(?:defect\w*|broken|malfunction\w*|fault\w*)\b", facts, re.I):
        requested += ["defect"]
    if re.search(r"\b(?:warranty|service|complaint|refus\w*)\b", facts, re.I):
        requested += ["deficiency"]
    demand = fields.get("relief", "")
    for word, topic in (("replacement", "replacement"), ("refund", "refund"), ("compensation", "compensation"), ("costs", "expenses")):
        if word in (demand + "\n" + valuation).casefold():
            requested.append(topic)
    material = topic_material(retrieval, requested)
    info["sources"] = [citation(rows[0], TOPICS[key].anchor).model_dump(mode="json") for key, rows in material.items()]
    amount = account["unique"].get("purchase", "")
    if amount.startswith("INR "):
        paid = Decimal(amount.split()[1])
        if tier := commission_band(material, paid):
            info["forum"] = f"If {format_money(paid)} was paid as consideration, the 2021 rules point to the {tier} for an original complaint. Confirm territorial jurisdiction separately."
            charge, _ = complaint_fee(material, paid)
            if charge:
                info["forum"] += " Filing fee: " + charge
    if not info["forum"]:
        info["forum"] = "Confirm the applicable Commission tier and value actually paid as consideration."
    if "limit" in material:
        info["limitation"] = ("Section 69 generally provides two years from accrual of the cause of action. A later complaint may be considered for sufficient cause with recorded reasons. Later correspondence does not establish a new trigger. " +
                              limitation_status([fields["cause_date"]] if fields.get("cause_date") else dates, fields.get("filing_date", "")))
    propositions = {
        "defect": "Section 2(10). The reported fault may support a defect allegation if the records show a departure from the required, agreed or represented quality or standard. Review the original diagnosis and its scope.",
        "deficiency": "Section 2(11). Compare the reported refusal or handling of the service request with the obligation undertaken and the reason recorded for refusal. The facts and any exclusion require proof.",
        "replacement": "Section 39(1)(b). The Commission may order replacement after it makes the required findings.",
        "refund": "Section 39(1)(c). A return of the price or charges paid may be requested in the alternative, subject to the Commission’s findings.",
        "compensation": "Section 39(1)(d). Support the compensation claim with the loss or injury and its connection to the alleged negligence.",
        "expenses": "Section 39(1)(m). The Commission may order adequate costs. Support the amount requested with an itemized record.",
    }
    info["grounds"] = [statement for key, statement in propositions.items() if key in material]
    return info

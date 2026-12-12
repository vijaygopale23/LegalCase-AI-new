"""Registered procedural guidance for sector-specific grievances."""
import re
from datetime import date

from .sources import checked_passage
from ..intelligence.resolution.legal import citation

TOPICS = {
    "emergency": ("emergency", "contact", "India emergency response police ambulance 112", r"\b112\b"),
    "cyber-reporting": ("cyber-reporting", "reporting", "national cyber crime reporting portal online complaint police",
                        r"cybercrime\.gov\.in|Report and Track"),
    "women-support": ("women-support", "support", "women helpline 181 one stop centre violence support",
                      r"\b181\b|One Stop Centres"),
    "extortion": ("bns-safety", "308", "fear injury dishonestly induces delivery section 308 extortion",
                  r"commits extortion"),
    "intimidation": ("bns-safety", "351", "criminal intimidation threat person reputation property intent alarm section 351",
                     r"intent to cause alarm"),
    "insurance": ("insurance-grievance", "insurer", "insurer grievance officer written acknowledgement",
                  r"grievance redressal officer|written acknowledgement"),
    "banking": ("bank-grievance", "complaint", "regulated entity reply RBI Ombudsman complaint",
                r"complaint can be filed before the RBI Ombudsman"),
    "upi_setup": ("upi-setup", "registration", "SIM mobile number registered with bank UPI setup",
                  r"SIM card which has the mobile number registered"),
    "upi_transaction": ("upi-setup", "transactions", "UPI payment app transaction history failed pending disputes",
                        r"raise disputes in case of failed/pending transactions"),
    "airtel": ("airtel-bank-complaints", "levels", "Airtel Payments Bank online complaint form nodal officer",
               r"online complaint form|resolution provided at level\s*[12]"),
    "employment": ("wage-grievance", "wages", "SAMADHAN delay in payments wages grievances labour",
                   r"Delay in Payments"),
    "fraud": ("financial-fraud", "reporting", "financial fraud reporting national helpline 1930",
              r"\b1930\b"),
}


def grievance_sources(retrieval, topic):
    source, section, query, pattern = TOPICS[topic]
    def verified(rows):
        return next((item for item in rows
                     if item.source_key == source and item.section == section and checked_passage(item)
                     and item.checksum and item.retrieved_on and (not item.effective_on or item.effective_on <= date.today())
                     and re.search(pattern, item.text, re.I)), None)

    try:
        item = verified(retrieval.search(query, source_keys=(source,), sections=(section,)).passages)
        if item is None and (scoped := getattr(retrieval, "scoped_passages", None)):
            item = verified(scoped(source, section))
    except (OSError, RuntimeError, ValueError):
        return []
    return [citation(item, pattern).model_dump(mode="json")] if item else []

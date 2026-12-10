"""Registered procedural guidance for sector-specific grievances."""
import re

from .sources import checked_passage
from ..intelligence.resolution.legal import citation

TOPICS = {
    "insurance": ("insurance-grievance", "insurer", "insurer grievance officer written acknowledgement",
                  r"grievance redressal officer|written acknowledgement"),
    "banking": ("bank-grievance", "complaint", "regulated entity reply RBI Ombudsman complaint",
                r"complaint can be filed before the RBI Ombudsman"),
}


def grievance_sources(retrieval, topic):
    source, section, query, pattern = TOPICS[topic]
    try:
        passages = retrieval.search(query, source_keys=(source,), sections=(section,)).passages
    except (OSError, RuntimeError, ValueError):
        return []
    for item in passages:
        if (item.source_key == source and item.section == section and checked_passage(item)
                and item.checksum and item.retrieved_on and re.search(pattern, item.text, re.I)):
            return [citation(item, pattern).model_dump(mode="json")]
    return []

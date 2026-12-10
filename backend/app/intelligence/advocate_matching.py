"""Rank fictional professional profiles using local, bounded case signals."""

import re
from dataclasses import dataclass
from functools import lru_cache

from .investigation.verify import encoder
from .matter import identify_matter
from ..legal.retrieval import terms

PRACTICE = {
    "consumer": "Consumer protection", "rental": "Tenancy and rental", "contract": "Contract disputes",
    "employment": "Employment", "property": "Property", "financial": "Financial recovery",
    "family": "Family matters", "civil": "General civil practice",
}
TOPICS = {
    "warranty": ("product warranty", "warranty exclusion", "replacement or refund"),
    "consumer": ("consumer grievance", "defective goods", "refund"),
    "rental": ("rental deposit", "tenancy agreement", "key handover"),
    "contract": ("contractual performance", "breach of contract", "payment obligation"),
    "financial": ("outstanding invoice", "payment recovery", "debt"),
    "employment": ("unpaid wages", "employment termination", "workplace rights"),
    "property": ("property title", "possession", "boundary dispute"),
    "family": ("family arrangements", "custody", "maintenance"),
}
RELATED = {
    "consumer": {"contract", "civil"}, "rental": {"property", "contract", "civil"},
    "contract": {"financial", "civil"}, "financial": {"contract", "civil"},
    "property": {"rental", "civil"}, "employment": {"civil"}, "family": {"civil"},
}
WEIGHTS = (0.40, 0.25, 0.15, 0.10, 0.10)
LANGUAGES = {"en": "English", "hi": "Hindi", "mr": "Marathi", "hinglish": "Hindi"}


@dataclass(frozen=True)
class Signals:
    area: str = ""
    topics: tuple[str, ...] = ()
    secondary: tuple[str, ...] = ()
    location: str = ""
    language: str = ""


def case_signals(description, category, location, language, override=""):
    matter = identify_matter(description)
    detected = {"warranty": "consumer", "housing": "rental"}.get(matter.key, matter.key)
    if detected not in PRACTICE:
        detected = {"consumer": "consumer", "employment": "employment", "family": "family"}.get(category.casefold(), "")
    secondary = ["rental"] if "Rental deposit" in matter.secondary else []
    if detected in ("contract", "financial") and re.search(r"invoice|unpaid|payment", description, re.I):
        secondary.append("contract" if detected == "financial" else "financial")
    topic_key = override if override and override != detected else matter.key
    topics = TOPICS.get(topic_key, TOPICS.get(detected, ()))
    if topic_key == "consumer" and matter.subtype == "Order fulfilment dispute":
        topics = ("consumer grievance", "order fulfilment", "refund")
    elif topic_key == "consumer" and matter.subtype == "Interrupted education or training service":
        topics = ("consumer grievance", "service agreement", "refund")
    return Signals(override or detected, topics, tuple(secondary),
                   location, LANGUAGES.get(language, ""))


@lru_cache(maxsize=128)
def profile_vectors(directory, texts):
    model = encoder(directory)
    return model.encode(list(texts)) if model is not None else None


def rank(signals, profiles, directory=None, method="weighted"):
    ordered = sorted(profiles, key=lambda profile: (profile["name"].casefold(), profile["id"]))
    texts = tuple(" ".join(profile["expertise"]) for profile in ordered)
    query = " ".join(signals.topics)
    semantic = None
    if query and ordered and directory is not None and method in ("weighted", "semantic"):
        try:
            embeddings = profile_vectors(directory, texts)
            model = encoder(directory)
            if embeddings is not None and model is not None:
                semantic = (embeddings @ model.encode([query])[0]).clip(0, 1)
        except (RuntimeError, ValueError, OSError):
            pass
    query_terms = set(terms(query))
    result = []
    for index, profile in enumerate(ordered):
        practice = set(profile["practice_areas"])
        exact = signals.area in practice
        nearby = practice & (set(signals.secondary) | RELATED.get(signals.area, set()))
        area = 1.0 if exact else 0.5 if nearby else 0.0
        overlaps = [topic for topic in signals.topics if any(topic.casefold() in text.casefold() for text in profile["expertise"])]
        issue = float(semantic[index]) if semantic is not None else len(query_terms & set(terms(texts[index]))) / max(1, len(query_terms))
        place = profile["location"].casefold()
        target = signals.location.casefold()
        city = bool(place and target and re.search(r"\b" + re.escape(place) + r"\b", target))
        jurisdiction = bool(target and profile["jurisdiction"] and profile["jurisdiction"].casefold() in target)
        language = signals.language in profile["languages"]
        relevance = sum(w * f for w, f in zip(WEIGHTS, (area, max(issue, 0.75 if overlaps else 0),
                        1.0 if city else 0.6 if jurisdiction else 0, float(language), float(profile["available"])), strict=True))
        reasons = [f"Lists {PRACTICE[signals.area]} practice."] if exact else [
            "Lists related practice in " + ", ".join(PRACTICE[key] for key in sorted(nearby)) + "."] if nearby else []
        if overlaps:
            reasons.append("Listed expertise includes " + ", ".join(overlaps[:2]) + ".")
        if city:
            reasons.append(f"Practice location matches {profile['location']}.")
        elif jurisdiction:
            reasons.append(f"Lists {profile['jurisdiction']} as a practice jurisdiction.")
        if language:
            reasons.append(f"Lists {signals.language}, your selected language.")
        score = {"weighted": relevance, "category": float(exact), "semantic": issue, "unranked": 0.0}[method]
        result.append((score, profile | {"reasons": reasons, "relevant": bool(exact or overlaps or practice & set(signals.secondary))}))
    result.sort(key=lambda row: -row[0])
    return [profile for _, profile in result], "minilm" if semantic is not None else "local taxonomy and terms"

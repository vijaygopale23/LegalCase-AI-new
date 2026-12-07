from datetime import date
import logging
from threading import Lock

from ..config import ROOT
from .sources import SOURCE_BY_KEY

logger = logging.getLogger(__name__)
writer = Lock()
attempts = {}


def refresh_missing(settings, keys):
    from scripts.ingest_legal import ingest_missing_source

    corpus = settings.legal_corpus_path / "corpus.json"
    for key in keys[:2]:
        source = SOURCE_BY_KEY.get(key)
        if not source:
            continue
        with writer:
            slot = (corpus, source.key)
            if attempts.get(slot) == date.today():
                continue
            attempts[slot] = date.today()
            try:
                ingest_missing_source(corpus, ROOT / "data/legal-sources", source)
            except (OSError, RuntimeError, ValueError) as error:
                logger.info("Registered source %s could not be refreshed (%s).", source.key, type(error).__name__)

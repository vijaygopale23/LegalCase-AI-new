"""On-demand explanations for the existing local MiniLM cosine score."""

import asyncio
import hashlib
import logging
import random
import re
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from threading import Lock
from time import monotonic

from ..legal.retrieval import PublicIndex, PublicRetrieval, terms

logger = logging.getLogger(__name__)
FEATURE_LIMIT = 7
PERMUTATIONS = 12
TIME_LIMIT = 6.0
COLD_INDEX_LIMIT = 25.0
CACHE_SIZE = 32
CACHE_TTL = 600
CONFIG = ("permutation-singleton-deletion-v1", FEATURE_LIMIT, PERMUTATIONS)


class ExplanationUnavailable(Exception):
    def __init__(self, status: str, reason: str):
        super().__init__(reason)
        self.status = status


def feature_spans(query: str) -> list[tuple[int, int]]:
    words = list(re.finditer(r"\S+", query))
    count = min(len(words), FEATURE_LIMIT)
    return [(words[i * len(words) // count].start(), words[(i + 1) * len(words) // count - 1].end())
            for i in range(count)]


def attribute(index: PublicIndex, position: int, query: str, deadline: float) -> dict:
    def check_time():
        if monotonic() >= deadline:
            raise ExplanationUnavailable("timeout", "The attribution exceeded its time budget. Try a shorter question.")

    spans = feature_spans(query)
    features = [query[start:end] for start, end in spans]
    count = len(features)
    full = (1 << count) - 1
    rng = random.Random(31)
    paths = []
    for _ in range(PERMUTATIONS // 2):
        order = rng.sample(range(count), count)
        paths.extend((order, order[::-1]))

    coalitions = {0, full, *(full ^ (1 << feature) for feature in range(count))}
    for order in paths:
        mask = 0
        for feature in order:
            mask |= 1 << feature
            coalitions.add(mask)

    scores = {}
    passage_vector = index.vectors[position]
    for mask in sorted(coalitions):
        check_time()
        masked = query if mask == full else " ".join(
            text for feature, text in enumerate(features) if mask & (1 << feature)
        )
        # This quantized encoder produces different embeddings in multi-query batches.
        # Match production's singleton encoding and normalized float32 cosine operation.
        vector = index.encoder.encode([masked])[0]
        scores[mask] = float((index.vectors @ vector)[position] if mask == full else passage_vector @ vector)
    baseline, explained = scores[0], scores[full]

    contributions = [0.0] * count
    for order in paths:
        mask = 0
        for feature in order:
            next_mask = mask | (1 << feature)
            contributions[feature] += (scores[next_mask] - scores[mask]) / len(paths)
            mask = next_mask

    check_time()
    passage = index.passages[position]
    available = [i for i, item in enumerate(index.passages) if item.source_key == passage.source_key]
    lexical = index.lexical(query, available)
    semantic = index.semantic(query, available)
    fused = index.fuse(lexical, semantic, semantic_weight=2.0)
    check_time()
    return {
        "status": "complete", "passage_id": passage.id, "source": passage.act, "section": passage.section,
        "target": "MiniLM semantic cosine similarity", "method": "Deterministic paired-permutation Shapley approximation",
        "masking": "Delete omitted word groups and join remaining groups with spaces. The full query is scored verbatim.",
        "baseline": baseline, "score": explained, "residual": explained - baseline - sum(contributions),
        "features": [{"text": name, "value": contributions[i], "removal_delta": explained - scores[full ^ (1 << i)]}
                     for i, name in enumerate(features)],
        "permutations": len(paths), "model_evaluations": len(coalitions) + 1,
        "ranking": {"scope": "New ranking within the selected public source",
                    "semantic_rank": semantic.index(position) + 1 if position in semantic else None,
                    "bm25_score": float(index.keyword.get_scores(terms(query))[position]),
                    "bm25_rank": lexical.index(position) + 1 if position in lexical else None,
                    "rrf_rank": fused.index(position) + 1 if position in fused else None},
    }


class SemanticExplanations:
    def __init__(self, retrieval: PublicRetrieval):
        self.retrieval = retrieval
        self.lock = Lock()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="xai")
        self.cache: OrderedDict = OrderedDict()
        self.active: tuple[tuple, Future] | None = None

    def close(self):
        self.pool.shutdown(wait=False, cancel_futures=True)

    def version(self):
        source = self.retrieval
        paths = (source.corpus, source.model_dir / "tokenizer.json", source.model_dir / "model_quint8_avx2.onnx")
        return tuple(path.stat().st_mtime_ns if path.is_file() else 0 for path in paths)

    def compute(self, expected: tuple, query: str, passage_id: str, deadline: float):
        # Avoid waiting behind active retrieval. A saved answer after restart may need a cold index.
        if not self.retrieval.lock.acquire(blocking=False):
            raise ExplanationUnavailable("busy", "Public retrieval is in progress. Try again shortly.")
        try:
            index, version = self.retrieval.index, self.retrieval.last_version
        finally:
            self.retrieval.lock.release()
        if version != expected:
            self.retrieval.prepare()
            with self.retrieval.lock:
                index, version = self.retrieval.index, self.retrieval.last_version
        if version != expected or not index or index.encoder is None or index.vectors is None:
            logger.info("XAI attribution unavailable: local semantic index could not be loaded.")
            raise ExplanationUnavailable("unavailable", "The local semantic index is unavailable. Check that the legal corpus and MiniLM files are installed.")
        position = next((i for i, passage in enumerate(index.passages) if passage.id == passage_id), None)
        if position is None:
            raise ExplanationUnavailable("unavailable", "This source has no matching passage in the current public index.")
        started = monotonic()
        result = attribute(index, position, query, min(deadline, started + TIME_LIMIT))
        if expected != self.version():
            raise ExplanationUnavailable("unavailable", "The public index changed. Request the explanation again.")
        result.update(elapsed_ms=round((monotonic() - started) * 1000), corpus_version=index.version,
                      model_revision=hashlib.sha256(str(expected[1:]).encode()).hexdigest()[:12])
        return result

    def remember(self, key, future):
        with self.lock:
            if not future.cancelled() and future.exception() is None:
                self.cache[key] = (monotonic(), future.result())
                if len(self.cache) > CACHE_SIZE:
                    self.cache.popitem(last=False)
            if self.active and self.active[1] is future:
                self.active = None

    async def explain(self, user_id: str, query: str, passage_id: str) -> dict:
        try:
            version = self.version()
        except OSError:
            return {"status": "unavailable", "message": "The local index revision could not be read."}
        key = (user_id, hashlib.sha256(query.encode()).digest(), passage_id, version, CONFIG)
        budget = TIME_LIMIT if self.retrieval.last_version == version else COLD_INDEX_LIMIT
        job = None
        with self.lock:
            cached = self.cache.pop(key, None)
            if cached and monotonic() - cached[0] < CACHE_TTL:
                self.cache[key] = cached
                return {**cached[1], "cached": True}
            if self.active:
                active_key, future = self.active
                if key != active_key:
                    return {"status": "busy", "message": "An attribution is running. Try again shortly."}
            else:
                job = future = self.pool.submit(self.compute, version, query, passage_id, monotonic() + budget)
                self.active = (key, future)
        if job:
            job.add_done_callback(lambda finished: self.remember(key, finished))
        wait = asyncio.wrap_future(future)
        # Read any eventual exception even if the HTTP request has already timed out.
        wait.add_done_callback(lambda finished: None if finished.cancelled() else finished.exception())
        try:
            return {**await asyncio.wait_for(asyncio.shield(wait), budget), "cached": False}
        except TimeoutError:
            logger.info("XAI attribution exceeded its response time budget.")
            return {"status": "timeout", "message": "The local index or attribution took too long. Try again shortly."}
        except ExplanationUnavailable as error:
            return {"status": error.status, "message": str(error)}
        except (OSError, RuntimeError, ValueError) as error:
            logger.info("XAI semantic scoring failed (%s).", type(error).__name__)
            return {"status": "unavailable", "message": "Local semantic scoring is currently unavailable."}

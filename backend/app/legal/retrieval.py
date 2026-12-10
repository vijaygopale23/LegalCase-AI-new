import hashlib
import logging
import re
from collections import Counter, OrderedDict, defaultdict
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Literal

import numpy as np
from pydantic import ValidationError
from rank_bm25 import BM25Okapi

from .sources import Corpus, Passage, checked_passage

logger = logging.getLogger(__name__)
Mode = Literal["hybrid", "hybrid_numpy", "keyword", "unavailable"]
STOP = frozenset("the this that may act shall any when will under with for from and not any are what which such".split())
LEGACY_SOURCES = ("mh-rent", "contract")


def terms(text: str) -> list[str]:
    return [token for token in re.findall(r"[a-z0-9]+", text.lower()) if len(token) > 2 and token not in STOP]


class MiniLM:
    def __init__(self, model_dir: Path):
        from onnxruntime import InferenceSession, SessionOptions
        from tokenizers import Tokenizer

        options = SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1
        self.session = InferenceSession(
            str(model_dir / "model_quint8_avx2.onnx"), options, providers=["CPUExecutionProvider"],
        )
        self.tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding()
        self.inputs = {item.name for item in self.session.get_inputs()}

    def encode(self, texts: list[str]) -> np.ndarray:
        encodings = self.tokenizer.encode_batch(texts)
        mask = np.array([item.attention_mask for item in encodings], dtype=np.int64)
        features = {
            "input_ids": np.array([item.ids for item in encodings], dtype=np.int64),
            "attention_mask": mask,
            "token_type_ids": np.array([item.type_ids for item in encodings], dtype=np.int64),
        }
        tokens = self.session.run(None, {name: features[name] for name in self.inputs})[0]
        weights = mask[:, :, None]
        vectors = (tokens * weights).sum(axis=1) / weights.sum(axis=1).clip(min=1)
        vectors /= np.linalg.norm(vectors, axis=1, keepdims=True).clip(min=1e-9)
        return np.ascontiguousarray(vectors, dtype=np.float32)


@dataclass(frozen=True)
class SearchResult:
    passages: tuple[Passage, ...] = ()
    mode: Mode = "unavailable"
    version: str = ""


class PublicIndex:
    def __init__(self, model_dir: Path, raw: bytes):
        corpus = Corpus.model_validate_json(raw)
        self.version = hashlib.sha256(raw).hexdigest()
        self.passages = []
        for passage in corpus.passages:
            if checked_passage(passage) and (not passage.checksum or passage.checksum == corpus.checksums.get(passage.source_key)):
                self.passages.append(passage)
        self.tokens = [terms(f"{item.act} {item.text}") for item in self.passages]
        self.keyword = BM25Okapi(self.tokens) if self.tokens else None
        self.mode: Mode = "keyword" if self.tokens else "unavailable"
        self.encoder = None
        self.vectors = None
        self.vector_index = None
        self.results: OrderedDict[tuple[str, tuple[str, ...], tuple[str, ...]], SearchResult] = OrderedDict()
        self.guidance_vectors: dict[tuple[str, ...], np.ndarray] = {}
        if self.tokens and all((model_dir / filename).is_file() for filename in ("tokenizer.json", "model_quint8_avx2.onnx")):
            try:
                self.encoder = MiniLM(model_dir)
                texts = [f"{item.act} {item.text}" for item in self.passages]
                self.vectors = np.vstack([self.encoder.encode(texts[start:start + 16])
                                          for start in range(0, len(texts), 16)])
                self.mode = "hybrid_numpy"
            except Exception as error:
                logger.warning("Local sentence embeddings unavailable (%s).", type(error).__name__)
            if self.vectors is not None:
                try:
                    import faiss

                    faiss.omp_set_num_threads(2)
                    self.vector_index = faiss.IndexFlatIP(self.vectors.shape[1])
                    self.vector_index.add(self.vectors)
                    self.mode = "hybrid"
                except (ImportError, OSError, RuntimeError) as error:
                    logger.warning("FAISS unavailable (%s). Using exact NumPy cosine search.", type(error).__name__)

    def search(self, query: str, source_keys: tuple[str, ...] = LEGACY_SOURCES, sections: tuple[str, ...] = ()) -> SearchResult:
        key = (query, source_keys, sections)
        if key not in self.results:
            self.results[key] = self._search(query, source_keys, sections)
            if len(self.results) > 64:
                self.results.popitem(last=False)
        else:
            self.results.move_to_end(key)
        return self.results[key]

    def _search(self, query: str, source_keys: tuple[str, ...], sections: tuple[str, ...]) -> SearchResult:
        available = [position for position, item in enumerate(self.passages)
                     if item.source_key in source_keys and (not sections or item.section in sections)]
        if not self.keyword or not available:
            return SearchResult()
        fused = self.fuse(self.lexical(query, available), self.semantic(query, available), semantic_weight=2.0)
        selected = []
        counts: Counter = Counter()
        for position in fused:
            passage = self.passages[position]
            grouping = (passage.source_key, passage.section)
            if counts[grouping] < 2:
                selected.append(passage)
                counts[grouping] += 1
            if len(selected) == 7:
                break
        return SearchResult(tuple(selected), self.mode, self.version)

    def lexical(self, query: str, available: list[int]) -> list[int]:
        query_terms = terms(query)
        query_set = set(query_terms)
        scores = self.keyword.get_scores(query_terms)
        return [
            position for position in sorted(available, key=lambda index: -scores[index])[:14]
            if scores[position] > 0 and len(set(self.tokens[position]) & query_set) >= 2
        ]

    def semantic(self, query: str, available: list[int]) -> list[int]:
        if self.encoder is None or self.vectors is None or not available:
            return []
        query_vector = self.encoder.encode([query])
        if self.vector_index is not None and len(available) == len(self.passages):
            scores, positions = self.vector_index.search(query_vector, min(14, len(self.passages)))
            return [int(position) for score, position in zip(scores[0], positions[0]) if score >= 0.30]
        scores = self.vectors @ query_vector[0]
        positions = sorted(available, key=lambda index: -scores[index])[:14]
        return [position for position in positions if scores[position] >= 0.30]

    @staticmethod
    def fuse(lexical: list[int], semantic: list[int], *, semantic_weight: float = 1.0) -> list[int]:
        fused = defaultdict(float)
        for ordering, weight in ((lexical, 1.0), (semantic, semantic_weight)):
            for rank, position in enumerate(ordering, 1):
                fused[position] += weight / (60 + rank)
        return sorted(fused, key=lambda index: (-fused[index], index))


class PublicRetrieval:
    def __init__(self, corpus_dir: Path, model_dir: Path):
        self.corpus = corpus_dir / "corpus.json"
        self.model_dir = model_dir
        self.lock = Lock()
        self.last_version = None
        self.index: PublicIndex | None = None

    def prepare(self) -> None:
        def timestamp(path: Path) -> int:
            return path.stat().st_mtime_ns if path.is_file() else 0

        with self.lock:
            version = tuple(timestamp(path) for path in (
                self.corpus, self.model_dir / "tokenizer.json", self.model_dir / "model_quint8_avx2.onnx",
            ))
            if version != self.last_version:
                self.last_version = version
                self.index = None
                if version[0]:
                    try:
                        self.index = PublicIndex(self.model_dir, self.corpus.read_bytes())
                    except (OSError, ValidationError, ValueError) as error:
                        logger.warning("The public corpus could not be loaded (%s).", type(error).__name__)

    def search(self, query: str, source_keys: tuple[str, ...] = LEGACY_SOURCES, sections: tuple[str, ...] = ()) -> SearchResult:
        self.prepare()
        with self.lock:
            return self.index.search(query, source_keys, sections) if self.index else SearchResult()

    def passage(self, identifier: str) -> Passage | None:
        with self.lock:
            return next((item for item in self.index.passages if item.id == identifier), None) if self.index else None

    def local_guidance_match(self, question: str, examples: tuple[str, ...]) -> int | None:
        """Compare a question in memory with fixed preparation examples. Cache only example vectors."""
        self.prepare()
        with self.lock:
            index = self.index
            if not index or not index.encoder or len(examples) < 2:
                return None
            try:
                if examples not in index.guidance_vectors:
                    index.guidance_vectors[examples] = index.encoder.encode(list(examples))
                similarities = index.guidance_vectors[examples] @ index.encoder.encode([question[:1600]])[0]
            except (ValueError, RuntimeError, OSError):
                return None
            first, second = np.argsort(similarities)[-2:][::-1]
            if similarities[first] >= .57 and similarities[first] - similarities[second] >= .065:
                return int(first)
            return None

    def scoped_passages(self, source_key: str, section: str) -> tuple[Passage, ...]:
        self.prepare()
        with self.lock:
            return tuple(item for item in self.index.passages if item.source_key == source_key and
                         item.section == section) if self.index else ()

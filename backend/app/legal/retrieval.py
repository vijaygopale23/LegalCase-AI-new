import hashlib
import logging
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Literal

import numpy as np
from pydantic import ValidationError
from rank_bm25 import BM25Okapi

from .sources import Corpus, Passage, SOURCE_BY_KEY

logger = logging.getLogger(__name__)
Mode = Literal["hybrid", "hybrid_numpy", "keyword", "unavailable"]
STOP = frozenset("the this that may act shall any when will under with for from and not any are what which such".split())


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
            source = SOURCE_BY_KEY.get(passage.source_key)
            if (
                source and passage.section in source.sections and passage.page > 0
                and str(passage.pdf_url) == source.pdf_url and str(passage.source_url) == source.source_url
                and passage.act == source.act and passage.jurisdiction == source.jurisdiction
            ):
                self.passages.append(passage)
        self.tokens = [terms(f"{item.act} {item.text}") for item in self.passages]
        self.keyword = BM25Okapi(self.tokens) if self.tokens else None
        self.mode: Mode = "keyword" if self.tokens else "unavailable"
        self.encoder = None
        self.vectors = None
        self.vector_index = None
        if self.tokens and all((model_dir / filename).is_file() for filename in ("tokenizer.json", "model_quint8_avx2.onnx")):
            try:
                self.encoder = MiniLM(model_dir)
                self.vectors = self.encoder.encode([f"{item.act} {item.text}" for item in self.passages])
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

    @lru_cache(maxsize=64)
    def search(self, query: str) -> SearchResult:
        if not self.keyword:
            return SearchResult()
        query_terms = terms(query)
        scores = self.keyword.get_scores(query_terms)
        lexical = [
            int(position) for position in np.argsort(-scores, kind="stable")[:14]
            if scores[position] > 0 and len(set(self.tokens[position]) & set(query_terms)) >= 2
        ]
        semantic = []
        if self.encoder is not None and self.vectors is not None:
            query_vector = self.encoder.encode([query])
            if self.vector_index is not None:
                scores, positions = self.vector_index.search(query_vector, min(14, len(self.passages)))
                semantic = [int(position) for score, position in zip(scores[0], positions[0]) if score >= 0.30]
            else:
                scores = self.vectors @ query_vector[0]
                positions = np.argsort(-scores, kind="stable")[:14]
                semantic = [int(position) for position in positions if scores[position] >= 0.30]

        fused = defaultdict(float)
        for ordering in (lexical, semantic):
            for rank, position in enumerate(ordering, 1):
                fused[position] += 1 / (60 + rank)
        selected = []
        sections: Counter = Counter()
        for pos in sorted(fused, key=lambda index: (-fused[index], index)):
            passage = self.passages[pos]
            section = (passage.source_key, passage.section)
            if sections[section] < 2:
                selected.append(passage)
                sections[section] += 1
            if len(selected) == 7:
                break
        return SearchResult(tuple(selected), self.mode, self.version)


class PublicRetrieval:
    def __init__(self, corpus_dir: Path, model_dir: Path):
        self.corpus = corpus_dir / "corpus.json"
        self.model_dir = model_dir
        self.lock = Lock()
        self.last_version = None
        self.index: PublicIndex | None = None

    def search(self, query: str) -> SearchResult:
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
            return self.index.search(query) if self.index else SearchResult()

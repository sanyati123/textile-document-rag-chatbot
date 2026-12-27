"""
Embedding Generator Module (Phase 2)

Uses `sentence-transformers/all-MiniLM-L6-v2` to generate L2-normalized float32
embeddings (so inner product equals cosine similarity in FAISS).

Features:
- Lazy singleton model caching (loaded once per process).
- Batch processing for throughput.
- Text-level deduplication within a batch to avoid redundant encoding.
"""

from __future__ import annotations

import hashlib
import logging
from typing import Dict, List, Optional

import numpy as np
from sentence_transformers import SentenceTransformer

from config import DEFAULT_CONFIG

logger = logging.getLogger("textile_rag_phase2")

_MODEL_CACHE: Dict[str, SentenceTransformer] = {}


class EmbeddingGenerator:
    """Wrapper around Sentence Transformers with caching and batch encoding."""

    def __init__(
        self,
        model_name: str = DEFAULT_CONFIG.embedding_model,
        batch_size: int = DEFAULT_CONFIG.embedding_batch_size,
    ) -> None:
        self.model_name = model_name
        self.batch_size = batch_size
        self._model: Optional[SentenceTransformer] = None

    @property
    def model(self) -> SentenceTransformer:
        if self._model is None:
            if self.model_name not in _MODEL_CACHE:
                logger.info("Loading embedding model: %s", self.model_name)
                _MODEL_CACHE[self.model_name] = SentenceTransformer(self.model_name)
                logger.info("Loaded embedding model: %s", self.model_name)
            self._model = _MODEL_CACHE[self.model_name]
        return self._model

    @property
    def embedding_dim(self) -> int:
        return int(self.model.get_sentence_embedding_dimension())

    def embed_texts(self, texts: List[str], show_progress_bar: bool = False) -> np.ndarray:
        """
        Encode a list of texts into L2-normalized float32 vectors, avoiding
        duplicate model forward passes for identical strings inside the batch.
        """
        if not texts:
            return np.empty((0, self.embedding_dim), dtype=np.float32)

        unique_texts: List[str] = []
        hash_to_idx: Dict[str, int] = {}
        mapping: List[int] = []

        for text in texts:
            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
            if digest not in hash_to_idx:
                hash_to_idx[digest] = len(unique_texts)
                unique_texts.append(text)
            mapping.append(hash_to_idx[digest])

        if len(unique_texts) < len(texts):
            logger.info(
                "Deduplicated %d identical text(s) before embedding (%d unique encoded).",
                len(texts) - len(unique_texts),
                len(unique_texts),
            )

        unique_vectors = self.model.encode(
            unique_texts,
            batch_size=self.batch_size,
            show_progress_bar=show_progress_bar,
            normalize_embeddings=True,
            convert_to_numpy=True,
        ).astype(np.float32)

        vectors = unique_vectors[mapping]
        return np.ascontiguousarray(vectors, dtype=np.float32)

    def embed_query(self, query: str) -> np.ndarray:
        """Encode a single user query into shape (1, dim) float32 normalized vector."""
        vec = self.model.encode(
            [query],
            batch_size=1,
            show_progress_bar=False,
            normalize_embeddings=True,
            convert_to_numpy=True,
        ).astype(np.float32)
        return np.ascontiguousarray(vec, dtype=np.float32)

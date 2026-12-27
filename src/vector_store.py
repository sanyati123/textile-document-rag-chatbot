"""
FAISS Vector Store Module (Phase 2)

Stores L2-normalized chunk embeddings in a local FAISS `IndexFlatIP` index
(inner product == exact cosine similarity) alongside chunk metadata mapping.

Supports:
- Building a fresh index from chunks + embeddings
- Saving and reloading index + metadata locally in `vector_db/`
- Incrementally adding new chunks without recomputing existing embeddings
- Semantic similarity search returning Top-K chunks with similarity scores
"""

from __future__ import annotations

import json
import logging
import pickle
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import faiss
import numpy as np

from config import (
    CHUNKS_METADATA_PATH,
    DEFAULT_CONFIG,
    FAISS_INDEX_PATH,
    INDEX_META_PATH,
    VECTOR_DB_DIR,
)

logger = logging.getLogger("textile_rag_phase2")


class FAISSVectorStore:
    """Local FAISS vector database with full chunk metadata persistence."""

    def __init__(
        self,
        index_path: Path = FAISS_INDEX_PATH,
        metadata_path: Path = CHUNKS_METADATA_PATH,
        index_meta_path: Path = INDEX_META_PATH,
    ) -> None:
        self.index_path = Path(index_path)
        self.metadata_path = Path(metadata_path)
        self.index_meta_path = Path(index_meta_path)
        self.index: Optional[faiss.Index] = None
        self.chunks: List[Dict] = []
        self.content_hashes: Set[str] = set()
        self.index_info: Dict = {}

    @property
    def is_loaded(self) -> bool:
        return self.index is not None and self.index.ntotal == len(self.chunks) and self.index.ntotal > 0

    @property
    def total_chunks(self) -> int:
        return int(self.index.ntotal) if self.index is not None else 0

    def exists_on_disk(self) -> bool:
        return self.index_path.exists() and self.metadata_path.exists()

    def build(
        self,
        chunks: List[Dict],
        embeddings: np.ndarray,
        model_name: str = DEFAULT_CONFIG.embedding_model,
        chunk_size: int = DEFAULT_CONFIG.chunk_size,
        chunk_overlap: int = DEFAULT_CONFIG.chunk_overlap,
        extra_info: Optional[Dict] = None,
    ) -> None:
        """Create a new FAISS IndexFlatIP from aligned chunks and normalized embeddings."""
        if len(chunks) != embeddings.shape[0]:
            raise ValueError(
                f"Chunk count ({len(chunks)}) does not match embeddings count ({embeddings.shape[0]})."
            )
        if len(chunks) == 0:
            raise ValueError("Cannot build FAISS index with 0 chunks.")

        dim = int(embeddings.shape[1])
        index = faiss.IndexFlatIP(dim)
        index.add(np.ascontiguousarray(embeddings, dtype=np.float32))

        self.index = index
        self.chunks = list(chunks)
        self.content_hashes = {c["content_hash"] for c in self.chunks if c.get("content_hash")}

        doc_ids = sorted({c["document_id"] for c in self.chunks})
        doc_names = sorted({f"{c['document_id']}: {c['document_name']}" for c in self.chunks})
        self.index_info = {
            "built_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            "embedding_model": model_name,
            "embedding_dim": dim,
            "index_type": "IndexFlatIP (cosine similarity on L2-normalized vectors)",
            "chunk_size": chunk_size,
            "chunk_overlap": chunk_overlap,
            "indexed_documents_count": len(doc_ids),
            "indexed_document_ids": doc_ids,
            "indexed_documents": doc_names,
            "total_chunks": len(self.chunks),
        }
        if extra_info:
            self.index_info.update(extra_info)

        logger.info(
            "Built FAISS index: %d chunk(s), dim=%d, docs=%d",
            self.total_chunks,
            dim,
            len(doc_ids),
        )

    def add_chunks(self, new_chunks: List[Dict], new_embeddings: np.ndarray) -> int:
        """
        Append new unique chunks to an existing FAISS index (skipping any whose
        content_hash already exists). Returns number of chunks added.
        """
        if self.index is None:
            raise RuntimeError("FAISS index is not initialized. Call build() or load() first.")
        if len(new_chunks) != new_embeddings.shape[0]:
            raise ValueError("new_chunks length must match new_embeddings rows.")

        keep_indices: List[int] = []
        filtered_chunks: List[Dict] = []

        for idx, chunk in enumerate(new_chunks):
            chash = chunk.get("content_hash")
            if chash and chash in self.content_hashes:
                continue
            keep_indices.append(idx)
            filtered_chunks.append(chunk)
            if chash:
                self.content_hashes.add(chash)

        if not filtered_chunks:
            logger.info("No unique new chunks to add to FAISS index.")
            return 0

        vectors = np.ascontiguousarray(new_embeddings[keep_indices], dtype=np.float32)
        self.index.add(vectors)
        self.chunks.extend(filtered_chunks)

        doc_ids = sorted({c["document_id"] for c in self.chunks})
        doc_names = sorted({f"{c['document_id']}: {c['document_name']}" for c in self.chunks})
        self.index_info.update(
            {
                "updated_at": datetime.now().isoformat(),
                "indexed_documents_count": len(doc_ids),
                "indexed_document_ids": doc_ids,
                "indexed_documents": doc_names,
                "total_chunks": len(self.chunks),
            }
        )
        logger.info("Added %d new chunk(s) to FAISS index (new total: %d).", len(filtered_chunks), self.total_chunks)
        return len(filtered_chunks)

    def save(self) -> None:
        """Persist FAISS index, chunk metadata pickle, and human-readable JSON summary."""
        if self.index is None:
            raise RuntimeError("No FAISS index to save.")

        VECTOR_DB_DIR.mkdir(parents=True, exist_ok=True)
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self.index, str(self.index_path))

        with self.metadata_path.open("wb") as fh:
            pickle.dump(self.chunks, fh)

        self.index_meta_path.write_text(
            json.dumps(self.index_info, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        logger.info(
            "Saved FAISS index (%d vectors) to %s and metadata to %s",
            self.index.ntotal,
            self.index_path,
            self.metadata_path,
        )

    def load(self) -> bool:
        """Reload persisted FAISS index and chunk metadata from disk."""
        if not self.exists_on_disk():
            logger.info("Persisted FAISS index not found at %s", self.index_path)
            return False

        self.index = faiss.read_index(str(self.index_path))
        with self.metadata_path.open("rb") as fh:
            self.chunks = pickle.load(fh)

        self.content_hashes = {c["content_hash"] for c in self.chunks if c.get("content_hash")}
        if self.index_meta_path.exists():
            self.index_info = json.loads(self.index_meta_path.read_text(encoding="utf-8"))
        else:
            doc_ids = sorted({c["document_id"] for c in self.chunks})
            self.index_info = {
                "indexed_documents_count": len(doc_ids),
                "indexed_document_ids": doc_ids,
                "total_chunks": len(self.chunks),
            }

        if self.index.ntotal != len(self.chunks):
            logger.warning(
                "FAISS vector count (%d) != metadata count (%d); index may be stale.",
                self.index.ntotal,
                len(self.chunks),
            )
            return False

        logger.info(
            "Loaded FAISS index from disk: %d chunk(s), %d document(s)",
            self.total_chunks,
            self.index_info.get("indexed_documents_count", 0),
        )
        return True

    def search(
        self,
        query_vector: np.ndarray,
        top_k: int = DEFAULT_CONFIG.top_k,
        min_score: float = 0.0,
    ) -> List[Tuple[Dict, float]]:
        """
        Return up to `top_k` most similar chunks with cosine similarity scores.

        Returns
        -------
        list[tuple[dict, float]]
            Sorted descending by similarity score.
        """
        if self.index is None or self.index.ntotal == 0:
            return []

        k = min(max(top_k, 1), int(self.index.ntotal))
        q = np.ascontiguousarray(query_vector, dtype=np.float32)
        if q.ndim == 1:
            q = q.reshape(1, -1)

        scores, indices = self.index.search(q, k)
        results: List[Tuple[Dict, float]] = []

        for score, idx in zip(scores[0], indices[0]):
            if idx < 0 or idx >= len(self.chunks):
                continue
            sim = float(score)
            if sim < min_score:
                continue
            results.append((self.chunks[idx], round(sim, 4)))

        return results

    def get_document_summary(self) -> List[Dict]:
        """Return per-document chunk counts for UI display."""
        counts: Dict[str, Dict] = {}
        for c in self.chunks:
            doc_id = c["document_id"]
            if doc_id not in counts:
                counts[doc_id] = {
                    "document_id": doc_id,
                    "document_name": c["document_name"],
                    "pages": set(),
                    "chunk_count": 0,
                }
            counts[doc_id]["pages"].add(c["page_number"])
            counts[doc_id]["chunk_count"] += 1

        summary = []
        for doc_id in sorted(counts.keys()):
            entry = counts[doc_id]
            summary.append(
                {
                    "document_id": doc_id,
                    "document_name": entry["document_name"],
                    "indexed_pages": len(entry["pages"]),
                    "chunk_count": entry["chunk_count"],
                }
            )
        return summary

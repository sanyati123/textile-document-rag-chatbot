"""
Modular Retriever Module (Phase 2)

Handles query embedding, semantic similarity search against the FAISS vector
store, basic relevance evaluation, and context formatting with explicit
document name, ID, and page number citations.

Kept intentionally modular so Phase 3 can add similarity thresholding,
hybrid search (BM25 + dense), or metadata-aware re-ranking cleanly.
"""

from __future__ import annotations

import logging
from typing import Dict, List

from config import DEFAULT_CONFIG
from embedder import EmbeddingGenerator
from vector_store import FAISSVectorStore

logger = logging.getLogger("textile_rag_phase2")


class SemanticRetriever:
    """Baseline dense semantic retriever backed by FAISS."""

    def __init__(
        self,
        vector_store: FAISSVectorStore,
        embedder: EmbeddingGenerator,
        top_k: int = DEFAULT_CONFIG.top_k,
        similarity_threshold: float = DEFAULT_CONFIG.similarity_threshold,
    ) -> None:
        self.vector_store = vector_store
        self.embedder = embedder
        self.top_k = top_k
        self.similarity_threshold = similarity_threshold

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        similarity_threshold: float | None = None,
    ) -> Dict:
        """
        Retrieve the most relevant chunks for `query`.

        Returns
        -------
        dict
            {
                "query": str,
                "results": list[dict],       # chunk dicts enriched with `similarity_score` and `rank`
                "sources": list[dict],       # deduplicated (document_id, document_name, page_number) list
                "context_text": str,         # formatted context string passed to LLM
                "top_score": float,
                "avg_score": float,
                "has_relevant_context": bool
            }
        """
        cleaned_query = (query or "").strip()
        if not cleaned_query:
            return {
                "query": "",
                "results": [],
                "sources": [],
                "context_text": "",
                "top_score": 0.0,
                "avg_score": 0.0,
                "has_relevant_context": False,
            }

        k = top_k if top_k is not None else self.top_k
        threshold = (
            similarity_threshold
            if similarity_threshold is not None
            else self.similarity_threshold
        )

        query_vec = self.embedder.embed_query(cleaned_query)
        raw_hits = self.vector_store.search(query_vector=query_vec, top_k=k, min_score=threshold)

        results: List[Dict] = []
        unique_sources: List[Dict] = []
        seen_source_keys: set[tuple[str, int]] = set()
        context_blocks: List[str] = []

        for rank, (chunk, score) in enumerate(raw_hits, start=1):
            enriched = dict(chunk)
            enriched["rank"] = rank
            enriched["similarity_score"] = score
            results.append(enriched)

            src_key = (chunk["document_id"], int(chunk["page_number"]))
            if src_key not in seen_source_keys:
                seen_source_keys.add(src_key)
                unique_sources.append(
                    {
                        "document_id": chunk["document_id"],
                        "document_name": chunk["document_name"],
                        "page_number": int(chunk["page_number"]),
                        "best_score": score,
                        "source_type": chunk.get("source_type", "pymupdf"),
                    }
                )

            context_blocks.append(
                f"[Source {rank} | Document: {chunk['document_name']} "
                f"| ID: {chunk['document_id']} | Page: {chunk['page_number']} "
                f"| Similarity: {score:.4f}]\n{chunk['chunk_text']}"
            )

        scores = [r["similarity_score"] for r in results]
        top_score = max(scores) if scores else 0.0
        avg_score = round(sum(scores) / len(scores), 4) if scores else 0.0

        return {
            "query": cleaned_query,
            "results": results,
            "sources": unique_sources,
            "context_text": "\n\n---\n\n".join(context_blocks),
            "top_score": round(top_score, 4),
            "avg_score": avg_score,
            "has_relevant_context": len(results) > 0,
        }

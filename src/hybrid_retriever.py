"""
Hybrid Retriever Module (Phase 3 Improvements)

Combines:
1. Dense Semantic Search (FAISS IndexFlatIP using all-MiniLM-L6-v2)
2. Sparse Keyword Retrieval (pure-Python BM25Okapi over all indexed chunks)
3. Reciprocal Rank Fusion (RRF) ranking with zero duplicate chunks
4. Data-driven Similarity Relevance Thresholding (calibrated from Phase 3
   baseline distribution: answerable min top_sim=0.617 vs unavailable max
   top_sim=0.344 -> threshold=0.45 cleanly separates both classes)
5. Page-level diversity guard (caps redundant chunks from the same page so
   Top-K captures broader cross-page and cross-document evidence)

Zero external dependencies beyond Python stdlib + NumPy.
"""

from __future__ import annotations

import logging
import math
import re
from collections import Counter
from typing import Dict, List, Optional, Tuple

import numpy as np

from embedder import EmbeddingGenerator
from vector_store import FAISSVectorStore

logger = logging.getLogger("textile_rag_phase2")

TOKEN_RE = re.compile(r"[a-z0-9]+")

# Lightweight English stopwords so BM25 emphasizes domain/technical terms.
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "do", "does", "for", "from",
    "has", "have", "how", "in", "into", "is", "it", "its", "of", "on", "or",
    "such", "that", "the", "their", "then", "there", "these", "they", "this",
    "to", "was", "what", "when", "where", "which", "who", "why", "will", "with",
    "about", "according", "between", "can", "could", "explain", "compare",
    "difference", "differences", "trace", "synthesize", "based", "documents",
}


def tokenize_text(text: str) -> List[str]:
    """Lowercase alphanumeric tokenizer preserving numbers (e.g., 840, 300, 8)."""
    tokens = TOKEN_RE.findall((text or "").lower())
    return [tok for tok in tokens if tok not in STOPWORDS and (len(tok) > 1 or tok.isdigit())]


class BM25Index:
    """Lightweight pure-Python BM25Okapi inverted index over chunk texts."""

    def __init__(self, texts: List[str], k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self.n_docs = len(texts)
        self.doc_freqs: Counter[str] = Counter()
        self.term_freqs: List[Counter[str]] = []
        self.doc_lens: List[int] = []

        for text in texts:
            tokens = tokenize_text(text)
            tf = Counter(tokens)
            self.term_freqs.append(tf)
            self.doc_lens.append(len(tokens))
            for term in tf.keys():
                self.doc_freqs[term] += 1

        self.avgdl = (sum(self.doc_lens) / self.n_docs) if self.n_docs else 0.0
        self.idf: Dict[str, float] = {}
        for term, df in self.doc_freqs.items():
            # Standard BM25Okapi IDF formula with smoothing.
            self.idf[term] = math.log((self.n_docs - df + 0.5) / (df + 0.5) + 1.0)

    def search(self, query: str, top_n: int = 20) -> List[Tuple[int, float]]:
        """Return top_n (chunk_idx, bm25_score) pairs sorted descending."""
        if self.n_docs == 0:
            return []
        q_tokens = tokenize_text(query)
        if not q_tokens:
            return []

        scores: List[Tuple[int, float]] = []
        for idx, tf in enumerate(self.term_freqs):
            doc_len = self.doc_lens[idx]
            if doc_len == 0:
                continue
            score = 0.0
            denom_base = self.k1 * (1.0 - self.b + self.b * doc_len / max(self.avgdl, 1e-9))
            for term in q_tokens:
                freq = tf.get(term, 0)
                if freq <= 0:
                    continue
                idf = self.idf.get(term, 0.0)
                score += idf * (freq * (self.k1 + 1.0)) / (freq + denom_base)
            if score > 0.0:
                scores.append((idx, score))

        scores.sort(key=lambda pair: pair[1], reverse=True)
        return scores[:top_n]


class HybridRetriever:
    """
    Hybrid dense (FAISS) + sparse (BM25) retriever with RRF fusion,
    similarity threshold gating, deduplication, and page diversity.
    """

    def __init__(
        self,
        vector_store: FAISSVectorStore,
        embedder: EmbeddingGenerator,
        top_k: int = 5,
        similarity_threshold: float = 0.45,
        chunk_min_similarity: float = 0.38,
        dense_candidates: int = 25,
        bm25_candidates: int = 25,
        rrf_k: int = 60,
        dense_weight: float = 0.55,
        bm25_weight: float = 0.45,
        max_chunks_per_page: int = 2,
    ) -> None:
        self.vector_store = vector_store
        self.embedder = embedder
        self.top_k = top_k
        self.similarity_threshold = similarity_threshold
        self.chunk_min_similarity = chunk_min_similarity
        self.dense_candidates = dense_candidates
        self.bm25_candidates = bm25_candidates
        self.rrf_k = rrf_k
        self.dense_weight = dense_weight
        self.bm25_weight = bm25_weight
        self.max_chunks_per_page = max_chunks_per_page
        self._bm25: Optional[BM25Index] = None
        self._bm25_chunk_count: int = 0

    def _ensure_bm25_index(self) -> BM25Index:
        """Lazily build (or rebuild if new docs were added) the BM25 index."""
        current_count = len(self.vector_store.chunks)
        if self._bm25 is None or self._bm25_chunk_count != current_count:
            texts = [c.get("chunk_text", "") for c in self.vector_store.chunks]
            self._bm25 = BM25Index(texts)
            self._bm25_chunk_count = current_count
            logger.info("Built BM25 index over %d chunk(s).", current_count)
        return self._bm25

    def _dense_scores_for_indices(self, query_vec: np.ndarray, indices: List[int]) -> Dict[int, float]:
        """Compute exact cosine similarity for any subset of FAISS vectors."""
        if not indices or self.vector_store.index is None:
            return {}
        q = query_vec.reshape(-1).astype(np.float32)
        out: Dict[int, float] = {}
        for idx in indices:
            try:
                vec = self.vector_store.index.reconstruct(int(idx))
                out[idx] = round(float(np.dot(q, vec)), 4)
            except Exception:  # noqa: BLE001
                out[idx] = 0.0
        return out

    def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
        similarity_threshold: Optional[float] = None,
    ) -> Dict:
        """
        Execute hybrid FAISS + BM25 retrieval with RRF fusion and relevance gating.
        """
        cleaned_query = (query or "").strip()
        if not cleaned_query or not self.vector_store.is_loaded:
            return {
                "query": cleaned_query,
                "results": [],
                "sources": [],
                "context_text": "",
                "top_score": 0.0,
                "avg_score": 0.0,
                "has_relevant_context": False,
                "retrieval_mode": "hybrid",
            }

        k = top_k if top_k is not None else self.top_k
        gate_threshold = (
            similarity_threshold if similarity_threshold is not None else self.similarity_threshold
        )

        # 1. Dense semantic search via FAISS
        query_vec = self.embedder.embed_query(cleaned_query)
        q_flat = np.ascontiguousarray(query_vec, dtype=np.float32)
        dense_k = min(self.dense_candidates, self.vector_store.total_chunks)
        raw_scores, raw_indices = self.vector_store.index.search(q_flat, dense_k)

        dense_ranks: Dict[int, int] = {}
        dense_sim_map: Dict[int, float] = {}
        best_dense_sim = 0.0

        for rank, (score, idx) in enumerate(zip(raw_scores[0], raw_indices[0]), start=1):
            if idx < 0:
                continue
            i = int(idx)
            sim = round(float(score), 4)
            dense_ranks[i] = rank
            dense_sim_map[i] = sim
            if sim > best_dense_sim:
                best_dense_sim = sim

        # 2. Similarity relevance threshold gate (prevents passing irrelevant chunks to Gemini!)
        if best_dense_sim < gate_threshold:
            logger.info(
                "Query rejected by similarity gate (best_dense_sim=%.4f < threshold=%.4f): %r",
                best_dense_sim,
                gate_threshold,
                cleaned_query[:80],
            )
            return {
                "query": cleaned_query,
                "results": [],
                "sources": [],
                "context_text": "",
                "top_score": best_dense_sim,
                "avg_score": 0.0,
                "has_relevant_context": False,
                "retrieval_mode": "hybrid",
            }

        # 3. Sparse keyword search via BM25Okapi
        bm25_idx = self._ensure_bm25_index()
        bm25_hits = bm25_idx.search(cleaned_query, top_n=self.bm25_candidates)
        bm25_ranks: Dict[int, int] = {idx: rank for rank, (idx, _) in enumerate(bm25_hits, start=1)}
        bm25_scores: Dict[int, float] = {idx: round(score, 4) for idx, score in bm25_hits}

        # Compute dense cosine similarity for BM25-only candidates
        missing_dense = [idx for idx in bm25_ranks if idx not in dense_sim_map]
        if missing_dense:
            dense_sim_map.update(self._dense_scores_for_indices(q_flat, missing_dense))

        # 4. Reciprocal Rank Fusion (RRF) across union of candidates
        all_candidates = set(dense_ranks.keys()) | set(bm25_ranks.keys())
        fused: List[Tuple[int, float]] = []
        for idx in all_candidates:
            # Drop noisy low-similarity tail chunks
            if dense_sim_map.get(idx, 0.0) < self.chunk_min_similarity:
                continue
            rrf_score = 0.0
            if idx in dense_ranks:
                rrf_score += self.dense_weight / (self.rrf_k + dense_ranks[idx])
            if idx in bm25_ranks:
                rrf_score += self.bm25_weight / (self.rrf_k + bm25_ranks[idx])
            fused.append((idx, rrf_score))

        fused.sort(key=lambda pair: pair[1], reverse=True)

        # 5. Deduplicate & apply mild page-diversity capping
        selected_indices: List[Tuple[int, float]] = []
        overflow_indices: List[Tuple[int, float]] = []
        seen_hashes: set[str] = set()
        page_counts: Counter[Tuple[str, int]] = Counter()

        for idx, rrf_score in fused:
            chunk = self.vector_store.chunks[idx]
            chash = chunk.get("content_hash") or chunk.get("chunk_id")
            if chash in seen_hashes:
                continue
            seen_hashes.add(chash)

            page_key = (chunk["document_id"], int(chunk["page_number"]))
            if page_counts[page_key] < self.max_chunks_per_page:
                selected_indices.append((idx, rrf_score))
                page_counts[page_key] += 1
            else:
                overflow_indices.append((idx, rrf_score))

            if len(selected_indices) >= k:
                break

        # Fill remaining slots from overflow only if we didn't reach K
        if len(selected_indices) < k:
            for item in overflow_indices:
                selected_indices.append(item)
                if len(selected_indices) >= k:
                    break

        results: List[Dict] = []
        unique_sources: List[Dict] = []
        seen_source_keys: set[Tuple[str, int]] = set()
        context_blocks: List[str] = []

        for rank, (idx, rrf_score) in enumerate(selected_indices, start=1):
            chunk = self.vector_store.chunks[idx]
            sim = dense_sim_map.get(idx, 0.0)
            enriched = dict(chunk)
            enriched["rank"] = rank
            enriched["similarity_score"] = sim
            enriched["bm25_score"] = bm25_scores.get(idx, 0.0)
            enriched["rrf_score"] = round(rrf_score, 5)
            enriched["dense_rank"] = dense_ranks.get(idx)
            enriched["bm25_rank"] = bm25_ranks.get(idx)
            results.append(enriched)

            src_key = (chunk["document_id"], int(chunk["page_number"]))
            if src_key not in seen_source_keys:
                seen_source_keys.add(src_key)
                unique_sources.append(
                    {
                        "document_id": chunk["document_id"],
                        "document_name": chunk["document_name"],
                        "page_number": int(chunk["page_number"]),
                        "best_score": sim,
                        "source_type": chunk.get("source_type", "pymupdf"),
                    }
                )

            context_blocks.append(
                f"[Source {rank} | Document: {chunk['document_name']} "
                f"| ID: {chunk['document_id']} | Page: {chunk['page_number']} "
                f"| Similarity: {sim:.4f} | RRF: {rrf_score:.4f}]\n{chunk['chunk_text']}"
            )

        sims = [r["similarity_score"] for r in results]
        return {
            "query": cleaned_query,
            "results": results,
            "sources": unique_sources,
            "context_text": "\n\n---\n\n".join(context_blocks),
            "top_score": round(max(sims), 4) if sims else 0.0,
            "avg_score": round(sum(sims) / len(sims), 4) if sims else 0.0,
            "has_relevant_context": len(results) > 0,
            "retrieval_mode": "hybrid",
        }

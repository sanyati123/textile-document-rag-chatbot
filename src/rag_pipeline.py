"""
RAG Pipeline Orchestrator (Phase 2)

Connects the validated Phase 1 dataset pipeline, LangChain chunker,
Sentence Transformers embedder, local FAISS vector store, modular retriever,
and Google Gemini LLM handler into one clean, reusable service.

Used by both:
- `app.py` (Streamlit UI)
- CLI indexing/testing (`python src/rag_pipeline.py --build`)
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from chunker import chunk_single_document, load_and_chunk_dataset
from config import (
    DEFAULT_CONFIG,
    INSUFFICIENT_INFO_RESPONSE,
    LOGS_DIR,
    MANIFEST_PATH,
    RAW_DOCS_DIR,
    RAGConfig,
)
from document_loader import (
    compute_sha256,
    discover_pdfs,
    format_file_size,
    generate_document_id,
)
from embedder import EmbeddingGenerator
from hybrid_retriever import HybridRetriever
from llm_handler import GeminiLLMHandler
from pdf_validator import validate_pdf
from retriever import SemanticRetriever
from text_cleaner import clean_document_record
from text_extractor import extract_document_text
from vector_store import FAISSVectorStore


def setup_rag_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure console + file logging for Phase 2 pipeline."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("textile_rag_phase2")
    logger.setLevel(level)
    if not logger.handlers:
        fmt = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        fh = logging.FileHandler(LOGS_DIR / "phase2_rag.log", encoding="utf-8")
        fh.setFormatter(fmt)
        ch = logging.StreamHandler()
        ch.setFormatter(fmt)
        logger.addHandler(fh)
        logger.addHandler(ch)
    return logger


class TextileRAGPipeline:
    """End-to-end RAG pipeline for the Textile Knowledge Assistant."""

    def __init__(self, config: RAGConfig = DEFAULT_CONFIG) -> None:
        self.logger = setup_rag_logging()
        self.config = config
        self.embedder = EmbeddingGenerator(
            model_name=config.embedding_model,
            batch_size=config.embedding_batch_size,
        )
        self.vector_store = FAISSVectorStore()
        self.retriever = SemanticRetriever(
            vector_store=self.vector_store,
            embedder=self.embedder,
            top_k=config.top_k,
            similarity_threshold=config.similarity_threshold,
        )
        self.hybrid_retriever = HybridRetriever(
            vector_store=self.vector_store,
            embedder=self.embedder,
            top_k=config.top_k,
            similarity_threshold=config.hybrid_similarity_threshold,
        )
        self.llm = GeminiLLMHandler(
            model_name=config.gemini_model,
            temperature=config.gemini_temperature,
            max_output_tokens=config.max_output_tokens,
        )

    def load_index(self) -> bool:
        """Load persisted FAISS index from `vector_db/` without recomputing embeddings."""
        return self.vector_store.load()

    def build_index_from_manifest(
        self,
        chunk_size: Optional[int] = None,
        chunk_overlap: Optional[int] = None,
        save: bool = True,
    ) -> Dict:
        """
        Build a fresh FAISS index strictly from active (`include_in_index=true`)
        cleaned Phase 1 documents, excluding duplicates and poor/failed OCR pages.
        """
        c_size = chunk_size if chunk_size is not None else self.config.chunk_size
        c_overlap = chunk_overlap if chunk_overlap is not None else self.config.chunk_overlap

        t0 = time.perf_counter()
        chunks, chunk_summary = load_and_chunk_dataset(
            manifest_path=MANIFEST_PATH,
            chunk_size=c_size,
            chunk_overlap=c_overlap,
            min_chunk_chars=self.config.min_chunk_chars,
        )
        if not chunks:
            raise ValueError("No valid text chunks were produced from the manifest.")

        texts = [c["chunk_text"] for c in chunks]
        self.logger.info("Generating embeddings for %d chunk(s)...", len(texts))
        embeddings = self.embedder.embed_texts(texts, show_progress_bar=False)

        self.vector_store.build(
            chunks=chunks,
            embeddings=embeddings,
            model_name=self.config.embedding_model,
            chunk_size=c_size,
            chunk_overlap=c_overlap,
            extra_info={
                "excluded_documents": chunk_summary["excluded_documents"],
                "skipped_pages_count": chunk_summary["skipped_pages_count"],
                "skipped_pages": chunk_summary["skipped_pages"],
            },
        )
        if save:
            self.vector_store.save()

        elapsed = round(time.perf_counter() - t0, 2)
        chunk_summary["elapsed_seconds"] = elapsed
        self.logger.info(
            "Index build finished in %.2fs: %d docs, %d chunks.",
            elapsed,
            chunk_summary["indexed_documents_count"],
            chunk_summary["total_chunks"],
        )
        return chunk_summary

    def ingest_uploaded_pdfs(self, uploaded_files: List[tuple[str, bytes]]) -> Dict:
        """
        Save newly uploaded PDFs into `data/raw/documents/`, run Phase 1
        validation + extraction (with OCR fallback) + conservative cleaning,
        skip SHA-256 duplicates, chunk, embed only new unique chunks, and
        append them to the persisted FAISS index.
        """
        RAW_DOCS_DIR.mkdir(parents=True, exist_ok=True)

        # Ensure existing FAISS index is loaded before incremental update.
        if not self.vector_store.is_loaded and self.vector_store.exists_on_disk():
            self.vector_store.load()

        manifest = (
            json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            if MANIFEST_PATH.exists()
            else {"documents": [], "active_document_ids": [], "excluded_document_ids": [], "duplicates": []}
        )
        existing_hashes = {d.get("sha256"): d["document_id"] for d in manifest.get("documents", []) if d.get("sha256")}
        next_index = len(manifest.get("documents", [])) + 1

        report = {
            "added_documents": [],
            "skipped_duplicates": [],
            "failed_documents": [],
            "added_chunks": 0,
        }

        for filename, file_bytes in uploaded_files:
            safe_name = Path(filename).name
            if not safe_name.lower().endswith(".pdf"):
                report["failed_documents"].append({"filename": safe_name, "reason": "Not a PDF file."})
                continue

            target_path = RAW_DOCS_DIR / safe_name
            target_path.write_bytes(file_bytes)
            sha256 = compute_sha256(target_path)

            if sha256 in existing_hashes:
                canon_id = existing_hashes[sha256]
                self.logger.info("Uploaded PDF %s matches existing %s (SHA-256 duplicate).", safe_name, canon_id)
                report["skipped_duplicates"].append(
                    {"filename": safe_name, "duplicate_of": canon_id, "reason": "Exact SHA-256 duplicate already indexed."}
                )
                continue

            doc_id = generate_document_id(next_index)
            next_index += 1
            size_bytes = target_path.stat().st_size
            doc_record = {
                "document_id": doc_id,
                "filename": safe_name,
                "file_path": str(target_path.resolve()),
                "relative_path": f"data/raw/documents/{safe_name}",
                "file_size_bytes": size_bytes,
                "file_size_mb": round(size_bytes / (1024 ** 2), 4),
                "file_size_display": format_file_size(size_bytes),
                "sha256": sha256,
                "is_duplicate": False,
                "duplicate_of": None,
                "include_in_index": True,
            }

            try:
                val = validate_pdf(doc_record)
                ext = extract_document_text(doc_record, validation_result=val, enable_ocr_fallback=True)
                cln = clean_document_record(ext, save_outputs=True)

                doc_chunks, doc_skipped = chunk_single_document(
                    cleaned_metadata=cln,
                    chunk_size=self.config.chunk_size,
                    chunk_overlap=self.config.chunk_overlap,
                    min_chunk_chars=self.config.min_chunk_chars,
                )
                if not doc_chunks:
                    report["failed_documents"].append(
                        {"filename": safe_name, "reason": ext.get("error_message") or "No usable text extracted."}
                    )
                    continue

                vectors = self.embedder.embed_texts([c["chunk_text"] for c in doc_chunks])
                if self.vector_store.is_loaded:
                    added = self.vector_store.add_chunks(doc_chunks, vectors)
                else:
                    self.vector_store.build(
                        chunks=doc_chunks,
                        embeddings=vectors,
                        model_name=self.config.embedding_model,
                        chunk_size=self.config.chunk_size,
                        chunk_overlap=self.config.chunk_overlap,
                    )
                    added = len(doc_chunks)

                self.vector_store.save()

                manifest.setdefault("documents", []).append(
                    {
                        "document_id": doc_id,
                        "filename": safe_name,
                        "sha256": sha256,
                        "is_duplicate": False,
                        "duplicate_of": None,
                        "include_in_index": True,
                        "cleaned_text_file": cln.get("cleaned_text_file"),
                        "cleaned_words": cln.get("total_cleaned_words", 0),
                        "processing_status": ext.get("processing_status"),
                    }
                )
                manifest.setdefault("active_document_ids", []).append(doc_id)
                MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

                existing_hashes[sha256] = doc_id
                report["added_documents"].append(
                    {
                        "document_id": doc_id,
                        "filename": safe_name,
                        "chunks_added": added,
                        "pages_skipped": len(doc_skipped),
                    }
                )
                report["added_chunks"] += added
            except Exception as exc:  # noqa: BLE001
                self.logger.error("Failed ingesting %s: %s", safe_name, exc)
                report["failed_documents"].append({"filename": safe_name, "reason": str(exc)})

        return report

    def get_index_status(self) -> Dict:
        """Return current indexing status summary for UI & CLI checks."""
        if not self.vector_store.is_loaded:
            return {
                "ready": False,
                "indexed_documents_count": 0,
                "total_chunks": 0,
                "documents": [],
                "embedding_model": self.config.embedding_model,
                "gemini_model": self.config.gemini_model,
                "gemini_configured": self.llm.is_configured(),
                "chunk_size": self.config.chunk_size,
                "chunk_overlap": self.config.chunk_overlap,
                "top_k": self.config.top_k,
            }

        return {
            "ready": True,
            "indexed_documents_count": len(self.vector_store.get_document_summary()),
            "total_chunks": self.vector_store.total_chunks,
            "documents": self.vector_store.get_document_summary(),
            "embedding_model": self.vector_store.index_info.get("embedding_model", self.config.embedding_model),
            "gemini_model": self.config.gemini_model,
            "gemini_configured": self.llm.is_configured(),
            "chunk_size": self.vector_store.index_info.get("chunk_size", self.config.chunk_size),
            "chunk_overlap": self.vector_store.index_info.get("chunk_overlap", self.config.chunk_overlap),
            "top_k": self.config.top_k,
            "excluded_documents": self.vector_store.index_info.get("excluded_documents", []),
            "skipped_pages_count": self.vector_store.index_info.get("skipped_pages_count", 0),
        }

    def answer_question(
        self,
        question: str,
        top_k: Optional[int] = None,
        similarity_threshold: Optional[float] = None,
        chat_history: Optional[List[Dict]] = None,
        retrieval_mode: Optional[str] = None,
    ) -> Dict:
        """Retrieve relevant context and generate a grounded Gemini answer with verified citations."""
        t0 = time.perf_counter()

        if not self.vector_store.is_loaded:
            loaded = self.load_index()
            if not loaded:
                return {
                    "question": question,
                    "answer": "",
                    "sources": [],
                    "retrieved_chunks": [],
                    "is_insufficient": False,
                    "top_score": 0.0,
                    "avg_score": 0.0,
                    "latency_sec": round(time.perf_counter() - t0, 3),
                    "error": "No FAISS index found. Click 'Process Documents' to build the knowledge base first.",
                }

        mode = (retrieval_mode or self.config.retrieval_mode or "hybrid").strip().lower()
        active_retriever = self.retriever if mode == "baseline" else self.hybrid_retriever
        retrieval = active_retriever.retrieve(
            query=question,
            top_k=top_k,
            similarity_threshold=similarity_threshold,
        )

        if not retrieval["has_relevant_context"]:
            return {
                "question": question,
                "answer": INSUFFICIENT_INFO_RESPONSE,
                "sources": [],
                "retrieved_chunks": [],
                "is_insufficient": True,
                "top_score": retrieval["top_score"],
                "avg_score": retrieval["avg_score"],
                "model": self.config.gemini_model,
                "retrieval_mode": mode,
                "latency_sec": round(time.perf_counter() - t0, 3),
                "error": None,
            }

        llm_out = self.llm.generate_answer(
            question=question,
            context_text=retrieval["context_text"],
            chat_history=chat_history,
        )

        return {
            "question": question,
            "answer": llm_out["answer"],
            "sources": [] if llm_out["is_insufficient"] else retrieval["sources"],
            "retrieved_chunks": retrieval["results"],
            "is_insufficient": llm_out["is_insufficient"],
            "top_score": retrieval["top_score"],
            "avg_score": retrieval["avg_score"],
            "model": llm_out["model"],
            "latency_sec": round(time.perf_counter() - t0, 3),
            "error": llm_out["error"],
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build or query the Textile RAG FAISS index.")
    parser.add_argument("--build", action="store_true", help="Build and save FAISS index from dataset_manifest.json.")
    parser.add_argument("--ask", type=str, default="", help="Ask a question using the saved FAISS index.")
    parser.add_argument("--top-k", type=int, default=None, help="Override Top-K retrieval count.")
    args = parser.parse_args()

    pipeline = TextileRAGPipeline()
    if args.build:
        summary = pipeline.build_index_from_manifest()
        print("\n=== FAISS INDEX BUILT ===")
        print(f"Indexed Documents : {summary['indexed_documents_count']}")
        print(f"Excluded Documents: {summary['excluded_documents']}")
        print(f"Total Chunks      : {summary['total_chunks']}")
        print(f"Skipped Pages     : {summary['skipped_pages_count']}")
        print(f"Elapsed Time      : {summary['elapsed_seconds']}s")
    elif args.ask:
        result = pipeline.answer_question(args.ask, top_k=args.top_k)
        print(f"\nQuestion: {result['question']}")
        if result["error"]:
            print(f"Error: {result['error']}")
        else:
            print(f"Answer:\n{result['answer']}")
        print(f"\nTop similarity: {result['top_score']} | Latency: {result['latency_sec']}s")
        print("Retrieved Sources:")
        for src in result["sources"] or [
            {"document_id": c["document_id"], "document_name": c["document_name"], "page_number": c["page_number"], "best_score": c["similarity_score"]}
            for c in result["retrieved_chunks"]
        ]:
            print(f"  - [{src['document_id']}] {src['document_name']}, Page {src['page_number']} (sim={src['best_score']})")
    else:
        status = pipeline.get_index_status()
        if not status["ready"] and pipeline.load_index():
            status = pipeline.get_index_status()
        print(json.dumps(status, indent=2))

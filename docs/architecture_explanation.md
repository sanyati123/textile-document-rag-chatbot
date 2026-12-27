# Architecture Explanation — Textile Knowledge Assistant

This document explains the **actual implemented architecture** of the `Document_Based_RAG_Chatbot` project. Visual diagram: [`../architecture/rag_architecture.png`](../architecture/rag_architecture.png).

---

## End-to-End Pipeline Flow

```text
PDF Ingestion
  → Validation & SHA-256 Deduplication
  → Text Extraction (PyMuPDF) + Selective Tesseract OCR Fallback
  → Conservative Text Cleaning & Quality Filtering
  → Page-Faithful Text Chunking (LangChain RecursiveCharacterTextSplitter)
  → Dense Embedding Generation (all-MiniLM-L6-v2, L2-normalized)
  → Local Vector Storage (FAISS IndexFlatIP)
  → Hybrid Retrieval (FAISS Dense + BM25Okapi Keyword via RRF)
  → Relevance Filtering (Similarity Gate 0.45 + Chunk Dedup + Page Diversity)
  → Gemini LLM (gemini-3.5-flash-lite via google-genai SDK)
  → Grounded Answer + Verified Source Citations (or Exact Refusal)
```

---

## Stage-by-Stage Implementation

### 1. PDF Ingestion (`src/document_loader.py`)
- Scans `data/raw/documents/` automatically for `.pdf` files without assuming a fixed document count.
- Sorts canonical filenames ahead of browser-style duplicate suffixes (e.g., ` (1)`).
- Assigns deterministic IDs (`DOC_001`, `DOC_002`, …) and computes SHA-256 hashes.
- Keeps all original PDFs untouched while marking exact duplicates (`DOC_008`) as `is_duplicate: true`, `include_in_index: false`.

### 2. PDF Validation (`src/pdf_validator.py`)
- Opens every PDF with PyMuPDF (`pymupdf`) and executes 9 checks: file open, corruption/encryption/repair flag, page count, selectable text, extraction viability, scanned image area coverage, empty pages, table cell text extraction (`find_tables()`), and special character/encoding anomalies.
- Categorizes each PDF as *Fully extractable*, *Partially extractable*, *Scanned PDF requiring OCR*, *Corrupted or unreadable PDF*, or *Empty or insufficient content*.

### 3. Text Extraction & OCR Fallback (`src/text_extractor.py`, `src/ocr_processor.py`)
- Extracts text page by page with PyMuPDF while preserving `document_id`, `document_name`, `page_number`, `extracted_text`, and `extraction_status`.
- Skips duplicate-excluded documents (`DOC_008`).
- Runs **Tesseract OCR `v5.5.6`** (`--oem 3 --psm 3`, 300 DPI grayscale + autocontrast) **only** on pages with `< 50` selectable characters and embedded images—no `poppler` dependency required.
- Uses `pytesseract.image_to_data` to reconstruct paragraph/line breaks and calculate word-level confidence (`avg_confidence`, `median_confidence`, `low_conf_word_pct`), rating pages *Good*, *Moderate*, *Poor*, or *Unusable*.
- Saves OCR output separately (`data/processed/extracted_text/<DOC_ID>_ocr.txt`) and merges valid OCR text without duplicating snippets.
- Supports `--reuse-existing` so already-extracted pages are not reprocessed.

### 4. Text Cleaning & Quality Filtering (`src/text_cleaner.py`, `src/chunker.py`)
- Detects and strips repeating document headers/footers (top/bottom 2 lines appearing on ≥60% of pages when ≥4 pages) and standalone page numbers.
- Removes control characters, null bytes, soft hyphens, and normalizes PDF ligatures (`ﬁ`→`fi`, `ﬂ`→`fl`) while preserving textile terminology, technical units (`µm`, `°C`, `±`, `×`), tables, and math formulas.
- Reads `data/processed/metadata/dataset_manifest.json` during chunking to:
  - Include only `include_in_index == true` documents (excluding `DOC_008`).
  - Exclude empty pages (`DOC_006` p.2, 8, 10, 12, 14, 16, 64, 82).
  - Exclude poor/empty OCR pages (`DOC_006` p.4 at 39.73% confidence and p.5 empty OCR).

### 5. Text Chunking (`src/chunker.py`)
- Uses LangChain `RecursiveCharacterTextSplitter` with `chunk_size=800` characters and `chunk_overlap=150` characters (configurable via `.env`).
- Separator hierarchy: `["\n\n", "\n", ". ", "; ", ", ", " ", ""]`.
- Splits **page by page** so unrelated pages are never blended.
- Preserves metadata on every chunk: `chunk_id`, `document_id`, `document_name`, `page_number`, `source_type`, `ocr_avg_confidence`, `ocr_quality`, `char_count`, `word_count`, and `content_hash`.
- Produces **1,414 unique chunks** across 9 active PDFs.

### 6. Embedding Generation (`src/embedder.py`)
- Uses `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions) loaded lazily once per process.
- Encodes chunks in batches (`batch_size=64`), deduplicating identical text strings before forward passes.
- L2-normalizes vectors (`normalize_embeddings=True`, `float32`) so inner product equals exact cosine similarity.

### 7. FAISS Vector Database (`src/vector_store.py`)
- Uses local FAISS `IndexFlatIP` stored in `vector_db/`:
  - `textile_rag.faiss` — dense float32 vector index (2.1 MB, 1,414 vectors)
  - `chunks_metadata.pkl` — aligned chunk text & metadata list (968 KB)
  - `index_meta.json` — human-readable index manifest (3.2 KB)
- Reloads cleanly on app restart without re-embedding.
- Supports incremental uploads (`add_chunks()`), skipping chunks whose `content_hash` already exists.

### 8. Retrieval & Relevance Filtering (`src/retriever.py`, `src/hybrid_retriever.py`)
Two interchangeable retrieval modes are wired into `src/rag_pipeline.py` and selectable in the Streamlit sidebar:

- **Baseline Mode (`retrieval_mode="baseline"`):** Dense FAISS Top-K cosine search with `similarity_threshold=0.0` (kept for Phase 3 comparison).
- **Improved Hybrid Mode (`retrieval_mode="hybrid"`, default):**
  1. **Dense FAISS Search:** retrieves Top-25 candidates with exact cosine similarity scores.
  2. **Similarity Relevance Gate (`0.45`):** calibrated from baseline evaluation (answerable min `0.6170` vs. unavailable max `0.3438`). If the best dense similarity `< 0.45`, returns `0` chunks immediately and skips the Gemini API call.
  3. **Sparse BM25Okapi Search:** pure-Python inverted index (`k1=1.5`, `b=0.75`) over all 1,414 chunks using an alphanumeric textile tokenizer that preserves numbers (`840`, `300`, `5`, `8`) and filters stopwords; retrieves Top-25 candidates.
  4. **Reciprocal Rank Fusion (RRF):** fuses dense and sparse candidate ranks (`w_dense=0.55`, `w_bm25=0.45`, `rrf_k=60`) while pruning tail chunks below `0.38` cosine similarity.
  5. **Deduplication & Page Diversity:** removes duplicate `content_hash` entries and applies a soft cap of `max_chunks_per_page=2` when additional distinct pages exist.

### 9. LLM Generation & Citation Handling (`src/llm_handler.py`, `src/rag_pipeline.py`)
- Reads `GEMINI_API_KEY` dynamically from `PROJECT_ROOT / ".env"` via `src/config.py` (`python-dotenv` + `dotenv_values` fallback against empty shell variables). Never hardcodes secrets.
- Uses the official `google-genai` SDK with `gemini-3.5-flash-lite` (`temperature=0.1`, `max_output_tokens=1024`).
- Formats retrieved context with explicit headers: `[Source N | Document: <name> | ID: <id> | Page: <page> | Similarity: <score> | RRF: <score>]`.
- Strict system instruction forbids outside knowledge and requires the exact fallback response when insufficient:
  `"The available textile documents do not contain sufficient information to answer this question."`
- Tightened refusal detection ensures multi-bullet *partial* answers preserve their citations while full refusals return `0` sources and display the amber insufficient-information notice.
- All citations shown in the UI are generated directly from retrieved FAISS chunk metadata—never invented by the LLM.

### 10. Streamlit Frontend (`app.py`)
- Uses `@st.cache_resource` to initialize `TextileRAGPipeline` once and reload `vector_db/` automatically.
- Sidebar: status pill, Gemini connection indicator, document/chunk counters, multi-PDF uploader + **Process Documents** button (reusing Phase 1 validation/OCR/SHA-256 dedup), indexed document list (styled with high-contrast cards for light and dark themes), **Hybrid vs. Baseline** toggle, `Top-K` slider, config summary, and **Clear Chat** button.
- Main area: branded header, welcome card with 4 quick-start prompts, chat history replay, loading spinner, grounded answer display, expandable source details (chunk ID, similarity score, extraction source, OCR confidence, exact text excerpt), and insufficient-information banner.

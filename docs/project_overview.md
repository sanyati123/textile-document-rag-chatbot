# Project Overview — Textile Knowledge Assistant (Document-Based RAG Chatbot)

**Assessment:** LabhTex Consulting LLP | AI/ML Engineer Assessment  
**Project Name:** `Document_Based_RAG_Chatbot`  
**Interface Title:** TEXTILE KNOWLEDGE ASSISTANT  

---

## 1. Problem Statement

Textile professionals, engineers, and researchers regularly work across heterogeneous PDF references—handbooks, academic chapters, scanned historical books, technical pamphlets, and manufacturing guides. Manually searching across hundreds of pages for specific parameters (such as ginning moisture levels, yarn count definitions, fibre compositions, or loom shedding mechanisms) is slow and error-prone.

General-purpose LLMs alone are unsuitable for reliable domain Q&A because they cannot access private document collections, cannot provide verifiable page-level citations, and may confidently hallucinate unsupported facts when information is absent.

---

## 2. Project Objective

Build a modular, local-first Retrieval-Augmented Generation (RAG) chatbot that:

1. Accepts multiple PDF documents as a grounded knowledge base.
2. Validates every document (checking readability, corruption, encryption, scanned pages, empty pages, tables, and encoding issues).
3. Extracts text page by page using PyMuPDF, with Tesseract OCR fallback only where needed.
4. Splits cleaned text into metadata-rich, page-faithful chunks and embeds them locally.
5. Stores and retrieves vectors efficiently using a local FAISS vector database.
6. Combines semantic similarity search with keyword retrieval (BM25) and relevance filtering.
7. Uses Google Gemini (`google-genai` SDK) under strict grounding instructions to answer exclusively from retrieved context.
8. Displays verifiable source document names, IDs, and original page numbers.
9. Explicitly refuses to answer when the uploaded documents do not contain sufficient information.

---

## 3. Why RAG Is Suitable for Textile Document Q&A

- **Traceability:** Textile engineering decisions depend on exact specifications (e.g., 5% cotton ginning moisture, 840 yd/hank cotton count). RAG links every claim directly to a source document name and original page number.
- **Reduced Hallucination:** Strict grounding instructions plus a data-driven relevance threshold (`0.45`) prevent the LLM from inventing figures or pulling from external training memory.
- **Freshness Without Retraining:** New textile PDFs can be uploaded directly through the Streamlit sidebar, validated, chunked, embedded, and appended incrementally to the local FAISS index.
- **Cost & Privacy Control:** Document processing, OCR, chunking, embedding (`all-MiniLM-L6-v2`), and FAISS storage run entirely locally. Only top retrieved snippets and the user query are sent to Gemini when the relevance gate passes.

---

## 4. Technologies Used

| Component | Technology / Library |
| --- | --- |
| Language | Python 3.11 |
| PDF Extraction & Validation | PyMuPDF (`pymupdf`) |
| OCR Fallback | Tesseract OCR (`v5.5.6`) + `pytesseract` + Pillow |
| Text Chunking | LangChain `RecursiveCharacterTextSplitter` |
| Embedding Model | `sentence-transformers/all-MiniLM-L6-v2` (384-d, L2-normalized) |
| Vector Database | FAISS (`faiss-cpu`, `IndexFlatIP`) |
| Hybrid Keyword Retrieval | Pure-Python `BM25Okapi` + Reciprocal Rank Fusion (RRF) |
| LLM & SDK | Google Gemini (`gemini-3.5-flash-lite`) via `google-genai` |
| Frontend UI | Streamlit |
| Configuration | `python-dotenv` (`.env` excluded from submission) |
| Data & Evaluation | Pandas, NumPy, OpenPyXL, Matplotlib |

---

## 5. Dataset Details (Textile & Textile Manufacturing Domain)

- **Raw PDFs Uploaded & Preserved:** 10 PDFs (`28.67 MB`, 544 pages)
- **Exact Duplicate Detected & Excluded:** `DOC_008` (`textile-mathematics-thomas-woodhouse-and-alexander-brand-7957 (1).pdf`), identical SHA-256 hash (`f2c4a48fd0bf66c9...`) to `DOC_007` — both raw files preserved, `DOC_008` marked `include_in_index: false`
- **Active Unique Documents Indexed:** **9 PDFs** (`24.22 MB`, 480 pages)
  1. `DOC_001` — `124. Textile Handbook-1.pdf` (36 pages, 6,027 cleaned words, 148 chunks)
  2. `DOC_002` — `BAPARTIII-SILK.pdf` (3 pages, 539 cleaned words, 5 chunks)
  3. `DOC_003` — `CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf` (12 pages, 3,097 cleaned words, 36 chunks)
  4. `DOC_004` — `introduction-to-textile-fibres-various-authors.pdf` (75 pages, 13,893 cleaned words, 159 chunks)
  5. `DOC_005` — `natural-materials-for-the-textile-industry-alain-stout.pdf` (46 pages, 11,204 cleaned words, 141 chunks)
  6. `DOC_006` — `textile-manufacturing-processes-faheem-uddin-7956.pdf` (100 pages, 27,856 cleaned words, 327 chunks; 10 pages skipped: 8 blank + p.4 poor OCR + p.5 empty OCR)
  7. `DOC_007` — `textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf` (64 pages, 25,247 cleaned words, 218 chunks; 63 scanned pages recovered via Tesseract OCR at `88.76%` avg confidence)
  8. `DOC_009` — `textile-technology-various-authors.pdf` (109 pages, 27,944 cleaned words, 290 chunks)
  9. `DOC_010` — `textile-yarns-cotton-incorporated-7958.pdf` (35 pages, 7,467 cleaned words, 90 chunks)
- **Total Cleaned Corpus:** **123,274 words** (`778,652` characters)
- **Total Indexed Vector Chunks:** **1,414** chunks (`chunk_size=800`, `chunk_overlap=150`)
- **OCR Recovery Summary:** 68 of 69 scanned pages recovered via Tesseract `v5.5.6` (`87.85%` average word confidence)

---

## 6. Major Features Implemented

- **Automated PDF Validation & OCR Recovery:** 9-point PyMuPDF validation, SHA-256 duplicate detection, and selective Tesseract OCR with word-level confidence scoring.
- **Metadata-Rich Page-Faithful Chunking:** Preserves `chunk_id`, `document_id`, `document_name`, `page_number`, `source_type`, and `ocr_quality`; excludes duplicates and poor/failed OCR pages.
- **Local Persistent FAISS Vector Store:** Saves and reloads `textile_rag.faiss` and `chunks_metadata.pkl` without recomputing embeddings; supports incremental upload ingestion.
- **Hybrid Retrieval & Relevance Filtering:** Combines dense FAISS cosine search and BM25Okapi keyword retrieval via Reciprocal Rank Fusion (RRF), removes duplicate chunks, applies a page-diversity guard, and gates off-topic queries at cosine similarity `0.45`.
- **Strict Grounded Gemini Generation:** Enforces context-only answers and verbatim refusal (`"The available textile documents do not contain sufficient information to answer this question."`) when context is insufficient.
- **Interactive Streamlit Interface:** Sidebar PDF upload, **Process Documents** button, live index status (`9` documents, `1,414` chunks), **Hybrid vs. Baseline** retrieval toggle, adjustable `Top-K` slider, expandable source references with similarity scores and excerpts, quick-start prompts, chat history, and **Clear Chat** button.

---

## 7. Three Development Phases

1. **Phase 1 — Project Setup & Dataset Validation:** Built modular loader, 9-point validator, OCR processor, extractor, conservative cleaner, and analyzer. Installed and verified Tesseract `v5.5.6`, recovered 68/69 scanned pages (including 25,247 words in `DOC_007`), resolved exact duplicate `DOC_008`, and produced XLSX + Markdown dataset reports.
2. **Phase 2 — Core RAG Chatbot:** Built config loader, LangChain page-faithful chunker (1,414 chunks), cached `all-MiniLM-L6-v2` embedder, persistent FAISS `IndexFlatIP`, baseline semantic retriever, `google-genai` Gemini handler (`gemini-3.5-flash-lite`), pipeline orchestrator, architecture diagram, and Streamlit UI. Diagnosed and resolved `.env` file placement and deprecated model (`gemini-2.5-flash` → `gemini-3.5-flash-lite`).
3. **Phase 3 — Testing, Evaluation & Retrieval Improvements:** Created 12 document-grounded questions (5 Direct, 4 Multi-Document, 3 Unavailable), ran unchanged baseline evaluation, diagnosed concrete weaknesses (no similarity gate, dense-only misses on `Q04`, repetitive same-page chunks, over-aggressive partial-answer refusal flag), implemented Hybrid BM25 + FAISS RRF + `0.45` threshold + deduplication/page diversity, re-evaluated on the exact same 12 questions and model, generated 5 Matplotlib comparison charts, verified the live app in a browser, and fixed a sidebar dark-mode text contrast issue.

---

## 8. Final Outcome

- **Answer Correctness (Overall, Q01–Q12):** improved from **`87.5%` → `94.6%`** (`+7.1 pp`); Answerable (Q01–Q09) improved **`83.3%` → `92.9%`** (`+9.5 pp`)
- **Citation Accuracy (Overall, Q01–Q12):** improved from **`67.8%` → `77.1%`** (`+9.3 pp`), with **`0` fabricated citations**
- **Retrieval Precision@5 (Doc-level, Q01–Q09):** improved from **`71.1%` → `73.3%`** (`+2.2 pp`)
- **Unavailable Question Handling (Q10–Q12):** maintained **`100.0%`**, while **false-positive chunks sent to Gemini dropped from `5.00` → `0.00` (`-100%`)** and unavailable-query latency dropped **`1.024s` → `0.024s` (`42× faster`)**
- **Average Response Time (All 12 Qs):** improved **`1.470s` → `1.424s`**
- **Notable Trade-offs Recorded Honestly:** Strict page-level Precision@5 shifted `57.8% → 53.3%` and Recall@5 shifted `100.0% → 94.4%` (detailed in `Final_Evaluation_Report.md`).

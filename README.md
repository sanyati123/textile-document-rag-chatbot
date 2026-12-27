# TEXTILE KNOWLEDGE ASSISTANT

**Document-Based Retrieval-Augmented Generation (RAG) Chatbot for Textile Knowledge Retrieval**  
*AI/ML Engineer Assessment — LabhTex Consulting LLP*

---

## Access the Project

- **Live Demo (Streamlit Community Cloud):** https://textile-document-rag-chatbot.streamlit.app
- **GitHub Repository (Public):** https://github.com/sanyati123/textile-document-rag-chatbot
- **Local Setup:** See [Installation Instructions (macOS)](#installation-instructions-macos) below.

---

## Project Overview

**Textile Knowledge Assistant** is a modular, document-grounded RAG chatbot that answers technical questions strictly from a validated corpus of textile and textile manufacturing PDFs. Users interact through a clean Streamlit interface, submit natural-language questions (spanning cotton processing, silk manufacturing, natural and synthetic fibres, yarn spinning, weaving, finishing, testing, and textile mathematics), and receive concise answers backed by **verifiable document names, document IDs, and original page numbers**.

When the indexed documents do not contain enough information to answer a question, the assistant refuses explicitly instead of guessing or relying on outside knowledge.

---

## Problem Statement

Technical knowledge in textile manufacturing is spread across lengthy handbooks, academic chapters, scanned historical books, and reference guides. Manually searching across hundreds of pages for specific parameters—such as ginning moisture requirements, yarn count definitions, or loom shedding mechanisms—is slow and error-prone. Standard LLMs alone cannot inspect private PDF collections, cannot cite exact source pages, and can confidently hallucinate unsupported specifications.

By pairing hybrid retrieval (FAISS dense semantic search + BM25Okapi keyword search) with a strict grounding prompt on Gemini, this system enables fast, traceable, natural-language question answering directly over the validated textile corpus.

---

## Key Features

- **PDF Validation & Processing:** 9-point PyMuPDF validation checking readability, corruption, encryption, scanned image coverage, empty pages, tables, and encoding issues, plus SHA-256 duplicate detection.
- **OCR Fallback:** Selective Tesseract OCR (`v5.5.6`) for scanned PDF pages with word-level confidence scoring and quality filtering.
- **Conservative Text Cleaning:** Strips repeating headers/footers and PDF artifacts while preserving technical textile terms, units, tables, and formulas.
- **Page-Faithful Chunking:** LangChain `RecursiveCharacterTextSplitter` (`chunk_size=800`, `chunk_overlap=150`) preserving `document_id`, `document_name`, `page_number`, `chunk_id`, and `source_type`.
- **Dense Embeddings:** Local `sentence-transformers/all-MiniLM-L6-v2` (384-d, L2-normalized) with batch processing and in-batch deduplication.
- **Local Vector Database:** Pre-built FAISS `IndexFlatIP` (`vector_db/`) reloaded automatically without re-embedding; supports incremental PDF uploads.
- **Hybrid Retrieval (RRF):** Combines FAISS semantic search and pure-Python `BM25Okapi` keyword search using Reciprocal Rank Fusion (`w_dense=0.55`, `w_bm25=0.45`, `rrf_k=60`).
- **Relevance Filtering & Diversity:** Data-driven cosine similarity gate (`0.45`) calibrated from baseline evaluation, duplicate chunk removal, and page-diversity guard (`max_chunks_per_page=2`).
- **Strict Grounded Generation:** Google Gemini (`gemini-3.5-flash-lite` via `google-genai` SDK) answers exclusively from retrieved chunks and refuses verbatim when context is insufficient.
- **Interactive Streamlit UI:** Branded textile-inspired interface with PDF upload, live index status, **Hybrid vs. Baseline** retrieval toggle, adjustable `Top-K` slider, chat history, expandable source citations with similarity scores, and Clear Chat button.

---

## Technology Stack

| Component | Technology | Purpose |
| --- | --- | --- |
| Language | Python 3.11 | Core application and pipeline implementation |
| PDF Extraction & Validation | PyMuPDF (`pymupdf`) | Page-by-page extraction, validation, and rendering for OCR |
| OCR Fallback | Tesseract OCR (`v5.5.6`), `pytesseract`, Pillow | Text recovery for scanned PDF pages *(optional for querying)* |
| Text Chunking | LangChain `RecursiveCharacterTextSplitter` | Configurable, page-faithful overlapping chunks |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` | 384-d L2-normalized semantic vectors |
| Vector Database | FAISS (`faiss-cpu`, `IndexFlatIP`) | Local cosine-similarity vector index |
| Keyword Retrieval | Pure-Python `BM25Okapi` + RRF | Sparse lexical search fused with FAISS results |
| LLM Integration | Google Gemini (`gemini-3.5-flash-lite`) via `google-genai` | Strictly grounded answer synthesis |
| Frontend | Streamlit | Interactive chat UI, uploads, citations, and mode toggle |
| Configuration | `python-dotenv` + Streamlit Secrets | Secure local `.env` and cloud secret management |
| Evaluation & Charts | Pandas, NumPy, OpenPyXL, Matplotlib | Dataset reports, metrics CSVs, and comparison charts |

---

## Architecture

```text
PDF Documents
  ↓
Document Loader & SHA-256 Deduplication
  ↓
Text Extraction (PyMuPDF) & Selective OCR (Tesseract)
  ↓
Text Cleaning & Quality Filtering
  ↓
Page-Faithful Chunking (800 chars / 150 overlap)
  ↓
Sentence Transformer Embeddings (all-MiniLM-L6-v2)
  ↓
FAISS Vector Database (IndexFlatIP)

User Question
  ↓
Query Embedding + Keyword Tokenization
  ↓
Hybrid Retrieval (FAISS Dense + BM25Okapi)
  ↓
Reciprocal Rank Fusion (RRF)
  ↓
Relevance Filtering (Threshold 0.45 + Dedup + Page Diversity)
  ↓
Relevant Context + Strict System Prompt
  ↓
Gemini LLM (gemini-3.5-flash-lite)
  ↓
Grounded Answer with Verified Source Citations (or Refusal)
```

![RAG Architecture](architecture/rag_architecture.png)

Detailed module walkthrough: [`docs/architecture_explanation.md`](docs/architecture_explanation.md)

---

## Dataset Information

- **Original textile PDFs processed:** 10 (`28.67 MB`, 544 total pages)
- **Exact duplicate excluded:** `DOC_008` (`textile-mathematics-thomas-woodhouse-and-alexander-brand-7957 (1).pdf`, identical SHA-256 to `DOC_007`)
- **Unique active documents indexed:** **9** (`24.22 MB`, **480 active pages**, **471 successfully extracted pages**)
- **OCR recovered:** **68 / 69** scanned pages via Tesseract `v5.5.6` (`87.85%` average word confidence; `DOC_007` recovered **25,247** cleaned words)
- **Pages excluded from FAISS:** 8 empty divider pages + `DOC_006` p.4 (poor OCR, `39.73%`) + `DOC_006` p.5 (empty OCR)
- **Cleaned corpus:** **123,274 words** (`778,652` characters)
- **Indexed chunks in `vector_db/`:** **1,414** chunks (`384-d` L2-normalized vectors)
- **Embedding model:** `sentence-transformers/all-MiniLM-L6-v2`

> **Note:** Raw source PDFs (`data/raw/documents/`) are excluded from this repository to keep it lightweight. All processed text outputs, metadata, dataset summary reports, and the complete pre-built FAISS index (`vector_db/`, `3.02 MB`) are included so the chatbot runs immediately after cloning.

Full report: [`docs/dataset_summary_report.md`](docs/dataset_summary_report.md) · Excel report: [`data/reports/dataset_summary_report.xlsx`](data/reports/dataset_summary_report.xlsx)

---

## Repository Structure

```text
textile-document-rag-chatbot/
├── app.py                          # Streamlit entry point (TEXTILE KNOWLEDGE ASSISTANT)
├── src/                            # Modular Phase 1, 2, & 3 Python modules (14 files)
├── data/
│   ├── processed/                  # Extracted, OCR, cleaned text & metadata JSONs
│   └── reports/                    # Dataset summary reports (.md & .xlsx)
├── vector_db/                      # Pre-built FAISS index & aligned chunk metadata
├── evaluation/                     # 12 test questions, runner, CSVs, report & 5 charts
├── architecture/                   # rag_architecture.png
├── screenshots/                    # 5 verified live chatbot screenshots
├── docs/                           # Project overview, architecture, dataset & eval docs
├── requirements.txt
├── README.md
├── .env.example
└── .gitignore
```

---

## Installation Instructions (macOS)

```bash
git clone https://github.com/sanyati123/textile-document-rag-chatbot.git
cd textile-document-rag-chatbot
python3.11 -m venv .venv
source .venv/bin/activate
python3 -m pip install --upgrade pip
pip install -r requirements.txt
```

**Optional (only required to OCR newly uploaded scanned PDFs, not for querying the pre-built index):**

```bash
brew install tesseract
```

---

## Environment Configuration

### Local Development (`.env`)

```bash
cp .env.example .env
```

Edit `.env` and add your own Google Gemini API key (never commit `.env`):

```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
CHUNK_SIZE=800
CHUNK_OVERLAP=150
TOP_K=5
```

### Streamlit Community Cloud (Secrets)

Under **App Settings → Secrets**, add:

```toml
GEMINI_API_KEY = "your_gemini_api_key_here"
```

---

## Run the Application

```bash
streamlit run app.py
```

The app launches locally at `http://localhost:8501` and reloads the pre-built FAISS index from `vector_db/` automatically.

To run the reproducible 12-question evaluation suite:

```bash
python evaluation/evaluate_rag.py --mode baseline --top-k 5
python evaluation/evaluate_rag.py --mode improved --top-k 5
```

---

## Evaluation Summary (12 Grounded Questions)

Evaluated identically across baseline and improved configurations using `gemini-3.5-flash-lite` and `top_k=5` (**5 Direct**, **4 Multi-Document**, **3 Unavailable**):

| Metric | Baseline (FAISS only, `thr=0.0`) | Improved (Hybrid BM25+FAISS, `thr=0.45`) | Change |
| --- | --- | --- | --- |
| Retrieval Precision@5 (Doc-level, Q01–Q09) | `71.1%` (`0.7111`) | **`73.3%` (`0.7333`)** | **+2.2 pp** |
| Retrieval Precision@5 (Page-level, Q01–Q09) | `57.8%` (`0.5778`) | `53.3%` (`0.5333`) | -4.4 pp |
| Retrieval Recall@5 (Doc-level, Q01–Q09) | `100.0%` (`1.0000`) | `94.4%` (`0.9444`) | -5.6 pp |
| Answer Correctness (Overall, Q01–Q12) | `87.5%` (`0.8750`) | **`94.6%` (`0.9464`)** | **+7.1 pp** |
| Answer Correctness (Answerable, Q01–Q09) | `83.3%` (`0.8333`) | **`92.9%` (`0.9286`)** | **+9.5 pp** |
| Citation Accuracy (Overall, Q01–Q12) | `67.8%` (`0.6778`) | **`77.1%` (`0.7708`)** | **+9.3 pp** |
| Unavailable Question Handling (Q10–Q12) | `100.0%` (`1.0000`) | **`100.0%` (`1.0000`)** | 0.0 pp |
| False-Positive Chunks (Unavailable Q10–Q12) | `5.00` chunks/q | **`0.00` chunks/q** | **-100%** |
| Fabricated Citations | `0` | **`0`** | 0 |
| Average Response Time (All 12 Qs) | `1.470s` | **`1.424s`** | **-3.1%** |
| Average Response Time (Unavailable Q10–Q12) | `1.024s` | **`0.024s`** | **-97.7% (42× faster)** |

**Key Trade-offs:** Hybrid search resolved the baseline `Q04` open-end rotor spinning failure (`0.0 → 1.0` correctness & citation accuracy) and eliminated 100% of irrelevant context on unavailable questions. Strict page-level Precision@5 dipped slightly due to the `max_chunks_per_page=2` diversity cap (`Q01`), and multi-document Recall@5 shifted on `Q07` because BM25 favored strong keyword density in `DOC_004` (while keeping `Ans=1.0`). Full analysis and charts: [`evaluation/final_evaluation_report.md`](evaluation/final_evaluation_report.md).

---

## Live Application Screenshots

### 1. Branded UI, Sidebar Index Status & Cotton Processing Q&A
![UI Overview & Cotton Processing](screenshots/01_Cotton_Processing_UI_Overview.png)

### 2. Direct Question — Silk Production (*Bombyx mori*, Reeling & Source)
![Silk Production](screenshots/02_Silk_Production_Direct_Question.png)

### 3. Multi-Document Question — Natural vs. Synthetic Fibres
![Natural vs Synthetic Fibres](screenshots/03_Natural_vs_Synthetic_Fibres.png)

### 4. Source Citations & Unavailable-Information Refusal
![Source Citations & Refusal](screenshots/05_Source_Citations_and_Unavailable_Refusal.png)

---

## Limitations

- **Corpus Dependency:** Answers are strictly constrained to the 9 indexed textile documents; missing topics or stages are explicitly noted as unavailable.
- **OCR Noise on Historical Scans:** Tesseract achieved `88.76%` average confidence on the 1920 *Textile Mathematics* PDF (`DOC_007`), though complex stacked fractions and superscripts can still contain minor character errors.
- **Chunk Boundary Splitting:** Fixed `800`-character windows can occasionally split closely related definitions across adjacent chunks (observed on `Q02`).
- **Retrieval Trade-offs:** The `0.45` similarity threshold is empirically calibrated for `all-MiniLM-L6-v2` on this corpus and may require recalibration for other domains or heavily paraphrased queries.
- **External LLM Dependency:** Requires a valid `GEMINI_API_KEY` for grounded answer generation.

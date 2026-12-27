"""
Centralized Configuration Module (Phase 2)

Loads environment variables from `.env` (if present) using python-dotenv and
exposes all adjustable RAG pipeline paths and hyperparameters in one place.
Never hardcode API keys or credentials here.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Tuple

from dotenv import dotenv_values, load_dotenv

# Resolve project root relative to src/ so scripts work from any CWD.
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
ENV_FILE_PATH: Path = PROJECT_ROOT / ".env"

# Load .env file if it exists (does not override already-exported env vars).
load_dotenv(ENV_FILE_PATH, override=False)

DATA_DIR: Path = PROJECT_ROOT / "data"
RAW_DOCS_DIR: Path = DATA_DIR / "raw" / "documents"
PROCESSED_DIR: Path = DATA_DIR / "processed"
EXTRACTED_TEXT_DIR: Path = PROCESSED_DIR / "extracted_text"
CLEANED_TEXT_DIR: Path = PROCESSED_DIR / "cleaned_text"
METADATA_DIR: Path = PROCESSED_DIR / "metadata"
REPORTS_DIR: Path = DATA_DIR / "reports"
MANIFEST_PATH: Path = METADATA_DIR / "dataset_manifest.json"

VECTOR_DB_DIR: Path = PROJECT_ROOT / "vector_db"
FAISS_INDEX_PATH: Path = VECTOR_DB_DIR / "textile_rag.faiss"
CHUNKS_METADATA_PATH: Path = VECTOR_DB_DIR / "chunks_metadata.pkl"
INDEX_META_PATH: Path = VECTOR_DB_DIR / "index_meta.json"

ARCHITECTURE_DIR: Path = PROJECT_ROOT / "architecture"
LOGS_DIR: Path = PROJECT_ROOT / "logs"

# Exact required fallback response when retrieved context is insufficient.
INSUFFICIENT_INFO_RESPONSE: str = (
    "The available textile documents do not contain sufficient information to answer this question."
)

# OCR quality levels excluded from RAG indexing (prevents embedding OCR noise).
EXCLUDED_OCR_QUALITIES: Tuple[str, ...] = ("Poor", "Unusable", "Failed", "Unavailable")
EXCLUDED_SOURCE_TYPES: Tuple[str, ...] = (
    "empty",
    "failed",
    "ocr_empty",
    "ocr_poor",
    "ocr_failed",
    "ocr_unavailable",
    "ocr_disabled",
)


def _get_int_env(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _get_float_env(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _read_streamlit_secret(name: str) -> str:
    """Safely read a secret from Streamlit Community Cloud `st.secrets` when available."""
    try:
        import streamlit as st

        val = st.secrets.get(name, "")
        return str(val).strip() if val is not None else ""
    except Exception:  # noqa: BLE001
        return ""


@dataclass(frozen=True)
class RAGConfig:
    """Adjustable configuration container for the RAG pipeline."""

    chunk_size: int = _get_int_env("CHUNK_SIZE", 800)
    chunk_overlap: int = _get_int_env("CHUNK_OVERLAP", 150)
    embedding_model: str = os.getenv(
        "EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
    ).strip()
    embedding_batch_size: int = _get_int_env("EMBEDDING_BATCH_SIZE", 64)
    top_k: int = _get_int_env("TOP_K", 5)
    # Baseline dense retriever threshold stays 0.0 for Phase 3 comparison.
    similarity_threshold: float = _get_float_env("SIMILARITY_THRESHOLD", 0.0)
    # Data-driven hybrid threshold derived from baseline score gap (0.344 vs 0.617).
    hybrid_similarity_threshold: float = _get_float_env("HYBRID_SIMILARITY_THRESHOLD", 0.45)
    retrieval_mode: str = os.getenv("RETRIEVAL_MODE", "hybrid").strip().lower()
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    gemini_temperature: float = _get_float_env("GEMINI_TEMPERATURE", 0.1)
    max_output_tokens: int = _get_int_env("GEMINI_MAX_OUTPUT_TOKENS", 1024)
    min_chunk_chars: int = _get_int_env("MIN_CHUNK_CHARS", 25)

    @property
    def gemini_api_key(self) -> str:
        """
        Read Gemini API key dynamically without caching secrets.

        Priority:
        1. Process environment variables (`GEMINI_API_KEY` / `GOOGLE_API_KEY`)
        2. Local project `.env` file
        3. Streamlit Community Cloud secrets (`st.secrets`)
        """
        load_dotenv(ENV_FILE_PATH, override=False)
        env_key = os.getenv("GEMINI_API_KEY", "").strip() or os.getenv("GOOGLE_API_KEY", "").strip()
        if env_key and env_key != "your_gemini_api_key_here":
            return env_key
        if ENV_FILE_PATH.exists():
            file_vals = dotenv_values(ENV_FILE_PATH)
            file_key = (file_vals.get("GEMINI_API_KEY") or file_vals.get("GOOGLE_API_KEY") or "").strip()
            if file_key and file_key != "your_gemini_api_key_here":
                return file_key
        secret_key = _read_streamlit_secret("GEMINI_API_KEY") or _read_streamlit_secret("GOOGLE_API_KEY")
        if secret_key and secret_key != "your_gemini_api_key_here":
            return secret_key
        return ""


DEFAULT_CONFIG = RAGConfig()

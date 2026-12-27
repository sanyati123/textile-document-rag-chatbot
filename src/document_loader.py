"""
Document Loader Module (Phase 1)

Handles project path resolution, logging configuration, automatic discovery
of uploaded PDF documents in data/raw/documents/, deterministic document ID
assignment (preferring canonical filenames over ` (1)` browser copies), and
SHA-256 fingerprinting for exact duplicate detection.

Original PDF files are never modified, moved, or deleted.
"""

from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# Base directory resolved relative to this file so scripts work from any CWD.
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent

DATA_DIR: Path = PROJECT_ROOT / "data"
RAW_DOCS_DIR: Path = DATA_DIR / "raw" / "documents"
PROCESSED_DIR: Path = DATA_DIR / "processed"
EXTRACTED_TEXT_DIR: Path = PROCESSED_DIR / "extracted_text"
CLEANED_TEXT_DIR: Path = PROCESSED_DIR / "cleaned_text"
METADATA_DIR: Path = PROCESSED_DIR / "metadata"
REPORTS_DIR: Path = DATA_DIR / "reports"
LOGS_DIR: Path = PROJECT_ROOT / "logs"

# Matches browser-style duplicate suffixes like " (1)", " (2)", "-copy".
DUPLICATE_SUFFIX_RE = re.compile(r"\s+\(\d+\)$")


def ensure_project_directories() -> None:
    """Ensure all required Phase 1 directories exist."""
    for directory in (
        RAW_DOCS_DIR,
        EXTRACTED_TEXT_DIR,
        CLEANED_TEXT_DIR,
        METADATA_DIR,
        REPORTS_DIR,
        LOGS_DIR,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def setup_logging(log_filename: str = "phase1_pipeline.log", level: int = logging.INFO) -> logging.Logger:
    """Configure console and file logging for Phase 1 modules."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOGS_DIR / log_filename

    logger = logging.getLogger("textile_rag_phase1")
    logger.setLevel(level)

    if not logger.handlers:
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setLevel(level)
        file_handler.setFormatter(formatter)

        console_handler = logging.StreamHandler()
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)

        logger.addHandler(file_handler)
        logger.addHandler(console_handler)

    return logger


def compute_sha256(file_path: Path, chunk_size: int = 65536) -> str:
    """Compute SHA-256 hex digest of a file for exact duplicate detection."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def format_file_size(size_bytes: int) -> str:
    """Format byte size into a human-readable string."""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 ** 2:
        return f"{size_bytes / 1024:.2f} KB"
    if size_bytes < 1024 ** 3:
        return f"{size_bytes / (1024 ** 2):.2f} MB"
    return f"{size_bytes / (1024 ** 3):.2f} GB"


def generate_document_id(index: int) -> str:
    """Generate a deterministic, sortable document ID (e.g., DOC_001)."""
    return f"DOC_{index:03d}"


def _canonical_sort_key(path: Path) -> Tuple[str, int, str]:
    """
    Sort PDFs alphabetically by normalized stem, placing original filenames
    (without trailing ` (1)`) BEFORE browser-downloaded duplicate copies.
    """
    stem = path.stem.lower()
    has_dup_suffix = 1 if DUPLICATE_SUFFIX_RE.search(stem) else 0
    base_stem = DUPLICATE_SUFFIX_RE.sub("", stem).strip()
    return (base_stem, has_dup_suffix, path.name.lower())


def discover_pdfs(directory: Optional[Path] = None, recursive: bool = True) -> List[Dict]:
    """
    Automatically detect all PDF files inside the raw documents directory,
    flagging exact SHA-256 duplicates while keeping all original files intact.

    The canonical copy is assigned `is_duplicate=False, include_in_index=True`.
    Subsequent identical copies are marked `is_duplicate=True, duplicate_of=<DOC_ID>,
    include_in_index=False`.
    """
    logger = logging.getLogger("textile_rag_phase1")
    target_dir = Path(directory) if directory is not None else RAW_DOCS_DIR

    if not target_dir.exists():
        logger.warning("Raw documents directory does not exist: %s", target_dir)
        return []

    pattern = "**/*" if recursive else "*"
    all_files = sorted(p for p in target_dir.glob(pattern) if p.is_file())

    pdf_files: List[Path] = []
    non_pdf_files: List[Path] = []

    for file_path in all_files:
        if file_path.name.startswith("."):
            continue
        if file_path.suffix.lower() == ".pdf":
            pdf_files.append(file_path)
        else:
            non_pdf_files.append(file_path)

    if non_pdf_files:
        logger.warning(
            "Skipped %d non-PDF file(s) in %s: %s",
            len(non_pdf_files),
            target_dir,
            ", ".join(p.name for p in non_pdf_files),
        )

    pdf_files.sort(key=_canonical_sort_key)

    documents: List[Dict] = []
    seen_hashes: Dict[str, str] = {}

    for idx, pdf_path in enumerate(pdf_files, start=1):
        doc_id = generate_document_id(idx)
        stat = pdf_path.stat()
        try:
            rel_path = pdf_path.resolve().relative_to(PROJECT_ROOT).as_posix()
        except ValueError:
            rel_path = pdf_path.name

        try:
            sha256 = compute_sha256(pdf_path)
        except OSError as exc:
            logger.error("Failed to hash %s: %s", pdf_path.name, exc)
            sha256 = ""

        is_duplicate = False
        duplicate_of: Optional[str] = None
        if sha256:
            if sha256 in seen_hashes:
                is_duplicate = True
                duplicate_of = seen_hashes[sha256]
                logger.info(
                    "Marked %s (%s) as exact SHA-256 duplicate of %s (excluded from processing & indexing; raw file kept).",
                    doc_id,
                    pdf_path.name,
                    duplicate_of,
                )
            else:
                seen_hashes[sha256] = doc_id

        documents.append(
            {
                "document_id": doc_id,
                "filename": pdf_path.name,
                "file_path": str(pdf_path.resolve()),
                "relative_path": rel_path,
                "file_size_bytes": stat.st_size,
                "file_size_mb": round(stat.st_size / (1024 ** 2), 4),
                "file_size_display": format_file_size(stat.st_size),
                "sha256": sha256,
                "is_duplicate": is_duplicate,
                "duplicate_of": duplicate_of,
                "include_in_index": not is_duplicate,
            }
        )

    active_count = sum(1 for d in documents if d["include_in_index"])
    dup_count = len(documents) - active_count
    logger.info(
        "Discovered %d PDF document(s) in %s (%d unique active, %d duplicate excluded)",
        len(documents),
        target_dir,
        active_count,
        dup_count,
    )
    return documents


if __name__ == "__main__":
    setup_logging()
    found = discover_pdfs()
    if not found:
        print(f"No PDF files found in {RAW_DOCS_DIR}. Please upload PDFs and re-run.")
    else:
        for doc in found:
            dup_tag = f" [DUPLICATE OF {doc['duplicate_of']}]" if doc["is_duplicate"] else ""
            print(f"{doc['document_id']} | {doc['filename']} | {doc['file_size_display']}{dup_tag}")

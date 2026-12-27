"""
Document Chunker Module (Phase 2)

Reads the validated Phase 1 dataset (`dataset_manifest.json` + cleaned page metadata),
enforces all inclusion & quality filters:
- Only documents with `include_in_index == True` (excludes duplicate DOC_008)
- Excludes poor/unusable/failed OCR pages (e.g., DOC_006 p.4 and p.5)
- Excludes empty pages
- Preserves all cleanly extracted content and original page numbers

Splits text page-by-page using LangChain `RecursiveCharacterTextSplitter`
(default: chunk_size=800, chunk_overlap=150) so unrelated pages are never mixed
and every chunk retains exact metadata:
- chunk_id
- document_id
- document_name
- page_number
- source_type
- ocr_quality
- chunk_text
- content_hash (for deduplication & incremental indexing)
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from langchain_text_splitters import RecursiveCharacterTextSplitter

from config import (
    DEFAULT_CONFIG,
    EXCLUDED_OCR_QUALITIES,
    EXCLUDED_SOURCE_TYPES,
    MANIFEST_PATH,
    METADATA_DIR,
)

logger = logging.getLogger("textile_rag_phase2")

# Smart separator hierarchy preserves paragraphs & headings before falling back to sentences/words.
TEXTILE_SEPARATORS: List[str] = ["\n\n", "\n", ". ", "; ", ", ", " ", ""]

# Explicit safety guardrails matching approved Phase 1 manual inspection findings.
EXPLICIT_EXCLUDED_DOC_PAGES: Dict[str, set[int]] = {
    "DOC_006": {4, 5},  # p.4 poor OCR decorative graphic, p.5 empty OCR graphic
}


def compute_chunk_hash(text: str, doc_id: str, page_number: int) -> str:
    """Stable content fingerprint to prevent duplicate chunks in FAISS."""
    normalized = re.sub(r"\s+", " ", text.strip().lower())
    payload = f"{doc_id}|{page_number}|{normalized}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:20]


def _should_skip_page(doc_id: str, page: Dict) -> Tuple[bool, str]:
    """Check whether a cleaned page should be excluded from chunking/indexing."""
    page_num = page.get("page_number")
    if page_num in EXPLICIT_EXCLUDED_DOC_PAGES.get(doc_id, set()):
        return True, f"explicitly excluded poor/failed OCR page ({doc_id} p.{page_num})"

    source_type = (page.get("source_type") or "").strip().lower()
    if source_type in EXCLUDED_SOURCE_TYPES:
        return True, f"excluded source_type='{source_type}'"

    ocr_quality = page.get("ocr_quality")
    if ocr_quality in EXCLUDED_OCR_QUALITIES:
        return True, f"excluded ocr_quality='{ocr_quality}'"

    text = (page.get("cleaned_text") or "").strip()
    if not text:
        return True, "empty cleaned text"

    return False, ""


def _create_splitter(chunk_size: int, chunk_overlap: int) -> RecursiveCharacterTextSplitter:
    """Instantiate LangChain RecursiveCharacterTextSplitter with validated params."""
    if chunk_overlap >= chunk_size:
        raise ValueError(f"chunk_overlap ({chunk_overlap}) must be smaller than chunk_size ({chunk_size}).")
    return RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len,
        separators=TEXTILE_SEPARATORS,
        keep_separator=True,
    )


def chunk_single_document(
    cleaned_metadata: Dict,
    chunk_size: int = DEFAULT_CONFIG.chunk_size,
    chunk_overlap: int = DEFAULT_CONFIG.chunk_overlap,
    min_chunk_chars: int = DEFAULT_CONFIG.min_chunk_chars,
) -> Tuple[List[Dict], List[Dict]]:
    """
    Split a single active document's cleaned pages into metadata-rich chunks.

    Returns
    -------
    tuple[list[dict], list[dict]]
        (chunks, skipped_pages_report)
    """
    doc_id = cleaned_metadata["document_id"]
    doc_name = cleaned_metadata["document_name"]
    splitter = _create_splitter(chunk_size, chunk_overlap)

    chunks: List[Dict] = []
    skipped: List[Dict] = []
    seen_hashes: set[str] = set()
    chunk_seq = 0

    for page in cleaned_metadata.get("pages", []):
        page_num = int(page["page_number"])
        skip, reason = _should_skip_page(doc_id, page)
        if skip:
            skipped.append({"document_id": doc_id, "document_name": doc_name, "page_number": page_num, "reason": reason})
            continue

        page_text = (page.get("cleaned_text") or "").strip()
        raw_splits = splitter.split_text(page_text)

        for split_text in raw_splits:
            piece = split_text.strip()
            if len(piece) < min_chunk_chars:
                continue

            chash = compute_chunk_hash(piece, doc_id, page_num)
            if chash in seen_hashes:
                continue
            seen_hashes.add(chash)

            chunk_seq += 1
            chunk_id = f"{doc_id}_P{page_num:03d}_C{chunk_seq:04d}"
            chunks.append(
                {
                    "chunk_id": chunk_id,
                    "document_id": doc_id,
                    "document_name": doc_name,
                    "page_number": page_num,
                    "source_type": page.get("source_type", "pymupdf"),
                    "ocr_avg_confidence": page.get("ocr_avg_confidence"),
                    "ocr_quality": page.get("ocr_quality"),
                    "char_count": len(piece),
                    "word_count": len(piece.split()),
                    "content_hash": chash,
                    "chunk_text": piece,
                }
            )

    return chunks, skipped


def load_and_chunk_dataset(
    manifest_path: Optional[Path] = None,
    chunk_size: int = DEFAULT_CONFIG.chunk_size,
    chunk_overlap: int = DEFAULT_CONFIG.chunk_overlap,
    min_chunk_chars: int = DEFAULT_CONFIG.min_chunk_chars,
) -> Tuple[List[Dict], Dict]:
    """
    Read `dataset_manifest.json`, filter to `include_in_index == True` documents,
    load cleaned page metadata, and produce page-faithful chunks.

    Returns
    -------
    tuple[list[dict], dict]
        (all_chunks, summary_stats)
    """
    target_manifest = Path(manifest_path) if manifest_path is not None else MANIFEST_PATH
    if not target_manifest.exists():
        raise FileNotFoundError(
            f"Dataset manifest not found at {target_manifest}. Run Phase 1 (src/dataset_analyzer.py) first."
        )

    manifest = json.loads(target_manifest.read_text(encoding="utf-8"))
    all_chunks: List[Dict] = []
    skipped_pages: List[Dict] = []
    excluded_docs: List[str] = []
    included_docs: List[Dict] = []

    for doc_entry in manifest.get("documents", []):
        doc_id = doc_entry["document_id"]
        doc_name = doc_entry["filename"]

        if not doc_entry.get("include_in_index", False) or doc_entry.get("is_duplicate", False):
            excluded_docs.append(f"{doc_id} ({doc_name})")
            logger.info("Skipping excluded/duplicate document: %s (%s)", doc_id, doc_name)
            continue

        cleaned_meta_path = METADATA_DIR / f"{doc_id}_cleaned_metadata.json"
        if not cleaned_meta_path.exists():
            logger.warning("Cleaned metadata missing for %s at %s", doc_id, cleaned_meta_path)
            continue

        cleaned_meta = json.loads(cleaned_meta_path.read_text(encoding="utf-8"))
        doc_chunks, doc_skipped = chunk_single_document(
            cleaned_metadata=cleaned_meta,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            min_chunk_chars=min_chunk_chars,
        )
        all_chunks.extend(doc_chunks)
        skipped_pages.extend(doc_skipped)
        included_docs.append(
            {
                "document_id": doc_id,
                "document_name": doc_name,
                "page_count": cleaned_meta.get("page_count", 0),
                "cleaned_words": cleaned_meta.get("total_cleaned_words", 0),
                "chunk_count": len(doc_chunks),
                "skipped_pages_count": len(doc_skipped),
            }
        )
        logger.info(
            "Chunked %s (%s): %d chunk(s), %d page(s) skipped",
            doc_id,
            doc_name,
            len(doc_chunks),
            len(doc_skipped),
        )

    summary = {
        "chunk_size": chunk_size,
        "chunk_overlap": chunk_overlap,
        "indexed_documents_count": len(included_docs),
        "excluded_documents": excluded_docs,
        "total_chunks": len(all_chunks),
        "skipped_pages_count": len(skipped_pages),
        "skipped_pages": skipped_pages,
        "documents": included_docs,
    }
    return all_chunks, summary


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-8s | %(message)s")
    chunks, info = load_and_chunk_dataset()
    print(f"Indexed docs : {info['indexed_documents_count']}")
    print(f"Excluded docs: {info['excluded_documents']}")
    print(f"Total chunks : {info['total_chunks']}")
    print(f"Skipped pages: {info['skipped_pages_count']}")
    for s in info["skipped_pages"]:
        print(f"  - {s['document_id']} p.{s['page_number']}: {s['reason']}")

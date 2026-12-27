"""
Text Cleaner Module (Phase 1)

Performs conservative, domain-safe cleaning of extracted PDF text (including
merged OCR text when normal extraction was insufficient):
- Removes repeated page headers and footers when reliably identifiable.
- Removes extraction artifacts (null bytes, stray control chars, zero-width chars).
- Normalizes common PDF ligatures (ﬁ -> fi, ﬂ -> fl) while keeping math & unit symbols.
- Safely joins words split across line endings.
- Preserves paragraphs, headings, tables, textile terminology, and math formulas.
- Marks duplicate-excluded documents explicitly so Phase 2 skips them.
"""

from __future__ import annotations

import json
import logging
import re
from collections import Counter
from typing import Dict, List, Set, Tuple

from document_loader import CLEANED_TEXT_DIR, METADATA_DIR, setup_logging

LIGATURE_MAP = {
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\ufb05": "st",
    "\ufb06": "st",
    "\u00a0": " ",
    "\u200b": "",
    "\u200c": "",
    "\u200d": "",
    "\ufeff": "",
}

CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
SOFT_HYPHEN_RE = re.compile(r"\u00ad")
REPLACEMENT_CHAR_RE = re.compile(r"\ufffd+")
LINE_HYPHEN_RE = re.compile(r"([a-z])-\n([a-z])")
STANDALONE_PAGE_NUM_RE = re.compile(
    r"^\s*(?:[-–—]*\s*\d{1,4}\s*[-–—]*|page\s+\d+(?:\s+of\s+\d+)?|\d+\s*/\s*\d+)\s*$",
    re.IGNORECASE,
)
NUMBER_NORM_RE = re.compile(r"\b\d+\b")
TABLE_ROW_RE = re.compile(r"(\|.*\||\S+\s{3,}\S+\s{3,}\S+)")
MULTI_BLANK_RE = re.compile(r"\n{3,}")
PROSE_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")


def _normalize_line_for_hf(line: str) -> str:
    """Normalize a candidate header/footer line by replacing numbers."""
    norm = NUMBER_NORM_RE.sub("#", line.strip().lower())
    return re.sub(r"\s+", " ", norm)


def detect_repeating_headers_footers(pages_text: List[str], min_pages: int = 4, threshold: float = 0.6) -> Tuple[Set[str], Set[str]]:
    """Identify repeating headers/footers appearing across most pages of a document."""
    non_empty_pages = [p for p in pages_text if p and p.strip()]
    total_pages = len(non_empty_pages)
    if total_pages < min_pages:
        return set(), set()

    header_counts: Counter[str] = Counter()
    footer_counts: Counter[str] = Counter()

    for page_text in non_empty_pages:
        lines = [ln.strip() for ln in page_text.splitlines() if ln.strip()]
        if not lines:
            continue
        top_candidates = {_normalize_line_for_hf(ln) for ln in lines[:2] if len(ln) <= 140}
        bottom_candidates = {_normalize_line_for_hf(ln) for ln in lines[-2:] if len(ln) <= 140}
        header_counts.update(top_candidates)
        footer_counts.update(bottom_candidates)

    min_occurrences = max(3, int(total_pages * threshold))
    headers = {cand for cand, cnt in header_counts.items() if cnt >= min_occurrences and len(cand) >= 3}
    footers = {cand for cand, cnt in footer_counts.items() if cnt >= min_occurrences and len(cand) >= 3}
    return headers, footers


def _remove_hf_from_page(
    page_text: str,
    header_patterns: Set[str],
    footer_patterns: Set[str],
) -> Tuple[str, int]:
    """Strip matched repeating headers/footers and standalone page numbers at edges."""
    lines = page_text.splitlines()
    if not lines:
        return "", 0

    non_empty_indices = [idx for idx, ln in enumerate(lines) if ln.strip()]
    drop_indices: Set[int] = set()

    for idx in non_empty_indices[:2]:
        ln = lines[idx]
        if _normalize_line_for_hf(ln) in header_patterns or STANDALONE_PAGE_NUM_RE.match(ln):
            drop_indices.add(idx)

    for idx in non_empty_indices[-2:]:
        ln = lines[idx]
        if _normalize_line_for_hf(ln) in footer_patterns or STANDALONE_PAGE_NUM_RE.match(ln):
            drop_indices.add(idx)

    if drop_indices:
        lines = [ln for idx, ln in enumerate(lines) if idx not in drop_indices]

    return "\n".join(lines), len(drop_indices)


def _looks_like_heading(line: str) -> bool:
    """Heuristic check to preserve headings on their own lines."""
    stripped = line.strip()
    if not stripped or len(stripped) > 100:
        return False
    if re.match(r"^(?:chapter\s+\d+|section\s+\d+|\d+(?:\.\d+){0,3}[\.)]?\s+[A-Z])", stripped, re.IGNORECASE):
        return True
    letters = [c for c in stripped if c.isalpha()]
    if len(letters) >= 3 and all(c.isupper() for c in letters) and not stripped.endswith("."):
        return True
    return False


def _clean_single_page_text(text: str) -> str:
    """Apply conservative extraction artifact cleanup while keeping structure & math intact."""
    if not text:
        return ""

    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")

    for old, new in LIGATURE_MAP.items():
        if old in cleaned:
            cleaned = cleaned.replace(old, new)

    cleaned = SOFT_HYPHEN_RE.sub("", cleaned)
    cleaned = CONTROL_CHARS_RE.sub("", cleaned)
    cleaned = REPLACEMENT_CHAR_RE.sub("", cleaned)
    cleaned = LINE_HYPHEN_RE.sub(r"\1\2", cleaned)

    processed_lines: List[str] = []
    for raw_line in cleaned.splitlines():
        if TABLE_ROW_RE.search(raw_line):
            processed_lines.append(raw_line.rstrip())
            continue

        line = raw_line.strip()
        if not line:
            processed_lines.append("")
            continue

        line = PROSE_MULTI_SPACE_RE.sub(" ", line)
        if _looks_like_heading(line) and processed_lines and processed_lines[-1] != "":
            processed_lines.append("")
        processed_lines.append(line)

    result = "\n".join(processed_lines)
    return MULTI_BLANK_RE.sub("\n\n", result).strip()


def clean_document_record(extraction_record: Dict, save_outputs: bool = True) -> Dict:
    """Clean extracted text (incorporating merged OCR text) for one document."""
    logger = logging.getLogger("textile_rag_phase1")
    doc_id = extraction_record["document_id"]
    doc_name = extraction_record["document_name"]
    is_duplicate = bool(extraction_record.get("is_duplicate", False))
    duplicate_of = extraction_record.get("duplicate_of")
    include_in_index = bool(extraction_record.get("include_in_index", not is_duplicate))

    cleaned_record: Dict = {
        "document_id": doc_id,
        "document_name": doc_name,
        "is_duplicate": is_duplicate,
        "duplicate_of": duplicate_of,
        "include_in_index": include_in_index,
        "processing_status": extraction_record.get("processing_status", "Failed"),
        "page_count": extraction_record.get("page_count", 0),
        "repeating_headers_detected": [],
        "repeating_footers_detected": [],
        "total_header_footer_lines_removed": 0,
        "total_cleaned_words": 0,
        "total_cleaned_chars": 0,
        "ocr_pages_incorporated": [],
        "cleaned_text_file": None,
        "cleaned_metadata_file": None,
        "pages": [],
    }

    if is_duplicate:
        if save_outputs:
            CLEANED_TEXT_DIR.mkdir(parents=True, exist_ok=True)
            METADATA_DIR.mkdir(parents=True, exist_ok=True)
            cleaned_out = CLEANED_TEXT_DIR / f"{doc_id}_cleaned.txt"
            cleaned_out.write_text(
                f"DOCUMENT_ID: {doc_id}\n"
                f"DOCUMENT_NAME: {doc_name}\n"
                f"PROCESSING_STATUS: Duplicate - Excluded\n"
                f"INCLUDE_IN_INDEX: False\n"
                f"DUPLICATE_OF: {duplicate_of}\n"
                + "=" * 80 + "\n\n"
                + f"[DUPLICATE - EXCLUDED] Identical SHA-256 copy of {duplicate_of}. "
                + "Use the canonical document for Phase 2 indexing.\n",
                encoding="utf-8",
            )
            cleaned_record["cleaned_text_file"] = str(cleaned_out)
            meta_out = METADATA_DIR / f"{doc_id}_cleaned_metadata.json"
            meta_out.write_text(json.dumps(cleaned_record, indent=2, ensure_ascii=False), encoding="utf-8")
            cleaned_record["cleaned_metadata_file"] = str(meta_out)
        logger.info("Marked cleaned output for %s (%s) as Duplicate - Excluded", doc_id, doc_name)
        return cleaned_record

    pages = extraction_record.get("pages", [])
    page_sources: List[Tuple[int, str, str, dict]] = []
    ocr_pages_incorporated: List[int] = []

    for page in pages:
        raw_text = page.get("extracted_text") or ""
        ocr_text = page.get("ocr_text") or ""
        merged_text = page.get("merged_text") or ""
        status = page.get("extraction_status", "")
        method = page.get("extraction_method", "pymupdf")

        if status == "ocr_success" and ocr_text.strip():
            # Use deduplicated merged_text produced by text_extractor (preserves any existing text).
            source_text = merged_text if merged_text.strip() else ocr_text
            source_type = method if method in ("ocr", "pymupdf+ocr") else "ocr"
            ocr_pages_incorporated.append(page["page_number"])
        elif raw_text.strip():
            source_text = raw_text
            source_type = "pymupdf"
        else:
            source_text = ""
            source_type = status or "empty"

        page_sources.append((page["page_number"], source_text, source_type, page))

    headers, footers = detect_repeating_headers_footers([src[1] for src in page_sources])

    cleaned_pages: List[Dict] = []
    total_hf_removed = 0
    total_cleaned_words = 0
    total_cleaned_chars = 0

    for page_num, text, source_type, orig_page in page_sources:
        page_text, hf_removed = _remove_hf_from_page(text, headers, footers)
        total_hf_removed += hf_removed
        cleaned_text = _clean_single_page_text(page_text)

        word_count = len(cleaned_text.split()) if cleaned_text else 0
        char_count = len(cleaned_text)
        total_cleaned_words += word_count
        total_cleaned_chars += char_count

        cleaned_pages.append(
            {
                "document_id": doc_id,
                "document_name": doc_name,
                "page_number": page_num,
                "source_type": source_type,
                "ocr_avg_confidence": orig_page.get("ocr_avg_confidence"),
                "ocr_quality": orig_page.get("ocr_quality"),
                "cleaned_text": cleaned_text,
                "word_count": word_count,
                "char_count": char_count,
                "headers_footers_removed": hf_removed,
            }
        )

    cleaned_record.update(
        {
            "repeating_headers_detected": sorted(headers),
            "repeating_footers_detected": sorted(footers),
            "total_header_footer_lines_removed": total_hf_removed,
            "total_cleaned_words": total_cleaned_words,
            "total_cleaned_chars": total_cleaned_chars,
            "ocr_pages_incorporated": ocr_pages_incorporated,
            "pages": cleaned_pages,
        }
    )

    if save_outputs:
        CLEANED_TEXT_DIR.mkdir(parents=True, exist_ok=True)
        METADATA_DIR.mkdir(parents=True, exist_ok=True)

        cleaned_out = CLEANED_TEXT_DIR / f"{doc_id}_cleaned.txt"
        with cleaned_out.open("w", encoding="utf-8") as fh:
            fh.write(f"DOCUMENT_ID: {doc_id}\n")
            fh.write(f"DOCUMENT_NAME: {doc_name}\n")
            fh.write(f"PROCESSING_STATUS: {cleaned_record['processing_status']}\n")
            fh.write(f"INCLUDE_IN_INDEX: {include_in_index}\n")
            fh.write(f"CLEANED_WORDS: {total_cleaned_words}\n")
            if ocr_pages_incorporated:
                fh.write(f"OCR_PAGES_INCORPORATED: {len(ocr_pages_incorporated)}\n")
            fh.write("=" * 80 + "\n\n")

            if not cleaned_pages:
                fh.write("[NO CLEANED CONTENT AVAILABLE]\n")
            else:
                for cp in cleaned_pages:
                    conf_suffix = (
                        f" | OCR_CONF: {cp['ocr_avg_confidence']}% ({cp['ocr_quality']})"
                        if cp.get("ocr_avg_confidence") is not None
                        else ""
                    )
                    fh.write(f"=== PAGE {cp['page_number']} | SOURCE: {cp['source_type']}{conf_suffix} ===\n")
                    if cp["cleaned_text"]:
                        fh.write(cp["cleaned_text"] + "\n")
                    else:
                        fh.write("[EMPTY / UNEXTRACTED PAGE]\n")
                    fh.write("\n")

        cleaned_record["cleaned_text_file"] = str(cleaned_out)

        meta_out = METADATA_DIR / f"{doc_id}_cleaned_metadata.json"
        meta_out.write_text(json.dumps(cleaned_record, indent=2, ensure_ascii=False), encoding="utf-8")
        cleaned_record["cleaned_metadata_file"] = str(meta_out)

    logger.info(
        "Cleaned %s (%s): %d words | %d chars | ocr_pages=%d | removed %d header/footer line(s)",
        doc_id,
        doc_name,
        total_cleaned_words,
        total_cleaned_chars,
        len(ocr_pages_incorporated),
        total_hf_removed,
    )
    return cleaned_record


def clean_all_documents(extraction_records: List[Dict], save_outputs: bool = True) -> List[Dict]:
    """Clean extracted text for all documents in the dataset."""
    return [clean_document_record(rec, save_outputs=save_outputs) for rec in extraction_records]


if __name__ == "__main__":
    setup_logging()
    meta_files = sorted(METADATA_DIR.glob("DOC_*_metadata.json"))
    if not meta_files:
        print("No extracted metadata files found in data/processed/metadata/.")
    else:
        records = [json.loads(path.read_text(encoding="utf-8")) for path in meta_files]
        cleaned = clean_all_documents(records)
        for c in cleaned:
            print(f"{c['document_id']} | {c['document_name']} | cleaned_words={c['total_cleaned_words']}")

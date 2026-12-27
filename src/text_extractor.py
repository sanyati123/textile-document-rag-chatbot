"""
Text Extractor Module (Phase 1)

Extracts text page by page from validated PDFs using PyMuPDF (pymupdf).
Preserves complete per-page metadata:
- document_name
- document_id
- page_number
- extracted_text
- extraction_status

Key Phase 1 guarantees:
- Original PDFs are never modified.
- Exact duplicate documents (is_duplicate=True) are skipped and marked excluded.
- Pages that already extracted cleanly are NOT unnecessarily reprocessed when
  re-running OCR (`reuse_existing=True`).
- Tesseract OCR runs ONLY on scanned/insufficient pages.
- OCR-extracted text, confidence scores, and quality ratings are saved separately
  in `data/processed/extracted_text/<DOC_ID>_ocr.txt` and merged cleanly into the
  extraction metadata and cleaned files.
- Poor, empty, or failed pages are never silently discarded.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict, List, Optional

import pymupdf

from document_loader import (
    EXTRACTED_TEXT_DIR,
    METADATA_DIR,
    discover_pdfs,
    setup_logging,
)
from ocr_processor import check_tesseract_availability, ocr_pdf_page
from pdf_validator import (
    CATEGORY_CORRUPTED,
    MIN_CHARS_FOR_TEXT_PAGE,
    _analyze_special_chars,
    _check_page_tables,
    validate_pdf,
)


def _format_table_as_markdown(rows: List[List]) -> str:
    """Convert extracted table rows into a compact, readable Markdown table."""
    if not rows:
        return ""
    sanitized_rows = [
        [str(cell).replace("\n", " ").strip() if cell is not None else "" for cell in row]
        for row in rows
    ]
    max_cols = max((len(r) for r in sanitized_rows), default=0)
    if max_cols == 0:
        return ""

    padded = [r + [""] * (max_cols - len(r)) for r in sanitized_rows]
    if not any(any(cell for cell in row) for row in padded):
        return ""

    lines = ["| " + " | ".join(padded[0]) + " |"]
    lines.append("| " + " | ".join(["---"] * max_cols) + " |")
    for row in padded[1:]:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _extract_tables_text(page: pymupdf.Page) -> List[Dict]:
    """Extract structured table representations from a page when available."""
    tables_info: List[Dict] = []
    if not hasattr(page, "find_tables"):
        return tables_info

    try:
        finder = page.find_tables()
        tables = finder.tables if finder else []
    except Exception:  # noqa: BLE001
        return tables_info

    for idx, tbl in enumerate(tables, start=1):
        try:
            rows = tbl.extract() or []
            md = _format_table_as_markdown(rows)
            tables_info.append(
                {
                    "table_index": idx,
                    "row_count": len(rows),
                    "extractable": bool(md),
                    "markdown": md,
                }
            )
        except Exception:  # noqa: BLE001
            tables_info.append(
                {
                    "table_index": idx,
                    "row_count": 0,
                    "extractable": False,
                    "markdown": "",
                }
            )
    return tables_info


def _load_existing_metadata(doc_id: str, expected_sha256: str) -> Optional[Dict]:
    """Load prior extraction metadata ONLY if it matches the exact same PDF hash."""
    meta_path = METADATA_DIR / f"{doc_id}_metadata.json"
    if not meta_path.exists():
        return None
    try:
        with meta_path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        if expected_sha256 and data.get("sha256") != expected_sha256:
            return None
        return data
    except Exception:  # noqa: BLE001
        return None


def extract_document_text(
    doc_record: Dict,
    validation_result: Optional[Dict] = None,
    enable_ocr_fallback: bool = True,
    min_chars_before_ocr: int = MIN_CHARS_FOR_TEXT_PAGE,
    ocr_dpi: int = 300,
    ocr_lang: str = "eng",
    reuse_existing: bool = False,
    save_outputs: bool = True,
) -> Dict:
    """
    Extract text page by page from a single PDF while preserving metadata.

    When `reuse_existing=True`, pages that already extracted cleanly via PyMuPDF
    are retained without reprocessing; ONLY scanned/insufficient/failed OCR pages
    are run through Tesseract.
    """
    logger = logging.getLogger("textile_rag_phase1")
    doc_id = doc_record["document_id"]
    filename = doc_record["filename"]
    sha256 = doc_record.get("sha256", "")
    is_duplicate = bool(doc_record.get("is_duplicate", False))
    duplicate_of = doc_record.get("duplicate_of")
    include_in_index = bool(doc_record.get("include_in_index", not is_duplicate))
    file_path = Path(doc_record["file_path"])

    if validation_result is None:
        validation_result = validate_pdf(doc_record, check_tables=not is_duplicate)

    ocr_available, ocr_availability_msg = (
        check_tesseract_availability() if enable_ocr_fallback else (False, "OCR fallback disabled.")
    )

    extraction_record: Dict = {
        "document_id": doc_id,
        "document_name": filename,
        "relative_path": doc_record.get("relative_path", filename),
        "file_size_display": doc_record.get("file_size_display", "0 B"),
        "sha256": sha256,
        "is_duplicate": is_duplicate,
        "duplicate_of": duplicate_of,
        "include_in_index": include_in_index,
        "validation_category": validation_result.get("category", CATEGORY_CORRUPTED),
        "page_count": validation_result.get("page_count", 0),
        "extracted_pages_count": 0,
        "failed_pages_count": 0,
        "empty_pages_count": 0,
        "ocr_pages_required": [],
        "ocr_pages_succeeded": [],
        "ocr_pages_failed_or_unavailable": [],
        "ocr_poor_or_unusable_pages": [],
        "ocr_avg_confidence": None,
        "ocr_required": False,
        "ocr_available": ocr_available,
        "ocr_status_note": ocr_availability_msg,
        "total_extracted_words": 0,
        "total_extracted_chars": 0,
        "total_ocr_words": 0,
        "total_combined_words": 0,
        "total_tables_detected": 0,
        "total_tables_unreadable": 0,
        "processing_status": "Failed",
        "extracted_text_file": None,
        "ocr_text_file": None,
        "metadata_file": None,
        "error_message": None,
        "pages": [],
    }

    # Skip processing & OCR for exact duplicate documents while preserving metadata reference.
    if is_duplicate:
        extraction_record["processing_status"] = "Duplicate - Excluded"
        extraction_record["error_message"] = (
            f"Exact SHA-256 duplicate of {duplicate_of}. Raw file retained; excluded from OCR processing and indexing."
        )
        logger.info("Skipped extraction/OCR for duplicate %s (%s) -> canonical %s", doc_id, filename, duplicate_of)
        if save_outputs:
            _save_extraction_outputs(extraction_record)
        return extraction_record

    if not validation_result.get("opens_successfully", False) or validation_result.get("needs_password", False):
        extraction_record["error_message"] = (
            validation_result.get("error_message")
            or validation_result.get("reason")
            or "Document could not be opened."
        )
        extraction_record["failed_pages_count"] = validation_result.get("page_count", 0)
        extraction_record["processing_status"] = "Failed"
        logger.error("Skipping extraction for %s (%s): %s", doc_id, filename, extraction_record["error_message"])
        if save_outputs:
            _save_extraction_outputs(extraction_record)
        return extraction_record

    existing_meta = _load_existing_metadata(doc_id, sha256) if reuse_existing else None
    existing_pages_map = (
        {p["page_number"]: p for p in existing_meta.get("pages", [])}
        if existing_meta
        else {}
    )

    pdf_doc: Optional[pymupdf.Document] = None
    try:
        pdf_doc = pymupdf.open(str(file_path))
        page_count = len(pdf_doc)
        extraction_record["page_count"] = page_count

        extracted_pages_count = 0
        failed_pages_count = 0
        empty_pages_count = 0
        total_words = 0
        total_chars = 0
        total_ocr_words = 0
        total_combined_words = 0
        total_tables = 0
        total_unreadable_tables = 0
        ocr_confidences: List[float] = []

        for page_index in range(page_count):
            page_num = page_index + 1
            prior = existing_pages_map.get(page_num)

            # Reuse already-succeeded non-OCR (or empty) pages to avoid redundant work.
            if prior and prior.get("extraction_status") in ("success", "empty"):
                # Keep original page intact without reprocessing!
                page_entry = dict(prior)
                page_entry.setdefault("ocr_avg_confidence", None)
                page_entry.setdefault("ocr_median_confidence", None)
                page_entry.setdefault("ocr_low_conf_word_pct", 0.0)
                page_entry.setdefault("ocr_quality", None)
                page_entry.setdefault("merged_text", page_entry.get("extracted_text", ""))
                total_tables += page_entry.get("table_count", 0)
                total_unreadable_tables += page_entry.get("tables_unreadable", 0)
                total_words += page_entry.get("word_count", 0)
                total_chars += page_entry.get("char_count", 0)
                if page_entry["extraction_status"] == "success":
                    extracted_pages_count += 1
                    total_combined_words += page_entry.get("word_count", 0)
                else:
                    empty_pages_count += 1
                extraction_record["pages"].append(page_entry)
                continue

            page_entry: Dict = {
                "document_id": doc_id,
                "document_name": filename,
                "page_number": page_num,
                "extracted_text": "",
                "ocr_text": "",
                "merged_text": "",
                "tables_markdown": [],
                "table_count": 0,
                "tables_extractable": 0,
                "tables_unreadable": 0,
                "has_images": False,
                "image_count": 0,
                "ocr_required": False,
                "ocr_avg_confidence": None,
                "ocr_median_confidence": None,
                "ocr_low_conf_word_pct": 0.0,
                "ocr_quality": None,
                "extraction_method": "pymupdf",
                "extraction_status": "failed",
                "word_count": 0,
                "char_count": 0,
                "ocr_word_count": 0,
                "special_char_issues": False,
                "special_char_notes": [],
                "error_message": None,
            }

            try:
                page = pdf_doc.load_page(page_index)
                raw_text = prior.get("extracted_text", "") if prior else (page.get_text("text") or "")
                stripped_text = raw_text.strip()
                images = page.get_images(full=True) or []
                image_count = len(images)

                if prior:
                    t_total = prior.get("table_count", 0)
                    t_ok = prior.get("tables_extractable", 0)
                    t_bad = prior.get("tables_unreadable", 0)
                    tables_md = prior.get("tables_markdown", [])
                    char_info = {
                        "has_issues": prior.get("special_char_issues", False),
                        "issue_notes": prior.get("special_char_notes", []),
                    }
                else:
                    t_total, t_ok, t_bad, _ = _check_page_tables(page)
                    tables_info = _extract_tables_text(page) if t_total > 0 else []
                    tables_md = [t["markdown"] for t in tables_info if t["extractable"]]
                    char_info = _analyze_special_chars(raw_text)

                total_tables += t_total
                total_unreadable_tables += t_bad

                page_entry.update(
                    {
                        "extracted_text": raw_text,
                        "tables_markdown": tables_md,
                        "table_count": t_total,
                        "tables_extractable": t_ok,
                        "tables_unreadable": t_bad,
                        "has_images": image_count > 0,
                        "image_count": image_count,
                        "special_char_issues": char_info["has_issues"],
                        "special_char_notes": char_info["issue_notes"],
                    }
                )

                needs_ocr = len(stripped_text) < min_chars_before_ocr and image_count > 0

                if needs_ocr:
                    page_entry["ocr_required"] = True
                    extraction_record["ocr_pages_required"].append(page_num)

                    if enable_ocr_fallback:
                        logger.info("Running Tesseract OCR on %s page %d/%d...", doc_id, page_num, page_count)
                        ocr_res = ocr_pdf_page(page, dpi=ocr_dpi, lang=ocr_lang)
                        page_entry["ocr_text"] = ocr_res["ocr_text"]
                        page_entry["ocr_word_count"] = ocr_res["ocr_word_count"]
                        page_entry["ocr_avg_confidence"] = ocr_res["ocr_avg_confidence"]
                        page_entry["ocr_median_confidence"] = ocr_res["ocr_median_confidence"]
                        page_entry["ocr_low_conf_word_pct"] = ocr_res["ocr_low_conf_word_pct"]
                        page_entry["ocr_quality"] = ocr_res["ocr_quality"]

                        if ocr_res["ocr_avg_confidence"] is not None:
                            ocr_confidences.append(ocr_res["ocr_avg_confidence"])

                        if ocr_res["ocr_quality"] in ("Poor", "Unusable"):
                            extraction_record["ocr_poor_or_unusable_pages"].append(
                                {
                                    "page_number": page_num,
                                    "ocr_quality": ocr_res["ocr_quality"],
                                    "avg_confidence": ocr_res["ocr_avg_confidence"],
                                    "word_count": ocr_res["ocr_word_count"],
                                }
                            )

                        if ocr_res["ocr_status"] == "ocr_success":
                            extraction_record["ocr_pages_succeeded"].append(page_num)
                            page_entry["extraction_method"] = "pymupdf+ocr" if stripped_text else "ocr"
                            page_entry["extraction_status"] = "ocr_success"
                            merged = _merge_text_and_ocr(stripped_text, ocr_res["ocr_text"])
                            page_entry["merged_text"] = merged
                            total_ocr_words += ocr_res["ocr_word_count"]
                            total_combined_words += len(merged.split()) if merged else 0
                            extracted_pages_count += 1
                        else:
                            extraction_record["ocr_pages_failed_or_unavailable"].append(
                                {"page_number": page_num, "reason": ocr_res["error_message"]}
                            )
                            page_entry["extraction_status"] = ocr_res["ocr_status"]
                            page_entry["error_message"] = ocr_res["error_message"]
                            page_entry["merged_text"] = raw_text
                            failed_pages_count += 1
                    else:
                        extraction_record["ocr_pages_failed_or_unavailable"].append(
                            {"page_number": page_num, "reason": "OCR fallback disabled."}
                        )
                        page_entry["extraction_status"] = "ocr_disabled"
                        page_entry["error_message"] = "Page appears scanned; OCR fallback is disabled."
                        page_entry["merged_text"] = raw_text
                        failed_pages_count += 1
                elif stripped_text:
                    page_entry["extraction_method"] = "pymupdf"
                    page_entry["extraction_status"] = "success"
                    page_entry["merged_text"] = raw_text
                    total_combined_words += len(stripped_text.split())
                    extracted_pages_count += 1
                else:
                    page_entry["extraction_method"] = "empty"
                    page_entry["extraction_status"] = "empty"
                    page_entry["error_message"] = "Page contains no extractable text or images."
                    page_entry["merged_text"] = ""
                    empty_pages_count += 1

                page_words = len(stripped_text.split()) if stripped_text else 0
                page_chars = len(stripped_text)
                page_entry["word_count"] = page_words
                page_entry["char_count"] = page_chars
                total_words += page_words
                total_chars += page_chars

            except Exception as exc:  # noqa: BLE001
                failed_pages_count += 1
                page_entry["extraction_method"] = "failed"
                page_entry["extraction_status"] = "failed"
                page_entry["error_message"] = f"Page extraction error: {exc}"
                logger.warning("Extraction failed on %s page %d: %s", doc_id, page_num, exc)

            extraction_record["pages"].append(page_entry)

        avg_doc_conf = round(sum(ocr_confidences) / len(ocr_confidences), 2) if ocr_confidences else None

        extraction_record.update(
            {
                "extracted_pages_count": extracted_pages_count,
                "failed_pages_count": failed_pages_count,
                "empty_pages_count": empty_pages_count,
                "ocr_required": len(extraction_record["ocr_pages_required"]) > 0,
                "ocr_avg_confidence": avg_doc_conf,
                "total_extracted_words": total_words,
                "total_extracted_chars": total_chars,
                "total_ocr_words": total_ocr_words,
                "total_combined_words": total_combined_words,
                "total_tables_detected": total_tables,
                "total_tables_unreadable": total_unreadable_tables,
            }
        )

        if page_count == 0 or (extracted_pages_count == 0 and total_combined_words == 0):
            extraction_record["processing_status"] = "Failed"
        elif failed_pages_count == 0 and empty_pages_count == 0:
            extraction_record["processing_status"] = "Success"
        elif extracted_pages_count > 0:
            extraction_record["processing_status"] = "Partial"
        else:
            extraction_record["processing_status"] = "Failed"

        logger.info(
            "Extracted %s (%s): status=%s | extracted=%d/%d | ocr_ok=%d/%d (avg_conf=%s%%) | failed=%d | empty=%d | combined_words=%d",
            doc_id,
            filename,
            extraction_record["processing_status"],
            extracted_pages_count,
            page_count,
            len(extraction_record["ocr_pages_succeeded"]),
            len(extraction_record["ocr_pages_required"]),
            avg_doc_conf if avg_doc_conf is not None else "N/A",
            failed_pages_count,
            empty_pages_count,
            total_combined_words,
        )

    except Exception as exc:  # noqa: BLE001
        extraction_record["error_message"] = f"Unexpected extraction error: {exc}"
        extraction_record["processing_status"] = "Failed"
        logger.error("Failed extracting %s (%s): %s", doc_id, filename, exc)
    finally:
        if pdf_doc is not None:
            pdf_doc.close()

    if save_outputs:
        _save_extraction_outputs(extraction_record)

    return extraction_record


def _merge_text_and_ocr(raw_text: str, ocr_text: str) -> str:
    """Merge existing PyMuPDF snippet with OCR text without duplicating short overlaps."""
    raw = (raw_text or "").strip()
    ocr = (ocr_text or "").strip()
    if not raw:
        return ocr
    if not ocr:
        return raw

    # Avoid duplicating a short title/header snippet that OCR already captured verbatim.
    norm_raw = " ".join(raw.lower().split())
    norm_ocr = " ".join(ocr.lower().split())
    if norm_raw in norm_ocr:
        return ocr
    return f"{raw}\n\n{ocr}"


def _save_extraction_outputs(extraction_record: Dict) -> None:
    """Persist merged extracted text, separate OCR text (if any), and page metadata JSON."""
    EXTRACTED_TEXT_DIR.mkdir(parents=True, exist_ok=True)
    METADATA_DIR.mkdir(parents=True, exist_ok=True)

    doc_id = extraction_record["document_id"]
    doc_name = extraction_record["document_name"]

    raw_out = EXTRACTED_TEXT_DIR / f"{doc_id}_extracted.txt"
    with raw_out.open("w", encoding="utf-8") as fh:
        fh.write(f"DOCUMENT_ID: {doc_id}\n")
        fh.write(f"DOCUMENT_NAME: {doc_name}\n")
        fh.write(f"PROCESSING_STATUS: {extraction_record['processing_status']}\n")
        fh.write(f"INCLUDE_IN_INDEX: {extraction_record['include_in_index']}\n")
        if extraction_record.get("is_duplicate"):
            fh.write(f"DUPLICATE_OF: {extraction_record['duplicate_of']}\n")
        fh.write(f"TOTAL_PAGES: {extraction_record['page_count']}\n")
        fh.write("=" * 80 + "\n\n")

        if extraction_record.get("is_duplicate"):
            fh.write(
                f"[DUPLICATE - EXCLUDED] Exact SHA-256 duplicate of {extraction_record['duplicate_of']}. "
                "Original PDF preserved in data/raw/documents/. Excluded from processing and FAISS indexing.\n"
            )
        elif not extraction_record["pages"]:
            fh.write(f"[EXTRACTION FAILED] {extraction_record.get('error_message', 'Unknown error')}\n")
        else:
            for page in extraction_record["pages"]:
                conf_tag = (
                    f" | OCR_CONF: {page['ocr_avg_confidence']}% ({page['ocr_quality']})"
                    if page.get("ocr_avg_confidence") is not None
                    else ""
                )
                fh.write(
                    f"=== PAGE {page['page_number']} | "
                    f"METHOD: {page['extraction_method']} | "
                    f"STATUS: {page['extraction_status']}{conf_tag} ===\n"
                )
                body = (page.get("merged_text") or page.get("extracted_text") or "").strip()
                if body:
                    fh.write(body + "\n")
                else:
                    note = page.get("error_message") or "No selectable text extracted."
                    fh.write(f"[{page['extraction_status'].upper()}] {note}\n")
                fh.write("\n")

    extraction_record["extracted_text_file"] = str(raw_out)

    # Separate OCR-only output file (saved whenever at least one page required OCR).
    if extraction_record["ocr_required"]:
        ocr_out = EXTRACTED_TEXT_DIR / f"{doc_id}_ocr.txt"
        with ocr_out.open("w", encoding="utf-8") as fh:
            fh.write(f"DOCUMENT_ID: {doc_id}\n")
            fh.write(f"DOCUMENT_NAME: {doc_name}\n")
            fh.write(f"OCR_AVAILABLE: {extraction_record['ocr_available']}\n")
            fh.write(f"OCR_AVG_CONFIDENCE: {extraction_record.get('ocr_avg_confidence')}\n")
            fh.write(f"OCR_STATUS_NOTE: {extraction_record['ocr_status_note']}\n")
            fh.write("=" * 80 + "\n\n")

            for page in extraction_record["pages"]:
                if not page["ocr_required"]:
                    continue
                fh.write(
                    f"=== OCR PAGE {page['page_number']} | STATUS: {page['extraction_status']} | "
                    f"AVG_CONF: {page.get('ocr_avg_confidence')}% | "
                    f"QUALITY: {page.get('ocr_quality')} | WORDS: {page.get('ocr_word_count', 0)} ===\n"
                )
                if page["ocr_text"].strip():
                    fh.write(page["ocr_text"].rstrip() + "\n")
                else:
                    note = page.get("error_message") or "No OCR text available."
                    fh.write(f"[{page['extraction_status'].upper()}] {note}\n")
                fh.write("\n")

        extraction_record["ocr_text_file"] = str(ocr_out)

    meta_out = METADATA_DIR / f"{doc_id}_metadata.json"
    with meta_out.open("w", encoding="utf-8") as fh:
        json.dump(extraction_record, fh, indent=2, ensure_ascii=False)

    extraction_record["metadata_file"] = str(meta_out)


def extract_all_documents(
    doc_records: List[Dict],
    validation_results: Optional[List[Dict]] = None,
    enable_ocr_fallback: bool = True,
    reuse_existing: bool = False,
) -> List[Dict]:
    """Extract text for all discovered PDFs (skipping duplicate-excluded documents)."""
    val_map = {v["document_id"]: v for v in (validation_results or [])}
    return [
        extract_document_text(
            doc,
            validation_result=val_map.get(doc["document_id"]),
            enable_ocr_fallback=enable_ocr_fallback,
            reuse_existing=reuse_existing,
        )
        for doc in doc_records
    ]


if __name__ == "__main__":
    setup_logging()
    docs = discover_pdfs()
    if not docs:
        print("No PDF files found in data/raw/documents/.")
    else:
        records = extract_all_documents(docs, reuse_existing=True)
        for rec in records:
            print(
                f"{rec['document_id']} | {rec['document_name']} | "
                f"status={rec['processing_status']} | combined_words={rec['total_combined_words']} | "
                f"ocr_ok={len(rec['ocr_pages_succeeded'])}/{len(rec['ocr_pages_required'])}"
            )

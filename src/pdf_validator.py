"""
PDF Validator Module (Phase 1)

Inspects every discovered PDF using PyMuPDF (pymupdf) and validates:
1. Whether the file opens successfully.
2. Whether the PDF is corrupted, encrypted, or unreadable.
3. Total number of pages.
4. Whether text is selectable.
5. Whether text can be extracted cleanly.
6. Whether pages contain scanned images.
7. Whether some pages are empty.
8. Whether detected tables contain extractable text.
9. Whether special characters or formatting cause extraction issues.

Categorizes each PDF into one of:
- Fully extractable
- Partially extractable
- Scanned PDF requiring OCR
- Corrupted or unreadable PDF
- Empty or insufficient content
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pymupdf

from document_loader import METADATA_DIR, discover_pdfs, setup_logging

# Validation categories required by the Phase 1 specification.
CATEGORY_FULLY_EXTRACTABLE = "Fully extractable"
CATEGORY_PARTIALLY_EXTRACTABLE = "Partially extractable"
CATEGORY_SCANNED_OCR = "Scanned PDF requiring OCR"
CATEGORY_CORRUPTED = "Corrupted or unreadable PDF"
CATEGORY_EMPTY = "Empty or insufficient content"

# Configurable heuristics for text/image/quality detection.
MIN_CHARS_FOR_TEXT_PAGE = 50
MIN_WORDS_FOR_DOC_CONTENT = 25
SPECIAL_CHAR_RATIO_WARNING = 0.02
PUA_CHAR_RE = re.compile(r"[\ue000-\uf8ff]")
CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
MOJIBAKE_RE = re.compile(r"(?:Ã.|Â.|â€|\ufffd)")


def _analyze_special_chars(text: str) -> Dict:
    """Detect extraction artifacts, encoding glitches, and control characters."""
    if not text:
        return {
            "replacement_chars": 0,
            "null_bytes": 0,
            "control_chars": 0,
            "pua_chars": 0,
            "mojibake_hits": 0,
            "non_ascii_ratio": 0.0,
            "has_issues": False,
            "issue_types": [],
            "issue_notes": [],
        }

    length = len(text)
    replacement_chars = text.count("\ufffd")
    null_bytes = text.count("\x00")
    control_chars = len(CONTROL_CHAR_RE.findall(text))
    pua_chars = len(PUA_CHAR_RE.findall(text))
    mojibake_hits = len(MOJIBAKE_RE.findall(text))
    non_ascii_count = sum(1 for ch in text if ord(ch) > 127)
    non_ascii_ratio = non_ascii_count / length if length else 0.0

    problematic_total = replacement_chars + null_bytes + control_chars + pua_chars
    issue_types: List[str] = []
    issue_notes: List[str] = []

    if replacement_chars > 0:
        issue_types.append("Unicode replacement chars (U+FFFD)")
        issue_notes.append(f"{replacement_chars} Unicode replacement char(s) (U+FFFD)")
    if null_bytes > 0:
        issue_types.append("Null bytes")
        issue_notes.append(f"{null_bytes} null byte(s)")
    if control_chars > 0:
        issue_types.append("Control characters")
        issue_notes.append(f"{control_chars} control char(s)")
    if pua_chars > 0:
        issue_types.append("Private Use Area glyphs")
        issue_notes.append(f"{pua_chars} Private Use Area glyph(s)")
    if mojibake_hits >= 5:
        issue_types.append("Possible encoding/mojibake sequences")
        issue_notes.append(f"{mojibake_hits} possible encoding/mojibake sequence(s)")
    if non_ascii_ratio > 0.25 and length > 100:
        issue_types.append("High non-ASCII ratio")
        issue_notes.append(f"High non-ASCII ratio ({non_ascii_ratio:.1%})")

    has_issues = (
        problematic_total / length > SPECIAL_CHAR_RATIO_WARNING
        or replacement_chars >= 5
        or null_bytes > 0
        or pua_chars >= 10
        or mojibake_hits >= 5
    )

    return {
        "replacement_chars": replacement_chars,
        "null_bytes": null_bytes,
        "control_chars": control_chars,
        "pua_chars": pua_chars,
        "mojibake_hits": mojibake_hits,
        "non_ascii_ratio": round(non_ascii_ratio, 4),
        "has_issues": has_issues,
        "issue_types": issue_types,
        "issue_notes": issue_notes,
    }


def _check_page_tables(page: pymupdf.Page) -> Tuple[int, int, int, Optional[str]]:
    """Detect tables on a page using PyMuPDF and check whether their cells contain text."""
    if not hasattr(page, "find_tables"):
        return 0, 0, 0, "PyMuPDF version does not support find_tables()"

    try:
        table_finder = page.find_tables()
        tables = table_finder.tables if table_finder else []
    except Exception as exc:  # noqa: BLE001
        return 0, 0, 0, f"Table detection failed: {exc}"

    extractable = 0
    unreadable = 0

    for tbl in tables:
        try:
            rows = tbl.extract()
            flat_cells = [
                str(cell).strip()
                for row in (rows or [])
                for cell in (row or [])
                if cell is not None and str(cell).strip()
            ]
            if flat_cells:
                extractable += 1
            else:
                unreadable += 1
        except Exception:  # noqa: BLE001
            unreadable += 1

    return len(tables), extractable, unreadable, None


def _compute_image_coverage(page: pymupdf.Page, images: List) -> float:
    """Estimate the maximum fraction of page area covered by any embedded image."""
    if not images:
        return 0.0

    page_area = float(abs(page.rect.width * page.rect.height))
    if page_area <= 0:
        return 0.0

    max_ratio = 0.0
    for img in images:
        xref = img[0]
        try:
            rects = page.get_image_rects(xref)
            for rect in rects:
                ratio = abs(rect.width * rect.height) / page_area
                if ratio > max_ratio:
                    max_ratio = ratio
        except Exception:  # noqa: BLE001
            continue

    return round(min(max_ratio, 1.0), 4)


def _categorize_document(
    page_count: int,
    text_pages: int,
    scanned_pages: int,
    empty_pages: int,
    failed_pages: int,
    total_words: int,
) -> Tuple[str, str, str]:
    """Assign one of the five required validation categories with reason & action."""
    if page_count == 0:
        return (
            CATEGORY_EMPTY,
            "PDF opened successfully but contains 0 pages.",
            "Replace or remove this empty PDF file.",
        )

    if failed_pages == page_count:
        return (
            CATEGORY_CORRUPTED,
            "PDF opened, but text extraction failed on every page.",
            "Inspect the PDF manually in a viewer and re-export or repair it.",
        )

    if total_words < MIN_WORDS_FOR_DOC_CONTENT and scanned_pages == 0:
        return (
            CATEGORY_EMPTY,
            f"PDF contains insufficient extractable text ({total_words} words) and no scanned images.",
            "Verify whether this file is blank, cover-only, or exported incorrectly.",
        )

    if scanned_pages > 0 and text_pages == 0:
        return (
            CATEGORY_SCANNED_OCR,
            f"All non-empty pages appear scanned/image-based ({scanned_pages}/{page_count} page(s)).",
            "Run Tesseract OCR fallback on this document or provide a text-selectable PDF.",
        )

    if scanned_pages > 0 and scanned_pages >= max(1, int(page_count * 0.8)):
        return (
            CATEGORY_SCANNED_OCR,
            f"Predominantly scanned PDF ({scanned_pages}/{page_count} page(s) require OCR; only {total_words} selectable words).",
            "Run Tesseract OCR fallback on scanned pages and verify OCR output quality.",
        )

    if text_pages > 0 and scanned_pages == 0 and empty_pages == 0 and failed_pages == 0:
        return (
            CATEGORY_FULLY_EXTRACTABLE,
            "All pages contain selectable, cleanly extractable text.",
            "Proceed directly with standard PyMuPDF text extraction.",
        )

    if text_pages > 0 and (scanned_pages > 0 or empty_pages > 0 or failed_pages > 0):
        reasons = []
        if scanned_pages > 0:
            reasons.append(f"{scanned_pages} scanned/image-heavy page(s) requiring OCR")
        if empty_pages > 0:
            reasons.append(f"{empty_pages} empty page(s)")
        if failed_pages > 0:
            reasons.append(f"{failed_pages} page(s) failed extraction")
        return (
            CATEGORY_PARTIALLY_EXTRACTABLE,
            "Document mixes selectable text pages with " + ", ".join(reasons) + ".",
            "Use PyMuPDF for text pages, run OCR on scanned pages, and manually inspect failed pages.",
        )

    return (
        CATEGORY_EMPTY,
        f"Insufficient meaningful text extracted ({total_words} words across {page_count} pages).",
        "Inspect document manually before including it in the RAG corpus.",
    )


def validate_pdf(doc_record: Dict, check_tables: bool = True) -> Dict:
    """Validate a single PDF document across all 9 Phase 1 checks."""
    logger = logging.getLogger("textile_rag_phase1")
    file_path = Path(doc_record["file_path"])

    result: Dict = {
        "document_id": doc_record["document_id"],
        "filename": doc_record["filename"],
        "relative_path": doc_record.get("relative_path", doc_record["filename"]),
        "file_size_bytes": doc_record.get("file_size_bytes", 0),
        "file_size_display": doc_record.get("file_size_display", "0 B"),
        "sha256": doc_record.get("sha256", ""),
        "is_duplicate": bool(doc_record.get("is_duplicate", False)),
        "duplicate_of": doc_record.get("duplicate_of"),
        "include_in_index": bool(doc_record.get("include_in_index", True)),
        "opens_successfully": False,
        "is_corrupted": False,
        "is_encrypted": False,
        "needs_password": False,
        "is_repaired": False,
        "page_count": 0,
        "has_selectable_text": False,
        "text_extractable": False,
        "contains_scanned_images": False,
        "has_empty_pages": False,
        "has_tables": False,
        "tables_total": 0,
        "tables_extractable": 0,
        "tables_unreadable": 0,
        "has_special_char_issues": False,
        "special_char_pages": [],
        "special_char_summary": [],
        "text_pages_count": 0,
        "scanned_pages_count": 0,
        "empty_pages_count": 0,
        "failed_pages_count": 0,
        "total_words_preview": 0,
        "total_chars_preview": 0,
        "category": CATEGORY_CORRUPTED,
        "reason": "",
        "recommended_action": "",
        "page_diagnostics": [],
        "error_message": None,
    }

    if not file_path.exists():
        result["is_corrupted"] = True
        result["error_message"] = "File does not exist on disk."
        result["reason"] = "PDF file could not be found at expected path."
        result["recommended_action"] = "Confirm the file is present in data/raw/documents/."
        logger.error("%s (%s): file missing", doc_record["document_id"], doc_record["filename"])
        return result

    if doc_record.get("file_size_bytes", file_path.stat().st_size) == 0:
        result["is_corrupted"] = True
        result["error_message"] = "File size is 0 bytes."
        result["category"] = CATEGORY_CORRUPTED
        result["reason"] = "Zero-byte file cannot be a valid PDF."
        result["recommended_action"] = "Re-upload a valid non-empty PDF."
        return result

    pdf_doc: Optional[pymupdf.Document] = None
    try:
        pdf_doc = pymupdf.open(str(file_path))
        result["opens_successfully"] = True
        result["is_encrypted"] = bool(pdf_doc.is_encrypted)
        result["needs_password"] = bool(pdf_doc.needs_pass)
        result["is_repaired"] = bool(getattr(pdf_doc, "is_repaired", False))

        if result["needs_password"]:
            result["category"] = CATEGORY_CORRUPTED
            result["error_message"] = "PDF is password-protected and cannot be opened without credentials."
            result["reason"] = "Password-protected / encrypted PDF."
            result["recommended_action"] = "Provide an unlocked/decrypted copy of this PDF."
            return result

        page_count = len(pdf_doc)
        result["page_count"] = page_count

        special_type_counts: Dict[str, int] = {}
        total_words = 0
        total_chars = 0
        text_pages = 0
        scanned_pages = 0
        empty_pages = 0
        failed_pages = 0
        tables_total = 0
        tables_extractable = 0
        tables_unreadable = 0
        pages_with_special_issues: List[int] = []

        for page_index in range(page_count):
            page_num = page_index + 1
            page_diag: Dict = {
                "page_number": page_num,
                "char_count": 0,
                "word_count": 0,
                "image_count": 0,
                "max_image_coverage": 0.0,
                "page_type": "unknown",
                "table_count": 0,
                "tables_extractable": 0,
                "tables_unreadable": 0,
                "special_char_issues": False,
                "special_char_notes": [],
                "error_message": None,
            }

            try:
                page = pdf_doc.load_page(page_index)
                raw_text = page.get_text("text") or ""
                stripped = raw_text.strip()
                char_count = len(stripped)
                word_count = len(stripped.split()) if stripped else 0

                images = page.get_images(full=True) or []
                image_count = len(images)
                max_coverage = _compute_image_coverage(page, images)

                char_info = _analyze_special_chars(raw_text)

                if check_tables:
                    t_total, t_ok, t_bad, t_err = _check_page_tables(page)
                else:
                    t_total, t_ok, t_bad, t_err = 0, 0, 0, None

                tables_total += t_total
                tables_extractable += t_ok
                tables_unreadable += t_bad

                if char_count >= MIN_CHARS_FOR_TEXT_PAGE:
                    page_type = "text"
                    text_pages += 1
                elif image_count > 0 and (max_coverage >= 0.15 or char_count < MIN_CHARS_FOR_TEXT_PAGE):
                    page_type = "scanned_image"
                    scanned_pages += 1
                elif char_count == 0 and image_count == 0:
                    page_type = "empty"
                    empty_pages += 1
                else:
                    page_type = "sparse_text"
                    if word_count >= 5:
                        text_pages += 1
                    else:
                        empty_pages += 1

                total_chars += char_count
                total_words += word_count

                if char_info["has_issues"]:
                    pages_with_special_issues.append(page_num)
                    for issue_type in char_info["issue_types"]:
                        special_type_counts[issue_type] = special_type_counts.get(issue_type, 0) + 1

                page_diag.update(
                    {
                        "char_count": char_count,
                        "word_count": word_count,
                        "image_count": image_count,
                        "max_image_coverage": max_coverage,
                        "page_type": page_type,
                        "table_count": t_total,
                        "tables_extractable": t_ok,
                        "tables_unreadable": t_bad,
                        "special_char_issues": char_info["has_issues"],
                        "special_char_notes": char_info["issue_notes"],
                        "error_message": t_err,
                    }
                )
            except Exception as exc:  # noqa: BLE001
                failed_pages += 1
                page_diag["page_type"] = "failed"
                page_diag["error_message"] = str(exc)

            result["page_diagnostics"].append(page_diag)

        # Clean, deduplicated special-char summary showing affected page counts.
        summary_lines = [
            f"{issue_type} on {count} page(s)"
            for issue_type, count in sorted(special_type_counts.items())
        ]

        result.update(
            {
                "has_selectable_text": text_pages > 0,
                "text_extractable": text_pages > 0 and failed_pages < page_count,
                "contains_scanned_images": scanned_pages > 0,
                "has_empty_pages": empty_pages > 0,
                "has_tables": tables_total > 0,
                "tables_total": tables_total,
                "tables_extractable": tables_extractable,
                "tables_unreadable": tables_unreadable,
                "has_special_char_issues": len(pages_with_special_issues) > 0,
                "special_char_pages": pages_with_special_issues,
                "special_char_summary": summary_lines,
                "text_pages_count": text_pages,
                "scanned_pages_count": scanned_pages,
                "empty_pages_count": empty_pages,
                "failed_pages_count": failed_pages,
                "total_words_preview": total_words,
                "total_chars_preview": total_chars,
            }
        )

        category, reason, action = _categorize_document(
            page_count=page_count,
            text_pages=text_pages,
            scanned_pages=scanned_pages,
            empty_pages=empty_pages,
            failed_pages=failed_pages,
            total_words=total_words,
        )
        result["category"] = category
        result["reason"] = reason
        result["recommended_action"] = action

        if result["is_duplicate"]:
            result["reason"] = (
                f"Exact SHA-256 duplicate of {result['duplicate_of']}. "
                "Original file retained; excluded from OCR processing and FAISS indexing."
            )
            result["recommended_action"] = (
                f"Exclude from knowledge base; use canonical document {result['duplicate_of']}."
            )

        if category == CATEGORY_CORRUPTED:
            result["is_corrupted"] = True

        logger.info(
            "Validated %s (%s): %s | %d pages | %d words | scanned=%d | empty=%d | dup=%s",
            result["document_id"],
            result["filename"],
            category,
            page_count,
            total_words,
            scanned_pages,
            empty_pages,
            result["duplicate_of"] or "No",
        )

    except Exception as exc:  # noqa: BLE001
        result["opens_successfully"] = False
        result["is_corrupted"] = True
        result["category"] = CATEGORY_CORRUPTED
        result["error_message"] = str(exc)
        result["reason"] = f"PyMuPDF failed to open PDF: {exc}"
        result["recommended_action"] = "Check whether the file is corrupted or not a true PDF, then replace it."
        logger.error("Failed to open %s (%s): %s", doc_record["document_id"], doc_record["filename"], exc)
    finally:
        if pdf_doc is not None:
            pdf_doc.close()

    return result


def validate_all_pdfs(doc_records: List[Dict], save_report: bool = True) -> List[Dict]:
    """Validate all discovered PDFs and optionally save JSON metadata."""
    # Avoid redundant table scanning on exact duplicates while keeping full hash/open checks.
    results = [
        validate_pdf(record, check_tables=not record.get("is_duplicate", False))
        for record in doc_records
    ]

    if save_report:
        METADATA_DIR.mkdir(parents=True, exist_ok=True)
        out_path = METADATA_DIR / "validation_results.json"
        with out_path.open("w", encoding="utf-8") as fh:
            json.dump(results, fh, indent=2, ensure_ascii=False)

    return results


if __name__ == "__main__":
    setup_logging()
    docs = discover_pdfs()
    if not docs:
        print("No PDF files found in data/raw/documents/.")
    else:
        validation_results = validate_all_pdfs(docs)
        for item in validation_results:
            dup_info = f" [DUP of {item['duplicate_of']}]" if item["is_duplicate"] else ""
            print(
                f"{item['document_id']} | {item['filename']} | "
                f"{item['category']} | pages={item['page_count']} | words={item['total_words_preview']}{dup_info}"
            )

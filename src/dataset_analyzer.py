"""
Dataset Analyzer & Phase 1 Pipeline Runner

Orchestrates the complete Phase 1 workflow:
1. Discover PDFs in data/raw/documents/ (detecting SHA-256 duplicates; retaining all raw files)
2. Validate every PDF (pdf_validator.py)
3. Extract text page by page with OCR fallback (text_extractor.py)
   - Supports `--reuse-existing` so already-extracted text pages are preserved
     and OCR only runs on scanned/insufficient pages.
   - Skips duplicate-excluded PDFs from OCR processing and FAISS indexing.
4. Clean extracted text conservatively (text_cleaner.py)
5. Analyze statistics, OCR quality, topic coverage, duplicates, and readiness
6. Generate comprehensive reports:
   - data/reports/dataset_summary_report.xlsx
   - data/reports/dataset_summary_report.md
   - data/processed/metadata/dataset_manifest.json
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Set, Tuple

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from document_loader import (
    METADATA_DIR,
    RAW_DOCS_DIR,
    REPORTS_DIR,
    discover_pdfs,
    ensure_project_directories,
    format_file_size,
    setup_logging,
)
from ocr_processor import verify_tesseract_runtime
from pdf_validator import (
    CATEGORY_CORRUPTED,
    CATEGORY_EMPTY,
    CATEGORY_SCANNED_OCR,
    validate_all_pdfs,
)
from text_cleaner import clean_all_documents
from text_extractor import extract_all_documents

TEXTILE_TOPIC_KEYWORDS: Dict[str, List[str]] = {
    "Textile Fibres (General)": [
        "fibre", "fiber", "fibres", "fibers", "staple", "filament", "cellulose",
        "polymer", "fineness", "tenacity", "elongation", "moisture regain", "crimp",
    ],
    "Natural Textile Materials": [
        "natural fibre", "natural fiber", "wool", "flax", "linen", "jute", "hemp",
        "ramie", "bast fibre", "bast fiber", "keratin", "sericin", "fibroin", "coir",
    ],
    "Cotton Processing & Ginning": [
        "cotton", "ginning", "gin", "bale", "blowroom", "carding", "combing",
        "drawing", "roving", "lint", "seed cotton", "opening and cleaning", "sliver",
    ],
    "Cotton Yarns & Spinning": [
        "yarn", "spinning", "ring spinning", "open-end", "rotor spinning", "twist",
        "yarn count", "ply yarn", "tpi", "single yarn", "winding", "drafting", "spindle",
    ],
    "Silk Manufacturing": [
        "silk", "sericulture", "silkworm", "cocoon", "reeling", "degumming",
        "raw silk", "mulberry", "tasar", "muga", "eri", "throwing", "bombyx",
    ],
    "Weaving & Fabric Formation": [
        "weaving", "loom", "warp", "weft", "shuttle", "rapier", "air-jet", "shedding",
        "picking", "beating-up", "plain weave", "twill", "satin", "sizing", "warping",
    ],
    "Knitting & Nonwovens": [
        "knitting", "knitted", "weft knitting", "warp knitting", "wale", "course",
        "loop", "nonwoven", "non-woven", "needle punch", "spunbond", "meltblown",
    ],
    "Dyeing, Printing & Finishing": [
        "dyeing", "dye", "bleaching", "scouring", "mercerizing", "mercerization",
        "printing", "finishing", "pigment", "vat dye", "reactive dye", "stenter",
    ],
    "Textile Mathematics & Calculations": [
        "tex", "denier", "ne", "nm", "gsm", "twist multiplier", "production calculation",
        "draft", "efficiency", "formula", "equation", "ratio", "percentage", "coefficient",
        "counts", "weight", "length", "hanks", "reed", "pick", "multiplier",
    ],
    "Textile Technology & Machinery": [
        "machinery", "automation", "cad", "cam", "sensor", "textile technology",
        "speed", "rpm", "tension", "quality control", "process control",
    ],
    "Textile Testing & Quality": [
        "testing", "tensile", "abrasion", "shrinkage", "colorfastness", "colourfastness",
        "upi", "cv%", "hairiness", "neps", "strength", "standard", "astm", "iso",
    ],
    "Man-Made & Synthetic Fibres": [
        "polyester", "nylon", "polyamide", "acrylic", "rayon", "viscose", "spandex",
        "elastane", "melt spinning", "wet spinning", "synthetic fibre", "synthetic fiber",
    ],
}

MIN_TOPIC_DISTINCT_TERMS = 2
MIN_TOPIC_TOTAL_HITS = 5


def _assess_extraction_quality(val: Dict, ext: Dict, cln: Dict) -> str:
    """Rate extraction quality as Good, Moderate, Poor, or Excluded (Duplicate)."""
    if ext.get("is_duplicate"):
        return "Excluded (Duplicate)"

    status = ext.get("processing_status", "Failed")
    page_count = max(ext.get("page_count", 0), 1)
    extracted_pages = ext.get("extracted_pages_count", 0)
    total_words = cln.get("total_cleaned_words", 0)
    words_per_page = total_words / page_count
    extraction_ratio = extracted_pages / page_count
    special_issues = val.get("has_special_char_issues", False)
    unreadable_tables = ext.get("total_tables_unreadable", 0)
    ocr_avg_conf = ext.get("ocr_avg_confidence")

    if status == "Failed" or extracted_pages == 0 or total_words < 50:
        return "Poor"

    if (
        status == "Success"
        and extraction_ratio >= 0.95
        and words_per_page >= 80
        and not special_issues
        and unreadable_tables == 0
        and (ocr_avg_conf is None or ocr_avg_conf >= 75.0)
    ):
        return "Good"

    if extraction_ratio >= 0.6 and words_per_page >= 30:
        return "Moderate"

    return "Poor"


def _analyze_topics(cleaned_records: List[Dict]) -> Tuple[List[Dict], Dict[str, List[str]]]:
    """Detect textile subjects strictly from active (non-duplicate) cleaned documents."""
    topic_rows: List[Dict] = []
    doc_to_topics: Dict[str, List[str]] = defaultdict(list)

    compiled_patterns = {
        topic: [
            (kw, re.compile(r"\b" + re.escape(kw) + r"\b", re.IGNORECASE))
            for kw in keywords
        ]
        for topic, keywords in TEXTILE_TOPIC_KEYWORDS.items()
    }

    doc_texts = {
        c["document_id"]: (
            c["document_name"],
            "\n".join(p.get("cleaned_text", "") for p in c.get("pages", [])),
        )
        for c in cleaned_records
        if c.get("include_in_index", True)
    }

    for topic, patterns in compiled_patterns.items():
        covering_docs: List[str] = []
        total_hits = 0
        matched_keywords_global: Set[str] = set()
        per_doc_evidence: List[str] = []

        for doc_id, (doc_name, text) in doc_texts.items():
            if not text.strip():
                continue
            doc_hits = 0
            doc_distinct = 0
            for kw, pat in patterns:
                hits = len(pat.findall(text))
                if hits > 0:
                    doc_hits += hits
                    doc_distinct += 1
                    matched_keywords_global.add(kw)

            if doc_distinct >= MIN_TOPIC_DISTINCT_TERMS and doc_hits >= MIN_TOPIC_TOTAL_HITS:
                covering_docs.append(f"{doc_id} ({doc_name})")
                doc_to_topics[doc_id].append(topic)
                per_doc_evidence.append(f"{doc_id}: {doc_hits} hits")
                total_hits += doc_hits

        topic_rows.append(
            {
                "Topic": topic,
                "Covered": "Yes" if covering_docs else "No",
                "Document Count": len(covering_docs),
                "Covering Documents": "; ".join(covering_docs) if covering_docs else "None detected",
                "Total Keyword Hits": total_hits,
                "Matched Terms": ", ".join(sorted(matched_keywords_global)) if matched_keywords_global else "—",
                "Evidence": "; ".join(per_doc_evidence) if per_doc_evidence else "Insufficient evidence in extracted text",
            }
        )

    return topic_rows, dict(doc_to_topics)


def _shingle_set(text: str, k: int = 5, max_words: int = 6000) -> Set[str]:
    """Build a set of lowercase word k-shingles for near-duplicate checking."""
    words = re.findall(r"[a-z0-9]+", text.lower())[:max_words]
    if len(words) < k:
        return {" ".join(words)} if words else set()
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


def _detect_duplicates_and_overlaps(
    doc_records: List[Dict],
    cleaned_records: List[Dict],
    doc_to_topics: Dict[str, List[str]],
    jaccard_threshold: float = 0.5,
) -> Tuple[List[Dict], List[Dict]]:
    """Detect exact SHA-256 duplicates, near-duplicate active content, and topic overlaps."""
    duplicates: List[Dict] = []
    overlaps: List[Dict] = []

    by_id = {d["document_id"]: d for d in doc_records}
    for d in doc_records:
        if d.get("is_duplicate") and d.get("duplicate_of"):
            canon = by_id.get(d["duplicate_of"], {})
            duplicates.append(
                {
                    "Type": "Exact File Duplicate (SHA-256)",
                    "Canonical Document": f"{d['duplicate_of']} ({canon.get('filename', '')})",
                    "Duplicate Document": f"{d['document_id']} ({d['filename']})",
                    "Similarity": "100.0%",
                    "SHA-256 (Prefix)": d.get("sha256", "")[:16],
                    "Action Taken": f"Both raw PDFs retained; {d['document_id']} excluded from processing & FAISS indexing.",
                }
            )

    # Near-duplicate check across ACTIVE unique documents only
    shingles_map: Dict[str, Tuple[str, Set[str]]] = {}
    for c in cleaned_records:
        if not c.get("include_in_index", True):
            continue
        full_text = " ".join(p.get("cleaned_text", "") for p in c.get("pages", []))
        if len(full_text.split()) >= 50:
            shingles_map[c["document_id"]] = (c["document_name"], _shingle_set(full_text))

    doc_ids = sorted(shingles_map.keys())
    for i in range(len(doc_ids)):
        for j in range(i + 1, len(doc_ids)):
            id1, id2 = doc_ids[i], doc_ids[j]
            name1, s1 = shingles_map[id1]
            name2, s2 = shingles_map[id2]
            if not s1 or not s2:
                continue
            union = len(s1 | s2)
            jaccard = len(s1 & s2) / union if union else 0.0
            if jaccard >= jaccard_threshold:
                duplicates.append(
                    {
                        "Type": "Near-Duplicate Text Content",
                        "Canonical Document": f"{id1} ({name1})",
                        "Duplicate Document": f"{id2} ({name2})",
                        "Similarity": f"{jaccard * 100:.1f}%",
                        "SHA-256 (Prefix)": "N/A",
                        "Action Taken": "Review whether both documents should remain active.",
                    }
                )

    name_lookup = {c["document_id"]: c["document_name"] for c in cleaned_records}
    topic_doc_ids = sorted(doc_to_topics.keys())
    for i in range(len(topic_doc_ids)):
        for j in range(i + 1, len(topic_doc_ids)):
            id1, id2 = topic_doc_ids[i], topic_doc_ids[j]
            shared = sorted(set(doc_to_topics[id1]) & set(doc_to_topics[id2]))
            if shared:
                overlaps.append(
                    {
                        "Document A": f"{id1} ({name_lookup.get(id1, '')})",
                        "Document B": f"{id2} ({name_lookup.get(id2, '')})",
                        "Shared Topics Count": len(shared),
                        "Shared Topics": ", ".join(shared),
                    }
                )

    return duplicates, overlaps


def _collect_quality_issues(
    validation_results: List[Dict],
    extraction_records: List[Dict],
    cleaned_records: List[Dict],
    duplicates: List[Dict],
) -> List[Dict]:
    """Highlight unresolved or review-worthy data quality observations."""
    issues: List[Dict] = []
    ext_map = {e["document_id"]: e for e in extraction_records}
    cln_map = {c["document_id"]: c for c in cleaned_records}

    for val in validation_results:
        doc_id = val["document_id"]
        fname = val["filename"]
        ext = ext_map.get(doc_id, {})
        cln = cln_map.get(doc_id, {})

        if ext.get("is_duplicate"):
            issues.append(
                {
                    "Document ID": doc_id,
                    "Filename": fname,
                    "Issue Type": "Duplicate Document (Resolved)",
                    "Severity": "Info",
                    "Details": f"Exact SHA-256 copy of {ext.get('duplicate_of')}. Raw file preserved.",
                    "Suggested Action": "No action needed — marked excluded in manifest for Phase 2.",
                }
            )
            continue

        category = val.get("category", "")
        if category == CATEGORY_CORRUPTED:
            issues.append(
                {
                    "Document ID": doc_id,
                    "Filename": fname,
                    "Issue Type": "Corrupted / Unreadable PDF",
                    "Severity": "High",
                    "Details": val.get("error_message") or val.get("reason", ""),
                    "Suggested Action": val.get("recommended_action", "Replace or repair file."),
                }
            )
        elif category == CATEGORY_EMPTY or cln.get("total_cleaned_words", 0) < 100:
            issues.append(
                {
                    "Document ID": doc_id,
                    "Filename": fname,
                    "Issue Type": "Insufficient Text",
                    "Severity": "High",
                    "Details": f"Only {cln.get('total_cleaned_words', 0)} cleaned words available.",
                    "Suggested Action": "Inspect manually; remove if blank or replace with full version.",
                }
            )

        ocr_fail = ext.get("ocr_pages_failed_or_unavailable", [])
        if ocr_fail:
            issues.append(
                {
                    "Document ID": doc_id,
                    "Filename": fname,
                    "Issue Type": "OCR Failed / Unavailable",
                    "Severity": "High",
                    "Details": f"{len(ocr_fail)} page(s) failed OCR (e.g., page {ocr_fail[0]['page_number']}: {ocr_fail[0]['reason']})",
                    "Suggested Action": "Inspect failed image/diagram pages manually.",
                }
            )

        poor_pages = ext.get("ocr_poor_or_unusable_pages", [])
        if poor_pages:
            pg_nums = [p["page_number"] for p in poor_pages]
            issues.append(
                {
                    "Document ID": doc_id,
                    "Filename": fname,
                    "Issue Type": "Low-Confidence / Poor OCR Pages",
                    "Severity": "Medium",
                    "Details": f"{len(poor_pages)} OCR page(s) rated Poor/Unusable: {pg_nums[:20]}"
                    + ("..." if len(pg_nums) > 20 else ""),
                    "Suggested Action": "Spot-check math formulas, diagrams, or faint scans on these pages in *_ocr.txt.",
                }
            )

        if ext.get("total_tables_unreadable", 0) > 0:
            issues.append(
                {
                    "Document ID": doc_id,
                    "Filename": fname,
                    "Issue Type": "Unreadable / Empty Tables",
                    "Severity": "Medium",
                    "Details": f"{ext['total_tables_unreadable']} detected table(s) yielded no text.",
                    "Suggested Action": "Inspect table pages manually (may be embedded images).",
                }
            )

        if val.get("has_special_char_issues"):
            issues.append(
                {
                    "Document ID": doc_id,
                    "Filename": fname,
                    "Issue Type": "Special Character / Encoding Issues",
                    "Severity": "Low",
                    "Details": "; ".join(val.get("special_char_summary", [])),
                    "Suggested Action": "Spot-check symbols/bullets on pages: "
                    + str(val.get("special_char_pages", [])[:20]),
                }
            )

    for dup in duplicates:
        if "Near-Duplicate" in dup["Type"]:
            issues.append(
                {
                    "Document ID": "MULTIPLE",
                    "Filename": f"{dup['Canonical Document']} vs {dup['Duplicate Document']}",
                    "Issue Type": dup["Type"],
                    "Severity": "Medium",
                    "Details": f"Similarity {dup['Similarity']} — {dup['Action Taken']}",
                    "Suggested Action": "Review whether both documents should stay in index.",
                }
            )

    return issues


def _build_ocr_observations(ocr_page_rows: List[Dict], ocr_available: bool, ocr_msg: str) -> List[str]:
    """Summarize concrete OCR results and quality observations."""
    if not ocr_page_rows:
        return ["No pages required OCR."]
    if not ocr_available:
        return [f"Tesseract OCR is unavailable ({ocr_msg}); {len(ocr_page_rows)} scanned page(s) remain unprocessed."]

    total = len(ocr_page_rows)
    succeeded = sum(1 for r in ocr_page_rows if r["OCR Status"] == "ocr_success")
    failed = total - succeeded
    confs = [r["Avg Confidence (%)"] for r in ocr_page_rows if isinstance(r["Avg Confidence (%)"], (int, float))]
    avg_conf = round(sum(confs) / len(confs), 2) if confs else None

    qual_counts: Dict[str, int] = defaultdict(int)
    for r in ocr_page_rows:
        qual_counts[r["OCR Quality"]] += 1

    obs = [
        f"Tesseract runtime verified: {ocr_msg}",
        f"Processed {total} scanned page(s): {succeeded} succeeded, {failed} failed/empty/unusable.",
    ]
    if avg_conf is not None:
        obs.append(f"Average OCR word confidence across scanned pages: {avg_conf}%.")
    obs.append(
        "OCR page quality breakdown: "
        + ", ".join(f"{k}={v}" for k, v in sorted(qual_counts.items()))
        + "."
    )

    poor_list = [f"{r['Document ID']} p.{r['Page Number']} ({r['Avg Confidence (%)']}%)" for r in ocr_page_rows if r["OCR Quality"] in ("Poor", "Unusable")]
    if poor_list:
        obs.append(
            f"Pages flagged Poor/Unusable (likely diagrams, covers, or faint mathematical scans): "
            + ", ".join(poor_list[:20])
            + ("..." if len(poor_list) > 20 else "")
        )
    else:
        obs.append("No OCR pages were rated Poor or Unusable.")

    return obs


def _build_recommendations(
    overview: Dict,
    topic_rows: List[Dict],
    quality_issues: List[Dict],
    ocr_available: bool,
) -> List[str]:
    """Generate final evidence-based dataset readiness assessment for Phase 2."""
    recs: List[str] = []
    active_pdfs = overview["Active Unique PDFs (For Indexing)"]
    if active_pdfs == 0:
        return [
            "No active PDF documents available. Upload textile PDFs to `data/raw/documents/` and re-run Phase 1."
        ]

    failed_pdfs = overview["Total Failed PDFs (Active)"]
    ocr_failed_pages = overview["Total OCR Pages Failed / Unavailable"]
    total_cleaned_words = overview["Total Cleaned Words (Active Unique Corpus)"]

    if failed_pdfs == 0 and ocr_failed_pages == 0:
        recs.append(
            f"**Final Readiness Verdict: READY for Phase 2.** All {active_pdfs} unique active documents are processed ({total_cleaned_words:,} cleaned words), duplicate excluded cleanly, and all scanned pages recovered via OCR."
        )
    elif failed_pdfs == 0 and active_pdfs >= 1 and total_cleaned_words >= 50000:
        recs.append(
            f"**Final Readiness Verdict: READY FOR PHASE 2 (with minor OCR caveats noted).** All {active_pdfs} unique active documents are processed ({total_cleaned_words:,} cleaned words) with the exact duplicate excluded. {ocr_failed_pages} image/scanned page(s) yielded empty/low-quality OCR and are documented transparently."
        )
    else:
        recs.append(
            "**Final Readiness Verdict: READY WITH CAVEATS.** Review flagged documents/pages before indexing."
        )

    dup_excluded = overview["Exact Duplicate PDFs Excluded"]
    if dup_excluded > 0:
        recs.append(
            f"{dup_excluded} exact SHA-256 duplicate PDF(s) remain preserved in `data/raw/documents/` and are marked `include_in_index: false` in `dataset_manifest.json` so Phase 2 excludes them automatically."
        )

    low_conf_docs = [i for i in quality_issues if i["Issue Type"] == "Low-Confidence / Poor OCR Pages"]
    if low_conf_docs:
        recs.append(
            "OCR output from scanned math pages (notably *Textile Mathematics*) should be verified carefully during Phase 3 evaluation, as complex fractions/equations can introduce minor OCR noise."
        )

    uncovered = [t["Topic"] for t in topic_rows if t["Covered"] == "No"]
    if uncovered:
        recs.append(
            "Uncovered textile taxonomy subjects: " + ", ".join(uncovered) + "."
        )
    else:
        recs.append("All 12 core textile taxonomy subjects show verifiable evidence across the active unique corpus.")

    return recs


def _style_excel_sheet(ws) -> None:
    """Apply clean, readable formatting to an openpyxl worksheet."""
    header_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=10)
    wrap_align = Alignment(vertical="top", wrap_text=True)

    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(vertical="center", horizontal="left", wrap_text=True)

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    for col_idx in range(1, ws.max_column + 1):
        max_len = 12
        col_letter = get_column_letter(col_idx)
        for row_idx in range(1, ws.max_row + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            if row_idx > 1:
                cell.alignment = wrap_align
            val_str = str(cell.value) if cell.value is not None else ""
            first_line_len = max((len(part) for part in val_str.splitlines()), default=0)
            if first_line_len > max_len:
                max_len = first_line_len
        ws.column_dimensions[col_letter].width = min(max_len + 4, 54)


def _write_excel_report(
    excel_path: Path,
    overview: Dict,
    doc_rows: List[Dict],
    validation_rows: List[Dict],
    topic_rows: List[Dict],
    duplicates: List[Dict],
    overlaps: List[Dict],
    quality_issues: List[Dict],
    ocr_page_rows: List[Dict],
    ocr_observations: List[str],
    recommendations: List[str],
) -> None:
    """Write multi-sheet styled Excel summary report."""
    excel_path.parent.mkdir(parents=True, exist_ok=True)

    with pd.ExcelWriter(excel_path, engine="openpyxl") as writer:
        pd.DataFrame([{"Metric": k, "Value": v} for k, v in overview.items()]).to_excel(
            writer, sheet_name="Overview", index=False
        )
        pd.DataFrame(doc_rows).to_excel(writer, sheet_name="Document Analysis", index=False)
        pd.DataFrame(validation_rows).to_excel(writer, sheet_name="Validation Details", index=False)
        pd.DataFrame(topic_rows).to_excel(writer, sheet_name="Content & Topics", index=False)
        pd.DataFrame(
            duplicates if duplicates else [{"Notice": "No duplicates detected."}]
        ).to_excel(writer, sheet_name="Duplicates", index=False)
        pd.DataFrame(
            overlaps if overlaps else [{"Notice": "No topic overlaps detected."}]
        ).to_excel(writer, sheet_name="Topic Overlap", index=False)
        pd.DataFrame(
            quality_issues if quality_issues else [{"Notice": "No quality issues detected."}]
        ).to_excel(writer, sheet_name="Quality Issues", index=False)
        pd.DataFrame(
            ocr_page_rows if ocr_page_rows else [{"Notice": "No pages required OCR."}]
        ).to_excel(writer, sheet_name="OCR Page Log", index=False)
        pd.DataFrame(
            [{"#": i, "OCR Observation": o} for i, o in enumerate(ocr_observations, start=1)]
        ).to_excel(writer, sheet_name="OCR Observations", index=False)
        pd.DataFrame(
            [{"#": i, "Recommendation": r.replace("**", "")} for i, r in enumerate(recommendations, start=1)]
        ).to_excel(writer, sheet_name="Recommendations", index=False)

        for sheet in writer.book.worksheets:
            _style_excel_sheet(sheet)


def _df_to_markdown(rows: List[Dict], empty_msg: str) -> str:
    """Render list of dicts as a clean GitHub-Flavored Markdown table."""
    if not rows:
        return f"_{empty_msg}_\n"
    headers = list(rows[0].keys())
    lines = ["| " + " | ".join(headers) + " |"]
    lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
    for row in rows:
        vals = [str(row.get(h, "")).replace("\n", " ").replace("|", "\\|") for h in headers]
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines) + "\n"


def _write_markdown_report(
    md_path: Path,
    overview: Dict,
    doc_rows: List[Dict],
    validation_rows: List[Dict],
    topic_rows: List[Dict],
    duplicates: List[Dict],
    overlaps: List[Dict],
    quality_issues: List[Dict],
    ocr_page_rows: List[Dict],
    ocr_observations: List[str],
    recommendations: List[str],
    ocr_available: bool,
    ocr_msg: str,
) -> None:
    """Write comprehensive Markdown dataset summary report."""
    md_path.parent.mkdir(parents=True, exist_ok=True)
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    sections: List[str] = [
        "# Textile RAG Dataset Summary Report (Phase 1 — Updated Post-OCR & Deduplication)",
        "",
        f"**Generated:** {generated_at}  ",
        f"**Source Directory:** `data/raw/documents/` (all original PDFs preserved untouched)  ",
        f"**Tesseract OCR Status:** {'Available & Verified' if ocr_available else 'Unavailable'} — {ocr_msg}",
        "",
        "---",
        "",
        "## A. Overall Dataset Statistics",
        "",
        "| Metric | Value |",
        "| --- | --- |",
    ]
    for k, v in overview.items():
        sections.append(f"| {k} | {v} |")

    sections.extend(
        [
            "",
            "---",
            "",
            "## B. Individual Document Analysis",
            "",
            _df_to_markdown(doc_rows, "No PDF documents uploaded yet."),
            "",
            "### Validation & Index Status Details",
            "",
            _df_to_markdown(validation_rows, "No validation results available yet."),
            "",
            "---",
            "",
            "## C. Duplicate Document Resolution",
            "",
            _df_to_markdown(duplicates, "No exact or near-duplicate documents detected."),
            "",
            "---",
            "",
            "## D. OCR Processing & Quality Observations",
            "",
        ]
    )
    for idx, obs in enumerate(ocr_observations, start=1):
        sections.append(f"{idx}. {obs}")

    sections.extend(
        [
            "",
            "### Per-Page OCR Results",
            "",
            _df_to_markdown(ocr_page_rows, "No pages required OCR."),
            "",
            "---",
            "",
            "## E. Content Analysis (Active Unique Corpus)",
            "",
            "Topics below are computed strictly over the **active unique documents** (`include_in_index = True`) with minimum 2 distinct terms and 5 total hits per document.",
            "",
            _df_to_markdown(topic_rows, "No topic analysis available yet."),
            "",
            "### Overlapping Subjects Across Active Documents",
            "",
            _df_to_markdown(overlaps, "No multi-document topic overlaps detected."),
            "",
            "---",
            "",
            "## F. Data Quality Analysis",
            "",
            _df_to_markdown(quality_issues, "No data quality issues detected."),
            "",
            "---",
            "",
            "## G. Final Dataset Readiness Assessment & Recommendations",
            "",
        ]
    )
    for idx, rec in enumerate(recommendations, start=1):
        sections.append(f"{idx}. {rec}")
    sections.append("")

    md_path.write_text("\n".join(sections), encoding="utf-8")


def run_phase1_pipeline(
    documents_dir: Path | None = None,
    enable_ocr_fallback: bool = True,
    reuse_existing: bool = False,
) -> Dict:
    """Execute the Phase 1 validation, OCR extraction, cleaning, and reporting pipeline."""
    ensure_project_directories()
    logger = setup_logging()
    logger.info("Starting Phase 1 pipeline (reuse_existing=%s)...", reuse_existing)

    ocr_available, ocr_msg = verify_tesseract_runtime()
    logger.info("Tesseract check: working=%s | %s", ocr_available, ocr_msg)

    # Step 1: Discover PDFs (marks SHA-256 duplicates; keeps all raw files untouched)
    doc_records = discover_pdfs(directory=documents_dir)

    # Step 2: Validate every PDF
    validation_results = validate_all_pdfs(doc_records, save_report=True) if doc_records else []

    # Step 3: Extract text (reusing good pages when requested; skipping duplicates)
    extraction_records = (
        extract_all_documents(
            doc_records,
            validation_results=validation_results,
            enable_ocr_fallback=enable_ocr_fallback,
            reuse_existing=reuse_existing,
        )
        if doc_records
        else []
    )

    # Step 4: Clean text conservatively (merging OCR text cleanly; marking duplicates excluded)
    cleaned_records = clean_all_documents(extraction_records, save_outputs=True) if extraction_records else []

    val_map = {v["document_id"]: v for v in validation_results}
    ext_map = {e["document_id"]: e for e in extraction_records}
    cln_map = {c["document_id"]: c for c in cleaned_records}

    doc_rows: List[Dict] = []
    validation_rows: List[Dict] = []
    ocr_page_rows: List[Dict] = []

    total_size_bytes_all = sum(d.get("file_size_bytes", 0) for d in doc_records)
    total_size_bytes_active = sum(d.get("file_size_bytes", 0) for d in doc_records if d.get("include_in_index", True))

    active_docs = 0
    duplicate_docs = 0
    success_count = 0
    partial_count = 0
    failed_count = 0
    ocr_docs_count = 0

    total_pages_all = 0
    total_pages_active = 0
    total_extracted_pages = 0
    total_empty_pages = 0
    total_failed_pages = 0
    total_ocr_required_pages = 0
    total_ocr_succeeded_pages = 0
    total_ocr_failed_pages = 0
    total_ocr_poor_pages = 0
    total_pymupdf_words = 0
    total_ocr_words = 0
    total_cleaned_words = 0
    total_cleaned_chars = 0
    all_ocr_confs: List[float] = []

    active_doc_ids: List[str] = []
    excluded_doc_ids: List[str] = []

    for doc in doc_records:
        doc_id = doc["document_id"]
        val = val_map[doc_id]
        ext = ext_map[doc_id]
        cln = cln_map[doc_id]

        is_dup = bool(doc.get("is_duplicate", False))
        include_in_index = bool(doc.get("include_in_index", not is_dup))
        quality = _assess_extraction_quality(val, ext, cln)
        status = ext["processing_status"]
        total_pages_all += ext["page_count"]

        if is_dup:
            duplicate_docs += 1
            excluded_doc_ids.append(doc_id)
        else:
            active_docs += 1
            active_doc_ids.append(doc_id)
            total_pages_active += ext["page_count"]
            total_extracted_pages += ext["extracted_pages_count"]
            total_empty_pages += ext["empty_pages_count"]
            total_failed_pages += ext["failed_pages_count"]
            total_ocr_required_pages += len(ext["ocr_pages_required"])
            total_ocr_succeeded_pages += len(ext["ocr_pages_succeeded"])
            total_ocr_failed_pages += len(ext["ocr_pages_failed_or_unavailable"])
            total_ocr_poor_pages += len(ext.get("ocr_poor_or_unusable_pages", []))
            total_pymupdf_words += ext["total_extracted_words"]
            total_ocr_words += ext["total_ocr_words"]
            total_cleaned_words += cln["total_cleaned_words"]
            total_cleaned_chars += cln["total_cleaned_chars"]

            if status == "Success":
                success_count += 1
            elif status == "Partial":
                partial_count += 1
            else:
                failed_count += 1

            if ext["ocr_required"]:
                ocr_docs_count += 1

        doc_rows.append(
            {
                "Document ID": doc_id,
                "Filename": doc["filename"],
                "File Size": doc["file_size_display"],
                "Page Count": ext["page_count"],
                "Extracted Pages": ext["extracted_pages_count"] if not is_dup else 0,
                "Failed Pages": ext["failed_pages_count"] if not is_dup else 0,
                "PyMuPDF Words": ext["total_extracted_words"] if not is_dup else 0,
                "OCR Words": ext["total_ocr_words"] if not is_dup else 0,
                "Cleaned Words": cln["total_cleaned_words"] if not is_dup else 0,
                "OCR Required": "Yes" if (ext["ocr_required"] and not is_dup) else "No",
                "OCR Avg Conf (%)": ext["ocr_avg_confidence"] if ext["ocr_avg_confidence"] is not None else "—",
                "Include in Index": "Yes" if include_in_index else "No (Duplicate)",
                "Extraction Quality": quality,
                "Processing Status": status,
            }
        )

        validation_rows.append(
            {
                "Document ID": doc_id,
                "Filename": doc["filename"],
                "Category": val["category"],
                "Include in Index": "Yes" if include_in_index else f"No (Duplicate of {doc['duplicate_of']})",
                "Opens": "Yes" if val["opens_successfully"] else "No",
                "Encrypted": "Yes" if val["needs_password"] else "No",
                "Selectable Text": "Yes" if val["has_selectable_text"] else "No",
                "Scanned Images": "Yes" if val["contains_scanned_images"] else "No",
                "Empty Pages": val["empty_pages_count"],
                "Tables Found": val["tables_total"],
                "Unreadable Tables": val["tables_unreadable"],
                "Special Char Issues": "Yes" if val["has_special_char_issues"] else "No",
                "Reason / Notes": val.get("reason", ""),
                "Recommended Action": val.get("recommended_action", ""),
            }
        )

        if not is_dup:
            for p in ext.get("pages", []):
                if p.get("ocr_required"):
                    conf = p.get("ocr_avg_confidence")
                    if isinstance(conf, (int, float)):
                        all_ocr_confs.append(conf)
                    ocr_page_rows.append(
                        {
                            "Document ID": doc_id,
                            "Filename": doc["filename"],
                            "Page Number": p["page_number"],
                            "OCR Status": p["extraction_status"],
                            "OCR Quality": p.get("ocr_quality") or "—",
                            "Avg Confidence (%)": conf if conf is not None else "—",
                            "Low-Conf Words (%)": p.get("ocr_low_conf_word_pct", 0.0),
                            "OCR Words": p.get("ocr_word_count", 0),
                            "Notes": p.get("error_message") or "OCR extracted successfully.",
                        }
                    )

    avg_ocr_conf_overall = round(sum(all_ocr_confs) / len(all_ocr_confs), 2) if all_ocr_confs else "N/A"

    overview: Dict = {
        "Total PDFs Uploaded (Raw Folder)": len(doc_records),
        "Exact Duplicate PDFs Excluded": duplicate_docs,
        "Active Unique PDFs (For Indexing)": active_docs,
        "Total Active PDFs Successfully Processed": success_count,
        "Total Active PDFs Partially Processed": partial_count,
        "Total Active PDFs Requiring OCR": ocr_docs_count,
        "Total Failed PDFs (Active)": failed_count,
        "Total Pages Across All Uploaded PDFs": total_pages_all,
        "Total Pages Across Active Unique PDFs": total_pages_active,
        "Total Active Pages Successfully Extracted": total_extracted_pages,
        "Total Empty Pages (Active)": total_empty_pages,
        "Total Failed / Unusable Pages (Active)": total_failed_pages,
        "Total OCR Pages Required (Active)": total_ocr_required_pages,
        "Total OCR Pages Succeeded": total_ocr_succeeded_pages,
        "Total OCR Pages Failed / Unavailable": total_ocr_failed_pages,
        "Total OCR Pages Rated Poor / Unusable": total_ocr_poor_pages,
        "Average OCR Confidence (All OCR Pages)": f"{avg_ocr_conf_overall}%" if isinstance(avg_ocr_conf_overall, (int, float)) else avg_ocr_conf_overall,
        "Total PyMuPDF Extracted Words (Active)": total_pymupdf_words,
        "Total OCR-Extracted Words (Active)": total_ocr_words,
        "Total Cleaned Words (Active Unique Corpus)": total_cleaned_words,
        "Total Cleaned Characters (Active Unique Corpus)": total_cleaned_chars,
        "Total Size (All Uploaded PDFs)": format_file_size(total_size_bytes_all),
        "Total Size (Active Unique PDFs)": format_file_size(total_size_bytes_active),
    }

    topic_rows, doc_to_topics = _analyze_topics(cleaned_records)
    duplicates, overlaps = _detect_duplicates_and_overlaps(doc_records, cleaned_records, doc_to_topics)
    quality_issues = _collect_quality_issues(validation_results, extraction_records, cleaned_records, duplicates)
    ocr_observations = _build_ocr_observations(ocr_page_rows, ocr_available, ocr_msg)
    recommendations = _build_recommendations(overview, topic_rows, quality_issues, ocr_available)

    excel_path = REPORTS_DIR / "dataset_summary_report.xlsx"
    md_path = REPORTS_DIR / "dataset_summary_report.md"

    _write_excel_report(
        excel_path=excel_path,
        overview=overview,
        doc_rows=doc_rows,
        validation_rows=validation_rows,
        topic_rows=topic_rows,
        duplicates=duplicates,
        overlaps=overlaps,
        quality_issues=quality_issues,
        ocr_page_rows=ocr_page_rows,
        ocr_observations=ocr_observations,
        recommendations=recommendations,
    )
    _write_markdown_report(
        md_path=md_path,
        overview=overview,
        doc_rows=doc_rows,
        validation_rows=validation_rows,
        topic_rows=topic_rows,
        duplicates=duplicates,
        overlaps=overlaps,
        quality_issues=quality_issues,
        ocr_page_rows=ocr_page_rows,
        ocr_observations=ocr_observations,
        recommendations=recommendations,
        ocr_available=ocr_available,
        ocr_msg=ocr_msg,
    )

    manifest = {
        "generated_at": datetime.now().isoformat(),
        "documents_dir": str(documents_dir or RAW_DOCS_DIR),
        "overview": overview,
        "ocr_available": ocr_available,
        "ocr_status": ocr_msg,
        "active_document_ids": active_doc_ids,
        "excluded_document_ids": excluded_doc_ids,
        "duplicates": duplicates,
        "documents": [
            {
                "document_id": d["document_id"],
                "filename": d["filename"],
                "sha256": d["sha256"],
                "is_duplicate": d["is_duplicate"],
                "duplicate_of": d["duplicate_of"],
                "include_in_index": d["include_in_index"],
                "cleaned_text_file": cln_map[d["document_id"]].get("cleaned_text_file"),
                "cleaned_words": cln_map[d["document_id"]].get("total_cleaned_words", 0),
                "processing_status": ext_map[d["document_id"]].get("processing_status"),
            }
            for d in doc_records
        ],
        "excel_report": str(excel_path),
        "markdown_report": str(md_path),
    }
    manifest_path = METADATA_DIR / "dataset_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    logger.info("Phase 1 pipeline completed. Reports written to %s and %s", excel_path, md_path)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run Phase 1 dataset validation, OCR, cleaning, and reporting.")
    parser.add_argument(
        "--reuse-existing",
        action="store_true",
        help="Reuse already-extracted non-OCR pages and only run OCR on scanned/insufficient pages.",
    )
    args = parser.parse_args()
    summary = run_phase1_pipeline(reuse_existing=args.reuse_existing)
    print("\n=== UPDATED PHASE 1 SUMMARY ===")
    for key, val in summary["overview"].items():
        print(f"  {key}: {val}")
    print(f"\nActive Document IDs   : {summary['active_document_ids']}")
    print(f"Excluded Document IDs : {summary['excluded_document_ids']}")
    print(f"Excel report          : {summary['excel_report']}")
    print(f"Markdown report       : {summary['markdown_report']}")

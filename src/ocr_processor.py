"""
OCR Processor Module (Phase 1)

Provides Tesseract OCR fallback using PyMuPDF page rendering (no poppler
dependency required). Extracts text AND word-level OCR confidence in a single
pass using `pytesseract.image_to_data`, reconstructing paragraph/line structure
and flagging poor or unusable OCR pages transparently.

If Tesseract is unavailable, reports the exact reason and installation steps
without crashing or silently discarding affected pages.
"""

from __future__ import annotations

import logging
import shutil
import statistics
from typing import Dict, List, Optional, Tuple

import pymupdf

try:
    import pytesseract
    from pytesseract import Output
    from PIL import Image, ImageDraw, ImageOps
except ImportError:  # pragma: no cover
    pytesseract = None
    Output = None
    Image = None
    ImageDraw = None
    ImageOps = None

DEFAULT_OCR_DPI = 300
DEFAULT_OCR_LANG = "eng"
# PSM 3 (fully automatic page segmentation) handles textbook pages, tables, and formulas well.
DEFAULT_OCR_CONFIG = "--oem 3 --psm 3"


def check_tesseract_availability() -> Tuple[bool, str]:
    """Verify both Python wrappers and the system `tesseract` executable."""
    if pytesseract is None or Image is None:
        return (
            False,
            "Python packages 'pytesseract' and/or 'Pillow' are not installed. "
            "Install them with: pip install pytesseract Pillow",
        )

    tesseract_cmd = shutil.which("tesseract")
    if not tesseract_cmd:
        return (
            False,
            "Tesseract OCR executable was not found on PATH. "
            "Install it (macOS: 'brew install tesseract', Ubuntu/Debian: 'sudo apt-get install tesseract-ocr', "
            "Windows: install Tesseract-OCR and add it to PATH).",
        )

    try:
        version = pytesseract.get_tesseract_version()
        return True, f"Tesseract OCR v{version} available at {tesseract_cmd}"
    except Exception as exc:  # noqa: BLE001
        return False, f"Tesseract binary found at {tesseract_cmd}, but failed to run: {exc}"


def verify_tesseract_runtime() -> Tuple[bool, str]:
    """
    End-to-end smoke test verifying that Tesseract actually recognizes text
    from an in-memory rendered image.
    """
    available, msg = check_tesseract_availability()
    if not available:
        return False, msg

    try:
        img = Image.new("RGB", (600, 120), color="white")
        draw = ImageDraw.Draw(img)
        draw.text((20, 40), "Cotton Yarn Tex 20", fill="black")
        text = pytesseract.image_to_string(img, lang=DEFAULT_OCR_LANG).strip()
        if text:
            return True, f"{msg} | Smoke test passed (read: {text!r})"
        return False, f"{msg} | Smoke test returned empty text."
    except Exception as exc:  # noqa: BLE001
        return False, f"{msg} | Smoke test failed: {exc}"


def _reconstruct_text_from_data(data: Dict) -> Tuple[str, Optional[float], Optional[float], float, int]:
    """
    Reconstruct reading-order text preserving block/paragraph/line breaks
    from Tesseract `image_to_data` output, and compute confidence statistics.

    Returns
    -------
    tuple
        (text, avg_confidence, median_confidence, low_conf_word_pct, word_count)
    """
    n_items = len(data.get("text", []))
    confidences: List[float] = []
    lines_map: Dict[Tuple[int, int, int], List[str]] = {}
    order: List[Tuple[int, int, int]] = []

    for i in range(n_items):
        word = (data["text"][i] or "").strip()
        if not word:
            continue

        raw_conf = data["conf"][i]
        try:
            conf_val = float(raw_conf)
        except (ValueError, TypeError):
            conf_val = -1.0

        if conf_val >= 0:
            confidences.append(conf_val)

        key = (
            int(data["block_num"][i]),
            int(data["par_num"][i]),
            int(data["line_num"][i]),
        )
        if key not in lines_map:
            lines_map[key] = []
            order.append(key)
        lines_map[key].append(word)

    # Emit blank line between distinct paragraphs/blocks.
    out_lines: List[str] = []
    prev_par: Optional[Tuple[int, int]] = None
    for key in order:
        par_key = (key[0], key[1])
        if prev_par is not None and par_key != prev_par:
            out_lines.append("")
        out_lines.append(" ".join(lines_map[key]))
        prev_par = par_key

    full_text = "\n".join(out_lines).strip()
    word_count = len(full_text.split()) if full_text else 0

    if confidences:
        avg_conf = round(sum(confidences) / len(confidences), 2)
        med_conf = round(statistics.median(confidences), 2)
        low_conf_pct = round(100.0 * sum(1 for c in confidences if c < 60.0) / len(confidences), 2)
    else:
        avg_conf = None
        med_conf = None
        low_conf_pct = 0.0

    return full_text, avg_conf, med_conf, low_conf_pct, word_count


def _rate_ocr_quality(
    text: str,
    word_count: int,
    avg_confidence: Optional[float],
    low_conf_word_pct: float,
) -> str:
    """
    Classify OCR page output quality:
    - Good: >= 75% avg confidence, low error share, meaningful word count
    - Moderate: >= 55% avg confidence (spot-check recommended, e.g. formulas/tables)
    - Poor: low confidence (30–55%) or very noisy alpha ratio
    - Unusable: empty, < 3 words, or avg confidence < 30%
    """
    if not text or word_count == 0:
        return "Unusable"

    alnum_chars = sum(1 for ch in text if ch.isalnum())
    alnum_ratio = alnum_chars / max(len(text), 1)

    if avg_confidence is not None and avg_confidence < 30.0:
        return "Unusable"
    if alnum_ratio < 0.35 and word_count >= 5:
        return "Poor"
    if avg_confidence is None:
        return "Moderate" if word_count >= 15 else "Poor"
    if avg_confidence >= 75.0 and low_conf_word_pct <= 25.0 and word_count >= 10:
        return "Good"
    if avg_confidence >= 55.0:
        return "Moderate"
    return "Poor"


def ocr_pdf_page(
    page: pymupdf.Page,
    dpi: int = DEFAULT_OCR_DPI,
    lang: str = DEFAULT_OCR_LANG,
    config: str = DEFAULT_OCR_CONFIG,
    preprocess: bool = True,
) -> Dict:
    """
    Render a single PyMuPDF page to an image and run Tesseract OCR with
    word-level confidence scoring.
    """
    logger = logging.getLogger("textile_rag_phase1")
    is_available, availability_msg = check_tesseract_availability()

    if not is_available:
        return {
            "ocr_status": "ocr_unavailable",
            "ocr_text": "",
            "ocr_word_count": 0,
            "ocr_char_count": 0,
            "ocr_avg_confidence": None,
            "ocr_median_confidence": None,
            "ocr_low_conf_word_pct": 0.0,
            "ocr_quality": "Unavailable",
            "dpi": dpi,
            "lang": lang,
            "error_message": availability_msg,
        }

    try:
        pixmap = page.get_pixmap(dpi=dpi, alpha=False)
        mode = "RGB" if pixmap.n >= 3 else "L"
        img = Image.frombytes(mode, (pixmap.width, pixmap.height), pixmap.samples)

        if preprocess:
            img = ImageOps.grayscale(img)
            img = ImageOps.autocontrast(img)

        data = pytesseract.image_to_data(
            img,
            lang=lang,
            config=config,
            output_type=Output.DICT,
        )
        cleaned_ocr, avg_conf, med_conf, low_conf_pct, words = _reconstruct_text_from_data(data)
        quality = _rate_ocr_quality(cleaned_ocr, words, avg_conf, low_conf_pct)

        if not cleaned_ocr:
            status = "ocr_empty"
            err = "OCR completed but returned no readable text."
        elif quality == "Unusable":
            status = "ocr_poor"
            err = f"OCR returned unusable output (avg confidence: {avg_conf}%, words: {words})."
        else:
            status = "ocr_success"
            err = None

        return {
            "ocr_status": status,
            "ocr_text": cleaned_ocr,
            "ocr_word_count": words,
            "ocr_char_count": len(cleaned_ocr),
            "ocr_avg_confidence": avg_conf,
            "ocr_median_confidence": med_conf,
            "ocr_low_conf_word_pct": low_conf_pct,
            "ocr_quality": quality,
            "dpi": dpi,
            "lang": lang,
            "error_message": err,
        }
    except Exception as exc:  # noqa: BLE001
        logger.warning("OCR failed on page %d: %s", page.number + 1, exc)
        return {
            "ocr_status": "ocr_failed",
            "ocr_text": "",
            "ocr_word_count": 0,
            "ocr_char_count": 0,
            "ocr_avg_confidence": None,
            "ocr_median_confidence": None,
            "ocr_low_conf_word_pct": 0.0,
            "ocr_quality": "Failed",
            "dpi": dpi,
            "lang": lang,
            "error_message": f"Tesseract OCR error: {exc}",
        }


if __name__ == "__main__":
    ok, msg = verify_tesseract_runtime()
    print(f"OCR Working: {ok}\nDetails: {msg}")

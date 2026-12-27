# Textile RAG Dataset Summary Report (Phase 1 — Updated Post-OCR & Deduplication)

**Generated:** 2026-12-27 00:13:48  
**Source Directory:** `data/raw/documents/` (all original PDFs preserved untouched)  
**Tesseract OCR Status:** Available & Verified — Tesseract OCR v5.5.6 available at /opt/homebrew/bin/tesseract | Smoke test passed (read: 'Cotton Yarn Tex 20')

---

## A. Overall Dataset Statistics

| Metric | Value |
| --- | --- |
| Total PDFs Uploaded (Raw Folder) | 10 |
| Exact Duplicate PDFs Excluded | 1 |
| Active Unique PDFs (For Indexing) | 9 |
| Total Active PDFs Successfully Processed | 8 |
| Total Active PDFs Partially Processed | 1 |
| Total Active PDFs Requiring OCR | 4 |
| Total Failed PDFs (Active) | 0 |
| Total Pages Across All Uploaded PDFs | 544 |
| Total Pages Across Active Unique PDFs | 480 |
| Total Active Pages Successfully Extracted | 471 |
| Total Empty Pages (Active) | 8 |
| Total Failed / Unusable Pages (Active) | 1 |
| Total OCR Pages Required (Active) | 69 |
| Total OCR Pages Succeeded | 68 |
| Total OCR Pages Failed / Unavailable | 1 |
| Total OCR Pages Rated Poor / Unusable | 2 |
| Average OCR Confidence (All OCR Pages) | 87.85% |
| Total PyMuPDF Extracted Words (Active) | 98777 |
| Total OCR-Extracted Words (Active) | 25461 |
| Total Cleaned Words (Active Unique Corpus) | 123274 |
| Total Cleaned Characters (Active Unique Corpus) | 778652 |
| Total Size (All Uploaded PDFs) | 28.67 MB |
| Total Size (Active Unique PDFs) | 24.22 MB |

---

## B. Individual Document Analysis

| Document ID | Filename | File Size | Page Count | Extracted Pages | Failed Pages | PyMuPDF Words | OCR Words | Cleaned Words | OCR Required | OCR Avg Conf (%) | Include in Index | Extraction Quality | Processing Status |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DOC_001 | 124. Textile Handbook-1.pdf | 1.17 MB | 36 | 36 | 0 | 6021 | 6 | 6027 | Yes | 81.17 | Yes | Good | Success |
| DOC_002 | BAPARTIII-SILK.pdf | 95.46 KB | 3 | 3 | 0 | 539 | 0 | 539 | No | — | Yes | Good | Success |
| DOC_003 | CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf | 4.13 MB | 12 | 12 | 0 | 3101 | 0 | 3097 | No | — | Yes | Good | Success |
| DOC_004 | introduction-to-textile-fibres-various-authors.pdf | 5.64 MB | 75 | 75 | 0 | 13854 | 73 | 13893 | Yes | 86.94 | Yes | Moderate | Success |
| DOC_005 | natural-materials-for-the-textile-industry-alain-stout.pdf | 1.16 MB | 46 | 46 | 0 | 11571 | 0 | 11204 | No | — | Yes | Moderate | Success |
| DOC_006 | textile-manufacturing-processes-faheem-uddin-7956.pdf | 2.51 MB | 100 | 91 | 1 | 28097 | 11 | 27856 | Yes | 39.73 | Yes | Moderate | Partial |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 4.44 MB | 64 | 64 | 0 | 7 | 25371 | 25247 | Yes | 88.76 | Yes | Good | Success |
| DOC_008 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957 (1).pdf | 4.44 MB | 64 | 0 | 0 | 0 | 0 | 0 | No | — | No (Duplicate) | Excluded (Duplicate) | Duplicate - Excluded |
| DOC_009 | textile-technology-various-authors.pdf | 3.22 MB | 109 | 109 | 0 | 28083 | 0 | 27944 | No | — | Yes | Good | Success |
| DOC_010 | textile-yarns-cotton-incorporated-7958.pdf | 1.86 MB | 35 | 35 | 0 | 7504 | 0 | 7467 | No | — | Yes | Good | Success |


### Validation & Index Status Details

| Document ID | Filename | Category | Include in Index | Opens | Encrypted | Selectable Text | Scanned Images | Empty Pages | Tables Found | Unreadable Tables | Special Char Issues | Reason / Notes | Recommended Action |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DOC_001 | 124. Textile Handbook-1.pdf | Partially extractable | Yes | Yes | No | Yes | Yes | 0 | 17 | 0 | No | Document mixes selectable text pages with 1 scanned/image-heavy page(s) requiring OCR. | Use PyMuPDF for text pages, run OCR on scanned pages, and manually inspect failed pages. |
| DOC_002 | BAPARTIII-SILK.pdf | Fully extractable | Yes | Yes | No | Yes | No | 0 | 0 | 0 | No | All pages contain selectable, cleanly extractable text. | Proceed directly with standard PyMuPDF text extraction. |
| DOC_003 | CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf | Fully extractable | Yes | Yes | No | Yes | No | 0 | 1 | 0 | No | All pages contain selectable, cleanly extractable text. | Proceed directly with standard PyMuPDF text extraction. |
| DOC_004 | introduction-to-textile-fibres-various-authors.pdf | Partially extractable | Yes | Yes | No | Yes | Yes | 0 | 10 | 0 | Yes | Document mixes selectable text pages with 3 scanned/image-heavy page(s) requiring OCR. | Use PyMuPDF for text pages, run OCR on scanned pages, and manually inspect failed pages. |
| DOC_005 | natural-materials-for-the-textile-industry-alain-stout.pdf | Fully extractable | Yes | Yes | No | Yes | No | 0 | 0 | 0 | Yes | All pages contain selectable, cleanly extractable text. | Proceed directly with standard PyMuPDF text extraction. |
| DOC_006 | textile-manufacturing-processes-faheem-uddin-7956.pdf | Partially extractable | Yes | Yes | No | Yes | Yes | 8 | 13 | 0 | No | Document mixes selectable text pages with 2 scanned/image-heavy page(s) requiring OCR, 8 empty page(s). | Use PyMuPDF for text pages, run OCR on scanned pages, and manually inspect failed pages. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | Scanned PDF requiring OCR | Yes | Yes | No | Yes | Yes | 0 | 0 | 0 | No | Predominantly scanned PDF (63/64 page(s) require OCR; only 7 selectable words). | Run Tesseract OCR fallback on scanned pages and verify OCR output quality. |
| DOC_008 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957 (1).pdf | Scanned PDF requiring OCR | No (Duplicate of DOC_007) | Yes | No | Yes | Yes | 0 | 0 | 0 | No | Exact SHA-256 duplicate of DOC_007. Original file retained; excluded from OCR processing and FAISS indexing. | Exclude from knowledge base; use canonical document DOC_007. |
| DOC_009 | textile-technology-various-authors.pdf | Fully extractable | Yes | Yes | No | Yes | No | 0 | 10 | 0 | No | All pages contain selectable, cleanly extractable text. | Proceed directly with standard PyMuPDF text extraction. |
| DOC_010 | textile-yarns-cotton-incorporated-7958.pdf | Fully extractable | Yes | Yes | No | Yes | No | 0 | 3 | 0 | No | All pages contain selectable, cleanly extractable text. | Proceed directly with standard PyMuPDF text extraction. |


---

## C. Duplicate Document Resolution

| Type | Canonical Document | Duplicate Document | Similarity | SHA-256 (Prefix) | Action Taken |
| --- | --- | --- | --- | --- | --- |
| Exact File Duplicate (SHA-256) | DOC_007 (textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf) | DOC_008 (textile-mathematics-thomas-woodhouse-and-alexander-brand-7957 (1).pdf) | 100.0% | f2c4a48fd0bf66c9 | Both raw PDFs retained; DOC_008 excluded from processing & FAISS indexing. |


---

## D. OCR Processing & Quality Observations

1. Tesseract runtime verified: Tesseract OCR v5.5.6 available at /opt/homebrew/bin/tesseract | Smoke test passed (read: 'Cotton Yarn Tex 20')
2. Processed 69 scanned page(s): 68 succeeded, 1 failed/empty/unusable.
3. Average OCR word confidence across scanned pages: 87.85%.
4. OCR page quality breakdown: Good=66, Moderate=1, Poor=1, Unusable=1.
5. Pages flagged Poor/Unusable (likely diagrams, covers, or faint mathematical scans): DOC_006 p.4 (39.73%), DOC_006 p.5 (—%)

### Per-Page OCR Results

| Document ID | Filename | Page Number | OCR Status | OCR Quality | Avg Confidence (%) | Low-Conf Words (%) | OCR Words | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DOC_001 | 124. Textile Handbook-1.pdf | 36 | ocr_success | Moderate | 81.17 | 16.67 | 6 | OCR extracted successfully. |
| DOC_004 | introduction-to-textile-fibres-various-authors.pdf | 39 | ocr_success | Good | 82.8 | 10.0 | 10 | OCR extracted successfully. |
| DOC_004 | introduction-to-textile-fibres-various-authors.pdf | 42 | ocr_success | Good | 85.94 | 8.57 | 35 | OCR extracted successfully. |
| DOC_004 | introduction-to-textile-fibres-various-authors.pdf | 57 | ocr_success | Good | 92.07 | 0.0 | 28 | OCR extracted successfully. |
| DOC_006 | textile-manufacturing-processes-faheem-uddin-7956.pdf | 4 | ocr_success | Poor | 39.73 | 72.73 | 11 | OCR extracted successfully. |
| DOC_006 | textile-manufacturing-processes-faheem-uddin-7956.pdf | 5 | ocr_empty | Unusable | — | 0.0 | 0 | OCR completed but returned no readable text. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 2 | ocr_success | Good | 92.45 | 1.82 | 55 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 3 | ocr_success | Good | 88.25 | 5.87 | 341 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 4 | ocr_success | Good | 94.88 | 0.69 | 432 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 5 | ocr_success | Good | 92.2 | 4.56 | 461 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 6 | ocr_success | Good | 90.04 | 5.45 | 495 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 7 | ocr_success | Good | 89.09 | 8.33 | 384 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 8 | ocr_success | Good | 87.64 | 8.39 | 417 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 9 | ocr_success | Good | 89.73 | 6.19 | 404 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 10 | ocr_success | Good | 88.85 | 6.9 | 478 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 11 | ocr_success | Good | 90.65 | 5.45 | 385 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 12 | ocr_success | Good | 93.53 | 2.24 | 402 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 13 | ocr_success | Good | 90.24 | 5.9 | 373 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 14 | ocr_success | Good | 88.29 | 8.37 | 466 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 15 | ocr_success | Good | 91.75 | 4.39 | 319 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 16 | ocr_success | Good | 90.76 | 4.62 | 368 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 17 | ocr_success | Good | 91.55 | 3.84 | 443 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 18 | ocr_success | Good | 89.76 | 6.36 | 409 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 19 | ocr_success | Good | 91.41 | 4.07 | 369 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 20 | ocr_success | Good | 88.8 | 6.1 | 295 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 21 | ocr_success | Good | 89.57 | 5.81 | 344 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 22 | ocr_success | Good | 89.68 | 7.42 | 364 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 23 | ocr_success | Good | 90.35 | 4.5 | 311 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 24 | ocr_success | Good | 89.65 | 6.27 | 415 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 25 | ocr_success | Good | 83.31 | 12.46 | 345 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 26 | ocr_success | Good | 87.73 | 8.27 | 411 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 27 | ocr_success | Good | 85.17 | 11.03 | 263 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 28 | ocr_success | Good | 84.58 | 12.09 | 364 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 29 | ocr_success | Good | 88.15 | 8.48 | 495 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 30 | ocr_success | Good | 82.41 | 16.06 | 411 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 31 | ocr_success | Good | 91.21 | 4.7 | 383 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 32 | ocr_success | Good | 87.27 | 9.58 | 407 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 33 | ocr_success | Good | 87.3 | 10.03 | 319 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 34 | ocr_success | Good | 85.31 | 13.12 | 343 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 35 | ocr_success | Good | 88.48 | 8.64 | 428 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 36 | ocr_success | Good | 93.52 | 1.79 | 391 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 37 | ocr_success | Good | 92.06 | 3.85 | 390 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 38 | ocr_success | Good | 89.59 | 5.56 | 288 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 39 | ocr_success | Good | 89.25 | 7.06 | 439 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 40 | ocr_success | Good | 89.31 | 6.54 | 489 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 41 | ocr_success | Good | 89.94 | 6.35 | 362 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 42 | ocr_success | Good | 90.64 | 4.43 | 406 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 43 | ocr_success | Good | 87.61 | 9.2 | 413 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 44 | ocr_success | Good | 83.59 | 14.55 | 385 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 45 | ocr_success | Good | 83.91 | 13.33 | 285 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 46 | ocr_success | Good | 94.05 | 1.02 | 492 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 47 | ocr_success | Good | 91.56 | 5.15 | 369 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 48 | ocr_success | Good | 91.28 | 4.9 | 388 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 49 | ocr_success | Good | 84.62 | 13.33 | 285 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 50 | ocr_success | Good | 90.28 | 6.12 | 327 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 51 | ocr_success | Good | 86.09 | 11.46 | 384 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 52 | ocr_success | Good | 78.61 | 20.43 | 328 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 53 | ocr_success | Good | 87.58 | 9.94 | 312 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 54 | ocr_success | Good | 87.64 | 9.51 | 305 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 55 | ocr_success | Good | 90.57 | 5.88 | 272 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 56 | ocr_success | Good | 77.55 | 21.19 | 269 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 57 | ocr_success | Good | 81.42 | 16.73 | 532 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 58 | ocr_success | Good | 92.18 | 2.66 | 753 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 59 | ocr_success | Good | 92.17 | 2.92 | 686 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 60 | ocr_success | Good | 91.79 | 3.78 | 768 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 61 | ocr_success | Good | 90.33 | 5.7 | 667 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 62 | ocr_success | Good | 89.87 | 5.63 | 639 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 63 | ocr_success | Good | 89.68 | 5.6 | 697 | OCR extracted successfully. |
| DOC_007 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf | 64 | ocr_success | Good | 85.34 | 11.92 | 151 | OCR extracted successfully. |


---

## E. Content Analysis (Active Unique Corpus)

Topics below are computed strictly over the **active unique documents** (`include_in_index = True`) with minimum 2 distinct terms and 5 total hits per document.

| Topic | Covered | Document Count | Covering Documents | Total Keyword Hits | Matched Terms | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| Textile Fibres (General) | Yes | 8 | DOC_001 (124. Textile Handbook-1.pdf); DOC_002 (BAPARTIII-SILK.pdf); DOC_003 (CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf); DOC_004 (introduction-to-textile-fibres-various-authors.pdf); DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf); DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf); DOC_009 (textile-technology-various-authors.pdf); DOC_010 (textile-yarns-cotton-incorporated-7958.pdf) | 1033 | cellulose, crimp, elongation, fiber, fibers, fibre, fibres, filament, fineness, moisture regain, polymer, staple, tenacity | DOC_001: 91 hits; DOC_002: 9 hits; DOC_003: 35 hits; DOC_004: 273 hits; DOC_005: 136 hits; DOC_006: 250 hits; DOC_009: 55 hits; DOC_010: 184 hits |
| Natural Textile Materials | Yes | 6 | DOC_001 (124. Textile Handbook-1.pdf); DOC_004 (introduction-to-textile-fibres-various-authors.pdf); DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf); DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf); DOC_007 (textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf); DOC_009 (textile-technology-various-authors.pdf) | 430 | coir, fibroin, flax, hemp, jute, keratin, linen, natural fiber, natural fibre, ramie, wool | DOC_001: 13 hits; DOC_004: 86 hits; DOC_005: 283 hits; DOC_006: 19 hits; DOC_007: 22 hits; DOC_009: 7 hits |
| Cotton Processing & Ginning | Yes | 8 | DOC_001 (124. Textile Handbook-1.pdf); DOC_003 (CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf); DOC_004 (introduction-to-textile-fibres-various-authors.pdf); DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf); DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf); DOC_007 (textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf); DOC_009 (textile-technology-various-authors.pdf); DOC_010 (textile-yarns-cotton-incorporated-7958.pdf) | 692 | bale, blowroom, carding, combing, cotton, drawing, gin, ginning, lint, opening and cleaning, roving, seed cotton, sliver | DOC_001: 127 hits; DOC_003: 153 hits; DOC_004: 112 hits; DOC_005: 57 hits; DOC_006: 52 hits; DOC_007: 40 hits; DOC_009: 45 hits; DOC_010: 106 hits |
| Cotton Yarns & Spinning | Yes | 8 | DOC_001 (124. Textile Handbook-1.pdf); DOC_003 (CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf); DOC_004 (introduction-to-textile-fibres-various-authors.pdf); DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf); DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf); DOC_007 (textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf); DOC_009 (textile-technology-various-authors.pdf); DOC_010 (textile-yarns-cotton-incorporated-7958.pdf) | 1326 | drafting, open-end, ply yarn, ring spinning, rotor spinning, single yarn, spindle, spinning, tpi, twist, winding, yarn, yarn count | DOC_001: 120 hits; DOC_003: 62 hits; DOC_004: 239 hits; DOC_005: 54 hits; DOC_006: 192 hits; DOC_007: 56 hits; DOC_009: 217 hits; DOC_010: 386 hits |
| Silk Manufacturing | Yes | 3 | DOC_002 (BAPARTIII-SILK.pdf); DOC_004 (introduction-to-textile-fibres-various-authors.pdf); DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf) | 154 | bombyx, cocoon, degumming, mulberry, raw silk, reeling, silk, silkworm, throwing | DOC_002: 36 hits; DOC_004: 48 hits; DOC_005: 70 hits |
| Weaving & Fabric Formation | Yes | 8 | DOC_001 (124. Textile Handbook-1.pdf); DOC_003 (CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf); DOC_004 (introduction-to-textile-fibres-various-authors.pdf); DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf); DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf); DOC_007 (textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf); DOC_009 (textile-technology-various-authors.pdf); DOC_010 (textile-yarns-cotton-incorporated-7958.pdf) | 1287 | air-jet, beating-up, loom, picking, plain weave, rapier, satin, shedding, shuttle, sizing, twill, warp, warping, weaving, weft | DOC_001: 65 hits; DOC_003: 25 hits; DOC_004: 280 hits; DOC_005: 113 hits; DOC_006: 26 hits; DOC_007: 31 hits; DOC_009: 726 hits; DOC_010: 21 hits |
| Knitting & Nonwovens | Yes | 7 | DOC_001 (124. Textile Handbook-1.pdf); DOC_003 (CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf); DOC_004 (introduction-to-textile-fibres-various-authors.pdf); DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf); DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf); DOC_009 (textile-technology-various-authors.pdf); DOC_010 (textile-yarns-cotton-incorporated-7958.pdf) | 295 | course, knitted, knitting, loop, non-woven, nonwoven, wale, warp knitting, weft knitting | DOC_001: 60 hits; DOC_003: 11 hits; DOC_004: 138 hits; DOC_005: 17 hits; DOC_006: 36 hits; DOC_009: 17 hits; DOC_010: 16 hits |
| Dyeing, Printing & Finishing | Yes | 6 | DOC_001 (124. Textile Handbook-1.pdf); DOC_003 (CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf); DOC_004 (introduction-to-textile-fibres-various-authors.pdf); DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf); DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf); DOC_009 (textile-technology-various-authors.pdf) | 779 | bleaching, dye, dyeing, finishing, mercerization, pigment, printing, reactive dye, scouring, vat dye | DOC_001: 42 hits; DOC_003: 14 hits; DOC_004: 271 hits; DOC_005: 8 hits; DOC_006: 94 hits; DOC_009: 350 hits |
| Textile Mathematics & Calculations | Yes | 8 | DOC_001 (124. Textile Handbook-1.pdf); DOC_003 (CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf); DOC_004 (introduction-to-textile-fibres-various-authors.pdf); DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf); DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf); DOC_007 (textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf); DOC_009 (textile-technology-various-authors.pdf); DOC_010 (textile-yarns-cotton-incorporated-7958.pdf) | 689 | coefficient, counts, denier, draft, efficiency, equation, formula, hanks, length, ne, nm, percentage, pick, ratio, reed, tex, weight | DOC_001: 32 hits; DOC_003: 7 hits; DOC_004: 82 hits; DOC_005: 7 hits; DOC_006: 92 hits; DOC_007: 201 hits; DOC_009: 201 hits; DOC_010: 67 hits |
| Textile Technology & Machinery | Yes | 6 | DOC_001 (124. Textile Handbook-1.pdf); DOC_004 (introduction-to-textile-fibres-various-authors.pdf); DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf); DOC_007 (textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf); DOC_009 (textile-technology-various-authors.pdf); DOC_010 (textile-yarns-cotton-incorporated-7958.pdf) | 363 | automation, cad, cam, machinery, process control, quality control, rpm, sensor, speed, tension, textile technology | DOC_001: 22 hits; DOC_004: 19 hits; DOC_006: 96 hits; DOC_007: 25 hits; DOC_009: 189 hits; DOC_010: 12 hits |
| Textile Testing & Quality | Yes | 8 | DOC_001 (124. Textile Handbook-1.pdf); DOC_003 (CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf); DOC_004 (introduction-to-textile-fibres-various-authors.pdf); DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf); DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf); DOC_007 (textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf); DOC_009 (textile-technology-various-authors.pdf); DOC_010 (textile-yarns-cotton-incorporated-7958.pdf) | 299 | abrasion, astm, colorfastness, hairiness, iso, neps, shrinkage, standard, strength, tensile, testing | DOC_001: 50 hits; DOC_003: 9 hits; DOC_004: 59 hits; DOC_005: 8 hits; DOC_006: 99 hits; DOC_007: 8 hits; DOC_009: 38 hits; DOC_010: 28 hits |
| Man-Made & Synthetic Fibres | Yes | 6 | DOC_001 (124. Textile Handbook-1.pdf); DOC_004 (introduction-to-textile-fibres-various-authors.pdf); DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf); DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf); DOC_009 (textile-technology-various-authors.pdf); DOC_010 (textile-yarns-cotton-incorporated-7958.pdf) | 233 | acrylic, elastane, melt spinning, nylon, polyamide, polyester, rayon, spandex, synthetic fiber, synthetic fibre, viscose, wet spinning | DOC_001: 19 hits; DOC_004: 138 hits; DOC_005: 12 hits; DOC_006: 46 hits; DOC_009: 10 hits; DOC_010: 8 hits |


### Overlapping Subjects Across Active Documents

| Document A | Document B | Shared Topics Count | Shared Topics |
| --- | --- | --- | --- |
| DOC_001 (124. Textile Handbook-1.pdf) | DOC_002 (BAPARTIII-SILK.pdf) | 1 | Textile Fibres (General) |
| DOC_001 (124. Textile Handbook-1.pdf) | DOC_003 (CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf) | 8 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Dyeing, Printing & Finishing, Knitting & Nonwovens, Textile Fibres (General), Textile Mathematics & Calculations, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_001 (124. Textile Handbook-1.pdf) | DOC_004 (introduction-to-textile-fibres-various-authors.pdf) | 11 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Dyeing, Printing & Finishing, Knitting & Nonwovens, Man-Made & Synthetic Fibres, Natural Textile Materials, Textile Fibres (General), Textile Mathematics & Calculations, Textile Technology & Machinery, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_001 (124. Textile Handbook-1.pdf) | DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf) | 10 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Dyeing, Printing & Finishing, Knitting & Nonwovens, Man-Made & Synthetic Fibres, Natural Textile Materials, Textile Fibres (General), Textile Mathematics & Calculations, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_001 (124. Textile Handbook-1.pdf) | DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf) | 11 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Dyeing, Printing & Finishing, Knitting & Nonwovens, Man-Made & Synthetic Fibres, Natural Textile Materials, Textile Fibres (General), Textile Mathematics & Calculations, Textile Technology & Machinery, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_001 (124. Textile Handbook-1.pdf) | DOC_007 (textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf) | 7 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Natural Textile Materials, Textile Mathematics & Calculations, Textile Technology & Machinery, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_001 (124. Textile Handbook-1.pdf) | DOC_009 (textile-technology-various-authors.pdf) | 11 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Dyeing, Printing & Finishing, Knitting & Nonwovens, Man-Made & Synthetic Fibres, Natural Textile Materials, Textile Fibres (General), Textile Mathematics & Calculations, Textile Technology & Machinery, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_001 (124. Textile Handbook-1.pdf) | DOC_010 (textile-yarns-cotton-incorporated-7958.pdf) | 9 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Knitting & Nonwovens, Man-Made & Synthetic Fibres, Textile Fibres (General), Textile Mathematics & Calculations, Textile Technology & Machinery, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_002 (BAPARTIII-SILK.pdf) | DOC_003 (CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf) | 1 | Textile Fibres (General) |
| DOC_002 (BAPARTIII-SILK.pdf) | DOC_004 (introduction-to-textile-fibres-various-authors.pdf) | 2 | Silk Manufacturing, Textile Fibres (General) |
| DOC_002 (BAPARTIII-SILK.pdf) | DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf) | 2 | Silk Manufacturing, Textile Fibres (General) |
| DOC_002 (BAPARTIII-SILK.pdf) | DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf) | 1 | Textile Fibres (General) |
| DOC_002 (BAPARTIII-SILK.pdf) | DOC_009 (textile-technology-various-authors.pdf) | 1 | Textile Fibres (General) |
| DOC_002 (BAPARTIII-SILK.pdf) | DOC_010 (textile-yarns-cotton-incorporated-7958.pdf) | 1 | Textile Fibres (General) |
| DOC_003 (CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf) | DOC_004 (introduction-to-textile-fibres-various-authors.pdf) | 8 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Dyeing, Printing & Finishing, Knitting & Nonwovens, Textile Fibres (General), Textile Mathematics & Calculations, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_003 (CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf) | DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf) | 8 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Dyeing, Printing & Finishing, Knitting & Nonwovens, Textile Fibres (General), Textile Mathematics & Calculations, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_003 (CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf) | DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf) | 8 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Dyeing, Printing & Finishing, Knitting & Nonwovens, Textile Fibres (General), Textile Mathematics & Calculations, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_003 (CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf) | DOC_007 (textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf) | 5 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Textile Mathematics & Calculations, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_003 (CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf) | DOC_009 (textile-technology-various-authors.pdf) | 8 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Dyeing, Printing & Finishing, Knitting & Nonwovens, Textile Fibres (General), Textile Mathematics & Calculations, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_003 (CEK_Chap_7_Processing_From_Gin_To_Fabric.pdf) | DOC_010 (textile-yarns-cotton-incorporated-7958.pdf) | 7 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Knitting & Nonwovens, Textile Fibres (General), Textile Mathematics & Calculations, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_004 (introduction-to-textile-fibres-various-authors.pdf) | DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf) | 11 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Dyeing, Printing & Finishing, Knitting & Nonwovens, Man-Made & Synthetic Fibres, Natural Textile Materials, Silk Manufacturing, Textile Fibres (General), Textile Mathematics & Calculations, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_004 (introduction-to-textile-fibres-various-authors.pdf) | DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf) | 11 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Dyeing, Printing & Finishing, Knitting & Nonwovens, Man-Made & Synthetic Fibres, Natural Textile Materials, Textile Fibres (General), Textile Mathematics & Calculations, Textile Technology & Machinery, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_004 (introduction-to-textile-fibres-various-authors.pdf) | DOC_007 (textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf) | 7 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Natural Textile Materials, Textile Mathematics & Calculations, Textile Technology & Machinery, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_004 (introduction-to-textile-fibres-various-authors.pdf) | DOC_009 (textile-technology-various-authors.pdf) | 11 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Dyeing, Printing & Finishing, Knitting & Nonwovens, Man-Made & Synthetic Fibres, Natural Textile Materials, Textile Fibres (General), Textile Mathematics & Calculations, Textile Technology & Machinery, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_004 (introduction-to-textile-fibres-various-authors.pdf) | DOC_010 (textile-yarns-cotton-incorporated-7958.pdf) | 9 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Knitting & Nonwovens, Man-Made & Synthetic Fibres, Textile Fibres (General), Textile Mathematics & Calculations, Textile Technology & Machinery, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf) | DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf) | 10 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Dyeing, Printing & Finishing, Knitting & Nonwovens, Man-Made & Synthetic Fibres, Natural Textile Materials, Textile Fibres (General), Textile Mathematics & Calculations, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf) | DOC_007 (textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf) | 6 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Natural Textile Materials, Textile Mathematics & Calculations, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf) | DOC_009 (textile-technology-various-authors.pdf) | 10 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Dyeing, Printing & Finishing, Knitting & Nonwovens, Man-Made & Synthetic Fibres, Natural Textile Materials, Textile Fibres (General), Textile Mathematics & Calculations, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_005 (natural-materials-for-the-textile-industry-alain-stout.pdf) | DOC_010 (textile-yarns-cotton-incorporated-7958.pdf) | 8 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Knitting & Nonwovens, Man-Made & Synthetic Fibres, Textile Fibres (General), Textile Mathematics & Calculations, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf) | DOC_007 (textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf) | 7 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Natural Textile Materials, Textile Mathematics & Calculations, Textile Technology & Machinery, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf) | DOC_009 (textile-technology-various-authors.pdf) | 11 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Dyeing, Printing & Finishing, Knitting & Nonwovens, Man-Made & Synthetic Fibres, Natural Textile Materials, Textile Fibres (General), Textile Mathematics & Calculations, Textile Technology & Machinery, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_006 (textile-manufacturing-processes-faheem-uddin-7956.pdf) | DOC_010 (textile-yarns-cotton-incorporated-7958.pdf) | 9 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Knitting & Nonwovens, Man-Made & Synthetic Fibres, Textile Fibres (General), Textile Mathematics & Calculations, Textile Technology & Machinery, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_007 (textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf) | DOC_009 (textile-technology-various-authors.pdf) | 7 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Natural Textile Materials, Textile Mathematics & Calculations, Textile Technology & Machinery, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_007 (textile-mathematics-thomas-woodhouse-and-alexander-brand-7957.pdf) | DOC_010 (textile-yarns-cotton-incorporated-7958.pdf) | 6 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Textile Mathematics & Calculations, Textile Technology & Machinery, Textile Testing & Quality, Weaving & Fabric Formation |
| DOC_009 (textile-technology-various-authors.pdf) | DOC_010 (textile-yarns-cotton-incorporated-7958.pdf) | 9 | Cotton Processing & Ginning, Cotton Yarns & Spinning, Knitting & Nonwovens, Man-Made & Synthetic Fibres, Textile Fibres (General), Textile Mathematics & Calculations, Textile Technology & Machinery, Textile Testing & Quality, Weaving & Fabric Formation |


---

## F. Data Quality Analysis

| Document ID | Filename | Issue Type | Severity | Details | Suggested Action |
| --- | --- | --- | --- | --- | --- |
| DOC_004 | introduction-to-textile-fibres-various-authors.pdf | Special Character / Encoding Issues | Low | Private Use Area glyphs on 12 page(s) | Spot-check symbols/bullets on pages: [6, 14, 35, 45, 58, 59, 63, 65, 66, 67, 71, 72] |
| DOC_005 | natural-materials-for-the-textile-industry-alain-stout.pdf | Special Character / Encoding Issues | Low | Private Use Area glyphs on 7 page(s) | Spot-check symbols/bullets on pages: [6, 9, 10, 16, 17, 31, 45] |
| DOC_006 | textile-manufacturing-processes-faheem-uddin-7956.pdf | OCR Failed / Unavailable | High | 1 page(s) failed OCR (e.g., page 5: OCR completed but returned no readable text.) | Inspect failed image/diagram pages manually. |
| DOC_006 | textile-manufacturing-processes-faheem-uddin-7956.pdf | Low-Confidence / Poor OCR Pages | Medium | 2 OCR page(s) rated Poor/Unusable: [4, 5] | Spot-check math formulas, diagrams, or faint scans on these pages in *_ocr.txt. |
| DOC_008 | textile-mathematics-thomas-woodhouse-and-alexander-brand-7957 (1).pdf | Duplicate Document (Resolved) | Info | Exact SHA-256 copy of DOC_007. Raw file preserved. | No action needed — marked excluded in manifest for Phase 2. |


---

## G. Final Dataset Readiness Assessment & Recommendations

1. **Final Readiness Verdict: READY FOR PHASE 2 (with minor OCR caveats noted).** All 9 unique active documents are processed (123,274 cleaned words) with the exact duplicate excluded. 1 image/scanned page(s) yielded empty/low-quality OCR and are documented transparently.
2. 1 exact SHA-256 duplicate PDF(s) remain preserved in `data/raw/documents/` and are marked `include_in_index: false` in `dataset_manifest.json` so Phase 2 excludes them automatically.
3. OCR output from scanned math pages (notably *Textile Mathematics*) should be verified carefully during Phase 3 evaluation, as complex fractions/equations can introduce minor OCR noise.
4. All 12 core textile taxonomy subjects show verifiable evidence across the active unique corpus.

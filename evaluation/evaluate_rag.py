"""
Phase 3 Evaluation Runner

Runs the exact 12-question dataset in `evaluation/test_questions.json` against
either the unchanged `baseline` retriever or the `improved` hybrid retriever
and writes structured CSV + detailed JSON outputs for honest comparison.

Usage:
    python evaluation/evaluate_rag.py --mode baseline
    python evaluation/evaluate_rag.py --mode improved
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path
from typing import Dict, List

EVAL_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = EVAL_DIR.parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from rag_pipeline import TextileRAGPipeline

QUESTIONS_PATH = EVAL_DIR / "test_questions.json"


def _score_key_facts(answer: str, key_facts: List[str]) -> tuple[float, List[str]]:
    """Transparent key-fact coverage score (0.0 to 1.0)."""
    if not key_facts:
        return 0.0, []
    low = (answer or "").lower()
    matched = [kf for kf in key_facts if kf.lower() in low]
    return round(len(matched) / len(key_facts), 4), matched


def _evaluate_single(pipeline: TextileRAGPipeline, q: Dict, mode: str, top_k: int) -> Dict:
    """Run one question and compute objective retrieval/answer/citation metrics."""
    question_id = q["question_id"]
    category = q["category"]
    question_text = q["question"]
    is_available = bool(q["expected_answer_available"])
    expected_doc_ids = set(q.get("expected_document_ids", []))
    expected_pages = set(q.get("expected_page_numbers", []))
    key_facts = q.get("key_facts", [])

    # Force exact baseline vs improved retrieval mode on same model & index.
    t0 = time.perf_counter()
    res = pipeline.answer_question(
        question=question_text,
        top_k=top_k,
        retrieval_mode=mode,
    ) if _supports_mode_arg(pipeline) else pipeline.answer_question(
        question=question_text,
        top_k=top_k,
    )
    elapsed = round(time.perf_counter() - t0, 3)

    if res.get("error"):
        raise RuntimeError(f"Error on {question_id} ({mode}): {res['error']}")

    retrieved_chunks = res.get("retrieved_chunks", [])
    sources = res.get("sources", [])
    answer = res.get("answer", "")
    is_insufficient = bool(res.get("is_insufficient", False))
    k_returned = len(retrieved_chunks)

    retrieved_doc_names = [f"{c['document_id']}:{c['document_name']}" for c in retrieved_chunks]
    retrieved_pages = [f"{c['document_id']}:p{c['page_number']}" for c in retrieved_chunks]
    sim_scores = [round(float(c.get("similarity_score", 0.0)), 4) for c in retrieved_chunks]

    # Count repeated (doc_id, page_number) pairs within Top-K
    page_keys = [(c["document_id"], int(c["page_number"])) for c in retrieved_chunks]
    duplicate_page_chunks = len(page_keys) - len(set(page_keys))

    # Ground-truth citation verification: ensure zero fabricated citations.
    retrieved_key_set = set(page_keys)
    fabricated_citations = sum(
        1 for s in sources if (s["document_id"], int(s["page_number"])) not in retrieved_key_set
    )

    if is_available:
        # Strict doc-match AND page-match precision@K over retrieved chunks.
        doc_hits = sum(1 for c in retrieved_chunks if c["document_id"] in expected_doc_ids)
        strict_hits = sum(
            1
            for c in retrieved_chunks
            if c["document_id"] in expected_doc_ids and int(c["page_number"]) in expected_pages
        )
        precision_doc = round(doc_hits / k_returned, 4) if k_returned else 0.0
        precision_strict = round(strict_hits / k_returned, 4) if k_returned else 0.0

        found_doc_ids = {c["document_id"] for c in retrieved_chunks}
        found_pages = {int(c["page_number"]) for c in retrieved_chunks if c["document_id"] in expected_doc_ids}
        recall_doc = round(len(found_doc_ids & expected_doc_ids) / len(expected_doc_ids), 4) if expected_doc_ids else 0.0
        recall_page = round(len(found_pages & expected_pages) / len(expected_pages), 4) if expected_pages else 0.0

        if is_insufficient:
            answer_correctness = 0.0
            matched_facts: List[str] = []
        else:
            answer_correctness, matched_facts = _score_key_facts(answer, key_facts)

        if sources:
            valid_cited = sum(1 for s in sources if s["document_id"] in expected_doc_ids)
            citation_accuracy = round(valid_cited / len(sources), 4)
        else:
            citation_accuracy = 0.0

        unavailable_handling = ""
        false_positive_chunks = 0
    else:
        precision_doc = None
        precision_strict = None
        recall_doc = None
        recall_page = None
        matched_facts = []
        unavailable_handling = 1.0 if is_insufficient else 0.0
        answer_correctness = 1.0 if is_insufficient else 0.0
        citation_accuracy = 1.0 if (is_insufficient and len(sources) == 0) else 0.0
        false_positive_chunks = k_returned

    chunk_previews = [
        f"[{c['document_id']} p.{c['page_number']} sim={c.get('similarity_score', 0.0):.3f}] "
        + c["chunk_text"].replace("\n", " ")[:120]
        for c in retrieved_chunks
    ]

    return {
        "question_id": question_id,
        "category": category,
        "question": question_text,
        "expected_answer_available": is_available,
        "generated_answer": answer,
        "is_insufficient": is_insufficient,
        "retrieved_count": k_returned,
        "retrieved_documents": " | ".join(retrieved_doc_names),
        "retrieved_pages": " | ".join(retrieved_pages),
        "similarity_scores": " | ".join(str(s) for s in sim_scores),
        "top_similarity": max(sim_scores) if sim_scores else 0.0,
        "duplicate_page_chunks": duplicate_page_chunks,
        "false_positive_chunks": false_positive_chunks,
        "fabricated_citations": fabricated_citations,
        "precision_at_k_doc": precision_doc if precision_doc is not None else "",
        "precision_at_k_page": precision_strict if precision_strict is not None else "",
        "recall_at_k_doc": recall_doc if recall_doc is not None else "",
        "recall_at_k_page": recall_page if recall_page is not None else "",
        "answer_correctness": answer_correctness,
        "matched_key_facts": "; ".join(matched_facts),
        "citation_accuracy": citation_accuracy,
        "unavailable_handling": unavailable_handling,
        "response_time_sec": elapsed,
        "cited_sources": " | ".join(f"{s['document_id']}:{s['document_name']}:p{s['page_number']}" for s in sources),
        "retrieved_chunks_preview": " || ".join(chunk_previews),
    }


def _supports_mode_arg(pipeline: TextileRAGPipeline) -> bool:
    import inspect
    return "retrieval_mode" in inspect.signature(pipeline.answer_question).parameters


def run_evaluation(mode: str, top_k: int = 5) -> None:
    questions = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))
    pipeline = TextileRAGPipeline()
    assert pipeline.load_index(), "FAISS index not found in vector_db/."

    print(f"Running {mode.upper()} evaluation on {len(questions)} questions (model={pipeline.config.gemini_model}, top_k={top_k})...")
    rows: List[Dict] = []

    for q in questions:
        row = _evaluate_single(pipeline, q, mode=mode, top_k=top_k)
        rows.append(row)
        print(
            f"  {row['question_id']} | {row['category'][:10]} | k={row['retrieved_count']} "
            f"| top_sim={row['top_similarity']:.4f} | P_doc={row['precision_at_k_doc']} "
            f"| R_doc={row['recall_at_k_doc']} | Ans={row['answer_correctness']} "
            f"| Cit={row['citation_accuracy']} | {row['response_time_sec']}s"
        )

    out_csv = EVAL_DIR / f"{mode}_results.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    # Also update summary metrics printout
    ans_rows = [r for r in rows if r["expected_answer_available"]]
    unav_rows = [r for r in rows if not r["expected_answer_available"]]

    avg = lambda vals: round(sum(vals) / len(vals), 4) if vals else 0.0
    summary = {
        "mode": mode,
        "model": pipeline.config.gemini_model,
        "top_k": top_k,
        "precision_at_k_doc": avg([float(r["precision_at_k_doc"]) for r in ans_rows]),
        "precision_at_k_page": avg([float(r["precision_at_k_page"]) for r in ans_rows]),
        "recall_at_k_doc": avg([float(r["recall_at_k_doc"]) for r in ans_rows]),
        "recall_at_k_page": avg([float(r["recall_at_k_page"]) for r in ans_rows]),
        "answer_correctness_overall": avg([float(r["answer_correctness"]) for r in rows]),
        "answer_correctness_answerable": avg([float(r["answer_correctness"]) for r in ans_rows]),
        "citation_accuracy_overall": avg([float(r["citation_accuracy"]) for r in rows]),
        "unavailable_handling": avg([float(r["unavailable_handling"]) for r in unav_rows]),
        "avg_false_positive_chunks_unav": avg([float(r["false_positive_chunks"]) for r in unav_rows]),
        "avg_duplicate_page_chunks": avg([float(r["duplicate_page_chunks"]) for r in rows]),
        "total_fabricated_citations": sum(int(r["fabricated_citations"]) for r in rows),
        "avg_response_time_sec": round(sum(float(r["response_time_sec"]) for r in rows) / len(rows), 3),
    }

    summary_path = EVAL_DIR / f"{mode}_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print(f"\n=== {mode.upper()} SUMMARY ===")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    print(f"Saved CSV     : {out_csv}")
    print(f"Saved Summary : {summary_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["baseline", "improved"], required=True)
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()
    run_evaluation(mode=args.mode, top_k=args.top_k)

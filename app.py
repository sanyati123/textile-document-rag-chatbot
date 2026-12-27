"""
TEXTILE KNOWLEDGE ASSISTANT — Streamlit RAG Chatbot (Phase 2)

AI-Powered Document-Based Textile Information Retrieval
LabhTex Consulting LLP | AI/ML Engineer Assessment

Run locally with:
    streamlit run app.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from config import DEFAULT_CONFIG, INSUFFICIENT_INFO_RESPONSE
from rag_pipeline import TextileRAGPipeline

# ---------------------------------------------------------------------------
# Page Configuration & Subtle Textile-Inspired Styling
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Textile Knowledge Assistant",
    page_icon="🧵",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
/* Subtle textile palette: linen cream, indigo warp, cotton terracotta, sage */
:root {
    --warp-indigo: #1B365D;
    --warp-indigo-soft: #2C4E7E;
    --cotton-accent: #B86B43;
    --linen-bg: #F7F4EE;
    --card-bg: #FFFFFF;
    --sage-ok: #3B6B52;
    --border-subtle: #E2DDD3;
    --text-primary: #1F242B;
    --text-muted: #5A6270;
}

/* Main container polish */
.block-container {
    padding-top: 1.6rem;
    padding-bottom: 2rem;
    max-width: 980px;
}

/* Header banner with subtle woven stripe accent */
.tka-header {
    background: linear-gradient(135deg, #1B365D 0%, #274877 100%);
    color: #FFFFFF;
    padding: 1.4rem 1.8rem;
    border-radius: 12px;
    border-bottom: 4px solid #B86B43;
    margin-bottom: 1.25rem;
    box-shadow: 0 2px 10px rgba(27, 54, 93, 0.12);
}
.tka-header h1 {
    margin: 0;
    font-size: 1.75rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    color: #FFFFFF;
}
.tka-header p {
    margin: 0.35rem 0 0 0;
    font-size: 0.96rem;
    color: #E4EAF2;
}

/* Metric cards inside sidebar */
.tka-stat-grid {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 0.5rem;
    margin: 0.5rem 0 0.75rem 0;
}
.tka-stat-card {
    background: #FFFFFF;
    border: 1px solid #E2DDD3;
    border-left: 3px solid #1B365D;
    border-radius: 8px;
    padding: 0.55rem 0.7rem;
}
.tka-stat-label {
    font-size: 0.72rem;
    color: #5A6270;
    text-transform: uppercase;
    letter-spacing: 0.04em;
}
.tka-stat-value {
    font-size: 1.2rem;
    font-weight: 700;
    color: #1B365D;
}

/* Status pills */
.tka-pill-ready {
    display: inline-block;
    background: #E6F2EB;
    color: #25573D;
    border: 1px solid #B5D9C4;
    padding: 0.2rem 0.65rem;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 600;
}
.tka-pill-warn {
    display: inline-block;
    background: #FDF1E8;
    color: #8E4A24;
    border: 1px solid #EBC7AD;
    padding: 0.2rem 0.65rem;
    border-radius: 999px;
    font-size: 0.78rem;
    font-weight: 600;
}

/* Welcome card */
.tka-welcome {
    background: #F7F4EE;
    border: 1px solid #E2DDD3;
    border-left: 4px solid #B86B43;
    border-radius: 10px;
    padding: 1rem 1.25rem;
    margin-bottom: 1rem;
    color: #1F242B;
}
.tka-welcome h4 {
    margin: 0 0 0.35rem 0;
    color: #1B365D;
}

/* Unavailable-info notice */
.tka-insufficient {
    background: #FDF5EC;
    border: 1px solid #E9C9A8;
    border-left: 4px solid #B86B43;
    border-radius: 8px;
    padding: 0.75rem 1rem;
    color: #6B3B1E;
    font-size: 0.93rem;
}

/* Document list box (explicit light surface for readability in light & dark themes) */
.tka-doc-item {
    background: #FFFFFF;
    border: 1px solid #E2DDD3;
    border-left: 3px solid #1B365D;
    border-radius: 6px;
    font-size: 0.8rem;
    padding: 0.42rem 0.6rem;
    margin-bottom: 0.35rem;
    color: #1F242B;
    word-break: break-word;
}
.tka-doc-id {
    font-weight: 700;
    color: #1B365D;
}
.tka-doc-meta {
    color: #5A6270;
    font-size: 0.74rem;
}
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Cached Pipeline Loader (reuses FAISS index across reruns & app restarts)
# ---------------------------------------------------------------------------
@st.cache_resource(show_spinner=False)
def get_pipeline() -> TextileRAGPipeline:
    """Instantiate the RAG pipeline once and auto-load the persisted FAISS index."""
    pipeline = TextileRAGPipeline()
    pipeline.load_index()
    return pipeline


def _init_session_state() -> None:
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "pending_prompt" not in st.session_state:
        st.session_state.pending_prompt = None
    if "last_process_note" not in st.session_state:
        st.session_state.last_process_note = None


def _render_sources(sources: List[Dict], retrieved_chunks: List[Dict], is_insufficient: bool) -> None:
    """Render expandable source citations & retrieved chunk excerpts."""
    if sources:
        st.markdown("**Sources:**")
        for idx, src in enumerate(sources, start=1):
            st.markdown(
                f"{idx}. **{src['document_name']}** (`{src['document_id']}`), Page **{src['page_number']}**"
            )

    if retrieved_chunks:
        label = (
            "View retrieved context details (insufficient match)"
            if is_insufficient
            else f"View expandable source details ({len(retrieved_chunks)} retrieved chunk(s))"
        )
        with st.expander(label, expanded=False):
            for chunk in retrieved_chunks:
                sim = chunk.get("similarity_score", 0.0)
                src_type = chunk.get("source_type", "pymupdf")
                ocr_note = (
                    f" · OCR {chunk['ocr_avg_confidence']}%"
                    if chunk.get("ocr_avg_confidence") is not None
                    else ""
                )
                st.markdown(
                    f"**[Source {chunk.get('rank', '?')}] {chunk['document_name']}** "
                    f"(`{chunk['document_id']}`, Page **{chunk['page_number']}**, "
                    f"Chunk `{chunk['chunk_id']}`, Similarity `{sim:.4f}`, "
                    f"Source: `{src_type}`{ocr_note})"
                )
                st.caption(chunk["chunk_text"])
                st.divider()


def _handle_question(
    pipeline: TextileRAGPipeline,
    question: str,
    top_k: int,
    retrieval_mode: str = "hybrid",
) -> None:
    """Run RAG retrieval + Gemini generation and persist result in chat history."""
    st.session_state.messages.append({"role": "user", "content": question})

    with st.chat_message("user"):
        st.markdown(question)

    with st.chat_message("assistant"):
        with st.spinner("Searching textile knowledge base and generating grounded answer..."):
            history_for_context = [
                {"role": m["role"], "content": m["content"]}
                for m in st.session_state.messages[:-1]
            ]
            result = pipeline.answer_question(
                question=question,
                top_k=top_k,
                chat_history=history_for_context,
                retrieval_mode=retrieval_mode,
            )

        if result.get("error"):
            st.error(result["error"])
            assistant_msg = {
                "role": "assistant",
                "content": result["error"],
                "sources": [],
                "retrieved_chunks": result.get("retrieved_chunks", []),
                "is_insufficient": False,
                "is_error": True,
                "latency_sec": result.get("latency_sec", 0.0),
            }
        else:
            answer = result["answer"]
            is_insufficient = result["is_insufficient"]
            if is_insufficient:
                st.markdown(
                    f'<div class="tka-insufficient"><strong>Insufficient Information:</strong> {answer}</div>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(answer)

            _render_sources(
                sources=result.get("sources", []),
                retrieved_chunks=result.get("retrieved_chunks", []),
                is_insufficient=is_insufficient,
            )
            st.caption(
                f"Response time: {result['latency_sec']:.2f}s · Top similarity: {result['top_score']:.4f} · Model: `{result.get('model', DEFAULT_CONFIG.gemini_model)}`"
            )
            assistant_msg = {
                "role": "assistant",
                "content": answer,
                "sources": result.get("sources", []),
                "retrieved_chunks": result.get("retrieved_chunks", []),
                "is_insufficient": is_insufficient,
                "is_error": False,
                "latency_sec": result.get("latency_sec", 0.0),
                "top_score": result.get("top_score", 0.0),
                "model": result.get("model", DEFAULT_CONFIG.gemini_model),
            }

    st.session_state.messages.append(assistant_msg)


def main() -> None:
    _init_session_state()
    pipeline = get_pipeline()
    status = pipeline.get_index_status()

    # -----------------------------------------------------------------------
    # Sidebar: Uploads, Processing, Index Status, Controls
    # -----------------------------------------------------------------------
    with st.sidebar:
        st.markdown("### Document Knowledge Base")

        if status["ready"]:
            st.markdown('<span class="tka-pill-ready">● Index Ready</span>', unsafe_allow_html=True)
        else:
            st.markdown('<span class="tka-pill-warn">● Index Not Built</span>', unsafe_allow_html=True)

        if status["gemini_configured"]:
            st.caption(f"Gemini API: Connected (`{status['gemini_model']}`)")
        else:
            st.warning(
                "Gemini API key not configured. Add `GEMINI_API_KEY` to `.env` to enable answer generation."
            )

        st.markdown(
            f"""
            <div class="tka-stat-grid">
                <div class="tka-stat-card">
                    <div class="tka-stat-label">Documents</div>
                    <div class="tka-stat-value">{status['indexed_documents_count']}</div>
                </div>
                <div class="tka-stat-card">
                    <div class="tka-stat-label">Chunks</div>
                    <div class="tka-stat-value">{status['total_chunks']:,}</div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.divider()
        st.markdown("#### Upload PDF Documents")
        uploaded_files = st.file_uploader(
            "Add textile PDFs to the knowledge base",
            type=["pdf"],
            accept_multiple_files=True,
            label_visibility="collapsed",
        )

        if uploaded_files:
            st.caption(f"{len(uploaded_files)} file(s) selected:")
            for uf in uploaded_files:
                st.caption(f"• {uf.name}")

        process_btn = st.button(
            "Process Documents",
            type="primary",
            use_container_width=True,
        )
        if process_btn:
            if uploaded_files:
                with st.spinner("Validating, extracting, chunking, and indexing uploaded PDFs..."):
                    payload = [(uf.name, uf.getvalue()) for uf in uploaded_files]
                    report = pipeline.ingest_uploaded_pdfs(payload)
                parts = []
                if report["added_documents"]:
                    names = ", ".join(d["filename"] for d in report["added_documents"])
                    parts.append(
                        f"Indexed {len(report['added_documents'])} new PDF(s) ({report['added_chunks']} chunks): {names}."
                    )
                if report["skipped_duplicates"]:
                    dups = ", ".join(f"{d['filename']} (dup of {d['duplicate_of']})" for d in report["skipped_duplicates"])
                    parts.append(f"Skipped duplicate(s): {dups}.")
                if report["failed_documents"]:
                    fails = ", ".join(f"{d['filename']} ({d['reason']})" for d in report["failed_documents"])
                    parts.append(f"Failed: {fails}.")
                st.session_state.last_process_note = " ".join(parts) or "No changes made."
                st.rerun()
            else:
                with st.spinner("Rebuilding FAISS index from validated Phase 1 manifest..."):
                    summary = pipeline.build_index_from_manifest()
                st.session_state.last_process_note = (
                    f"Rebuilt index: {summary['indexed_documents_count']} unique documents, "
                    f"{summary['total_chunks']:,} chunks ({summary['skipped_pages_count']} skipped pages) "
                    f"in {summary['elapsed_seconds']}s."
                )
                st.rerun()

        if st.session_state.last_process_note:
            st.success(st.session_state.last_process_note)

        if status["documents"]:
            with st.expander(f"Indexed Documents ({status['indexed_documents_count']})", expanded=True):
                for doc in status["documents"]:
                    st.markdown(
                        f'<div class="tka-doc-item">'
                        f'<span class="tka-doc-id">{doc["document_id"]}</span> · {doc["document_name"]}<br>'
                        f'<span class="tka-doc-meta">{doc["indexed_pages"]} pages · {doc["chunk_count"]} chunks</span>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                if status.get("excluded_documents"):
                    st.caption(
                        "Excluded duplicate(s): " + ", ".join(status["excluded_documents"])
                    )

        st.divider()
        retrieval_choice = st.selectbox(
            "Retrieval mode",
            options=["Hybrid (BM25 + FAISS)", "Baseline (FAISS only)"],
            index=0,
            help="Hybrid mode combines FAISS semantic search with BM25 keyword search (RRF) and a 0.45 relevance threshold.",
        )
        retrieval_mode = "hybrid" if retrieval_choice.startswith("Hybrid") else "baseline"
        top_k = st.slider(
            "Retrieved chunks (Top-K)",
            min_value=2,
            max_value=10,
            value=DEFAULT_CONFIG.top_k,
            step=1,
        )

        with st.expander("Pipeline Configuration", expanded=False):
            st.caption(f"Embedding: `{status['embedding_model']}`")
            st.caption(f"Chunk size: `{status['chunk_size']}` chars")
            st.caption(f"Chunk overlap: `{status['chunk_overlap']}` chars")
            st.caption(f"Retrieval: `{retrieval_mode}`")
            st.caption(f"Similarity gate: `{DEFAULT_CONFIG.hybrid_similarity_threshold}` (hybrid)")
            st.caption(f"Vector store: `FAISS IndexFlatIP`")
            st.caption(f"LLM: `{status['gemini_model']}`")

        if st.button("Clear Chat", use_container_width=True):
            st.session_state.messages = []
            st.session_state.pending_prompt = None
            st.rerun()

    # -----------------------------------------------------------------------
    # Main Header
    # -----------------------------------------------------------------------
    st.markdown(
        """
        <div class="tka-header">
            <h1>TEXTILE KNOWLEDGE ASSISTANT</h1>
            <p>AI-Powered Document-Based Textile Information Retrieval · LabhTex Consulting LLP</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # -----------------------------------------------------------------------
    # Welcome Card & Quick Prompts (when chat is empty)
    # -----------------------------------------------------------------------
    if not st.session_state.messages:
        st.markdown(
            f"""
            <div class="tka-welcome">
                <h4>Welcome to the Textile Knowledge Assistant</h4>
                Ask questions about your uploaded textile PDFs—fibres, cotton processing, yarn spinning,
                silk manufacturing, weaving, finishing, testing, and textile mathematics. Every answer is
                strictly grounded in the indexed documents with verifiable document and page citations.
                If the documents do not contain enough information, the assistant will say so instead of guessing.
            </div>
            """,
            unsafe_allow_html=True,
        )
        col1, col2, col3, col4 = st.columns(4)
        sample_prompts = [
            ("Cotton Processing", "What are the main stages involved in cotton processing from gin to fabric?"),
            ("Silk Manufacturing", "How is raw silk produced from silkworm cocoons?"),
            ("Multi-Document", "Compare cotton yarns and natural textile fibres based on the documents."),
            ("Unavailable Check", "What was the global price of graphene-coated smart socks in 2030?"),
        ]
        for col, (label, prompt) in zip((col1, col2, col3, col4), sample_prompts):
            with col:
                if st.button(label, use_container_width=True):
                    st.session_state.pending_prompt = prompt
                    st.rerun()

    # -----------------------------------------------------------------------
    # Chat History Replay
    # -----------------------------------------------------------------------
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            if msg["role"] == "user":
                st.markdown(msg["content"])
            elif msg.get("is_error"):
                st.error(msg["content"])
            elif msg.get("is_insufficient"):
                st.markdown(
                    f'<div class="tka-insufficient"><strong>Insufficient Information:</strong> {msg["content"]}</div>',
                    unsafe_allow_html=True,
                )
                _render_sources(
                    sources=msg.get("sources", []),
                    retrieved_chunks=msg.get("retrieved_chunks", []),
                    is_insufficient=True,
                )
            else:
                st.markdown(msg["content"])
                _render_sources(
                    sources=msg.get("sources", []),
                    retrieved_chunks=msg.get("retrieved_chunks", []),
                    is_insufficient=False,
                )
                if msg.get("latency_sec") is not None:
                    st.caption(
                        f"Response time: {msg['latency_sec']:.2f}s · Top similarity: {msg.get('top_score', 0.0):.4f} · Model: `{msg.get('model', DEFAULT_CONFIG.gemini_model)}`"
                    )

    # -----------------------------------------------------------------------
    # Handle Quick-Prompt Button or Chat Input
    # -----------------------------------------------------------------------
    if st.session_state.pending_prompt:
        queued = st.session_state.pending_prompt
        st.session_state.pending_prompt = None
        _handle_question(pipeline, queued, top_k=top_k, retrieval_mode=retrieval_mode)
        st.rerun()

    user_query = st.chat_input("Ask a question grounded in your textile PDF documents...")
    if user_query:
        _handle_question(pipeline, user_query.strip(), top_k=top_k, retrieval_mode=retrieval_mode)


if __name__ == "__main__":
    main()

"""
streamlit_app.py — Part F: Cloud Cost Intelligence Chat UI
Run with: streamlit run streamlit_app.py
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

import streamlit as st
import pandas as pd
from datetime import datetime

# ── Page config ─────────────────────────────────────────────
st.set_page_config(
    page_title="Cloud Cost Intelligence",
    page_icon="☁️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ───────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', sans-serif;
}

/* Dark gradient background */
.stApp {
    background: linear-gradient(135deg, #0f0c29 0%, #302b63 50%, #24243e 100%);
    min-height: 100vh;
}

/* Header */
.main-header {
    background: linear-gradient(90deg, #667eea 0%, #764ba2 100%);
    padding: 1.5rem 2rem;
    border-radius: 16px;
    margin-bottom: 1.5rem;
    box-shadow: 0 8px 32px rgba(102, 126, 234, 0.3);
}
.main-header h1 {
    color: white;
    font-size: 2rem;
    font-weight: 700;
    margin: 0;
}
.main-header p {
    color: rgba(255,255,255,0.8);
    margin: 0.3rem 0 0 0;
    font-size: 1rem;
}

/* Metric cards */
.metric-card {
    background: rgba(255,255,255,0.07);
    backdrop-filter: blur(10px);
    border: 1px solid rgba(255,255,255,0.15);
    border-radius: 12px;
    padding: 1rem 1.2rem;
    text-align: center;
    transition: transform 0.2s ease;
}
.metric-card:hover { transform: translateY(-2px); }
.metric-label { color: rgba(255,255,255,0.6); font-size: 0.8rem; font-weight: 500; text-transform: uppercase; letter-spacing: 0.08em; }
.metric-value { color: white; font-size: 1.6rem; font-weight: 700; margin-top: 0.3rem; }
.metric-sub   { color: rgba(255,255,255,0.5); font-size: 0.75rem; margin-top: 0.2rem; }

/* Chat messages */
.chat-user {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white;
    padding: 0.8rem 1rem;
    border-radius: 16px 16px 4px 16px;
    margin: 0.5rem 0 0.5rem 3rem;
    font-size: 0.95rem;
    box-shadow: 0 4px 15px rgba(102,126,234,0.3);
}
.chat-ai {
    background: rgba(255,255,255,0.08);
    backdrop-filter: blur(10px);
    border: 1px solid rgba(255,255,255,0.12);
    color: rgba(255,255,255,0.9);
    padding: 1rem 1.2rem;
    border-radius: 16px 16px 16px 4px;
    margin: 0.5rem 3rem 0.5rem 0;
    font-size: 0.92rem;
    line-height: 1.6;
}
.chat-label-user { text-align: right; color: rgba(255,255,255,0.5); font-size: 0.75rem; margin-bottom: 0.2rem; margin-right: 0.5rem; }
.chat-label-ai   { color: rgba(255,255,255,0.5); font-size: 0.75rem; margin-bottom: 0.2rem; margin-left: 0.5rem; }

/* Sidebar */
section[data-testid="stSidebar"] {
    background: rgba(15, 12, 41, 0.95) !important;
    border-right: 1px solid rgba(255,255,255,0.08);
}
section[data-testid="stSidebar"] * { color: white !important; }

/* Input styling */
.stTextInput input, .stTextArea textarea {
    background: rgba(255,255,255,0.07) !important;
    border: 1px solid rgba(255,255,255,0.2) !important;
    border-radius: 10px !important;
    color: white !important;
    font-size: 0.95rem !important;
}

/* Buttons */
.stButton button {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%) !important;
    color: white !important;
    border: none !important;
    border-radius: 10px !important;
    padding: 0.5rem 1.5rem !important;
    font-weight: 600 !important;
    transition: all 0.2s ease !important;
}
.stButton button:hover { transform: translateY(-1px); box-shadow: 0 6px 20px rgba(102,126,234,0.4) !important; }

/* Expander */
.streamlit-expanderHeader {
    background: rgba(255,255,255,0.05) !important;
    border-radius: 8px !important;
    color: white !important;
}
</style>
""", unsafe_allow_html=True)


# ── Initialize session state ─────────────────────────────────
if "messages" not in st.session_state:
    st.session_state.messages = []
if "pipeline" not in st.session_state:
    st.session_state.pipeline = None
if "graph_stats" not in st.session_state:
    st.session_state.graph_stats = {}


# ── Load pipeline (cached) ───────────────────────────────────
@st.cache_resource(show_spinner=False)
def load_pipeline():
    try:
        from rag_local import run_rag
        from local_db import query_total_summary, get_stats
        # verify DB has data
        stats = get_stats()
        if stats.get("cost_records", 0) == 0:
            return None, None, None, None, None
        return run_rag, True, get_stats, None, query_total_summary
    except Exception as e:
        return None, None, None, None, None


# ── Header ───────────────────────────────────────────────────
st.markdown("""
<div class="main-header">
    <h1>☁️ Cloud Cost Intelligence</h1>
    <p>Ask anything about your AWS & Azure billing data — powered by a Knowledge Graph + AI</p>
</div>
""", unsafe_allow_html=True)


# ── Load pipeline ────────────────────────────────────────────
with st.spinner("🔌 Connecting to Knowledge Base…"):
    run_rag, driver, get_stats_fn, get_rel_stats_fn, get_total_fn = load_pipeline()

pipeline_ok = run_rag is not None and driver is not None


# ── Sidebar ──────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## ⚙️ Settings")

    provider_filter = st.multiselect(
        "Provider Filter",
        ["AWS", "Azure"],
        default=["AWS", "Azure"],
        help="Filter which cloud providers to query",
    )

    st.markdown("---")
    st.markdown("## 📊 Graph Stats")

    if pipeline_ok and st.button("Refresh Stats"):
        try:
            st.session_state.graph_stats = get_stats_fn()
        except Exception as e:
            st.error(f"Stats error: {e}")

    if st.session_state.graph_stats:
        for label, cnt in st.session_state.graph_stats.items():
            st.markdown(f"**{label}**: {cnt:,}")
    elif not pipeline_ok:
        st.warning("Database not loaded yet")
        st.markdown("""
**To load data, run:**
```
python src/ingest_local.py
python src/embeddings_local.py
streamlit run streamlit_app.py
```
""")

    st.markdown("---")
    st.markdown("## 💡 Sample Questions")
    sample_questions = [
        "What are the total AWS costs by service?",
        "Compare storage costs between AWS and Azure",
        "Which region has the highest cloud spend?",
        "Show monthly cost trends",
        "Which accounts have the highest spend?",
        "What are storage costs for Azure?",
        "Compare compute costs between providers",
        "Top 5 most expensive services overall",
        "What are cost optimization opportunities?",
    ]
    for q in sample_questions:
        if st.button(q, key=f"sample_{q[:20]}"):
            st.session_state.pending_query = q

    if st.button("🗑️ Clear Chat"):
        st.session_state.messages = []
        st.rerun()


# ── Metrics row ──────────────────────────────────────────────
if pipeline_ok:
    try:
        summary = get_total_fn()
        aws_data   = summary.get("AWS",   {})
        azure_data = summary.get("Azure", {})

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.markdown(f"""<div class="metric-card">
                <div class="metric-label">🟠 AWS Total Cost</div>
                <div class="metric-value">${aws_data.get('total_cost', 0):.2f}</div>
                <div class="metric-sub">USD · {aws_data.get('records', 0):,} records</div>
            </div>""", unsafe_allow_html=True)
        with col2:
            st.markdown(f"""<div class="metric-card">
                <div class="metric-label">🔵 Azure Total Cost</div>
                <div class="metric-value">{azure_data.get('total_cost', 0):.2f}</div>
                <div class="metric-sub">AUD · {azure_data.get('records', 0):,} records</div>
            </div>""", unsafe_allow_html=True)
        with col3:
            total_records = aws_data.get('records', 0) + azure_data.get('records', 0)
            st.markdown(f"""<div class="metric-card">
                <div class="metric-label">📄 Total Records</div>
                <div class="metric-value">{total_records:,}</div>
                <div class="metric-sub">AWS + Azure</div>
            </div>""", unsafe_allow_html=True)
        with col4:
            stats = st.session_state.graph_stats
            nodes = sum(stats.values()) if stats else "—"
            st.markdown(f"""<div class="metric-card">
                <div class="metric-label">🌐 Graph Nodes</div>
                <div class="metric-value">{nodes if isinstance(nodes, str) else f'{nodes:,}'}</div>
                <div class="metric-sub">Refresh stats →</div>
            </div>""", unsafe_allow_html=True)
        st.markdown("<br>", unsafe_allow_html=True)
    except Exception:
        pass


# ── Chat interface ───────────────────────────────────────────
st.markdown("### 💬 Ask a Question")

# Display chat history
for msg in st.session_state.messages:
    if msg["role"] == "user":
        st.markdown(f'<div class="chat-label-user">You</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="chat-user">{msg["content"]}</div>', unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="chat-label-ai">☁️ Cloud AI</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="chat-ai">{msg["content"]}</div>', unsafe_allow_html=True)
        if msg.get("context"):
            with st.expander("🔍 View retrieved context", expanded=False):
                st.code(msg["context"], language="text")

# Input area
col_input, col_btn = st.columns([5, 1])
with col_input:
    user_query = st.text_input(
        "Type your question…",
        value=st.session_state.get("pending_query", ""),
        placeholder="e.g. Compare storage costs between AWS and Azure",
        label_visibility="collapsed",
        key="main_input",
    )
    if "pending_query" in st.session_state:
        del st.session_state["pending_query"]

with col_btn:
    send = st.button("Ask ➤", use_container_width=True)

# Handle query
if (send or user_query) and user_query.strip():
    query = user_query.strip()
    st.session_state.messages.append({"role": "user", "content": query})

    if not pipeline_ok:
        answer = "⚠️ The Knowledge Graph is not connected. Please set up Neo4j and run the ingestion scripts first. See the sidebar for instructions."
        st.session_state.messages.append({"role": "assistant", "content": answer, "context": ""})
    else:
        with st.spinner("🔍 Searching knowledge graph and generating answer…"):
            try:
                result = run_rag(query)
                answer = result["answer"]
                context = result["context"]
            except Exception as e:
                answer = f"⚠️ Error running pipeline: {e}"
                context = ""
        st.session_state.messages.append({
            "role": "assistant",
            "content": answer,
            "context": context,
        })
    st.rerun()

# Empty state
if not st.session_state.messages:
    st.markdown("""
    <div style="text-align:center; padding: 3rem; color: rgba(255,255,255,0.4);">
        <div style="font-size: 3rem;">☁️</div>
        <div style="font-size: 1.1rem; margin-top: 1rem;">Ask me anything about your AWS & Azure costs</div>
        <div style="font-size: 0.85rem; margin-top: 0.5rem;">Try: "Compare storage costs between AWS and Azure"</div>
    </div>
    """, unsafe_allow_html=True)

st.markdown("---")
st.markdown(
    "<div style='text-align:center; color: rgba(255,255,255,0.3); font-size: 0.8rem;'>"
    "Cloud Cost Intelligence · Assignment 4 · Neo4j + Sentence Transformers + Gemini"
    "</div>",
    unsafe_allow_html=True,
)

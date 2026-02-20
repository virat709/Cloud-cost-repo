"""
config.py — Shared configuration.
Reads from Streamlit secrets (when deployed on Streamlit Cloud) with .env fallback for local dev.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from project root (local dev only)
load_dotenv(Path(__file__).parent.parent / ".env")

# ── Neo4j (optional) ───────────────────────────────────────────────────────
NEO4J_URI      = os.getenv("NEO4J_URI",      "bolt://localhost:7687")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "password")

# ── Gemini: Streamlit Cloud secrets → .env fallback ───────────────────────
def _get_gemini_key() -> str:
    try:
        import streamlit as st
        key = st.secrets.get("GEMINI_API_KEY", "")
        if key:
            return key
    except Exception:
        pass
    return os.getenv("GEMINI_API_KEY", "")

GEMINI_API_KEY = _get_gemini_key()

# ── Data files ─────────────────────────────────────────────────────────────
BASE_DIR  = Path(__file__).parent.parent
AWS_XLS   = BASE_DIR / os.getenv("AWS_XLS",   "data/aws_billing.xls")
AZURE_XLS = BASE_DIR / os.getenv("AZURE_XLS", "data/azure_billing.xls")

# ── Embedding model ────────────────────────────────────────────────────────
EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIMS  = 384

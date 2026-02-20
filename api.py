"""
api.py — Bonus Part F: FastAPI REST endpoints for the Cloud Cost Knowledge Base
Run with: uvicorn src.api:app --reload
"""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List
import asyncio

from config import NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD
from rag_pipeline import run_rag, get_driver, graph_query_total_summary, graph_query_cost_by_service
from ingest import get_stats, get_relationship_stats, setup_schema, ingest_aws, ingest_azure
from embeddings import load_model, embed_services, embed_cost_records, create_vector_indexes


app = FastAPI(
    title="Cloud Cost Knowledge Base API",
    description="RAG-powered API for querying AWS and Azure billing data via a Neo4j graph + LLM",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Models ───────────────────────────────────────────────────
class QueryRequest(BaseModel):
    question: str
    include_context: Optional[bool] = False


class QueryResponse(BaseModel):
    question: str
    answer: str
    intent: dict
    vector_hits: int
    context: Optional[str] = None


class IngestRequest(BaseModel):
    providers: Optional[List[str]] = ["AWS", "Azure"]
    run_embeddings: Optional[bool] = True


# ── Endpoints ────────────────────────────────────────────────

@app.get("/")
def root():
    return {
        "service": "Cloud Cost Knowledge Base API",
        "version": "1.0.0",
        "endpoints": ["/query", "/graph/stats", "/costs/summary", "/ingest"],
    }


@app.post("/query", response_model=QueryResponse, tags=["RAG"])
def query_endpoint(req: QueryRequest):
    """
    Run the RAG pipeline on a natural language question.
    Returns an AI-generated answer based on the knowledge graph context.
    """
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")
    try:
        result = run_rag(req.question)
        return QueryResponse(
            question=req.question,
            answer=result["answer"],
            intent=result["intent"],
            vector_hits=len([r for r in result["vector_results"] if "error" not in r]),
            context=result["context"] if req.include_context else None,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/graph/stats", tags=["Graph"])
def graph_stats():
    """Return node and relationship counts from the Neo4j knowledge graph."""
    try:
        driver = get_driver()
        nodes = get_stats(driver)
        rels  = get_relationship_stats(driver)
        return {
            "nodes": nodes,
            "relationships": rels,
            "total_nodes": sum(nodes.values()),
            "total_relationships": sum(rels.values()),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/costs/summary", tags=["Analytics"])
def costs_summary(provider: Optional[str] = None):
    """
    Return aggregated cost summary by provider and service.
    Optional: filter by provider=AWS or provider=Azure.
    """
    try:
        total = graph_query_total_summary()
        providers = [provider] if provider else ["AWS", "Azure"]
        by_service = graph_query_cost_by_service(providers)

        return {
            "totals": total,
            "by_service": by_service[:30],
            "provider_filter": providers,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/ingest", tags=["Admin"])
def trigger_ingest(req: IngestRequest, background_tasks: BackgroundTasks):
    """
    Trigger a fresh data ingestion pipeline.
    Runs schema setup, XLS → graph ingestion, and optionally generates embeddings.
    """
    def _run():
        driver = get_driver()
        setup_schema(driver)
        if "AWS" in req.providers:
            ingest_aws(driver)
        if "Azure" in req.providers:
            ingest_azure(driver)
        if req.run_embeddings:
            model = load_model()
            embed_services(driver, model)
            embed_cost_records(driver, model)
            create_vector_indexes(driver)
        driver.close()

    background_tasks.add_task(_run)
    return {
        "status": "started",
        "message": "Ingestion running in background. Check /graph/stats to verify.",
        "providers": req.providers,
        "run_embeddings": req.run_embeddings,
    }

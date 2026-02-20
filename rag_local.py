"""
rag_local.py — Part D (local): Full RAG pipeline using SQLite + numpy.
               No Neo4j or external services needed (except Gemini API).

Same interface as rag_pipeline.py — just uses local_db instead of Neo4j.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
import google.genai as genai
from sentence_transformers import SentenceTransformer

from config import GEMINI_API_KEY, EMBEDDING_MODEL
from local_db import (
    vector_search_local,
    query_cost_by_service,
    query_cost_by_region,
    query_monthly_trend,
    query_top_resources,
    query_storage_compare,
    query_compute_compare,
    query_total_summary,
    query_accounts,
)

# ── Singletons ───────────────────────────────────────────────
_model = None

def get_model():
    global _model
    if _model is None:
        _model = SentenceTransformer(EMBEDDING_MODEL)
    return _model

def get_gemini():
    return genai.Client(api_key=GEMINI_API_KEY)


# ── Intent extraction ────────────────────────────────────────
INTENT_KEYWORDS = {
    "compare":    ["compare", "comparison", "vs", "versus", "difference", "both"],
    "storage":    ["storage", "s3", "blob", "disk", "backup", "fsx", "storage account"],
    "compute":    ["compute", "ec2", "vm", "virtual machine", "lambda", "cpu", "instance"],
    "networking": ["network", "vpc", "vnet", "bandwidth", "data transfer", "load balancer"],
    "database":   ["database", "rds", "sql", "mysql", "postgres", "cosmos", "dynamo"],
    "aws":        ["aws", "amazon", "ec2", "s3", "lambda"],
    "azure":      ["azure", "microsoft", "blob", "machine learning"],
    "region":     ["region", "location", "zone", "geography", "east", "west", "sydney"],
    "trend":      ["trend", "monthly", "over time", "history", "period"],
    "optimize":   ["optimize", "save", "reduce", "cost saving", "recommendation", "opportunity"],
    "top":        ["top", "highest", "most expensive", "largest", "biggest"],
    "total":      ["total", "sum", "all", "overall", "breakdown"],
}

def extract_intent(query: str) -> dict:
    q = query.lower()
    intents = {k: True for k, kws in INTENT_KEYWORDS.items() if any(kw in q for kw in kws)}
    if intents.get("aws") and not intents.get("azure"):
        providers = ["AWS"]
    elif intents.get("azure") and not intents.get("aws"):
        providers = ["Azure"]
    else:
        providers = ["AWS", "Azure"]
    return {"intents": intents, "providers": providers, "query": query}


# ── Vector search ────────────────────────────────────────────
def vector_search(query: str, top_k: int = 10) -> list:
    model = get_model()
    vec   = model.encode([query])[0]
    return vector_search_local(vec, top_k=top_k)


# ── Context assembly ─────────────────────────────────────────
def assemble_context(intent: dict, vector_results: list, graph_results: dict) -> str:
    lines = ["=== CLOUD COST KNOWLEDGE BASE CONTEXT ===\n"]

    if "total" in graph_results:
        lines.append("## Provider Cost Totals")
        for provider, data in graph_results["total"].items():
            lines.append(
                f"  {provider}: {data['total_cost']:.4f} {data['currency']} "
                f"across {data['records']} records"
            )
        lines.append("")

    if "by_service" in graph_results:
        lines.append("## Cost by Service (top results)")
        for r in graph_results["by_service"][:15]:
            lines.append(
                f"  [{r['provider']}] {r['service_name']} ({r['service_category']}): "
                f"{r['total_cost']:.4f} {r.get('currency','?')} | {r['record_count']} records"
            )
        lines.append("")

    if "by_region" in graph_results:
        lines.append("## Cost by Region")
        for r in graph_results["by_region"][:10]:
            lines.append(f"  [{r['provider']}] {r['region_name']}: {r['total_cost']:.4f} | {r['record_count']} records")
        lines.append("")

    if "storage" in graph_results:
        lines.append("## Storage Cost Breakdown (AWS vs Azure)")
        for r in graph_results["storage"]:
            lines.append(f"  [{r['provider']}] {r['service_name']}: {r['total_cost']:.4f} {r.get('currency','?')}")
        lines.append("")

    if "compute" in graph_results:
        lines.append("## Compute Cost Breakdown (AWS vs Azure)")
        for r in graph_results["compute"]:
            lines.append(f"  [{r['provider']}] {r['service_name']}: {r['total_cost']:.4f} {r.get('currency','?')}")
        lines.append("")

    if "trend" in graph_results:
        lines.append("## Monthly Cost Trend")
        for r in graph_results["trend"][:20]:
            lines.append(f"  [{r['provider']}] {r['month']}: {r['total_cost']:.4f} | {r['record_count']} records")
        lines.append("")

    if "accounts" in graph_results:
        lines.append("## Top Accounts/Subscriptions by Spend")
        for r in graph_results["accounts"]:
            lines.append(f"  [{r['provider']}] {r['account_name']}: {r['total_cost']:.4f} | {r['record_count']} records")
        lines.append("")

    if "resources" in graph_results:
        lines.append("## Top Resources by Cost")
        for r in graph_results["resources"]:
            lines.append(f"  [{r['provider']}] {r['resource_name']} ({r['resource_type']}): {r['total_cost']:.4f}")
        lines.append("")

    if vector_results:
        lines.append("## Semantically Similar Records (vector search)")
        for r in vector_results[:8]:
            lines.append(f"  score={r['score']:.3f} | {r['text'][:100]}")
        lines.append("")

    return "\n".join(lines)


# ── LLM answer ───────────────────────────────────────────────
SYSTEM_PROMPT = """You are a Cloud FinOps expert and cost intelligence assistant.
You have been provided with structured context from a cloud billing database containing 
AWS and Azure records. Use ONLY the provided context to answer accurately.

Guidelines:
- Be specific with numbers from the context
- Note currency: AWS uses USD, Azure uses AUD
- Highlight cost optimization opportunities when relevant
- Format numbers clearly ($1,234.56 USD or 1,000.89 AUD)
- Use bullet points and tables for clarity
- If data is insufficient, say so clearly
"""

def ask_llm(context: str, query: str) -> str:
    try:
        client = get_gemini()
        prompt = f"{SYSTEM_PROMPT}\n\n{context}\n\n## User Question\n{query}\n\n## Answer"
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        )
        return response.text
    except Exception as e:
        return f"LLM error: {e}"


# ── Main RAG pipeline ────────────────────────────────────────
def run_rag(query: str, verbose: bool = False) -> dict:
    intent    = extract_intent(query)
    providers = intent["providers"]
    intents   = intent["intents"]

    if verbose:
        print(f"  Intent: {list(intents.keys())} | Providers: {providers}")

    # Vector search
    vector_results = vector_search(query, top_k=10)

    # Graph-style queries
    graph_results = {}
    graph_results["total"]      = query_total_summary()
    graph_results["by_service"] = query_cost_by_service(providers)

    if intents.get("storage") or intents.get("compare"):
        graph_results["storage"] = query_storage_compare()
    if intents.get("compute") or intents.get("compare"):
        graph_results["compute"] = query_compute_compare()
    if intents.get("region") or intents.get("top"):
        graph_results["by_region"]  = query_cost_by_region(providers)
        graph_results["resources"]  = query_top_resources(providers)
    if intents.get("trend"):
        graph_results["trend"]      = query_monthly_trend(providers)
    if intents.get("top") or intents.get("total"):
        graph_results["accounts"]   = query_accounts(providers)

    context = assemble_context(intent, vector_results, graph_results)
    answer  = ask_llm(context, query)

    return {
        "answer":         answer,
        "context":        context,
        "intent":         intent,
        "vector_results": vector_results,
        "graph_results":  graph_results,
    }


if __name__ == "__main__":
    q = "What are the total AWS costs broken down by service?"
    print(f"Query: {q}\n")
    result = run_rag(q, verbose=True)
    print("\n--- ANSWER ---")
    print(result["answer"])

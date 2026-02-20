"""
rag_pipeline.py — Part D: RAG Pipeline
  1. Extract intent from user query
  2. Vector similarity search (CostRecord + Service nodes)
  3. Graph traversal (structured Cypher queries)
  4. Context assembly
  5. LLM answer via Google Gemini
"""

import re
import json
import google.generativeai as genai
from neo4j import GraphDatabase
from sentence_transformers import SentenceTransformer

from config import (
    NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD,
    GEMINI_API_KEY, EMBEDDING_MODEL,
)

# ──────────────────────────────────────────────────────────────
# Singletons (loaded once)
# ──────────────────────────────────────────────────────────────
_driver = None
_model  = None

def get_driver():
    global _driver
    if _driver is None:
        _driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USERNAME, NEO4J_PASSWORD))
    return _driver

def get_model():
    global _model
    if _model is None:
        _model = SentenceTransformer(EMBEDDING_MODEL)
    return _model

def get_gemini():
    genai.configure(api_key=GEMINI_API_KEY)
    return genai.GenerativeModel("gemini-1.5-flash")


# ──────────────────────────────────────────────────────────────
# Step 1: Intent extraction
# ──────────────────────────────────────────────────────────────
INTENT_KEYWORDS = {
    "compare":     ["compare", "comparison", "vs", "versus", "difference", "both"],
    "storage":     ["storage", "s3", "blob", "disk", "backup", "fsx", "storage account"],
    "compute":     ["compute", "ec2", "vm", "virtual machine", "lambda", "cpu", "instance"],
    "networking":  ["network", "vpc", "vnet", "bandwidth", "data transfer", "load balancer"],
    "database":    ["database", "rds", "sql", "mysql", "postgres", "cosmos", "dynamo"],
    "aws":         ["aws", "amazon", "ec2", "s3", "lambda"],
    "azure":       ["azure", "microsoft", "azure sql", "blob", "machine learning"],
    "region":      ["region", "location", "zone", "geography", "east", "west", "sydney"],
    "trend":       ["trend", "monthly", "over time", "history", "period"],
    "optimize":    ["optimize", "save", "reduce", "cost saving", "recommendation", "opportunity"],
    "top":         ["top", "highest", "most expensive", "largest", "biggest"],
    "total":       ["total", "sum", "all", "overall", "breakdown"],
}

def extract_intent(query: str) -> dict:
    q = query.lower()
    intents = {}
    for intent, keywords in INTENT_KEYWORDS.items():
        if any(kw in q for kw in keywords):
            intents[intent] = True

    # Provider filter
    providers = []
    if intents.get("aws") and not intents.get("azure"):
        providers = ["AWS"]
    elif intents.get("azure") and not intents.get("aws"):
        providers = ["Azure"]
    else:
        providers = ["AWS", "Azure"]  # compare / both

    return {"intents": intents, "providers": providers, "query": query}


# ──────────────────────────────────────────────────────────────
# Step 2: Vector similarity search
# ──────────────────────────────────────────────────────────────
def vector_search(query: str, top_k: int = 8) -> list[dict]:
    """Search both service_embeddings and cost_embeddings indexes."""
    driver = get_driver()
    model  = get_model()
    vec    = model.encode([query])[0].tolist()
    results = []

    # Service search
    try:
        with driver.session() as session:
            r = session.run("""
                CALL db.index.vector.queryNodes('service_embeddings', $k, $vec)
                YIELD node, score
                RETURN 'Service' AS type,
                       node.service_name     AS name,
                       node.service_category AS category,
                       node.provider         AS provider,
                       score
            """, k=top_k, vec=vec)
            results += [dict(row) for row in r]
    except Exception as e:
        results.append({"type": "Service", "error": str(e)})

    # CostRecord search
    try:
        with driver.session() as session:
            r = session.run("""
                CALL db.index.vector.queryNodes('cost_embeddings', $k, $vec)
                YIELD node, score
                RETURN 'CostRecord' AS type,
                       node.charge_description AS name,
                       node.provider           AS provider,
                       node.billed_cost        AS billed_cost,
                       node.currency           AS currency,
                       node.charge_date        AS date,
                       score
            """, k=top_k, vec=vec)
            results += [dict(row) for row in r]
    except Exception as e:
        results.append({"type": "CostRecord", "error": str(e)})

    return results


# ──────────────────────────────────────────────────────────────
# Step 3: Graph traversal queries
# ──────────────────────────────────────────────────────────────
def graph_query_cost_by_service(providers: list[str]) -> list[dict]:
    driver = get_driver()
    with driver.session() as session:
        result = session.run("""
            MATCH (c:CostRecord)-[:USES_SERVICE]->(s:Service)
            WHERE s.provider IN $providers
            RETURN s.provider         AS provider,
                   s.service_name     AS service,
                   s.service_category AS category,
                   sum(c.billed_cost) AS total_cost,
                   count(c)           AS record_count,
                   collect(DISTINCT c.currency)[0] AS currency
            ORDER BY total_cost DESC
            LIMIT 30
        """, providers=providers)
        return [dict(r) for r in result]


def graph_query_cost_by_region(providers: list[str]) -> list[dict]:
    driver = get_driver()
    with driver.session() as session:
        result = session.run("""
            MATCH (c:CostRecord)-[:DEPLOYED_IN]->(l:Location)
            WHERE l.provider IN $providers
            RETURN l.provider    AS provider,
                   l.region_name AS region,
                   sum(c.billed_cost) AS total_cost,
                   count(c)           AS record_count
            ORDER BY total_cost DESC
            LIMIT 20
        """, providers=providers)
        return [dict(r) for r in result]


def graph_query_monthly_trend(providers: list[str]) -> list[dict]:
    driver = get_driver()
    with driver.session() as session:
        result = session.run("""
            MATCH (c:CostRecord)
            WHERE c.provider IN $providers AND c.charge_date <> ''
            WITH c.provider AS provider,
                 substring(c.charge_date, 0, 7) AS month,
                 c.billed_cost AS cost
            RETURN provider, month,
                   sum(cost) AS total_cost,
                   count(*)  AS record_count
            ORDER BY provider, month
        """, providers=providers)
        return [dict(r) for r in result]


def graph_query_top_resources(providers: list[str], limit: int = 10) -> list[dict]:
    driver = get_driver()
    with driver.session() as session:
        result = session.run("""
            MATCH (c:CostRecord)-[:USES_RESOURCE]->(r:Resource)
            WHERE r.provider IN $providers
            RETURN r.provider      AS provider,
                   r.resource_name AS resource,
                   r.resource_type AS resource_type,
                   sum(c.billed_cost) AS total_cost,
                   count(c)           AS record_count
            ORDER BY total_cost DESC
            LIMIT $limit
        """, providers=providers, limit=limit)
        return [dict(r) for r in result]


def graph_query_storage_compare() -> list[dict]:
    driver = get_driver()
    with driver.session() as session:
        result = session.run("""
            MATCH (c:CostRecord)-[:USES_SERVICE]->(s:Service)
            WHERE s.service_category = 'Storage'
            RETURN s.provider AS provider,
                   s.service_name AS service,
                   sum(c.billed_cost) AS total_cost,
                   count(c) AS record_count,
                   collect(DISTINCT c.currency)[0] AS currency
            ORDER BY s.provider, total_cost DESC
        """)
        return [dict(r) for r in result]


def graph_query_compute_compare() -> list[dict]:
    driver = get_driver()
    with driver.session() as session:
        result = session.run("""
            MATCH (c:CostRecord)-[:USES_SERVICE]->(s:Service)
            WHERE s.service_category = 'Compute'
            RETURN s.provider AS provider,
                   s.service_name AS service,
                   sum(c.billed_cost) AS total_cost,
                   count(c) AS record_count,
                   collect(DISTINCT c.currency)[0] AS currency
            ORDER BY s.provider, total_cost DESC
        """)
        return [dict(r) for r in result]


def graph_query_total_summary() -> dict:
    driver = get_driver()
    with driver.session() as session:
        result = session.run("""
            MATCH (c:CostRecord)
            RETURN c.provider AS provider,
                   sum(c.billed_cost) AS total_cost,
                   count(c)           AS records,
                   collect(DISTINCT c.currency)[0] AS currency
            ORDER BY provider
        """)
        return {r["provider"]: dict(r) for r in result}


def graph_query_accounts(providers: list[str]) -> list[dict]:
    driver = get_driver()
    with driver.session() as session:
        result = session.run("""
            MATCH (c:CostRecord)-[:INCURRED_BY]->(a:Account)
            WHERE a.provider IN $providers
            RETURN a.provider     AS provider,
                   a.account_name AS account,
                   sum(c.billed_cost) AS total_cost,
                   count(c) AS record_count
            ORDER BY total_cost DESC
            LIMIT 15
        """, providers=providers)
        return [dict(r) for r in result]


# ──────────────────────────────────────────────────────────────
# Step 4: Context assembly
# ──────────────────────────────────────────────────────────────
def assemble_context(intent: dict, vector_results: list, graph_results: dict) -> str:
    lines = ["=== CLOUD COST KNOWLEDGE BASE CONTEXT ===\n"]

    # Total summary
    if "total" in graph_results:
        lines.append("## Provider Cost Totals")
        for provider, data in graph_results["total"].items():
            lines.append(
                f"  {provider}: {data['total_cost']:.4f} {data['currency']} "
                f"across {data['records']} records"
            )
        lines.append("")

    # Service breakdown
    if "by_service" in graph_results:
        lines.append("## Cost by Service (top results)")
        for r in graph_results["by_service"][:15]:
            lines.append(
                f"  [{r['provider']}] {r['service']} ({r['category']}): "
                f"{r['total_cost']:.4f} {r.get('currency','?')} | {r['record_count']} records"
            )
        lines.append("")

    # Region breakdown
    if "by_region" in graph_results:
        lines.append("## Cost by Region (top results)")
        for r in graph_results["by_region"][:10]:
            lines.append(
                f"  [{r['provider']}] {r['region']}: {r['total_cost']:.4f} | {r['record_count']} records"
            )
        lines.append("")

    # Storage compare
    if "storage" in graph_results:
        lines.append("## Storage Cost Breakdown")
        for r in graph_results["storage"]:
            lines.append(
                f"  [{r['provider']}] {r['service']}: {r['total_cost']:.4f} {r.get('currency','?')}"
            )
        lines.append("")

    # Compute compare
    if "compute" in graph_results:
        lines.append("## Compute Cost Breakdown")
        for r in graph_results["compute"]:
            lines.append(
                f"  [{r['provider']}] {r['service']}: {r['total_cost']:.4f} {r.get('currency','?')}"
            )
        lines.append("")

    # Monthly trend
    if "trend" in graph_results:
        lines.append("## Monthly Cost Trend")
        for r in graph_results["trend"][:20]:
            lines.append(
                f"  [{r['provider']}] {r['month']}: {r['total_cost']:.4f} | {r['record_count']} records"
            )
        lines.append("")

    # Accounts
    if "accounts" in graph_results:
        lines.append("## Top Accounts/Subscriptions")
        for r in graph_results["accounts"]:
            lines.append(
                f"  [{r['provider']}] {r['account']}: {r['total_cost']:.4f} | {r['record_count']} records"
            )
        lines.append("")

    # Top resources
    if "resources" in graph_results:
        lines.append("## Top Resources by Cost")
        for r in graph_results["resources"]:
            lines.append(
                f"  [{r['provider']}] {r['resource']} ({r['resource_type']}): {r['total_cost']:.4f}"
            )
        lines.append("")

    # Vector search results
    if vector_results:
        lines.append("## Semantically Similar Records (vector search)")
        for r in vector_results[:8]:
            if "error" not in r:
                score = r.get("score", 0)
                if r.get("type") == "Service":
                    lines.append(
                        f"  [{r.get('provider','')}] Service: {r.get('name','')} "
                        f"({r.get('category','')}) | similarity={score:.3f}"
                    )
                else:
                    cost = r.get("billed_cost", "?")
                    lines.append(
                        f"  [{r.get('provider','')}] {r.get('name','')[:80]} "
                        f"| cost={cost} {r.get('currency','')} | similarity={score:.3f}"
                    )
        lines.append("")

    return "\n".join(lines)


# ──────────────────────────────────────────────────────────────
# Step 5: LLM answer
# ──────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are a Cloud FinOps expert and cost intelligence assistant.
You have been provided with structured context from a graph database containing 
AWS and Azure billing records. Use ONLY the provided context to answer the user's 
question accurately. 

Guidelines:
- Be specific with numbers from the context
- Note currency differences (AWS uses USD, Azure uses AUD)
- Highlight cost optimization opportunities when relevant
- Format numbers clearly (e.g., $1,234.56 USD or 45.23 AUD)
- If data is insufficient for a question, say so clearly
- Use bullet points and tables for clarity when appropriate
"""

def ask_llm(context: str, query: str) -> str:
    try:
        gemini = get_gemini()
        prompt = f"{SYSTEM_PROMPT}\n\n{context}\n\n## User Question\n{query}\n\n## Answer"
        response = gemini.generate_content(prompt)
        return response.text
    except Exception as e:
        return f"⚠️ LLM error: {e}"


# ──────────────────────────────────────────────────────────────
# Main RAG pipeline
# ──────────────────────────────────────────────────────────────
def run_rag(query: str, verbose: bool = False) -> dict:
    """
    Full RAG pipeline:
    Returns dict with keys: answer, context, intent, vector_results, graph_results
    """
    # 1. Intent
    intent = extract_intent(query)
    providers = intent["providers"]
    intents = intent["intents"]

    if verbose:
        print(f"🧠 Intent: {list(intents.keys())} | Providers: {providers}")

    # 2. Vector search
    vector_results = vector_search(query, top_k=8)

    # 3. Smart graph queries based on intent
    graph_results = {}
    graph_results["total"]     = graph_query_total_summary()
    graph_results["by_service"] = graph_query_cost_by_service(providers)

    if intents.get("storage") or intents.get("compare"):
        graph_results["storage"] = graph_query_storage_compare()
    if intents.get("compute") or intents.get("compare"):
        graph_results["compute"] = graph_query_compute_compare()
    if intents.get("region") or intents.get("top"):
        graph_results["by_region"] = graph_query_cost_by_region(providers)
        graph_results["resources"] = graph_query_top_resources(providers)
    if intents.get("trend"):
        graph_results["trend"] = graph_query_monthly_trend(providers)
    if intents.get("top") or intents.get("total"):
        graph_results["accounts"] = graph_query_accounts(providers)

    # 4. Context assembly
    context = assemble_context(intent, vector_results, graph_results)

    # 5. LLM answer
    answer = ask_llm(context, query)

    return {
        "answer": answer,
        "context": context,
        "intent": intent,
        "vector_results": vector_results,
        "graph_results": graph_results,
    }


if __name__ == "__main__":
    test_query = "What are the total AWS costs broken down by service?"
    print(f"Query: {test_query}\n")
    result = run_rag(test_query, verbose=True)
    print("\n--- ANSWER ---")
    print(result["answer"])

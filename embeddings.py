"""
embeddings.py — Part C: Generate sentence-transformer embeddings and store on Neo4j nodes.

Processes Service and CostRecord nodes, generates 384-dim vectors,
stores as `embedding` property, then creates a Neo4j vector index.
"""

import json
import numpy as np
from neo4j import GraphDatabase
from sentence_transformers import SentenceTransformer
from config import (
    NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD,
    EMBEDDING_MODEL, EMBEDDING_DIMS,
)


def get_driver():
    return GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USERNAME, NEO4J_PASSWORD))


def load_model():
    print(f"📥 Loading embedding model: {EMBEDDING_MODEL} …")
    model = SentenceTransformer(EMBEDDING_MODEL)
    print("✅ Model loaded")
    return model


# ──────────────────────────────────────────────────────────────
# Embed Services
# ──────────────────────────────────────────────────────────────
def embed_services(driver, model):
    """Embed every Service node using its text_for_embed field."""
    with driver.session() as session:
        result = session.run(
            "MATCH (s:Service) RETURN elementId(s) AS eid, s.text_for_embed AS text"
        )
        rows = [(r["eid"], r["text"]) for r in result]

    if not rows:
        print("⚠️  No Service nodes found — run ingest.py first")
        return

    print(f"🔢 Embedding {len(rows)} Service nodes…")
    eids   = [r[0] for r in rows]
    texts  = [r[1] or "" for r in rows]
    vecs   = model.encode(texts, batch_size=64, show_progress_bar=True)

    with driver.session() as session:
        for eid, vec in zip(eids, vecs):
            session.run(
                "MATCH (s:Service) WHERE elementId(s) = $eid "
                "SET s.embedding = $emb",
                eid=eid, emb=vec.tolist(),
            )
    print(f"✅ Stored embeddings on {len(rows)} Service nodes")


# ──────────────────────────────────────────────────────────────
# Embed CostRecords (using charge_description + service info)
# ──────────────────────────────────────────────────────────────
def embed_cost_records(driver, model, batch_size=200):
    """Embed CostRecord nodes in batches."""
    with driver.session() as session:
        result = session.run("""
            MATCH (c:CostRecord)-[:USES_SERVICE]->(s:Service)
            RETURN elementId(c) AS eid,
                   c.provider + ' ' + s.service_name + ' ' + s.service_category + ' ' +
                   c.charge_description + ' ' + c.consumed_unit AS text
        """)
        rows = [(r["eid"], r["text"]) for r in result]

    if not rows:
        print("⚠️  No CostRecord nodes found — run ingest.py first")
        return

    print(f"🔢 Embedding {len(rows)} CostRecord nodes…")
    for start in range(0, len(rows), batch_size):
        chunk = rows[start:start + batch_size]
        eids  = [r[0] for r in chunk]
        texts = [r[1] or "" for r in chunk]
        vecs  = model.encode(texts, batch_size=64, show_progress_bar=False)
        with driver.session() as session:
            for eid, vec in zip(eids, vecs):
                session.run(
                    "MATCH (c:CostRecord) WHERE elementId(c) = $eid "
                    "SET c.embedding = $emb",
                    eid=eid, emb=vec.tolist(),
                )
        print(f"  ✓ Batch {start}–{start + len(chunk)} done")

    print(f"✅ Stored embeddings on {len(rows)} CostRecord nodes")


# ──────────────────────────────────────────────────────────────
# Create Neo4j Vector Indexes
# ──────────────────────────────────────────────────────────────
def create_vector_indexes(driver):
    """Create vector indexes for semantic search."""
    indexes = [
        f"""
        CREATE VECTOR INDEX service_embeddings IF NOT EXISTS
        FOR (s:Service) ON s.embedding
        OPTIONS {{indexConfig: {{
            `vector.dimensions`: {EMBEDDING_DIMS},
            `vector.similarity_function`: 'cosine'
        }}}}
        """,
        f"""
        CREATE VECTOR INDEX cost_embeddings IF NOT EXISTS
        FOR (c:CostRecord) ON c.embedding
        OPTIONS {{indexConfig: {{
            `vector.dimensions`: {EMBEDDING_DIMS},
            `vector.similarity_function`: 'cosine'
        }}}}
        """,
    ]
    with driver.session() as session:
        for idx in indexes:
            session.run(idx)
    print("✅ Vector indexes created (service_embeddings, cost_embeddings)")


# ──────────────────────────────────────────────────────────────
# Query: vector similarity search
# ──────────────────────────────────────────────────────────────
def vector_search_services(driver, model, query_text: str, top_k: int = 5):
    """Return top-K Service nodes most similar to query_text."""
    vec = model.encode([query_text])[0].tolist()
    with driver.session() as session:
        result = session.run("""
            CALL db.index.vector.queryNodes('service_embeddings', $k, $vec)
            YIELD node, score
            RETURN node.service_name AS service,
                   node.service_category AS category,
                   node.provider AS provider,
                   score
            ORDER BY score DESC
        """, k=top_k, vec=vec)
        return [dict(r) for r in result]


def vector_search_cost_records(driver, model, query_text: str, top_k: int = 10):
    """Return top-K CostRecord nodes most similar to query_text."""
    vec = model.encode([query_text])[0].tolist()
    with driver.session() as session:
        result = session.run("""
            CALL db.index.vector.queryNodes('cost_embeddings', $k, $vec)
            YIELD node, score
            RETURN node.provider         AS provider,
                   node.charge_description AS description,
                   node.billed_cost       AS billed_cost,
                   node.currency          AS currency,
                   node.charge_date       AS date,
                   node.consumed_quantity AS quantity,
                   node.consumed_unit     AS unit,
                   score
            ORDER BY score DESC
        """, k=top_k, vec=vec)
        return [dict(r) for r in result]


# ──────────────────────────────────────────────────────────────
# Main
# ──────────────────────────────────────────────────────────────
if __name__ == "__main__":
    driver = get_driver()
    driver.verify_connectivity()
    model  = load_model()

    embed_services(driver, model)
    embed_cost_records(driver, model)
    create_vector_indexes(driver)

    # Quick sanity check
    print("\n🔍 Test vector search: 'cloud storage costs'")
    results = vector_search_services(driver, model, "cloud storage costs", top_k=5)
    for r in results:
        print(f"  {r['provider']} | {r['service']} | {r['category']} | score={r['score']:.4f}")

    driver.close()
    print("\n✅ Embeddings pipeline complete!")

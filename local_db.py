"""
local_db.py — Lightweight local database backend using SQLite + numpy.
              Used when Neo4j is not available (no installation required).

Stores: nodes (Provider, Account, Service, Location, Resource, CostRecord)
        relationships as FK columns in CostRecord table
        embeddings as numpy arrays in .npy files
"""

import os
import json
import sqlite3
import numpy as np
from pathlib import Path

DB_PATH  = Path(__file__).parent.parent / "data" / "cloud_costs.db"
EMB_PATH = Path(__file__).parent.parent / "data" / "embeddings.npz"


# ──────────────────────────────────────────────────────────────
# Setup
# ──────────────────────────────────────────────────────────────
def get_connection():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def setup_schema():
    conn = get_connection()
    c = conn.cursor()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS providers (
        name TEXT PRIMARY KEY,
        currency TEXT
    );
    CREATE TABLE IF NOT EXISTS accounts (
        account_id   TEXT PRIMARY KEY,
        account_name TEXT,
        provider     TEXT
    );
    CREATE TABLE IF NOT EXISTS services (
        service_key      TEXT PRIMARY KEY,
        service_name     TEXT,
        service_category TEXT,
        provider         TEXT,
        description      TEXT,
        text_for_embed   TEXT
    );
    CREATE TABLE IF NOT EXISTS locations (
        location_key TEXT PRIMARY KEY,
        region_id    TEXT,
        region_name  TEXT,
        provider     TEXT
    );
    CREATE TABLE IF NOT EXISTS resources (
        resource_key  TEXT PRIMARY KEY,
        resource_name TEXT,
        resource_type TEXT,
        provider      TEXT
    );
    CREATE TABLE IF NOT EXISTS cost_records (
        record_id         TEXT PRIMARY KEY,
        provider          TEXT,
        account_id        TEXT,
        service_key       TEXT,
        location_key      TEXT,
        resource_key      TEXT,
        charge_date       TEXT,
        charge_period_end TEXT,
        billed_cost       REAL DEFAULT 0,
        effective_cost    REAL DEFAULT 0,
        list_cost         REAL DEFAULT 0,
        currency          TEXT,
        charge_category   TEXT,
        charge_description TEXT,
        consumed_quantity  REAL DEFAULT 0,
        consumed_unit      TEXT,
        pricing_category   TEXT,
        tags               TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_cr_provider    ON cost_records(provider);
    CREATE INDEX IF NOT EXISTS idx_cr_svc         ON cost_records(service_key);
    CREATE INDEX IF NOT EXISTS idx_cr_loc         ON cost_records(location_key);
    CREATE INDEX IF NOT EXISTS idx_cr_date        ON cost_records(charge_date);
    """)
    conn.commit()
    conn.close()
    print("[OK] SQLite schema ready:", DB_PATH)


def clear_data():
    conn = get_connection()
    c = conn.cursor()
    for tbl in ["cost_records","resources","locations","services","accounts","providers"]:
        c.execute(f"DELETE FROM {tbl}")
    conn.commit()
    conn.close()


# ──────────────────────────────────────────────────────────────
# Upsert helpers
# ──────────────────────────────────────────────────────────────
def upsert_row(conn, row_dict):
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO providers(name, currency) VALUES(:provider_name, :currency)", row_dict)
    c.execute("INSERT OR IGNORE INTO accounts(account_id, account_name, provider) VALUES(:account_id, :account_name, :provider_name)", row_dict)
    c.execute("""
        INSERT OR IGNORE INTO services(service_key, service_name, service_category, provider, description, text_for_embed)
        VALUES(:service_key, :service_name, :service_category, :provider_name, :service_description, :text_for_embed)
    """, row_dict)
    c.execute("INSERT OR IGNORE INTO locations(location_key, region_id, region_name, provider) VALUES(:location_key, :region_id, :region_name, :provider_name)", row_dict)
    c.execute("INSERT OR IGNORE INTO resources(resource_key, resource_name, resource_type, provider) VALUES(:resource_key, :resource_name, :resource_type, :provider_name)", row_dict)
    c.execute("""
        INSERT OR IGNORE INTO cost_records(
            record_id, provider, account_id, service_key, location_key, resource_key,
            charge_date, charge_period_end, billed_cost, effective_cost, list_cost,
            currency, charge_category, charge_description, consumed_quantity,
            consumed_unit, pricing_category, tags
        ) VALUES (
            :record_id, :provider_name, :account_id, :service_key, :location_key, :resource_key,
            :charge_date, :charge_period_end, :billed_cost, :effective_cost, :list_cost,
            :currency, :charge_category, :charge_description, :consumed_quantity,
            :consumed_unit, :pricing_category, :tags
        )
    """, row_dict)


# ──────────────────────────────────────────────────────────────
# Embeddings (numpy)
# ──────────────────────────────────────────────────────────────
def save_embeddings(record_ids: list, texts: list, embeddings: np.ndarray):
    existing = load_embeddings()
    ids   = list(existing.get("ids",   [])) + record_ids
    txts  = list(existing.get("texts", [])) + texts
    embs  = np.vstack([existing["embeddings"], embeddings]) if existing.get("embeddings") is not None and len(existing["embeddings"]) > 0 else embeddings
    np.savez_compressed(str(EMB_PATH), ids=ids, texts=txts, embeddings=embs)


def load_embeddings() -> dict:
    if not EMB_PATH.exists():
        return {"ids": [], "texts": [], "embeddings": np.array([])}
    d = np.load(str(EMB_PATH), allow_pickle=True)
    return {
        "ids": list(d["ids"]),
        "texts": list(d["texts"]),
        "embeddings": d["embeddings"],
    }


def vector_search_local(query_vec: np.ndarray, top_k: int = 10) -> list:
    """Cosine similarity search over stored embeddings."""
    data = load_embeddings()
    if len(data["embeddings"]) == 0:
        return []
    embs = data["embeddings"].astype(np.float32)
    q    = query_vec.astype(np.float32)
    # Cosine similarity
    norms  = np.linalg.norm(embs, axis=1)
    q_norm = np.linalg.norm(q)
    sims   = embs @ q / (norms * q_norm + 1e-10)
    top_idx = np.argsort(sims)[::-1][:top_k]
    results = []
    for i in top_idx:
        results.append({
            "id": data["ids"][i],
            "text": data["texts"][i],
            "score": float(sims[i]),
        })
    return results


# ──────────────────────────────────────────────────────────────
# Graph-style analytical queries (via SQL)
# ──────────────────────────────────────────────────────────────
def query_cost_by_service(providers: list) -> list:
    conn = get_connection()
    placeholders = ",".join("?" * len(providers))
    rows = conn.execute(f"""
        SELECT cr.provider, s.service_name, s.service_category,
               SUM(cr.billed_cost) AS total_cost,
               COUNT(*) AS record_count,
               cr.currency
        FROM cost_records cr
        JOIN services s ON cr.service_key = s.service_key
        WHERE cr.provider IN ({placeholders})
        GROUP BY cr.provider, s.service_name, s.service_category, cr.currency
        ORDER BY total_cost DESC
        LIMIT 30
    """, providers).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def query_cost_by_region(providers: list) -> list:
    conn = get_connection()
    placeholders = ",".join("?" * len(providers))
    rows = conn.execute(f"""
        SELECT cr.provider, l.region_name,
               SUM(cr.billed_cost) AS total_cost,
               COUNT(*) AS record_count
        FROM cost_records cr
        JOIN locations l ON cr.location_key = l.location_key
        WHERE cr.provider IN ({placeholders})
        GROUP BY cr.provider, l.region_name
        ORDER BY total_cost DESC
        LIMIT 20
    """, providers).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def query_monthly_trend(providers: list) -> list:
    conn = get_connection()
    placeholders = ",".join("?" * len(providers))
    rows = conn.execute(f"""
        SELECT provider,
               substr(charge_date, 1, 7) AS month,
               SUM(billed_cost) AS total_cost,
               COUNT(*) AS record_count
        FROM cost_records
        WHERE provider IN ({placeholders}) AND charge_date != ''
        GROUP BY provider, month
        ORDER BY provider, month
    """, providers).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def query_top_resources(providers: list, limit: int = 10) -> list:
    conn = get_connection()
    placeholders = ",".join("?" * len(providers))
    rows = conn.execute(f"""
        SELECT cr.provider, r.resource_name, r.resource_type,
               SUM(cr.billed_cost) AS total_cost,
               COUNT(*) AS record_count
        FROM cost_records cr
        JOIN resources r ON cr.resource_key = r.resource_key
        WHERE cr.provider IN ({placeholders})
        GROUP BY cr.provider, r.resource_name, r.resource_type
        ORDER BY total_cost DESC
        LIMIT ?
    """, providers + [limit]).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def query_storage_compare() -> list:
    conn = get_connection()
    rows = conn.execute("""
        SELECT cr.provider, s.service_name,
               SUM(cr.billed_cost) AS total_cost,
               COUNT(*) AS record_count,
               cr.currency
        FROM cost_records cr
        JOIN services s ON cr.service_key = s.service_key
        WHERE s.service_category = 'Storage'
        GROUP BY cr.provider, s.service_name, cr.currency
        ORDER BY cr.provider, total_cost DESC
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def query_compute_compare() -> list:
    conn = get_connection()
    rows = conn.execute("""
        SELECT cr.provider, s.service_name,
               SUM(cr.billed_cost) AS total_cost,
               COUNT(*) AS record_count,
               cr.currency
        FROM cost_records cr
        JOIN services s ON cr.service_key = s.service_key
        WHERE s.service_category = 'Compute'
        GROUP BY cr.provider, s.service_name, cr.currency
        ORDER BY cr.provider, total_cost DESC
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def query_total_summary() -> dict:
    conn = get_connection()
    rows = conn.execute("""
        SELECT provider,
               SUM(billed_cost) AS total_cost,
               COUNT(*) AS records,
               currency
        FROM cost_records
        GROUP BY provider, currency
        ORDER BY provider
    """).fetchall()
    conn.close()
    return {r["provider"]: dict(r) for r in rows}


def query_accounts(providers: list) -> list:
    conn = get_connection()
    placeholders = ",".join("?" * len(providers))
    rows = conn.execute(f"""
        SELECT cr.provider, a.account_name,
               SUM(cr.billed_cost) AS total_cost,
               COUNT(*) AS record_count
        FROM cost_records cr
        JOIN accounts a ON cr.account_id = a.account_id
        WHERE cr.provider IN ({placeholders})
        GROUP BY cr.provider, a.account_name
        ORDER BY total_cost DESC
        LIMIT 15
    """, providers).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_stats() -> dict:
    conn = get_connection()
    stats = {}
    for tbl in ["providers","accounts","services","locations","resources","cost_records"]:
        row = conn.execute(f"SELECT COUNT(*) AS cnt FROM {tbl}").fetchone()
        stats[tbl] = row["cnt"]
    conn.close()
    return stats

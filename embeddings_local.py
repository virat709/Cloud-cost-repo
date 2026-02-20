"""
embeddings_local.py — Part C (local): Generate sentence-transformer embeddings
                      and store them as numpy arrays (no Neo4j needed).

Run: python src/embeddings_local.py
"""

import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

import numpy as np
from sentence_transformers import SentenceTransformer
from local_db import get_connection, save_embeddings, EMB_PATH
from config import EMBEDDING_MODEL


def load_model():
    print(f"Loading model: {EMBEDDING_MODEL} ...")
    model = SentenceTransformer(EMBEDDING_MODEL)
    print("[OK] Model loaded")
    return model


def embed_all(model, batch_size: int = 128):
    """Embed all service + cost record text from SQLite and store as .npz."""
    conn = get_connection()

    # Collect texts from services
    svc_rows = conn.execute(
        "SELECT service_key AS id, text_for_embed AS text FROM services WHERE text_for_embed != ''"
    ).fetchall()

    # Collect texts from cost_records (charge_description + service info)
    cr_rows = conn.execute("""
        SELECT cr.record_id AS id,
               cr.provider || ' ' || s.service_name || ' ' || s.service_category || ' ' ||
               cr.charge_description || ' ' || cr.consumed_unit AS text
        FROM cost_records cr
        JOIN services s ON cr.service_key = s.service_key
    """).fetchall()
    conn.close()

    all_rows = list(svc_rows) + list(cr_rows)
    ids   = [r["id"]   for r in all_rows]
    texts = [r["text"] or "" for r in all_rows]

    if not ids:
        print("[WARN] No records to embed — run ingest_local.py first")
        return

    print(f"Embedding {len(ids)} records in batches of {batch_size}...")
    all_embeddings = []
    for start in range(0, len(texts), batch_size):
        batch = texts[start:start + batch_size]
        vecs  = model.encode(batch, show_progress_bar=False, batch_size=64)
        all_embeddings.append(vecs)
        print(f"  Batch {start}–{start + len(batch)} done")

    embeddings = np.vstack(all_embeddings)

    # Overwrite file from scratch (clear first)
    np.savez_compressed(str(EMB_PATH), ids=ids, texts=texts, embeddings=embeddings)
    print(f"[OK] Saved {len(ids)} embeddings to {EMB_PATH}")
    print(f"     Shape: {embeddings.shape}  (dim={embeddings.shape[1]})")


if __name__ == "__main__":
    model = load_model()
    embed_all(model)
    print("\n[DONE] Embeddings ready!")

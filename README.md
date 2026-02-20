# Cloud Cost Knowledge Base — Assignment 4

A complete cloud cost intelligence system that answers natural language questions about AWS and Azure billing data using a Neo4j knowledge graph, vector embeddings, and RAG pipeline.

---

## Project Structure

```
├── data/
│   ├── aws_billing.xls       # AWS FOCUS-schema billing (1,000 rows · USD)
│   └── azure_billing.xls     # Azure FOCUS-schema billing (999 rows · AUD)
├── src/
│   ├── config.py             # Environment/configuration loader
│   ├── ingest.py             # Part B: Neo4j graph ingestion
│   ├── embeddings.py         # Part C: Sentence-transformer embeddings
│   ├── rag_pipeline.py       # Part D: Full RAG pipeline
│   └── api.py                # Bonus: FastAPI REST endpoints
├── ontology/
│   └── cloud_cost_ontology.html  # Part A: Ontology diagram
├── streamlit_app.py          # Part F: Streamlit chat UI
├── test_queries.py           # Part E: 9 test queries
├── generate_ontology.py      # Part A: Generate ontology diagram
├── requirements.txt
└── .env                      # API keys (not committed)
```

---

## Quick Start

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Set up Neo4j
**Option A — Neo4j Desktop (recommended)**
1. Download from [neo4j.com/download](https://neo4j.com/download/)
2. Create a new local database, set a password
3. Update `.env`: `NEO4J_PASSWORD=yourpassword`

**Option B — Neo4j AuraDB (free cloud)**
1. Sign up at [neo4j.com/cloud/aura](https://neo4j.com/cloud/aura)
2. Create a free instance, copy the connection URI and credentials
3. Update `.env` with the AuraDB URI, username, password

### 3. Generate ontology diagram (Part A)
```bash
python generate_ontology.py
# Opens ontology/cloud_cost_ontology.html — screenshot for submission
```

### 4. Ingest data into Neo4j (Part B)
```bash
python src/ingest.py
```

### 5. Generate embeddings (Part C)
```bash
python src/embeddings.py
```

### 6. Run Streamlit UI (Part F)
```bash
streamlit run streamlit_app.py
```
Open → [http://localhost:8501](http://localhost:8501)

### 7. Run test queries (Part E)
```bash
python test_queries.py
# Results saved to test_results.txt
```

### 8. Start FastAPI — Bonus
```bash
uvicorn src.api:app --reload
# Swagger UI → http://localhost:8000/docs
```

---

## Datasets

| Provider | File | Rows | Columns | Currency | Schema |
|----------|------|------|---------|----------|--------|
| AWS | aws_billing.xls | 1,000 | 48 | USD | FOCUS |
| Azure | azure_billing.xls | 999 | 96 | AUD | FOCUS |

**AWS top services:** Amazon EC2 (328), Amazon S3 (237), AWS KMS (58), AWS Backup (57)  
**Azure top services:** Storage Accounts (532), Virtual Machines (126), Azure Machine Learning (68)

---

## Neo4j Graph Schema

**Nodes:** `Provider`, `Account`, `Service`, `Location`, `Resource`, `CostRecord`  
**Relationships:** `BELONGS_TO`, `INCURRED_BY`, `USES_SERVICE`, `DEPLOYED_IN`, `USES_RESOURCE`, `PROVIDED_BY`

---

## Tech Stack

| Component | Technology |
|-----------|-----------|
| Graph DB | Neo4j (local Desktop or AuraDB cloud) |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` (384-dim) |
| LLM | Google Gemini 1.5 Flash |
| UI | Streamlit |
| API | FastAPI |
| Language | Python 3.11 |

---

## FastAPI Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/query` | POST | Run RAG pipeline, get AI answer |
| `/graph/stats` | GET | Node + relationship counts |
| `/costs/summary` | GET | Cost breakdown by provider/service |
| `/ingest` | POST | Trigger fresh data ingestion |

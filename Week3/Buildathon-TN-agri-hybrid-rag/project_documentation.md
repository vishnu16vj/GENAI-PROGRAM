# 🌾 Tamil Nadu Paddy Schemes — Hybrid RAG Chatbot

An interactive **GenAI Chatbot** built with **Streamlit**, **FAISS** (Vector Retrieval), and **Neo4j AuraDB** (Knowledge Graph) to answer questions about Tamil Nadu paddy agricultural schemes from the [TNAU Agritech Portal](https://agritech.tnau.ac.in/expert_system/paddy/Schemes.html#cs).

Unlike standard RAG (which only searches text chunks), this project uses **Hybrid RAG**—combining unstructured semantic text search with structured entity-relationship graph queries—to deliver accurate, grounded answers along with an **interactive PyVis Knowledge Graph** visualization.

---

## 🏗️ Architecture & Concepts

### What is Hybrid RAG?
| Component | Technology | What It Stores | Strength |
| :--- | :--- | :--- | :--- |
| **Vector RAG** | **FAISS** + OpenAI Embeddings (`text-embedding-3-small`) | Chunked Markdown text from the TNAU portal | Captures full descriptive context, explanations, and guidelines |
| **Knowledge Graph** | **Neo4j AuraDB** + Cypher | `(Subject) --[RELATION]--> (Object)` triplets labeled `:TNAgri` | Excels at exact relationships (subsidy amounts, eligibility rules, implementing officers, districts) |
| **LLM Generator** | OpenAI (`gpt-4o-mini`) | Fuses both retrieved contexts at query time | Produces clear, structured answers strictly grounded in retrieved evidence |
| **UI & Visuals** | **Streamlit** + **PyVis** | Web chat interface + toggle controls + node-link graph | Lets users inspect and control how Hybrid RAG works in real time |

---

## 🔄 End-to-End Execution Flow

```text
[PHASE 1: Startup & Data Ingestion — Runs once via entrypoint.sh]

TNAU Agritech Portal (HTML)
        │
        ▼
scrape_schemes.py  ──────► data/tn_paddy_schemes.md (Clean Markdown + Tables)
                                  │
                                  ▼
                         build_hybrid_index.py
                          ├──► storage/faiss_index/       (Vector Embeddings)
                          └──► Neo4j AuraDB (:TNAgri)     (Knowledge Graph Triplets)


[PHASE 2: Live Query & Answer Flow — Runs on every question in app.py]

User Question (Streamlit UI)
   ├── [If FAISS ON]  ──► Embedding Similarity Search ──► Top-K Markdown Chunks ─┐
   └── [If Neo4j ON]  ──► Keyword 1-Hop Cypher Query  ──► KG Triplets + PyVis    ─┼──► Fused Prompt ──► gpt-4o-mini
                                                                                                             │
                                                                                                             ▼
                                                                                     Answer + Inspectable Evidence Panel
```

### File-by-File Execution Order (With Docker)
1. **`docker-compose.yml`** — Builds the image, loads `.env` secrets, exposes port `8501`, and mounts `./data` and `./storage` volumes so your local data persists across restarts.
2. **`Dockerfile`** — Builds a `python:3.10-slim` environment, installs `libgomp1` (required by `faiss-cpu` on Linux), installs `requirements.txt`, copies project files (excluding `.dockerignore`), and launches `entrypoint.sh`.
3. **`entrypoint.sh`** — Smart startup controller:
   - Runs `scrape_schemes.py` **only if** `data/tn_paddy_schemes.md` does not exist.
   - Runs `build_hybrid_index.py` **only if** `storage/faiss_index/` does not exist.
   - Starts `app.py` via Streamlit on port `8501`.
4. **`app.py`** — Stays running to serve the interactive chatbot, sidebar toggles, Cypher/FAISS retrieval, and PyVis graph visualization.

---

## 📂 Project Structure

```text
tn_agri_hybrid_rag/
├── .dockerignore         # Excludes .venv, .env, caches, and zips from Docker image
├── .env.example          # Template for required API keys and Neo4j credentials
├── .gitignore            # Excludes .env, .venv, data/, and storage/ from Git
├── Dockerfile            # Container image definition (Python 3.10-slim + faiss-cpu)
├── docker-compose.yml    # One-command container orchestration & volume persistence
├── entrypoint.sh         # Smart startup script (skip scraping/indexing if already built)
├── requirements.txt      # Python dependencies
├── scrape_schemes.py     # Step 1: Scrapes TNAU portal into clean Markdown
├── build_hybrid_index.py # Step 2: Builds FAISS index & populates Neo4j AuraDB KG
├── app.py                # Step 3: Streamlit Hybrid RAG Chatbot with PyVis graph UI
├── data/                 # (Auto-generated & persisted) tn_paddy_schemes.md
└── storage/              # (Auto-generated & persisted) faiss_index/
```

---

## ⚙️ Prerequisites

1. **OpenAI API Key** — Required for embeddings (`text-embedding-3-small`), Knowledge Graph extraction, and chat generation (`gpt-4o-mini`).
2. **Neo4j AuraDB Instance** (Free tier works) — Create an instance at [console.neo4j.io](https://console.neo4j.io) and save your URI, username, and password.
   - *Note:* AuraDB Free instances automatically pause after inactivity. Make sure your instance status is **Running** before indexing or chatting.
3. **Docker Desktop** (recommended) — **OR** **Python 3.10–3.14** locally (`faiss-cpu` does not support Python 3.15+).

---

## 🔐 Environment Setup

Copy `.env.example` to `.env` in the project root and fill in your credentials:

```env
OPENAI_API_KEY=your_openai_api_key_here
NEO4J_URI=neo4j+s://xxxxxxxx.databases.neo4j.io
NEO4J_USERNAME=neo4j
NEO4J_PASSWORD=your_auradb_password
```

> **Windows SSL Tip:** If you encounter an `SSLCertVerificationError` when connecting to AuraDB from Windows, change the URI scheme from `neo4j+s://` to `neo4j+ssc://` in your `.env` file.

---

## 🚀 Option 1: Run with Docker (Recommended)

Start the entire pipeline (scrape → index → Neo4j graph push → Streamlit UI) with a single command:

```powershell
docker compose up --build
```

Open your browser at **`http://localhost:8501`**.

### Useful Docker Commands
| Task | Command |
| :--- | :--- |
| Run in background (detached) | `docker compose up --build -d` |
| Stop & remove container/network | `docker compose down` |
| Force Knowledge Graph rebuild | `docker exec -it tn_agri_hybrid_rag python build_hybrid_index.py` |
| Test Neo4j connectivity inside container | `docker exec -it tn_agri_hybrid_rag python -c "import os; from neo4j import GraphDatabase; d = GraphDatabase.driver(os.getenv('NEO4J_URI'), auth=(os.getenv('NEO4J_USERNAME'), os.getenv('NEO4J_PASSWORD'))); d.verify_connectivity(); print('Neo4j Connected!')"` |

> **Persistence:** Stopping or removing the container does **not** delete your data. Your Markdown file and FAISS index live in mounted local volumes (`./data`, `./storage`), and your Knowledge Graph lives in Neo4j AuraDB.

---

## 💻 Option 2: Run Locally (Without Docker)

```powershell
# 1. Create and activate a Python 3.10 virtual environment
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install dependencies
python -m pip install --upgrade pip
pip install -r requirements.txt

# 3. Run the 3 pipeline steps in order
python scrape_schemes.py
python build_hybrid_index.py
streamlit run app.py
```

---

## ✅ How to Validate Hybrid RAG (3-Mode Toggle Test)

Use the sidebar toggles in Streamlit and expand **Inspect Hybrid Retrieval Evidence** below any answer:

1. **Vector Only (`FAISS: ON`, `Neo4j: OFF`)**
   - Spinner shows `Retrieving from FAISS...`
   - Evidence panel shows `Chunk X` previews and `_None_` for Neo4j facts.
2. **Knowledge Graph Only (`FAISS: OFF`, `Neo4j: ON`)**
   - Spinner shows `Retrieving from Neo4j AuraDB...`
   - Evidence panel renders the **interactive PyVis node-link graph** + `(Subject) --[REL]--> (Object)` triplets and `_None_` for vector chunks.
3. **Hybrid Mode (`FAISS: ON`, `Neo4j: ON`)**
   - Spinner shows `Retrieving from FAISS + Neo4j AuraDB...`
   - Evidence panel shows both the PyVis graph/triplets and the FAISS text chunks.
4. **Negative / Grounding Test (`Both OFF`)**
   - Spinner shows `Generating response (retrieval disabled)...`
   - The chatbot should decline to answer from outside memory, proving responses are grounded in your retrieved context.

### Inspecting the Graph Directly in Neo4j AuraDB Browser
Run this Cypher query in the AuraDB console to explore your ingested `:TNAgri` graph:

```cypher
MATCH (n:TNAgri)-[r]->(m:TNAgri)
RETURN n, r, m
LIMIT 50
```

---

## 💬 Sample Questions to Try

- *"What is the subsidy and who is the implementing officer for the Seed Village Scheme?"*
- *"What is the subsidy for a transplanter and conoweeder under the National Food Security Mission Rice scheme?"*
- *"Which districts are covered under NFSM Rice and what are the SC/ST/women allocation percentages?"*
- *"What subsidy is given for Paddy SRI demonstrations under IAMWARM?"*

---

## 🛠️ Troubleshooting

- **`Could not find a version that satisfies the requirement faiss-cpu`**  
  Your virtual environment is likely using Python 3.15+. Recreate `.venv` with Python 3.10–3.14 (`py -3.10 -m venv .venv`).
- **`ServiceUnavailable: Failed to DNS resolve address ...`**  
  Your Neo4j AuraDB Free instance is likely **Paused** (or deleted). Resume it in the Neo4j Aura Console and wait 1–2 minutes.
- **Sidebar shows `0` Neo4j Nodes / Relationships**  
  If `storage/faiss_index/` already existed from a previous failed run, `entrypoint.sh` skipped `build_hybrid_index.py`. Run `docker exec -it tn_agri_hybrid_rag python build_hybrid_index.py` once to populate AuraDB.
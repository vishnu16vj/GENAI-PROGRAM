# Tamil Nadu Paddy Schemes — Hybrid RAG Chatbot (FAISS + Neo4j AuraDB)

A Streamlit GenAI chatbot combining **FAISS Vector RAG** and **Neo4j AuraDB Knowledge Graph** to answer questions about Tamil Nadu paddy agricultural schemes from the TNAU Agritech Portal.

## Project Structure
```text
tn_agri_hybrid_rag/
├── .env.example          # Template for environment variables
├── requirements.txt      # Python dependencies
├── scrape_schemes.py     # Step 1: Scrapes TNAU portal & saves clean .md file
├── build_hybrid_index.py # Step 2: Builds FAISS vector store + Neo4j AuraDB KG
├── app.py                # Step 3: Streamlit Hybrid RAG Chatbot with UI toggles
└── README.md             # Setup & run instructions
```

## Setup & Usage

1. **Create & activate a virtual environment (Windows PowerShell):**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Configure environment variables:**
   Copy `.env.example` to `.env` (or add the keys to your centralized root `.env`) and fill in your credentials:
   - `OPENAI_API_KEY`
   - `NEO4J_URI` (use `neo4j+ssc://` if you hit an `SSLCertVerificationError` on Windows)
   - `NEO4J_USERNAME`
   - `NEO4J_PASSWORD`

4. **Step 1 — Scrape TNAU Paddy Schemes to Markdown:**
   ```powershell
   python scrape_schemes.py
   ```
   Generates `data/tn_paddy_schemes.md`.

5. **Step 2 — Build FAISS Vector Store & Neo4j AuraDB Knowledge Graph:**
   ```powershell
   python build_hybrid_index.py
   ```

6. **Step 3 — Launch the Streamlit App:**
   ```powershell
   streamlit run app.py
   ```

## Verify Graph in Neo4j AuraDB Browser
```cypher
MATCH (n:TNAgri)-[r]->(m:TNAgri) RETURN n, r, m LIMIT 50
```

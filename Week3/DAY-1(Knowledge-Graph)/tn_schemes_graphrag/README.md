# TN Government Schemes Knowledge Graph RAG Chatbot

A Streamlit chatbot powered by a **Neo4j AuraDB** Knowledge Graph and **OpenAI (`gpt-6-luna`)** using `langchain-neo4j`.

## Project Structure
- `ingest.py` — Document loader (`tn.gov.in`) → Entity extraction → Relationship mapping → Neo4j AuraDB storage.
- `app.py` — Streamlit frontend chatbot with expandable Generated Cypher & Neo4j context viewer.
- `requirements.txt` — Python dependencies.
- `.env.example` — Template for your OpenAI and Neo4j AuraDB credentials.

## Setup Instructions

1. **Create & activate a virtual environment (recommended):**
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```
   *(macOS/Linux: `python3 -m venv venv && source venv/bin/activate`)*

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables:**
   Rename `.env.example` to `.env` and fill in your credentials:
   ```env
   OPENAI_API_KEY=sk-your-openai-key
   NEO4J_URI=neo4j+s://xxxxxxxx.databases.neo4j.io
   NEO4J_USERNAME=neo4j
   NEO4J_PASSWORD=your-generated-password
   NEO4J_DATABASE=neo4j
   ```
   *(Tip: If you hit an `SSLCertVerificationError` on Windows, change `neo4j+s://` to `neo4j+ssc://`.)*

4. **Run the ingestion script once to populate Neo4j AuraDB:**
   ```bash
   python ingest.py
   ```

5. **Launch the Streamlit chatbot:**
   ```bash
   streamlit run app.py
   ```

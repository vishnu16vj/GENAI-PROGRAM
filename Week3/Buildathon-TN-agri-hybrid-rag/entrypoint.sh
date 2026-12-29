#!/bin/bash
set -e

echo "=== Tamil Nadu Paddy Schemes Hybrid RAG Startup ==="

# Step 1: Scrape only if Markdown file doesn't exist
if [ ! -f "data/tn_paddy_schemes.md" ]; then
    echo "[1/3] Scraping TNAU Agritech Portal..."
    python scrape_schemes.py
else
    echo "[1/3] Found data/tn_paddy_schemes.md — skipping scrape."
fi

# Step 2: Build FAISS + push to Neo4j AuraDB only if FAISS index doesn't exist
if [ ! -d "storage/faiss_index" ]; then
    echo "[2/3] Building FAISS index & pushing Knowledge Graph to Neo4j AuraDB..."
    python build_hybrid_index.py
else
    echo "[2/3] Found storage/faiss_index — skipping index build."
fi

# Step 3: Launch Streamlit
echo "[3/3] Starting Streamlit chatbot on port 8501..."
exec streamlit run app.py --server.port=8501 --server.address=0.0.0.0
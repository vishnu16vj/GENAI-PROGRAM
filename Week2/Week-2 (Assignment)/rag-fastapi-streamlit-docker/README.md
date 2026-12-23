# RAG Application (FastAPI + Streamlit + FAISS + Docker Compose)

A modular Retrieval-Augmented Generation (RAG) application that lets you upload custom PDF files and ask questions grounded in their content.

## Pipeline
1. **Document Loader:** `PyPDFLoader`
2. **Text Splitter:** `RecursiveCharacterTextSplitter`
3. **Embedding Model:** `OpenAIEmbeddings`
4. **Vector Store:** `FAISS` (persisted locally to disk inside a Docker volume)

## Quick Start
1. Copy `.env.example` to `.env` and set your `OPENAI_API_KEY`:
   ```bash
   cp .env.example .env
   ```
2. Build and start the containers:
   ```bash
   docker compose up --build
   ```
3. Open:
   - **Streamlit UI:** http://localhost:8501
   - **FastAPI Docs:** http://localhost:8000/docs

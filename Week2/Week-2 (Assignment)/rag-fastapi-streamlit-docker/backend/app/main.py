import os
import shutil
from fastapi import FastAPI, File, UploadFile, HTTPException
from pydantic import BaseModel, Field

from app.config import settings
from app.rag_service import RAGService

app = FastAPI(title="RAG Backend API (FAISS)", version="1.0.0")
rag_service = RAGService()


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1)
    top_k: int = Field(default=4, ge=1, le=10)


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/upload")
async def upload_pdf(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    safe_name = os.path.basename(file.filename)
    save_path = os.path.join(settings.upload_dir, safe_name)

    try:
        with open(save_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)

        chunks_indexed = rag_service.ingest_pdf(save_path, safe_name)
        if chunks_indexed == 0:
            raise HTTPException(
                status_code=400,
                detail="No readable text could be extracted from the PDF.",
            )

        return {
            "filename": safe_name,
            "chunks_indexed": chunks_indexed,
            "message": f"Successfully indexed {safe_name} ({chunks_indexed} chunks) into FAISS.",
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to process PDF: {str(e)}")


@app.post("/query")
def query_documents(payload: QueryRequest):
    if not settings.openai_api_key or settings.openai_api_key == "your_openai_api_key_here":
        raise HTTPException(
            status_code=400,
            detail="OPENAI_API_KEY is not configured in the backend environment.",
        )
    try:
        result = rag_service.query(payload.question, top_k=payload.top_k)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query failed: {str(e)}")


@app.get("/documents")
def list_documents():
    return {"documents": rag_service.list_documents()}


@app.delete("/documents")
def reset_documents():
    rag_service.reset()
    return {"message": "All documents and FAISS vector embeddings have been cleared."}

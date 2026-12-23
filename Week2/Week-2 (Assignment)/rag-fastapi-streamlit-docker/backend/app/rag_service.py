import os
import shutil
from pathlib import Path
from typing import List, Dict, Any, Optional

from langchain_community.document_loaders import PyPDFLoader
from langchain_community.vectorstores import FAISS
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import settings


class RAGService:
    def __init__(self) -> None:
        os.makedirs(settings.upload_dir, exist_ok=True)
        os.makedirs(settings.faiss_index_dir, exist_ok=True)

        # Embedding Model
        self.embeddings = OpenAIEmbeddings(
            model=settings.openai_embedding_model,
            api_key=settings.openai_api_key,
        )

        # LLM
        self.llm = ChatOpenAI(
            model=settings.openai_model,
            temperature=0.2,
            api_key=settings.openai_api_key,
        )

        # Text Splitter
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )

        self.index_file = os.path.join(settings.faiss_index_dir, "index.faiss")

    def _load_vectorstore(self) -> Optional[FAISS]:
        if not os.path.exists(self.index_file):
            return None
        return FAISS.load_local(
            settings.faiss_index_dir,
            self.embeddings,
            allow_dangerous_deserialization=True,
        )

    def ingest_pdf(self, file_path: str, original_filename: str) -> int:
        # 1. Document Loader
        loader = PyPDFLoader(file_path)
        documents = loader.load()

        for doc in documents:
            doc.metadata["source"] = original_filename

        # 2. Text Splitter
        chunks = self.splitter.split_documents(documents)
        if not chunks:
            return 0

        # 3. Embedding + Store in FAISS DB
        existing_db = self._load_vectorstore()
        if existing_db is not None:
            existing_db.add_documents(chunks)
            existing_db.save_local(settings.faiss_index_dir)
        else:
            new_db = FAISS.from_documents(chunks, self.embeddings)
            new_db.save_local(settings.faiss_index_dir)

        return len(chunks)

    def query(self, question: str, top_k: int = 4) -> Dict[str, Any]:
        vectorstore = self._load_vectorstore()
        if vectorstore is None:
            return {
                "answer": "No documents are indexed yet. Please upload a PDF first.",
                "sources": [],
            }

        docs = vectorstore.similarity_search(question, k=top_k)
        if not docs:
            return {
                "answer": "No relevant context found in the uploaded documents.",
                "sources": [],
            }

        context = "\n\n---\n\n".join(
            f"[Source: {d.metadata.get('source', 'unknown')}, Page: {d.metadata.get('page', 'N/A')}]\n{d.page_content}"
            for d in docs
        )

        prompt = ChatPromptTemplate.from_messages([
            (
                "system",
                "You are a helpful assistant that answers questions strictly using the provided document context. "
                "If the answer is not in the context, say you do not know based on the uploaded documents.",
            ),
            (
                "human",
                "Context:\n{context}\n\nQuestion: {question}\n\nAnswer:",
            ),
        ])

        chain = prompt | self.llm | StrOutputParser()
        answer = chain.invoke({"context": context, "question": question})

        sources = [
            {
                "source": d.metadata.get("source", "unknown"),
                "page": d.metadata.get("page", "N/A"),
                "excerpt": d.page_content[:300],
            }
            for d in docs
        ]
        return {"answer": answer, "sources": sources}

    def list_documents(self) -> List[str]:
        upload_path = Path(settings.upload_dir)
        return sorted([f.name for f in upload_path.glob("*.pdf")])

    def reset(self) -> None:
        if os.path.exists(settings.upload_dir):
            shutil.rmtree(settings.upload_dir)
        if os.path.exists(settings.faiss_index_dir):
            shutil.rmtree(settings.faiss_index_dir)
        os.makedirs(settings.upload_dir, exist_ok=True)
        os.makedirs(settings.faiss_index_dir, exist_ok=True)

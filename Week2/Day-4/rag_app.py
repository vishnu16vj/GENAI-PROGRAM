"""
Multi-PDF RAG (Retrieval-Augmented Generation) Assistant
========================================================
Single-file Streamlit application that lets users upload multiple PDFs at once,
chunks and embeds their text into a single in-memory FAISS vector store, and
answers questions with file-name and page-number citations.

High-level flow for new team members:
1. Read OPENAI_API_KEY from the environment (never hardcode secrets).
2. Upload 1+ PDFs via Streamlit's file uploader (in-memory UploadedFile objects).
3. Write each PDF briefly to a temp file so PyPDFLoader can parse it page by page,
   then overwrite metadata["source"] with the original filename and convert
   0-indexed page numbers to 1-indexed numbers for human-readable citations.
4. Split pages into overlapping text chunks so context isn't cut mid-sentence.
5. Embed all chunks using `text-embedding-3-small` into a single FAISS vector index
   and cache it in st.session_state (Streamlit reruns the entire script on every UI
   interaction, so session_state prevents losing the index or re-paying embedding costs).
6. On each user question, retrieve the top-k most similar chunks from FAISS,
   pass them as grounded context to `gpt-4o-mini` via an LCEL chain, and render
   both the answer and the deduplicated (file, page) citations.
"""

import os
import tempfile
from pathlib import Path

import streamlit as st
from langchain_community.document_loaders import PyPDFLoader
from langchain_community.vectorstores import FAISS
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from dotenv import load_dotenv

# Cost-efficient model defaults:
# - text-embedding-3-small ($0.02 / 1M tokens) is 5x cheaper than the older
#   text-embedding-ada-002 default ($0.10 / 1M) with stronger retrieval accuracy.
# - gpt-4o-mini ($0.15 / 1M input, $0.60 / 1M output) keeps Q&A costs very low
#   without sacrificing citation fidelity or answer quality.
EMBEDDING_MODEL = "text-embedding-3-small"
CHAT_MODEL = "gpt-4o-mini"
load_dotenv()


# Must be the first Streamlit command in the script; sets browser tab title & wide layout.
st.set_page_config(page_title="Multi-PDF RAG Assistant", page_icon="📚", layout="wide")


def get_openai_api_key() -> str:
    """Read the OpenAI API key from the environment and halt cleanly if missing."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        st.error(
            "OPENAI_API_KEY environment variable is not set. "
            "Set it before running: `export OPENAI_API_KEY='your-key'`"
        )
        # st.stop() halts execution of this rerun so the rest of the UI doesn't crash.
        st.stop()
    return api_key


def load_and_chunk_pdfs(uploaded_files, chunk_size: int = 1000, chunk_overlap: int = 200):
    """
    Parse all uploaded PDFs into LangChain Documents and split them into chunks.

    Why RecursiveCharacterTextSplitter?
    It tries to split on paragraphs (\n\n), then lines (\n), then spaces, so chunks
    stay semantically intact rather than slicing mid-word. Overlap preserves context
    across chunk boundaries.
    """
    all_docs = []
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len,
    )

    for uploaded_file in uploaded_files:
        # PyPDFLoader requires a file path on disk, whereas Streamlit provides
        # an in-memory buffer (UploadedFile). We bridge this using a temp file.
        suffix = Path(uploaded_file.name).suffix or ".pdf"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp_file:
            tmp_file.write(uploaded_file.getbuffer())
            tmp_path = tmp_file.name

        try:
            loader = PyPDFLoader(tmp_path)
            # loader.load() returns one Document per PDF page, each with metadata:
            # {"source": "/tmp/...", "page": 0}
            pages = loader.load()
            for doc in pages:
                # Overwrite the temp file path with the user's original filename so
                # citations show "report.pdf" instead of "/tmp/tmp1234.pdf".
                doc.metadata["source"] = uploaded_file.name
                # PyPDFLoader uses 0-based page numbers; convert to 1-based for readers.
                raw_page = doc.metadata.get("page", 0)
                doc.metadata["page"] = int(raw_page) + 1 if isinstance(raw_page, int) else raw_page
            all_docs.extend(pages)
        finally:
            # Always clean up the temporary file even if PDF parsing raises an error.
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    # split_documents() automatically copies each page's metadata (source, page)
    # onto every chunk created from that page.
    chunks = splitter.split_documents(all_docs)
    return chunks


def build_vector_store(chunks, api_key: str) -> FAISS:
    """Embed all chunks with OpenAI and store them in a single in-memory FAISS index."""
    # Explicitly pass text-embedding-3-small instead of relying on the legacy default
    # so indexing large folders of PDFs stays fast and inexpensive.
    embeddings = OpenAIEmbeddings(model=EMBEDDING_MODEL, api_key=api_key)
    # FAISS.from_documents batches the embeddings and builds a fast similarity index.
    return FAISS.from_documents(chunks, embeddings)


def format_sources(docs) -> list[dict]:
    """
    Deduplicate retrieved chunks by (filename, page) while preserving retrieval order.
    Multiple chunks from the same page are collapsed into a single citation entry.
    """
    seen = set()
    sources = []
    for doc in docs:
        source = doc.metadata.get("source", "Unknown file")
        page = doc.metadata.get("page", "?")
        key = (source, page)
        if key not in seen:
            seen.add(key)
            sources.append(
                {
                    "source": source,
                    "page": page,
                    "snippet": doc.page_content[:300].strip(),
                }
            )
    return sources


def answer_question(question: str, vector_store: FAISS, api_key: str, k: int = 4) -> tuple[str, list[dict]]:
    """
    Retrieve the top-k relevant chunks across all indexed PDFs and generate a
    grounded answer using an LCEL (LangChain Expression Language) chain.
    """
    # Convert the FAISS store into a retriever that fetches the k closest chunks.
    # Keeping k small (default 4) limits input tokens per query while preserving recall.
    retriever = vector_store.as_retriever(search_kwargs={"k": k})
    retrieved_docs = retriever.invoke(question)

    if not retrieved_docs:
        return "No relevant passages were found in the indexed PDFs.", []

    # Format retrieved chunks with inline source tags so the LLM can reference
    # which document and page each piece of evidence came from.
    context = "\n\n".join(
        f"[File: {doc.metadata.get('source', 'Unknown')}, Page: {doc.metadata.get('page', '?')}]\n"
        f"{doc.page_content}"
        for doc in retrieved_docs
    )

    # Concise system prompt keeps input tokens low and instructs the model to stay
    # grounded in the retrieved context and cite file + page.
    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "Answer using only the provided context. Be concise and accurate. "
                "If the answer is not in the context, say so clearly. "
                "Cite the file name and page number for facts you use.",
            ),
            (
                "human",
                "Context:\n{context}\n\nQuestion: {question}",
            ),
        ]
    )

    # temperature=0 keeps answers deterministic; max_tokens=512 caps output token spend
    # (output tokens are 4x more expensive than input tokens) without cutting real answers short.
    llm = ChatOpenAI(model=CHAT_MODEL, temperature=0, max_tokens=512, api_key=api_key)
    # LCEL pipeline: Prompt -> LLM -> plain string output.
    chain = prompt | llm | StrOutputParser()
    answer = chain.invoke({"context": context, "question": question})

    # Pull structured citations directly from chunk metadata (not just LLM text).
    sources = format_sources(retrieved_docs)
    return answer, sources


def main():
    api_key = get_openai_api_key()

    # Initialize session_state keys once per browser session.
    # Because Streamlit re-executes main() from top to bottom on every click or input,
    # anything not in st.session_state would be reset on every interaction.
    if "vector_store" not in st.session_state:
        st.session_state.vector_store = None  # Holds the FAISS index once built
    if "chunk_count" not in st.session_state:
        st.session_state.chunk_count = 0      # Total chunks indexed in the current store
    if "indexed_files" not in st.session_state:
        st.session_state.indexed_files = []   # Filenames included in the current store
    if "messages" not in st.session_state:
        st.session_state.messages = []        # Chat history: list of {role, content, sources}

    st.title("📚 Multi-PDF RAG Assistant")
    st.caption("Upload a folder of PDFs, index them into FAISS, and ask questions with file and page citations.")

    # --- Sidebar: Upload, chunking controls, and index status ---
    with st.sidebar:
        st.header("Document Upload")
        # accept_multiple_files=True lets users select an entire folder's worth of PDFs at once.
        uploaded_files = st.file_uploader(
            "Upload PDF files",
            type=["pdf"],
            accept_multiple_files=True,
            help="Select multiple PDFs at once to index them into a single vector store.",
        )

        # Exposed tuning knobs so teammates can experiment with retrieval granularity and token budget.
        chunk_size = st.number_input("Chunk size", min_value=200, max_value=3000, value=1000, step=100)
        chunk_overlap = st.number_input("Chunk overlap", min_value=0, max_value=500, value=200, step=50)
        top_k = st.slider("Retrieved chunks (k)", min_value=1, max_value=10, value=4)

        # Use an explicit button rather than auto-indexing on upload so we don't
        # re-embed documents on every widget change.
        if st.button("Build Vector Store", type="primary", disabled=not uploaded_files):
            with st.spinner("Reading, chunking, and embedding PDFs..."):
                chunks = load_and_chunk_pdfs(
                    uploaded_files,
                    chunk_size=int(chunk_size),
                    chunk_overlap=int(chunk_overlap),
                )
                if not chunks:
                    # Common when PDFs are scanned images without an OCR text layer.
                    st.warning("No extractable text was found in the uploaded PDFs.")
                else:
                    st.session_state.vector_store = build_vector_store(chunks, api_key)
                    st.session_state.chunk_count = len(chunks)
                    st.session_state.indexed_files = [f.name for f in uploaded_files]
                    # Clear prior chat history because the underlying documents changed.
                    st.session_state.messages = []
                    st.success(
                        f"Indexed {st.session_state.chunk_count} chunks across "
                        f"{len(st.session_state.indexed_files)} PDF(s)."
                    )

        # Persist index summary in the sidebar across reruns.
        if st.session_state.vector_store is not None:
            st.divider()
            st.metric("Indexed Chunks", st.session_state.chunk_count)
            st.write("**Indexed Files:**")
            for name in st.session_state.indexed_files:
                st.write(f"- {name}")

    # --- Main Area: Render existing chat history ---
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("sources"):
                with st.expander("Sources"):
                    for src in msg["sources"]:
                        st.markdown(f"- **{src['source']}** — Page {src['page']}")

    # --- Main Area: Handle new user question ---
    if question := st.chat_input("Ask a question across your uploaded PDFs..."):
        if st.session_state.vector_store is None:
            st.warning("Please upload PDFs and click **Build Vector Store** first.")
            return

        # Append and render the user's message immediately.
        st.session_state.messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)

        # Retrieve chunks, generate the answer, and render citations.
        with st.chat_message("assistant"):
            with st.spinner("Searching documents and generating answer..."):
                answer, sources = answer_question(
                    question,
                    st.session_state.vector_store,
                    api_key,
                    k=top_k,
                )
            st.markdown(answer)
            if sources:
                with st.expander("Sources", expanded=True):
                    for src in sources:
                        st.markdown(f"- **{src['source']}** — Page {src['page']}")

        # Save the assistant response and its sources so they persist across reruns.
        st.session_state.messages.append(
            {"role": "assistant", "content": answer, "sources": sources}
        )


if __name__ == "__main__":
    main()
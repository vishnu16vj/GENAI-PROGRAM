import os
import requests
import streamlit as st

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")

st.set_page_config(page_title="RAG PDF Assistant", page_icon="📄", layout="wide")
st.title("📄 Custom PDF RAG Assistant")
st.caption("Powered by FastAPI, Streamlit, LangChain & FAISS")

# Sidebar: PDF upload and document management
with st.sidebar:
    st.header("Document Upload")
    uploaded_file = st.file_uploader("Upload a custom PDF", type=["pdf"])

    if uploaded_file is not None and st.button("Process & Index PDF", use_container_width=True):
        with st.spinner("Uploading, splitting, embedding & storing in FAISS..."):
            try:
                files = {"file": (uploaded_file.name, uploaded_file.getvalue(), "application/pdf")}
                resp = requests.post(f"{BACKEND_URL}/upload", files=files, timeout=120)
                if resp.status_code == 200:
                    data = resp.json()
                    st.success(data["message"])
                else:
                    st.error(f"Error: {resp.json().get('detail', resp.text)}")
            except requests.RequestException as e:
                st.error(f"Connection error: {e}")

    st.divider()
    st.subheader("Indexed Documents")
    try:
        doc_resp = requests.get(f"{BACKEND_URL}/documents", timeout=10)
        if doc_resp.status_code == 200:
            docs = doc_resp.json().get("documents", [])
            if docs:
                for d in docs:
                    st.write(f"- `{d}`")
            else:
                st.info("No PDFs uploaded yet.")
    except requests.RequestException:
        st.warning("Backend is unreachable.")

    top_k = st.slider("Retrieved chunks (top_k)", min_value=1, max_value=8, value=4)

    if st.button("Clear All Documents", type="secondary", use_container_width=True):
        try:
            requests.delete(f"{BACKEND_URL}/documents", timeout=15)
            st.session_state.messages = []
            st.success("All documents cleared.")
            st.rerun()
        except requests.RequestException as e:
            st.error(f"Failed to reset: {e}")

# Main chat interface
if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("sources"):
            with st.expander("Sources"):
                for idx, src in enumerate(msg["sources"], 1):
                    st.markdown(f"**{idx}. {src['source']} (Page {src['page']})**")
                    st.caption(src["excerpt"])

if prompt := st.chat_input("Ask a question about your uploaded PDFs..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            try:
                resp = requests.post(
                    f"{BACKEND_URL}/query",
                    json={"question": prompt, "top_k": top_k},
                    timeout=60,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    answer = data["answer"]
                    sources = data.get("sources", [])
                    st.markdown(answer)
                    if sources:
                        with st.expander("Sources"):
                            for idx, src in enumerate(sources, 1):
                                st.markdown(f"**{idx}. {src['source']} (Page {src['page']})**")
                                st.caption(src["excerpt"])
                    st.session_state.messages.append(
                        {"role": "assistant", "content": answer, "sources": sources}
                    )
                else:
                    err = resp.json().get("detail", resp.text)
                    st.error(f"Error: {err}")
            except requests.RequestException as e:
                st.error(f"Connection error: {e}")

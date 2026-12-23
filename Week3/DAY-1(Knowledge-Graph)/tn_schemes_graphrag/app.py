import os
import certifi
import streamlit as st
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_neo4j import Neo4jGraph, GraphCypherQAChain

# Ensure SSL certificates resolve properly on Windows
os.environ["SSL_CERT_FILE"] = certifi.where()

# Load credentials from .env
load_dotenv()

# Page setup
st.set_page_config(
    page_title="TN Schemes Knowledge Graph Chatbot",
    page_icon="🕸️",
    layout="centered",
)

st.title("TN Government Schemes Chatbot")
st.caption("Powered by Neo4j AuraDB Knowledge Graph + gpt-6-luna")


@st.cache_resource
def init_chain():
    """Initialize LLM, Neo4j AuraDB connection, and Cypher QA chain once."""
    llm = ChatOpenAI(
        model="gpt-6-luna",
        api_key=os.environ["OPENAI_API_KEY"],
        max_tokens=4000,
    )

    graph = Neo4jGraph(
        url=os.environ["NEO4J_URI"],
        username=os.environ["NEO4J_USERNAME"],
        password=os.environ["NEO4J_PASSWORD"],
        database=os.environ.get("NEO4J_DATABASE", "neo4j"),
    )
    graph.refresh_schema()

    chain = GraphCypherQAChain.from_llm(
        llm=llm,
        graph=graph,
        verbose=True,
        return_intermediate_steps=True,
        allow_dangerous_requests=True,
    )
    return chain, graph


try:
    chain, graph = init_chain()
except Exception as e:
    st.error(f"Failed to connect to Neo4j AuraDB or OpenAI: {e}")
    st.stop()

# Sidebar with graph schema & controls
with st.sidebar:
    st.header("Graph Info")
    if st.button("Refresh Schema"):
        graph.refresh_schema()
        st.success("Schema refreshed!")

    with st.expander("View Graph Schema"):
        st.code(graph.schema, language="text")

    if st.button("Clear Chat History"):
        st.session_state.messages = []
        st.rerun()

# Initialize chat history
if "messages" not in st.session_state:
    st.session_state.messages = []

# Render existing chat messages
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
        if message["role"] == "assistant" and message.get("cypher"):
            with st.expander("View Generated Cypher & Context"):
                st.code(message["cypher"], language="cypher")
                st.write(message["context"])

# React to user input
if prompt := st.chat_input("Ask about Tamil Nadu government schemes..."):
    # Show user message
    with st.chat_message("user"):
        st.markdown(prompt)
    st.session_state.messages.append({"role": "user", "content": prompt})

    # Query Knowledge Graph and display response
    with st.chat_message("assistant"):
        with st.spinner("Querying Neo4j Knowledge Graph..."):
            try:
                response = chain.invoke({"query": prompt})
                answer = response["result"]
                steps = response.get("intermediate_steps", [])
                cypher_query = steps[0].get("query", "") if len(steps) > 0 else ""
                context = steps[1].get("context", "") if len(steps) > 1 else ""

                st.markdown(answer)
                with st.expander("View Generated Cypher & Context"):
                    st.code(cypher_query, language="cypher")
                    st.write(context)

                st.session_state.messages.append(
                    {
                        "role": "assistant",
                        "content": answer,
                        "cypher": cypher_query,
                        "context": context,
                    }
                )
            except Exception as e:
                error_msg = f"Error querying graph: {e}"
                st.error(error_msg)
                st.session_state.messages.append(
                    {"role": "assistant", "content": error_msg}
                )

import os
import re
from dotenv import load_dotenv
from neo4j import GraphDatabase
from pyvis.network import Network
import streamlit as st
import streamlit.components.v1 as components

from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langchain_community.vectorstores import FAISS

load_dotenv()

FAISS_DIR = os.path.join("storage", "faiss_index")
NEO4J_URI = os.getenv("NEO4J_URI")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")

st.set_page_config(
    page_title="TN Paddy Schemes — Hybrid RAG Chatbot",
    page_icon="🌾",
    layout="wide",
)


@st.cache_resource
def load_vector_store():
    if not os.path.exists(FAISS_DIR):
        return None
    embeddings = OpenAIEmbeddings(model="text-embedding-3-small")
    return FAISS.load_local(
        FAISS_DIR, embeddings, allow_dangerous_deserialization=True
    )


@st.cache_resource
def get_neo4j_driver():
    if not (NEO4J_URI and NEO4J_PASSWORD):
        return None
    return GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USERNAME, NEO4J_PASSWORD))


def get_graph_stats(driver):
    if driver is None:
        return 0, 0
    try:
        with driver.session() as session:
            nodes = session.run("MATCH (n:TNAgri) RETURN count(n) AS c").single()["c"]
            rels = session.run("MATCH (:TNAgri)-[r]->(:TNAgri) RETURN count(r) AS c").single()["c"]
            return nodes, rels
    except Exception:
        return 0, 0


def retrieve_kg_facts_neo4j(driver, query: str, max_facts: int = 20):
    """Keyword-matched 1-hop subgraph retrieval from Neo4j AuraDB."""
    if driver is None:
        return []

    stop_words = {
        "what", "which", "who", "how", "where", "when", "is", "are", "the",
        "for", "under", "about", "tell", "me", "give", "and", "or", "in", "of",
        "to", "a", "an", "on", "with", "tamil", "nadu", "paddy", "scheme", "schemes",
    }
    tokens = [
        tok for tok in re.findall(r"[a-zA-Z0-9]+", query.lower())
        if len(tok) > 2 and tok not in stop_words
    ]
    if not tokens:
        return []

    cypher = """
    MATCH (n:TNAgri)
    WHERE ANY(tok IN $tokens WHERE toLower(n.name) CONTAINS tok)
    WITH n LIMIT 10
    MATCH (n)-[r]-(m:TNAgri)
    RETURN DISTINCT
        startNode(r).name AS source,
        type(r) AS rel,
        endNode(r).name AS target
    LIMIT $limit
    """
    facts = []
    with driver.session() as session:
        records = session.run(cypher, tokens=tokens, limit=max_facts)
        for rec in records:
            facts.append(f"({rec['source']}) --[{rec['rel']}]--> ({rec['target']})")
    return facts


def render_kg_graph(kg_facts: list, height_px: int = 420):
    """Render retrieved Neo4j triplets as an interactive PyVis graph."""
    if not kg_facts:
        return

    net = Network(
        height=f"{height_px}px",
        width="100%",
        directed=True,
        bgcolor="#ffffff",
        font_color="#222222",
    )
    net.force_atlas_2based(gravity=-40, central_gravity=0.01, spring_length=120)

    pattern = re.compile(r"^\((.+?)\)\s*--\[(.+?)\]-->\s*\((.+?)\)$")
    added_nodes = set()

    for fact in kg_facts:
        match = pattern.match(fact.strip())
        if not match:
            continue
        source, rel, target = match.group(1), match.group(2), match.group(3)

        for node, color in [(source, "#2ecc71"), (target, "#3498db")]:
            if node not in added_nodes:
                net.add_node(node, label=node, title=node, color=color, size=20)
                added_nodes.add(node)

        net.add_edge(source, target, label=rel, title=rel, arrows="to", color="#95a5a6")

    html = net.generate_html()
    components.html(html, height=height_px + 20, scrolling=False)


def generate_answer(query: str, vector_docs: list, kg_facts: list) -> str:
    vector_context = "\n\n---\n\n".join(
        [f"[Chunk {d.metadata.get('chunk_id')}]\n{d.page_content}" for d in vector_docs]
    ) or "Vector retrieval disabled or no matching chunks found."

    kg_context = "\n".join(kg_facts) or "Knowledge Graph enrichment disabled or no matching entities found."

    system_prompt = (
        "You are an expert assistant on Tamil Nadu paddy agricultural schemes from the "
        "TNAU Agritech Portal. Answer strictly using the provided Vector Context and/or "
        "Knowledge Graph Facts. Be clear, structured, and cite exact subsidy amounts, "
        "percentages, eligibility rules, and implementing officers when present. "
        "If the information is not in the retrieved context, say you do not have that detail."
    )

    user_prompt = (
        f"Question: {query}\n\n"
        f"### Neo4j Knowledge Graph Facts\n{kg_context}\n\n"
        f"### Vector Document Context\n{vector_context}\n\n"
        f"Provide a helpful, well-structured answer:"
    )

    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0.2)
    response = llm.invoke(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
    )
    return response.content


# ---------------- UI Layout ----------------
st.title("🌾 Tamil Nadu Paddy Schemes — Hybrid RAG Chatbot")
st.caption("Powered by TNAU Agritech Portal data using FAISS Vector RAG + Neo4j AuraDB")

vectorstore = load_vector_store()
driver = get_neo4j_driver()

if vectorstore is None:
    st.error("FAISS index not found! Run `python scrape_schemes.py` and `python build_hybrid_index.py` first.")
    st.stop()

with st.sidebar:
    st.header("Hybrid RAG Controls")
    use_vector = st.toggle("Enable Vector Retrieval (FAISS)", value=True)
    use_kg = st.toggle("Enable Knowledge Graph (Neo4j AuraDB)", value=True)
    top_k = st.slider("Vector Top-K Chunks", min_value=1, max_value=8, value=4)
    show_sources = st.toggle("Show Retrieved Sources & KG Triplets", value=True)

    st.divider()
    node_count, rel_count = get_graph_stats(driver)
    st.metric("Neo4j Nodes (:TNAgri)", node_count)
    st.metric("Neo4j Relationships", rel_count)

    if st.button("Clear Chat History"):
        st.session_state.messages = []
        st.rerun()

if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg["role"] == "assistant" and show_sources and msg.get("debug"):
            with st.expander("Inspect Hybrid Retrieval Evidence"):
                st.markdown("**Neo4j Knowledge Graph Facts Used:**")
                if msg["debug"]["kg_facts"]:
                    render_kg_graph(msg["debug"]["kg_facts"])
                    for fact in msg["debug"]["kg_facts"]:
                        st.code(fact, language="text")
                else:
                    st.write("_None_")

                st.markdown("**Vector Chunks Retrieved:**")
                if msg["debug"]["chunks"]:
                    for c in msg["debug"]["chunks"]:
                        st.markdown(f"> **Chunk {c['id']}:** {c['preview']}...")
                else:
                    st.write("_None_")

query = st.chat_input("Ask about paddy schemes, subsidies, eligibility, or officers...")

if query:
    st.session_state.messages.append({"role": "user", "content": query})
    with st.chat_message("user"):
        st.markdown(query)

    active_sources = []
    if use_vector:
        active_sources.append("FAISS")
    if use_kg:
        active_sources.append("Neo4j AuraDB")

    spinner_text = (
        f"Retrieving from {' + '.join(active_sources)}..."
        if active_sources
        else "Generating response (retrieval disabled)..."
    )

    with st.chat_message("assistant"):
        with st.spinner(spinner_text):
            vector_docs = vectorstore.similarity_search(query, k=top_k) if use_vector else []
            kg_facts = retrieve_kg_facts_neo4j(driver, query) if use_kg else []
            answer = generate_answer(query, vector_docs, kg_facts)

        st.markdown(answer)

        debug_info = {
            "kg_facts": kg_facts,
            "chunks": [
                {"id": d.metadata.get("chunk_id"), "preview": d.page_content[:260].replace("\n", " ")}
                for d in vector_docs
            ],
        }

        if show_sources:
            with st.expander("Inspect Hybrid Retrieval Evidence"):
                st.markdown("**Neo4j Knowledge Graph Facts Used:**")
                if kg_facts:
                    render_kg_graph(kg_facts)
                    for fact in kg_facts:
                        st.code(fact, language="text")
                else:
                    st.write("_None_")

                st.markdown("**Vector Chunks Retrieved:**")
                if debug_info["chunks"]:
                    for c in debug_info["chunks"]:
                        st.markdown(f"> **Chunk {c['id']}:** {c['preview']}...")
                else:
                    st.write("_None_")

    st.session_state.messages.append(
        {"role": "assistant", "content": answer, "debug": debug_info}
    )
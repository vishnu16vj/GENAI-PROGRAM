import os
import re
from typing import List
from dotenv import load_dotenv
from neo4j import GraphDatabase
from pydantic import BaseModel, Field

from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document

load_dotenv()

MD_PATH = os.path.join("data", "tn_paddy_schemes.md")
FAISS_DIR = os.path.join("storage", "faiss_index")

NEO4J_URI = os.getenv("NEO4J_URI")
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD")


class Triplet(BaseModel):
    subject: str = Field(description="Entity name, e.g., scheme name like 'Seed Village Scheme'")
    subject_type: str = Field(description="Category: Scheme, Official, District, Subsidy, Eligibility, Component")
    relation: str = Field(description="UPPER_SNAKE_CASE relation e.g., PROVIDES_SUBSIDY, HAS_ELIGIBILITY, IMPLEMENTED_BY, OPERATES_IN")
    object: str = Field(description="Target entity or value e.g., 'Rs. 2 per kg of certified seed'")
    object_type: str = Field(description="Category: Scheme, Official, District, Subsidy, Eligibility, Component")


class GraphExtraction(BaseModel):
    triplets: List[Triplet]


def sanitize_cypher_label(label: str, default: str = "Entity") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", label.strip())
    return cleaned if cleaned and cleaned[0].isalpha() else default


def push_triplets_to_neo4j(triplets: List[dict]):
    if not (NEO4J_URI and NEO4J_PASSWORD):
        raise ValueError("Missing NEO4J_URI or NEO4J_PASSWORD in .env")

    driver = GraphDatabase.driver(NEO4J_URI, auth=(NEO4J_USERNAME, NEO4J_PASSWORD))
    with driver.session() as session:
        # Uncomment below if rebuilding from scratch and you want to clear old TNAgri nodes
        # session.run("MATCH (n:TNAgri) DETACH DELETE n")

        for t in triplets:
            subj_label = sanitize_cypher_label(t["subject_type"], "Entity")
            obj_label = sanitize_cypher_label(t["object_type"], "Entity")
            rel_type = sanitize_cypher_label(t["relation"].upper(), "RELATED_TO")

            query = f"""
            MERGE (s:TNAgri:{subj_label} {{name: $subj}})
            MERGE (o:TNAgri:{obj_label} {{name: $obj}})
            MERGE (s)-[:{rel_type}]->(o)
            """
            session.run(query, subj=t["subject"].strip(), obj=t["object"].strip())

    driver.close()


def build_indices():
    os.makedirs("storage", exist_ok=True)

    with open(MD_PATH, "r", encoding="utf-8") as f:
        raw_text = f.read()

    # 1. Chunking & FAISS Vector Store
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        separators=["\n## ", "\n### ", "\n\n", "\n", " "],
    )
    chunks = splitter.split_text(raw_text)
    docs = [
        Document(page_content=chunk, metadata={"source": MD_PATH, "chunk_id": i})
        for i, chunk in enumerate(chunks)
    ]

    print(f"Created {len(docs)} chunks. Building FAISS index...")
    embeddings = OpenAIEmbeddings(model="text-embedding-3-small")
    vectorstore = FAISS.from_documents(docs, embeddings)
    vectorstore.save_local(FAISS_DIR)
    print(f"Saved FAISS index to {FAISS_DIR}")

    # 2. Knowledge Graph Extraction
    print("Extracting Knowledge Graph entities & relationships...")
    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
    structured_llm = llm.with_structured_output(GraphExtraction)

    kg_splitter = RecursiveCharacterTextSplitter(chunk_size=3000, chunk_overlap=200)
    kg_chunks = kg_splitter.split_text(raw_text)

    all_triplets = []
    prompt_prefix = (
        "Extract key Knowledge Graph triplets about Tamil Nadu paddy agricultural schemes "
        "from the text below. Focus on: Scheme names, Subsidies/Incentives (with exact Rs/%), "
        "Eligibility criteria (SC/ST/SF/MF/women quotas, land limits), Implementing Officials "
        "(AAO, ADA, JDA, etc.), and Districts of operation.\n\nText:\n"
    )

    for idx, chunk in enumerate(kg_chunks, start=1):
        try:
            result = structured_llm.invoke(prompt_prefix + chunk)
            for t in result.triplets:
                all_triplets.append(t.model_dump())
            print(f"  Chunk {idx}/{len(kg_chunks)}: extracted {len(result.triplets)} triplets.")
        except Exception as e:
            print(f"  Chunk {idx} skipped due to error: {e}")

    seen = set()
    unique_triplets = []
    for t in all_triplets:
        key = (t["subject"].lower(), t["relation"].lower(), t["object"].lower())
        if key not in seen:
            seen.add(key)
            unique_triplets.append(t)

    print(f"Pushing {len(unique_triplets)} unique triplets to Neo4j AuraDB...")
    push_triplets_to_neo4j(unique_triplets)
    print("Done! Knowledge Graph is live in Neo4j AuraDB.")


if __name__ == "__main__":
    build_indices()

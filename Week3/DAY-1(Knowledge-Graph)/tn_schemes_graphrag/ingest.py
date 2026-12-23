import os
import certifi
from dotenv import load_dotenv
from langchain_community.document_loaders import WebBaseLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_openai import ChatOpenAI
from langchain_neo4j import Neo4jGraph, LLMGraphTransformer

# Ensure SSL certificates resolve properly on Windows
os.environ["SSL_CERT_FILE"] = certifi.where()

# Load credentials from .env
load_dotenv()

# Initialize LLM (gpt-6-luna does not support custom temperature; use higher max_tokens for reasoning)
llm = ChatOpenAI(
    model="gpt-6-luna",
    api_key=os.environ["OPENAI_API_KEY"],
    max_tokens=4000,
)

# Initialize Neo4j AuraDB connection
graph = Neo4jGraph(
    url=os.environ["NEO4J_URI"],
    username=os.environ["NEO4J_USERNAME"],
    password=os.environ["NEO4J_PASSWORD"],
    database=os.environ.get("NEO4J_DATABASE", "neo4j"),
)


def run_ingestion(url: str = "https://www.tn.gov.in/scheme_list.php?dep_id=Mg=="):
    # ---------------------------------------------------------
    # 1. DOCUMENT LOADER
    # ---------------------------------------------------------
    print(f"Loading documents from {url} ...")
    loader = WebBaseLoader(url)
    raw_documents = loader.load()

    if not raw_documents:
        print("No documents loaded. Please check the URL or network connection.")
        return

    print(f"Loaded {len(raw_documents)} document(s). Sample content:")
    print(raw_documents[0].page_content[:500])

    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=150,
    )
    documents = text_splitter.split_documents(raw_documents)
    print(f"Split into {len(documents)} chunks.")

    # ---------------------------------------------------------
    # 2. ENTITY EXTRACTION & 3. RELATIONSHIP MAPPING
    # ---------------------------------------------------------
    llm_transformer = LLMGraphTransformer(
        llm=llm,
        allowed_nodes=[
            "Scheme",
            "Department",
            "Beneficiary",
            "EligibilityCriteria",
            "Benefit",
            "DocumentRequired",
            "ApplicationProcess",
        ],
        allowed_relationships=[
            "MANAGED_BY",
            "TARGETS",
            "HAS_ELIGIBILITY",
            "PROVIDES_BENEFIT",
            "REQUIRES_DOCUMENT",
            "APPLY_VIA",
        ],
        strict_mode=False,
    )

    print("Extracting entities and mapping relationships...")
    graph_documents = llm_transformer.convert_to_graph_documents(documents)

    # ---------------------------------------------------------
    # 4. GRAPH STORAGE (Neo4j AuraDB)
    # ---------------------------------------------------------
    print("Storing graph documents in Neo4j AuraDB...")
    graph.add_graph_documents(
        graph_documents,
        baseEntityLabel=True,
        include_source=True,
    )
    graph.refresh_schema()
    print("Graph successfully stored! Current schema:")
    print(graph.schema)


if __name__ == "__main__":
    run_ingestion()

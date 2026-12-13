"""LangGraph workflow for ingesting API docs, answering questions, and exporting files."""

import os
from typing import Literal

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import create_react_agent

from api_document_agent.conversion import download_document
from api_document_agent.loaders import load_local_folder, load_s3_documents
from api_document_agent.models import AgentState
from api_document_agent.parsing import parse_source
from api_document_agent.tools import rag_query_tool
from api_document_agent.vector_store import build_vector_store


SYSTEM_PROMPT = """You answer questions about API documentation using retrieved passages.
Call rag_query_tool before answering. Base claims on the returned passages, cite the
source filename when possible, and say when the documents do not contain the answer.
Do not invent endpoints, parameters, authentication details, or response behavior.
When the user asks for API code examples, provide labeled examples in cURL, Python,
JavaScript, React JS, C#, Java, and PHP. Write React examples in JavaScript with JSX
(not TypeScript or TSX), using fetch without undeclared dependencies. Use only
endpoints and request/response details supported by retrieved passages. Use
placeholders for undocumented hosts or credentials, and say when the available
documentation is insufficient."""


def _require_api_key() -> None:
    """Fail early with a clear message when an API-backed operation is requested."""
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError(
            "OPENAI_API_KEY is missing. Copy .env.example to .env and add your API key."
        )


def _load_documents(state: AgentState) -> AgentState:
    """Read source files from the configured local directory or S3 prefix."""
    if state.get("source_type") == "s3":
        sources = load_s3_documents(state["bucket"], state.get("prefix", ""))
    elif state.get("source_type") == "local":
        sources = load_local_folder(state["folder"])
    else:
        raise ValueError("Ingestion source_type must be 'local' or 's3'.")
    return {"sources": sources}


def _parse_documents(state: AgentState) -> AgentState:
    """Extract searchable text from each original source file."""
    return {"documents": [parse_source(source) for source in state["sources"]]}


def _embed_documents(state: AgentState) -> AgentState:
    """Chunk documents, build embeddings, and save the FAISS vector index."""
    _require_api_key()
    _, chunk_count = build_vector_store(state["documents"])
    return {"chunks": chunk_count}


def _query_agent(state: AgentState) -> AgentState:
    """Run a ReAct agent that retrieves relevant API docs before responding."""
    _require_api_key()
    model = ChatOpenAI(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        temperature=0,
    )
    agent = create_react_agent(model, [rag_query_tool], prompt=SYSTEM_PROMPT)
    result = agent.invoke({"messages": [("user", state["question"])]})
    return {"answer": result["messages"][-1].content}


def _download_document(state: AgentState) -> AgentState:
    """Download a local or S3 document and optionally convert its format."""
    output = download_document(
        source=state["input_source"],
        destination=state["output_path"],
        output_format=state.get("output_format", "original"),
    )
    return {"output_path": output}


def _route_request(state: AgentState) -> Literal["ingest", "query", "download"]:
    """Select the workflow branch for an incoming request."""
    operation = state.get("operation")
    if operation not in {"ingest", "query", "download"}:
        raise ValueError("operation must be one of: ingest, query, download.")
    return operation


def build_graph():
    """Create and compile the API documentation workflow graph."""
    load_dotenv()
    workflow = StateGraph(AgentState)
    workflow.add_node("load_documents", _load_documents)
    workflow.add_node("parse_documents", _parse_documents)
    workflow.add_node("embed_documents", _embed_documents)
    workflow.add_node("query_agent", _query_agent)
    workflow.add_node("download_document", _download_document)

    workflow.add_conditional_edges(
        START,
        _route_request,
        {
            "ingest": "load_documents",
            "query": "query_agent",
            "download": "download_document",
        },
    )
    workflow.add_edge("load_documents", "parse_documents")
    workflow.add_edge("parse_documents", "embed_documents")
    workflow.add_edge("embed_documents", END)
    workflow.add_edge("query_agent", END)
    workflow.add_edge("download_document", END)
    return workflow.compile()

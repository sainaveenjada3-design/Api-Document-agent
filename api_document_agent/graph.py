"""LangGraph workflow for ingesting API docs, answering questions, and exporting files."""

from typing import Literal

from dotenv import load_dotenv
from langgraph.graph import END, START, StateGraph

from api_document_agent.conversion import download_document
from api_document_agent.loaders import load_local_folder, load_s3_documents
from api_document_agent.llm import create_chat_model, require_api_key
from api_document_agent.models import AgentState
from api_document_agent.parsing import parse_source
from api_document_agent.tools import rag_query_tool
from api_document_agent.vector_store import build_vector_store


SYSTEM_PROMPT = """You answer questions about API documentation using the retrieved
passages provided with the question. Base claims on those passages, cite the source
filename when possible, and say when the documents do not contain the answer. Do not
invent endpoints, parameters, authentication details, or response behavior. Respond
conversationally and concisely, answer only what the user asked, and avoid unrelated
endpoint lists. Use Markdown for readability: headings and bullets when useful, bold
for key takeaways, inline code for endpoint paths and parameters, and fenced blocks
for code. When the user asks for API code examples, provide labeled examples in cURL,
Python, JavaScript, React JS, C#, Java, and PHP. Write React examples in JavaScript
with JSX (not TypeScript or TSX), using fetch without undeclared dependencies. Use
only endpoints and request/response details supported by retrieved passages. Use
placeholders for undocumented hosts or credentials, and say when the available
documentation is insufficient."""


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
    require_api_key("Document embedding")
    _, chunk_count = build_vector_store(state["documents"])
    return {"chunks": chunk_count}


def _query_agent(state: AgentState) -> AgentState:
    """Retrieve relevant API docs once, then answer using those passages."""
    question = state["question"].strip()
    normalized = question.lower().strip("!?.")
    if normalized in {
        "hi",
        "hello",
        "hey",
        "hi there",
        "hello there",
        "hey there",
        "good morning",
        "good afternoon",
        "good evening",
    }:
        return {"answer": "Hi! What can I help you find in the API documentation?"}

    require_api_key("Question answering")
    passages = rag_query_tool.invoke({"question": question})
    model = create_chat_model()
    result = model.invoke(
        [
            ("system", SYSTEM_PROMPT),
            (
                "human",
                f"Question: {question}\n\nRetrieved passages:\n{passages}",
            ),
        ]
    )
    return {"answer": result.content}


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

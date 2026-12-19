"""LangChain tools used by the API document agent."""

from langchain_core.tools import tool

from api_document_agent.vector_store import retrieve_context


@tool
def rag_query_tool(question: str) -> str:
    """Retrieve relevant API documentation passages for a user question."""
    return retrieve_context(question)

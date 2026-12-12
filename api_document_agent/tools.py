"""LangChain tools used by the API document agent."""

from langchain_core.tools import tool

from api_document_agent.conversion import convert_local_document, download_document
from api_document_agent.loaders import load_local_folder, load_s3_documents
from api_document_agent.vector_store import retrieve_context


@tool
def local_folder_loader(folder: str) -> str:
    """Load supported API documentation files recursively from a local folder."""
    sources = load_local_folder(folder)
    return f"Loaded {len(sources)} document(s): " + ", ".join(item.name for item in sources)


@tool
def s3_file_loader(bucket: str, prefix: str = "") -> str:
    """Load supported API documentation files from an S3 bucket and prefix."""
    sources = load_s3_documents(bucket, prefix)
    return f"Loaded {len(sources)} document(s): " + ", ".join(item.source for item in sources)


@tool
def document_conversion_tool(
    source_path: str, destination: str, output_format: str
) -> str:
    """Convert a local API document to PDF or DOCX."""
    return convert_local_document(source_path, destination, output_format)


@tool
def rag_query_tool(question: str) -> str:
    """Retrieve relevant API documentation passages for a user question."""
    return retrieve_context(question)


@tool
def file_download_tool(source: str, destination: str, output_format: str = "original") -> str:
    """Download a local or s3:// document, optionally converting it to PDF or DOCX."""
    return download_document(source, destination, output_format)

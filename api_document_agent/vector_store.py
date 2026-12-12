"""FAISS persistence and retrieval-augmented document search."""

import os
from pathlib import Path

from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_openai import OpenAIEmbeddings


VECTOR_STORE_PATH = Path(os.getenv("VECTOR_STORE_PATH", "vector_store"))


def _embeddings() -> OpenAIEmbeddings:
    """Create the configured OpenAI embeddings client."""
    return OpenAIEmbeddings(
        model=os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
    )


def build_vector_store(documents: list[Document]) -> tuple[FAISS, int]:
    """Split documents, embed their chunks, and persist the FAISS index."""
    if not documents:
        raise ValueError("Cannot build a vector store without parsed documents.")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1200,
        chunk_overlap=200,
        add_start_index=True,
    )
    chunks = splitter.split_documents(documents)
    if not chunks:
        raise ValueError("Document parsing produced no text chunks to embed.")

    store = FAISS.from_documents(chunks, _embeddings())
    VECTOR_STORE_PATH.mkdir(parents=True, exist_ok=True)
    store.save_local(str(VECTOR_STORE_PATH))
    return store, len(chunks)


def load_vector_store() -> FAISS:
    """Load the locally generated FAISS index or explain how to create it."""
    index_file = VECTOR_STORE_PATH / "index.faiss"
    if not index_file.is_file():
        raise FileNotFoundError(
            f"Vector index not found at {VECTOR_STORE_PATH}. Run the ingest command first."
        )

    # FAISS stores its docstore as a pickle; only load an index created by this app.
    return FAISS.load_local(
        str(VECTOR_STORE_PATH),
        _embeddings(),
        allow_dangerous_deserialization=True,
    )


def retrieve_context(question: str, limit: int = 5) -> str:
    """Return relevant document passages labeled with their source filenames."""
    if not question.strip():
        raise ValueError("A non-empty question is required.")
    matches = load_vector_store().similarity_search(question, k=limit)
    if not matches:
        return "No matching passages were found in the ingested API documents."

    return "\n\n---\n\n".join(
        f"Source: {document.metadata.get('filename', document.metadata.get('source', 'unknown'))}\n"
        f"{document.page_content}"
        for document in matches
    )

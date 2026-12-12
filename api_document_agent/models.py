"""Shared data types for loaded API documentation."""

from dataclasses import dataclass
from typing import TypedDict

from langchain_core.documents import Document


@dataclass(frozen=True)
class SourceFile:
    """A supported document's bytes and original source identifier."""

    name: str
    source: str
    content: bytes


class AgentState(TypedDict, total=False):
    """State passed between LangGraph workflow nodes."""

    operation: str
    source_type: str
    folder: str
    bucket: str
    prefix: str
    sources: list[SourceFile]
    documents: list[Document]
    chunks: int
    question: str
    answer: str
    input_source: str
    output_path: str
    output_format: str

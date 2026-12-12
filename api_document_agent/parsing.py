"""Extract searchable text from supported API documentation formats."""

import json
from io import BytesIO
from pathlib import Path

import yaml
from docx import Document as DocxDocument
from langchain_core.documents import Document
from pypdf import PdfReader

from api_document_agent.loaders import is_supported_document
from api_document_agent.models import SourceFile


def parse_source(source: SourceFile) -> Document:
    """Extract a LangChain document from one loaded source file."""
    if not is_supported_document(source.name):
        raise ValueError(f"Unsupported document format: {source.name}")

    extension = Path(source.name).suffix.lower()
    if extension == ".pdf":
        reader = PdfReader(BytesIO(source.content))
        text = "\n\n".join(page.extract_text() or "" for page in reader.pages)
    elif extension == ".docx":
        word_document = DocxDocument(BytesIO(source.content))
        paragraphs = [paragraph.text for paragraph in word_document.paragraphs]
        tables = [
            "\n".join("\t".join(cell.text for cell in row.cells) for row in table.rows)
            for table in word_document.tables
        ]
        text = "\n\n".join(part for part in [*paragraphs, *tables] if part.strip())
    else:
        text = source.content.decode("utf-8-sig")
        if extension == ".json":
            text = json.dumps(json.loads(text), ensure_ascii=False, indent=2)
        elif extension in {".yaml", ".yml"}:
            parsed_yaml = yaml.safe_load(text)
            text = yaml.safe_dump(
                parsed_yaml,
                allow_unicode=True,
                sort_keys=False,
                default_flow_style=False,
            )

    text = text.strip()
    if not text:
        raise ValueError(f"No text could be extracted from {source.source}")

    return Document(
        page_content=text,
        metadata={"source": source.source, "filename": source.name},
    )

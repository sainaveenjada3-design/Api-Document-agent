"""Convert supported API document files to PDF or DOCX."""

import os
from pathlib import Path
from xml.sax.saxutils import escape

from docx import Document as DocxDocument
from langchain_openai import ChatOpenAI
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from api_document_agent.loaders import is_supported_document, load_s3_object
from api_document_agent.models import SourceFile
from api_document_agent.parsing import parse_source


SOURCE_CODE_EXTENSIONS = {
    ".bash", ".c", ".cpp", ".cs", ".css", ".go", ".h", ".hpp", ".html",
    ".java", ".js", ".jsx", ".kt", ".kts", ".php", ".ps1", ".py", ".rb",
    ".rs", ".scala", ".sh", ".sql", ".swift", ".ts", ".tsx", ".xml",
}


def _explain_source_code(source: SourceFile) -> str:
    """Use the configured model to turn source code into formal documentation."""
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError(
            "OPENAI_API_KEY is missing. Source-code exports require an API key."
        )

    code = source.content.decode("utf-8-sig", errors="replace")
    model = ChatOpenAI(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        temperature=0,
    )
    response = model.invoke(
        [
            (
                "system",
                "You are an API documentation writer. Create formal, accurate technical "
                "documentation from source code. Do not invent behavior or endpoints. "
                "Organize the result with Markdown headings.",
            ),
            (
                "human",
                f"Document this {Path(source.name).suffix.lower()} source file named "
                f"{source.name}.\n\n"
                "Use these sections: Overview, API Surface, Authentication and "
                "Authorization, Request and Response Data, Validation and Error "
                "Handling, Dependencies and Configuration, Main Workflow, and Usage "
                "Notes. Explain what the code does in clear prose. Include only "
                "confirmed details and add an Important Limitations section when "
                "information is missing.\n\n"
                f"```{Path(source.name).suffix.lower().lstrip('.')}\n"
                f"{code[:50000]}\n```",
            ),
        ]
    )
    content = getattr(response, "content", "")
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("The model did not produce source-code documentation.")
    return f"# {source.name}\n\n{content.strip()}"


def convert_document(
    source: SourceFile, destination: str, output_format: str
) -> str:
    """Write source document contents as a PDF or DOCX and return its path."""
    target_format = output_format.lower().lstrip(".")
    if target_format not in {"pdf", "docx"}:
        raise ValueError("Output format must be 'pdf' or 'docx'.")
    if not is_supported_document(source.name):
        raise ValueError(f"Unsupported document format: {source.name}")

    output = Path(destination).expanduser()
    if output.suffix.lower() != f".{target_format}":
        output = output.with_suffix(f".{target_format}")
    output.parent.mkdir(parents=True, exist_ok=True)

    if Path(source.name).suffix.lower() == f".{target_format}":
        output.write_bytes(source.content)
        return str(output.resolve())

    extension = Path(source.name).suffix.lower()
    text = (
        _explain_source_code(source)
        if extension in SOURCE_CODE_EXTENSIONS
        else parse_source(source).page_content
    )
    if target_format == "docx":
        word_document = DocxDocument()
        for line in text.splitlines():
            if line.startswith("# "):
                word_document.add_heading(line[2:].strip(), level=1)
            elif line.startswith("## "):
                word_document.add_heading(line[3:].strip(), level=2)
            elif line.startswith("### "):
                word_document.add_heading(line[4:].strip(), level=3)
            elif line.strip().startswith("- "):
                word_document.add_paragraph(line.strip()[2:].strip(), style="List Bullet")
            elif line.strip():
                word_document.add_paragraph(line.strip())
        word_document.save(str(output))
    else:
        styles = getSampleStyleSheet()
        story = []
        for line in text.splitlines() or [text]:
            stripped = line.strip()
            if stripped.startswith("# "):
                story.append(Paragraph(escape(stripped[2:].strip()), styles["Heading1"]))
            elif stripped.startswith("## "):
                story.append(Paragraph(escape(stripped[3:].strip()), styles["Heading2"]))
            elif stripped.startswith("### "):
                story.append(Paragraph(escape(stripped[4:].strip()), styles["Heading3"]))
            else:
                story.append(Paragraph(escape(stripped) or " ", styles["BodyText"]))
            story.append(Spacer(1, 4))
        SimpleDocTemplate(str(output), pagesize=letter).build(story)
    return str(output.resolve())


def resolve_source(source: str) -> SourceFile:
    """Read a local document or an s3://bucket/key source."""
    if source.startswith("s3://"):
        bucket_and_key = source[5:].split("/", 1)
        if len(bucket_and_key) != 2 or not all(bucket_and_key):
            raise ValueError("S3 source must use the form s3://bucket/key.")
        return load_s3_object(bucket_and_key[0], bucket_and_key[1])

    path = Path(source).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Source document does not exist: {path}")
    if not is_supported_document(path.name):
        raise ValueError(f"Unsupported document format: {path.suffix or '(none)'}")
    return SourceFile(name=path.name, source=str(path), content=path.read_bytes())


def download_document(source: str, destination: str, output_format: str) -> str:
    """Save a local or S3 document to a local PDF/DOCX output file."""
    loaded = resolve_source(source)
    target_format = output_format.lower().lstrip(".")
    if target_format == "original":
        output = Path(destination).expanduser()
        if output.suffix.lower() != Path(loaded.name).suffix.lower():
            output = output.with_suffix(Path(loaded.name).suffix)
        output.parent.mkdir(parents=True, exist_ok=True)
        copyfile_path = output.resolve()
        copyfile_path.write_bytes(loaded.content)
        return str(copyfile_path)
    return convert_document(loaded, destination, target_format)


def convert_local_document(source_path: str, destination: str, output_format: str) -> str:
    """Convert a local document; exposed separately as a LangChain tool."""
    return convert_document(resolve_source(source_path), destination, output_format)

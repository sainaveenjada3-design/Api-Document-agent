"""Convert supported API document files to PDF or DOCX."""

from pathlib import Path
from xml.sax.saxutils import escape

from docx import Document as DocxDocument
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from api_document_agent.loaders import is_supported_document, load_s3_object
from api_document_agent.models import SourceFile
from api_document_agent.parsing import parse_source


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

    text = parse_source(source).page_content
    if target_format == "docx":
        word_document = DocxDocument()
        for line in text.splitlines():
            word_document.add_paragraph(line)
        word_document.save(str(output))
    else:
        styles = getSampleStyleSheet()
        story = []
        for line in text.splitlines() or [text]:
            story.append(Paragraph(escape(line) or " ", styles["BodyText"]))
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

"""Focused tests for API documentation parsing and export."""

import tempfile
import unittest
from io import BytesIO
from pathlib import Path

from api_document_agent.conversion import convert_document
from api_document_agent.models import SourceFile
from api_document_agent.parsing import parse_source
from docx import Document as DocxDocument
from reportlab.pdfgen import canvas


class ParseSourceTests(unittest.TestCase):
    """Verify text extraction and source metadata for common file types."""

    def test_json_is_pretty_printed_and_source_is_preserved(self) -> None:
        source = SourceFile(
            name="openapi.json",
            source="s3://api-docs/openapi.json",
            content=b'{"openapi":"3.0.0","paths":{"/health":{}}}',
        )

        document = parse_source(source)

        self.assertIn('"openapi": "3.0.0"', document.page_content)
        self.assertIn('"/health"', document.page_content)
        self.assertEqual(document.metadata["source"], "s3://api-docs/openapi.json")

    def test_yaml_and_markdown_text_are_extractable(self) -> None:
        yaml_document = parse_source(
            SourceFile("openapi.yaml", "openapi.yaml", b"paths:\n  /health:\n    get: {}\n")
        )
        markdown_document = parse_source(
            SourceFile("guide.md", "guide.md", b"# Authentication\nUse a bearer token.")
        )

        self.assertIn("/health", yaml_document.page_content)
        self.assertIn("bearer token", markdown_document.page_content)

    def test_source_code_text_is_extractable(self) -> None:
        for name, content in (
            ("client.py", b"def get_health():\n    return '/v1/health'\n"),
            ("Client.cs", b"public string GetHealth() => \"/v1/health\";\n"),
            ("client.ts", b"export const getHealth = () => '/v1/health';\n"),
        ):
            with self.subTest(name=name):
                document = parse_source(
                    SourceFile(name, name, content)
                )
                self.assertIn("/v1/health", document.page_content)

    def test_pdf_and_docx_text_are_extractable(self) -> None:
        pdf_bytes = BytesIO()
        pdf = canvas.Canvas(pdf_bytes)
        pdf.drawString(72, 720, "GET /v1/health")
        pdf.save()

        word_bytes = BytesIO()
        word_document = DocxDocument()
        word_document.add_paragraph("Bearer token authentication")
        word_document.save(word_bytes)

        parsed_pdf = parse_source(SourceFile("api.pdf", "api.pdf", pdf_bytes.getvalue()))
        parsed_docx = parse_source(
            SourceFile("guide.docx", "guide.docx", word_bytes.getvalue())
        )

        self.assertIn("/v1/health", parsed_pdf.page_content)
        self.assertIn("Bearer token", parsed_docx.page_content)

    def test_unsupported_format_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "Unsupported document format"):
            parse_source(SourceFile("image.png", "image.png", b"not a document"))

    def test_markdown_can_be_exported_as_docx(self) -> None:
        source = SourceFile("guide.md", "guide.md", b"# API\nCall /v1/items.")
        with tempfile.TemporaryDirectory() as directory:
            output = convert_document(source, str(Path(directory) / "guide"), "docx")
            self.assertTrue(Path(output).is_file())
            self.assertEqual(Path(output).suffix, ".docx")


if __name__ == "__main__":
    unittest.main()

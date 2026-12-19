"""HTTP API tests that do not require AWS credentials or an LLM API key."""

import io
import unittest
from unittest.mock import MagicMock, patch

import httpx
from docx import Document as DocxDocument
from fastapi import HTTPException
from fastapi.testclient import TestClient
from openai import APIStatusError, AuthenticationError
from reportlab.pdfgen import canvas

from api_document_agent.api import app, _raise_http_error


class ApiTests(unittest.TestCase):
    """Cover health checks and document conversion through the web API."""

    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_health_reports_an_unindexed_workspace(self) -> None:
        response = self.client.get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.json()), {"ok", "indexed"})
        self.assertTrue(response.json()["ok"])

    def test_query_rejects_whitespace_only_questions(self) -> None:
        response = self.client.post("/api/query", json={"question": "   "})

        self.assertEqual(response.status_code, 422)

    def test_s3_ingest_rejects_whitespace_only_bucket_names(self) -> None:
        response = self.client.post(
            "/api/ingest/s3",
            json={"bucket": "   ", "prefix": ""},
        )

        self.assertEqual(response.status_code, 422)

    def test_document_export_rejects_whitespace_only_content(self) -> None:
        response = self.client.post(
            "/api/documents/export",
            json={
                "filename": "api.md",
                "documentation": "   ",
                "output_format": "pdf",
            },
        )

        self.assertEqual(response.status_code, 422)

    def test_upload_conversion_returns_a_pdf(self) -> None:
        pdf = io.BytesIO()
        canvas.Canvas(pdf).save()

        response = self.client.post(
            "/api/documents/convert",
            files={"file": ("sample.pdf", pdf.getvalue(), "application/pdf")},
            data={"output_format": "pdf"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("application/pdf", response.headers["content-type"])
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_upload_conversion_rejects_unsupported_files(self) -> None:
        response = self.client.post(
            "/api/documents/convert",
            files={"file": ("image.png", b"not a supported document", "image/png")},
            data={"output_format": "pdf"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("Unsupported document format", response.json()["detail"])

    @patch("api_document_agent.api.generate_source_documentation")
    def test_generate_documentation_returns_preview(
        self, generate_docs: MagicMock
    ) -> None:
        generate_docs.return_value = "# api.py\n\n## API Surface\nGET /health"

        response = self.client.post(
            "/api/documents/generate",
            files={"file": ("api.py", b"@app.get('/health')", "text/x-python")},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["filename"], "api.py")
        self.assertIn("GET /health", response.json()["documentation"])
        self.assertEqual(generate_docs.call_args.args[0].content, b"@app.get('/health')")

    @patch("api_document_agent.api.generate_source_documentation")
    def test_generate_documentation_combines_multiple_source_files(
        self, generate_docs: MagicMock
    ) -> None:
        generate_docs.side_effect = [
            "# users.py\n\n## Users\nGET /users",
            "# health.py\n\n## Health\nGET /health",
        ]

        response = self.client.post(
            "/api/documents/generate",
            files=[
                ("files", ("users.py", b"users source", "text/x-python")),
                ("files", ("health.py", b"health source", "text/x-python")),
            ],
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["filename"], "api-documentation.md")
        documentation = response.json()["documentation"]
        self.assertIn("## users.py", documentation)
        self.assertIn("## health.py", documentation)
        self.assertIn("GET /users", documentation)
        self.assertIn("GET /health", documentation)
        self.assertEqual(generate_docs.call_count, 2)

    def test_generate_documentation_rejects_non_source_files(self) -> None:
        response = self.client.post(
            "/api/documents/generate",
            files={"file": ("guide.md", b"# API", "text/markdown")},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("source-code file", response.json()["detail"])

    def test_generated_document_can_be_downloaded_as_docx(self) -> None:
        response = self.client.post(
            "/api/documents/export",
            json={
                "filename": "api.py",
                "documentation": "# API\n\n## API Surface\nGET /health",
                "output_format": "docx",
            },
        )

        self.assertEqual(response.status_code, 200)
        exported = DocxDocument(io.BytesIO(response.content))
        self.assertIn(
            "GET /health",
            "\n".join(paragraph.text for paragraph in exported.paragraphs),
        )

    def test_authentication_error_returns_safe_configuration_message(self) -> None:
        error = AuthenticationError(
            "Invalid API key details",
            response=httpx.Response(
                401,
                request=httpx.Request("POST", "https://api.openai.com/v1/embeddings"),
            ),
            body={"error": "Invalid API key details"},
        )

        with self.assertRaises(HTTPException) as caught:
            _raise_http_error(error)

        self.assertEqual(caught.exception.status_code, 503)
        self.assertIn("OPENAI_API_KEY", caught.exception.detail)
        self.assertIn("OPENAI_API_BASE", caught.exception.detail)
        self.assertNotIn("Invalid API key details", caught.exception.detail)

    def test_openai_quota_error_returns_actionable_message(self) -> None:
        error = APIStatusError(
            "Credit balance exhausted",
            response=httpx.Response(
                429,
                request=httpx.Request("POST", "https://api.openai.com/v1/embeddings"),
            ),
            body={"error": {"code": "credit_balance_exhausted"}},
        )

        with self.assertRaises(HTTPException) as caught:
            _raise_http_error(error)

        self.assertEqual(caught.exception.status_code, 429)
        self.assertIn("billing, credit balance", caught.exception.detail)
        self.assertNotIn("Credit balance exhausted", caught.exception.detail)

    def test_payment_required_error_returns_credit_guidance(self) -> None:
        error = APIStatusError(
            "More credits required",
            response=httpx.Response(
                402,
                request=httpx.Request(
                    "POST", "https://openrouter.ai/api/v1/chat/completions"
                ),
            ),
            body={"error": {"code": 402}},
        )

        with self.assertRaises(HTTPException) as caught:
            _raise_http_error(error)

        self.assertEqual(caught.exception.status_code, 402)
        self.assertIn("available credit limit", caught.exception.detail)
        self.assertIn("maximum output tokens", caught.exception.detail)


if __name__ == "__main__":
    unittest.main()

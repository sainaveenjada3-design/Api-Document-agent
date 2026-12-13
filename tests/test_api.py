"""HTTP API tests that do not require AWS credentials or an LLM API key."""

import io
import unittest

import httpx
from fastapi.testclient import TestClient
from fastapi import HTTPException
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

    def test_openai_authentication_error_returns_safe_configuration_message(self) -> None:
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
        self.assertIn("Check OPENAI_API_KEY", caught.exception.detail)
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


if __name__ == "__main__":
    unittest.main()

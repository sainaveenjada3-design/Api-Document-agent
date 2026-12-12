"""HTTP API tests that do not require AWS credentials or an LLM API key."""

import io
import unittest

from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from api_document_agent.api import app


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


if __name__ == "__main__":
    unittest.main()

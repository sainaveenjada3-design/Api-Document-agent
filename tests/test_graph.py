"""Tests for LangGraph operation routing without external API calls."""

import tempfile
import unittest
from pathlib import Path

from api_document_agent.graph import _parse_documents, build_graph
from api_document_agent.models import SourceFile


class GraphWorkflowTests(unittest.TestCase):
    """Verify that the compiled graph executes its local download branch."""

    def test_ingestion_indexes_raw_source_code(self) -> None:
        source = SourceFile(
            "api.py", "api.py", b"@app.get('/health')\ndef health(): return {'ok': True}"
        )

        result = _parse_documents({"sources": [source]})

        self.assertIn("@app.get('/health')", result["documents"][0].page_content)
        self.assertEqual(result["documents"][0].metadata["filename"], "api.py")

    def test_download_branch_converts_a_local_document(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "guide.md"
            source.write_text("# API\nUse /v1/health.", encoding="utf-8")

            result = build_graph().invoke(
                {
                    "operation": "download",
                    "input_source": str(source),
                    "output_path": str(root / "guide.docx"),
                    "output_format": "docx",
                }
            )

            self.assertTrue(Path(result["output_path"]).is_file())
            self.assertEqual(Path(result["output_path"]).suffix, ".docx")


if __name__ == "__main__":
    unittest.main()

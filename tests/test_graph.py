"""Tests for LangGraph operation routing without external API calls."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from api_document_agent.graph import _parse_documents, _query_agent, build_graph
from api_document_agent.models import SourceFile


class GraphWorkflowTests(unittest.TestCase):
    """Verify that the compiled graph executes its local download branch."""

    @patch("api_document_agent.graph.create_chat_model")
    @patch("api_document_agent.graph.rag_query_tool")
    def test_greeting_does_not_trigger_document_retrieval(
        self, mock_tool, mock_model
    ) -> None:
        result = _query_agent({"question": "Hi!"})

        self.assertEqual(
            result["answer"],
            "Hi! What can I help you find in the API documentation?",
        )
        mock_tool.invoke.assert_not_called()
        mock_model.assert_not_called()

    def test_ingestion_indexes_raw_source_code(self) -> None:
        source = SourceFile(
            "api.py", "api.py", b"@app.get('/health')\ndef health(): return {'ok': True}"
        )

        result = _parse_documents({"sources": [source]})

        self.assertIn("@app.get('/health')", result["documents"][0].page_content)
        self.assertEqual(result["documents"][0].metadata["filename"], "api.py")

    @patch("api_document_agent.graph.create_chat_model")
    @patch("api_document_agent.graph.rag_query_tool")
    def test_query_retrieves_once_then_answers_from_passages(
        self, mock_tool, mock_model
    ) -> None:
        passages = "Source: api.md\nGET /items"
        mock_tool.invoke.return_value = passages
        mock_model.return_value.invoke.return_value = SimpleNamespace(
            content="The documented endpoint is GET /items."
        )

        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"}):
            result = _query_agent({"question": "What endpoint is documented?"})

        mock_tool.invoke.assert_called_once_with(
            {"question": "What endpoint is documented?"}
        )
        mock_model.return_value.invoke.assert_called_once()
        messages = mock_model.return_value.invoke.call_args.args[0]
        self.assertIn(passages, messages[1][1])
        self.assertEqual(result["answer"], "The documented endpoint is GET /items.")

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

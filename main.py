"""Command-line runner for API Document Agent."""

import argparse
import json
from dotenv import load_dotenv

from api_document_agent.graph import build_graph


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Ingest API documentation, ask questions, and export documents."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    ingest = commands.add_parser("ingest", help="Ingest documents from a local folder or S3.")
    ingest.add_argument("--source", choices=("local", "s3"), default="local")
    ingest.add_argument("--folder", default="data", help="Local folder to ingest.")
    ingest.add_argument("--bucket", help="S3 bucket to ingest.")
    ingest.add_argument("--prefix", default="", help="Optional S3 key prefix.")

    query = commands.add_parser("query", help="Ask a question about ingested API docs.")
    query.add_argument("question", help="Question to answer using the document index.")

    download = commands.add_parser("download", help="Download or convert a document.")
    download.add_argument("--input", required=True, help="Local path or s3://bucket/key.")
    download.add_argument("--output", required=True, help="Destination file path.")
    download.add_argument(
        "--format", choices=("original", "pdf", "docx"), default="original"
    )
    return parser


def main() -> None:
    """Parse CLI arguments and invoke the corresponding LangGraph branch."""
    load_dotenv()
    args = _parser().parse_args()
    graph = build_graph()

    if args.command == "ingest":
        if args.source == "s3" and not args.bucket:
            raise SystemExit("--bucket is required when --source=s3.")
        state = {
            "operation": "ingest",
            "source_type": args.source,
            "folder": args.folder,
            "bucket": args.bucket or "",
            "prefix": args.prefix,
        }
    elif args.command == "query":
        state = {"operation": "query", "question": args.question}
    else:
        state = {
            "operation": "download",
            "input_source": args.input,
            "output_path": args.output,
            "output_format": args.format,
        }

    result = graph.invoke(state)
    if args.command == "ingest":
        print(
            f"Ingested {len(result['documents'])} document(s) "
            f"into {result['chunks']} searchable chunk(s)."
        )
    elif args.command == "query":
        print(result["answer"])
    else:
        print(f"Saved document to: {result['output_path']}")


if __name__ == "__main__":
    main()

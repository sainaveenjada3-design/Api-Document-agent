"""Load supported API documentation from local folders and Amazon S3."""

from pathlib import Path

import boto3

from api_document_agent.models import SourceFile

SOURCE_CODE_EXTENSIONS = frozenset(
    {
        ".bash",
        ".c",
        ".cpp",
        ".cs",
        ".css",
        ".go",
        ".h",
        ".hpp",
        ".html",
        ".java",
        ".js",
        ".jsx",
        ".kt",
        ".kts",
        ".php",
        ".ps1",
        ".py",
        ".rb",
        ".rs",
        ".scala",
        ".sh",
        ".sql",
        ".swift",
        ".ts",
        ".tsx",
        ".xml",
    }
)

SUPPORTED_EXTENSIONS = SOURCE_CODE_EXTENSIONS | {
    ".docx",
    ".json",
    ".md",
    ".markdown",
    ".pdf",
    ".txt",
    ".yaml",
    ".yml",
}


def is_source_code_file(name: str) -> bool:
    """Return whether a supported file contains source code."""
    return Path(name).suffix.lower() in SOURCE_CODE_EXTENSIONS


def is_supported_document(name: str) -> bool:
    """Return whether a filename has a document format understood by the app."""
    return Path(name).suffix.lower() in SUPPORTED_EXTENSIONS


def load_local_folder(folder: str) -> list[SourceFile]:
    """Read supported files recursively from a local folder."""
    root = Path(folder).expanduser().resolve()
    if not root.exists():
        raise FileNotFoundError(f"Local document folder does not exist: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"Local document source is not a folder: {root}")

    files = sorted(path for path in root.rglob("*") if path.is_file() and is_supported_document(path.name))
    if not files:
        raise FileNotFoundError(f"No supported documents found in {root}")

    return [
        SourceFile(name=path.name, source=str(path), content=path.read_bytes())
        for path in files
    ]


def load_s3_documents(bucket: str, prefix: str = "") -> list[SourceFile]:
    """Read supported objects below an S3 prefix using the configured AWS credentials."""
    if not bucket.strip():
        raise ValueError("An S3 bucket name is required.")

    client = boto3.client("s3")
    paginator = client.get_paginator("list_objects_v2")
    sources: list[SourceFile] = []
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for item in page.get("Contents", []):
            key = item["Key"]
            if not is_supported_document(key):
                continue
            response = client.get_object(Bucket=bucket, Key=key)
            sources.append(
                SourceFile(
                    name=Path(key).name,
                    source=f"s3://{bucket}/{key}",
                    content=response["Body"].read(),
                )
            )

    if not sources:
        raise FileNotFoundError(
            f"No supported documents found in s3://{bucket}/{prefix}"
        )
    return sources


def load_s3_object(bucket: str, key: str) -> SourceFile:
    """Download one S3 object for the document-download workflow."""
    if not is_supported_document(key):
        raise ValueError(f"Unsupported document format: {Path(key).suffix or '(none)'}")
    response = boto3.client("s3").get_object(Bucket=bucket, Key=key)
    return SourceFile(
        name=Path(key).name,
        source=f"s3://{bucket}/{key}",
        content=response["Body"].read(),
    )

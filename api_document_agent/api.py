"""HTTP API used by the React frontend."""

import shutil
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from openai import APIStatusError, AuthenticationError
from starlette.background import BackgroundTask
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StringConstraints

from api_document_agent.conversion import (
    convert_document,
    export_documentation,
    generate_source_documentation,
)
from api_document_agent.graph import build_graph
from api_document_agent.loaders import is_source_code_file, is_supported_document
from api_document_agent.models import SourceFile
from api_document_agent.vector_store import VECTOR_STORE_PATH


import os

load_dotenv()

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_UPLOAD_FILES = 20

ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]

app = FastAPI(title="API Document Agent", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
class S3IngestRequest(BaseModel):
    """S3 bucket and optional prefix to ingest."""

    bucket: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
    ]
    prefix: str = Field(default="", max_length=1024)


class QueryRequest(BaseModel):
    """User question sent to the RAG agent."""

    question: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)
    ]


class DocumentationExportRequest(BaseModel):
    """Generated documentation to export as a downloadable file."""

    filename: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
    ]
    documentation: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=200000
        ),
    ]
    output_format: Literal["pdf", "docx"]


@lru_cache(maxsize=1)
def _graph():
    """Reuse the compiled workflow between HTTP requests."""
    return build_graph()


def _raise_http_error(error: Exception) -> None:
    """Translate expected workflow and input errors into useful HTTP responses."""
    if isinstance(error, AuthenticationError):
        raise HTTPException(
            status_code=503,
            detail=(
                "The configured model provider rejected the API key. Check that "
                "OPENAI_API_KEY is valid for OPENAI_API_BASE in .env, then restart "
                "the backend."
            ),
        ) from error
    if isinstance(error, APIStatusError) and error.status_code == 402:
        raise HTTPException(
            status_code=402,
            detail=(
                "The model provider could not fulfill the request within the "
                "available credit limit. Add provider credits or reduce the "
                "maximum output tokens."
            ),
        ) from error
    if isinstance(error, APIStatusError) and error.status_code == 429:
        raise HTTPException(
            status_code=429,
            detail=(
                "The configured model provider reports a quota or rate limit. "
                "Check its billing, credit balance, and usage limits."
            ),
        ) from error
    if isinstance(error, (ValueError, FileNotFoundError, NotADirectoryError)):
        raise HTTPException(status_code=400, detail=str(error)) from error
    if isinstance(error, RuntimeError):
        raise HTTPException(status_code=503, detail=str(error)) from error
    raise error


async def _read_upload(upload: UploadFile) -> bytes:
    """Read one supported document while enforcing the per-file size limit."""
    filename = Path(upload.filename or "").name
    if not filename or not is_supported_document(filename):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported document format: {filename or '(missing filename)'}",
        )

    content = await upload.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"{filename} exceeds the 20 MB upload limit.",
        )
    if not content:
        raise HTTPException(status_code=400, detail=f"{filename} is empty.")
    return content


@app.get("/api/health")
def health() -> dict[str, bool]:
    """Report whether a FAISS index is ready for questions."""
    return {"ok": True, "indexed": (VECTOR_STORE_PATH / "index.faiss").is_file()}


@app.post("/api/ingest/upload")
async def ingest_uploads(
    files: Annotated[list[UploadFile], File(description="API documentation files")],
) -> dict[str, int]:
    """Temporarily store browser uploads and ingest them using the LangGraph workflow."""
    if not files:
        raise HTTPException(status_code=400, detail="Choose at least one document.")
    if len(files) > MAX_UPLOAD_FILES:
        raise HTTPException(
            status_code=413,
            detail=f"Upload no more than {MAX_UPLOAD_FILES} documents at a time.",
        )

    try:
        with tempfile.TemporaryDirectory(prefix="api-agent-ingest-") as directory:
            for upload in files:
                content = await _read_upload(upload)
                filename = Path(upload.filename or "document").name
                destination = Path(directory) / filename
                duplicate = 2
                while destination.exists():
                    destination = Path(directory) / (
                        f"{Path(filename).stem}_{duplicate}{Path(filename).suffix}"
                    )
                    duplicate += 1
                destination.write_bytes(content)

            result = _graph().invoke(
                {
                    "operation": "ingest",
                    "source_type": "local",
                    "folder": directory,
                }
            )
        return {"documents": len(result["documents"]), "chunks": result["chunks"]}
    except HTTPException:
        raise
    except Exception as error:
        _raise_http_error(error)
        raise AssertionError("unreachable")
    finally:
        for upload in files:
            await upload.close()


@app.post("/api/ingest/s3")
def ingest_s3(request: S3IngestRequest) -> dict[str, int]:
    """Ingest an S3 bucket prefix using the configured AWS credentials."""
    try:
        result = _graph().invoke(
            {
                "operation": "ingest",
                "source_type": "s3",
                "bucket": request.bucket,
                "prefix": request.prefix,
            }
        )
        return {"documents": len(result["documents"]), "chunks": result["chunks"]}
    except Exception as error:
        _raise_http_error(error)
        raise AssertionError("unreachable")


@app.post("/api/query")
def query_documents(request: QueryRequest) -> dict[str, str]:
    """Ask the LangGraph RAG agent about the indexed API documentation."""
    try:
        result = _graph().invoke(
            {"operation": "query", "question": request.question.strip()}
        )
        return {"answer": result["answer"]}
    except Exception as error:
        _raise_http_error(error)
        raise AssertionError("unreachable")


@app.post("/api/documents/generate")
async def generate_documentation(
    files: Annotated[list[UploadFile] | None, File()] = None,
    file: Annotated[UploadFile | None, File()] = None,
) -> dict[str, str]:
    """Generate one documentation preview from one or more uploaded source files."""
    uploads = list(files or [])
    if file is not None:
        uploads.append(file)

    try:
        if not uploads:
            raise HTTPException(
                status_code=400,
                detail="Choose at least one supported source-code file.",
            )
        if len(uploads) > MAX_UPLOAD_FILES:
            raise HTTPException(
                status_code=413,
                detail=f"Choose no more than {MAX_UPLOAD_FILES} source-code files.",
            )

        sources = []
        for upload in uploads:
            filename = Path(upload.filename or "").name
            if not is_source_code_file(filename):
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"{filename or '(missing filename)'} is not a supported "
                        "source-code file."
                    ),
                )
            content = await _read_upload(upload)
            sources.append(SourceFile(name=filename, source=filename, content=content))

        generated_sections = [
            generate_source_documentation(source) for source in sources
        ]
        if len(sources) == 1:
            filename = sources[0].name
            documentation = generated_sections[0]
        else:
            filename = "api-documentation.md"
            sections = []
            for source, generated in zip(sources, generated_sections):
                prefix = f"# {source.name}\n\n"
                body = generated[len(prefix):] if generated.startswith(prefix) else generated
                sections.append(f"## {source.name}\n\n{body.strip()}")
            documentation = "# API Documentation\n\n" + "\n\n---\n\n".join(sections)
        return {"filename": filename, "documentation": documentation}
    except HTTPException:
        raise
    except Exception as error:
        _raise_http_error(error)
        raise AssertionError("unreachable")
    finally:
        for upload in uploads:
            await upload.close()


@app.post("/api/documents/export")
def export_generated_document(
    request: DocumentationExportRequest,
) -> FileResponse:
    """Export a generated documentation preview as PDF or DOCX."""
    temporary_directory = tempfile.mkdtemp(prefix="api-agent-export-")
    try:
        filename = Path(request.filename).name
        output_path = export_documentation(
            request.documentation,
            str(Path(temporary_directory) / Path(filename).stem),
            request.output_format,
        )
        return FileResponse(
            path=output_path,
            filename=f"{Path(filename).stem}.{request.output_format}",
            media_type={
                "pdf": "application/pdf",
                "docx": (
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document"
                ),
            }[request.output_format],
            background=BackgroundTask(
                shutil.rmtree, temporary_directory, ignore_errors=True
            ),
        )
    except HTTPException:
        shutil.rmtree(temporary_directory, ignore_errors=True)
        raise
    except Exception as error:
        shutil.rmtree(temporary_directory, ignore_errors=True)
        _raise_http_error(error)
        raise AssertionError("unreachable")


@app.post("/api/documents/convert")
async def convert_upload(
    file: Annotated[UploadFile, File()],
    output_format: Annotated[
        Literal["original", "pdf", "docx"], Form()
    ] = "original",
) -> FileResponse:
    """Return an uploaded document as-is or converted to PDF/DOCX."""
    temporary_directory = tempfile.mkdtemp(prefix="api-agent-download-")
    try:
        content = await _read_upload(file)
        filename = Path(file.filename or "document").name
        source = SourceFile(name=filename, source=filename, content=content)
        if output_format == "original":
            output_path = Path(temporary_directory) / filename
            output_path.write_bytes(content)
        else:
            output_path = Path(
                convert_document(
                    source,
                    str(Path(temporary_directory) / Path(filename).stem),
                    output_format,
                )
            )

        return FileResponse(
            path=output_path,
            filename=output_path.name,
            media_type={
                ".pdf": "application/pdf",
                ".docx": (
                    "application/vnd.openxmlformats-officedocument."
                    "wordprocessingml.document"
                ),
            }.get(output_path.suffix.lower(), "application/octet-stream"),
            background=BackgroundTask(
                shutil.rmtree, temporary_directory, ignore_errors=True
            ),
        )
    except HTTPException:
        shutil.rmtree(temporary_directory, ignore_errors=True)
        raise
    except Exception as error:
        shutil.rmtree(temporary_directory, ignore_errors=True)
        _raise_http_error(error)
        raise AssertionError("unreachable")
    finally:
        await file.close()

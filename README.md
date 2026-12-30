# API Document Agent

API Document Agent analyzes uploaded API source code into formal documentation,
indexes API references for retrieval-augmented question answering (RAG), generates
code examples, and exports documentation as PDF or DOCX. It includes a React web
interface, a FastAPI backend, a command-line runner, LangChain integrations, and a
LangGraph workflow.

This guide covers setup, how each component works, how to run it, configuration,
API routes, file formats, tests, and current limitations.
For a detailed startup-to-response walkthrough, see
[README_CODE_FLOW.md](./README_CODE_FLOW.md).

## 1. What the application does

The application supports these user workflows:

1. **Build the API knowledge base:** upload source files through the browser or
   ingest them from a local folder or S3. The original source and reference files
   are indexed as the source of truth; uploaded files are not replaced.
2. **Ask questions:** retrieve relevant passages using FAISS and answer questions
   grounded in those passages.
3. **Generate examples:** request examples in cURL, Python, JavaScript, React JS,
   C#, Java, and PHP. React examples use JavaScript with JSX (not TypeScript/TSX)
   and `fetch`. Examples use documented API details and placeholders where
   configuration is unknown.
4. **Generate and download documentation:** select one or more uploaded
   source-code files to create a combined explanation preview, then download it as
   PDF or DOCX. This does not alter the original files or replace the RAG
   knowledge source.

Supported input file extensions:

| Format | Extensions | Text extraction |
| --- | --- | --- |
| PDF | `.pdf` | Extracts selectable page text |
| Microsoft Word | `.docx` | Extracts paragraphs and table text |
| Markdown | `.md`, `.markdown` | Reads UTF-8 text |
| JSON | `.json` | Parses and pretty-prints JSON |
| YAML | `.yaml`, `.yml` | Parses and formats YAML |
| Plain text | `.txt` | Reads UTF-8 text |
| Source code | `.py`, `.cs`, `.ts`, `.tsx`, `.js`, `.jsx`, `.java`, `.go`, `.rs`, `.php`, `.rb`, `.c`, `.cpp`, `.h`, `.hpp`, `.swift`, `.kt`, `.kts`, `.scala`, `.sh`, `.bash`, `.ps1`, `.sql`, `.html`, `.css`, `.xml` | Reads UTF-8 source code for the knowledge base |

OpenAPI files are supported when saved as JSON or YAML. They are treated as
reference text: the application does not validate the OpenAPI schema or execute
API requests. Source-code analysis is performed by an LLM; the application does
not execute or dynamically probe uploaded code.

## 2. How the pieces fit together

```text
Browser (React + Vite) -----------------------------+
  upload files / select S3 / ask / export            |
                                                     v
CLI (main.py) ---> LangGraph workflow <--- FastAPI (api_document_agent.api)
                         |
          +--------------+-----------------+
          |                                |
   Local folder or S3                 RAG answer flow
          |                                |
   Parse document text             RAG retrieval tool
          |                                |
   Split into overlapping chunks           |
          |                                |
   OpenAI embeddings <-----> FAISS index <-+
          |
     Persisted on disk
```

The browser does not call OpenAI directly. The FastAPI backend reads the API key
from its process environment or the root `.env` file and makes model and
embedding requests on the server side.

## 3. Technology overview

- **React and JavaScript:** the browser interface in `frontend/`.
- **Vite:** frontend development server and production bundler.
- **FastAPI and Uvicorn:** HTTP API that connects the browser to the Python
  application.
- **LangGraph:** routes ingest, question, and download operations through graph
  nodes.
- **LangChain:** document representation, text splitting, embeddings, vector
  store integration, and the RAG retrieval tool.
- **Deterministic RAG query flow:** retrieves relevant passages once, then
  sends the question and retrieved context to the configured chat model.
- **OpenAI-compatible provider:** supplies chat completions and text embeddings.
  You provide the API key.
- **FAISS:** local vector similarity index and document store.
- **boto3:** reads documents from Amazon S3 using the usual AWS credential
  chain.
- **pypdf, python-docx, PyYAML, and Python's JSON library:** parse source files.
- **ReportLab and python-docx:** create PDF and DOCX exports.

### Libraries

| Area | Libraries | What they do |
| --- | --- | --- |
| HTTP API and configuration | FastAPI, Uvicorn, Pydantic, python-multipart, python-dotenv | Define and validate HTTP requests, accept file uploads, serve the API, and load `.env` settings |
| Workflow and model clients | LangGraph, LangChain, langchain-openai, OpenAI Python SDK (`openai`) | Route workflow operations, represent documents, split text, and call OpenAI-compatible chat and embedding APIs |
| Retrieval | faiss-cpu, langchain-community | Store document vectors locally and retrieve similar passages |
| Input and export formats | boto3, pypdf, python-docx, PyYAML, ReportLab | Read S3 objects, parse supported documents, and create PDF/DOCX output |
| Frontend | React, React DOM, Vite, `@vitejs/plugin-react`, lucide-react | Build the browser interface, development server, and icons |
| Python standard library | argparse, json, pathlib, tempfile | Provide CLI parsing, JSON handling, paths, and temporary files |

### Core concepts

- **RAG (retrieval-augmented generation):** source documents are parsed, split
  into overlapping chunks, and embedded. FAISS retrieves the five closest
  passages for a question; the chat model answers using those passages.
- **LangGraph workflow:** a `StateGraph` routes ingestion, question-answering,
  and document download to distinct nodes. The query path retrieves once and
  then answers; it is not an autonomous tool-calling loop.
- **Embeddings and vector search:** embeddings represent text as vectors so
  FAISS can find passages relevant to a question.
- **Source-code documentation:** a separate model call analyzes selected code
  files and produces Markdown for preview and PDF/DOCX export. It does not
  replace the source files used by the knowledge base.
- **Validation at boundaries:** Pydantic validates request fields, while the
  API checks uploaded file types, sizes, and counts. Parsers and converters
  validate supported formats and output types.

### Key functions and entry points

These are the main workflow functions, grouped by the file that defines them:

| File | Functions | Purpose |
| --- | --- | --- |
| `main.py` | `_parser()`, `main()` | Define CLI commands and run ingestion, queries, or downloads |
| `api_document_agent/api.py` | `health()`, `ingest_uploads()`, `ingest_s3()`, `query_documents()`, `generate_documentation()`, `export_generated_document()`, `convert_upload()` | Implement the HTTP API endpoints; `_read_upload()` and `_raise_http_error()` validate uploads and map errors |
| `api_document_agent/graph.py` | `build_graph()`, `_route_request()`, `_load_documents()`, `_parse_documents()`, `_embed_documents()`, `_query_agent()`, `_download_document()` | Build and execute the LangGraph workflow |
| `api_document_agent/loaders.py` | `is_supported_document()`, `is_source_code_file()`, `load_local_folder()`, `load_s3_documents()`, `load_s3_object()` | Recognize supported inputs and load local or S3 files |
| `api_document_agent/parsing.py` | `parse_source()` | Extract searchable text from a supported source file |
| `api_document_agent/vector_store.py` | `build_vector_store()`, `load_vector_store()`, `retrieve_context()` | Split and embed documents, persist FAISS, and retrieve relevant passages |
| `api_document_agent/conversion.py` | `generate_source_documentation()`, `convert_document()`, `export_documentation()`, `resolve_source()`, `download_document()` | Generate code documentation and convert, export, or download documents |
| `api_document_agent/llm.py` | `require_api_key()`, `create_chat_model()` | Validate model configuration and create the shared chat client |
| `api_document_agent/tools.py` | `rag_query_tool()` | Expose retrieval as a LangChain tool |
| `frontend/src/api.js` | `getHealth()`, `ingestFiles()`, `ingestS3()`, `askQuestion()`, `generateDocumentation()`, `downloadGeneratedDocumentation()` | Call the backend endpoints from the browser |
| `frontend/src/App.jsx` | `handleIngest()`, `handleAsk()`, `handleGenerateDocumentation()`, `handleDownloadDocumentation()`, `renderMarkdownContent()`, `triggerDownload()` | Handle primary UI actions, render Markdown, and download generated files |

## 4. Requirements

- Python 3.10 or later (the project has been run with Python 3.13).
- Node.js 18 or later and npm (Node 22 is recommended for current Vite releases).
- An OpenAI or OpenAI-compatible provider API key (such as OpenRouter) for
  embeddings, question answering, and generated source-code documentation.
- AWS credentials and permissions only if you use S3.

## 5. Install and configure

Run these commands from the repository root in PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

If `.venv` already exists, activate it and install the requirements instead of
creating it again. If `.env` already exists, do not overwrite it with the copy
command.

Open the root `.env` file and configure your model provider. For OpenRouter,
use your OpenRouter key as `OPENAI_API_KEY` (the application uses LangChain's
OpenAI-compatible client):

```dotenv
OPENAI_API_KEY=your-openrouter-key
OPENAI_API_BASE=https://openrouter.ai/api/v1
OPENAI_MODEL=prime-intellect/intellect-4
OPENAI_EMBEDDING_MODEL=openai/text-embedding-3-small
```

Choose chat and embedding model IDs supported by your provider. This application
makes synchronous chat requests, so do not select a batch-only model. For direct
OpenAI use, omit `OPENAI_API_BASE` and use the model IDs supported by OpenAI.

Do not put a real key in `.env.example`, source code, or a commit. `.env` is
ignored by Git. If a key has been exposed in a shared file or repository, revoke
it with its provider and create a replacement.

### AWS credentials for S3

The backend uses boto3's normal AWS credential chain. For development, an AWS
profile or environment variables can be used. For example, in the same
PowerShell session that starts the backend:

```powershell
$env:AWS_PROFILE = "my-profile"
$env:AWS_DEFAULT_REGION = "us-east-1"
```

Alternatively configure AWS credentials using AWS CLI. In production, prefer
an IAM role instead of long-lived access keys. The identity needs permission to
list the selected bucket and read the selected objects (`s3:ListBucket` and
`s3:GetObject`).

## 6. Run the web application

Install the JavaScript dependencies once:

```powershell
Set-Location .\frontend
npm ci
Set-Location ..
```

Run the backend and frontend in **two separate terminals**, both opened at the
repository root.

### Terminal 1: FastAPI backend

```powershell
.\.venv\Scripts\Activate.ps1
python -m uvicorn api_document_agent.api:app --reload --host 127.0.0.1 --port 8001
```

The API is available at `http://127.0.0.1:8001`. Interactive API documentation
is at `http://127.0.0.1:8001/docs`.

### Terminal 2: React development server

```powershell
Set-Location .\frontend
npm run dev
```

Open the local URL printed by Vite (normally `http://127.0.0.1:5173`). In
development, Vite proxies `/api` requests to the backend at
`http://127.0.0.1:8001`; keep both terminals running while using the app.

### Browser workflow

1. Use **Upload files** to select one or more local documents, or choose **Amazon
   S3** and enter a bucket and optional prefix.
2. Click **Add to knowledge base**. The backend parses and embeds the documents
   and reports the number of documents and searchable chunks.
3. Ask a question in the chat. The answer is generated from the current FAISS
   index. Greetings receive a short response without querying the index.
4. To generate documentation, select one or more uploaded source-code files in
   **Generate & download docs**, click **Generate document**, then download the
   preview as PDF or DOCX.

The browser UI does not provide a separate file-conversion picker. To convert
other supported documents, use the CLI or the `/api/documents/convert` endpoint.

The browser upload endpoint allows up to 20 files per request and 20 MB per file.
S3 ingestion uses credentials configured for the backend, not credentials
entered in the browser.

## 7. Run from the command line

Activate the virtual environment and run commands at the repository root:

```powershell
.\.venv\Scripts\Activate.ps1
```

### Ingest a local folder

Local ingestion walks the folder recursively and reads supported files:

```powershell
python main.py ingest --source local --folder .\data
```

The folder must exist and contain at least one supported document. The CLI
default folder is `data`.

### Ingest from S3

```powershell
python main.py ingest --source s3 --bucket my-api-docs --prefix openapi/
```

The prefix is optional. Only supported file extensions are downloaded and
ingested.

### Ask questions

Ingest first, then query the index:

```powershell
python main.py query "How do I authenticate requests?"
python main.py query "What parameters does GET /v1/users support?"
python main.py query "What errors can POST /v1/orders return?"
```

The same questions can be submitted from the browser chat. If there is no
existing index, the query reports that ingestion must be run first.

### Download or convert a document

The CLI can read a local file or an S3 object using the `s3://bucket/key` form:

```powershell
python main.py download --input .\data\openapi.yaml --output .\downloads\openapi --format pdf
python main.py download --input s3://my-api-docs/openapi/spec.json --output .\downloads\spec.docx --format docx
python main.py download --input .\data\guide.docx --output .\downloads\guide-copy --format original
```

`--format` accepts `original`, `pdf`, or `docx`. When converting, the application
adds or replaces the output extension as appropriate and creates the destination
folder if needed.

## 8. Ingestion and parsing flow

The ingestion branch of the LangGraph workflow runs these nodes in order:

### `load_documents`

- For `source_type="local"`, recursively finds supported files below the
  selected folder.
- For `source_type="s3"`, lists objects under a bucket/prefix and downloads
  supported files.
- Each loaded item contains the filename, original source identifier, and file
  bytes.
- Browser uploads are written to a temporary directory, ingested, and removed
  after the request. The generated index remains on disk.

### `parse_documents`

The parser returns a LangChain `Document` for each input. A document contains
extracted `page_content` and metadata such as its source and filename.

- PDF: extracts text page by page. Image-only/scanned PDFs need OCR, which is not
  included.
- DOCX: extracts paragraphs and table rows/cells.
- JSON/YAML: parses and serializes the data as readable text.
- Markdown/TXT: reads UTF-8 text.
- Source code: reads UTF-8 text and indexes the original code as-is.

Malformed input, unsupported formats, or files with no extractable text produce
an error rather than silently becoming searchable documents.

### Generate documentation

The **Generate document** action analyzes one or more selected source-code files
with the configured LLM and displays a formatted Markdown preview. For multiple
files, it combines the per-file documentation into one document. Users can
download the result as PDF or DOCX. This is separate from ingestion: the raw
uploaded source files remain the RAG knowledge base. Generation analyzes up to
the first 50,000 characters of each source file; longer files are marked as
truncated in the generated document.

### `embed_documents`

1. `RecursiveCharacterTextSplitter` splits each document into chunks up to 1,200
   characters, with 200 characters of overlap. Start-index metadata is kept.
2. The configured OpenAI embedding model turns each chunk into a vector.
3. FAISS stores the vectors alongside the LangChain document contents and
   metadata.
4. The index is saved in `vector_store/` by default.

The vector index is local to this application. Ingestion replaces the index
with the newly selected source set; it is not incremental and does not append to
the previous index. Use the same embedding model when ingesting and querying an
index.

## 9. Question-answering and RAG flow

RAG means **retrieval-augmented generation**: retrieve relevant source passages
first, then ask a language model to form an answer using that context.

The question branch proceeds as follows:

1. The `query_agent` node handles common greetings directly without retrieval.
2. For other questions, it checks that `OPENAI_API_KEY` exists and calls
   `rag_query_tool` once.
3. The retrieval tool embeds the question using the configured embedding model
   and asks FAISS for the five most similar chunks.
4. Retrieved passages are labeled with their source filename and passed,
   together with the current question and system prompt, to the configured chat
   model.
5. The model forms an answer grounded in those passages. The UI displays it in
   the conversation.

The answer depends on the quality and coverage of the ingested documents and
the retrieved passages. Check important API behavior against the cited source.
Only the current question is sent to the model; earlier messages shown in the
browser are not included as conversation context. Chat history is held in the
current browser page and is not a persistent conversation database.

## 10. LangGraph workflow

`api_document_agent/graph.py` constructs a compiled `StateGraph`. Each call
provides an `operation` and the fields needed by that operation. The start
router selects one path:

```text
START
  ├─ operation=ingest   → load_documents → parse_documents → embed_documents → END
  ├─ operation=query    → query_agent → END
  └─ operation=download → download_document → END
```

The graph state is a typed dictionary defined in
`api_document_agent/models.py`. Nodes return updates to the state, such as
loaded sources, parsed documents, chunk counts, answers, or output paths.

The query node is a deterministic retrieve-then-answer flow, not an autonomous
tool-calling agent. `api_document_agent/tools.py` exposes only
`rag_query_tool`; local/S3 loading and file downloading are called directly by
their graph nodes.

## 11. HTTP API reference

The interactive OpenAPI page at `/docs` is the authoritative live schema. Main
routes:

| Method and route | Input | Result |
| --- | --- | --- |
| `GET /api/health` | None | `{"ok": true, "indexed": true/false}` |
| `POST /api/ingest/upload` | Multipart `files` (one or more) | Document and chunk counts |
| `POST /api/ingest/s3` | JSON `{"bucket": "...", "prefix": "..."}` | Document and chunk counts |
| `POST /api/query` | JSON `{"question": "..."}` | `{"answer": "..."}` |
| `POST /api/documents/generate` | Multipart source-code `files` (up to 20; legacy single `file` also accepted) | Combined generated documentation preview |
| `POST /api/documents/export` | JSON `filename`, `documentation`, and `output_format` | Downloadable PDF or DOCX |
| `POST /api/documents/convert` | Multipart `file` and `output_format` | Downloadable file response |

Example question request:

```powershell
curl.exe -X POST http://127.0.0.1:8001/api/query `
  -H "Content-Type: application/json" `
  -d '{"question":"How does authentication work?"}'
```

The web server allows browser requests from the local Vite development origins
`http://localhost:5173` and `http://127.0.0.1:5173`.

## 12. Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `OPENAI_API_KEY` | None | Required for embeddings, question answering, and generated source-code documentation |
| `OPENAI_API_BASE` | Provider default | Optional OpenAI-compatible API base URL (for example, OpenRouter) |
| `OPENAI_MODEL` | `gpt-4o-mini` | Chat model; use the provider's model ID |
| `OPENAI_EMBEDDING_MODEL` | `text-embedding-3-small` | Embedding model for document and query vectors |
| `VECTOR_STORE_PATH` | `vector_store` | Local FAISS persistence directory; set in the backend process environment before startup |
| `AWS_PROFILE` | boto3 default | Optional AWS profile |
| `AWS_DEFAULT_REGION` | AWS/boto3 default | Optional AWS region |
| `VITE_API_BASE_URL` | `http://127.0.0.1:8001` | Optional frontend API base URL; takes precedence over `VITE_API_URL` |
| `VITE_API_URL` | None | Legacy fallback frontend API base URL |

The root `.env.example` shows OpenRouter-compatible settings and optional AWS
variables. Keep actual credentials in `.env` or your machine's credential
manager, never in the example file. Set `VECTOR_STORE_PATH` in the shell that
launches the app so it is present when the Python module initializes.

## 13. Project file map

```text
.
├── api_document_agent/
│   ├── api.py             FastAPI endpoints for the React app
│   ├── conversion.py      Source-code documentation generation and PDF/DOCX export
│   ├── graph.py           LangGraph workflow and deterministic RAG query flow
│   ├── llm.py             Shared chat-model setup and API-key validation
│   ├── loaders.py         Local folder and S3 loaders
│   ├── models.py          SourceFile and graph state types
│   ├── parsing.py         PDF, DOCX, Markdown, JSON, YAML and TXT extraction
│   ├── tools.py           LangChain RAG retrieval tool
│   └── vector_store.py    Chunking, OpenAI embeddings, FAISS persistence/search
├── frontend/
│   ├── src/
│   │   ├── api.js         Browser HTTP client
│   │   ├── App.jsx        Main upload, chat, and export interface
│   │   ├── main.jsx       React entry point
│   │   └── styles.css     Layout and responsive styling
│   ├── package.json       Frontend scripts and dependencies
│   ├── package-lock.json  Reproducible npm dependency versions
│   └── vite.config.js    Vite development server configuration
├── tests/                 Python unit and HTTP API tests
├── .env.example           Safe configuration template
├── main.py                Command-line entry point
└── requirements.txt       Python dependencies
```

Runtime-generated FAISS files are written to `vector_store/` (or the configured
path). The frontend's production build is written to `frontend/dist/`.

## 14. Export and conversion behavior

For conversion, the application extracts document text and writes it as a new
PDF or DOCX. This is a text conversion, not a layout-preserving office/PDF
conversion:

- Images, original page layout, styling, and some rich formatting are not
  preserved.
- DOCX tables are flattened to text for parsing.
- PDF files with no text layer cannot be parsed without OCR.
- If the source already has the requested format, its bytes are copied as-is.

The CLI can download or convert local and S3 documents. The HTTP API also
supports uploading a document for conversion; the browser interface's download
workflow is for generated source-code documentation.

## 15. Security and deployment notes

- This app is designed for local development. The API has no user
  authentication or authorization.
- Keep the backend bound to `127.0.0.1` for local use. Do not expose it directly
  to the internet or a shared network without adding authentication, HTTPS,
  request limits, and appropriate access controls.
- The API key remains on the backend, but prompts and document/source text used
  for embeddings, answers, and documentation generation are sent to the
  configured model provider.
- S3 requests use the backend's AWS identity and permissions.
- FAISS's local docstore uses pickle deserialization. Only load an index created
  and stored by this application in a trusted directory.
- Browser uploads are restricted by file extension and size, but the service is
  not a substitute for malware scanning or a multi-tenant upload service.
- The vector store is shared by this running app; there are no per-user indexes
  or access boundaries.

## 16. Tests and production build

Run the Python tests from the repository root:

```powershell
.\.venv\Scripts\Activate.ps1
python -m unittest discover -s tests -v
```

Build the frontend for production:

```powershell
Set-Location .\frontend
npm ci
npm run build
```

The Python tests cover document parsing, PDF/DOCX conversion and export,
source-documentation generation requests, greeting and retrieve-then-answer
behavior, graph download routing, health checks, and HTTP error handling. Live
model-provider and S3 calls are not required by the test suite.

## 17. Troubleshooting

### `OPENAI_API_KEY is missing`

Create the root `.env` from `.env.example`, add a valid key, then restart the
backend. The key must be available to the backend process.

### The configured model provider rejects the API key

Check that `OPENAI_API_KEY` is a valid, complete key for the provider configured
by `OPENAI_API_BASE`. For OpenRouter, use the key from OpenRouter and
`https://openrouter.ai/api/v1`. Confirm the backend is loading the root `.env`
and restart it after changes. Never share the key in screenshots or messages.

### The model provider returns `402`

Chat requests cap generated output at 4,096 tokens. If the provider still returns
`402`, add credits to the provider account or choose a lower-cost model.

### The browser says it cannot reach the API

Check that the backend is running at `http://127.0.0.1:8001` and that the browser
is using the local Vite origin. Check backend terminal output for Python
exceptions. If using a custom frontend URL, update the API CORS allowed origins
in `api_document_agent/api.py`.

### The index is missing

Ingest at least one valid document first. The default index path is `vector_store`
relative to the backend's current working directory. To use a different
location, set `VECTOR_STORE_PATH` in the backend shell before starting it.

### A PDF produces no text

The current parser extracts selectable text only. Image scans need OCR before
they can be searched.

### An S3 request is denied

Confirm the bucket, prefix, AWS profile/region, and IAM permissions. The backend
needs to list the bucket and read the selected object keys.

### An upload is rejected

Confirm the file uses a supported extension, is not empty, and is at most 20 MB.
The browser upload endpoint accepts no more than 20 files in one request.

### Answers are incomplete or not grounded

Verify that the relevant document was ingested, ask a narrower question, and
check the source passages. Ingestion replaces the existing index, so include
all documents you need in each ingestion run.

## 18. Command reference

Run Python commands from the repository root unless a command explicitly changes
to `frontend`.

### First-time Python setup

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Add your real `OPENAI_API_KEY` to `.env` before ingesting or asking questions.

### First-time frontend setup

```powershell
Set-Location .\frontend
npm ci
Set-Location ..
```

### Start the app

Run these in **two separate terminals** from the project root.

Backend terminal:

```powershell
.\.venv\Scripts\Activate.ps1
python -m uvicorn api_document_agent.api:app --reload --host 127.0.0.1 --port 8001
```

Frontend terminal:

```powershell
Set-Location .\frontend
npm run dev
```

Open `http://127.0.0.1:5173`. The API documentation is at
`http://127.0.0.1:8001/docs`.

### Ingest documentation with the CLI

Local `data` folder:

```powershell
python main.py ingest --source local
```

Choose another local folder:

```powershell
python main.py ingest --source local --folder "C:\Users\YourName\Documents\api-docs"
```

Ingest from S3 (configure AWS credentials first):

```powershell
python main.py ingest --source s3 --bucket my-api-docs --prefix openapi/
```

### Ask questions with the CLI

```powershell
python main.py query "How do I authenticate requests?"
python main.py query "What parameters does GET /v1/users support?"
python main.py query "What errors can POST /v1/orders return?"
```

### Download or convert with the CLI

Convert a local document to PDF:

```powershell
python main.py download --input .\data\openapi.yaml --output .\downloads\openapi --format pdf
```

Convert an S3 document to DOCX:

```powershell
python main.py download --input s3://my-api-docs/openapi/spec.json --output .\downloads\spec.docx --format docx
```

Copy a document in its original format:

```powershell
python main.py download --input .\data\guide.docx --output .\downloads\guide-copy --format original
```

Show CLI help:

```powershell
python main.py --help
python main.py ingest --help
python main.py download --help
```

### Call the backend API directly

Check backend and index status:

```powershell
curl.exe http://127.0.0.1:8001/api/health
```

Upload a local file to the backend for ingestion:

```powershell
curl.exe -X POST http://127.0.0.1:8001/api/ingest/upload `
  -F "files=@C:\Users\YourName\Documents\api-docs\openapi.yaml"
```

Ingest an S3 bucket prefix:

```powershell
curl.exe -X POST http://127.0.0.1:8001/api/ingest/s3 `
  -H "Content-Type: application/json" `
  -d '{"bucket":"my-api-docs","prefix":"openapi/"}'
```

Ask a question:

```powershell
curl.exe -X POST http://127.0.0.1:8001/api/query `
  -H "Content-Type: application/json" `
  -d '{"question":"How does authentication work?"}'
```

Convert an uploaded file to PDF:

```powershell
curl.exe -X POST http://127.0.0.1:8001/api/documents/convert `
  -F "file=@C:\Users\YourName\Documents\api-docs\guide.md" `
  -F "output_format=pdf" `
  -o .\downloads\guide.pdf
```

### Run checks

Python tests:

```powershell
.\.venv\Scripts\Activate.ps1
python -m unittest discover -s tests -v
python -m pip check
```

Frontend production build:

```powershell
Set-Location .\frontend
npm run build
npm audit
```

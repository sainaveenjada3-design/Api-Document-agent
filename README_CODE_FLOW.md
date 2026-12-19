# API Document Agent — Code Flow Reference

This guide follows the application from startup through its main user flows. It
maps each step to the source file and the function that performs it. Line links
point to the function or configuration entry point; line numbers may move when
the code changes. For setup commands and configuration, see [README.md](./README.md).

## 1. Big-picture flow

```text
Browser
  index.html → main.jsx → App.jsx
                           ↓ user action
                         api.js
                           ↓ HTTP /api/...
FastAPI api.py → LangGraph graph.py → loaders / parsing / vector_store / conversion
                                            ↓
                                       local FAISS index
```

The browser sends requests to FastAPI. The backend performs file processing,
retrieval, and model calls; the browser never receives the model API key.

## 2. Application startup

### Browser startup

1. [`frontend/index.html:15`](./frontend/index.html#L15) loads
   `src/main.jsx` into the page's `root` element.
2. [`frontend/src/main.jsx:7`](./frontend/src/main.jsx#L7) creates the React
   root, renders `App`, and imports the global stylesheet.
3. [`frontend/src/App.jsx:272`](./frontend/src/App.jsx#L272) creates the
   interface state: selected files, indexing status, chat messages, questions,
   generated documentation, and progress/error messages.
4. The health-check effect in `App` calls `getHealth()` so the page can show
   whether an index already exists.
5. [`frontend/vite.config.js:9`](./frontend/vite.config.js#L9) proxies
   development requests under `/api` to `http://127.0.0.1:8000`.

### Backend startup

1. Uvicorn imports `app` from `api_document_agent.api`.
2. [`api_document_agent/api.py:28`](./api_document_agent/api.py#L28) loads
   values from the root `.env` file.
3. [`api_document_agent/api.py:30`](./api_document_agent/api.py#L30) sets
   upload limits and allowed browser origins; the following lines create the
   FastAPI application and configure CORS.
4. The API route decorators in `api.py` register health, ingestion, question,
   documentation, export, and conversion endpoints.
5. [`api_document_agent/api.py:77`](./api_document_agent/api.py#L77) creates
   and caches the compiled graph on first use. Later requests reuse it.

## 3. Upload and index local files

```text
File picker → App.handleIngest → api.ingestFiles → POST /api/ingest/upload
→ api._read_upload → graph.invoke → route → load → parse → embed → save FAISS
```

1. In [`frontend/src/App.jsx:411`](./frontend/src/App.jsx#L411),
   `updateFiles()` stores the selected browser files and clears stale
   documentation selections and messages.
2. The upload form calls [`frontend/src/App.jsx:311`](./frontend/src/App.jsx#L311),
   `handleIngest()`. It passes the selected files to `ingestFiles()`.
3. [`frontend/src/api.js:46`](./frontend/src/api.js#L46) puts every file into a
   multipart `FormData` request and posts it to `/api/ingest/upload`.
4. [`api_document_agent/api.py:144`](./api_document_agent/api.py#L144),
   `ingest_uploads()`, checks that at least one file was sent and that the
   request contains no more than 20 files.
5. For each file, [`api_document_agent/api.py:117`](./api_document_agent/api.py#L117),
   `_read_upload()`, takes only the basename, checks the supported extension,
   reads at most 20 MB plus one byte, rejects oversized and empty files, and
   returns the bytes. Duplicate basenames are renamed before writing.
6. The endpoint writes the temporary uploads into a temporary directory and
   invokes the graph with `operation="ingest"` and
   `source_type="local"`. The temporary files are removed when the request
   finishes; the index is stored separately.
7. [`api_document_agent/graph.py:105`](./api_document_agent/graph.py#L105),
   `build_graph()`, connects workflow nodes. The start router,
   [`api_document_agent/graph.py:97`](./api_document_agent/graph.py#L97),
   `_route_request()`, chooses the ingestion branch.
8. [`api_document_agent/graph.py:32`](./api_document_agent/graph.py#L32),
   `_load_documents()`, calls `load_local_folder()`. The loader recursively
   finds supported files and returns `SourceFile` objects containing each
   filename, source path, and bytes.
9. [`api_document_agent/graph.py:43`](./api_document_agent/graph.py#L43),
   `_parse_documents()`, calls `parse_source()` for every file.
   [`api_document_agent/parsing.py:16`](./api_document_agent/parsing.py#L16)
   extracts text from PDF, DOCX, Markdown, TXT, JSON, YAML, and supported source
   code. It retains source and filename metadata.
10. [`api_document_agent/graph.py:48`](./api_document_agent/graph.py#L48),
    `_embed_documents()`, checks that the API key is configured and calls
    `build_vector_store()`.
11. [`api_document_agent/vector_store.py:22`](./api_document_agent/vector_store.py#L22)
    splits text into chunks of up to 1,200 characters with 200 characters of
    overlap, creates embeddings, builds a FAISS index, and saves it under
    `VECTOR_STORE_PATH` (default: `vector_store/`).
12. The API returns document and chunk counts. The frontend displays those
    counts and marks the knowledge base as ready.

Each ingestion rebuilds the index from the selected input set; it does not
append to the previous index.

## 4. Ingest files from Amazon S3

```text
Bucket/prefix form → App.handleIngest → api.ingestS3 → POST /api/ingest/s3
→ S3IngestRequest validation → graph ingest → S3 loader → parse → embed → save
```

1. The browser trims the bucket and prefix and calls
   [`frontend/src/api.js:55`](./frontend/src/api.js#L55),
   `ingestS3()`, which sends JSON to `/api/ingest/s3`.
2. [`api_document_agent/api.py:44`](./api_document_agent/api.py#L44),
   `S3IngestRequest`, validates the bucket and prefix lengths and rejects a
   blank bucket.
3. [`api_document_agent/api.py:189`](./api_document_agent/api.py#L189),
   `ingest_s3()`, invokes the graph with `operation="ingest"` and
   `source_type="s3"`.
4. The graph routes through `_load_documents()`. For S3 it calls
   [`api_document_agent/loaders.py:80`](./api_document_agent/loaders.py#L80),
   `load_s3_documents()`.
5. The loader uses boto3's configured AWS credentials, lists objects in the
   bucket/prefix, ignores unsupported extensions, downloads supported objects,
   and returns them as `SourceFile` objects.
6. The same parse, chunk, embedding, and FAISS save steps as local ingestion
   then run.

## 5. Ask a question (RAG)

```text
Chat input → App.handleAsk → api.askQuestion → POST /api/query
→ QueryRequest validation → graph query node → retrieve_context → chat model
→ answer JSON → Markdown renderer → conversation
```

1. [`frontend/src/App.jsx:332`](./frontend/src/App.jsx#L332),
   `handleAsk()`, trims the question and prevents empty, repeated, or
   not-yet-indexed requests.
2. [`frontend/src/api.js:63`](./frontend/src/api.js#L63),
   `askQuestion()`, sends only the current question to `/api/query`. Previous
   browser messages are not included in the model request.
3. [`api_document_agent/api.py:53`](./api_document_agent/api.py#L53),
   `QueryRequest`, strips whitespace and validates a non-empty question with a
   maximum length of 4,000 characters.
4. [`api_document_agent/api.py:207`](./api_document_agent/api.py#L207),
   `query_documents()`, invokes the graph with `operation="query"`.
5. [`api_document_agent/graph.py:55`](./api_document_agent/graph.py#L55),
   `_query_agent()`, answers common greetings directly without retrieval. For
   other questions, it checks the API key, invokes `rag_query_tool` once, and
   passes the question and retrieved passages to the chat model.
6. [`api_document_agent/tools.py:9`](./api_document_agent/tools.py#L9),
   `rag_query_tool()`, calls
   [`api_document_agent/vector_store.py:58`](./api_document_agent/vector_store.py#L58),
   `retrieve_context()`.
7. `retrieve_context()` loads the persisted index, embeds the question with the
   configured embedding model, and asks FAISS for the five closest chunks.
   It labels returned passages with their source filenames.
8. [`api_document_agent/llm.py:18`](./api_document_agent/llm.py#L18),
   `create_chat_model()`, creates the configured OpenAI-compatible chat client.
   The system prompt in `graph.py` instructs it to answer from retrieved
   evidence, cite source filenames when possible, and avoid inventing details.
9. The graph returns the answer. `handleAsk()` appends it to the conversation,
   and [`frontend/src/App.jsx:248`](./frontend/src/App.jsx#L248),
   `renderMarkdownContent()`, renders Markdown formatting.

This is a deterministic retrieve-then-answer flow. The model does not choose
tools or decide whether to retrieve. `VECTOR_STORE_PATH` and the embedding
model must match the index created during ingestion.

## 6. Generate documentation from source code

```text
Uploaded source selections → App.handleGenerateDocumentation
→ api.generateDocumentation → POST /api/documents/generate
→ validate/read each source → generate_source_documentation
→ preview response → Markdown renderer
```

1. The browser filters the selected uploads to supported source-code
   extensions. `toggleDocumentationFile()` in
   [`frontend/src/App.jsx:428`](./frontend/src/App.jsx#L428) updates the
   checkbox selection.
2. [`frontend/src/App.jsx:372`](./frontend/src/App.jsx#L372),
   `handleGenerateDocumentation()`, sends the selected files using
   [`frontend/src/api.js:71`](./frontend/src/api.js#L71),
   `generateDocumentation()`.
3. [`api_document_agent/api.py:220`](./api_document_agent/api.py#L220),
   `generate_documentation()`, accepts up to 20 files, requires supported
   source-code extensions, and reuses `_read_upload()` for file-size and
   non-empty checks.
4. The endpoint creates a `SourceFile` for each upload and calls
   [`api_document_agent/conversion.py:24`](./api_document_agent/conversion.py#L24),
   `generate_source_documentation()`.
5. That function checks the API key, decodes the source, limits analysis to
   50,000 characters per file, and asks the configured model for factual
   Markdown documentation.
6. For one file the endpoint returns that file's generated documentation. For
   multiple files it combines the per-file output into one document named
   `api-documentation.md`.
7. The frontend stores the response and shows it as a preview using
   `renderMarkdownContent()`.

This workflow is separate from knowledge-base ingestion: documentation
generation does not automatically add or replace the FAISS index.

## 7. Download generated documentation

```text
Preview Download button → App.handleDownloadDocumentation
→ api.downloadGeneratedDocumentation → POST /api/documents/export
→ validate export request → export_documentation → FileResponse → browser download
```

1. [`frontend/src/App.jsx:391`](./frontend/src/App.jsx#L391),
   `handleDownloadDocumentation()`, sends the generated filename, Markdown,
   and selected `pdf` or `docx` format through
   [`frontend/src/api.js:80`](./frontend/src/api.js#L80),
   `downloadGeneratedDocumentation()`.
2. [`api_document_agent/api.py:61`](./api_document_agent/api.py#L61),
   `DocumentationExportRequest`, validates the filename, non-empty
   documentation (up to 200,000 characters), and allowed output formats.
3. [`api_document_agent/api.py:281`](./api_document_agent/api.py#L281),
   `export_generated_document()`, writes to a temporary directory and returns a
   downloadable `FileResponse`.
4. [`api_document_agent/conversion.py:106`](./api_document_agent/conversion.py#L106),
   `export_documentation()`, converts Markdown headings and paragraphs into
   DOCX or PDF content.
5. Once the response is downloaded, the frontend creates a temporary browser
   download link with [`frontend/src/App.jsx:263`](./frontend/src/App.jsx#L263),
   `triggerDownload()`.

## 8. Download or convert an existing document

### HTTP upload conversion

1. A client sends a file and `output_format` to
   [`api_document_agent/api.py:317`](./api_document_agent/api.py#L317),
   `convert_upload()`.
2. The endpoint validates the file through `_read_upload()` and restricts the
   format to `original`, `pdf`, or `docx`.
3. For `original`, it copies the uploaded bytes. Otherwise it calls
   [`api_document_agent/conversion.py:80`](./api_document_agent/conversion.py#L80),
   `convert_document()`.
4. `convert_document()` validates the requested format and supported input
   type. If the source already has the requested PDF/DOCX extension, its bytes
   are copied. Otherwise, source-code inputs are analyzed into documentation
   and other supported inputs are parsed into text before
   `export_documentation()` is called.
5. The endpoint returns the output as a `FileResponse` and removes its
   temporary directory after the response is sent.

### CLI download/conversion

1. [`main.py:9`](./main.py#L9), `_parser()`, defines `ingest`, `query`, and
   `download` commands, including allowed source and output-format choices.
2. [`main.py:33`](./main.py#L33), `main()`, loads `.env`, parses the command,
   and creates the graph.
3. For `download`, `main()` builds graph state with the input, output path, and
   format, then invokes the graph.
4. [`api_document_agent/graph.py:87`](./api_document_agent/graph.py#L87),
   `_download_document()`, calls `download_document()`.
5. [`api_document_agent/conversion.py:153`](./api_document_agent/conversion.py#L153),
   `resolve_source()`, reads a local path or `s3://bucket/key` into a
   `SourceFile`. `download_document()` copies original bytes or delegates to
   `convert_document()`.

The active browser workflow is for generating and downloading source-code
documentation. The standalone conversion endpoint and CLI are available for
other document conversions.

## 9. Error and validation flow

- Request models in `api.py` validate S3 fields, question length, export
  content, filename length, and allowed formats before endpoint logic runs.
- `_read_upload()` validates names/extensions, file size, and empty uploads.
  Ingestion and source-documentation generation also enforce a 20-file limit.
- `loaders.py` checks local paths, S3 bucket presence, and supported extensions.
- `parse_source()` rejects unsupported formats and files with no extractable
  text. JSON/YAML and PDF/DOCX parsing errors are raised by their parsers.
- `convert_document()` and `export_documentation()` reject unsupported output
  formats; export also rejects empty documentation.
- `_raise_http_error()` in `api.py` converts known validation, missing-file,
  authentication, quota, and provider-credit errors into HTTP responses.
- `request()` and `requestBlob()` in `frontend/src/api.js` display backend
  error details and provide a connection message when the API cannot be
  reached.

## 10. Main files at a glance

| File | Role in the flow |
| --- | --- |
| `frontend/index.html` | Provides the browser root element and loads the React entry point |
| `frontend/src/main.jsx` | Creates the React root and imports the app and styles |
| `frontend/src/App.jsx` | Holds UI state, event handlers, Markdown rendering, and download behavior |
| `frontend/src/api.js` | Sends JSON, multipart, and file-download requests |
| `frontend/vite.config.js` | Configures the local frontend server and `/api` proxy |
| `api_document_agent/api.py` | Validates HTTP input and dispatches backend operations |
| `api_document_agent/graph.py` | Routes ingestion, RAG query, and download work |
| `api_document_agent/loaders.py` | Loads local and S3 documents |
| `api_document_agent/parsing.py` | Extracts searchable text |
| `api_document_agent/vector_store.py` | Chunks, embeds, stores, and retrieves text |
| `api_document_agent/conversion.py` | Generates documentation and exports/converts files |
| `api_document_agent/llm.py` | Configures the shared chat client and key validation |
| `api_document_agent/models.py` | Defines `SourceFile` and the graph state type |
| `api_document_agent/tools.py` | Exposes the retrieval function to LangChain |
| `main.py` | Command-line entry point |


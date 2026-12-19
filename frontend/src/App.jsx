import { useEffect, useRef, useState } from "react";
import {
  ArrowDownToLine,
  ArrowRight,
  Bot,
  Check,
  ChevronDown,
  CircleHelp,
  Cloud,
  FileCode2,
  FileText,
  FolderOpen,
  KeyRound,
  LoaderCircle,
  MessageSquareText,
  Plus,
  Send,
  Sparkles,
  Upload,
  X,
} from "lucide-react";

import {
  askQuestion,
  convertDocument,
  downloadGeneratedDocumentation,
  generateDocumentation,
  getHealth,
  ingestFiles,
  ingestS3,
} from "./api";

const sourceCodeExtensions = [
  ".bash", ".c", ".cpp", ".cs", ".css", ".go", ".h", ".hpp", ".html",
  ".java", ".js", ".jsx", ".kt", ".kts", ".php", ".ps1", ".py", ".rb",
  ".rs", ".scala", ".sh", ".sql", ".swift", ".ts", ".tsx", ".xml",
];
const supportedFileAccept = [
  ...sourceCodeExtensions,
  ".pdf", ".docx", ".md", ".markdown", ".json", ".yaml", ".yml", ".txt",
].join(",");

const suggestions = [
  "How do I authenticate API requests?",
  "List the available endpoints",
  "Show an endpoint example in cURL, Python, JavaScript, React JS, C#, Java, and PHP",
];

function isSourceCodeFile(filename) {
  const extension = filename?.slice(filename.lastIndexOf(".")).toLowerCase();
  return extension !== undefined && sourceCodeExtensions.includes(extension);
}

function renderInlineMarkdown(text, keyPrefix) {
  return text
    .split(/(`[^`]+`|\*\*[^*]+\*\*|__[^_]+__|\*[^*]+\*|_[^_]+_)/g)
    .map((part, index) => {
      const key = `${keyPrefix}-${index}`;
      if (part.startsWith("`") && part.endsWith("`")) {
        return <code className="answer-inline-code" key={key}>{part.slice(1, -1)}</code>;
      }
      if (
        (part.startsWith("**") && part.endsWith("**")) ||
        (part.startsWith("__") && part.endsWith("__"))
      ) {
        return <strong key={key}>{part.slice(2, -2)}</strong>;
      }
      if (
        (part.startsWith("*") && part.endsWith("*")) ||
        (part.startsWith("_") && part.endsWith("_"))
      ) {
        return <em key={key}>{part.slice(1, -1)}</em>;
      }
      return part;
    });
}

function parseTableRow(line) {
  const trimmed = line.trim();
  if (!trimmed.includes("|")) return [];
  return trimmed
    .replace(/^\|/, "")
    .replace(/\|$/, "")
    .split("|")
    .map((cell) => cell.trim());
}

function renderMarkdownTable(header, separator, rows, key) {
  const alignments = separator.map((cell) =>
    cell.startsWith(":") && cell.endsWith(":")
      ? "center"
      : cell.endsWith(":")
        ? "right"
        : "left",
  );
  return (
    <div className="answer-table-wrap" key={key}>
      <table className="answer-table">
        <thead>
          <tr>
            {header.map((cell, cellIndex) => (
              <th
                key={`${key}-heading-${cellIndex}`}
                style={{ textAlign: alignments[cellIndex] }}
              >
                {renderInlineMarkdown(cell, `${key}-heading-${cellIndex}`)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, rowIndex) => (
            <tr key={`${key}-row-${rowIndex}`}>
              {header.map((_, cellIndex) => (
                <td
                  key={`${key}-row-${rowIndex}-cell-${cellIndex}`}
                  style={{ textAlign: alignments[cellIndex] }}
                >
                  {renderInlineMarkdown(
                    row[cellIndex] ?? "",
                    `${key}-row-${rowIndex}-cell-${cellIndex}`,
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function renderMarkdownText(text, partIndex, headingOffset) {
  const lines = text.split(/\r?\n/);
  const elements = [];
  let paragraph = [];
  let lineIndex = 0;

  function flushParagraph() {
    if (!paragraph.length) return;
    const key = `text-${partIndex}-${elements.length}`;
    elements.push(
      <p className="answer-paragraph" key={key}>
        {renderInlineMarkdown(paragraph.join(" "), key)}
      </p>,
    );
    paragraph = [];
  }

  while (lineIndex < lines.length) {
    const line = lines[lineIndex].trim();
    if (!line) {
      flushParagraph();
      lineIndex += 1;
      continue;
    }

    const heading = line.match(/^(#{1,3})\s+(.+)$/);
    if (heading) {
      flushParagraph();
      const key = `text-${partIndex}-${elements.length}`;
      const Heading = `h${Math.min(6, heading[1].length + headingOffset)}`;
      elements.push(
        <Heading className="answer-heading" key={key}>
          {renderInlineMarkdown(heading[2], key)}
        </Heading>,
      );
      lineIndex += 1;
      continue;
    }

    if (/^(---|\*\*\*|___)\s*$/.test(line)) {
      flushParagraph();
      elements.push(
        <hr className="answer-rule" key={`text-${partIndex}-${elements.length}`} />,
      );
      lineIndex += 1;
      continue;
    }

    const header = parseTableRow(line);
    const separator =
      lineIndex + 1 < lines.length ? parseTableRow(lines[lineIndex + 1]) : [];
    if (
      header.length > 0 &&
      header.length === separator.length &&
      separator.every((cell) => /^:?-{3,}:?$/.test(cell))
    ) {
      flushParagraph();
      const rows = [];
      lineIndex += 2;
      while (
        lineIndex < lines.length &&
        lines[lineIndex].trim() &&
        lines[lineIndex].includes("|")
      ) {
        rows.push(parseTableRow(lines[lineIndex]));
        lineIndex += 1;
      }
      elements.push(
        renderMarkdownTable(
          header,
          separator,
          rows,
          `text-${partIndex}-${elements.length}`,
        ),
      );
      continue;
    }

    const unorderedItem = /^[-*]\s+(.+)$/.exec(line);
    const orderedItem = /^\d+\.\s+(.+)$/.exec(line);
    if (unorderedItem || orderedItem) {
      flushParagraph();
      const isOrdered = Boolean(orderedItem);
      const items = [];
      while (lineIndex < lines.length) {
        const itemLine = lines[lineIndex].trim();
        const match = isOrdered
          ? /^\d+\.\s+(.+)$/.exec(itemLine)
          : /^[-*]\s+(.+)$/.exec(itemLine);
        if (!match) break;
        items.push(match[1]);
        lineIndex += 1;
      }
      const key = `text-${partIndex}-${elements.length}`;
      const List = isOrdered ? "ol" : "ul";
      elements.push(
        <List className="answer-list" key={key}>
          {items.map((item, itemIndex) => (
            <li key={`${key}-${itemIndex}`}>
              {renderInlineMarkdown(item, `${key}-${itemIndex}`)}
            </li>
          ))}
        </List>,
      );
      continue;
    }

    paragraph.push(line);
    lineIndex += 1;
  }

  flushParagraph();
  return elements;
}

function renderMarkdownContent(text, headingOffset = 2) {
  return text.split(/(```[\s\S]*?```)/g).flatMap((part, partIndex) => {
    const codeBlock = part.match(/^```[^\r\n]*\r?\n([\s\S]*?)\r?\n?```$/);
    if (codeBlock) {
      return [
        <pre className="answer-code" key={`code-${partIndex}`}>
          <code>{codeBlock[1]}</code>
        </pre>,
      ];
    }

    return renderMarkdownText(part, partIndex, headingOffset);
  });
}

function triggerDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}

function App() {
  const [sourceMode, setSourceMode] = useState("upload");
  const [files, setFiles] = useState([]);
  const [selectedDocumentationFiles, setSelectedDocumentationFiles] = useState([]);
  const [documentationSource, setDocumentationSource] = useState(null);
  const [bucket, setBucket] = useState("");
  const [prefix, setPrefix] = useState("");
  const [indexed, setIndexed] = useState(false);
  const [ingesting, setIngesting] = useState(false);
  const [ingestMessage, setIngestMessage] = useState("");
  const [error, setError] = useState("");
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      text: "Hi! Upload API source code to generate documentation, then ask about endpoints, authentication, and request or response formats. You can also request examples in cURL, Python, JavaScript, React JS, C#, Java, and PHP.",
    },
  ]);
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [exportFormat, setExportFormat] = useState("pdf");
  const [exporting, setExporting] = useState(false);
  const [generatedDocumentation, setGeneratedDocumentation] = useState(null);
  const [generatingDocumentation, setGeneratingDocumentation] = useState(false);
  const [downloadingDocumentation, setDownloadingDocumentation] = useState(false);
  const conversationRef = useRef(null);

  useEffect(() => {
    getHealth()
      .then((health) => setIndexed(health.indexed))
      .catch(() => setIndexed(false));
  }, []);

  useEffect(() => {
    conversationRef.current?.scrollTo({
      top: conversationRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [messages, asking]);

  async function handleIngest(event) {
    event.preventDefault();
    setError("");
    setIngestMessage("");
    setIngesting(true);
    try {
      const result =
        sourceMode === "upload"
          ? await ingestFiles(files)
          : await ingestS3(bucket.trim(), prefix.trim());
      setIndexed(true);
      setIngestMessage(
        `${result.documents} document${result.documents === 1 ? "" : "s"} ready · ${result.chunks} searchable sections`,
      );
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Document ingest failed.");
    } finally {
      setIngesting(false);
    }
  }

  async function handleAsk(event) {
    event.preventDefault();
    const text = question.trim();
    if (!text || asking || !indexed) return;

    setQuestion("");
    setError("");
    setMessages((current) => [...current, { role: "user", text }]);
    setAsking(true);
    try {
      const result = await askQuestion(text);
      setMessages((current) => [
        ...current,
        { role: "assistant", text: result.answer },
      ]);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Couldn't get an answer.");
    } finally {
      setAsking(false);
    }
  }

  async function handleExport() {
    const file = documentationSource;
    if (!file) return;
    setError("");
    setExporting(true);
    try {
      const blob = await convertDocument(file, exportFormat);
      triggerDownload(
        blob,
        `${file.name.replace(/\.[^.]+$/, "")}.${exportFormat}`,
      );
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Couldn't export the file.");
    } finally {
      setExporting(false);
    }
  }

  async function handleGenerateDocumentation() {
    const sources = selectedDocumentationFiles.length
      ? selectedDocumentationFiles
      : isSourceCodeFile(documentationSource?.name)
        ? [documentationSource]
        : [];
    if (!sources.length) return;
    setError("");
    setGeneratedDocumentation(null);
    setGeneratingDocumentation(true);
    try {
      setGeneratedDocumentation(await generateDocumentation(sources));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Couldn't generate documentation.");
    } finally {
      setGeneratingDocumentation(false);
    }
  }

  async function handleDownloadDocumentation() {
    if (!generatedDocumentation) return;
    setError("");
    setDownloadingDocumentation(true);
    try {
      const blob = await downloadGeneratedDocumentation(
        generatedDocumentation,
        exportFormat,
      );
      triggerDownload(
        blob,
        `${generatedDocumentation.filename.replace(/\.[^.]+$/, "")}.${exportFormat}`,
      );
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Couldn't download documentation.");
    } finally {
      setDownloadingDocumentation(false);
    }
  }

  function updateFiles(fileList) {
    const selectedFiles = Array.from(fileList ?? []);
    setFiles(selectedFiles);
    setSelectedDocumentationFiles([]);
    setDocumentationSource(null);
    setGeneratedDocumentation(null);
    setIngestMessage("");
    setError("");
  }

  function updateDocumentationSource(fileList) {
    setDocumentationSource(fileList?.[0] ?? null);
    setSelectedDocumentationFiles([]);
    setGeneratedDocumentation(null);
    setError("");
  }

  function toggleDocumentationFile(file) {
    setSelectedDocumentationFiles((current) =>
      current.includes(file)
        ? current.filter((selected) => selected !== file)
        : [...current, file],
    );
    setDocumentationSource(null);
    setGeneratedDocumentation(null);
    setError("");
  }

  function useSuggestion(text) {
    setQuestion(text);
  }

  const uploadedSourceFiles = files.filter((file) => isSourceCodeFile(file.name));
  const canGenerateDocumentation =
    selectedDocumentationFiles.length > 0 ||
    isSourceCodeFile(documentationSource?.name);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="/" aria-label="API Document Agent home">
          <span className="brand-mark"><FileCode2 size={21} /></span>
          <span className="brand-name">docu<span>mind</span></span>
        </a>

        <div className="workspace-label">WORKSPACE</div>
        <button className="workspace-switch" type="button">
          <span className="workspace-avatar">A</span>
          <span className="workspace-text">
            <strong>API Workspace</strong>
            <small>Personal space</small>
          </span>
          <ChevronDown size={15} className="muted-icon" />
        </button>

        <div className="nav-label">YOUR SPACE</div>
        <button className="nav-item active" type="button">
          <MessageSquareText size={17} />
          <span>Ask your docs</span>
        </button>
        <button className="nav-item" type="button" onClick={() => document.getElementById("sources")?.scrollIntoView({ behavior: "smooth" })}>
          <FolderOpen size={17} />
          <span>Sources</span>
          <span className="nav-count">{files.length || "—"}</span>
        </button>

        <div className="sidebar-spacer" />
        <div className="plan-card">
          <div className="plan-icon"><Sparkles size={16} /></div>
          <strong>Your docs, understood.</strong>
          <p>Answers grounded in your API documentation.</p>
        </div>
        <div className="sidebar-footer">
          <span className={`connection-dot ${indexed ? "online" : ""}`} />
          {indexed ? "Knowledge base ready" : "No docs indexed yet"}
        </div>
      </aside>

      <main className="main-panel">
        <header className="topbar">
          <div className="breadcrumb">
            <span>Workspace</span><span className="crumb-slash">/</span><strong>Ask your docs</strong>
          </div>
          <button className="help-button" type="button" aria-label="Help">
            <CircleHelp size={17} /><span>Help</span>
          </button>
        </header>

        <div className="content-grid">
          <section className="chat-section">
            <div className="chat-heading">
              <div>
                <div className="eyebrow"><span className="eyebrow-dot" /> YOUR API KNOWLEDGE</div>
                <h1>Ask your docs<span className="title-period">.</span></h1>
                <p className="heading-subtitle">
                  Your API documentation, one good question away.
                </p>
              </div>
              <div className="secure-pill"><KeyRound size={13} /> Private workspace</div>
            </div>

            <div className="conversation" ref={conversationRef}>
              {messages.map((message, index) => (
                <div className={`message-row ${message.role}`} key={`${index}-${message.role}`}>
                  <div className={`message-avatar ${message.role}`}>
                    {message.role === "assistant" ? <Bot size={17} /> : "Y"}
                  </div>
                  <div className="message-content">
                    <div className="message-author">
                      {message.role === "assistant" ? "Documind" : "You"}
                      {message.role === "assistant" && index > 0 && <span className="answer-tag"><Sparkles size={11} /> Grounded answer</span>}
                    </div>
                    <div className="message-bubble">{renderMarkdownContent(message.text)}</div>
                  </div>
                </div>
              ))}
              {asking && (
                <div className="message-row assistant">
                  <div className="message-avatar assistant"><Bot size={17} /></div>
                  <div className="message-content">
                    <div className="message-author">Documind</div>
                    <div className="message-bubble typing"><span /><span /><span /></div>
                  </div>
                </div>
              )}
            </div>

            {!indexed && (
              <div className="welcome-hint">
                <Sparkles size={15} />
                <span>Once your docs are added, try asking:</span>
                {suggestions.map((suggestion) => (
                  <button key={suggestion} type="button" onClick={() => useSuggestion(suggestion)}>
                    {suggestion}<ArrowRight size={13} />
                  </button>
                ))}
              </div>
            )}

            {error && <div className="error-banner" role="alert"><X size={15} />{error}</div>}

            <form className={`composer ${!indexed ? "disabled" : ""}`} onSubmit={handleAsk}>
              <input
                aria-label="Ask a question about your API"
                placeholder={indexed ? "Ask a question about your API..." : "Add and index documentation to ask questions"}
                maxLength={4000}
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                disabled={asking}
              />
              <div className="composer-bottom">
                <span className="composer-note">
                  <Sparkles size={13} />
                  {indexed ? "Answers based on your sources" : "Index documents above to enable asking"}
                </span>
                <button
                  className="send-button"
                  type="submit"
                  disabled={!indexed || !question.trim() || asking}
                  aria-label={indexed ? "Send question" : "Index documents before asking"}
                  title={indexed ? "Ask your question" : "Add documents and click Add to knowledge base first"}
                >
                  {asking ? <LoaderCircle className="spin" size={16} /> : <Send size={16} />}
                  <span>{indexed ? "Ask" : "Index docs first"}</span>
                </button>
              </div>
            </form>
            <div className="privacy-note">AI can make mistakes. Verify important API details with the source docs.</div>
          </section>

          <aside className="right-panel">
            <section className="panel-card source-card" id="sources">
              <div className="card-heading">
                <div className="card-icon purple"><FolderOpen size={17} /></div>
                <div><h2>Knowledge sources</h2><p>Connect your API documentation</p></div>
              </div>

              <div className="source-tabs" role="tablist" aria-label="Choose a source">
                <button className={sourceMode === "upload" ? "selected" : ""} type="button" role="tab" aria-selected={sourceMode === "upload"} onClick={() => setSourceMode("upload")}>
                  <Upload size={14} /> Upload files
                </button>
                <button className={sourceMode === "s3" ? "selected" : ""} type="button" role="tab" aria-selected={sourceMode === "s3"} onClick={() => setSourceMode("s3")}>
                  <Cloud size={14} /> Amazon S3
                </button>
              </div>

              <form onSubmit={handleIngest}>
                {sourceMode === "upload" ? (
                  <label className={`drop-zone ${files.length ? "has-files" : ""}`}>
                    <input
                      type="file"
                      multiple
                      accept={supportedFileAccept}
                      onChange={(event) => updateFiles(event.target.files)}
                    />
                    {files.length ? (
                      <>
                        <span className="drop-icon success"><Check size={18} /></span>
                        <strong>{files.length} file{files.length === 1 ? "" : "s"} selected</strong>
                        <span className="drop-caption file-names">{files.slice(0, 3).map((file) => file.name).join(", ")}{files.length > 3 ? ` +${files.length - 3} more` : ""}</span>
                        <span className="browse-link">Choose different files</span>
                      </>
                    ) : (
                      <>
                        <span className="drop-icon"><Upload size={18} /></span>
                        <strong>Drop files here to get started</strong>
                        <span className="drop-caption">or <span className="browse-link">browse files</span></span>
                        <span className="file-types">PDF, DOCX, MD, JSON, YAML, source code · up to 20 MB each</span>
                      </>
                    )}
                  </label>
                ) : (
                  <div className="s3-fields">
                    <label htmlFor="bucket">Bucket name</label>
                    <input id="bucket" placeholder="my-api-documentation" maxLength={255} value={bucket} onChange={(event) => setBucket(event.target.value)} />
                    <label htmlFor="prefix">Folder path <span>(optional)</span></label>
                    <input id="prefix" placeholder="docs/openapi/" maxLength={1024} value={prefix} onChange={(event) => setPrefix(event.target.value)} />
                    <div className="s3-note"><KeyRound size={13} /> Uses AWS credentials configured on the backend.</div>
                  </div>
                )}

                <button
                  type="submit"
                  className="primary-button ingest-button"
                  disabled={ingesting || (sourceMode === "upload" ? files.length === 0 : !bucket.trim())}
                >
                  {ingesting ? <LoaderCircle size={16} className="spin" /> : <Plus size={16} />}
                  {ingesting ? "Indexing documents..." : "Add to knowledge base"}
                </button>
                {ingestMessage && <div className="success-message"><Check size={14} />{ingestMessage}</div>}
              </form>

              <div className="supported-formats">
                <div className="formats-title">SUPPORTED FORMATS</div>
                <div className="format-list">
                  <span><FileText size={13} /> PDF</span>
                  <span><FileText size={13} /> DOCX</span>
                  <span><FileCode2 size={13} /> Markdown</span>
                  <span><FileCode2 size={13} /> JSON / YAML</span>
                  <span><FileCode2 size={13} /> Source code</span>
                </div>
              </div>
            </section>

            <section className="panel-card export-card">
              <div className="card-heading">
                <div className="card-icon mint"><ArrowDownToLine size={17} /></div>
                <div><h2>Generate &amp; download docs</h2><p>Select one or more uploaded source files to create a document</p></div>
              </div>
              <div className="export-controls">
                {/* <label className="export-file-button">
                  <input
                    type="file"
                    accept={supportedFileAccept}
                    disabled={generatingDocumentation || downloadingDocumentation || exporting}
                    onChange={(event) => updateDocumentationSource(event.target.files)}
                  />
                  <span>{documentationSource?.name ?? "Choose a source file"}</span>
                  <FolderOpen size={15} />
                </label> */}
                {uploadedSourceFiles.length > 0 ? (
                  <div className="uploaded-source-list">
                    <strong>Select uploaded source files</strong>
                    {uploadedSourceFiles.map((file, index) => (
                      <label
                        className="uploaded-source-option"
                        key={`${file.name}-${file.lastModified}-${index}`}
                      >
                        <input
                          type="checkbox"
                          checked={selectedDocumentationFiles.includes(file)}
                          disabled={generatingDocumentation || downloadingDocumentation}
                          onChange={() => toggleDocumentationFile(file)}
                        />
                        <span title={file.name}>{file.name}</span>
                      </label>
                    ))}
                  </div>
                ) : (
                  <div className="uploaded-source-empty">
                    Upload source files above or choose a source file.
                  </div>
                )}
                {canGenerateDocumentation && (
                  <>
                    <button
                      className="export-button generate-document-button"
                      type="button"
                      disabled={generatingDocumentation || downloadingDocumentation}
                      onClick={handleGenerateDocumentation}
                    >
                      {generatingDocumentation ? <LoaderCircle size={15} className="spin" /> : <Sparkles size={15} />}
                      {generatingDocumentation
                        ? "Generating document..."
                        : selectedDocumentationFiles.length > 1
                          ? `Generate from ${selectedDocumentationFiles.length} files`
                          : "Generate document"}
                    </button>
                    {generatedDocumentation && (
                      <>
                        <div className="generated-document-preview">
                          <strong>Generated documentation preview</strong>
                          <div>
                            {renderMarkdownContent(generatedDocumentation.documentation, 1)}
                          </div>
                        </div>
                        <div className="export-bottom">
                          <div className="format-select">
                            <select aria-label="Download format" value={exportFormat} onChange={(event) => setExportFormat(event.target.value)}>
                              <option value="pdf">PDF format</option>
                              <option value="docx">DOCX format</option>
                            </select>
                            <ChevronDown size={14} />
                          </div>
                          <button
                            className="export-button download-generated-button"
                            type="button"
                            disabled={downloadingDocumentation}
                            onClick={handleDownloadDocumentation}
                          >
                            {downloadingDocumentation ? <LoaderCircle size={15} className="spin" /> : <ArrowDownToLine size={15} />}
                            {downloadingDocumentation ? "Preparing..." : "Download"}
                          </button>
                        </div>
                      </>
                    )}
                  </>
                )}
                {!canGenerateDocumentation && (
                  <div className="export-bottom">
                    <div className="format-select">
                      <select aria-label="Export format" value={exportFormat} onChange={(event) => setExportFormat(event.target.value)}>
                        <option value="pdf">PDF format</option>
                        <option value="docx">DOCX format</option>
                      </select>
                      <ChevronDown size={14} />
                    </div>
                    <button className="export-button" type="button" disabled={!documentationSource || exporting} onClick={handleExport}>
                      {exporting ? <LoaderCircle size={15} className="spin" /> : <ArrowDownToLine size={15} />}
                      Export
                    </button>
                  </div>
                )}
              </div>
            </section>

            <div className="security-note">
              <KeyRound size={15} />
              <span><strong>Your API key stays private.</strong> It’s used only by the backend to generate embeddings and answers.</span>
            </div>
          </aside>
        </div>
      </main>
    </div>
  );
}

export default App;

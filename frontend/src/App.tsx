import { useEffect, useRef, useState, type FormEvent } from "react";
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
  getHealth,
  ingestFiles,
  ingestS3,
} from "./api";

type Message = {
  role: "assistant" | "user";
  text: string;
};

type SourceMode = "upload" | "s3";

const suggestions = [
  "How do I authenticate API requests?",
  "List the available endpoints",
  "What errors can this API return?",
];

function App() {
  const [sourceMode, setSourceMode] = useState<SourceMode>("upload");
  const [files, setFiles] = useState<File[]>([]);
  const [bucket, setBucket] = useState("");
  const [prefix, setPrefix] = useState("");
  const [indexed, setIndexed] = useState(false);
  const [ingesting, setIngesting] = useState(false);
  const [ingestMessage, setIngestMessage] = useState("");
  const [error, setError] = useState("");
  const [messages, setMessages] = useState<Message[]>([
    {
      role: "assistant",
      text: "Hi! I can help you explore your API docs. Add your documentation to get started, then ask me anything about endpoints, authentication, or request and response formats.",
    },
  ]);
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [exportFormat, setExportFormat] = useState<"pdf" | "docx">("pdf");
  const [exporting, setExporting] = useState(false);
  const conversationRef = useRef<HTMLDivElement>(null);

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

  async function handleIngest(event: FormEvent<HTMLFormElement>) {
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

  async function handleAsk(event: FormEvent<HTMLFormElement>) {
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
    const file = files[0];
    if (!file) return;
    setError("");
    setExporting(true);
    try {
      const blob = await convertDocument(file, exportFormat);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${file.name.replace(/\.[^.]+$/, "")}.${exportFormat}`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Couldn't export the file.");
    } finally {
      setExporting(false);
    }
  }

  function updateFiles(fileList: FileList | null) {
    setFiles(Array.from(fileList ?? []));
    setIngestMessage("");
    setError("");
  }

  function useSuggestion(text: string) {
    setQuestion(text);
  }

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
                    <div className="message-bubble">{message.text}</div>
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
                      accept=".pdf,.docx,.md,.markdown,.json,.yaml,.yml,.txt,.py,.cs,.ts,.tsx,.js,.jsx,.java,.go,.rs,.php,.rb,.c,.cpp,.h,.hpp,.swift,.kt,.kts,.scala,.sh,.bash,.ps1,.sql,.html,.css,.xml"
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
                    <input id="bucket" placeholder="my-api-documentation" value={bucket} onChange={(event) => setBucket(event.target.value)} />
                    <label htmlFor="prefix">Folder path <span>(optional)</span></label>
                    <input id="prefix" placeholder="docs/openapi/" value={prefix} onChange={(event) => setPrefix(event.target.value)} />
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
                <div><h2>Export a document</h2><p>Convert an uploaded file to PDF or DOCX</p></div>
              </div>
              <div className="export-controls">
                <label className="export-file-button">
                  <input
                    type="file"
                    accept=".pdf,.docx,.md,.markdown,.json,.yaml,.yml,.txt,.py,.cs,.ts,.tsx,.js,.jsx,.java,.go,.rs,.php,.rb,.c,.cpp,.h,.hpp,.swift,.kt,.kts,.scala,.sh,.bash,.ps1,.sql,.html,.css,.xml"
                    onChange={(event) => updateFiles(event.target.files)}
                  />
                  <span>{files[0]?.name ?? "Choose a source file"}</span>
                  <FolderOpen size={15} />
                </label>
                <div className="export-bottom">
                  <div className="format-select">
                    <select aria-label="Export format" value={exportFormat} onChange={(event) => setExportFormat(event.target.value as "pdf" | "docx")}>
                      <option value="pdf">PDF format</option>
                      <option value="docx">DOCX format</option>
                    </select>
                    <ChevronDown size={14} />
                  </div>
                  <button className="export-button" type="button" disabled={!files.length || exporting} onClick={handleExport}>
                    {exporting ? <LoaderCircle size={15} className="spin" /> : <ArrowDownToLine size={15} />}
                    Export
                  </button>
                </div>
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

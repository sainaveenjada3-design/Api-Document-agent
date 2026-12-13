const API_URL = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000";

export interface IngestResult {
  documents: number;
  chunks: number;
}

export interface HealthResult {
  ok: boolean;
  indexed: boolean;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, init);
  } catch {
    throw new Error(
      "Couldn't reach the API. Start the backend with `python -m uvicorn api_document_agent.api:app --reload --host 127.0.0.1 --port 8000`.",
    );
  }

  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    const detail =
      typeof body === "object" && body !== null && "detail" in body
        ? String(body.detail)
        : `Request failed (${response.status})`;
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

export function getHealth(): Promise<HealthResult> {
  return request<HealthResult>("/api/health");
}

export function ingestFiles(files: File[]): Promise<IngestResult> {
  const form = new FormData();
  files.forEach((file) => form.append("files", file));
  return request<IngestResult>("/api/ingest/upload", {
    method: "POST",
    body: form,
  });
}

export function ingestS3(bucket: string, prefix: string): Promise<IngestResult> {
  return request<IngestResult>("/api/ingest/s3", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ bucket, prefix }),
  });
}

export function askQuestion(question: string): Promise<{ answer: string }> {
  return request<{ answer: string }>("/api/query", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
}

export async function convertDocument(
  file: File,
  format: "pdf" | "docx",
): Promise<Blob> {
  const form = new FormData();
  form.append("file", file);
  form.append("output_format", format);

  let response: Response;
  try {
    response = await fetch(`${API_URL}/api/documents/convert`, {
      method: "POST",
      body: form,
    });
  } catch {
    throw new Error("Couldn't reach the API. Check that the backend is running.");
  }

  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    const detail =
      typeof body === "object" && body !== null && "detail" in body
        ? String(body.detail)
        : `Conversion failed (${response.status})`;
    throw new Error(detail);
  }
  return response.blob();
}

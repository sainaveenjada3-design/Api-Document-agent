const API_URL = import.meta.env.VITE_API_URL ?? "";

async function responseError(response, fallback) {
  const body = await response.json().catch(() => null);
  const detail =
    typeof body === "object" && body !== null && "detail" in body
      ? String(body.detail)
      : fallback;
  return new Error(detail);
}

async function request(path, init) {
  let response;
  try {
    response = await fetch(`${API_URL}${path}`, init);
  } catch {
    throw new Error(
      "Couldn't reach the API. Start the backend with `python -m uvicorn api_document_agent.api:app --reload --host 127.0.0.1 --port 8000`.",
    );
  }

  if (!response.ok) {
    throw await responseError(response, `Request failed (${response.status})`);
  }
  return response.json();
}

async function requestBlob(path, init) {
  let response;
  try {
    response = await fetch(`${API_URL}${path}`, init);
  } catch {
    throw new Error("Couldn't reach the API. Check that the backend is running.");
  }

  if (!response.ok) {
    throw await responseError(response, `Request failed (${response.status})`);
  }
  return response.blob();
}

export function getHealth() {
  return request("/api/health");
}

export function ingestFiles(files) {
  const form = new FormData();
  files.forEach((file) => form.append("files", file));
  return request("/api/ingest/upload", {
    method: "POST",
    body: form,
  });
}

export function ingestS3(bucket, prefix) {
  return request("/api/ingest/s3", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ bucket, prefix }),
  });
}

export function askQuestion(question) {
  return request("/api/query", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
}

export function generateDocumentation(files) {
  const form = new FormData();
  files.forEach((file) => form.append("files", file));
  return request("/api/documents/generate", {
    method: "POST",
    body: form,
  });
}

export function downloadGeneratedDocumentation(
  generated,
  format,
) {
  return requestBlob("/api/documents/export", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      filename: generated.filename,
      documentation: generated.documentation,
      output_format: format,
    }),
  });
}

export async function convertDocument(file, format) {
  const form = new FormData();
  form.append("file", file);
  form.append("output_format", format);
  return requestBlob("/api/documents/convert", {
    method: "POST",
    body: form,
  });
}

import type {
  AuditEvent,
  DemoConfig,
  Draft,
  DraftListItem,
  Line,
  Prescription,
  StreamEvent,
} from "./types";

// The demo server accepts any bearer token as the demo doctor. Real deployments use OIDC.
const AUTH = { Authorization: "Bearer demo" };

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(url: string, init: RequestInit = {}): Promise<T> {
  const isForm = init.body instanceof FormData;
  const res = await fetch(url, {
    ...init,
    headers: { ...(isForm ? {} : { "Content-Type": "application/json" }), ...AUTH, ...init.headers },
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? body);
    } catch {
      /* keep statusText */
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

const post = <T>(url: string, body: unknown) =>
  request<T>(url, { method: "POST", body: JSON.stringify(body) });

export const api = {
  config: () => request<DemoConfig>("/demo/config"),
  drafts: () => request<DraftListItem[]>("/demo/drafts"),
  draft: (id: string) => request<Draft>(`/c2/drafts/${id}`),
  audit: (id: string) => request<AuditEvent[]>(`/c2/drafts/${id}/audit`),
  approve: (id: string, version: number, contentHash: string, comments?: string) =>
    post<Draft>(`/c2/drafts/${id}/approve`, {
      expected_version: version,
      expected_hash: contentHash,
      comments,
    }),
  reject: (id: string, version: number, comments?: string) =>
    post<Draft>(`/c2/drafts/${id}/reject`, { expected_version: version, comments }),
  returnForEdits: (id: string, version: number, comments?: string) =>
    post<Draft>(`/c2/drafts/${id}/return`, { expected_version: version, comments }),
  edit: (id: string, version: number, prescription: Prescription) =>
    post<Draft>(`/c2/drafts/${id}/edit`, { expected_version: version, prescription }),
  transcribe: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<{ lines: Line[] }>("/demo/transcribe", { method: "POST", body: form });
  },
  transcribeTurns: (pieces: { blob: Blob; speaker: "doctor" | "patient" }[]) => {
    const form = new FormData();
    pieces.forEach((p, i) => {
      form.append("segments", new File([p.blob], `segment-${i}.wav`, { type: "audio/wav" }));
      form.append("speakers", p.speaker);
    });
    return request<{ lines: Line[] }>("/demo/transcribe-turns", { method: "POST", body: form });
  },
  htmlUrl: (id: string) => `/demo/drafts/${id}/html`,
  pdfUrl: (id: string) => `/demo/drafts/${id}/pdf`,
};

/** POST the transcript and read the server-sent events, one per workflow node. */
export async function streamDraft(
  body: { transcript: { lines: Line[] }; patient_id?: string; label?: string },
  onEvent: (event: StreamEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch("/demo/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json", ...AUTH },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok || !res.body) throw new ApiError(res.status, await res.text());
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let cut: number;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const chunk = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      const data = chunk
        .split("\n")
        .filter((l) => l.startsWith("data:"))
        .map((l) => l.slice(5).trim())
        .join("");
      if (data) onEvent(JSON.parse(data) as StreamEvent);
    }
  }
}

export type ApiError = Error & { status?: number };

export async function api<T = any>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(
    `/api/${path.replace(/^\/+/, "")}`,
    body === undefined
      ? undefined
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  const contentType = res.headers.get("content-type") || "";
  const data = contentType.includes("application/json")
    ? await res.json()
    : await res.text();
  if (!res.ok) {
    const detail =
      typeof data === "object" && data && "detail" in data
        ? typeof data.detail === "string"
          ? data.detail
          : JSON.stringify(data.detail)
        : String(data);
    const err = new Error(detail) as ApiError;
    err.status = res.status;
    throw err;
  }
  return data as T;
}

export type TraceTarget = {
  entityType:
    | "holding"
    | "decision"
    | "trade"
    | "tax"
    | "thesis"
    | "metric"
    | "record";
  id: string;
  label?: string;
};

export type LineagePayload = {
  entity_type: string;
  id: string;
  title: string;
  summary: string;
  formula: string | null;
  evidence: { kind: string; label: string; detail: any }[];
  raw_records: any[];
  hashes?: Record<string, any>;
};

export function subscribeJob(
  jobId: string,
  onUpdate: (job: any) => void,
  onDone?: (job: any) => void,
): () => void {
  const source = new EventSource(`/api/jobs/${encodeURIComponent(jobId)}/stream`);
  source.onmessage = (event) => {
    try {
      const parsed = JSON.parse(event.data);
      onUpdate(parsed);
      if (parsed.status === "done" || parsed.status === "failed" || parsed.error) {
        source.close();
        onDone?.(parsed);
      }
    } catch {
      source.close();
    }
  };
  source.onerror = () => {
    source.close();
  };
  return () => source.close();
}

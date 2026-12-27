export async function v2Request<T = any>(
  path: string,
  options?: { method?: "GET" | "POST" | "PUT"; body?: unknown },
): Promise<T> {
  const method = options?.method ?? (options?.body !== undefined ? "POST" : "GET");
  const clean = path.replace(/^\/+/, "");
  const url = clean.startsWith("api/") ? `/${clean}` : `/api/v2/${clean}`;
  const res = await fetch(url, {
    method,
    headers:
      options?.body !== undefined ? { "Content-Type": "application/json" } : undefined,
    body: options?.body !== undefined ? JSON.stringify(options.body) : undefined,
  });
  const ct = res.headers.get("content-type") || "";
  const data = ct.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) {
    const msg =
      typeof data === "object" && data && "detail" in data
        ? typeof (data as any).detail === "string"
          ? (data as any).detail
          : JSON.stringify((data as any).detail)
        : String(data);
    throw new Error(msg);
  }
  return data as T;
}

export type LiveProgressState = {
  active: boolean;
  label: string;
  progress: number;
  message: string;
  steps: { time: string; progress: number; message: string }[];
};

export function runStreamedJob(
  launchPath: string,
  body: unknown,
  onProgress: (state: LiveProgressState) => void,
): Promise<any> {
  return new Promise(async (resolve, reject) => {
    try {
      const job = await v2Request<{ id: string; kind: string; message: string }>(
        launchPath,
        { method: "POST", body },
      );
      onProgress({
        active: true,
        label: job.kind,
        progress: 5,
        message: job.message || "Starting...",
        steps: [],
      });

      const es = new EventSource(`/api/jobs/${encodeURIComponent(job.id)}/stream`);
      let finished = false;

      es.onmessage = (ev) => {
        try {
          const parsed = JSON.parse(ev.data);
          onProgress({
            active: parsed.status === "running" || parsed.status === "queued",
            label: parsed.kind || job.kind,
            progress: parsed.progress ?? 20,
            message: parsed.message || "Working...",
            steps: parsed.steps || [],
          });
          if (parsed.status === "done") {
            finished = true;
            es.close();
            resolve(parsed.result);
          } else if (parsed.status === "failed" || parsed.error) {
            finished = true;
            es.close();
            reject(new Error(parsed.error || parsed.message || "Operation failed"));
          }
        } catch (err) {
          finished = true;
          es.close();
          reject(err);
        }
      };

      es.onerror = async () => {
        if (finished) return;
        es.close();
        // Poll fallback if SSE connection drops (up to ~4 min for full Nifty 500 scans)
        for (let i = 0; i < 240; i++) {
          await new Promise((r) => setTimeout(r, 1000));
          try {
            const polled = await v2Request<any>(`api/jobs/${encodeURIComponent(job.id)}`);
            onProgress({
              active: polled.status === "running" || polled.status === "queued",
              label: polled.kind || job.kind,
              progress: polled.progress ?? 50,
              message: polled.message || "Working...",
              steps: polled.steps || [],
            });
            if (polled.status === "done") {
              finished = true;
              resolve(polled.result);
              return;
            }
            if (polled.status === "failed") {
              finished = true;
              reject(new Error(polled.error || "Job failed"));
              return;
            }
          } catch {
            // Transient poll blip; keep retrying until timeout
          }
        }
        reject(new Error("Background operation timed out"));
      };
    } catch (err) {
      reject(err);
    }
  });
}

export function formatINR(value: number | null | undefined, compact = false): string {
  if (value == null || Number.isNaN(value)) return "—";
  const abs = Math.abs(value);
  const sign = value < 0 ? "-" : "";
  if (compact) {
    if (abs >= 1e7) return `${sign}₹${(abs / 1e7).toFixed(2)} Cr`;
    if (abs >= 1e5) return `${sign}₹${(abs / 1e5).toFixed(2)}L`;
  }
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 0,
  }).format(value);
}

export function formatSignedINR(value: number | null | undefined, compact = false): string {
  if (value == null || Number.isNaN(value)) return "—";
  const prefix = value > 0 ? "+" : "";
  return `${prefix}${formatINR(value, compact)}`;
}

export function formatPct(value: number | null | undefined, signed = false, digits = 1): string {
  if (value == null || Number.isNaN(value)) return "—";
  const pct = value * 100;
  const prefix = signed && pct > 0 ? "+" : "";
  return `${prefix}${pct.toFixed(digits)}%`;
}

export function formatRelativeTime(iso: string | null | undefined): string {
  if (!iso) return "Never";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "Unknown";
  const diffSec = Math.round((Date.now() - dt.getTime()) / 1000);
  if (diffSec < 60) return "Just now";
  if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
  if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
  const days = Math.floor(diffSec / 86400);
  if (days < 14) return `${days}d ago`;
  return dt.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

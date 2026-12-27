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
  jobId?: string;
  startedAt?: number;
  label: string;
  progress: number;
  message: string;
  steps: { time: string; progress: number; message: string }[];
};

export async function watchJobById(
  jobId: string,
  label: string,
  onProgress: (state: LiveProgressState) => void,
  startedAt: number = Date.now(),
): Promise<any> {
  // Poll JSON directly every 600ms instead of SSE so Next.js dev proxy never buffers progress ticks
  for (let i = 0; i < 400; i++) {
    try {
      const polled = await v2Request<any>(`api/jobs/${encodeURIComponent(jobId)}`);
      const isRunning = polled.status === "running" || polled.status === "queued";
      onProgress({
        active: isRunning,
        jobId,
        startedAt,
        label: label || polled.kind || "Background Job",
        progress: polled.progress ?? (isRunning ? 10 : 100),
        message: polled.message || (isRunning ? "Working..." : "Completed"),
        steps: polled.steps || [],
      });
      if (polled.status === "done") {
        return polled.result;
      }
      if (polled.status === "failed") {
        throw new Error(polled.error || polled.message || "Background job failed");
      }
    } catch (err: any) {
      if (err instanceof Error && err.message && !err.message.toLowerCase().includes("fetch")) {
        // Re-throw explicit job failure errors immediately
        if (err.message !== "Job not found") {
          throw err;
        }
      }
    }
    await new Promise((r) => setTimeout(r, 600));
  }
  throw new Error("Background operation timed out after 4 minutes");
}

export async function runStreamedJob(
  launchPath: string,
  body: unknown,
  onProgress: (state: LiveProgressState) => void,
): Promise<any> {
  const startedAt = Date.now();
  const job = await v2Request<{ id: string; kind: string; message: string }>(
    launchPath,
    { method: "POST", body },
  );
  onProgress({
    active: true,
    jobId: job.id,
    startedAt,
    label: job.kind,
    progress: 5,
    message: job.message || "Starting...",
    steps: [],
  });
  return watchJobById(job.id, job.kind, onProgress, startedAt);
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

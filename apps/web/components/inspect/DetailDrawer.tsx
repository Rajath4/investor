"use client";
import { useEffect, useState } from "react";
import { ChevronLeft, Copy, Check, X } from "lucide-react";
import { api, type LineagePayload, type TraceTarget } from "../../lib/api";

export function DetailDrawer({
  stack,
  onPop,
  onPush,
  onClose,
}: {
  stack: TraceTarget[];
  onPop: () => void;
  onPush: (target: TraceTarget) => void;
  onClose: () => void;
}) {
  const active = stack[stack.length - 1] || null;
  const [tab, setTab] = useState<"summary" | "evidence" | "raw">("summary");
  const [payload, setPayload] = useState<LineagePayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!active) return;
    setTab("summary");
    setError("");
    setLoading(true);
    api<LineagePayload>(
      `lineage/${encodeURIComponent(active.entityType)}/${encodeURIComponent(active.id)}`,
    )
      .then((res) => setPayload(res))
      .catch((err) => setError(err.message || "Could not load audit trail"))
      .finally(() => setLoading(false));
  }, [active]);

  useEffect(() => {
    if (!active) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
      if (e.key === "[" && stack.length > 1) onPop();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [active, stack.length, onClose, onPop]);

  if (!active) return null;

  const copyJson = async () => {
    if (!payload) return;
    await navigator.clipboard.writeText(JSON.stringify(payload.raw_records, null, 2));
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-[#1f2f27]/25 backdrop-blur-[1px]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Audit detail drawer"
    >
      <aside
        className="flex h-full w-full max-w-[520px] flex-col border-l border-[#e4e8e1] bg-[#fbfcf9] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between border-b border-[#e4e8e1] px-5 py-4">
          <div className="min-w-0">
            <div className="mb-1 flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-[#7b857e]">
              {stack.length > 1 && (
                <button
                  type="button"
                  onClick={onPop}
                  className="inline-flex items-center gap-0.5 rounded px-1 py-0.5 text-[#4e7964] hover:bg-[#eef2ec]"
                  title="Back (keyboard: [)"
                >
                  <ChevronLeft size={13} /> Back
                </button>
              )}
              <span className="truncate">
                {stack.map((s) => s.label || `${s.entityType}:${s.id}`).join(" › ")}
              </span>
            </div>
            <h2 className="truncate text-[18px] font-medium text-[#24372e]">
              {payload?.title || active.label || active.id}
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-[#7b857e] hover:bg-[#eef2ec] hover:text-[#24372e]"
            aria-label="Close detail drawer"
          >
            <X size={18} />
          </button>
        </div>

        <div className="flex gap-1 border-b border-[#e4e8e1] bg-[#f6f7f4] px-5 py-2">
          {(
            [
              ["summary", "Summary"],
              ["evidence", `Evidence & Lots${payload?.evidence?.length ? ` (${payload.evidence.length})` : ""}`],
              ["raw", "Raw Audit Trail"],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setTab(key)}
              className={`rounded-md px-3 py-1.5 text-xs font-medium transition ${
                tab === key
                  ? "bg-[#233f32] text-white"
                  : "text-[#58645d] hover:bg-[#e8ede5]"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-4">
          {loading && (
            <div className="space-y-3">
              <div className="h-4 w-3/4 animate-pulse rounded bg-[#e8ede5]" />
              <div className="h-16 w-full animate-pulse rounded bg-[#e8ede5]" />
              <div className="h-24 w-full animate-pulse rounded bg-[#e8ede5]" />
            </div>
          )}
          {!loading && error && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
              {error}
            </div>
          )}
          {!loading && !error && payload && tab === "summary" && (
            <div className="space-y-4">
              <p className="text-[14px] leading-relaxed text-[#24372e]">
                {payload.summary}
              </p>
              {payload.formula && (
                <div className="rounded-lg border border-[#dce4d9] bg-[#f0f2e9] p-3">
                  <div className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-[#5d6e63]">
                    Exact Formula & Calculation
                  </div>
                  <code className="block break-words font-mono text-[12px] text-[#233f32]">
                    {payload.formula}
                  </code>
                </div>
              )}
              {payload.hashes && (
                <div className="rounded-lg border border-[#e4e8e1] bg-white p-3">
                  <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-[#7b857e]">
                    Reproducibility Hashes
                  </div>
                  <dl className="grid grid-cols-1 gap-1.5 text-[12px]">
                    {Object.entries(payload.hashes).map(([k, v]) =>
                      typeof v === "string" || typeof v === "number" ? (
                        <div key={k} className="flex justify-between gap-3">
                          <dt className="text-[#7b857e]">{k}</dt>
                          <dd className="truncate font-mono text-[#24372e]">
                            {String(v).slice(0, 20)}
                          </dd>
                        </div>
                      ) : null,
                    )}
                  </dl>
                </div>
              )}
              <div className="flex flex-wrap gap-2 pt-1">
                {payload.evidence.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setTab("evidence")}
                    className="rounded-lg border border-[#dce4d9] bg-white px-3 py-1.5 text-xs font-medium text-[#24372e] hover:bg-[#f0f2e9]"
                  >
                    Inspect {payload.evidence.length} linked item(s) →
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => setTab("raw")}
                  className="rounded-lg border border-[#dce4d9] bg-white px-3 py-1.5 text-xs font-medium text-[#24372e] hover:bg-[#f0f2e9]"
                >
                  View immutable raw records →
                </button>
              </div>
            </div>
          )}

          {!loading && !error && payload && tab === "evidence" && (
            <div className="space-y-3">
              {payload.evidence.length === 0 ? (
                <p className="text-sm text-[#7b857e]">
                  No separate linked evidence items for this view. Check Raw Audit Trail for the full record.
                </p>
              ) : (
                payload.evidence.map((item, idx) => (
                  <div
                    key={idx}
                    className="rounded-lg border border-[#e4e8e1] bg-white p-3"
                  >
                    <div className="mb-1 flex items-center justify-between">
                      <span className="text-xs font-semibold text-[#233f32]">
                        {item.label}
                      </span>
                      <span className="rounded bg-[#f0f2e9] px-1.5 py-0.5 text-[10px] uppercase tracking-wider text-[#4e7964]">
                        {item.kind}
                      </span>
                    </div>
                    {item.kind === "lot" && item.detail?.lot_id && (
                      <button
                        type="button"
                        onClick={() =>
                          onPush({
                            entityType: "record",
                            id: item.detail.lot_id,
                            label: `Lot ${item.detail.lot_id.slice(0, 8)}`,
                          })
                        }
                        className="mb-2 text-[11px] font-medium text-[#4e7964] underline"
                      >
                        Open raw ledger record →
                      </button>
                    )}
                    <pre className="max-h-48 overflow-auto rounded bg-[#f6f7f4] p-2 font-mono text-[11px] text-[#24372e]">
                      {JSON.stringify(item.detail, null, 2)}
                    </pre>
                  </div>
                ))
              )}
            </div>
          )}

          {!loading && !error && payload && tab === "raw" && (
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs text-[#7b857e]">
                  {payload.raw_records.length} immutable record(s)
                </span>
                <button
                  type="button"
                  onClick={copyJson}
                  className="inline-flex items-center gap-1 rounded border border-[#e4e8e1] bg-white px-2 py-1 text-[11px] text-[#24372e] hover:bg-[#f0f2e9]"
                >
                  {copied ? <Check size={12} /> : <Copy size={12} />}
                  {copied ? "Copied" : "Copy JSON"}
                </button>
              </div>
              {payload.raw_records.map((rec, i) => (
                <div
                  key={rec?.id || i}
                  className="rounded-lg border border-[#e4e8e1] bg-white p-3"
                >
                  {rec?.id && (
                    <div className="mb-2 flex flex-wrap gap-x-3 gap-y-1 text-[11px] text-[#7b857e]">
                      <span className="font-mono text-[#233f32]">{rec.id}</span>
                      <span>{rec.kind}</span>
                      <span>rev {rec.revision}</span>
                      {rec.source && <span>src: {rec.source}</span>}
                    </div>
                  )}
                  {rec?.event_time && (
                    <div className="mb-2 grid grid-cols-2 gap-1 text-[10px] text-[#7b857e]">
                      <span>event: {rec.event_time.slice(0, 19)}</span>
                      <span>pub: {rec.published_time?.slice(0, 19)}</span>
                      <span>eff: {rec.effective_time?.slice(0, 19)}</span>
                      <span>ing: {rec.ingested_time?.slice(0, 19)}</span>
                    </div>
                  )}
                  <pre className="max-h-60 overflow-auto rounded bg-[#f6f7f4] p-2 font-mono text-[11px] text-[#24372e]">
                    {JSON.stringify(rec?.data ?? rec, null, 2)}
                  </pre>
                </div>
              ))}
            </div>
          )}
        </div>
        <div className="border-t border-[#e4e8e1] bg-[#f6f7f4] px-5 py-2.5 text-[11px] text-[#7b857e]">
          Press <kbd className="rounded border bg-white px-1">Esc</kbd> to close ·{" "}
          <kbd className="rounded border bg-white px-1">[</kbd> to step back
        </div>
      </aside>
    </div>
  );
}

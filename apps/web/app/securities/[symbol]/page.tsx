"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, BookOpen, ShieldCheck } from "lucide-react";
import { api, type TraceTarget } from "../../../lib/api";
import { date, money, percent } from "../../types";
import { DetailDrawer } from "../../../components/inspect/DetailDrawer";
import { InspectableValue } from "../../../components/inspect/InspectableValue";

export default function SecurityDetailPage() {
  const params = useParams<{ symbol: string }>();
  const symbol = decodeURIComponent(params.symbol || "");
  const [data, setData] = useState<any | null>(null);
  const [error, setError] = useState("");
  const [stack, setStack] = useState<TraceTarget[]>([]);

  useEffect(() => {
    if (!symbol) return;
    api(`securities/${encodeURIComponent(symbol)}`)
      .then(setData)
      .catch((e) => setError(e.message || "Could not load security"));
  }, [symbol]);

  const latestThesis = data?.thesis?.at(-1);
  const latestResearch = data?.research?.at(-1);
  const delta = latestResearch?.data?.document_delta;

  return (
    <main className="min-h-screen bg-[#f6f7f4] px-6 py-8 text-[#24372e]">
      <div className="mx-auto max-w-5xl space-y-5">
        <div className="flex items-center justify-between">
          <Link
            href="/"
            className="inline-flex items-center gap-1.5 text-sm font-medium text-[#4e7964] hover:underline"
          >
            <ArrowLeft size={16} /> Back to workspace
          </Link>
          <span className="font-mono text-xs text-[#7b857e]">{symbol}</span>
        </div>

        {error && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">
            {error}
          </div>
        )}

        {data && (
          <>
            <section className="rounded-2xl border border-[#e4e8e1] bg-white p-6">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div>
                  <h1 className="text-3xl font-normal">
                    {data.instrument?.data?.company_name || symbol}
                  </h1>
                  <p className="mt-1 text-sm text-[#7b857e]">
                    {data.instrument?.data?.sector || "Unknown sector"} ·{" "}
                    {data.instrument?.data?.isin || "ISIN unavailable"}
                  </p>
                </div>
                <div className="text-right">
                  <div className="text-xs text-[#7b857e]">Latest price</div>
                  <div className="text-2xl font-medium">
                    <InspectableValue
                      target={{ entityType: "holding", id: symbol, label: symbol }}
                      onInspect={(t) => setStack((s) => [...s, t])}
                    >
                      {money(data.features?.price)}
                    </InspectableValue>
                  </div>
                  <div className="text-xs text-[#58645d]">
                    60D: {percent(data.features?.return_60d)} · Vol: {percent(data.features?.volatility)}
                  </div>
                </div>
              </div>
            </section>

            {delta && (
              <section className="rounded-2xl border border-[#dce4d9] bg-[#f0f2e9] p-5">
                <h2 className="mb-1 text-sm font-semibold text-[#233f32]">
                  Q-over-Q Filing Delta ({delta.added_line_count} added / {delta.removed_line_count} changed lines)
                </h2>
                <p className="mb-2 text-xs text-[#58645d]">
                  Similarity {delta.similarity} · {date(delta.previous_published)} → {date(delta.current_published)}
                </p>
                <pre className="max-h-56 overflow-auto rounded-lg bg-white p-3 font-mono text-xs text-[#24372e]">
                  {delta.delta_text}
                </pre>
              </section>
            )}

            <section className="rounded-2xl border border-[#e4e8e1] bg-white p-6">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="flex items-center gap-2 text-base font-medium">
                  <ShieldCheck size={16} className="text-[#4e7964]" /> Living Thesis ({data.thesis?.length || 0} versions)
                </h2>
                {latestThesis && (
                  <button
                    type="button"
                    onClick={() =>
                      setStack([{ entityType: "thesis", id: symbol, label: `${symbol} Thesis` }])
                    }
                    className="rounded-lg border border-[#d9e0d7] px-3 py-1 text-xs font-medium text-[#24372e] hover:bg-[#f0f2e9]"
                  >
                    Inspect full version trail →
                  </button>
                )}
              </div>
              {latestThesis ? (
                <p className="text-sm text-[#58645d]">{latestThesis.data?.why_owned}</p>
              ) : (
                <p className="text-sm text-[#7b857e]">No researched thesis yet.</p>
              )}
            </section>

            <section className="rounded-2xl border border-[#e4e8e1] bg-white p-6">
              <h2 className="mb-3 flex items-center gap-2 text-base font-medium">
                <BookOpen size={16} className="text-[#4e7964]" /> Source Evidence & Documents
              </h2>
              {(data.evidence || []).length === 0 ? (
                <p className="text-sm text-[#7b857e]">No evidence rows recorded yet.</p>
              ) : (
                <div className="space-y-2">
                  {data.evidence.map((ev: any) => (
                    <button
                      key={ev.id}
                      type="button"
                      onClick={() =>
                        setStack([{ entityType: "record", id: ev.id, label: ev.id.slice(0, 10) }])
                      }
                      className="block w-full rounded-lg border border-[#e4e8e1] p-3 text-left hover:bg-[#f6f7f4]"
                    >
                      <div className="text-sm font-medium">{ev.data?.claim}</div>
                      <div className="mt-1 text-xs text-[#7b857e]">
                        {ev.source} · {date(ev.event_time)} · click for raw audit trail
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </section>
          </>
        )}
      </div>
      <DetailDrawer
        stack={stack}
        onPop={() => setStack((s) => s.slice(0, -1))}
        onPush={(t) => setStack((s) => [...s, t])}
        onClose={() => setStack([])}
      />
    </main>
  );
}

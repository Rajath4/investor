"use client";
import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  X,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { StockDossierPayload } from "../../lib/v2-types";
import { formatINR, formatPct, v2Request } from "../../lib/v2-api";

export function StockDossierDrawer({
  symbol,
  onClose,
  onUpdated,
  onCompareInRadar,
}: {
  symbol: string | null;
  onClose: () => void;
  onUpdated: () => void;
  onCompareInRadar?: (challengerSymbol: string) => void;
}) {
  const [tab, setTab] = useState<"thinking" | "numbers" | "lots" | "sources">(
    "thinking",
  );
  const [data, setData] = useState<StockDossierPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!symbol) return;
    setTab("thinking");
    setError("");
    setLoading(true);
    v2Request<StockDossierPayload>(`stocks/${encodeURIComponent(symbol)}`)
      .then(setData)
      .catch((e) => setError(e.message || "Failed to load dossier"))
      .finally(() => setLoading(false));
  }, [symbol]);

  useEffect(() => {
    if (!symbol) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [symbol, onClose]);

  if (!symbol) return null;

  const runDeepDive = async () => {
    setRefreshing(true);
    setError("");
    try {
      await v2Request(`stocks/${encodeURIComponent(symbol)}/deep-dive`, {
        method: "POST",
        body: {},
      });
      const updated = await v2Request<StockDossierPayload>(
        `stocks/${encodeURIComponent(symbol)}`,
      );
      setData(updated);
      onUpdated();
    } catch (e: any) {
      setError(e.message || "Deep-dive failed");
    } finally {
      setRefreshing(false);
    }
  };

  const prof = data?.profile;
  const thesis = data?.living_thesis;
  const holding = data?.holding;
  const status = thesis?.thesis_status || "watch";

  const statusBadge =
    status === "strong"
      ? "bg-emerald-100 text-emerald-900"
      : status === "broken"
        ? "bg-rose-100 text-rose-900"
        : "bg-amber-100 text-amber-900";

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-[#14231c]/35 backdrop-blur-[2px]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Stock intelligence dossier"
    >
      <aside
        className="flex h-full w-full max-w-[680px] flex-col border-l border-[#dce2d9] bg-[#fbfcf9] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="border-b border-[#e3e8e0] bg-white px-6 py-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-[#66756b]">
                  {symbol} · {prof?.sector || "Indian Market"}
                </span>
                {thesis && (
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold uppercase ${statusBadge}`}
                  >
                    Thesis: {status}
                  </span>
                )}
                {holding && (
                  <span className="rounded-full bg-[#233f32] px-2.5 py-0.5 text-[11px] font-medium text-white">
                    Owned · {formatPct(holding.weight)} weight
                  </span>
                )}
              </div>
              <h2 className="mt-1 text-xl font-semibold text-[#1a2d23]">
                {prof?.company_name || holding?.company_name || symbol}
              </h2>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg p-1.5 text-[#6c7970] hover:bg-[#eff3ed] hover:text-[#1c2e24]"
              aria-label="Close dossier"
            >
              <X size={20} />
            </button>
          </div>

          <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-4 text-xs tabular-nums">
              <span>
                Price:{" "}
                <strong className="text-sm text-[#1a2d23]">
                  {formatINR(prof?.price ?? holding?.current_price)}
                </strong>
              </span>
              <span>
                Est. 3Y CAGR:{" "}
                <strong className="text-emerald-800">
                  {formatPct(thesis?.base_3y_cagr ?? prof?.base_3y_cagr)} / yr
                </strong>
              </span>
              {thesis?.conviction && (
                <span>
                  Conviction:{" "}
                  <strong className="text-[#1a2d23]">
                    {Number(thesis.conviction).toFixed(1)} / 10
                  </strong>
                </span>
              )}
            </div>

            <div className="flex items-center gap-2">
              {!holding && onCompareInRadar && (
                <button
                  type="button"
                  onClick={() => {
                    onCompareInRadar(symbol);
                    onClose();
                  }}
                  className="rounded-lg border border-[#d3dcd0] bg-[#f5f8f3] px-3 py-1.5 text-xs font-medium text-[#233f32] hover:bg-[#e8efe5]"
                >
                  Test Switch vs Holdings
                </button>
              )}
              <button
                type="button"
                disabled={refreshing || loading}
                onClick={runDeepDive}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#233f32] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#192e24]"
              >
                <RefreshCw
                  size={13}
                  className={refreshing ? "animate-spin" : ""}
                />
                {refreshing ? "Running Gemini Committee..." : "Fresh AI Deep-Dive"}
              </button>
            </div>
          </div>
        </div>

        {/* Sub-Navigation Tabs */}
        <div className="flex gap-1.5 border-b border-[#e3e8e0] bg-[#f4f6f1] px-6 py-2">
          {(
            [
              ["thinking", "AI Committee Debate"],
              ["numbers", "Reverse-DCF & Forensics"],
              ["lots", holding ? `Your Tax Lots (${holding.lots.length})` : "3Y Scenarios"],
              ["sources", `Sources & Audit (${data?.evidence.length || 0})`],
            ] as const
          ).map(([k, label]) => (
            <button
              key={k}
              type="button"
              onClick={() => setTab(k)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                tab === k
                  ? "bg-[#233f32] text-white shadow-2xs"
                  : "text-[#54635a] hover:bg-[#e6ece3]"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto px-6 py-5">
          {error && (
            <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-900">
              {error}
            </div>
          )}

          {loading ? (
            <div className="space-y-3">
              <div className="h-20 animate-pulse rounded-xl bg-[#e9eee6]" />
              <div className="h-36 animate-pulse rounded-xl bg-[#e9eee6]" />
              <div className="h-36 animate-pulse rounded-xl bg-[#e9eee6]" />
            </div>
          ) : (
            data && (
              <>
                {tab === "thinking" && (
                  <div className="space-y-4">
                    <div className="rounded-2xl border border-[#dce3d8] bg-white p-4">
                      <div className="mb-1 flex items-center justify-between">
                        <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#4d6b5b]">
                          <Sparkles size={13} /> Executive Investment Verdict
                        </span>
                        <span className="text-[11px] text-[#738077]">
                          {thesis?.analysis_mode === "gemini_committee"
                            ? `Gemini (${thesis.model_used})`
                            : "Deterministic Quant + Reverse-DCF"}
                        </span>
                      </div>
                      <p className="text-[15px] font-semibold text-[#1c2e24]">
                        {thesis?.one_line_verdict ||
                          prof?.reasons?.join(" · ") ||
                          "Run Fresh AI Deep-Dive to generate full Committee thesis."}
                      </p>
                      {thesis?.why_plain_english && (
                        <p className="mt-2 text-sm leading-relaxed text-[#44544a]">
                          {thesis.why_plain_english}
                        </p>
                      )}
                      {thesis?.cio_note && (
                        <div className="mt-3 rounded-lg bg-[#f3f6f0] px-3 py-2 text-xs text-[#263d31]">
                          <strong>CIO Portfolio Note:</strong> {thesis.cio_note}
                        </div>
                      )}
                      {thesis?.narrative_delta_qoq && (
                        <div className="mt-2.5 text-xs text-[#5d6c62]">
                          <strong>What Changed (Q-o-Q Delta):</strong>{" "}
                          {thesis.narrative_delta_qoq}
                        </div>
                      )}
                    </div>

                    {/* Bull vs Devil's Advocate */}
                    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                      <div className="rounded-2xl border border-emerald-200 bg-emerald-50/40 p-4">
                        <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-emerald-900">
                          <TrendingUp size={14} /> Growth & Moat Bull Case
                        </div>
                        <ul className="space-y-1.5 text-xs leading-relaxed text-[#21382c]">
                          {(thesis?.bull_case_points || prof?.reasons || []).map(
                            (pt: string, idx: number) => (
                              <li key={idx} className="flex gap-2">
                                <span className="text-emerald-700">•</span>
                                <span>{pt}</span>
                              </li>
                            ),
                          )}
                        </ul>
                      </div>

                      <div className="rounded-2xl border border-rose-200 bg-rose-50/40 p-4">
                        <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-rose-900">
                          <AlertTriangle size={14} /> Devil&apos;s Advocate Critique
                        </div>
                        <ul className="space-y-1.5 text-xs leading-relaxed text-[#3b2023]">
                          {(
                            thesis?.bear_case_points ||
                            prof?.forensic?.flags || [
                              "Monitor valuation multiple compression if growth decelerates.",
                            ]
                          ).map((pt: string, idx: number) => (
                            <li key={idx} className="flex gap-2">
                              <span className="text-rose-700">•</span>
                              <span>{pt}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    </div>

                    {/* Catalysts & Measurable Thesis Breakers */}
                    <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                      <div className="rounded-xl border border-[#e2e7df] bg-white p-4">
                        <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-[#55665c]">
                          Upcoming Catalysts
                        </div>
                        <ul className="space-y-1.5 text-xs text-[#2d3e34]">
                          {(thesis?.catalysts || ["Quarterly earnings execution"]).map(
                            (c: string, i: number) => (
                              <li key={i}>• {c}</li>
                            ),
                          )}
                        </ul>
                      </div>

                      <div className="rounded-xl border border-[#e2e7df] bg-white p-4">
                        <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-[#55665c]">
                          Explicit Exit / Thesis Breakers
                        </div>
                        <ul className="space-y-1.5 text-xs text-[#2d3e34]">
                          {(
                            thesis?.thesis_breakers || [
                              "Sustained ROCE & CFO/PAT breakdown over 2 quarters",
                            ]
                          ).map((b: string, i: number) => (
                            <li key={i}>• {b}</li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  </div>
                )}

                {tab === "numbers" && (
                  <div className="space-y-4">
                    {/* Price History Chart */}
                    <div className="rounded-2xl border border-[#dce3d8] bg-white p-4">
                      <div className="mb-2 flex items-center justify-between">
                        <span className="text-xs font-semibold uppercase tracking-wider text-[#55665c]">
                          Split-Adjusted Price Trajectory ({data.prices.length} sessions)
                        </span>
                        <span className="text-xs text-[#69766d] tabular-nums">
                          1Y Return: {formatPct(prof?.features?.return_252d, true)}
                        </span>
                      </div>
                      {data.prices.length > 2 ? (
                        <div className="h-[200px] w-full">
                          <ResponsiveContainer width="100%" height="100%">
                            <AreaChart data={data.prices}>
                              <CartesianGrid vertical={false} stroke="#eef1eb" />
                              <XAxis
                                dataKey="date"
                                tick={{ fontSize: 11 }}
                                minTickGap={50}
                              />
                              <YAxis
                                domain={["auto", "auto"]}
                                tick={{ fontSize: 11 }}
                                width={60}
                              />
                              <Tooltip
                                formatter={(v: any) => formatINR(Number(v))}
                              />
                              <Area
                                dataKey="close"
                                name="Price"
                                stroke="#2d6a4f"
                                fill="#d8ece1"
                                strokeWidth={2}
                              />
                            </AreaChart>
                          </ResponsiveContainer>
                        </div>
                      ) : (
                        <p className="py-6 text-center text-xs text-[#738077]">
                          Click Fresh AI Deep-Dive to pull 3-year chart history.
                        </p>
                      )}
                    </div>

                    {/* Reverse-DCF Expectations Card */}
                    {prof?.reverse_dcf && (
                      <div className="rounded-2xl border border-[#dce3d8] bg-white p-4">
                        <div className="mb-1 flex items-center justify-between">
                          <span className="text-xs font-semibold uppercase tracking-wider text-[#55665c]">
                            Reverse-DCF: What Growth Is Priced In?
                          </span>
                          <span className="rounded-full bg-[#eef3ec] px-2.5 py-0.5 text-xs font-semibold text-[#233f32]">
                            {prof.reverse_dcf.label}
                          </span>
                        </div>
                        <p className="text-xs leading-relaxed text-[#46564c]">
                          {prof.reverse_dcf.summary}
                        </p>
                        {prof.reverse_dcf.implied_growth_5y != null && (
                          <div className="mt-3 grid grid-cols-3 gap-3 text-center text-xs tabular-nums">
                            <div className="rounded-lg bg-[#f6f8f4] p-2.5">
                              <div className="text-[#6d7a71]">Current P/E</div>
                              <div className="mt-0.5 text-sm font-semibold">
                                {prof.reverse_dcf.pe?.toFixed(1)}x
                              </div>
                            </div>
                            <div className="rounded-lg bg-[#f6f8f4] p-2.5">
                              <div className="text-[#6d7a71]">Priced-In 5Y Growth</div>
                              <div className="mt-0.5 text-sm font-semibold">
                                {formatPct(prof.reverse_dcf.implied_growth_5y)}/yr
                              </div>
                            </div>
                            <div className="rounded-lg bg-[#f6f8f4] p-2.5">
                              <div className="text-[#6d7a71]">Observed Growth</div>
                              <div className="mt-0.5 text-sm font-semibold text-emerald-800">
                                {formatPct(prof.reverse_dcf.observed_growth)}/yr
                              </div>
                            </div>
                          </div>
                        )}
                      </div>
                    )}

                    {/* Forensic & Key Metrics Grid */}
                    <div className="rounded-2xl border border-[#dce3d8] bg-white p-4">
                      <div className="mb-3 flex items-center justify-between">
                        <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[#55665c]">
                          <ShieldCheck size={14} /> Forensic Hygiene & Key Ratios
                        </span>
                        {prof?.forensic && (
                          <span className="rounded-full bg-[#f0f3ed] px-2.5 py-0.5 text-xs font-semibold text-[#233f32]">
                            Hygiene {prof.forensic.score}/100 · {prof.forensic.badge}
                          </span>
                        )}
                      </div>
                      <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 text-xs tabular-nums">
                        {[
                          ["ROCE", formatPct(prof?.features?.roce)],
                          ["ROE", formatPct(prof?.features?.roe)],
                          [
                            "CFO / PAT Cash Conv.",
                            prof?.features?.cash_conversion != null
                              ? `${prof.features.cash_conversion.toFixed(2)}x`
                              : "—",
                          ],
                          ["Revenue Growth YoY", formatPct(prof?.features?.revenue_growth, true)],
                          ["PAT Growth YoY", formatPct(prof?.features?.eps_growth, true)],
                          ["3Y Sales CAGR", formatPct(prof?.features?.sales_cagr_3y)],
                          ["3Y Profit CAGR", formatPct(prof?.features?.profit_cagr_3y)],
                          [
                            "Debt / Equity",
                            prof?.features?.debt_equity != null
                              ? `${prof.features.debt_equity.toFixed(2)}x`
                              : "—",
                          ],
                          ["Promoter Holding", formatPct(prof?.features?.promoter_ownership)],
                        ].map(([label, val]) => (
                          <div
                            key={label}
                            className="rounded-lg border border-[#edf0ea] bg-[#fafbf8] p-2.5"
                          >
                            <div className="text-[11px] text-[#707d74]">{label}</div>
                            <div className="mt-0.5 text-sm font-semibold text-[#1e3127]">
                              {val}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                )}

                {tab === "lots" && (
                  <div className="space-y-4">
                    {/* 3-Year CAGR Range */}
                    <div className="rounded-2xl border border-[#dce3d8] bg-white p-4">
                      <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-[#55665c]">
                        3-Year Annualized Return Scenarios
                      </div>
                      <div className="grid grid-cols-3 gap-3 text-center text-xs tabular-nums">
                        <div className="rounded-xl bg-rose-50/60 p-3">
                          <div className="text-rose-900">Bear Case</div>
                          <div className="mt-1 text-base font-semibold text-rose-900">
                            {formatPct(thesis?.bear_3y_cagr ?? prof?.bear_3y_cagr, true)}/yr
                          </div>
                        </div>
                        <div className="rounded-xl bg-emerald-50 p-3">
                          <div className="text-emerald-900">Base Case</div>
                          <div className="mt-1 text-base font-semibold text-emerald-900">
                            {formatPct(thesis?.base_3y_cagr ?? prof?.base_3y_cagr, true)}/yr
                          </div>
                        </div>
                        <div className="rounded-xl bg-indigo-50/60 p-3">
                          <div className="text-indigo-900">Bull Case</div>
                          <div className="mt-1 text-base font-semibold text-indigo-900">
                            {formatPct(thesis?.bull_3y_cagr ?? prof?.bull_3y_cagr, true)}/yr
                          </div>
                        </div>
                      </div>
                    </div>

                    {holding ? (
                      <div className="rounded-2xl border border-[#dce3d8] bg-white p-4">
                        <div className="mb-3 flex items-center justify-between">
                          <span className="text-xs font-semibold uppercase tracking-wider text-[#55665c]">
                            FIFO Tax Lots & LTCG Unlock Schedule
                          </span>
                          <span className="rounded-full bg-[#eef3ec] px-2.5 py-0.5 text-xs font-semibold text-[#233f32]">
                            {holding.ltcg.badge}
                          </span>
                        </div>
                        <div className="overflow-x-auto">
                          <table className="w-full text-left text-xs tabular-nums">
                            <thead>
                              <tr className="border-b border-[#e8ece5] text-[#6d7a71]">
                                <th className="pb-2">Buy Date</th>
                                <th className="pb-2">Qty</th>
                                <th className="pb-2">Buy Price</th>
                                <th className="pb-2">Gain/Loss</th>
                                <th className="pb-2">Tax Term</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-[#f1f4ee]">
                              {holding.lots.map((lot, idx) => (
                                <tr key={idx}>
                                  <td className="py-2">{lot.date.slice(0, 10)}</td>
                                  <td className="py-2">{lot.quantity}</td>
                                  <td className="py-2">{formatINR(lot.price)}</td>
                                  <td
                                    className={`py-2 font-medium ${
                                      lot.unrealized_gain >= 0
                                        ? "text-emerald-700"
                                        : "text-rose-700"
                                    }`}
                                  >
                                    {formatINR(lot.unrealized_gain)}
                                  </td>
                                  <td className="py-2">
                                    {lot.term === "LTCG" ? (
                                      <span className="inline-flex items-center gap-1 text-emerald-800 font-medium">
                                        <CheckCircle2 size={12} /> LTCG ({lot.days_held}d)
                                      </span>
                                    ) : (
                                      <span className="text-amber-800 font-medium">
                                        STCG · {lot.days_to_ltcg}d to LTCG
                                      </span>
                                    )}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    ) : (
                      <div className="rounded-xl border border-[#e3e8e0] bg-white p-4 text-xs text-[#5d6b62]">
                        You do not currently hold {symbol}. Use{" "}
                        <strong>Test Switch vs Holdings</strong> above to simulate exact after-tax switching math against any stock you own or idle cash.
                      </div>
                    )}
                  </div>
                )}

                {tab === "sources" && (
                  <div className="space-y-3">
                    {data.ai_runs.length > 0 && (
                      <div className="rounded-xl border border-[#dce3d8] bg-white p-3.5 text-xs">
                        <div className="mb-1.5 font-semibold text-[#233f32]">
                          Recent Gemini AI Audit Trail
                        </div>
                        {data.ai_runs.slice(0, 3).map((r, i) => (
                          <div
                            key={i}
                            className="flex justify-between py-1 text-[#5c6a61] tabular-nums"
                          >
                            <span>
                              {r.model} · {r.task}
                            </span>
                            <span>
                              {r.input_tokens} in / {r.output_tokens} out · ₹
                              {Number(r.cost_inr || 0).toFixed(3)}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}

                    {data.evidence.map((ev) => (
                      <div
                        key={ev.id}
                        className="rounded-xl border border-[#e2e7df] bg-white p-3.5 text-xs"
                      >
                        <div className="mb-1 flex items-center justify-between text-[11px] text-[#727f76]">
                          <span>{ev.date}</span>
                          {/^https?:\/\//.test(ev.source) ? (
                            <a
                              href={ev.source}
                              target="_blank"
                              rel="noreferrer"
                              className="inline-flex items-center gap-1 font-medium text-[#2d6a4f] hover:underline"
                            >
                              Source <ExternalLink size={11} />
                            </a>
                          ) : (
                            <span>{ev.source}</span>
                          )}
                        </div>
                        <div className="font-medium text-[#1e3127]">{ev.claim}</div>
                        {ev.excerpt && ev.excerpt !== ev.claim && (
                          <p className="mt-1 text-[#54635a]">{ev.excerpt}</p>
                        )}
                      </div>
                    ))}
                    {data.evidence.length === 0 && (
                      <p className="py-6 text-center text-xs text-[#727f76]">
                        No stored news or filing excerpts yet — click Fresh AI Deep-Dive to fetch latest sources.
                      </p>
                    )}
                  </div>
                )}
              </>
            )
          )}
        </div>
      </aside>
    </div>
  );
}

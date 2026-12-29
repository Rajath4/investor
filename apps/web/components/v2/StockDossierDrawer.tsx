"use client";
import { useEffect, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ExternalLink,
  GitBranch,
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
import type {
  GeminiModelOption,
  HorizonWindow,
  StockDossierPayload,
  ThinkingLevel,
} from "../../lib/v2-types";
import { formatINR, formatPct, v2Request } from "../../lib/v2-api";
import { OutlookTable } from "./OutlookTable";
import { EngineModeBadge } from "./EngineModeBadge";
import { StockFinalisationSequence } from "./StockFinalisationSequence";
import {
  GeminiModelOptGroups,
  THINKING_LEVEL_OPTIONS,
} from "./GeminiModelOptions";

export function StockDossierDrawer({
  symbol,
  initialTab = "outlook",
  activeHorizon = "3Y",
  geminiModels,
  defaultModel = "gemini-3.1-flash-lite",
  defaultThinking = "off",
  onClose,
  onUpdated,
  onCompareInRadar,
}: {
  symbol: string | null;
  initialTab?: "outlook" | "trail" | "valuation" | "lots";
  activeHorizon?: HorizonWindow;
  geminiModels?: GeminiModelOption[];
  defaultModel?: string;
  defaultThinking?: ThinkingLevel;
  onClose: () => void;
  onUpdated: () => void;
  onCompareInRadar?: (challengerSymbol: string) => void;
}) {
  const [tab, setTab] = useState<"outlook" | "trail" | "valuation" | "lots">(initialTab);
  const [data, setData] = useState<StockDossierPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [modelOverride, setModelOverride] = useState("");
  const [thinkingOverride, setThinkingOverride] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (!symbol) return;
    setTab(initialTab || "outlook");
    setData(null);
    setError("");
    setNotice("");
    setLoading(true);
    v2Request<StockDossierPayload>(`stocks/${encodeURIComponent(symbol)}`)
      .then(setData)
      .catch((e) => setError(e.message || "Failed to load stock details"))
      .finally(() => setLoading(false));
  }, [symbol, initialTab]);

  useEffect(() => {
    if (!symbol) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKey);
    };
  }, [symbol, onClose]);

  if (!symbol) return null;

  const runDeepDive = async () => {
    setRefreshing(true);
    setError("");
    setNotice("");
    try {
      await v2Request(`stocks/${encodeURIComponent(symbol)}/deep-dive`, {
        method: "POST",
        body: {
          model: modelOverride || undefined,
          thinking_level: (thinkingOverride || undefined) as ThinkingLevel | undefined,
        },
      });
      const updated = await v2Request<StockDossierPayload>(
        `stocks/${encodeURIComponent(symbol)}`,
      );
      setData(updated);
      setNotice("Fresh AI analysis complete — outlook and decision trail updated.");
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
  const outlook = data?.outlook || holding?.outlook || prof?.outlook || null;
  const activeOutlookRow = outlook?.rows?.find((r) => r.key === activeHorizon);
  const status = thesis?.thesis_status || (prof?.forensic?.ruin_risk === "high" ? "broken" : "watch");

  const statusBadge =
    status === "strong"
      ? "bg-emerald-100 text-emerald-800"
      : status === "broken"
        ? "bg-rose-100 text-rose-800"
        : "bg-amber-100 text-amber-800";

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 backdrop-blur-[2px]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Stock details and outlook"
    >
      <aside
        className="flex h-full w-full max-w-[700px] flex-col border-l border-slate-200 bg-slate-50 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="border-b border-slate-200 bg-white px-6 py-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                  {symbol} · {prof?.sector || "Indian Market"}
                </span>
                <span
                  className={`rounded-md px-2 py-0.5 text-[11px] font-bold uppercase ${statusBadge}`}
                >
                  {status}
                </span>
                {holding && (
                  <span className="rounded-md bg-slate-900 px-2 py-0.5 text-[11px] font-semibold text-white">
                    Owned · {formatPct(holding.weight)}
                  </span>
                )}
              </div>
              <h2 className="mt-1 text-xl font-extrabold tracking-tight text-slate-900">
                {prof?.company_name || holding?.company_name || symbol}
              </h2>
            </div>
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-800"
              aria-label="Close dossier"
            >
              <X size={20} />
            </button>
          </div>

          <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-4 text-xs tabular-nums">
              <span className="text-slate-500">
                Price:{" "}
                <strong className="text-sm text-slate-900">
                  {formatINR(prof?.price ?? holding?.current_price)}
                </strong>
              </span>
              {activeOutlookRow ? (
                <span className="text-slate-500">
                  {activeHorizon} Likely:{" "}
                  <strong
                    className={
                      activeOutlookRow.base >= 0
                        ? "text-emerald-700"
                        : "text-rose-600"
                    }
                  >
                    {formatPct(activeOutlookRow.base, true, 0)}
                  </strong>{" "}
                  <span className="text-[11px] text-slate-400">
                    (Annualized:{" "}
                    {formatPct(thesis?.base_3y_cagr ?? prof?.base_3y_cagr)}/yr)
                  </span>
                </span>
              ) : (
                <span className="text-slate-500">
                  Est. Annualized:{" "}
                  <strong className="text-emerald-700">
                    {formatPct(thesis?.base_3y_cagr ?? prof?.base_3y_cagr)}/yr
                  </strong>
                </span>
              )}
              {thesis?.conviction != null && (
                <span className="text-slate-500">
                  Conviction:{" "}
                  <strong className="text-slate-900">
                    {Number(thesis.conviction).toFixed(1)}/10
                  </strong>
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {!holding && onCompareInRadar && (
                <button
                  type="button"
                  onClick={() => {
                    onCompareInRadar(symbol);
                    onClose();
                  }}
                  className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                >
                  Compare vs Holdings
                </button>
              )}
              <select
                aria-label="Stock analysis model"
                value={modelOverride}
                onChange={(e) => setModelOverride(e.target.value)}
                className="max-w-[180px] rounded-lg border border-slate-200 bg-slate-50 px-2 py-1.5 text-[11px] font-medium text-slate-700"
              >
                <option value="">Default ({defaultModel})</option>
                <GeminiModelOptGroups models={geminiModels} />
              </select>
              <select
                aria-label="Stock analysis thinking level"
                value={thinkingOverride}
                onChange={(e) => setThinkingOverride(e.target.value)}
                className="rounded-lg border border-slate-200 bg-slate-50 px-2 py-1.5 text-[11px] font-medium text-slate-700"
              >
                <option value="">Thinking: {defaultThinking}</option>
                {THINKING_LEVEL_OPTIONS.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.label}
                  </option>
                ))}
              </select>
              <button
                type="button"
                disabled={refreshing || loading}
                onClick={runDeepDive}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-1.5 text-xs font-bold text-white hover:bg-emerald-700"
              >
                <RefreshCw
                  size={13}
                  className={refreshing ? "animate-spin" : ""}
                />
                {refreshing ? "Analyzing..." : "Fresh AI Analysis"}
              </button>
            </div>
          </div>
        </div>

        {/* 4 Clean Tabs */}
        <div className="flex flex-wrap gap-1.5 border-b border-slate-200 bg-white px-6 py-2">
          {(
            [
              ["outlook", "Outlook & Thesis"],
              ["trail", "Decision Trail"],
              ["valuation", "Technicals & Fundamentals"],
              [
                "lots",
                holding
                  ? `Tax Lots (${holding.lots.length}) & Sources`
                  : `Sources (${data?.evidence.length || 0})`,
              ],
            ] as const
          ).map(([k, label]) => (
            <button
              key={k}
              type="button"
              onClick={() => setTab(k)}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                tab === k
                  ? "bg-slate-900 text-white"
                  : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto px-6 py-5">
          {error && (
            <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs font-medium text-rose-800">
              {error}
            </div>
          )}

          {notice && (
            <div className="mb-4 flex items-center justify-between gap-2 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs font-semibold text-emerald-900">
              <span>{notice}</span>
              <button type="button" onClick={() => setNotice("")} aria-label="Dismiss notice">
                <X size={14} />
              </button>
            </div>
          )}

          {loading ? (
            <div className="space-y-3">
              <div className="h-24 animate-pulse rounded-xl bg-slate-200/70" />
              <div className="h-52 animate-pulse rounded-xl bg-slate-200/70" />
              <div className="h-32 animate-pulse rounded-xl bg-slate-200/70" />
            </div>
          ) : (
            data && (
              <>
                {tab === "outlook" && (
                  <div className="space-y-4">
                    {/* Executive Verdict */}
                    <div className="rounded-xl border border-slate-200 bg-white p-4">
                      <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-emerald-700">
                          <Sparkles size={13} /> Summary Verdict
                        </span>
                        <div className="flex flex-wrap items-center gap-1.5">
                          <EngineModeBadge
                            mode={thesis?.analysis_mode === "gemini_committee" ? "ai" : "deterministic"}
                            compact
                          />
                          <span className="text-[11px] font-medium text-slate-400">
                            {thesis?.analysis_mode === "gemini_committee"
                              ? `${thesis?.model_used || "Gemini AI"}${
                                  thesis?.thinking_level && thesis.thinking_level !== "off"
                                    ? ` · ${thesis.thinking_level} thinking`
                                    : ""
                                }`
                              : "Quant & Reverse-DCF"}
                          </span>
                        </div>
                      </div>
                      <p className="text-sm font-bold text-slate-900">
                        {thesis?.one_line_verdict ||
                          prof?.reasons?.join(" · ") ||
                          "Click Fresh AI Analysis to generate a full thesis."}
                      </p>
                      {thesis?.why_plain_english && (
                        <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
                          {thesis.why_plain_english}
                        </p>
                      )}
                      {thesis?.cio_note && (
                        <div className="mt-2.5 rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-700">
                          <strong>CIO Note:</strong> {thesis.cio_note}
                        </div>
                      )}
                      {data.decision_trail && (
                        <div className="mt-3 flex justify-end border-t border-slate-100 pt-2.5">
                          <button
                            type="button"
                            onClick={() => setTab("trail")}
                            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-[11px] font-bold text-white hover:bg-indigo-700"
                          >
                            <GitBranch size={12} />
                            View Decision Trail &amp; {data.decision_trail.ai_runs.length} AI Call(s)
                            <ArrowRight size={11} />
                          </button>
                        </div>
                      )}
                    </div>

                    {/* Prominent 1M / 3M / 6M / 1Y / 3Y Return Outlook */}
                    {outlook && (
                      <OutlookTable
                        outlook={outlook}
                        activeHorizon={activeHorizon}
                      />
                    )}

                    {/* Bull vs Bear */}
                    <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2">
                      <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-4">
                        <div className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-emerald-800">
                          <TrendingUp size={14} /> Bull Case
                        </div>
                        <ul className="space-y-1.5 text-xs leading-relaxed text-slate-800">
                          {(thesis?.bull_case_points || prof?.reasons || []).map(
                            (pt: string, idx: number) => (
                              <li key={idx} className="flex gap-2">
                                <span className="text-emerald-600">•</span>
                                <span>{pt}</span>
                              </li>
                            ),
                          )}
                        </ul>
                      </div>

                      <div className="rounded-xl border border-rose-200 bg-rose-50/40 p-4">
                        <div className="mb-2 flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-rose-800">
                          <AlertTriangle size={14} /> Bear Case & Risks
                        </div>
                        <ul className="space-y-1.5 text-xs leading-relaxed text-slate-800">
                          {(
                            thesis?.bear_case_points ||
                            prof?.forensic?.flags || [
                              "Valuation multiple could compress if growth slows.",
                            ]
                          ).map((pt: string, idx: number) => (
                            <li key={idx} className="flex gap-2">
                              <span className="text-rose-600">•</span>
                              <span>{pt}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    </div>

                    {/* Exit Triggers */}
                    {((thesis?.thesis_breakers?.length ?? 0) > 0 ||
                      (thesis?.catalysts?.length ?? 0) > 0) && (
                      <div className="grid grid-cols-1 gap-3.5 md:grid-cols-2">
                        {(thesis?.catalysts?.length ?? 0) > 0 && (
                          <div className="rounded-xl border border-slate-200 bg-white p-4">
                            <div className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-500">
                              Key Catalysts
                            </div>
                            <ul className="space-y-1 text-xs text-slate-700">
                              {(thesis?.catalysts || []).map((c: string, i: number) => (
                                <li key={i}>• {c}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                        {(thesis?.thesis_breakers?.length ?? 0) > 0 && (
                          <div className="rounded-xl border border-slate-200 bg-white p-4">
                            <div className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-500">
                              When to Exit
                            </div>
                            <ul className="space-y-1 text-xs text-slate-700">
                              {(thesis?.thesis_breakers || []).map((b: string, i: number) => (
                                <li key={i}>• {b}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )}

                {tab === "trail" && (
                  <StockFinalisationSequence
                    data={data}
                    activeHorizon={activeHorizon}
                  />
                )}

                {tab === "valuation" && (
                  <div className="space-y-4">
                    {/* 4-Pillar Advisory Scorecard */}
                    {prof?.pillars && (
                      <div className="rounded-xl border border-slate-200 bg-white p-4">
                        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                            4-Pillar Advisory Scorecard
                          </span>
                          <EngineModeBadge mode="deterministic" compact />
                        </div>
                        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                          {(
                            [
                              ["Technical & Trend", prof.pillars.technical, "bg-indigo-500"],
                              ["Fundamentals", prof.pillars.fundamental, "bg-emerald-500"],
                              ["Valuation", prof.pillars.valuation, "bg-sky-500"],
                              ["Smart Money", prof.pillars.smart_money, "bg-amber-500"],
                            ] as const
                          ).map(([label, pil, barCls]) => (
                            <div
                              key={label}
                              className="rounded-lg border border-slate-100 bg-slate-50 p-2.5"
                            >
                              <div className="text-[10px] font-semibold text-slate-500">
                                {label}
                              </div>
                              <div className="mt-1 flex items-baseline justify-between gap-1 tabular-nums">
                                <span className="text-lg font-extrabold text-slate-900">
                                  {Math.round(pil.score)}
                                </span>
                                <span className="text-[10px] font-bold text-slate-600">
                                  {pil.label}
                                </span>
                              </div>
                              <div className="mt-1.5 h-1.5 rounded-full bg-slate-200">
                                <div
                                  className={`h-full rounded-full ${barCls}`}
                                  style={{ width: `${Math.max(4, Math.min(100, pil.score))}%` }}
                                />
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Technical & Trend Analysis Panel */}
                    {prof?.technicals && (
                      <div className="rounded-xl border border-slate-200 bg-white p-4">
                        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                            Technical &amp; Trend Analysis
                          </span>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span
                              className={`rounded-md px-2 py-0.5 text-[10px] font-bold ${
                                prof.technicals.stage === "stage_2"
                                  ? "bg-emerald-100 text-emerald-800"
                                  : prof.technicals.stage === "stage_4"
                                    ? "bg-rose-100 text-rose-800"
                                    : prof.technicals.stage === "stage_3"
                                      ? "bg-amber-100 text-amber-800"
                                      : "bg-sky-100 text-sky-800"
                              }`}
                            >
                              {prof.technicals.stage_label}
                            </span>
                            <span
                              className={`rounded-md px-2 py-0.5 text-[10px] font-bold ${
                                prof.technicals.entry_timing.includes("Avoid")
                                  ? "bg-rose-100 text-rose-800"
                                  : prof.technicals.entry_timing.includes("Extended")
                                    ? "bg-amber-100 text-amber-800"
                                    : prof.technicals.entry_timing.includes("Pivot") ||
                                        prof.technicals.entry_timing.includes("Pullback")
                                      ? "bg-emerald-100 text-emerald-800"
                                      : "bg-slate-100 text-slate-700"
                              }`}
                            >
                              {prof.technicals.entry_timing}
                            </span>
                            <EngineModeBadge mode="deterministic" compact />
                          </div>
                        </div>

                        {/* RSI(14) Visual Gauge + MACD + Volume Accumulation */}
                        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                          <div className="rounded-lg border border-slate-100 bg-slate-50 p-2.5 text-xs tabular-nums">
                            <div className="flex justify-between text-[11px]">
                              <span className="text-slate-500">RSI (14)</span>
                              <span className="font-bold text-slate-900">
                                {prof.technicals.rsi14 != null ? prof.technicals.rsi14.toFixed(1) : "—"} ·{" "}
                                <span
                                  className={
                                    prof.technicals.rsi_zone === "Overbought"
                                      ? "text-amber-700"
                                      : prof.technicals.rsi_zone === "Oversold"
                                        ? "text-rose-600"
                                        : "text-emerald-700"
                                  }
                                >
                                  {prof.technicals.rsi_zone}
                                </span>
                              </span>
                            </div>
                            <div className="relative mt-2 h-2 rounded-full bg-gradient-to-r from-rose-200 via-emerald-200 to-amber-300">
                              {prof.technicals.rsi14 != null && (
                                <span
                                  className="absolute top-1/2 h-3.5 w-1.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-slate-900 shadow"
                                  style={{ left: `${Math.max(2, Math.min(98, prof.technicals.rsi14))}%` }}
                                />
                              )}
                            </div>
                            <div className="mt-1 flex justify-between text-[9px] text-slate-400">
                              <span>30 Oversold</span>
                              <span>50</span>
                              <span>75 Overbought</span>
                            </div>
                          </div>

                          <div className="rounded-lg border border-slate-100 bg-slate-50 p-2.5 text-xs tabular-nums">
                            <div className="text-[11px] text-slate-500">MACD (12,26,9)</div>
                            <div
                              className={`mt-1 text-sm font-bold ${
                                (prof.technicals.macd_state || "").includes("Bullish")
                                  ? "text-emerald-700"
                                  : (prof.technicals.macd_state || "").includes("Bearish")
                                    ? "text-rose-600"
                                    : "text-slate-700"
                              }`}
                            >
                              {prof.technicals.macd_state || "Neutral"}
                            </div>
                            <div className="mt-0.5 text-[10px] text-slate-500">
                              Hist:{" "}
                              {prof.technicals.macd_hist != null
                                ? `${prof.technicals.macd_hist >= 0 ? "+" : ""}${prof.technicals.macd_hist.toFixed(2)}`
                                : "—"}
                              {prof.technicals.volatility_squeeze && (
                                <span className="ml-1.5 rounded bg-indigo-100 px-1 py-0.5 font-bold text-indigo-800">
                                  VCP Squeeze
                                </span>
                              )}
                            </div>
                          </div>

                          <div className="rounded-lg border border-slate-100 bg-slate-50 p-2.5 text-xs tabular-nums">
                            <div className="text-[11px] text-slate-500">Up/Down Vol (20d)</div>
                            <div className="mt-1 text-sm font-bold text-slate-900">
                              {prof.technicals.up_down_vol_ratio_20d != null
                                ? `${prof.technicals.up_down_vol_ratio_20d.toFixed(2)}x`
                                : "—"}
                            </div>
                            <div
                              className={`mt-0.5 text-[10px] font-semibold ${
                                prof.technicals.volume_signal === "Institutional Accumulation"
                                  ? "text-emerald-700"
                                  : prof.technicals.volume_signal === "Distribution"
                                    ? "text-rose-600"
                                    : "text-slate-500"
                              }`}
                            >
                              {prof.technicals.volume_signal}
                            </div>
                          </div>
                        </div>

                        {/* Moving Average Alignment & Actionable Levels */}
                        <div className="mt-2.5 grid grid-cols-2 gap-2 text-[11px] tabular-nums sm:grid-cols-6">
                          {(
                            [
                              ["SMA 20", prof.technicals.sma20, prof.technicals.above_ma20],
                              ["SMA 50", prof.technicals.sma50, prof.technicals.above_ma50],
                              ["SMA 200", prof.technicals.sma200, prof.technicals.above_ma200],
                            ] as const
                          ).map(([lbl, val, above]) => (
                            <div key={lbl} className="rounded-lg border border-slate-100 bg-white px-2.5 py-1.5">
                              <div className="text-[10px] text-slate-400">{lbl}</div>
                              <div className="font-bold text-slate-900">
                                {val != null ? formatINR(val) : "—"}
                              </div>
                              {above != null && (
                                <div className={`text-[9px] font-bold ${above ? "text-emerald-700" : "text-rose-600"}`}>
                                  {above ? "Above" : "Below"}
                                </div>
                              )}
                            </div>
                          ))}
                          <div className="rounded-lg border border-slate-100 bg-white px-2.5 py-1.5">
                            <div className="text-[10px] text-slate-400">Support Floor</div>
                            <div className="font-bold text-emerald-700">
                              {prof.technicals.support_level != null
                                ? formatINR(prof.technicals.support_level)
                                : "—"}
                            </div>
                            <div className="text-[9px] text-slate-400">Nearest base</div>
                          </div>
                          <div className="rounded-lg border border-slate-100 bg-white px-2.5 py-1.5">
                            <div className="text-[10px] text-slate-400">52W High</div>
                            <div className="font-bold text-slate-900">
                              {prof.technicals.resistance_level != null
                                ? formatINR(prof.technicals.resistance_level)
                                : "—"}
                            </div>
                            <div className="text-[9px] text-slate-400">
                              {prof.technicals.distance_high_52w != null
                                ? `${(prof.technicals.distance_high_52w * 100).toFixed(1)}% away`
                                : "Resistance"}
                            </div>
                          </div>
                          <div className="rounded-lg border border-rose-100 bg-rose-50/40 px-2.5 py-1.5">
                            <div className="text-[10px] text-rose-500">2×ATR Stop</div>
                            <div className="font-bold text-rose-700">
                              {prof.technicals.trailing_stop_atr != null
                                ? formatINR(prof.technicals.trailing_stop_atr)
                                : "—"}
                            </div>
                            <div className="text-[9px] text-rose-500/80">Risk guide</div>
                          </div>
                        </div>
                      </div>
                    )}

                    <div className="rounded-xl border border-slate-200 bg-white p-4">
                      <div className="mb-2 flex items-center justify-between">
                        <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                          Price History ({data.prices.length} sessions)
                        </span>
                        <span className="text-xs font-semibold text-slate-600 tabular-nums">
                          1Y Return: {formatPct(prof?.features?.return_252d, true)}
                        </span>
                      </div>
                      {data.prices.length > 2 ? (
                        <div className="h-[210px] w-full">
                          <ResponsiveContainer width="100%" height="100%">
                            <AreaChart data={data.prices}>
                              <defs>
                                <linearGradient id="priceFill" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="5%" stopColor="#059669" stopOpacity={0.28} />
                                  <stop offset="95%" stopColor="#059669" stopOpacity={0.02} />
                                </linearGradient>
                              </defs>
                              <CartesianGrid vertical={false} stroke="#f1f5f9" />
                              <XAxis
                                dataKey="date"
                                tick={{ fontSize: 11 }}
                                minTickGap={50}
                              />
                              <YAxis
                                domain={["auto", "auto"]}
                                tick={{ fontSize: 11 }}
                                tickFormatter={(v) => formatINR(Number(v), true)}
                                width={66}
                              />
                              <Tooltip
                                formatter={(v: any) => formatINR(Number(v))}
                              />
                              <Area
                                dataKey="close"
                                name="Price"
                                stroke="#059669"
                                fill="url(#priceFill)"
                                strokeWidth={2}
                              />
                            </AreaChart>
                          </ResponsiveContainer>
                        </div>
                      ) : (
                        <p className="py-6 text-center text-xs text-slate-500">
                          Click Fresh AI Analysis to pull daily chart history.
                        </p>
                      )}
                    </div>

                    {prof?.reverse_dcf && (
                      <div className="rounded-xl border border-slate-200 bg-white p-4">
                        <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-500">
                            What Growth Is Priced In (Reverse-DCF)
                            <EngineModeBadge mode="deterministic" compact />
                          </span>
                          {(() => {
                            const rdcfLabel =
                              prof.pillars?.valuation?.rdcf_label ||
                              prof.reverse_dcf.label;
                            const isNegEcon = rdcfLabel.startsWith(
                              "Negative Economics",
                            );
                            return (
                              <span
                                className={`rounded-md px-2.5 py-0.5 text-xs font-bold ${
                                  isNegEcon
                                    ? "bg-rose-100 text-rose-800"
                                    : "bg-slate-100 text-slate-800"
                                }`}
                              >
                                {rdcfLabel}
                              </span>
                            );
                          })()}
                        </div>
                        <p className="text-xs leading-relaxed text-slate-600">
                          {prof.reverse_dcf.summary}
                        </p>
                        {prof.reverse_dcf.implied_growth_5y != null && (
                          <div className="mt-3 grid grid-cols-3 gap-3 text-center text-xs tabular-nums">
                            <div className="rounded-lg bg-slate-50 p-2.5">
                              <div className="text-slate-500">P/E Ratio</div>
                              <div className="mt-0.5 text-sm font-bold text-slate-900">
                                {prof.reverse_dcf.pe?.toFixed(1)}x
                              </div>
                            </div>
                            <div className="rounded-lg bg-slate-50 p-2.5">
                              <div className="text-slate-500">Implied 5Y Growth</div>
                              <div className="mt-0.5 text-sm font-bold text-slate-900">
                                {formatPct(prof.reverse_dcf.implied_growth_5y)}/yr
                              </div>
                            </div>
                            <div className="rounded-lg bg-slate-50 p-2.5">
                              <div className="text-slate-500">Observed Growth</div>
                              <div className="mt-0.5 text-sm font-bold text-emerald-700">
                                {formatPct(prof.reverse_dcf.observed_growth)}/yr
                              </div>
                            </div>
                          </div>
                        )}
                      </div>
                    )}

                    <div className="rounded-xl border border-slate-200 bg-white p-4">
                      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-500">
                          <ShieldCheck size={14} /> Business Quality &amp; Hygiene
                          <EngineModeBadge mode="deterministic" compact />
                        </span>
                        {prof?.forensic && (
                          <span
                            className={`rounded-md px-2.5 py-0.5 text-xs font-bold ${
                              prof.forensic.badge === "Clean"
                                ? "bg-emerald-100 text-emerald-800"
                                : prof.forensic.badge === "Red Flag"
                                  ? "bg-rose-100 text-rose-800"
                                  : "bg-amber-100 text-amber-800"
                            }`}
                          >
                            {prof.forensic.badge} ({prof.forensic.score}/100)
                          </span>
                        )}
                      </div>
                      <div className="grid grid-cols-2 gap-2.5 text-xs tabular-nums sm:grid-cols-3">
                        {[
                          ["ROCE", formatPct(prof?.features?.roce)],
                          ["ROE", formatPct(prof?.features?.roe)],
                          [
                            "Cash / Profit",
                            prof?.features?.cash_conversion != null
                              ? `${prof.features.cash_conversion.toFixed(2)}x`
                              : "—",
                          ],
                          ["Sales Growth YoY", formatPct(prof?.features?.revenue_growth, true)],
                          ["Profit Growth YoY", formatPct(prof?.features?.eps_growth, true)],
                          ["3Y Sales CAGR", formatPct(prof?.features?.sales_cagr_3y)],
                          ["3Y Profit CAGR", formatPct(prof?.features?.profit_cagr_3y)],
                          [
                            "Debt / Equity",
                            prof?.features?.debt_equity != null
                              ? `${prof.features.debt_equity.toFixed(2)}x`
                              : "—",
                          ],
                          ["Promoter %", formatPct(prof?.features?.promoter_ownership)],
                          [
                            "OPM YoY Δ",
                            prof?.features?.margin_delta_yoy != null
                              ? `${prof.features.margin_delta_yoy >= 0 ? "+" : ""}${(prof.features.margin_delta_yoy * 10000).toFixed(0)} bps`
                              : "—",
                          ],
                          [
                            "FII+DII QoQ Δ",
                            prof?.features?.inst_delta_qoq != null
                              ? formatPct(prof.features.inst_delta_qoq, true, 2)
                              : "—",
                          ],
                          [
                            "PEG Ratio",
                            prof?.features?.peg != null
                              ? `${Number(prof.features.peg).toFixed(2)}x`
                              : "—",
                          ],
                        ].map(([label, val]) => (
                          <div
                            key={label}
                            className="rounded-lg border border-slate-100 bg-slate-50 p-2.5"
                          >
                            <div className="text-[11px] text-slate-500">{label}</div>
                            <div className="mt-0.5 text-sm font-bold text-slate-900">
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
                    {holding && (
                      <div className="rounded-xl border border-slate-200 bg-white p-4">
                        <div className="mb-3 flex items-center justify-between">
                          <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                            Your FIFO Tax Lots
                          </span>
                          <span className="rounded-md bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
                            {holding.ltcg.badge}
                          </span>
                        </div>
                        <div className="overflow-x-auto">
                          <table className="w-full text-left text-xs tabular-nums">
                            <thead>
                              <tr className="border-b border-slate-200 text-slate-400">
                                <th className="pb-2">Buy Date</th>
                                <th className="pb-2">Qty</th>
                                <th className="pb-2">Buy Price</th>
                                <th className="pb-2">Gain/Loss</th>
                                <th className="pb-2">Term</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-slate-100">
                              {holding.lots.map((lot, idx) => (
                                <tr key={idx}>
                                  <td className="py-2">{lot.date.slice(0, 10)}</td>
                                  <td className="py-2">{lot.quantity}</td>
                                  <td className="py-2">{formatINR(lot.price)}</td>
                                  <td
                                    className={`py-2 font-semibold ${
                                      lot.unrealized_gain >= 0
                                        ? "text-emerald-700"
                                        : "text-rose-600"
                                    }`}
                                  >
                                    {formatINR(lot.unrealized_gain)}
                                  </td>
                                  <td className="py-2">
                                    {lot.term === "LTCG" ? (
                                      <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
                                        <CheckCircle2 size={12} /> LTCG ({lot.days_held}d)
                                      </span>
                                    ) : (
                                      <span className="font-semibold text-amber-700">
                                        STCG · {lot.days_to_ltcg}d left
                                      </span>
                                    )}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}

                    <div className="space-y-2.5">
                      <div className="text-xs font-bold uppercase tracking-wider text-slate-500">
                        Dated Evidence & News ({data.evidence.length})
                      </div>
                      {data.evidence.map((ev) => (
                        <div
                          key={ev.id}
                          className="rounded-xl border border-slate-200 bg-white p-3.5 text-xs"
                        >
                          <div className="mb-1 flex items-center justify-between text-[11px] text-slate-400">
                            <span>{ev.date}</span>
                            {/^https?:\/\//.test(ev.source) ? (
                              <a
                                href={ev.source}
                                target="_blank"
                                rel="noreferrer"
                                className="inline-flex items-center gap-1 font-semibold text-emerald-700 hover:underline"
                              >
                                Source <ExternalLink size={11} />
                              </a>
                            ) : (
                              <span>{ev.source}</span>
                            )}
                          </div>
                          <div className="font-semibold text-slate-900">{ev.claim}</div>
                          {ev.excerpt && ev.excerpt !== ev.claim && (
                            <p className="mt-1 text-slate-600">{ev.excerpt}</p>
                          )}
                        </div>
                      ))}
                      {data.evidence.length === 0 && (
                        <p className="rounded-xl border border-dashed border-slate-200 bg-white py-6 text-center text-xs text-slate-500">
                          No news or filing excerpts stored yet — click Fresh AI Analysis to fetch latest sources.
                        </p>
                      )}
                    </div>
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

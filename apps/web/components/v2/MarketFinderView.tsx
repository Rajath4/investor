"use client";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import {
  ArrowRight,
  ChevronDown,
  ChevronUp,
  Compass,
  RefreshCw,
  Scale,
  Search,
  Sparkles,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type {
  HoldVsSwitchComparison,
  HorizonWindow,
  MarketFinderPayload,
  MarketFinderPick,
  OverviewPayload,
  SwapRow,
  ThinkingLevel,
} from "../../lib/v2-types";
import {
  GeminiModelOptGroups,
  THINKING_LEVEL_OPTIONS,
} from "./GeminiModelOptions";
import { EngineModeBadge } from "./EngineModeBadge";
import {
  formatINR,
  formatPct,
  formatRelativeTime,
  formatSignedINR,
  runStreamedJob,
  v2Request,
  watchJobById,
  type LiveProgressState,
} from "../../lib/v2-api";

type HorizonKey = HorizonWindow;

const HORIZON_TABS: { id: HorizonKey; label: string }[] = [
  { id: "3M", label: "3 Months" },
  { id: "6M", label: "6 Months" },
  { id: "1Y", label: "1 Year" },
  { id: "3Y", label: "3 Years" },
];

const HORIZON_TITLE: Record<HorizonKey, string> = {
  "3M": "3-Month",
  "6M": "6-Month",
  "1Y": "1-Year",
  "3Y": "3-Year",
};

const HORIZON_LONG: Record<HorizonKey, string> = {
  "3M": "3 Months",
  "6M": "6 Months",
  "1Y": "1 Year",
  "3Y": "3 Years",
};

export function MarketFinderView({
  overview,
  initialCompareChallenger,
  onInspectSymbol,
  onRefresh,
}: {
  overview: OverviewPayload;
  initialCompareChallenger?: string | null;
  onInspectSymbol: (symbol: string) => void;
  onRefresh: () => Promise<void>;
}) {
  const [data, setData] = useState<MarketFinderPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [horizon, setHorizon] = useState<HorizonKey>(
    overview.settings.investment_horizon || "1Y",
  );
  const [customTicker, setCustomTicker] = useState("");
  const [modelOverride, setModelOverride] = useState("");
  const [thinkingOverride, setThinkingOverride] = useState("");
  const [ideaFilter, setIdeaFilter] = useState<"all" | "stocks" | "etfs" | "clean">("all");
  const [openAlts, setOpenAlts] = useState<Record<string, boolean>>({});
  const [showMacroSources, setShowMacroSources] = useState(false);
  const compareRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (overview.settings.investment_horizon) {
      setHorizon(overview.settings.investment_horizon);
    }
  }, [overview.settings.investment_horizon]);

  useEffect(() => {
    setSimResult(null);
  }, [horizon]);
  const [scanNotice, setScanNotice] = useState<{
    tone: "ok" | "warn";
    text: string;
  } | null>(null);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [scanJob, setScanJob] = useState<LiveProgressState>({
    active: false,
    label: "",
    progress: 0,
    message: "",
    steps: [],
  });
  const reattachChecked = useRef(false);

  useEffect(() => {
    if (!scanJob.active) {
      setElapsedSec(0);
      return;
    }
    const base = scanJob.startedAt || Date.now();
    setElapsedSec(Math.max(0, Math.floor((Date.now() - base) / 1000)));
    const id = setInterval(() => {
      setElapsedSec(Math.max(0, Math.floor((Date.now() - base) / 1000)));
    }, 1000);
    return () => clearInterval(id);
  }, [scanJob.active, scanJob.startedAt]);

  // Optional collapsible custom 2-stock comparator
  const [compareOpen, setCompareOpen] = useState(Boolean(initialCompareChallenger));
  const holdings = overview.portfolio.holdings;
  const [incumbentSym, setIncumbentSym] = useState<string>(
    holdings.length > 0 ? holdings[holdings.length - 1].symbol : "CASH",
  );
  const [challengerSym, setChallengerSym] = useState<string>(
    initialCompareChallenger || "",
  );
  const [cashSimAmt, setCashSimAmt] = useState<string>(
    String(Math.max(50000, Math.round(overview.portfolio.cash || 100000))),
  );
  const [simResult, setSimResult] = useState<HoldVsSwitchComparison | null>(null);
  const [simLoading, setSimLoading] = useState(false);
  const [simError, setSimError] = useState("");

  const loadFinder = useCallback(async () => {
    try {
      const res = await v2Request<MarketFinderPayload>("market-finder");
      setData(res);
      setError("");
      setChallengerSym((prev) => prev || res.run?.picks?.["1Y"]?.[0]?.symbol || "");
    } catch (e: any) {
      setError(e.message || "Could not load Market Finder data");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!initialCompareChallenger) return;
    setChallengerSym(initialCompareChallenger);
    setCompareOpen(true);
    setSimResult(null);
    setTimeout(
      () => compareRef.current?.scrollIntoView({ behavior: "smooth", block: "center" }),
      80,
    );
  }, [initialCompareChallenger]);

  useEffect(() => {
    loadFinder();
  }, [
    loadFinder,
    overview.settings.investment_horizon,
    overview.settings.long_term_hurdle_cagr,
    overview.settings.allow_etfs_and_cash,
  ]);

  const handleScanComplete = useCallback(
    (jobResult: any, fallbackLabel: string) => {
      if (!jobResult) return;
      if (jobResult.fallback_used) {
        setScanNotice({
          tone: "warn",
          text: `Note: ${jobResult.requested_model || "Selected model"} was unavailable (${jobResult.fallback_reason || "quota or temporary error"}). Completed using ${jobResult.model_used || "fallback model"} instead.`,
        });
      } else if (jobResult.model_used) {
        const costTxt =
          jobResult.cost_inr != null && jobResult.cost_inr > 0
            ? ` · ₹${Number(jobResult.cost_inr).toFixed(2)}`
            : "";
        setScanNotice({
          tone: "ok",
          text: `Done · ${jobResult.focus_horizon || horizon} picks updated using ${jobResult.model_used}${jobResult.thinking_level && jobResult.thinking_level !== "off" ? ` (${jobResult.thinking_level} thinking)` : ""}${costTxt}.`,
        });
      } else {
        setScanNotice({
          tone: "ok",
          text: `${fallbackLabel} complete.`,
        });
      }
    },
    [horizon],
  );

  // Re-attach to any running background market scan if user switched tabs or reloaded
  useEffect(() => {
    if (reattachChecked.current) return;
    reattachChecked.current = true;
    v2Request<{ jobs: any[] }>("api/jobs?limit=5")
      .then(async (res) => {
        const running = (res.jobs || []).find(
          (j) =>
            j.kind === "v2_market_scan" &&
            (j.status === "running" || j.status === "queued"),
        );
        if (!running) return;
        setScanJob({
          active: true,
          jobId: running.id,
          startedAt: Date.now(),
          label: "Market Scan",
          progress: running.progress ?? 10,
          message: running.message || "Resuming background scan...",
          steps: running.steps || [],
        });
        try {
          const result = await watchJobById(running.id, "Market Scan", setScanJob);
          await loadFinder();
          await onRefresh();
          handleScanComplete(result, "Market scan");
        } catch (e: any) {
          setError(e.message || "Background scan failed");
        } finally {
          setScanJob((prev) => ({ ...prev, active: false }));
        }
      })
      .catch(() => {});
  }, [handleScanComplete, loadFinder, onRefresh]);

  const handleScanMarket = async (mode: "full" | "ai_only" = "full") => {
    setError("");
    setScanNotice(null);
    const label = mode === "ai_only" ? "AI Re-Verify" : "Market Scan";
    setScanJob({
      active: true,
      startedAt: Date.now(),
      label,
      progress: 5,
      message:
        mode === "ai_only"
          ? `Vetting ${horizon} picks with ${modelOverride || overview.settings.gemini_deep_model}...`
          : `Starting ${horizon}-focused Nifty 500 + ETF scan...`,
      steps: [],
    });
    try {
      const result = await runStreamedJob(
        "jobs/market-scan",
        {
          horizon,
          model: modelOverride || undefined,
          thinking_level: (thinkingOverride || undefined) as ThinkingLevel | undefined,
          mode,
        },
        setScanJob,
      );
      await loadFinder();
      await onRefresh();
      handleScanComplete(result, label);
    } catch (e: any) {
      setError(e.message || (mode === "ai_only" ? "AI Re-Verify failed" : "Market scan failed"));
    } finally {
      setScanJob((prev) => ({ ...prev, active: false }));
    }
  };

  const handleLookupTicker = async (e: FormEvent) => {
    e.preventDefault();
    const cleaned = customTicker.trim().toUpperCase();
    if (!cleaned) return;
    setCustomTicker("");
    onInspectSymbol(cleaned.includes(":") ? cleaned : `NSE:${cleaned}`);
  };

  const baseChoices =
    data?.run?.picks?.[horizon]?.length
      ? [...data.run.picks[horizon]]
          .sort((a, b) => {
            const aTrap = a.ai_verdict === "Avoid Trap" ? 1 : 0;
            const bTrap = b.ai_verdict === "Avoid Trap" ? 1 : 0;
            return aTrap - bTrap;
          })
          .map((p) => ({
            symbol: p.symbol,
            label: `${p.trading_symbol} — ${p.company_name}${p.ai_verdict === "Avoid Trap" ? " [Avoid Trap]" : ""}`,
          }))
      : overview.radar.map((c) => ({
          symbol: c.symbol,
          label: `${c.trading_symbol} — ${c.company_name}`,
        }));

  const compareChoices =
    initialCompareChallenger &&
    !baseChoices.some((c) => c.symbol === initialCompareChallenger)
      ? [
          {
            symbol: initialCompareChallenger,
            label: `${initialCompareChallenger.split(":").pop()} (Selected)`,
          },
          ...baseChoices,
        ]
      : baseChoices;

  const effectiveChallenger = compareChoices.some(
    (c) => c.symbol === challengerSym,
  )
    ? challengerSym
    : compareChoices[0]?.symbol || "";

  const runHeadToHead = async () => {
    if (!effectiveChallenger) return;
    setSimLoading(true);
    setSimError("");
    try {
      const res = await v2Request<HoldVsSwitchComparison>("compare", {
        method: "POST",
        body: {
          incumbent_symbol: incumbentSym,
          challenger_symbol: effectiveChallenger,
          cash_amount:
            incumbentSym === "CASH" ? Number(cashSimAmt || 100000) : undefined,
          horizon,
        },
      });
      setSimResult(res);
    } catch (e: any) {
      setSimError(e.message || "Comparison failed");
    } finally {
      setSimLoading(false);
    }
  };

  const run = data?.run;
  const swapReport = data?.swaps?.[horizon];
  const picks = run?.picks?.[horizon] || [];
  const filteredPicks = picks.filter((p) => {
    if (ideaFilter === "stocks") return p.instrument_type !== "etf";
    if (ideaFilter === "etfs") return p.instrument_type === "etf";
    if (ideaFilter === "clean")
      return p.forensic.badge === "Clean" && p.ai_verdict !== "Avoid Trap";
    return true;
  });
  const heldSet = new Set(holdings.map((h) => h.symbol));

  const openCompareWith = (sym: string) => {
    setChallengerSym(sym);
    setCompareOpen(true);
    setSimResult(null);
    setTimeout(() => compareRef.current?.scrollIntoView({ behavior: "smooth", block: "center" }), 60);
  };

  return (
    <div className="space-y-6">
      {/* TOP CONTROL STRIP */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-slate-900 text-emerald-400">
              <Compass size={20} />
            </div>
            <div>
              <h1 className="text-xl font-extrabold tracking-tight text-slate-900">
                Market Finder & Swap Report
              </h1>
              <p className="mt-0.5 text-xs text-slate-500">
                {run
                  ? `Scanned ${run.scanned_ok} liquid Nifty 500 stocks & ETFs (${run.finalists} checked fundamentally) · Updated ${formatRelativeTime(run.generated_at)}`
                  : "Scans the Nifty 500, ETFs, and your watchlist to surface top 3M / 6M / 1Y / 3Y ideas and check what to swap after taxes."}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <form onSubmit={handleLookupTicker} className="relative flex items-center">
              <Search
                size={14}
                className="pointer-events-none absolute left-3 text-slate-400"
              />
              <input
                type="text"
                value={customTicker}
                onChange={(e) => setCustomTicker(e.target.value.toUpperCase())}
                placeholder="Open any NSE/BSE ticker..."
                className="w-[195px] rounded-xl border border-slate-200 bg-slate-50 py-2 pr-3 pl-8 text-xs font-medium text-slate-900 placeholder:text-slate-400 focus:border-slate-400 focus:bg-white focus:outline-none"
              />
            </form>

            {run && (
              <button
                type="button"
                disabled={scanJob.active}
                onClick={() => handleScanMarket("ai_only")}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-bold text-slate-800 shadow-2xs hover:bg-slate-50"
                title="Re-vet already scanned finalists for this timeframe using the selected AI model & thinking level"
              >
                <Sparkles size={14} className="text-emerald-600" />
                AI Re-Verify ({horizon})
              </button>
            )}

            <button
              type="button"
              disabled={scanJob.active}
              onClick={() => handleScanMarket("full")}
              className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-bold text-white shadow-xs hover:bg-emerald-700"
            >
              <RefreshCw
                size={14}
                className={scanJob.active ? "animate-spin" : ""}
              />
              {scanJob.active
                ? scanJob.label === "AI Re-Verify"
                  ? "Vetting Picks..."
                  : "Scanning Market..."
                : run
                  ? `Re-Scan Market (${horizon})`
                  : `Scan Whole Market (${horizon})`}
            </button>
          </div>
        </div>

        {/* AI Stock Picker Model & Thinking Controls */}
        <div className="mt-3 flex flex-wrap items-center gap-2.5 border-t border-slate-100 pt-3 text-[11px]">
          <span className="font-bold text-slate-500 uppercase tracking-wider text-[10px]">
            Market Discovery AI:
          </span>
          <label className="inline-flex items-center gap-1.5 text-slate-600">
            <span className="font-semibold">Model</span>
            <select
              aria-label="Market Finder model"
              value={modelOverride}
              onChange={(e) => setModelOverride(e.target.value)}
              className="max-w-[240px] rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-800"
            >
              <option value="">
                Default ({overview.settings.gemini_deep_model})
              </option>
              <GeminiModelOptGroups models={overview.gemini_models} />
            </select>
          </label>
          <label className="inline-flex items-center gap-1.5 text-slate-600">
            <span className="font-semibold">Thinking</span>
            <select
              aria-label="Market Finder thinking level"
              value={thinkingOverride}
              onChange={(e) => setThinkingOverride(e.target.value)}
              className="rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] font-medium text-slate-800"
            >
              <option value="">
                Default ({overview.settings.gemini_thinking_level || "off"})
              </option>
              {THINKING_LEVEL_OPTIONS.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.label}
                </option>
              ))}
            </select>
          </label>
          <span className="text-slate-400">
            Deep scans prioritize the active <strong>{horizon}</strong> timeframe (34 finalists).
          </span>
        </div>

        {/* Live Scan Progress Bar */}
        {scanJob.active && (
          <div className="mt-4 rounded-xl border border-emerald-300 bg-emerald-50/60 p-3.5">
            <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="inline-flex items-center gap-2 font-semibold text-slate-900">
                <RefreshCw size={13} className="animate-spin text-emerald-700" />
                {scanJob.message}
              </span>
              <span className="font-bold text-emerald-800 tabular-nums">
                {scanJob.progress}% · {elapsedSec}s elapsed
              </span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-white">
              <div
                className="h-full rounded-full bg-emerald-600 transition-all duration-300"
                style={{ width: `${Math.max(5, scanJob.progress)}%` }}
              />
            </div>
            {scanJob.steps?.length > 0 && (
              <div className="mt-2 space-y-0.5 text-[11px] text-slate-600">
                {scanJob.steps.slice(-3).map((st, idx) => (
                  <div key={idx} className="flex justify-between gap-2 tabular-nums">
                    <span className="truncate">{st.message}</span>
                    <span className="text-slate-400">{st.progress}%</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {scanNotice && !scanJob.active && (
          <div
            role="status"
            className={`mt-4 flex items-start justify-between gap-3 rounded-xl border px-4 py-2.5 text-xs font-medium ${
              scanNotice.tone === "warn"
                ? "border-amber-300 bg-amber-50 text-amber-950"
                : "border-emerald-200 bg-emerald-50 text-emerald-900"
            }`}
          >
            <span>{scanNotice.text}</span>
            <button
              type="button"
              onClick={() => setScanNotice(null)}
              className="shrink-0 font-bold opacity-70 hover:opacity-100"
            >
              ×
            </button>
          </div>
        )}

        {error && (
          <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs font-medium text-rose-800">
            {error}
          </div>
        )}

        {/* Horizon Tabs */}
        {run && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
            <div className="flex items-center gap-1 rounded-xl bg-slate-100 p-1">
              {HORIZON_TABS.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setHorizon(t.id)}
                  className={`rounded-lg px-4 py-1.5 text-xs font-bold transition ${
                    horizon === t.id
                      ? "bg-white text-slate-900 shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>

            {swapReport && swapReport.rows.length > 0 && (
              <div className="text-xs font-semibold text-slate-600 tabular-nums">
                {swapReport.swaps_recommended === 0 ? (
                  <span className="text-emerald-700">
                    All holdings look worth keeping for {horizon}
                  </span>
                ) : (
                  <span className="text-indigo-700">
                    {swapReport.swaps_recommended} swap idea(s) · Est. net edge{" "}
                    {formatSignedINR(swapReport.total_net_edge_inr)}
                  </span>
                )}
              </div>
            )}
          </div>
        )}

        {/* Market Breadth & Sector Leadership Strip */}
        {run?.market_pulse && (
          <div className="mt-3 flex flex-wrap items-center gap-3 rounded-xl border border-slate-200 bg-slate-50/80 px-3.5 py-2 text-[11px] tabular-nums">
            <span className="inline-flex items-center gap-1.5 font-semibold text-slate-700">
              Market Breadth:
              <strong
                className={
                  run.market_pulse.regime === "Bullish"
                    ? "text-emerald-700"
                    : run.market_pulse.regime === "Weak"
                      ? "text-rose-600"
                      : "text-amber-700"
                }
              >
                {Math.round(run.market_pulse.breadth_above_ma200_pct * 100)}% above 200-DMA ({run.market_pulse.regime})
              </strong>
            </span>
            <span className="text-slate-300">|</span>
            <span className="text-slate-600">
              Median 3M:{" "}
              <strong className={run.market_pulse.median_3m_return >= 0 ? "text-emerald-700" : "text-rose-600"}>
                {formatPct(run.market_pulse.median_3m_return, true, 1)}
              </strong>
            </span>
            {run.market_pulse.leading_sectors.length > 0 && (
              <>
                <span className="text-slate-300">|</span>
                <span className="text-slate-600">
                  Leading:{" "}
                  <strong className="text-slate-800">
                    {run.market_pulse.leading_sectors
                      .map((s) => `${s.sector} (${formatPct(s.median_3m_return, true, 0)})`)
                      .join(" · ")}
                  </strong>
                </span>
              </>
            )}
          </div>
        )}
      </section>

      {/* EMPTY STATE BEFORE FIRST SCAN */}
      {!loading && !run && !scanJob.active && (
        <section className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center">
          <Compass size={32} className="mx-auto text-emerald-600" />
          <h2 className="mt-3 text-lg font-bold text-slate-900">
            Find the best stocks & ETFs across the Indian market
          </h2>
          <p className="mx-auto mt-1.5 max-w-xl text-sm text-slate-600">
            Runs a fast two-stage scan over liquid Nifty 500 stocks and strategic ETFs — ranking the best options for <strong>3 months</strong>, <strong>6 months</strong>, <strong>1 year</strong>, and <strong>3 years</strong>, and checking whether any swap beats keeping your current holdings after taxes and charges.
          </p>
          <button
            type="button"
            onClick={() => handleScanMarket("full")}
            className="mt-5 inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-5 py-2.5 text-sm font-bold text-white hover:bg-emerald-700"
          >
            <Sparkles size={16} /> Scan Whole Market ({horizon})
          </button>
        </section>
      )}

      {/* PLAIN-ENGLISH MARKET NOTE */}
      {run?.memo && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1 rounded-md bg-slate-900 px-2.5 py-0.5 text-[11px] font-bold text-white">
                <Sparkles size={11} className="text-emerald-400" /> Market Note
              </span>
              <EngineModeBadge mode={run.memo.mode === "gemini" ? "ai" : "deterministic"} compact />
              <span className="text-sm font-bold text-slate-900">
                {run.memo.headline}
              </span>
            </div>
            {(run.memo.model_used || run.memo.focus_horizon) && (
              <div className="flex flex-wrap items-center gap-1.5">
                {run.memo.fallback_used && run.memo.requested_model && (
                  <span
                    className="rounded-lg border border-amber-200 bg-amber-50 px-2 py-1 text-[10px] font-semibold text-amber-900"
                    title={run.memo.fallback_reason || "Requested model unavailable"}
                  >
                    Fallback from {run.memo.requested_model}
                  </span>
                )}
                <span className="rounded-lg bg-slate-100 px-2.5 py-1 text-[11px] font-semibold text-slate-600 tabular-nums">
                  {run.memo.model_used === "local-quant"
                    ? "Quant & Forensic Engine"
                    : run.memo.model_used || "Quant & Forensic Engine"}
                  {run.memo.thinking_level && run.memo.thinking_level !== "off"
                    ? ` · ${run.memo.thinking_level} thinking`
                    : ""}
                  {run.memo.focus_horizon ? ` · ${run.memo.focus_horizon}` : ""}
                  {run.memo.cost_inr != null && run.memo.cost_inr > 0
                    ? ` · ₹${run.memo.cost_inr.toFixed(2)}`
                    : ""}
                </span>
              </div>
            )}
          </div>
          <p className="mt-2 text-sm leading-relaxed text-slate-600">
            {run.memo.by_horizon?.[horizon] || run.memo.summary}
          </p>
          {run.memo.swap_verdict && (
            <div className="mt-3 rounded-xl border border-emerald-200 bg-emerald-50/70 px-3.5 py-2 text-xs font-medium text-emerald-950">
              <strong className="font-bold">Swap Verdict:</strong> {run.memo.swap_verdict}
            </div>
          )}
          {((run.memo.macro_tailwinds && run.memo.macro_tailwinds.length > 0) ||
            (run.memo.beneficiary_sectors && run.memo.beneficiary_sectors.length > 0)) && (
            <div className="mt-3 rounded-xl border border-slate-200 bg-slate-50/80 p-3.5 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  Policy, Trade & Market Drivers
                </span>
                {run.memo.beneficiary_sectors && run.memo.beneficiary_sectors.length > 0 && (
                  <div className="flex flex-wrap gap-1">
                    {run.memo.beneficiary_sectors.map((sec) => (
                      <span
                        key={sec}
                        className="rounded-md bg-indigo-50 border border-indigo-200 px-2 py-0.5 text-[10px] font-semibold text-indigo-800"
                      >
                        {sec}
                      </span>
                    ))}
                  </div>
                )}
              </div>
              {run.memo.macro_tailwinds && run.memo.macro_tailwinds.length > 0 && (
                <ul className="mt-2 space-y-1 text-[11px] leading-snug text-slate-700">
                  {run.memo.macro_tailwinds.map((tw, i) => (
                    <li key={i} className="flex gap-1.5">
                      <span className="text-emerald-600 font-bold">•</span>
                      <span>{tw}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
          {run.memo.cautions?.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              {run.memo.cautions.map((c, i) => (
                <span
                  key={i}
                  className="rounded-lg bg-amber-50 border border-amber-200 px-2.5 py-1 text-[11px] font-medium text-amber-900"
                >
                  {c}
                </span>
              ))}
            </div>
          )}
          <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-slate-100 pt-2.5 text-[10px]">
            <span className="font-bold uppercase tracking-wider text-slate-400">
              Roles Used:
            </span>
            <span className="rounded-md border border-emerald-200 bg-emerald-50 px-1.5 py-0.5 font-semibold text-emerald-800">
              Quant &amp; Forensic Engine
            </span>
            {run.memo.mode === "gemini" &&
              [
                "Macro & Policy Strategist",
                "Fundamental Screener",
                "Risk & Trap Detector",
                "Swap & Tax Strategist",
              ].map((roleName) => (
                <span
                  key={roleName}
                  className="rounded-md border border-sky-200 bg-sky-50 px-1.5 py-0.5 font-semibold text-sky-800"
                >
                  {roleName}
                </span>
              ))}
            <span className="rounded-md border border-emerald-200 bg-emerald-50 px-1.5 py-0.5 font-semibold text-emerald-800">
              After-Tax Switch &amp; LTCG Engine
            </span>
          </div>
          {run.macro_catalysts?.headlines && run.macro_catalysts.headlines.length > 0 && (
            <div className="mt-3 border-t border-slate-100 pt-2.5">
              <button
                type="button"
                onClick={() => setShowMacroSources((v) => !v)}
                className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-slate-600 hover:text-slate-900"
              >
                {showMacroSources ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                Live News & Policy Sources ({run.macro_catalysts.headlines.length})
              </button>
              {showMacroSources && (
                <div className="mt-2 grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                  {run.macro_catalysts.headlines.map((h, hi) =>
                    h.url && /^https?:\/\//.test(h.url) ? (
                      <a
                        key={hi}
                        href={h.url}
                        target="_blank"
                        rel="noreferrer"
                        className="flex items-start gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2 text-[11px] text-slate-700 hover:border-slate-300 hover:bg-white"
                      >
                        <span className="shrink-0 rounded bg-slate-200 px-1.5 py-0.5 text-[9px] font-bold uppercase text-slate-700">
                          {h.bucket || "news"}
                        </span>
                        <span className="line-clamp-2 leading-snug">{h.title}</span>
                      </a>
                    ) : (
                      <div
                        key={hi}
                        className="flex items-start gap-2 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-2 text-[11px] text-slate-700"
                      >
                        <span className="shrink-0 rounded bg-slate-200 px-1.5 py-0.5 text-[9px] font-bold uppercase text-slate-700">
                          {h.bucket || "news"}
                        </span>
                        <span className="line-clamp-2 leading-snug">{h.title}</span>
                      </div>
                    ),
                  )}
                </div>
              )}
            </div>
          )}
        </section>
      )}

      {/* REPORT 1: SWAP REPORT */}
      {run && swapReport && (swapReport.rows.length > 0 || swapReport.cash) && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="mb-4 flex flex-wrap items-start justify-between gap-2">
            <div>
              <h2 className="flex flex-wrap items-center gap-2 text-lg font-bold text-slate-900">
                Swap Report · {HORIZON_TITLE[horizon]} View
                <EngineModeBadge
                  mode={run.memo?.mode === "gemini" ? "hybrid" : "deterministic"}
                  compact
                />
              </h2>
              <p className="text-xs text-slate-500">
                Compares each holding against the strongest market replacement after exact FIFO capital gains tax and Groww charges.
              </p>
            </div>
            {swapReport.strategy && (
              <div className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] text-slate-700 max-w-md">
                <div className="flex flex-wrap items-center gap-1.5 font-bold text-slate-900">
                  <span>Strategy: {swapReport.strategy.name}</span>
                  <span
                    className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                      swapReport.strategy.exit_tax === "STCG"
                        ? "bg-amber-100 text-amber-900"
                        : "bg-emerald-100 text-emerald-800"
                    }`}
                  >
                    Exit: {swapReport.exit_tax_type || swapReport.strategy.exit_tax}
                  </span>
                </div>
                <p className="mt-0.5 text-slate-500">
                  {swapReport.strategy.summary}
                </p>
              </div>
            )}
          </div>

          {swapReport.cash && (
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/70 p-4 text-xs tabular-nums">
              <div>
                <span className="rounded-md bg-emerald-700 px-2 py-0.5 text-[10px] font-bold uppercase text-white">
                  {swapReport.cash.verdict === "DEPLOY" ? "Deploy Cash Idea" : "Hold Cash"}
                </span>
                <div className="mt-1.5 text-sm font-bold text-slate-900">
                  {formatINR(swapReport.cash.cash)} available → Top {horizon} pick:{" "}
                  <button
                    type="button"
                    onClick={() => onInspectSymbol(swapReport.cash!.candidate.symbol)}
                    className="text-emerald-800 underline hover:text-emerald-950"
                  >
                    {swapReport.cash.candidate.trading_symbol}
                  </button>
                </div>
                <p className="mt-0.5 text-slate-600">
                  {swapReport.cash.candidate.why_now}
                </p>
              </div>
              <div className="flex gap-4 text-right">
                <div>
                  <div className="text-[10px] uppercase text-slate-500">Worst</div>
                  <div className="font-bold text-rose-600">
                    {formatSignedINR(swapReport.cash.worst_inr, true)}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] uppercase text-slate-500">Likely</div>
                  <div className="font-bold text-slate-900">
                    {formatSignedINR(swapReport.cash.likely_gain_inr, true)}
                  </div>
                </div>
                <div>
                  <div className="text-[10px] uppercase text-slate-500">Best</div>
                  <div className="font-bold text-emerald-700">
                    {formatSignedINR(swapReport.cash.best_inr, true)}
                  </div>
                </div>
              </div>
            </div>
          )}

          {swapReport.rows.length > 0 && (
            <div className="space-y-3">
              {swapReport.rows.map((row: SwapRow) => {
                const verdictStyle =
                  row.verdict === "SWAP"
                    ? "bg-indigo-600 text-white"
                    : row.verdict === "WAIT_THEN_SWAP"
                      ? "bg-amber-500 text-slate-950"
                      : "bg-slate-100 text-slate-700";
                const verdictLabel =
                  row.verdict === "WAIT_THEN_SWAP"
                    ? `WAIT ${row.wait_days}d THEN SWAP`
                    : row.verdict;
                return (
                  <div
                    key={row.holding.symbol}
                    className="rounded-xl border border-slate-200 bg-slate-50/70 p-4"
                  >
                    <div className="grid grid-cols-1 items-center gap-3 lg:grid-cols-12">
                      {/* Current Holding */}
                      <button
                        type="button"
                        onClick={() => onInspectSymbol(row.holding.symbol)}
                        className="rounded-lg border border-slate-200 bg-white p-3 text-left hover:border-slate-400 lg:col-span-4"
                      >
                        <div className="flex items-center justify-between">
                          <span className="text-[11px] font-bold uppercase text-slate-400">
                            Your Holding
                          </span>
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-600">
                            {row.holding.ltcg_badge}
                          </span>
                        </div>
                        <div className="mt-1 flex items-baseline justify-between">
                          <span className="text-sm font-bold text-slate-900">
                            {row.holding.trading_symbol}
                          </span>
                          <span className="text-xs font-semibold text-slate-700 tabular-nums">
                            {formatINR(row.holding.market_value)}
                          </span>
                        </div>
                        <div className="mt-1.5 flex gap-3 text-[11px] tabular-nums">
                          <span className="text-rose-600">
                            W: {formatPct(row.holding.bear, true, 0)}
                          </span>
                          <span className="font-bold text-slate-900">
                            L: {formatPct(row.holding.base, true, 0)}
                          </span>
                          <span className="text-emerald-700">
                            B: {formatPct(row.holding.bull, true, 0)}
                          </span>
                        </div>
                      </button>

                      <div className="flex justify-center text-slate-400 lg:col-span-1">
                        <ArrowRight size={18} />
                      </div>

                      {/* Best Replacement */}
                      {row.best ? (
                        <button
                          type="button"
                          onClick={() => onInspectSymbol(row.best!.symbol)}
                          className="rounded-lg border border-emerald-200 bg-white p-3 text-left hover:border-emerald-400 lg:col-span-4"
                        >
                          <div className="flex items-center justify-between">
                            <span className="text-[11px] font-bold uppercase text-emerald-700">
                              Best Replacement
                            </span>
                            <span className="text-[11px] font-semibold text-slate-500 tabular-nums">
                              {Math.round(row.best.prob_beat * 100)}% chance to beat
                            </span>
                          </div>
                          <div className="mt-1 flex items-baseline justify-between gap-2">
                            <span className="text-sm font-bold text-slate-900">
                              {row.best.trading_symbol}
                            </span>
                            <span className="text-xs font-semibold text-slate-700 tabular-nums">
                              {row.best.buy_qty && row.best.buy_qty > 0
                                ? `Buy ~${row.best.buy_qty} sh (${formatINR(row.best.buy_notional_inr)})`
                                : formatINR(row.best.price)}
                            </span>
                          </div>
                          <div className="mt-1.5 flex items-center justify-between text-[11px] tabular-nums">
                            <div className="flex gap-3">
                              <span className="text-rose-600">
                                W: {formatPct(row.best.bear, true, 0)}
                              </span>
                              <span className="font-bold text-slate-900">
                                L: {formatPct(row.best.base, true, 0)}
                              </span>
                              <span className="text-emerald-700">
                                B: {formatPct(row.best.bull, true, 0)}
                              </span>
                            </div>
                            <span className="text-[10px] text-slate-400">
                              @ {formatINR(row.best.price)}
                            </span>
                          </div>
                        </button>
                      ) : (
                        <div className="rounded-lg border border-slate-200 bg-white p-3 text-xs text-slate-500 lg:col-span-4">
                          No stronger candidate found
                        </div>
                      )}

                      {/* Verdict & After-Tax Edge */}
                      <div className="flex flex-col items-start gap-1.5 lg:col-span-3 lg:items-end lg:text-right">
                        <span
                          className={`rounded-lg px-3 py-1 text-xs font-bold tracking-wide ${verdictStyle}`}
                        >
                          {verdictLabel}
                        </span>
                        {row.best && (
                          <div className="space-y-0.5 text-[11px] text-slate-600 tabular-nums">
                            <div>
                              Tax {formatINR(row.best.tax_inr)} · Fees {formatINR(row.best.charges_inr)}
                            </div>
                            {row.best.keep_terminal_inr != null && row.best.swap_terminal_inr != null && (
                              <div className="text-slate-500">
                                Keep {formatINR(row.best.keep_terminal_inr, true)} → Swap{" "}
                                <strong className="text-slate-900">
                                  {formatINR(row.best.swap_terminal_inr, true)}
                                </strong>
                              </div>
                            )}
                            <div>
                              Net Edge:{" "}
                              <strong
                                className={
                                  row.best.net_edge_inr >= 0
                                    ? "text-emerald-700"
                                    : "text-rose-600"
                                }
                              >
                                {formatSignedINR(row.best.net_edge_inr)}
                              </strong>
                            </div>
                          </div>
                        )}
                      </div>
                    </div>
                    <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
                      <p className="text-xs text-slate-600">{row.reason}</p>
                      {row.alternatives && row.alternatives.length > 0 && (
                        <button
                          type="button"
                          onClick={() =>
                            setOpenAlts((prev) => ({
                              ...prev,
                              [row.holding.symbol]: !prev[row.holding.symbol],
                            }))
                          }
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-slate-600 hover:bg-slate-100"
                        >
                          {openAlts[row.holding.symbol] ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                          Other options ({row.alternatives.length})
                        </button>
                      )}
                    </div>

                    {openAlts[row.holding.symbol] && row.alternatives && row.alternatives.length > 0 && (
                      <div className="mt-3 grid grid-cols-1 gap-2 border-t border-slate-200 pt-3 sm:grid-cols-2">
                        {row.alternatives.map((alt) => (
                          <div
                            key={alt.symbol}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-[11px] tabular-nums"
                          >
                            <div>
                              <button
                                type="button"
                                onClick={() => onInspectSymbol(alt.symbol)}
                                className="font-bold text-slate-900 hover:text-emerald-700 hover:underline"
                              >
                                {alt.trading_symbol}
                              </button>{" "}
                              <span className="text-slate-500">
                                {alt.buy_qty && alt.buy_qty > 0 ? `· ~${alt.buy_qty} sh` : ""} @ {formatINR(alt.price)}
                              </span>
                              <div className="mt-0.5 flex gap-2 text-[10px]">
                                <span className="text-rose-600">W {formatPct(alt.bear, true, 0)}</span>
                                <span className="font-bold text-slate-800">L {formatPct(alt.base, true, 0)}</span>
                                <span className="text-emerald-700">B {formatPct(alt.bull, true, 0)}</span>
                              </div>
                            </div>
                            <div className="flex items-center gap-2">
                              <strong className={alt.net_edge_inr >= 0 ? "text-emerald-700" : "text-rose-600"}>
                                {formatSignedINR(alt.net_edge_inr)}
                              </strong>
                              <button
                                type="button"
                                onClick={() => openCompareWith(alt.symbol)}
                                className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] font-semibold text-slate-700 hover:bg-slate-100"
                              >
                                Compare
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </section>
      )}

      {/* REPORT 2: TOP MARKET PICKS FOR SELECTED HORIZON */}
      {run && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-xs">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="flex flex-wrap items-center gap-2 text-lg font-bold text-slate-900">
                Top {filteredPicks.length} Ideas for Next {HORIZON_LONG[horizon]}
                <EngineModeBadge
                  mode={run.memo?.mode === "gemini" ? "hybrid" : "deterministic"}
                  compact
                />
              </h2>
              <p className="text-xs text-slate-500">
                Click any stock for its Decision Trail, per-call AI trace, and 1M–3Y outlook.
              </p>
            </div>
            {picks.length > 0 && (
              <div className="flex items-center gap-1 rounded-xl bg-slate-100 p-1">
                {(
                  [
                    ["all", "All"],
                    ["stocks", "Stocks"],
                    ["etfs", "ETFs"],
                    ["clean", "Clean Only"],
                  ] as const
                ).map(([fk, label]) => (
                  <button
                    key={fk}
                    type="button"
                    onClick={() => setIdeaFilter(fk)}
                    className={`rounded-lg px-3 py-1 text-[11px] font-semibold transition ${
                      ideaFilter === fk
                        ? "bg-white text-slate-900 shadow-2xs"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            )}
          </div>

          {filteredPicks.length === 0 ? (
            <p className="rounded-xl border border-dashed border-slate-200 py-8 text-center text-xs text-slate-500">
              {picks.length > 0
                ? "No ideas match this filter."
                : horizon === "3Y"
                  ? "Click Re-Scan Market above to populate 3-Year picks."
                  : "No ideas passed quality and return checks for this timeframe."}
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs tabular-nums">
                <thead>
                  <tr className="border-b border-slate-200 text-[11px] font-bold uppercase tracking-wider text-slate-400">
                    <th className="pb-2.5 pr-2">Stock / ETF</th>
                    <th className="pb-2.5 pr-2 text-right">Price</th>
                    <th className="pb-2.5 pr-2 text-right">Worst</th>
                    <th className="pb-2.5 pr-2 text-right">Likely</th>
                    <th className="pb-2.5 pr-2 text-right">Best</th>
                    <th className="pb-2.5 pr-5 text-right">Win</th>
                    <th className="pb-2.5 pr-2">Quality & Risk</th>
                    <th className="pb-2.5 pr-2">AI Thesis / Why</th>
                    <th className="pb-2.5 text-right">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredPicks.map((p: MarketFinderPick) => (
                    <tr
                      key={p.symbol}
                      onClick={() => onInspectSymbol(p.symbol)}
                      className="group cursor-pointer transition hover:bg-slate-50"
                    >
                      <td className="py-3 pr-2 align-top">
                        <div className="flex flex-wrap items-center gap-1">
                          <span className="text-sm font-bold text-slate-900 group-hover:text-emerald-700">
                            {p.trading_symbol}
                          </span>
                          {p.instrument_type === "etf" && (
                            <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-bold text-indigo-700">
                              ETF
                            </span>
                          )}
                          {heldSet.has(p.symbol) && (
                            <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-bold text-emerald-800">
                              OWNED
                            </span>
                          )}
                        </div>
                        <div className="max-w-[155px] truncate text-[11px] text-slate-500">
                          {p.company_name}
                        </div>
                        {p.ai_verdict && (
                          <div className="mt-1">
                            <span
                              className={`inline-block rounded px-1.5 py-0.5 text-[10px] font-bold ${
                                p.ai_verdict === "Top Buy"
                                  ? "bg-emerald-600 text-white"
                                  : p.ai_verdict === "Strong Buy"
                                    ? "bg-emerald-100 text-emerald-800"
                                    : p.ai_verdict === "Avoid Trap"
                                      ? "bg-rose-100 text-rose-800"
                                      : "bg-slate-200 text-slate-700"
                              }`}
                            >
                              {p.ai_verdict}
                              {p.ai_conviction != null ? ` ${p.ai_conviction.toFixed(1)}` : ""}
                            </span>
                          </div>
                        )}
                      </td>
                      <td className="py-3 pr-2 text-right align-top font-semibold text-slate-900 whitespace-nowrap">
                        {formatINR(p.price)}
                      </td>
                      <td className="py-3 pr-2 text-right align-top font-semibold text-rose-600 whitespace-nowrap">
                        {formatPct(p.horizon_bear, true, 0)}
                      </td>
                      <td className="py-3 pr-2 text-right align-top font-bold text-slate-900 whitespace-nowrap">
                        {formatPct(p.horizon_base, true, 0)}
                      </td>
                      <td className="py-3 pr-2 text-right align-top font-semibold text-emerald-700 whitespace-nowrap">
                        {formatPct(p.horizon_bull, true, 0)}
                      </td>
                      <td className="py-3 pr-5 text-right align-top whitespace-nowrap">
                        <span className="rounded-md bg-emerald-50 px-1.5 py-0.5 font-semibold text-emerald-800">
                          {Math.round(p.prob_gain * 100)}%
                        </span>
                      </td>
                      <td className="py-3 pr-2 align-top">
                        <div className="flex flex-wrap gap-1 text-[10px]">
                          <span
                            className={`rounded px-1.5 py-0.5 font-semibold whitespace-nowrap ${
                              p.forensic.badge === "Clean"
                                ? "bg-emerald-50 text-emerald-700"
                                : "bg-amber-50 text-amber-800"
                            }`}
                          >
                            {p.forensic.badge} ({p.forensic.score})
                          </span>
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 font-semibold text-slate-600">
                            {p.reverse_dcf.label}
                          </span>
                        </div>
                        <div className="mt-1 flex flex-wrap gap-x-2 gap-y-0.5 text-[10px] text-slate-500">
                          {p.roce != null && p.roce > 0 && (
                            <span>ROCE {(p.roce * 100).toFixed(0)}%</span>
                          )}
                          {(p.pe ?? p.reverse_dcf?.pe) != null && (
                            <span>P/E {Number(p.pe ?? p.reverse_dcf.pe).toFixed(0)}</span>
                          )}
                          {p.max_drawdown != null && (
                            <span>Drop {(p.max_drawdown * 100).toFixed(0)}%</span>
                          )}
                        </div>
                        {p.technicals?.stage_label && (
                          <div className="mt-1 flex flex-wrap gap-1 text-[9px] font-bold">
                            <span
                              className={`rounded px-1.5 py-0.5 ${
                                p.technicals.stage === "stage_2"
                                  ? "bg-emerald-50 text-emerald-700 border border-emerald-200"
                                  : p.technicals.stage === "stage_4"
                                    ? "bg-rose-50 text-rose-700 border border-rose-200"
                                    : "bg-slate-100 text-slate-600"
                              }`}
                            >
                              {p.technicals.stage_label.replace(" / Accumulation", "").replace(" / Distribution", "")}
                            </span>
                            {p.technicals.rsi14 != null && (
                              <span className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-700">
                                RSI {p.technicals.rsi14.toFixed(0)}
                              </span>
                            )}
                            {p.technicals.entry_timing && (
                              <span
                                className={`rounded px-1.5 py-0.5 ${
                                  p.technicals.entry_timing.includes("Extended")
                                    ? "bg-amber-50 text-amber-800 border border-amber-200"
                                    : p.technicals.entry_timing.includes("Avoid")
                                      ? "bg-rose-50 text-rose-700 border border-rose-200"
                                      : "bg-indigo-50 text-indigo-700 border border-indigo-200"
                                }`}
                              >
                                {p.technicals.entry_timing
                                  .replace(" — Wait for Pullback", "")
                                  .replace(" to Support", "")
                                  .replace("Near ", "")}
                              </span>
                            )}
                          </div>
                        )}
                        {p.catalyst_tags && p.catalyst_tags.length > 0 && (
                          <div className="mt-1 flex flex-wrap gap-1">
                            {p.catalyst_tags.map((tag) => (
                              <span
                                key={tag}
                                className={`rounded px-1.5 py-0.5 text-[9px] font-bold ${
                                  tag === "Risk Alert"
                                    ? "bg-rose-50 text-rose-700 border border-rose-200"
                                    : "bg-sky-50 text-sky-800 border border-sky-200"
                                }`}
                              >
                                {tag}
                              </span>
                            ))}
                          </div>
                        )}
                      </td>
                      <td className="py-3 pr-2 align-top">
                        <div className="min-w-[140px] max-w-[210px] text-[11px] leading-snug text-slate-600">
                          {p.ai_thesis || p.why_now}
                        </div>
                        {p.news_catalyst &&
                          p.news_catalyst.toLowerCase() !== "no major fresh headline" && (
                            <div className="mt-1 max-w-[210px] text-[10px] font-medium text-sky-800">
                              Catalyst: {p.news_catalyst}
                            </div>
                          )}
                        {p.key_risk && (
                          <div className="mt-1 max-w-[210px] text-[10px] font-medium text-rose-600/90">
                            Risk: {p.key_risk}
                          </div>
                        )}
                        {p.recent_news?.[0]?.title &&
                          p.recent_news[0].url &&
                          /^https?:\/\//.test(p.recent_news[0].url) && (
                            <a
                              href={p.recent_news[0].url}
                              target="_blank"
                              rel="noreferrer"
                              onClick={(e) => e.stopPropagation()}
                              className="mt-1 block max-w-[210px] truncate text-[10px] text-slate-400 underline hover:text-slate-700"
                              title={p.recent_news[0].title}
                            >
                              {p.recent_news[0].title}
                            </a>
                          )}
                      </td>
                      <td className="py-3 text-right align-top whitespace-nowrap">
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            openCompareWith(p.symbol);
                          }}
                          className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:border-slate-400 hover:bg-slate-50"
                        >
                          Compare
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {/* COLLAPSIBLE CUSTOM 2-STOCK COMPARE TOOL */}
      <section ref={compareRef} className="rounded-2xl border border-slate-200 bg-white shadow-2xs">
        <button
          type="button"
          onClick={() => setCompareOpen((v) => !v)}
          className="flex w-full items-center justify-between px-5 py-3.5 text-left hover:bg-slate-50 rounded-2xl"
        >
          <span className="inline-flex items-center gap-2 text-xs font-bold text-slate-700">
            <Scale size={15} className="text-slate-500" />
            Compare any 2 stocks ({HORIZON_TITLE[horizon]} After-Tax Simulator)
          </span>
          {compareOpen ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
        </button>

        {compareOpen && (
          <div className="border-t border-slate-100 p-5">
            {compareChoices.length === 0 ? (
              <p className="text-xs text-slate-500">
                Scan the market first (or run a portfolio review) to load stocks for comparison.
              </p>
            ) : (
              <>
                <div className="flex flex-wrap items-end gap-3">
                  <label className="min-w-[200px] flex-1 text-xs font-semibold text-slate-600">
                    Keep Holding (or Cash)
                    <select
                      value={incumbentSym}
                      onChange={(e) => setIncumbentSym(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-900"
                    >
                      <option value="CASH">
                        Cash ({formatINR(overview.portfolio.cash)})
                      </option>
                      {holdings.map((h) => (
                        <option key={h.symbol} value={h.symbol}>
                          {h.trading_symbol} ({formatINR(h.market_value)})
                        </option>
                      ))}
                    </select>
                  </label>

                  {incumbentSym === "CASH" && (
                    <label className="w-[140px] text-xs font-semibold text-slate-600">
                      Amount (₹)
                      <input
                        type="number"
                        min={1000}
                        value={cashSimAmt}
                        onChange={(e) => setCashSimAmt(e.target.value)}
                        className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs tabular-nums"
                      />
                    </label>
                  )}

                  <label className="min-w-[220px] flex-1 text-xs font-semibold text-slate-600">
                    Switch To
                    <select
                      value={effectiveChallenger}
                      onChange={(e) => setChallengerSym(e.target.value)}
                      className="mt-1 w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-900"
                    >
                      {compareChoices.map((c) => (
                        <option key={c.symbol} value={c.symbol}>
                          {c.label}
                        </option>
                      ))}
                    </select>
                  </label>

                  <button
                    type="button"
                    disabled={simLoading || !effectiveChallenger}
                    onClick={runHeadToHead}
                    className="rounded-xl bg-slate-900 px-4 py-2 text-xs font-bold text-white hover:bg-slate-800"
                  >
                    {simLoading ? "Calculating..." : `Compare ${horizon} After-Tax`}
                  </button>
                </div>

                {simError && (
                  <p className="mt-3 text-xs font-medium text-rose-600">{simError}</p>
                )}

                {simResult && (
                  <div className="mt-4 grid grid-cols-1 gap-4 rounded-xl border border-slate-200 bg-slate-50 p-4 lg:grid-cols-2">
                    <div className="space-y-2 text-xs tabular-nums">
                      <div className="flex items-center justify-between">
                        <span
                          className={`rounded-lg px-2.5 py-1 text-xs font-bold ${
                            simResult.clears_hurdle
                              ? "bg-emerald-100 text-emerald-800"
                              : "bg-amber-100 text-amber-900"
                          }`}
                        >
                          {simResult.clears_hurdle
                            ? "SWITCH CLEARS HURDLE"
                            : "PREFER HOLDING"}
                        </span>
                        <span className="font-bold text-slate-900">
                          {simResult.horizon_key || horizon} Net Delta:{" "}
                          {formatSignedINR(simResult.net_3y_advantage_inr)}
                        </span>
                      </div>
                      <div className="grid grid-cols-2 gap-2 pt-1">
                        <div className="rounded-lg border border-slate-200 bg-white p-2.5">
                          <div className="text-slate-500">
                            Tax + Fees
                            {simResult.challenger_exit_tax_type
                              ? ` · Exit: ${simResult.challenger_exit_tax_type}`
                              : ""}
                          </div>
                          <div className="font-bold text-slate-900">
                            {formatINR(simResult.total_friction_inr)}
                          </div>
                        </div>
                        <div className="rounded-lg border border-slate-200 bg-white p-2.5">
                          <div className="text-slate-500">Breakeven Return</div>
                          <div className="font-bold text-slate-900">
                            {formatPct(simResult.breakeven_cagr_required)}/yr
                          </div>
                        </div>
                      </div>
                    </div>
                    <div className="h-[160px] w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={simResult.wealth_curve}>
                          <CartesianGrid vertical={false} stroke="#e2e8f0" />
                          <XAxis dataKey="year" tick={{ fontSize: 11 }} />
                          <YAxis
                            tick={{ fontSize: 11 }}
                            tickFormatter={(v) => formatINR(Number(v), true)}
                            width={62}
                          />
                          <Tooltip formatter={(v: any) => formatINR(Number(v))} />
                          <Legend wrapperStyle={{ fontSize: 11 }} />
                          <Bar
                            dataKey="hold_inr"
                            name={`Keep ${simResult.incumbent_symbol.split(":").pop()}`}
                            fill="#94a3b8"
                            radius={[4, 4, 0, 0]}
                          />
                          <Bar
                            dataKey="switch_inr"
                            name={`Buy ${simResult.challenger_symbol.split(":").pop()}`}
                            fill="#059669"
                            radius={[4, 4, 0, 0]}
                          />
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </div>
                )}
              </>
            )}
          </div>
        )}
      </section>
    </div>
  );
}

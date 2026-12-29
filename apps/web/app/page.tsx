"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  ArrowUpRight,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Compass,
  GitBranch,
  LayoutDashboard,
  MessageSquare,
  PieChart,
  RefreshCw,
  Settings,
  Sparkles,
  TrendingUp,
  X,
} from "lucide-react";
import type { HorizonWindow, OverviewPayload, RichHolding } from "../lib/v2-types";
import {
  formatINR,
  formatPct,
  formatRelativeTime,
  formatSignedINR,
  runStreamedJob,
  v2Request,
  type LiveProgressState,
} from "../lib/v2-api";
import { ActionCard } from "../components/v2/ActionCard";
import { StockDossierDrawer } from "../components/v2/StockDossierDrawer";
import { MarketFinderView } from "../components/v2/MarketFinderView";
import { DecisionTrailView } from "../components/v2/DecisionTrailView";
import { AdvisorHistoryView } from "../components/v2/AdvisorHistoryView";
import { WealthTaxView } from "../components/v2/WealthTaxView";
import { SettingsModal } from "../components/v2/SettingsModal";
import { EngineModeBadge } from "../components/v2/EngineModeBadge";

type WorkspaceTab = "desk" | "finder" | "audit" | "advisor" | "wealth";

const HORIZON_NAMES: Record<HorizonWindow, string> = {
  "3M": "3 Months",
  "6M": "6 Months",
  "1Y": "1 Year",
  "3Y": "3 Years",
};

const WORKSPACES: { id: WorkspaceTab; label: string; icon: any }[] = [
  { id: "desk", label: "Portfolio", icon: LayoutDashboard },
  { id: "finder", label: "Market Finder", icon: Compass },
  { id: "audit", label: "Decision Trail", icon: GitBranch },
  { id: "advisor", label: "Ask Advisor", icon: MessageSquare },
  { id: "wealth", label: "Tax & CSV", icon: PieChart },
];

export default function PersonalAdvisorApp() {
  const [tab, setTab] = useState<WorkspaceTab>("desk");
  const [overview, setOverview] = useState<OverviewPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busyAction, setBusyAction] = useState(false);
  const [updatingHorizon, setUpdatingHorizon] = useState(false);
  const [showInactiveDemat, setShowInactiveDemat] = useState(false);
  const [holdingFilter, setHoldingFilter] = useState<"all" | "attention" | "strong">(
    "all",
  );
  const [holdingSort, setHoldingSort] = useState<{
    key: "value" | "pnl" | "outlook";
    dir: "asc" | "desc";
  }>({ key: "value", dir: "desc" });
  const [activeDossierSymbol, setActiveDossierSymbol] = useState<string | null>(
    null,
  );
  const [dossierInitialTab, setDossierInitialTab] = useState<
    "outlook" | "trail" | "valuation" | "lots"
  >("outlook");
  const openDossier = useCallback(
    (sym: string, initial: "outlook" | "trail" = "outlook") => {
      setDossierInitialTab(initial);
      setActiveDossierSymbol(sym);
    },
    [],
  );
  const [compareSeedSymbol, setCompareSeedSymbol] = useState<string | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [liveJob, setLiveJob] = useState<LiveProgressState>({
    active: false,
    label: "",
    progress: 0,
    message: "",
    steps: [],
  });

  const autoCatchupChecked = useRef(false);

  const loadOverview = useCallback(async () => {
    try {
      const res = await v2Request<OverviewPayload>("overview");
      setOverview(res);
      setError("");
      return res;
    } catch (e: any) {
      setError(e.message || "Unable to connect to local Advisor backend");
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  const handleSyncGroww = useCallback(async () => {
    setError("");
    setNotice("");
    setLiveJob({
      active: true,
      label: "Groww Sync",
      progress: 8,
      message: "Connecting to Groww & refreshing live prices...",
      steps: [],
    });
    try {
      const res = await runStreamedJob(
        "jobs/sync",
        { auto_reconcile: true, refresh_prices: true },
        setLiveJob,
      );
      await loadOverview();
      const verified = res?.verified_actions?.length || 0;
      setNotice(
        verified > 0
          ? `Synced with Groww — verified ${verified} executed trade(s).`
          : `Groww synced: ${res?.holdings_count ?? 0} active stock(s), ${formatINR(res?.cash)} cash.`,
      );
    } catch (e: any) {
      setError(e.message || "Groww sync failed");
    } finally {
      setLiveJob((prev) => ({ ...prev, active: false }));
    }
  }, [loadOverview]);

  const handleRunReview = useCallback(
    async (autoSyncFirst = false, trigger = "manual") => {
      setError("");
      setNotice("");
      setLiveJob({
        active: true,
        label: "Portfolio Review",
        progress: 6,
        message: "Scanning your holdings & top Indian stocks...",
        steps: [],
      });
      try {
        const res = await runStreamedJob(
          "jobs/review",
          {
            refresh_market: true,
            auto_sync_groww: autoSyncFirst,
            trigger,
          },
          setLiveJob,
        );
        await loadOverview();
        setTab("desk");
        setNotice(
          res?.actions_count > 0
            ? `Review complete: ${res.actions_count} recommendation(s) ready.`
            : "Review complete: Hold all positions — no changes needed.",
        );
      } catch (e: any) {
        setError(e.message || "Portfolio review failed");
      } finally {
        setLiveJob((prev) => ({ ...prev, active: false }));
      }
    },
    [loadOverview],
  );

  useEffect(() => {
    if (!overview || autoCatchupChecked.current) return;
    autoCatchupChecked.current = true;
    if (
      overview.settings.auto_run_due_on_open &&
      overview.schedule.is_due &&
      (overview.portfolio.initialized || overview.credentials.groww_ready)
    ) {
      handleRunReview(overview.settings.auto_sync_before_review, "scheduled");
    }
  }, [overview, handleRunReview]);

  const handleActionResponse = async (
    actionId: string,
    status: "executed" | "will_execute" | "skipped" | "pending",
    reasonTag = "",
    note = "",
  ) => {
    setBusyAction(true);
    try {
      await v2Request(`actions/${encodeURIComponent(actionId)}/respond`, {
        method: "POST",
        body: { status, reason_tag: reasonTag, note },
      });
      await loadOverview();
      if (status === "executed") {
        setNotice(
          "Marked done! After placing the order in Groww, click Sync Groww to verify your fill.",
        );
      }
    } catch (e: any) {
      setError(e.message || "Could not save response");
    } finally {
      setBusyAction(false);
    }
  };

  const handleHorizonChange = async (nextHorizon: HorizonWindow) => {
    setUpdatingHorizon(true);
    setError("");
    try {
      await v2Request("settings", {
        method: "PUT",
        body: { investment_horizon: nextHorizon },
      });
      await loadOverview();
    } catch (e: any) {
      setError(e.message || "Could not update calculation window");
    } finally {
      setUpdatingHorizon(false);
    }
  };

  if (loading && !overview) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 p-6">
        <div className="flex items-center gap-3 rounded-2xl border border-slate-200 bg-white px-6 py-4 shadow-sm">
          <RefreshCw size={18} className="animate-spin text-emerald-600" />
          <span className="text-sm font-semibold text-slate-800">
            Loading your portfolio...
          </span>
        </div>
      </div>
    );
  }

  if (!overview) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 p-6">
        <div className="max-w-md rounded-2xl border border-rose-200 bg-white p-6 text-center shadow-sm">
          <AlertCircle size={28} className="mx-auto text-rose-600" />
          <h1 className="mt-3 text-lg font-bold text-slate-900">
            Backend Server Offline
          </h1>
          <p className="mt-1.5 text-xs text-slate-600">
            {error || "Run ./start.sh in your terminal, then click Retry."}
          </p>
          <button
            type="button"
            onClick={() => {
              setLoading(true);
              loadOverview();
            }}
            className="mt-4 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white"
          >
            Retry Connection
          </button>
        </div>
      </div>
    );
  }

  const p = overview.portfolio;
  const rev = overview.active_review;
  const activeHorizon: HorizonWindow = overview.settings.investment_horizon || "3Y";
  const holdings = p.holdings;
  const inactiveDemat = overview.last_sync.inactive_demat_holdings || [];
  const filteredHoldings = holdings.filter((h) => {
    if (holdingFilter === "attention") {
      return h.thesis_status !== "strong" || h.action_verdict !== "HOLD";
    }
    if (holdingFilter === "strong") {
      return h.thesis_status === "strong";
    }
    return true;
  });

  const toggleHoldingSort = (key: "value" | "pnl" | "outlook") => {
    setHoldingSort((prev) =>
      prev.key === key
        ? { key, dir: prev.dir === "desc" ? "asc" : "desc" }
        : { key, dir: "desc" },
    );
  };

  const sortedHoldings = [...filteredHoldings].sort((a, b) => {
    const mult = holdingSort.dir === "desc" ? -1 : 1;
    if (holdingSort.key === "pnl") {
      return mult * ((a.unrealized_pnl_pct ?? 0) - (b.unrealized_pnl_pct ?? 0));
    }
    if (holdingSort.key === "outlook") {
      const aRow =
        a.outlook?.rows?.find((r) => r.key === activeHorizon) ||
        a.outlook?.rows?.find((r) => r.key === "1Y");
      const bRow =
        b.outlook?.rows?.find((r) => r.key === activeHorizon) ||
        b.outlook?.rows?.find((r) => r.key === "1Y");
      return mult * ((aRow?.base ?? -999) - (bRow?.base ?? -999));
    }
    return mult * ((a.market_value ?? 0) - (b.market_value ?? 0));
  });

  const renderSortIcon = (key: "value" | "pnl" | "outlook") => {
    if (holdingSort.key !== key) {
      return <ArrowUpDown size={11} className="inline opacity-40" />;
    }
    return holdingSort.dir === "desc" ? (
      <ArrowDown size={11} className="inline text-emerald-600" />
    ) : (
      <ArrowUp size={11} className="inline text-emerald-600" />
    );
  };

  const anyMarkedExecutedPendingVerify = (rev?.actions || []).some(
    (a) => a.user_response?.status === "executed",
  );

  const aiActiveInReview = Boolean(
    rev &&
      ((rev.ai_telemetry?.fresh_gemini_calls ?? 0) > 0 ||
        (rev.ai_telemetry?.cache_hits_zero_cost ?? 0) > 0),
  );

  const visibleWatchdogAlerts = (overview.watchdog_alerts || []).filter(
    (a) => !(a.category === "schedule" && rev && overview.schedule.is_due),
  );

  const pnlDenominator =
    p.net_contributions > 0
      ? p.net_contributions
      : p.cost_basis && p.cost_basis > 0
        ? p.cost_basis
        : null;
  const pnlPct =
    p.investment_pnl != null && pnlDenominator != null
      ? p.investment_pnl / pnlDenominator
      : null;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* CLEAN SINGLE-ROW HEADER */}
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1320px] items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-6">
            <button
              type="button"
              onClick={() => setTab("desk")}
              className="flex items-center gap-2.5 text-left"
            >
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-900 text-emerald-400 shadow-xs">
                <TrendingUp size={18} strokeWidth={2.5} />
              </div>
              <span className="text-base font-extrabold tracking-tight text-slate-900">
                Maximum<span className="text-emerald-600">Delta</span>
              </span>
            </button>

            <nav
              aria-label="Workspaces"
              className="hidden items-center gap-1 rounded-xl bg-slate-100 p-1 lg:flex"
            >
              {WORKSPACES.map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => setTab(id)}
                  className={`inline-flex items-center gap-2 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                    tab === id
                      ? "bg-white text-slate-900 shadow-xs"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  <Icon size={14} />
                  {label}
                </button>
              ))}
            </nav>
          </div>

          <div className="flex items-center gap-2">
            <label
              className="hidden items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-600 sm:inline-flex"
              title="Active calculation window (updates actions, taxes, outlooks & Market Finder instantly)"
            >
              <span
                className={`h-2 w-2 shrink-0 rounded-full ${
                  overview.credentials.groww_ready
                    ? "bg-emerald-500"
                    : "bg-amber-400"
                }`}
              />
              <CalendarClock size={13} className="shrink-0 text-slate-400" />
              <select
                aria-label="Calculation Window"
                value={activeHorizon}
                disabled={updatingHorizon}
                onChange={(e) =>
                  handleHorizonChange(e.target.value as HorizonWindow)
                }
                className="cursor-pointer bg-transparent pr-0.5 text-xs font-bold text-slate-900 focus:outline-none disabled:opacity-60"
              >
                <option value="3M">3M</option>
                <option value="6M">6M</option>
                <option value="1Y">1Y</option>
                <option value="3Y">3Y</option>
              </select>
              <span className="text-slate-300">|</span>
              <button
                type="button"
                onClick={() => setSettingsOpen(true)}
                className="capitalize text-slate-600 hover:text-slate-900"
              >
                {overview.schedule.cadence}
              </button>
            </label>

            <button
              type="button"
              disabled={liveJob.active}
              onClick={handleSyncGroww}
              aria-label="Sync Groww"
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3 py-2 text-xs font-bold text-slate-800 shadow-2xs hover:bg-slate-50 sm:px-3.5"
            >
              <RefreshCw
                size={14}
                className={
                  liveJob.active && liveJob.label.includes("Sync")
                    ? "animate-spin text-emerald-600"
                    : "text-slate-600"
                }
              />
              <span className="sm:hidden">Sync</span>
              <span className="hidden sm:inline">Sync Groww</span>
            </button>

            <button
              type="button"
              disabled={liveJob.active}
              onClick={() => handleRunReview(false, "manual")}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-bold text-white shadow-xs hover:bg-emerald-700"
            >
              <Sparkles size={14} />
              Review
            </button>

            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              aria-label="Open Settings"
              className="rounded-xl border border-slate-200 bg-white p-2 text-slate-600 hover:bg-slate-50 hover:text-slate-900"
            >
              <Settings size={16} />
            </button>
          </div>
        </div>

        {/* Tablet/Mobile Navigation Strip */}
        <div className="flex items-center gap-1.5 overflow-x-auto border-t border-slate-100 bg-slate-50 px-4 py-2 lg:hidden">
          {WORKSPACES.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold ${
                tab === id
                  ? "bg-slate-900 text-white"
                  : "text-slate-600 hover:bg-slate-200/60"
              }`}
            >
              <Icon size={13} />
              {label}
            </button>
          ))}
          <label className="ml-auto inline-flex shrink-0 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-bold text-slate-800 sm:hidden">
            <CalendarClock size={12} className="text-slate-400" />
            <select
              aria-label="Mobile Calculation Window"
              value={activeHorizon}
              disabled={updatingHorizon}
              onChange={(e) =>
                handleHorizonChange(e.target.value as HorizonWindow)
              }
              className="bg-transparent text-xs font-bold text-slate-900 focus:outline-none"
            >
              <option value="3M">3M</option>
              <option value="6M">6M</option>
              <option value="1Y">1Y</option>
              <option value="3Y">3Y</option>
            </select>
          </label>
        </div>
      </header>

      <main className="mx-auto max-w-[1320px] space-y-6 px-4 py-6 sm:px-6">
        {/* LIVE STREAMING PROGRESS */}
        {liveJob.active && (
          <div className="rounded-2xl border border-emerald-300 bg-white p-4 shadow-sm">
            <div className="mb-2 flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <RefreshCw size={15} className="animate-spin text-emerald-600" />
                <span className="text-sm font-bold text-slate-900">
                  {liveJob.message}
                </span>
              </div>
              <span className="text-xs font-bold text-emerald-700 tabular-nums">
                {liveJob.progress}%
              </span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-slate-100">
              <div
                className="h-full rounded-full bg-emerald-600 transition-all duration-300"
                style={{ width: `${Math.max(8, liveJob.progress)}%` }}
              />
            </div>
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="flex items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-900"
          >
            <span>{error}</span>
            <button type="button" onClick={() => setError("")}>
              <X size={15} />
            </button>
          </div>
        )}

        {notice && (
          <div
            role="status"
            className="flex items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-semibold text-emerald-900"
          >
            <span>{notice}</span>
            <button type="button" onClick={() => setNotice("")}>
              <X size={15} />
            </button>
          </div>
        )}

        {/* ==================== TAB 1: PORTFOLIO ==================== */}
        {tab === "desk" && (
          <div className="space-y-6">
            {/* 3 CRISP, HIGH-VALUE KPI CARDS */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 tabular-nums">
              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Portfolio Value
                </div>
                <div className="mt-2 text-2xl font-extrabold tracking-tight text-slate-900">
                  {p.initialized ? formatINR(p.capital) : "₹0"}
                </div>
                <div className="mt-2 flex items-center justify-between text-xs text-slate-500">
                  <span>
                    Cost:{" "}
                    {formatINR(
                      p.cost_basis ?? Math.max(0, p.net_contributions - p.cash),
                    )}
                  </span>
                  <span>
                    Synced {formatRelativeTime(overview.last_sync.synced_at)}
                  </span>
                </div>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Total Return (P&L)
                </div>
                <div
                  className={`mt-2 text-2xl font-extrabold tracking-tight ${
                    !p.initialized || (p.investment_pnl ?? 0) === 0
                      ? "text-slate-900"
                      : (p.investment_pnl ?? 0) > 0
                        ? "text-emerald-600"
                        : "text-rose-600"
                  }`}
                >
                  {p.initialized ? formatSignedINR(p.investment_pnl) : "—"}
                </div>
                <div className="mt-2 flex items-center justify-between text-xs text-slate-500">
                  <span>
                    Return: {pnlPct != null ? formatPct(pnlPct, true) : "—"}
                  </span>
                  {overview.performance?.xirr != null && (
                    <span>XIRR: {formatPct(overview.performance.xirr, true)}</span>
                  )}
                </div>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                    Groww Cash
                  </span>
                  {rev && rev.churn_and_tax_saved_inr > 0 && (
                    <span className="rounded-md bg-emerald-50 px-2 py-0.5 text-[11px] font-bold text-emerald-700">
                      {formatINR(rev.churn_and_tax_saved_inr)} tax saved
                    </span>
                  )}
                </div>
                <div className="mt-2 text-2xl font-extrabold tracking-tight text-slate-900">
                  {p.initialized ? formatINR(p.cash) : "₹0"}
                </div>
                <div className="mt-2 flex items-center justify-between text-xs text-slate-500">
                  <span>{p.holdings_count} active stock(s)</span>
                  <span>Focus &lt;{overview.settings.preferred_focus_stocks + 2}</span>
                </div>
              </div>
            </div>

            {/* UNIFIED ADVISOR VERDICT */}
            <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
              {!p.initialized ? (
                <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-center">
                  <div>
                    <h2 className="text-xl font-bold text-slate-900">
                      Sync Groww to load your holdings and get advice
                    </h2>
                    <p className="mt-1 max-w-2xl text-sm text-slate-600">
                      Read-only sync imports your live Groww stocks and cash in one click, then pulls real prices and fundamentals.
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={liveJob.active}
                    onClick={handleSyncGroww}
                    className="inline-flex shrink-0 items-center gap-2 rounded-xl bg-slate-900 px-5 py-3 text-sm font-bold text-white hover:bg-slate-800"
                  >
                    <RefreshCw size={16} /> Sync Groww
                  </button>
                </div>
              ) : !rev ? (
                <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-center">
                  <div>
                    <h2 className="text-xl font-bold text-slate-900">
                      Run a review on your {p.holdings_count} holding(s)
                    </h2>
                    <p className="mt-1 max-w-2xl text-sm text-slate-600">
                      Checks business quality, valuation, and whether any Indian stock or ETF beats holding after STCG/LTCG taxes and Groww charges.
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={liveJob.active}
                    onClick={() => handleRunReview(false, "manual")}
                    className="inline-flex shrink-0 items-center gap-2 rounded-xl bg-emerald-600 px-5 py-3 text-sm font-bold text-white hover:bg-emerald-700"
                  >
                    <Sparkles size={16} /> Run Review
                  </button>
                </div>
              ) : (
                <div>
                  <div className="border-b border-slate-100 pb-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-2.5 py-1 text-xs font-bold text-white">
                          <Sparkles size={12} className="text-emerald-400" />
                          Advisor Verdict
                        </span>
                        <EngineModeBadge
                          mode={aiActiveInReview ? "hybrid" : "deterministic"}
                          compact
                        />
                        <span className="text-xs text-slate-400">
                          Reviewed {formatRelativeTime(rev.event_time)}
                        </span>
                        {rev.horizon_key && (
                          <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-600">
                            Window: {rev.horizon_key}
                          </span>
                        )}
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          onClick={() => setTab("audit")}
                          className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-3 py-1.5 text-[11px] font-bold text-white hover:bg-indigo-700"
                        >
                          Inspect Decision Trail
                          <ArrowUpRight size={12} />
                        </button>
                        {overview.schedule.is_due && (
                          <button
                            type="button"
                            disabled={liveJob.active}
                            onClick={() =>
                              handleRunReview(overview.credentials.groww_ready, "scheduled")
                            }
                            className="inline-flex items-center gap-1.5 rounded-xl bg-amber-500 px-4 py-2 text-xs font-bold text-slate-950 hover:bg-amber-400"
                          >
                            <RefreshCw size={13} /> Scheduled Review Due
                          </button>
                        )}
                      </div>
                    </div>

                    <div className="mt-2.5 max-w-4xl">
                      <h2 className="text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
                        {rev.actions.length === 0
                          ? "Hold All Positions — No Trades Needed"
                          : rev.cio?.headline ||
                            `${rev.actions.length} Action(s) Recommended`}
                      </h2>
                      {rev.cio?.executive_letter && (
                        <p className="mt-1.5 text-sm leading-relaxed text-slate-600">
                          {rev.cio.executive_letter}
                        </p>
                      )}
                      <div className="mt-3 flex flex-wrap items-center gap-1.5 text-[10px]">
                        <span className="font-bold uppercase tracking-wider text-slate-400">
                          Roles Used:
                        </span>
                        {(aiActiveInReview
                          ? ([
                              ["Groww FIFO Engine", "emerald"],
                              ["Quant & Forensic Engine", "emerald"],
                              ["Materiality Cache", "emerald"],
                              ["3-Role Research Committee", "indigo"],
                              ["CIO", "indigo"],
                              ["After-Tax Switch Engine", "emerald"],
                            ] as const)
                          : ([
                              ["Groww FIFO Engine", "emerald"],
                              ["Quant & Forensic Engine", "emerald"],
                              ["After-Tax Switch Engine", "emerald"],
                            ] as const)
                        ).map(([lbl, tone]) => (
                          <span
                            key={lbl}
                            className={`rounded-md border px-1.5 py-0.5 font-semibold ${
                              tone === "indigo"
                                ? "border-indigo-200 bg-indigo-50 text-indigo-800"
                                : "border-emerald-200 bg-emerald-50 text-emerald-800"
                            }`}
                          >
                            {lbl}
                          </span>
                        ))}
                      </div>
                    </div>
                  </div>

                  {anyMarkedExecutedPendingVerify && (
                    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-3 text-xs">
                      <span className="font-semibold text-emerald-950">
                        Executed your order(s) in Groww? Re-sync to confirm fills and update tax lots.
                      </span>
                      <button
                        type="button"
                        disabled={liveJob.active}
                        onClick={handleSyncGroww}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3.5 py-2 text-xs font-bold text-white hover:bg-emerald-800"
                      >
                        <RefreshCw size={13} /> Re-Sync Groww
                      </button>
                    </div>
                  )}

                  {rev.actions.length > 0 ? (
                    <div className="mt-5 space-y-4">
                      {rev.actions.map((act) => (
                        <ActionCard
                          key={act.id}
                          action={act}
                          onInspectSymbol={setActiveDossierSymbol}
                          onRespond={handleActionResponse}
                          busy={busyAction}
                        />
                      ))}
                    </div>
                  ) : (
                    <div className="mt-4 flex flex-wrap items-center justify-between gap-4 rounded-xl border border-emerald-200 bg-emerald-50/60 p-4">
                      <div className="flex items-start gap-3">
                        <CheckCircle2
                          size={20}
                          className="mt-0.5 shrink-0 text-emerald-600"
                        />
                        <div className="text-sm text-slate-700">
                          No external stock beat your holdings by your{" "}
                          <strong>
                            +{formatPct(overview.settings.long_term_hurdle_cagr)}/yr
                          </strong>{" "}
                          after-tax bar.
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => setTab("finder")}
                        className="inline-flex items-center gap-1 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-bold text-slate-800 hover:bg-slate-50"
                      >
                        Open Market Finder <ArrowUpRight size={14} />
                      </button>
                    </div>
                  )}
                </div>
              )}
            </section>

            {/* WATCHDOG ALERTS STRIP */}
            {visibleWatchdogAlerts.length > 0 && (
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                {visibleWatchdogAlerts.slice(0, 4).map((al, idx) => {
                  const matchedHolding = holdings.find((h) =>
                    al.title.toUpperCase().startsWith(h.trading_symbol.toUpperCase()),
                  );
                  const cls =
                    al.severity === "critical"
                      ? "border-rose-200 bg-rose-50/70 text-rose-950"
                      : al.severity === "positive"
                        ? "border-emerald-200 bg-emerald-50/70 text-emerald-950"
                        : "border-amber-200 bg-amber-50/70 text-amber-950";
                  return (
                    <button
                      key={`${al.category}-${idx}`}
                      type="button"
                      disabled={!matchedHolding}
                      onClick={() =>
                        matchedHolding && openDossier(matchedHolding.symbol, "outlook")
                      }
                      className={`flex items-start justify-between gap-3 rounded-xl border px-4 py-3 text-left text-xs transition ${cls} ${
                        matchedHolding
                          ? "cursor-pointer hover:shadow-2xs"
                          : "cursor-default disabled:opacity-100"
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="font-bold">{al.title}</div>
                        <div className="mt-0.5 truncate text-[11px] opacity-80">
                          {al.detail}
                        </div>
                      </div>
                      {matchedHolding && (
                        <ArrowUpRight size={14} className="mt-0.5 shrink-0 opacity-60" />
                      )}
                    </button>
                  );
                })}
              </div>
            )}

            {/* ACTIVE HOLDINGS TABLE WITH 1Y OUTLOOK */}
            <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-bold text-slate-900">
                    Active Holdings ({holdings.length})
                  </h2>
                  <p className="text-xs text-slate-500">
                    Click any stock for its 1M / 3M / 6M / 1Y / 3Y Worst / Likely / Best return outlook and AI analysis.
                  </p>
                </div>

                {holdings.length >= 5 && (
                  <div className="flex gap-1.5 rounded-xl bg-slate-100 p-1">
                    {(
                      [
                        ["all", `All (${holdings.length})`],
                        [
                          "attention",
                          `Action / Watch (${
                            holdings.filter(
                              (h) =>
                                h.thesis_status !== "strong" ||
                                h.action_verdict !== "HOLD",
                            ).length
                          })`,
                        ],
                        [
                          "strong",
                          `Strong (${
                            holdings.filter((h) => h.thesis_status === "strong")
                              .length
                          })`,
                        ],
                      ] as const
                    ).map(([k, label]) => (
                      <button
                        key={k}
                        type="button"
                        onClick={() => setHoldingFilter(k)}
                        className={`rounded-lg px-3 py-1 text-xs font-semibold transition ${
                          holdingFilter === k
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

              {holdings.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 py-10 text-center text-sm text-slate-500">
                  No active holdings yet. Click <strong>Sync Groww</strong> above to load your portfolio.
                </div>
              ) : filteredHoldings.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 py-10 text-center text-sm text-slate-500">
                  <p>No holdings match this filter.</p>
                  <button
                    type="button"
                    onClick={() => setHoldingFilter("all")}
                    className="mt-3 rounded-lg border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-100"
                  >
                    Show all holdings
                  </button>
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs tabular-nums">
                    <thead>
                      <tr className="border-b border-slate-200 text-[11px] font-bold uppercase tracking-wider text-slate-400">
                        <th className="pb-3 pr-3">Stock</th>
                        <th className="pb-3 pr-3">Shares & Avg</th>
                        <th className="pb-3 pr-3">Live Price</th>
                        <th className="pb-3 pr-3">
                          <button
                            type="button"
                            onClick={() => toggleHoldingSort("value")}
                            className="inline-flex items-center gap-1 uppercase tracking-wider hover:text-slate-700"
                          >
                            Value {renderSortIcon("value")}
                          </button>
                        </th>
                        <th className="pb-3 pr-3">
                          <button
                            type="button"
                            onClick={() => toggleHoldingSort("pnl")}
                            className="inline-flex items-center gap-1 uppercase tracking-wider hover:text-slate-700"
                          >
                            P&L {renderSortIcon("pnl")}
                          </button>
                        </th>
                        <th className="pb-3 pr-3">
                          <button
                            type="button"
                            onClick={() => toggleHoldingSort("outlook")}
                            className="inline-flex items-center gap-1 uppercase tracking-wider hover:text-slate-700"
                          >
                            {activeHorizon} Outlook (Worst / Likely / Best){" "}
                            {renderSortIcon("outlook")}
                          </button>
                        </th>
                        <th className="pb-3 pr-3">Tax Status</th>
                        <th className="pb-3 text-right">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {sortedHoldings.map((h: RichHolding) => {
                        const activeRow =
                          h.outlook?.rows?.find((r) => r.key === activeHorizon) ||
                          h.outlook?.rows?.find((r) => r.key === "1Y");
                        return (
                          <tr
                            key={h.symbol}
                            tabIndex={0}
                            role="button"
                            aria-label={`Inspect ${h.trading_symbol} details`}
                            onClick={() => openDossier(h.symbol, "outlook")}
                            onKeyDown={(e) => {
                              if (e.key === "Enter" || e.key === " ") {
                                e.preventDefault();
                                openDossier(h.symbol, "outlook");
                              }
                            }}
                            className="group cursor-pointer transition hover:bg-slate-50"
                          >
                            <td className="py-4 pr-3">
                              <div className="text-sm font-bold text-slate-900 group-hover:text-emerald-700">
                                {h.trading_symbol}
                              </div>
                              <div className="max-w-[200px] truncate text-xs text-slate-500">
                                {h.company_name}
                              </div>
                            </td>

                            <td className="py-4 pr-3">
                              <div className="font-semibold text-slate-800">
                                {h.quantity} sh
                              </div>
                              <div className="text-xs text-slate-500">
                                Avg {formatINR(h.average_price)}
                              </div>
                            </td>

                            <td className="py-4 pr-3 text-sm font-bold text-slate-900">
                              {formatINR(h.current_price)}
                            </td>

                            <td className="py-4 pr-3">
                              <div className="text-sm font-bold text-slate-900">
                                {formatINR(h.market_value)}
                              </div>
                              <div className="text-xs text-slate-500">
                                {formatPct(h.weight)}
                              </div>
                            </td>

                            <td className="py-4 pr-3">
                              <div
                                className={`text-sm font-bold ${
                                  h.unrealized_pnl >= 0
                                    ? "text-emerald-600"
                                    : "text-rose-600"
                                }`}
                              >
                                {formatSignedINR(h.unrealized_pnl)}
                              </div>
                              <div
                                className={`text-xs font-semibold ${
                                  h.unrealized_pnl_pct >= 0
                                    ? "text-emerald-600"
                                    : "text-rose-600"
                                }`}
                              >
                                {formatPct(h.unrealized_pnl_pct, true)}
                              </div>
                            </td>

                            <td className="py-4 pr-3">
                              {activeRow ? (
                                <div className="flex items-center gap-2 text-xs font-semibold">
                                  <span className="text-rose-600">
                                    {formatPct(activeRow.bear, true, 0)}
                                  </span>
                                  <span className="text-slate-300">/</span>
                                  <span className="font-bold text-slate-900">
                                    {formatPct(activeRow.base, true, 0)}
                                  </span>
                                  <span className="text-slate-300">/</span>
                                  <span className="text-emerald-700">
                                    {formatPct(activeRow.bull, true, 0)}
                                  </span>
                                </div>
                              ) : (
                                <span className="text-slate-400">—</span>
                              )}
                              <div className="mt-0.5 text-[11px] text-slate-500">
                                Thesis:{" "}
                                <span className="capitalize font-medium">
                                  {h.thesis_status}
                                </span>{" "}
                                · {h.conviction}/10
                              </div>
                            </td>

                            <td className="py-4 pr-3">
                              <span
                                className={`rounded-md px-2 py-1 text-xs font-semibold ${
                                  h.ltcg.badge.includes("100%")
                                    ? "bg-emerald-50 text-emerald-700"
                                    : "bg-slate-100 text-slate-700"
                                }`}
                              >
                                {h.ltcg.badge}
                              </span>
                            </td>

                            <td className="py-4 text-right">
                              <span
                                className={`inline-block rounded-lg px-3 py-1 text-xs font-bold ${
                                  h.action_verdict === "HOLD"
                                    ? "bg-slate-100 text-slate-800"
                                    : h.action_verdict === "SELL"
                                      ? "bg-rose-600 text-white"
                                      : h.action_verdict === "SWITCH"
                                        ? "bg-indigo-600 text-white"
                                        : "bg-amber-100 text-amber-900"
                                }`}
                              >
                                {h.action_verdict.replaceAll("_", " ")}
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}

              {inactiveDemat.length > 0 && (
                <div className="mt-4 border-t border-slate-100 pt-3">
                  <button
                    type="button"
                    onClick={() => setShowInactiveDemat((v) => !v)}
                    className="inline-flex items-center gap-1.5 text-xs font-medium text-slate-500 hover:text-slate-800"
                  >
                    {showInactiveDemat ? (
                      <ChevronUp size={14} />
                    ) : (
                      <ChevronDown size={14} />
                    )}
                    {inactiveDemat.length} Unlisted / Untradable Demat Scrip(s) on Groww (
                    {formatINR(
                      inactiveDemat.reduce((a, b) => a + b.book_cost_inr, 0),
                    )}{" "}
                    book cost)
                  </button>
                  {showInactiveDemat && (
                    <div className="mt-2 space-y-1.5 rounded-xl bg-slate-50 p-3 text-xs text-slate-600 tabular-nums">
                      {inactiveDemat.map((d, idx) => (
                        <div key={idx} className="flex flex-wrap justify-between gap-2">
                          <span>
                            <strong>ISIN {d.isin}</strong> · {d.quantity} units @{" "}
                            {formatINR(d.average_price)} ({d.note})
                          </span>
                          <span className="font-semibold">
                            Book Cost: {formatINR(d.book_cost_inr)}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </section>
          </div>
        )}

        {/* ==================== TAB 2: MARKET FINDER ==================== */}
        {tab === "finder" && (
          <MarketFinderView
            overview={overview}
            initialCompareChallenger={compareSeedSymbol}
            onInspectSymbol={(sym) => openDossier(sym, "trail")}
            onRefresh={async () => {
              await loadOverview();
            }}
          />
        )}

        {/* ==================== TAB 3: DECISION TRAIL ==================== */}
        {tab === "audit" && (
          <DecisionTrailView
            overview={overview}
            onInspectSymbol={(sym) => openDossier(sym, "trail")}
          />
        )}

        {/* ==================== TAB 4: ASK ADVISOR ==================== */}
        {tab === "advisor" && (
          <AdvisorHistoryView
            overview={overview}
            onInspectSymbol={(sym) => openDossier(sym, "outlook")}
          />
        )}

        {/* ==================== TAB 4: TAX & CSV ==================== */}
        {tab === "wealth" && (
          <WealthTaxView
            overview={overview}
            onInspectSymbol={(sym) => openDossier(sym, "outlook")}
            onRefresh={async () => {
              await loadOverview();
            }}
          />
        )}
      </main>

      <footer className="mt-8 border-t border-slate-200 bg-white/70">
        <div className="mx-auto flex max-w-[1320px] flex-wrap items-center justify-between gap-2 px-4 py-4 text-[11px] text-slate-500 sm:px-6">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 font-semibold text-slate-700">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
              Local-First · Read-Only Groww
            </span>
            <span className="text-slate-300">|</span>
            <span className="tabular-nums">
              AI Spend (Month):{" "}
              <strong className="text-slate-700">
                ₹{(overview.ai_budget?.monthly_spent_inr ?? 0).toFixed(2)}
              </strong>{" "}
              / ₹{(overview.ai_budget?.monthly_limit_inr ?? 0).toFixed(0)}
            </span>
          </div>
          <div>
            Decision-support only — no orders placed. Tax &amp; charge figures are estimates, not tax or SEBI advice.
          </div>
        </div>
      </footer>

      <StockDossierDrawer
        symbol={activeDossierSymbol}
        initialTab={dossierInitialTab}
        activeHorizon={activeHorizon}
        geminiModels={overview.gemini_models}
        defaultModel={overview.settings.gemini_fast_model}
        defaultThinking={overview.settings.gemini_thinking_level || "off"}
        onClose={() => setActiveDossierSymbol(null)}
        onUpdated={() => {
          loadOverview();
        }}
        onCompareInRadar={(chalSym) => {
          setCompareSeedSymbol(chalSym);
          setTab("finder");
        }}
      />

      <SettingsModal
        open={settingsOpen}
        overview={overview}
        onClose={() => setSettingsOpen(false)}
        onSaved={async () => {
          await loadOverview();
        }}
      />
    </div>
  );
}

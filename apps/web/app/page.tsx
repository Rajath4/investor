"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowUpRight,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Compass,
  LayoutDashboard,
  MessageSquare,
  PieChart,
  RefreshCw,
  Settings,
  ShieldCheck,
  Sparkles,
  TrendingUp,
  X,
} from "lucide-react";
import type { OverviewPayload, RichHolding } from "../lib/v2-types";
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
import { MarketRadarView } from "../components/v2/MarketRadarView";
import { AdvisorHistoryView } from "../components/v2/AdvisorHistoryView";
import { WealthTaxView } from "../components/v2/WealthTaxView";
import { SettingsModal } from "../components/v2/SettingsModal";

type WorkspaceTab = "desk" | "radar" | "advisor" | "wealth";

const WORKSPACES: { id: WorkspaceTab; label: string; icon: any }[] = [
  { id: "desk", label: "Portfolio & Advice", icon: LayoutDashboard },
  { id: "radar", label: "Explore Market", icon: Compass },
  { id: "advisor", label: "Ask Advisor", icon: MessageSquare },
  { id: "wealth", label: "Tax & Returns", icon: PieChart },
];

export default function PersonalAdvisorApp() {
  const [tab, setTab] = useState<WorkspaceTab>("desk");
  const [overview, setOverview] = useState<OverviewPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busyAction, setBusyAction] = useState(false);
  const [showInactiveDemat, setShowInactiveDemat] = useState(false);
  const [holdingFilter, setHoldingFilter] = useState<"all" | "attention" | "strong">(
    "all",
  );
  const [activeDossierSymbol, setActiveDossierSymbol] = useState<string | null>(
    null,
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
      message: "Connecting to Groww & refreshing live market prices...",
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
          ? `Synced with Groww — automatically verified ${verified} executed trade(s)!`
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
        label: "AI Portfolio Review",
        progress: 6,
        message: "Scanning Indian stocks & ETFs and consulting Gemini Committee...",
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
            ? `Review complete: ${res.actions_count} recommendation(s) ready (Gemini cost: ₹${Number(res.cost_inr || 0).toFixed(2)}).`
            : `Review complete: Hold All Positions — zero churn needed (Gemini cost: ₹${Number(res?.cost_inr || 0).toFixed(2)}).`,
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
          "Marked done! After executing the order in Groww, click 'Sync Groww' to auto-confirm your exact fill.",
        );
      }
    } catch (e: any) {
      setError(e.message || "Could not save response");
    } finally {
      setBusyAction(false);
    }
  };

  if (loading && !overview) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 p-6">
        <div className="flex items-center gap-3 rounded-2xl border border-slate-200 bg-white px-6 py-4 shadow-sm">
          <RefreshCw size={18} className="animate-spin text-emerald-600" />
          <span className="text-sm font-semibold text-slate-800">
            Loading your Personal Investment Advisor...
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

  const anyMarkedExecutedPendingVerify = (rev?.actions || []).some(
    (a) => a.user_response?.status === "executed",
  );

  const pnlPct =
    p.invested_value > 0 && p.investment_pnl != null
      ? p.investment_pnl / (p.invested_value - (p.investment_pnl || 0))
      : null;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* ==================== TOP COMMAND HEADER ==================== */}
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1320px] items-center justify-between gap-4 px-4 py-3 sm:px-6">
          {/* Brand + Horizontal Navigation */}
          <div className="flex items-center gap-6">
            <button
              type="button"
              onClick={() => setTab("desk")}
              className="flex items-center gap-2.5 text-left"
            >
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-slate-900 text-emerald-400 shadow-xs">
                <TrendingUp size={18} strokeWidth={2.5} />
              </div>
              <div>
                <div className="text-base font-extrabold tracking-tight text-slate-900">
                  Maximum<span className="text-emerald-600">Delta</span>
                </div>
                <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                  AI Investment Advisor
                </div>
              </div>
            </button>

            <div className="hidden items-center gap-1 rounded-xl bg-slate-100 p-1 lg:flex">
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
            </div>
          </div>

          {/* Core Action Loop: Status + Sync Groww + Review Portfolio + Settings */}
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              className="hidden items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100 sm:inline-flex"
              title="Change auto-review schedule or connections"
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  overview.credentials.groww_ready
                    ? "bg-emerald-500"
                    : "bg-amber-400"
                }`}
              />
              <CalendarClock size={13} className="text-slate-400" />
              <span className="capitalize">{overview.schedule.cadence}</span>
            </button>

            <button
              type="button"
              disabled={liveJob.active}
              onClick={handleSyncGroww}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-bold text-slate-800 shadow-2xs hover:bg-slate-50"
            >
              <RefreshCw
                size={14}
                className={
                  liveJob.active && liveJob.label.includes("Sync")
                    ? "animate-spin text-emerald-600"
                    : "text-slate-600"
                }
              />
              Sync Groww
            </button>

            <button
              type="button"
              disabled={liveJob.active}
              onClick={() => handleRunReview(false, "manual")}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-bold text-white shadow-xs hover:bg-emerald-700"
            >
              <Sparkles size={14} />
              Review Portfolio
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
        <div className="flex gap-1 overflow-x-auto border-t border-slate-100 bg-slate-50 px-4 py-2 lg:hidden">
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
        </div>
      </header>

      {/* ==================== MAIN CONTENT ==================== */}
      <main className="mx-auto max-w-[1320px] space-y-6 px-4 py-6 sm:px-6">
        {/* LIVE STREAMING PROGRESS PANEL */}
        {liveJob.active && (
          <div className="rounded-2xl border border-emerald-300 bg-white p-5 shadow-sm">
            <div className="mb-2.5 flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <RefreshCw size={16} className="animate-spin text-emerald-600" />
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
            {liveJob.steps.length > 1 && (
              <div className="mt-3 flex flex-wrap gap-2">
                {liveJob.steps.slice(-3).map((st, idx) => (
                  <span
                    key={idx}
                    className="rounded-lg bg-slate-100 px-2.5 py-1 text-xs text-slate-600"
                  >
                    {st.message}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}

        {/* TOAST ALERTS */}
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

        {/* ==================== TAB 1: PORTFOLIO & ADVICE ==================== */}
        {tab === "desk" && (
          <div className="space-y-6">
            {/* 4-STAT EXECUTIVE SCOREBOARD */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4 tabular-nums">
              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Portfolio Market Value
                </div>
                <div className="mt-2 text-2xl font-extrabold tracking-tight text-slate-900">
                  {p.initialized ? formatINR(p.capital) : "₹0"}
                </div>
                <div className="mt-2 flex items-center justify-between text-xs text-slate-500">
                  <span>Cost: {formatINR(p.net_contributions - p.cash)}</span>
                  <span>
                    Synced {formatRelativeTime(overview.last_sync.synced_at)}
                  </span>
                </div>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Unrealized & Total P&L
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
                  <span>XIRR: {formatPct(overview.performance?.xirr, true)}</span>
                </div>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Available Groww Cash
                </div>
                <div className="mt-2 text-2xl font-extrabold tracking-tight text-slate-900">
                  {p.initialized ? formatINR(p.cash) : "₹0"}
                </div>
                <div className="mt-2 flex items-center justify-between text-xs text-slate-500">
                  <span>{p.holdings_count} active stock(s)</span>
                  <span>Target &lt;{overview.settings.preferred_focus_stocks + 2} high-conviction</span>
                </div>
              </div>

              <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
                <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Churn & Tax Protected
                </div>
                <div className="mt-2 text-2xl font-extrabold tracking-tight text-emerald-600">
                  {rev ? formatINR(rev.churn_and_tax_saved_inr) : "₹0"}
                </div>
                <div className="mt-2 flex items-center justify-between text-xs text-slate-500">
                  <span>
                    +{formatPct(overview.settings.long_term_hurdle_cagr)}/yr switch hurdle
                  </span>
                  <span>
                    AI: ₹{overview.ai_budget.monthly_spent_inr.toFixed(2)}/mo
                  </span>
                </div>
              </div>
            </div>

            {/* UNIFIED ADVISOR VERDICT & ACTION PLAN CARD (ZERO REDUNDANCY!) */}
            <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
              {!p.initialized ? (
                /* STATE A: BRAND NEW / EMPTY — ONE CLEAR STEP */
                <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-center">
                  <div>
                    <span className="rounded-lg bg-emerald-50 px-2.5 py-1 text-xs font-bold text-emerald-700">
                      Step 1 of 2 · Connect Portfolio
                    </span>
                    <h2 className="mt-2 text-xl font-bold text-slate-900">
                      Sync your Groww holdings to get personalized investment advice
                    </h2>
                    <p className="mt-1 max-w-2xl text-sm text-slate-600">
                      Pulls your live Groww stocks and cash balance in one click (read-only), fetches real-time Indian fundamentals & charts, and prepares your Gemini portfolio review.
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={liveJob.active}
                    onClick={handleSyncGroww}
                    className="inline-flex shrink-0 items-center gap-2 rounded-xl bg-slate-900 px-5 py-3 text-sm font-bold text-white shadow-xs hover:bg-slate-800"
                  >
                    <RefreshCw size={16} /> Sync Groww Now
                  </button>
                </div>
              ) : !rev ? (
                /* STATE B: SYNCED, READY FOR FIRST REVIEW */
                <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-center">
                  <div>
                    <span className="rounded-lg bg-emerald-50 px-2.5 py-1 text-xs font-bold text-emerald-700">
                      Portfolio Synced · Ready for AI Review
                    </span>
                    <h2 className="mt-2 text-xl font-bold text-slate-900">
                      Run your AI Portfolio Review across {p.holdings_count} holding(s) & 55+ market leaders
                    </h2>
                    <p className="mt-1 max-w-2xl text-sm text-slate-600">
                      Evaluates every stock you own on business quality, Reverse-DCF valuation, forensic risk, and tests whether any top Indian stock or ETF beats holding after exact STCG/LTCG taxes and Groww charges.
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={liveJob.active}
                    onClick={() => handleRunReview(false, "manual")}
                    className="inline-flex shrink-0 items-center gap-2 rounded-xl bg-emerald-600 px-5 py-3 text-sm font-bold text-white shadow-xs hover:bg-emerald-700"
                  >
                    <Sparkles size={16} /> Run AI Review
                  </button>
                </div>
              ) : (
                /* STATE C: ACTIVE CIO REVIEW & ACTION CARDS */
                <div>
                  <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-5">
                    <div className="max-w-4xl">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-2.5 py-1 text-xs font-bold text-white">
                          <Sparkles size={12} className="text-emerald-400" />
                          Advisor Verdict
                        </span>
                        <span className="rounded-lg bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-800">
                          {rev.cio?.market_posture || "High-Conviction Compounding"}
                        </span>
                        <span className="text-xs text-slate-400">
                          Reviewed {formatRelativeTime(rev.event_time)} · Gemini Cost ₹
                          {Number(rev.ai_telemetry.review_cost_inr || 0).toFixed(2)}
                        </span>
                      </div>

                      <h2 className="mt-3 text-xl font-bold tracking-tight text-slate-900 sm:text-2xl">
                        {rev.actions.length === 0
                          ? "Hold All Positions — Patience Beats Churn Today"
                          : rev.cio?.headline ||
                            `${rev.actions.length} High-Conviction Portfolio Action(s)`}
                      </h2>

                      {rev.cio?.executive_letter && (
                        <p className="mt-2 text-sm leading-relaxed text-slate-600">
                          {rev.cio.executive_letter}
                        </p>
                      )}
                    </div>

                    {overview.schedule.is_due && (
                      <button
                        type="button"
                        disabled={liveJob.active}
                        onClick={() =>
                          handleRunReview(overview.credentials.groww_ready, "scheduled")
                        }
                        className="inline-flex items-center gap-1.5 rounded-xl bg-amber-500 px-4 py-2 text-xs font-bold text-slate-950 hover:bg-amber-400"
                      >
                        <RefreshCw size={13} /> Scheduled Review Due — Refresh
                      </button>
                    )}
                  </div>

                  {anyMarkedExecutedPendingVerify && (
                    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-3 text-xs">
                      <span className="font-semibold text-emerald-950">
                        Placed your manual order(s) in the Groww app? Re-sync now to auto-verify fills and update your tax lots.
                      </span>
                      <button
                        type="button"
                        disabled={liveJob.active}
                        onClick={handleSyncGroww}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-700 px-3.5 py-2 text-xs font-bold text-white hover:bg-emerald-800"
                      >
                        <RefreshCw size={13} /> Re-Sync Groww & Verify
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
                    <div className="mt-5 flex flex-wrap items-center justify-between gap-4 rounded-xl border border-emerald-200 bg-emerald-50/60 p-4">
                      <div className="flex items-start gap-3">
                        <CheckCircle2
                          size={20}
                          className="mt-0.5 shrink-0 text-emerald-600"
                        />
                        <div className="text-sm text-slate-700">
                          <strong className="text-slate-900">
                            No buys or sells needed right now.
                          </strong>{" "}
                          No external stock or ETF beat your current holdings by your{" "}
                          <strong>
                            +{formatPct(overview.settings.long_term_hurdle_cagr)}/yr
                          </strong>{" "}
                          after-tax compounding bar — saving{" "}
                          <strong>{formatINR(rev.churn_and_tax_saved_inr)}</strong> in taxes and brokerage.
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => setTab("radar")}
                        className="inline-flex items-center gap-1 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-bold text-slate-800 hover:bg-slate-50"
                      >
                        Compare Stocks Manually <ArrowUpRight size={14} />
                      </button>
                    </div>
                  )}
                </div>
              )}
            </section>

            {/* ACTIVE HOLDINGS TABLE */}
            <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-bold text-slate-900">
                    Active Holdings ({holdings.length})
                  </h2>
                  <p className="text-xs text-slate-500">
                    Click any row to inspect full AI Bull vs. Bear analysis, Reverse-DCF valuation, and FIFO tax lots.
                  </p>
                </div>

                {holdings.length > 1 && (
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
                <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 py-12 text-center text-sm text-slate-500">
                  No active tradable holdings yet. Click <strong>Sync Groww</strong> above to load your portfolio.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs tabular-nums">
                    <thead>
                      <tr className="border-b border-slate-200 text-[11px] font-bold uppercase tracking-wider text-slate-400">
                        <th className="pb-3">Stock</th>
                        <th className="pb-3">Qty & Avg Buy</th>
                        <th className="pb-3">Live Price</th>
                        <th className="pb-3">Market Value & Wt</th>
                        <th className="pb-3">Net P&L</th>
                        <th className="pb-3">Thesis & 3Y Outlook</th>
                        <th className="pb-3">Tax Term</th>
                        <th className="pb-3 text-right">Advisor Call</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {filteredHoldings.map((h: RichHolding) => (
                        <tr
                          key={h.symbol}
                          onClick={() => setActiveDossierSymbol(h.symbol)}
                          className="group cursor-pointer transition hover:bg-slate-50"
                        >
                          <td className="py-4 pr-4">
                            <div className="text-sm font-bold text-slate-900 group-hover:text-emerald-700">
                              {h.trading_symbol}
                            </div>
                            <div className="max-w-[220px] truncate text-xs text-slate-500">
                              {h.company_name}
                            </div>
                          </td>

                          <td className="py-4 pr-4">
                            <div className="font-semibold text-slate-800">
                              {h.quantity} shares
                            </div>
                            <div className="text-xs text-slate-500">
                              Avg {formatINR(h.average_price)}
                            </div>
                          </td>

                          <td className="py-4 pr-4 text-sm font-bold text-slate-900">
                            {formatINR(h.current_price)}
                          </td>

                          <td className="py-4 pr-4">
                            <div className="text-sm font-bold text-slate-900">
                              {formatINR(h.market_value)}
                            </div>
                            <div className="mt-1 flex items-center gap-2">
                              <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-100">
                                <div
                                  className="h-full rounded-full bg-slate-700"
                                  style={{
                                    width: `${Math.min(100, h.weight * 100)}%`,
                                  }}
                                />
                              </div>
                              <span className="text-xs text-slate-500">
                                {formatPct(h.weight)}
                              </span>
                            </div>
                          </td>

                          <td className="py-4 pr-4">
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

                          <td className="py-4 pr-4">
                            <div className="flex items-center gap-1.5">
                              <span
                                className={`rounded-md px-2 py-0.5 text-[11px] font-bold uppercase ${
                                  h.thesis_status === "strong"
                                    ? "bg-emerald-100 text-emerald-800"
                                    : h.thesis_status === "broken"
                                      ? "bg-rose-100 text-rose-800"
                                      : "bg-amber-100 text-amber-800"
                                }`}
                              >
                                {h.thesis_status} · {h.conviction}/10
                              </span>
                              <span className="text-xs font-bold text-slate-700">
                                {formatPct(h.expected_3y_cagr)}/yr
                              </span>
                            </div>
                            <div className="mt-1 max-w-[230px] truncate text-xs text-slate-500">
                              {h.one_line_verdict}
                            </div>
                          </td>

                          <td className="py-4 pr-4">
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
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {/* CLEAN COLLAPSIBLE FOOTNOTE FOR UNLISTED / UNTRADABLE DEMAT ISINS (e.g. INE216D01026) */}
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
                    book cost — excluded from active trading)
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

        {/* ==================== TAB 2: EXPLORE MARKET ==================== */}
        {tab === "radar" && (
          <MarketRadarView
            overview={overview}
            initialCompareChallenger={compareSeedSymbol}
            onInspectSymbol={setActiveDossierSymbol}
            onRefresh={async () => {
              await loadOverview();
            }}
          />
        )}

        {/* ==================== TAB 3: ASK ADVISOR ==================== */}
        {tab === "advisor" && (
          <AdvisorHistoryView
            overview={overview}
            onInspectSymbol={setActiveDossierSymbol}
          />
        )}

        {/* ==================== TAB 4: TAX & RETURNS ==================== */}
        {tab === "wealth" && (
          <WealthTaxView
            overview={overview}
            onInspectSymbol={setActiveDossierSymbol}
            onRefresh={async () => {
              await loadOverview();
            }}
          />
        )}

        <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 pt-4 pb-8 text-xs text-slate-400">
          <span className="inline-flex items-center gap-1.5">
            <ShieldCheck size={14} /> Local SQLite Storage · Read-Only Groww Sync · You Execute All Trades Manually
          </span>
          <span>
            Gemini AI Usage: ₹{overview.ai_budget.monthly_spent_inr.toFixed(2)} / ₹
            {overview.ai_budget.monthly_limit_inr.toFixed(0)} monthly cap
          </span>
        </footer>
      </main>

      {/* ON-DEMAND FULL AI DOSSIER DRAWER */}
      <StockDossierDrawer
        symbol={activeDossierSymbol}
        onClose={() => setActiveDossierSymbol(null)}
        onUpdated={() => {
          loadOverview();
        }}
        onCompareInRadar={(chalSym) => {
          setCompareSeedSymbol(chalSym);
          setTab("radar");
        }}
      />

      {/* SETTINGS & SCHEDULE MODAL */}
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

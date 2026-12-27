"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  CalendarClock,
  CheckCircle2,
  Compass,
  LayoutDashboard,
  MessageSquare,
  PieChart,
  RefreshCw,
  Settings,
  ShieldCheck,
  Sparkles,
  Triangle,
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
  { id: "desk", label: "Action Desk", icon: LayoutDashboard },
  { id: "radar", label: "Market Radar", icon: Compass },
  { id: "advisor", label: "Advisor & History", icon: MessageSquare },
  { id: "wealth", label: "Wealth & Tax", icon: PieChart },
];

export default function PersonalAdvisorApp() {
  const [tab, setTab] = useState<WorkspaceTab>("desk");
  const [overview, setOverview] = useState<OverviewPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busyAction, setBusyAction] = useState(false);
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
      setError(e.message || "Unable to connect to local Advisor API");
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
      label: "Groww Portfolio Sync",
      progress: 8,
      message: "Connecting to Groww...",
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
        res?.bootstrapped
          ? `Synced & bootstrapped ${res.holdings_count} Groww holding(s) and ${formatINR(res.cash)} cash!`
          : verified > 0
            ? `Groww Re-Synced — automatically verified ${verified} executed recommendation(s)!`
            : `Groww portfolio synced (${res?.holdings_count ?? 0} holdings, ${formatINR(res?.cash)} cash).`,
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
        label: "AI Investor Review",
        progress: 6,
        message: "Initializing Quant + Gemini Investment Committee...",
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
            ? `Review complete — ${res.actions_count} high-conviction action(s) ready (AI cost: ₹${Number(res.cost_inr || 0).toFixed(2)}).`
            : `Review complete — Stay the Course (Hold All). AI cost: ₹${Number(res?.cost_inr || 0).toFixed(2)}.`,
        );
      } catch (e: any) {
        setError(e.message || "Advisor review failed");
      } finally {
        setLiveJob((prev) => ({ ...prev, active: false }));
      }
    },
    [loadOverview],
  );

  // On-demand resume catch-up: if user enabled `auto_run_due_on_open` and schedule is overdue, trigger once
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
          "Marked executed! Click 'Sync Groww' anytime after placing the trade in Groww to auto-verify your fills and tax lots.",
        );
      }
    } catch (e: any) {
      setError(e.message || "Could not record decision");
    } finally {
      setBusyAction(false);
    }
  };

  if (loading && !overview) {
    return (
      <div className="grid min-h-screen place-items-center bg-[#f5f7f3] p-6">
        <div className="flex items-center gap-3 rounded-2xl border border-[#dce3d8] bg-white px-6 py-4 shadow-xs">
          <RefreshCw size={18} className="animate-spin text-[#2d6a4f]" />
          <span className="text-sm font-medium text-[#1c2e24]">
            Opening your local Personal Investment Advisor...
          </span>
        </div>
      </div>
    );
  }

  if (!overview) {
    return (
      <div className="grid min-h-screen place-items-center bg-[#f5f7f3] p-6">
        <div className="max-w-md rounded-2xl border border-rose-200 bg-white p-6 text-center shadow-xs">
          <AlertCircle size={28} className="mx-auto text-rose-700" />
          <h1 className="mt-3 text-lg font-semibold text-[#1c2e24]">
            Local Advisor Backend Offline
          </h1>
          <p className="mt-1.5 text-xs text-[#5d6c62]">
            {error || "Start the local app with ./start.sh or make dev, then retry."}
          </p>
          <button
            type="button"
            onClick={() => {
              setLoading(true);
              loadOverview();
            }}
            className="mt-4 rounded-xl bg-[#233f32] px-4 py-2 text-xs font-semibold text-white"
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

  const niftyBench = (overview.performance?.benchmarks || []).find(
    (b: any) => b.symbol === "NIFTY500TRI",
  );

  return (
    <div className="min-h-screen bg-[#f5f7f3] text-[#1c2e24]">
      {/* TOP COMMAND HEADER */}
      <header className="sticky top-0 z-30 border-b border-[#dde3d9] bg-white/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1280px] flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          {/* Brand */}
          <div className="flex items-center gap-6">
            <button
              type="button"
              onClick={() => setTab("desk")}
              className="flex items-center gap-2.5 text-left"
            >
              <span className="grid h-9 w-9 place-items-center rounded-xl bg-[#233f32] text-white">
                <Triangle size={16} fill="currentColor" />
              </span>
              <div>
                <div className="text-[16px] font-bold tracking-tight text-[#1a2d23]">
                  maximum<span className="font-normal text-[#4c725e]">delta</span>
                </div>
                <div className="text-[10px] font-medium uppercase tracking-widest text-[#707e74]">
                  Personal AI Advisor · Local
                </div>
              </div>
            </button>

            {/* 4 Focused Workspaces */}
            <nav
              aria-label="Primary workspaces"
              className="hidden items-center gap-1 rounded-xl bg-[#f1f4ee] p-1 md:flex"
            >
              {WORKSPACES.map(({ id, label, icon: Icon }) => (
                <button
                  key={id}
                  type="button"
                  onClick={() => setTab(id)}
                  className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                    tab === id
                      ? "bg-white text-[#1a2d23] shadow-2xs"
                      : "text-[#58675d] hover:text-[#1a2d23]"
                  }`}
                >
                  <Icon size={14} />
                  {label}
                </button>
              ))}
            </nav>
          </div>

          {/* Primary Core Loop Buttons: Schedule Pill + Sync Groww + Run Review + Settings */}
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              className={`hidden items-center gap-1.5 rounded-full border px-3 py-1 text-[11px] font-medium sm:inline-flex ${
                overview.schedule.is_due
                  ? "border-amber-300 bg-amber-50 text-amber-900"
                  : "border-[#dce3d8] bg-[#f7f9f5] text-[#45564c]"
              }`}
              title="Configure periodic auto-review schedule"
            >
              <CalendarClock size={12} />
              {overview.schedule.cadence === "manual"
                ? "Manual Mode"
                : `Auto: ${overview.schedule.cadence}`}
            </button>

            <button
              type="button"
              disabled={liveJob.active}
              onClick={handleSyncGroww}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#cdd7ca] bg-white px-3.5 py-2 text-xs font-semibold text-[#1e3328] shadow-2xs hover:bg-[#f2f6ef]"
            >
              <RefreshCw
                size={14}
                className={
                  liveJob.active && liveJob.label.includes("sync")
                    ? "animate-spin"
                    : ""
                }
              />
              Sync Groww
            </button>

            <button
              type="button"
              disabled={liveJob.active}
              onClick={() => handleRunReview(false, "manual")}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#233f32] px-4 py-2 text-xs font-semibold text-white shadow-2xs hover:bg-[#172b22]"
            >
              <Sparkles size={14} />
              Run Review
            </button>

            <button
              type="button"
              onClick={() => setSettingsOpen(true)}
              aria-label="Open Settings"
              className="rounded-xl border border-[#dce3d8] bg-[#f7f9f5] p-2 text-[#44554b] hover:bg-[#eaf0e6]"
            >
              <Settings size={16} />
            </button>
          </div>
        </div>

        {/* Mobile Workspace Bar */}
        <div className="flex gap-1 overflow-x-auto border-t border-[#ebf0e8] bg-[#f8faf6] px-4 py-1.5 md:hidden">
          {WORKSPACES.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold ${
                tab === id
                  ? "bg-[#233f32] text-white"
                  : "text-[#58675d]"
              }`}
            >
              <Icon size={13} />
              {label}
            </button>
          ))}
        </div>
      </header>

      {/* MAIN CONTENT */}
      <main className="mx-auto max-w-[1280px] space-y-5 px-4 py-6 sm:px-6">
        {/* LIVE STREAMING PROGRESS CARD ("WATCH THE BRAIN THINK") */}
        {liveJob.active && (
          <div className="rounded-2xl border border-emerald-300 bg-white p-4 shadow-sm">
            <div className="mb-2 flex items-center justify-between text-xs">
              <span className="inline-flex items-center gap-2 font-semibold text-[#1b3327]">
                <RefreshCw size={14} className="animate-spin text-emerald-700" />
                {liveJob.message}
              </span>
              <span className="font-semibold text-emerald-800 tabular-nums">
                {liveJob.progress}%
              </span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-[#e6ece3]">
              <div
                className="h-full rounded-full bg-[#2d6a4f] transition-all duration-300"
                style={{ width: `${Math.max(6, liveJob.progress)}%` }}
              />
            </div>
            {liveJob.steps.length > 1 && (
              <div className="mt-2.5 flex flex-wrap gap-2 text-[11px] text-[#637268]">
                {liveJob.steps.slice(-3).map((st, idx) => (
                  <span
                    key={idx}
                    className="rounded-md bg-[#f4f7f2] px-2 py-0.5"
                  >
                    {st.message}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}

        {/* BANNERS: ERROR / NOTICE / SCHEDULE DUE */}
        {error && (
          <div
            role="alert"
            className="flex items-center justify-between gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-900"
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
            className="flex items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-950"
          >
            <span>{notice}</span>
            <button type="button" onClick={() => setNotice("")}>
              <X size={15} />
            </button>
          </div>
        )}

        {overview.schedule.is_due &&
          !liveJob.active &&
          (p.initialized || overview.credentials.groww_ready) && (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-200 bg-amber-50/80 px-5 py-3.5 text-xs">
              <div>
                <strong className="text-amber-950">
                  {overview.schedule.label}
                </strong>
                <span className="ml-2 text-amber-900">
                  Sync your latest Groww holdings and run a fresh Gemini CIO portfolio check in one click.
                </span>
              </div>
              <button
                type="button"
                onClick={() =>
                  handleRunReview(overview.credentials.groww_ready, "scheduled")
                }
                className="inline-flex items-center gap-1.5 rounded-xl bg-amber-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-amber-950"
              >
                <Sparkles size={13} /> Sync & Run Due Review
              </button>
            </div>
          )}

        {/* ==================== WORKSPACE 1: ACTION DESK ==================== */}
        {tab === "desk" && (
          <div className="space-y-6">
            {/* FIRST-TIME WELCOME CARD WHEN PORTFOLIO IS EMPTY */}
            {!p.initialized && (
              <section className="rounded-2xl border border-[#cfe0d4] bg-gradient-to-br from-[#1f3b2e] to-[#2c5240] p-6 text-white shadow-sm">
                <div className="max-w-2xl">
                  <span className="rounded-full bg-white/15 px-3 py-1 text-[11px] font-semibold uppercase tracking-wider">
                    Ready for 1-Click Setup
                  </span>
                  <h1 className="mt-3 font-serif text-2xl sm:text-3xl">
                    Connect Groww, review with real investor conviction, and compound long-term.
                  </h1>
                  <p className="mt-2 text-sm text-emerald-100/90">
                    Click <strong>Sync My Groww Portfolio</strong> to automatically pull your holdings and cash with zero manual forms — then click <strong>Run Review</strong> for your complete after-tax action plan.
                  </p>
                  <div className="mt-5 flex flex-wrap gap-3">
                    <button
                      type="button"
                      disabled={liveJob.active}
                      onClick={handleSyncGroww}
                      className="inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2.5 text-xs font-bold text-[#1b3327] hover:bg-emerald-50"
                    >
                      <RefreshCw size={14} /> Sync My Groww Portfolio
                    </button>
                    <button
                      type="button"
                      disabled={liveJob.active}
                      onClick={() => handleRunReview(false, "manual")}
                      className="inline-flex items-center gap-2 rounded-xl border border-white/30 bg-white/10 px-4 py-2.5 text-xs font-semibold text-white hover:bg-white/20"
                    >
                      <Sparkles size={14} /> Scan Market Opportunities Now
                    </button>
                    <button
                      type="button"
                      onClick={() => setSettingsOpen(true)}
                      className="inline-flex items-center gap-1.5 rounded-xl px-3 py-2.5 text-xs font-medium text-emerald-100 hover:underline"
                    >
                      Configure Groww / Schedule <ArrowRight size={13} />
                    </button>
                  </div>
                </div>
              </section>
            )}

            {/* 4 CRISP PORTFOLIO SUMMARY METRICS */}
            <div className="grid grid-cols-2 gap-3.5 lg:grid-cols-4 tabular-nums">
              <div className="rounded-2xl border border-[#d8e0d5] bg-[#1f392c] p-4 text-white">
                <div className="text-xs text-emerald-200/85">Net Portfolio Value</div>
                <div className="mt-1.5 text-2xl font-bold tracking-tight">
                  {p.initialized ? formatINR(p.capital) : "—"}
                </div>
                <div className="mt-2 flex items-center justify-between text-[11px] text-emerald-100/80">
                  <span>
                    {p.holdings_count} position{p.holdings_count === 1 ? "" : "s"} (Focus &lt;10)
                  </span>
                  <span>
                    Synced {formatRelativeTime(overview.last_sync.synced_at)}
                  </span>
                </div>
              </div>

              <div className="rounded-2xl border border-[#d9e1d6] bg-white p-4">
                <div className="text-xs text-[#6b786f]">Total Profit & XIRR</div>
                <div
                  className={`mt-1.5 text-2xl font-bold tracking-tight ${
                    (p.investment_pnl ?? 0) >= 0
                      ? "text-emerald-800"
                      : "text-rose-700"
                  }`}
                >
                  {p.initialized ? formatSignedINR(p.investment_pnl, true) : "—"}
                </div>
                <div className="mt-2 flex items-center justify-between text-[11px] text-[#6a776e]">
                  <span>XIRR: {formatPct(overview.performance?.xirr, true)}</span>
                  <span>
                    {niftyBench?.status === "available"
                      ? `vs Nifty 500: ${formatPct(niftyBench.relative_return, true)}`
                      : "Invested: " + formatINR(p.invested_value, true)}
                  </span>
                </div>
              </div>

              <div className="rounded-2xl border border-[#d9e1d6] bg-white p-4">
                <div className="text-xs text-[#6b786f]">Deployable Cash</div>
                <div className="mt-1.5 text-2xl font-bold tracking-tight text-[#1a2d23]">
                  {p.initialized ? formatINR(p.cash) : "—"}
                </div>
                <div className="mt-2 flex items-center justify-between text-[11px] text-[#6a776e]">
                  <span>
                    {p.capital && p.capital > 0
                      ? `${formatPct(p.cash / p.capital)} of portfolio`
                      : "Tactical dry powder"}
                  </span>
                  <span>Stocks & ETFs eligible</span>
                </div>
              </div>

              <div className="rounded-2xl border border-[#d9e1d6] bg-white p-4">
                <div className="text-xs text-[#6b786f]">
                  Tax & Churn Saved (Hold Discipline)
                </div>
                <div className="mt-1.5 text-2xl font-bold tracking-tight text-emerald-800">
                  {rev ? formatINR(rev.churn_and_tax_saved_inr) : "₹0"}
                </div>
                <div className="mt-2 flex items-center justify-between text-[11px] text-[#6a776e]">
                  <span>
                    AI Spend: ₹{overview.ai_budget.monthly_spent_inr.toFixed(1)}/mo
                  </span>
                  <span>
                    +{formatPct(overview.settings.long_term_hurdle_cagr)}/yr switch bar
                  </span>
                </div>
              </div>
            </div>

            {/* HERO SECTION: THE ADVISOR ACTION PLAN */}
            <section className="rounded-2xl border border-[#d5dfd2] bg-white p-6 shadow-xs">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-[#ebefe8] pb-4">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-[#eaf1ec] px-3 py-0.5 text-[11px] font-semibold uppercase tracking-wider text-[#203a2d]">
                      <Sparkles size={12} /> Personal CIO Action Plan
                    </span>
                    {rev && (
                      <>
                        <span className="rounded-full bg-[#f4f6f2] px-2.5 py-0.5 text-[11px] font-medium text-[#526258]">
                          {rev.cio?.market_posture || "High-Conviction Compounding"}
                        </span>
                        <span className="text-[11px] text-[#738077]">
                          Reviewed {formatRelativeTime(rev.event_time)} ·{" "}
                          {rev.ai_telemetry.cache_hits_zero_cost} cached (₹0) ·{" "}
                          Cost ₹{Number(rev.ai_telemetry.review_cost_inr || 0).toFixed(2)}
                        </span>
                      </>
                    )}
                  </div>

                  <h2 className="mt-2 font-serif text-2xl text-[#192b21]">
                    {!rev
                      ? "Run your first Advisor Review to get after-tax recommendations."
                      : rev.actions.length === 0
                        ? "Stay the Course — Hold All Positions."
                        : rev.cio?.headline ||
                          `${rev.actions.length} High-Conviction Action(s) Recommended`}
                  </h2>

                  {rev?.cio?.executive_letter && (
                    <p className="mt-2 max-w-4xl text-sm leading-relaxed text-[#3e4e44]">
                      {rev.cio.executive_letter}
                    </p>
                  )}
                </div>

                {!rev && (
                  <button
                    type="button"
                    disabled={liveJob.active}
                    onClick={() => handleRunReview(false, "manual")}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#233f32] px-4 py-2.5 text-xs font-semibold text-white hover:bg-[#172b22]"
                  >
                    <Sparkles size={14} /> Run First Review
                  </button>
                )}
              </div>

              {/* Post-Manual-Trade Re-Sync Verification Prompt */}
              {anyMarkedExecutedPendingVerify && (
                <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-300 bg-emerald-50 px-4 py-3 text-xs">
                  <span className="font-medium text-emerald-950">
                    Executed your manual trade(s) in Groww? Click{" "}
                    <strong>Re-Sync & Verify</strong> to automatically pull your real Groww fills and update FIFO tax lots.
                  </span>
                  <button
                    type="button"
                    disabled={liveJob.active}
                    onClick={handleSyncGroww}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-800 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-emerald-900"
                  >
                    <RefreshCw size={13} /> Re-Sync & Verify Execution
                  </button>
                </div>
              )}

              {/* Action Tickets OR Calm "Stay the Course" Celebration */}
              {rev && rev.actions.length > 0 && (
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
              )}

              {rev && rev.actions.length === 0 && (
                <div className="mt-4 flex flex-wrap items-center justify-between gap-4 rounded-xl border border-emerald-200 bg-emerald-50/50 p-4">
                  <div className="flex items-start gap-3">
                    <CheckCircle2
                      size={22}
                      className="mt-0.5 shrink-0 text-emerald-700"
                    />
                    <div className="text-xs leading-relaxed text-[#22382c]">
                      <strong className="text-sm text-emerald-950">
                        Patience wins today — zero churn needed.
                      </strong>
                      <p className="mt-0.5">
                        Every external stock & ETF on the radar was tested against your current holdings. None cleared your{" "}
                        <strong>
                          +{formatPct(overview.settings.long_term_hurdle_cagr)}/yr
                        </strong>{" "}
                        3-year after-tax hurdle after accounting for capital-gains tax and Groww charges (saving{" "}
                        <strong>{formatINR(rev.churn_and_tax_saved_inr)}</strong> in unnecessary friction).
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setTab("radar")}
                    className="rounded-xl border border-emerald-300 bg-white px-3.5 py-2 text-xs font-semibold text-emerald-950 hover:bg-emerald-50"
                  >
                    Explore Market Radar →
                  </button>
                </div>
              )}
            </section>

            {/* YOUR HOLDINGS HEALTH TABLE (CLICK ANY STOCK FOR FULL AI DOSSIER) */}
            <section className="rounded-2xl border border-[#d9e1d6] bg-white p-6 shadow-2xs">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-[17px] font-semibold text-[#1b2e24]">
                    Your Holdings & Living Theses ({holdings.length})
                  </h2>
                  <p className="text-xs text-[#69766d]">
                    Click any holding to inspect its complete AI Committee debate, Reverse-DCF implied growth, and FIFO LTCG lots.
                  </p>
                </div>

                <div className="flex gap-1.5">
                  {(
                    [
                      ["all", `All (${holdings.length})`],
                      [
                        "attention",
                        `Needs Attention (${
                          holdings.filter(
                            (h) =>
                              h.thesis_status !== "strong" ||
                              h.action_verdict !== "HOLD",
                          ).length
                        })`,
                      ],
                      [
                        "strong",
                        `Strong Compounders (${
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
                      className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                        holdingFilter === k
                          ? "bg-[#233f32] text-white"
                          : "bg-[#f2f5ef] text-[#516056] hover:bg-[#e6ece3]"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              {holdings.length === 0 ? (
                <div className="rounded-xl border border-dashed border-[#d8e0d5] bg-[#fafbf8] py-10 text-center text-xs text-[#69766d]">
                  No holdings synced yet. Click <strong>Sync Groww</strong> in the top bar (or add an entry in Wealth & Tax) to populate your portfolio.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs tabular-nums">
                    <thead>
                      <tr className="border-b border-[#e7ece4] text-[11px] uppercase tracking-wider text-[#6d7a71]">
                        <th className="pb-2.5">Company</th>
                        <th className="pb-2.5">Value & Weight</th>
                        <th className="pb-2.5">Unrealized P&L</th>
                        <th className="pb-2.5">Thesis Health</th>
                        <th className="pb-2.5">Est. 3Y CAGR</th>
                        <th className="pb-2.5">Tax / LTCG Status</th>
                        <th className="pb-2.5 text-right">Advisor Call</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#f0f3ed]">
                      {filteredHoldings.map((h: RichHolding) => (
                        <tr
                          key={h.symbol}
                          onClick={() => setActiveDossierSymbol(h.symbol)}
                          className="cursor-pointer transition hover:bg-[#f7f9f5]"
                        >
                          <td className="py-3.5 pr-3">
                            <div className="font-semibold text-sm text-[#1a2d23]">
                              {h.trading_symbol}
                            </div>
                            <div className="max-w-[230px] truncate text-[11px] text-[#6d7a71]">
                              {h.company_name} · {h.quantity} sh @{" "}
                              {formatINR(h.average_price)}
                            </div>
                          </td>

                          <td className="py-3.5 pr-3">
                            <div className="font-semibold text-[#1d3026]">
                              {formatINR(h.market_value)}
                            </div>
                            <div className="text-[11px] text-[#6e7b72]">
                              {formatPct(h.weight)} of portfolio
                            </div>
                          </td>

                          <td className="py-3.5 pr-3">
                            <div
                              className={`font-semibold ${
                                h.unrealized_pnl >= 0
                                  ? "text-emerald-700"
                                  : "text-rose-700"
                              }`}
                            >
                              {formatSignedINR(h.unrealized_pnl)}
                            </div>
                            <div
                              className={`text-[11px] ${
                                h.unrealized_pnl_pct >= 0
                                  ? "text-emerald-700"
                                  : "text-rose-700"
                              }`}
                            >
                              {formatPct(h.unrealized_pnl_pct, true)}
                            </div>
                          </td>

                          <td className="py-3.5 pr-3">
                            <span
                              className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                                h.thesis_status === "strong"
                                  ? "bg-emerald-100 text-emerald-900"
                                  : h.thesis_status === "broken"
                                    ? "bg-rose-100 text-rose-900"
                                    : "bg-amber-100 text-amber-900"
                              }`}
                            >
                              ● {h.thesis_status.toUpperCase()} ({h.conviction}/10)
                            </span>
                            <div className="mt-0.5 max-w-[220px] truncate text-[11px] text-[#66746b]">
                              {h.one_line_verdict}
                            </div>
                          </td>

                          <td className="py-3.5 pr-3 font-semibold text-emerald-800">
                            {formatPct(h.expected_3y_cagr)}/yr
                          </td>

                          <td className="py-3.5 pr-3">
                            <span
                              className={`rounded-md px-2 py-0.5 text-[11px] font-medium ${
                                h.ltcg.badge.includes("100%")
                                  ? "bg-emerald-50 text-emerald-800"
                                  : h.ltcg.nearest_days_to_ltcg != null &&
                                      h.ltcg.nearest_days_to_ltcg <= 60
                                    ? "bg-amber-100 text-amber-900 font-semibold"
                                    : "bg-[#f2f4f0] text-[#4f5e54]"
                              }`}
                            >
                              {h.ltcg.badge}
                            </span>
                          </td>

                          <td className="py-3.5 text-right">
                            <span
                              className={`rounded-full px-2.5 py-1 text-[11px] font-bold ${
                                h.action_verdict === "HOLD"
                                  ? "bg-[#eef3ec] text-[#233f32]"
                                  : h.action_verdict === "WAIT_FOR_LTCG"
                                    ? "bg-amber-100 text-amber-900"
                                    : "bg-indigo-100 text-indigo-900"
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
            </section>
          </div>
        )}

        {/* ==================== WORKSPACE 2: MARKET RADAR ==================== */}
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

        {/* ==================== WORKSPACE 3: ADVISOR & HISTORY ==================== */}
        {tab === "advisor" && (
          <AdvisorHistoryView
            overview={overview}
            onInspectSymbol={setActiveDossierSymbol}
          />
        )}

        {/* ==================== WORKSPACE 4: WEALTH & TAX ==================== */}
        {tab === "wealth" && (
          <WealthTaxView
            overview={overview}
            onInspectSymbol={setActiveDossierSymbol}
            onRefresh={async () => {
              await loadOverview();
            }}
          />
        )}

        {/* FOOTER */}
        <footer className="flex flex-wrap items-center justify-between gap-2 border-t border-[#e2e7df] pt-4 pb-8 text-[11px] text-[#738077]">
          <span className="inline-flex items-center gap-1.5">
            <ShieldCheck size={13} /> 100% Local SQLite Storage · Read-Only Groww Sync · Manual Execution Control
          </span>
          <span>
            Gemini AI Spend: ₹{overview.ai_budget.monthly_spent_inr.toFixed(2)} / ₹
            {overview.ai_budget.monthly_limit_inr.toFixed(0)} monthly cap
          </span>
        </footer>
      </main>

      {/* ON-DEMAND DEEP DOSSIER DRAWER (LAYER 3) */}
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

"use client";
import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Bot,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Cpu,
  Filter,
  GitBranch,
  Layers,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Users,
  Workflow,
  X,
  XCircle,
  Zap,
} from "lucide-react";
import type {
  AgentBlueprint,
  AgentCallsPayload,
  AuditTrailPayload,
  DecisionStep,
  InterAgentHighlight,
  OverviewPayload,
  PickScoreBreakdown,
  PipelineStage,
} from "../../lib/v2-types";
import {
  formatINR,
  formatPct,
  formatRelativeTime,
  v2Request,
} from "../../lib/v2-api";
import { RoleOutputBlocks } from "./RoleOutputBlocks";
import { EngineModeBadge, EngineModeLegend } from "./EngineModeBadge";

type AuditSubTab = "blueprint" | "funnel" | "committee" | "telemetry";

const ROLE_META: Record<string, { label: string; desc: string }> = {
  macro_strategist: {
    label: "Macro & Policy Strategist",
    desc: "India policy, PLI, trade deals & sector flows",
  },
  fundamental_screener: {
    label: "Fundamental Screener",
    desc: "Growth, ROCE, valuation & momentum fit",
  },
  trap_detector: {
    label: "Risk & Trap Detector",
    desc: "Excludes froth, weak cash conversion & traps",
  },
  swap_arbitrageur: {
    label: "Swap & Tax Strategist",
    desc: "Weighs replacement edge after STCG/LTCG tax",
  },
};

const WEIGHT_LABELS: { key: string; label: string; color: string }[] = [
  { key: "base", label: "Expected Return", color: "bg-emerald-500" },
  { key: "sharpe", label: "Risk-Adjusted", color: "bg-sky-500" },
  { key: "quant", label: "Quality & Quant", color: "bg-indigo-500" },
  { key: "pre", label: "Momentum Pre-Score", color: "bg-amber-500" },
];

const REJECTION_LABELS: Record<string, string> = {
  no_data: "No price feed",
  insufficient_history: "<120d history",
  stale_quote: "Stale quote (>10d)",
  illiquid: "Low liquidity",
  error: "Fetch error",
};

function formatAuditTarget(target: string | null | undefined): string {
  if (!target) return "—";
  if (target === "portfolio") return "Portfolio Review";
  if (target === "chat") return "Advisor Chat";
  if (target.startsWith("market_")) return `Market Scan (${target.slice(7)})`;
  if (target.includes(":")) return target.split(":").pop() || target;
  return target;
}

function stepBadge(status: DecisionStep["status"]) {
  if (status === "pass")
    return {
      icon: CheckCircle2,
      ring: "border-emerald-200 bg-emerald-50/50",
      text: "text-emerald-700",
    };
  if (status === "fail")
    return {
      icon: XCircle,
      ring: "border-rose-200 bg-rose-50/50",
      text: "text-rose-700",
    };
  if (status === "warn")
    return {
      icon: AlertTriangle,
      ring: "border-amber-200 bg-amber-50/50",
      text: "text-amber-700",
    };
  return {
    icon: Activity,
    ring: "border-slate-200 bg-slate-50",
    text: "text-slate-500",
  };
}

function ScoreBars({ sb }: { sb: PickScoreBreakdown }) {
  const rankMap: Record<string, number | null> = {
    base: sb.base_rank,
    sharpe: sb.sharpe_rank,
    quant: sb.quant_rank,
    pre: sb.pre_rank,
  };
  return (
    <div className="space-y-2">
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {WEIGHT_LABELS.map(({ key, label, color }) => {
          const val = rankMap[key];
          const w = (sb.weights?.[key] ?? 0) * 100;
          return (
            <div key={key} className="rounded-lg border border-slate-100 bg-white px-3 py-2">
              <div className="flex items-center justify-between text-[11px]">
                <span className="font-semibold text-slate-700">
                  {label}{" "}
                  <span className="font-normal text-slate-400">
                    ({w.toFixed(0)}% wt)
                  </span>
                </span>
                <span className="font-bold text-slate-900 tabular-nums">
                  {val != null ? `${val.toFixed(1)}th` : "—"}
                </span>
              </div>
              <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                <div
                  className={`h-full rounded-full ${color}`}
                  style={{ width: `${Math.max(0, Math.min(100, val ?? 0))}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>
      <div className="flex flex-wrap items-center gap-2 text-[11px] text-slate-600">
        <span>
          Raw Score: <strong className="text-slate-900">{sb.raw_score.toFixed(1)}</strong>
        </span>
        <ArrowRight size={11} className="text-slate-400" />
        <span>
          Final Score: <strong className="text-emerald-700">{sb.final_score.toFixed(1)}</strong>
        </span>
        <span className="text-slate-400">
          (Rank #{sb.rank} of {sb.eligible_pool})
        </span>
        {sb.penalties?.length > 0 &&
          sb.penalties.map((p, i) => (
            <span
              key={i}
              className="rounded-md bg-amber-100 px-2 py-0.5 font-semibold text-amber-800"
            >
              {p}
            </span>
          ))}
        {sb.synthetic && (
          <span className="rounded-md bg-slate-100 px-2 py-0.5 text-slate-500">
            Reconstructed from saved scan — re-scan for exact percentile ranks
          </span>
        )}
      </div>
    </div>
  );
}

export function DecisionTrailView({
  overview,
  onInspectSymbol,
}: {
  overview: OverviewPayload;
  onInspectSymbol: (symbol: string) => void;
}) {
  const [subTab, setSubTab] = useState<AuditSubTab>("blueprint");
  const [selectedPipeline, setSelectedPipeline] = useState<"market_finder" | "portfolio_review">("market_finder");
  const [agentCategory, setAgentCategory] = useState<string>("All");
  const [data, setData] = useState<AuditTrailPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [expandedPick, setExpandedPick] = useState<string | null>(null);
  const [expandedStock, setExpandedStock] = useState<string | null>(null);
  const [inspectAgent, setInspectAgent] = useState<{ id: string; name: string } | null>(null);
  const [agentCalls, setAgentCalls] = useState<AgentCallsPayload | null>(null);
  const [loadingCalls, setLoadingCalls] = useState(false);
  const [callsError, setCallsError] = useState("");
  const [expandedCallId, setExpandedCallId] = useState<string | null>(null);

  const openAgentCalls = useCallback(
    async (agentId: string, agentName: string, focusCallId?: string) => {
      setInspectAgent({ id: agentId, name: agentName });
      setAgentCalls(null);
      setCallsError("");
      setExpandedCallId(null);
      setLoadingCalls(true);
      try {
        const res = await v2Request<AgentCallsPayload>(
          `audit-trail/agents/${encodeURIComponent(agentId)}/calls`,
        );
        setAgentCalls(res);
        if (focusCallId && res.calls?.some((c) => c.id === focusCallId)) {
          setExpandedCallId(focusCallId);
        } else if (res.calls?.[0]?.id) {
          setExpandedCallId(res.calls[0].id);
        }
      } catch (e: any) {
        setCallsError(e.message || "Could not load agent calls");
      } finally {
        setLoadingCalls(false);
      }
    },
    [],
  );

  useEffect(() => {
    if (!inspectAgent) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setInspectAgent(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [inspectAgent]);

  const loadTrail = useCallback(async () => {
    setLoading(true);
    try {
      const res = await v2Request<AuditTrailPayload>("audit-trail");
      setData(res);
      setError("");
      if (!expandedPick && res.market_finder?.picks_audit?.[0]) {
        setExpandedPick(res.market_finder.picks_audit[0].symbol);
      }
      if (!expandedStock && res.portfolio_review?.stock_trails?.[0]) {
        setExpandedStock(res.portfolio_review.stock_trails[0].symbol);
      }
    } catch (e: any) {
      setError(e.message || "Could not load decision trail");
    } finally {
      setLoading(false);
    }
  }, [expandedPick, expandedStock]);

  useEffect(() => {
    loadTrail();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [overview.settings.investment_horizon, overview.active_review?.id]);

  const mf = data?.market_finder;
  const pr = data?.portfolio_review;
  const ap = data?.agent_performance;
  const ft = mf?.funnel_trace;
  const ah = ft?.active_horizon_funnel;

  const rejectionEntries = Object.entries(ft?.rejected_counts || {}).filter(
    ([, count]) => count > 0,
  );

  return (
    <div className="space-y-5">
      {/* Header Banner */}
      <section className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white px-6 py-4 shadow-sm">
        <div>
          <div className="flex items-center gap-2">
            <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-slate-900 text-white">
              <GitBranch size={16} />
            </span>
            <h2 className="text-lg font-extrabold tracking-tight text-slate-900">
              Decision Trail &amp; Agent Audit
            </h2>
            <span className="rounded-md bg-emerald-100 px-2 py-0.5 text-[11px] font-bold text-emerald-800">
              {overview.settings.investment_horizon} Window
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Glass-box audit of how stocks were filtered, ranked, debated by each agent, and how every AI model performed.
          </p>
          <div className="mt-2">
            <EngineModeLegend />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={loadTrail}
            disabled={loading}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100"
          >
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} />
            Refresh Trail
          </button>
        </div>
      </section>

      {/* Sub-tab Navigation */}
      <div className="flex flex-wrap items-center gap-1.5 rounded-2xl border border-slate-200 bg-white p-1.5 shadow-sm">
        {(
          [
            ["blueprint", "Architecture & Process", Layers],
            ["funnel", "Market Finder Funnel", Filter],
            ["committee", "Committee & Stock Trail", Users],
            ["telemetry", "Agent Performance & Runs", Cpu],
          ] as const
        ).map(([id, label, Icon]) => (
          <button
            key={id}
            type="button"
            onClick={() => setSubTab(id)}
            className={`inline-flex items-center gap-2 rounded-xl px-4 py-2 text-xs font-bold transition ${
              subTab === id
                ? "bg-slate-900 text-white shadow-sm"
                : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
            }`}
          >
            <Icon size={14} />
            {label}
          </button>
        ))}
      </div>

      {error && (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-800">
          {error}
        </div>
      )}

      {loading && !data ? (
        <div className="flex items-center gap-2.5 rounded-2xl border border-slate-200 bg-white px-5 py-4 text-xs font-medium text-slate-600 shadow-sm">
          <RefreshCw size={14} className="animate-spin text-emerald-600" />
          <span>Loading decision trail &amp; agent telemetry...</span>
        </div>
      ) : (
        data && (
          <>
            {/* ==================== SUB-TAB 0: ARCHITECTURE & PROCESS ==================== */}
            {subTab === "blueprint" && (() => {
              const arch = data.system_architecture;
              const highlights: InterAgentHighlight[] = arch?.inter_agent_highlights || [];
              const agents: AgentBlueprint[] = arch?.agents || [];
              const pipelineStages: PipelineStage[] =
                arch?.pipelines?.[selectedPipeline] || [];
              const filteredAgents =
                agentCategory === "All"
                  ? agents
                  : agents.filter((a) => a.category === agentCategory);
              const categories = [
                "All",
                "Deterministic Gates",
                "Investment Committee",
                "Discovery & Advisory",
              ];
              return (
                <div className="space-y-5">
                  {/* Live Multi-Agent Reasoning Highlights */}
                  {highlights.length > 0 && (
                    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <div className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-indigo-700">
                            <Zap size={13} /> Live Multi-Agent Reasoning Highlights
                          </div>
                          <p className="mt-0.5 text-[11px] text-slate-500">
                            Real overrides, cost-control hits, and arbitration handoffs detected from your current SQLite run state.
                          </p>
                        </div>
                      </div>
                      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                        {highlights.map((h, i) => {
                          const borderCls =
                            h.severity === "warn"
                              ? "border-amber-200 bg-amber-50/50"
                              : h.severity === "success"
                                ? "border-emerald-200 bg-emerald-50/50"
                                : "border-indigo-200 bg-indigo-50/40";
                          const badgeCls =
                            h.severity === "warn"
                              ? "bg-amber-100 text-amber-800"
                              : h.severity === "success"
                                ? "bg-emerald-100 text-emerald-800"
                                : "bg-indigo-100 text-indigo-800";
                          return (
                            <div
                              key={i}
                              className={`rounded-xl border p-4 ${borderCls}`}
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <span className={`rounded-md px-2 py-0.5 text-[10px] font-bold uppercase ${badgeCls}`}>
                                  {h.badge}
                                </span>
                                <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                                  {h.category}
                                </span>
                              </div>
                              <h4 className="mt-2 text-sm font-extrabold text-slate-900">
                                {h.title}
                              </h4>
                              <p className="mt-1 text-xs leading-relaxed text-slate-700">
                                {h.detail}
                              </p>
                              <div className="mt-2.5 flex flex-wrap gap-1.5">
                                {h.agents_involved.map((ag) => (
                                  <span
                                    key={ag}
                                    className="rounded-md border border-white/80 bg-white/80 px-2 py-0.5 text-[10px] font-semibold text-slate-700"
                                  >
                                    {ag}
                                  </span>
                                ))}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </section>
                  )}

                  {/* End-to-End 6-Stage Process Trail */}
                  <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                    <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <div className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-500">
                          <Workflow size={13} /> End-to-End Process Trail
                        </div>
                        <p className="mt-0.5 text-[11px] text-slate-500">
                          Deterministic gates run cheaply first; Gemini AI roles run only on shortlisted or materially changed stocks.
                        </p>
                      </div>
                      <div className="inline-flex rounded-xl border border-slate-200 bg-slate-50 p-1">
                        <button
                          type="button"
                          onClick={() => setSelectedPipeline("market_finder")}
                          className={`rounded-lg px-3 py-1.5 text-xs font-bold transition ${
                            selectedPipeline === "market_finder"
                              ? "bg-slate-900 text-white shadow-sm"
                              : "text-slate-600 hover:text-slate-900"
                          }`}
                        >
                          Market Finder Pipeline (6 Stages)
                        </button>
                        <button
                          type="button"
                          onClick={() => setSelectedPipeline("portfolio_review")}
                          className={`rounded-lg px-3 py-1.5 text-xs font-bold transition ${
                            selectedPipeline === "portfolio_review"
                              ? "bg-slate-900 text-white shadow-sm"
                              : "text-slate-600 hover:text-slate-900"
                          }`}
                        >
                          Portfolio Review Pipeline (6 Stages)
                        </button>
                      </div>
                    </div>

                    <div className="relative space-y-3 pl-1">
                      <div className="absolute bottom-6 left-[18px] top-6 w-0.5 bg-slate-200" aria-hidden="true" />
                      {pipelineStages.map((st) => {
                        const isAI = st.engine_type === "Gemini AI";
                        const dotCls =
                          st.status === "complete"
                            ? isAI
                              ? "bg-indigo-600 text-white"
                              : "bg-emerald-600 text-white"
                            : st.status === "partial"
                              ? "bg-amber-500 text-white"
                              : "bg-slate-300 text-slate-700";
                        return (
                          <div key={st.step} className="relative flex gap-3.5">
                            <div
                              className={`relative z-10 mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-extrabold shadow-sm ${dotCls}`}
                            >
                              {st.step}
                            </div>
                            <div className="flex-1 rounded-xl border border-slate-200 bg-slate-50/70 p-4">
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div className="flex flex-wrap items-center gap-2">
                                  <h4 className="text-sm font-extrabold text-slate-900">
                                    {st.title}
                                  </h4>
                                  <EngineModeBadge mode={isAI ? "ai" : "deterministic"} />
                                  <span className="rounded-md bg-white px-2 py-0.5 text-[10px] font-semibold text-slate-600 border border-slate-200">
                                    {st.agent_name}
                                  </span>
                                </div>
                                <div className="flex flex-wrap items-center gap-1.5 text-[11px] tabular-nums">
                                  <span className="rounded-md bg-slate-900 px-2 py-0.5 font-bold text-white">
                                    {st.live_artifact}
                                  </span>
                                  <span className="rounded-md bg-white px-2 py-0.5 font-semibold text-slate-600 border border-slate-200">
                                    {st.cost_note}
                                  </span>
                                </div>
                              </div>
                              <p className="mt-1.5 text-xs leading-relaxed text-slate-700">
                                {st.purpose}
                              </p>
                              <div className="mt-2.5 flex flex-wrap items-center gap-2 text-[11px]">
                                <span className="rounded-md bg-white px-2 py-1 border border-slate-200 text-slate-600">
                                  <strong className="text-slate-800">In:</strong> {st.input_summary}
                                </span>
                                <ArrowRight size={12} className="text-slate-400" />
                                <span className="rounded-md bg-white px-2 py-1 border border-slate-200 text-slate-600">
                                  <strong className="text-slate-800">Out:</strong> {st.output_summary}
                                </span>
                              </div>
                              <div className="mt-2 flex items-center gap-1.5 text-[11px] text-slate-500">
                                <ShieldCheck size={12} className="shrink-0 text-emerald-600" />
                                <span><strong>Guardrail:</strong> {st.guardrail}</span>
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </section>

                  {/* Multi-Agent Roster & Capabilities */}
                  <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                    <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                      <div>
                        <div className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-500">
                          <Bot size={13} /> Multi-Agent Roster &amp; Role Capabilities ({agents.length} Agents)
                        </div>
                        <p className="mt-0.5 text-[11px] text-slate-500">
                          Every agent has a narrow mandate, explicit input/output contract, and hard guardrails.
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {categories.map((cat) => (
                          <button
                            key={cat}
                            type="button"
                            onClick={() => setAgentCategory(cat)}
                            className={`rounded-lg px-2.5 py-1 text-[11px] font-bold transition ${
                              agentCategory === cat
                                ? "bg-slate-900 text-white"
                                : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                            }`}
                          >
                            {cat === "All" ? `All (${agents.length})` : cat}
                          </button>
                        ))}
                      </div>
                    </div>

                    <div className="grid grid-cols-1 gap-3.5 lg:grid-cols-2">
                      {filteredAgents.map((ag) => {
                        const isAI = ag.engine_type === "Gemini AI";
                        return (
                          <div
                            key={ag.id}
                            className="flex flex-col justify-between rounded-xl border border-slate-200 bg-slate-50/50 p-4"
                          >
                            <div>
                              <div className="flex flex-wrap items-start justify-between gap-2">
                                <div>
                                  <div className="flex flex-wrap items-center gap-1.5">
                                    <EngineModeBadge mode={isAI ? "ai" : "deterministic"} />
                                    <span className="rounded-md bg-white px-2 py-0.5 text-[10px] font-semibold text-slate-600 border border-slate-200">
                                      {ag.role_badge}
                                    </span>
                                    {ag.execution_pattern && (
                                      <span className="rounded-md bg-slate-200/70 px-2 py-0.5 text-[10px] font-semibold text-slate-700">
                                        {ag.execution_pattern}
                                      </span>
                                    )}
                                    <span className="text-[10px] font-medium text-slate-400">
                                      {ag.pipeline}
                                    </span>
                                  </div>
                                  <h4 className="mt-1.5 text-sm font-extrabold text-slate-900">
                                    {ag.name}
                                  </h4>
                                </div>
                              </div>
                              <p className="mt-1.5 text-xs leading-relaxed text-slate-700">
                                {ag.purpose}
                              </p>
                              <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2 text-[11px]">
                                <div className="rounded-lg border border-slate-200 bg-white p-2.5">
                                  <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                                    Inputs
                                  </div>
                                  <ul className="mt-1 space-y-0.5 text-slate-700">
                                    {ag.inputs.map((inp) => (
                                      <li key={inp}>• {inp}</li>
                                    ))}
                                  </ul>
                                </div>
                                <div className="rounded-lg border border-slate-200 bg-white p-2.5">
                                  <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                                    Outputs
                                  </div>
                                  <ul className="mt-1 space-y-0.5 text-slate-700">
                                    {ag.outputs.map((out) => (
                                      <li key={out}>• {out}</li>
                                    ))}
                                  </ul>
                                </div>
                              </div>
                              <div className="mt-2.5 flex flex-wrap gap-1.5 text-[10px]">
                                {ag.guardrails.map((g) => (
                                  <span
                                    key={g}
                                    className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-0.5 font-medium text-slate-600"
                                  >
                                    <ShieldCheck size={10} className="text-emerald-600" />
                                    {g}
                                  </span>
                                ))}
                              </div>
                            </div>
                            <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-200/80 pt-2.5 text-[11px] tabular-nums">
                              {ag.calls != null && ag.calls > 0 ? (
                                <button
                                  type="button"
                                  onClick={() => openAgentCalls(ag.id, ag.name)}
                                  className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-2.5 py-1 text-[11px] font-bold text-white transition hover:bg-indigo-700"
                                >
                                  Inspect {ag.calls} call(s)
                                  <ArrowRight size={11} />
                                </button>
                              ) : (
                                <span className="font-semibold text-slate-800">
                                  {ag.live_metric}
                                </span>
                              )}
                              <div className="flex flex-wrap items-center gap-2 text-slate-500">
                                {ag.calls != null && ag.calls > 0 ? (
                                  <>
                                    <span>{ag.avg_latency_sec?.toFixed(2)}s avg</span>
                                    <span>·</span>
                                    <span className="font-bold text-emerald-700">
                                      ₹{(ag.cost_inr ?? 0).toFixed(2)}
                                    </span>
                                  </>
                                ) : (
                                  <span className="font-bold text-emerald-700">₹0</span>
                                )}
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </section>
                </div>
              );
            })()}

            {/* ==================== SUB-TAB 1: MARKET FINDER FUNNEL ==================== */}
            {subTab === "funnel" && (
              <div className="space-y-5">
                {!mf?.available ? (
                  <div className="rounded-2xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
                    <Filter size={28} className="mx-auto text-slate-400" />
                    <p className="mt-2 text-sm font-bold text-slate-800">
                      No Market Finder scan recorded yet
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      Go to Market Finder and run a scan to populate the full selection funnel and score breakdowns.
                    </p>
                  </div>
                ) : (
                  <>
                    {/* 6-Stage Funnel Strip */}
                    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <h3 className="text-sm font-bold text-slate-900">
                            6-Stage Selection Funnel ({mf.active_horizon})
                          </h3>
                          <p className="text-[11px] text-slate-500">
                            Scan {mf.run_id} · {formatRelativeTime(mf.generated_at || null)}
                            {mf.ai_verified_at &&
                              ` · AI verified ${formatRelativeTime(mf.ai_verified_at)}`}
                          </p>
                        </div>
                        {mf.memo_telemetry && (
                          <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                            <span className="rounded-md bg-slate-100 px-2 py-1 font-semibold text-slate-700">
                              Model: {mf.memo_telemetry.model_used || "local"}
                            </span>
                            {mf.memo_telemetry.thinking_level &&
                              mf.memo_telemetry.thinking_level !== "off" && (
                                <span className="rounded-md bg-indigo-50 px-2 py-1 font-semibold text-indigo-700">
                                  Thinking: {mf.memo_telemetry.thinking_level}
                                </span>
                              )}
                            {mf.memo_telemetry.fallback_used && (
                              <span className="rounded-md bg-amber-100 px-2 py-1 font-semibold text-amber-800">
                                Fallback from {mf.memo_telemetry.requested_model}
                              </span>
                            )}
                            <span className="rounded-md bg-emerald-50 px-2 py-1 font-semibold text-emerald-700 tabular-nums">
                              Cost: ₹{Number(mf.memo_telemetry.cost_inr || 0).toFixed(2)}
                            </span>
                          </div>
                        )}
                      </div>

                      <div className="grid grid-cols-2 gap-2.5 md:grid-cols-3 lg:grid-cols-6">
                        {(
                          [
                            ["1. Universe Loaded", ft?.universe_total ?? 0, "Nifty 500 + ETFs", "deterministic"],
                            ["2. Liquid & Valid", ft?.passed_liquidity_gate ?? 0, "≥120d & ADV floor", "deterministic"],
                            ["3. Shortlisted", ft?.shortlist_total ?? 0, "Momentum & trend", "deterministic"],
                            [
                              "4. Fundamentals OK",
                              ft?.fundamentals_ok ?? 0,
                              `${ft?.fundamentals_ok ?? 0} / ${ft?.fundamentals_attempted ?? 0} fetched (rest price-only)`,
                              "deterministic",
                            ],
                            [
                              "5. Eligible Pool",
                              ah?.eligible_count ?? mf.picks_audit.length,
                              "Passed forensic gate",
                              "deterministic",
                            ],
                            [
                              "6. Final Picks",
                              mf.picks_audit.length,
                              `${mf.macro_headlines_count || 0} macro news`,
                              mf.memo_telemetry?.mode === "gemini" ? "hybrid" : "deterministic",
                            ],
                          ] as const
                        ).map(([title, count, sub, mode]) => (
                          <div
                            key={String(title)}
                            className="rounded-xl border border-slate-200 bg-slate-50 p-3"
                          >
                            <div className="text-[11px] font-semibold text-slate-500">
                              {title}
                            </div>
                            <div className="mt-1 text-2xl font-extrabold tracking-tight text-slate-900 tabular-nums">
                              {count}
                            </div>
                            <div className="mt-0.5 text-[10px] text-slate-400">{sub}</div>
                            <div className="mt-2">
                              <EngineModeBadge mode={mode} compact />
                            </div>
                          </div>
                        ))}
                      </div>

                      {/* Exclusions & Rejections */}
                      {(rejectionEntries.length > 0 ||
                        (ah?.excluded_forensic?.length ?? 0) > 0 ||
                        (ah?.sector_capped?.length ?? 0) > 0 ||
                        (ah?.excluded_negative_base ?? 0) > 0) && (
                        <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3 text-[11px]">
                          <span className="font-bold text-slate-500">Filtered Out:</span>
                          {rejectionEntries.map(([reason, cnt]) => (
                            <span
                              key={reason}
                              className="rounded-md bg-slate-100 px-2 py-0.5 font-medium text-slate-700"
                            >
                              {REJECTION_LABELS[reason] || reason}: {cnt}
                            </span>
                          ))}
                          {(ah?.excluded_negative_base ?? 0) > 0 && (
                            <span className="rounded-md bg-amber-50 px-2 py-0.5 font-medium text-amber-800">
                              Negative base outlook: {ah?.excluded_negative_base}
                            </span>
                          )}
                          {ah?.excluded_forensic?.map((x) => (
                            <span
                              key={x.symbol}
                              className="inline-flex items-center gap-1 rounded-md bg-rose-50 px-2 py-0.5 font-semibold text-rose-700"
                            >
                              <ShieldAlert size={11} /> {x.trading_symbol} (Forensic)
                            </span>
                          ))}
                          {ah?.sector_capped?.map((x) => (
                            <span
                              key={x.symbol}
                              className="rounded-md bg-indigo-50 px-2 py-0.5 font-medium text-indigo-700"
                            >
                              {x.trading_symbol} (Sector cap: {x.sector})
                            </span>
                          ))}
                        </div>
                      )}
                    </section>

                    {/* Active Strategy Weights & 4 AI Picker Roles */}
                    <section className="grid grid-cols-1 gap-4 lg:grid-cols-5">
                      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-xs font-bold uppercase tracking-wider text-slate-400">
                            Scoring Formula ({mf.active_horizon})
                          </span>
                          <EngineModeBadge mode="deterministic" compact />
                        </div>
                        <h3 className="mt-1 text-sm font-bold text-slate-900">
                          {mf.strategy.name}
                        </h3>
                        <p className="mt-1 text-xs leading-relaxed text-slate-600">
                          {mf.strategy.summary}
                        </p>
                        <div className="mt-3 space-y-2">
                          {WEIGHT_LABELS.map(({ key, label, color }) => {
                            const w = (mf.strategy.weights?.[key] ?? 0) * 100;
                            return (
                              <div key={key} className="text-xs">
                                <div className="flex justify-between">
                                  <span className="font-medium text-slate-700">
                                    {label}
                                  </span>
                                  <span className="font-bold text-slate-900 tabular-nums">
                                    {w.toFixed(0)}%
                                  </span>
                                </div>
                                <div className="mt-1 h-1.5 rounded-full bg-slate-100">
                                  <div
                                    className={`h-full rounded-full ${color}`}
                                    style={{ width: `${w}%` }}
                                  />
                                </div>
                              </div>
                            );
                          })}
                        </div>
                        <p className="mt-3 rounded-lg bg-slate-50 px-3 py-2 text-[11px] text-slate-500">
                          Penalties applied multiplicatively: Missing fundamentals (−15%), Priced for Perfection (−8%), Medium forensic risk (−7%). Exit tax: <strong>{mf.strategy.exit_tax}</strong>.
                        </p>
                      </div>

                      <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-3">
                        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-400">
                            <Bot size={13} /> Market Discovery AI Role Contributions
                          </span>
                          <EngineModeBadge
                            mode={mf.memo_telemetry?.mode === "gemini" ? "ai" : "deterministic"}
                            compact
                          />
                        </div>
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                          {Object.entries(ROLE_META).map(([key, meta]) => (
                            <div
                              key={key}
                              className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5"
                            >
                              <div className="text-xs font-bold text-slate-900">
                                {meta.label}
                              </div>
                              <div className="text-[10px] text-slate-400">
                                {meta.desc}
                              </div>
                              <p className="mt-1.5 text-xs leading-relaxed text-slate-700">
                                {mf.agent_contributions?.[key] ||
                                  "No feedback recorded for this role."}
                              </p>
                            </div>
                          ))}
                        </div>
                      </div>
                    </section>

                    {/* Per-Pick Scoring & AI Vetting Audit Table */}
                    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                      <h3 className="text-sm font-bold text-slate-900">
                        Why Each {mf.active_horizon} Pick Was Chosen ({mf.picks_audit.length})
                      </h3>
                      <p className="mb-3 text-[11px] text-slate-500">
                        Click any row to inspect exact factor percentile ranks, penalties, catalysts, and AI verdict.
                      </p>
                      <div className="divide-y divide-slate-100 rounded-xl border border-slate-200">
                        {mf.picks_audit.map((p) => {
                          const isOpen = expandedPick === p.symbol;
                          const aiColor =
                            p.ai_verdict === "Top Buy"
                              ? "bg-emerald-100 text-emerald-800"
                              : p.ai_verdict === "Strong Buy"
                                ? "bg-sky-100 text-sky-800"
                                : p.ai_verdict === "Avoid Trap"
                                  ? "bg-rose-100 text-rose-800"
                                  : "bg-slate-100 text-slate-700";
                          return (
                            <div key={p.symbol} className="bg-white first:rounded-t-xl last:rounded-b-xl">
                              <button
                                type="button"
                                onClick={() => setExpandedPick(isOpen ? null : p.symbol)}
                                className="flex w-full flex-wrap items-center justify-between gap-3 px-4 py-3 text-left hover:bg-slate-50"
                              >
                                <div className="flex min-w-0 items-center gap-3">
                                  <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-slate-900 text-[11px] font-bold text-white tabular-nums">
                                    #{p.score_breakdown.rank}
                                  </span>
                                  <div className="min-w-0">
                                    <div className="flex flex-wrap items-center gap-2">
                                      <span className="text-sm font-extrabold text-slate-900">
                                        {p.trading_symbol}
                                      </span>
                                      <span className="truncate text-xs text-slate-500">
                                        {p.sector}
                                      </span>
                                      {p.ai_verdict && (
                                        <span
                                          className={`rounded-md px-2 py-0.5 text-[10px] font-bold ${aiColor}`}
                                        >
                                          {p.ai_verdict}
                                          {p.ai_conviction != null
                                            ? ` ${p.ai_conviction.toFixed(1)}`
                                            : ""}
                                        </span>
                                      )}
                                      {p.catalyst_tags?.slice(0, 2).map((t) => (
                                        <span
                                          key={t}
                                          className="rounded-md bg-indigo-50 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-700"
                                        >
                                          {t}
                                        </span>
                                      ))}
                                    </div>
                                    <div className="mt-0.5 text-[11px] text-slate-500">
                                      {p.why_now}
                                    </div>
                                  </div>
                                </div>
                                <div className="flex items-center gap-4 text-xs tabular-nums">
                                  <div className="text-right">
                                    <div className="text-[10px] text-slate-400">Score</div>
                                    <div className="font-extrabold text-slate-900">
                                      {Number(p.score).toFixed(1)}
                                    </div>
                                  </div>
                                  <div className="text-right">
                                    <div className="text-[10px] text-slate-400">
                                      {mf.active_horizon} Likely
                                    </div>
                                    <div className="font-bold text-emerald-700">
                                      {formatPct(p.horizon_base, true, 0)}
                                    </div>
                                  </div>
                                  {isOpen ? (
                                    <ChevronUp size={16} className="text-slate-400" />
                                  ) : (
                                    <ChevronDown size={16} className="text-slate-400" />
                                  )}
                                </div>
                              </button>

                              {isOpen && (
                                <div className="space-y-3 border-t border-slate-100 bg-slate-50/70 px-4 py-4">
                                  <ScoreBars sb={p.score_breakdown} />
                                  <div className="grid grid-cols-1 gap-3 text-xs md:grid-cols-2">
                                    <div className="rounded-lg border border-slate-200 bg-white p-3">
                                      <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                                        AI Picker Feedback &amp; Catalyst
                                      </div>
                                      <p className="mt-1 text-slate-700">
                                        {p.ai_thesis || "No AI thesis recorded yet."}
                                      </p>
                                      {p.news_catalyst && (
                                        <p className="mt-1.5 text-[11px] text-indigo-700">
                                          <strong>News:</strong> {p.news_catalyst}
                                        </p>
                                      )}
                                      {p.key_risk && (
                                        <p className="mt-1 text-[11px] text-rose-700">
                                          <strong>Key Risk:</strong> {p.key_risk}
                                        </p>
                                      )}
                                    </div>
                                    <div className="flex flex-col justify-between rounded-lg border border-slate-200 bg-white p-3">
                                      <div>
                                        <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                                          Quality &amp; Valuation Gate
                                        </div>
                                        <p className="mt-1 text-slate-700">
                                          Forensic:{" "}
                                          <strong>
                                            {p.forensic?.badge || "—"} ({p.forensic?.score ?? "—"}/100)
                                          </strong>{" "}
                                          · Valuation:{" "}
                                          <strong>{p.reverse_dcf?.label || "—"}</strong>
                                        </p>
                                        <p className="mt-1 text-[11px] text-slate-500">
                                          Range: Worst {formatPct(p.horizon_bear, true, 0)} · Likely{" "}
                                          {formatPct(p.horizon_base, true, 0)} · Best{" "}
                                          {formatPct(p.horizon_bull, true, 0)} · P(Gain){" "}
                                          {formatPct(p.prob_gain, false, 0)}
                                        </p>
                                      </div>
                                      <button
                                        type="button"
                                        onClick={() => onInspectSymbol(p.symbol)}
                                        className="mt-2 self-start rounded-lg bg-slate-900 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-slate-800"
                                      >
                                        Open Full Stock Trail
                                      </button>
                                    </div>
                                  </div>
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    </section>

                    {/* Swap Arbitration Trail */}
                    {mf.swap_decisions.length > 0 && (
                      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <h3 className="text-sm font-bold text-slate-900">
                            Swap Report After-Tax Arbitration ({mf.active_horizon})
                          </h3>
                          <EngineModeBadge
                            mode={mf.memo_telemetry?.mode === "gemini" ? "hybrid" : "deterministic"}
                          />
                        </div>
                        <p className="mb-3 text-[11px] text-slate-500">
                          Shows each holding compared against candidate picks, alternatives, and excluded AI traps.
                        </p>
                        <div className="space-y-3">
                          {mf.swap_decisions.map((row) => (
                            <div
                              key={row.holding.symbol}
                              className="rounded-xl border border-slate-200 bg-slate-50/60 p-4 text-xs"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div className="flex flex-wrap items-center gap-2">
                                  <button
                                    type="button"
                                    onClick={() => onInspectSymbol(row.holding.symbol)}
                                    className="text-sm font-extrabold text-slate-900 hover:text-emerald-700 hover:underline"
                                  >
                                    {row.holding.trading_symbol}
                                  </button>
                                  <span className="text-slate-400">vs</span>
                                  {row.best ? (
                                    <button
                                      type="button"
                                      onClick={() => onInspectSymbol(row.best!.symbol)}
                                      className="text-sm font-extrabold text-emerald-700 hover:underline"
                                    >
                                      {row.best.trading_symbol}
                                    </button>
                                  ) : (
                                    <span className="text-slate-500">No candidate</span>
                                  )}
                                  <span
                                    className={`rounded-md px-2 py-0.5 text-[10px] font-bold uppercase ${
                                      row.verdict === "SWAP"
                                        ? "bg-emerald-100 text-emerald-800"
                                        : row.verdict === "WAIT_THEN_SWAP"
                                          ? "bg-amber-100 text-amber-800"
                                          : "bg-slate-200 text-slate-700"
                                    }`}
                                  >
                                    {row.verdict.replaceAll("_", " ")}
                                  </span>
                                </div>
                                {row.best && (
                                  <span className="font-semibold text-slate-700 tabular-nums">
                                    Net Edge:{" "}
                                    <strong
                                      className={
                                        row.best.net_edge_inr >= 0
                                          ? "text-emerald-700"
                                          : "text-rose-600"
                                      }
                                    >
                                      {formatINR(row.best.net_edge_inr)}
                                    </strong>{" "}
                                    (after {formatINR(row.best.friction_inr)} tax &amp; charges)
                                  </span>
                                )}
                              </div>
                              <p className="mt-1.5 text-slate-600">{row.reason}</p>
                              <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px]">
                                {row.alternatives && row.alternatives.length > 0 && (
                                  <span className="text-slate-500">
                                    Runners-up:{" "}
                                    {row.alternatives
                                      .map(
                                        (a) =>
                                          `${a.trading_symbol} (${formatINR(a.net_edge_inr)})`,
                                      )
                                      .join(" · ")}
                                  </span>
                                )}
                                {row.excluded_traps && row.excluded_traps.length > 0 && (
                                  <span className="inline-flex items-center gap-1 rounded-md bg-rose-50 px-2 py-0.5 font-semibold text-rose-700">
                                    Excluded Traps:{" "}
                                    {row.excluded_traps
                                      .map((t) => t.trading_symbol)
                                      .join(", ")}
                                  </span>
                                )}
                              </div>
                            </div>
                          ))}
                        </div>
                      </section>
                    )}
                  </>
                )}
              </div>
            )}

            {/* ==================== SUB-TAB 2: COMMITTEE & STOCK TRAIL ==================== */}
            {subTab === "committee" && (
              <div className="space-y-5">
                {pr?.cio && (
                  <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <div className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-emerald-700">
                          <Sparkles size={13} /> CIO Portfolio Posture ·{" "}
                          {pr.cio.market_posture}
                        </div>
                        <h3 className="mt-1 text-base font-extrabold text-slate-900">
                          {pr.cio.headline}
                        </h3>
                      </div>
                      {pr.ai_telemetry && (
                        <div className="flex flex-wrap items-center gap-1.5 text-[11px] tabular-nums">
                          <span className="rounded-md bg-emerald-50 px-2 py-1 font-semibold text-emerald-700">
                            Cache Hits (₹0): {pr.ai_telemetry.cache_hits_zero_cost ?? 0}
                          </span>
                          <span className="rounded-md bg-sky-50 px-2 py-1 font-semibold text-sky-700">
                            Fresh Gemini: {pr.ai_telemetry.fresh_gemini_calls ?? 0}
                          </span>
                          <span className="rounded-md bg-slate-100 px-2 py-1 font-semibold text-slate-700">
                            Review Cost: ₹{Number(pr.ai_telemetry.review_cost_inr || 0).toFixed(2)}
                          </span>
                        </div>
                      )}
                    </div>
                    <p className="mt-2 text-xs leading-relaxed text-slate-600">
                      {pr.cio.executive_letter}
                    </p>
                  </section>
                )}

                {(!pr || pr.stock_trails.length === 0) ? (
                  <div className="rounded-2xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
                    <Users size={28} className="mx-auto text-slate-400" />
                    <p className="mt-2 text-sm font-bold text-slate-800">
                      No Committee reviews saved yet
                    </p>
                    <p className="mt-1 text-xs text-slate-500">
                      Run a Portfolio Review from the Portfolio tab to inspect each agent&apos;s feedback.
                    </p>
                  </div>
                ) : (
                  <div className="space-y-3">
                    {pr.stock_trails.map((st) => {
                      const isOpen = expandedStock === st.symbol;
                      return (
                        <div
                          key={st.symbol}
                          className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm"
                        >
                          <button
                            type="button"
                            onClick={() => setExpandedStock(isOpen ? null : st.symbol)}
                            className="flex w-full flex-wrap items-center justify-between gap-3 px-5 py-3.5 text-left hover:bg-slate-50"
                          >
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="text-sm font-extrabold text-slate-900">
                                {st.trading_symbol}
                              </span>
                              <span className="text-xs text-slate-500">
                                {st.company_name}
                              </span>
                              <span
                                className={`rounded-md px-2 py-0.5 text-[10px] font-bold uppercase ${
                                  st.is_held
                                    ? "bg-slate-900 text-white"
                                    : "bg-indigo-50 text-indigo-700"
                                }`}
                              >
                                {st.is_held ? "Held" : "Challenger"}
                              </span>
                              <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[10px] font-bold uppercase text-slate-700">
                                {st.action_label}
                              </span>
                              {st.roles_played && st.roles_played.length > 0 && (
                                <span className="rounded-md bg-indigo-50 px-2 py-0.5 text-[10px] font-semibold text-indigo-700">
                                  {st.roles_played.length} role(s)
                                </span>
                              )}
                            </div>
                            <div className="flex items-center gap-3 text-xs text-slate-500">
                              <span>{st.model_used}</span>
                              {st.conviction != null && (
                                <strong className="text-slate-900 tabular-nums">
                                  {Number(st.conviction).toFixed(1)}/10
                                </strong>
                              )}
                              {isOpen ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
                            </div>
                          </button>

                          {isOpen && (
                            <div className="space-y-2.5 border-t border-slate-100 bg-slate-50/70 p-4">
                              {st.steps.map((step) => {
                                const style = stepBadge(step.status);
                                const Icon = style.icon;
                                return (
                                  <div
                                    key={step.stage}
                                    className={`rounded-xl border p-3.5 ${style.ring}`}
                                  >
                                    <div className="flex flex-wrap items-center justify-between gap-2">
                                      <div className="flex items-center gap-2">
                                        <Icon size={14} className={style.text} />
                                        <span className="text-xs font-bold text-slate-900">
                                          {step.stage}. {step.role}
                                        </span>
                                      </div>
                                      <span className="inline-flex items-center gap-1.5">
                                        <EngineModeBadge
                                          mode={
                                            step.stage === 1
                                              ? "deterministic"
                                              : step.stage === 5
                                                ? st.analysis_mode === "gemini_committee"
                                                  ? "hybrid"
                                                  : "deterministic"
                                                : st.analysis_mode === "gemini_committee"
                                                  ? "ai"
                                                  : "deterministic"
                                          }
                                          compact
                                        />
                                        {step.engine && step.engine !== step.role && (
                                          <span className="text-[10px] font-medium text-slate-500">
                                            {step.engine}
                                          </span>
                                        )}
                                      </span>
                                    </div>
                                    {step.mandate && (
                                      <p className="mt-0.5 text-[11px] italic text-slate-500">
                                        Role: {step.mandate}
                                      </p>
                                    )}
                                    <p className="mt-1.5 text-xs leading-relaxed text-slate-700">
                                      {step.summary}
                                    </p>
                                    {step.inputs_used && step.inputs_used.length > 0 && (
                                      <div className="mt-1.5 flex flex-wrap items-center gap-1 text-[10px]">
                                        <span className="font-semibold uppercase text-slate-400">
                                          Inputs:
                                        </span>
                                        {step.inputs_used.map((inp) => (
                                          <span
                                            key={inp}
                                            className="rounded border border-slate-200 bg-white/80 px-1.5 py-0.5 font-medium text-slate-600"
                                          >
                                            {inp}
                                          </span>
                                        ))}
                                      </div>
                                    )}
                                    {step.details.length > 0 && (
                                      <ul className="mt-1.5 space-y-0.5 text-[11px] text-slate-600">
                                        {step.details.map((d, idx) => (
                                          <li key={idx}>• {d}</li>
                                        ))}
                                      </ul>
                                    )}
                                  </div>
                                );
                              })}
                              <button
                                type="button"
                                onClick={() => onInspectSymbol(st.symbol)}
                                className="rounded-lg bg-slate-900 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-slate-800"
                              >
                                Open {st.trading_symbol} Dossier &amp; Chart
                              </button>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {/* ==================== SUB-TAB 3: AGENT PERFORMANCE & RUNS ==================== */}
            {subTab === "telemetry" && ap && (
              <div className="space-y-5">
                {/* KPI Cards */}
                <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                  <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                    <div className="text-[11px] font-semibold text-slate-500">
                      Total AI Calls
                    </div>
                    <div className="mt-1 text-2xl font-extrabold text-slate-900 tabular-nums">
                      {ap.summary.total_calls}
                    </div>
                    <div className="mt-0.5 text-[11px] text-slate-400 tabular-nums">
                      {(ap.summary.total_input_tokens + ap.summary.total_output_tokens).toLocaleString()} tokens
                    </div>
                  </div>
                  <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                    <div className="text-[11px] font-semibold text-slate-500">
                      Total AI Spend
                    </div>
                    <div className="mt-1 text-2xl font-extrabold text-emerald-700 tabular-nums">
                      ₹{ap.summary.total_cost_inr.toFixed(2)}
                    </div>
                    <div className="mt-0.5 text-[11px] text-slate-400 tabular-nums">
                      Month: ₹{ap.summary.monthly_spent_inr.toFixed(2)} / ₹
                      {ap.summary.monthly_budget_inr.toFixed(0)}
                    </div>
                  </div>
                  <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                    <div className="text-[11px] font-semibold text-slate-500">
                      Avg Latency
                    </div>
                    <div className="mt-1 text-2xl font-extrabold text-slate-900 tabular-nums">
                      {ap.summary.avg_latency_sec.toFixed(2)}s
                    </div>
                    <div className="mt-0.5 text-[11px] text-slate-400">
                      Per Gemini API call
                    </div>
                  </div>
                  <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
                    <div className="text-[11px] font-semibold text-slate-500">
                      Fallback Rate
                    </div>
                    <div
                      className={`mt-1 text-2xl font-extrabold tabular-nums ${
                        ap.summary.fallback_count > 0
                          ? "text-amber-600"
                          : "text-emerald-700"
                      }`}
                    >
                      {ap.summary.fallback_rate_pct.toFixed(1)}%
                    </div>
                    <div className="mt-0.5 text-[11px] text-slate-400">
                      {ap.summary.fallback_count} fallback event(s)
                    </div>
                  </div>
                </section>

                {/* Per-Agent Performance Table */}
                <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                  <h3 className="mb-3 text-sm font-bold text-slate-900">
                    Per-Agent Contribution &amp; Performance
                  </h3>
                  {ap.by_agent.length === 0 ? (
                    <p className="py-6 text-center text-xs text-slate-500">
                      No Gemini AI calls recorded yet.
                    </p>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs tabular-nums">
                        <thead>
                          <tr className="border-b border-slate-200 text-slate-400">
                            <th className="pb-2">Agent</th>
                            <th className="pb-2 text-right">Calls</th>
                            <th className="pb-2 text-right">Avg Latency</th>
                            <th className="pb-2 text-right">Tokens (In / Out)</th>
                            <th className="pb-2 text-right">Total Cost</th>
                            <th className="pb-2 text-right">Fallbacks</th>
                            <th className="pb-2 pl-3">Models Used</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {ap.by_agent.map((row) => (
                            <tr key={row.task}>
                              <td className="py-2.5 font-bold text-slate-900">
                                {row.agent}
                                {row.roles_played && row.roles_played.length > 0 && (
                                  <div className="mt-1 flex flex-wrap gap-1">
                                    {row.roles_played.map((rp) => (
                                      <span
                                        key={rp}
                                        className="rounded bg-indigo-50 px-1.5 py-0.5 text-[9px] font-semibold text-indigo-700"
                                      >
                                        {rp}
                                      </span>
                                    ))}
                                  </div>
                                )}
                              </td>
                              <td className="py-2.5 text-right font-semibold">
                                <button
                                  type="button"
                                  onClick={() => openAgentCalls(row.task, row.agent)}
                                  className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-bold text-slate-800 transition hover:bg-indigo-600 hover:text-white"
                                >
                                  {row.calls}
                                  <ArrowRight size={10} />
                                </button>
                              </td>
                              <td className="py-2.5 text-right">
                                {row.avg_latency_sec.toFixed(2)}s
                              </td>
                              <td className="py-2.5 text-right text-slate-600">
                                {row.input_tokens.toLocaleString()} /{" "}
                                {row.output_tokens.toLocaleString()}
                              </td>
                              <td className="py-2.5 text-right font-semibold text-emerald-700">
                                ₹{row.cost_inr.toFixed(2)}
                              </td>
                              <td className="py-2.5 text-right">
                                <span
                                  className={`rounded-md px-1.5 py-0.5 text-[10px] font-bold ${
                                    row.fallback_count > 0
                                      ? "bg-amber-100 text-amber-800"
                                      : "bg-emerald-50 text-emerald-700"
                                  }`}
                                >
                                  {row.fallback_count} ({row.fallback_rate_pct.toFixed(0)}%)
                                </span>
                              </td>
                              <td className="py-2.5 pl-3 text-[11px] text-slate-600">
                                {row.models_used.join(", ")}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </section>

                {/* Recent AI Runs Audit Log */}
                <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                  <h3 className="mb-3 text-sm font-bold text-slate-900">
                    Recent AI Run Audit Log (Latest {ap.recent_runs.length})
                  </h3>
                  {ap.recent_runs.length === 0 ? (
                    <p className="py-6 text-center text-xs text-slate-500">
                      No AI runs logged yet.
                    </p>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs tabular-nums">
                        <thead>
                          <tr className="border-b border-slate-200 text-slate-400">
                            <th className="pb-2">When</th>
                            <th className="pb-2">Agent</th>
                            <th className="pb-2">Target</th>
                            <th className="pb-2">Model (Actual)</th>
                            <th className="pb-2">Thinking</th>
                            <th className="pb-2 text-right">Tokens</th>
                            <th className="pb-2 text-right">Latency</th>
                            <th className="pb-2 text-right">Cost</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100">
                          {ap.recent_runs.map((r, idx) => (
                            <tr
                              key={r.id || idx}
                              onClick={() => openAgentCalls(r.task, r.agent, r.id)}
                              className="cursor-pointer transition hover:bg-indigo-50/40"
                              title="Click to inspect full technical trace & per-role outputs"
                            >
                              <td className="py-2 text-slate-500">
                                {formatRelativeTime(r.event_time)}
                              </td>
                              <td className="py-2 font-semibold text-slate-800">
                                {r.agent}
                                {r.roles_played && r.roles_played.length > 1 && (
                                  <div className="text-[9px] font-medium text-indigo-600">
                                    {r.roles_played.length} roles played
                                  </div>
                                )}
                              </td>
                              <td className="py-2 text-slate-600">
                                {formatAuditTarget(r.target)}
                              </td>
                              <td className="py-2">
                                <span className="font-medium text-slate-900">{r.model}</span>
                                {r.fallback_used && (
                                  <span
                                    title={r.fallback_reason || "Fallback used"}
                                    className="ml-1.5 rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold text-amber-800"
                                  >
                                    fallback
                                  </span>
                                )}
                              </td>
                              <td className="py-2 text-slate-500">{r.thinking_level}</td>
                              <td className="py-2 text-right text-slate-600">
                                {r.input_tokens.toLocaleString()} / {r.output_tokens.toLocaleString()}
                              </td>
                              <td className="py-2 text-right">
                                {r.latency_sec.toFixed(2)}s
                              </td>
                              <td className="py-2 text-right font-semibold text-emerald-700">
                                ₹{r.cost_inr.toFixed(2)}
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
          </>
        )
      )}

      {/* ==================== ON-DEMAND AGENT CALL INSPECTOR DRAWER ==================== */}
      {inspectAgent && (
        <div
          className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 backdrop-blur-[2px]"
          onClick={() => setInspectAgent(null)}
          role="dialog"
          aria-modal="true"
          aria-label="Agent call inspector"
        >
          <aside
            className="flex h-full w-full max-w-[680px] flex-col border-l border-slate-200 bg-slate-50 shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="border-b border-slate-200 bg-white px-6 py-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="inline-flex items-center gap-1 rounded-md bg-indigo-100 px-2 py-0.5 text-[10px] font-bold uppercase text-indigo-800">
                      <Bot size={11} /> Call Trace
                    </span>
                    {agentCalls && (
                      <span className="rounded-md bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-600">
                        {agentCalls.task} · {agentCalls.total_calls} total call(s)
                      </span>
                    )}
                  </div>
                  <h3 className="mt-1 text-lg font-extrabold tracking-tight text-slate-900">
                    {inspectAgent.name}
                  </h3>
                  <p className="mt-0.5 text-[11px] text-slate-500">
                    On-demand trace of every Gemini call made for this role — model, latency, tokens, cost, and role-specific output.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setInspectAgent(null)}
                  className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-800"
                  aria-label="Close call inspector"
                >
                  <X size={20} />
                </button>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto px-6 py-5">
              {callsError && (
                <div className="mb-4 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs font-medium text-rose-800">
                  {callsError}
                </div>
              )}

              {loadingCalls ? (
                <div className="space-y-3">
                  <div className="h-20 animate-pulse rounded-xl bg-slate-200/70" />
                  <div className="h-20 animate-pulse rounded-xl bg-slate-200/70" />
                  <div className="h-20 animate-pulse rounded-xl bg-slate-200/70" />
                </div>
              ) : agentCalls && agentCalls.calls.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-300 bg-white py-10 text-center text-xs text-slate-500">
                  No logged Gemini calls found for this agent yet.
                </div>
              ) : (
                <div className="space-y-3">
                  {(agentCalls?.calls || []).map((call, idx) => {
                    const isOpen = expandedCallId === call.id;
                    const badgeCls =
                      /BROKEN|SELL|Trap/i.test(call.outcome_badge)
                        ? "bg-rose-100 text-rose-800"
                        : /STRONG|Top Buy|Offensive/i.test(call.outcome_badge)
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-slate-100 text-slate-700";
                    return (
                      <div
                        key={call.id || idx}
                        className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm"
                      >
                        <button
                          type="button"
                          onClick={() => setExpandedCallId(isOpen ? null : call.id)}
                          className="flex w-full flex-wrap items-center justify-between gap-2 px-4 py-3 text-left hover:bg-slate-50"
                        >
                          <div className="min-w-0">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="text-xs font-extrabold text-slate-900">
                                {call.target || "portfolio"}
                              </span>
                              {call.outcome_badge && (
                                <span
                                  className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${badgeCls}`}
                                >
                                  {call.outcome_badge}
                                </span>
                              )}
                              {call.fallback_used && (
                                <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold text-amber-800">
                                  fallback
                                </span>
                              )}
                            </div>
                            <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-slate-500">
                              <span>{formatRelativeTime(call.event_time)}</span>
                              <span>·</span>
                              <span className="font-medium text-slate-700">{call.model}</span>
                              {call.thinking_level && call.thinking_level !== "off" && (
                                <span className="text-indigo-700">
                                  ({call.thinking_level} thinking)
                                </span>
                              )}
                            </div>
                          </div>
                          <div className="flex items-center gap-3 text-[11px] tabular-nums">
                            <span className="text-slate-500">
                              {call.input_tokens}/{call.output_tokens} tok
                            </span>
                            <span className="text-slate-700">{call.latency_sec.toFixed(2)}s</span>
                            <span className="font-bold text-emerald-700">
                              ₹{call.cost_inr.toFixed(2)}
                            </span>
                            {isOpen ? (
                              <ChevronUp size={15} className="text-slate-400" />
                            ) : (
                              <ChevronDown size={15} className="text-slate-400" />
                            )}
                          </div>
                        </button>

                        {isOpen && (
                          <div className="space-y-3 border-t border-slate-100 bg-slate-50/70 px-4 py-3.5 text-xs">
                            {call.roles_played && call.roles_played.length > 0 && (
                              <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
                                <span className="font-bold uppercase tracking-wider text-slate-400">
                                  Roles Played:
                                </span>
                                {call.roles_played.map((rp) => {
                                  const isFocus = agentCalls?.active_role === rp;
                                  return (
                                    <span
                                      key={rp}
                                      className={`rounded-md px-2 py-0.5 font-semibold ${
                                        isFocus
                                          ? "bg-indigo-600 text-white"
                                          : "border border-slate-200 bg-white text-slate-600"
                                      }`}
                                    >
                                      {rp}
                                    </span>
                                  );
                                })}
                              </div>
                            )}
                            {call.headline && (
                              <div>
                                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                                  Headline / Verdict
                                </div>
                                <p className="mt-0.5 font-bold text-slate-900">
                                  {call.headline}
                                </p>
                              </div>
                            )}

                            <RoleOutputBlocks
                              call={call}
                              activeRole={agentCalls?.active_role}
                            />

                            {call.highlights && call.highlights.length > 0 && (
                              <div>
                                <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                                  Key Points &amp; Evidence
                                </div>
                                <ul className="mt-1 space-y-1 text-[11px] text-slate-700">
                                  {call.highlights.map((hl, i) => (
                                    <li key={i}>• {hl}</li>
                                  ))}
                                </ul>
                              </div>
                            )}

                            {call.fallback_used && call.fallback_reason && (
                              <div className="rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-[11px] text-amber-900">
                                <strong>Fallback Reason</strong> (requested{" "}
                                <code>{call.requested_model}</code> → ran{" "}
                                <code>{call.model}</code>): {call.fallback_reason}
                              </div>
                            )}

                            {call.inspect_symbol && (
                              <button
                                type="button"
                                onClick={() => {
                                  const sym = call.inspect_symbol!;
                                  setInspectAgent(null);
                                  onInspectSymbol(sym);
                                }}
                                className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-slate-800"
                              >
                                Open {call.inspect_symbol.split(":").pop()} Dossier
                                <ArrowRight size={12} />
                              </button>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}

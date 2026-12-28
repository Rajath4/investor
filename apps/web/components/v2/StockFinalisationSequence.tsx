"use client";
import { useState } from "react";
import {
  ArrowRight,
  Bot,
  ChevronDown,
  ChevronUp,
  Database,
  Scale,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import type {
  AgentCallDetail,
  HorizonWindow,
  StockDossierPayload,
} from "../../lib/v2-types";
import {
  formatINR,
  formatPct,
  formatRelativeTime,
  formatSignedINR,
} from "../../lib/v2-api";
import { RoleOutputBlocks } from "./RoleOutputBlocks";
import { EngineModeBadge, EngineModeLegend } from "./EngineModeBadge";

function toneStyles(tone?: string) {
  if (tone === "positive") {
    return {
      banner: "border-emerald-200 bg-gradient-to-br from-emerald-50 to-white",
      badge: "bg-emerald-600 text-white",
      accent: "text-emerald-800",
    };
  }
  if (tone === "negative") {
    return {
      banner: "border-rose-200 bg-gradient-to-br from-rose-50 to-white",
      badge: "bg-rose-600 text-white",
      accent: "text-rose-800",
    };
  }
  if (tone === "warn") {
    return {
      banner: "border-amber-200 bg-gradient-to-br from-amber-50 to-white",
      badge: "bg-amber-500 text-slate-950",
      accent: "text-amber-900",
    };
  }
  return {
    banner: "border-slate-200 bg-gradient-to-br from-slate-50 to-white",
    badge: "bg-slate-900 text-white",
    accent: "text-slate-800",
  };
}

export function StockFinalisationSequence({
  data,
  activeHorizon,
}: {
  data: StockDossierPayload;
  activeHorizon: HorizonWindow;
}) {
  const trail = data.decision_trail;
  const prof = data.profile;
  const holding = data.holding;
  const thesis = data.living_thesis;
  const apps = trail?.finder_appearances || [];
  const allRuns: AgentCallDetail[] = trail?.ai_runs || [];

  const [selectedTrailH, setSelectedTrailH] = useState<HorizonWindow | null>(null);
  const [aiCallKind, setAiCallKind] = useState<"auto" | "FinderMemo" | "StockCommittee">("auto");
  const [showRoles, setShowRoles] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [expandedHistId, setExpandedHistId] = useState<string | null>(null);

  const activeApp =
    apps.find((a) => a.horizon === (selectedTrailH || activeHorizon)) || apps[0] || null;
  const sb = activeApp?.score_breakdown;

  // Separate latest FinderMemo & latest StockCommittee call so Step 03 shows the exact active debate
  const latestFinderCall = allRuns.find((r) => r.task === "FinderMemo") || null;
  const latestCommitteeCall = allRuns.find((r) => r.task === "StockCommittee") || null;
  const hasBothAiKinds = Boolean(latestFinderCall && latestCommitteeCall);

  const activeLatestCall: AgentCallDetail | null =
    aiCallKind === "FinderMemo"
      ? latestFinderCall
      : aiCallKind === "StockCommittee"
        ? latestCommitteeCall
        : latestCommitteeCall && holding
          ? latestCommitteeCall
          : latestFinderCall || latestCommitteeCall || allRuns[0] || null;

  const fd = trail?.final_decision;
  const tStyle = toneStyles(fd?.tone);
  const swapCtx = fd?.swap_context;

  // Step statuses for the horizontal 5-step progress stepper
  const ruinRisk = prof?.forensic?.ruin_risk || thesis?.permanent_loss_risk || "unknown";
  const stepStatuses: ("pass" | "warn" | "fail" | "neutral")[] = [
    "pass",
    ruinRisk === "high" ? "fail" : ruinRisk === "medium" ? "warn" : "pass",
    activeLatestCall ? "pass" : "neutral",
    ruinRisk === "high" || activeApp?.ai_verdict === "Avoid Trap"
      ? "fail"
      : ruinRisk === "medium" || activeApp?.key_risk
        ? "warn"
        : "pass",
    fd?.tone === "negative" ? "fail" : fd?.tone === "positive" ? "pass" : "warn",
  ];

  const stepperLabels = [
    "01 Context",
    "02 Quant",
    "03 AI Debate",
    "04 Risk Check",
    "05 Verdict",
  ];

  const committeeSteps = trail?.committee_steps || [];
  const step2Data = committeeSteps.find((s) => s.stage === 1);
  const step4Data = committeeSteps.find((s) => s.stage === 4);
  const step5Data = committeeSteps.find((s) => s.stage === 5);

  return (
    <div className="space-y-4">
      {/* ==================== A. FINAL VERDICT HERO BANNER ==================== */}
      <div className={`rounded-2xl border p-4 shadow-2xs ${tStyle.banner}`}>
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <span className={`rounded-md px-2.5 py-0.5 text-[11px] font-extrabold uppercase tracking-wide ${tStyle.badge}`}>
              {fd?.badge || "EVALUATED"}
            </span>
            <span className="rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-bold text-slate-700">
              {fd?.horizon || activeHorizon} Window
            </span>
            {swapCtx && swapCtx.role_in_swap === "best_replacement" && swapCtx.net_edge_inr != null && (
              <span className="rounded-md bg-emerald-100 px-2 py-0.5 text-[10px] font-bold text-emerald-800 tabular-nums">
                {formatSignedINR(swapCtx.net_edge_inr)} vs {swapCtx.counterpart_trading_symbol}
              </span>
            )}
          </div>
          {fd?.latest_ai_cost_inr != null && (
            <span className="text-[11px] font-semibold text-slate-500 tabular-nums">
              Latest AI: ₹{Number(fd.latest_ai_cost_inr).toFixed(3)} ·{" "}
              {Number(fd.latest_ai_latency_sec || 0).toFixed(2)}s
            </span>
          )}
        </div>

        <p className="mt-2 text-sm font-bold leading-snug text-slate-900">
          {fd?.headline || thesis?.one_line_verdict || "End-to-end decision sequence complete."}
        </p>

        {/* Compact 5-Step Progress Stepper */}
        <div className="mt-3 grid grid-cols-5 gap-1.5">
          {stepperLabels.map((lbl, idx) => {
            const st = stepStatuses[idx];
            const dotCls =
              st === "pass"
                ? "bg-emerald-500"
                : st === "fail"
                  ? "bg-rose-500"
                  : st === "warn"
                    ? "bg-amber-500"
                    : "bg-slate-300";
            return (
              <div
                key={lbl}
                className="flex items-center gap-1.5 rounded-lg border border-slate-200/80 bg-white/90 px-2 py-1.5 text-[10px] font-bold text-slate-700"
              >
                <span className={`h-2 w-2 shrink-0 rounded-full ${dotCls}`} />
                <span className="truncate">{lbl}</span>
              </div>
            );
          })}
        </div>

        {/* Approach Legend */}
        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
          <EngineModeLegend />
        </div>

        {/* Toggleable Roles Participated Strip */}
        {trail?.roles_participated && trail.roles_participated.length > 0 && (
          <div className="mt-2.5 border-t border-slate-200/70 pt-2">
            <button
              type="button"
              onClick={() => setShowRoles((v) => !v)}
              className="inline-flex items-center gap-1 text-[10px] font-bold uppercase tracking-wider text-slate-500 hover:text-slate-800"
            >
              {showRoles ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
              Roles &amp; Engines Participated ({trail.roles_participated.length})
            </button>
            {showRoles && (
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {trail.roles_participated.map((rp) => {
                  const cls =
                    rp.category === "engine"
                      ? "bg-emerald-50 text-emerald-800 border-emerald-200"
                      : rp.category === "discovery"
                        ? "bg-sky-50 text-sky-800 border-sky-200"
                        : "bg-indigo-50 text-indigo-800 border-indigo-200";
                  return (
                    <span
                      key={rp.name}
                      className={`rounded-md border px-2 py-0.5 text-[10px] font-semibold ${cls}`}
                    >
                      {rp.name}
                    </span>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </div>

      {/* ==================== B. CONNECTED 5-STEP FINALISATION TIMELINE ==================== */}
      <div className="relative space-y-3 pl-0.5">
        <div
          className="absolute bottom-6 left-[17px] top-6 w-0.5 bg-slate-200"
          aria-hidden="true"
        />

        {/* STEP 01: Data, Holdings & Live Catalysts */}
        <section className="relative flex gap-3">
          <div className="relative z-10 mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-emerald-600 text-[11px] font-extrabold text-white shadow-xs">
            01
          </div>
          <div className="flex-1 rounded-xl border border-slate-200 bg-white p-3.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 font-extrabold text-slate-900">
                <Database size={13} className="text-emerald-700" />
                Data, Position &amp; Live Catalysts
              </div>
              <span className="inline-flex items-center gap-1.5">
                <EngineModeBadge mode="deterministic" compact />
                <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-bold text-slate-700">
                  {holding ? "Groww Portfolio & FIFO Engine" : "Market Data Gate"}
                </span>
              </span>
            </div>
            <div className="mt-2 grid grid-cols-2 gap-2 text-[11px] tabular-nums sm:grid-cols-3">
              {holding ? (
                <>
                  <div className="rounded-lg bg-slate-50 px-2.5 py-1.5">
                    <div className="text-[10px] text-slate-400">Position</div>
                    <div className="font-bold text-slate-900">
                      {holding.quantity} sh · {formatINR(holding.market_value)}
                    </div>
                  </div>
                  <div className="rounded-lg bg-slate-50 px-2.5 py-1.5">
                    <div className="text-[10px] text-slate-400">Unrealized P&amp;L</div>
                    <div className={`font-bold ${holding.unrealized_pnl >= 0 ? "text-emerald-700" : "text-rose-600"}`}>
                      {formatSignedINR(holding.unrealized_pnl)} ({formatPct(holding.unrealized_pnl_pct, true)})
                    </div>
                  </div>
                  <div className="rounded-lg bg-slate-50 px-2.5 py-1.5">
                    <div className="text-[10px] text-slate-400">FIFO Tax Status</div>
                    <div className="font-bold text-slate-900">{holding.ltcg.badge}</div>
                  </div>
                </>
              ) : (
                <>
                  <div className="rounded-lg bg-slate-50 px-2.5 py-1.5">
                    <div className="text-[10px] text-slate-400">Sector</div>
                    <div className="truncate font-bold text-slate-900">
                      {prof?.sector || "Indian Equity"}
                    </div>
                  </div>
                  <div className="rounded-lg bg-slate-50 px-2.5 py-1.5">
                    <div className="text-[10px] text-slate-400">Live Price</div>
                    <div className="font-bold text-slate-900">
                      {formatINR(prof?.price)}
                    </div>
                  </div>
                  <div className="rounded-lg bg-slate-50 px-2.5 py-1.5">
                    <div className="text-[10px] text-slate-400">Evidence / News</div>
                    <div className="font-bold text-slate-900">
                      {data.evidence.length} source(s)
                    </div>
                  </div>
                </>
              )}
            </div>
            {((activeApp?.catalyst_tags?.length ?? 0) > 0 || activeApp?.news_catalyst) && (
              <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[10px]">
                {activeApp?.catalyst_tags?.map((t) => (
                  <span
                    key={t}
                    className="rounded bg-indigo-50 px-2 py-0.5 font-semibold text-indigo-700"
                  >
                    {t}
                  </span>
                ))}
                {activeApp?.news_catalyst && (
                  <span className="text-slate-600">{activeApp.news_catalyst}</span>
                )}
              </div>
            )}
          </div>
        </section>

        {/* STEP 02: Quant Scoring, Valuation & Forensic Gate */}
        <section className="relative flex gap-3">
          <div
            className={`relative z-10 mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-[11px] font-extrabold text-white shadow-xs ${
              stepStatuses[1] === "fail"
                ? "bg-rose-600"
                : stepStatuses[1] === "warn"
                  ? "bg-amber-500"
                  : "bg-emerald-600"
            }`}
          >
            02
          </div>
          <div className="flex-1 rounded-xl border border-slate-200 bg-white p-3.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="font-extrabold text-slate-900">
                Quant Scoring, Valuation &amp; Forensic Gate
              </div>
              <span className="inline-flex items-center gap-1.5">
                <EngineModeBadge mode="deterministic" compact />
                <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-bold text-slate-700">
                  Quant, Reverse-DCF &amp; Forensic Engine
                </span>
              </span>
            </div>
            <p className="mt-1 text-[11px] leading-relaxed text-slate-600">
              {step2Data?.summary || "Evaluated technical trend, ROCE/growth quality, implied valuation, and accounting hygiene."}
            </p>

            {/* Quick Metric Chips (incl. Technicals & Trend) */}
            {(step2Data?.inputs_used?.length || prof?.technicals) && (
              <div className="mt-2 flex flex-wrap gap-1.5 text-[10px]">
                {step2Data?.inputs_used?.map((inp) => (
                  <span
                    key={inp}
                    className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-semibold text-slate-700"
                  >
                    {inp}
                  </span>
                ))}
                {prof?.technicals?.stage_label && (
                  <span
                    className={`rounded border px-2 py-0.5 font-semibold ${
                      prof.technicals.stage === "stage_2"
                        ? "border-emerald-200 bg-emerald-50 text-emerald-800"
                        : prof.technicals.stage === "stage_4"
                          ? "border-rose-200 bg-rose-50 text-rose-800"
                          : "border-slate-200 bg-slate-50 text-slate-700"
                    }`}
                  >
                    {prof.technicals.stage_label}
                  </span>
                )}
                {prof?.technicals?.rsi14 != null && (
                  <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-semibold text-slate-700">
                    RSI {prof.technicals.rsi14.toFixed(0)}
                  </span>
                )}
                {prof?.technicals?.macd_state && prof.technicals.macd_state !== "Neutral" && (
                  <span className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 font-semibold text-slate-700">
                    MACD {prof.technicals.macd_state}
                  </span>
                )}
                {prof?.technicals?.entry_timing && (
                  <span className="rounded border border-indigo-200 bg-indigo-50 px-2 py-0.5 font-semibold text-indigo-800">
                    {prof.technicals.entry_timing}
                  </span>
                )}
              </div>
            )}

            {/* Embedded Market Finder Selection Score Bars */}
            {activeApp && sb && (
              <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50/70 p-3">
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                    <span className="rounded bg-slate-900 px-1.5 py-0.5 font-bold text-white tabular-nums">
                      Rank #{activeApp.rank} of {sb.eligible_pool || activeApp.total_picks}
                    </span>
                    <span className="rounded bg-emerald-100 px-1.5 py-0.5 font-bold text-emerald-800 tabular-nums">
                      Score {sb.final_score.toFixed(1)}
                    </span>
                  </div>
                  {apps.length > 1 && (
                    <div className="flex gap-1">
                      {apps.map((a) => (
                        <button
                          key={a.horizon}
                          type="button"
                          onClick={() => setSelectedTrailH(a.horizon)}
                          className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${
                            activeApp.horizon === a.horizon
                              ? "bg-slate-900 text-white"
                              : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-100"
                          }`}
                        >
                          {a.horizon} (#{a.rank})
                        </button>
                      ))}
                    </div>
                  )}
                </div>
                <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
                  {[
                    ["base", "Expected Return", sb.base_rank, "bg-emerald-500"],
                    ["sharpe", "Risk-Adjusted", sb.sharpe_rank, "bg-sky-500"],
                    ["quant", "Quality & Quant", sb.quant_rank, "bg-indigo-500"],
                    ["pre", "Momentum Pre-Score", sb.pre_rank, "bg-amber-500"],
                  ].map(([k, lbl, val, color]) => (
                    <div key={String(k)} className="rounded bg-white px-2.5 py-1.5 text-[10px] border border-slate-100">
                      <div className="flex justify-between">
                        <span className="font-semibold text-slate-700">
                          {lbl} <span className="text-slate-400">({(((sb.weights?.[String(k)] ?? 0) * 100)).toFixed(0)}%)</span>
                        </span>
                        <span className="font-bold text-slate-900 tabular-nums">
                          {typeof val === "number" ? `${val.toFixed(1)}th` : "—"}
                        </span>
                      </div>
                      <div className="mt-1 h-1.5 rounded-full bg-slate-100">
                        <div
                          className={`h-full rounded-full ${color}`}
                          style={{
                            width: `${typeof val === "number" ? Math.max(0, Math.min(100, val)) : 0}%`,
                          }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
                {sb.penalties?.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1 text-[10px]">
                    {sb.penalties.map((p, i) => (
                      <span key={i} className="rounded bg-amber-100 px-1.5 py-0.5 font-semibold text-amber-800">
                        {p}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </section>

        {/* STEP 03: Multi-Role AI Analysis & Debate (Latest Call Embedded Directly) */}
        <section className="relative flex gap-3">
          <div className="relative z-10 mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-[11px] font-extrabold text-white shadow-xs">
            03
          </div>
          <div className="flex-1 rounded-xl border border-indigo-200/90 bg-white p-3.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 font-extrabold text-slate-900">
                <Bot size={14} className="text-indigo-700" />
                Multi-Role AI Analysis &amp; Debate
              </div>
              {activeLatestCall ? (
                <div className="flex flex-wrap items-center gap-1.5 text-[10px] tabular-nums">
                  <EngineModeBadge mode="ai" compact />
                  <span className="rounded bg-indigo-50 px-1.5 py-0.5 font-bold text-indigo-800">
                    {activeLatestCall.model}
                  </span>
                  {activeLatestCall.thinking_level && activeLatestCall.thinking_level !== "off" && (
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 font-semibold text-slate-700">
                      {activeLatestCall.thinking_level} thinking
                    </span>
                  )}
                  <span className="text-slate-400">
                    {formatRelativeTime(activeLatestCall.event_time)}
                  </span>
                </div>
              ) : (
                <EngineModeBadge mode="deterministic" />
              )}
            </div>

            {hasBothAiKinds && (
              <div className="mt-2 inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-[10px] font-bold">
                <button
                  type="button"
                  onClick={() => setAiCallKind("FinderMemo")}
                  className={`rounded-md px-2.5 py-1 transition ${
                    activeLatestCall?.task === "FinderMemo"
                      ? "bg-slate-900 text-white"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Market Discovery AI (4 Roles)
                </button>
                <button
                  type="button"
                  onClick={() => setAiCallKind("StockCommittee")}
                  className={`rounded-md px-2.5 py-1 transition ${
                    activeLatestCall?.task === "StockCommittee"
                      ? "bg-slate-900 text-white"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  Equity Research Committee (3 Roles)
                </button>
              </div>
            )}

            {activeLatestCall ? (
              <div className="mt-2.5 space-y-2">
                {activeLatestCall.headline && (
                  <p className="font-bold text-slate-900">
                    {activeLatestCall.headline}
                  </p>
                )}
                <RoleOutputBlocks call={activeLatestCall} />
                {activeLatestCall.fallback_used && activeLatestCall.fallback_reason && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 p-2 text-[11px] text-amber-900">
                    <strong>Fallback Reason</strong> (requested{" "}
                    <code>{activeLatestCall.requested_model}</code> → ran{" "}
                    <code>{activeLatestCall.model}</code>): {activeLatestCall.fallback_reason}
                  </div>
                )}
              </div>
            ) : (
              <p className="mt-2 rounded-lg border border-dashed border-slate-200 bg-slate-50 px-3 py-3 text-[11px] text-slate-500">
                No Gemini call logged for this stock yet — click <strong>Fresh AI Analysis</strong> at the top to run the 3-role Equity Research Committee debate.
              </p>
            )}
          </div>
        </section>

        {/* STEP 04: Adversarial Risk Check & Exit Triggers */}
        <section className="relative flex gap-3">
          <div
            className={`relative z-10 mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-[11px] font-extrabold text-white shadow-xs ${
              stepStatuses[3] === "fail"
                ? "bg-rose-600"
                : stepStatuses[3] === "warn"
                  ? "bg-amber-500"
                  : "bg-emerald-600"
            }`}
          >
            04
          </div>
          <div className="flex-1 rounded-xl border border-rose-200/80 bg-rose-50/25 p-3.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 font-extrabold text-slate-900">
                <ShieldAlert size={14} className="text-rose-700" />
                Adversarial Risk Check &amp; Exit Triggers
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                <EngineModeBadge
                  mode={
                    activeLatestCall || thesis?.analysis_mode === "gemini_committee"
                      ? "hybrid"
                      : "deterministic"
                  }
                  compact
                />
                <span
                  className={`rounded px-1.5 py-0.5 text-[10px] font-bold uppercase ${
                    ruinRisk === "high"
                      ? "bg-rose-100 text-rose-800"
                      : ruinRisk === "medium"
                        ? "bg-amber-100 text-amber-800"
                        : "bg-emerald-100 text-emerald-800"
                  }`}
                >
                  Ruin Risk: {ruinRisk}
                </span>
              </div>
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-slate-700">
              {step4Data?.summary || activeApp?.key_risk || "Evaluated downside traps, cash conversion hygiene, and exit triggers."}
            </p>
            {step4Data?.details && step4Data.details.length > 0 && (
              <ul className="mt-1.5 space-y-0.5 text-[11px] text-slate-600">
                {step4Data.details.map((d, i) => (
                  <li key={i}>• {d}</li>
                ))}
              </ul>
            )}
          </div>
        </section>

        {/* STEP 05: Final Verdict & After-Tax Action Arbitration */}
        <section className="relative flex gap-3">
          <div
            className={`relative z-10 mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-[11px] font-extrabold text-white shadow-xs ${
              stepStatuses[4] === "fail"
                ? "bg-rose-600"
                : stepStatuses[4] === "pass"
                  ? "bg-emerald-600"
                  : "bg-amber-500"
            }`}
          >
            05
          </div>
          <div className="flex-1 rounded-xl border border-slate-200 bg-white p-3.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 font-extrabold text-slate-900">
                <Scale size={14} className="text-slate-800" />
                Final Verdict &amp; After-Tax Arbitration
              </div>
              <span className="inline-flex items-center gap-1.5">
                <EngineModeBadge
                  mode={
                    activeLatestCall || thesis?.analysis_mode === "gemini_committee"
                      ? "hybrid"
                      : "deterministic"
                  }
                  compact
                />
                <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-bold text-slate-700">
                  CIO + After-Tax Switch Engine
                </span>
              </span>
            </div>

            {swapCtx && (
              <div
                className={`mt-2 rounded-lg border p-2.5 text-[11px] tabular-nums ${
                  swapCtx.role_in_swap === "excluded_trap"
                    ? "border-rose-200 bg-rose-50 text-rose-900"
                    : swapCtx.role_in_swap === "best_replacement"
                      ? "border-emerald-200 bg-emerald-50 text-emerald-950"
                      : "border-slate-200 bg-slate-50 text-slate-800"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2 font-bold">
                  <span className="inline-flex items-center gap-1">
                    {swapCtx.role_in_swap === "best_replacement" && (
                      <>
                        {swapCtx.counterpart_trading_symbol} <ArrowRight size={11} />{" "}
                        {data.symbol.split(":").pop()} ({swapCtx.verdict})
                      </>
                    )}
                    {swapCtx.role_in_swap === "holding" && (
                      <>
                        Holding Action: {swapCtx.verdict}
                        {swapCtx.counterpart_trading_symbol
                          ? ` (vs ${swapCtx.counterpart_trading_symbol})`
                          : ""}
                      </>
                    )}
                    {swapCtx.role_in_swap === "runner_up" && (
                      <>Runner-Up Replacement for {swapCtx.counterpart_trading_symbol}</>
                    )}
                    {swapCtx.role_in_swap === "excluded_trap" && (
                      <>Excluded from Swap Pool (Avoid Trap)</>
                    )}
                  </span>
                  {swapCtx.net_edge_inr != null && (
                    <span className={swapCtx.net_edge_inr >= 0 ? "text-emerald-700" : "text-rose-700"}>
                      Net Edge: {formatSignedINR(swapCtx.net_edge_inr)}
                    </span>
                  )}
                </div>
                <p className="mt-1 font-normal opacity-90">{swapCtx.reason}</p>
                {(swapCtx.buy_qty || swapCtx.friction_inr != null) && (
                  <div className="mt-1 flex flex-wrap gap-3 text-[10px] opacity-80">
                    {swapCtx.buy_qty != null && swapCtx.buy_qty > 0 && (
                      <span>Est. Buy: ~{swapCtx.buy_qty} sh ({formatINR(swapCtx.buy_notional_inr)})</span>
                    )}
                    {swapCtx.friction_inr != null && (
                      <span>Tax &amp; Charges Friction: {formatINR(swapCtx.friction_inr)}</span>
                    )}
                  </div>
                )}
              </div>
            )}

            {step5Data?.summary && (
              <p className="mt-2 text-[11px] leading-relaxed text-slate-700">
                {step5Data.summary}
              </p>
            )}
            {step5Data?.details && step5Data.details.length > 0 && (
              <ul className="mt-1.5 space-y-0.5 text-[11px] text-slate-600">
                {step5Data.details.slice(0, 3).map((d, i) => (
                  <li key={i}>• {d}</li>
                ))}
              </ul>
            )}
          </div>
        </section>
      </div>

      {/* ==================== C. COLLAPSIBLE HISTORICAL AI CALL TRACE LOG ==================== */}
      {allRuns.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white">
          <button
            type="button"
            onClick={() => setShowHistory((v) => !v)}
            className="flex w-full items-center justify-between gap-2 px-4 py-3 text-left hover:bg-slate-50 rounded-xl"
          >
            <div>
              <div className="inline-flex items-center gap-1.5 text-xs font-bold text-slate-900">
                <Sparkles size={13} className="text-indigo-600" />
                Historical AI Call Trace ({allRuns.length} {allRuns.length === 1 ? "run" : "runs"})
              </div>
              <p className="text-[10px] text-slate-500">
                Compare past models, thinking levels, latency, fallbacks &amp; role outputs
              </p>
            </div>
            {showHistory ? (
              <ChevronUp size={16} className="text-slate-400" />
            ) : (
              <ChevronDown size={16} className="text-slate-400" />
            )}
          </button>

          {showHistory && (
            <div className="space-y-2 border-t border-slate-100 bg-slate-50/50 p-3">
              {allRuns.map((r, i) => {
                const isOpen = expandedHistId === r.id;
                const badgeCls = /BROKEN|SELL|Trap/i.test(r.outcome_badge || "")
                  ? "bg-rose-100 text-rose-800"
                  : /STRONG|Top Buy/i.test(r.outcome_badge || "")
                    ? "bg-emerald-100 text-emerald-800"
                    : "bg-slate-100 text-slate-700";
                return (
                  <div
                    key={r.id || i}
                    className="overflow-hidden rounded-lg border border-slate-200 bg-white"
                  >
                    <button
                      type="button"
                      onClick={() => setExpandedHistId(isOpen ? null : r.id)}
                      className="flex w-full flex-wrap items-center justify-between gap-2 px-3 py-2 text-left hover:bg-slate-50"
                    >
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-[11px] font-bold text-slate-900">
                            {r.agent}
                          </span>
                          {r.outcome_badge && (
                            <span className={`rounded px-1.5 py-0.5 text-[9px] font-bold ${badgeCls}`}>
                              {r.outcome_badge}
                            </span>
                          )}
                          {r.fallback_used && (
                            <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[9px] font-bold text-amber-800">
                              fallback
                            </span>
                          )}
                        </div>
                        <div className="mt-0.5 text-[10px] text-slate-500">
                          {formatRelativeTime(r.event_time)} · {r.model}
                          {r.thinking_level && r.thinking_level !== "off"
                            ? ` (${r.thinking_level} thinking)`
                            : ""}
                        </div>
                      </div>
                      <div className="flex items-center gap-2 text-[10px] tabular-nums">
                        <span className="text-slate-500">{r.input_tokens}/{r.output_tokens} tok</span>
                        <span>{r.latency_sec.toFixed(2)}s</span>
                        <strong className="text-emerald-700">₹{r.cost_inr.toFixed(2)}</strong>
                        {isOpen ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
                      </div>
                    </button>
                    {isOpen && (
                      <div className="space-y-2 border-t border-slate-100 bg-slate-50/70 p-3 text-xs">
                        {r.headline && (
                          <p className="font-bold text-slate-900">{r.headline}</p>
                        )}
                        <RoleOutputBlocks call={r} />
                        {r.fallback_used && r.fallback_reason && (
                          <div className="rounded border border-amber-200 bg-amber-50 p-2 text-[10px] text-amber-900">
                            <strong>Fallback Reason:</strong> {r.fallback_reason}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

"use client";
import { useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  FileText,
  RotateCcw,
  ShieldAlert,
  TrendingUp,
  X,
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
import type { ActionTicket } from "../../lib/v2-types";
import { formatINR, formatPct, formatSignedINR } from "../../lib/v2-api";

const SKIP_REASONS = [
  { tag: "prefer_long_term_hold", label: "Prefer holding long-term" },
  { tag: "waiting_for_ltcg_or_earnings", label: "Waiting for earnings / LTCG" },
  { tag: "higher_personal_conviction", label: "I know this stock well" },
  { tag: "not_deploying_now", label: "Not trading right now" },
];

export function ActionCard({
  action,
  onInspectSymbol,
  onRespond,
  busy,
}: {
  action: ActionTicket;
  onInspectSymbol: (symbol: string) => void;
  onRespond: (
    actionId: string,
    status: "executed" | "will_execute" | "skipped" | "pending",
    reasonTag?: string,
    note?: string,
  ) => Promise<void>;
  busy?: boolean;
}) {
  const [expanded, setExpanded] = useState(false);
  const [skipOpen, setSkipOpen] = useState(false);
  const [skipTag, setSkipTag] = useState(SKIP_REASONS[0].tag);
  const [skipNote, setSkipNote] = useState("");

  const respStatus = action.user_response?.status || "pending";
  const comp = action.comparison;
  const hKey = action.horizon_key || comp?.horizon_key || "3Y";
  const hTitle = action.horizon_title || comp?.horizon_title || "3-Year";
  const primarySymbol = action.buy_symbol || action.symbol;

  const pillMap: Record<string, { bg: string; label: string }> = {
    SWITCH: {
      bg: "bg-indigo-600 text-white",
      label: "SWITCH POSITION",
    },
    BUY: {
      bg: "bg-emerald-600 text-white",
      label: action.is_add_to_existing ? "ADD TO WINNER" : "BUY NEW POSITION",
    },
    SELL: {
      bg: "bg-rose-600 text-white",
      label: "EXIT POSITION",
    },
    TRIM: {
      bg: "bg-amber-600 text-white",
      label: "PARTIAL TRIM",
    },
    WAIT_FOR_LTCG: {
      bg: "bg-amber-500 text-slate-950",
      label: `HOLD ${action.days_to_ltcg ?? ""} DAYS FOR LTCG`,
    },
  };

  const pill = pillMap[action.action_type] || {
    bg: "bg-slate-800 text-white",
    label: action.action_type,
  };

  return (
    <div
      className={`overflow-hidden rounded-2xl border transition-all ${
        respStatus === "verified_on_groww" || respStatus === "executed"
          ? "border-emerald-300 bg-emerald-50/30"
          : respStatus === "skipped"
            ? "border-slate-200 bg-slate-50 opacity-75"
            : "border-slate-200 bg-white shadow-xs hover:border-slate-300"
      }`}
    >
      <div className="p-5 sm:p-6">
        {/* Top Metadata Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-bold tracking-wide ${pill.bg}`}
            >
              {action.action_type === "WAIT_FOR_LTCG" && <Clock size={13} />}
              {action.action_type === "SELL" && <ShieldAlert size={13} />}
              {(action.action_type === "BUY" || action.action_type === "SWITCH") && (
                <TrendingUp size={13} />
              )}
              {pill.label}
            </span>

            <span className="rounded-lg bg-slate-100 px-2.5 py-1 text-xs font-semibold text-slate-700">
              AI Conviction: {action.conviction.toFixed(1)} / 10
            </span>

            {respStatus === "verified_on_groww" && (
              <span className="inline-flex items-center gap-1 rounded-lg bg-emerald-700 px-2.5 py-1 text-xs font-semibold text-white">
                <CheckCircle2 size={13} /> Verified on Groww
              </span>
            )}
            {respStatus === "executed" && (
              <span className="inline-flex items-center gap-1 rounded-lg bg-emerald-100 px-2.5 py-1 text-xs font-semibold text-emerald-900">
                <Check size={13} /> Marked Executed
              </span>
            )}
            {respStatus === "skipped" && (
              <span className="rounded-lg bg-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700">
                Skipped
              </span>
            )}
          </div>

          {action.action_type === "WAIT_FOR_LTCG" ? (
            <div className="rounded-lg bg-amber-100 px-3 py-1 text-xs font-bold text-amber-950 tabular-nums">
              Tax Saved by Waiting: {formatINR(action.tax_saved_inr)}
              {action.unlock_date ? ` · Unlocks ${action.unlock_date}` : ""}
            </div>
          ) : (
            <div className="rounded-lg bg-emerald-50 border border-emerald-200 px-3 py-1 text-xs font-bold text-emerald-800 tabular-nums">
              {hTitle} Net After-Tax Edge: {formatSignedINR(action.net_3y_advantage_inr)}
            </div>
          )}
        </div>

        {/* Headline */}
        <h3 className="mt-3 text-lg font-bold tracking-tight text-slate-900">
          {action.headline}
        </h3>

        {/* Visual Trade Ticket Box (Instant Clarity on What Manual Order to Place in Groww) */}
        {action.action_type === "SWITCH" ? (
          <div className="mt-3.5 grid grid-cols-1 items-center gap-2.5 rounded-xl border border-slate-200 bg-slate-50/80 p-3.5 sm:grid-cols-11">
            <button
              type="button"
              onClick={() => onInspectSymbol(action.sell_symbol!)}
              className="group flex items-center justify-between rounded-lg border border-rose-200 bg-white px-3.5 py-2.5 text-left transition hover:border-rose-400 hover:shadow-2xs sm:col-span-5"
            >
              <div>
                <div className="inline-flex items-center gap-1 text-[11px] font-bold uppercase tracking-wider text-rose-600">
                  Step 1 · Sell in Groww
                  <ArrowUpRight size={12} className="opacity-0 transition group-hover:opacity-100" />
                </div>
                <div className="mt-0.5 text-sm font-bold text-slate-900">
                  {action.sell_symbol?.split(":").pop()} · {action.sell_quantity} sh
                </div>
              </div>
              <div className="text-right tabular-nums">
                <div className="text-sm font-bold text-slate-900">
                  {formatINR((action.sell_quantity || 0) * (action.sell_price || 0))}
                </div>
                <div className="text-xs text-slate-500">
                  @ ~{formatINR(action.sell_price)}
                </div>
              </div>
            </button>

            <div className="flex justify-center text-slate-400 sm:col-span-1">
              <ArrowRight size={20} />
            </div>

            <button
              type="button"
              onClick={() => onInspectSymbol(action.buy_symbol!)}
              className="group flex items-center justify-between rounded-lg border border-emerald-300 bg-white px-3.5 py-2.5 text-left transition hover:border-emerald-500 hover:shadow-2xs sm:col-span-5"
            >
              <div>
                <div className="inline-flex items-center gap-1 text-[11px] font-bold uppercase tracking-wider text-emerald-700">
                  Step 2 · Buy in Groww
                  <ArrowUpRight size={12} className="opacity-0 transition group-hover:opacity-100" />
                </div>
                <div className="mt-0.5 text-sm font-bold text-slate-900">
                  {action.buy_symbol?.split(":").pop()} · {action.buy_quantity} sh
                </div>
              </div>
              <div className="text-right tabular-nums">
                <div className="text-sm font-bold text-emerald-800">
                  {formatINR((action.buy_quantity || 0) * (action.buy_price || 0))}
                </div>
                <div className="text-xs text-slate-500">
                  @ ~{formatINR(action.buy_price)}
                </div>
              </div>
            </button>
          </div>
        ) : (
          <div className="mt-3.5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 tabular-nums">
            <div>
              <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                Manual Groww Action:{" "}
              </span>
              <strong className="text-sm text-slate-900">
                {action.action_type.replaceAll("_", " ")} {action.quantity} shares of{" "}
                {action.symbol.split(":").pop()}
              </strong>
            </div>
            <div className="text-sm font-bold text-slate-900">
              {formatINR(action.notional_inr)}{" "}
              <span className="text-xs font-normal text-slate-500">
                (@ ~{formatINR(action.price)}/sh)
              </span>
            </div>
          </div>
        )}

        {/* Plain-English Why */}
        <p className="mt-3.5 text-sm leading-relaxed text-slate-600">
          {action.why_plain_english}
        </p>

        {respStatus === "skipped" &&
          (action.user_response?.reason_tag || action.user_response?.note) && (
            <div className="mt-3 rounded-lg border border-slate-200 bg-slate-100 px-3 py-2 text-xs text-slate-700">
              <strong className="font-semibold">Skip reason:</strong>{" "}
              {action.user_response.reason_tag?.replaceAll("_", " ")}
              {action.user_response.note ? ` — "${action.user_response.note}"` : ""}
            </div>
          )}

        {/* Friction & Action Controls Bar */}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
          <div className="flex flex-wrap items-center gap-4 text-xs text-slate-500 tabular-nums">
            <span>
              Est. Tax:{" "}
              <strong className="text-slate-800">
                {formatINR(action.immediate_tax_inr)}
              </strong>
            </span>
            <span>
              Groww & Statutory Fees:{" "}
              <strong className="text-slate-800">
                {formatINR(action.charges_inr)}
              </strong>
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {comp && (
              <button
                type="button"
                onClick={() => setExpanded((v) => !v)}
                className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100"
              >
                {expanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                {expanded ? `Hide ${hKey} Math` : `${hKey} Math & Charges`}
              </button>
            )}

            <button
              type="button"
              onClick={() => onInspectSymbol(primarySymbol)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <FileText size={14} /> Full AI Analysis
            </button>

            {respStatus !== "verified_on_groww" &&
              action.action_type !== "WAIT_FOR_LTCG" && (
                <>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      onRespond(
                        action.id,
                        respStatus === "executed" ? "pending" : "executed",
                      )
                    }
                    className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-bold transition ${
                      respStatus === "executed"
                        ? "bg-emerald-600 text-white"
                        : "bg-slate-900 text-white hover:bg-slate-800"
                    }`}
                  >
                    <Check size={14} />
                    {respStatus === "executed" ? "Done ✓" : "Mark Done on Groww"}
                  </button>

                  {respStatus !== "skipped" ? (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => setSkipOpen((v) => !v)}
                      className="inline-flex items-center gap-1 rounded-xl px-2.5 py-2 text-xs font-medium text-slate-500 hover:bg-slate-100 hover:text-slate-800"
                    >
                      <X size={14} /> Skip
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => onRespond(action.id, "pending")}
                      className="inline-flex items-center gap-1 rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100"
                    >
                      <RotateCcw size={13} /> Undo Skip
                    </button>
                  )}
                </>
              )}
          </div>
        </div>

        {/* Skip Feedback Form */}
        {skipOpen && (
          <div className="mt-3.5 rounded-xl border border-slate-200 bg-slate-50 p-4">
            <div className="mb-2 text-xs font-semibold text-slate-800">
              Why are you skipping? (Saved to Advisor Memory so future reviews respect your preference)
            </div>
            <div className="mb-3 flex flex-wrap gap-1.5">
              {SKIP_REASONS.map((r) => (
                <button
                  key={r.tag}
                  type="button"
                  onClick={() => setSkipTag(r.tag)}
                  className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
                    skipTag === r.tag
                      ? "bg-slate-900 text-white"
                      : "border border-slate-200 bg-white text-slate-600"
                  }`}
                >
                  {r.label}
                </button>
              ))}
            </div>
            <div className="flex flex-wrap gap-2">
              <input
                type="text"
                value={skipNote}
                onChange={(e) => setSkipNote(e.target.value)}
                placeholder="Optional note (e.g. Waiting for Q4 order book)"
                className="min-w-[220px] flex-1 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs text-slate-900"
              />
              <button
                type="button"
                disabled={busy}
                onClick={async () => {
                  await onRespond(action.id, "skipped", skipTag, skipNote);
                  setSkipOpen(false);
                }}
                className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white"
              >
                Save Preference
              </button>
            </div>
          </div>
        )}
      </div>

      {/* LAYER 2: EXPANDABLE AFTER-TAX WEALTH CHART & ITEMIZED FRICTION */}
      {expanded && comp && (
        <div className="border-t border-slate-200 bg-slate-50/90 p-5 sm:p-6">
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-200 bg-white p-4">
              <div className="mb-3 text-xs font-bold uppercase tracking-wider text-slate-500">
                After-Tax Switching Hurdle & Cost Breakdown
              </div>
              <div className="space-y-2 text-xs tabular-nums">
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">Capital Evaluated</span>
                  <strong className="text-slate-900">
                    {formatINR(comp.capital_evaluated_inr)}
                  </strong>
                </div>
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">Immediate FIFO Capital Gains Tax</span>
                  <strong className="text-slate-900">
                    {formatINR(comp.immediate_tax_inr)}
                  </strong>
                </div>
                {comp.challenger_exit_tax_type && (
                  <div className="flex justify-between py-1 border-b border-slate-100">
                    <span className="text-slate-500">
                      Exit Tax Assumption ({hKey})
                    </span>
                    <strong className="text-slate-900">
                      {comp.challenger_exit_tax_type}
                    </strong>
                  </div>
                )}
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">
                    Groww Brokerage + STT + DP (₹16.50) + GST + Slippage
                  </span>
                  <strong className="text-slate-900">
                    {formatINR(comp.sell_charges_inr + comp.buy_charges_inr)}
                  </strong>
                </div>
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">Breakeven Return Needed to Tie</span>
                  <strong className="text-slate-900">
                    {formatPct(comp.breakeven_cagr_required)} / yr
                  </strong>
                </div>
                <div className="flex justify-between py-1 border-b border-slate-100">
                  <span className="text-slate-500">
                    Expected Annualized Return ({comp.challenger_symbol.split(":").pop()} vs{" "}
                    {comp.incumbent_symbol.split(":").pop()})
                  </span>
                  <strong className="text-emerald-700">
                    {formatPct(comp.challenger_3y_cagr)} vs{" "}
                    {formatPct(comp.incumbent_3y_cagr)} / yr
                  </strong>
                </div>
                <div className="flex justify-between pt-1 text-sm">
                  <span className="font-semibold text-slate-700">
                    Projected {hTitle} After-Tax Gain
                  </span>
                  <strong className="text-emerald-700">
                    {formatSignedINR(comp.net_3y_advantage_inr)}
                  </strong>
                </div>
              </div>
            </div>

            {comp.wealth_curve?.length > 0 && (
              <div className="rounded-xl border border-slate-200 bg-white p-4">
                <div className="mb-1 text-xs font-bold uppercase tracking-wider text-slate-500">
                  {hTitle} Net After-Tax Wealth Projection
                </div>
                <p className="mb-3 text-xs text-slate-500">
                  Gray = Keep {comp.incumbent_symbol.split(":").pop()} · Green = Switch to{" "}
                  {comp.challenger_symbol.split(":").pop()} (net of all taxes & charges)
                </p>
                <div className="h-[175px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={comp.wealth_curve}>
                      <CartesianGrid vertical={false} stroke="#f1f5f9" />
                      <XAxis dataKey="year" tick={{ fontSize: 11 }} />
                      <YAxis
                        tick={{ fontSize: 11 }}
                        tickFormatter={(v) => formatINR(Number(v), true)}
                        width={66}
                      />
                      <Tooltip formatter={(val: any) => formatINR(Number(val))} />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar
                        dataKey="hold_inr"
                        name={`Keep ${comp.incumbent_symbol.split(":").pop()}`}
                        fill="#94a3b8"
                        radius={[4, 4, 0, 0]}
                      />
                      <Bar
                        dataKey="switch_inr"
                        name={`Buy ${comp.challenger_symbol.split(":").pop()}`}
                        fill="#059669"
                        radius={[4, 4, 0, 0]}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

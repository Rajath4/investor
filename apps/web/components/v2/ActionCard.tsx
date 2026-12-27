"use client";
import { useState } from "react";
import {
  ArrowRight,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Eye,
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
  { tag: "higher_personal_conviction", label: "I have higher conviction here" },
  { tag: "insufficient_cash_now", label: "Not deploying cash right now" },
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

  const badgeStyles: Record<string, string> = {
    SWITCH: "bg-indigo-50 text-indigo-800 border-indigo-200",
    BUY: "bg-emerald-50 text-emerald-800 border-emerald-200",
    SELL: "bg-rose-50 text-rose-800 border-rose-200",
    TRIM: "bg-amber-50 text-amber-800 border-amber-200",
    WAIT_FOR_LTCG: "bg-amber-50 text-amber-900 border-amber-300",
  };
  const badgeLabels: Record<string, string> = {
    SWITCH: "PORTFOLIO UPGRADE · SWITCH",
    BUY: action.is_add_to_existing ? "ADD TO WINNER · BUY" : "HIGH CONVICTION · BUY",
    SELL: "PROTECT CAPITAL · SELL",
    TRIM: "REBALANCE WEIGHT · TRIM",
    WAIT_FOR_LTCG: `TAX GUARD · WAIT ${action.days_to_ltcg ?? ""} DAYS`,
  };

  const primarySymbol = action.buy_symbol || action.symbol;

  return (
    <div
      className={`rounded-2xl border transition-all ${
        respStatus === "verified_on_groww" || respStatus === "executed"
          ? "border-emerald-200 bg-emerald-50/35"
          : respStatus === "skipped"
            ? "border-[#e4e8e1] bg-[#f8f9f6] opacity-75"
            : "border-[#dce3d8] bg-white shadow-xs hover:border-[#b9c8b5]"
      }`}
    >
      {/* LAYER 1: 5-SECOND VERDICT */}
      <div className="p-5">
        <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-0.5 text-[11px] font-semibold tracking-wide ${
                badgeStyles[action.action_type] || "bg-gray-100 text-gray-800"
              }`}
            >
              {action.action_type === "WAIT_FOR_LTCG" && <Clock size={12} />}
              {action.action_type === "SELL" && <ShieldAlert size={12} />}
              {(action.action_type === "BUY" || action.action_type === "SWITCH") && (
                <TrendingUp size={12} />
              )}
              {badgeLabels[action.action_type] || action.action_type}
            </span>

            <span className="rounded-full bg-[#f0f3ec] px-2.5 py-0.5 text-[11px] font-medium text-[#2c4639]">
              Conviction {action.conviction.toFixed(1)}/10
            </span>

            {respStatus === "verified_on_groww" && (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-700 px-2.5 py-0.5 text-[11px] font-medium text-white">
                <CheckCircle2 size={12} /> Verified via Groww Re-Sync
              </span>
            )}
            {respStatus === "executed" && (
              <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2.5 py-0.5 text-[11px] font-medium text-emerald-900">
                <Check size={12} /> Marked Done on Groww
              </span>
            )}
            {respStatus === "skipped" && (
              <span className="rounded-full bg-stone-200 px-2.5 py-0.5 text-[11px] font-medium text-stone-700">
                Skipped ({action.user_response?.reason_tag?.replaceAll("_", " ") || "saved"})
              </span>
            )}
          </div>

          <div className="flex items-center gap-3 text-xs tabular-nums">
            <span className="text-[#69756d]">
              Size: <strong className="text-[#1f3329]">{formatINR(action.notional_inr)}</strong>
            </span>
            {action.action_type === "WAIT_FOR_LTCG" ? (
              <span className="rounded-md bg-amber-100/80 px-2 py-0.5 font-semibold text-amber-900">
                Saves {formatINR(action.tax_saved_inr)} STCG tax
              </span>
            ) : (
              <span className="rounded-md bg-emerald-50 px-2 py-0.5 font-semibold text-emerald-800">
                3Y Net Edge: {formatSignedINR(action.net_3y_advantage_inr)}
              </span>
            )}
          </div>
        </div>

        <h3 className="text-[17px] font-semibold tracking-tight text-[#1c2e24]">
          {action.headline}
        </h3>
        <p className="mt-1.5 text-[14px] leading-relaxed text-[#425248]">
          {action.why_plain_english}
        </p>

        {/* Quick Friction Pill Row */}
        <div className="mt-3.5 flex flex-wrap items-center justify-between gap-3 border-t border-[#eef1eb] pt-3">
          <div className="flex flex-wrap items-center gap-4 text-xs text-[#647067] tabular-nums">
            {action.action_type === "SWITCH" && (
              <span className="inline-flex items-center gap-1.5 font-medium text-[#24372e]">
                Sell {action.sell_quantity} {action.sell_symbol?.split(":").pop()} @{" "}
                {formatINR(action.sell_price)}
                <ArrowRight size={13} className="text-[#6d7d73]" />
                Buy {action.buy_quantity} {action.buy_symbol?.split(":").pop()} @{" "}
                {formatINR(action.buy_price)}
              </span>
            )}
            {(action.action_type === "BUY" ||
              action.action_type === "SELL" ||
              action.action_type === "TRIM") && (
              <span className="font-medium text-[#24372e]">
                {action.action_type} {action.quantity} shares @ ~{formatINR(action.price)}
              </span>
            )}
            <span>
              Est. Tax:{" "}
              <strong className="text-[#24372e]">
                {formatINR(action.immediate_tax_inr)}
              </strong>
            </span>
            <span>
              Groww & Statutory Fees:{" "}
              <strong className="text-[#24372e]">{formatINR(action.charges_inr)}</strong>
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setExpanded((v) => !v)}
              className="inline-flex items-center gap-1 rounded-lg border border-[#d7dfd4] bg-[#f8faf7] px-3 py-1.5 text-xs font-medium text-[#24372e] hover:bg-[#edf2ea]"
            >
              {expanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
              {expanded ? "Hide 3Y Math & Ticket" : "Why & 3Y Math"}
            </button>

            <button
              type="button"
              onClick={() => onInspectSymbol(primarySymbol)}
              className="inline-flex items-center gap-1 rounded-lg border border-[#d7dfd4] bg-white px-3 py-1.5 text-xs font-medium text-[#24372e] hover:bg-[#edf2ea]"
            >
              <Eye size={13} /> AI Dossier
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
                    className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                      respStatus === "executed"
                        ? "bg-emerald-700 text-white"
                        : "bg-[#1f3b2e] text-white hover:bg-[#162b21]"
                    }`}
                  >
                    <Check size={13} />
                    {respStatus === "executed" ? "Executed ✓" : "Done on Groww"}
                  </button>

                  {respStatus !== "skipped" && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => setSkipOpen((v) => !v)}
                      className="inline-flex items-center gap-1 rounded-lg border border-transparent px-2.5 py-1.5 text-xs text-[#69756d] hover:bg-stone-100 hover:text-[#24372e]"
                    >
                      <X size={13} /> Skip
                    </button>
                  )}
                </>
              )}
          </div>
        </div>

        {/* INLINE 1-CLICK SKIP FEEDBACK (SAVES TO LIVING MEMORY) */}
        {skipOpen && (
          <div className="mt-3 rounded-xl border border-[#dfe5dc] bg-[#f7f9f5] p-3.5">
            <div className="mb-2 text-xs font-semibold text-[#24372e]">
              Tell your Advisor why you&apos;re skipping (remembered in future reviews):
            </div>
            <div className="mb-2.5 flex flex-wrap gap-1.5">
              {SKIP_REASONS.map((r) => (
                <button
                  key={r.tag}
                  type="button"
                  onClick={() => setSkipTag(r.tag)}
                  className={`rounded-full px-3 py-1 text-xs font-medium ${
                    skipTag === r.tag
                      ? "bg-[#233f32] text-white"
                      : "border border-[#d5ddd2] bg-white text-[#47564d]"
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
                placeholder="Optional note (e.g. Waiting for Q4 capex update)"
                className="min-w-[220px] flex-1 rounded-lg border border-[#d5ddd2] bg-white px-3 py-1.5 text-xs text-[#24372e]"
              />
              <button
                type="button"
                disabled={busy}
                onClick={async () => {
                  await onRespond(action.id, "skipped", skipTag, skipNote);
                  setSkipOpen(false);
                }}
                className="rounded-lg bg-[#233f32] px-3.5 py-1.5 text-xs font-semibold text-white"
              >
                Save Decision
              </button>
            </div>
          </div>
        )}
      </div>

      {/* LAYER 2: 30-SECOND EXPANDED GROW ORDER TICKET + 3Y AFTER-TAX WEALTH RACE */}
      {expanded && (
        <div className="border-t border-[#e6ebe3] bg-[#fafbf8] p-5 rounded-b-2xl">
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            {/* Left: Manual Groww Execution Checklist & Exact Cost Breakdown */}
            <div className="rounded-xl border border-[#e2e7df] bg-white p-4">
              <div className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-[#5b6b61]">
                Manual Groww Execution Ticket & Friction Audit
              </div>

              {action.action_type === "SWITCH" ? (
                <ol className="space-y-2.5 text-xs text-[#24372e]">
                  <li className="flex items-center justify-between rounded-lg bg-rose-50/70 px-3 py-2">
                    <span>
                      <strong>1. SELL</strong> {action.sell_quantity} shares of{" "}
                      <button
                        type="button"
                        onClick={() => onInspectSymbol(action.sell_symbol!)}
                        className="font-semibold underline"
                      >
                        {action.sell_symbol?.split(":").pop()}
                      </button>{" "}
                      (Delivery / CNC)
                    </span>
                    <span className="font-semibold tabular-nums">
                      ~{formatINR(action.sell_price)} / sh
                    </span>
                  </li>
                  <li className="flex items-center justify-between rounded-lg bg-emerald-50/80 px-3 py-2">
                    <span>
                      <strong>2. BUY</strong> {action.buy_quantity} shares of{" "}
                      <button
                        type="button"
                        onClick={() => onInspectSymbol(action.buy_symbol!)}
                        className="font-semibold underline"
                      >
                        {action.buy_symbol?.split(":").pop()}
                      </button>{" "}
                      (Delivery / CNC)
                    </span>
                    <span className="font-semibold tabular-nums">
                      ~{formatINR(action.buy_price)} / sh
                    </span>
                  </li>
                </ol>
              ) : (
                <div className="rounded-lg bg-[#f3f6f1] px-3 py-2.5 text-xs text-[#24372e]">
                  <strong>{action.action_type}</strong> {action.quantity} shares of{" "}
                  <strong>{action.symbol.split(":").pop()}</strong> at ~
                  {formatINR(action.price)} ({formatINR(action.notional_inr)} total)
                </div>
              )}

              {comp && (
                <div className="mt-3.5 space-y-1.5 border-t border-[#eef1eb] pt-3 text-xs tabular-nums">
                  <div className="flex justify-between text-[#5b6960]">
                    <span>Immediate FIFO Capital Gains Tax</span>
                    <strong className="text-[#24372e]">
                      {formatINR(comp.immediate_tax_inr)}
                    </strong>
                  </div>
                  <div className="flex justify-between text-[#5b6960]">
                    <span>Groww Brokerage + STT + DP + GST + Slippage</span>
                    <strong className="text-[#24372e]">
                      {formatINR(comp.sell_charges_inr + comp.buy_charges_inr)}
                    </strong>
                  </div>
                  <div className="flex justify-between text-[#5b6960]">
                    <span>Total Upfront Friction Drag</span>
                    <strong className="text-[#24372e]">
                      {formatINR(comp.total_friction_inr)} (
                      {formatPct(comp.friction_drag_pct)})
                    </strong>
                  </div>
                  <div className="flex justify-between text-[#5b6960]">
                    <span>Breakeven CAGR Required to Tie Holding</span>
                    <strong className="text-[#24372e]">
                      {formatPct(comp.breakeven_cagr_required)} / yr
                    </strong>
                  </div>
                  <div className="flex justify-between text-[#5b6960]">
                    <span>Challenger Expected 3Y CAGR vs Incumbent</span>
                    <strong className="text-emerald-800">
                      {formatPct(comp.challenger_3y_cagr)} vs{" "}
                      {formatPct(comp.incumbent_3y_cagr)} / yr
                    </strong>
                  </div>
                </div>
              )}
            </div>

            {/* Right: 3-Year After-Tax Compounding Wealth Race Chart */}
            {comp && comp.wealth_curve?.length > 0 && (
              <div className="rounded-xl border border-[#e2e7df] bg-white p-4">
                <div className="mb-1 flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-[#5b6b61]">
                    {comp.horizon_years}-Year Net After-Tax Wealth Projection
                  </span>
                  <span className="text-xs font-semibold text-emerald-800 tabular-nums">
                    {formatSignedINR(comp.net_3y_advantage_inr)} net difference
                  </span>
                </div>
                <p className="mb-2 text-[11px] text-[#6f7c73]">
                  Includes unpaid tax compounding in Path A vs upfront tax & Groww charges deducted on Day 0 in Path B.
                </p>
                <div className="h-[165px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={comp.wealth_curve}>
                      <CartesianGrid vertical={false} stroke="#edf0ea" />
                      <XAxis dataKey="year" tick={{ fontSize: 11 }} />
                      <YAxis
                        tick={{ fontSize: 11 }}
                        tickFormatter={(v) => formatINR(Number(v), true)}
                        width={66}
                      />
                      <Tooltip
                        formatter={(val: any) => formatINR(Number(val))}
                      />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar
                        dataKey="hold_inr"
                        name={`Keep ${comp.incumbent_symbol.split(":").pop()}`}
                        fill="#b8c5bc"
                        radius={[4, 4, 0, 0]}
                      />
                      <Bar
                        dataKey="switch_inr"
                        name={`Buy ${comp.challenger_symbol.split(":").pop()} (After Tax)`}
                        fill="#2d6a4f"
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

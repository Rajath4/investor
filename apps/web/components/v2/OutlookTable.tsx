"use client";
import type { StockOutlook } from "../../lib/v2-types";
import { formatPct, formatSignedINR } from "../../lib/v2-api";

export function OutlookTable({
  outlook,
  compact = false,
  activeHorizon,
}: {
  outlook: StockOutlook;
  compact?: boolean;
  activeHorizon?: "1M" | "3M" | "6M" | "1Y" | "3Y";
}) {
  if (!outlook?.rows?.length) return null;

  // Shared horizontal scale across all horizons so widening ranges are immediately intuitive
  const minVal = Math.min(-0.15, ...outlook.rows.map((r) => r.bear));
  const maxVal = Math.max(0.25, ...outlook.rows.map((r) => r.bull));
  const span = Math.max(0.1, maxVal - minVal);
  const toPos = (v: number) =>
    Math.max(0, Math.min(100, ((v - minVal) / span) * 100));
  const zeroPos = toPos(0);

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500">
            Return Outlook (Worst · Likely · Best Case)
          </h3>
          {!compact && (
            <p className="mt-0.5 text-xs text-slate-500">
              Projected ranges across 1 month to 3 years using this stock&apos;s own volatility ({formatPct(outlook.sigma)}/yr) and growth estimate.
            </p>
          )}
        </div>
        {outlook.limited_history && (
          <span className="rounded-md bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-900">
            Limited history
          </span>
        )}
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs tabular-nums">
          <thead>
            <tr className="border-b border-slate-200 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              <th className="pb-2 pr-3">Timeframe</th>
              <th className="pb-2 pr-3 text-right">Worst (Bear)</th>
              <th className="pb-2 pr-3 text-right">Likely (Base)</th>
              <th className="pb-2 pr-3 text-right">Best (Bull)</th>
              {!compact && <th className="hidden pb-2 px-3 sm:table-cell">Range</th>}
              <th className="pb-2 pl-2 text-right">Chance of Gain</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {outlook.rows.map((r) => {
              const left = toPos(r.bear);
              const right = toPos(r.bull);
              const basePos = toPos(r.base);
              const probPct = Math.round(r.prob_gain * 100);
              const isActive = activeHorizon === r.key;
              return (
                <tr
                  key={r.key}
                  className={
                    isActive
                      ? "bg-emerald-50/60"
                      : "hover:bg-slate-50/70"
                  }
                >
                  <td className="py-2.5 pr-3 font-semibold text-slate-800 whitespace-nowrap">
                    <span className="inline-flex items-center gap-1.5">
                      {r.label}
                      {isActive && (
                        <span className="rounded bg-emerald-600 px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wide text-white">
                          Active
                        </span>
                      )}
                    </span>
                  </td>
                  <td className="py-2.5 pr-3 text-right align-top">
                    <div className="font-semibold text-rose-600">
                      {formatPct(r.bear, true, 0)}
                    </div>
                    {r.bear_inr != null && (
                      <div className="text-[11px] text-rose-500/80">
                        {formatSignedINR(r.bear_inr, true)}
                      </div>
                    )}
                  </td>
                  <td className="py-2.5 pr-3 text-right align-top">
                    <div
                      className={`font-bold ${
                        r.base >= 0 ? "text-slate-900" : "text-rose-700"
                      }`}
                    >
                      {formatPct(r.base, true, 0)}
                    </div>
                    {r.base_inr != null && (
                      <div className="text-[11px] text-slate-500">
                        {formatSignedINR(r.base_inr, true)}
                      </div>
                    )}
                  </td>
                  <td className="py-2.5 pr-3 text-right align-top">
                    <div className="font-semibold text-emerald-700">
                      {formatPct(r.bull, true, 0)}
                    </div>
                    {r.bull_inr != null && (
                      <div className="text-[11px] text-emerald-600/80">
                        {formatSignedINR(r.bull_inr, true)}
                      </div>
                    )}
                  </td>
                  {!compact && (
                    <td className="hidden w-[180px] px-3 py-2.5 sm:table-cell">
                      <div className="relative h-2.5 w-full rounded-full bg-slate-100">
                        {/* Range bar from Worst to Best */}
                        <div
                          className="absolute top-0 bottom-0 rounded-full bg-gradient-to-r from-rose-300 via-slate-300 to-emerald-400"
                          style={{
                            left: `${left}%`,
                            width: `${Math.max(2, right - left)}%`,
                          }}
                        />
                        {/* 0% marker */}
                        <div
                          className="absolute top-[-3px] bottom-[-3px] w-[1.5px] bg-slate-500/80"
                          style={{ left: `${zeroPos}%` }}
                          title="0% break-even"
                        />
                        {/* Likely (Base) dot */}
                        <div
                          className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-slate-900 shadow-xs"
                          style={{ left: `${basePos}%` }}
                          title={`Likely: ${formatPct(r.base, true, 1)}`}
                        />
                      </div>
                    </td>
                  )}
                  <td className="py-2.5 pl-2 text-right">
                    <span
                      className={`inline-block rounded-md px-2 py-0.5 text-[11px] font-semibold ${
                        probPct >= 65
                          ? "bg-emerald-50 text-emerald-800"
                          : probPct >= 50
                            ? "bg-slate-100 text-slate-700"
                            : "bg-rose-50 text-rose-700"
                      }`}
                    >
                      {probPct}%
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <p className="mt-3 text-[11px] leading-relaxed text-slate-500">
        {outlook.note}
      </p>
    </div>
  );
}

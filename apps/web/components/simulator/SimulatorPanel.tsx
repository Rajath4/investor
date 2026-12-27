"use client";
import { useEffect, useState } from "react";
import { ShieldAlert, Layers } from "lucide-react";
import { api } from "../../lib/api";
import { money, percent } from "../../app/types";

export function SimulatorPanel() {
  const [shock, setShock] = useState(-0.15);
  const [result, setResult] = useState<any | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const id = setTimeout(() => {
      setLoading(true);
      setError("");
      api("simulate", { market_shock: shock })
        .then(setResult)
        .catch((e) => setError(e.message || "Simulation failed"))
        .finally(() => setLoading(false));
    }, 150);
    return () => clearTimeout(id);
  }, [shock]);

  const ddPct = result ? Math.min(100, (result.drawdown_after || 0) * 100 * (100 / 35)) : 0;

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-[#e4e8e1] bg-white p-5">
        <div className="mb-3 flex items-center justify-between gap-2">
          <div>
            <h2 className="text-[17px] font-medium text-[#24372e]">
              Stress-Test & Drawdown Budget Simulator
            </h2>
            <p className="text-xs text-[#7b857e]">
              Deterministic what-if engine (zero AI calls). Drag to test how a selloff affects your drawdown governor.
            </p>
          </div>
          <span className="rounded-full bg-[#f0f2e9] px-3 py-1 text-sm font-semibold text-[#233f32]">
            {shock > 0 ? "+" : ""}{(shock * 100).toFixed(0)}% shock
          </span>
        </div>

        <input
          type="range"
          min={-0.5}
          max={0.3}
          step={0.01}
          value={shock}
          onChange={(e) => setShock(Number(e.target.value))}
          className="w-full accent-[#233f32]"
        />
        <div className="mt-1 flex justify-between text-[11px] text-[#7b857e]">
          <span>-50% Crash</span>
          <span>-30% Hard limit</span>
          <span>-20% Reduce</span>
          <span>-10% Review</span>
          <span>0% Flat</span>
          <span>+30% Rally</span>
        </div>

        {error && <p className="mt-3 text-xs text-amber-800">{error}</p>}
        {result && (
          <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-4">
            <div className="rounded-lg bg-[#f6f7f4] p-3">
              <div className="text-[11px] text-[#7b857e]">Capital before → after</div>
              <div className="mt-1 text-base font-medium text-[#24372e]">
                {money(result.capital_before)} → {money(result.capital_after)}
              </div>
            </div>
            <div className="rounded-lg bg-[#f6f7f4] p-3">
              <div className="text-[11px] text-[#7b857e]">Projected P&amp;L delta</div>
              <div className={`mt-1 text-base font-medium ${result.delta < 0 ? "text-rose-700" : "text-[#2d5a42]"}`}>
                {money(result.delta)} ({percent(result.delta_pct)})
              </div>
            </div>
            <div className="rounded-lg bg-[#f6f7f4] p-3">
              <div className="text-[11px] text-[#7b857e]">Projected drawdown</div>
              <div className="mt-1 text-base font-medium text-[#24372e]">
                {percent(result.drawdown_after)}
              </div>
              <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-[#e4e8e1]">
                <div
                  className={`h-full rounded-full ${
                    result.drawdown_after > 0.3
                      ? "bg-rose-600"
                      : result.drawdown_after > 0.2
                        ? "bg-amber-500"
                        : "bg-[#4e7964]"
                  }`}
                  style={{ width: `${ddPct}%` }}
                />
              </div>
            </div>
            <div className="rounded-lg bg-[#f6f7f4] p-3">
              <div className="flex items-center gap-1 text-[11px] text-[#7b857e]">
                <ShieldAlert size={12} /> Governor band
              </div>
              <div className="mt-1 text-base font-semibold uppercase text-[#233f32]">
                {result.governor_after?.level}
              </div>
              <div className="text-[11px] text-[#58645d]">
                {result.governor_after?.reason}
              </div>
            </div>
          </div>
        )}
        {loading && <p className="mt-2 text-[11px] text-[#7b857e]">Recalculating...</p>}
      </div>

      {result?.xray && (
        <div className="rounded-xl border border-[#e4e8e1] bg-white p-5">
          <div className="mb-3 flex items-center gap-2">
            <Layers size={16} className="text-[#4e7964]" />
            <h3 className="text-[15px] font-medium text-[#24372e]">
              Stock + ETF Look-Through X-Ray
            </h3>
          </div>
          {result.xray.overlaps?.length > 0 && (
            <div className="mb-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
              <strong>Hidden overlap detected:</strong>{" "}
              {result.xray.overlaps
                .map((o: any) => `${o.symbol} (${percent(o.weight)})`)
                .join(", ")}
            </div>
          )}
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <div>
              <div className="mb-1 text-xs font-semibold text-[#58645d]">Sector concentration</div>
              {(result.xray.sectors || []).length === 0 ? (
                <p className="text-xs text-[#7b857e]">Add holdings to see sector X-Ray.</p>
              ) : (
                <ul className="space-y-1.5 text-xs">
                  {result.xray.sectors.map((s: any) => (
                    <li key={s.sector} className="flex items-center justify-between">
                      <span>{s.sector}</span>
                      <span className="font-medium">{percent(s.weight)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            <div>
              <div className="mb-1 text-xs font-semibold text-[#58645d]">Top effective exposures</div>
              <ul className="space-y-1.5 text-xs">
                {(result.xray.effective_positions || []).slice(0, 8).map((p: any) => (
                  <li key={p.symbol} className="flex items-center justify-between">
                    <span>{p.symbol}</span>
                    <span className="font-medium">{percent(p.weight)}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

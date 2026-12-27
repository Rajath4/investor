"use client";
import { useState, type FormEvent } from "react";
import {
  ArrowRight,
  Bookmark,
  BookmarkCheck,
  Plus,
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
  OverviewPayload,
  RadarCandidate,
} from "../../lib/v2-types";
import {
  formatINR,
  formatPct,
  formatSignedINR,
  v2Request,
} from "../../lib/v2-api";

const LENS_FILTERS = [
  "All Ideas",
  "Earnings Accelerator",
  "Quality Compounder",
  "Momentum Leader",
  "Mispriced Growth",
  "Turnaround & Catalyst",
  "Strategic ETF",
  "Cash Yield ETF",
  "Watchlist",
];

export function MarketRadarView({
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
  const [lens, setLens] = useState("All Ideas");
  const [search, setSearch] = useState("");
  const [customTicker, setCustomTicker] = useState("");
  const [addingTicker, setAddingTicker] = useState(false);
  const [refreshingRadar, setRefreshingRadar] = useState(false);

  // Head-to-head 3Y After-Tax Switch Simulator state
  const holdings = overview.portfolio.holdings;
  const [incumbentSym, setIncumbentSym] = useState<string>(
    holdings.length > 0 ? holdings[holdings.length - 1].symbol : "CASH",
  );
  const [challengerSym, setChallengerSym] = useState<string>(
    initialCompareChallenger ||
      overview.radar[0]?.symbol ||
      "NSE:TRENT",
  );
  const [cashSimAmt, setCashSimAmt] = useState<string>(
    String(Math.max(50000, Math.round(overview.portfolio.cash || 100000))),
  );
  const [simResult, setSimResult] = useState<HoldVsSwitchComparison | null>(null);
  const [simLoading, setSimLoading] = useState(false);
  const [simError, setSimError] = useState("");

  const watchlistSet = new Set(overview.settings.watchlist || []);
  const heldSet = new Set(holdings.map((h) => h.symbol));

  const filtered = overview.radar.filter((c) => {
    if (lens === "Watchlist" && !watchlistSet.has(c.symbol)) return false;
    if (
      lens !== "All Ideas" &&
      lens !== "Watchlist" &&
      !c.lenses.includes(lens)
    ) {
      return false;
    }
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      return (
        c.symbol.toLowerCase().includes(q) ||
        c.company_name.toLowerCase().includes(q) ||
        c.sector.toLowerCase().includes(q)
      );
    }
    return true;
  });

  const handleAddCustomTicker = async (e: FormEvent) => {
    e.preventDefault();
    if (!customTicker.trim()) return;
    setAddingTicker(true);
    try {
      const res = await v2Request<{ symbol: string }>("watchlist", {
        method: "POST",
        body: { symbol: customTicker.trim(), action: "add" },
      });
      setCustomTicker("");
      await onRefresh();
      onInspectSymbol(res.symbol);
    } finally {
      setAddingTicker(false);
    }
  };

  const toggleWatchlist = async (sym: string) => {
    const action = watchlistSet.has(sym) ? "remove" : "add";
    await v2Request("watchlist", {
      method: "POST",
      body: { symbol: sym, action },
    });
    await onRefresh();
  };

  const runHeadToHead = async (overrideChal?: string) => {
    const targetChal = overrideChal || challengerSym;
    if (!targetChal) return;
    setSimLoading(true);
    setSimError("");
    try {
      const res = await v2Request<HoldVsSwitchComparison>("compare", {
        method: "POST",
        body: {
          incumbent_symbol: incumbentSym,
          challenger_symbol: targetChal,
          cash_amount:
            incumbentSym === "CASH" ? Number(cashSimAmt || 100000) : undefined,
        },
      });
      setSimResult(res);
    } catch (e: any) {
      setSimError(e.message || "Comparison failed");
    } finally {
      setSimLoading(false);
    }
  };

  const refreshUniverse = async () => {
    setRefreshingRadar(true);
    try {
      await v2Request("universe/refresh", { method: "POST", body: {} });
      await onRefresh();
    } finally {
      setRefreshingRadar(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* INTERACTIVE 3-YEAR AFTER-TAX HEAD-TO-HEAD SWITCH SIMULATOR */}
      <section className="rounded-2xl border border-[#d9e1d6] bg-white p-5 shadow-2xs">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <span className="grid h-8 w-8 place-items-center rounded-xl bg-[#eaf1ec] text-[#233f32]">
              <Scale size={16} />
            </span>
            <div>
              <h2 className="text-[16px] font-semibold text-[#1b2e24]">
                Head-to-Head 3-Year After-Tax Switch Simulator
              </h2>
              <p className="text-xs text-[#69766d]">
                Test whether switching out of a current stock (or deploying cash) beats holding long-term after exact FIFO tax & Groww fees.
              </p>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-end gap-3">
          <label className="min-w-[200px] flex-1 text-xs font-medium text-[#46564c]">
            From Current Holding (or Cash)
            <select
              value={incumbentSym}
              onChange={(e) => setIncumbentSym(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#d5ddd2] bg-[#fafbf8] px-3 py-2 text-sm text-[#1c2e24]"
            >
              <option value="CASH">
                Deploy Available Cash ({formatINR(overview.portfolio.cash)})
              </option>
              {holdings.map((h) => (
                <option key={h.symbol} value={h.symbol}>
                  Hold {h.trading_symbol} ({formatINR(h.market_value)} ·{" "}
                  {h.ltcg.badge})
                </option>
              ))}
            </select>
          </label>

          {incumbentSym === "CASH" && (
            <label className="w-[150px] text-xs font-medium text-[#46564c]">
              Cash Amount (₹)
              <input
                type="number"
                min={1000}
                value={cashSimAmt}
                onChange={(e) => setCashSimAmt(e.target.value)}
                className="mt-1 w-full rounded-xl border border-[#d5ddd2] bg-[#fafbf8] px-3 py-2 text-sm tabular-nums"
              />
            </label>
          )}

          <div className="pb-2.5 text-[#758279]">
            <ArrowRight size={18} />
          </div>

          <label className="min-w-[220px] flex-1 text-xs font-medium text-[#46564c]">
            Into Challenger Stock or ETF
            <select
              value={challengerSym}
              onChange={(e) => setChallengerSym(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#d5ddd2] bg-[#fafbf8] px-3 py-2 text-sm text-[#1c2e24]"
            >
              {overview.radar.map((c) => (
                <option key={c.symbol} value={c.symbol}>
                  {c.trading_symbol} — {c.company_name} (Est.{" "}
                  {formatPct(c.base_3y_cagr)}/yr)
                </option>
              ))}
            </select>
          </label>

          <button
            type="button"
            disabled={simLoading}
            onClick={() => runHeadToHead()}
            className="rounded-xl bg-[#233f32] px-4 py-2.5 text-xs font-semibold text-white hover:bg-[#182c23]"
          >
            {simLoading ? "Calculating..." : "Compare 3Y After-Tax"}
          </button>
        </div>

        {simError && (
          <p className="mt-3 text-xs text-rose-700">{simError}</p>
        )}

        {simResult && (
          <div className="mt-4 grid grid-cols-1 gap-4 rounded-xl border border-[#e3e9e0] bg-[#f9faf7] p-4 lg:grid-cols-2">
            <div className="space-y-2 text-xs">
              <div className="flex items-center justify-between">
                <span
                  className={`rounded-full px-3 py-0.5 text-xs font-semibold ${
                    simResult.clears_hurdle
                      ? "bg-emerald-100 text-emerald-900"
                      : "bg-amber-100 text-amber-900"
                  }`}
                >
                  {simResult.clears_hurdle
                    ? "VERDICT: SWITCH / BUY CLEARS LONG-TERM HURDLE"
                    : "VERDICT: PREFER HOLDING CURRENT POSITION"}
                </span>
                <span className="font-semibold text-[#1c2e24] tabular-nums">
                  3Y Net Delta: {formatSignedINR(simResult.net_3y_advantage_inr)}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2 pt-1 tabular-nums">
                <div className="rounded-lg bg-white p-2.5 border border-[#e7ece4]">
                  <div className="text-[#727f76]">Immediate Tax + Fees</div>
                  <div className="mt-0.5 text-sm font-semibold text-[#1e3127]">
                    {formatINR(simResult.total_friction_inr)} (
                    {formatPct(simResult.friction_drag_pct)})
                  </div>
                </div>
                <div className="rounded-lg bg-white p-2.5 border border-[#e7ece4]">
                  <div className="text-[#727f76]">Breakeven CAGR Needed</div>
                  <div className="mt-0.5 text-sm font-semibold text-[#1e3127]">
                    {formatPct(simResult.breakeven_cagr_required)}/yr
                  </div>
                </div>
                <div className="rounded-lg bg-white p-2.5 border border-[#e7ece4]">
                  <div className="text-[#727f76]">
                    3Y Keep {simResult.incumbent_symbol.split(":").pop()}
                  </div>
                  <div className="mt-0.5 text-sm font-semibold text-[#1e3127]">
                    {formatINR(simResult.terminal_hold_after_tax_inr)}
                  </div>
                </div>
                <div className="rounded-lg bg-white p-2.5 border border-[#e7ece4]">
                  <div className="text-[#727f76]">
                    3Y Buy {simResult.challenger_symbol.split(":").pop()}
                  </div>
                  <div className="mt-0.5 text-sm font-semibold text-emerald-800">
                    {formatINR(simResult.terminal_switch_after_tax_inr)}
                  </div>
                </div>
              </div>

              {simResult.ltcg_cliff?.near_cliff && (
                <div className="rounded-lg border border-amber-300 bg-amber-50 p-2.5 text-amber-900">
                  <strong>LTCG Cliff Guard:</strong> Waiting{" "}
                  {simResult.ltcg_cliff.days_to_ltcg} days until{" "}
                  {simResult.ltcg_cliff.unlock_date} saves{" "}
                  <strong>
                    {formatINR(simResult.ltcg_cliff.tax_saved_if_wait)}
                  </strong>{" "}
                  in STCG tax!
                </div>
              )}
            </div>

            <div className="h-[170px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={simResult.wealth_curve}>
                  <CartesianGrid vertical={false} stroke="#e7ece4" />
                  <XAxis dataKey="year" tick={{ fontSize: 11 }} />
                  <YAxis
                    tick={{ fontSize: 11 }}
                    tickFormatter={(v) => formatINR(Number(v), true)}
                    width={65}
                  />
                  <Tooltip formatter={(v: any) => formatINR(Number(v))} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar
                    dataKey="hold_inr"
                    name={`Keep ${simResult.incumbent_symbol.split(":").pop()}`}
                    fill="#b8c5bc"
                    radius={[4, 4, 0, 0]}
                  />
                  <Bar
                    dataKey="switch_inr"
                    name={`Buy ${simResult.challenger_symbol.split(":").pop()}`}
                    fill="#2d6a4f"
                    radius={[4, 4, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </section>

      {/* UNRESTRICTED MARKET RADAR (STOCKS + ETFS + ADD ANY TICKER) */}
      <section className="rounded-2xl border border-[#d9e1d6] bg-white p-5 shadow-2xs">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-[17px] font-semibold text-[#1b2e24]">
              Unrestricted Opportunity Radar ({filtered.length} Stocks & ETFs)
            </h2>
            <p className="text-xs text-[#69766d]">
              Ranked by multi-year compounding potential, Reverse-DCF growth edge, and forensic hygiene. Click any row for full AI Dossier.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <form onSubmit={handleAddCustomTicker} className="flex gap-1.5">
              <input
                type="text"
                value={customTicker}
                onChange={(e) => setCustomTicker(e.target.value.toUpperCase())}
                placeholder="Add any NSE/BSE ticker (e.g. ZOMATO)"
                className="w-[230px] rounded-xl border border-[#d5ddd2] bg-[#fafbf8] px-3 py-1.5 text-xs text-[#1c2e24]"
              />
              <button
                type="submit"
                disabled={addingTicker || !customTicker.trim()}
                className="inline-flex items-center gap-1 rounded-xl border border-[#ccd6c9] bg-[#f3f6f0] px-3 py-1.5 text-xs font-semibold text-[#233f32] hover:bg-[#e6ece2]"
              >
                <Plus size={13} /> {addingTicker ? "Fetching..." : "Track & Scan"}
              </button>
            </form>

            <button
              type="button"
              disabled={refreshingRadar}
              onClick={refreshUniverse}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#d5ddd2] bg-white px-3 py-1.5 text-xs font-medium text-[#24372e] hover:bg-[#f2f5ef]"
            >
              <RefreshCw
                size={13}
                className={refreshingRadar ? "animate-spin" : ""}
              />
              {refreshingRadar ? "Refreshing..." : "Refresh Market Data"}
            </button>
          </div>
        </div>

        {/* Lens Filter Bar + Search */}
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-1.5">
            {LENS_FILTERS.map((l) => (
              <button
                key={l}
                type="button"
                onClick={() => setLens(l)}
                className={`rounded-full px-3 py-1 text-xs font-medium transition ${
                  lens === l
                    ? "bg-[#233f32] text-white"
                    : "bg-[#f3f6f1] text-[#4e5e54] hover:bg-[#e7ede4]"
                }`}
              >
                {l}
              </button>
            ))}
          </div>

          <div className="relative min-w-[210px]">
            <Search
              size={14}
              className="pointer-events-none absolute top-2.5 left-3 text-[#7a877e]"
            />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Filter symbol, company, sector..."
              className="w-full rounded-xl border border-[#d5ddd2] bg-[#fafbf8] py-1.5 pr-3 pl-8 text-xs"
            />
          </div>
        </div>

        {/* Radar Table */}
        {filtered.length === 0 ? (
          <div className="rounded-xl border border-dashed border-[#d7dfd4] bg-[#fafbf8] py-10 text-center">
            <p className="text-sm font-medium text-[#24372e]">
              No instruments matched this filter yet.
            </p>
            <p className="mt-1 text-xs text-[#6e7b72]">
              Click <strong>Refresh Market Data</strong> or run an <strong>Advisor Review</strong> to pull live prices and fundamentals.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs tabular-nums">
              <thead>
                <tr className="border-b border-[#e6ebe3] text-[11px] uppercase tracking-wider text-[#6d7a71]">
                  <th className="pb-2.5">Instrument</th>
                  <th className="pb-2.5">Archetype Lens</th>
                  <th className="pb-2.5">Price & 60D</th>
                  <th className="pb-2.5">Est. 3Y CAGR</th>
                  <th className="pb-2.5">Reverse-DCF Valuation</th>
                  <th className="pb-2.5">Forensic</th>
                  <th className="pb-2.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#f0f3ed]">
                {filtered.map((c: RadarCandidate) => {
                  const isHeld = heldSet.has(c.symbol);
                  const isWatched = watchlistSet.has(c.symbol);
                  const ret60 = c.features?.return_60d;
                  const cagr = c.living_thesis?.base_3y_cagr ?? c.base_3y_cagr;
                  return (
                    <tr
                      key={c.symbol}
                      onClick={() => onInspectSymbol(c.symbol)}
                      className="cursor-pointer transition hover:bg-[#f7f9f5]"
                    >
                      <td className="py-3 pr-3">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-sm text-[#1a2d23]">
                            {c.trading_symbol}
                          </span>
                          {c.instrument_type === "etf" && (
                            <span className="rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-800">
                              ETF
                            </span>
                          )}
                          {isHeld && (
                            <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-900">
                              OWNED
                            </span>
                          )}
                        </div>
                        <div className="text-[11px] text-[#6d7a71]">
                          {c.company_name} · {c.sector}
                        </div>
                      </td>

                      <td className="py-3 pr-3">
                        <span className="rounded-full bg-[#eef3ec] px-2.5 py-0.5 text-[11px] font-medium text-[#243c30]">
                          {c.primary_lens}
                        </span>
                        {c.living_thesis?.analysis_mode === "gemini_committee" && (
                          <span className="ml-1.5 inline-flex items-center gap-0.5 text-[10px] font-semibold text-emerald-800">
                            <Sparkles size={10} /> AI
                          </span>
                        )}
                      </td>

                      <td className="py-3 pr-3">
                        <div className="font-semibold text-[#1e3127]">
                          {formatINR(c.price)}
                        </div>
                        <div
                          className={`text-[11px] ${
                            (ret60 ?? 0) >= 0 ? "text-emerald-700" : "text-rose-700"
                          }`}
                        >
                          {formatPct(ret60, true)} (60d)
                        </div>
                      </td>

                      <td className="py-3 pr-3 font-semibold text-emerald-800">
                        {formatPct(cagr)}/yr
                      </td>

                      <td className="py-3 pr-3">
                        <div className="font-medium text-[#24372e]">
                          {c.reverse_dcf.label}
                        </div>
                        {c.reverse_dcf.pe != null && (
                          <div className="text-[11px] text-[#707d74]">
                            {c.reverse_dcf.pe.toFixed(1)}x P/E · Implies{" "}
                            {formatPct(c.reverse_dcf.implied_growth_5y)}/yr
                          </div>
                        )}
                      </td>

                      <td className="py-3 pr-3">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                            c.forensic.badge === "Clean"
                              ? "bg-emerald-50 text-emerald-800"
                              : c.forensic.badge === "Red Flag"
                                ? "bg-rose-50 text-rose-800"
                                : "bg-amber-50 text-amber-800"
                          }`}
                        >
                          {c.forensic.badge} ({c.forensic.score})
                        </span>
                      </td>

                      <td
                        className="py-3 text-right"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => {
                              setChallengerSym(c.symbol);
                              runHeadToHead(c.symbol);
                              window.scrollTo({ top: 0, behavior: "smooth" });
                            }}
                            className="rounded-lg border border-[#d6ded3] bg-white px-2.5 py-1 text-[11px] font-medium text-[#233f32] hover:bg-[#eef3ec]"
                          >
                            Test Switch
                          </button>
                          <button
                            type="button"
                            onClick={() => toggleWatchlist(c.symbol)}
                            className="rounded-lg p-1.5 text-[#66746b] hover:bg-[#eef3ec] hover:text-[#233f32]"
                            title={isWatched ? "Remove from Watchlist" : "Add to Watchlist"}
                          >
                            {isWatched ? (
                              <BookmarkCheck size={15} className="text-emerald-700" />
                            ) : (
                              <Bookmark size={15} />
                            )}
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

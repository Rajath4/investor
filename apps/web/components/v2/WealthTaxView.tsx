"use client";
import { useState, type ChangeEvent, type FormEvent } from "react";
import {
  Clock,
  Download,
  Plus,
  Scissors,
  TrendingUp,
  UploadCloud,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { OverviewPayload } from "../../lib/v2-types";
import { formatINR, formatPct, v2Request } from "../../lib/v2-api";

export function WealthTaxView({
  overview,
  onInspectSymbol,
  onRefresh,
}: {
  overview: OverviewPayload;
  onInspectSymbol: (symbol: string) => void;
  onRefresh: () => Promise<void>;
}) {
  const tax = overview.tax_summary || {};
  const realized = tax.realized || {};
  const perf = overview.performance || {};
  const exemptionTotal = Number(
    overview.settings.ltcg_exemption_inr || 125000,
  );
  const exemptionUsed = Number(realized.exemption_used || 0);
  const exemptionPct =
    exemptionTotal > 0 ? Math.min(100, (exemptionUsed / exemptionTotal) * 100) : 0;

  // Groww CSV Import State
  const [csvText, setCsvText] = useState("");
  const [preview, setPreview] = useState<any | null>(null);
  const [csvMsg, setCsvMsg] = useState("");
  const [csvBusy, setCsvBusy] = useState(false);

  // Manual Cash / Trade Adjustment State
  const [txOpen, setTxOpen] = useState(false);
  const [txBusy, setTxBusy] = useState(false);
  const [txMsg, setTxMsg] = useState("");

  const onCsvFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setCsvText(await f.text());
    setPreview(null);
    setCsvMsg("");
  };

  const previewCsv = async () => {
    setCsvBusy(true);
    setCsvMsg("");
    try {
      const res = await v2Request("api/import/groww-csv", {
        method: "POST",
        body: { csv_text: csvText, dry_run: true, auto_fund_opening: true },
      });
      setPreview(res);
    } catch (e: any) {
      setCsvMsg(e.message || "CSV preview failed");
    } finally {
      setCsvBusy(false);
    }
  };

  const commitCsv = async () => {
    setCsvBusy(true);
    setCsvMsg("");
    try {
      const res = await v2Request<any>("api/import/groww-csv", {
        method: "POST",
        body: { csv_text: csvText, dry_run: false, auto_fund_opening: true },
      });
      setCsvMsg(
        `Imported ${res.committed} trade(s) and ${res.instruments_added} new security(ies).`,
      );
      setPreview(null);
      setCsvText("");
      await onRefresh();
    } catch (e: any) {
      setCsvMsg(e.message || "CSV import failed");
    } finally {
      setCsvBusy(false);
    }
  };

  const submitManualTx = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const type = String(f.get("type"));
    const rawSym = String(f.get("symbol") || "").trim().toUpperCase();
    const canon = rawSym ? (rawSym.includes(":") ? rawSym : `NSE:${rawSym}`) : "";
    setTxBusy(true);
    setTxMsg("");
    try {
      if (canon && (type === "buy" || type === "sell")) {
        await v2Request("watchlist", {
          method: "POST",
          body: { symbol: canon, action: "add" },
        });
      }
      await v2Request("api/transactions", {
        method: "POST",
        body: {
          reference: `manual:${crypto.randomUUID()}`,
          type,
          timestamp: new Date(String(f.get("timestamp"))).toISOString(),
          symbol: canon,
          amount: Number(f.get("amount") || 0),
          quantity: Number(f.get("quantity") || 0),
          price: Number(f.get("price") || 0),
          fee: Number(f.get("fee") || 0),
          ratio: 1,
        },
      });
      setTxMsg("Transaction recorded cleanly.");
      setTxOpen(false);
      await onRefresh();
    } catch (err: any) {
      setTxMsg(err.message || "Could not record transaction");
    } finally {
      setTxBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* WEALTH COMPOUNDING & BENCHMARK SCOREBOARD */}
      <section className="rounded-2xl border border-[#d9e1d6] bg-white p-5 shadow-2xs">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <TrendingUp size={18} className="text-[#2d6a4f]" />
            <div>
              <h2 className="text-[17px] font-semibold text-[#1b2e24]">
                Wealth Compounding & Benchmark Truth
              </h2>
              <p className="text-xs text-[#69766d]">
                Flow-adjusted returns accounting for deposits, withdrawals, fees, and dividends.
              </p>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 tabular-nums">
          <div className="rounded-xl bg-[#f6f8f4] p-3.5">
            <div className="text-xs text-[#6d7a71]">XIRR (Money-Weighted)</div>
            <div className="mt-1 text-lg font-semibold text-[#1a2d23]">
              {formatPct(perf.xirr, true)}
            </div>
          </div>
          <div className="rounded-xl bg-[#f6f8f4] p-3.5">
            <div className="text-xs text-[#6d7a71]">TWRR (Time-Weighted)</div>
            <div className="mt-1 text-lg font-semibold text-[#1a2d23]">
              {formatPct(perf.twrr, true)}
            </div>
          </div>
          <div className="rounded-xl bg-[#f6f8f4] p-3.5">
            <div className="text-xs text-[#6d7a71]">Net Invested Capital</div>
            <div className="mt-1 text-lg font-semibold text-[#1a2d23]">
              {formatINR(overview.portfolio.net_contributions)}
            </div>
          </div>
          <div className="rounded-xl bg-[#f6f8f4] p-3.5">
            <div className="text-xs text-[#6d7a71]">Realized P&L + Dividends</div>
            <div className="mt-1 text-lg font-semibold text-emerald-800">
              {formatINR(
                (overview.portfolio.realized_pnl || 0) +
                  (overview.portfolio.dividends || 0),
              )}
            </div>
          </div>
        </div>

        {perf.curve?.length > 1 && (
          <div className="mt-5 h-[220px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={perf.curve}>
                <CartesianGrid vertical={false} stroke="#edf0ea" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} minTickGap={50} />
                <YAxis domain={["auto", "auto"]} tick={{ fontSize: 11 }} width={58} />
                <Tooltip />
                <Area
                  dataKey="growth_index"
                  name="Portfolio Growth Index"
                  stroke="#2d6a4f"
                  fill="#d8ece1"
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}

        {perf.benchmarks?.length > 0 && (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-xs tabular-nums">
              <thead>
                <tr className="border-b border-[#e8ece5] text-[#6d7a71]">
                  <th className="pb-2">Benchmark</th>
                  <th className="pb-2">Your Portfolio</th>
                  <th className="pb-2">Index Total Return</th>
                  <th className="pb-2">Net Alpha</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#f1f4ee]">
                {perf.benchmarks.map((b: any) => (
                  <tr key={b.symbol}>
                    <td className="py-2 font-semibold text-[#1e3127]">{b.symbol}</td>
                    <td className="py-2">{formatPct(b.portfolio_return, true)}</td>
                    <td className="py-2">{formatPct(b.benchmark_return, true)}</td>
                    <td
                      className={`py-2 font-semibold ${
                        (b.relative_return || 0) >= 0
                          ? "text-emerald-800"
                          : "text-rose-700"
                      }`}
                    >
                      {b.status === "available"
                        ? formatPct(b.relative_return, true)
                        : b.reason}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* INDIAN CAPITAL GAINS TAX, ₹1.25L EXEMPTION & 60-DAY LTCG CLIFF */}
      <section className="rounded-2xl border border-[#d9e1d6] bg-white p-5 shadow-2xs">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-[17px] font-semibold text-[#1b2e24]">
              Indian Equity Tax & LTCG Cliff Guard · FY {tax.financial_year}
            </h2>
            <p className="text-xs text-[#69766d]">
              Exact FIFO lot accounting with STCL/LTCL set-offs and ₹1.25L annual LTCG tax-free exemption.
            </p>
          </div>
          <a
            href="/api/tax-summary/export"
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#d4ddd1] bg-[#f5f8f2] px-3.5 py-2 text-xs font-semibold text-[#233f32] hover:bg-[#e8efe4]"
          >
            <Download size={14} /> Download CA Tax CSV
          </a>
        </div>

        <div className="mb-5 grid grid-cols-1 gap-3 sm:grid-cols-3 tabular-nums">
          <div className="rounded-xl bg-[#f6f8f4] p-3.5">
            <div className="text-xs text-[#6d7a71]">Estimated FY Realized Tax</div>
            <div className="mt-1 text-lg font-semibold text-[#1a2d23]">
              {formatINR(realized.estimated_tax)}
            </div>
          </div>

          <div className="rounded-xl bg-[#f6f8f4] p-3.5">
            <div className="text-xs text-[#6d7a71]">Taxable STCG / LTCG</div>
            <div className="mt-1 text-sm font-semibold text-[#1a2d23]">
              {formatINR(realized.short_term_net_taxable)} /{" "}
              {formatINR(realized.long_term_net_taxable)}
            </div>
          </div>

          <div className="rounded-xl bg-[#f6f8f4] p-3.5">
            <div className="mb-1 flex justify-between text-xs text-[#6d7a71]">
              <span>₹1.25L Tax-Free LTCG Used</span>
              <span>{exemptionPct.toFixed(0)}%</span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-[#e2e7df]">
              <div
                className="h-full rounded-full bg-[#2d6a4f]"
                style={{ width: `${exemptionPct}%` }}
              />
            </div>
            <div className="mt-1 text-[11px] text-[#55645b]">
              {formatINR(exemptionUsed)} of {formatINR(exemptionTotal)} used
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div className="rounded-xl border border-[#e3e8e0] p-4">
            <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-[#233f32]">
              <Clock size={14} className="text-amber-700" /> Lots Approaching LTCG (Next 60 Days)
            </div>
            {(tax.upcoming_ltcg || []).length === 0 ? (
              <p className="text-xs text-[#6f7c73]">
                No profitable STCG lots within 60 days of the 12-month LTCG milestone.
              </p>
            ) : (
              <ul className="space-y-2 text-xs tabular-nums">
                {(tax.upcoming_ltcg || []).slice(0, 6).map((u: any, i: number) => (
                  <li
                    key={i}
                    onClick={() => onInspectSymbol(u.symbol)}
                    className="flex cursor-pointer items-center justify-between rounded-lg bg-[#fafbf8] px-3 py-2 hover:bg-[#eff4ed]"
                  >
                    <span>
                      <strong>{u.symbol.split(":").pop()}</strong> · {u.quantity} sh ·{" "}
                      <span className="text-amber-800">{u.days_to_ltcg}d left</span>
                    </span>
                    <span className="font-semibold text-emerald-800">
                      Saves {formatINR(u.tax_savings_if_wait)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="rounded-xl border border-[#e3e8e0] p-4">
            <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-[#233f32]">
              <Scissors size={14} className="text-rose-700" /> Opportunistic Loss-Harvest Lots
            </div>
            {(tax.harvest_candidates || []).length === 0 ? (
              <p className="text-xs text-[#6f7c73]">
                No unrealized loss lots currently open.
              </p>
            ) : (
              <ul className="space-y-2 text-xs tabular-nums">
                {(tax.harvest_candidates || []).slice(0, 6).map((h: any, i: number) => (
                  <li
                    key={i}
                    onClick={() => onInspectSymbol(h.symbol)}
                    className="flex cursor-pointer items-center justify-between rounded-lg bg-[#fafbf8] px-3 py-2 hover:bg-[#eff4ed]"
                  >
                    <span>
                      <strong>{h.symbol.split(":").pop()}</strong> ({h.term.toUpperCase()})
                    </span>
                    <span className="font-medium text-rose-700">
                      {formatINR(h.unrealized_gain)} (Shield{" "}
                      {formatINR(h.tax_shield_estimate)})
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </section>

      {/* OPTIONAL PORTFOLIO TOOLS: GROWW TRADEBOOK CSV & MANUAL ENTRY */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <section className="rounded-2xl border border-[#d9e1d6] bg-white p-5">
          <div className="mb-2 flex items-center gap-2">
            <UploadCloud size={16} className="text-[#3e6451]" />
            <h3 className="text-sm font-semibold text-[#1b2e24]">
              Import Groww Tradebook CSV (Exact Tax Dates)
            </h3>
          </div>
          <p className="mb-3 text-xs text-[#69766d]">
            Optional 1-time upgrade: drop your Groww Tradebook or Holdings CSV so every historical purchase lot has its exact buy date for LTCG calculations.
          </p>
          <input
            type="file"
            accept=".csv,text/csv"
            onChange={onCsvFile}
            className="mb-3 block text-xs text-[#54635a]"
          />
          <div className="flex gap-2">
            <button
              type="button"
              disabled={csvBusy || !csvText.trim()}
              onClick={previewCsv}
              className="rounded-xl border border-[#d4ddd1] bg-[#f6f8f4] px-3 py-1.5 text-xs font-medium text-[#233f32]"
            >
              Preview CSV
            </button>
            {preview && (
              <button
                type="button"
                disabled={csvBusy}
                onClick={commitCsv}
                className="rounded-xl bg-[#233f32] px-3.5 py-1.5 text-xs font-semibold text-white"
              >
                Import {preview.counts?.trades || 0} Trade(s)
              </button>
            )}
          </div>
          {csvMsg && <p className="mt-2 text-xs text-emerald-800">{csvMsg}</p>}
        </section>

        <section className="rounded-2xl border border-[#d9e1d6] bg-white p-5">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#1b2e24]">
              Manual Cash or Trade Entry
            </h3>
            <button
              type="button"
              onClick={() => setTxOpen((v) => !v)}
              className="inline-flex items-center gap-1 rounded-xl border border-[#d4ddd1] bg-[#f6f8f4] px-3 py-1.5 text-xs font-medium text-[#233f32]"
            >
              <Plus size={13} /> {txOpen ? "Close" : "Add Entry"}
            </button>
          </div>
          <p className="text-xs text-[#69766d]">
            Normally 1-click Groww Sync handles everything automatically. Use manual entry only if tracking off-Groww cash or offline trades.
          </p>

          {txOpen && (
            <form onSubmit={submitManualTx} className="mt-3 grid grid-cols-2 gap-2.5 text-xs">
              <label>
                Type
                <select
                  name="type"
                  className="mt-1 w-full rounded-lg border border-[#d5ddd2] px-2.5 py-1.5"
                >
                  <option value="contribution">Add Cash Capital</option>
                  <option value="withdrawal">Withdraw Cash</option>
                  <option value="buy">Executed Buy</option>
                  <option value="sell">Executed Sell</option>
                  <option value="dividend">Dividend Received</option>
                </select>
              </label>
              <label>
                Date
                <input
                  name="timestamp"
                  type="datetime-local"
                  defaultValue={new Date(
                    Date.now() - new Date().getTimezoneOffset() * 60000,
                  )
                    .toISOString()
                    .slice(0, 16)}
                  required
                  className="mt-1 w-full rounded-lg border border-[#d5ddd2] px-2.5 py-1.5"
                />
              </label>
              <label>
                Cash Amount (₹)
                <input
                  name="amount"
                  type="number"
                  min="0"
                  step="any"
                  defaultValue="0"
                  className="mt-1 w-full rounded-lg border border-[#d5ddd2] px-2.5 py-1.5"
                />
              </label>
              <label>
                Symbol (for buy/sell)
                <input
                  name="symbol"
                  placeholder="e.g. TRENT"
                  className="mt-1 w-full rounded-lg border border-[#d5ddd2] px-2.5 py-1.5"
                />
              </label>
              <label>
                Quantity
                <input
                  name="quantity"
                  type="number"
                  min="0"
                  step="any"
                  defaultValue="0"
                  className="mt-1 w-full rounded-lg border border-[#d5ddd2] px-2.5 py-1.5"
                />
              </label>
              <label>
                Price (₹)
                <input
                  name="price"
                  type="number"
                  min="0"
                  step="any"
                  defaultValue="0"
                  className="mt-1 w-full rounded-lg border border-[#d5ddd2] px-2.5 py-1.5"
                />
              </label>
              <button
                type="submit"
                disabled={txBusy}
                className="col-span-2 mt-1 rounded-xl bg-[#233f32] py-2 text-xs font-semibold text-white"
              >
                {txBusy ? "Saving..." : "Save Transaction"}
              </button>
            </form>
          )}
          {txMsg && <p className="mt-2 text-xs text-emerald-800">{txMsg}</p>}
        </section>
      </div>
    </div>
  );
}

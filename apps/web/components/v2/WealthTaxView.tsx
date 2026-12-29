"use client";
import { useState, type ChangeEvent, type FormEvent } from "react";
import {
  Clock,
  Download,
  Plus,
  Scissors,
  UploadCloud,
} from "lucide-react";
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
  const exemptionTotal = Number(overview.settings.ltcg_exemption_inr || 125000);
  const exemptionUsed = Number(realized.exemption_used || 0);
  const exemptionPct =
    exemptionTotal > 0 ? Math.min(100, (exemptionUsed / exemptionTotal) * 100) : 0;

  const availableBenchmarks = (perf.benchmarks || []).filter(
    (b: any) => b.status === "available",
  );
  const upcomingLtcg = tax.upcoming_ltcg || [];
  const harvestLots = tax.harvest_candidates || [];

  // Groww CSV Import State
  const [csvText, setCsvText] = useState("");
  const [csvFileName, setCsvFileName] = useState("");
  const [preview, setPreview] = useState<any | null>(null);
  const [csvMsg, setCsvMsg] = useState("");
  const [csvMsgTone, setCsvMsgTone] = useState<"ok" | "error">("ok");
  const [csvBusy, setCsvBusy] = useState(false);

  // Manual Entry State
  const [txOpen, setTxOpen] = useState(false);
  const [txType, setTxType] = useState<
    "contribution" | "withdrawal" | "buy" | "sell" | "dividend"
  >("contribution");
  const [txBusy, setTxBusy] = useState(false);
  const [txMsg, setTxMsg] = useState("");
  const [txMsgTone, setTxMsgTone] = useState<"ok" | "error">("ok");

  const stcgHoldings = (overview.portfolio.holdings || []).filter(
    (h) =>
      (h.ltcg?.nearest_days_to_ltcg != null &&
        h.ltcg.nearest_days_to_ltcg > 0) ||
      (h.ltcg?.ltcg_share != null && h.ltcg.ltcg_share < 1),
  );

  const onCsvFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setCsvFileName(f.name);
    setCsvText(await f.text());
    setPreview(null);
    setCsvMsg("");
  };

  const previewCsv = async () => {
    setCsvBusy(true);
    setCsvMsg("");
    setCsvMsgTone("ok");
    try {
      const res = await v2Request("api/import/groww-csv", {
        method: "POST",
        body: { csv_text: csvText, dry_run: true, auto_fund_opening: true },
      });
      setPreview(res);
    } catch (e: any) {
      setCsvMsgTone("error");
      setCsvMsg(e.message || "CSV preview failed");
    } finally {
      setCsvBusy(false);
    }
  };

  const commitCsv = async () => {
    setCsvBusy(true);
    setCsvMsg("");
    setCsvMsgTone("ok");
    try {
      const res = await v2Request<any>("api/import/groww-csv", {
        method: "POST",
        body: { csv_text: csvText, dry_run: false, auto_fund_opening: true },
      });
      setCsvMsgTone("ok");
      setCsvMsg(
        `Imported ${res.committed} trade(s) and ${res.instruments_added} new security(ies).`,
      );
      setPreview(null);
      setCsvText("");
      setCsvFileName("");
      await onRefresh();
    } catch (e: any) {
      setCsvMsgTone("error");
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
    setTxMsgTone("ok");
    try {
      if (canon && (type === "buy" || type === "sell")) {
        try {
          await v2Request("watchlist", {
            method: "POST",
            body: { symbol: canon, action: "add" },
          });
        } catch {
          // Optional watchlist sync must never block manual transaction recording
        }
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
      setTxMsgTone("ok");
      setTxMsg("Transaction recorded.");
      setTxOpen(false);
      await onRefresh();
    } catch (err: any) {
      setTxMsgTone("error");
      setTxMsg(err.message || "Could not record transaction");
    } finally {
      setTxBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* INDIAN EQUITY TAX SUMMARY */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              Capital Gains Tax · FY {tax.financial_year}
            </h2>
            <p className="text-xs text-slate-500">
              Exact FIFO lot accounting with STCL/LTCL set-offs and ₹1.25L annual LTCG exemption.
            </p>
          </div>
          <a
            href="/api/tax-summary/export"
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-2 text-xs font-bold text-slate-800 hover:bg-slate-50"
          >
            <Download size={14} /> Download CA CSV
          </a>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 tabular-nums">
          <div className="rounded-xl border border-slate-100 bg-slate-50 p-4">
            <div className="text-xs font-semibold text-slate-500">
              Estimated FY Realized Tax
            </div>
            <div className="mt-1 text-xl font-extrabold text-slate-900">
              {formatINR(realized.estimated_tax)}
            </div>
          </div>

          <div className="rounded-xl border border-slate-100 bg-slate-50 p-4">
            <div className="text-xs font-semibold text-slate-500">
              Taxable STCG / LTCG
            </div>
            <div className="mt-1 text-base font-bold text-slate-900">
              {formatINR(realized.short_term_net_taxable)} /{" "}
              {formatINR(realized.long_term_net_taxable)}
            </div>
          </div>

          <div className="rounded-xl border border-slate-100 bg-slate-50 p-4">
            <div className="mb-1.5 flex justify-between text-xs font-semibold text-slate-500">
              <span>₹1.25L LTCG Exemption Used</span>
              <span>{exemptionPct.toFixed(0)}%</span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-slate-200">
              <div
                className="h-full rounded-full bg-emerald-600"
                style={{ width: `${exemptionPct}%` }}
              />
            </div>
            <div className="mt-1 text-[11px] text-slate-600">
              {formatINR(exemptionUsed)} of {formatINR(exemptionTotal)}
            </div>
          </div>
        </div>

        <div
          className={`mt-5 grid grid-cols-1 gap-4 ${
            harvestLots.length > 0 ? "md:grid-cols-2" : ""
          }`}
        >
          <div className="rounded-xl border border-slate-200 p-4">
            <div className="mb-2.5 flex items-center gap-1.5 text-xs font-bold text-slate-800">
              <Clock size={14} className="text-amber-600" />
              LTCG Holding-Period Countdown
            </div>
            {upcomingLtcg.length > 0 ? (
              <ul className="space-y-2 text-xs tabular-nums">
                {upcomingLtcg.slice(0, 6).map((u: any, i: number) => (
                  <li
                    key={i}
                    onClick={() => onInspectSymbol(u.symbol)}
                    className="flex cursor-pointer items-center justify-between rounded-lg bg-slate-50 px-3 py-2 hover:bg-slate-100"
                  >
                    <span>
                      <strong>{u.symbol.split(":").pop()}</strong> · {u.quantity} sh ·{" "}
                      <span className="font-semibold text-amber-700">
                        {u.days_to_ltcg}d left
                      </span>
                    </span>
                    <span className="font-bold text-emerald-700">
                      Saves {formatINR(u.tax_savings_if_wait)}
                    </span>
                  </li>
                ))}
              </ul>
            ) : stcgHoldings.length > 0 ? (
              <ul className="space-y-2 text-xs tabular-nums">
                {stcgHoldings.map((h) => (
                  <li
                    key={h.symbol}
                    onClick={() => onInspectSymbol(h.symbol)}
                    className="flex cursor-pointer items-center justify-between rounded-lg bg-slate-50 px-3 py-2 hover:bg-slate-100"
                  >
                    <span>
                      <strong>{h.trading_symbol}</strong> · {h.ltcg.badge}
                      {h.ltcg.nearest_days_to_ltcg != null &&
                      h.ltcg.nearest_days_to_ltcg > 0 ? (
                        <span className="ml-1.5 font-semibold text-amber-700">
                          {h.ltcg.nearest_days_to_ltcg}d to LTCG
                        </span>
                      ) : null}
                    </span>
                    <span className="font-semibold text-slate-600">
                      {h.ltcg.tax_savings_if_wait_inr > 0
                        ? `Saves ${formatINR(h.ltcg.tax_savings_if_wait_inr)}`
                        : `${Math.round((h.ltcg.ltcg_share || 0) * 100)}% LTCG`}
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="rounded-lg bg-slate-50 px-3 py-2.5 text-xs text-slate-600">
                All profitable lots are already LTCG-qualified (or no active holdings yet).
              </p>
            )}
          </div>

          {harvestLots.length > 0 && (
            <div className="rounded-xl border border-slate-200 p-4">
              <div className="mb-2.5 flex items-center gap-1.5 text-xs font-bold text-slate-800">
                <Scissors size={14} className="text-rose-600" />
                Unrealized Loss Lots (Tax Harvest)
              </div>
              <ul className="space-y-2 text-xs tabular-nums">
                {harvestLots.slice(0, 6).map((h: any, i: number) => (
                  <li
                    key={i}
                    onClick={() => onInspectSymbol(h.symbol)}
                    className="flex cursor-pointer items-center justify-between rounded-lg bg-slate-50 px-3 py-2 hover:bg-slate-100"
                  >
                    <span>
                      <strong>{h.symbol.split(":").pop()}</strong> ({h.term.toUpperCase()})
                    </span>
                    <span className="font-semibold text-rose-600">
                      {formatINR(h.unrealized_gain)} (Shield{" "}
                      {formatINR(h.tax_shield_estimate)})
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </section>

      {/* BENCHMARKS: ONLY SHOWN WHEN MATCHING VALUATION HISTORY EXISTS */}
      {availableBenchmarks.length > 0 && (
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-xs">
          <h2 className="mb-3 text-base font-bold text-slate-900">
            Performance vs Market Benchmarks
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs tabular-nums">
              <thead>
                <tr className="border-b border-slate-200 text-slate-400">
                  <th className="pb-2">Benchmark</th>
                  <th className="pb-2">Your Portfolio</th>
                  <th className="pb-2">Index Total Return</th>
                  <th className="pb-2">Difference</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {availableBenchmarks.map((b: any) => (
                  <tr key={b.symbol}>
                    <td className="py-2.5 font-bold text-slate-900">{b.symbol}</td>
                    <td className="py-2.5">{formatPct(b.portfolio_return, true)}</td>
                    <td className="py-2.5">{formatPct(b.benchmark_return, true)}</td>
                    <td
                      className={`py-2.5 font-bold ${
                        (b.relative_return || 0) >= 0
                          ? "text-emerald-700"
                          : "text-rose-600"
                      }`}
                    >
                      {formatPct(b.relative_return, true)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* GROWW TRADEBOOK CSV & MANUAL ENTRY */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="mb-2 flex items-center gap-2">
            <UploadCloud size={16} className="text-emerald-600" />
            <h3 className="text-sm font-bold text-slate-900">
              Import Groww Tradebook CSV
            </h3>
          </div>
          <p className="mb-3 text-xs text-slate-500">
            Upload your Groww Tradebook or Holdings CSV so every lot has its exact historical purchase date for accurate LTCG/STCG taxes.
          </p>
          <div className="mb-3 flex flex-wrap items-center gap-2.5">
            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-50">
              <UploadCloud size={14} className="text-emerald-600" />
              <span>{csvFileName ? "Change CSV File" : "Choose CSV File"}</span>
              <input
                type="file"
                accept=".csv,text/csv"
                onChange={onCsvFile}
                className="hidden"
              />
            </label>
            <span className="max-w-[220px] truncate text-xs text-slate-500">
              {csvFileName || "No file selected"}
            </span>
          </div>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={csvBusy || !csvText.trim()}
              onClick={previewCsv}
              className="rounded-xl border border-slate-300 bg-slate-50 px-3.5 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-100"
            >
              Preview CSV
            </button>
            {preview && (
              <button
                type="button"
                disabled={csvBusy}
                onClick={commitCsv}
                className="rounded-xl bg-emerald-600 px-3.5 py-1.5 text-xs font-bold text-white hover:bg-emerald-700"
              >
                Import {preview.counts?.trades || 0} Trade(s)
              </button>
            )}
          </div>
          {preview && (
            <div className="mt-3 rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs tabular-nums">
              <div className="grid grid-cols-3 gap-2 text-center">
                <div className="rounded-lg bg-white p-2 border border-slate-100">
                  <div className="text-[10px] font-semibold uppercase text-slate-400">Trades</div>
                  <div className="text-sm font-bold text-slate-900">
                    {preview.counts?.trades ?? 0}
                  </div>
                </div>
                <div className="rounded-lg bg-white p-2 border border-slate-100">
                  <div className="text-[10px] font-semibold uppercase text-slate-400">Skipped</div>
                  <div className="text-sm font-bold text-slate-600">
                    {preview.counts?.duplicates_skipped ?? preview.counts?.skipped ?? 0}
                  </div>
                </div>
                <div className="rounded-lg bg-white p-2 border border-slate-100">
                  <div className="text-[10px] font-semibold uppercase text-slate-400">New Stocks</div>
                  <div className="text-sm font-bold text-emerald-700">
                    {preview.counts?.instruments ?? preview.instruments_added ?? 0}
                  </div>
                </div>
              </div>
              {Array.isArray(preview.warnings) && preview.warnings.length > 0 && (
                <ul className="mt-2 space-y-0.5 text-[11px] text-amber-800">
                  {preview.warnings.slice(0, 4).map((w: string, wi: number) => (
                    <li key={wi}>• {w}</li>
                  ))}
                </ul>
              )}
            </div>
          )}
          {csvMsg && (
            <p
              className={`mt-2 text-xs font-medium ${
                csvMsgTone === "error" ? "text-rose-700" : "text-emerald-700"
              }`}
            >
              {csvMsg}
            </p>
          )}
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
          <div className="mb-2 flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900">
              Manual Cash or Trade Entry
            </h3>
            <button
              type="button"
              onClick={() => setTxOpen((v) => !v)}
              className="inline-flex items-center gap-1 rounded-xl border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs font-semibold text-slate-800 hover:bg-slate-100"
            >
              <Plus size={13} /> {txOpen ? "Close" : "Add Entry"}
            </button>
          </div>
          <p className="text-xs text-slate-500">
            Use only for off-Groww cash or historical trades not already pulled by Sync Groww.
          </p>

          {txOpen && (
            <form onSubmit={submitManualTx} className="mt-3 grid grid-cols-2 gap-2.5 text-xs">
              <label className="font-medium text-slate-600">
                Type
                <select
                  name="type"
                  value={txType}
                  onChange={(e) =>
                    setTxType(
                      e.target.value as
                        | "contribution"
                        | "withdrawal"
                        | "buy"
                        | "sell"
                        | "dividend",
                    )
                  }
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-slate-900"
                >
                  <option value="contribution">Add Cash</option>
                  <option value="withdrawal">Withdraw Cash</option>
                  <option value="buy">Buy</option>
                  <option value="sell">Sell</option>
                  <option value="dividend">Dividend</option>
                </select>
              </label>
              <label className="font-medium text-slate-600">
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
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-slate-900"
                />
              </label>

              {(txType === "contribution" ||
                txType === "withdrawal" ||
                txType === "dividend") && (
                <label
                  className={`font-medium text-slate-600 ${
                    txType === "dividend" ? "" : "col-span-2"
                  }`}
                >
                  Cash Amount (₹)
                  <input
                    name="amount"
                    type="number"
                    min="1"
                    step="any"
                    placeholder="e.g. 50000"
                    required
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-slate-900 tabular-nums"
                  />
                </label>
              )}

              {(txType === "buy" || txType === "sell" || txType === "dividend") && (
                <label
                  className={`font-medium text-slate-600 ${
                    txType === "buy" || txType === "sell" ? "col-span-2" : ""
                  }`}
                >
                  Symbol
                  <input
                    name="symbol"
                    placeholder="e.g. TRENT"
                    required
                    className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-slate-900"
                  />
                </label>
              )}

              {(txType === "buy" || txType === "sell") && (
                <>
                  <label className="font-medium text-slate-600">
                    Quantity
                    <input
                      name="quantity"
                      type="number"
                      min="0.0001"
                      step="any"
                      placeholder="e.g. 10"
                      required
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-slate-900 tabular-nums"
                    />
                  </label>
                  <label className="font-medium text-slate-600">
                    Price (₹)
                    <input
                      name="price"
                      type="number"
                      min="0.0001"
                      step="any"
                      placeholder="e.g. 1250"
                      required
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-slate-900 tabular-nums"
                    />
                  </label>
                  <label className="col-span-2 font-medium text-slate-600">
                    Brokerage / Fee (₹)
                    <input
                      name="fee"
                      type="number"
                      min="0"
                      step="any"
                      defaultValue="0"
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-slate-900 tabular-nums"
                    />
                  </label>
                </>
              )}

              <button
                type="submit"
                disabled={txBusy}
                className="col-span-2 mt-1 rounded-xl bg-slate-900 py-2 text-xs font-bold text-white hover:bg-slate-800"
              >
                {txBusy ? "Saving..." : "Save Entry"}
              </button>
            </form>
          )}
          {txMsg && (
            <p
              className={`mt-2 text-xs font-medium ${
                txMsgTone === "error" ? "text-rose-700" : "text-emerald-700"
              }`}
            >
              {txMsg}
            </p>
          )}
        </section>
      </div>
    </div>
  );
}

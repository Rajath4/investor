"use client";
import { useState, type ChangeEvent } from "react";
import { Download, KeyRound, UploadCloud, Clock, Scissors } from "lucide-react";
import { api, type TraceTarget } from "../../lib/api";
import { money, percent } from "../../app/types";
import { InspectableValue } from "../inspect/InspectableValue";

export function GrowwTokenPanel({
  tokenInfo,
  onUpdated,
}: {
  tokenInfo?: {
    configured: boolean;
    expires_at: string | null;
    expired: boolean;
    remaining_minutes: number | null;
    storage?: string;
  };
  onUpdated: () => void;
}) {
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");

  const save = async () => {
    setBusy(true);
    setMsg("");
    try {
      const res = await api("broker/token", { token, persist: true });
      setToken("");
      setMsg(
        `Saved (${res.storage}). Expires ${res.expires_at ? new Date(res.expires_at).toLocaleString("en-IN") : "next morning"}. No API restart needed.`,
      );
      onUpdated();
    } catch (e: any) {
      setMsg(e.message || "Failed to update token");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-xl border border-[#e4e8e1] bg-white p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <KeyRound size={16} className="text-[#4e7964]" />
          <h3 className="text-[15px] font-medium text-[#24372e]">
            Groww daily connection
          </h3>
        </div>
        <span
          className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${
            tokenInfo?.configured && !tokenInfo?.expired
              ? "bg-[#e8f1eb] text-[#2d5a42]"
              : "bg-amber-50 text-amber-800"
          }`}
        >
          {tokenInfo?.configured
            ? tokenInfo.expired
              ? "Token expired"
              : `Active · ${tokenInfo.remaining_minutes ?? "—"}m left`
            : "Not connected"}
        </span>
      </div>
      <p className="mb-3 text-xs text-[#7b857e]">
        Paste today&apos;s Groww access token to hot-reload without restarting the server. Stored locally with restricted permissions ({tokenInfo?.storage || "env_0600"}).
      </p>
      <div className="flex flex-wrap gap-2">
        <input
          type="password"
          value={token}
          onChange={(e) => setToken(e.target.value)}
          placeholder="Paste GROWW_ACCESS_TOKEN"
          className="min-w-[240px] flex-1 rounded-lg border border-[#d9e0d7] px-3 py-2 text-sm text-[#24372e]"
        />
        <button
          type="button"
          disabled={busy || !token.trim()}
          onClick={save}
          className="rounded-lg bg-[#233f32] px-4 py-2 text-xs font-medium text-white"
        >
          {busy ? "Saving..." : "Save & hot-reload"}
        </button>
      </div>
      {msg && <p className="mt-2 text-xs text-[#4e7964]">{msg}</p>}
    </div>
  );
}

export function GrowwCsvImporter({ onImported }: { onImported: () => void }) {
  const [csvText, setCsvText] = useState("");
  const [autoFund, setAutoFund] = useState(true);
  const [preview, setPreview] = useState<any | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");

  const onFile = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setCsvText(await file.text());
    setPreview(null);
    setMsg("");
  };

  const runPreview = async () => {
    setBusy(true);
    setMsg("");
    try {
      const res = await api("import/groww-csv", {
        csv_text: csvText,
        dry_run: true,
        auto_fund_opening: autoFund,
      });
      setPreview(res);
    } catch (e: any) {
      setMsg(e.message || "Preview failed");
    } finally {
      setBusy(false);
    }
  };

  const commit = async () => {
    setBusy(true);
    setMsg("");
    try {
      const res = await api("import/groww-csv", {
        csv_text: csvText,
        dry_run: false,
        auto_fund_opening: autoFund,
      });
      setMsg(
        `Imported ${res.committed} trade(s), ${res.instruments_added} new security(ies), skipped ${res.skipped_duplicates} duplicate(s).`,
      );
      setPreview(null);
      setCsvText("");
      onImported();
    } catch (e: any) {
      setMsg(e.message || "Import failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-xl border border-[#e4e8e1] bg-white p-5">
      <div className="mb-2 flex items-center gap-2">
        <UploadCloud size={16} className="text-[#4e7964]" />
        <h3 className="text-[15px] font-medium text-[#24372e]">
          Groww CSV importer (Tradebook / Holdings / Capital Gains)
        </h3>
      </div>
      <p className="mb-3 text-xs text-[#7b857e]">
        Drop a CSV exported from Groww to build accurate FIFO tax lots and historical trades. Always previews before saving.
      </p>
      <div className="mb-3 flex flex-wrap items-center gap-3">
        <input
          type="file"
          accept=".csv,text/csv"
          onChange={onFile}
          className="text-xs text-[#58645d]"
        />
        <label className="flex items-center gap-1.5 text-xs text-[#24372e]">
          <input
            type="checkbox"
            checked={autoFund}
            onChange={(e) => setAutoFund(e.target.checked)}
          />
          Auto-record opening contribution if cash is short
        </label>
      </div>
      <div className="flex gap-2">
        <button
          type="button"
          disabled={busy || !csvText.trim()}
          onClick={runPreview}
          className="rounded-lg border border-[#d9e0d7] bg-[#f6f7f4] px-3 py-1.5 text-xs font-medium text-[#24372e]"
        >
          Preview CSV
        </button>
        {preview && (
          <button
            type="button"
            disabled={busy}
            onClick={commit}
            className="rounded-lg bg-[#233f32] px-3 py-1.5 text-xs font-medium text-white"
          >
            Commit {preview.counts?.trades || 0} trade(s)
          </button>
        )}
      </div>
      {preview && (
        <div className="mt-3 rounded-lg border border-[#dce4d9] bg-[#f6f7f4] p-3 text-xs">
          <div className="mb-1 font-medium text-[#233f32]">
            Detected: <span className="uppercase">{preview.format}</span> ·{" "}
            {preview.counts?.instruments || 0} instruments ·{" "}
            {preview.counts?.trades || 0} trades
          </div>
          {preview.warnings?.length > 0 && (
            <ul className="list-disc pl-4 text-amber-800">
              {preview.warnings.slice(0, 5).map((w: string, i: number) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          )}
        </div>
      )}
      {msg && <p className="mt-2 text-xs text-[#4e7964]">{msg}</p>}
    </div>
  );
}

export function TaxCountdownPanel({
  taxSummary,
  onInspect,
}: {
  taxSummary?: Record<string, any>;
  onInspect: (target: TraceTarget) => void;
}) {
  if (!taxSummary) return null;
  const realized = taxSummary.realized || {};
  const exemptionTotal = Number(
    taxSummary.assumptions?.exemption_remaining_configured || 125000,
  );
  const exemptionUsed = Number(realized.exemption_used || 0);
  const exemptionPct = exemptionTotal > 0 ? Math.min(100, (exemptionUsed / exemptionTotal) * 100) : 0;
  const upcoming = (taxSummary.upcoming_ltcg || []) as any[];
  const harvests = (taxSummary.harvest_candidates || []) as any[];

  return (
    <div className="rounded-xl border border-[#e4e8e1] bg-white p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-[15px] font-medium text-[#24372e]">
            Tax & LTCG Lot Countdown · FY {taxSummary.financial_year}
          </h3>
          <p className="text-xs text-[#7b857e]">
            Click any tax figure to inspect exact FIFO slices, set-offs, and formula.
          </p>
        </div>
        <a
          href="/api/tax-summary/export"
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#d9e0d7] bg-[#f6f7f4] px-3 py-1.5 text-xs font-medium text-[#24372e]"
        >
          <Download size={13} /> Export CA CSV
        </a>
      </div>

      <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="rounded-lg bg-[#f6f7f4] p-3">
          <div className="text-[11px] text-[#7b857e]">Estimated FY tax</div>
          <div className="mt-1 text-lg font-medium text-[#24372e]">
            <InspectableValue
              target={{ entityType: "tax", id: String(taxSummary.financial_year).slice(0, 4), label: `Tax FY ${taxSummary.financial_year}` }}
              onInspect={onInspect}
            >
              {money(realized.estimated_tax)}
            </InspectableValue>
          </div>
        </div>
        <div className="rounded-lg bg-[#f6f7f4] p-3">
          <div className="text-[11px] text-[#7b857e]">STCG / LTCG net</div>
          <div className="mt-1 text-sm font-medium text-[#24372e]">
            {money(realized.short_term_net_taxable)} / {money(realized.long_term_net_taxable)}
          </div>
        </div>
        <div className="rounded-lg bg-[#f6f7f4] p-3">
          <div className="mb-1 flex justify-between text-[11px] text-[#7b857e]">
            <span>LTCG ₹1.25L exemption used</span>
            <span>{percent(exemptionPct / 100)}</span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-[#e4e8e1]">
            <div
              className="h-full rounded-full bg-[#4e7964]"
              style={{ width: `${exemptionPct}%` }}
            />
          </div>
          <div className="mt-1 text-[11px] text-[#58645d]">
            {money(exemptionUsed)} of {money(exemptionTotal)}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        <div className="rounded-lg border border-[#e4e8e1] p-3">
          <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-[#233f32]">
            <Clock size={13} className="text-[#4e7964]" /> Approaching LTCG (≤ 60 days)
          </div>
          {upcoming.length === 0 ? (
            <p className="text-xs text-[#7b857e]">No profitable STCG lots near the 365-day cliff.</p>
          ) : (
            <ul className="space-y-1.5 text-xs">
              {upcoming.slice(0, 6).map((u, i) => (
                <li key={i} className="flex items-center justify-between">
                  <InspectableValue
                    target={{ entityType: "holding", id: u.symbol, label: u.symbol }}
                    onInspect={onInspect}
                  >
                    <span className="font-medium text-[#24372e]">{u.symbol}</span>{" "}
                    <span className="text-[#7b857e]">({u.quantity} sh · {u.days_to_ltcg}d left)</span>
                  </InspectableValue>
                  <span className="font-medium text-[#2d5a42]">
                    Save {money(u.tax_savings_if_wait)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="rounded-lg border border-[#e4e8e1] p-3">
          <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-[#233f32]">
            <Scissors size={13} className="text-[#4e7964]" /> Tax-loss harvest candidates
          </div>
          {harvests.length === 0 ? (
            <p className="text-xs text-[#7b857e]">No open unrealized loss lots.</p>
          ) : (
            <ul className="space-y-1.5 text-xs">
              {harvests.slice(0, 6).map((h, i) => (
                <li key={i} className="flex items-center justify-between">
                  <InspectableValue
                    target={{ entityType: "holding", id: h.symbol, label: h.symbol }}
                    onInspect={onInspect}
                  >
                    <span className="font-medium text-[#24372e]">{h.symbol}</span>{" "}
                    <span className="text-[#7b857e]">({h.term})</span>
                  </InspectableValue>
                  <span className="text-rose-700">
                    {money(h.unrealized_gain)} (shield {money(h.tax_shield_estimate)})
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}

"use client";
import { useState } from "react";
import { GitCompare } from "lucide-react";
import { api } from "../../lib/api";
import { money, type Stored } from "../../app/types";

export function SnapshotDiffPanel({ decisions }: { decisions: Stored[] }) {
  const [fromId, setFromId] = useState(decisions[1]?.id || "");
  const [toId, setToId] = useState(decisions[0]?.id || "");
  const [diff, setDiff] = useState<any | null>(null);
  const [error, setError] = useState("");

  if (decisions.length < 2) return null;

  const compare = async () => {
    setError("");
    try {
      const res = await api(
        `snapshots/diff?from=${encodeURIComponent(fromId)}&to=${encodeURIComponent(toId)}`,
      );
      setDiff(res);
    } catch (e: any) {
      setError(e.message || "Could not compare snapshots");
    }
  };

  return (
    <div className="mb-4 rounded-xl border border-[#e4e8e1] bg-white p-4">
      <div className="mb-2 flex items-center gap-2 text-sm font-medium text-[#24372e]">
        <GitCompare size={15} className="text-[#4e7964]" /> Compare two past decisions (Time-Travel Diff)
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <select
          value={fromId}
          onChange={(e) => setFromId(e.target.value)}
          className="rounded-lg border border-[#d9e0d7] px-2.5 py-1.5 text-xs"
        >
          {decisions.map((d) => (
            <option key={d.id} value={d.id}>
              {d.event_time.slice(0, 16)} · {d.data.status}
            </option>
          ))}
        </select>
        <span className="text-xs text-[#7b857e]">→</span>
        <select
          value={toId}
          onChange={(e) => setToId(e.target.value)}
          className="rounded-lg border border-[#d9e0d7] px-2.5 py-1.5 text-xs"
        >
          {decisions.map((d) => (
            <option key={d.id} value={d.id}>
              {d.event_time.slice(0, 16)} · {d.data.status}
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={compare}
          className="rounded-lg bg-[#233f32] px-3 py-1.5 text-xs font-medium text-white"
        >
          Compare
        </button>
      </div>
      {error && <p className="mt-2 text-xs text-amber-800">{error}</p>}
      {diff && (
        <div className="mt-3 rounded-lg bg-[#f6f7f4] p-3 text-xs">
          <div className="flex flex-wrap gap-4">
            <span>Capital Δ: <strong>{money(diff.capital_delta)}</strong></span>
            <span>Cash Δ: <strong>{money(diff.cash_delta)}</strong></span>
            <span>Policy changed: <strong>{diff.policy_changed ? "Yes" : "No"}</strong></span>
            <span>Data changed: <strong>{diff.data_changed ? "Yes" : "No"}</strong></span>
          </div>
          {diff.holding_changes?.length > 0 && (
            <ul className="mt-2 space-y-1 border-t border-[#e4e8e1] pt-2">
              {diff.holding_changes.map((c: any) => (
                <li key={c.symbol} className="flex justify-between">
                  <span className="font-medium">{c.symbol}</span>
                  <span>
                    {c.qty_from} → {c.qty_to} ({c.qty_delta >= 0 ? "+" : ""}{c.qty_delta}) · {money(c.value_delta)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

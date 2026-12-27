"use client";
import { useEffect, useState } from "react";
import { Check, KeyRound, Settings, Sliders, Sparkles, X } from "lucide-react";
import type { HorizonWindow, OverviewPayload, ThinkingLevel } from "../../lib/v2-types";
import { v2Request } from "../../lib/v2-api";
import {
  GeminiModelOptGroups,
  THINKING_LEVEL_OPTIONS,
} from "./GeminiModelOptions";

const HORIZON_OPTIONS: { id: HorizonWindow; label: string; taxHint: string }[] = [
  { id: "3M", label: "3 Months", taxHint: "STCG exit tax" },
  { id: "6M", label: "6 Months", taxHint: "STCG exit tax" },
  { id: "1Y", label: "1 Year", taxHint: "LTCG at 1Y+" },
  { id: "3Y", label: "3 Years", taxHint: "LTCG exit tax" },
];

export function SettingsModal({
  open,
  overview,
  onClose,
  onSaved,
}: {
  open: boolean;
  overview: OverviewPayload;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const s = overview.settings;
  const creds = overview.credentials;

  const [tab, setTab] = useState<"connections" | "schedule" | "strategy">(
    "connections",
  );
  const [cadence, setCadence] = useState(s.schedule_cadence);
  const [autoRunOnOpen, setAutoRunOnOpen] = useState(s.auto_run_due_on_open);
  const [autoSyncBeforeReview, setAutoSyncBeforeReview] = useState(
    s.auto_sync_before_review,
  );
  const [desktopNotif, setDesktopNotif] = useState(s.desktop_notifications);

  const [horizon, setHorizon] = useState<HorizonWindow>(
    s.investment_horizon || "3Y",
  );
  const [focusStocks, setFocusStocks] = useState(s.preferred_focus_stocks);
  const [hurdlePct, setHurdlePct] = useState(
    Number((s.long_term_hurdle_cagr * 100).toFixed(1)),
  );
  const [minDeployPct, setMinDeployPct] = useState(
    Number((s.min_deploy_expected_cagr * 100).toFixed(1)),
  );
  const [maxBuyPct, setMaxBuyPct] = useState(
    Number((s.max_initial_buy_weight * 100).toFixed(0)),
  );
  const [cliffDays, setCliffDays] = useState(s.ltcg_cliff_guard_days);
  const [allowEtfs, setAllowEtfs] = useState(s.allow_etfs_and_cash);

  const [fastModel, setFastModel] = useState(s.gemini_fast_model);
  const [deepModel, setDeepModel] = useState(s.gemini_deep_model);
  const [thinkingLevel, setThinkingLevel] = useState<ThinkingLevel>(
    s.gemini_thinking_level || "off",
  );
  const [budgetUsd, setBudgetUsd] = useState(s.monthly_ai_budget_usd);

  const [geminiKey, setGeminiKey] = useState("");
  const [growwApiKey, setGrowwApiKey] = useState("");
  const [growwApiSecret, setGrowwApiSecret] = useState("");
  const [growwDailyToken, setGrowwDailyToken] = useState("");
  const [showTokenOverride, setShowTokenOverride] = useState(false);

  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    if (!open) return;
    setCadence(s.schedule_cadence);
    setAutoRunOnOpen(s.auto_run_due_on_open);
    setAutoSyncBeforeReview(s.auto_sync_before_review);
    setDesktopNotif(s.desktop_notifications);
    setHorizon(s.investment_horizon || "3Y");
    setFocusStocks(s.preferred_focus_stocks);
    setHurdlePct(Number((s.long_term_hurdle_cagr * 100).toFixed(1)));
    setMinDeployPct(Number((s.min_deploy_expected_cagr * 100).toFixed(1)));
    setMaxBuyPct(Number((s.max_initial_buy_weight * 100).toFixed(0)));
    setCliffDays(s.ltcg_cliff_guard_days);
    setAllowEtfs(s.allow_etfs_and_cash);
    setFastModel(s.gemini_fast_model);
    setDeepModel(s.gemini_deep_model);
    setThinkingLevel(s.gemini_thinking_level || "off");
    setBudgetUsd(s.monthly_ai_budget_usd);
    setMsg("");
  }, [open, s]);

  if (!open) return null;

  const saveAll = async () => {
    setSaving(true);
    setMsg("");
    try {
      if (growwDailyToken.trim()) {
        await v2Request("api/broker/token", {
          method: "POST",
          body: { token: growwDailyToken.trim(), persist: true },
        });
        setGrowwDailyToken("");
      }

      await v2Request("settings", {
        method: "PUT",
        body: {
          schedule_cadence: cadence,
          auto_run_due_on_open: autoRunOnOpen,
          auto_sync_before_review: autoSyncBeforeReview,
          desktop_notifications: desktopNotif,
          investment_horizon: horizon,
          preferred_focus_stocks: Number(focusStocks),
          long_term_hurdle_cagr: Number(hurdlePct) / 100,
          min_deploy_expected_cagr: Number(minDeployPct) / 100,
          max_initial_buy_weight: Number(maxBuyPct) / 100,
          ltcg_cliff_guard_days: Number(cliffDays),
          allow_etfs_and_cash: allowEtfs,
          gemini_fast_model: fastModel,
          gemini_deep_model: deepModel,
          gemini_thinking_level: thinkingLevel,
          monthly_ai_budget_usd: Number(budgetUsd),
          gemini_api_key: geminiKey.trim() || undefined,
          groww_api_key: growwApiKey.trim() || undefined,
          groww_api_secret: growwApiSecret.trim() || undefined,
        },
      });
      setGeminiKey("");
      setGrowwApiKey("");
      setGrowwApiSecret("");
      setMsg("Settings saved locally!");
      await onSaved();
    } catch (e: any) {
      setMsg(e.message || "Could not save settings");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 grid place-items-center bg-[#14231c]/40 p-4 backdrop-blur-[2px]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Advisor settings and automation"
    >
      <div
        className="w-full max-w-[620px] rounded-2xl border border-[#dce3d8] bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-[#e5eae2] px-6 py-4">
          <div className="flex items-center gap-2">
            <Settings size={18} className="text-[#233f32]" />
            <h2 className="text-lg font-semibold text-[#1b2e24]">
              Advisor Settings, Schedule & Connections
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-[#6c7970] hover:bg-[#eff3ed]"
          >
            <X size={18} />
          </button>
        </div>

        <div className="flex gap-1.5 border-b border-[#e5eae2] bg-[#f6f8f4] px-6 py-2.5">
          {(
            [
              ["connections", "Groww & Gemini AI"],
              ["schedule", "Auto-Schedule & Resume"],
              ["strategy", "Investment Rules & Hurdles"],
            ] as const
          ).map(([k, label]) => (
            <button
              key={k}
              type="button"
              onClick={() => setTab(k)}
              className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                tab === k
                  ? "bg-[#233f32] text-white"
                  : "text-[#54635a] hover:bg-[#e7ece4]"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="max-h-[68vh] overflow-y-auto px-6 py-5 text-xs">
          {tab === "connections" && (
            <div className="space-y-5">
              {/* Groww Status */}
              <div className="rounded-xl border border-[#e2e7df] bg-[#fafbf8] p-4">
                <div className="mb-2 flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#1c2e24]">
                    <KeyRound size={15} /> Groww Portfolio Sync (Read-Only)
                  </span>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                      creds.groww_ready
                        ? "bg-emerald-100 text-emerald-900"
                        : "bg-amber-100 text-amber-900"
                    }`}
                  >
                    {creds.groww_api_keys_configured
                      ? "Auto-Refresh Keys Configured ✓"
                      : creds.groww_token.configured && !creds.groww_token.expired
                        ? "Daily Token Active ✓"
                        : "Needs Token or API Key"}
                  </span>
                </div>
                <p className="mb-3 text-[#657369]">
                  Save your Groww API Key & Secret once for automatic daily token exchange, or paste a one-day Groww access token below. Stored locally on your Mac only.
                </p>
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  <input
                    type="password"
                    value={growwApiKey}
                    onChange={(e) => setGrowwApiKey(e.target.value)}
                    placeholder={
                      creds.groww_api_keys_configured
                        ? "GROWW_API_KEY (Saved ✓ — paste to replace)"
                        : "Paste GROWW_API_KEY"
                    }
                    className="rounded-lg border border-[#d4ddd1] bg-white px-3 py-2"
                  />
                  <input
                    type="password"
                    value={growwApiSecret}
                    onChange={(e) => setGrowwApiSecret(e.target.value)}
                    placeholder={
                      creds.groww_api_keys_configured
                        ? "GROWW_API_SECRET (Saved ✓ — paste to replace)"
                        : "Paste GROWW_API_SECRET"
                    }
                    className="rounded-lg border border-[#d4ddd1] bg-white px-3 py-2"
                  />
                  {creds.groww_api_keys_configured && !showTokenOverride ? (
                    <button
                      type="button"
                      onClick={() => setShowTokenOverride(true)}
                      className="text-left text-[11px] font-medium text-[#233f32] underline sm:col-span-2"
                    >
                      Use 1-day token override
                    </button>
                  ) : (
                    <input
                      type="password"
                      value={growwDailyToken}
                      onChange={(e) => setGrowwDailyToken(e.target.value)}
                      placeholder="Optional: Paste today's GROWW_ACCESS_TOKEN override"
                      className="rounded-lg border border-[#d4ddd1] bg-white px-3 py-2 sm:col-span-2"
                    />
                  )}
                </div>
              </div>

              {/* Gemini AI Brain */}
              <div className="rounded-xl border border-[#e2e7df] bg-[#fafbf8] p-4">
                <div className="mb-2 flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-[#1c2e24]">
                    <Sparkles size={15} /> Gemini AI Brain & Thinking Mode
                  </span>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                      creds.gemini_configured
                        ? "bg-emerald-100 text-emerald-900"
                        : "bg-amber-100 text-amber-900"
                    }`}
                  >
                    {creds.gemini_configured ? "GEMINI_API_KEY Active ✓" : "Key Not Set"}
                  </span>
                </div>

                <input
                  type="password"
                  value={geminiKey}
                  onChange={(e) => setGeminiKey(e.target.value)}
                  placeholder={
                    creds.gemini_configured
                      ? "GEMINI_API_KEY (Saved ✓ — paste to replace)"
                      : "Paste GEMINI_API_KEY"
                  }
                  className="mb-3 w-full rounded-lg border border-[#d4ddd1] bg-white px-3 py-2"
                />

                <p className="mb-3 text-[11px] text-[#657369]">
                  Keep a low-cost Flash Lite model as your default for daily use, or switch to Pro / Gemini 4 with High Thinking when you want deeper verification. You can also override the model per query in Ask Advisor or Stock Details.
                </p>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <label className="font-medium text-[#435349]">
                    Stock Committee Model
                    <select
                      value={fastModel}
                      onChange={(e) => setFastModel(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2"
                    >
                      <GeminiModelOptGroups models={overview.gemini_models} />
                    </select>
                  </label>

                  <label className="font-medium text-slate-700">
                    CIO Synthesis Model
                    <select
                      value={deepModel}
                      onChange={(e) => setDeepModel(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2"
                    >
                      <GeminiModelOptGroups models={overview.gemini_models} />
                    </select>
                  </label>

                  <label className="font-medium text-[#435349]">
                    Deep Thinking Level
                    <select
                      value={thinkingLevel}
                      onChange={(e) =>
                        setThinkingLevel(e.target.value as ThinkingLevel)
                      }
                      className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2"
                    >
                      {THINKING_LEVEL_OPTIONS.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.label}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="font-medium text-[#435349]">
                    Monthly AI Cap (USD)
                    <input
                      type="number"
                      min={0.5}
                      step={0.5}
                      value={budgetUsd}
                      onChange={(e) => setBudgetUsd(Number(e.target.value))}
                      className="mt-1 w-full rounded-lg border border-[#d4ddd1] bg-white px-2.5 py-2 tabular-nums"
                    />
                  </label>
                </div>
              </div>
            </div>
          )}

          {tab === "schedule" && (
            <div className="space-y-4">
              <div className="rounded-xl border border-[#e2e7df] bg-[#fafbf8] p-4">
                <div className="mb-2 text-sm font-semibold text-[#1c2e24]">
                  Periodic Review Cadence (Works with On-Demand Start/Resume)
                </div>
                <p className="mb-3 text-[#657369]">
                  You don&apos;t need to keep the app running 24×7. Whenever you open it and a review is overdue, it highlights a 1-click due banner (or runs automatically if checked below).
                </p>

                <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
                  {(
                    [
                      ["manual", "Manual Only"],
                      ["daily", "Daily"],
                      ["weekly", "Weekly"],
                      ["biweekly", "Bi-Weekly"],
                      ["monthly", "Monthly"],
                    ] as const
                  ).map(([val, label]) => (
                    <button
                      key={val}
                      type="button"
                      onClick={() => setCadence(val)}
                      className={`rounded-xl border px-3 py-2 font-semibold transition ${
                        cadence === val
                          ? "border-[#233f32] bg-[#233f32] text-white"
                          : "border-[#d4ddd1] bg-white text-[#354b3e]"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>

                <div className="mt-4 space-y-2.5">
                  <label className="flex items-center gap-2 text-[#24372e]">
                    <input
                      type="checkbox"
                      checked={autoRunOnOpen}
                      onChange={(e) => setAutoRunOnOpen(e.target.checked)}
                    />
                    Automatically run Sync & Review on app open when schedule is overdue
                  </label>
                  <label className="flex items-center gap-2 text-[#24372e]">
                    <input
                      type="checkbox"
                      checked={autoSyncBeforeReview}
                      onChange={(e) => setAutoSyncBeforeReview(e.target.checked)}
                    />
                    Auto-sync Groww holdings before every scheduled review
                  </label>
                  <label className="flex items-center gap-2 text-[#24372e]">
                    <input
                      type="checkbox"
                      checked={desktopNotif}
                      onChange={(e) => setDesktopNotif(e.target.checked)}
                    />
                    Show macOS desktop notification when a scheduled review recommends actions
                  </label>
                </div>
              </div>
            </div>
          )}

          {tab === "strategy" && (
            <div className="space-y-4">
              <div className="rounded-xl border border-[#e2e7df] bg-[#fafbf8] p-4">
                <div className="mb-3 flex items-center gap-1.5 text-sm font-semibold text-[#1c2e24]">
                  <Sliders size={15} /> Calculation Window & Rules
                </div>

                <div className="mb-4 rounded-xl border border-[#d4ddd1] bg-white p-3.5">
                  <div className="mb-1 text-xs font-bold text-[#1c2e24]">
                    Active Calculation Window
                  </div>
                  <p className="mb-2.5 text-[11px] text-[#657369]">
                    Sets the window used for Review switch math, exit STCG/LTCG tax rules (STCG for 3M/6M, LTCG for 1Y/3Y), Holdings outlook column, and Market Finder default.
                  </p>
                  <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                    {HORIZON_OPTIONS.map((opt) => (
                      <button
                        key={opt.id}
                        type="button"
                        onClick={() => setHorizon(opt.id)}
                        className={`rounded-xl border px-3 py-2 text-center transition ${
                          horizon === opt.id
                            ? "border-[#233f32] bg-[#233f32] text-white"
                            : "border-[#d4ddd1] bg-[#fafbf8] text-[#354b3e] hover:border-[#233f32]/40"
                        }`}
                      >
                        <div className="text-xs font-bold">{opt.label}</div>
                        <div
                          className={`text-[10px] ${
                            horizon === opt.id ? "text-emerald-200" : "text-[#657369]"
                          }`}
                        >
                          {opt.taxHint}
                        </div>
                      </button>
                    ))}
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
                  <label className="font-medium text-[#435349]">
                    Focused Stock Target
                    <input
                      type="number"
                      min={1}
                      max={25}
                      value={focusStocks}
                      onChange={(e) => setFocusStocks(Number(e.target.value))}
                      className="mt-1 w-full rounded-lg border border-[#d4ddd1] bg-white px-3 py-2"
                    />
                  </label>

                  <label className="font-medium text-[#435349]">
                    Switch Hurdle (+%/yr after-tax)
                    <input
                      type="number"
                      min={0}
                      max={20}
                      step={0.5}
                      value={hurdlePct}
                      onChange={(e) => setHurdlePct(Number(e.target.value))}
                      className="mt-1 w-full rounded-lg border border-[#d4ddd1] bg-white px-3 py-2"
                    />
                  </label>

                  <label className="font-medium text-[#435349]">
                    Min Return to Deploy Cash (%/yr)
                    <input
                      type="number"
                      min={5}
                      max={35}
                      step={0.5}
                      value={minDeployPct}
                      onChange={(e) => setMinDeployPct(Number(e.target.value))}
                      className="mt-1 w-full rounded-lg border border-[#d4ddd1] bg-white px-3 py-2"
                    />
                  </label>

                  <label className="font-medium text-[#435349]">
                    Max Buy Position Size (%)
                    <input
                      type="number"
                      min={5}
                      max={100}
                      step={5}
                      value={maxBuyPct}
                      onChange={(e) => setMaxBuyPct(Number(e.target.value))}
                      className="mt-1 w-full rounded-lg border border-[#d4ddd1] bg-white px-3 py-2"
                    />
                  </label>

                  <label className="font-medium text-[#435349]">
                    LTCG Wait Guard (Days)
                    <input
                      type="number"
                      min={0}
                      max={180}
                      value={cliffDays}
                      onChange={(e) => setCliffDays(Number(e.target.value))}
                      className="mt-1 w-full rounded-lg border border-[#d4ddd1] bg-white px-3 py-2"
                    />
                  </label>

                  <label className="flex items-center gap-2 pt-5 text-[#24372e]">
                    <input
                      type="checkbox"
                      checked={allowEtfs}
                      onChange={(e) => setAllowEtfs(e.target.checked)}
                    />
                    Include Strategic ETFs (Gold, Silver, Nasdaq, Nifty, Liquid) & Cash
                  </label>
                </div>
              </div>
            </div>
          )}
        </div>

        <div className="flex items-center justify-between border-t border-[#e5eae2] bg-[#fafbf8] px-6 py-3.5 rounded-b-2xl">
          <span className="text-xs font-medium text-emerald-800">{msg}</span>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-[#d4ddd1] bg-white px-4 py-2 text-xs font-medium text-[#24372e]"
            >
              Close
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={saveAll}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#233f32] px-4 py-2 text-xs font-semibold text-white hover:bg-[#162a21]"
            >
              <Check size={14} /> {saving ? "Saving..." : "Save Settings"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

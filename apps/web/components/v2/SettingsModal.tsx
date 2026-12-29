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
  const [msgTone, setMsgTone] = useState<"ok" | "error">("ok");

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
    setMsgTone("ok");
  }, [open, s]);

  useEffect(() => {
    if (!open) return;
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKey);
    };
  }, [open, onClose]);

  if (!open) return null;

  const saveAll = async () => {
    const numericValues = [
      Number(focusStocks),
      Number(hurdlePct),
      Number(minDeployPct),
      Number(maxBuyPct),
      Number(cliffDays),
      Number(budgetUsd),
    ];
    if (numericValues.some((n) => !Number.isFinite(n))) {
      setMsgTone("error");
      setMsg("Please enter valid numbers in all fields.");
      return;
    }
    setSaving(true);
    setMsg("");
    setMsgTone("ok");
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
      setMsgTone("ok");
      setMsg("Settings saved locally!");
      await onSaved();
    } catch (e: any) {
      setMsgTone("error");
      setMsg(e.message || "Could not save settings");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 grid place-items-center bg-slate-900/40 p-4 backdrop-blur-[2px]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Advisor settings and automation"
    >
      <div
        className="w-full max-w-[620px] rounded-2xl border border-slate-200 bg-white shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-slate-200 px-6 py-4">
          <div className="flex items-center gap-2">
            <Settings size={18} className="text-slate-900" />
            <h2 className="text-lg font-semibold text-slate-900">
              Advisor Settings, Schedule & Connections
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close settings"
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-slate-900"
          >
            <X size={18} />
          </button>
        </div>

        <div className="flex gap-1.5 border-b border-slate-200 bg-slate-50 px-6 py-2.5">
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
                  ? "bg-slate-900 text-white"
                  : "text-slate-600 hover:bg-slate-200/70 hover:text-slate-900"
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="max-h-[68vh] min-h-[380px] overflow-y-auto px-6 py-5 text-xs">
          {tab === "connections" && (
            <div className="space-y-5">
              {/* Groww Status */}
              <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
                <div className="mb-2 flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-slate-900">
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
                <p className="mb-3 text-slate-500">
                  Save your Groww API Key & Secret once for automatic daily token exchange, or paste a one-day Groww access token below. Stored locally on your Mac only.
                </p>
                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  <input
                    type="password"
                    value={growwApiKey}
                    onChange={(e) => setGrowwApiKey(e.target.value)}
                    placeholder={
                      creds.groww_api_keys_configured
                        ? "Saved ✓ · Paste new key"
                        : "Paste GROWW_API_KEY"
                    }
                    className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-slate-900 placeholder:text-slate-400"
                  />
                  <input
                    type="password"
                    value={growwApiSecret}
                    onChange={(e) => setGrowwApiSecret(e.target.value)}
                    placeholder={
                      creds.groww_api_keys_configured
                        ? "Saved ✓ · Paste new secret"
                        : "Paste GROWW_API_SECRET"
                    }
                    className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-slate-900 placeholder:text-slate-400"
                  />
                  {creds.groww_api_keys_configured && !showTokenOverride ? (
                    <button
                      type="button"
                      onClick={() => setShowTokenOverride(true)}
                      className="text-left text-[11px] font-medium text-emerald-700 underline hover:text-emerald-800 sm:col-span-2"
                    >
                      Use 1-day token override
                    </button>
                  ) : (
                    <input
                      type="password"
                      value={growwDailyToken}
                      onChange={(e) => setGrowwDailyToken(e.target.value)}
                      placeholder="Optional: Paste today's GROWW_ACCESS_TOKEN override"
                      className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-slate-900 placeholder:text-slate-400 sm:col-span-2"
                    />
                  )}
                </div>
              </div>

              {/* Gemini AI Brain */}
              <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
                <div className="mb-2 flex items-center justify-between">
                  <span className="inline-flex items-center gap-1.5 text-sm font-semibold text-slate-900">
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
                      ? "Saved ✓ · Paste new key"
                      : "Paste GEMINI_API_KEY"
                  }
                  className="mb-3 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-slate-900 placeholder:text-slate-400"
                />

                <p className="mb-3 text-[11px] text-slate-500">
                  Keep a low-cost Flash Lite model as your default for daily use, or switch to Pro / Gemini 4 with High Thinking when you want deeper verification. You can also override the model per query in Ask Advisor or Stock Details.
                </p>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <label className="font-medium text-slate-700">
                    Equity Research Committee Model
                    <select
                      value={fastModel}
                      onChange={(e) => setFastModel(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-slate-900"
                    >
                      <GeminiModelOptGroups models={overview.gemini_models} />
                    </select>
                  </label>

                  <label className="font-medium text-slate-700">
                    CIO & Discovery AI Model
                    <select
                      value={deepModel}
                      onChange={(e) => setDeepModel(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-slate-900"
                    >
                      <GeminiModelOptGroups models={overview.gemini_models} />
                    </select>
                  </label>

                  <label className="font-medium text-slate-700">
                    Deep Thinking Level
                    <select
                      value={thinkingLevel}
                      onChange={(e) =>
                        setThinkingLevel(e.target.value as ThinkingLevel)
                      }
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-slate-900"
                    >
                      {THINKING_LEVEL_OPTIONS.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.label}
                        </option>
                      ))}
                    </select>
                  </label>

                  <label className="font-medium text-slate-700">
                    Monthly AI Cap (USD)
                    <input
                      type="number"
                      min={0.5}
                      step={0.5}
                      value={budgetUsd}
                      onChange={(e) => setBudgetUsd(Number(e.target.value))}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-slate-900 tabular-nums"
                    />
                  </label>
                </div>

                {overview.ai_budget && (() => {
                  const spent = overview.ai_budget.monthly_spent_inr || 0;
                  const limit = Math.max(0.01, overview.ai_budget.monthly_limit_inr || 1);
                  const pct = Math.min(100, (spent / limit) * 100);
                  return (
                    <div className="mt-3.5 rounded-lg border border-slate-200 bg-white p-3">
                      <div className="mb-1.5 flex items-center justify-between text-[11px] tabular-nums">
                        <span className="font-semibold text-slate-600">
                          Monthly AI Spend
                        </span>
                        <span className="font-bold text-slate-900">
                          ₹{spent.toFixed(2)} / ₹{overview.ai_budget.monthly_limit_inr.toFixed(0)}{" "}
                          <span className="text-slate-400">({pct.toFixed(0)}%)</span>
                        </span>
                      </div>
                      <div className="h-1.5 overflow-hidden rounded-full bg-slate-100">
                        <div
                          className={`h-full rounded-full transition-all ${
                            pct >= 90
                              ? "bg-rose-500"
                              : pct >= 70
                                ? "bg-amber-500"
                                : "bg-emerald-600"
                          }`}
                          style={{ width: `${Math.max(2, pct)}%` }}
                        />
                      </div>
                    </div>
                  );
                })()}
              </div>
            </div>
          )}

          {tab === "schedule" && (
            <div className="space-y-4">
              <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
                <div className="mb-2 text-sm font-semibold text-slate-900">
                  Periodic Review Cadence (Works with On-Demand Start/Resume)
                </div>
                <p className="mb-3 text-slate-500">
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
                          ? "border-slate-900 bg-slate-900 text-white"
                          : "border-slate-200 bg-white text-slate-700 hover:border-slate-300"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>

                <div className="mt-4 space-y-2.5">
                  <label className="flex items-center gap-2 text-slate-700">
                    <input
                      type="checkbox"
                      checked={autoRunOnOpen}
                      onChange={(e) => setAutoRunOnOpen(e.target.checked)}
                    />
                    Automatically run Sync & Review on app open when schedule is overdue
                  </label>
                  <label className="flex items-center gap-2 text-slate-700">
                    <input
                      type="checkbox"
                      checked={autoSyncBeforeReview}
                      onChange={(e) => setAutoSyncBeforeReview(e.target.checked)}
                    />
                    Auto-sync Groww holdings before every scheduled review
                  </label>
                  <label className="flex items-center gap-2 text-slate-700">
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
              <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
                <div className="mb-3 flex items-center gap-1.5 text-sm font-semibold text-slate-900">
                  <Sliders size={15} /> Calculation Window & Rules
                </div>

                <div className="mb-4 rounded-xl border border-slate-200 bg-white p-3.5">
                  <div className="mb-1 text-xs font-bold text-slate-900">
                    Active Calculation Window
                  </div>
                  <p className="mb-2.5 text-[11px] text-slate-500">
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
                            ? "border-slate-900 bg-slate-900 text-white"
                            : "border-slate-200 bg-slate-50 text-slate-700 hover:border-slate-400"
                        }`}
                      >
                        <div className="text-xs font-bold">{opt.label}</div>
                        <div
                          className={`text-[10px] ${
                            horizon === opt.id ? "text-emerald-300" : "text-slate-500"
                          }`}
                        >
                          {opt.taxHint}
                        </div>
                      </button>
                    ))}
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2">
                  <label className="font-medium text-slate-700">
                    Focused Stock Target
                    <input
                      type="number"
                      min={1}
                      max={25}
                      value={focusStocks}
                      onChange={(e) => setFocusStocks(Number(e.target.value))}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-slate-900"
                    />
                  </label>

                  <label className="font-medium text-slate-700">
                    Switch Hurdle (+%/yr after-tax)
                    <input
                      type="number"
                      min={0}
                      max={20}
                      step={0.5}
                      value={hurdlePct}
                      onChange={(e) => setHurdlePct(Number(e.target.value))}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-slate-900"
                    />
                  </label>

                  <label className="font-medium text-slate-700">
                    Min Return to Deploy Cash (%/yr)
                    <input
                      type="number"
                      min={5}
                      max={35}
                      step={0.5}
                      value={minDeployPct}
                      onChange={(e) => setMinDeployPct(Number(e.target.value))}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-slate-900"
                    />
                  </label>

                  <label className="font-medium text-slate-700">
                    Max Buy Position Size (%)
                    <input
                      type="number"
                      min={5}
                      max={100}
                      step={5}
                      value={maxBuyPct}
                      onChange={(e) => setMaxBuyPct(Number(e.target.value))}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-slate-900"
                    />
                  </label>

                  <label className="font-medium text-slate-700">
                    LTCG Wait Guard (Days)
                    <input
                      type="number"
                      min={0}
                      max={180}
                      value={cliffDays}
                      onChange={(e) => setCliffDays(Number(e.target.value))}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-slate-900"
                    />
                  </label>

                  <label className="flex items-center gap-2 pt-5 text-slate-700">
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

        <div className="flex items-center justify-between rounded-b-2xl border-t border-slate-200 bg-slate-50 px-6 py-3.5">
          <span
            className={`text-xs font-medium ${
              msgTone === "error" ? "text-rose-700" : "text-emerald-700"
            }`}
          >
            {msg}
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Close
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={saveAll}
              className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-700"
            >
              <Check size={14} /> {saving ? "Saving..." : "Save Settings"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

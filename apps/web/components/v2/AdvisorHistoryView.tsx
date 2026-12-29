"use client";
import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  AlertCircle,
  ArrowUpRight,
  Clock,
  History,
  MessageSquare,
  Sparkles,
} from "lucide-react";
import type { OverviewPayload, ThinkingLevel } from "../../lib/v2-types";
import {
  GeminiModelOptGroups,
  THINKING_LEVEL_OPTIONS,
} from "./GeminiModelOptions";
import { EngineModeBadge } from "./EngineModeBadge";
import {
  formatINR,
  formatPct,
  formatRelativeTime,
  formatSignedINR,
  v2Request,
} from "../../lib/v2-api";

const STARTER_QUESTIONS_BASE = [
  "Which of my current holdings is weakest right now and why?",
  "Should I deploy my available cash today or wait? What are the top 2 stocks or ETFs?",
  "Are any of my profitable holdings close to turning LTCG tax-free?",
];

type ChatTurn = {
  question: string;
  answer: string;
  key_takeaways?: string[];
  follow_up_questions?: string[];
  simulations?: any[];
  model_used?: string;
  thinking_level?: string;
  mode?: string;
  cost_inr?: number;
  fallback_used?: boolean;
  fallback_reason?: string | null;
  timestamp?: string;
};

function renderInlineBold(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, i) =>
    part.startsWith("**") && part.endsWith("**") ? (
      <strong key={i} className="font-bold text-slate-900">
        {part.slice(2, -2)}
      </strong>
    ) : (
      <span key={i}>{part}</span>
    ),
  );
}

function FormattedAnswer({ text }: { text: string }) {
  const lines = text.split("\n");
  return (
    <div className="space-y-1.5 text-[13px] leading-relaxed text-slate-800">
      {lines.map((raw, idx) => {
        const line = raw.trim();
        if (!line) return <div key={idx} className="h-1" />;
        if (line.startsWith("### ")) {
          return (
            <h4 key={idx} className="pt-1 text-sm font-bold text-slate-900">
              {renderInlineBold(line.slice(4))}
            </h4>
          );
        }
        if (line.startsWith("## ")) {
          return (
            <h3 key={idx} className="pt-1 text-sm font-extrabold text-slate-900">
              {renderInlineBold(line.slice(3))}
            </h3>
          );
        }
        if (line.startsWith("- ") || line.startsWith("* ")) {
          return (
            <div key={idx} className="flex gap-2 pl-1">
              <span className="text-emerald-600">•</span>
              <span>{renderInlineBold(line.slice(2))}</span>
            </div>
          );
        }
        return <p key={idx}>{renderInlineBold(line)}</p>;
      })}
    </div>
  );
}

export function AdvisorHistoryView({
  overview,
  onInspectSymbol,
}: {
  overview: OverviewPayload;
  onInspectSymbol: (symbol: string) => void;
}) {
  const [question, setQuestion] = useState("");
  const [modelOverride, setModelOverride] = useState("");
  const [thinkingOverride, setThinkingOverride] = useState("");
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState("");
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    v2Request<{ turns: ChatTurn[] }>("chat/history")
      .then((r) => setTurns(r.turns || []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (turns.length === 0 && !asking) return;
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns.length, asking]);

  const submitQuestion = async (qText: string) => {
    const cleaned = qText.trim();
    if (!cleaned || asking) return;
    setAsking(true);
    setError("");
    try {
      const res = await v2Request<ChatTurn>("chat", {
        method: "POST",
        body: {
          question: cleaned,
          model: modelOverride || undefined,
          thinking_level: (thinkingOverride || undefined) as ThinkingLevel | undefined,
        },
      });
      setTurns((prev) => [...prev, { ...res, question: cleaned }]);
      setQuestion("");
    } catch (e: any) {
      setError(
        e?.message ||
          "The advisor could not answer right now. Please try again in a moment.",
      );
    } finally {
      setAsking(false);
    }
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    submitQuestion(question);
  };

  const activeHorizon = overview.settings.investment_horizon || "3Y";
  const horizonLabel =
    { "3M": "3-month", "6M": "6-month", "1Y": "1-year", "3Y": "3-year" }[
      activeHorizon
    ] || "3-year";
  const starterQuestions = [
    ...STARTER_QUESTIONS_BASE,
    `Compare MON100 and GOLDBEES against my portfolio for ${horizonLabel} returns.`,
  ];

  const dedupedReviews = overview.review_history.filter((r, idx, arr) => {
    if (idx === 0) return true;
    const prev = arr[idx - 1];
    return !(
      prev.verdict_code === r.verdict_code &&
      prev.headline === r.headline &&
      prev.actions_count === r.actions_count &&
      prev.executive_letter === r.executive_letter
    );
  });

  const showSideColumn =
    dedupedReviews.length > 0 || overview.hindsight.length > 0;

  return (
    <div
      className={`grid grid-cols-1 gap-6 ${
        showSideColumn ? "lg:grid-cols-12" : ""
      }`}
    >
      {/* CONVERSATIONAL ADVISOR */}
      <section
        className={`flex flex-col rounded-2xl border border-slate-200 bg-white shadow-xs ${
          showSideColumn ? "lg:col-span-7" : "mx-auto w-full max-w-[900px]"
        }`}
      >
        <div className="border-b border-slate-100 px-5 py-4">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <span className="grid h-9 w-9 place-items-center rounded-xl bg-slate-900 text-emerald-400">
                <MessageSquare size={16} />
              </span>
              <div>
                <h2 className="text-base font-bold text-slate-900">
                  Ask Your Advisor
                </h2>
                <p className="text-xs text-slate-500">
                  Answers use your live Groww holdings, FIFO tax math, and latest stock outlooks.
                </p>
              </div>
            </div>
            <span className="rounded-lg bg-emerald-50 px-2.5 py-1 text-[11px] font-bold text-emerald-800">
              {overview.credentials.gemini_configured ? "Gemini Ready" : "Local Mode"}
            </span>
          </div>
        </div>

        <div className="max-h-[540px] min-h-[340px] flex-1 space-y-4 overflow-y-auto p-5">
          {turns.length === 0 && !asking && (
            <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50 p-5">
              <div className="mb-2.5 flex items-center gap-1.5 text-xs font-bold text-slate-700">
                <Sparkles size={14} className="text-emerald-600" />
                Try asking:
              </div>
              <div className="grid grid-cols-1 gap-2">
                {starterQuestions.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => submitQuestion(q)}
                    className="rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-left text-xs font-medium text-slate-800 transition hover:border-emerald-300 hover:bg-emerald-50/40"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}

          {turns.map((t, idx) => (
            <div key={idx} className="space-y-2.5">
              <div className="ml-auto max-w-[85%] rounded-2xl rounded-tr-sm bg-slate-900 px-4 py-2.5 text-xs font-medium text-white">
                {t.question}
              </div>

              <div className="rounded-2xl rounded-tl-sm border border-slate-200 bg-slate-50 p-4 text-xs leading-relaxed text-slate-800">
                <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                  <span className="inline-flex flex-wrap items-center gap-1.5 normal-case">
                    <span className="font-bold uppercase tracking-wider text-slate-600">
                      Portfolio Q&amp;A Advisor
                    </span>
                    <EngineModeBadge
                      mode={!t.mode || t.mode.includes("local") ? "deterministic" : "ai"}
                      compact
                    />
                  </span>
                  <span className="inline-flex flex-wrap items-center gap-1.5">
                    {t.fallback_used && (
                      <span
                        title={t.fallback_reason || "Fallback model used"}
                        className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold normal-case text-amber-800"
                      >
                        Fallback used
                      </span>
                    )}
                    {t.model_used && (
                      <span className="rounded bg-slate-200/70 px-1.5 py-0.5 font-semibold normal-case text-slate-600 tabular-nums">
                        {t.model_used}
                        {t.thinking_level && t.thinking_level !== "off"
                          ? ` · ${t.thinking_level} thinking`
                          : ""}
                        {t.cost_inr != null && t.cost_inr > 0
                          ? ` · ₹${t.cost_inr.toFixed(2)}`
                          : ""}
                      </span>
                    )}
                  </span>
                </div>

                <FormattedAnswer text={t.answer} />

                {t.key_takeaways && t.key_takeaways.length > 0 && (
                  <ul className="mt-3 space-y-1 rounded-xl border border-slate-200 bg-white p-3">
                    {t.key_takeaways.map((k, ki) => (
                      <li key={ki} className="flex gap-2 text-xs font-semibold text-slate-800">
                        <span className="text-emerald-600">✓</span>
                        <span>{k}</span>
                      </li>
                    ))}
                  </ul>
                )}

                {t.simulations && t.simulations.length > 0 && (
                  <div className="mt-3 rounded-xl border border-emerald-200 bg-emerald-50/60 p-3 tabular-nums">
                    {t.simulations.map((s: any, si: number) => (
                      <div key={si} className="flex flex-wrap items-center justify-between gap-2 text-xs">
                        <span>
                          <strong>
                            {s.incumbent_symbol} → {s.challenger_symbol}
                          </strong>{" "}
                          (Tax+Fees: {formatINR(s.total_friction_inr)})
                        </span>
                        <span className="font-bold text-emerald-800">
                          {s.horizon_key || "3Y"} Net Delta: {formatSignedINR(s.net_3y_advantage_inr)}
                        </span>
                      </div>
                    ))}
                  </div>
                )}

                {t.follow_up_questions && t.follow_up_questions.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {t.follow_up_questions.slice(0, 3).map((fq, fi) => (
                      <button
                        key={fi}
                        type="button"
                        onClick={() => submitQuestion(fq)}
                        className="rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
                      >
                        {fq}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}

          {asking && (
            <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 text-xs font-medium text-slate-600">
              Checking your tax lots and consulting Gemini...
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-xs font-medium text-rose-800"
            >
              <AlertCircle size={15} className="mt-0.5 shrink-0" />
              <span>{error}</span>
            </div>
          )}
          <div ref={endRef} />
        </div>

        <form
          onSubmit={onSubmit}
          className="space-y-2.5 rounded-b-2xl border-t border-slate-100 bg-slate-50 p-4"
        >
          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            <label className="inline-flex items-center gap-1.5 text-slate-600">
              <span className="font-semibold">Model:</span>
              <select
                aria-label="Advisor model override"
                value={modelOverride}
                onChange={(e) => setModelOverride(e.target.value)}
                className="max-w-[240px] rounded-lg border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-800"
              >
                <option value="">
                  Default ({overview.settings.gemini_fast_model})
                </option>
                <GeminiModelOptGroups models={overview.gemini_models} />
              </select>
            </label>
            <label className="inline-flex items-center gap-1.5 text-slate-600">
              <span className="font-semibold">Thinking:</span>
              <select
                aria-label="Advisor thinking level"
                value={thinkingOverride}
                onChange={(e) => setThinkingOverride(e.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-800"
              >
                <option value="">
                  Default ({overview.settings.gemini_thinking_level || "off"})
                </option>
                {THINKING_LEVEL_OPTIONS.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="flex gap-2">
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask e.g. 'Should I swap SWANDEF for a better stock after tax?'"
              className="flex-1 rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-xs text-slate-900 focus:border-slate-400 focus:outline-none"
            />
            <button
              type="submit"
              disabled={asking || !question.trim()}
              className="inline-flex items-center gap-1 rounded-xl bg-emerald-600 px-4 py-2.5 text-xs font-bold text-white hover:bg-emerald-700"
            >
              Ask <ArrowUpRight size={15} />
            </button>
          </div>
        </form>
      </section>

      {/* SIDE COLUMN: ONLY SHOWN WHEN HISTORY EXISTS */}
      {showSideColumn && (
        <div className="space-y-6 lg:col-span-5">
          {dedupedReviews.length > 0 && (
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
              <div className="mb-3 flex items-center gap-2">
                <History size={16} className="text-slate-600" />
                <h2 className="text-sm font-bold text-slate-900">
                  Past Reviews ({dedupedReviews.length})
                </h2>
              </div>
              <div className="max-h-[320px] space-y-3 overflow-y-auto pr-1">
                {dedupedReviews.map((r) => (
                  <div
                    key={r.id}
                    className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-xs"
                  >
                    <div className="mb-1 flex items-center justify-between text-[11px] text-slate-500">
                      <span>
                        {formatRelativeTime(r.event_time)} ·{" "}
                        <span className="uppercase">{r.trigger}</span>
                      </span>
                      <span className="rounded-md bg-emerald-50 px-2 py-0.5 font-bold text-emerald-800">
                        {r.actions_count === 0
                          ? "Hold All"
                          : `${r.actions_count} Action(s)`}
                      </span>
                    </div>
                    <div className="font-bold text-slate-900">
                      {r.headline || r.verdict_code}
                    </div>
                    {r.executive_letter && (
                      <p className="mt-1 line-clamp-3 text-slate-600">
                        {r.executive_letter}
                      </p>
                    )}
                  </div>
                ))}
              </div>
            </section>
          )}

          {overview.hindsight.length > 0 && (
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-2xs">
              <div className="mb-2 flex items-center gap-2">
                <Clock size={16} className="text-slate-600" />
                <h2 className="text-sm font-bold text-slate-900">
                  Decision Outcomes
                </h2>
              </div>
              <div className="max-h-[260px] space-y-2.5 overflow-y-auto">
                {overview.hindsight.map((h, i) => (
                  <div
                    key={i}
                    onClick={() => h.symbol && onInspectSymbol(h.symbol)}
                    className="cursor-pointer rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs hover:bg-slate-100"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-900">
                        {h.headline || h.symbol || h.action_id}
                      </span>
                      <span className="rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-bold uppercase text-slate-700">
                        {h.status.replaceAll("_", " ")}
                      </span>
                    </div>
                    {h.note && (
                      <p className="mt-1 text-[11px] text-slate-600">
                        Note: &ldquo;{h.note}&rdquo;
                      </p>
                    )}
                    {h.return_since_decision != null && (
                      <div className="mt-1.5 text-[11px] tabular-nums">
                        Move since decision:{" "}
                        <strong
                          className={
                            h.return_since_decision >= 0
                              ? "text-emerald-700"
                              : "text-rose-600"
                          }
                        >
                          {formatPct(h.return_since_decision, true)}
                        </strong>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>
      )}
    </div>
  );
}

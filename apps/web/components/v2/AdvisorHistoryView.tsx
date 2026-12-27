"use client";
import { useEffect, useState, type FormEvent } from "react";
import {
  ArrowUpRight,
  Clock,
  History,
  MessageSquare,
  Sparkles,
} from "lucide-react";
import type { OverviewPayload } from "../../lib/v2-types";
import {
  formatINR,
  formatPct,
  formatRelativeTime,
  formatSignedINR,
  v2Request,
} from "../../lib/v2-api";

const STARTER_QUESTIONS = [
  "Which of my current holdings is weakest right now and why?",
  "Should I deploy my available cash today or wait? What are the top 2 stocks or ETFs?",
  "Are any of my profitable holdings close to turning LTCG tax-free?",
  "Compare MON100 and GOLDBEES against my portfolio for 3-year returns.",
];

type ChatTurn = {
  question: string;
  answer: string;
  key_takeaways?: string[];
  follow_up_questions?: string[];
  simulations?: any[];
  mode?: string;
  cost_inr?: number;
  timestamp?: string;
};

export function AdvisorHistoryView({
  overview,
  onInspectSymbol,
}: {
  overview: OverviewPayload;
  onInspectSymbol: (symbol: string) => void;
}) {
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<ChatTurn[]>([]);
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    v2Request<{ turns: ChatTurn[] }>("chat/history")
      .then((r) => setTurns(r.turns || []))
      .catch(() => {});
  }, []);

  const submitQuestion = async (qText: string) => {
    const cleaned = qText.trim();
    if (!cleaned || asking) return;
    setAsking(true);
    setError("");
    setQuestion("");
    try {
      const res = await v2Request<ChatTurn>("chat", {
        method: "POST",
        body: { question: cleaned },
      });
      setTurns((prev) => [...prev, { ...res, question: cleaned }]);
    } catch (e: any) {
      setError(e.message || "Advisor chat failed");
    } finally {
      setAsking(false);
    }
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    submitQuestion(question);
  };

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      {/* LEFT 7 COLS: CONVERSATIONAL GEMINI PERSONAL INVESTMENT ADVISOR */}
      <section className="flex flex-col rounded-2xl border border-[#d9e1d6] bg-white shadow-2xs lg:col-span-7">
        <div className="border-b border-[#e7ece4] px-5 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="grid h-8 w-8 place-items-center rounded-xl bg-[#eaf1ec] text-[#233f32]">
                <MessageSquare size={16} />
              </span>
              <div>
                <h2 className="text-[16px] font-semibold text-[#1b2e24]">
                  Ask Your Personal Investment Advisor
                </h2>
                <p className="text-xs text-[#6a776e]">
                  Grounded in your live Groww lots, Indian STCG/LTCG math, and the unrestricted stock & ETF radar.
                </p>
              </div>
            </div>
            <span className="rounded-full bg-[#eef3ec] px-2.5 py-0.5 text-[11px] font-semibold text-[#233f32]">
              {overview.credentials.gemini_configured ? "Gemini Active" : "Local Math Mode"}
            </span>
          </div>
        </div>

        <div className="max-h-[540px] min-h-[340px] flex-1 space-y-4 overflow-y-auto p-5">
          {turns.length === 0 && !asking && (
            <div className="rounded-xl border border-dashed border-[#d8e0d5] bg-[#fafbf8] p-5">
              <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-[#233f32]">
                <Sparkles size={14} /> Ask anything about your portfolio, a stock, an ETF, or taxes:
              </div>
              <div className="grid grid-cols-1 gap-2 pt-1">
                {STARTER_QUESTIONS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => submitQuestion(q)}
                    className="rounded-xl border border-[#dce3d8] bg-white px-3.5 py-2.5 text-left text-xs font-medium text-[#24372e] transition hover:border-[#9eb4a5] hover:bg-[#f3f7f1]"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )}

          {turns.map((t, idx) => (
            <div key={idx} className="space-y-2.5">
              <div className="ml-auto max-w-[85%] rounded-2xl rounded-tr-sm bg-[#233f32] px-4 py-2.5 text-xs text-white">
                {t.question}
              </div>

              <div className="rounded-2xl rounded-tl-sm border border-[#e2e7df] bg-[#fafbf8] p-4 text-xs leading-relaxed text-[#22352b]">
                <div className="mb-1.5 flex items-center justify-between text-[10px] uppercase tracking-wider text-[#6f7c73]">
                  <span>Personal Advisor · {t.mode || "Gemini"}</span>
                  {t.cost_inr != null && t.cost_inr > 0 && (
                    <span>Cost: ₹{t.cost_inr.toFixed(3)}</span>
                  )}
                </div>

                <div className="whitespace-pre-line text-[13px] text-[#1e3127]">
                  {t.answer}
                </div>

                {t.key_takeaways && t.key_takeaways.length > 0 && (
                  <ul className="mt-3 space-y-1 rounded-xl bg-white p-3 border border-[#e6ece3]">
                    {t.key_takeaways.map((k, ki) => (
                      <li key={ki} className="flex gap-2 text-xs font-medium text-[#233f32]">
                        <span>✓</span>
                        <span>{k}</span>
                      </li>
                    ))}
                  </ul>
                )}

                {t.simulations && t.simulations.length > 0 && (
                  <div className="mt-3 rounded-xl border border-emerald-200 bg-emerald-50/50 p-3 tabular-nums">
                    {t.simulations.map((s: any, si: number) => (
                      <div key={si} className="flex flex-wrap items-center justify-between gap-2 text-xs">
                        <span>
                          <strong>
                            {s.incumbent_symbol} → {s.challenger_symbol}
                          </strong>{" "}
                          (Tax+Fees: {formatINR(s.total_friction_inr)})
                        </span>
                        <span className="font-semibold text-emerald-900">
                          3Y Net Delta: {formatSignedINR(s.net_3y_advantage_inr)}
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
                        className="rounded-full border border-[#d6ded3] bg-white px-2.5 py-1 text-[11px] text-[#354c3f] hover:bg-[#edf2ea]"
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
            <div className="rounded-2xl border border-[#e2e7df] bg-[#fafbf8] p-4 text-xs text-[#54635a]">
              Running exact FIFO tax/switch math & consulting Gemini...
            </div>
          )}
          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
              {error}
            </div>
          )}
        </div>

        <form
          onSubmit={onSubmit}
          className="flex gap-2 border-t border-[#e7ece4] bg-[#fafbf8] p-4 rounded-b-2xl"
        >
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask e.g. 'Should I sell WEAKCO to buy TRENT?' or 'What if I trim 30% of X?'"
            className="flex-1 rounded-xl border border-[#d4ddd1] bg-white px-3.5 py-2.5 text-xs text-[#1c2e24]"
          />
          <button
            type="submit"
            disabled={asking || !question.trim()}
            className="inline-flex items-center gap-1 rounded-xl bg-[#233f32] px-4 py-2.5 text-xs font-semibold text-white hover:bg-[#172b22]"
          >
            Ask <ArrowUpRight size={15} />
          </button>
        </form>
      </section>

      {/* RIGHT 5 COLS: PAST REVIEWS & HINDSIGHT SCORECARD */}
      <div className="space-y-6 lg:col-span-5">
        <section className="rounded-2xl border border-[#d9e1d6] bg-white p-5 shadow-2xs">
          <div className="mb-3 flex items-center gap-2">
            <History size={16} className="text-[#3f6250]" />
            <h2 className="text-[15px] font-semibold text-[#1b2e24]">
              Review Journal ({overview.review_history.length})
            </h2>
          </div>

          {overview.review_history.length === 0 ? (
            <p className="text-xs text-[#6d7a71]">
              No reviews recorded yet. Click <strong>Run Review</strong> in the top bar to generate your first CIO review.
            </p>
          ) : (
            <div className="space-y-3 max-h-[300px] overflow-y-auto pr-1">
              {overview.review_history.map((r) => (
                <div
                  key={r.id}
                  className="rounded-xl border border-[#e5eae2] bg-[#fafbf8] p-3.5 text-xs"
                >
                  <div className="mb-1 flex items-center justify-between text-[11px] text-[#6d7a71]">
                    <span>
                      {formatRelativeTime(r.event_time)} ·{" "}
                      <span className="uppercase">{r.trigger}</span>
                    </span>
                    <span className="rounded-full bg-[#e9f0e8] px-2 py-0.5 font-semibold text-[#233f32]">
                      {r.actions_count === 0
                        ? "Hold All"
                        : `${r.actions_count} Action(s)`}
                    </span>
                  </div>
                  <div className="font-semibold text-[#1d3026]">
                    {r.headline || r.verdict_code}
                  </div>
                  {r.executive_letter && (
                    <p className="mt-1 line-clamp-3 text-[#4d5d53]">
                      {r.executive_letter}
                    </p>
                  )}
                  <div className="mt-2 flex justify-between text-[11px] text-[#6d7a71] tabular-nums">
                    <span>
                      Friction avoided: {formatINR(r.churn_and_tax_saved_inr)}
                    </span>
                    <span>AI cost: ₹{Number(r.cost_inr || 0).toFixed(2)}</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* HINDSIGHT OUTCOME TRACKER */}
        <section className="rounded-2xl border border-[#d9e1d6] bg-white p-5 shadow-2xs">
          <div className="mb-2 flex items-center gap-2">
            <Clock size={16} className="text-[#3f6250]" />
            <h2 className="text-[15px] font-semibold text-[#1b2e24]">
              Your Decisions & Hindsight Outcomes
            </h2>
          </div>
          <p className="mb-3 text-xs text-[#6d7a71]">
            Tracks every recommendation you executed or skipped and how the stock performed afterward.
          </p>

          {overview.hindsight.length === 0 ? (
            <p className="text-xs text-[#758279]">
              Mark any recommendation as <strong>Done on Groww</strong> or <strong>Skip</strong> to start tracking hindsight alpha.
            </p>
          ) : (
            <div className="space-y-2.5 max-h-[240px] overflow-y-auto">
              {overview.hindsight.map((h, i) => (
                <div
                  key={i}
                  onClick={() => h.symbol && onInspectSymbol(h.symbol)}
                  className="cursor-pointer rounded-xl border border-[#e6ebe3] bg-[#fafbf8] p-3 text-xs hover:bg-[#f2f6ef]"
                >
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-[#1e3127]">
                      {h.headline || h.symbol || h.action_id}
                    </span>
                    <span className="rounded-full bg-white border border-[#dce3d8] px-2 py-0.5 text-[10px] font-semibold uppercase">
                      {h.status.replaceAll("_", " ")}
                    </span>
                  </div>
                  {h.note && (
                    <p className="mt-1 text-[11px] text-[#5c6b61]">
                      Note: &ldquo;{h.note}&rdquo;
                    </p>
                  )}
                  {h.return_since_decision != null && (
                    <div className="mt-1.5 text-[11px] tabular-nums">
                      Price move since decision:{" "}
                      <strong
                        className={
                          h.return_since_decision >= 0
                            ? "text-emerald-700"
                            : "text-rose-700"
                        }
                      >
                        {formatPct(h.return_since_decision, true)}
                      </strong>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

"use client";
import { Cpu } from "lucide-react";
import type { AgentCallDetail } from "../../lib/v2-types";

const STANCE_STYLES: Record<string, { border: string; bg: string; label: string }> = {
  bullish: {
    border: "border-l-emerald-500 border-emerald-200/80",
    bg: "bg-emerald-50/40",
    label: "text-emerald-800",
  },
  bearish: {
    border: "border-l-rose-500 border-rose-200/80",
    bg: "bg-rose-50/40",
    label: "text-rose-800",
  },
  neutral: {
    border: "border-l-sky-500 border-sky-200/80",
    bg: "bg-sky-50/40",
    label: "text-sky-800",
  },
  decision: {
    border: "border-l-indigo-500 border-indigo-200/80",
    bg: "bg-indigo-50/40",
    label: "text-indigo-800",
  },
};

export function RoleOutputBlocks({
  call,
  activeRole,
}: {
  call: AgentCallDetail;
  activeRole?: string | null;
}) {
  const tm = call.technical_meta;
  const outputs = call.role_outputs || [];
  const isFourRole = outputs.length >= 4;

  return (
    <div className="space-y-2.5">
      {/* Technical Execution Spec Strip */}
      {tm && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg bg-slate-900 px-3 py-2 text-[10px] font-medium text-slate-200 tabular-nums">
          <span className="inline-flex items-center gap-1 font-bold text-emerald-400">
            <Cpu size={11} /> {tm.execution_mode}
          </span>
          <span className="text-slate-500">|</span>
          <span>
            Schema: <code className="text-white">{tm.schema_name}</code>
          </span>
          <span className="text-slate-500">|</span>
          <span>
            Throughput: <strong className="text-white">{tm.tokens_per_sec.toFixed(1)} tok/s</strong>
          </span>
          <span className="text-slate-500">|</span>
          <span>
            Tokens:{" "}
            <strong className="text-white">
              {tm.input_tokens.toLocaleString()} in / {tm.output_tokens.toLocaleString()} out
            </strong>{" "}
            <span className="text-slate-400">({tm.total_tokens.toLocaleString()})</span>
          </span>
          <span className="text-slate-500">|</span>
          <span>
            Cost: <strong className="text-emerald-300">₹{tm.cost_inr.toFixed(3)}</strong>{" "}
            <span className="text-slate-400">(${tm.cost_usd.toFixed(5)})</span>
          </span>
        </div>
      )}

      {/* Per-Role Output Cards */}
      {outputs.length > 0 ? (
        <div className="space-y-1.5">
          <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
            What Each Role Said ({outputs.length} {outputs.length === 1 ? "Role" : "Roles"})
          </div>
          <div className={`grid grid-cols-1 gap-2 ${isFourRole ? "sm:grid-cols-2" : ""}`}>
            {outputs.map((item) => {
              const st = STANCE_STYLES[item.stance] || STANCE_STYLES.neutral;
              const isFocus = Boolean(activeRole && activeRole === item.role);
              return (
                <div
                  key={item.role}
                  className={`rounded-lg border border-l-[3px] p-2.5 text-[11px] ${st.border} ${st.bg} ${
                    isFocus ? "ring-2 ring-indigo-500/70" : ""
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-1">
                    <span className={`font-bold ${st.label}`}>{item.role}</span>
                    {isFocus && (
                      <span className="rounded bg-indigo-600 px-1.5 py-0.5 text-[9px] font-bold uppercase text-white">
                        Inspected Role
                      </span>
                    )}
                  </div>
                  <p className="mt-1 leading-relaxed text-slate-700">{item.statement}</p>
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        call.role_output && (
          <div className="rounded-lg border border-indigo-100 bg-indigo-50/40 p-2.5 text-xs">
            <div className="text-[10px] font-bold uppercase tracking-wider text-indigo-700">
              Role Output
            </div>
            <p className="mt-0.5 whitespace-pre-line leading-relaxed text-slate-800">
              {call.role_output}
            </p>
          </div>
        )
      )}
    </div>
  );
}

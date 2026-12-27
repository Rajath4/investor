"use client";
import { Calculator, Layers, Sparkles } from "lucide-react";

export type EngineMode = "deterministic" | "ai" | "hybrid";

const MODE_META: Record<
  EngineMode,
  {
    label: string;
    compactLabel: string;
    cls: string;
    title: string;
    Icon: typeof Calculator;
  }
> = {
  deterministic: {
    label: "Deterministic · ₹0",
    compactLabel: "Math · ₹0",
    cls: "border-emerald-200 bg-emerald-50 text-emerald-800",
    title: "Pure deterministic math, tax & forensic rules (₹0, reproducible)",
    Icon: Calculator,
  },
  ai: {
    label: "Gemini AI",
    compactLabel: "Gemini AI",
    cls: "border-indigo-200 bg-indigo-50 text-indigo-800",
    title: "Powered by Gemini LLM reasoning",
    Icon: Sparkles,
  },
  hybrid: {
    label: "Hybrid · AI + Math",
    compactLabel: "AI + Math",
    cls: "border-violet-200 bg-violet-50 text-violet-800",
    title: "Combines Gemini AI judgment with deterministic math, tax & forensic rules",
    Icon: Layers,
  },
};

export function EngineModeBadge({
  mode,
  compact = false,
  title,
}: {
  mode: EngineMode;
  compact?: boolean;
  title?: string;
}) {
  const m = MODE_META[mode];
  const Icon = m.Icon;
  return (
    <span
      title={title || m.title}
      className={`inline-flex shrink-0 items-center gap-1 rounded-md border px-1.5 py-0.5 text-[10px] font-bold leading-none whitespace-nowrap ${m.cls}`}
    >
      <Icon size={10} className="shrink-0" />
      {compact ? m.compactLabel : m.label}
    </span>
  );
}

export function EngineModeLegend() {
  return (
    <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
      <span className="font-bold uppercase tracking-wider text-slate-400">
        Approach:
      </span>
      <EngineModeBadge mode="deterministic" />
      <EngineModeBadge mode="ai" />
      <EngineModeBadge mode="hybrid" />
    </div>
  );
}

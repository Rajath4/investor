"use client";
import type { GeminiModelOption, ThinkingLevel } from "../../lib/v2-types";

export const FALLBACK_GEMINI_MODELS: GeminiModelOption[] = [
  { id: "gemini-3.1-flash-lite", label: "Gemini 3.1 Flash Lite (Default)", tier: "low_cost", tier_label: "Fast & Low-Cost", supports_thinking: true, cost_hint: "Very low" },
  { id: "gemini-flash-lite-latest", label: "Gemini Flash-Lite Latest", tier: "low_cost", tier_label: "Fast & Low-Cost", supports_thinking: true, cost_hint: "Very low" },
  { id: "gemini-3.5-flash-lite", label: "Gemini 3.5 Flash Lite", tier: "low_cost", tier_label: "Fast & Low-Cost", supports_thinking: true, cost_hint: "Very low" },
  { id: "gemini-2.5-flash-lite", label: "Gemini 2.5 Flash-Lite", tier: "low_cost", tier_label: "Fast & Low-Cost", supports_thinking: true, cost_hint: "Very low" },
  { id: "gemini-flash-latest", label: "Gemini Flash Latest", tier: "balanced", tier_label: "Balanced Flash", supports_thinking: true, cost_hint: "Low" },
  { id: "gemini-2.5-flash", label: "Gemini 2.5 Flash", tier: "balanced", tier_label: "Balanced Flash", supports_thinking: true, cost_hint: "Low" },
  { id: "gemini-3-flash-preview", label: "Gemini 3 Flash Preview", tier: "balanced", tier_label: "Balanced Flash", supports_thinking: true, cost_hint: "Low" },
  { id: "gemini-3.5-flash", label: "Gemini 3.5 Flash", tier: "balanced", tier_label: "Balanced Flash", supports_thinking: true, cost_hint: "Low" },
  { id: "gemini-3.6-flash", label: "Gemini 3.6 Flash", tier: "balanced", tier_label: "Balanced Flash", supports_thinking: true, cost_hint: "Low" },
  { id: "gemini-3.7-flash", label: "Gemini 3.7 Flash", tier: "balanced", tier_label: "Balanced Flash", supports_thinking: true, cost_hint: "Low" },
  { id: "gemini-3.8-flash", label: "Gemini 3.8 Flash", tier: "balanced", tier_label: "Balanced Flash", supports_thinking: true, cost_hint: "Low" },
  { id: "gemini-2.5-pro", label: "Gemini 2.5 Pro", tier: "deep_thinking", tier_label: "High-End Pro & Deep Thinking", supports_thinking: true, cost_hint: "High" },
  { id: "gemini-3.1-pro-preview", label: "Gemini 3.1 Pro Preview", tier: "deep_thinking", tier_label: "High-End Pro & Deep Thinking", supports_thinking: true, cost_hint: "High" },
  { id: "gemini-pro-latest", label: "Gemini Pro Latest", tier: "deep_thinking", tier_label: "High-End Pro & Deep Thinking", supports_thinking: true, cost_hint: "High" },
  { id: "gemini-4-helium", label: "Gemini 4 Helium", tier: "deep_thinking", tier_label: "High-End Pro & Deep Thinking", supports_thinking: true, cost_hint: "Premium" },
  { id: "gemini-4-carbon", label: "Gemini 4 Carbon", tier: "deep_thinking", tier_label: "High-End Pro & Deep Thinking", supports_thinking: true, cost_hint: "Premium" },
  { id: "gemini-4-hydrogen", label: "Gemini 4 Hydrogen", tier: "deep_thinking", tier_label: "High-End Pro & Deep Thinking", supports_thinking: true, cost_hint: "Premium" },
  { id: "gemini-4-neon", label: "Gemini 4 Neon", tier: "deep_thinking", tier_label: "High-End Pro & Deep Thinking", supports_thinking: true, cost_hint: "Premium" },
  { id: "gemini-4-argon", label: "Gemini 4 Argon", tier: "deep_thinking", tier_label: "High-End Pro & Deep Thinking", supports_thinking: true, cost_hint: "Premium" },
  { id: "deep-research-preview-04-2026", label: "Deep Research Preview (Apr 2026)", tier: "deep_thinking", tier_label: "High-End Pro & Deep Thinking", supports_thinking: true, cost_hint: "Premium" },
  { id: "deep-research-max-preview-04-2026", label: "Deep Research Max Preview (Apr 2026)", tier: "deep_thinking", tier_label: "High-End Pro & Deep Thinking", supports_thinking: true, cost_hint: "Premium" },
];

export const THINKING_LEVEL_OPTIONS: { id: ThinkingLevel; label: string }[] = [
  { id: "off", label: "Off (Fastest & Cheapest)" },
  { id: "low", label: "Low Thinking" },
  { id: "medium", label: "Medium Thinking" },
  { id: "high", label: "High Thinking (Deepest)" },
];

const TIER_ORDER: { key: GeminiModelOption["tier"]; label: string }[] = [
  { key: "low_cost", label: "Fast & Low-Cost" },
  { key: "balanced", label: "Balanced Flash" },
  { key: "deep_thinking", label: "High-End Pro & Deep Thinking" },
];

export function GeminiModelOptGroups({
  models,
}: {
  models?: GeminiModelOption[];
}) {
  const list = models && models.length > 0 ? models : FALLBACK_GEMINI_MODELS;
  return (
    <>
      {TIER_ORDER.map((t) => {
        const items = list.filter((m) => m.tier === t.key);
        if (!items.length) return null;
        return (
          <optgroup key={t.key} label={t.label}>
            {items.map((m) => (
              <option key={m.id} value={m.id}>
                {m.label} ({m.cost_hint})
              </option>
            ))}
          </optgroup>
        );
      })}
    </>
  );
}

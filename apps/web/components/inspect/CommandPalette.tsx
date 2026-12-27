"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Search, X } from "lucide-react";
import { api } from "../../lib/api";

export function CommandPalette({
  open,
  onClose,
  onNavigateTab,
}: {
  open: boolean;
  onClose: () => void;
  onNavigateTab?: (tab: string) => void;
}) {
  const router = useRouter();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<any[]>([]);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    setResults([]);
  }, [open]);

  useEffect(() => {
    if (!open || !query.trim()) {
      setResults([]);
      return;
    }
    const id = setTimeout(() => {
      api<{ results: any[] }>(`search?q=${encodeURIComponent(query)}`)
        .then((res) => setResults(res.results || []))
        .catch(() => setResults([]));
    }, 150);
    return () => clearTimeout(id);
  }, [query, open]);

  if (!open) return null;

  const quickNav = [
    { label: "Overview", hint: "Command Center", tab: "Overview" },
    { label: "Portfolio", hint: "Holdings, Groww CSV & LTCG tax", tab: "Portfolio" },
    { label: "Opportunities", hint: "Screener & hunters", tab: "Opportunities" },
    { label: "Decision journal", hint: "Backtrack & diff past reviews", tab: "Decision journal" },
    { label: "Stress Simulator", hint: "What-if shocks & ETF X-Ray", href: "/simulator" },
    { label: "Data & settings", hint: "Token, AI mode, fees & policy", tab: "Data & settings" },
  ];

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-[#1f2f27]/30 pt-[12vh] backdrop-blur-[1px]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Quick jump palette"
    >
      <div
        className="w-full max-w-[540px] overflow-hidden rounded-xl border border-[#dce4d9] bg-[#fbfcf9] shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2 border-b border-[#e4e8e1] px-4 py-3">
          <Search size={16} className="text-[#7b857e]" />
          <input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Jump to a stock, decision, filing, or page..."
            className="w-full bg-transparent text-sm text-[#24372e] outline-none placeholder:text-[#96a099]"
          />
          <button type="button" onClick={onClose} aria-label="Close palette">
            <X size={16} className="text-[#7b857e]" />
          </button>
        </div>
        <div className="max-h-[360px] overflow-y-auto p-2">
          {results.length > 0 && (
            <div className="mb-2">
              <div className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-[#7b857e]">
                Matches
              </div>
              {results.map((r) => (
                <button
                  key={`${r.type}-${r.id}`}
                  type="button"
                  onClick={() => {
                    onClose();
                    router.push(r.href);
                  }}
                  className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm hover:bg-[#eef2ec]"
                >
                  <div>
                    <div className="font-medium text-[#24372e]">{r.title}</div>
                    <div className="text-xs text-[#7b857e]">{r.subtitle}</div>
                  </div>
                  <span className="rounded bg-[#f0f2e9] px-1.5 py-0.5 text-[10px] uppercase text-[#4e7964]">
                    {r.type}
                  </span>
                </button>
              ))}
            </div>
          )}
          <div className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-[#7b857e]">
            Quick navigation
          </div>
          {quickNav.map((item) => (
            <button
              key={item.label}
              type="button"
              onClick={() => {
                onClose();
                if (item.href) router.push(item.href);
                else if (item.tab && onNavigateTab) onNavigateTab(item.tab);
                else router.push("/");
              }}
              className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm hover:bg-[#eef2ec]"
            >
              <span className="font-medium text-[#24372e]">{item.label}</span>
              <span className="text-xs text-[#7b857e]">{item.hint}</span>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}

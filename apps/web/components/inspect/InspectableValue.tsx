"use client";
import type { ReactNode } from "react";
import type { TraceTarget } from "../../lib/api";

export function InspectableValue({
  children,
  target,
  onInspect,
  title = "Click to inspect formula, lots & raw audit trail",
  className = "",
}: {
  children: ReactNode;
  target: TraceTarget;
  onInspect: (target: TraceTarget) => void;
  title?: string;
  className?: string;
}) {
  return (
    <button
      type="button"
      onClick={(e) => {
        e.stopPropagation();
        onInspect(target);
      }}
      title={title}
      className={`cursor-pointer border-b border-dotted border-current/40 text-left transition hover:border-solid hover:opacity-80 ${className}`}
    >
      {children}
    </button>
  );
}

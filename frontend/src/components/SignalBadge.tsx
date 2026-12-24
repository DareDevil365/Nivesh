import React from "react";
import type { Action } from "@/lib/research";

const STYLES: Record<Action, { label: string; className: string }> = {
  sell: { label: "Sell signal", className: "bg-negative/20 text-negative border-negative/30" },
  replace: { label: "Out of top list", className: "bg-amber-500/15 text-amber-400 border-amber-500/30" },
  watch: { label: "Near exit", className: "bg-amber-500/15 text-amber-400 border-amber-500/30" },
  hold: { label: "Hold", className: "bg-positive/15 text-positive border-positive/30" },
  unknown: { label: "Can't judge", className: "bg-bg text-mutedText border-border" },
};

export default function SignalBadge({ action }: { action: Action }) {
  const { label, className } = STYLES[action];
  return <span className={`inline-block whitespace-nowrap text-[11px] font-bold px-2 py-0.5 rounded border ${className}`}>{label}</span>;
}

"use client";

import React, { useState } from "react";
import { ExternalLink, FileText, Loader2 } from "lucide-react";
import { api } from "@/lib/api";
import { errorText, Filing, shortDate } from "@/lib/research";

interface Explanation {
  what_happened: string;
  amount_crore: number | null;
  share_of_revenue_pct: number | null;
  other_party: string | null;
  timeline: string | null;
  why_it_matters: string;
  concerns: string[];
}

const LABELS: Record<string, { text: string; className: string } | undefined> = {
  risk: { text: "Warning", className: "bg-negative/20 text-negative" },
  contract: { text: "Order / contract", className: "bg-positive/20 text-positive" },
  results: { text: "Results", className: "bg-primary/25 text-neutralText" },
  deal: { text: "Deal", className: "bg-secondary/20 text-secondary" },
  expansion: { text: "Expansion", className: "bg-positive/20 text-positive" },
  capital: { text: "Dividend / capital", className: "bg-secondary/20 text-secondary" },
};

export function FilingRow({ filing, showCompany = false, status }: { filing: Filing; showCompany?: boolean; status?: React.ReactNode }) {
  const [explanation, setExplanation] = useState<Explanation | null>(null);
  const [state, setState] = useState<"idle" | "loading" | string>("idle");
  const label = LABELS[filing.category];

  const explain = async () => {
    setState("loading");
    try {
      setExplanation(await api.post<Explanation>(`/api/stocks/${encodeURIComponent(filing.symbol)}/filings/${filing.id}/explain`));
      setState("idle");
    } catch (e) {
      setState(errorText(e, "This filing could not be explained right now."));
    }
  };

  return (
    <li className="py-3 space-y-2">
      <div className="flex flex-wrap items-center gap-2 text-[11px]">
        {status}
        {label && <span className={`px-2 py-0.5 rounded font-semibold ${label.className}`}>{label.text}</span>}
        <span className="text-mutedText">{shortDate(filing.published)}</span>
        {showCompany && <span className="font-semibold text-neutralText">{filing.company}</span>}
      </div>
      <p className="text-sm text-neutralText">{filing.kind}</p>
      {(filing.summary || !/has informed the Exchange about/i.test(filing.text)) && (
        <p className="text-xs text-mutedText break-words">{filing.summary ?? filing.text}</p>
      )}
      <div className="flex flex-wrap gap-4 text-xs font-semibold">
        {filing.readable && !explanation && (
          <button onClick={explain} disabled={state === "loading"} className="inline-flex items-center gap-1 text-positive hover:underline disabled:opacity-60">
            {state === "loading" ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <FileText className="w-3.5 h-3.5" />}
            {state === "loading" ? "Reading the filing…" : "Explain this filing"}
          </button>
        )}
        {filing.url && (
          <a href={filing.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-mutedText hover:text-neutralText">
            <ExternalLink className="w-3.5 h-3.5" /> Original
          </a>
        )}
      </div>
      {state !== "idle" && state !== "loading" && <p className="text-xs text-negative">{state}</p>}
      {explanation && (
        <div className="bg-bg border border-border rounded-lg p-3 space-y-2 text-xs text-neutralText">
          <p>{explanation.what_happened}</p>
          {explanation.amount_crore !== null && (
            <p className="font-semibold">
              Value: ₹{explanation.amount_crore.toLocaleString("en-IN")} crore
              {explanation.share_of_revenue_pct !== null && ` (${explanation.share_of_revenue_pct}% of last year's sales)`}
            </p>
          )}
          {explanation.other_party && <p>With: {explanation.other_party}</p>}
          {explanation.timeline && <p>Timeline: {explanation.timeline}</p>}
          <p>{explanation.why_it_matters}</p>
          {explanation.concerns.length > 0 && (
            <ul className="list-disc pl-4 text-amber-300">{explanation.concerns.map((c) => <li key={c}>{c}</li>)}</ul>
          )}
          <p className="text-mutedText">Written by AI from the filing. Check the original before relying on it.</p>
        </div>
      )}
    </li>
  );
}

export default function FilingsList({ filings, showCompany = false }: { filings: Filing[]; showCompany?: boolean }) {
  return (
    <ul className="divide-y divide-border">
      {filings.map((f) => <FilingRow key={`${f.symbol}-${f.id}`} filing={f} showCompany={showCompany} />)}
    </ul>
  );
}

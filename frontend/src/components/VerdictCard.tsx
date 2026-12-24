"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { errorText, rupees } from "@/lib/research";

interface Valuation {
  status: "cheap" | "fair" | "expensive" | "mixed" | "unknown";
  label: string;
  summary: string;
  checks: { title: string; vote: "cheap" | "fair" | "expensive"; text: string }[];
  usual_price: [number, number] | null;
}

interface Fundamentals {
  status: "strong" | "average" | "weak" | "unknown";
  label: string;
  summary: string;
  checks: { title: string; status: "good" | "neutral" | "bad"; text: string }[];
}

export interface Verdict {
  price: number | null;
  valuation: Valuation;
  fundamentals: Fundamentals;
  note: string | null;
}

const GOOD = "bg-positive/15 text-positive border-positive/30";
const BAD = "bg-negative/20 text-negative border-negative/30";
const MIDDLE = "bg-amber-500/15 text-amber-400 border-amber-500/30";
const PLAIN = "bg-bg text-mutedText border-border";
const TONES: Record<string, string> = {
  cheap: GOOD, strong: GOOD, good: GOOD, expensive: BAD, weak: BAD, bad: BAD, fair: MIDDLE, mixed: MIDDLE, average: MIDDLE, neutral: MIDDLE, unknown: PLAIN,
};
const WORDS: Record<string, string> = { cheap: "Cheap", fair: "Normal", expensive: "Costly", good: "Good", neutral: "OK", bad: "Bad" };

function Badge({ tone, children }: { tone: string; children: React.ReactNode }) {
  return <span className={`inline-block whitespace-nowrap text-[11px] font-bold px-2 py-0.5 rounded border ${TONES[tone]}`}>{children}</span>;
}

export const ValuationBadge = ({ valuation }: { valuation: Valuation }) => (
  <Badge tone={valuation.status}>{valuation.status === "unknown" ? "Price: can't tell" : valuation.label}</Badge>
);

export const FundamentalsBadge = ({ fundamentals }: { fundamentals: Fundamentals }) => (
  <Badge tone={fundamentals.status}>{fundamentals.status === "unknown" ? "Business: can't tell" : fundamentals.label}</Badge>
);

function Checks({ items }: { items: { title: string; tone: string; text: string }[] }) {
  return (
    <ul className="space-y-2.5">
      {items.map((c) => (
        <li key={c.title} className="flex items-start gap-3 text-xs">
          <span className="w-14 shrink-0"><Badge tone={c.tone}>{WORDS[c.tone]}</Badge></span>
          <span><span className="font-semibold text-neutralText">{c.title}.</span> <span className="text-mutedText">{c.text}</span></span>
        </li>
      ))}
    </ul>
  );
}

export default function VerdictCard({ ticker }: { ticker: string }) {
  const [verdict, setVerdict] = useState<Verdict | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setVerdict(null);
    setError(null);
    api
      .get<Verdict>(`/api/stocks/${encodeURIComponent(ticker)}/verdict`)
      .then((d) => !cancelled && setVerdict(d))
      .catch((e) => !cancelled && setError(errorText(e, "The verdict is unavailable right now.")));
    return () => {
      cancelled = true;
    };
  }, [ticker]);

  if (!verdict) {
    return <p className="bg-bg border border-border rounded-lg p-4 text-xs text-mutedText">{error ?? "Checking the price and the business…"}</p>;
  }
  const { valuation, fundamentals, note } = verdict;
  const [low, high] = valuation.usual_price ?? [null, null];

  return (
    <div className="space-y-3">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <section className="bg-bg border border-border rounded-lg p-4 space-y-3">
          <div className="flex flex-wrap items-center gap-3">
            <h3 className="font-heading font-bold text-sm text-neutralText">Is the price right?</h3>
            <ValuationBadge valuation={valuation} />
          </div>
          <p className="text-xs text-mutedText">{valuation.summary}</p>
          <Checks items={valuation.checks.map((c) => ({ ...c, tone: c.vote }))} />
          {low !== null && high !== null && (
            <p className="text-xs text-neutralText">
              At its usual past valuation the share would cost {low === high ? `about ${rupees(low)}` : `${rupees(low)} to ${rupees(high)}`}. This is not a target price.
            </p>
          )}
        </section>
        <section className="bg-bg border border-border rounded-lg p-4 space-y-3">
          <div className="flex flex-wrap items-center gap-3">
            <h3 className="font-heading font-bold text-sm text-neutralText">Is the business healthy?</h3>
            <FundamentalsBadge fundamentals={fundamentals} />
          </div>
          <p className="text-xs text-mutedText">{fundamentals.summary}</p>
          <Checks items={fundamentals.checks.map((c) => ({ ...c, tone: c.status }))} />
        </section>
      </div>
      {note && <p className="text-xs text-amber-300">{note}</p>}
      <p className="text-xs text-mutedText">Worked out from reported figures by fixed rules. It is an estimate, and it has not been tested as a way to pick stocks. The <Link href="/record" className="text-positive hover:underline">record</Link> is measuring it.</p>
    </div>
  );
}

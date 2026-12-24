"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Check, HelpCircle, X } from "lucide-react";
import { api } from "@/lib/api";
import { errorText } from "@/lib/research";
import SnowflakeChart from "@/components/SnowflakeChart";

interface SnowflakeCheck {
  title: string;
  status: "pass" | "fail" | "unknown";
  figure: string | null;
  needs: string | null;
  text: string;
}

export interface Snowflake {
  overall: number | null;
  out_of: number;
  scored: number;
  passed: number;
  known: number;
  sides: { id: string; label: string; score: number | null; passed: number; known: number; note: string; checks: SnowflakeCheck[] }[];
}

const tone = (score: number | null) =>
  score === null ? "text-mutedText" : score >= 4 ? "text-positive" : score >= 2.5 ? "text-secondary" : "text-negative";

const ICON = {
  pass: <Check className="w-4 h-4 text-positive" aria-label="Passed" />,
  fail: <X className="w-4 h-4 text-negative" aria-label="Failed" />,
  unknown: <HelpCircle className="w-4 h-4 text-mutedText" aria-label="Could not be checked" />,
};

export default function SnowflakeCard({ ticker }: { ticker: string }) {
  const [data, setData] = useState<Snowflake | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<string>("value");

  useEffect(() => {
    let cancelled = false;
    setData(null);
    setError(null);
    api
      .get<Snowflake>(`/api/companies/${encodeURIComponent(ticker)}/snowflake`)
      .then((d) => !cancelled && setData(d))
      .catch((e) => !cancelled && setError(errorText(e, "The Snowflake is unavailable right now.")));
    return () => {
      cancelled = true;
    };
  }, [ticker]);

  const side = data?.sides.find((s) => s.id === open);
  return (
    <section className="bg-surface border border-border rounded-card p-5 space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="font-heading font-bold text-base text-neutralText">Snowflake: the company from five sides</h2>
        {data && (
          <p className="text-sm text-mutedText">
            <span className={`font-heading font-bold text-xl ${tone(data.overall)}`}>{data.overall ?? "—"}</span> / {data.out_of}
            <span className="ml-2 text-xs">average of {data.scored} sides, {data.passed} of {data.known} checks passed</span>
          </p>
        )}
      </div>
      {!data && <p className="text-sm text-mutedText">{error ?? "Working out the scores…"}</p>}
      {data && (
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-5">
          <div className="lg:col-span-2"><SnowflakeChart sides={data.sides} outOf={data.out_of} /></div>
          <div className="lg:col-span-3 space-y-3 min-w-0">
            <div className="grid grid-cols-5 gap-1.5" role="tablist" aria-label="Sides of the Snowflake">
              {data.sides.map((s) => (
                <button
                  key={s.id}
                  role="tab"
                  aria-selected={s.id === open}
                  onClick={() => setOpen(s.id)}
                  className={`rounded-lg border px-1 py-2 text-center transition-colors ${s.id === open ? "border-primary bg-primary/15" : "border-border hover:border-primary/50"}`}
                >
                  <span className="block text-[11px] text-mutedText">{s.label}</span>
                  <span className={`block font-bold text-sm ${tone(s.score)}`}>{s.score ?? "—"}</span>
                </button>
              ))}
            </div>
            {side && (
              <div className="space-y-2">
                <p className="text-xs text-mutedText">{side.note}{side.score !== null && ` ${side.passed} ÷ ${side.known} × ${data.out_of} = ${side.score}.`}</p>
                <ul className="divide-y divide-border">
                  {side.checks.map((c) => (
                    <li key={c.title} className="flex gap-2.5 py-2">
                      <span className="shrink-0 mt-0.5">{ICON[c.status]}</span>
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap justify-between gap-x-3 text-xs">
                          <span className="font-semibold text-neutralText">{c.title}</span>
                          <span className="tabular-nums text-neutralText">
                            {c.figure ?? "No figure"}{c.needs && <span className="text-mutedText"> (needs {c.needs})</span>}
                          </span>
                        </div>
                        <p className="text-xs text-mutedText mt-0.5">{c.text}</p>
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>
      )}
      <p className="text-xs text-mutedText">The limits are common rules of thumb. Whether a high score leads to better returns is not known yet; the <Link href="/record" className="text-positive hover:underline">record</Link> is measuring it.</p>
    </section>
  );
}

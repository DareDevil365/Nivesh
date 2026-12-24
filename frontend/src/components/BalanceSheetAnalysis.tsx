"use client";

import React, { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { errorText } from "@/lib/research";

interface Check {
  available: boolean;
  reason?: string | null;
  checked?: number;
  matched?: number;
  latest_year_covered?: boolean;
  mismatches?: { date: string; field: string; main: number; second: number }[];
}

type Row = { date: string } & Record<string, number | null | string>;

interface Analysis {
  available: boolean;
  reason?: string;
  currency: string;
  findings: { status: "good" | "bad" | "neutral"; title: string; text: string }[];
  table: Row[];
  sources: { official: Check; second: Check };
}

const FIELDS: Record<string, string> = {
  revenue: "Sales",
  net_income: "Net profit",
  operating_cash_flow: "Operating cash",
  free_cash_flow: "Free cash flow",
  total_assets: "Total assets",
  total_liabilities: "Total liabilities",
  equity: "Shareholders' money",
  current_assets: "Short-term assets",
  current_liabilities: "Short-term dues",
  receivables: "Owed by customers",
  inventory: "Inventory",
  pretax_income: "Profit before tax",
  interest: "Interest",
  depreciation: "Wear and tear",
};

const TONE = { good: "border-positive/40", bad: "border-negative/50", neutral: "border-border" };
const TONE_TEXT = { good: "text-positive", bad: "text-negative", neutral: "text-neutralText" };

function SourceCheck({ title, check, unit }: { title: string; check: Check; unit: string }) {
  const crore = (v: number) => (v / 1e7).toLocaleString("en-IN", { maximumFractionDigits: 0 });
  return (
    <div className="bg-bg border border-border rounded-lg p-4 space-y-1.5 text-xs">
      <p className="font-semibold text-neutralText">{title}</p>
      {!check.available ? (
        <p className="text-mutedText">Not checked. {check.reason}</p>
      ) : (
        <>
          <p className={check.matched === check.checked ? "text-positive" : "text-amber-400"}>
            {check.matched} of {check.checked} figures match within 2%.
          </p>
          {!check.latest_year_covered && <p className="text-mutedText">It does not cover the latest year.</p>}
          {!!check.mismatches?.length && (
            <details className="text-mutedText">
              <summary className="cursor-pointer">Show the {check.mismatches.length} that differ ({unit})</summary>
              <ul className="pt-1.5 space-y-1">
                {check.mismatches.map((m) => (
                  <li key={m.date + m.field}>
                    {FIELDS[m.field]}, {m.date.slice(0, 4)}: shown {crore(m.main)}, other source {crore(m.second)}
                  </li>
                ))}
              </ul>
            </details>
          )}
        </>
      )}
    </div>
  );
}

export default function BalanceSheetAnalysis({ ticker }: { ticker: string }) {
  const [data, setData] = useState<Analysis | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    setError(null);
    api
      .get<Analysis>(`/api/stocks/${encodeURIComponent(ticker)}/balance-sheet`)
      .then((d) => !cancelled && setData(d))
      .catch((e) => !cancelled && setError(errorText(e, "The balance sheet is unavailable right now.")));
    return () => {
      cancelled = true;
    };
  }, [ticker]);

  if (error) return <p className="text-sm text-negative">{error}</p>;
  if (!data) return <p className="text-sm text-mutedText">Reading the balance sheet and checking it against other sources…</p>;
  if (!data.available) return <p className="text-sm text-mutedText">{data.reason}</p>;

  const mismatched = new Set((data.sources.official.mismatches ?? []).map((m) => m.date + m.field));
  const unit = data.currency === "INR" ? "₹ crore" : `${data.currency}, tens of millions`;

  return (
    <div className="space-y-6">
      {data.findings.length > 0 && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {data.findings.map((f) => (
            <div key={f.title} className={`bg-bg border rounded-lg p-4 space-y-1 ${TONE[f.status]}`}>
              <p className={`text-xs font-semibold ${TONE_TEXT[f.status]}`}>{f.title}</p>
              <p className="text-sm text-neutralText">{f.text}</p>
            </div>
          ))}
        </div>
      )}
      <div className="overflow-x-auto">
        <table className="w-full text-xs min-w-[560px]">
          <caption className="text-left text-mutedText pb-2">Yearly figures in ₹ crore. A * means the company&apos;s NSE filing shows a different number.</caption>
          <thead>
            <tr className="border-b border-border text-mutedText">
              <th className="text-left py-2 pr-3 font-semibold">Year ended</th>
              {data.table.map((r) => <th key={r.date} className="text-right py-2 px-3 font-semibold">{r.date}</th>)}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {Object.entries(FIELDS).map(([field, label]) => (
              <tr key={field}>
                <td className="py-2 pr-3 text-mutedText">{label}</td>
                {data.table.map((r) => {
                  const value = r[field] as number | null | undefined;
                  return (
                    <td key={r.date} className="py-2 px-3 text-right tabular-nums text-neutralText">
                      {value == null ? "—" : value.toLocaleString("en-IN", { maximumFractionDigits: 0 })}
                      {mismatched.has(r.date + field) && <span className="text-amber-400"> *</span>}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <SourceCheck title="Against the company's own NSE filing" check={data.sources.official} unit={unit} />
        <SourceCheck title="Against the AC financial API (rechecked now)" check={data.sources.second} unit={unit} />
      </div>
    </div>
  );
}

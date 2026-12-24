"use client";

import React, { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { errorText, shortDate, signed } from "@/lib/research";

type Cost = "running" | "interest" | "depreciation" | "tax";

interface Year {
  date: string;
  revenue: number;
  net_income: number;
  from_ac: string[];
  net_margin: number | null;
  operating_margin: number | null;
  roe: number | null;
  asset_turns: number | null;
  leverage: number | null;
  cash_backing: number | null;
  per_100: Record<Cost, number> | null;
}

interface Analysis {
  financial: boolean;
  years: Year[];
  growth: { years: number; revenue: number | null; net_income: number | null } | null;
  change: { label: string; amount: number }[] | null;
  ac: { used: boolean; reason: string | null; checked?: number; matched?: number; latest?: string | null; months_old?: number | null; behind?: boolean; rejected?: string[]; added_years?: string[] };
}

const crore = (v: number) => `${v < 0 ? "−" : ""}₹${Math.abs(v).toLocaleString("en-IN", { maximumFractionDigits: 0 })} cr`;
const show = (v: number | null, unit: string) => (v === null ? "—" : `${v}${unit}`);

const ROWS: { label: string; cell: (y: Year) => string; from?: string }[] = [
  { label: "Sales", cell: (y) => crore(y.revenue), from: "revenue" },
  { label: "Net profit", cell: (y) => crore(y.net_income), from: "net_income" },
  { label: "Profit kept from ₹100 of sales", cell: (y) => show(y.net_margin, "%") },
  { label: "Profit before interest and tax, from ₹100 of sales", cell: (y) => show(y.operating_margin, "%") },
  { label: "Return on equity", cell: (y) => show(y.roe, "%"), from: "equity" },
  { label: "Sales for each ₹1 of assets", cell: (y) => (y.asset_turns === null ? "—" : `₹${y.asset_turns}`), from: "total_assets" },
  { label: "Assets for each ₹1 of owners' money", cell: (y) => (y.leverage === null ? "—" : `₹${y.leverage}`), from: "total_assets" },
  { label: "Operating cash for ₹100 of profit", cell: (y) => (y.cash_backing === null ? "—" : `₹${y.cash_backing}`), from: "operating_cash_flow" },
];

const COSTS: [Cost, string][] = [["running", "Running costs"], ["interest", "Interest"], ["depreciation", "Wear and tear"], ["tax", "Tax and other"]];

export default function ProfitAnalysis({ ticker }: { ticker: string }) {
  const [data, setData] = useState<Analysis | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    setError(null);
    api
      .get<Analysis>(`/api/stocks/${encodeURIComponent(ticker)}/profit-analysis`)
      .then((d) => !cancelled && setData(d))
      .catch((e) => !cancelled && setError(errorText(e, "The profit analysis is unavailable right now.")));
    return () => {
      cancelled = true;
    };
  }, [ticker]);

  if (!data) return <p className="text-sm text-mutedText">{error ?? "Working out where the money goes…"}</p>;
  const latest = data.years[data.years.length - 1];
  const { ac } = data;
  return (
    <section className="space-y-5">
      <h3 className="font-heading font-bold text-base text-neutralText">Profit analysis</h3>
      {data.growth && (data.growth.revenue !== null || data.growth.net_income !== null) && (
        <p className="text-sm text-neutralText">
          Over {data.growth.years} years
          {data.growth.revenue !== null && ` sales changed ${signed(data.growth.revenue)} a year`}
          {data.growth.revenue !== null && data.growth.net_income !== null && " and"}
          {data.growth.net_income !== null && ` profit ${signed(data.growth.net_income)} a year`}.
        </p>
      )}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-start">
        {latest.per_100 && (
          <div className="bg-bg border border-border rounded-lg p-4 space-y-2 text-xs">
            <h4 className="font-semibold text-neutralText">Where ₹100 of sales went, year to {shortDate(latest.date)}</h4>
            {COSTS.map(([key, label]) => (
              <p key={key} className="flex justify-between"><span className="text-mutedText">{label}</span><span className="tabular-nums text-neutralText">₹{latest.per_100![key]}</span></p>
            ))}
            <p className="flex justify-between border-t border-border pt-2 font-semibold"><span className="text-neutralText">Left as profit</span><span className="tabular-nums text-neutralText">₹{latest.net_margin}</span></p>
          </div>
        )}
        {data.change && (
          <div className="bg-bg border border-border rounded-lg p-4 space-y-2 text-xs">
            <h4 className="font-semibold text-neutralText">Why profit changed from the year before</h4>
            {data.change.map((c) => (
              <p key={c.label} className="flex justify-between"><span className="text-mutedText">{c.label}</span><span className={`tabular-nums ${c.amount < 0 ? "text-negative" : "text-positive"}`}>{c.amount > 0 && "+"}{crore(c.amount)}</span></p>
            ))}
            <p className="text-mutedText border-t border-border pt-2">A cost helps profit when it takes a smaller share of sales than the year before.</p>
          </div>
        )}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] text-xs text-left">
          <thead><tr className="border-b border-border text-mutedText"><th className="py-2 pr-3 font-semibold">Year to March</th>{data.years.map((y) => <th key={y.date} className="py-2 px-2 text-right font-semibold">{y.date.slice(0, 4)}</th>)}</tr></thead>
          <tbody className="divide-y divide-border tabular-nums">
            {ROWS.map((row) => (
              <tr key={row.label}>
                <td className="py-2 pr-3 text-mutedText">{row.label}</td>
                {data.years.map((y) => (
                  <td key={y.date} className="py-2 px-2 text-right text-neutralText whitespace-nowrap">
                    {row.cell(y)}{row.from && y.from_ac.includes(row.from) && <span className="text-secondary" title="From the AC data">*</span>}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-mutedText">
        {ac.reason
          ? `AC data: not used. ${ac.reason}`
          : `AC data, asked again just now: ${ac.matched} of ${ac.checked} figures match Yahoo within 2%. Its latest year ends ${shortDate(ac.latest ?? null)}, ${ac.months_old} months ago${ac.behind ? ", so it is behind Yahoo" : ""}. ${ac.used ? "Figures marked * come from it, only on lines where it agreed with Yahoo every time." : "It added nothing here."}`}
      </p>
    </section>
  );
}

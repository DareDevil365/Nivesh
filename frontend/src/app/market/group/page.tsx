"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/lib/api";
import { errorText, signed } from "@/lib/research";
import { Change } from "@/components/WhyMovingCard";
import GroupTable, { Group, GroupKind } from "@/components/GroupTable";

interface Company {
  ticker: string;
  name: string;
  industry: string;
  market_cap: number;
  day_change_pct: number | null;
  month: number | null;
  year: number | null;
  revenue_growth: number | null;
  eps_growth: number | null;
  pe: number | null;
  roe: number | null;
  debt_equity: number | null;
}

interface Detail {
  kind: GroupKind;
  summary: Group;
  market: Group;
  companies: Company[];
  parts: Group[];
  chart: { date: string; group: number; nifty: number }[];
}

type Key = "market_cap" | "month" | "year" | "revenue_growth" | "eps_growth" | "pe" | "roe" | "debt_equity";
const COLUMNS: { key: Key; label: string; change?: boolean; unit?: string; lowFirst?: boolean }[] = [
  { key: "month", label: "Month", change: true }, { key: "year", label: "Year", change: true }, { key: "revenue_growth", label: "Sales growth", change: true },
  { key: "eps_growth", label: "Profit growth", change: true }, { key: "pe", label: "P/E", lowFirst: true }, { key: "roe", label: "Return on equity", unit: "%" }, { key: "debt_equity", label: "Debt / equity", lowFirst: true },
];
const FACTS: { key: keyof Group; label: string; change?: boolean; unit?: string }[] = [
  { key: "sales_growth", label: "Sales growth, last 12 months", change: true }, { key: "profit_growth", label: "Profit growth, last 12 months", change: true }, { key: "year", label: "Price change in a year", change: true },
  { key: "pe", label: "P/E" }, { key: "roe", label: "Return on equity", unit: "%" }, { key: "debt_equity", label: "Debt / equity" },
];
const PAGE = 25;

/** What stands out against the whole market, in words. */
function reading({ summary: s, market: m }: Detail): string[] {
  const lines: string[] = [];
  const compare = (a: number | null, b: number | null, gap: number, more: string, less: string) => {
    if (a !== null && b !== null && Math.abs(a - b) >= gap) lines.push(a > b ? more : less);
  };
  compare(s.sales_growth, m.sales_growth, 3, "Sales are growing faster than in the whole market.", "Sales are growing slower than in the whole market.");
  compare(s.profit_growth, m.profit_growth, 5, "Profits are growing faster than in the whole market.", "Profits are growing slower than in the whole market.");
  compare(s.year, m.year, 5, "Its shares have done better than the market over a year.", "Its shares have done worse than the market over a year.");
  if (s.pe !== null && m.pe !== null) {
    if (s.pe >= m.pe * 1.25) lines.push("It costs more for each rupee of profit than the market.");
    if (s.pe <= m.pe * 0.8) lines.push("It costs less for each rupee of profit than the market.");
  }
  return lines;
}

function GroupView() {
  const params = useSearchParams();
  const kind = params.get("kind") ?? "sector";
  const name = params.get("name") ?? "";
  const [data, setData] = useState<Detail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [sort, setSort] = useState<Key>("market_cap");
  const [down, setDown] = useState(true);
  const [count, setCount] = useState(PAGE);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    setError(null);
    setCount(PAGE);
    api.get<Detail>(`/api/market/group?kind=${encodeURIComponent(kind)}&name=${encodeURIComponent(name)}`).then((d) => !cancelled && setData(d)).catch((e) => !cancelled && setError(errorText(e, "This group is unavailable right now.")));
    return () => {
      cancelled = true;
    };
  }, [kind, name]);

  const choose = (key: Key, lowFirst = false) => {
    setDown(sort === key ? !down : !lowFirst);
    setSort(key);
  };
  const companies = [...(data?.companies ?? [])].sort((a, b) => {
    const [x, y] = [a[sort], b[sort]];
    if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1;
    return down ? y - x : x - y;
  });
  const lines = data ? reading(data) : [];
  const last = data?.chart[data.chart.length - 1];

  return (
    <div className="space-y-6">
      <Link href="/market" className="text-sm font-semibold text-positive hover:underline">All sectors and industries</Link>
      <header className="space-y-2 max-w-3xl">
        <h1 className="font-heading font-bold text-2xl md:text-3xl text-neutralText">{name}</h1>
        {data && <p className="text-sm text-mutedText">{data.summary.count} companies worth ₹{(data.summary.market_cap / 1e12).toFixed(1)} lakh crore. Today {data.summary.rising} are up and {data.summary.falling} down.</p>}
      </header>
      {error && <p role="alert" className="text-sm text-negative">{error}</p>}
      {!data && !error && <p className="text-sm text-mutedText">Loading…</p>}
      {data && (
        <>
          <section className="bg-surface border border-border rounded-card p-5 space-y-4">
            <h2 className="font-heading font-bold text-lg text-neutralText">Against the whole market</h2>
            {lines.length > 0 && <ul className="list-disc pl-5 space-y-1 text-sm text-neutralText">{lines.map((l) => <li key={l}>{l}</li>)}</ul>}
            <dl className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-4">
              {FACTS.map((f) => {
                const [own, all] = [data.summary[f.key] as number | null, data.market[f.key] as number | null];
                return (
                  <div key={f.key}>
                    <dt className="text-xs text-mutedText">{f.label}</dt>
                    <dd className="text-lg font-semibold tabular-nums text-neutralText">{f.change ? <Change value={own} /> : own === null ? "—" : `${own}${f.unit ?? ""}`}</dd>
                    <dd className="text-xs text-mutedText">Market {all === null ? "—" : f.change ? signed(all) : `${all}${f.unit ?? ""}`}</dd>
                  </div>
                );
              })}
            </dl>
            <p className="text-xs text-mutedText">These are the figures of the middle company.</p>
          </section>

          {last && (
            <section className="bg-surface border border-border rounded-card p-5 space-y-3">
              <h2 className="font-heading font-bold text-lg text-neutralText">₹100 invested three years ago</h2>
              <p className="text-sm text-neutralText">Now ₹{last.group.toFixed(0)} spread equally over this group, and ₹{last.nifty.toFixed(0)} in the Nifty 50.</p>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.chart} margin={{ top: 5, right: 10, bottom: 0, left: -10 }}>
                    <CartesianGrid stroke="#223028" vertical={false} />
                    <XAxis dataKey="date" tick={{ fill: "#8FA096", fontSize: 11 }} minTickGap={40} tickFormatter={(d: string) => new Date(d).toLocaleDateString("en-IN", { month: "short", year: "2-digit" })} />
                    <YAxis tick={{ fill: "#8FA096", fontSize: 11 }} domain={["auto", "auto"]} />
                    <Tooltip contentStyle={{ background: "#121A16", border: "1px solid #223028", fontSize: 12 }} formatter={(v: number, n: string) => [`₹${v.toFixed(0)}`, n]} />
                    <Legend wrapperStyle={{ fontSize: 12 }} />
                    <Line dataKey="group" name="This group" stroke="#2ECC71" strokeWidth={2} dot={false} />
                    <Line dataKey="nifty" name="Nifty 50" stroke="#D4A853" strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <p className="text-xs text-mutedText">Uses the companies listed today, so any that failed on the way are missing and the group looks better than it was.</p>
            </section>
          )}

          {data.parts.length > 1 && (
            <section className="bg-surface border border-border rounded-card p-5 space-y-3">
              <h2 className="font-heading font-bold text-lg text-neutralText">Industries inside it</h2>
              <GroupTable groups={data.parts} kind="industry" />
            </section>
          )}

          <section className="bg-surface border border-border rounded-card p-5 space-y-3">
            <h2 className="font-heading font-bold text-lg text-neutralText">Its companies</h2>
            <p className="text-xs text-mutedText">Largest first. Click a heading to find the leaders and the laggards.</p>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[820px] text-xs text-left">
                <thead><tr className="border-b border-border text-mutedText">
                  <th className="py-2 pr-3 font-semibold">Company</th>
                  <th className="py-2 px-2 text-right font-semibold"><button onClick={() => choose("market_cap")} className="hover:text-neutralText">Size (₹ cr){sort === "market_cap" && (down ? " ↓" : " ↑")}</button></th>
                  {COLUMNS.map((c) => <th key={c.key} className="py-2 px-2 text-right font-semibold"><button onClick={() => choose(c.key, c.lowFirst)} className="hover:text-neutralText">{c.label}{sort === c.key && (down ? " ↓" : " ↑")}</button></th>)}
                </tr></thead>
                <tbody className="divide-y divide-border tabular-nums">
                  {companies.slice(0, count).map((c) => (
                    <tr key={c.ticker}>
                      <td className="py-2 pr-3"><Link href={`/stock/${encodeURIComponent(c.ticker)}`} className="font-semibold text-neutralText hover:text-positive">{c.name}</Link>{kind !== "industry" && <span className="block text-mutedText">{c.industry}</span>}</td>
                      <td className="py-2 px-2 text-right text-neutralText">{Math.round(c.market_cap / 1e7).toLocaleString("en-IN")}</td>
                      {COLUMNS.map((col) => <td key={col.key} className="py-2 px-2 text-right text-neutralText">{col.change ? <Change value={c[col.key]} /> : c[col.key] === null ? "—" : `${c[col.key]}${col.unit ?? ""}`}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {companies.length > count && <button onClick={() => setCount(count + 100)} className="text-xs font-semibold text-positive hover:underline">Show more ({companies.length - count} left)</button>}
          </section>
        </>
      )}
    </div>
  );
}

export default function GroupPage() {
  return <Suspense fallback={<p className="text-sm text-mutedText">Loading…</p>}><GroupView /></Suspense>;
}

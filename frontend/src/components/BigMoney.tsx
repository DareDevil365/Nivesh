"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { errorText, shortDate } from "@/lib/research";
import { Move, MoveText, share } from "@/components/BigHolders";

interface Flow { name: string; net: number; held: number; sum: number; sum_pct: number | null; history: (number | null)[] }
interface Flows { period: string; since: string; count: number; total: number; items: Flow[]; source: string }
interface Investor {
  name: string; kind: string; count: number; value_crore: number; industries: { name: string; pct: number }[];
  shares: { ticker: string; name: string; industry: string; pct: number | null; before: number | null; change: Move; value_crore: number }[];
}
interface Portfolios { investors: Investor[]; read: number; to_read: number; quarter: string | null }

export const crore = (v: number) => `${v < 0 ? "−" : "+"}₹${Math.abs(Math.round(v)).toLocaleString("en-IN")} cr`;
const tone = (v: number) => (v < 0 ? "text-negative" : "text-positive");
const HEAD = "py-2 pr-3 font-semibold";

export function ForeignMoney() {
  const [data, setData] = useState<Flows | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  useEffect(() => {
    api.get<Flows>("/api/market/foreign-money").then(setData).catch((e) => setError(errorText(e, "The foreign investment report is unavailable right now.")));
  }, []);
  const items = data?.items ?? [];
  const shown = all || items.length <= 10 ? items : [...items.slice(0, 5), ...items.slice(-5)];
  return (
    <section className="bg-surface border border-border rounded-card p-5 space-y-4 min-w-0">
      <div>
        <h2 className="card-title">Where foreign funds put their money</h2>
        <p className="text-xs text-mutedText">Shares bought minus shares sold in each industry, from the official report that comes out every two weeks. {data && `Latest: ${data.period}.`} A single large deal can make up most of a figure.</p>
      </div>
      {!data && <p className="text-sm text-mutedText">{error ?? "Loading the report…"}</p>}
      {data && (
        <>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[520px] text-left text-sm">
              <thead><tr className="border-b border-border text-xs text-mutedText"><th className={HEAD}>Industry</th><th className={`${HEAD} text-right`}>Last 2 weeks</th><th className={`${HEAD} text-right`}>Last {data.count * 2 === 12 ? "3 months" : `${data.count} reports`}</th><th className="py-2 text-right font-semibold">Compared with what they own</th></tr></thead>
              <tbody className="divide-y divide-border tabular-nums">
                {shown.map((i) => (
                  <tr key={i.name}><td className="py-2.5 pr-3 font-semibold text-neutralText">{i.name}</td><td className={`py-2.5 pr-3 text-right ${tone(i.net)}`}>{crore(i.net)}</td><td className={`py-2.5 pr-3 text-right ${tone(i.sum)}`}>{crore(i.sum)}</td><td className="py-2.5 text-right text-mutedText">{i.sum_pct === null ? "—" : `${i.sum_pct > 0 ? "+" : ""}${i.sum_pct}%`}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-mutedText">
            {items.length > 10 && <button onClick={() => setAll(!all)} className="font-semibold text-positive hover:underline">{all ? "Show only the most bought and sold" : `Show all ${items.length} industries`}</button>}
            <a href={data.source} target="_blank" rel="noreferrer" className="text-positive hover:underline">Source: NSDL</a>
          </p>
        </>
      )}
    </section>
  );
}

export function BigInvestors() {
  const [data, setData] = useState<Portfolios | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [all, setAll] = useState(false);
  useEffect(() => {
    api.get<Portfolios>("/api/market/investors").then(setData).catch((e) => setError(errorText(e, "The big investors are unavailable right now.")));
  }, []);
  const chosen = data?.investors.find((i) => i.name + i.kind === name) ?? data?.investors[0];
  const shares = chosen ? (all ? chosen.shares : chosen.shares.slice(0, 15)) : [];
  return (
    <section id="big-investors" className="scroll-mt-20 bg-surface border border-border rounded-card p-5 space-y-4 min-w-0">
      <div>
        <h2 className="card-title">What big investors own</h2>
        <p className="text-xs text-mutedText">Built from the shareholding files of the largest companies{data?.quarter && `, as of ${shortDate(data.quarter)}`}. Only holdings above 1% of a company are named, and they come out weeks later. Use it to learn, not to copy trades.</p>
      </div>
      {!data && <p className="text-sm text-mutedText">{error ?? "Loading…"}</p>}
      {data && data.read < data.to_read * 0.95 && <p className="text-xs text-amber-300">Still reading company files: {data.read} of {data.to_read} done. These lists grow until it finishes.</p>}
      {data && !chosen && <p className="text-sm text-mutedText">Not enough files have been read yet. Come back in a few minutes.</p>}
      {data && chosen && (
        <>
          <label className="block text-xs text-mutedText">Investor
            <select value={chosen.name + chosen.kind} onChange={(e) => { setName(e.target.value); setAll(false); }} className="mt-1 block w-full max-w-md rounded-lg border border-border bg-bg px-3 py-2 text-sm text-neutralText">
              {data.investors.map((i) => <option key={i.name + i.kind} value={i.name + i.kind}>{i.name} ({i.kind.toLowerCase()}, {i.count} companies)</option>)}
            </select>
          </label>
          <div className="topic space-y-2">
            <h3 className="sub-title">Industries it owns most</h3>
            <p className="text-sm text-neutralText">{chosen.industries.map((i) => `${i.name} ${i.pct}%`).join(", ")}</p>
          </div>
          <div className="topic space-y-3">
            <h3 className="sub-title">Its largest named holdings</h3>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[600px] text-left text-sm">
                <thead><tr className="border-b border-border text-xs text-mutedText"><th className={HEAD}>Company</th><th className={`${HEAD} text-right`}>Worth today</th><th className={`${HEAD} text-right`}>Owns</th><th className={`${HEAD} text-right`}>Quarter before</th><th className="py-2 font-semibold">Change</th></tr></thead>
                <tbody className="divide-y divide-border tabular-nums">
                  {shares.map((s) => (
                    <tr key={s.ticker}>
                      <td className="py-2.5 pr-3"><Link href={`/stock/${encodeURIComponent(s.ticker)}`} className="font-semibold text-neutralText hover:text-positive">{s.name}</Link><span className="block text-xs text-mutedText">{s.industry}</span></td>
                      <td className="py-2.5 pr-3 text-right text-neutralText">{s.pct === null ? "—" : `₹${s.value_crore.toLocaleString("en-IN")} cr`}</td><td className="py-2.5 pr-3 text-right text-neutralText">{s.pct === null ? "below 1%" : share(s.pct)}</td>
                      <td className="py-2.5 pr-3 text-right text-mutedText">{s.before === null ? "not named" : share(s.before)}</td><td className="py-2.5"><MoveText change={s.change} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {chosen.shares.length > 15 && <button onClick={() => setAll(!all)} className="text-xs font-semibold text-positive hover:underline">{all ? "Show fewer" : `Show all ${chosen.shares.length}`}</button>}
          </div>
        </>
      )}
    </section>
  );
}

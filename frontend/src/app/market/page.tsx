"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { errorText, rupees, shortDate } from "@/lib/research";
import { Change } from "@/components/WhyMovingCard";
import { BigInvestors, ForeignMoney } from "@/components/BigMoney";
import GroupTable, { Group, GroupKind } from "@/components/GroupTable";

interface Index { name: string; last: number; day: number | null; month: number | null; year: number | null; pe: number | null }
interface Mover { ticker: string; name: string; industry: string; current_price: number; day_change_pct: number; month: number | null }
interface Overview {
  indices: Index[];
  themes: Index[];
  flows: { who: string; date: string; net: number }[];
  rising: number;
  falling: number;
  gainers: Mover[];
  losers: Mover[];
  busy: { ticker: string; name: string; times: number; day_change_pct: number | null }[];
  results: { ticker: string; name: string; date: string }[];
}

const KINDS: [GroupKind, string][] = [["sector", "Sectors"], ["industry", "Industries"], ["size", "Company size"]];
const stock = (ticker: string) => `/stock/${encodeURIComponent(ticker)}`;
const Panel = ({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) => (
  <section className="bg-surface border border-border rounded-card p-5 space-y-3 min-w-0">
    <div><h2 className="card-title">{title}</h2>{note && <p className="text-xs text-mutedText mt-0.5">{note}</p>}</div>
    {children}
  </section>
);

function Movers({ items }: { items: Mover[] }) {
  if (!items.length) return <p className="text-sm text-mutedText">None right now.</p>;
  return (
    <ul className="divide-y divide-border text-sm">
      {items.map((m) => (
        <li key={m.ticker} className="flex justify-between gap-3 py-2">
          <div className="min-w-0"><Link href={stock(m.ticker)} className="block truncate font-semibold text-neutralText hover:text-positive">{m.name}</Link><span className="block truncate text-xs text-mutedText">{m.industry}</span></div>
          <div className="text-right shrink-0"><Change value={m.day_change_pct} /><span className="block text-xs text-mutedText">{rupees(m.current_price)}</span></div>
        </li>
      ))}
    </ul>
  );
}

export default function MarketPage() {
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [kind, setKind] = useState<GroupKind>("sector");
  const [groups, setGroups] = useState<Group[] | null>(null);
  const [groupError, setGroupError] = useState<string | null>(null);

  useEffect(() => {
    api.get<Overview>("/api/market/overview").then(setData).catch((e) => setError(errorText(e, "Market data is unavailable. Make sure the backend is running.")));
  }, []);

  useEffect(() => {
    let cancelled = false;
    setGroups(null);
    setGroupError(null);
    api.get<{ items: Group[] }>(`/api/market/groups?kind=${kind}`).then((d) => !cancelled && setGroups(d.items)).catch((e) => !cancelled && setGroupError(errorText(e, "These groups are unavailable right now.")));
    return () => {
      cancelled = true;
    };
  }, [kind]);

  return (
    <div className="space-y-6">
      <header className="space-y-2 max-w-3xl">
        <h1 className="font-heading font-bold text-2xl md:text-3xl text-neutralText">Market</h1>
        <p className="text-sm text-mutedText">What is moving today, where the money is going, and how each sector and industry is growing.</p>
      </header>
      {error && <p role="alert" className="text-sm text-negative">{error}</p>}
      {!data && !error && <p className="text-sm text-mutedText">Collecting market data…</p>}
      {data && (
        <>
          <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
            {data.indices.map((i) => (
              <div key={i.name} className="bg-surface border border-border rounded-card p-4">
                <p className="text-xs text-mutedText">{i.name === "INDIA VIX" ? "Fear gauge (VIX)" : i.name}</p>
                <p className="font-heading font-bold text-neutralText tabular-nums">{i.last.toLocaleString("en-IN", { maximumFractionDigits: 1 })}</p>
                <p className="text-xs"><Change value={i.day} /> <span className="text-mutedText">today</span></p>
                <p className="text-xs"><Change value={i.year} /> <span className="text-mutedText">in a year</span></p>
              </div>
            ))}
          </div>
          <p className="text-sm text-neutralText">
            {data.rising.toLocaleString("en-IN")} stocks are up and {data.falling.toLocaleString("en-IN")} are down.
            {data.flows.map((f) => ` ${f.who} ${f.net >= 0 ? "bought" : "sold"} ${rupees(Math.abs(f.net), 0)} crore net on ${f.date}.`)}
          </p>
        </>
      )}

      <Panel title="Sectors, industries and sizes" note="Click a name to study it. Growth, P/E and returns are those of the middle company, so one giant cannot distort them.">
        <div className="flex gap-2">
          {KINDS.map(([k, label]) => <button key={k} onClick={() => setKind(k)} aria-pressed={k === kind} className={`rounded-lg border px-3 py-1.5 text-xs font-semibold ${k === kind ? "border-primary bg-primary/15 text-neutralText" : "border-border text-mutedText hover:text-neutralText"}`}>{label}</button>)}
        </div>
        {groupError && <p className="text-sm text-negative">{groupError}</p>}
        {!groups && !groupError && <p className="text-sm text-mutedText">Loading…</p>}
        {groups && <GroupTable groups={groups} kind={kind} />}
      </Panel>

      <ForeignMoney />
      <BigInvestors />

      {data && (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
            <Panel title="Rising most today" note="Companies worth over ₹1,000 crore. Open one to see what may be behind the move."><Movers items={data.gainers} /></Panel>
            <Panel title="Falling most today" note="Companies worth over ₹1,000 crore."><Movers items={data.losers} /></Panel>
            <Panel title="Unusually heavy trading" note="Compared with the past week's average. Often a sign of news.">
              <ul className="divide-y divide-border text-sm">
                {data.busy.map((b) => <li key={b.ticker} className="flex justify-between gap-3 py-2"><Link href={stock(b.ticker)} className="truncate font-semibold text-neutralText hover:text-positive">{b.name}</Link><span className="shrink-0 text-mutedText">{b.times}× normal, <Change value={b.day_change_pct} /></span></li>)}
              </ul>
              {data.busy.length === 0 && <p className="text-sm text-mutedText">None right now.</p>}
            </Panel>
            <Panel title="Themes" note="NSE theme indices, strongest over the past month first.">
              <ul className="divide-y divide-border text-sm">
                {data.themes.slice(0, 10).map((t) => <li key={t.name} className="flex justify-between gap-3 py-2"><span className="truncate text-neutralText">{t.name.replace(/^NIFTY /, "")}</span><span className="shrink-0 text-xs text-mutedText">month <Change value={t.month} />, year <Change value={t.year} /></span></li>)}
              </ul>
            </Panel>
          </div>
          <Panel title="Results due in the next week">
            {data.results.length === 0 && <p className="text-sm text-mutedText">None announced.</p>}
            <ul className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-x-6 text-sm">
              {data.results.map((r) => <li key={r.ticker} className="flex justify-between gap-3 py-1.5"><Link href={stock(r.ticker)} className="truncate text-neutralText hover:text-positive">{r.name}</Link><span className="shrink-0 text-xs text-mutedText">{shortDate(r.date)}</span></li>)}
            </ul>
          </Panel>
        </>
      )}
    </div>
  );
}

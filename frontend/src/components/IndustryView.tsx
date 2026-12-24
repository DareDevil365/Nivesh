"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { errorText, shortDate } from "@/lib/research";
import { crore } from "@/components/BigMoney";

type Figures = Record<"month" | "year" | "sales_growth" | "profit_growth" | "pe" | "roe", number | null>;
interface Position {
  industry: string; rank: number; company: Figures; group: Figures & { count: number }; market: Figures;
  money: { name: string; net: number; sum: number; sum_pct: number | null; period: string; count: number } | null;
  rivals: { ticker: string; name: string; market_cap: number; year: number | null; revenue_growth: number | null; eps_growth: number | null; pe: number | null }[];
}
interface Headline { title: string; url: string; source: string; published: string; rival?: { ticker: string; name: string } }
interface News { days: number; policy: Headline[] | null; outlook: Headline[] | null; rivals: Headline[] | null }

const ROWS: [keyof Figures, string, boolean][] = [["month", "Price, past month", true], ["year", "Price, past year", true], ["sales_growth", "Sales growth", true], ["profit_growth", "Profit growth", true], ["pe", "Price to profit (P/E)", false], ["roe", "Return on equity", true]];
const CARD = "bg-surface border border-border rounded-card p-5 space-y-4 min-w-0";
const figure = (v: number | null, percent: boolean) => (v === null ? "—" : percent ? `${v.toFixed(1)}%` : v.toFixed(1));

function Headlines({ title, note, items, empty }: { title: string; note: string; items: Headline[] | null | undefined; empty: string }) {
  return (
    <section className={CARD}>
      <div><h2 className="card-title">{title}</h2><p className="text-xs text-mutedText">{note}</p></div>
      {items === undefined && <p className="text-sm text-mutedText">Searching the newspapers…</p>}
      {items === null && <p className="text-sm text-amber-300">Google News is not answering. Try again in 10 minutes.</p>}
      {items?.length === 0 && <p className="text-sm text-mutedText">{empty}</p>}
      {!!items?.length && (
        <ul className="rows">
          {items.map((i) => (
            <li key={i.url} className="space-y-1">
              {i.rival && <Link href={`/stock/${encodeURIComponent(i.rival.ticker)}`} className="text-xs font-semibold text-positive hover:underline">{i.rival.name}</Link>}
              <a href={i.url} target="_blank" rel="noreferrer" className="block text-sm font-semibold text-neutralText hover:text-positive break-words">{i.title}</a>
              <p className="text-xs text-mutedText">{shortDate(i.published)}, {i.source}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export default function IndustryView({ ticker, name }: { ticker: string; name: string }) {
  const [data, setData] = useState<Position | null>(null);
  const [news, setNews] = useState<Partial<News>>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    setNews({});
    setError(null);
    const path = `/api/market/industry/${encodeURIComponent(ticker)}`;
    api.get<Position>(path).then((d) => !cancelled && setData(d)).catch((e) => !cancelled && setError(errorText(e, "The industry figures are unavailable right now.")));
    api.get<News>(`${path}/news`).then((d) => !cancelled && setNews(d)).catch(() => !cancelled && setNews({ policy: null, outlook: null, rivals: null }));
    return () => {
      cancelled = true;
    };
  }, [ticker]);

  if (!data) return <p className={`${CARD} text-sm text-mutedText`}>{error ?? "Comparing it with its industry…"}</p>;
  const money = data.money;
  return (
    <div className="space-y-6">
      <section className={CARD}>
        <div>
          <h2 className="card-title">Where its industry stands: {data.industry}</h2>
          <p className="text-xs text-mutedText">{name} is number {data.rank} by size among {data.group.count} listed companies. The industry column shows the middle company. <Link href={`/market/group?kind=industry&name=${encodeURIComponent(data.industry)}`} className="text-positive hover:underline">See the whole industry</Link></p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[460px] text-sm">
            <thead><tr className="border-b border-border text-xs text-mutedText"><th className="py-2 pr-3 text-left font-semibold">Figure</th><th className="py-2 pr-3 text-right font-semibold">This company</th><th className="py-2 pr-3 text-right font-semibold">Its industry</th><th className="py-2 text-right font-semibold">All companies</th></tr></thead>
            <tbody className="divide-y divide-border tabular-nums">
              {ROWS.map(([key, label, percent]) => (
                <tr key={key}><td className="py-2.5 pr-3 text-neutralText">{label}</td><td className="py-2.5 pr-3 text-right font-semibold text-neutralText">{figure(data.company[key], percent)}</td><td className="py-2.5 pr-3 text-right text-neutralText">{figure(data.group[key], percent)}</td><td className="py-2.5 text-right text-mutedText">{figure(data.market[key], percent)}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="topic space-y-1">
          <h3 className="sub-title">Foreign funds</h3>
          {money ? (
            <p className="text-sm text-neutralText">In {money.name}, foreign funds {money.net < 0 ? "sold more than they bought" : "bought more than they sold"} in the latest two weeks ({crore(money.net)}, {money.period}). Over the last {money.count} reports the total is {crore(money.sum)}{money.sum_pct !== null && `, or ${Math.abs(money.sum_pct)}% of what they own there`}.</p>
          ) : <p className="text-sm text-mutedText">The official report cannot be matched to this industry.</p>}
        </div>
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
        <Headlines title="Government and rules" note="Headlines from the last 60 days that may affect the industry. This app does not judge the effect." items={news.policy} empty="No policy headline was found in the last 60 days." />
        <Headlines title="What others expect" note="Published opinions and forecasts about the industry, often too hopeful." items={news.outlook} empty="No outlook was found in the last 60 days." />
      </div>

      <section className={CARD}>
        <div><h2 className="card-title">Largest rivals</h2><p className="text-xs text-mutedText">The biggest other companies in the same industry. They may not sell exactly the same things.</p></div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[560px] text-sm">
            <thead><tr className="border-b border-border text-xs text-mutedText"><th className="py-2 pr-3 text-left font-semibold">Company</th><th className="py-2 pr-3 text-right font-semibold">Value</th><th className="py-2 pr-3 text-right font-semibold">Price, past year</th><th className="py-2 pr-3 text-right font-semibold">Sales growth</th><th className="py-2 pr-3 text-right font-semibold">Profit growth</th><th className="py-2 text-right font-semibold">P/E</th></tr></thead>
            <tbody className="divide-y divide-border tabular-nums">
              {data.rivals.map((r) => (
                <tr key={r.ticker}><td className="py-2.5 pr-3"><Link href={`/stock/${encodeURIComponent(r.ticker)}`} className="font-semibold text-neutralText hover:text-positive">{r.name}</Link></td><td className="py-2.5 pr-3 text-right text-neutralText">₹{Math.round(r.market_cap / 1e7).toLocaleString("en-IN")} cr</td><td className="py-2.5 pr-3 text-right text-neutralText">{figure(r.year, true)}</td><td className="py-2.5 pr-3 text-right text-neutralText">{figure(r.revenue_growth, true)}</td><td className="py-2.5 pr-3 text-right text-neutralText">{figure(r.eps_growth, true)}</td><td className="py-2.5 text-right text-neutralText">{figure(r.pe, false)}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <Headlines title="What rivals are doing" note="Orders, deals, results and warnings from the last 60 days." items={news.rivals} empty="No notable rival news was found in the last 60 days." />
    </div>
  );
}

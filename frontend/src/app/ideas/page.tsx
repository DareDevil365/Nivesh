"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { InsiderBuying } from "@/components/InsiderTrades";
import { api } from "@/lib/api";
import { errorText, Filing, rupees, shortDate, signed } from "@/lib/research";
import FairIdeas from "@/components/FairIdeas";
import FilingsList from "@/components/FilingsList";
import { FundamentalsBadge, Verdict, ValuationBadge } from "@/components/VerdictCard";

interface Idea {
  rank: number;
  ticker: string;
  name: string;
  industry: string | null;
  price: number;
  trend_pct: number;
  risk_pct: number;
  exit_price: number;
  exit_gap_pct: number;
  turnover_crore: number;
}

interface Stats {
  yearly_pct: number;
  after_tax_pct: number;
  worst_fall_pct: number;
  worst_year_pct: number | null;
}

type Series = "rule" | "everything" | "nifty";

interface Ideas {
  as_of: string;
  ideas: Idea[];
  counts: { priced: number; eligible: number; in_uptrend: number };
  rule: { top_n: number; keep_n: number; trend_days: number; min_turnover_crore: number };
  price_check: { compared: number; differ: number; filled: number; days: number } | null;
  market: { nifty: number; average: number; uptrend: boolean };
  track_record: { from: string; to: string; cost_per_side_pct: number; vanished: number; calendar: Record<string, Record<Series, number>> } & Record<Series, Stats>;
}


const SERIES: { id: Series; label: string }[] = [
  { id: "rule", label: "This rule" },
  { id: "everything", label: "All eligible stocks equally" },
  { id: "nifty", label: "Nifty 50" },
];

const tone = (v: number) => (v < 0 ? "text-negative" : "text-positive");

function VerdictCell({ verdict }: { verdict: Verdict | null | undefined }) {
  if (verdict === undefined) return <span className="text-mutedText">Checking…</span>;
  if (verdict === null) return <span className="text-mutedText">No company data</span>;
  return (
    <div className="flex flex-col items-start gap-1">
      <ValuationBadge valuation={verdict.valuation} />
      <FundamentalsBadge fundamentals={verdict.fundamentals} />
    </div>
  );
}

export default function IdeasPage() {
  const [data, setData] = useState<Ideas | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [verdicts, setVerdicts] = useState<Record<string, Verdict | null>>({});
  const [filings, setFilings] = useState<Filing[]>([]);

  useEffect(() => {
    let cancelled = false;
    let retry: ReturnType<typeof setTimeout>;

    const loadDetails = async (ideas: Idea[]) => {
      const tickers = ideas.map((i) => i.ticker);
      api
        .get<{ items: Filing[] }>(`/api/signals/filings?tickers=${encodeURIComponent(tickers.join(","))}`)
        .then((d) => !cancelled && setFilings(d.items))
        .catch(() => undefined); // the ranking is still useful without them
      const queue = [...tickers];
      const worker = async () => {
        while (queue.length && !cancelled) {
          const ticker = queue.shift()!;
          const result = await api
            .get<Verdict>(`/api/stocks/${encodeURIComponent(ticker)}/verdict`)
            .catch(() => null);
          if (!cancelled) setVerdicts((prev) => ({ ...prev, [ticker]: result }));
        }
      };
      await Promise.all([worker(), worker(), worker(), worker()]);
    };

    const load = async () => {
      try {
        const result = await api.get<Ideas>("/api/signals/ideas");
        if (cancelled) return;
        setData(result);
        setError(null);
        loadDetails(result.ideas);
      } catch (e) {
        if (cancelled) return;
        setError(errorText(e, "The ranking is unavailable. Make sure the backend is running."));
        retry = setTimeout(load, 15000);
      }
    };
    load();
    return () => {
      cancelled = true;
      clearTimeout(retry);
    };
  }, []);

  const record = data?.track_record;
  const [list, setList] = useState<"trend" | "fair">("trend");

  return (
    <div className="space-y-6">
      <header className="space-y-2 max-w-3xl">
        <h1 className="font-heading font-bold text-2xl md:text-3xl text-neutralText">Stock ideas</h1>
        <p className="text-sm text-mutedText">
          Two ways to find shares worth studying. Neither is a list of what to buy.
        </p>
      </header>

      <div role="tablist" aria-label="Lists" className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {([["trend", "Rising prices", "Tested on 16 years of prices. Ignores whether a share is expensive, so many here are."], ["fair", "Good business, fair price", "Looks at profit, growth, debt and price. Not tested on the past yet."]] as const).map(([id, title, note]) => (
          <button key={id} role="tab" aria-selected={list === id} onClick={() => setList(id)} className={`rounded-card border p-4 text-left ${list === id ? "border-accent bg-primary/20" : "border-border bg-surface hover:border-accent"}`}>
            <span className="block font-semibold text-neutralText">{title}</span>
            <span className="block text-xs text-mutedText">{note}</span>
          </button>
        ))}
      </div>
      {list === "fair" && <FairIdeas />}
      <div className={list === "trend" ? "space-y-6" : "hidden"}>

      {error && <div role="alert" className="border border-amber-500/30 bg-amber-500/10 text-amber-300 rounded-card p-4 text-sm">{error}</div>}
      {!data && !error && <p className="text-sm text-mutedText">Ranking every NSE stock…</p>}

      {data && record && (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <section className="bg-surface border border-border rounded-card p-5 space-y-3">
              <h2 className="card-title">The rule</h2>
              <ul className="list-disc pl-5 space-y-1.5 text-sm text-neutralText">
                <li>Buy the {data.rule.top_n} best-ranked stocks, with equal money in each.</li>
                <li>Check once a month, not every day.</li>
                <li>Sell a stock when its price falls below its {data.rule.trend_days}-day average, or it drops out of the best {data.rule.keep_n}.</li>
              </ul>
              <p className="text-xs text-mutedText">
                {data.counts.priced.toLocaleString("en-IN")} stocks checked. {data.counts.eligible.toLocaleString("en-IN")} trade at least ₹{data.rule.min_turnover_crore} crore a day with clean price data, and {data.counts.in_uptrend} of those are in an uptrend.
              </p>
              <p className={`text-sm font-semibold ${data.market.uptrend ? "text-positive" : "text-negative"}`}>
                The Nifty is {data.market.uptrend ? "above" : "below"} its {data.rule.trend_days}-day average. {data.market.uptrend ? "The wider market is rising." : "The wider market is weak, when this kind of rule tends to lose money."}
              </p>
            </section>

            <section className="bg-surface border border-border rounded-card p-5 space-y-3">
              <h2 className="card-title">How it did in the past, {record.from}–{record.to.slice(0, 4)}</h2>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-xs text-mutedText border-b border-border">
                      <th className="text-left py-2 font-semibold">Per year</th>
                      <th className="text-right py-2 pl-3 font-semibold">Before tax</th>
                      <th className="text-right py-2 pl-3 font-semibold">After tax</th>
                      <th className="text-right py-2 pl-3 font-semibold">Worst fall</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border tabular-nums">
                    {SERIES.map((s) => (
                      <tr key={s.id} className={s.id === "rule" ? "font-semibold text-neutralText" : "text-mutedText"}>
                        <td className="py-2">{s.label}</td>
                        <td className="py-2 pl-3 text-right">{signed(record[s.id].yearly_pct)}</td>
                        <td className="py-2 pl-3 text-right">{signed(record[s.id].after_tax_pct)}</td>
                        <td className="py-2 pl-3 text-right text-negative">{signed(record[s.id].worst_fall_pct)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="text-xs text-amber-300">
                Real results would very likely be lower. {record.vanished} companies that collapsed or left the exchange are counted, but others could not be found, which still flatters the rule. Past results don&apos;t promise future ones.
              </p>
              <details className="text-xs text-mutedText">
                <summary className="cursor-pointer font-semibold text-neutralText">See every year, including the losses</summary>
                <table className="w-full mt-2 tabular-nums">
                  <thead><tr className="border-b border-border"><th className="text-left py-1">Year</th><th className="text-right">Rule</th><th className="text-right">Nifty 50</th></tr></thead>
                  <tbody>
                    {Object.entries(record.calendar).reverse().map(([year, r]) => (
                      <tr key={year}><td className="py-1">{year}</td><td className={`text-right ${tone(r.rule)}`}>{signed(r.rule)}</td><td className={`text-right ${tone(r.nifty)}`}>{signed(r.nifty)}</td></tr>
                    ))}
                  </tbody>
                </table>
                <p className="pt-2">Trading cost of {record.cost_per_side_pct}% on each buy and sell is included. Tax is estimated at 20% a year for the rule and 12.5% at the end for the others. Nifty figures leave out dividends.</p>
              </details>
            </section>
          </div>

          <section className="bg-surface border border-border rounded-card p-5 space-y-3">
            <div>
              <h2 className="card-title">Top {data.ideas.length} today</h2>
              <p className="text-xs text-mutedText">Prices as of {shortDate(data.as_of)}. The price and business labels do not affect the rank. Leaving out new listings or the fastest risers was tested, and it did not improve the result.</p>
              {data.price_check && (
                <p className="text-xs text-mutedText">
                  Yahoo prices checked against the NSE for the last {data.price_check.days} days: {(100 - (data.price_check.differ / Math.max(data.price_check.compared, 1)) * 100).toFixed(1)}% match. {data.price_check.filled.toLocaleString("en-IN")} missing prices were filled from the NSE.
                </p>
              )}
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs min-w-[820px]">
                <thead>
                  <tr className="border-b border-border text-mutedText">
                    <th className="py-2.5 pr-3 font-semibold">#</th>
                    <th className="py-2.5 px-3 font-semibold">Stock</th>
                    <th className="py-2.5 px-3 font-semibold text-right">Price</th>
                    <th className="py-2.5 px-3 font-semibold text-right">1-year trend</th>
                    <th className="py-2.5 px-3 font-semibold text-right">Yearly swing</th>
                    <th className="py-2.5 px-3 font-semibold text-right">Sell below</th>
                    <th className="py-2.5 pl-3 font-semibold">Price and business</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {data.ideas.map((i) => (
                    <tr key={i.ticker} className="align-top hover:bg-bg/50">
                      <td className="py-3 pr-3 text-mutedText tabular-nums">{i.rank}</td>
                      <td className="py-3 px-3">
                        <Link href={`/stock/${encodeURIComponent(i.ticker)}`} className="font-semibold text-sm text-neutralText hover:text-positive">{i.name}</Link>
                        <div className="text-mutedText">{i.ticker.replace(".NS", "")}{i.industry && ` · ${i.industry}`}</div>
                      </td>
                      <td className="py-3 px-3 text-right tabular-nums text-neutralText">{rupees(i.price)}</td>
                      <td className="py-3 px-3 text-right tabular-nums text-positive">{signed(i.trend_pct, 0)}</td>
                      <td className="py-3 px-3 text-right tabular-nums text-neutralText">±{i.risk_pct.toFixed(0)}%</td>
                      <td className="py-3 px-3 text-right tabular-nums text-neutralText">
                        {rupees(i.exit_price)}
                        <div className="text-mutedText whitespace-nowrap">{i.exit_gap_pct.toFixed(0)}% above it</div>
                      </td>
                      <td className="py-3 pl-3"><VerdictCell verdict={verdicts[i.ticker]} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {filings.length > 0 && (
            <section className="bg-surface border border-border rounded-card p-5">
              <h2 className="card-title">Latest announcements from these companies</h2>
              <FilingsList filings={filings} showCompany />
            </section>
          )}
        </>
      )}
      </div>
      <InsiderBuying />
    </div>
  );
}

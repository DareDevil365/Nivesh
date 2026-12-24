"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { errorText, rupees, shortDate } from "@/lib/research";
import { FundamentalsBadge, ValuationBadge, Verdict } from "@/components/VerdictCard";

interface Item {
  ticker: string; name: string; industry: string; price: number; average: number; pe: number; usual_pe: number; compared_with: string; roe: number; revenue_growth: number; eps_growth: number;
  quality: number; growth: number; value: number; score: number; verdict: Verdict;
}
interface Answer {
  list: { as_of: string; passed: number; checked: number; unread: number; kept: number; items: Item[] } | null;
  working: boolean; done: number; to_check: number; failed: boolean;
  rules: { min_years: number; min_roe: number; min_sales_growth: number; max_debt: number };
}

export default function FairIdeas() {
  const [data, setData] = useState<Answer | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let again: ReturnType<typeof setTimeout>;
    const load = () => api.get<Answer>("/api/signals/fair-ideas").then((d) => {
      if (cancelled) return;
      setData(d);
      setError(null);
      if (d.working) again = setTimeout(load, 8000);
    }).catch((e) => !cancelled && setError(errorText(e, "This list is unavailable right now.")));
    load();
    return () => {
      cancelled = true;
      clearTimeout(again);
    };
  }, []);

  const list = data?.list;
  return (
    <>
      <section className="bg-surface border border-border rounded-card p-5 space-y-3">
        <h2 className="card-title">How a company gets on this list</h2>
        {data && (
          <ul className="list-disc pl-5 space-y-1.5 text-sm text-neutralText">
            <li>Listed for at least {data.rules.min_years} years, and easy to buy and sell.</li>
            <li>Earns at least ₹{data.rules.min_roe} a year on every ₹100 of the owners&apos; money, with sales growing {data.rules.min_sales_growth}% or more and profit growing too.</li>
            <li>Owes no more than its owners have put in. Banks and lenders are excused, because borrowing is their business.</li>
            <li>Its price to profit is not high for its industry, and its share price is above its 200-day average.</li>
            <li>Then its yearly accounts are read. Companies that look overpriced or weak are dropped.</li>
          </ul>
        )}
        <p className="text-sm text-amber-300">This list has not been tested on the past, because free sources do not say what these figures were on earlier dates. The app saves it once a month and compares it with the Nifty 50 on the <Link href="/record" className="underline">record page</Link>. Government policy and future plans are not scored. Read them on each company&apos;s Industry and Investor calls tabs.</p>
      </section>
      <section className="bg-surface border border-border rounded-card p-5 space-y-3">
        <div>
          <h2 className="card-title">Good businesses at a fair price</h2>
          {list && <p className="text-xs text-mutedText">As of {shortDate(list.as_of)}. {list.passed} companies passed the first checks. The best {list.checked} had their accounts read, and {list.kept} held up.{list.kept > list.items.length && ` The top ${list.items.length} are shown.`}</p>}
        </div>
        {error && <p role="alert" className="text-sm text-negative">{error}</p>}
        {!data && !error && <p className="text-sm text-mutedText">Loading. Just after the app starts this can take a minute…</p>}
        {data?.working && <p className="text-sm text-mutedText">Reading company accounts: {data.done} of about {data.to_check}. {list ? "The previous list is shown until it finishes." : "This takes a few minutes, once a day."}</p>}
        {data && !data.working && !list && <p className="text-sm text-mutedText">The accounts could not be read. It will try again in 10 minutes.</p>}
        {list && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-xs">
              <thead><tr className="border-b border-border text-mutedText">
                <th className="py-2.5 pr-3 font-semibold">#</th><th className="py-2.5 px-3 font-semibold">Stock</th><th className="py-2.5 px-3 text-right font-semibold">Price</th><th className="py-2.5 px-3 text-right font-semibold">P/E and usual</th>
                <th className="py-2.5 px-3 text-right font-semibold">Return on equity</th><th className="py-2.5 px-3 text-right font-semibold">Sales growth</th><th className="py-2.5 px-3 text-right font-semibold">Profit growth</th><th className="py-2.5 pl-3 font-semibold">Price and business</th>
              </tr></thead>
              <tbody className="divide-y divide-border tabular-nums">
                {list.items.map((i, n) => (
                  <tr key={i.ticker} className="align-top">
                    <td className="py-3 pr-3 text-mutedText">{n + 1}</td>
                    <td className="py-3 px-3"><Link href={`/stock/${encodeURIComponent(i.ticker)}`} className="text-sm font-semibold text-neutralText hover:text-positive">{i.name}</Link><div className="text-mutedText">{i.ticker.replace(".NS", "")} · {i.industry}</div></td>
                    <td className="py-3 px-3 text-right text-neutralText">{rupees(i.price)}</td>
                    <td className="py-3 px-3 text-right text-neutralText">{i.pe.toFixed(1)}<div className="text-mutedText">{i.compared_with} {i.usual_pe.toFixed(1)}</div></td>
                    <td className="py-3 px-3 text-right text-neutralText">{i.roe.toFixed(0)}%</td>
                    <td className="py-3 px-3 text-right text-neutralText">{i.revenue_growth.toFixed(0)}%</td>
                    <td className="py-3 px-3 text-right text-neutralText">{i.eps_growth.toFixed(0)}%{i.eps_growth > 100 && <div className="text-amber-300">may not last</div>}</td>
                    <td className="py-3 pl-3"><div className="flex flex-col items-start gap-1"><ValuationBadge valuation={i.verdict.valuation} /><FundamentalsBadge fundamentals={i.verdict.fundamentals} /></div></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}

"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { errorText, rupees, shortDate } from "@/lib/research";

interface Trade { filed: string; traded: string | null; person: string; role: string; promoter: boolean; buy: boolean; shares: number | null; value: number | null; before_pct: number | null; after_pct: number | null }
interface Case { cases: number; lead_pct: number; beat_pct: number }
interface Past { from: string; to: string; cluster: Case; promoter: Case }
interface Company { since: string; trades: Trade[]; unread: number; source_url: string; recent: { net: number; buyers: number }; totals: Record<"promoters" | "others", { bought: number; sold: number }>; past: Past }
interface Buying { items: { ticker: string; name: string; net: number; buyers: number; new: boolean; promoter: boolean; latest: string }[]; filings: number; unread: number; days: number; cluster: number; past: Past }

const money = (v: number | null) => (v === null ? "—" : v >= 1e7 ? `${rupees(v / 1e7, 1)} crore` : `${rupees(v / 1e5, 1)} lakh`);

const PastNote = ({ past }: { past: Past }) => (
  <p className="text-xs text-mutedText max-w-3xl">
    A small clue, not a reason to buy. From {past.from} to {past.to}, when three or more insiders bought within 30 days, the share did {past.cluster.lead_pct}% better on average
    than similar shares over the next 12 months. Only {past.cluster.beat_pct}% of the {past.cluster.cases} cases did better, and a few big winners made much of the average. Insider selling told very little.
  </p>
);

export function InsiderTrades({ ticker }: { ticker: string }) {
  const [data, setData] = useState<Company | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  useEffect(() => {
    let cancelled = false;
    setData(null);
    setError(null);
    api.get<Company>(`/api/companies/${encodeURIComponent(ticker)}/insider-activity`).then((d) => !cancelled && setData(d))
      .catch((e) => !cancelled && setError(errorText(e, "Insider trades are unavailable right now.")));
    return () => {
      cancelled = true;
    };
  }, [ticker]);

  return (
    <section className="bg-surface border border-border rounded-card p-5 space-y-4">
      <div>
        <h2 className="font-bold text-lg text-neutralText">What insiders bought and sold</h2>
        <p className="text-sm text-mutedText">Open-market trades by promoters, directors and staff in the last 12 months. Gifts, staff options and transfers are left out.</p>
      </div>
      {!data && <p className="text-sm text-mutedText">{error ?? "Reading the filings…"}</p>}
      {data && (
        <>
          <dl className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
            {([["Promoters", data.totals.promoters], ["Directors and staff", data.totals.others]] as const).map(([label, t]) => (
              <div key={label}><dt className="text-xs text-mutedText">{label}</dt><dd className="text-neutralText">Bought {t.bought ? money(t.bought) : "nothing"}, sold {t.sold ? money(t.sold) : "nothing"}</dd></div>
            ))}
          </dl>
          {data.trades.length === 0 ? <p className="text-sm text-mutedText">No such trades were reported since {shortDate(data.since)}.</p> : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[620px] text-left text-sm">
                <thead><tr className="border-b border-border text-xs text-mutedText"><th className="py-2 pr-3 font-semibold">Reported</th><th className="py-2 pr-3 font-semibold">Who</th><th className="py-2 pr-3 font-semibold">Trade</th><th className="py-2 pr-3 font-semibold text-right">Value</th><th className="py-2 font-semibold text-right">Their holding</th></tr></thead>
                <tbody className="divide-y divide-border">
                  {data.trades.slice(0, all ? undefined : 8).map((t, n) => (
                    <tr key={n}>
                      <td className="py-2.5 pr-3 whitespace-nowrap text-mutedText">{shortDate(t.filed)}</td>
                      <td className="py-2.5 pr-3 text-neutralText">{t.person || "Name not given"}<span className="block text-xs text-mutedText">{t.role}</span></td>
                      <td className={`py-2.5 pr-3 font-medium ${t.buy ? "text-positive" : "text-negative"}`}>{t.buy ? "Bought" : "Sold"}</td>
                      <td className="py-2.5 pr-3 text-right text-neutralText">{money(t.value)}</td>
                      <td className="py-2.5 text-right text-mutedText">{t.before_pct === null || t.after_pct === null ? "—" : `${t.before_pct}% → ${t.after_pct}%`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {data.trades.length > 8 && <button onClick={() => setAll(!all)} aria-expanded={all} className="text-sm text-accent hover:underline">{all ? "Show fewer" : `Show all ${data.trades.length}`}</button>}
          {data.unread > 0 && <p className="text-xs text-amber-400">{data.unread} {data.unread === 1 ? "filing" : "filings"} could not be read, so this list may be incomplete.</p>}
          <PastNote past={data.past} />
          <a href={data.source_url} target="_blank" rel="noreferrer" className="inline-block text-xs text-accent hover:underline">See the filings on the NSE</a>
        </>
      )}
    </section>
  );
}

export function InsiderBuying() {
  const [data, setData] = useState<Buying | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  useEffect(() => {
    api.get<Buying>("/api/insiders/buying").then(setData).catch((e) => setError(errorText(e, "Insider trades are unavailable right now.")));
  }, []);
  return (
    <section className="bg-surface border border-border rounded-card p-5 space-y-3">
      <div>
        <h2 className="font-bold text-lg text-neutralText">Insiders are buying</h2>
        <p className="text-sm text-mutedText">Companies whose promoters, directors or staff bought at least ₹25 lakh more than they sold in the last 30 days. This does not affect the ranking above.</p>
      </div>
      {!data && <p className="text-sm text-mutedText">{error ?? "Reading the filings…"}</p>}
      {data && data.unread > 0 && <p className="text-xs text-amber-400">{data.filings - data.unread} of {data.filings} filings read so far. The list fills up while the backend runs.</p>}
      {data && data.items.length === 0 && <p className="text-sm text-mutedText">None found in the filings read so far.</p>}
      {data && data.items.length > 0 && (
        <ul className="grid grid-cols-1 md:grid-cols-2 gap-x-8 divide-y divide-border md:divide-y-0">
          {data.items.slice(0, all ? undefined : 12).map((i) => (
            <li key={i.ticker} className="flex justify-between gap-4 py-2 text-sm">
              <div className="min-w-0">
                <Link href={`/stock/${encodeURIComponent(i.ticker)}?tab=shareholding`} className="font-semibold text-neutralText hover:text-accent">{i.name}</Link>
                <p className="text-xs text-mutedText">{i.buyers} {i.buyers === 1 ? "buyer" : "buyers"}{i.promoter && ", promoters among them"}, last reported {shortDate(i.latest)}{i.new && ". Too little price history here for the past result below to apply"}</p>
              </div>
              <span className={`shrink-0 ${i.buyers >= data.cluster && !i.new ? "font-semibold text-positive" : "text-neutralText"}`}>{money(i.net)}</span>
            </li>
          ))}
        </ul>
      )}
      {data && data.items.length > 12 && <button onClick={() => setAll(!all)} aria-expanded={all} className="text-sm text-accent hover:underline">{all ? "Show fewer" : `Show all ${data.items.length}`}</button>}
      {data && <PastNote past={data.past} />}
    </section>
  );
}

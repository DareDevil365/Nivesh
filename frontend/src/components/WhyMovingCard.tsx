"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { errorText, shortDate, signed } from "@/lib/research";

interface Why {
  name: string;
  industry: string;
  day: number;
  month: number | null;
  nifty_day: number | null;
  industry_day: number | null;
  industry_month: number | null;
  move: { kind: "quiet" | "market" | "industry" | "own"; text: string };
  facts: { kind: string; title: string; date: string | null; url: string | null; text: string | null }[];
  clear: boolean;
  report_read: boolean;
  connected: { ticker: string; name: string; link: string; detail: string; day_change_pct: number | null; month: number | null }[];
  peers: { ticker: string; name: string; day_change_pct: number | null; month: number | null; revenue_growth: number | null }[];
}

const KIND: Record<string, string> = { filing: "Company filing", news: "News", volume: "Trading", deal: "Large deal" };

export const Change = ({ value }: { value: number | null }) =>
  value === null ? <span className="text-mutedText">—</span> : <span className={value < 0 ? "text-negative" : "text-positive"}>{Math.abs(value) > 1000 ? (value < 0 ? "below −1,000%" : "over 1,000%") : signed(value)}</span>;

export default function WhyMovingCard({ ticker }: { ticker: string }) {
  const [data, setData] = useState<Why | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    setError(null);
    api
      .get<Why>(`/api/market/why/${encodeURIComponent(ticker)}`)
      .then((d) => !cancelled && setData(d))
      .catch((e) => !cancelled && setError(errorText(e, "This is unavailable right now.")));
    return () => {
      cancelled = true;
    };
  }, [ticker]);

  return (
    <section className="bg-surface border border-border rounded-card p-5 space-y-4 text-sm">
      <h2 className="font-bold text-lg text-neutralText">What may be moving it</h2>
      {!data && <p className="text-mutedText">{error ?? "Checking filings, news, its industry and the market…"}</p>}
      {data && (
        <>
          <p className="flex flex-wrap gap-x-5 gap-y-1 text-mutedText">
            <span>Today <Change value={data.day} /></span>
            <span>Its industry <Change value={data.industry_day} /></span>
            <span>Nifty 50 <Change value={data.nifty_day} /></span>
            <span>Past month <Change value={data.month} /> (industry <Change value={data.industry_month} />)</span>
          </p>
          <p className="text-neutralText">{data.move.text}{!data.clear && " No filing or news from the last few days explains it, so the reason is unclear."}</p>
          {data.facts.length > 0 && (
            <div className="space-y-1.5">
              <p className="text-mutedText">Found in the last few days. Any of these may or may not be the reason:</p>
              <ul className="space-y-2">
                {data.facts.slice(0, 6).map((f) => (
                  <li key={f.title + f.date}>
                    <span className="text-mutedText">{KIND[f.kind]}{f.date && `, ${f.kind === "deal" ? f.date : shortDate(f.date)}`}: </span>
                    {f.url ? <a href={f.url} target="_blank" rel="noreferrer" className="font-semibold text-neutralText hover:text-positive">{f.title}</a> : <span className="font-semibold text-neutralText">{f.title}</span>}
                    {f.text && <span className="block text-mutedText">{f.text}</span>}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 border-t border-border pt-3">
            <div className="space-y-1.5">
              <h4 className="font-semibold text-neutralText">Companies tied to it</h4>
              {data.connected.length === 0 && (
                <p className="text-mutedText">{data.report_read ? "Its annual report names no other listed company it buys from or sells to." : "Open Business, then Supply chain, once to have its annual report read. Listed suppliers and customers then show here."}</p>
              )}
              {data.connected.map((c) => (
                <p key={c.ticker}>
                  <Link href={`/stock/${encodeURIComponent(c.ticker)}`} className="font-semibold text-neutralText hover:text-positive">{c.name}</Link>{" "}
                  <span className="text-mutedText">{c.link}</span>, today <Change value={c.day_change_pct} />
                </p>
              ))}
            </div>
            <div className="space-y-1.5">
              <h4 className="font-semibold text-neutralText">
                Largest others in <Link href={`/market/group?kind=industry&name=${encodeURIComponent(data.industry)}`} className="text-positive hover:underline">{data.industry}</Link>
              </h4>
              {data.peers.slice(0, 5).map((p) => (
                <p key={p.ticker} className="flex justify-between gap-3">
                  <Link href={`/stock/${encodeURIComponent(p.ticker)}`} className="truncate text-neutralText hover:text-positive">{p.name}</Link>
                  <span className="shrink-0">today <Change value={p.day_change_pct} />, month <Change value={p.month} /></span>
                </p>
              ))}
            </div>
          </div>
        </>
      )}
    </section>
  );
}

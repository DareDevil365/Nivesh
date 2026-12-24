"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ExternalLink, Loader2 } from "lucide-react";
import { api } from "@/lib/api";
import { errorText, rupees, shortDate, signed } from "@/lib/research";

export interface Views {
  lines: { text: string; sources: number[]; about?: string | null; view?: "positive" | "cautious" | "mixed" | null; ticker?: string | null }[];
  sources: { site: string; url: string; published?: string }[];
  read_at: string;
  old: boolean;
}
export interface Call {
  ticker: string;
  company: string;
  rating: string;
  tone: "positive" | "neutral" | "negative";
  target: number;
  broker: string;
  price: number | null;
  gap_pct: number | null;
  old?: boolean;
  published: string;
  url: string;
  source: string;
}
export interface Story {
  title: string;
  source: string;
  url: string;
  published: string;
  about?: string;
}
interface StockViews {
  consensus: { counts: Record<Call["tone"], number>; analysts: number; price: number; low: number; middle: number; high: number; gap_pct: number } | null;
  calls: Call[];
  articles: Story[];
  missing: boolean;
  days: number;
  views: Views | null;
  week: Views | null;
}

const TONE = { positive: "text-positive", neutral: "text-amber-400", negative: "text-negative" };
const VIEW = { positive: "text-positive", cautious: "text-negative", mixed: "text-amber-400" };
const link = "font-semibold text-neutralText hover:text-positive";

function ViewLines({ views }: { views: Views }) {
  return (
    <ul className="rows text-sm">
        {views.lines.map((l) => (
          <li key={l.text} className="text-neutralText">
            {(l.about || l.view) && (
              <span className="mb-1 block text-base font-semibold">
                {l.ticker ? <Link href={`/stock/${encodeURIComponent(l.ticker)}`} className="hover:text-positive">{l.about}</Link> : l.about}
                {l.view && <span className={`ml-2 text-xs ${VIEW[l.view]}`}>{l.view[0].toUpperCase() + l.view.slice(1)}</span>}
              </span>
            )}
            {l.text}
            <span className="mt-1 block text-xs text-mutedText">
              Source: {l.sources.map((n, i) => <React.Fragment key={n}>{i > 0 && ", "}<a href={views.sources[n].url} target="_blank" rel="noreferrer" className="text-positive hover:underline">{views.sources[n].site}</a>{views.sources[n].published && `, ${shortDate(views.sources[n].published!)}`}</React.Fragment>)}
            </span>
          </li>
        ))}
    </ul>
  );
}

/** Reasons collected by AI. It is asked only on a click, and the answer is saved. */
export function ExpertReasons({ path, saved, what }: { path: string; saved: Views | null; what: string }) {
  const [views, setViews] = useState(saved);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const read = async () => {
    setBusy(true);
    setError(null);
    try {
      setViews(await api.post<Views>(path));
    } catch (e) {
      setError(errorText(e, "The reasons could not be collected right now."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-3 text-sm">
      {views && (
        <>
          <p className="text-xs text-mutedText">Collected by AI on {shortDate(views.read_at)}. {views.sources.some((s) => s.published) ? "Each point comes from the dated articles under it." : "A statement is shown only if Google links it to a page. The month is given where the page stated it."} AI can still misread, so open the source.</p>
          {views.lines.length === 0 && <p className="text-mutedText">No published view with a source was found.</p>}
          <ViewLines views={views} />
        </>
      )}
      {(!views || views.old) && (
        <button onClick={read} disabled={busy} className="inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-xs font-semibold text-neutralText hover:border-primary disabled:opacity-60">
          {busy && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
          {busy ? "Searching the web…" : views ? "Collect again" : `Collect ${what}`}
        </button>
      )}
      {error && <p role="alert" className="text-xs text-negative">{error}</p>}
    </div>
  );
}

export function CallTable({ calls, company = true }: { calls: Call[]; company?: boolean }) {
  return (
    <div className="overflow-x-auto">
      <table className={`w-full text-left text-sm ${company ? "min-w-[680px]" : "min-w-[520px]"}`}>
        <thead>
          <tr className="border-b border-border text-xs text-mutedText">
            {company && <th className="py-2 pr-3 font-semibold">Company</th>}
            <th className="py-2 pr-3 font-semibold">Brokerage</th>
            <th className="py-2 pr-3 font-semibold">Says</th>
            <th className="py-2 pr-3 text-right font-semibold">Target</th>
            <th className="py-2 pr-3 text-right font-semibold">From today&apos;s price</th>
            <th className="py-2 font-semibold">Published</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {calls.map((c) => (
            <tr key={c.url}>
              {company && <td className="py-2.5 pr-3"><Link href={`/stock/${encodeURIComponent(c.ticker)}`} className={link}>{c.company}</Link></td>}
              <td className="py-2.5 pr-3 text-neutralText">{c.broker}</td>
              <td className={`py-2.5 pr-3 font-semibold ${TONE[c.tone]}`}>{c.rating}</td>
              <td className="py-2.5 pr-3 text-right tabular-nums text-neutralText">{rupees(c.target, 0)}</td>
              <td className={`py-2.5 pr-3 text-right tabular-nums ${c.gap_pct === null ? "text-mutedText" : c.gap_pct < 0 ? "text-negative" : "text-positive"}`}>{c.old ? "old target" : c.gap_pct === null ? "—" : signed(c.gap_pct)}</td>
              <td className="py-2.5 whitespace-nowrap text-mutedText">{shortDate(c.published)}, <a href={c.url} target="_blank" rel="noreferrer" className="text-positive hover:underline">{c.source}</a></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function StoryList({ items }: { items: Story[] }) {
  return (
    <ul className="rows">
      {items.map((s) => (
        <li key={s.url} className="space-y-1">
          <a href={s.url} target="_blank" rel="noreferrer" className={`inline text-sm ${link}`}>{s.title} <ExternalLink className="inline w-3 h-3 text-mutedText" /></a>
          {s.about && <p className="text-xs leading-relaxed text-mutedText">{s.about}</p>}
          <p className="text-xs text-mutedText">{shortDate(s.published)}, {s.source}</p>
        </li>
      ))}
    </ul>
  );
}

export function StockExperts({ ticker }: { ticker: string }) {
  const [data, setData] = useState<StockViews | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    setError(null);
    api.get<StockViews>(`/api/stocks/${encodeURIComponent(ticker)}/experts`).then((d) => !cancelled && setData(d)).catch((e) => !cancelled && setError(errorText(e, "Expert views are unavailable right now.")));
    return () => {
      cancelled = true;
    };
  }, [ticker]);

  const c = data?.consensus;
  const nothing = data && !c && !data.calls.length && !data.articles.length && !data.week;
  return (
    <section className="bg-surface border border-border rounded-card p-5 space-y-4">
      <div>
        <h2 className="card-title">What experts say about it</h2>
        <p className="text-xs text-mutedText mt-0.5">Published opinions, not this app&apos;s signals. Brokerages say buy far more often than sell. <Link href="/experts" className="text-positive hover:underline">See how past calls did</Link>.</p>
      </div>
      {!data && <p className="text-xs text-mutedText">{error ?? "Looking for published views…"}</p>}
      {data?.missing && <p className="text-xs text-amber-400">Google News is not answering, so some views may be missing. Try again in 10 minutes.</p>}
      {nothing && !data.missing && <p className="text-xs text-mutedText">No brokerage view was found for this company in the last 2 years. That is common for smaller companies.</p>}
      {data && data.days > 120 && !nothing && (data.calls.length > 0 || data.articles.length > 0) && <p className="text-sm text-amber-300">Nothing was published in the last 4 months, so these views go back up to {data.days > 365 ? "2 years" : "1 year"}. Prices and facts may have changed a lot since.</p>}
      {data?.week && <ViewLines views={data.week} />}
      {c && (
        <p className="text-sm text-neutralText">
          Of {c.analysts} analysts, <b className="text-positive">{c.counts.positive} say buy</b>, <b className="text-amber-400">{c.counts.neutral} hold</b> and <b className="text-negative">{c.counts.negative} sell</b>. The middle 12-month target is {rupees(c.middle, 0)} ({signed(c.gap_pct)} from today), ranging from {rupees(c.low, 0)} to {rupees(c.high, 0)}.
          <span className="block text-xs text-mutedText">Current figures from <a href={`https://finance.yahoo.com/quote/${encodeURIComponent(ticker)}/analysis/`} target="_blank" rel="noreferrer" className="text-positive hover:underline">Yahoo Finance</a></span>
        </p>
      )}
      {data && data.calls.length > 0 && <CallTable calls={data.calls} company={false} />}
      {data && data.articles.length > 0 && <div className="topic space-y-4"><h4 className="sub-title">Articles</h4><StoryList items={data.articles} /></div>}
      {data && <div className="topic space-y-4"><h4 className="sub-title">Their reasons</h4><ExpertReasons key={ticker} path={`/api/stocks/${encodeURIComponent(ticker)}/experts/read`} saved={data.views} what="their reasons" /></div>}
    </section>
  );
}

export function IpoExperts({ symbol }: { symbol: string }) {
  const [saved, setSaved] = useState<{ views: Views | null; articles: Story[] } | null>(null);
  useEffect(() => {
    let cancelled = false;
    api.get<{ views: Views | null; articles: Story[] }>(`/api/ipos/${encodeURIComponent(symbol)}/experts`).then((d) => !cancelled && setSaved(d)).catch(() => !cancelled && setSaved({ views: null, articles: [] }));
    return () => {
      cancelled = true;
    };
  }, [symbol]);
  if (!saved) return null;
  return (
    <section className="bg-surface border border-border rounded-card p-5 space-y-3">
      <div><h2 className="card-title">What brokerages say about this IPO</h2><p className="text-xs text-mutedText mt-0.5">Who says subscribe or avoid, and why. These are their opinions, separate from the checks on this page.</p></div>
      <ExpertReasons path={`/api/ipos/${encodeURIComponent(symbol)}/experts/read`} saved={saved.views} what="their views" />
      {saved.articles.length > 0 && <div className="topic space-y-4"><h3 className="sub-title">Reviews and articles</h3><StoryList items={saved.articles} /></div>}
    </section>
  );
}

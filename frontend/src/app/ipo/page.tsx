"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { CHECK_TONE, ipoLink, Issue, priceBand } from "@/lib/ipo";
import { errorText, rupees, shortDate, signed } from "@/lib/research";

interface Recent {
  count: number;
  below_issue: number;
  first_day_up: number;
  median_gain_pct: number | null;
  items: { symbol: string; name: string; listed: string; issue_price: number; price: number; first_day_pct: number; gain_pct: number }[];
}

function IssueCard({ issue, rank }: { issue: Issue; rank: number | null }) {
  return (
    <article className="bg-surface border border-border rounded-card p-5 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1 min-w-0">
          <h3 className="font-heading font-bold text-base text-neutralText">
            {rank !== null && <span className="text-secondary mr-2">{rank}.</span>}
            <Link href={ipoLink(issue)} className="hover:text-positive">{issue.name}</Link>
          </h3>
          <p className="text-xs text-mutedText">
            {issue.stage === "open" ? "Open" : "Opens"} {shortDate(issue.opens)} to {shortDate(issue.closes)} · {priceBand(issue.price_band)}
            {issue.times_subscribed !== null && ` · Demand so far ${issue.times_subscribed}×`}
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs">
          {issue.sme && <span className="font-semibold px-2 py-0.5 rounded bg-amber-500/15 text-amber-400">SME: higher risk</span>}
          {issue.score !== null && <span className="text-neutralText"><b className="text-positive">{issue.good} good</b>, <b className="text-negative">{issue.bad} concerns</b> of {issue.judged}</span>}
        </div>
      </div>
      {issue.business && <p className="text-xs text-mutedText max-w-3xl">{issue.business}</p>}
      {issue.status !== "ready" && <p className="text-xs text-mutedText">{issue.status === "reading" ? "Reading its prospectus. This takes a minute or two for each IPO, then it is saved." : issue.message}</p>}
      {issue.status === "ready" && issue.score === null && <p className="text-xs text-amber-400">Too few of its figures could be confirmed to rank it.</p>}
      {issue.checks && (
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
          {issue.checks.filter((c) => c.status === "good" || c.status === "bad").map((c) => (
            <li key={c.title} className={CHECK_TONE[c.status]} title={c.text}>{c.status === "good" ? "✓" : "✗"} {c.title}</li>
          ))}
        </ul>
      )}
      <Link href={ipoLink(issue)} className="inline-block text-xs font-semibold text-positive hover:underline">Full research</Link>
    </article>
  );
}

export default function IpoPage() {
  const [issues, setIssues] = useState<Issue[] | null>(null);
  const [recent, setRecent] = useState<Recent | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [recentError, setRecentError] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    const load = async () => {
      try {
        const { items } = await api.get<{ items: Issue[] }>("/api/ipos/ranked");
        if (cancelled) return;
        setIssues(items);
        setError(null);
        if (items.some((i) => i.status === "reading")) timer = setTimeout(load, 10000);
      } catch (e) {
        if (!cancelled) setError(errorText(e, "IPOs are unavailable. Make sure the backend is running."));
      }
    };
    load();
    api.get<Recent>("/api/ipos/recent").then(setRecent).catch((e) => setRecentError(errorText(e, "Recent IPO results are unavailable right now.")));
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, []);

  const ranked = issues?.filter((i) => i.score !== null) ?? [];
  const others = issues?.filter((i) => i.score === null) ?? [];

  return (
    <div className="space-y-8">
      <header className="space-y-2 max-w-3xl">
        <h1 className="font-heading font-bold text-2xl md:text-3xl text-neutralText">IPOs</h1>
        <p className="text-sm text-mutedText">Companies selling shares to the public for the first time, from the NSE. Read the prospectus before you apply.</p>
      </header>
      {error && <div role="alert" className="border border-negative/30 bg-negative/10 text-negative rounded-card p-4 text-sm">{error}</div>}

      {!issues && !error && <p className="text-sm text-mutedText">Loading…</p>}
      {issues?.length === 0 && <p className="text-sm text-mutedText">No IPO is open or announced on the NSE right now.</p>}
      {ranked.length > 0 && (
        <section className="space-y-3">
          <h2 className="font-heading font-bold text-lg text-neutralText">Strongest on the checks first</h2>
          <p className="text-sm text-mutedText max-w-3xl">
            Ranked by good points minus concerns in each company&apos;s own prospectus. A figure that could not be confirmed earns nothing, so an IPO with many unknowns ranks lower. First place means it looks healthiest here, not that its price will rise. The <Link href="/record" className="text-positive hover:underline">record</Link> will show whether these scores mean anything.
          </p>
          {ranked.map((i, n) => <IssueCard key={i.symbol} issue={i} rank={n + 1} />)}
        </section>
      )}
      {others.length > 0 && (
        <section className="space-y-3">
          <h2 className="font-heading font-bold text-lg text-neutralText">Not ranked yet</h2>
          {others.map((i) => <IssueCard key={i.symbol} issue={i} rank={null} />)}
        </section>
      )}

      <section className="bg-surface border border-border rounded-card p-5 space-y-4">
        <h2 className="font-heading font-bold text-lg text-neutralText">How the last year&apos;s IPOs turned out</h2>
        {recentError && <p className="text-sm text-negative">{recentError}</p>}
        {!recent && !recentError && <p className="text-sm text-mutedText">Checking prices since listing…</p>}
        {recent && recent.count > 0 && (
          <>
            <p className="text-sm text-neutralText">
              Of {recent.count} main-board IPOs, {recent.first_day_up} closed their first day above the issue price. Today {recent.below_issue} are below it, and the middle result is {signed(recent.median_gain_pct ?? 0)}.
            </p>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs min-w-[620px]">
                <thead><tr className="border-b border-border text-mutedText">
                  <th className="py-2.5 pr-3 font-semibold">Company</th><th className="py-2.5 px-3 font-semibold">Listed</th>
                  <th className="py-2.5 px-3 font-semibold text-right">Issue price</th><th className="py-2.5 px-3 font-semibold text-right">First day</th>
                  <th className="py-2.5 px-3 font-semibold text-right">Price now</th><th className="py-2.5 pl-3 font-semibold text-right">Since issue</th>
                </tr></thead>
                <tbody className="divide-y divide-border tabular-nums">
                  {(showAll ? recent.items : recent.items.slice(0, 15)).map((i) => (
                    <tr key={i.symbol}>
                      <td className="py-2.5 pr-3"><Link href={`/stock/${encodeURIComponent(`${i.symbol}.NS`)}`} className="font-semibold text-neutralText hover:text-positive">{i.name}</Link></td>
                      <td className="py-2.5 px-3 text-mutedText">{shortDate(i.listed)}</td>
                      <td className="py-2.5 px-3 text-right text-neutralText">{rupees(i.issue_price)}</td>
                      <td className={`py-2.5 px-3 text-right ${i.first_day_pct < 0 ? "text-negative" : "text-positive"}`}>{signed(i.first_day_pct)}</td>
                      <td className="py-2.5 px-3 text-right text-neutralText">{rupees(i.price)}</td>
                      <td className={`py-2.5 pl-3 text-right ${i.gain_pct < 0 ? "text-negative" : "text-positive"}`}>{signed(i.gain_pct)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {recent.items.length > 15 && <button onClick={() => setShowAll(!showAll)} className="text-xs font-semibold text-positive hover:underline">{showAll ? "Show fewer" : `Show all ${recent.items.length}`}</button>}
          </>
        )}
      </section>
    </div>
  );
}

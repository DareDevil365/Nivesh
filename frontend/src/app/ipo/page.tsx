"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { CHECK_TONE, CHECK_WORD, checkCount, ipoLink, Issue, priceBand } from "@/lib/ipo";
import { errorText, rupees, shortDate, signed } from "@/lib/research";

interface Recent {
  count: number;
  below_issue: number;
  first_day_up: number;
  median_gain_pct: number | null;
  items: { symbol: string; name: string; listed: string; issue_price: number; price: number; first_day_pct: number; gain_pct: number }[];
}

const STAGES = [
  ["open", "Open now", "No IPO is open today."],
  ["upcoming", "Coming up", "No dates have been announced on the NSE yet."],
] as const;

function IssueCard({ issue, rank }: { issue: Issue; rank: number | null }) {
  return (
    <article className="bg-surface border border-border rounded-card p-5 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1 min-w-0">
          <h3 className="sub-title">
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
        </div>
      </div>
      {issue.business && <p className="text-xs text-mutedText max-w-3xl">{issue.business}</p>}
      {issue.status !== "ready" && <p className="text-xs text-mutedText">{issue.status === "reading" ? "Reading its prospectus. This takes a minute or two for each IPO, then it is saved." : issue.message}</p>}
      {issue.status === "ready" && issue.score === null && <p className="text-xs text-amber-400">Too few of its figures could be confirmed to rank it.</p>}
      {!!issue.checks?.length && (
        <div className="space-y-1 text-sm">
          <p className="font-semibold text-neutralText">{checkCount(issue.checks)}</p>
          {(["good", "neutral", "bad", "unknown"] as const).map((status) => {
            const found = issue.checks!.filter((c) => c.status === status);
            return found.length > 0 && <p key={status} className="text-mutedText"><span className={`font-medium ${CHECK_TONE[status]}`}>{CHECK_WORD[status]}:</span> {found.map((c) => c.title).join(", ")}</p>;
          })}
        </div>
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

  // What a buyer on the open market got, who paid the first day's closing price instead of the issue price.
  const later = (recent?.items ?? []).map((i) => ((1 + i.gain_pct / 100) / (1 + i.first_day_pct / 100) - 1) * 100).sort((a, b) => a - b);
  const laterUp = later.filter((g) => g > 0).length;

  return (
    <div className="space-y-8">
      <header className="space-y-2 max-w-3xl">
        <h1 className="font-heading font-bold text-2xl md:text-3xl text-neutralText">IPOs</h1>
        <p className="text-sm text-mutedText">Companies selling shares to the public for the first time, from the NSE. Read the prospectus before you apply.</p>
      </header>
      {error && <div role="alert" className="border border-negative/30 bg-negative/10 text-negative rounded-card p-4 text-sm">{error}</div>}

      {!issues && !error && <p className="text-sm text-mutedText">Loading…</p>}
      {issues?.length === 0 && <p className="text-sm text-mutedText">No IPO is open or announced on the NSE right now.</p>}
      {!!issues?.length && (
        <p className="text-sm text-mutedText max-w-3xl">
          Within each list, the strongest on our checks of the prospectus come first. A figure that could not be confirmed earns nothing. First place means it looks healthiest here, not that its price will rise. The <Link href="/record" className="text-positive hover:underline">record</Link> will show whether these scores mean anything.
        </p>
      )}
      {STAGES.map(([stage, title, none]) => {
        const listed = issues?.filter((i) => i.stage === stage) ?? [];
        return !!issues?.length && (
          <section key={stage} className="space-y-3">
            <h2 className="card-title">{title}{listed.length > 0 && <span className="font-normal text-mutedText"> ({listed.length})</span>}</h2>
            {listed.length === 0 && <p className="text-sm text-mutedText">{none}</p>}
            {[...listed.filter((i) => i.score !== null), ...listed.filter((i) => i.score === null)].map((i, n) => <IssueCard key={i.symbol} issue={i} rank={i.score === null ? null : n + 1} />)}
          </section>
        );
      })}

      <section className="bg-surface border border-border rounded-card p-5 space-y-4">
        <h2 className="card-title">How the last year&apos;s IPOs turned out</h2>
        {recentError && <p className="text-sm text-negative">{recentError}</p>}
        {!recent && !recentError && <p className="text-sm text-mutedText">Checking prices since listing…</p>}
        {recent && recent.count > 0 && (
          <>
            <ul className="list-disc pl-5 space-y-1 text-sm text-neutralText max-w-3xl">
              <li>At the issue price: {recent.count - recent.below_issue} of {recent.count} are at or above it today, and the middle result is {signed(recent.median_gain_pct ?? 0)}. You only get this price if you are allotted shares.</li>
              <li>At the first day&apos;s closing price: {laterUp} of {later.length} are up since, and the middle result is {signed(later[Math.floor(later.length / 2)])}.</li>
            </ul>
            <p className="text-sm text-mutedText max-w-3xl">This is one year of main-board IPOs, many of them only weeks old. It shows how the market treated new issues, not which one to pick.</p>
            {showAll && <div className="overflow-x-auto">
              <table className="w-full text-left text-xs min-w-[620px]">
                <thead><tr className="border-b border-border text-mutedText">
                  <th className="py-2.5 pr-3 font-semibold">Company</th><th className="py-2.5 px-3 font-semibold">Listed</th>
                  <th className="py-2.5 px-3 font-semibold text-right">Issue price</th><th className="py-2.5 px-3 font-semibold text-right">First day</th>
                  <th className="py-2.5 px-3 font-semibold text-right">Price now</th><th className="py-2.5 pl-3 font-semibold text-right">Since issue</th>
                </tr></thead>
                <tbody className="divide-y divide-border tabular-nums">
                  {recent.items.map((i) => (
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
            </div>}
            {recent.items.length > 0 && <button onClick={() => setShowAll(!showAll)} aria-expanded={showAll} className="text-xs font-semibold text-positive hover:underline">{showAll ? "Hide the list" : `See all ${recent.items.length}`}</button>}
          </>
        )}
      </section>
    </div>
  );
}

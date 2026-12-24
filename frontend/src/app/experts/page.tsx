"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { errorText, shortDate, signed } from "@/lib/research";
import { Call, CallTable, ExpertReasons, Story, StoryList, Views } from "@/components/ExpertViews";

interface Experts {
  calls: Call[];
  calls_missing: boolean;
  weeks: number;
  stories: { stocks: Story[]; ipos: Story[]; outlook: Story[] };
  views: Views | null;
  record: { calls: number; reached_pct: number; promised_pct: number; gain_pct: number; nifty_pct: number; beat_nifty_pct: number; start: string; stop: string } | null;
}

const TONES = [["all", "All"], ["positive", "Buy"], ["neutral", "Hold"], ["negative", "Sell"]] as const;
const SHOWN = 12;

const Panel = ({ title, note, children }: { title: string; note: React.ReactNode; children: React.ReactNode }) => (
  <section className="bg-surface border border-border rounded-card p-5 space-y-4 min-w-0">
    <div><h2 className="font-heading font-bold text-lg text-neutralText">{title}</h2><p className="text-xs text-mutedText mt-0.5">{note}</p></div>
    {children}
  </section>
);

function Stories({ items, empty }: { items: Story[]; empty: string }) {
  const [all, setAll] = useState(false);
  if (!items.length) return <p className="text-sm text-mutedText">{empty}</p>;
  return (
    <>
      <StoryList items={all ? items : items.slice(0, 6)} />
      {items.length > 6 && <button onClick={() => setAll(!all)} className="text-xs font-semibold text-positive hover:underline">{all ? "Show fewer" : `Show all ${items.length}`}</button>}
    </>
  );
}

export default function ExpertsPage() {
  const [data, setData] = useState<Experts | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tone, setTone] = useState<(typeof TONES)[number][0]>("all");
  const [all, setAll] = useState(false);

  useEffect(() => {
    api.get<Experts>("/api/experts").then(setData).catch((e) => setError(errorText(e, "Expert views are unavailable. Make sure the backend is running.")));
  }, []);

  const calls = useMemo(() => (data?.calls ?? []).filter((c) => tone === "all" || c.tone === tone), [data, tone]);
  return (
    <div className="space-y-6">
      <header className="space-y-2 max-w-3xl">
        <h1 className="font-heading font-bold text-2xl md:text-3xl text-neutralText">Worth looking into</h1>
        <p className="text-sm text-mutedText">Stocks and IPOs that brokerages and market experts are writing about, with the date and source of each. Use it to find ideas, then check the company yourself. Many brokerages earn from trading or from the companies they cover, so treat a call as an opinion.</p>
      </header>
      {error && <p role="alert" className="text-sm text-negative">{error}</p>}
      {!data && !error && <p className="text-sm text-mutedText">Collecting what experts published. The first time can take 15 seconds…</p>}
      {data && (
        <>
          <Panel title="This week in short" note="The shares and sectors experts point to, with their reasons.">
            <ExpertReasons path="/api/experts/read" saved={data.views} what="this week's views" />
          </Panel>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
            <Panel title="Stocks being discussed" note="From financial newspapers in the last 7 days."><Stories items={data.stories.stocks} empty="Nothing found this week." /></Panel>
            <div className="space-y-6 min-w-0">
              <Panel title="IPOs being reviewed" note={<>Last 7 days. See the <Link href="/ipo" className="text-positive hover:underline">IPO page</Link> for our own checks.</>}><Stories items={data.stories.ipos} empty="No IPO review found this week." /></Panel>
              <Panel title="Where experts see the market going" note="Interviews and outlooks from the last 7 days."><Stories items={data.stories.outlook} empty="Nothing found this week." /></Panel>
            </div>
          </div>
          <Panel title="Latest brokerage calls" note={`Published in the last ${data.weeks} weeks. A target is where the brokerage thinks the price may be in about a year.`}>
            {data.record && (
              <p className="rounded-lg border border-border bg-bg p-3 text-sm text-neutralText">
                <b>How did past calls do?</b> We checked {data.record.calls} &ldquo;buy&rdquo; calls from {shortDate(data.record.start)} to {shortDate(data.record.stop)} one year later. {data.record.reached_pct}% reached their target. The middle call promised {signed(data.record.promised_pct)} and returned {signed(data.record.gain_pct)}, while the Nifty 50 returned {signed(data.record.nifty_pct)}.
                <span className="block text-xs text-mutedText">This is a small sample from one period, so it is a caution, not a verdict on any brokerage.</span>
              </p>
            )}
            <div className="flex flex-wrap gap-2" role="group" aria-label="Filter calls">
              {TONES.map(([key, label]) => (
                <button key={key} aria-pressed={tone === key} onClick={() => { setTone(key); setAll(false); }} className={`rounded-lg border px-3 py-1.5 text-xs font-semibold ${tone === key ? "border-primary bg-primary/20 text-neutralText" : "border-border text-mutedText hover:text-neutralText"}`}>
                  {label} ({key === "all" ? data.calls.length : data.calls.filter((c) => c.tone === key).length})
                </button>
              ))}
            </div>
            {data.calls_missing && <p className="text-xs text-amber-400">Google News did not answer every search, so some calls may be missing. Try again in 10 minutes.</p>}
            {calls.length ? <CallTable calls={all ? calls : calls.slice(0, SHOWN)} /> : <p className="text-sm text-mutedText">None found.</p>}
            {calls.length > SHOWN && <button onClick={() => setAll(!all)} className="text-xs font-semibold text-positive hover:underline">{all ? "Show fewer" : `Show all ${calls.length}`}</button>}
          </Panel>
        </>
      )}
    </div>
  );
}

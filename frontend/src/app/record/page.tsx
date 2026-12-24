"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { errorText, shortDate, signed } from "@/lib/research";

interface Result { count: number; enough: boolean; lead_pct: number | null; beat_pct: number | null }
interface Record_ {
  as_of: string;
  paper: { start: string; days: number; rule_pct: number; nifty_pct: number; months: { date: string; bought: number; sold: number }[]; holdings: string[] } | null;
  sample: { label: string; saved: number; results: Record<string, Result> }[];
  sample_start: string | null;
  ipos: { symbol: string; name: string; sme: boolean; date: string; score: number; listed: string | null; first_day_pct: number | null; gain_pct: number | null }[];
  enough: number;
  pages: { page: string; count: number; last: string }[];
}

const YEAR = 365;
const cell = (v: number | null) => (v === null ? <span className="text-mutedText">—</span> : <span className={v < 0 ? "text-negative" : "text-positive"}>{signed(v)}</span>);
const Panel = ({ title, note, children }: { title: string; note: string; children: React.ReactNode }) => (
  <section className="bg-surface border border-border rounded-card p-5 space-y-4 min-w-0">
    <div><h2 className="font-heading font-bold text-lg text-neutralText">{title}</h2><p className="text-xs text-mutedText mt-0.5 max-w-3xl">{note}</p></div>
    {children}
  </section>
);
const HEAD = "py-2 pr-3 font-semibold";

export default function RecordPage() {
  const [data, setData] = useState<Record_ | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.get<Record_>("/api/record").then(setData).catch((e) => setError(errorText(e, "The record is unavailable. Make sure the backend is running.")));
  }, []);

  const paper = data?.paper;
  return (
    <div className="space-y-6">
      <header className="space-y-2 max-w-3xl">
        <h1 className="font-heading font-bold text-2xl md:text-3xl text-neutralText">Is this app any good?</h1>
        <p className="text-sm text-mutedText">Its calls are saved on the day they are made and checked later against the Nifty 50. Nothing is changed afterwards, so bad calls stay visible. If the app does not beat the Nifty here, an index fund is the better choice.</p>
      </header>
      {error && <p role="alert" className="text-sm text-negative">{error}</p>}
      {!data && !error && <p className="text-sm text-mutedText">Loading the record…</p>}
      {data && (
        <>
          <Panel title="The Ideas rule, with pretend money" note="Equal money in the rule's 30 shares, changed once a month, with 0.5% cost on each trade and before tax.">
            {!paper ? <p className="text-sm text-mutedText">The first list is saved a few minutes after the backend starts.</p> : (
              <div className="space-y-3 text-sm">
                <dl className="grid grid-cols-2 md:grid-cols-4 gap-4">
                  <div><dt className="text-xs text-mutedText">Started</dt><dd className="text-neutralText">{shortDate(paper.start)}</dd></div>
                  <div><dt className="text-xs text-mutedText">The rule</dt><dd className="font-semibold">{cell(paper.rule_pct)}</dd></div>
                  <div><dt className="text-xs text-mutedText">Nifty 50</dt><dd className="font-semibold">{cell(paper.nifty_pct)}</dd></div>
                  <div><dt className="text-xs text-mutedText">Months saved</dt><dd className="text-neutralText">{paper.months.length}</dd></div>
                </dl>
                {paper.days < YEAR && <p className="text-amber-400">Too early to judge: {paper.days} {paper.days === 1 ? "day" : "days"} so far. Wait at least a year, because luck decides most short results.</p>}
                <details className="text-xs text-mutedText">
                  <summary className="cursor-pointer hover:text-neutralText">Shares held now ({paper.holdings.length})</summary>
                  <p className="mt-2 flex flex-wrap gap-x-3 gap-y-1">{paper.holdings.map((t) => <Link key={t} href={`/stock/${encodeURIComponent(t)}`} className="text-positive hover:underline">{t.replace(".NS", "")}</Link>)}</p>
                </details>
              </div>
            )}
          </Panel>

          <Panel title="Verdicts and Snowflake" note={`Each month the same spread of about 50 companies is judged: every 10th of the 500 largest. The figures show how far the middle company ended above or below the Nifty 50, without dividends.${data.sample_start ? ` Saved since ${shortDate(data.sample_start)}.` : ""}`}>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] text-left text-sm">
                <thead><tr className="border-b border-border text-xs text-mutedText"><th className={HEAD}>What the app said</th><th className={`${HEAD} text-right`}>Calls saved</th><th className={`${HEAD} text-right`}>After 3 months</th><th className={`${HEAD} text-right`}>After 12 months</th></tr></thead>
                <tbody className="divide-y divide-border">
                  {data.sample.map((s) => (
                    <tr key={s.label}>
                      <td className="py-2.5 pr-3 text-neutralText">{s.label}</td>
                      <td className="py-2.5 pr-3 text-right tabular-nums text-neutralText">{s.saved}</td>
                      {Object.entries(s.results).map(([name, r]) => (
                        <td key={name} className="py-2.5 pr-3 text-right tabular-nums">
                          {r.enough ? <>{cell(r.lead_pct)}<span className="block text-xs text-mutedText">{r.beat_pct}% beat the Nifty, {r.count} calls</span></> : <span className="text-xs text-mutedText">{r.count ? `${r.count} of ${data.enough} needed` : "Not due yet"}</span>}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="text-xs text-mutedText">If &ldquo;undervalued&rdquo; or a high Snowflake does no better than the whole sample, that score does not help you pick shares.</p>
          </Panel>

          <Panel title="IPO scores" note="The first score each IPO got before it listed, and what happened to its price.">
            {data.ipos.length === 0 ? <p className="text-sm text-mutedText">None saved yet.</p> : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[560px] text-left text-sm">
                  <thead><tr className="border-b border-border text-xs text-mutedText"><th className={HEAD}>IPO</th><th className={HEAD}>Scored on</th><th className={`${HEAD} text-right`}>Score</th><th className={`${HEAD} text-right`}>First day</th><th className={`${HEAD} text-right`}>Now</th></tr></thead>
                  <tbody className="divide-y divide-border">
                    {data.ipos.map((i) => (
                      <tr key={i.symbol}>
                        <td className="py-2.5 pr-3">{i.listed ? <Link href={`/stock/${encodeURIComponent(`${i.symbol}.NS`)}`} className="font-semibold text-neutralText hover:text-positive">{i.name}</Link> : <Link href={`/ipo/${encodeURIComponent(i.symbol)}?series=${i.sme ? "SME" : "EQ"}`} className="font-semibold text-neutralText hover:text-positive">{i.name}</Link>}</td>
                        <td className="py-2.5 pr-3 whitespace-nowrap text-mutedText">{shortDate(i.date)}</td>
                        <td className="py-2.5 pr-3 text-right tabular-nums text-neutralText">{i.score}</td>
                        <td className="py-2.5 pr-3 text-right tabular-nums">{i.listed ? cell(i.first_day_pct) : <span className="text-xs text-mutedText">Not listed yet</span>}</td>
                        <td className="py-2.5 pr-3 text-right tabular-nums">{cell(i.gain_pct)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>

          <Panel title="Pages you use" note="Counted only on this computer. After two or three months, remove what you never open.">
            {data.pages.length === 0 ? <p className="text-sm text-mutedText">Counting starts now.</p> : (
              <ul className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-x-8 gap-y-2 text-sm">
                {data.pages.map((p) => <li key={p.page} className="flex justify-between gap-3"><span className="text-neutralText capitalize">{p.page}</span><span className="text-mutedText">{p.count}×, last {shortDate(p.last)}</span></li>)}
              </ul>
            )}
          </Panel>
          <p className="text-xs text-mutedText">This record is a file on this computer. <a href="/api/record/export" download="nivesh-record.json" className="text-positive hover:underline">Download a copy</a> now and then. New calls are saved only while the backend is running, so start it at least once a month.</p>
        </>
      )}
    </div>
  );
}

"use client";

import React, { useEffect, useRef, useState } from "react";
import { CalendarClock, Loader2, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import { errorText, Filing, shortDate } from "@/lib/research";
import { FilingRow } from "@/components/FilingsList";
import SocialPosts from "@/components/SocialPosts";

type Status = "official" | "asked" | "replied" | "denied" | "reported" | "rumour" | "other";

interface Item {
  id: string;
  status: Status;
  published: string;
  title: string;
  routine: boolean;
  about?: string | null;
  filing?: Filing;
  source?: string;
  url?: string;
  tag?: string;
  also_in?: number;
  reply?: { status: Status; published: string; url: string | null };
}

interface Timeline {
  name: string;
  items: Item[];
  events: { date: string; kind: string; text: string }[];
  problems: string[];
  from: string;
  next_before: string | null;
}

interface Summary {
  available: boolean;
  reason?: string;
  summary?: string;
  positives?: string[];
  risks?: string[];
  check_next?: string[];
}

const STATUS: Record<Status, { text: string; className: string }> = {
  official: { text: "Official", className: "bg-positive/20 text-positive" },
  asked: { text: "NSE asked the company", className: "bg-amber-400/20 text-amber-300" },
  replied: { text: "Company replied", className: "bg-positive/20 text-positive" },
  denied: { text: "Company called it false", className: "bg-negative/20 text-negative" },
  reported: { text: "Reported", className: "bg-secondary/20 text-secondary" },
  rumour: { text: "Rumour", className: "bg-amber-400/20 text-amber-300" },
  other: { text: "Other website", className: "bg-bg text-mutedText" },
};

const RUMOUR_STATUSES: Status[] = ["rumour", "asked", "replied", "denied"];
const FILTERS: Record<string, (i: Item) => boolean> = {
  All: () => true,
  Official: (i) => !!i.filing,
  Newspapers: (i) => !i.filing,
  Rumours: (i) => RUMOUR_STATUSES.includes(i.status),
  Warnings: (i) => i.tag === "risk" || i.filing?.category === "risk",
};

function Badge({ status }: { status: Status }) {
  return <span className={`px-2 py-0.5 rounded font-semibold ${STATUS[status].className}`}>{STATUS[status].text}</span>;
}

function Points({ title, items }: { title: string; items?: string[] }) {
  if (!items?.length) return null;
  return (
    <div>
      <p className="font-semibold text-neutralText">{title}</p>
      <ul className="list-disc pl-4 text-mutedText">{items.map((i) => <li key={i}>{i}</li>)}</ul>
    </div>
  );
}

function Story({ item }: { item: Item }) {
  return (
    <li className="py-3 space-y-1.5">
      <div className="flex flex-wrap items-center gap-2 text-[11px] text-mutedText">
        <Badge status={item.status} />
        {item.tag === "risk" && <span className="font-semibold text-negative">Possible risk</span>}
        <span>{shortDate(item.published)}</span>
      </div>
      <a href={item.url} target="_blank" rel="noreferrer" className="block text-sm text-neutralText hover:text-positive break-words">{item.title}</a>
      <p className="text-[11px] text-mutedText">
        {item.source}
        {!!item.also_in && ` and ${item.also_in} other${item.also_in > 1 ? "s" : ""}`}
        {item.status === "rumour" && " · not confirmed by the company"}
      </p>
      {item.reply && (
        <p className="text-xs text-neutralText">
          {STATUS[item.reply.status].text} on {shortDate(item.reply.published)}.{" "}
          {item.reply.url && <a href={item.reply.url} target="_blank" rel="noreferrer" className="font-semibold text-positive hover:underline">Read it</a>}
        </p>
      )}
    </li>
  );
}

export default function NewsAndFilings({ ticker }: { ticker: string }) {
  const [timeline, setTimeline] = useState<Timeline | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [filter, setFilter] = useState("All");
  const [showOther, setShowOther] = useState(false);
  const [showRoutine, setShowRoutine] = useState(false);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [summarizing, setSummarizing] = useState(false);
  const current = useRef(ticker);
  const path = `/api/stocks/${encodeURIComponent(ticker)}`;

  useEffect(() => {
    let cancelled = false;
    current.current = ticker;
    setTimeline(null);
    setError(null);
    setSummary(null);
    setLoadingOlder(false);
    api
      .get<Timeline>(`${path}/timeline`)
      .then((d) => !cancelled && setTimeline(d))
      .catch((e) => !cancelled && setError(errorText(e, "News is unavailable right now.")));
    return () => {
      cancelled = true;
    };
  }, [ticker, path]);

  const loadOlder = async () => {
    if (!timeline?.next_before) return;
    setLoadingOlder(true);
    setError(null);
    try {
      const older = await api.get<Timeline>(`${path}/timeline?before=${timeline.next_before}`);
      if (current.current !== ticker) return;
      setTimeline({
        ...timeline, from: older.from, next_before: older.next_before, items: [...timeline.items, ...older.items],
        problems: Array.from(new Set([...timeline.problems, ...older.problems])),
      });
    } catch (e) {
      if (current.current === ticker) setError(errorText(e, "Older news could not be loaded right now."));
    } finally {
      if (current.current === ticker) setLoadingOlder(false);
    }
  };

  const summarize = async () => {
    setSummarizing(true);
    try {
      const result = await api.post<Summary>(`${path}/news/summary`);
      if (current.current === ticker) setSummary(result);
    } catch (e) {
      if (current.current === ticker) setSummary({ available: false, reason: errorText(e, "The summary is unavailable right now.") });
    } finally {
      setSummarizing(false);
    }
  };

  const items = timeline?.items ?? [];
  const shown = items.filter((i) => FILTERS[filter](i) && (showOther || i.status !== "other") && (showRoutine || !i.routine));
  const others = items.filter((i) => i.status === "other").length;
  const routine = items.filter((i) => i.routine).length;

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
      <section className="lg:col-span-2 min-w-0 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 className="font-heading font-bold text-base text-neutralText">News timeline</h3>
            <p className="text-xs text-mutedText">
              NSE filings, newspapers and rumours together{timeline && `, back to ${shortDate(timeline.from)}`}. No free source has every article.
            </p>
          </div>
          {timeline && !summary?.available && (
            <button onClick={summarize} disabled={summarizing} className="inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-lg border border-primary/40 bg-primary/20 text-neutralText disabled:opacity-60">
              {summarizing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Sparkles className="w-3.5 h-3.5" />}
              {summarizing ? "Reading…" : "Summarise"}
            </button>
          )}
        </div>

        {summary && !summary.available && <p className="text-xs text-negative">{summary.reason}</p>}
        {summary?.available && (
          <div className="bg-bg border border-border rounded-lg p-3 space-y-2 text-xs">
            <p className="text-neutralText">{summary.summary}</p>
            <Points title="Positives" items={summary.positives} />
            <Points title="Risks" items={summary.risks} />
            <Points title="Check next" items={summary.check_next} />
            <p className="text-mutedText">Written by AI from the headlines only, not the full articles.</p>
          </div>
        )}

        {timeline && (
          <div className="flex flex-wrap items-center gap-2 text-xs">
            {Object.keys(FILTERS).map((f) => (
              <button key={f} onClick={() => setFilter(f)} aria-pressed={filter === f} className={`px-3 py-1.5 rounded-lg border font-semibold ${filter === f ? "border-primary bg-primary/25 text-neutralText" : "border-border text-mutedText hover:text-neutralText"}`}>
                {f}
              </button>
            ))}
            {others > 0 && (
              <label className="inline-flex items-center gap-1.5 text-mutedText">
                <input type="checkbox" checked={showOther} onChange={(e) => setShowOther(e.target.checked)} /> Other websites ({others})
              </label>
            )}
            {routine > 0 && (
              <label className="inline-flex items-center gap-1.5 text-mutedText">
                <input type="checkbox" checked={showRoutine} onChange={(e) => setShowRoutine(e.target.checked)} /> Routine notices ({routine})
              </label>
            )}
          </div>
        )}

        {timeline?.problems.map((p) => <p key={p} className="text-xs text-amber-300">{p}</p>)}
        {!timeline && !error && <p className="py-4 text-sm text-mutedText">Collecting news. The first visit can take about 15 seconds…</p>}
        {timeline && shown.length === 0 && <p className="py-4 text-sm text-mutedText">Nothing to show for this choice since {shortDate(timeline.from)}.</p>}

        <ul className="divide-y divide-border">
          {shown.map((i) =>
            i.filing ? (
              <FilingRow key={i.id} filing={i.about ? { ...i.filing, kind: `NSE asked about: “${i.about}”` } : i.filing} status={<Badge status={i.status} />} />
            ) : (
              <Story key={i.id} item={i} />
            )
          )}
        </ul>

        {error && <p className="py-2 text-sm text-negative">{error}</p>}
        {timeline?.next_before && (
          <button onClick={loadOlder} disabled={loadingOlder} className="inline-flex items-center gap-2 text-xs font-semibold px-4 py-2 rounded-lg border border-border text-neutralText hover:border-primary disabled:opacity-60">
            {loadingOlder && <Loader2 className="w-3.5 h-3.5 animate-spin" />}
            {loadingOlder ? "Loading older news…" : "Load older news"}
          </button>
        )}
      </section>

      <div className="min-w-0 space-y-8">
        <section className="space-y-3">
          <h3 className="flex items-center gap-2 font-heading font-bold text-base text-neutralText">
            <CalendarClock className="w-4 h-4" /> Coming up
          </h3>
          {timeline?.events.length === 0 && <p className="text-sm text-mutedText">Nothing announced to the NSE yet.</p>}
          <ul className="space-y-3">
            {timeline?.events.map((e) => (
              <li key={`${e.date}-${e.text}`} className="text-xs">
                <p className="font-semibold text-neutralText">{shortDate(e.date)} · {e.kind}</p>
                <p className="text-mutedText break-words">{e.text}</p>
              </li>
            ))}
          </ul>
        </section>
        {timeline && <SocialPosts ticker={ticker} name={timeline.name} />}
      </div>
    </div>
  );
}

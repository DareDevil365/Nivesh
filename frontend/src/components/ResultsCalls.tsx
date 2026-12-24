"use client";

import React, { useEffect, useState } from "react";
import { ExternalLink, Loader2 } from "lucide-react";
import { api } from "@/lib/api";
import { errorText, shortDate } from "@/lib/research";

interface Said { text: string; quote: string; page: number }
interface Target extends Said { due: string | null }
interface Then extends Target { later: (Said & { filed: string; url: string; verdict: "met" | "missed" | null; new_target: boolean }) | null }
interface Part { status: "reading" | "ready" | "unavailable"; message?: string; call?: { filed: string; url: string } }
interface Calls {
  summary: Part & { points?: (Said & { kind: "good" | "bad" | "neutral" })[]; targets?: Target[] };
  then: (Part & { targets?: Then[] }) | null;
}

const KIND = { good: ["Good", "text-positive"], bad: ["Bad", "text-negative"], neutral: ["Note", "text-mutedText"] } as const;
const CARD = "bg-surface border border-border rounded-card p-5 space-y-4";

const Quote = ({ said, url }: { said: Said; url: string }) => (
  <details className="mt-1 text-xs text-mutedText">
    <summary className="cursor-pointer hover:text-neutralText">Their words</summary>
    <p className="mt-1">“{said.quote}” <a href={`${url}#page=${said.page}`} target="_blank" rel="noreferrer" className="text-accent hover:underline">Page {said.page}</a></p>
  </details>
);

const Status = ({ part, reading }: { part: Part; reading: string }) =>
  part.status === "reading" ? (
    <p className="flex items-center gap-2 text-sm text-mutedText"><Loader2 className="w-4 h-4 animate-spin text-accent" />{reading}</p>
  ) : (
    <p className="text-sm text-mutedText">{part.message}</p>
  );

const Source = ({ call }: { call: { filed: string; url: string } }) => (
  <a href={call.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-sm text-accent hover:underline">
    Transcript filed {shortDate(call.filed)} <ExternalLink className="w-3 h-3" />
  </a>
);

export function ResultsCalls({ ticker }: { ticker: string }) {
  const [data, setData] = useState<Calls | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    setData(null);
    setError(null);
    const load = async () => {
      try {
        const result = await api.get<Calls>(`/api/companies/${encodeURIComponent(ticker)}/calls`);
        if (cancelled) return;
        setData(result);
        if (result.summary.status === "reading" || result.then?.status === "reading") timer = setTimeout(load, 5000);
      } catch (e) {
        if (!cancelled) setError(errorText(e, "Results calls are unavailable right now."));
      }
    };
    load();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [ticker]);

  if (error) return <p role="alert" className="text-sm text-negative">{error}</p>;
  if (!data) return <p className="flex items-center gap-2 text-sm text-mutedText"><Loader2 className="w-4 h-4 animate-spin text-accent" />Looking for call transcripts…</p>;
  const { summary, then } = data;

  return (
    <div className="space-y-6">
      <section className={CARD}>
        <div>
          <h2 className="font-bold text-lg text-neutralText">What management said in the latest results call</h2>
          <p className="text-sm text-mutedText">After each quarter, management explains the results and answers investors. They tend to stress the good parts.</p>
        </div>
        {summary.status !== "ready" || !summary.call ? <Status part={summary} reading="Reading the latest call. The first time takes about a minute, then it is saved." /> : (
          <>
            <ul className="space-y-3">
              {summary.points?.map((p, n) => (
                <li key={n} className="flex gap-3 text-sm">
                  <span className={`w-10 shrink-0 font-semibold ${KIND[p.kind][1]}`}>{KIND[p.kind][0]}</span>
                  <div className="min-w-0"><p className="text-neutralText">{p.text}</p><Quote said={p} url={summary.call!.url} /></div>
                </li>
              ))}
            </ul>
            {!!summary.targets?.length && (
              <div className="border-t border-border pt-4 space-y-3">
                <h3 className="font-semibold text-neutralText">Targets to watch</h3>
                <ul className="space-y-3">
                  {summary.targets.map((t, n) => (
                    <li key={n} className="text-sm"><p className="text-neutralText">{t.text}{t.due && <span className="text-mutedText"> When: {t.due}.</span>}</p><Quote said={t} url={summary.call!.url} /></li>
                  ))}
                </ul>
              </div>
            )}
            <Source call={summary.call} />
          </>
        )}
      </section>

      {then && (
        <section className={CARD}>
          <div>
            <h2 className="font-bold text-lg text-neutralText">What they promised a year ago, and what happened</h2>
            <p className="text-sm text-mutedText">Met or missed appears only when the final number for the same measure and period could be compared. Otherwise, compare the two statements yourself.</p>
          </div>
          {then.status !== "ready" || !then.call ? <Status part={then} reading="Comparing last year's targets with the calls since. This can take two minutes the first time." /> : (
            <>
              {!then.targets?.length && <p className="text-sm text-mutedText">No target that could be checked was found in that call.</p>}
              <ul className="divide-y divide-border">
                {then.targets?.map((t, n) => (
                  <li key={n} className="grid grid-cols-1 md:grid-cols-2 gap-x-8 gap-y-3 py-4 first:pt-0 text-sm">
                    <div><p className="text-xs text-mutedText">Then, {shortDate(then.call!.filed)}</p><p className="text-neutralText">{t.text}{t.due && <span className="text-mutedText"> When: {t.due}.</span>}</p><Quote said={t} url={then.call!.url} /></div>
                    {t.later ? (
                      <div>
                        <p className="text-xs text-mutedText">{t.later.new_target ? "New target since" : "Since"}, {shortDate(t.later.filed)}{t.later.verdict && <span className={`ml-2 font-semibold ${t.later.verdict === "met" ? "text-positive" : "text-negative"}`}>{t.later.verdict === "met" ? "Met" : "Missed"}</span>}</p>
                        <p className="text-neutralText">{t.later.text}</p><Quote said={t.later} url={t.later.url} />
                      </div>
                    ) : <p className="text-mutedText md:pt-4">The app found no clear answer in the later calls. That does not mean the target was missed.</p>}
                  </li>
                ))}
              </ul>
              <Source call={then.call} />
            </>
          )}
        </section>
      )}
      <p className="text-xs text-mutedText">AI picks and rewords these points. Code checks that each quote is in the transcript, but the wording can still miss context, so read the quote before relying on it.</p>
    </div>
  );
}

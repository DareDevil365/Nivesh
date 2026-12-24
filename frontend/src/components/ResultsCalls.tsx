"use client";

import React, { useEffect, useState } from "react";
import { ExternalLink, Loader2 } from "lucide-react";
import { api } from "@/lib/api";
import { errorText, shortDate } from "@/lib/research";

interface Said { text: string; quote: string; page: number }
interface Target extends Said { due: string | null }
interface Then extends Target { later: (Said & { filed: string; url: string; verdict: "met" | "missed" | null; new_target: boolean }) | null }
interface Part { status: "reading" | "ready" | "unavailable"; message?: string; call?: { filed: string; url: string } }
interface Question { question: string; question_quote: string; question_page: number; asker: string | null; answer: Said }
interface OneCall { summary: Calls["summary"]; questions: Part & { questions?: Question[] } }
interface PastCall { filed: string; transcript: string | null; recording: string | null; presentation: string | null }
interface Calls {
  history: PastCall[];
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

const Points = ({ summary }: { summary: Calls["summary"] }) => (
  <>
    <ul className="rows">
      {summary.points?.map((p, n) => (
        <li key={n} className="flex gap-3 text-sm">
          <span className={`w-10 shrink-0 font-semibold ${KIND[p.kind][1]}`}>{KIND[p.kind][0]}</span>
          <div className="min-w-0"><p className="text-neutralText">{p.text}</p><Quote said={p} url={summary.call!.url} /></div>
        </li>
      ))}
    </ul>
    {!!summary.targets?.length && (
      <div className="topic space-y-4">
        <h3 className="sub-title">Targets they gave</h3>
        <ul className="rows">
          {summary.targets.map((t, n) => (
            <li key={n} className="text-sm"><p className="text-neutralText">{t.text}{t.due && <span className="text-mutedText"> When: {t.due}.</span>}</p><Quote said={t} url={summary.call!.url} /></li>
          ))}
        </ul>
      </div>
    )}
  </>
);

/** What investors asked in one call. With withSummary, also what management said. */
function CallDetails({ ticker, filed, withSummary = false }: { ticker: string; filed: string; withSummary?: boolean }) {
  const [data, setData] = useState<OneCall | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    setError(null);
    const load = async () => {
      try {
        const result = await api.get<OneCall>(`/api/companies/${encodeURIComponent(ticker)}/calls/one?filed=${encodeURIComponent(filed)}`);
        if (cancelled) return;
        setData(result);
        if (result.questions.status === "reading" || result.summary.status === "reading") timer = setTimeout(load, 5000);
      } catch (e) {
        if (!cancelled) setError(errorText(e, "This call is unavailable right now."));
      }
    };
    load();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [ticker, filed, tries]);

  if (error) return <p role="alert" className="text-sm text-negative">{error}</p>;
  if (!data) return <p className="text-sm text-mutedText">Loading…</p>;
  const { summary, questions } = data;
  return (
    <div className="space-y-5">
      {withSummary && (summary.status === "ready" && summary.call ? <Points summary={summary} /> : <Status part={summary} reading="Reading this call. It takes about a minute." />)}
      {withSummary && <h3 className="sub-title">Questions from investors</h3>}
      {questions.status !== "ready" || !questions.call ? (
        <div className="space-y-2">
          <Status part={questions} reading="Reading the questions. The first time takes about a minute, then they are saved." />
          {questions.status === "unavailable" && <button onClick={() => setTries(tries + 1)} className="text-sm text-accent hover:underline">Try again in two minutes</button>}
        </div>
      ) : (
        <ul className="rows">
          {questions.questions?.map((q, n) => (
            <li key={n} className="space-y-1 text-sm">
              <p className="font-semibold text-neutralText">{q.question}</p>
              {q.asker && <p className="text-xs text-mutedText">Asked by {q.asker}</p>}
              <p className="text-neutralText">{q.answer.text}</p>
              <details className="text-xs text-mutedText">
                <summary className="cursor-pointer hover:text-neutralText">Their words</summary>
                <p className="mt-1">Question: “{q.question_quote}” <a href={`${questions.call!.url}#page=${q.question_page}`} target="_blank" rel="noreferrer" className="text-accent hover:underline">Page {q.question_page}</a></p>
                <p className="mt-1">Answer: “{q.answer.quote}” <a href={`${questions.call!.url}#page=${q.answer.page}`} target="_blank" rel="noreferrer" className="text-accent hover:underline">Page {q.answer.page}</a></p>
              </details>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

const File = ({ url, label }: { url: string | null; label: string }) => (url ? <a href={url} target="_blank" rel="noreferrer" className="text-accent hover:underline">{label}</a> : null);

function PastCalls({ ticker, history }: { ticker: string; history: PastCall[] }) {
  const [open, setOpen] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  return (
    <section className={CARD}>
      <div>
        <h2 className="card-title">All investor calls</h2>
        <p className="text-sm text-mutedText">By the date the files reached the NSE. Some may be shareholder meetings or conferences.</p>
      </div>
      <ul className="rows">
        {history.slice(0, all ? undefined : 8).map((h) => (
          <li key={h.filed} className="text-sm space-y-4">
            <div className="flex flex-wrap items-center gap-x-5 gap-y-1">
              <span className="w-28 text-neutralText">{shortDate(h.filed)}</span>
              <File url={h.transcript} label="Transcript" /><File url={h.recording} label="Recording" /><File url={h.presentation} label="Presentation" />
              {h.transcript ? (
                <button onClick={() => setOpen(open === h.filed ? null : h.filed)} aria-expanded={open === h.filed} className="sm:ml-auto font-medium text-accent hover:underline">{open === h.filed ? "Close" : "Summary and questions"}</button>
              ) : <span className="sm:ml-auto text-mutedText">No transcript yet</span>}
            </div>
            {open === h.filed && <CallDetails ticker={ticker} filed={h.filed} withSummary />}
          </li>
        ))}
      </ul>
      {history.length > 8 && <button onClick={() => setAll(!all)} aria-expanded={all} className="text-sm text-accent hover:underline">{all ? "Show fewer" : `Show all ${history.length}`}</button>}
    </section>
  );
}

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
  const { summary, then, history } = data;

  return (
    <div className="space-y-6">
      <section className={CARD}>
        <div>
          <h2 className="card-title">What management said in the latest results call</h2>
          <p className="text-sm text-mutedText">After each quarter, management explains the results and answers investors. They tend to stress the good parts.</p>
        </div>
        {summary.status !== "ready" || !summary.call ? <Status part={summary} reading="Reading the latest call. The first time takes about a minute, then it is saved." /> : (
          <>
            <Points summary={summary} />
            <Source call={summary.call} />
          </>
        )}
      </section>

      {summary.call && (
        <section className={CARD}>
          <div>
            <h2 className="card-title">What investors asked, and the answers</h2>
            <p className="text-sm text-mutedText">From the same call. Analysts usually ask about the weak spots, so this part is often the most useful.</p>
          </div>
          <CallDetails ticker={ticker} filed={summary.call.filed} />
        </section>
      )}

      {then && (
        <section className={CARD}>
          <div>
            <h2 className="card-title">What they promised a year ago, and what happened</h2>
            <p className="text-sm text-mutedText">Met or missed appears only when the final number for the same measure and period could be compared. Otherwise, compare the two statements yourself.</p>
          </div>
          {then.status !== "ready" || !then.call ? <Status part={then} reading="Comparing last year's targets with the calls since. This can take two minutes the first time." /> : (
            <>
              {!then.targets?.length && <p className="text-sm text-mutedText">No target that could be checked was found in that call.</p>}
              <ul className="rows">
                {then.targets?.map((t, n) => (
                  <li key={n} className="grid grid-cols-1 md:grid-cols-2 gap-x-8 gap-y-3 text-sm">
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
      {history.length > 0 && <PastCalls ticker={ticker} history={history} />}
      <p className="text-xs text-mutedText">AI picks and rewords these points. Code checks that each quote is in the transcript, but the wording can still miss context, so read the quote before relying on it.</p>
    </div>
  );
}

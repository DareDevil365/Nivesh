"use client";

import React, { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { errorText, rupees, shortDate, signed, StockStatus } from "@/lib/research";
import SignalBadge from "@/components/SignalBadge";

interface Options {
  available: boolean;
  reason?: string;
  price: number;
  target: number;
  target_pct: number;
  usual_move: { two_days: number; week: number };
  cases: number;
  companies: number;
  gap_range: [number, number];
  below: boolean;
  against_nifty: { wait: number; hold: number };
  best: "sell" | "wait" | "hold" | "tie";
  wait: { days: number; reached_pct: number; missed_middle_pct: number | null }[];
  after: { days: number; lower_pct: number; middle_pct: number; bad_pct: number; good_pct: number; big_fall_pct: number }[];
  recovered_pct: number;
}

const BEST = {
  sell: "In similar past cases, selling did best on average: both waiting and holding fell behind the Nifty 50.",
  wait: "In similar past cases, waiting for this price did best on average.",
  hold: "In similar past cases, holding for six months did best on average.",
  tie: "In similar past cases the choices came out about the same, so the past does not settle it.",
};

const ANSWER: Record<string, string> = {
  sell: "The rule's answer: sell.",
  replace: "The rule's answer: sell and move to a stronger stock.",
  watch: "The rule's answer: keep it for now, but it is close to the sell line.",
  hold: "The rule's answer: keep holding.",
  unknown: "The rule cannot judge this stock yet.",
};

function OptionCard({ title, best, children }: { title: string; best: boolean; children: React.ReactNode }) {
  return (
    <div className={`rounded-lg border p-3 space-y-1.5 ${best ? "border-primary bg-primary/10" : "border-border bg-surface"}`}>
      <h4 className="font-semibold text-neutralText">{title}{best && <span className="ml-2 font-normal text-positive">did best in the past</span>}</h4>
      {children}
    </div>
  );
}

function OwnerOptions({ ticker }: { ticker: string }) {
  const [data, setData] = useState<Options | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [typed, setTyped] = useState("");
  const [target, setTarget] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .get<Options>(`/api/signals/options/${encodeURIComponent(ticker)}${target ? `?target=${target}` : ""}`)
      .then((d) => {
        if (cancelled) return;
        setData(d);
        setError(null);
        if (d.available) setTyped(String(d.target));
      })
      .catch((e) => !cancelled && setError(errorText(e, "The past cases are unavailable right now.")));
    return () => {
      cancelled = true;
    };
  }, [ticker, target]);

  if (error) return <p className="text-mutedText">{error}</p>;
  if (!data) return <p className="text-mutedText">Counting similar cases since 2010…</p>;
  if (!data.available) return <p className="text-mutedText">{data.reason}</p>;

  const [twoDays, , month] = data.wait;
  const half = data.after[2];
  const value = Number(typed);
  const apply = (e: React.FormEvent) => {
    e.preventDefault();
    if (value > data.price) setTarget(value);
  };
  return (
    <div className="space-y-3 border-t border-border pt-3">
      <p className="text-neutralText">{BEST[data.best]}</p>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-mutedText">
        <OptionCard title="Sell now" best={data.best === "sell"}>
          <p>No further risk in this stock, and the money is free for something else.</p>
          <p>What you give up: after a month, {100 - data.after[0].lower_pct}% of similar stocks were not lower.</p>
        </OptionCard>
        <OptionCard title={`Wait for ${rupees(data.target)}`} best={data.best === "wait"}>
          <form onSubmit={apply} className="flex gap-2">
            <label className="sr-only" htmlFor="target">Price to wait for</label>
            <input id="target" type="number" step="any" min={data.price} value={typed} onChange={(e) => setTyped(e.target.value)}
              className="w-24 bg-bg border border-border rounded px-2 py-1 text-neutralText focus:outline-none focus:border-primary" />
            <button type="submit" disabled={!(value > data.price)} className="font-semibold text-positive hover:underline disabled:opacity-40">Try this price</button>
          </form>
          <p>That is {signed(data.target_pct)}. It got there within 2 days {twoDays.reached_pct}% of the time, and within a month {month.reached_pct}%.</p>
          {month.missed_middle_pct !== null && <p>When it did not, the usual result after a month was {signed(month.missed_middle_pct)}.</p>}
          <p>Against the Nifty 50: {signed(data.against_nifty.wait)} on average.</p>
        </OptionCard>
        <OptionCard title={data.below ? "Hold for a recovery" : "Keep holding"} best={data.best === "hold"}>
          {data.below && <p>{data.recovered_pct}% climbed back above their sell line at some point in six months.</p>}
          <p>After six months the middle half ended between {signed(half.bad_pct)} and {signed(half.good_pct)}. {half.big_fall_pct}% had lost another 10% or more.</p>
          <p>Against the Nifty 50: {signed(data.against_nifty.hold)} on average.</p>
        </OptionCard>
      </div>
      <p className="text-mutedText">
        This stock normally moves about {data.usual_move.two_days}% in two days and {data.usual_move.week}% in a week. Counted from {data.cases.toLocaleString("en-IN")} past cases
        of {data.companies} companies that were {data.gap_range[0]}% to {data.gap_range[1]}% from their 200-day average with similar swings, failed companies included.
        Tax and trading costs are left out. The past does not tell which of these will happen now.
      </p>
    </div>
  );
}

export default function StockSignalCard({ ticker }: { ticker: string }) {
  const [status, setStatus] = useState<StockStatus | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setStatus(null);
    setError(null);
    api
      .get<{ items: StockStatus[] }>(`/api/signals/status?tickers=${encodeURIComponent(ticker)}`)
      .then((data) => !cancelled && setStatus(data.items[0]))
      .catch((e) => !cancelled && setError(errorText(e, "The trend signal is unavailable right now.")));
    return () => {
      cancelled = true;
    };
  }, [ticker]);

  return (
    <section className="bg-bg border border-border rounded-lg p-4 space-y-3 text-xs">
      <div className="flex flex-wrap items-center gap-3">
        <h3 className="font-heading font-bold text-sm text-neutralText">If you own this stock</h3>
        {status && <SignalBadge action={status.action} />}
      </div>
      {!status && <p className="text-mutedText">{error ?? "Checking the trend…"}</p>}
      {status && (
        <>
          <div className="space-y-1">
            <p className="text-sm font-semibold text-neutralText">{ANSWER[status.action]}</p>
            <p className="text-mutedText">{status.reason}</p>
          </div>
          {status.exit_price !== null && status.price !== null && (
            <div className="space-y-1">
              <p className="text-neutralText">Price {rupees(status.price)} · Sell line {rupees(status.exit_price)} · Prices as of {shortDate(status.as_of)}</p>
              <p className="text-mutedText">
                The sell line is the average price of the last 200 days, not a target.{" "}
                {status.price <= status.exit_price ? "This turns back to hold only if the price climbs above it." : "This turns to sell if the price falls below it."}
              </p>
            </div>
          )}
          {status.price !== null && <OwnerOptions key={ticker} ticker={ticker} />}
        </>
      )}
    </section>
  );
}

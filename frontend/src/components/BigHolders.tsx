"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { errorText, shortDate } from "@/lib/research";

export type Move = "new" | "more" | "less" | "same" | "gone" | "unknown";
interface Holder { name: string; kind: string; pct: number | null; before: number | null; change: Move }

const MOVES: Record<Move, [string, string]> = {
  new: ["New above 1%", "text-positive"], more: ["Raised", "text-positive"], less: ["Cut", "text-negative"], gone: ["Now below 1%", "text-negative"], same: ["No real change", "text-mutedText"], unknown: ["—", "text-mutedText"],
};
export const MoveText = ({ change }: { change: Move }) => <span className={`font-semibold ${MOVES[change][1]}`}>{MOVES[change][0]}</span>;
export const share = (v: number | null) => (v === null ? "—" : `${v.toFixed(2)}%`);

export default function BigHolders({ ticker }: { ticker: string }) {
  const [data, setData] = useState<{ quarter: string; previous: string | null; holders: Holder[] } | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    setError(null);
    api.get(`/api/market/holders/${encodeURIComponent(ticker)}`).then((d) => !cancelled && setData(d)).catch((e) => !cancelled && setError(errorText(e, "The big holders are unavailable right now.")));
    return () => {
      cancelled = true;
    };
  }, [ticker]);

  return (
    <section className="bg-surface border border-border rounded-card p-5 space-y-4">
      <div>
        <h2 className="card-title">Big funds that own it</h2>
        <p className="text-xs text-mutedText">Funds, insurers and foreign institutions holding more than 1%, {data ? `on ${shortDate(data.quarter)}` : "at the end of the last quarter"}. This comes out weeks later, so they may have sold since. <Link href="/market#big-investors" className="text-positive hover:underline">See everything each one owns</Link>.</p>
      </div>
      {!data && <p className="text-sm text-mutedText">{error ?? "Reading the shareholding file…"}</p>}
      {data?.holders.length === 0 && <p className="text-sm text-mutedText">No fund or institution holds more than 1%. That is common for small companies.</p>}
      {data && data.holders.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[520px] text-left text-sm">
            <thead><tr className="border-b border-border text-xs text-mutedText">
              <th className="py-2 pr-3 font-semibold">Name</th><th className="py-2 pr-3 font-semibold">Type</th><th className="py-2 pr-3 text-right font-semibold">Owns</th>
              <th className="py-2 pr-3 text-right font-semibold">{data.previous ? shortDate(data.previous) : "Quarter before"}</th><th className="py-2 font-semibold">Change</th>
            </tr></thead>
            <tbody className="divide-y divide-border tabular-nums">
              {data.holders.map((h) => (
                <tr key={h.name + h.kind}>
                  <td className="py-2.5 pr-3 font-semibold text-neutralText">{h.name}</td><td className="py-2.5 pr-3 text-mutedText">{h.kind}</td>
                  <td className="py-2.5 pr-3 text-right text-neutralText">{h.pct === null ? "below 1%" : share(h.pct)}</td><td className="py-2.5 pr-3 text-right text-mutedText">{h.before === null ? "not named" : share(h.before)}</td>
                  <td className="py-2.5"><MoveText change={h.change} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

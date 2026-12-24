"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { errorText, signed } from "@/lib/research";

interface Saved {
  id: string;
  name: string;
  strategy: { date_range?: { start: string; end: string } };
  result: { ticker: string; total_return_pct: number; cagr: number; max_drawdown_pct: number; sharpe_ratio: number; total_trades: number; win_rate_pct: number; buy_and_hold_pct: number };
}

export default function SavedStrategiesPage() {
  const [items, setItems] = useState<Saved[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get<{ leaderboard: Saved[] }>("/api/leaderboard").then((d) => setItems(d.leaderboard)).catch((e) => setError(errorText(e, "Your strategies could not be loaded. Make sure the backend is running.")));
  }, []);

  const remove = async (id: string) => {
    try {
      await api.delete(`/api/leaderboard/${encodeURIComponent(id)}`);
      setItems((all) => all?.filter((i) => i.id !== id) ?? null);
    } catch (e) {
      setError(errorText(e, "The strategy was not deleted."));
    }
  };

  return (
    <div className="space-y-6">
      <header className="space-y-2 max-w-3xl">
        <h1 className="font-heading font-bold text-2xl md:text-3xl text-neutralText">My saved strategies</h1>
        <p className="text-sm text-mutedText">Best return for the risk taken first. Compare each one with simply buying the stock and holding it.</p>
      </header>
      {error && <p role="alert" className="text-sm text-negative">{error}</p>}
      {!items && !error && <p className="text-sm text-mutedText">Loading…</p>}
      {items?.length === 0 && <p className="text-sm text-mutedText">None yet. Run a test in the <Link href="/backtester" className="font-semibold text-positive hover:underline">backtester</Link> and save it.</p>}
      {items && items.length > 0 && (
        <section className="bg-surface border border-border rounded-card p-5 overflow-x-auto">
          <table className="w-full text-left text-xs min-w-[820px]">
            <thead><tr className="border-b border-border text-mutedText">
              <th className="py-2.5 pr-3 font-semibold">Strategy</th>
              {["Return", "Buy and hold", "Per year", "Worst fall", "Sharpe", "Trades", "Trades won"].map((h) => <th key={h} className="py-2.5 px-3 text-right font-semibold">{h}</th>)}
              <th className="py-2.5 pl-3"><span className="sr-only">Delete</span></th>
            </tr></thead>
            <tbody className="divide-y divide-border tabular-nums">
              {items.map(({ id, name, strategy, result: r }) => (
                <tr key={id} className="text-neutralText">
                  <td className="py-3 pr-3"><Link href={`/backtester?saved=${encodeURIComponent(id)}`} className="font-semibold hover:text-positive">{name}</Link><span className="block text-mutedText">{r.ticker.replace(".NS", "")}{strategy.date_range && `, ${strategy.date_range.start} to ${strategy.date_range.end}`}</span></td>
                  <td className={`py-3 px-3 text-right font-semibold ${r.total_return_pct < r.buy_and_hold_pct ? "text-negative" : "text-positive"}`}>{signed(r.total_return_pct)}</td>
                  <td className="py-3 px-3 text-right">{signed(r.buy_and_hold_pct)}</td>
                  <td className="py-3 px-3 text-right">{signed(r.cagr)}</td>
                  <td className="py-3 px-3 text-right">{signed(-Math.abs(r.max_drawdown_pct))}</td>
                  <td className="py-3 px-3 text-right">{r.sharpe_ratio}</td>
                  <td className="py-3 px-3 text-right">{r.total_trades}</td>
                  <td className="py-3 px-3 text-right">{r.win_rate_pct}%</td>
                  <td className="py-3 pl-3 text-right"><button onClick={() => remove(id)} aria-label={`Delete ${name}`} className="text-mutedText hover:text-negative"><Trash2 className="w-4 h-4" /></button></td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="pt-3 text-xs text-mutedText">Green means the strategy beat holding the stock. Few trades mean the result may be luck.</p>
        </section>
      )}
    </div>
  );
}

"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Bell, Trash2 } from "lucide-react";
import StockSearchInput from "@/components/StockSearchInput";
import { SearchAutocomplete } from "@/components/SearchAutocomplete";
import { Change } from "@/components/WhyMovingCard";
import { api } from "@/lib/api";
import { errorText, rupees, shortDate } from "@/lib/research";

interface Item {
  ticker: string;
  name: string;
  current_price: number | null;
  day_change_pct: number | null;
  pe: number | null;
  roe: number | null;
}

interface Alert {
  id: string;
  ticker: string;
  condition: keyof typeof CONDITIONS;
  threshold: number;
  active: boolean;
  triggered_at?: string;
  message?: string;
}

const CONDITIONS = {
  PRICE_BELOW: { label: "Price falls to", unit: "₹", start: "" },
  PRICE_ABOVE: { label: "Price rises to", unit: "₹", start: "" },
  RSI_BELOW: { label: "RSI falls to (sold heavily)", unit: "RSI ", start: "30" },
  RSI_ABOVE: { label: "RSI rises to (bought heavily)", unit: "RSI ", start: "70" },
  VOLUME_SPIKE: { label: "Trading volume reaches this many times normal", unit: "×", start: "2" },
};
const symbol = (ticker: string) => ticker.replace(".NS", "");

export default function WatchlistPage() {
  const [items, setItems] = useState<Item[] | null>(null);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [ticker, setTicker] = useState("");
  const [condition, setCondition] = useState<keyof typeof CONDITIONS>("PRICE_BELOW");
  const [threshold, setThreshold] = useState("");
  const [saving, setSaving] = useState(false);

  /** Runs one request and shows what went wrong, if anything did. */
  const attempt = useCallback(async (work: () => Promise<void>, fallback: string) => {
    try {
      await work();
      setError(null);
    } catch (e) {
      setError(errorText(e, fallback));
    }
  }, []);
  const loadItems = useCallback(() => attempt(async () => setItems((await api.get<{ items: Item[] }>("/api/watchlist")).items), "The watchlist could not be loaded. Make sure the backend is running."), [attempt]);
  const loadAlerts = useCallback(() => attempt(async () => setAlerts((await api.get<{ alerts: Alert[] }>("/api/watchlist/alerts")).alerts), "Alerts could not be loaded. Make sure the backend is running."), [attempt]);

  useEffect(() => {
    loadItems();
    loadAlerts();
    const timer = setInterval(loadAlerts, 60_000);
    return () => clearInterval(timer);
  }, [loadItems, loadAlerts]);

  const add = (t: string) => attempt(async () => { await api.post("/api/watchlist/item", { ticker: t }); await loadItems(); }, "The stock was not added.");
  const remove = (t: string) => attempt(async () => { await api.delete(`/api/watchlist/item?ticker=${encodeURIComponent(t)}`); setItems((all) => all?.filter((i) => i.ticker !== t) ?? null); }, "The stock was not removed.");
  const removeAlert = (id: string) => attempt(async () => { await api.delete(`/api/watchlist/alerts/${encodeURIComponent(id)}`); setAlerts((all) => all.filter((a) => a.id !== id)); }, "The alert was not removed.");
  const createAlert = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    await attempt(async () => {
      await api.post("/api/watchlist/alerts", { ticker, condition, threshold: Number(threshold) });
      await loadAlerts();
    }, "The alert was not saved.");
    setSaving(false);
  };
  const name = (t: string) => items?.find((i) => i.ticker === t)?.name ?? symbol(t);

  return (
    <div className="space-y-8">
      <header className="flex flex-col md:flex-row md:items-end justify-between gap-5">
        <div className="space-y-2 max-w-xl">
          <h1 className="font-heading font-bold text-2xl md:text-3xl text-neutralText">Watchlist</h1>
          <p className="text-sm text-mutedText">Stocks you want to follow, and alerts for the moment something happens.</p>
        </div>
        <div className="w-full md:w-96"><StockSearchInput placeholder="Add a company or symbol" buttonText="Add" onSelectTicker={add} /></div>
      </header>
      {error && <div role="alert" className="border border-negative/30 bg-negative/10 text-negative rounded-card p-4 text-sm">{error}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
        <section className="lg:col-span-2 bg-surface border border-border rounded-card p-5 space-y-4">
          <h2 className="font-heading font-bold text-lg text-neutralText">Your stocks{items && ` (${items.length})`}</h2>
          {!items && !error && <p className="text-sm text-mutedText">Loading…</p>}
          {items?.length === 0 && <p className="text-sm text-mutedText">Nothing here yet. Search above to add your first stock.</p>}
          {items && items.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm min-w-[540px]">
                <thead><tr className="border-b border-border text-xs text-mutedText"><th className="py-2.5 pr-3 font-semibold">Stock</th><th className="py-2.5 px-3 text-right font-semibold">Price</th><th className="py-2.5 px-3 text-right font-semibold">Today</th><th className="py-2.5 px-3 text-right font-semibold">P/E</th><th className="py-2.5 px-3 text-right font-semibold">ROE</th><th className="py-2.5 pl-3"><span className="sr-only">Remove</span></th></tr></thead>
                <tbody className="divide-y divide-border tabular-nums">
                  {items.map((i) => (
                    <tr key={i.ticker}>
                      <td className="py-3 pr-3"><Link href={`/stock/${encodeURIComponent(i.ticker)}`} className="font-semibold text-neutralText hover:text-positive">{i.name}</Link><span className="block text-xs text-mutedText">{symbol(i.ticker)}</span></td>
                      <td className="py-3 px-3 text-right text-neutralText">{i.current_price === null ? "—" : rupees(i.current_price)}</td>
                      <td className="py-3 px-3 text-right"><Change value={i.day_change_pct} /></td>
                      <td className="py-3 px-3 text-right text-neutralText">{i.pe ?? "—"}</td>
                      <td className="py-3 px-3 text-right text-neutralText">{i.roe === null ? "—" : `${i.roe}%`}</td>
                      <td className="py-3 pl-3 text-right"><button onClick={() => remove(i.ticker)} aria-label={`Remove ${i.name}`} className="text-mutedText hover:text-negative"><Trash2 className="w-4 h-4" /></button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section className="bg-surface border border-border rounded-card p-5 space-y-4 text-sm">
          <h2 className="font-heading font-bold text-lg text-neutralText flex items-center gap-2"><Bell className="w-5 h-5 text-secondary" /> Alerts</h2>
          {/* The search box is a form of its own, so it cannot sit inside the alert form. */}
          <div className="space-y-1 text-xs">
            <span className="text-mutedText">Stock{ticker && <b className="text-neutralText">: {name(ticker)}</b>}</span>
            <SearchAutocomplete placeholder="Search a stock" openPage={false} onSelect={setTicker} />
          </div>
          <form onSubmit={createAlert} className="space-y-3 text-xs">
            <label className="block space-y-1 text-mutedText">
              Tell me when
              <select value={condition} onChange={(e) => { const c = e.target.value as keyof typeof CONDITIONS; setCondition(c); setThreshold(CONDITIONS[c].start); }} className="w-full bg-bg border border-border rounded-lg p-2 text-neutralText">
                {Object.entries(CONDITIONS).map(([k, c]) => <option key={k} value={k}>{c.label}</option>)}
              </select>
            </label>
            <label className="block space-y-1 text-mutedText">
              Level
              <input type="number" step="any" min="0" required value={threshold} onChange={(e) => setThreshold(e.target.value)} className="w-full bg-bg border border-border rounded-lg p-2 text-neutralText" />
            </label>
            <button type="submit" disabled={!ticker || !threshold || saving} className="w-full bg-primary hover:bg-primary/90 text-neutralText font-semibold py-2.5 rounded-lg disabled:opacity-50">{saving ? "Saving…" : "Set alert"}</button>
          </form>
          <p className="text-xs text-mutedText">Checked every 10 minutes while the backend is running on this computer. Prices are live; RSI and volume change once a day. Each alert goes off once.</p>
          {alerts.length > 0 && (
            <ul className="border-t border-border divide-y divide-border">
              {alerts.map((a) => (
                <li key={a.id} className="flex justify-between gap-3 py-2.5 text-xs">
                  <div>
                    <Link href={`/stock/${encodeURIComponent(a.ticker)}`} className="font-semibold text-neutralText hover:text-positive">{symbol(a.ticker)}</Link>
                    {a.active
                      ? <p className="text-mutedText">{CONDITIONS[a.condition].label}: {a.condition === "VOLUME_SPIKE" ? `${a.threshold}×` : `${CONDITIONS[a.condition].unit}${a.threshold.toLocaleString("en-IN")}`}</p>
                      : <p className="font-semibold text-secondary">{a.message}. Went off on {shortDate(a.triggered_at ?? null)}.</p>}
                  </div>
                  <button onClick={() => removeAlert(a.id)} aria-label={`Remove the ${symbol(a.ticker)} alert`} className="text-mutedText hover:text-negative self-start"><Trash2 className="w-3.5 h-3.5" /></button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}

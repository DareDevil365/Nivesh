"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { errorText, Filing, rupees, shortDate, signed, StockStatus } from "@/lib/research";
import { addHolding, Holding, loadHoldings, saveHoldings } from "@/lib/portfolio";
import FilingsList from "@/components/FilingsList";
import PhoneAlerts from "@/components/PhoneAlerts";
import SignalBadge from "@/components/SignalBadge";
import StockSearchInput from "@/components/StockSearchInput";

const ORDER = { sell: 0, replace: 1, watch: 2, unknown: 3, hold: 4 };
const FIELD = "w-full bg-bg border border-border rounded-lg p-2.5 text-sm text-neutralText focus:outline-none focus:border-primary";

export default function PortfolioPage() {
  const [holdings, setHoldings] = useState<Holding[] | null>(null);
  const [statuses, setStatuses] = useState<Record<string, StockStatus>>({});
  const [filings, setFilings] = useState<Filing[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [ticker, setTicker] = useState("");
  const [quantity, setQuantity] = useState("");
  const [buyPrice, setBuyPrice] = useState("");

  useEffect(() => setHoldings(loadHoldings()), []);

  const symbols = (holdings ?? []).map((h) => h.ticker).join(",");
  const refresh = useCallback(async () => {
    if (!symbols) {
      setStatuses({});
      setFilings([]);
      return;
    }
    const query = `tickers=${encodeURIComponent(symbols)}`;
    api.get<{ items: Filing[] }>(`/api/signals/filings?${query}`).then((d) => setFilings(d.items)).catch(() => setFilings([]));
    try {
      const { items } = await api.get<{ items: StockStatus[] }>(`/api/signals/status?${query}`);
      setStatuses(Object.fromEntries(items.map((s) => [s.requested, s])));
      setError(null);
    } catch (e) {
      setError(errorText(e, "Signals are unavailable. Make sure the backend is running."));
    }
  }, [symbols]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const update = (next: Holding[]) => {
    setHoldings(next);
    if (!saveHoldings(next)) setError("This browser would not save your holdings, so they will be lost when you close the page.");
  };

  const add = (event: React.FormEvent) => {
    event.preventDefault();
    const added = { ticker, quantity: Number(quantity), buyPrice: Number(buyPrice) };
    if (!ticker || !(added.quantity > 0) || !(added.buyPrice > 0)) return;
    update(addHolding(holdings ?? [], added));
    setTicker("");
    setQuantity("");
    setBuyPrice("");
  };

  if (!holdings) return null;

  const rows = holdings
    .map((h) => ({ ...h, status: statuses[h.ticker] }))
    .sort((a, b) => ORDER[a.status?.action ?? "unknown"] - ORDER[b.status?.action ?? "unknown"]);
  const priced = rows.filter((r) => r.status?.price != null);
  const invested = priced.reduce((sum, r) => sum + r.quantity * r.buyPrice, 0);
  const value = priced.reduce((sum, r) => sum + r.quantity * r.status!.price!, 0);
  const selling = rows.filter((r) => r.status?.action === "sell").length;
  const asOf = priced[0]?.status?.as_of;

  return (
    <div className="space-y-6">
      <header className="space-y-2 max-w-3xl">
        <h1 className="font-heading font-bold text-2xl md:text-3xl text-neutralText">My holdings</h1>
        <p className="text-sm text-mutedText">Add what you own to see when the exit rule says sell. Your quantities and prices stay in this browser.</p>
      </header>

      {error && <div role="alert" className="border border-amber-500/30 bg-amber-500/10 text-amber-300 rounded-card p-4 text-sm">{error}</div>}

      <section className="bg-surface border border-border rounded-card p-5 space-y-4">
        <h2 className="font-heading font-bold text-lg text-neutralText">Add a stock</h2>
        {!ticker ? (
          <StockSearchInput placeholder="Search any NSE stock…" buttonText="Choose" onSelectTicker={setTicker} />
        ) : (
          <form onSubmit={add} className="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
            <div>
              <p className="text-xs text-mutedText mb-1">Stock</p>
              <p className="p-2.5 text-sm font-semibold text-neutralText">
                {ticker.replace(".NS", "")}{" "}
                <button type="button" onClick={() => setTicker("")} className="ml-2 text-xs font-normal text-positive hover:underline">Change</button>
              </p>
            </div>
            <label className="text-xs text-mutedText space-y-1">
              <span>Number of shares</span>
              <input className={FIELD} type="number" min="0" step="any" required value={quantity} onChange={(e) => setQuantity(e.target.value)} />
            </label>
            <label className="text-xs text-mutedText space-y-1">
              <span>Price you paid per share (₹)</span>
              <input className={FIELD} type="number" min="0" step="any" required value={buyPrice} onChange={(e) => setBuyPrice(e.target.value)} />
            </label>
            <button type="submit" className="bg-primary hover:bg-primary/90 text-white text-sm font-semibold py-2.5 rounded-lg">Add holding</button>
          </form>
        )}
      </section>

      {rows.length > 0 && (
        <section className="bg-surface border border-border rounded-card p-5 space-y-4">
          <div className="flex flex-wrap items-baseline justify-between gap-3">
            <h2 className="font-heading font-bold text-lg text-neutralText">
              {selling > 0 ? `${selling} ${selling === 1 ? "holding has" : "holdings have"} a sell signal` : "No sell signals"}
            </h2>
            {priced.length > 0 && (
              <p className="text-sm text-neutralText tabular-nums">
                Worth {rupees(value, 0)} <span className={value >= invested ? "text-positive" : "text-negative"}>({signed((value / invested - 1) * 100)})</span>
              </p>
            )}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs min-w-[760px]">
              <thead>
                <tr className="border-b border-border text-mutedText">
                  <th className="py-2.5 pr-3 font-semibold">Stock</th>
                  <th className="py-2.5 px-3 font-semibold text-right">Shares × paid</th>
                  <th className="py-2.5 px-3 font-semibold text-right">Price now</th>
                  <th className="py-2.5 px-3 font-semibold text-right">Gain</th>
                  <th className="py-2.5 px-3 font-semibold text-right">Sell below</th>
                  <th className="py-2.5 px-3 font-semibold">Signal</th>
                  <th className="py-2.5 pl-3"><span className="sr-only">Remove</span></th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {rows.map(({ status, ...h }) => {
                  const gain = status?.price != null ? (status.price / h.buyPrice - 1) * 100 : null;
                  return (
                    <tr key={h.ticker} className="align-top">
                      <td className="py-3 pr-3">
                        <Link href={`/stock/${encodeURIComponent(h.ticker)}`} className="text-sm font-semibold text-neutralText hover:text-positive">{status?.name ?? h.ticker}</Link>
                        <div className="text-mutedText">{h.ticker.replace(".NS", "")}</div>
                      </td>
                      <td className="py-3 px-3 text-right tabular-nums text-neutralText">{h.quantity.toLocaleString("en-IN")} × {rupees(h.buyPrice)}</td>
                      <td className="py-3 px-3 text-right tabular-nums text-neutralText">{status?.price != null ? rupees(status.price) : "—"}</td>
                      <td className={`py-3 px-3 text-right tabular-nums ${gain === null ? "text-mutedText" : gain < 0 ? "text-negative" : "text-positive"}`}>{gain === null ? "—" : signed(gain)}</td>
                      <td className="py-3 px-3 text-right tabular-nums text-neutralText">{status?.exit_price != null ? rupees(status.exit_price) : "—"}</td>
                      <td className="py-3 px-3 max-w-xs space-y-1">
                        {status ? <><SignalBadge action={status.action} /><p className="text-mutedText">{status.reason}</p></> : <span className="text-mutedText">{error ? "—" : "Checking…"}</span>}
                      </td>
                      <td className="py-3 pl-3 text-right">
                        <button onClick={() => update(holdings.filter((x) => x.ticker !== h.ticker))} aria-label={`Remove ${h.ticker}`} className="text-mutedText hover:text-negative"><Trash2 className="w-4 h-4" /></button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-mutedText">
            {asOf && `Prices as of ${shortDate(asOf)}. `}Signals follow the rule on the <Link href="/ideas" className="text-positive hover:underline">Stock ideas</Link> page, which looks at price only. They don&apos;t know your goals, taxes or anything in the news.
          </p>
        </section>
      )}

      {holdings.length > 0 && <PhoneAlerts tickers={holdings.map((h) => h.ticker)} />}

      {filings.length > 0 && (
        <section className="bg-surface border border-border rounded-card p-5">
          <h2 className="font-heading font-bold text-lg text-neutralText">New announcements from your companies</h2>
          <p className="text-xs text-mutedText">Filed with the NSE in the last two days.</p>
          <FilingsList filings={filings} showCompany />
        </section>
      )}
    </div>
  );
}

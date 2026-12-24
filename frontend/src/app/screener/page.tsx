"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight, Download, Loader2, Star } from "lucide-react";
import SectorHeatmap from "@/components/SectorHeatmap";
import { api } from "@/lib/api";
import { errorText, rupees } from "@/lib/research";

interface Row {
  ticker: string;
  name: string;
  sector: string;
  industry: string;
  current_price: number | null;
  day_change_pct: number | null;
  market_cap: number;
  pe: number | null;
  pb: number | null;
  roe: number | null;
  roce: number | null;
  debt_equity: number | null;
  div_yield: number | null;
  revenue_growth: number | null;
  eps_growth: number | null;
}

const PRESETS = [
  { id: "quality_compounders", name: "Strong and growing", desc: "ROE and ROCE above 15%, debt below half of equity, sales up 10% or more" },
  { id: "deep_value", name: "Cheap", desc: "P/E below 20, P/B below 3, dividend above 1%" },
  { id: "high_dividend", name: "Good dividends", desc: "Dividend above 1.5%, ROE above 10%" },
  { id: "low_debt_growth", name: "Little debt, growing", desc: "Debt below 0.15 of equity, profit up 12% or more" },
  { id: "sector_leaders", name: "Large and efficient", desc: "Worth over ₹50,000 crore, ROCE above 14%" },
  { id: "garp", name: "Growth at a fair price", desc: "P/E below 30, profit up 12% or more, ROE above 14%" },
  { id: "cash_flow_kings", name: "High returns, low debt", desc: "ROCE above 18%, debt below 0.4 of equity" },
];

const FILTERS = [
  { key: "max_pe", label: "P/E at most", example: "25" },
  { key: "min_roe", label: "ROE at least (%)", example: "15" },
  { key: "min_roce", label: "ROCE at least (%)", example: "15" },
  { key: "max_debt_equity", label: "Debt / equity at most", example: "0.5" },
  { key: "min_div_yield", label: "Dividend at least (%)", example: "1.5" },
  { key: "min_revenue_growth", label: "Sales growth at least (%)", example: "10" },
  { key: "min_eps_growth", label: "Profit growth at least (%)", example: "10" },
  { key: "min_market_cap", label: "Size at least (₹ crore)", example: "5000" },
] as const;

const COLUMNS: { key: keyof Row; label: string; unit?: string }[] = [
  { key: "pe", label: "P/E" }, { key: "pb", label: "P/B" }, { key: "roe", label: "ROE", unit: "%" }, { key: "roce", label: "ROCE", unit: "%" }, { key: "debt_equity", label: "Debt / equity" },
  { key: "revenue_growth", label: "Sales growth", unit: "%" }, { key: "eps_growth", label: "Profit growth", unit: "%" }, { key: "div_yield", label: "Dividend", unit: "%" },
];
const LOW_FIRST = new Set<keyof Row>(["pe", "pb", "debt_equity"]);
const PAGE = 25;
const crore = (v: number) => Math.round(v / 1e7);

export default function ScreenerPage() {
  const [preset, setPreset] = useState<string | null>("quality_compounders");
  const [typed, setTyped] = useState<Record<string, string>>({});
  const [query, setQuery] = useState("preset=quality_compounders");
  const [sectors, setSectors] = useState<string[]>([]);
  const [rows, setRows] = useState<Row[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sort, setSort] = useState<keyof Row>("market_cap");
  const [down, setDown] = useState(true);
  const [page, setPage] = useState(1);
  const [added, setAdded] = useState<Record<string, boolean>>({});

  useEffect(() => {
    api.get<{ heatmap: { sector: string }[] }>("/api/screener/sector-heatmap").then((d) => setSectors(d.heatmap.map((s) => s.sector).sort())).catch(() => undefined); // the list below reports the failure
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .get<{ results: Row[] }>(`/api/screener?${query}`)
      .then((d) => !cancelled && (setRows(d.results), setPage(1)))
      .catch((e) => !cancelled && (setRows([]), setError(errorText(e, "Stocks could not be loaded. Make sure the backend is running."))))
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [query]);

  const choosePreset = (id: string) => {
    setPreset(id);
    setTyped({});
    setQuery(`preset=${id}`);
  };
  const applyFilters = (e: React.FormEvent) => {
    e.preventDefault();
    const params = new URLSearchParams();
    for (const { key } of FILTERS) if (typed[key]) params.set(key, key === "min_market_cap" ? String(Number(typed[key]) * 1e7) : typed[key]);
    if (typed.sector) params.set("sector", typed.sector);
    setPreset(null);
    setQuery(params.toString());
  };
  const sortBy = (key: keyof Row) => {
    setDown(sort === key ? !down : !LOW_FIRST.has(key));
    setSort(key);
    setPage(1);
  };
  const addToWatchlist = async (ticker: string) => {
    try {
      await api.post("/api/watchlist/item", { ticker });
      setAdded((a) => ({ ...a, [ticker]: true }));
    } catch (e) {
      setError(errorText(e, "The stock was not added to your watchlist."));
    }
  };

  const sorted = [...rows].sort((a, b) => {
    const [x, y] = [a[sort] as number | null, b[sort] as number | null];
    if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1;
    return down ? y - x : x - y;
  });
  const pages = Math.max(1, Math.ceil(rows.length / PAGE));

  const exportCsv = () => {
    const fields: (keyof Row)[] = ["ticker", "name", "sector", "industry", "current_price", "pe", "pb", "roe", "roce", "debt_equity", "div_yield", "revenue_growth", "eps_growth"];
    const cell = (v: unknown) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const lines = [[...fields, "market_cap_crore"].join(","), ...sorted.map((r) => [...fields.map((f) => cell(r[f])), crore(r.market_cap)].join(","))];
    const url = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "nivesh_screener.csv";
    link.click();
    URL.revokeObjectURL(url);
  };

  const heading = (key: keyof Row, label: string) => (
    <th key={key} className="p-3 text-right font-semibold" aria-sort={sort === key ? (down ? "descending" : "ascending") : "none"}>
      <button onClick={() => sortBy(key)} className="hover:text-neutralText">{label}{sort === key && (down ? " ↓" : " ↑")}</button>
    </th>
  );

  return (
    <div className="space-y-8">
      <header className="space-y-2 max-w-3xl">
        <h1 className="font-heading font-bold text-2xl md:text-3xl text-neutralText">Screener</h1>
        <p className="text-sm text-mutedText">Searches about 2,500 NSE companies. A company with a missing figure is left out of any filter that needs it.</p>
      </header>

      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {PRESETS.map((p) => (
          <button key={p.id} onClick={() => choosePreset(p.id)} aria-pressed={preset === p.id} className={`p-3 rounded-lg border text-left ${preset === p.id ? "bg-primary/20 border-primary" : "bg-surface border-border hover:border-primary/50"}`}>
            <span className="font-heading font-bold text-sm text-neutralText block">{p.name}</span>
            <span className="text-xs text-mutedText block mt-0.5">{p.desc}</span>
          </button>
        ))}
      </section>

      <form onSubmit={applyFilters} className="bg-surface border border-border rounded-card p-5 space-y-4">
        <h2 className="font-heading font-bold text-base text-neutralText">Your own filters</h2>
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
          <label className="space-y-1 text-xs text-mutedText">
            Sector
            <select value={typed.sector ?? ""} onChange={(e) => setTyped({ ...typed, sector: e.target.value })} className="w-full bg-bg border border-border rounded px-2.5 py-1.5 text-neutralText">
              <option value="">All</option>
              {sectors.map((s) => <option key={s}>{s}</option>)}
            </select>
          </label>
          {FILTERS.map((f) => (
            <label key={f.key} className="space-y-1 text-xs text-mutedText">
              {f.label}
              <input type="number" step="any" placeholder={`e.g. ${f.example}`} value={typed[f.key] ?? ""} onChange={(e) => setTyped({ ...typed, [f.key]: e.target.value })} className="w-full bg-bg border border-border rounded px-2.5 py-1.5 text-neutralText" />
            </label>
          ))}
        </div>
        <div className="flex justify-end gap-3 text-xs">
          <button type="button" onClick={() => choosePreset("quality_compounders")} className="px-3 py-1.5 text-mutedText hover:text-neutralText">Clear</button>
          <button type="submit" className="px-5 py-1.5 rounded bg-primary text-neutralText font-semibold hover:bg-primary/90">Search</button>
        </div>
      </form>

      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-heading font-bold text-lg text-neutralText flex items-center gap-2">{rows.length.toLocaleString("en-IN")} stocks {loading && <Loader2 className="w-4 h-4 text-accent animate-spin" />}</h2>
          <button onClick={exportCsv} disabled={!rows.length} className="flex items-center gap-1.5 px-3 py-1.5 rounded bg-surface border border-border hover:border-primary/50 text-neutralText text-xs font-semibold disabled:opacity-50"><Download className="w-3.5 h-3.5" /> Download as CSV</button>
        </div>
        {error && <p role="alert" className="text-sm text-negative">{error}</p>}
        {!loading && !error && rows.length === 0 && <p className="text-sm text-mutedText">No stock meets all of these. Try loosening one.</p>}
        {rows.length > 0 && (
          <div className="border border-border bg-surface rounded-card overflow-x-auto relative">
            <table className="w-full text-left text-xs min-w-[1000px]">
              <thead className="bg-bg text-mutedText border-b border-border">
                <tr><th className="p-3 font-semibold">Company</th>{heading("current_price", "Price")}{heading("market_cap", "Size (₹ cr)")}{COLUMNS.map((c) => heading(c.key, c.label))}<th className="p-3"><span className="sr-only">Watch</span></th></tr>
              </thead>
              <tbody className="divide-y divide-border/50 tabular-nums">
                {sorted.slice((page - 1) * PAGE, page * PAGE).map((r) => (
                  <tr key={r.ticker} className="hover:bg-bg/40">
                    <td className="p-3 max-w-[240px]"><Link href={`/stock/${encodeURIComponent(r.ticker)}`} className="block truncate font-semibold text-neutralText hover:text-positive">{r.name}</Link><span className="block truncate text-2xs text-mutedText">{r.industry}</span></td>
                    <td className="p-3 text-right text-neutralText">{r.current_price === null ? "—" : rupees(r.current_price)}</td>
                    <td className="p-3 text-right text-neutralText">{crore(r.market_cap).toLocaleString("en-IN")}</td>
                    {COLUMNS.map((c) => <td key={c.key} className={`p-3 text-right ${typeof r[c.key] === "number" && (r[c.key] as number) < 0 ? "text-negative" : "text-neutralText"}`}>{r[c.key] === null ? "—" : `${r[c.key]}${c.unit ?? ""}`}</td>)}
                    <td className="p-3"><button onClick={() => addToWatchlist(r.ticker)} disabled={added[r.ticker]} aria-label={`Add ${r.name} to watchlist`} title={added[r.ticker] ? "In your watchlist" : "Add to watchlist"}><Star className={`w-4 h-4 ${added[r.ticker] ? "text-secondary fill-current" : "text-mutedText hover:text-secondary"}`} /></button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {pages > 1 && (
          <div className="flex items-center justify-between text-xs text-mutedText">
            <span>Page {page} of {pages}</span>
            <div className="flex gap-1">
              <button aria-label="Previous page" onClick={() => setPage(page - 1)} disabled={page === 1} className="p-1.5 rounded border border-border bg-surface disabled:opacity-40"><ChevronLeft className="w-4 h-4" /></button>
              <button aria-label="Next page" onClick={() => setPage(page + 1)} disabled={page === pages} className="p-1.5 rounded border border-border bg-surface disabled:opacity-40"><ChevronRight className="w-4 h-4" /></button>
            </div>
          </div>
        )}
      </section>

      <SectorHeatmap />
    </div>
  );
}

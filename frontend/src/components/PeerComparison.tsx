"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { Layers, Loader2, ArrowUpDown, ChevronDown, ChevronUp, Check } from "lucide-react";

interface PeerStock {
  ticker: string;
  name: string;
  market_cap: number;
  current_price: number | null;
  pe: number | null;
  pb: number | null;
  roe: number | null;
  roce: number | null;
  debt_equity: number | null;
  revenue_growth: number | null;
  eps_growth: number | null;
}

interface PeerComparisonProps {
  currentTicker: string;
}

type SortField = Exclude<keyof PeerStock, "ticker">;

const percent = (v: number | null) => (v === null ? "—" : `${v.toFixed(1)}%`);
const level = (v: number | null, good: number, bad: number) => (v === null ? "" : v >= good ? "text-positive" : v < bad ? "text-negative" : "");

export const PeerComparison: React.FC<PeerComparisonProps> = ({ currentTicker }) => {
  const [peers, setPeers] = useState<PeerStock[]>([]);
  const [loading, setLoading] = useState(true);
  const [sortField, setSortField] = useState<SortField>("market_cap");
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">("desc");

  useEffect(() => {
    async function loadPeers() {
      setLoading(true);
      try {
        const res = await api.get<{ ticker: string; peers: PeerStock[] }>(
          `/api/companies/${currentTicker}/peers`
        );
        setPeers(res.peers || []);
      } catch (err) {
        console.error("Failed to load peers", err);
      } finally {
        setLoading(false);
      }
    }
    loadPeers();
  }, [currentTicker]);

  const handleSort = (field: SortField) => {
    if (sortField === field) {
      setSortOrder(sortOrder === "asc" ? "desc" : "asc");
    } else {
      setSortField(field);
      setSortOrder(field === "pe" || field === "pb" || field === "debt_equity" ? "asc" : "desc");
    }
  };

  const sortedPeers = [...peers].sort((a, b) => {
    const [x, y] = [a[sortField], b[sortField]];
    if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1; // missing figures go last
    const order = typeof x === "string" ? x.localeCompare(y as string) : x - (y as number);
    return sortOrder === "asc" ? order : -order;
  });

  if (loading) {
    return (
      <div className="w-full h-48 border border-border bg-surface rounded-card flex items-center justify-center text-mutedText text-sm gap-2">
        <Loader2 className="w-4 h-4 animate-spin text-primary" />
        <span>Finding similar companies…</span>
      </div>
    );
  }

  if (!peers || peers.length === 0) return null;

  return (
    <div className="border border-border bg-surface rounded-card p-6 space-y-4">
      <div className="flex items-center justify-between border-b border-border pb-3">
        <div>
          <h3 className="font-heading font-semibold text-base text-neutralText flex items-center gap-2">
            <Layers className="w-4 h-4 text-primary" />
            Similar companies
          </h3>
          <p className="text-xs text-mutedText mt-0.5">
            Closest in size within the same industry. Click a heading to sort. Growth compares the last 12 months with the 12 before.
          </p>
        </div>
        <span className="text-xs text-mutedText font-semibold bg-bg px-2.5 py-1 rounded border border-border">
          {peers.length - 1} companies
        </span>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs min-w-[750px]">
          <thead className="bg-bg text-mutedText border-b border-border">
            <tr>
              {[
                { key: "name", label: "Company" },
                { key: "market_cap", label: "Size (₹ cr)", align: "right" },
                { key: "current_price", label: "Price (₹)", align: "right" },
                { key: "pe", label: "P/E", align: "right" },
                { key: "pb", label: "P/B", align: "right" },
                { key: "roe", label: "ROE (%)", align: "right" },
                { key: "roce", label: "ROCE (%)", align: "right" },
                { key: "debt_equity", label: "D/E", align: "right" },
                { key: "revenue_growth", label: "Sales growth", align: "right" },
                { key: "eps_growth", label: "Profit growth", align: "right" },
              ].map((col) => (
                <th
                  key={col.key}
                  onClick={() => handleSort(col.key as SortField)}
                  className={`p-3 cursor-pointer hover:text-neutralText transition-colors select-none ${
                    col.align === "right" ? "text-right" : "text-left"
                  }`}
                >
                  <div className={`inline-flex items-center gap-1 ${col.align === "right" ? "justify-end" : ""}`}>
                    <span>{col.label}</span>
                    {sortField === col.key ? (
                      sortOrder === "asc" ? (
                        <ChevronUp className="w-3 h-3 text-primary" />
                      ) : (
                        <ChevronDown className="w-3 h-3 text-primary" />
                      )
                    ) : (
                      <ArrowUpDown className="w-3 h-3 opacity-40" />
                    )}
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-border/50">
            {sortedPeers.map((p) => {
              const isCurrent = p.ticker === currentTicker;
              return (
                <tr
                  key={p.ticker}
                  className={`transition-colors ${
                    isCurrent ? "bg-primary/10 font-semibold border-l-2 border-l-primary" : "hover:bg-bg/40"
                  }`}
                >
                  <td className="p-3">
                    <Link
                      href={`/stock/${p.ticker}`}
                      className="text-neutralText hover:text-primary transition-colors flex items-center gap-1.5"
                    >
                      <span className="font-mono font-bold">{p.ticker.replace(".NS", "").replace(".BO", "")}</span>
                      <span className="text-mutedText font-normal text-[11px] truncate max-w-[150px]">
                        ({p.name || p.ticker})
                      </span>
                      {isCurrent && (
                        <span className="text-[10px] bg-primary/20 text-primary px-1.5 py-0.2 rounded font-semibold ml-1">
                          Current
                        </span>
                      )}
                    </Link>
                  </td>
                  <td className="p-3 text-right font-mono">{Math.round(p.market_cap / 1e7).toLocaleString("en-IN")}</td>
                  <td className="p-3 text-right font-mono">{p.current_price?.toLocaleString("en-IN") ?? "—"}</td>
                  <td className="p-3 text-right font-mono">{p.pe ?? "—"}</td>
                  <td className="p-3 text-right font-mono">{p.pb ?? "—"}</td>
                  <td className={`p-3 text-right font-mono ${level(p.roe, 15, 8)}`}>{percent(p.roe)}</td>
                  <td className={`p-3 text-right font-mono ${level(p.roce, 15, 8)}`}>{percent(p.roce)}</td>
                  <td className="p-3 text-right font-mono">{p.debt_equity ?? "—"}</td>
                  <td className={`p-3 text-right font-mono ${level(p.revenue_growth, 10, 0)}`}>{percent(p.revenue_growth)}</td>
                  <td className={`p-3 text-right font-mono ${level(p.eps_growth, 10, 0)}`}>{percent(p.eps_growth)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};

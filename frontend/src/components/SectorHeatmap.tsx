"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Grid, TrendingUp, TrendingDown } from "lucide-react";

import { api } from "@/lib/api";

interface SectorData {
  sector: string;
  total_market_cap: number;
  avg_change_pct: number;
  stock_count: number;
  top_stocks: Array<{ ticker: string; name: string; change_pct: number }>;
}

export default function SectorHeatmap() {
  const [heatmap, setHeatmap] = useState<SectorData[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function fetchHeatmap() {
      try {
        const data = await api.get<{ heatmap: SectorData[] }>("/api/screener/sector-heatmap");
        setHeatmap(data.heatmap || []);
      } catch (err) {
        setHeatmap([]);
      } finally {
        setLoading(false);
      }
    }
    fetchHeatmap();
  }, []);

  if (loading) {
    return <div className="h-32 bg-surface animate-pulse rounded-card" />;
  }

  if (heatmap.length === 0) {
    return (
      <div className="bg-surface border border-border rounded-card p-6 text-center text-sm text-mutedText">
        Sector data is unavailable right now.
      </div>
    );
  }

  return (
    <div className="bg-surface border border-border rounded-card p-6 space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Grid className="w-5 h-5 text-secondary" />
          <h2 className="font-heading font-bold text-lg text-neutralText">
            Sectors today
          </h2>
        </div>
        <span className="text-xs text-mutedText">Larger companies count for more. Click a sector to study it.</span>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {heatmap.map((sec) => {
          const isUp = sec.avg_change_pct >= 0;
          return (
            <div
              key={sec.sector}
              className={`p-4 rounded-lg border transition-all ${
                isUp
                  ? "bg-positive/5 border-positive/20 hover:border-positive/40"
                  : "bg-negative/5 border-negative/20 hover:border-negative/40"
              }`}
            >
              <div className="flex items-center justify-between mb-2">
                <Link href={`/market/group?kind=sector&name=${encodeURIComponent(sec.sector)}`} className="font-heading font-bold text-sm text-neutralText hover:text-positive">
                  {sec.sector}
                </Link>
                <span
                  className={`text-xs font-bold px-2 py-0.5 rounded flex items-center gap-1 ${
                    isUp ? "bg-positive/20 text-positive" : "bg-negative/20 text-negative"
                  }`}
                >
                  {isUp ? <TrendingUp className="w-3 h-3" /> : <TrendingDown className="w-3 h-3" />}
                  {isUp ? "+" : ""}{sec.avg_change_pct}%
                </span>
              </div>

              <div className="text-[11px] text-mutedText mb-3">
                {sec.stock_count} companies, worth ₹{(sec.total_market_cap / 1_000_000_000_000).toFixed(1)} lakh crore
              </div>

              <div className="space-y-1 pt-2 border-t border-border/50">
                {sec.top_stocks.map((stk) => (
                  <Link
                    key={stk.ticker}
                    href={`/stock/${stk.ticker}`}
                    className="flex items-center justify-between text-xs hover:text-primary transition-colors"
                  >
                    <span className="text-mutedText">{stk.name}</span>
                    <span className={stk.change_pct >= 0 ? "text-positive font-semibold" : "text-negative font-semibold"}>
                      {stk.change_pct >= 0 ? "+" : ""}{stk.change_pct}%
                    </span>
                  </Link>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

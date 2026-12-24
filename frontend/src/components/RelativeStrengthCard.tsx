"use client";

import React, { useEffect, useState } from "react";
import { Activity, TrendingUp, TrendingDown } from "lucide-react";
import { api } from "@/lib/api";

interface RelativeStrengthProps {
  ticker: string;
  price: number;
  dayChangePct: number;
}

interface Bar {
  close: number;
  SMA_50?: number | null;
  SMA_200?: number | null;
}

const NIFTY_50 = "^NSEI";

async function fetchBars(symbol: string, period: string): Promise<Bar[]> {
  try {
    const res = await api.get<{ bars: Bar[] }>(
      `/api/companies/${encodeURIComponent(symbol)}/chart?period=${period}&interval=1d`
    );
    return res.bars || [];
  } catch {
    return [];
  }
}

function pctChange(from: number | null | undefined, to: number): number | null {
  return from ? ((to - from) / from) * 100 : null;
}

function signed(val: number | null): string {
  return val === null ? "N/A" : `${val >= 0 ? "+" : ""}${val.toFixed(2)}%`;
}

function tone(val: number | null): string {
  if (val === null) return "text-mutedText";
  return val >= 0 ? "text-positive" : "text-negative";
}

export default function RelativeStrengthCard({ ticker, price, dayChangePct }: RelativeStrengthProps) {
  const [loading, setLoading] = useState(true);
  const [latest, setLatest] = useState<Bar | null>(null);
  const [niftyChangePct, setNiftyChangePct] = useState<number | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      setLoading(true);
      const [bars, nifty] = await Promise.all([fetchBars(ticker, "1y"), fetchBars(NIFTY_50, "1m")]);
      if (cancelled) return;
      setLatest(bars[bars.length - 1] ?? null);
      setNiftyChangePct(
        nifty.length >= 2 ? pctChange(nifty[nifty.length - 2].close, nifty[nifty.length - 1].close) : null
      );
      setLoading(false);
    }
    load();
    return () => {
      cancelled = true;
    };
  }, [ticker]);

  const relative = niftyChangePct === null ? null : dayChangePct - niftyChangePct;
  const smaTiles = [
    { label: "50-Day SMA Distance", name: "50 SMA", sma: latest?.SMA_50 },
    { label: "200-Day SMA Distance", name: "200 SMA", sma: latest?.SMA_200 },
  ];

  return (
    <div className="border border-border bg-surface rounded-card p-6 space-y-4">
      <div className="flex items-center justify-between border-b border-border pb-3">
        <div className="flex items-center gap-2">
          <Activity className="w-4 h-4 text-primary" />
          <h3 className="font-heading font-semibold text-base text-neutralText">
            Nifty 50 Relative Strength & Technical Stretch
          </h3>
        </div>
        <span className="text-xs text-mutedText bg-bg px-2.5 py-0.5 rounded border border-border">
          Technical Momentum
        </span>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {/* Today's move vs Nifty 50 */}
        <div className="p-4 rounded-lg bg-bg border border-border text-center space-y-1">
          <div className="text-[10px] uppercase font-semibold text-mutedText">Day Change vs Nifty 50</div>
          <div className={`font-heading font-bold text-xl flex items-center justify-center gap-1 ${tone(relative)}`}>
            {relative !== null &&
              (relative >= 0 ? <TrendingUp className="w-4 h-4" /> : <TrendingDown className="w-4 h-4" />)}
            {loading ? "…" : signed(relative)}
          </div>
          <div className="text-[10px] text-mutedText">
            {niftyChangePct === null ? "Nifty 50 data unavailable" : `Nifty 50: ${signed(niftyChangePct)}`}
          </div>
        </div>

        {smaTiles.map(({ label, name, sma }) => {
          const distance = pctChange(sma, price);
          return (
            <div key={label} className="p-4 rounded-lg bg-bg border border-border text-center space-y-1">
              <div className="text-[10px] uppercase font-semibold text-mutedText">{label}</div>
              <div className={`font-heading font-bold text-xl ${tone(distance)}`}>
                {loading ? "…" : signed(distance)}
              </div>
              <div className="text-[10px] text-mutedText">
                {sma && distance !== null
                  ? `${distance >= 0 ? "Above" : "Below"} ${name} (₹${sma.toFixed(1)})`
                  : "Not enough price history"}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

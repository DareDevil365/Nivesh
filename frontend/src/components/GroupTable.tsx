"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Change } from "@/components/WhyMovingCard";

export type GroupKind = "sector" | "industry" | "size";

export interface Group {
  name: string;
  count: number;
  market_cap: number;
  rising: number;
  falling: number;
  day: number | null;
  month: number | null;
  half_year: number | null;
  year: number | null;
  sales_growth: number | null;
  profit_growth: number | null;
  pe: number | null;
  pb: number | null;
  roe: number | null;
  roce: number | null;
  debt_equity: number | null;
}

const COLUMNS: { key: keyof Group; label: string; change?: boolean; unit?: string }[] = [
  { key: "count", label: "Companies" }, { key: "day", label: "Today", change: true }, { key: "month", label: "Month", change: true },
  { key: "year", label: "Year", change: true }, { key: "sales_growth", label: "Sales growth", change: true }, { key: "profit_growth", label: "Profit growth", change: true },
  { key: "pe", label: "P/E" }, { key: "roe", label: "Return on equity", unit: "%" }, { key: "debt_equity", label: "Debt / equity" },
];

export default function GroupTable({ groups, kind }: { groups: Group[]; kind: GroupKind }) {
  const [sort, setSort] = useState<keyof Group>("market_cap");
  const [down, setDown] = useState(true);
  const rows = [...groups].sort((a, b) => {
    const [x, y] = [a[sort] as number | null, b[sort] as number | null];
    if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1;
    return down ? y - x : x - y;
  });
  return (
    <div className="overflow-x-auto max-h-[560px] overflow-y-auto">
      <table className="w-full min-w-[820px] text-xs text-left">
        <thead className="sticky top-0 bg-surface"><tr className="border-b border-border text-mutedText">
          <th className="py-2 pr-3 font-semibold">Name</th>
          {COLUMNS.map((c) => (
            <th key={c.key} className="py-2 px-2 text-right font-semibold" aria-sort={sort === c.key ? (down ? "descending" : "ascending") : "none"}>
              <button onClick={() => (sort === c.key ? setDown(!down) : (setSort(c.key), setDown(true)))} className="hover:text-neutralText">{c.label}{sort === c.key && (down ? " ↓" : " ↑")}</button>
            </th>
          ))}
        </tr></thead>
        <tbody className="divide-y divide-border tabular-nums">
          {rows.map((g) => (
            <tr key={g.name}>
              <td className="py-2 pr-3"><Link href={`/market/group?kind=${kind}&name=${encodeURIComponent(g.name)}`} className="font-semibold text-neutralText hover:text-positive">{g.name}</Link></td>
              {COLUMNS.map((c) => {
                const value = g[c.key] as number | null;
                return <td key={c.key} className="py-2 px-2 text-right text-neutralText">{c.change ? <Change value={value} /> : value === null ? "—" : `${value}${c.unit ?? ""}`}</td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

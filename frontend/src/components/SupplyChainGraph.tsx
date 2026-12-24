"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { ExternalLink, Loader2 } from "lucide-react";
import { api } from "@/lib/api";
import { errorText } from "@/lib/research";

interface Item {
  name: string;
  detail: string;
  page: number;
  quote: string;
  ticker: string | null;
}

interface SupplyChain {
  status: "reading" | "ready" | "unavailable";
  message?: string;
  report?: { url: string; year: string };
  company: string;
  business: string;
  concentration: { text: string; page: number } | null;
  inputs: Item[];
  customers: Item[];
  group: Item[];
}

const COLUMNS = [
  ["inputs", "What it buys", "The report does not say."],
  ["customers", "Who it sells to", "The report does not say."],
  ["group", "Companies in its own group", "None it trades with are named."],
] as const;

export default function SupplyChainGraph({ ticker }: { ticker: string }) {
  const [data, setData] = useState<SupplyChain | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    setData(null);
    setError(null);
    const load = async () => {
      try {
        const result = await api.get<SupplyChain>(`/api/companies/${encodeURIComponent(ticker)}/supply-chain`);
        if (cancelled) return;
        setData(result);
        if (result.status === "reading") timer = setTimeout(load, 5000);
      } catch (e) {
        if (!cancelled) setError(errorText(e, "The supply chain is unavailable right now."));
      }
    };
    load();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [ticker]);

  if (error) return <p role="alert" className="text-sm text-negative">{error}</p>;
  if (!data || data.status === "reading")
    return (
      <p className="flex items-center gap-2 text-sm text-mutedText">
        <Loader2 className="w-4 h-4 animate-spin text-primary" />
        {data ? `Reading the ${data.report?.year} annual report. The first time takes about a minute, then it is saved.` : "Looking for the annual report…"}
      </p>
    );
  if (data.status === "unavailable")
    return (
      <p className="text-sm text-mutedText">
        {data.message} {data.report && <a href={data.report.url} target="_blank" rel="noreferrer" className="font-semibold text-positive hover:underline">Open the annual report</a>}
      </p>
    );

  return (
    <div className="space-y-5">
      <div className="space-y-2 max-w-3xl">
        <p className="text-sm text-neutralText">{data.business}</p>
        {data.concentration && (
          <p className="text-sm text-amber-400">{data.concentration.text} <span className="text-xs text-mutedText">(page {data.concentration.page})</span></p>
        )}
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-start">
        {COLUMNS.map(([key, title, empty]) => (
          <section key={key} className="bg-bg border border-border rounded-lg p-4 space-y-3">
            <h3 className="font-heading font-bold text-sm text-neutralText">{title}</h3>
            {data[key].length === 0 && <p className="text-xs text-mutedText">{empty}</p>}
            <ul className="space-y-3">
              {data[key].map((item) => (
                <li key={item.name} className="text-xs space-y-0.5">
                  {item.ticker ? (
                    <Link href={`/stock/${encodeURIComponent(item.ticker)}`} className="font-semibold text-positive hover:underline">{item.name}</Link>
                  ) : (
                    <span className="font-semibold text-neutralText">{item.name}</span>
                  )}
                  <p className="text-mutedText">{item.detail}</p>
                  <details className="text-mutedText">
                    <summary className="cursor-pointer hover:text-neutralText">Page {item.page}</summary>
                    <p className="mt-1 border-l-2 border-border pl-2 italic">“{item.quote}”</p>
                  </details>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
      {data.report && (
        <p className="text-xs text-mutedText">
          Picked by AI from the {data.report.year} annual report. Each entry is shown only if its quote is really on that page.{" "}
          <a href={data.report.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-semibold text-positive hover:underline">
            Open the report <ExternalLink className="w-3 h-3" />
          </a>
        </p>
      )}
    </div>
  );
}

"use client";

import React, { useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";
import { api } from "@/lib/api";
import { errorText, shortDate } from "@/lib/research";

interface Documents {
  annual_reports: { title: string; url: string }[];
  credit_ratings: { filed: string; url: string }[];
  presentations: { filed: string; url: string }[];
}

export function CompanyDocuments({ ticker }: { ticker: string }) {
  const [data, setData] = useState<Documents | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let cancelled = false;
    setData(null);
    setError(null);
    api.get<Documents>(`/api/companies/${encodeURIComponent(ticker)}/documents`).then((d) => !cancelled && setData(d))
      .catch((e) => !cancelled && setError(errorText(e, "Documents are unavailable right now.")));
    return () => {
      cancelled = true;
    };
  }, [ticker]);

  if (error) return <p role="alert" className="text-sm text-negative">{error}</p>;
  if (!data) return <p className="text-sm text-mutedText">Looking for documents…</p>;
  const groups = [
    { title: "Annual reports", none: "None filed yet.", files: data.annual_reports.map((r) => ({ label: r.title, url: r.url })) },
    { title: "Credit ratings", none: "None found. Companies with little debt often have none.", files: data.credit_ratings.map((r) => ({ label: shortDate(r.filed), url: r.url })) },
    { title: "Investor presentations", none: "None found.", files: data.presentations.map((r) => ({ label: shortDate(r.filed), url: r.url })) },
  ];
  return (
    <section className="bg-surface border border-border rounded-card p-5 space-y-4">
      <div>
        <h2 className="card-title">Documents</h2>
        <p className="text-sm text-mutedText">Filed by the company with the NSE. Call transcripts are under Investor calls.</p>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-6 text-sm">
        {groups.map((g) => (
          <div key={g.title} className="space-y-2">
            <h3 className="sub-title">{g.title}</h3>
            {g.files.length === 0 ? <p className="text-mutedText">{g.none}</p> : (
              <ul className="space-y-1.5">
                {g.files.map((f) => <li key={f.url}><a href={f.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-accent hover:underline">{f.label} <ExternalLink className="w-3 h-3" /></a></li>)}
              </ul>
            )}
          </div>
        ))}
      </div>
    </section>
  );
}

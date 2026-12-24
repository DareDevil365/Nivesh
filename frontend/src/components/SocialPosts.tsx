"use client";

import React, { useEffect, useState } from "react";
import { AlertTriangle, ExternalLink } from "lucide-react";
import { api } from "@/lib/api";
import { errorText, shortDate } from "@/lib/research";

interface Post {
  id: string;
  text: string;
  author: string;
  published: string;
  url: string;
}

export default function SocialPosts({ ticker, name }: { ticker: string; name: string }) {
  const [data, setData] = useState<{ posts: Post[]; surge: boolean } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    setError(null);
    setShowAll(false);
    api
      .get<{ posts: Post[]; surge: boolean }>(`/api/stocks/${encodeURIComponent(ticker)}/social`)
      .then((d) => !cancelled && setData(d))
      .catch((e) => !cancelled && setError(errorText(e, "Social posts are unavailable right now.")));
    return () => {
      cancelled = true;
    };
  }, [ticker]);

  return (
    <section className="space-y-3">
      <div>
        <h3 className="font-heading font-bold text-base text-neutralText">
          Social posts <span className="ml-1 px-2 py-0.5 rounded bg-negative/20 text-negative text-[11px] align-middle">Unverified</span>
        </h3>
        <p className="text-xs text-mutedText">Anyone can write these, and some try to push a price up. They never affect Nivesh&apos;s signals.</p>
      </div>
      <a href={`https://x.com/search?q=${encodeURIComponent(`"${name}"`)}&f=live`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-xs font-semibold px-3 py-1.5 rounded-lg border border-border text-neutralText hover:border-primary">
        <ExternalLink className="w-3.5 h-3.5" /> Search on X
      </a>
      {data?.surge && (
        <p className="flex gap-2 text-xs text-amber-300">
          <AlertTriangle className="w-4 h-4 shrink-0" /> Far more posts than usual. This can be real news, or people pushing the share. Check the official filings first.
        </p>
      )}
      {error && <p className="py-2 text-sm text-negative">{error}</p>}
      {!data && !error && <p className="py-2 text-sm text-mutedText">Loading posts…</p>}
      {data?.posts.length === 0 && <p className="py-2 text-sm text-mutedText">No posts found on Stocktwits.</p>}
      <ul className="divide-y divide-border">
        {data?.posts.slice(0, showAll ? undefined : 6).map((p) => (
          <li key={p.id} className="py-3 space-y-1">
            <p className="text-xs text-neutralText whitespace-pre-line break-words">{p.text.replace(/\s*\n\s*/g, "\n")}</p>
            <a href={p.url} target="_blank" rel="noreferrer" className="text-[11px] text-mutedText hover:text-neutralText">
              {p.author} on Stocktwits · {shortDate(p.published)}
            </a>
          </li>
        ))}
      </ul>
      {data && data.posts.length > 6 && (
        <button onClick={() => setShowAll(!showAll)} className="text-xs font-semibold text-positive hover:underline">
          {showAll ? "Show fewer" : `Show all ${data.posts.length}`}
        </button>
      )}
    </section>
  );
}

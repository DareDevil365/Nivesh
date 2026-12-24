"use client";

import React, { useState } from "react";

/** The alert job runs away from this browser, so it needs its own copy of the symbols. */
export default function PhoneAlerts({ tickers }: { tickers: string[] }) {
  const [copied, setCopied] = useState<boolean | null>(null);
  const list = tickers.map((t) => t.replace(/\.(NS|BO)$/, "")).join(",");

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(list);
      setCopied(true);
    } catch {
      setCopied(false);
    }
  };

  return (
    <section className="bg-surface border border-border rounded-card p-5 space-y-3">
      <h2 className="font-heading font-bold text-lg text-neutralText">Phone alerts</h2>
      <p className="text-sm text-mutedText">
        Get a Telegram message after the market closes when one of your stocks gets a sell signal. The one-time setup is in the project README under &quot;Phone alerts&quot;.
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <code className="bg-bg border border-border rounded-lg px-3 py-2 text-xs text-neutralText break-all">{list}</code>
        <button onClick={copy} className="text-xs font-semibold px-3 py-2 rounded-lg border border-primary/40 bg-primary/20 text-neutralText">{copied ? "Copied" : "Copy my symbols"}</button>
      </div>
      {copied === false && <p className="text-xs text-negative">Copying was blocked. Select the text and copy it yourself.</p>}
      <p className="text-xs text-mutedText">When you add or remove a stock, paste the new list into the PORTFOLIO_TICKERS secret on GitHub. Only the symbols are needed, not how many shares you own.</p>
    </section>
  );
}

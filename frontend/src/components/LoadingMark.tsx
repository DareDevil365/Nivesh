"use client";

import React, { useEffect, useSyncExternalStore } from "react";
import { CheckCircle2, AlertCircle } from "lucide-react";
import { counts, forget, subscribe } from "@/lib/progress";

/** Moves while parts of the page are still on their way, then turns into a tick. */
export default function LoadingMark({ ticker }: { ticker: string }) {
  const about = encodeURIComponent(ticker);
  const [loading, reading, done, failed] = useSyncExternalStore(subscribe, () => counts(about), () => "1,0,0,0").split(",").map(Number);
  useEffect(() => () => forget(about), [about]);

  const total = loading + reading + done + failed;
  const busy = loading + reading > 0 || total === 0;
  const text = busy
    ? loading || !total ? `Loading: ${done + failed} of ${Math.max(total, 1)} parts ready` : "Reading a long company document. The rest is ready."
    : failed ? `Loaded, but ${failed} of ${total} parts could not be fetched` : "Everything on this page is loaded";
  return (
    <div role="status" className="space-y-2">
      <div className="h-1.5 overflow-hidden rounded-full bg-surface" aria-hidden="true">
        <div className={`h-full rounded-full transition-[width] duration-500 ${busy ? "loading-wave" : failed ? "bg-amber-400" : "bg-positive"}`} style={{ width: `${busy ? Math.max(8, ((done + failed) / Math.max(total, 1)) * 100) : 100}%` }} />
      </div>
      <p className={`flex items-center gap-1.5 text-xs ${busy ? "text-mutedText" : failed ? "text-amber-300" : "text-positive"}`}>
        {!busy && (failed ? <AlertCircle className="w-4 h-4" /> : <CheckCircle2 className="w-4 h-4" />)}
        {text}
      </p>
    </div>
  );
}

"use client";

import React from "react";

/** Shown in place of a page that broke, so the menu stays usable. */
export default function PageError({ reset }: { reset: () => void }) {
  return (
    <div role="alert" className="max-w-xl space-y-3 py-10">
      <h1 className="font-bold text-2xl text-neutralText">This page stopped working</h1>
      <p className="text-sm text-mutedText">Something on it could not be shown. Your saved data is not affected.</p>
      <button onClick={reset} className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white hover:bg-primary/90">Open it again</button>
    </div>
  );
}

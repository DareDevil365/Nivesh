"use client";

import React from "react";
import { useRouter } from "next/navigation";
import { ArrowRight, Loader2, Search } from "lucide-react";
import StockSearchResults from "@/components/StockSearchResults";
import { useStockSearch } from "@/lib/useStockSearch";

interface StockSearchInputProps {
  placeholder?: string;
  className?: string;
  onSelectTicker?: (ticker: string) => void;
  initialValue?: string;
  buttonText?: string;
}

export default function StockSearchInput({
  placeholder = "Search any NSE company or symbol...",
  className = "",
  onSelectTicker,
  initialValue = "",
  buttonText = "Analyze",
}: StockSearchInputProps) {
  const router = useRouter();
  const search = useStockSearch((stock) => {
    if (onSelectTicker) onSelectTicker(stock.ticker);
    else router.push(`/stock/${encodeURIComponent(stock.ticker)}`);
  }, initialValue);

  return (
    <form
      onSubmit={(e) => { e.preventDefault(); search.submit(true); }}
      className={`flex gap-2 w-full ${className}`}
    >
      <div ref={search.boxRef} className="relative flex-1 min-w-0">
        <input
          type="text"
          placeholder={placeholder}
          value={search.query}
          onChange={(e) => search.change(e.target.value)}
          onFocus={search.reopen}
          onKeyDown={search.onKeyDown}
          aria-label="Search NSE stocks"
          autoComplete="off"
          className="w-full bg-bg border border-border rounded-lg pl-9 pr-9 py-2.5 text-xs sm:text-sm text-neutralText placeholder:text-mutedText focus:outline-none focus:border-primary transition-colors font-sans"
        />
        <Search className="w-4 h-4 text-mutedText absolute left-3 top-3" />
        {search.loading && <Loader2 className="w-4 h-4 text-primary absolute right-3 top-3 animate-spin" />}
        <StockSearchResults search={search} keepSymbol />
      </div>
      {buttonText && (
        <button
          type="submit"
          className="bg-primary hover:bg-primary/90 text-white font-medium px-4 sm:px-5 py-2.5 rounded-lg text-xs sm:text-sm transition-colors flex items-center gap-1.5 shrink-0 shadow"
        >
          {buttonText} <ArrowRight className="w-4 h-4" />
        </button>
      )}
    </form>
  );
}

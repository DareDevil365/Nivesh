"use client";

import React from "react";
import { useRouter } from "next/navigation";
import { Loader2, Search } from "lucide-react";
import StockSearchResults from "@/components/StockSearchResults";
import { useStockSearch } from "@/lib/useStockSearch";

interface SearchAutocompleteProps {
  placeholder?: string;
  className?: string;
  /** Called with the choice. The stock page opens unless openPage is false. */
  onSelect?: (ticker: string) => void;
  openPage?: boolean;
}

export const SearchAutocomplete: React.FC<SearchAutocompleteProps> = ({
  placeholder = "Search any NSE company or symbol...",
  className = "",
  onSelect,
  openPage = true,
}) => {
  const router = useRouter();
  const search = useStockSearch((stock) => {
    onSelect?.(stock.ticker);
    if (openPage) router.push(`/stock/${encodeURIComponent(stock.ticker)}`);
  });

  return (
    <div ref={search.boxRef} className={`relative w-full ${className}`}>
      <form onSubmit={(e) => { e.preventDefault(); search.submit(); }} className="relative flex items-center">
        <Search className="absolute left-3 w-4 h-4 text-mutedText" />
        <input
          type="text"
          value={search.query}
          onChange={(e) => search.change(e.target.value)}
          onFocus={search.reopen}
          onKeyDown={search.onKeyDown}
          placeholder={placeholder}
          aria-label="Search NSE stocks"
          autoComplete="off"
          className="w-full bg-surface border border-border rounded-lg pl-9 pr-8 py-2 text-sm text-neutralText placeholder-mutedText focus:outline-none focus:border-primary transition-colors"
        />
        {search.loading && <Loader2 className="absolute right-3 w-4 h-4 text-primary animate-spin" />}
      </form>
      <StockSearchResults search={search} />
    </div>
  );
};

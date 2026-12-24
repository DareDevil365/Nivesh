import type { useStockSearch } from "@/lib/useStockSearch";

interface Props {
  search: ReturnType<typeof useStockSearch>;
  keepSymbol?: boolean;
}

export default function StockSearchResults({ search, keepSymbol }: Props) {
  if (!search.open || !search.searched) return null;
  return (
    <div className="absolute top-full left-0 right-0 mt-1.5 z-50 max-h-80 overflow-y-auto rounded-lg border border-border bg-surface shadow-2xl" role="listbox">
      {search.results.map((stock, index) => (
        <button
          key={stock.ticker}
          type="button"
          role="option"
          aria-selected={index === search.selected}
          onClick={() => search.pick(stock, keepSymbol ? stock.symbol : "")}
          onMouseEnter={() => search.setSelected(index)}
          className={`w-full px-3 py-2.5 text-left border-b border-border/50 last:border-0 ${index === search.selected ? "bg-primary/20" : ""}`}
        >
          <span className="block truncate text-sm font-semibold text-neutralText">{stock.name}</span>
          <span className="block truncate text-xs text-mutedText">
            <span className="font-mono text-positive">{stock.symbol}</span>
            {stock.industry || stock.sector ? ` · ${stock.industry || stock.sector}` : ""}
          </span>
        </button>
      ))}
      {search.results.length === 0 && (
        <p className="p-3 text-xs text-mutedText">
          {search.error
            ? "Search is not answering right now. Check that the backend is running, then try again."
            : `No NSE company matches “${search.searched}”. Try part of its name or its symbol.`}
        </p>
      )}
    </div>
  );
}

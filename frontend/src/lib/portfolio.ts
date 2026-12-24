/** Holdings stay in this browser. Only the stock symbols are sent to the backend. */
export interface Holding {
  ticker: string;
  quantity: number;
  buyPrice: number;
}

const KEY = "nivesh.holdings.v1";

export function loadHoldings(): Holding[] {
  try {
    const saved = JSON.parse(localStorage.getItem(KEY) || "[]");
    return Array.isArray(saved)
      ? saved.filter((h) => typeof h?.ticker === "string" && h.quantity > 0 && h.buyPrice > 0)
      : [];
  } catch {
    return [];
  }
}

export function saveHoldings(holdings: Holding[]): boolean {
  try {
    localStorage.setItem(KEY, JSON.stringify(holdings));
    return true;
  } catch {
    return false;
  }
}

/** Buying more of a stock already held gives one holding at the average price. */
export function addHolding(holdings: Holding[], added: Holding): Holding[] {
  const existing = holdings.find((h) => h.ticker === added.ticker);
  if (!existing) return [...holdings, added];
  const quantity = existing.quantity + added.quantity;
  const buyPrice = (existing.quantity * existing.buyPrice + added.quantity * added.buyPrice) / quantity;
  return holdings.map((h) => (h === existing ? { ...h, quantity, buyPrice } : h));
}

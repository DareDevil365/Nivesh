export type Action = "sell" | "replace" | "watch" | "hold" | "unknown";

export interface StockStatus {
  requested: string;
  ticker: string;
  name: string;
  price: number | null;
  exit_price: number | null;
  rank: number | null;
  as_of: string;
  action: Action;
  reason: string;
}

export interface Filing {
  id: string;
  symbol: string;
  company: string;
  kind: string;
  text: string;
  summary: string | null;
  published: string | null;
  category: string;
  url: string | null;
  readable: boolean;
}

/** The message sent by the backend, without the status code and JSON around it. */
export function errorText(error: unknown, fallback: string): string {
  const message = error instanceof Error ? error.message : "";
  const start = message.indexOf("{");
  if (start === -1) return fallback;
  try {
    const { detail } = JSON.parse(message.slice(start));
    return typeof detail === "string" ? detail : fallback;
  } catch {
    return fallback;
  }
}

export const rupees = (value: number, digits = 2) =>
  `₹${value.toLocaleString("en-IN", { maximumFractionDigits: digits })}`;

export const signed = (value: number, digits = 1) => `${value > 0 ? "+" : ""}${value.toFixed(digits)}%`;

export const shortDate = (iso: string | null) =>
  iso ? new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "—";

export interface IpoCheck {
  title: string;
  status: "good" | "bad" | "neutral" | "unknown";
  text: string;
}

export interface Issue {
  symbol: string;
  name: string;
  series: string;
  sme: boolean;
  stage: "open" | "upcoming";
  price_band: [number, number] | null;
  opens: string | null;
  closes: string | null;
  issue_type: string;
  only_existing_owners_selling: boolean;
  times_subscribed: number | null;
  status: "reading" | "ready" | "unavailable";
  message?: string | null;
  business?: string;
  score: number | null;
  good?: number;
  bad?: number;
  judged?: number;
  pe?: number | null;
  peer_pe?: number | null;
  sales_growth_pct?: number | null;
  checks?: IpoCheck[];
}

export const CHECK_TONE = { good: "text-positive", bad: "text-negative", neutral: "text-neutralText", unknown: "text-mutedText" };
export const CHECK_WORD = { good: "Good", bad: "Concern", neutral: "Average", unknown: "Not known" };
/** "9 checks: 4 good, 1 average, 0 concerns, 4 not known" */
export const checkCount = (checks: IpoCheck[]) => {
  const n = (status: IpoCheck["status"]) => checks.filter((c) => c.status === status).length;
  return `${checks.length} checks: ${n("good")} good, ${n("neutral")} average, ${n("bad")} ${n("bad") === 1 ? "concern" : "concerns"}, ${n("unknown")} not known`;
};
export const priceBand = (band: [number, number] | null) =>
  !band ? "Not announced" : band[0] === band[1] ? `₹${band[0]}` : `₹${band[0]} to ₹${band[1]}`;
export const ipoLink = (issue: Issue) =>
  `/ipo/${encodeURIComponent(issue.symbol)}?series=${encodeURIComponent(issue.sme ? "SME" : "EQ")}`;

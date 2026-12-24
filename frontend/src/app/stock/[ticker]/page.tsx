"use client";

import React, { useEffect, useState, useCallback } from "react";
import { useParams } from "next/navigation";
import { api } from "@/lib/api";
import SnowflakeCard, { Snowflake } from "@/components/SnowflakeCard";
import ProfitAnalysis from "@/components/ProfitAnalysis";
import BigHolders from "@/components/BigHolders";
import IndustryView from "@/components/IndustryView";
import LoadingMark from "@/components/LoadingMark";
import { StockExperts } from "@/components/ExpertViews";
import WhyMovingCard from "@/components/WhyMovingCard";
import StockChart from "@/components/StockChart";
import DCFCalculator from "@/components/DCFCalculator";
import { CompanyDocuments } from "@/components/CompanyDocuments";
import { ResultsCalls } from "@/components/ResultsCalls";
import ResearchDigestCard from "@/components/ResearchDigestCard";
import { FinancialStatements } from "@/components/FinancialStatements";
import { InsiderTrades } from "@/components/InsiderTrades";
import { ShareholdingChart } from "@/components/ShareholdingChart";
import { PeerComparison } from "@/components/PeerComparison";
import QuarterlyResults from "@/components/QuarterlyResults";
import RatioTrends from "@/components/RatioTrends";
import GrowthForecastChart from "@/components/GrowthForecastChart";
import ForensicRiskCard from "@/components/ForensicRiskCard";
import ValuationBandsChart from "@/components/ValuationBandsChart";
import ReverseDCFCard from "@/components/ReverseDCFCard";
import RelativeStrengthCard from "@/components/RelativeStrengthCard";
import SupplyChainGraph from "@/components/SupplyChainGraph";
import StockSignalCard from "@/components/StockSignalCard";
import VerdictCard from "@/components/VerdictCard";
import NewsAndFilings from "@/components/NewsAndFilings";
import BalanceSheetAnalysis from "@/components/BalanceSheetAnalysis";
import { AlertCircle, BookmarkCheck, BookmarkPlus, FileText, Share2 } from "lucide-react";

interface CompanyProfile {
  ticker: string;
  name: string;
  sector: string;
  industry: string;
  isin: string;
  website: string;
  about: string;
  fundamentals: {
    pe: number | null;
    pb: number | null;
    eps: number | null;
    book_value: number | null;
    face_value: number | null;
    week_high_52: number | null;
    week_low_52: number | null;
    roe: number | null;
    roce: number | null;
    debt_equity: number | null;
    div_yield: number | null;
    payout_ratio: number | null;
    current_ratio: number | null;
    interest_coverage: number | null;
    revenue_growth_yoy: number | null;
    profit_growth_yoy: number | null;
    promoter_holding: number | null;
    pledged_shares_pct: number | null;
    market_cap: number;
    market_cap_cr: number;
    current_price: number;
    day_change: number;
    day_change_pct: number;
  };
  pros_cons: {
    pros: Array<{ text: string; rule_id: string }>;
    cons: Array<{ text: string; rule_id: string }>;
  };
  delayed_badge: boolean;
}

function Figure({ label, value, note }: { label: string; value: string | null; note?: string }) {
  return (
    <div>
      <dt className="text-xs text-mutedText">{label}</dt>
      <dd className="text-base font-semibold text-neutralText">{value ?? "—"}{note && <span className="block text-xs font-normal text-mutedText">{note}</span>}</dd>
    </div>
  );
}

const GROUPS = [
  { label: "Overview", tabs: [["overview", "Overview"]] },
  { label: "News", tabs: [["news", "News and filings"], ["calls", "Investor calls"], ["documents", "Documents"], ["research", "Research digest"]] },
  { label: "Financials", tabs: [["financials", "Yearly accounts"], ["quarterly", "Quarterly"], ["balance-sheet", "Balance sheet"], ["ratios", "Key ratios"]] },
  { label: "Valuation", tabs: [["valuation", "Fair value"], ["growth", "Growth and forecasts"], ["peers", "Peers"]] },
  { label: "Industry", tabs: [["industry", "Industry"]] },
  { label: "Business", tabs: [["supply-chain", "Supply chain"], ["shareholding", "Owners and insiders"], ["forensic", "Accounting risk"]] },
];
const PANEL = "bg-surface border border-border rounded-card p-4 md:p-5";
const ACTION = "inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-border text-sm font-medium text-neutralText hover:border-accent transition-colors";

function fmtNum(val: number | null | undefined, suffix = ""): string {
  if (val == null) return "N/A";
  return `${val.toLocaleString("en-IN")}${suffix}`;
}

function fmtCrore(cr: number): string {
  if (cr >= 100_000) return `₹${(cr / 100_000).toFixed(2)}L Cr`;
  if (cr >= 1_000) return `₹${(cr / 1_000).toFixed(1)}K Cr`;
  return `₹${cr.toLocaleString("en-IN")} Cr`;
}

// ──────────────────────────────────────────────────────────────
export default function StockDashboardPage() {
  const params = useParams();
  const rawTicker = (params?.ticker as string) || "RELIANCE.NS";
  const ticker = decodeURIComponent(rawTicker).toUpperCase().trim();

  const [company, setCompany] = useState<CompanyProfile | null>(null);
  const [copySuccess, setCopySuccess] = useState(false);
  const [memoExportSuccess, setMemoExportSuccess] = useState(false);
  const [watchlistSuccess, setWatchlistSuccess] = useState(false);
  const [watchlistFailed, setWatchlistFailed] = useState(false);
  const [loading, setLoading] = useState<boolean>(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<string>("overview");
  const [aboutExpanded, setAboutExpanded] = useState(false);

  // A link can open one section, such as ?tab=shareholding.
  useEffect(() => {
    const asked = new URLSearchParams(window.location.search).get("tab");
    if (GROUPS.some((g) => g.tabs.some(([id]) => id === asked))) setActiveTab(asked as string);
  }, [ticker]);

  useEffect(() => {
    async function fetchData() {
      setLoading(true);
      setErrorMsg(null);
      try {
        const profileData = await api.get<CompanyProfile>(
          `/api/companies/${encodeURIComponent(ticker)}`
        );
        setCompany(profileData);
      } catch (err: any) {
        setErrorMsg(err.message || `Unable to fetch live market data for ${ticker}`);
      } finally {
        setLoading(false);
      }
    }
    fetchData();
  }, [ticker]);

  const handleShareReportCard = () => {
    if (typeof window !== "undefined") {
      navigator.clipboard.writeText(window.location.href);
      setCopySuccess(true);
      setTimeout(() => setCopySuccess(false), 2000);
    }
  };

  const handleAddToWatchlist = async () => {
    setWatchlistFailed(false);
    try {
      await api.post("/api/watchlist/item", { ticker });
      setWatchlistSuccess(true);
      setTimeout(() => setWatchlistSuccess(false), 2500);
    } catch (err) {
      setWatchlistFailed(true);
      console.warn("Watchlist add failed", err);
    }
  };

  const handleExportMemo = async () => {
    if (!company) return;
    const snowflake = await api.get<Snowflake>(`/api/companies/${encodeURIComponent(ticker)}/snowflake`).catch(() => null);
    const f = company.fundamentals;
    const p = company.pros_cons;

    const memoContent = `# Research memo: ${company.name} (${ticker})
*Made by Nivesh on ${new Date().toLocaleDateString("en-IN")}*

## 1. Executive Summary & Market Snapshot
- **Symbol:** ${ticker} (NSE)
- **Sector / Industry:** ${company.sector} | ${company.industry}
- **Current Price:** ₹${f.current_price.toLocaleString("en-IN")} (${f.day_change >= 0 ? "+" : ""}${f.day_change_pct.toFixed(2)}%)
- **Market Capitalization:** ${fmtCrore(f.market_cap_cr)}
- **52-Week Range:** ₹${fmtNum(f.week_low_52)} – ₹${fmtNum(f.week_high_52)}

---

## 2. Snowflake Scores (0-6)
${snowflake
  ? snowflake.sides.map((side) => `### ${side.label}: ${side.score ?? "not scored"}\n${side.note}\n${side.checks.map((c) => `- ${c.status}: ${c.title}: ${c.figure ?? "no figure"}${c.needs ? ` (needs ${c.needs})` : ""}`).join("\n")}`).join("\n\n")
  : "The scores were unavailable when this memo was made."}

---

## 3. Key Financial Ratios & Valuation Summary
- **P/E Ratio:** ${fmtNum(f.pe)}x
- **P/B Ratio:** ${fmtNum(f.pb)}x
- **Return on Equity (ROE):** ${fmtNum(f.roe, "%")}
- **Return on Capital Employed (ROCE):** ${fmtNum(f.roce, "%")}
- **Debt to Equity Ratio:** ${fmtNum(f.debt_equity)}
- **Dividend Yield:** ${fmtNum(f.div_yield, "%")}
- **Promoter Holding:** ${fmtNum(f.promoter_holding, "%")} (${fmtNum(f.pledged_shares_pct, "%")} Pledged)

---

## 4. Rule-Based Strengths & Caution Flags
### Strengths (Pros)
${p.pros.map((item) => `- ✅ ${item.text}`).join("\n") || "- No positive rule flags triggered."}

### Caution Flags (Cons)
${p.cons.map((item) => `- ⚠️ ${item.text}`).join("\n") || "- No negative rule flags triggered."}

---

## 5. Summary Conclusion & Research Notes
${snowflake?.overall != null ? `Snowflake average: **${snowflake.overall} / ${snowflake.out_of}**, with ${snowflake.passed} of ${snowflake.known} checks passed.` : ""}
Investors are advised to review the forensic risk metrics, PE/PB valuation bands, and quarterly revenue trends before position allocation.

---
*Disclaimer: Generated automatically by Nivesh. For educational & research purposes only. Not investment advice.*
`;

    // 1. Copy to clipboard
    navigator.clipboard.writeText(memoContent);
    setMemoExportSuccess(true);
    setTimeout(() => setMemoExportSuccess(false), 2500);

    // 2. Trigger .md download
    const blob = new Blob([memoContent], { type: "text/markdown" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `Nivesh_Memo_${ticker.replace(".NS", "").replace(".BO", "")}.md`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[60vh] space-y-4">
        <div className="w-10 h-10 border-4 border-primary border-t-transparent rounded-full animate-spin" />
        <p className="text-mutedText text-sm font-medium">Fetching stock data for {ticker}...</p>
      </div>
    );
  }

  if (errorMsg || !company) {
    return (
      <div className="bg-surface border border-red-500/30 rounded-card p-8 text-center space-y-4 max-w-2xl mx-auto my-12">
        <div className="w-12 h-12 rounded-full bg-red-500/20 text-negative flex items-center justify-center mx-auto">
          <AlertCircle className="w-6 h-6" />
        </div>
        <h2 className="font-heading font-bold text-xl text-neutralText">
          Unable to Fetch Market Data for "{ticker}"
        </h2>
        <p className="text-xs text-mutedText leading-relaxed">
          {errorMsg || "The symbol may be invalid on the National Stock Exchange (NSE) or real-time data is currently unavailable."}
        </p>
        <p className="text-xs text-mutedText">
          Try common NSE symbols like{" "}
          {["RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS"].map((t) => (
            <a key={t} href={`/stock/${t}`} className="text-accent hover:underline mx-1">{t}</a>
          ))}
        </p>
        <button
          onClick={() => window.location.reload()}
          className="bg-primary hover:bg-primary/90 text-white font-semibold text-xs px-5 py-2.5 rounded-lg transition-colors"
        >
          Retry
        </button>
      </div>
    );
  }

  const { fundamentals, pros_cons } = company;
  const isPositive = fundamentals.day_change >= 0;

  const f = fundamentals;
  const times = (v: number | null | undefined) => (v == null ? null : `${v}×`);
  const percent = (v: number | null | undefined) => (v == null ? null : `${v}%`);
  const price = (v: number | null | undefined) => (v == null ? null : `₹${v.toLocaleString("en-IN")}`);
  const group = GROUPS.find((g) => g.tabs.some(([id]) => id === activeTab)) ?? GROUPS[0];
  const flags = [["Strengths", pros_cons.pros], ["Concerns", pros_cons.cons]] as const;

  return (
    <div className="space-y-6">
      <LoadingMark ticker={ticker} />
      <header className="space-y-4">
        <div className="flex flex-col md:flex-row md:items-start justify-between gap-4">
          <div className="space-y-1 min-w-0">
            <h1 className="font-bold text-2xl md:text-3xl text-neutralText">{company.name}</h1>
            <p className="flex flex-wrap gap-x-3 text-sm text-mutedText">
              <span className="font-medium text-neutralText">{ticker.replace(".NS", "").replace(".BO", "")}</span>
              <span>{company.industry || company.sector}</span>
              {company.website && <a href={company.website} target="_blank" rel="noreferrer" className="text-accent hover:underline">Website</a>}
            </p>
          </div>
          <div className="md:text-right shrink-0">
            <p className="font-bold text-3xl text-neutralText">₹{f.current_price.toLocaleString("en-IN")}</p>
            <p className={`text-sm font-medium ${isPositive ? "text-positive" : "text-negative"}`}>
              {isPositive ? "+" : ""}{f.day_change} ({isPositive ? "+" : ""}{f.day_change_pct}%) today
            </p>
            <p className="text-xs text-mutedText">About 15 minutes behind</p>
          </div>
        </div>
        {company.about && (
          <div className="text-sm text-mutedText max-w-3xl">
            <p className={aboutExpanded ? "" : "line-clamp-2"}>{company.about}</p>
            {company.about.length > 200 && <button onClick={() => setAboutExpanded((x) => !x)} aria-expanded={aboutExpanded} className="text-accent hover:underline">{aboutExpanded ? "Show less" : "Read more"}</button>}
          </div>
        )}
        <div className="flex flex-wrap gap-2">
          <button onClick={handleAddToWatchlist} className={ACTION}>
            {watchlistSuccess ? <BookmarkCheck className="w-4 h-4 text-positive" /> : <BookmarkPlus className="w-4 h-4" />}
            {watchlistFailed ? "Couldn't add it. Try again" : watchlistSuccess ? "Added" : "Add to watchlist"}
          </button>
          <button onClick={handleExportMemo} className={ACTION}><FileText className="w-4 h-4" />{memoExportSuccess ? "Downloaded and copied" : "Download memo"}</button>
          <button onClick={handleShareReportCard} className={ACTION}><Share2 className="w-4 h-4" />{copySuccess ? "Link copied" : "Copy link"}</button>
        </div>
      </header>

      <div className="space-y-3">
        <div role="tablist" aria-label="Sections" className="flex overflow-x-auto overflow-y-hidden border-b border-border">
          {GROUPS.map((g) => (
            <button key={g.label} role="tab" aria-selected={g === group} onClick={() => setActiveTab(g.tabs[0][0])}
              className={`shrink-0 px-4 py-3 text-sm font-medium border-b-2 transition-colors ${g === group ? "border-accent text-neutralText" : "border-transparent text-mutedText hover:text-neutralText"}`}>
              {g.label}
            </button>
          ))}
        </div>
        {group.tabs.length > 1 && (
          <div role="tablist" aria-label={group.label} className="flex flex-wrap gap-2">
            {group.tabs.map(([id, label]) => (
              <button key={id} role="tab" aria-selected={id === activeTab} onClick={() => setActiveTab(id)}
                className={`px-3 py-1.5 rounded-lg text-sm transition-colors ${id === activeTab ? "bg-primary/25 text-neutralText font-medium" : "text-mutedText hover:text-neutralText"}`}>
                {label}
              </button>
            ))}
          </div>
        )}
      </div>

      {activeTab === "overview" ? (
        <div className="space-y-6">
          <dl className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-x-6 gap-y-5">
            <Figure label="Company value" value={f.market_cap_cr > 0 ? fmtCrore(f.market_cap_cr) : null} />
            <Figure label="Price to profit (P/E)" value={times(f.pe)} />
            <Figure label="Price to net worth (P/B)" value={times(f.pb)} />
            <Figure label="Return on equity" value={percent(f.roe)} />
            <Figure label="Return on capital" value={percent(f.roce)} />
            <Figure label="Debt to equity" value={times(f.debt_equity)} />
            <Figure label="Highest in a year" value={price(f.week_high_52)} note={f.week_high_52 ? `now ${((f.current_price / f.week_high_52 - 1) * 100).toFixed(1)}% from it` : undefined} />
            <Figure label="Lowest in a year" value={price(f.week_low_52)} />
            <Figure label="Profit per share" value={price(f.eps)} />
            <Figure label="Dividend yield" value={percent(f.div_yield)} />
            <Figure label="Current ratio" value={times(f.current_ratio)} />
            <Figure label="Owned by promoters" value={percent(f.promoter_holding)} />
          </dl>
          <section className="bg-surface border border-border rounded-card p-5 space-y-4">
            <h2 className="card-title">Price</h2>
            <StockChart ticker={company.ticker} />
          </section>
          <VerdictCard ticker={company.ticker} />
          <StockSignalCard ticker={company.ticker} />
          <WhyMovingCard ticker={company.ticker} />
          <SnowflakeCard ticker={company.ticker} />
          <StockExperts ticker={company.ticker} />
          <details className="text-sm">
            <summary className="cursor-pointer font-medium text-neutralText">More checks: trend and simple flags</summary>
            <div className="mt-4 space-y-5">
              <RelativeStrengthCard ticker={company.ticker} price={f.current_price} dayChangePct={f.day_change_pct} />
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                {flags.map(([title, items]) => (
                  <div key={title} className="space-y-2">
                    <h3 className="sub-title">{title}</h3>
                    {items.length === 0 ? <p className="text-mutedText">None found.</p> : <ul className="list-disc pl-5 space-y-1 text-neutralText">{items.map((x) => <li key={x.text}>{x.text}</li>)}</ul>}
                  </div>
                ))}
              </div>
            </div>
          </details>
        </div>
      ) : (
        <div>
          {activeTab === "peers" && <PeerComparison currentTicker={company.ticker} />}
          {activeTab === "news" && <div className={PANEL}><NewsAndFilings ticker={company.ticker} /></div>}

          {activeTab === "balance-sheet" && <div className={PANEL}><BalanceSheetAnalysis ticker={company.ticker} /></div>}

          {activeTab === "growth" && <GrowthForecastChart ticker={company.ticker} />}

          {activeTab === "financials" && (
            <div className="space-y-8">
              <div className={PANEL}><ProfitAnalysis ticker={company.ticker} /></div>
              <FinancialStatements ticker={company.ticker} />
            </div>
          )}

          {activeTab === "quarterly" && <QuarterlyResults ticker={company.ticker} />}

          {activeTab === "ratios" && <RatioTrends ticker={company.ticker} />}

          {activeTab === "valuation" && (
            <div className="space-y-5">
              <DCFCalculator currentPrice={fundamentals.current_price} ticker={company.ticker} />
              <ValuationBandsChart ticker={company.ticker} />
              <ReverseDCFCard ticker={company.ticker} />
            </div>
          )}

          {activeTab === "industry" && <IndustryView ticker={company.ticker} name={company.name} />}

          {activeTab === "supply-chain" && <div className={PANEL}><SupplyChainGraph ticker={company.ticker} /></div>}

          {activeTab === "forensic" && <ForensicRiskCard ticker={company.ticker} />}

          {activeTab === "shareholding" && <div className="space-y-6"><BigHolders ticker={company.ticker} /><InsiderTrades ticker={company.ticker} /><ShareholdingChart ticker={company.ticker} /></div>}

          {activeTab === "documents" && <CompanyDocuments ticker={company.ticker} />}
          {activeTab === "calls" && <ResultsCalls ticker={company.ticker} />}
          {activeTab === "research" && <ResearchDigestCard ticker={company.ticker} />}
        </div>
      )}
    </div>
  );
}

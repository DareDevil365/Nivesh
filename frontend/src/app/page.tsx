import React from "react";
import Link from "next/link";
import StockSearchInput from "@/components/StockSearchInput";
import SectorHeatmap from "@/components/SectorHeatmap";

const START = [
  { href: "/ideas", title: "Ideas", text: "Shares the tested trend rule would hold now, and when it would sell." },
  { href: "/ipo", title: "IPOs", text: "Open and upcoming issues, ranked by checks on their prospectus." },
  { href: "/experts", title: "Experts", text: "What brokerages and analysts say, with dates and sources." },
  { href: "/market", title: "Market", text: "Which sectors and industries are growing, and what moved today." },
];
const POPULAR = [["RELIANCE", "Reliance"], ["TCS", "TCS"], ["INFY", "Infosys"], ["HDFCBANK", "HDFC Bank"], ["ICICIBANK", "ICICI Bank"], ["TMPV", "Tata Motors PV"]];

export default function HomePage() {
  return (
    <div className="space-y-10">
      {/* Raised so the search results can hang over the sections below. */}
      <section className="relative z-20 max-w-2xl space-y-5 pt-4 md:pt-10">
        <h1 className="font-bold text-3xl md:text-4xl leading-tight">Look up any company on the NSE</h1>
        <p className="text-base text-mutedText">See whether its price looks high or low, how healthy the business is, and the reason behind every score.</p>
        <StockSearchInput placeholder="Company name or symbol" buttonText="Search" />
        <p className="flex flex-wrap gap-x-4 gap-y-2 text-sm text-mutedText">
          <span>Popular:</span>
          {POPULAR.map(([symbol, name]) => <Link key={symbol} href={`/stock/${symbol}.NS`} className="text-accent hover:underline">{name}</Link>)}
        </p>
      </section>

      <nav aria-label="Where to start" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-x-8 gap-y-6 border-y border-border py-6">
        {START.map((s) => (
          <Link key={s.href} href={s.href} className="group space-y-1">
            <span className="block text-lg font-semibold group-hover:text-accent transition-colors">{s.title}</span>
            <span className="block text-sm text-mutedText">{s.text}</span>
          </Link>
        ))}
      </nav>

      <SectorHeatmap />
    </div>
  );
}

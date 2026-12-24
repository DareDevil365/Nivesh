import React from "react";
import Link from "next/link";

const LINKS = [["/record", "Is this app any good?"], ["/leaderboard", "My saved strategies"], ["/behavior", "Behavior"]];

export const Footer: React.FC = () => (
  <footer className="w-full border-t border-border mt-16 py-8 text-xs text-mutedText">
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col md:flex-row md:items-start justify-between gap-4">
      <p className="max-w-2xl">Prices run about 15 minutes behind the NSE. Scores and past results are for research, not financial advice. Check the company&apos;s own filing before you act.</p>
      <nav aria-label="More pages" className="flex flex-wrap gap-x-5 gap-y-2">
        {LINKS.map(([href, label]) => <Link key={href} href={href} className="text-neutralText hover:text-accent">{label}</Link>)}
      </nav>
    </div>
  </footer>
);

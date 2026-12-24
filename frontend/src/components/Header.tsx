"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { SearchAutocomplete } from "./SearchAutocomplete";
import { 
  TrendingUp, 
  Search, 
  BrainCircuit, 
  BookOpen, 
  Bookmark,
  ChevronDown,
  Lightbulb, 
  LineChart, 
  Briefcase, 
  Rocket, 
  Menu, 
  Eye,
  History,
  X 
} from "lucide-react";

const MAIN = [
  { href: "/ideas", label: "Ideas", icon: Lightbulb },
  { href: "/market", label: "Market", icon: LineChart },
  { href: "/ipo", label: "IPOs", icon: Rocket },
  { href: "/experts", label: "Experts", icon: Eye },
  { href: "/screener", label: "Screener", icon: Search },
  { href: "/portfolio", label: "Portfolio", icon: Briefcase },
  { href: "/watchlist", label: "Watchlist", icon: Bookmark },
];
const MORE = [
  { href: "/record", label: "Record", icon: History },
  { href: "/backtester", label: "Backtester", icon: BrainCircuit },
  { href: "/behavior", label: "Behavior", icon: BookOpen },
];

export const Header: React.FC = () => {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const pathname = usePathname();

  const [moreOpen, setMoreOpen] = useState(false);
  const moreRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!moreOpen) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !moreRef.current?.contains(e.target as Node)) setMoreOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [moreOpen]);


  const isActive = (href: string) => pathname.startsWith(href);

  return (
    <header className="sticky top-0 z-40 w-full bg-surface/90 backdrop-blur border-b border-border">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
        {/* Brand Logo */}
        <Link href="/" className="flex items-center gap-2 flex-shrink-0 group">
          <div className="w-9 h-9 rounded-lg bg-primary/20 border border-primary/30 flex items-center justify-center text-accent group-hover:scale-105 transition-transform">
            <TrendingUp className="w-5 h-5" />
          </div>
          <span className="font-heading font-bold text-lg text-neutralText tracking-tight">
            NIVESH <span className="text-xs font-normal text-accent">NSE</span>
          </span>
        </Link>

        {/* Search Autocomplete */}
        <div className="hidden sm:block flex-1 min-w-[150px] max-w-md mx-2">
          <SearchAutocomplete />
        </div>

        {/* Desktop Navigation */}
        <nav className="hidden lg:flex items-center gap-1">
          {MAIN.map((link) => (
            <Link key={link.href} href={link.href} aria-current={isActive(link.href) ? "page" : undefined}
              className={`px-2.5 py-1.5 rounded-lg text-sm font-medium transition-colors ${isActive(link.href) ? "bg-primary/25 text-neutralText" : "text-mutedText hover:text-neutralText"}`}>
              {link.label}
            </Link>
          ))}
          <div ref={moreRef} className="relative">
            <button type="button" onClick={() => setMoreOpen(!moreOpen)} aria-expanded={moreOpen}
              className={`flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-sm font-medium transition-colors ${MORE.some((l) => isActive(l.href)) ? "bg-primary/25 text-neutralText" : "text-mutedText hover:text-neutralText"}`}>
              More <ChevronDown className="w-4 h-4" />
            </button>
            {moreOpen && (
              <div className="absolute right-0 top-full mt-2 w-44 rounded-lg border border-border bg-surface p-1 shadow-xl">
                {MORE.map((link) => (
                  <Link key={link.href} href={link.href} onClick={() => setMoreOpen(false)} className="block rounded px-3 py-2 text-sm text-neutralText hover:bg-primary/20">{link.label}</Link>
                ))}
              </div>
            )}
          </div>
        </nav>

        <div className="flex items-center gap-2">
          <button
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            className="lg:hidden p-2 rounded-lg text-mutedText hover:text-neutralText hover:bg-surface border border-border"
            aria-label="Toggle Navigation Menu"
          >
            {mobileMenuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
          </button>
        </div>
      </div>

      {/* Mobile Menu Drawer */}
      {mobileMenuOpen && (
        <div className="lg:hidden border-b border-border bg-surface px-4 pt-2 pb-4 space-y-3">
          <div className="mb-2">
            <SearchAutocomplete onSelect={() => setMobileMenuOpen(false)} />
          </div>
          <div className="grid grid-cols-2 gap-2">
            {[...MAIN, ...MORE].map((link) => {
              const Icon = link.icon;
              return (
                <Link
                  key={link.href}
                  href={link.href}
                  onClick={() => setMobileMenuOpen(false)}
                  className={`flex items-center gap-2 p-3 rounded-lg text-sm font-medium transition-colors ${
                    isActive(link.href)
                      ? "bg-primary/20 text-neutralText border border-primary/30"
                      : "text-mutedText hover:text-neutralText bg-bg/50"
                  }`}
                >
                  <Icon className="w-4 h-4 text-accent" />
                  <span>{link.label}</span>
                </Link>
              );
            })}
          </div>
        </div>
      )}
    </header>
  );
};

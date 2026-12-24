"use client";

import React, { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { ExternalLink, Loader2 } from "lucide-react";
import { api } from "@/lib/api";
import { IpoExperts } from "@/components/ExpertViews";
import { CHECK_TONE, CHECK_WORD, IpoCheck, priceBand } from "@/lib/ipo";
import { errorText, rupees } from "@/lib/research";

interface Detail {
  issue_size: string | null;
  lot_size: number | null;
  price_band: [number, number] | null;
  minimum_investment: number | null;
  lead_managers: string | null;
  demand: { group: string; times: number }[];
  documents: { label: string; url: string }[];
}

interface Quoted {
  page: number;
  quote: string;
}

interface Share {
  pct: Record<string, number | null>;
  page: number | null;
  period: string;
}

interface Research {
  status: "reading" | "ready" | "unavailable";
  message?: string;
  prospectus?: string;
  company: string;
  pages: number;
  business: string;
  financial: boolean;
  years: { period: string; months: number; revenue: number | null; profit: number | null; net_worth: number | null; borrowings: number | null; operating_cash: number | null; debt_equity: number | null }[];
  promoter_before_pct: number | null;
  use_of_money: ({ purpose: string; amount: number | null } & Quoted)[];
  customers: Share & { sells_to: string | null; sells_to_page: number | null };
  suppliers: Share;
  contingent_liabilities: number | null;
  contingent_page: number | null;
  claims_amount: number | null;
  claims_page: number | null;
  strengths: ({ text: string } & Quoted)[];
  growth_drivers: ({ text: string } & Quoted)[];
  risks: ({ text: string } & Quoted)[];
  analysis: {
    checks: IpoCheck[];
    good: number;
    bad: number;
    judged: number;
    score: number | null;
    pe: number | null;
    peer_pe: number | null;
    value_crore: number | null;
    split: { fresh: number | null; sale: number | null; sale_pct: number | null };
    peers: { name: string; ticker: string | null; pe: number | null; pe_now: number | null; roe: number | null; revenue_growth: number | null }[];
  };
}

const TABS = ["Overview", "Accounts", "Debts and claims", "Customers", "Use of money", "Price", "Risks"] as const;
type Tab = (typeof TABS)[number];

const crore = (v: number | null) => (v === null ? "—" : `${v < 0 ? "−" : ""}₹${Math.abs(v).toLocaleString("en-IN", { maximumFractionDigits: 1 })} cr`);
const monthYear = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { month: "short", year: "numeric" });

const ACCOUNT_ROWS = [
  ["Sales", "revenue"], ["Net profit", "profit"], ["Owners' money (net worth)", "net_worth"], ["Loans", "borrowings"], ["Cash from the business", "operating_cash"],
] as const;

function Source({ page }: { page: number | null }) {
  return page ? <span className="text-mutedText"> (page {page})</span> : null;
}

function Points({ items, empty }: { items: ({ text: string } & Quoted)[]; empty: string }) {
  if (!items.length) return <p className="text-mutedText">{empty}</p>;
  return (
    <ul className="space-y-3">
      {items.map((i) => (
        <li key={i.text}>
          <p className="text-neutralText">{i.text}</p>
          <details className="text-xs text-mutedText"><summary className="cursor-pointer hover:text-neutralText">Page {i.page}</summary><p className="mt-1 border-l-2 border-border pl-2 italic">“{i.quote}”</p></details>
        </li>
      ))}
    </ul>
  );
}

function ShareList({ title, share, unit }: { title: string; share: Share; unit: string }) {
  const known = ["1", "5", "10"].filter((n) => share.pct[n] !== null && share.pct[n] !== undefined);
  return (
    <div className="space-y-2">
      <h3 className="font-semibold text-neutralText">{title}</h3>
      {known.length === 0 && <p className="text-mutedText">Not confirmed in the prospectus.</p>}
      {known.map((n) => (
        <div key={n} className="space-y-1">
          <p className="flex justify-between"><span className="text-mutedText">{n === "1" ? "The largest one" : `The ${n} largest`}</span><span className="tabular-nums text-neutralText">{share.pct[n]}% of {unit}</span></p>
          <div className="h-1.5 rounded-full bg-bg"><div className="h-full rounded-full bg-primary" style={{ width: `${Math.min(share.pct[n]!, 100)}%` }} /></div>
        </div>
      ))}
      {known.length > 0 && <p className="text-xs text-mutedText">{share.period}<Source page={share.page} /></p>}
    </div>
  );
}

function TabBody({ tab, data }: { tab: Tab; data: Research }) {
  const { analysis: a, years } = data;
  switch (tab) {
    case "Overview":
      return (
        <div className="space-y-6">
          <ul className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {a.checks.map((c) => (
              <li key={c.title} className="bg-bg border border-border rounded-lg p-4 space-y-1">
                <p className="flex justify-between gap-3"><span className="font-semibold text-neutralText">{c.title}</span><span className={`font-semibold ${CHECK_TONE[c.status]}`}>{CHECK_WORD[c.status]}</span></p>
                <p className="text-mutedText">{c.text}</p>
              </li>
            ))}
          </ul>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="space-y-2"><h3 className="font-semibold text-neutralText">Its strengths, as it describes them</h3><Points items={data.strengths} empty="None could be confirmed." /></div>
            <div className="space-y-2"><h3 className="font-semibold text-neutralText">What could drive growth</h3><Points items={data.growth_drivers} empty="None could be confirmed." /></div>
          </div>
        </div>
      );
    case "Accounts":
      return (
        <div className="space-y-3">
          <div className="overflow-x-auto">
            <table className="w-full min-w-[560px] text-left">
              <thead><tr className="border-b border-border text-mutedText"><th className="py-2 pr-3 font-semibold">Period ending</th>{years.map((y) => <th key={y.period} className="py-2 px-3 text-right font-semibold">{monthYear(y.period)}{y.months < 12 && <span className="block text-xs font-normal">{y.months} months</span>}</th>)}</tr></thead>
              <tbody className="divide-y divide-border tabular-nums">
                {ACCOUNT_ROWS.map(([label, field]) => (
                  <tr key={field}><td className="py-2.5 pr-3 text-mutedText">{label}</td>{years.map((y) => <td key={y.period} className={`py-2.5 px-3 text-right ${(y[field] ?? 0) < 0 ? "text-negative" : "text-neutralText"}`}>{crore(y[field])}</td>)}</tr>
                ))}
                <tr><td className="py-2.5 pr-3 text-mutedText">Profit from ₹100 of sales</td>{years.map((y) => <td key={y.period} className="py-2.5 px-3 text-right text-neutralText">{y.revenue && y.profit !== null ? `₹${((y.profit / y.revenue) * 100).toFixed(1)}` : "—"}</td>)}</tr>
              </tbody>
            </table>
          </div>
          <p className="text-xs text-mutedText">A dash means the figure could not be confirmed on the page. Profits often look their best just before an IPO.</p>
        </div>
      );
    case "Debts and claims": {
      const newest = years[0];
      return (
        <dl className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div><dt className="text-mutedText">Loans, {newest && monthYear(newest.period)}</dt><dd className="text-lg font-semibold text-neutralText">{crore(newest?.borrowings ?? null)}</dd></div>
          <div><dt className="text-mutedText">Possible dues not yet counted as debt</dt><dd className="text-lg font-semibold text-neutralText">{crore(data.contingent_liabilities)}</dd><dd className="text-xs"><Source page={data.contingent_liabilities !== null ? data.contingent_page : null} /></dd></div>
          <div><dt className="text-mutedText">Legal and tax cases</dt><dd className="text-lg font-semibold text-neutralText">{crore(data.claims_amount)}</dd><dd className="text-xs"><Source page={data.claims_amount !== null ? data.claims_page : null} /></dd></div>
          {a.checks.filter((c) => ["Debt", "Claims against it", "Cash from the business"].includes(c.title)).map((c) => (
            <p key={c.title} className="md:col-span-3 text-mutedText"><span className={`font-semibold ${CHECK_TONE[c.status]}`}>{c.title}: </span>{c.text}</p>
          ))}
        </dl>
      );
    }
    case "Customers":
      return (
        <div className="space-y-5">
          {data.customers.sells_to && <p className="text-neutralText">{data.customers.sells_to}<Source page={data.customers.sells_to_page} /></p>}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <ShareList title="Sales from its biggest customers" share={data.customers} unit="sales" />
            <ShareList title="Buying from its biggest suppliers" share={data.suppliers} unit="purchases" />
          </div>
        </div>
      );
    case "Use of money":
      return (
        <div className="space-y-4">
          <p className="text-neutralText">New money for the company: {crore(a.split.fresh)}. To owners who are selling: {crore(a.split.sale)}{a.split.sale_pct !== null && `, which is ${a.split.sale_pct}% of the total`}.</p>
          {data.promoter_before_pct !== null && <p className="text-mutedText">The founding owners (promoters) hold {data.promoter_before_pct}% before the IPO.</p>}
          {data.use_of_money.length === 0 && <p className="text-mutedText">The planned uses could not be confirmed.</p>}
          <ul className="space-y-3">
            {data.use_of_money.map((u) => <li key={u.purpose} className="flex justify-between gap-4 border-b border-border pb-2"><span className="text-neutralText">{u.purpose}<Source page={u.page} /></span><span className="tabular-nums text-neutralText shrink-0">{u.amount === null ? "Amount not fixed" : crore(u.amount)}</span></li>)}
          </ul>
        </div>
      );
    case "Price":
      return (
        <div className="space-y-4">
          <p className="text-neutralText">
            {a.value_crore ? `At the top price the whole company is valued at ₹${a.value_crore.toLocaleString("en-IN")} crore` : "Its full value could not be worked out"}
            {a.pe !== null && `, or ${a.pe} times last year's profit`}.
            {a.peer_pe !== null && ` The middle of similar listed companies is ${a.peer_pe}.`}
          </p>
          {a.peers.length === 0 ? <p className="text-mutedText">The prospectus names no listed company to compare with.</p> : (
            <div className="overflow-x-auto"><table className="w-full min-w-[520px] text-left">
              <thead><tr className="border-b border-border text-mutedText"><th className="py-2 pr-3 font-semibold">Similar company</th><th className="py-2 px-3 text-right font-semibold">P/E today</th><th className="py-2 px-3 text-right font-semibold">P/E in prospectus</th><th className="py-2 px-3 text-right font-semibold">Return on equity</th><th className="py-2 pl-3 text-right font-semibold">Sales growth</th></tr></thead>
              <tbody className="divide-y divide-border tabular-nums">
                {a.peers.map((p) => (
                  <tr key={p.name} className="text-neutralText">
                    <td className="py-2.5 pr-3">{p.ticker ? <Link href={`/stock/${encodeURIComponent(p.ticker)}`} className="font-semibold hover:text-positive">{p.name}</Link> : p.name}</td>
                    <td className="py-2.5 px-3 text-right">{p.pe_now ?? "—"}</td><td className="py-2.5 px-3 text-right">{p.pe ?? "—"}</td>
                    <td className="py-2.5 px-3 text-right">{p.roe === null ? "—" : `${p.roe}%`}</td><td className="py-2.5 pl-3 text-right">{p.revenue_growth === null ? "—" : `${p.revenue_growth}%`}</td>
                  </tr>
                ))}
              </tbody>
            </table></div>
          )}
          <p className="text-xs text-mutedText">The company chooses which others it is compared with, so check that they really are alike.</p>
        </div>
      );
    case "Risks":
      return <Points items={data.risks} empty="No risk could be confirmed. Read the risk section of the prospectus." />;
  }
}

function IpoResearch() {
  const symbol = decodeURIComponent(String(useParams()?.symbol ?? ""));
  const series = useSearchParams().get("series") ?? "EQ";
  const [detail, setDetail] = useState<Detail | null>(null);
  const [data, setData] = useState<Research | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("Overview");

  useEffect(() => {
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    const path = `/api/ipos/${encodeURIComponent(symbol)}`;
    const query = `?series=${encodeURIComponent(series)}`;
    api.get<Detail>(path + query).then((d) => !cancelled && setDetail(d)).catch(() => undefined); // the research below reports a failure
    const load = async () => {
      try {
        const result = await api.get<Research>(`${path}/research${query}`);
        if (cancelled) return;
        setData(result);
        if (result.status === "reading") timer = setTimeout(load, 5000);
      } catch (e) {
        if (!cancelled) setError(errorText(e, "This IPO is unavailable right now."));
      }
    };
    load();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [symbol, series]);

  const ready = data?.status === "ready" ? data : null;
  return (
    <div className="space-y-6">
      <Link href="/ipo" className="text-sm font-semibold text-positive hover:underline">All IPOs</Link>
      <header className="bg-surface border border-border rounded-card p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <h1 className="font-heading font-bold text-2xl md:text-3xl text-neutralText">{ready?.company ?? symbol}</h1>
          {ready && <p className="text-sm text-neutralText"><b className="text-positive">{ready.analysis.good} good</b>, <b className="text-negative">{ready.analysis.bad} concerns</b> of {ready.analysis.judged} checks</p>}
        </div>
        {ready && <p className="text-sm text-mutedText max-w-3xl">{ready.business}</p>}
        {detail && (
          <>
            <dl className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
              <div><dt className="text-xs text-mutedText">Price per share</dt><dd className="text-neutralText">{priceBand(detail.price_band)}</dd></div>
              <div><dt className="text-xs text-mutedText">Smallest application</dt><dd className="text-neutralText">{detail.lot_size ? `${detail.lot_size} shares${detail.minimum_investment ? `, ${rupees(detail.minimum_investment, 0)}` : ""}` : "Not announced"}</dd></div>
              {detail.demand.map((d) => <div key={d.group}><dt className="text-xs text-mutedText">{d.group}</dt><dd className="text-neutralText">{d.times}× the shares on offer</dd></div>)}
            </dl>
            {detail.issue_size && <p className="text-xs text-mutedText">{detail.issue_size}</p>}
            {detail.lead_managers && <p className="text-xs text-mutedText">Managed by {detail.lead_managers}</p>}
            <div className="flex flex-wrap gap-4 text-xs">
              {detail.documents.map((d) => <a key={d.url} href={d.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-semibold text-positive hover:underline"><ExternalLink className="w-3.5 h-3.5" />{d.label}</a>)}
            </div>
          </>
        )}
      </header>
      {error && <p role="alert" className="text-sm text-negative">{error}</p>}
      {!error && !ready && (
        <p className="flex items-center gap-2 text-sm text-mutedText">
          {data?.status !== "unavailable" && <Loader2 className="w-4 h-4 animate-spin text-primary" />}
          {data?.status === "unavailable" ? data.message : data ? "Reading the prospectus, usually 400 to 600 pages. The first time takes a minute or two, then it is saved." : "Loading…"}
        </p>
      )}
      <IpoExperts symbol={symbol} />
      {ready && (
        <section className="bg-surface border border-border rounded-card">
          <div className="flex overflow-x-auto border-b border-border" role="tablist">
            {TABS.map((t) => <button key={t} role="tab" aria-selected={t === tab} onClick={() => setTab(t)} className={`shrink-0 px-4 py-3 text-sm font-semibold border-b-2 ${t === tab ? "border-primary text-positive" : "border-transparent text-mutedText hover:text-neutralText"}`}>{t}</button>)}
          </div>
          <div className="p-5 text-sm"><TabBody tab={tab} data={ready} /></div>
          <p className="px-5 pb-5 text-xs text-mutedText">AI copied these from the {ready.pages}-page prospectus. Each figure is shown only if it is printed on the page it names, and the ratings are worked out by fixed rules. AI can still pick the wrong line, so check key figures in the prospectus. This is research, not advice to apply.</p>
        </section>
      )}
    </div>
  );
}

export default function IpoResearchPage() {
  return <Suspense fallback={<p className="text-sm text-mutedText">Loading…</p>}><IpoResearch /></Suspense>;
}

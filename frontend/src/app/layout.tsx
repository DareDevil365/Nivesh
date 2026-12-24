import type { Metadata } from "next";
import "./globals.css";
import { Header } from "@/components/Header";
import { Footer } from "@/components/Footer";
import PageCounter from "@/components/PageCounter";

export const metadata: Metadata = {
  title: "Nivesh — NSE Equity Research, Backtester & Psychology Analyzer",
  description: "Interactive 5-axis visual equity analysis, natural-language strategy backtesting, and trading behavior analysis for Indian stock markets.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="bg-bg text-neutralText antialiased flex flex-col min-h-screen">
        <PageCounter />
        <Header />
        <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6">
          {children}
        </main>
        <Footer />
      </body>
    </html>
  );
}

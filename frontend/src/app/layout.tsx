import type { Metadata } from "next";
import { IBM_Plex_Sans } from "next/font/google";
import "./globals.css";
import { Header } from "@/components/Header";
import { Footer } from "@/components/Footer";
import PageCounter from "@/components/PageCounter";

// Kept on this site by Next.js, so pages do not wait for Google. latin-ext holds the rupee sign.
const text = IBM_Plex_Sans({ subsets: ["latin", "latin-ext"], weight: ["400", "500", "600", "700"], variable: "--font-text", display: "swap" });

export const metadata: Metadata = {
  title: "Nivesh: Indian stock research",
  description: "Prices, accounts, news, IPOs and expert views for companies on the NSE, with the reason behind every score.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={text.variable}>
      <body className="font-sans bg-bg text-neutralText antialiased flex flex-col min-h-screen">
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

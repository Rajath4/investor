import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Maximum Delta · Personal AI Investment Advisor",
  description:
    "Local-first high-conviction Indian equity & ETF advisor with frictionless Groww sync, Gemini AI Committee, and 3-year after-tax anti-churn discipline.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="bg-slate-50 text-slate-900 antialiased selection:bg-emerald-600/15">
        {children}
      </body>
    </html>
  );
}

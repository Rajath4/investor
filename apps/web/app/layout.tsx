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
      <body className="bg-[#f5f7f3] text-[#1c2e24] antialiased selection:bg-[#2d6a4f]/15">
        {children}
      </body>
    </html>
  );
}

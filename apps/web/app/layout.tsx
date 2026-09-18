import "./globals.css";
import type { Metadata } from "next";
export const metadata: Metadata = {
  title: "Maximum Delta · Capital intelligence",
  description: "Local portfolio research, evidence and investment decisions.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}

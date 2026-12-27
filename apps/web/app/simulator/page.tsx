"use client";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { SimulatorPanel } from "../../components/simulator/SimulatorPanel";

export default function SimulatorPage() {
  return (
    <main className="min-h-screen bg-[#f6f7f4] px-6 py-8 text-[#24372e]">
      <div className="mx-auto max-w-5xl space-y-5">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 text-sm font-medium text-[#4e7964] hover:underline"
        >
          <ArrowLeft size={16} /> Back to workspace
        </Link>
        <h1 className="text-3xl font-normal">What-If Stress Simulator</h1>
        <SimulatorPanel />
      </div>
    </main>
  );
}

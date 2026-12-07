import type { Candidate } from "./types";
export type OpportunityFilters = {
  search: string;
  hunter: string;
  sector: string;
  eligibleOnly: boolean;
  minLiquidity: string;
  minMarketCap: string;
  minEvidence: string;
  maxUncertainty: string;
  sort: string;
};
export function filterOpportunities(
  candidates: Candidate[],
  f: OpportunityFilters,
): Candidate[] {
  const scenario = (c: Candidate) =>
    c.scenarios.find((s) => s.horizon_days === 21 && s.status === "available");
  const floor = (value: number | null | undefined, threshold: string) =>
    threshold === "" || (value != null && value >= Number(threshold));
  const results = candidates.filter(
    (c) =>
      (c.symbol + " " + c.company_name)
        .toLowerCase()
        .includes(f.search.toLowerCase()) &&
      (f.hunter === "All hunters" ||
        c.hunters.some((h) => h.hunter === f.hunter)) &&
      (f.sector === "All sectors" || c.sector === f.sector) &&
      (!f.eligibleOnly || c.eligible) &&
      floor(c.features.average_traded_value, f.minLiquidity) &&
      floor(c.market_cap, f.minMarketCap) &&
      floor(c.evidence_count, f.minEvidence) &&
      (f.maxUncertainty === "" ||
        (scenario(c)?.uncertainty != null &&
          scenario(c)!.uncertainty <= Number(f.maxUncertainty) / 100)),
  );
  const value = (c: Candidate): number | null => {
    switch (f.sort) {
      case "momentum":
        return c.features.return_60d ?? null;
      case "growth":
        return c.features.revenue_growth ?? null;
      case "quality":
        return c.features.roe ?? null;
      case "valuation":
        return c.features.pe ?? null;
      case "evidence":
        return c.evidence_count;
      case "uncertainty":
        return scenario(c)?.uncertainty ?? null;
      case "expected_return":
        return scenario(c)?.expected_return ?? null;
      default:
        return Math.max(-1, ...c.hunters.map((h) => h.score));
    }
  };
  return results.sort((a, b) => {
    const x = value(a),
      y = value(b);
    if (x == null) return y == null ? 0 : 1;
    if (y == null) return -1;
    return ["valuation", "uncertainty"].includes(f.sort) ? x - y : y - x;
  });
}

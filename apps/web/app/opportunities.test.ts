import { describe, it, expect } from "vitest";
import { filterOpportunities, OpportunityFilters } from "./opportunities";
import type { Candidate } from "./types";
const filters: OpportunityFilters = {
  search: "",
  hunter: "All hunters",
  sector: "All sectors",
  eligibleOnly: false,
  minLiquidity: "",
  minMarketCap: "",
  minEvidence: "",
  maxUncertainty: "",
  sort: "signal",
};
const candidate = (
  symbol: string,
  extra: Partial<Candidate> = {},
): Candidate => ({
  symbol,
  company_name: symbol,
  sector: "IT",
  stale: false,
  eligible: true,
  evidence_count: 1,
  features: { average_traded_value: 1000 },
  hunters: [],
  scenarios: [],
  data_timestamp: "2026-01-01",
  ...extra,
});
describe("opportunity filters", () => {
  it("keeps missing financial inputs unavailable rather than treating them as zero", () => {
    expect(
      filterOpportunities([candidate("A")], {
        ...filters,
        minMarketCap: "100",
      }),
    ).toEqual([]);
    expect(
      filterOpportunities([candidate("A")], {
        ...filters,
        maxUncertainty: "20",
      }),
    ).toEqual([]);
  });
  it("filters eligibility and ranks lower valuations first with missing last", () => {
    const a = candidate("A", { features: { pe: 15 } }),
      b = candidate("B", { features: { pe: 8 } }),
      c = candidate("C");
    expect(
      filterOpportunities([a, c, b], { ...filters, sort: "valuation" }).map(
        (x) => x.symbol,
      ),
    ).toEqual(["B", "A", "C"]);
    expect(
      filterOpportunities([candidate("D", { eligible: false }), a], {
        ...filters,
        eligibleOnly: true,
      }).map((x) => x.symbol),
    ).toEqual(["A"]);
  });
});

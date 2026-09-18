import { describe, it, expect } from "vitest";
import { money, percent, date } from "./types";
describe("Financial display", () => {
  it("does not misrepresent missing values as zero", () => {
    expect(money(null)).toBe("—");
    expect(percent(undefined)).toBe("—");
    expect(date(null)).toBe("Not available");
  });
  it("formats Indian capital and signed returns", () => {
    expect(money(300000)).toBe("₹3,00,000");
    expect(percent(-0.1234)).toBe("-12.34%");
  });
});

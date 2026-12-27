import { describe, expect, it } from "vitest";
import { formatINR, formatPct, formatSignedINR } from "./v2-api";

describe("v2 financial formatters", () => {
  it("formats exact and compact Indian rupee amounts cleanly", () => {
    expect(formatINR(null)).toBe("—");
    expect(formatINR(300000)).toBe("₹3,00,000");
    expect(formatINR(1482450, true)).toBe("₹14.82L");
    expect(formatINR(25000000, true)).toBe("₹2.50 Cr");
    expect(formatSignedINR(58400)).toBe("+₹58,400");
    expect(formatSignedINR(-12500)).toBe("-₹12,500");
  });

  it("formats percentages with optional sign", () => {
    expect(formatPct(undefined)).toBe("—");
    expect(formatPct(0.246)).toBe("24.6%");
    expect(formatPct(0.092, true)).toBe("+9.2%");
    expect(formatPct(-0.084, true)).toBe("-8.4%");
  });
});

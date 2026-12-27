import { test, expect } from "@playwright/test";

test("v2 4-workspace advisor flow: setup, holdings, review, 3Y math, radar switch, chat & settings", async ({
  page,
  request,
}) => {
  const now = Date.now();
  const time = (day: number) =>
    new Date(now - (120 - day) * 86400000).toISOString();

  // Seed two synthetic instruments (one broken holding + one high-growth compounder challenger)
  const rows: any[] = [
    {
      kind: "instrument",
      key: "NSE:WEAKCO",
      event_time: time(0),
      published_time: time(0),
      effective_time: time(0),
      source: "E2E Synthetic Fixture",
      data: {
        isin: "INEE2E0001",
        symbol: "WEAKCO",
        exchange: "NSE",
        company_name: "Weak Legacy Corp",
        sector: "Industrials",
        instrument_type: "equity",
        listing_date: "2015-01-01",
      },
    },
    {
      kind: "instrument",
      key: "NSE:SUPERCO",
      event_time: time(0),
      published_time: time(0),
      effective_time: time(0),
      source: "E2E Synthetic Fixture",
      data: {
        isin: "INEE2E0002",
        symbol: "SUPERCO",
        exchange: "NSE",
        company_name: "Super Compounder Tech",
        sector: "Electronics EMS",
        instrument_type: "equity",
        listing_date: "2018-01-01",
      },
    },
  ];

  for (let i = 0; i < 110; i++) {
    const ts = time(i);
    const pw = 500 * 0.996 ** i;
    const ps = 1000 * 1.0035 ** i;
    rows.push(
      {
        kind: "price",
        key: "NSE:WEAKCO",
        event_time: ts,
        published_time: ts,
        effective_time: ts,
        source: "E2E Synthetic Fixture",
        data: { open: pw, high: pw * 1.01, low: pw * 0.99, close: pw, volume: 400000 },
      },
      {
        kind: "price",
        key: "NSE:SUPERCO",
        event_time: ts,
        published_time: ts,
        effective_time: ts,
        source: "E2E Synthetic Fixture",
        data: { open: ps, high: ps * 1.01, low: ps * 0.99, close: ps, volume: 900000 },
      },
    );
  }

  rows.push(
    {
      kind: "fundamental",
      key: "NSE:WEAKCO",
      event_time: time(109),
      published_time: time(109),
      effective_time: time(109),
      source: "E2E Synthetic Fixture",
      data: {
        period_end: "2026-09-30",
        frequency: "quarterly",
        cash_conversion: 0.2,
        debt_equity: 2.3,
        eps_growth: -0.3,
        pe: 48,
      },
    },
    {
      kind: "fundamental",
      key: "NSE:SUPERCO",
      event_time: time(109),
      published_time: time(109),
      effective_time: time(109),
      source: "E2E Synthetic Fixture",
      data: {
        period_end: "2026-09-30",
        frequency: "quarterly",
        roce: 0.28,
        roe: 0.25,
        cash_conversion: 0.96,
        eps_growth: 0.42,
        revenue_growth: 0.36,
        pe: 26,
      },
    },
  );

  expect((await request.post("/api/import", { data: { rows } })).ok()).toBeTruthy();

  // Seed opening capital + buy of WEAKCO
  expect(
    (
      await request.post("/api/transactions", {
        data: {
          reference: "e2e-cap",
          type: "contribution",
          timestamp: time(5),
          amount: 250000,
          symbol: "",
          quantity: 0,
          price: 0,
          fee: 0,
          ratio: 1,
        },
      })
    ).ok(),
  ).toBeTruthy();

  expect(
    (
      await request.post("/api/transactions", {
        data: {
          reference: "e2e-buy-weak",
          type: "buy",
          timestamp: time(10),
          amount: 0,
          symbol: "NSE:WEAKCO",
          quantity: 300,
          price: 450,
          fee: 0,
          ratio: 1,
        },
      })
    ).ok(),
  ).toBeTruthy();

  // Trigger fast offline v2 review via API
  const revResp = await request.post("/api/v2/review", {
    data: { refresh_market: false, trigger: "e2e" },
  });
  expect(revResp.ok()).toBeTruthy();

  // 1. Open Action Desk
  await page.goto("/");
  await expect(page.getByText("Personal CIO Action Plan")).toBeVisible();
  await expect(page.getByText("Your Holdings & Living Theses")).toBeVisible();
  await expect(page.getByText("WEAKCO").first()).toBeVisible();

  // Expand Layer 2 ("Why & 3Y Math") on the top recommendation
  await page.getByRole("button", { name: "Why & 3Y Math" }).first().click();
  await expect(
    page.getByText("Manual Groww Execution Ticket & Friction Audit"),
  ).toBeVisible();

  await page.screenshot({
    path: "../../data/overview-desktop.png",
    fullPage: true,
  });

  // Open Layer 3 Stock Dossier Drawer
  await page.getByRole("button", { name: "AI Dossier" }).first().click();
  await expect(page.getByText("Executive Investment Verdict")).toBeVisible();
  await page.getByRole("button", { name: "Close dossier" }).click();

  // 2. Market Radar & Head-to-Head 3Y After-Tax Switch Simulator
  await page.getByRole("button", { name: "Market Radar" }).first().click();
  await expect(
    page.getByText("Head-to-Head 3-Year After-Tax Switch Simulator"),
  ).toBeVisible();
  await page.getByRole("button", { name: "Compare 3Y After-Tax" }).click();
  await expect(page.getByText("3Y Net Delta:")).toBeVisible();

  // 3. Advisor & History Chat
  await page.getByRole("button", { name: "Advisor & History" }).first().click();
  await expect(
    page.getByText("Ask Your Personal Investment Advisor"),
  ).toBeVisible();
  await page
    .getByPlaceholder(/Should I sell WEAKCO/i)
    .fill("Compare WEAKCO vs SUPERCO");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByText("Review Journal")).toBeVisible();

  // 4. Wealth & Tax + Settings Modal
  await page.getByRole("button", { name: "Wealth & Tax" }).first().click();
  await expect(
    page.getByText("Wealth Compounding & Benchmark Truth"),
  ).toBeVisible();

  await page.getByRole("button", { name: "Open Settings" }).click();
  await expect(
    page.getByText("Advisor Settings, Schedule & Connections"),
  ).toBeVisible();
  await page.getByRole("button", { name: "Auto-Schedule & Resume" }).click();
  await expect(
    page.getByText("Periodic Review Cadence (Works with On-Demand Start/Resume)"),
  ).toBeVisible();
  await page.screenshot({
    path: "../../data/dashboard-e2e.png",
    fullPage: true,
  });
});

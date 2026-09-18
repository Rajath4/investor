import { test, expect } from "@playwright/test";
test("capital, blocked review, immutable journal, chat, empty opportunities", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.getByText("A clearer view of your capital.")).toBeVisible();
  await page.getByRole("button", { name: "Record capital" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page
    .getByRole("button", { name: "Record transaction", exact: true })
    .click();
  await expect(page.getByRole("dialog")).not.toBeVisible();
  await expect(page.locator(".capital-value")).toHaveText("₹3,00,000");
  await page.getByRole("button", { name: "Run review", exact: true }).click();
  await expect(page.getByRole("status")).toContainText(
    "Portfolio review completed",
  );
  await page
    .getByRole("button", { name: "Decision journal", exact: true })
    .click();
  await expect(
    page.getByText("Review blocked by missing or stale data"),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Opportunities", exact: true })
    .click();
  await expect(page.getByText("Evidence before opportunity")).toBeVisible();
  await page
    .getByRole("button", { name: "Research chat AI", exact: true })
    .click();
  await page.getByLabel("Research question").fill("Why are we holding cash?");
  await page.getByRole("button", { name: "Send question" }).click();
  await expect(page.locator(".message.assistant")).toContainText(
    "No market history",
  );
  await page.screenshot({
    path: "../../data/dashboard-e2e.png",
    fullPage: true,
  });
});

test("sourced import, opportunity, evidence, research and manual decision approval", async ({
  page,
  request,
}) => {
  const now = Date.now();
  const time = (day: number) =>
    new Date(now - (610 - day) * 86400000).toISOString();
  const row = (kind: string, ts: string, data: Record<string, unknown>) => ({
    kind,
    key: "NSE:FIXTURE",
    event_time: ts,
    published_time: ts,
    effective_time: ts,
    source: "Synthetic test fixture — never production data",
    data,
  });
  const rows = [
    row("instrument", time(0), {
      isin: "TESTONLYISIN",
      symbol: "FIXTURE",
      exchange: "NSE",
      company_name: "Synthetic browser test fixture",
      instrument_type: "equity",
      listing_date: time(0).slice(0, 10),
    }),
  ];
  for (let i = 0; i < 610; i++) {
    const p = 100 * 1.002 ** i;
    rows.push(
      row("price", time(i), {
        open: p,
        high: p * 1.001,
        low: p * 0.999,
        close: p,
        volume: 1000000,
      }),
    );
  }
  rows.push(
    row("evidence", time(609), {
      claim: "Synthetic evidence for test workflow",
      excerpt: "Synthetic source text",
      reliability: 1,
    }),
  );
  const response = await request.post("/api/import", { data: { rows } });
  expect(response.ok()).toBeTruthy();
  await page.goto("/");
  await page
    .getByRole("button", { name: "Opportunities", exact: true })
    .click();
  await page
    .getByText("Synthetic browser test fixture", { exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Synthetic browser test fixture" }),
  ).toBeVisible();
  await expect(
    page.getByText("Synthetic evidence for test workflow"),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Research candidate", exact: true })
    .click();
  await expect(
    page.getByText("Research incomplete:", { exact: false }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Run review", exact: true }).click();
  await expect(page.getByRole("status")).toContainText(
    "Portfolio review completed",
  );
  await page.getByRole("button", { name: "Portfolio", exact: true }).click();
  await expect(
    page.getByText("Target portfolio & recommended actions"),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Approve for manual execution" })
    .click();
  await expect(page.getByRole("status")).toContainText(
    "Approve plan completed",
  );
  expect((await request.get("/api/portfolio")).ok()).toBeTruthy();
  const portfolio = await (await request.get("/api/portfolio")).json();
  expect(portfolio.holdings).toEqual([]);
  expect(portfolio.cash).toBe(300000);
});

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
    .getByRole("button", { name: "Research chat", exact: true })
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
  await page
    .getByRole("button", { name: "Decision journal", exact: true })
    .click();
  const journal = page.locator("[data-decision-id]");
  const newest = await journal.first().getAttribute("data-decision-id");
  await journal.last().click();
  await page.getByRole("button", { name: "Portfolio", exact: true }).click();
  await expect(page.getByTestId("displayed-plan")).toContainText(newest!);

  await expect(
    page.getByRole("heading", { name: "Mandate & risk budget" }),
  ).toBeVisible();
  await expect(
    page.getByText("Aggressive growth is allowed only inside these limits."),
  ).toBeVisible();
  await expect(
    page.getByText("Target portfolio & recommended actions"),
  ).toBeVisible();
  expect((await request.get("/api/policy")).ok()).toBeTruthy();
  expect((await request.get("/api/risk")).ok()).toBeTruthy();
  expect((await request.get("/api/tax-summary")).ok()).toBeTruthy();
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

test("setup readiness, company document extraction, search and thesis conditions", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await page
    .getByRole("button", { name: "Data & settings", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Setup readiness" }),
  ).toBeVisible();
  await page.getByLabel("Canonical security symbol").fill("NSE:FIXTURE");
  await page
    .getByLabel("Document title", { exact: true })
    .fill("Synthetic report");
  await page
    .getByLabel("Original source URL or reference", { exact: true })
    .fill("https://example.invalid/fixture");
  await page.getByLabel("Publication date and time").fill("2025-01-02T12:00");
  await page.getByLabel("Document file", { exact: true }).setInputFiles({
    name: "report.html",
    mimeType: "text/html",
    buffer: Buffer.from(
      "<p>Synthetic covenant disclosure for the browser test.</p>",
    ),
  });
  await page.getByRole("button", { name: "Extract & import document" }).click();
  await expect(page.getByRole("status")).toContainText(
    "Import document completed",
  );
  await page.getByLabel("Search document passages").fill("covenant");
  await page.getByRole("button", { name: "Search passages" }).click();
  await expect(page.locator("blockquote")).toContainText(
    "Synthetic covenant disclosure",
  );
  const readiness = await (await request.get("/api/readiness")).json();
  expect(readiness.ai_configured).toBe(false);
  await page.screenshot({ path: "../../data/readiness-desktop.png" });
  await page
    .getByRole("button", { name: "Opportunities", exact: true })
    .click();
  await page
    .getByText("Synthetic browser test fixture", { exact: true })
    .click();
  await page.getByLabel("Condition label").fill("Fixture drawdown");
  await page.getByLabel("Feature name").fill("drawdown");
  await page.getByLabel("Threshold", { exact: true }).fill("-0.2");
  await page.getByLabel("Trigger when").selectOption("lt");
  await page.getByRole("button", { name: "Add monitoring condition" }).click();
  await expect(page.getByRole("status")).toContainText(
    "Save thesis condition completed",
  );
  const security = await (
    await request.get("/api/securities/NSE:FIXTURE")
  ).json();
  expect(security.thesis_rule.at(-1).data.rules[0].feature).toBe("drawdown");
  await page.setViewportSize({ width: 390, height: 844 });
  await page
    .getByRole("button", { name: "Data & settings", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Setup readiness" }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  await page.screenshot({ path: "../../data/readiness-mobile.png" });
});

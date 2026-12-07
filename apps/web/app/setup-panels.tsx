"use client";
import { useState, type FormEvent } from "react";
type Props = {
  busy: boolean;
  run: (name: string, action: () => Promise<any>) => Promise<any>;
  api: (path: string, body?: unknown) => Promise<any>;
};
export function ReadinessPanel({ readiness }: { readiness: any }) {
  if (!readiness) return null;
  return (
    <section className="card">
      <div className="section-heading">
        <div>
          <h2>Setup readiness</h2>
          <p>
            Check the inputs needed for your first research and portfolio
            review.
          </p>
        </div>
      </div>
      <div className="padded">
        <p>
          <b>
            {readiness.review_ready
              ? "Portfolio review inputs ready"
              : "Portfolio setup needs attention"}
          </b>{" "}
          ·{" "}
          {readiness.research_verified
            ? "A completed research run is recorded"
            : "AI research has not been verified"}
        </p>
        {readiness.checks.map((check: any) => (
          <div className="readiness-check" key={check.key}>
            <b>
              {check.status === "ready" ? "✓" : "○"} {check.label}
            </b>
            {check.status !== "ready" && <p>{check.action}</p>}
          </div>
        ))}
        <p className="subtle">
          {readiness.enabled_agents.length} research roles enabled.{" "}
          {readiness.note}
        </p>
        {!!readiness.holdings_needing_research.length && (
          <p>
            Holdings needing research:{" "}
            {readiness.holdings_needing_research.join(", ")}
          </p>
        )}
      </div>
    </section>
  );
}
export function DocumentPanel({ busy, run, api }: Props) {
  const [hits, setHits] = useState<any[]>([]);
  const [searched, setSearched] = useState(false);
  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    await run("Import document", async () => {
      const file = form.get("file") as File;
      if (!file?.size || file.size > 20_000_000)
        throw new Error("Choose a document of at most 20 MB.");
      const encoded = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader();
        reader.onerror = () => reject(new Error("Could not read document"));
        reader.onload = () => resolve(String(reader.result).split(",")[1]);
        reader.readAsDataURL(file);
      });
      return api("documents", {
        symbol: String(form.get("symbol")).trim().toUpperCase(),
        filename: file.name,
        content_base64: encoded,
        source: form.get("source"),
        title: form.get("title"),
        published_time: new Date(String(form.get("published"))).toISOString(),
      });
    });
  }
  return (
    <section className="card">
      <div className="section-heading">
        <div>
          <h2>Company documents</h2>
          <p>
            Upload sourced reports, results or announcements. Text remains
            linked to its original document and page.
          </p>
        </div>
      </div>
      <div className="padded">
        <form className="setup-form" onSubmit={upload}>
          <label>
            Canonical security symbol
            <input name="symbol" placeholder="NSE:SYMBOL" required />
          </label>
          <label>
            Document title
            <input name="title" required maxLength={300} />
          </label>
          <label>
            Original source URL or reference
            <input name="source" required />
          </label>
          <label>
            Publication date and time
            <input type="datetime-local" name="published" required />
          </label>
          <label>
            Document file
            <input
              name="file"
              type="file"
              accept=".pdf,.txt,.md,.html,.htm"
              required
            />
          </label>
          <button className="button primary" disabled={busy}>
            Extract & import document
          </button>
        </form>
        <p className="subtle">
          PDF, UTF-8 text, Markdown or HTML; up to 20 MB. Scanned PDFs need OCR
          first. Extraction does not verify financial claims.
        </p>
        <form
          className="setup-form"
          onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            run("Search documents", async () => {
              const result = await api(
                "documents/search?query=" +
                  encodeURIComponent(String(form.get("query"))),
              );
              setHits(result.passages);
              setSearched(true);
            });
          }}
        >
          <label>
            Search document passages
            <input
              name="query"
              required
              placeholder="Cash flow, debt, auditor…"
            />
          </label>
          <button className="button" disabled={busy}>
            Search passages
          </button>
        </form>
        {searched && !hits.length && (
          <p>No matching passages in imported documents.</p>
        )}
        {hits.map((hit, i) => (
          <blockquote key={i}>
            <b>
              {hit.symbol} · {hit.title}
              {hit.page ? " · Page " + hit.page : ""}
            </b>
            <p>{hit.text}</p>
            <small>
              Source: {hit.source} · Document {hit.document_id}
            </small>
          </blockquote>
        ))}
      </div>
    </section>
  );
}
export function SecurityImportPanel({ busy, run, api }: Props) {
  return (
    <section className="card">
      <div className="section-heading">
        <h2>Add a security</h2>
      </div>
      <form
        className="padded setup-form"
        onSubmit={(event) => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          run("Add security", async () => {
            const symbol = String(form.get("symbol")).trim().toUpperCase(),
              exchange = String(form.get("exchange"));
            const ts = new Date(String(form.get("published"))).toISOString();
            return api("import", {
              rows: [
                {
                  kind: "instrument",
                  key: exchange + ":" + symbol,
                  event_time: ts,
                  published_time: ts,
                  effective_time: ts,
                  source: form.get("source"),
                  data: {
                    symbol,
                    exchange,
                    isin: form.get("isin"),
                    company_name: form.get("company"),
                    sector: form.get("sector"),
                    instrument_type: form.get("type"),
                    listing_date: form.get("listing"),
                    equity_tax_qualified: form.get("equity_tax") === "on",
                  },
                },
              ],
            });
          });
        }}
      >
        <label>
          Exchange
          <select name="exchange">
            <option>NSE</option>
            <option>BSE</option>
          </select>
        </label>
        <label>
          Trading symbol
          <input name="symbol" required />
        </label>
        <label>
          ISIN
          <input name="isin" required />
        </label>
        <label>
          Company or fund name
          <input name="company" required />
        </label>
        <label>
          Sector
          <input name="sector" defaultValue="Unknown" required />
        </label>
        <label>
          Instrument type
          <select name="type">
            <option value="equity">Equity</option>
            <option value="etf">ETF</option>
            <option value="index">Index</option>
          </select>
        </label>
        <label>
          Listing date
          <input type="date" name="listing" required />
        </label>
        <label>
          Source publication date
          <input type="datetime-local" name="published" required />
        </label>
        <label>
          Source URL or reference
          <input name="source" required />
        </label>
        <label>
          <input type="checkbox" name="equity_tax" /> ETF confirmed eligible for
          equity tax treatment
        </label>
        <button className="button primary" disabled={busy}>
          Save security
        </button>
      </form>
    </section>
  );
}
export function ThesisRulesPanel({
  busy,
  run,
  api,
  symbol,
  rules,
}: Props & { symbol: string; rules: any[] }) {
  return (
    <section className="card">
      <div className="section-heading">
        <h2>Thesis monitoring conditions</h2>
      </div>
      <div className="padded">
        {rules.map((r: any, i) => (
          <p key={i}>
            {r.label}: {r.feature} {r.operator} {r.threshold}
          </p>
        ))}
        <p className="subtle">
          A condition triggers a review event when a fresh numeric feature
          crosses your threshold. Missing or stale facts remain unknown.
        </p>
        <form
          className="setup-form"
          onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            run("Save thesis condition", () =>
              api(
                "securities/" + encodeURIComponent(symbol) + "/thesis-rules",
                {
                  rules: [
                    ...rules,
                    {
                      label: form.get("label"),
                      feature: form.get("feature"),
                      operator: form.get("operator"),
                      threshold: Number(form.get("threshold")),
                    },
                  ],
                },
              ),
            );
          }}
        >
          <label>
            Condition label
            <input name="label" required />
          </label>
          <label>
            Feature name
            <input
              name="feature"
              placeholder="debt_equity"
              pattern="[a-z][a-z0-9_]*"
              required
            />
          </label>
          <label>
            Trigger when
            <select name="operator">
              <option value="gt">Above</option>
              <option value="lt">Below</option>
              <option value="gte">At or above</option>
              <option value="lte">At or below</option>
            </select>
          </label>
          <label>
            Threshold
            <input name="threshold" type="number" step="any" required />
          </label>
          <button
            className="button primary"
            disabled={busy || rules.length >= 20}
          >
            Add monitoring condition
          </button>
        </form>
        {!!rules.length && (
          <button
            className="button"
            disabled={busy}
            onClick={() =>
              run("Clear thesis conditions", () =>
                api(
                  "securities/" + encodeURIComponent(symbol) + "/thesis-rules",
                  { rules: [] },
                ),
              )
            }
          >
            Clear conditions
          </button>
        )}
      </div>
    </section>
  );
}

export function EvidenceImportPanel({ busy, run, api }: Props) {
  return (
    <section className="card">
      <div className="section-heading">
        <div>
          <h2>Record source evidence</h2>
          <p>Enter a claim you have checked against its original source.</p>
        </div>
      </div>
      <form
        className="padded setup-form"
        onSubmit={(event) => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          run("Record evidence", () => {
            const ts = new Date(String(form.get("published"))).toISOString();
            return api("import", {
              rows: [
                {
                  kind: "evidence",
                  key: String(form.get("symbol")).trim().toUpperCase(),
                  source: form.get("source"),
                  event_time: ts,
                  published_time: ts,
                  effective_time: ts,
                  data: {
                    claim: form.get("claim"),
                    excerpt: form.get("excerpt"),
                    reliability: Number(form.get("reliability")),
                  },
                },
              ],
            });
          });
        }}
      >
        <label>
          Evidence security symbol
          <input name="symbol" required />
        </label>
        <label>
          Verified claim
          <input name="claim" required />
        </label>
        <label>
          Exact supporting excerpt
          <textarea name="excerpt" required rows={3} />
        </label>
        <label>
          Evidence source URL or reference
          <input name="source" required />
        </label>
        <label>
          Evidence publication time
          <input name="published" type="datetime-local" required />
        </label>
        <label>
          Source reliability (0–1)
          <input
            name="reliability"
            type="number"
            min="0"
            max="1"
            step="0.01"
            required
          />
        </label>
        <button className="button primary" disabled={busy}>
          Save source evidence
        </button>
      </form>
    </section>
  );
}

export function EvaluationPanel({ busy, run, api }: Props) {
  const [comparison, setComparison] = useState<any>(null);
  const [evaluation, setEvaluation] = useState<any>(null);
  const pct = (n: number | null | undefined) =>
    n == null ? "—" : (n * 100).toFixed(2) + "%";
  return (
    <section className="card">
      <div className="section-heading">
        <div>
          <h2>Shadows & confidence evaluation</h2>
          <p>
            Compare seven strategies. Missing historical inputs stay
            unavailable.
          </p>
        </div>
      </div>
      <div className="padded">
        <form
          className="setup-form"
          onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            run("Compare shadows", async () => {
              const response = await api("shadows", {
                start: new Date(String(form.get("start"))).toISOString(),
                end: new Date(String(form.get("end"))).toISOString(),
                initial: Number(form.get("initial")),
              });
              setComparison(response.data);
            });
          }}
        >
          <label>
            Shadow start date
            <input type="date" name="start" required />
          </label>
          <label>
            Shadow end date
            <input type="date" name="end" required />
          </label>
          <label>
            Shadow initial capital
            <input
              type="number"
              min="1"
              name="initial"
              defaultValue="300000"
              required
            />
          </label>
          <button className="button" disabled={busy}>
            Compare seven shadows
          </button>
        </form>
        {comparison && (
          <>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Strategy</th>
                    <th>Total return</th>
                    <th>Drawdown</th>
                    <th>Window</th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(comparison.metrics).map(
                    ([name, metrics]: [string, any]) => (
                      <tr key={name}>
                        <td>{name}</td>
                        <td>{pct(metrics.total_return)}</td>
                        <td>{pct(metrics.max_drawdown)}</td>
                        <td>
                          {comparison.windows[name].start.slice(0, 10)} –{" "}
                          {comparison.windows[name].end.slice(0, 10)}
                        </td>
                      </tr>
                    ),
                  )}
                </tbody>
              </table>
            </div>
            {comparison.not_available.map((r: any) => (
              <p key={r.strategy}>
                {r.strategy}: {r.reason}
              </p>
            ))}
            <p className="subtle">{comparison.note}</p>
          </>
        )}
        <button
          className="button"
          disabled={busy}
          onClick={() =>
            run("Load evaluation", async () =>
              setEvaluation(await api("evaluation")),
            )
          }
        >
          Load confidence report
        </button>
        {evaluation && (
          <>
            {!evaluation.confidence.buckets.length && (
              <p>No matured, directional confidence observations yet.</p>
            )}
            {evaluation.confidence.buckets.map((row: any) => (
              <p key={row.bucket + row.horizon_days}>
                {row.bucket} · {row.horizon_days} days · {row.observations}{" "}
                observations · mean {pct(row.mean_return)} ·{" "}
                {row.status.replaceAll("_", " ")}
              </p>
            ))}
            {evaluation.confidence.warnings.map((warning: string) => (
              <p key={warning} className="warning-text">
                {warning}
              </p>
            ))}
            <p className="subtle">{evaluation.confidence.note}</p>
          </>
        )}
      </div>
    </section>
  );
}

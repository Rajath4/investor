"use client";
import {
  ReadinessPanel,
  EvidenceImportPanel,
  EvaluationPanel,
  DocumentPanel,
  SecurityImportPanel,
  ThesisRulesPanel,
} from "./setup-panels";
import { DetailDrawer } from "../components/inspect/DetailDrawer";
import { InspectableValue } from "../components/inspect/InspectableValue";
import { CommandPalette } from "../components/inspect/CommandPalette";
import {
  GrowwCsvImporter,
  GrowwTokenPanel,
  TaxCountdownPanel,
} from "../components/groww/GrowwTools";
import { SimulatorPanel } from "../components/simulator/SimulatorPanel";
import { SnapshotDiffPanel } from "../components/journal/SnapshotDiffPanel";
import type { TraceTarget } from "../lib/api";
import { useEffect, useState, useRef, type FormEvent } from "react";
import {
  Activity,
  ArrowDownLeft,
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Check,
  ChevronRight,
  CircleHelp,
  Clock,
  Database,
  FlaskConical,
  LayoutDashboard,
  MessageSquare,
  Plus,
  RefreshCw,
  Search,
  Settings,
  ShieldCheck,
  Sparkles,
  Wallet,
  X,
  TrendingUp,
  Upload,
  Triangle,
  PanelLeftClose,
} from "lucide-react";
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from "recharts";
import { Dashboard, Stored, money, percent, date } from "./types";
import { filterOpportunities } from "./opportunities";

const navigation = [
  { label: "Overview", icon: LayoutDashboard },
  { label: "Portfolio", icon: Wallet },
  { label: "Opportunities", icon: Search },
  { label: "Research", icon: BookOpen },
  { label: "Decision journal", icon: Clock },
  { label: "Simulator", icon: ShieldCheck },
  { label: "Backtesting", icon: FlaskConical },
  { label: "Research chat", icon: MessageSquare },
  { label: "Data & settings", icon: Settings },
];
async function api(path: string, body?: unknown) {
  const r = await fetch(
    `/api/${path}`,
    body === undefined
      ? undefined
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  const data = await r.json();
  if (!r.ok)
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : JSON.stringify(data.detail),
    );
  return data;
}
function Empty({
  title,
  body,
  action,
}: {
  title: string;
  body: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="empty">
      <div className="empty-icon">
        <Activity size={24} />
      </div>
      <h3>{title}</h3>
      <p>{body}</p>
      {action}
    </div>
  );
}
function Pill({
  children,
  muted = false,
}: {
  children: React.ReactNode;
  muted?: boolean;
}) {
  return (
    <span className={`pill ${muted ? "muted" : ""}`}>
      <span />
      {children}
    </span>
  );
}
function Evidence({ rows }: { rows: Stored[] }) {
  return (
    <div className="evidence-list">
      {rows.map((r) => (
        <article key={r.id} className="evidence">
          <span className="eyebrow">
            {r.key} · {date(r.event_time)}
          </span>
          <p>
            {r.data.claim ||
              r.data.excerpt ||
              r.data.why_owned ||
              r.data.text?.slice(0, 500) ||
              JSON.stringify(r.data)}
          </p>
          {/^https?:\/\//.test(r.source) ? (
            <a target="_blank" rel="noreferrer" href={r.source}>
              Original source ↗
            </a>
          ) : (
            <small>{r.source}</small>
          )}
          <small className="mono">{r.id}</small>
        </article>
      ))}
    </div>
  );
}

export default function Home() {
  const [tab, setTab] = useState("Overview"),
    [data, setData] = useState<Dashboard | null>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(""),
    [notice, setNotice] = useState("");
  const [modal, setModal] = useState(false),
    [symbol, setSymbol] = useState(""),
    [detail, setDetail] = useState<Record<string, any> | null>(null),
    [search, setSearch] = useState(""),
    [hunter, setHunter] = useState("All hunters");
  const [sector, setSector] = useState("All sectors"),
    [eligibleOnly, setEligibleOnly] = useState(false),
    [minLiquidity, setMinLiquidity] = useState(""),
    [minMarketCap, setMinMarketCap] = useState(""),
    [minEvidence, setMinEvidence] = useState(""),
    [maxUncertainty, setMaxUncertainty] = useState(""),
    [sort, setSort] = useState("signal");
  const transactionReference = useRef<string | null>(null);
  const securityRequest = useRef(0);
  useEffect(() => {
    if (modal) transactionReference.current = crypto.randomUUID();
  }, [modal]);
  const [importText, setImportText] = useState(""),
    [question, setQuestion] = useState(""),
    [messages, setMessages] = useState<
      { role: string; text: string; sources?: Stored[] }[]
    >([]),
    [backtests, setBacktests] = useState<Stored[]>([]);
  const [selectedDecision, setSelectedDecision] = useState<Stored | null>(null);
  const [detectedFills, setDetectedFills] = useState<any[]>([]);
  const [syncNote, setSyncNote] = useState("");
  const [inspectStack, setInspectStack] = useState<TraceTarget[]>([]);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const pushInspect = (t: TraceTarget) => setInspectStack((prev) => [...prev, t]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((v) => !v);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  async function refresh() {
    setData(await api("dashboard"));
  }
  useEffect(() => {
    refresh().catch((e) => setError(e.message));
    const timer = setInterval(() => refresh().catch(() => {}), 60000);
    return () => clearInterval(timer);
  }, []);
  async function run(name: string, action: () => Promise<any>) {
    setBusy(name);
    setError("");
    setNotice("");
    try {
      const result = await action();
      await refresh();
      setNotice(`${name} completed`);
      return result;
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy("");
    }
  }
  async function openSecurity(s: string) {
    setSymbol(s);
    setTab("Research");
    setDetail(null);
    const request = ++securityRequest.current;
    await run("Load research", async () => {
      const result = await api(`securities/${encodeURIComponent(s)}`);
      if (request === securityRequest.current) setDetail(result);
    });
  }
  async function submitTransaction(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    const type = String(f.get("type"));
    const payload = {
      reference:
        transactionReference.current ||
        (transactionReference.current = crypto.randomUUID()),
      type,
      timestamp: new Date(String(f.get("timestamp"))).toISOString(),
      amount: Number(f.get("amount") || 0),
      symbol: String(f.get("symbol") || "").toUpperCase(),
      quantity: Number(f.get("quantity") || 0),
      price: Number(f.get("price") || 0),
      fee: Number(f.get("fee") || 0),
      ratio: Number(f.get("ratio") || 1),
    };
    await run("Record transaction", async () => {
      await api("transactions", payload);
      setModal(false);
    });
  }
  async function ask(e: FormEvent) {
    e.preventDefault();
    const q = question.trim();
    if (!q) return;
    setMessages((m) => [...m, { role: "user", text: q }]);
    setQuestion("");
    await run("Research retrieval", async () => {
      const r = await api("chat", { question: q });
      setMessages((m) => [
        ...m,
        { role: "assistant", text: r.answer, sources: r.sources },
      ]);
    });
  }
  const p = data?.portfolio;
  const opportunities = filterOpportunities(data?.opportunities || [], {
    search,
    hunter,
    sector,
    eligibleOnly,
    minLiquidity,
    minMarketCap,
    minEvidence,
    maxUncertainty,
    sort,
  });
  const decision =
    tab === "Decision journal"
      ? selectedDecision || data?.decision
      : data?.decision;
  const allocation = decision?.data.allocation;
  const actionButton = (
    <button className="button primary" onClick={() => setModal(true)}>
      <Plus size={16} /> Record capital
    </button>
  );
  const held = (compact = false) => (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Security</th>
            <th>Quantity</th>
            <th>Market value</th>
            <th>Unrealized P&L</th>
            {!compact && <th>Cost basis</th>}
          </tr>
        </thead>
        <tbody>
          {p?.holdings.map((h) => (
            <tr
              key={h.symbol}
              onClick={() => openSecurity(h.symbol)}
              tabIndex={0}
              onKeyDown={(e) => e.key === "Enter" && openSecurity(h.symbol)}
            >
              <td>
                <span className="ticker-icon">{h.symbol.slice(0, 2)}</span>
                <b>{h.symbol}</b>
              </td>
              <td>{h.quantity}</td>
              <td>{money(h.market_value)}</td>
              <td
                className={
                  (h.unrealized_pnl || 0) >= 0 ? "positive" : "negative"
                }
              >
                {money(h.unrealized_pnl)}
              </td>
              {!compact && <td>{money(h.cost_basis)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
      {!p?.holdings.length && (
        <Empty
          title="Your portfolio starts here"
          body="Record your actual capital and holdings, then reconcile them with Groww."
          action={actionButton}
        />
      )}
    </div>
  );
  const opportunityTable = (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Company</th>
            <th>Signals</th>
            <th>60D return</th>
            <th>Evidence</th>
            <th>Data status</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {opportunities.map((c) => (
            <tr
              key={c.symbol}
              onClick={() => openSecurity(c.symbol)}
              tabIndex={0}
              onKeyDown={(e) => e.key === "Enter" && openSecurity(c.symbol)}
            >
              <td>
                <span className="ticker-icon">{c.symbol.slice(0, 2)}</span>
                <span className="company">
                  <b>{c.symbol}</b>
                  <small>{c.company_name}</small>
                </span>
              </td>
              <td>
                {c.hunters.length ? (
                  c.hunters.map((h) => (
                    <span className="tag" key={h.hunter}>
                      {h.hunter}
                    </span>
                  ))
                ) : (
                  <span className="subtle">No qualifying signal</span>
                )}
              </td>
              <td
                className={(c.features.return_60d || 0) > 0 ? "positive" : ""}
              >
                {percent(c.features.return_60d)}
              </td>
              <td>{c.evidence_count} sources</td>
              <td>
                <Pill muted={c.stale}>{c.stale ? "Stale" : "Current"}</Pill>
              </td>
              <td>
                <ChevronRight size={16} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {!opportunities.length && (
        <Empty
          title="Evidence before opportunity"
          body="Import market history and company evidence to discover candidates. No stocks are recommended without data."
          action={
            <button
              className="button"
              onClick={() => setTab("Data & settings")}
            >
              Connect your data <ArrowRight size={15} />
            </button>
          }
        />
      )}
    </div>
  );
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">
            <Triangle size={22} fill="currentColor" />
          </div>
          <span>
            maximum<span className="brand-light">delta</span>
            <small>CAPITAL INTELLIGENCE</small>
          </span>
        </div>
        <div className="workspace">
          <span className="avatar">RP</span>
          <div>
            Personal workspace<small>Indian markets · INR</small>
          </div>
          <ShieldCheck size={15} />
        </div>
        <div className="nav-label">WORKSPACE</div>
        <nav>
          {navigation.map(({ label, icon: Icon }) => (
            <button
              key={label}
              aria-label={label}
              className={tab === label ? "active" : ""}
              onClick={() => {
                setTab(label);
                if (label === "Backtesting")
                  api("backtests")
                    .then(setBacktests)
                    .catch((e) => setError(e.message));
              }}
            >
              <Icon size={18} />
              <span>{label}</span>
              {label === "Research chat" && <span className="new-tag">AI</span>}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="private-note">
            <ShieldCheck size={18} />
            <div>
              Local by design<small>Your capital. Your decisions.</small>
            </div>
          </div>
          <span className="online-dot" /> Local workspace{" "}
          <span className="version">v0.1</span>
        </div>
      </aside>
      <main>
        <header className="topbar">
          <div>
            <span className="subtle">Workspace</span>
            <ChevronRight size={13} />
            <span>{tab}</span>
          </div>
          <div>
            <button
              type="button"
              onClick={() => setPaletteOpen(true)}
              className="mr-3 inline-flex items-center gap-1.5 rounded-md border border-[#e4e8e1] bg-white px-2.5 py-1 text-[11px] text-[#58645d] hover:bg-[#f0f2e9]"
              aria-label="Quick jump search"
            >
              <Search size={12} /> Search…{" "}
              <kbd className="rounded bg-[#f0f2e9] px-1 text-[10px]">⌘K</kbd>
            </button>
            {data?.broker_token?.configured && (
              <button
                type="button"
                onClick={() => setTab("Data & settings")}
                className={`mr-2 rounded-full px-2 py-0.5 text-[10px] font-medium ${
                  data.broker_token.expired
                    ? "bg-amber-100 text-amber-800"
                    : "bg-[#e8f1eb] text-[#2d5a42]"
                }`}
              >
                {data.broker_token.expired
                  ? "Groww token expired"
                  : `Groww ${data.broker_token.remaining_minutes ?? "—"}m`}
              </button>
            )}
            <span className="local-badge">
              <span /> LOCAL
            </span>
            <span className="header-divider" />
            <span className="avatar small">RP</span>
          </div>
        </header>
        <div className="content">
          <div className="page-heading">
            <div>
              <div className="eyebrow">YOUR INVESTMENT COMMAND CENTER</div>
              <h1>
                {tab === "Overview" ? "A clearer view of your capital." : tab}
              </h1>
              <p>
                {tab === "Overview"
                  ? "Every rupee, every decision. Grounded in evidence."
                  : "Research with context. Decide with conviction."}
              </p>
            </div>
            <div className="heading-actions">
              <button
                className="button"
                disabled={!!busy}
                onClick={() =>
                  run("Sync everything", async () => {
                    const res = await api("sync", {});
                    setDetectedFills(res?.detected_fills || []);
                    setSyncNote(res?.data_entitlement_note || "");
                    return res;
                  })
                }
              >
                <RefreshCw
                  size={15}
                  className={busy === "Sync everything" ? "spin" : ""}
                />{" "}
                Sync everything
              </button>
              <button
                className="button primary"
                disabled={!!busy}
                onClick={() => run("Portfolio review", () => api("review", {}))}
              >
                <Sparkles size={15} /> Run review
              </button>
            </div>
          </div>
          {syncNote && (
            <div className="notice">{syncNote}</div>
          )}
          {detectedFills.length > 0 && (
            <div className="notice flex flex-wrap items-center justify-between gap-2">
              <span>
                Found <strong>{detectedFills.length}</strong> new completed Groww order(s) not in your local ledger.
              </span>
              <button
                type="button"
                className="button primary"
                disabled={!!busy}
                onClick={() =>
                  run("Record Groww fills", async () => {
                    await api("sync/apply-fills", { fills: detectedFills });
                    setDetectedFills([]);
                    await api("sync", {});
                  })
                }
              >
                Record these fills
              </button>
            </div>
          )}
          {error && (
            <div role="alert" className="notice error">
              {error}
              <button aria-label="Dismiss error" onClick={() => setError("")}>
                <X size={16} />
              </button>
            </div>
          )}
          {notice && (
            <div role="status" className="notice success">
              {notice}
              <button
                aria-label="Dismiss notification"
                onClick={() => setNotice("")}
              >
                <X size={16} />
              </button>
            </div>
          )}
          {busy && (
            <div className="busy-bar">
              <span className="spin">◌</span> {busy}…
            </div>
          )}
          {!data ? (
            <section className="card">
              <Empty
                title={
                  error ? "The API is not connected" : "Loading your workspace"
                }
                body={
                  error
                    ? "Start the local API and database using the README, then retry."
                    : "Reading your portfolio and research history."
                }
                action={
                  <button
                    className="button"
                    onClick={() => run("Reconnect", refresh)}
                  >
                    Retry connection
                  </button>
                }
              />
            </section>
          ) : (
            <>
              {tab === "Overview" && (
                <>
                  <div className="summary-grid">
                    <section className="capital-card">
                      <div className="card-label">
                        Total portfolio value <Wallet size={17} />
                      </div>
                      <div className="capital-value">
                        {p?.initialized ? (
                          <InspectableValue
                            target={{ entityType: "metric", id: "capital", label: "Capital" }}
                            onInspect={pushInspect}
                          >
                            {money(p.capital)}
                          </InspectableValue>
                        ) : (
                          "—"
                        )}
                      </div>
                      <div className="capital-note">
                        {p?.initialized ? (
                          <>
                            <span
                              className={
                                (p.investment_pnl || 0) >= 0
                                  ? "positive"
                                  : "negative"
                              }
                            >
                              {money(p.investment_pnl)}
                            </span>{" "}
                            investment P&L
                          </>
                        ) : (
                          <>Waiting for your opening balance</>
                        )}
                      </div>
                      <div className="capital-footer">
                        <span>Net contributions</span>
                        <b>
                          {p?.initialized
                            ? money(p.net_contributions)
                            : "Not recorded"}
                        </b>
                      </div>
                    </section>
                    {[
                      {
                        label: "Invested capital",
                        value: p?.initialized
                          ? money(
                              p.holdings.reduce(
                                (a, h) => a + (h.market_value || 0),
                                0,
                              ),
                            )
                          : "—",
                        icon: TrendingUp,
                        note: `${p?.holdings.length || 0} active holdings`,
                      },
                      {
                        label: "Available cash",
                        value: p?.initialized ? money(p.cash) : "—",
                        icon: Wallet,
                        note: "Cash is a valid allocation",
                      },
                      {
                        label: "Time-weighted return",
                        value: percent(data.performance.twrr),
                        icon: Activity,
                        note: "Flow-adjusted performance",
                      },
                    ].map((m) => (
                      <section className="metric-card" key={m.label}>
                        <div className="card-label">
                          {m.label}
                          <m.icon size={17} />
                        </div>
                        <div className="metric-value">{m.value}</div>
                        <div className="metric-note">{m.note}</div>
                        <div className="metric-footer">
                          {m.label === "Time-weighted return"
                            ? "Requires valuation history"
                            : "From your portfolio ledger"}
                        </div>
                      </section>
                    ))}
                  </div>
                  <div className="overview-grid">
                    <section className="card">
                      <div className="section-heading">
                        <div>
                          <h2>Portfolio overview</h2>
                          <p>Your capital, working together.</p>
                        </div>
                        <span className="tag">CURRENT ALLOCATION</span>
                      </div>
                      <div className="allocation-overview">
                        <div
                          className="donut"
                          style={{
                            background:
                              p?.initialized && p.capital
                                ? `conic-gradient(#588b78 0 ${((p.capital - p.cash) / p.capital) * 100}%,#dee5df 0)`
                                : "conic-gradient(#e4e9e5 0 100%)",
                          }}
                        >
                          <div>
                            <small>
                              {p?.initialized
                                ? "CURRENT CAPITAL"
                                : "READY WHEN YOU ARE"}
                            </small>
                            <strong>
                              {p?.initialized
                                ? money(p.capital)
                                : "Your portfolio"}
                            </strong>
                            <span>
                              {p?.initialized
                                ? `${p.holdings.length} holdings + cash`
                                : "No funds recorded"}
                            </span>
                          </div>
                        </div>
                        <div className="allocation-legend">
                          <div>
                            <span className="legend-dot green" />
                            <span>Equities & ETFs</span>
                            <b>
                              {p?.initialized
                                ? money((p.capital || 0) - p.cash)
                                : "—"}
                            </b>
                          </div>
                          <div>
                            <span className="legend-dot light" />
                            <span>Cash reserve</span>
                            <b>{p?.initialized ? money(p.cash) : "—"}</b>
                          </div>
                          <div className="allocation-info">
                            <ShieldCheck size={18} />
                            <p>
                              Recommendations are yours to review. Trades are
                              always executed manually.
                            </p>
                          </div>
                          <button
                            className="text-button"
                            onClick={() => setTab("Portfolio")}
                          >
                            View your portfolio <ArrowRight size={15} />
                          </button>
                        </div>
                      </div>
                    </section>
                    <section className="review-card">
                      <div className="review-top">
                        <span className="review-icon">
                          <Sparkles size={18} />
                        </span>
                        <Pill muted={!data.decision}>
                          Portfolio intelligence
                        </Pill>
                      </div>
                      <h2>
                        {data.decision?.data.status === "reviewed"
                          ? "Your latest review is ready."
                          : "Make your next move an informed one."}
                      </h2>
                      <p>
                        {data.decision?.data.allocation?.reason ||
                          "A good decision begins with a complete picture. Connect your holdings and market data to start your first review."}
                      </p>
                      <div className="review-meta">
                        <Clock size={14} /> Last review{" "}
                        <span>{date(data.freshness.review)}</span>
                      </div>
                      <button
                        className="button dark"
                        disabled={!!busy}
                        onClick={() =>
                          run("Portfolio review", () => api("review", {}))
                        }
                      >
                        Review portfolio <ArrowRight size={16} />
                      </button>
                    </section>
                  </div>
                  <section className="card">
                    <div className="section-heading">
                      <div>
                        <h2>
                          Current holdings{" "}
                          <span className="count">{p?.holdings.length}</span>
                        </h2>
                        <p>The businesses and assets behind your capital.</p>
                      </div>
                      <button
                        className="text-button"
                        onClick={() => setTab("Portfolio")}
                      >
                        View all <ArrowRight size={15} />
                      </button>
                    </div>
                    {held(true)}
                  </section>
                  <div className="bottom-grid">
                    <section className="card">
                      <div className="section-heading">
                        <h2>On your radar</h2>
                        <span className="tag">
                          {data.alerts.length} UPDATES
                        </span>
                      </div>
                      {data.alerts.slice(0, 3).map((a, i) => (
                        <div className="alert-row" key={i}>
                          <span className="alert-dot" />
                          <div>
                            <b>{a.title}</b>
                            <small>Data readiness · requires attention</small>
                          </div>
                          <ChevronRight size={16} />
                        </div>
                      ))}
                      {!data.alerts.length && (
                        <div className="quiet">
                          <Check size={18} /> No active data blockers.
                        </div>
                      )}
                    </section>
                    <section className="card">
                      <div className="section-heading">
                        <h2>Market context</h2>
                        <Activity size={17} />
                      </div>
                      <div className="market-context">
                        <span className="eyebrow">IMPORTED UNIVERSE</span>
                        <h3>{data.regime.label}</h3>
                        <p>
                          {data.regime.coverage
                            ? `${data.regime.coverage} securities with sufficient trend history`
                            : "Market conditions will appear once price history is connected."}
                        </p>
                        <div className="breadth-track">
                          <span
                            style={{
                              width: `${(data.regime.breadth || 0) * 100}%`,
                            }}
                          />
                        </div>
                        <div className="split-line">
                          <span>Above 60-day average</span>
                          <b>{percent(data.regime.breadth)}</b>
                        </div>
                      </div>
                    </section>
                  </div>
                </>
              )}
              {tab === "Portfolio" && (
                <>
                  <div className="inline-summary">
                    <span>
                      Current capital{" "}
                      <b>
                        {p?.initialized ? money(p.capital) : "Not recorded"}
                      </b>
                    </span>
                    <span>
                      Cash <b>{money(p?.cash)}</b>
                    </span>
                    {actionButton}
                  </div>
                  <section className="card">
                    <div className="section-heading">
                      <h2>Current holdings</h2>
                      <span className="subtle">FIFO cost basis</span>
                    </div>
                    {held()}
                  </section>
                  <section className="card">
                    <div className="section-heading">
                      <div>
                        <h2>Mandate & risk budget</h2>
                        <p>
                          Aggressive growth is allowed only inside these limits.
                        </p>
                      </div>
                      <Pill>{data.policy?.version || "aggressive-v1"}</Pill>
                    </div>
                    <div className="padded">
                      <div className="stats-inline">
                        <span>
                          Drawdown <b>{percent(data.risk_budget?.drawdown)}</b>
                        </span>
                        <span>
                          Budget <b>{percent(data.risk_budget?.budget)}</b>
                        </span>
                        <span>
                          Remaining{" "}
                          <b>{percent(data.risk_budget?.remaining)}</b>
                        </span>
                        <span>
                          Governor{" "}
                          <b>{data.risk_budget?.governor?.level || "—"}</b>
                        </span>
                      </div>
                      <p className="subtle">
                        {data.risk_budget?.governor?.reason ||
                          data.risk_budget?.note ||
                          "Drawdown history is still being built."}
                      </p>
                      <div className="stats-inline">
                        <span>
                          Equity range{" "}
                          <b>
                            {percent(data.policy?.equity_min)} –{" "}
                            {percent(data.policy?.equity_max)}
                          </b>
                        </span>
                        <span>
                          Max position <b>{percent(data.policy?.max_position)}</b>
                        </span>
                        <span>
                          Target volatility{" "}
                          <b>{percent(data.policy?.target_volatility)}</b>
                        </span>
                        <span>
                          Realized tax estimate{" "}
                          <b>{money(data.tax_summary?.realized?.estimated_tax)}</b>
                        </span>
                      </div>
                      <p className="subtle">
                        {data.tax_summary?.assumptions?.note ||
                          "Tax figures are estimates, not filing advice."}
                      </p>
                    </div>
                  </section>
                  <section className="card">
                    <div className="section-heading">
                      <h2>Target portfolio & recommended actions</h2>
                      <Pill muted>
                        {allocation?.status || "Awaiting review"}
                      </Pill>
                    </div>
                    {allocation ? (
                      <div className="padded">
                        <p>{allocation.reason}</p>
                        <p className="subtle" data-testid="displayed-plan">
                          Plan: {data.decision?.id} ·{" "}
                          {date(data.decision?.event_time)}
                        </p>
                        <div className="table-wrap">
                          <table aria-label="Target allocation">
                            <thead>
                              <tr>
                                <th>Security</th>
                                <th>Target shares</th>
                                <th>Target value</th>
                                <th>Weight</th>
                              </tr>
                            </thead>
                            <tbody>
                              {allocation.target.map(
                                (h: Record<string, any>) => (
                                  <tr key={h.symbol}>
                                    <td>{h.symbol}</td>
                                    <td>{h.quantity}</td>
                                    <td>{money(h.value)}</td>
                                    <td>
                                      {percent(
                                        p?.capital ? h.value / p.capital : null,
                                      )}
                                    </td>
                                  </tr>
                                ),
                              )}
                              <tr>
                                <td>Cash</td>
                                <td>—</td>
                                <td>{money(allocation.cash)}</td>
                                <td>
                                  {percent(
                                    p?.capital
                                      ? allocation.cash / p.capital
                                      : null,
                                  )}
                                </td>
                              </tr>
                            </tbody>
                          </table>
                        </div>
                        {allocation.risk && (
                          <div className="padded">
                            <div className="stats-inline">
                              <span>
                                Risk kernel <b>{allocation.risk.status}</b>
                              </span>
                              <span>
                                Volatility{" "}
                                <b>{percent(allocation.risk.volatility)}</b>
                              </span>
                              <span>
                                Turnover{" "}
                                <b>{percent(allocation.risk.turnover)}</b>
                              </span>
                            </div>
                            {allocation.risk.violations?.map((v: string) => (
                              <p key={v} className="warning-text">
                                {v}
                              </p>
                            ))}
                            {allocation.risk.warnings?.map((v: string) => (
                              <p key={v} className="subtle">
                                {v}
                              </p>
                            ))}
                          </div>
                        )}
                        <div className="stats-inline">
                          <span>
                            Estimated costs{" "}
                            <b>{money(allocation.estimated_cost)}</b>
                          </span>
                          <span>
                            Estimated tax{" "}
                            <b>{money(allocation.estimated_tax)}</b>
                          </span>
                          <span>
                            Target cash <b>{money(allocation.cash)}</b>
                          </span>
                        </div>
                        {allocation.trades.map(
                          (t: Record<string, any>, i: number) => (
                            <div className="trade" key={i}>
                              <Pill>{t.side.toUpperCase()}</Pill>
                              <b>{t.symbol}</b>
                              <span>{t.quantity} shares</span>
                              <b>{money(t.notional)}</b>
                              <p>{t.reason}</p>
                              <details>
                                <summary>Thesis & sources</summary>
                                <p>
                                  Primary catalyst:{" "}
                                  {t.primary_catalyst || "Not established"}
                                </p>
                                <p>
                                  Primary risk:{" "}
                                  {t.primary_risk || "Not established"}
                                </p>
                                <p>
                                  Bull case:{" "}
                                  {t.bull_case
                                    ?.map((c: any) => c.claim)
                                    .join("; ") || "No completed bull research"}
                                </p>
                                <p>
                                  Bear case:{" "}
                                  {t.bear_case
                                    ?.map((c: any) => c.claim)
                                    .join("; ") || "No completed bear research"}
                                </p>
                                <p>
                                  Evidence IDs: {t.evidence_ids?.join(", ")}
                                </p>
                                <button
                                  className="text-button"
                                  onClick={() => openSecurity(t.symbol)}
                                >
                                  Inspect source evidence
                                </button>
                              </details>
                            </div>
                          ),
                        )}
                        {!allocation.trades.length && (
                          <p className="subtle">No trades proposed.</p>
                        )}
                        <div className="actions">
                          <button
                            className="button primary"
                            disabled={
                              !!busy ||
                              allocation.status === "blocked" ||
                              !!data.approvals.find(
                                (a) => a.key === data.decision?.id,
                              )
                            }
                            onClick={() =>
                              run("Approve plan", () =>
                                api(`decisions/${data.decision?.id}/response`, {
                                  action: "approve",
                                }),
                              )
                            }
                          >
                            Approve for manual execution
                          </button>
                          <button
                            className="button"
                            disabled={
                              !!busy ||
                              !!data.approvals.find(
                                (a) => a.key === data.decision?.id,
                              )
                            }
                            onClick={() =>
                              run("Reject plan", () =>
                                api(`decisions/${data.decision?.id}/response`, {
                                  action: "reject",
                                }),
                              )
                            }
                          >
                            Reject plan
                          </button>
                        </div>
                      </div>
                    ) : (
                      <Empty
                        title="No target allocation yet"
                        body="A review will compare current holdings, new opportunities and cash after switching costs."
                      />
                    )}
                  </section>
                </>
              )}
              {tab === "Portfolio" && (
                <section className="card">
                  <div className="section-heading">
                    <div>
                      <h2>Performance after external cash flows</h2>
                      <p>{data.performance.note}</p>
                    </div>
                  </div>
                  <div className="stats-inline padded">
                    <span>
                      TWRR <b>{percent(data.performance.twrr)}</b>
                    </span>
                    <span>
                      XIRR <b>{percent(data.performance.xirr)}</b>
                    </span>
                    <span>
                      Annualized growth <b>{percent(data.performance.cagr)}</b>
                    </span>
                    <span>
                      Maximum drawdown{" "}
                      <b>{percent(data.performance.max_drawdown)}</b>
                    </span>
                  </div>
                  {data.performance.curve?.length > 1 && (
                    <div className="chart">
                      <ResponsiveContainer width="100%" height={240}>
                        <AreaChart data={data.performance.curve}>
                          <XAxis dataKey="date" hide />
                          <YAxis
                            domain={["auto", "auto"]}
                            tick={{ fontSize: 11 }}
                          />
                          <Tooltip />
                          <Area
                            dataKey="growth_index"
                            name="Flow-adjusted growth index"
                            stroke="#438267"
                            fill="#e1ece5"
                            connectNulls={false}
                          />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </section>
              )}
              {tab === "Portfolio" && (
                <section className="card">
                  <div className="section-heading">
                    <div>
                      <h2>Total-return benchmarks</h2>
                      <p>
                        Portfolio and index returns over matching valuation
                        dates.
                      </p>
                    </div>
                  </div>
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>Benchmark</th>
                          <th>Portfolio</th>
                          <th>Index TRI</th>
                          <th>Relative return</th>
                          <th>Coverage</th>
                        </tr>
                      </thead>
                      <tbody>
                        {data.performance.benchmarks?.map(
                          (b: Record<string, any>) => (
                            <tr key={b.symbol}>
                              <td>{b.symbol}</td>
                              <td>{percent(b.portfolio_return)}</td>
                              <td>{percent(b.benchmark_return)}</td>
                              <td>{percent(b.relative_return)}</td>
                              <td>
                                {b.status === "available"
                                  ? `${date(b.start)} – ${date(b.end)}`
                                  : b.reason}
                              </td>
                            </tr>
                          ),
                        )}
                      </tbody>
                    </table>
                  </div>
                </section>
              )}
              {tab === "Portfolio" && (
                <div className="mt-4 space-y-4">
                  <TaxCountdownPanel
                    taxSummary={data.tax_summary}
                    onInspect={pushInspect}
                  />
                  <GrowwCsvImporter onImported={() => refresh().catch(() => {})} />
                </div>
              )}
              {tab === "Simulator" && <SimulatorPanel />}
              {tab === "Opportunities" && (
                <section className="card">
                  <div className="section-heading">
                    <div>
                      <h2>Opportunity explorer</h2>
                      <p>Independent signals. One evidence-driven funnel.</p>
                    </div>
                    <span className="tag">12 HUNTERS</span>
                  </div>
                  <div className="filters">
                    <label className="search-field">
                      <Search size={17} />
                      <input
                        aria-label="Search opportunities"
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                        placeholder="Search symbol or company"
                      />
                    </label>
                    <select
                      aria-label="Filter by hunter"
                      value={hunter}
                      onChange={(e) => setHunter(e.target.value)}
                    >
                      {[
                        "All hunters",
                        ...Array.from(
                          new Set(
                            data.opportunities.flatMap((c) =>
                              c.hunters.map((h) => h.hunter),
                            ),
                          ),
                        ),
                      ].map((h) => (
                        <option key={h}>{h}</option>
                      ))}
                    </select>
                  </div>
                  <div className="filters advanced-filters">
                    <label>
                      Sector
                      <select
                        aria-label="Filter by sector"
                        value={sector}
                        onChange={(e) => setSector(e.target.value)}
                      >
                        {[
                          "All sectors",
                          ...Array.from(
                            new Set(data.opportunities.map((c) => c.sector)),
                          ),
                        ].map((s) => (
                          <option key={s}>{s}</option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Minimum daily turnover (₹)
                      <input
                        type="number"
                        min="0"
                        value={minLiquidity}
                        onChange={(e) => setMinLiquidity(e.target.value)}
                      />
                    </label>
                    <label>
                      Minimum market cap (₹)
                      <input
                        type="number"
                        min="0"
                        value={minMarketCap}
                        onChange={(e) => setMinMarketCap(e.target.value)}
                      />
                    </label>
                    <label>
                      Minimum evidence sources
                      <input
                        type="number"
                        min="0"
                        value={minEvidence}
                        onChange={(e) => setMinEvidence(e.target.value)}
                      />
                    </label>
                    <label>
                      Maximum uncertainty (%)
                      <input
                        type="number"
                        min="0"
                        value={maxUncertainty}
                        onChange={(e) => setMaxUncertainty(e.target.value)}
                      />
                    </label>
                    <label>
                      Rank by
                      <select
                        aria-label="Rank opportunities"
                        value={sort}
                        onChange={(e) => setSort(e.target.value)}
                      >
                        {[
                          ["signal", "Discovery signal"],
                          ["momentum", "Momentum"],
                          ["growth", "Revenue growth"],
                          ["quality", "ROE"],
                          ["valuation", "P/E (lowest first)"],
                          ["evidence", "Evidence sources"],
                          ["expected_return", "Historical mean return"],
                          ["uncertainty", "Uncertainty (lowest first)"],
                        ].map(([v, label]) => (
                          <option key={v} value={v}>
                            {label}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="checkbox-label">
                      <input
                        type="checkbox"
                        checked={eligibleOnly}
                        onChange={(e) => setEligibleOnly(e.target.checked)}
                      />{" "}
                      Eligible data only
                    </label>
                  </div>
                  {opportunityTable}
                </section>
              )}
              {tab === "Research" && (
                <>
                  <form
                    className="filters card"
                    onSubmit={(e) => {
                      e.preventDefault();
                      openSecurity(symbol);
                    }}
                  >
                    <label className="search-field">
                      <Search size={17} />
                      <input
                        aria-label="Research symbol"
                        value={symbol}
                        onChange={(e) =>
                          setSymbol(e.target.value.toUpperCase())
                        }
                        placeholder="Enter an imported symbol"
                      />
                    </label>
                    <button
                      className="button primary"
                      disabled={!symbol || !!busy}
                    >
                      Open research
                    </button>
                  </form>
                  {detail?.instrument ? (
                    <>
                      <section className="card">
                        <div className="section-heading">
                          <div>
                            <span className="eyebrow">
                              {detail.instrument.data.exchange} · {symbol}
                            </span>
                            <h2>{detail.instrument.data.company_name}</h2>
                          </div>
                          <button
                            className="button primary"
                            disabled={!!busy}
                            onClick={() =>
                              run("Research candidate", async () => {
                                await api(`research/${symbol}`, {});
                                setDetail(await api(`securities/${symbol}`));
                              })
                            }
                          >
                            <Sparkles size={15} /> Research candidate
                          </button>
                        </div>
                        <div className="chart">
                          {detail.prices.length > 1 ? (
                            <ResponsiveContainer width="100%" height={250}>
                              <AreaChart
                                data={detail.prices.map((p: Stored) => ({
                                  date: p.event_time.slice(0, 10),
                                  price: p.data.close,
                                }))}
                              >
                                <defs>
                                  <linearGradient
                                    id="priceFill"
                                    x1="0"
                                    y1="0"
                                    x2="0"
                                    y2="1"
                                  >
                                    <stop
                                      stopColor="#578570"
                                      stopOpacity={0.3}
                                    />
                                    <stop
                                      offset="1"
                                      stopColor="#578570"
                                      stopOpacity={0}
                                    />
                                  </linearGradient>
                                </defs>
                                <CartesianGrid
                                  vertical={false}
                                  stroke="#e9ede9"
                                />
                                <XAxis
                                  dataKey="date"
                                  tick={{ fontSize: 11 }}
                                  minTickGap={60}
                                />
                                <YAxis
                                  domain={["auto", "auto"]}
                                  tick={{ fontSize: 11 }}
                                />
                                <Tooltip />
                                <Area
                                  dataKey="price"
                                  stroke="#438267"
                                  fill="url(#priceFill)"
                                  strokeWidth={2}
                                />
                              </AreaChart>
                            </ResponsiveContainer>
                          ) : (
                            <Empty
                              title="No price history"
                              body="Import daily bars to view the price chart."
                            />
                          )}
                        </div>
                      </section>
                      <div className="bottom-grid">
                        <section className="card">
                          <div className="section-heading">
                            <h2>Signals & scenarios</h2>
                          </div>
                          <div className="padded">
                            <div className="signal-grid">
                              {Object.entries(detail.features)
                                .filter(([k, v]) => typeof v === "number")
                                .map(([k, v]) => (
                                  <div key={k}>
                                    <small>{k.replaceAll("_", " ")}</small>
                                    <b>
                                      {typeof v === "number"
                                        ? v.toFixed(3)
                                        : String(v)}
                                    </b>
                                  </div>
                                ))}
                            </div>
                            {data.opportunities
                              .find((c) => c.symbol === symbol)
                              ?.scenarios.map((s) => (
                                <div className="scenario" key={s.horizon_days}>
                                  <b>{s.horizon_days} sessions</b>
                                  <span>
                                    {s.status === "available"
                                      ? `Bear ${percent(s.bear)} · Base ${percent(s.base)} · Bull ${percent(s.bull)}`
                                      : `Insufficient history (${s.analogue_count} observations)`}
                                  </span>
                                </div>
                              ))}
                            <p className="subtle">
                              Historical ranges are uncalibrated and are not
                              forecast probabilities.
                            </p>
                          </div>
                        </section>
                        <section className="card">
                          <div className="section-heading">
                            <h2>Evidence & original sources</h2>
                          </div>
                          <div className="padded">
                            {detail.evidence.length ? (
                              <Evidence rows={detail.evidence} />
                            ) : (
                              <Empty
                                title="No verified evidence"
                                body="Import sourced claims and company documents before requesting AI research."
                              />
                            )}
                          </div>
                        </section>
                      </div>
                      <ThesisRulesPanel
                        key={symbol + JSON.stringify(detail.thesis_rule)}
                        symbol={symbol}
                        rules={detail.thesis_rule?.at(-1)?.data.rules || []}
                        busy={!!busy}
                        api={api}
                        run={async (name, action) =>
                          run(name, async () => {
                            const result = await action();
                            setDetail(
                              await api(
                                "securities/" + encodeURIComponent(symbol),
                              ),
                            );
                            return result;
                          })
                        }
                      />
                      <section className="card">
                        <div className="section-heading">
                          <h2>Research & living thesis</h2>
                        </div>
                        <div className="padded">
                          {detail.research.length ? (
                            detail.research.slice(-1).map((r: Stored) => (
                              <div key={r.id}>
                                <Pill muted={r.data.status !== "complete"}>
                                  {r.data.status}
                                </Pill>
                                {r.data.unknowns?.map((s: string) => (
                                  <p key={s}>{s}</p>
                                ))}
                                {r.data.analyses?.map(
                                  (a: Record<string, any>) => (
                                    <details key={a.agent}>
                                      <summary>
                                        {a.agent} · {a.status}
                                      </summary>
                                      {a.result ? (
                                        <>
                                          <ul>
                                            {a.result.claims.map(
                                              (
                                                c: Record<string, any>,
                                                i: number,
                                              ) => (
                                                <li key={i}>
                                                  {c.claim}
                                                  <small>
                                                    Evidence:{" "}
                                                    {c.evidence_ids.join(", ")}
                                                  </small>
                                                </li>
                                              ),
                                            )}
                                          </ul>
                                          <p>
                                            Risks: {a.result.risks.join("; ")}
                                          </p>
                                          <p>
                                            Thesis breakers:{" "}
                                            {a.result.thesis_breakers.join(
                                              "; ",
                                            )}
                                          </p>
                                        </>
                                      ) : (
                                        <p>
                                          Provider unavailable or budget
                                          constrained.
                                        </p>
                                      )}
                                    </details>
                                  ),
                                )}
                              </div>
                            ))
                          ) : (
                            <p className="subtle">
                              No research run for this security yet.
                            </p>
                          )}
                        </div>
                      </section>
                    </>
                  ) : (
                    <section className="card">
                      <Empty
                        title="Go beyond the ticker"
                        body="Select a security from Opportunities or enter its symbol to inspect signals, sources and the bull and bear cases."
                      />
                    </section>
                  )}
                </>
              )}
              {tab === "Decision journal" && (
                <>
                  <SnapshotDiffPanel decisions={data.decisions} />
                  <div className="journal-layout">
                  <section className="card">
                    <div className="section-heading">
                      <h2>Immutable decision history</h2>
                      {decision && (
                        <button
                          type="button"
                          onClick={() =>
                            pushInspect({
                              entityType: "decision",
                              id: decision.id,
                              label: `Decision ${decision.event_time.slice(0, 10)}`,
                            })
                          }
                          className="rounded-md border border-[#d9e0d7] bg-white px-2.5 py-1 text-[11px] font-medium text-[#24372e] hover:bg-[#f0f2e9]"
                        >
                          Inspect trail →
                        </button>
                      )}
                    </div>
                    {data.decisions.length ? (
                      data.decisions.map((d) => (
                        <button
                          className={`decision-list-item ${decision?.id === d.id ? "selected" : ""}`}
                          key={d.id}
                          data-decision-id={d.id}
                          onClick={() => setSelectedDecision(d)}
                        >
                          <span>
                            <b>Portfolio review</b>
                            <small>{date(d.event_time)}</small>
                          </span>
                          <Pill muted={d.data.status === "blocked"}>
                            {d.data.status}
                          </Pill>
                        </button>
                      ))
                    ) : (
                      <Empty
                        title="A record of your reasoning"
                        body="Every review is preserved with the information available at the time."
                      />
                    )}
                  </section>
                  <section className="card">
                    <div className="section-heading">
                      <h2>Decision detail</h2>
                      <ShieldCheck size={17} />
                    </div>
                    <div className="padded">
                      {decision ? (
                        <>
                          <span className="eyebrow">
                            {date(decision.event_time)}
                          </span>
                          <h3>
                            {decision.data.allocation?.reason ||
                              "Review blocked by missing or stale data"}
                          </h3>
                          {decision.data.blockers?.map((b: string) => (
                            <p key={b} className="warning-text">
                              {b}
                            </p>
                          ))}
                          <p>
                            Information cutoff:{" "}
                            {date(decision.data.information_cutoff)}
                          </p>
                          <p>
                            {decision.data.candidates_considered.length}{" "}
                            candidates considered
                          </p>
                          <p>
                            Response:{" "}
                            {data.approvals.find((a) => a.key === decision.id)
                              ?.data.action || "Not reviewed by user"}
                          </p>
                          <details>
                            <summary>
                              Full decision & reproducibility record
                            </summary>
                            <pre>{JSON.stringify(decision, null, 2)}</pre>
                          </details>
                        </>
                      ) : (
                        <p className="subtle">
                          Select a decision to inspect its evidence and
                          allocation.
                        </p>
                      )}
                    </div>
                  </section>
                </div>
                </>
              )}
              {tab === "Backtesting" && (
                <>
                  <section className="card">
                    <div className="section-heading">
                      <div>
                        <h2>Test the evidence</h2>
                        <p>
                          Walk forward. Trade at the next open. Account for
                          friction.
                        </p>
                      </div>
                      <FlaskConical size={20} />
                    </div>
                    <form
                      className="backtest-form"
                      onSubmit={async (e) => {
                        e.preventDefault();
                        const f = new FormData(e.currentTarget);
                        await run("Run backtest", async () => {
                          await api("backtests", {
                            start: new Date(
                              String(f.get("start")),
                            ).toISOString(),
                            end: new Date(String(f.get("end"))).toISOString(),
                            initial: Number(f.get("initial")),
                            strategy: f.get("strategy"),
                          });
                          setBacktests(await api("backtests"));
                        });
                      }}
                    >
                      <label>
                        Start date
                        <input
                          name="start"
                          type="date"
                          required
                          defaultValue="2020-01-01"
                        />
                      </label>
                      <label>
                        End date
                        <input
                          name="end"
                          type="date"
                          required
                          defaultValue={new Date().toISOString().slice(0, 10)}
                        />
                      </label>
                      <label>
                        Initial capital
                        <input
                          name="initial"
                          type="number"
                          min="1"
                          defaultValue="300000"
                          required
                        />
                      </label>
                      <label>
                        Baseline
                        <select name="strategy">
                          <option value="momentum">Momentum</option>
                          <option value="quant_only">
                            Quant-only allocator
                          </option>
                          <option value="maximum_delta">
                            Maximum Delta (historical research required)
                          </option>
                          <option value="fundamental">Fundamental-only</option>
                          <option value="previous_portfolio">
                            Previous portfolio without switching
                          </option>
                          {[
                            "Momentum",
                            "Earnings acceleration",
                            "Growth",
                            "Quality",
                            "Value",
                            "Turnaround",
                            "Catalyst",
                            "Breakout",
                            "Long-term compounder",
                            "Asymmetric",
                            "Sector rotation",
                            "ETF opportunity",
                          ].map((name) => (
                            <option key={name} value={"hunter:" + name}>
                              {name} Hunter
                            </option>
                          ))}
                          <option value="equal_weight">
                            Equal-weight candidates
                          </option>
                          <option value="cash">Cash</option>
                        </select>
                      </label>
                      <button className="button primary" disabled={!!busy}>
                        Run backtest
                      </button>
                    </form>
                  </section>
                  <EvaluationPanel busy={!!busy} run={run} api={api} />
                  {backtests.map((b) => (
                    <section className="card" key={b.id}>
                      <div className="section-heading">
                        <h2>
                          {b.data.strategy} · {date(b.event_time)}
                        </h2>
                        <Pill muted>Historical simulation</Pill>
                      </div>
                      <div className="stats-inline padded">
                        <span>
                          Total return{" "}
                          <b>{percent(b.data.metrics.total_return)}</b>
                        </span>
                        <span>
                          Max drawdown{" "}
                          <b>{percent(b.data.metrics.max_drawdown)}</b>
                        </span>
                        <span>
                          Cost drag{" "}
                          <b>{percent(b.data.metrics.transaction_cost_drag)}</b>
                        </span>
                      </div>
                      <div className="chart">
                        <ResponsiveContainer width="100%" height={250}>
                          <AreaChart data={b.data.curve}>
                            <XAxis dataKey="date" hide />
                            <YAxis
                              tick={{ fontSize: 11 }}
                              domain={["auto", "auto"]}
                            />
                            <Tooltip />
                            <Area
                              dataKey="value"
                              stroke="#438267"
                              fill="#e1ece5"
                            />
                          </AreaChart>
                        </ResponsiveContainer>
                      </div>
                      <div className="padded">
                        <p className="subtle">{b.data.limitations.join(" ")}</p>
                      </div>
                    </section>
                  ))}
                  {!backtests.length && (
                    <section className="card">
                      <Empty
                        title="No shortcuts through history"
                        body="Import historical data with publication times and corporate actions before testing. Results include transaction costs and conservative equity-sale tax reserves; taxpayer-specific adjustments are excluded."
                      />
                    </section>
                  )}
                </>
              )}
              {tab === "Research chat" && (
                <section className="card chat-card">
                  <div className="section-heading">
                    <div>
                      <h2>Your research companion</h2>
                      <p>
                        Answers grounded in your local portfolio and stored
                        evidence.
                      </p>
                    </div>
                    <Pill muted>Retrieval mode</Pill>
                  </div>
                  <div className="messages">
                    {!messages.length && (
                      <Empty
                        title="Start with a better question."
                        body="Ask why you are holding cash, what changed in the latest review, or request evidence for a specific symbol."
                        action={
                          <div className="chat-suggestions">
                            {[
                              "Why are we holding cash?",
                              "What changed since the last review?",
                            ].map((q) => (
                              <button
                                className="button"
                                key={q}
                                onClick={() => setQuestion(q)}
                              >
                                {q}
                              </button>
                            ))}
                          </div>
                        }
                      />
                    )}{" "}
                    {messages.map((m, i) => (
                      <div className={`message ${m.role}`} key={i}>
                        <small>
                          {m.role === "user" ? "YOU" : "MAXIMUM DELTA"}
                        </small>
                        <p>{m.text}</p>
                        {!!m.sources?.length && (
                          <details>
                            <summary>{m.sources.length} local sources</summary>
                            <Evidence rows={m.sources} />
                          </details>
                        )}
                      </div>
                    ))}
                  </div>
                  <form className="chat-input" onSubmit={ask}>
                    <input
                      aria-label="Research question"
                      value={question}
                      onChange={(e) => setQuestion(e.target.value)}
                      placeholder="Ask about your portfolio, a company, or a decision…"
                    />
                    <button
                      aria-label="Send question"
                      className="button primary"
                      disabled={!!busy || !question.trim()}
                    >
                      <ArrowUpRight size={20} />
                    </button>
                  </form>
                </section>
              )}
              {tab === "Data & settings" && (
                <>
                  <div className="mb-4">
                    <GrowwTokenPanel
                      tokenInfo={data.broker_token}
                      onUpdated={() => refresh().catch(() => {})}
                    />
                  </div>
                  <div className="bottom-grid">
                    <section className="card">
                      <div className="section-heading">
                        <h2>Connections & local health</h2>
                        <Database size={18} />
                      </div>
                      <div className="padded">
                        {[
                          ["Database", data.health.database],
                          ["Groww", data.health.broker],
                          [
                            "AI providers",
                            data.health.ai_providers.join(", ") ||
                              "Not configured",
                          ],
                          [
                            "Scheduled reviews",
                            data.health.scheduler_enabled
                              ? data.health.review_frequency
                              : "Disabled",
                          ],
                          ["Next review", date(data.health.next_review)],
                          [
                            "Monthly AI budget reserved",
                            `$${data.research_cost.toFixed(4)}`,
                          ],
                        ].map(([k, v]) => (
                          <div className="setting-row" key={k}>
                            <span>{k}</span>
                            <b>{v}</b>
                          </div>
                        ))}
                        <p className="subtle">
                          Configure credentials, review frequency, data
                          freshness and model pricing in your local .env file.
                          Secrets never enter the browser.
                        </p>
                        <div className="actions">
                          <button
                            className="button"
                            onClick={() => setModal(true)}
                          >
                            <Plus size={16} /> Record actual transaction
                          </button>
                          <button
                            className="button"
                            disabled={!!busy}
                            onClick={() =>
                              run("Refresh market data", () =>
                                api("market-refresh", {}),
                              )
                            }
                          >
                            <RefreshCw size={15} /> Refresh market data
                          </button>
                          <button
                            className="button"
                            disabled={!!busy}
                            onClick={() =>
                              run("Refresh source feeds", () =>
                                api("feeds-refresh", {}),
                              )
                            }
                          >
                            Refresh source feeds
                          </button>
                        </div>
                      </div>
                    </section>
                    <section className="card">
                      <div className="section-heading">
                        <h2>Data freshness</h2>
                        <Clock size={18} />
                      </div>
                      <div className="padded">
                        {Object.entries(data.freshness).map(([k, v]) => (
                          <div className="setting-row" key={k}>
                            <span>{k[0].toUpperCase() + k.slice(1)}</span>
                            <b className={!v ? "warning-text" : ""}>
                              {date(v)}
                            </b>
                          </div>
                        ))}
                        <p className="subtle">
                          Stale or missing data blocks new allocations. Imports
                          retain source, event time, publication time and
                          ingestion time.
                        </p>
                      </div>
                    </section>
                  </div>
                  <ReadinessPanel readiness={data.health.readiness} />
                  <SecurityImportPanel busy={!!busy} run={run} api={api} />
                  <DocumentPanel busy={!!busy} run={run} api={api} />
                  <EvidenceImportPanel busy={!!busy} run={run} api={api} />
                  <section className="card">
                    <div className="section-heading">
                      <div>
                        <h2>Import sourced data</h2>
                        <p>
                          Security master, prices, fundamentals, documents,
                          evidence and events.
                        </p>
                      </div>
                      <Upload size={18} />
                    </div>
                    <form
                      className="padded"
                      onSubmit={(e) => {
                        e.preventDefault();
                        run("Import data", async () => {
                          const parsed = JSON.parse(importText);
                          await api(
                            "import",
                            Array.isArray(parsed) ? { rows: parsed } : parsed,
                          );
                          setImportText("");
                        });
                      }}
                    >
                      <label className="file-label">
                        Load a JSON file
                        <input
                          type="file"
                          accept=".json,application/json"
                          onChange={async (e) => {
                            const f = e.target.files?.[0];
                            if (f) setImportText(await f.text());
                          }}
                        />
                      </label>
                      <textarea
                        aria-label="Import JSON"
                        rows={10}
                        value={importText}
                        onChange={(e) => setImportText(e.target.value)}
                        placeholder={
                          '{"rows": [ /* sourced records — see docs/data-sources.md */ ]}'
                        }
                        required
                      />
                      <div className="actions">
                        <button
                          className="button primary"
                          disabled={!!busy || !importText}
                        >
                          Validate & import
                        </button>
                        <a
                          className="text-button"
                          href="http://localhost:8000/docs"
                          target="_blank"
                          rel="noreferrer"
                        >
                          API reference ↗
                        </a>
                      </div>
                    </form>
                  </section>
                  <section className="card">
                    <div className="section-heading">
                      <h2>Recent operations</h2>
                    </div>
                    <div className="padded">
                      {data.health.runs.length ? (
                        data.health.runs.map((r: Stored) => (
                          <div className="setting-row" key={r.id}>
                            <span>
                              {r.key} · {date(r.event_time)}
                            </span>
                            <b>{r.data.status || "Recorded"}</b>
                          </div>
                        ))
                      ) : (
                        <p className="subtle">
                          Operations will appear here as reviews and monitoring
                          jobs run.
                        </p>
                      )}
                    </div>
                  </section>
                </>
              )}
              <footer>
                <span>
                  <ShieldCheck size={13} /> Evidence first. Human decisions.
                  Local by design.
                </span>
                <span>Market data: {date(data.freshness.market)}</span>
              </footer>
            </>
          )}
        </div>
      </main>
      {modal && (
        <div className="modal-backdrop" onClick={() => setModal(false)}>
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="transaction-title"
            className="modal"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="section-heading">
              <div>
                <h2 id="transaction-title">Record an actual transaction</h2>
                <p>Only record funds and trades that already exist.</p>
              </div>
              <button
                aria-label="Close dialog"
                className="icon-button"
                onClick={() => setModal(false)}
              >
                <X size={20} />
              </button>
            </div>
            <form onSubmit={submitTransaction} className="padded form-grid">
              <label>
                Type
                <select name="type">
                  <option value="contribution">Capital contribution</option>
                  <option value="withdrawal">Withdrawal</option>
                  <option value="buy">Executed buy</option>
                  <option value="sell">Executed sell</option>
                  <option value="dividend">Dividend received</option>
                  <option value="fee">Fee paid</option>
                  <option value="tax">Tax paid</option>
                  <option value="split">Share split</option>
                </select>
              </label>
              <label>
                Date & time
                <input
                  name="timestamp"
                  type="datetime-local"
                  defaultValue={new Date(
                    Date.now() - new Date().getTimezoneOffset() * 60000,
                  )
                    .toISOString()
                    .slice(0, 16)}
                  required
                />
              </label>
              <label>
                Cash amount (₹)
                <input
                  name="amount"
                  type="number"
                  min="0"
                  step="0.01"
                  defaultValue={
                    p?.initialized
                      ? "0"
                      : String(data?.initial_capital || 300000)
                  }
                />
              </label>
              <label>
                Symbol (for trades)
                <input name="symbol" placeholder="Canonical instrument key" />
              </label>
              <label>
                Quantity
                <input
                  name="quantity"
                  type="number"
                  min="0"
                  step="any"
                  defaultValue="0"
                />
              </label>
              <label>
                Execution price (₹)
                <input
                  name="price"
                  type="number"
                  min="0"
                  step="0.01"
                  defaultValue="0"
                />
              </label>
              <label>
                Fees (₹)
                <input
                  name="fee"
                  type="number"
                  min="0"
                  step="0.01"
                  defaultValue="0"
                />
              </label>
              <label>
                Split ratio
                <input
                  name="ratio"
                  type="number"
                  min="0.0001"
                  step="any"
                  defaultValue="1"
                />
              </label>
              <p className="form-note">
                For buys and sells, cash movement is calculated from quantity ×
                price and fees. Cash amount applies to other cash transactions.
              </p>
              <button className="button primary full-width" disabled={!!busy}>
                Record transaction
              </button>
            </form>
          </section>
        </div>
      )}
      <DetailDrawer
        stack={inspectStack}
        onPop={() => setInspectStack((prev) => prev.slice(0, -1))}
        onPush={pushInspect}
        onClose={() => setInspectStack([])}
      />
      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onNavigateTab={(t) => setTab(t)}
      />
    </div>
  );
}

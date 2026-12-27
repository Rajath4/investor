export type Stored = {
  id: string;
  key: string;
  event_time: string;
  source: string;
  data: Record<string, any>;
};
export type Holding = {
  symbol: string;
  quantity: number;
  average_price: number;
  cost_basis: number;
  current_price: number | null;
  market_value: number | null;
  unrealized_pnl: number | null;
};
export type Candidate = {
  symbol: string;
  company_name: string;
  sector: string;
  market_cap?: number | null;
  stale: boolean;
  eligible: boolean;
  evidence_count: number;
  features: Record<string, any>;
  hunters: { hunter: string; score: number; reasons: string[] }[];
  scenarios: Record<string, any>[];
  data_timestamp: string;
};
export type Dashboard = {
  portfolio: {
    initialized: boolean;
    cash: number;
    capital: number | null;
    net_contributions: number;
    investment_pnl: number | null;
    holdings: Holding[];
    realized_pnl: number;
    dividends: number;
    fees: number;
  };
  opportunities: Candidate[];
  regime: { label: string; breadth: number | null; coverage: number };
  decision: Stored | null;
  decisions: Stored[];
  approvals: Stored[];
  alerts: { title: string; severity: string }[];
  freshness: Record<string, string | null>;
  research_cost: number;
  model_usage: Stored[];
  performance: Record<string, any>;
  policy?: Record<string, any>;
  risk_budget?: Record<string, any>;
  tax_summary?: Record<string, any>;
  broker_token?: {
    configured: boolean;
    expires_at: string | null;
    expired: boolean;
    remaining_minutes: number | null;
    storage?: string;
  };
  daily_brief?: {
    generated_at: string;
    headline: string;
    items: { severity: string; category: string; title: string; detail: string; link: string }[];
    governor_level: string;
  };
  override_shadow?: Record<string, any>;
  health: Record<string, any>;
  initial_capital: number;
};
export const money = (n: number | null | undefined) =>
  n == null
    ? "—"
    : new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: "INR",
        maximumFractionDigits: 0,
      }).format(n);
export const percent = (n: number | null | undefined) =>
  n == null ? "—" : `${(n * 100).toFixed(2)}%`;
export const date = (s: string | null | undefined) =>
  s
    ? new Date(s).toLocaleString("en-IN", {
        day: "numeric",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "Not available";

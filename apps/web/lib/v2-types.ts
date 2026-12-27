export type HoldVsSwitchComparison = {
  mode: "deploy_cash" | "switch_holding";
  incumbent_symbol: string;
  challenger_symbol: string;
  horizon_years: number;
  capital_evaluated_inr: number;
  sell_quantity: number;
  sell_price: number;
  immediate_tax_inr: number;
  sell_charges_inr: number;
  sell_charge_breakdown?: Record<string, any>;
  buy_charges_inr: number;
  buy_charge_breakdown?: Record<string, any>;
  total_friction_inr: number;
  friction_drag_pct: number;
  buy_quantity: number;
  buy_price: number;
  buy_notional_inr: number;
  residual_cash_inr: number;
  incumbent_3y_cagr: number;
  challenger_3y_cagr: number;
  terminal_hold_after_tax_inr: number;
  terminal_switch_after_tax_inr: number;
  hurdle_target_wealth_inr?: number;
  net_3y_advantage_inr: number;
  breakeven_cagr_required: number;
  hurdle_cagr_required: number;
  clears_hurdle: boolean;
  incumbent_broken?: boolean;
  ltcg_cliff: {
    near_cliff: boolean;
    days_to_ltcg?: number | null;
    unlock_date?: string | null;
    near_cliff_quantity?: number;
    tax_saved_if_wait?: number;
  };
  wealth_curve: { year: string; hold_inr: number; switch_inr: number }[];
};

export type ActionTicket = {
  id: string;
  action_type: "SWITCH" | "BUY" | "SELL" | "TRIM" | "WAIT_FOR_LTCG";
  priority: number;
  symbol: string;
  company_name?: string;
  instrument_type?: string;
  is_add_to_existing?: boolean;
  sell_symbol?: string;
  sell_company_name?: string;
  buy_symbol?: string;
  buy_company_name?: string;
  quantity?: number;
  price?: number;
  sell_quantity?: number;
  sell_price?: number;
  buy_quantity?: number;
  buy_price?: number;
  notional_inr: number;
  immediate_tax_inr: number;
  charges_inr: number;
  net_3y_advantage_inr: number;
  days_to_ltcg?: number;
  unlock_date?: string;
  tax_saved_inr?: number;
  conviction: number;
  headline: string;
  why_plain_english: string;
  comparison?: HoldVsSwitchComparison | null;
  user_response?: {
    status: "pending" | "executed" | "will_execute" | "skipped" | "verified_on_groww";
    reason_tag?: string;
    note?: string;
    updated_at?: string;
  };
};

export type RichHolding = {
  symbol: string;
  trading_symbol: string;
  company_name: string;
  sector: string;
  instrument_type: string;
  quantity: number;
  average_price: number;
  current_price: number;
  cost_basis: number;
  market_value: number;
  unrealized_pnl: number;
  unrealized_pnl_pct: number;
  weight: number;
  thesis_status: "strong" | "watch" | "broken";
  conviction: number;
  expected_3y_cagr: number;
  one_line_verdict: string;
  reverse_dcf?: {
    status: string;
    pe: number | null;
    implied_growth_5y: number | null;
    observed_growth: number | null;
    growth_edge: number | null;
    label: string;
    summary: string;
  };
  forensic?: {
    score: number;
    badge: string;
    ruin_risk: string;
    flags: string[];
  };
  primary_lens: string;
  action_verdict: string;
  action_reason: string;
  ltcg: {
    badge: string;
    ltcg_share: number;
    nearest_days_to_ltcg: number | null;
    tax_savings_if_wait_inr: number;
  };
  lots: {
    lot_id: string;
    quantity: number;
    price: number;
    date: string;
    days_held: number;
    term: string;
    days_to_ltcg: number;
    unrealized_gain: number;
  }[];
};

export type RadarCandidate = {
  symbol: string;
  trading_symbol: string;
  company_name: string;
  sector: string;
  segment: string;
  instrument_type: string;
  equity_tax_qualified: boolean;
  price: number;
  stale: boolean;
  features: Record<string, any>;
  evidence_count: number;
  reverse_dcf: {
    status: string;
    pe: number | null;
    implied_growth_5y: number | null;
    observed_growth: number | null;
    growth_edge: number | null;
    label: string;
    summary: string;
  };
  forensic: {
    score: number;
    badge: string;
    ruin_risk: string;
    flags: string[];
  };
  lenses: string[];
  primary_lens: string;
  reasons: string[];
  quant_score: number;
  bear_3y_cagr: number;
  base_3y_cagr: number;
  bull_3y_cagr: number;
  living_thesis?: Record<string, any> | null;
};

export type AdvisorSettingsData = {
  schedule_cadence: "manual" | "daily" | "weekly" | "biweekly" | "monthly";
  schedule_day_of_week: string;
  schedule_hour_ist: number;
  auto_run_due_on_open: boolean;
  auto_sync_before_review: boolean;
  desktop_notifications: boolean;
  telegram_notifications: boolean;
  preferred_focus_stocks: number;
  soft_single_stock_warn_weight: number;
  max_initial_buy_weight: number;
  long_term_hurdle_cagr: number;
  min_deploy_expected_cagr: number;
  compounding_horizon_years: number;
  ltcg_cliff_guard_days: number;
  allow_etfs_and_cash: boolean;
  stcg_rate: number;
  ltcg_rate: number;
  cess_rate: number;
  ltcg_exemption_inr: number;
  ai_enabled: boolean;
  gemini_fast_model: string;
  gemini_deep_model: string;
  materiality_cache_days: number;
  materiality_price_move_pct: number;
  monthly_ai_budget_usd: number;
  usd_to_inr: number;
  watchlist: string[];
};

export type OverviewPayload = {
  portfolio: {
    initialized: boolean;
    capital: number | null;
    cash: number;
    invested_value: number;
    net_contributions: number;
    investment_pnl: number | null;
    realized_pnl: number;
    dividends: number;
    fees: number;
    holdings_count: number;
    holdings: RichHolding[];
  };
  active_review: {
    id: string;
    event_time: string;
    trigger: string;
    reviewed_at: string;
    cio: {
      market_posture: string;
      headline: string;
      executive_letter: string;
      portfolio_risks: string[];
    };
    verdict_code: string;
    actions: ActionTicket[];
    holding_verdicts: { symbol: string; verdict: string; reason: string }[];
    churn_and_tax_saved_inr: number;
    projected_position_count: number;
    top_challengers: any[];
    ai_telemetry: {
      cache_hits_zero_cost: number;
      fresh_gemini_calls: number;
      review_cost_usd: number;
      review_cost_inr: number;
      fast_model: string;
      deep_model: string;
    };
  } | null;
  review_history: {
    id: string;
    event_time: string;
    trigger: string;
    verdict_code: string;
    headline: string;
    executive_letter: string;
    actions_count: number;
    churn_and_tax_saved_inr: number;
    cost_inr: number;
  }[];
  hindsight: {
    action_id: string;
    symbol?: string;
    action_type?: string;
    headline?: string;
    status: string;
    reason_tag?: string;
    note?: string;
    price_at_decision?: number;
    current_price?: number;
    return_since_decision?: number | null;
    updated_at?: string;
  }[];
  radar: RadarCandidate[];
  tax_summary: Record<string, any>;
  performance: Record<string, any>;
  schedule: {
    cadence: string;
    is_due: boolean;
    last_review_at: string | null;
    next_due_at: string | null;
    overdue_hours: number;
    label: string;
  };
  settings: AdvisorSettingsData;
  credentials: {
    gemini_configured: boolean;
    groww_api_keys_configured: boolean;
    groww_ready: boolean;
    telegram_configured: boolean;
    groww_token: {
      configured: boolean;
      expires_at: string | null;
      expired: boolean;
      remaining_minutes: number | null;
      storage?: string;
    };
  };
  last_sync: {
    synced_at: string | null;
    bootstrapped: boolean;
    verified_actions: string[];
    inactive_demat_holdings?: {
      isin: string;
      quantity: number;
      average_price: number;
      book_cost_inr: number;
      note: string;
    }[];
  };
  ai_budget: {
    monthly_spent_usd: number;
    monthly_spent_inr: number;
    monthly_limit_usd: number;
    monthly_limit_inr: number;
  };
  watchdog_alerts: {
    severity: string;
    category: string;
    title: string;
    detail: string;
  }[];
};

export type StockDossierPayload = {
  symbol: string;
  profile: RadarCandidate | null;
  holding: RichHolding | null;
  living_thesis: Record<string, any> | null;
  thesis_history: Record<string, any>[];
  prices: { date: string; close: number; volume: number }[];
  fundamentals: Record<string, any>[];
  evidence: { id: string; date: string; claim: string; excerpt: string; source: string }[];
  ai_runs: Record<string, any>[];
};

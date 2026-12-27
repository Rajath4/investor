export type HorizonWindow = "3M" | "6M" | "1Y" | "3Y";
export type ThinkingLevel = "off" | "low" | "medium" | "high";

export type GeminiModelOption = {
  id: string;
  label: string;
  tier: "low_cost" | "balanced" | "deep_thinking";
  tier_label: string;
  supports_thinking: boolean;
  cost_hint: string;
};

export type OutlookRow = {
  key: "1M" | "3M" | "6M" | "1Y" | "3Y";
  label: string;
  trading_days: number;
  bear: number;
  base: number;
  bull: number;
  prob_gain: number;
  log_centre?: number;
  log_sd?: number;
  bear_inr?: number;
  base_inr?: number;
  bull_inr?: number;
};

export type StockOutlook = {
  rows: OutlookRow[];
  sigma: number;
  base_cagr: number;
  limited_history: boolean;
  note: string;
};

export type MarketFinderPick = {
  symbol: string;
  trading_symbol: string;
  company_name: string;
  sector: string;
  instrument_type: string;
  equity_tax_qualified: boolean;
  price: number;
  primary_lens: string;
  lenses: string[];
  why_now: string;
  score: number;
  horizon: HorizonWindow;
  horizon_bear: number;
  horizon_base: number;
  horizon_bull: number;
  prob_gain: number;
  outlook: StockOutlook;
  forensic: {
    badge: string;
    score: number;
    ruin_risk: string;
    flags: string[];
  };
  reverse_dcf: {
    label: string;
    pe: number | null;
    implied_growth_5y: number | null;
    observed_growth: number | null;
    summary: string;
  };
  base_3y_cagr: number;
  quant_score: number;
  avg_traded_value: number;
  fundamentals_available: boolean;
  return_60d?: number | null;
  roce?: number | null;
  growth_yoy?: number | null;
  pe?: number | null;
  max_drawdown?: number | null;
  from_52w_high?: number | null;
  cagr_3y_price?: number | null;
};

export type MarketPulse = {
  breadth_above_ma200_pct: number;
  regime: "Bullish" | "Mixed" | "Weak";
  median_3m_return: number;
  leading_sectors: { sector: string; median_3m_return: number; count: number }[];
  lagging_sectors: { sector: string; median_3m_return: number; count: number }[];
};

export type MarketFinderRun = {
  run_id: string;
  record_id?: string;
  generated_at: string;
  universe_size: number;
  scanned_ok: number;
  finalists: number;
  market_pulse?: MarketPulse;
  picks: Partial<Record<HorizonWindow, MarketFinderPick[]>> & Record<"3M" | "6M" | "1Y", MarketFinderPick[]>;
  memo: {
    headline: string;
    summary: string;
    by_horizon?: Record<string, string>;
    cautions: string[];
    mode?: string;
  } | null;
  ai_cost_inr: number;
};

export type SwapRow = {
  holding: {
    symbol: string;
    trading_symbol: string;
    company_name: string;
    market_value: number;
    quantity: number;
    thesis_status: string;
    ltcg_badge: string;
    base: number;
    bear: number;
    bull: number;
  };
  best: {
    symbol: string;
    trading_symbol: string;
    company_name: string;
    sector?: string;
    instrument_type?: string;
    price: number;
    base: number;
    bear: number;
    bull: number;
    why_now: string;
    edge_pct: number;
    net_edge_inr: number;
    tax_inr: number;
    charges_inr: number;
    friction_inr: number;
    prob_beat: number;
    exit_tax_type?: string;
    buy_qty?: number;
    buy_notional_inr?: number;
    keep_terminal_inr?: number;
    swap_terminal_inr?: number;
  } | null;
  alternatives?: NonNullable<SwapRow["best"]>[];
  verdict: "KEEP" | "SWAP" | "WAIT_THEN_SWAP";
  reason: string;
  wait_days: number | null;
};

export type SwapHorizonReport = {
  rows: SwapRow[];
  cash: {
    cash: number;
    candidate: Pick<
      MarketFinderPick,
      | "symbol"
      | "trading_symbol"
      | "company_name"
      | "price"
      | "why_now"
      | "horizon_bear"
      | "horizon_base"
      | "horizon_bull"
      | "prob_gain"
    >;
    likely_gain_inr: number;
    worst_inr: number;
    best_inr: number;
    verdict: "DEPLOY" | "WAIT";
  } | null;
  swaps_recommended: number;
  total_net_edge_inr: number;
  strategy?: {
    name: string;
    summary: string;
    exit_tax: string;
  };
  exit_tax_type?: string;
};

export type MarketFinderPayload = {
  run: MarketFinderRun | null;
  swaps: (Partial<Record<HorizonWindow, SwapHorizonReport>> & Record<"3M" | "6M" | "1Y", SwapHorizonReport>) | null;
};

export type HoldVsSwitchComparison = {
  mode: "deploy_cash" | "switch_holding";
  incumbent_symbol: string;
  challenger_symbol: string;
  horizon_key?: HorizonWindow;
  horizon_label?: string;
  horizon_title?: string;
  horizon_years: number;
  challenger_exit_tax_type?: string;
  incumbent_exit_tax_type?: string;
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
  net_advantage_inr?: number;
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
  horizon_key?: HorizonWindow;
  horizon_label?: string;
  horizon_title?: string;
  net_advantage_inr?: number;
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
  outlook?: StockOutlook;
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
  outlook?: StockOutlook;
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
  investment_horizon: HorizonWindow;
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
  gemini_thinking_level: ThinkingLevel;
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
    horizon_key?: HorizonWindow;
    horizon_label?: string;
    horizon_title?: string;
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
  radar: {
    symbol: string;
    trading_symbol: string;
    company_name: string;
    instrument_type: string;
    base_3y_cagr: number;
  }[];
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
  gemini_models?: GeminiModelOption[];
  thinking_levels?: { id: ThinkingLevel; label: string }[];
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
  outlook?: StockOutlook | null;
  living_thesis: Record<string, any> | null;
  thesis_history: Record<string, any>[];
  prices: { date: string; close: number; volume: number }[];
  fundamentals: Record<string, any>[];
  evidence: { id: string; date: string; claim: string; excerpt: string; source: string }[];
  ai_runs: Record<string, any>[];
};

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

export type PickScoreBreakdown = {
  rank: number;
  eligible_pool: number;
  raw_score: number;
  final_score: number;
  base_rank: number | null;
  sharpe_rank: number | null;
  quant_rank: number | null;
  pre_rank: number | null;
  weights: Record<string, number>;
  penalties: string[];
  synthetic?: boolean;
  synthesized_from_pool?: boolean;
};

export type DecisionStep = {
  stage: number;
  role: string;
  mandate?: string;
  inputs_used?: string[];
  engine: string;
  status: "pass" | "warn" | "fail" | "neutral";
  summary: string;
  details: string[];
};

export type AgentBlueprint = {
  id: string;
  name: string;
  role_badge: string;
  category: "Deterministic Gates" | "Investment Committee" | "Discovery & Advisory" | string;
  pipeline: string;
  engine_type: "Deterministic" | "Gemini AI" | string;
  execution_pattern?: string;
  purpose: string;
  inputs: string[];
  outputs: string[];
  guardrails: string[];
  live_metric: string;
  calls: number | null;
  avg_latency_sec: number | null;
  cost_inr: number | null;
  models_used: string[];
};

export type PipelineStage = {
  step: number;
  title: string;
  agent_name: string;
  engine_type: "Deterministic" | "Gemini AI" | string;
  purpose: string;
  input_summary: string;
  output_summary: string;
  guardrail: string;
  status: "complete" | "partial" | "pending" | string;
  cost_note: string;
  live_artifact: string;
};

export type InterAgentHighlight = {
  category: string;
  badge: string;
  title: string;
  detail: string;
  agents_involved: string[];
  severity: "info" | "success" | "warn";
};

export type FinderAppearance = {
  horizon: HorizonWindow;
  rank: number;
  total_picks: number;
  score: number;
  score_breakdown: PickScoreBreakdown;
  why_now?: string;
  ai_verdict?: "Top Buy" | "Strong Buy" | "Watch" | "Avoid Trap";
  ai_conviction?: number;
  ai_thesis?: string;
  key_risk?: string;
  news_catalyst?: string;
  catalyst_tags: string[];
  recent_news: { title: string; url?: string; pub_date?: string }[];
};

export type AuditRunEntry = {
  id: string;
  event_time: string;
  task: string;
  agent: string;
  roles_played?: string[];
  target: string;
  requested_model: string;
  model: string;
  fallback_used: boolean;
  fallback_reason?: string | null;
  thinking_level: string;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  cost_inr: number;
  latency_sec: number;
  status: string;
};

export type RoleOutputItem = {
  role: string;
  stance: "bullish" | "bearish" | "neutral" | "decision" | string;
  statement: string;
};

export type TechnicalCallMeta = {
  schema_name: string;
  execution_mode: string;
  requested_model: string;
  actual_model: string;
  thinking_level: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  tokens_per_sec: number;
  latency_sec: number;
  cost_usd: number;
  cost_inr: number;
  fallback_used: boolean;
};

export type AgentCallDetail = AuditRunEntry & {
  execution_mode?: string;
  role_outputs?: RoleOutputItem[];
  technical_meta?: TechnicalCallMeta;
  outcome_badge: string;
  headline: string;
  role_output: string;
  highlights: string[];
  inspect_symbol: string | null;
};

export type AgentCallsPayload = {
  agent_id: string;
  agent_name: string;
  task: string;
  role_key: string | null;
  active_role?: string | null;
  roles_played?: string[];
  total_calls: number;
  calls: AgentCallDetail[];
};

export type StockFinalDecision = {
  badge: string;
  tone: "positive" | "negative" | "warn" | "neutral" | string;
  headline: string;
  horizon: HorizonWindow | string;
  swap_context: {
    role_in_swap: "holding" | "best_replacement" | "runner_up" | "excluded_trap" | string;
    verdict: string;
    reason: string;
    counterpart_symbol: string | null;
    counterpart_trading_symbol: string | null;
    net_edge_inr: number | null;
    friction_inr: number | null;
    buy_qty: number | null;
    buy_notional_inr: number | null;
    wait_days: number | null;
  } | null;
  latest_ai_cost_inr: number | null;
  latest_ai_latency_sec: number | null;
};

export type StockDecisionTrail = {
  symbol: string;
  is_held: boolean;
  in_market_finder: boolean;
  finder_appearances: FinderAppearance[];
  finder_role_contributions?: Record<string, string> | null;
  roles_participated?: { name: string; category: "engine" | "committee" | "discovery" | string }[];
  final_decision?: StockFinalDecision;
  committee_steps: DecisionStep[];
  ai_runs: AgentCallDetail[];
};

export type AgentPerfRow = {
  task: string;
  agent: string;
  roles_played?: string[];
  calls: number;
  avg_latency_sec: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  cost_inr: number;
  fallback_count: number;
  fallback_rate_pct: number;
  models_used: string[];
  last_run_at: string;
};

export type AuditTrailPayload = {
  active_horizon: HorizonWindow;
  system_architecture?: {
    agents: AgentBlueprint[];
    pipelines: {
      market_finder: PipelineStage[];
      portfolio_review: PipelineStage[];
    };
    inter_agent_highlights: InterAgentHighlight[];
  };
  market_finder: {
    available: boolean;
    run_id?: string;
    generated_at?: string;
    ai_verified_at?: string;
    focus_horizon?: HorizonWindow;
    active_horizon: HorizonWindow;
    strategy: {
      name: string;
      summary: string;
      exit_tax: string;
      weights: Record<string, number>;
    };
    funnel_trace?: {
      universe_total: number;
      passed_liquidity_gate: number;
      rejected_counts: Record<string, number>;
      shortlist_total: number;
      fundamentals_attempted: number;
      fundamentals_ok: number;
      has_exact_rejections: boolean;
      active_horizon_funnel: {
        strategy_name: string;
        weights: Record<string, number>;
        eligible_count: number;
        excluded_forensic: { symbol: string; trading_symbol: string; flags: string[] }[];
        excluded_negative_base: number;
        sector_capped: { symbol: string; trading_symbol: string; sector: string; score: number }[];
        selected_count: number;
      };
    };
    market_pulse?: MarketPulse;
    picks_audit: {
      symbol: string;
      trading_symbol: string;
      company_name: string;
      sector: string;
      instrument_type: string;
      price: number;
      score: number;
      horizon_bear: number;
      horizon_base: number;
      horizon_bull: number;
      prob_gain: number;
      score_breakdown: PickScoreBreakdown;
      forensic: { badge?: string; score?: number; ruin_risk?: string; flags?: string[] };
      reverse_dcf: { label?: string; pe?: number | null; implied_growth_5y?: number | null; observed_growth?: number | null };
      catalyst_tags: string[];
      news_catalyst: string;
      ai_verdict?: "Top Buy" | "Strong Buy" | "Watch" | "Avoid Trap";
      ai_conviction?: number;
      ai_thesis?: string;
      key_risk?: string;
      why_now?: string;
    }[];
    agent_contributions?: Record<string, string>;
    memo_telemetry?: {
      mode?: string;
      model_used?: string;
      requested_model?: string;
      fallback_used?: boolean;
      fallback_reason?: string | null;
      thinking_level?: string;
      cost_inr?: number;
      focus_horizon?: HorizonWindow;
    } | null;
    swap_decisions: SwapRow[];
    macro_headlines_count?: number;
  };
  portfolio_review: {
    available: boolean;
    review_id: string | null;
    created_at: string | null;
    verdict_code: string | null;
    horizon_key: HorizonWindow;
    cio: {
      market_posture?: string;
      headline?: string;
      executive_letter?: string;
      portfolio_risks?: string[];
    } | null;
    ai_telemetry: {
      cache_hits_zero_cost?: number;
      fresh_gemini_calls?: number;
      review_cost_usd?: number;
      review_cost_inr?: number;
      fast_model?: string;
      deep_model?: string;
    } | null;
    stock_trails: {
      symbol: string;
      trading_symbol: string;
      company_name: string;
      is_held: boolean;
      thesis_status: string;
      conviction?: number | null;
      action_label: string;
      analysis_mode: string;
      model_used: string;
      roles_played?: string[];
      steps: DecisionStep[];
    }[];
  };
  agent_performance: {
    summary: {
      total_calls: number;
      total_input_tokens: number;
      total_output_tokens: number;
      total_cost_usd: number;
      total_cost_inr: number;
      avg_latency_sec: number;
      fallback_count: number;
      fallback_rate_pct: number;
      monthly_spent_usd: number;
      monthly_spent_inr: number;
      monthly_budget_usd: number;
      monthly_budget_inr: number;
    };
    by_agent: AgentPerfRow[];
    recent_runs: AuditRunEntry[];
  };
};

export type TechnicalProfile = {
  observations?: number;
  stage: string;
  stage_label: string;
  entry_timing: string;
  technical_score: number;
  sma20?: number | null;
  sma50?: number | null;
  sma150?: number | null;
  sma200?: number | null;
  ema12?: number | null;
  ema26?: number | null;
  above_ma20?: boolean | null;
  above_ma50?: boolean | null;
  above_ma200?: boolean | null;
  ma200_rising?: boolean | null;
  dist_from_ma50_pct?: number | null;
  distance_high_52w?: number | null;
  rsi14?: number | null;
  rsi_zone?: string;
  macd_line?: number | null;
  macd_signal?: number | null;
  macd_hist?: number | null;
  macd_state?: string;
  up_down_vol_ratio_20d?: number | null;
  volume_signal?: string;
  bb_width_pct?: number | null;
  volatility_squeeze?: boolean;
  atr14?: number | null;
  support_level?: number | null;
  resistance_level?: number | null;
  trailing_stop_atr?: number | null;
};

export type FourPillarScorecard = {
  technical: {
    score: number;
    label: string;
    stage?: string;
    rsi14?: number | null;
    macd_state?: string;
    entry_timing?: string;
    up_down_vol_ratio?: number | null;
    support?: number | null;
    trailing_stop_atr?: number | null;
  };
  fundamental: {
    score: number;
    label: string;
    roce?: number | null;
    eps_growth?: number | null;
    revenue_growth?: number | null;
    margin?: number | null;
    margin_delta_yoy?: number | null;
    cash_conversion?: number | null;
    debt_equity?: number | null;
  };
  valuation: {
    score: number;
    label: string;
    pe?: number | null;
    peg?: number | null;
    pb?: number | null;
    rdcf_label?: string;
    growth_edge?: number | null;
  };
  smart_money: {
    score: number;
    label: string;
    forensic_badge?: string;
    forensic_score?: number;
    inst_ownership?: number | null;
    inst_delta_qoq?: number | null;
    promoter_ownership?: number | null;
    promoter_delta_qoq?: number | null;
  };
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
  score_breakdown?: PickScoreBreakdown | null;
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
  peg?: number | null;
  margin_delta_yoy?: number | null;
  inst_delta_qoq?: number | null;
  max_drawdown?: number | null;
  from_52w_high?: number | null;
  cagr_3y_price?: number | null;
  technicals?: Partial<TechnicalProfile>;
  pillars?: Record<"technical" | "fundamental" | "valuation" | "smart_money", { score?: number; label?: string }>;
  ai_verdict?: "Top Buy" | "Strong Buy" | "Watch" | "Avoid Trap";
  ai_conviction?: number;
  ai_thesis?: string;
  key_risk?: string;
  news_catalyst?: string;
  catalyst_tags?: string[];
  recent_news?: { title: string; url?: string; pub_date?: string }[];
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
  focus_horizon?: HorizonWindow;
  ai_verified_at?: string;
  universe_size: number;
  scanned_ok: number;
  finalists: number;
  funnel_trace?: Record<string, any>;
  market_pulse?: MarketPulse;
  macro_catalysts?: {
    fetched_at?: string;
    headlines: { title: string; url?: string; pub_date?: string; bucket?: string }[];
  } | null;
  picks: Partial<Record<HorizonWindow, MarketFinderPick[]>> & Record<"3M" | "6M" | "1Y", MarketFinderPick[]>;
  memo: {
    headline: string;
    summary: string;
    swap_verdict?: string;
    macro_tailwinds?: string[];
    beneficiary_sectors?: string[];
    by_horizon?: Record<string, string>;
    vetted_picks?: any[];
    cautions: string[];
    agent_contributions?: Record<string, string>;
    mode?: string;
    model_used?: string;
    requested_model?: string;
    fallback_used?: boolean;
    fallback_reason?: string | null;
    thinking_level?: string;
    focus_horizon?: HorizonWindow;
    cost_inr?: number;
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
    ai_verdict?: string;
    ai_conviction?: number;
  } | null;
  alternatives?: NonNullable<SwapRow["best"]>[];
  excluded_traps?: {
    symbol: string;
    trading_symbol: string;
    ai_verdict: string;
    ai_conviction?: number;
    key_risk?: string;
  }[];
  evaluated_count?: number;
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
  technicals?: TechnicalProfile;
  pillars?: FourPillarScorecard;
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
    cost_basis?: number;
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
  decision_trail?: StockDecisionTrail;
};

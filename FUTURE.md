# Maximum Delta — Future Guide

**Status:** independent product audit and target feature set (December 2026). **Mandate update:** the objective is **maximum net after-tax return**, with a **10–30% drawdown tolerance**. This supersedes the earlier safety-first core-satellite recommendation. The current repo is a research desk, not a validated strategy.

**One line:** A high-risk, high-conviction, high-growth investment operating system that pursues maximum net after-tax compounding inside a 10–30% drawdown budget — **calculated risk, not recklessness**.

---

## 1. Independent audit: verdict

The current direction is a credible local research desk. It is **not yet an aggressive return engine**, and the earlier low-cost-core recommendation is too conservative for this mandate.

| Finding | Why it matters | Audit decision |
| --- | --- | --- |
| No validated edge; many hunters/agents | Complexity is not alpha; unvalidated signals create false confidence | Research factory with evals; concentrate only where evidence is strong |
| Safety-first core-satellite | Low-cost beta cannot meet a maximum-return mandate | **Aggressive growth engine; no required safe core** |
| Concentration without a risk budget | High risk becomes ruin risk | 10–30% drawdown budget, position/sector/liquidity caps, drawdown governor |
| Gross-return framing | Tax, costs and risk erode apparent gains | Maximize **net after-tax** return; costs are drags to minimize |
| Thin, import-only data | Data quality is the real moat | Point-in-time data platform before more signals |
| LLM-heavy research | Expensive, probabilistic, hard to trust | Deterministic and ML first; LLM as an eval-gated analyst |
| No execution control plane | Automation is unsafe without OMS, risk and reconciliation | Risk kernel → paper broker → supervised live |
| Weak evaluation rigor | Backtests are hypotheses, not proof | Eval lab: PIT, survivorship-free, costs/taxes, deflation, live tracking |
| No auth or tenancy | Hosting would expose money and data | Design security before hosting |
| Scope creep | 12 hunters and 13 agents before a validated core | Five core workflows first; breadth later |

**Keep:** local-first operation, append-only ledger, decision journal, evidence provenance, fail-closed behavior, human policy control, no custody.
**Change:** core-satellite → aggressive growth; risk-adjusted objective → maximum return inside a drawdown budget; safety-first defaults → calculated concentration.

**Verdict:** build an **aggressive growth operating system**, not a safety-first index tracker. Pursue maximum net after-tax terminal wealth within a 10–30% drawdown budget. **No safe core; no ruin.**

---

## 2. Product thesis

Most retail tools sell safety or activity. Maximum Delta is a **high-risk, high-return** system for an investor who accepts **10–30% drawdowns** in pursuit of higher terminal wealth — but refuses to blow up.

- **User:** an aggressive self-directed Indian investor with a long horizon, high risk tolerance and the discipline to follow a written process.
- **Jobs:** find high-conviction growth, size for upside and downside, manage a drawdown budget, minimize tax/cost drag, execute safely, and explain every decision.
- **Promise:** pursue maximum net after-tax compounding; no required safe core; no leverage by default; never hide risk.
- **Benchmark:** Nifty 500 TRI; the Nifty Midcap 150 is the risk reference for the aggressive sleeve.
- **Honesty:** portfolio drawdowns from peak of 10–30% are acceptable and expected; 30% is the hard budget, not a target. Gaps and correlation spikes can overshoot it; the governor is a control, not a guarantee. No return is guaranteed.

**The moat:** data quality + high-conviction research + risk discipline + tax-aware execution + low operating cost. Not model count.

---

## 3. Operating principles

1. **Maximum net after-tax terminal wealth is the objective.** Gross return and Sharpe ratios are diagnostics.
2. **No safe core.** Capital goes where expected after-tax return is highest; cash is tactical, not a default.
3. **Drawdown is the price of return.** Portfolio drawdown from peak: budget 10–30%, default 25%; avoid ruin, not volatility.
4. **Concentrate with evidence.** 8–15 high-conviction positions beat diffuse mediocrity — when the thesis and data support it.
5. **Size for the downside.** Position size is set by conviction, liquidity and loss-at-risk, not hope.
6. **Calculated risk, not recklessness.** Hard caps on single names, sectors, themes, small caps and illiquidity; a drawdown governor de-risks beyond budget.
7. **Deterministic first.** Math, accounting, tax, risk and order state are exact; ML/LLM add judgment where measured.
8. **Tax and costs are drags, not vetoes.** Minimize them, but do not let a small tax bill trap capital in a broken thesis.
9. **Fail closed.** Stale data, reconciliation breaks or policy violations block orders.
10. **One truth.** Append-only ledger, reproducible decisions, inspectable audit trail.
11. **Autonomy is earned.** Human sets policy; the system operates inside it with a kill switch.
12. **No custody, no leverage by default, no promises.** Assets stay with the broker.

---

## 4. Strategy blueprint

The system manages an **aggressive mandate**, not a pile of stocks.

```text
Mandate (return target, 10–30% drawdown budget, horizon, liquidity, tax)
  → Aggressive allocation (equity 80–100%, tactical cash 0–20%)
    → High-growth leaders
    → Emerging / mid / small caps
    → Event and special situations
      → Risk budget → post-tax return optimizer → drawdown governor → execution
```

| Sleeve | Default | Purpose |
| --- | --- | --- |
| **High-growth leaders (target 55% of portfolio; band 40–65%)** | Quality growth, earnings acceleration, market leaders | Durable compounding with upside |
| **Emerging / mid / small caps (target 30%; band 25–40%)** | High-growth challengers with liquidity screens | Higher-return, higher-volatility exposure |
| **Event / special situations (target 10%; band 0–15%)** | Earnings, corporate actions, cyclicals, regulatory change | Catalyst-driven return |
| **Tactical cash (target 5%; band 0–15%)** | Liquid / cash | Dry powder and drawdown control, not a permanent safe core |

Targets sum to 100% of the portfolio; bands are policy ranges, not independent maxima.

**Portfolio construction:**

- 8–15 high-conviction positions; typical position 5–15%; single-name cap 15%.
- Sector cap 35%, theme cap 40%, small-cap cap 40%; 10% of average daily volume per order.
- Target annualized volatility 25–30%; max drawdown budget 30%; CVaR and beta monitored.
- **Drawdown governor:** 0–10% normal; 10–20% review theses and liquidity; 20–30% reduce gross exposure and block low-conviction adds; >30% mandatory de-risk and human review.
- Rebalancing is thesis-, momentum- and risk-driven; tax-aware but not tax-dominated.
- **Leverage, F&O and intraday remain out of scope by default.** They require a separate mandate, ruin-risk model and explicit approval; concentrated equity risk is enough for this version.

---

## 5. Feature set

Full acceptance criteria live in [docs/features.md](docs/features.md). Priorities: **P0** = required before live capital; **P1** = required before autonomy; **P2** = later.

| Domain | Features | Outcome | Priority |
| --- | --- | --- | --- |
| Mandate | Goals, return target, 10–30% drawdown budget, risk profile, horizon, liquidity, tax, constraints | An aggressive but explicit mandate | P0 |
| Data | PIT prices, corporate actions, fundamentals, estimate revisions, ownership, events, filings, benchmark TRI, broker state | Trustworthy inputs; no lookahead | P0 |
| Data quality | Freshness, completeness, cross-source checks, lineage, survivorship-free universe | Bad data blocks decisions | P0 |
| Strategy | Aggressive allocation, growth sleeves, theme/sector limits, drawdown governor | Concentrated high-return portfolio, not a safe index | P0 |
| Research | Growth/momentum/earnings-acceleration screens, evidence store, AI analysts, Bull/Bear, catalysts | Repeatable, explainable high-conviction research | P1 |
| AI platform | Model gateway, routing, budgets, caching, RAG, golden-set evals, prompt/model registry | Useful AI at controlled cost | P1 |
| Portfolio | Max-return optimizer with drawdown/vol/CVaR constraints, factor risk, tax/cost, integer shares | Aggressive but bounded position sizing | P0 |
| Tax | Lot-level cost/tax gate, STCG/LTCG, set-off, harvest, annual summary, CA export | Maximize net after tax | P0 |
| Execution | Paper broker, OMS, broker adapters, TCA, order lifecycle | Safe, auditable execution | P1 |
| Risk | Pre-trade kernel, drawdown governor, concentration/liquidity caps, kill switch | No uncontrolled order; no ruin | P0 |
| Reconciliation | Cash, holdings, orders, corporate actions, breaks blocking new orders | Ledger matches reality | P0 |
| Monitoring | Thesis triggers, events, drawdown alerts, daily brief, tax deadlines | Nothing important is missed | P1 |
| Reporting | After-tax CAGR/terminal wealth, drawdown vs budget, tax alpha, cost/decision attribution | Know what actually compounded | P0 |
| Evaluation | OOS return, drawdown, deflated Sharpe/PBO, paper/shadow, live-vs-backtest, model evals | Evidence before capital | P0 |
| Platform | Local Docker stack, worker/scheduler split, hosted path, auth/tenancy, observability, backups | Reliable and deployable | P0/P1 |
| Interface | Decision review, "why not", what-if, conversational Q&A with citations, notifications | Control and understanding | P1 |

---

## 6. AI capability plan

**AI is a high-conviction research analyst and accelerator, not the portfolio manager.**

| Layer | Role | Rule |
| --- | --- | --- |
| Deterministic | Features, accounting, tax, risk, optimization | No LLM; fully testable |
| ML | Calibration, ranking, regime and factor models | Versioned, evaluated, uncertainty reported |
| LLM research | Earnings acceleration, growth evidence, catalysts, filing Q&A, thesis, Bull/Bear | Citations required; schema-validated |
| Agent orchestration | Deterministic DAG of bounded steps | No open-ended loops; no execution tools |
| RAG | Hybrid retrieval + reranking + citation entailment | Source text is untrusted data |
| Model gateway | Tiered routing, budgets, caching, local fallback | Hard cost ledger; eval-gated swaps |
| Human | Policy, approvals, overrides, kill switch | Final authority |

**Guardrails:** prompt-injection defense, evidence-ID validation, numeric extraction checks, citation precision/recall, calibration tracking, red-team suites and cost/latency budgets. Research output can never bypass the risk kernel. AI never changes its own policy.

---

## 7. Tax- and cost-aware decisions

**No separate tax planner.** Tax and costs are drags to minimize, not vetoes over a strong thesis.

| Cost | Applied | Notes |
| --- | --- | --- |
| Brokerage, exchange/SEBI charges, GST | Both sides | Broker-specific schedule |
| STT | Both sides | Delivery rates differ |
| Stamp duty | Buy | Sunk immediately |
| DP charge | Sell | Fixed per delivery |
| Slippage / bid-ask | Both sides | Liquidity-aware |
| Market impact | Larger orders | Participation and ADV based |
| STCG / LTCG | Sell | Lot date and gain determine treatment |
| Churn / opportunity | Every switch | More trades, more chances to be wrong |

```text
prefer trade if:
  expected post-tax return of new position
  − expected post-tax return of current position
  > sell costs + buy costs + estimated tax + switching hurdle + uncertainty penalty
```

- Compare **STCG now vs LTCG later**; a high-conviction trade can still clear a higher tax hurdle.
- Track annual exemption, loss set-off, carry-forward, surcharge/cess and advance-tax context.
- Harvest losses only when the replacement preserves portfolio intent and improves after-tax expected return.
- Recompute exact FIFO tax and integer-share costs after rounding; failing trades become **hold**.
- Do not let tax lock capital in a deteriorating high-growth position.
- The annual view is a **summary and CA export**, not a separate planning workflow.
- Tax rules are versioned; defaults are estimates, not a tax return or advice.

---

## 8. Autonomy ladder

| Level | System does | Human does | Gate |
| --- | --- | --- | --- |
| **L0 Research** | Screens, evidence, theses, reporting | Investigates | Clean data and ledger |
| **L1 Recommend** | Proposes trades with costs, taxes, uncertainty | Approves; executes manually | Aggressive risk policy defined |
| **L2 Supervised** | Places approved orders, tracks fills, reconciles | One-click approval, daily review | Paper trading + drawdown drills passed |
| **L3 Autopilot** | Executes a pre-approved policy, manages tax calendar, drawdown governor, alerts | Sets policy, reviews digest, holds kill switch | 90-day paper/shadow + gates |
| **L4 Hosted** | Multi-account, multi-broker, optional CA view | Account owner sets mandate | Security review, tenancy, restore drill |

**Demote immediately on:** unexplained order, reconciliation break, stale data at execution, drawdown beyond 30%, loss-limit breach, tax error, policy override or security incident.

---

## 9. Scoreboard

**North star:** post-tax **CAGR and terminal wealth** vs the Nifty 500 TRI, with max drawdown inside the **10–30% budget** (default 25%, hard ceiling 30%).

| Area | Metrics | Gate |
| --- | --- | --- |
| Returns | Post-tax CAGR, terminal wealth, benchmark-relative return | Out-of-sample across ≥2 regimes |
| Risk | Max drawdown vs budget, volatility, CVaR, beta, recovery time, risk of ruin | Drawdown ≤30%; within policy for 90 days |
| Tax | Tax alpha vs naive selling; tax drag; harvest capture | Lot-level reconciliation to ₹1 |
| Cost | Cost per decision, cost drag, AI/infra spend | Budget respected |
| Research | Calibration, Brier/log score, citation validity, coverage | Calibration report accepted |
| Execution | Slippage vs decision price, fill rate, rejects, TCA | Inside configured band |
| Evaluation | Deflated Sharpe, probability of backtest overfitting, live-vs-backtest decay | Pre-registered gates passed |
| Trust | Reconciliation breaks, unexplained P&L, audit completeness | Zero unresolved breaks for 30 days |
| Automation | Straight-through rate, overrides, incidents | No policy override for 90 days |

Sharpe and Sortino are **diagnostics**, not the objective. These are **gates, not promises**.

---

## 10. Roadmap

| Phase | Focus | Key deliverables | Exit gate |
| --- | --- | --- | --- |
| **0 — Foundation** *(now)* | Truth and trust | Clean ledger/reconciliation, PIT data, tax/cost gate, decision journal, eval harness, local Docker | Daily use with real records |
| **1 — Aggressive growth engine** | Return quality | PIT data platform, growth/momentum/event research, factor and risk models, drawdown governor, high-conviction optimizer | OOS post-tax return beats Nifty 500; drawdown inside 10–30% budget |
| **2 — Paper execution** | Safe automation | Risk kernel, paper broker, OMS, TCA, reconciliation, policy engine | 90 days paper/shadow; drawdown drills passed |
| **3 — Supervised live** | Earned autonomy | Small-capital live execution, approvals, monitoring, kill switch, tax summary | Net CAGR tracked; zero unexplained incidents |
| **4 — Hosted & breadth** | Scale | Auth/tenancy, observability, multi-broker, multi-asset, advanced ML | Security/restore drills; each new asset passes data/tax/test gates |

Sequence: **truth → data → strategy → paper → live → scale.** Never execution before reconciliation; never autonomy before measurement.

---

## 11. Risks and non-goals

| Risk | Mitigation |
| --- | --- |
| Drawdown beyond budget | Drawdown governor, exposure reduction at 20–30%, hard review above 30% |
| Concentration blow-up | Single-name, sector and theme caps; thesis breakers; no averaging down without evidence |
| Small-cap / illiquidity | ADV limits, liquidity tiers, staged entries and exits |
| Style/factor crash | Factor exposure limits, regime monitoring, stress tests |
| Alpha decay / overfitting | OOS + deflation, shadow/live tracking, position caps |
| Data error / lookahead | PIT store, lineage, quality gates, survivorship-free universe |
| AI hallucination | Citations, schema validation, entailment checks, human review |
| Execution failure | Risk kernel, paper first, idempotency, reconciliation, kill switch |
| Tax/regulatory change | Versioned rules, annual review, CA sign-off |
| Security/privacy | Local loopback now; OIDC, tenancy, secrets, encryption later |
| Behavioural panic | Written mandate, pre-committed rules, daily digest, cooling-off |
| Leverage/ruin | No leverage or F&O by default; separate mandate and ruin-risk model required |

**Non-goals:** custody of funds, guaranteed returns, public tips/advisory, HFT, social trading, tax evasion, unlicensed scraping, multi-tenant hosting before security is proven. Leverage and F&O are deferred, not smuggled in.

**Compliance posture:** personal tool, not investment advice; user-owned broker account; broker API terms and SEBI retail algo requirements respected; licensed data only; tax outputs are estimates reviewed with a CA.

---

## 12. What success looks like

- **Year 1:** trustworthy local system; clean reconciliation; aggressive growth engine running; drawdowns inside the 10–30% budget; tax-aware decisions; evaluation baseline.
- **Year 2:** high-conviction strategy measured out-of-sample; paper execution proven; small-capital supervised automation; net after-tax CAGR tracked against the Nifty 500.
- **Year 3:** hosted, audited, multi-broker/multi-asset; automation bounded by policy; a record of returns and drawdowns anyone can audit.

**Success = maximum net after-tax terminal wealth, drawdown inside the 10–30% budget, and no ruin.**

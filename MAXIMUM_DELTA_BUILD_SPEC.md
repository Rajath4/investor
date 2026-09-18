# Maximum Delta — Complete Build Specification

**Project:** Maximum Delta  
**Version:** 1.0  
**Primary market:** Indian listed securities  
**Initial capital:** ₹3,00,000  
**Phase 1 deployment:** Local machine only  
**Primary objective:** Maximize the long-term after-cost, after-tax compound growth rate of entrusted capital.

---

# 1. Codex Mission

Build a complete local-first investment research, portfolio intelligence, backtesting, monitoring, and decision-support application called **Maximum Delta**.

Do not build a toy stock recommender, chatbot wrapper, static dashboard, or simple screener.

Maximum Delta must continuously answer:

> Given all capital currently entrusted to the system, all current holdings, available cash, switching costs, taxes, uncertainty, and the investable opportunity set, what allocation currently offers the strongest evidence for maximizing future after-cost, after-tax compound growth?

The application starts with ₹3,00,000 but capital is permanently dynamic.

Capital may change because of:

- investment gains/losses
- dividends
- realized gains
- external capital contributions
- withdrawals
- transaction costs
- taxes
- corporate actions

Never assume the portfolio remains ₹3 lakh.

---

# 2. System Constitution

These rules are architectural requirements.

## Rule 1 — Objective

Optimize:

**After-cost, after-tax compound growth of entrusted capital.**

Do not optimize:

- number of profitable trades
- prediction accuracy alone
- number of recommendations
- portfolio activity
- arbitrary short-term return targets
- diversification for its own sake
- maximum number of holdings

---

## Rule 2 — Strategy Freedom

Maximum Delta has no predetermined investment philosophy.

It may discover opportunities using:

- momentum
- growth
- earnings acceleration
- quality
- value
- turnaround
- catalysts
- special situations
- sector rotation
- long-term compounding
- asymmetric/multibagger situations
- ETFs
- cash

No strategy gets permanent priority.

Its influence must ultimately be determined by empirical evidence.

---

## Rule 3 — Number of Holdings Is an Output

Valid portfolios include:

```text
100% cash
```

```text
100% one security
```

```text
3 securities
```

```text
20 securities
```

```text
stocks + ETFs + cash
```

Never hardcode a minimum or maximum number of positions except operational limits required for liquidity/data quality.

---

## Rule 4 — No Fixed Holding Period

A security may be held for:

- days
- weeks
- months
- years

Do not sell merely because:

- a target price was reached
- the position has appreciated substantially
- an arbitrary holding period expired
- another stock has a slightly higher model score

Hold as long as the prospective economics remain competitive.

---

## Rule 5 — Incumbent Holdings Have Economic Switching Advantage

Existing holdings receive no emotional preference.

However, switching has friction.

A replacement must be sufficiently superior after accounting for:

- taxes
- brokerage
- STT and statutory charges
- spread
- slippage
- liquidity
- uncertainty
- opportunity cost
- execution risk

Conceptually:

```text
Switch Advantage =
Expected Future Value(new)
-
Expected Future Value(existing)
-
Taxes
-
Transaction Costs
-
Slippage
-
Uncertainty Hurdle
```

Switch only when the resulting advantage is sufficiently positive.

If A and B appear economically equivalent and A is already owned, prefer holding A.

---

## Rule 6 — Cash Is a First-Class Allocation

Cash is not an error state.

If no opportunity satisfies the required evidence threshold:

```text
BUY: NONE
CASH: 100%
```

must be a valid recommendation.

---

## Rule 7 — Evidence Before Narrative

Source hierarchy:

1. Exchange/regulatory filings
2. Audited company documents
3. Official company announcements/results
4. Structured financial/market data
5. High-quality external reporting
6. Quantitative inference
7. LLM interpretation
8. Social sentiment

An LLM statement must never override verified primary data.

---

## Rule 8 — Maximum Delta Must Be Able to Say "I Don't Know"

Do not force recommendations.

Uncertainty must be represented explicitly.

The system should search aggressively but make conservative claims.

---

# 3. Phase 1 Scope

Phase 1 must produce a complete usable local application.

Phase 1 includes everything necessary to:

1. understand available capital
2. understand current holdings
3. ingest market/company data
4. analyze the investable universe
5. discover candidates
6. perform quantitative analysis
7. perform AI-assisted research
8. challenge investment theses
9. compare opportunities
10. calculate switching economics
11. recommend target allocation
12. monitor holdings
13. react to important events
14. backtest strategies
15. record every decision
16. evaluate subsequent outcomes
17. compare performance with benchmarks
18. provide a local dashboard
19. provide a conversational research interface
20. keep a full audit trail

Phase 1 is local-only.

Do NOT introduce:

- AWS
- Kubernetes
- cloud hosting
- distributed microservices
- cloud queues
- cloud databases
- elaborate enterprise infrastructure

Build a clean modular application that can later be migrated if needed.

---

# 4. Phase 1 Technology Stack

Preferred stack:

## Frontend

- Next.js
- TypeScript
- React
- Tailwind CSS
- high-quality charting library
- responsive desktop-first UI

## Backend

- Python
- FastAPI
- Pydantic

## Quant/Data

- Polars preferred
- Pandas where ecosystem compatibility requires it
- NumPy
- SciPy
- scikit-learn
- LightGBM/XGBoost only where justified

## Database

Use PostgreSQL locally.

Use pgvector if semantic retrieval is needed.

Do not introduce a separate vector database during Phase 1.

## Local services

Use Docker Compose for infrastructure dependencies such as PostgreSQL.

The actual frontend/backend should also be runnable directly during development.

## Scheduling

Use a simple reliable local scheduler.

Examples:

- APScheduler
- background worker
- local cron-compatible scheduler

Do not introduce Temporal/Kafka/etc. unless there is a demonstrated Phase 1 requirement.

## AI

Implement a provider-neutral model router.

Potential providers:

- OpenAI
- Anthropic
- Google
- hosted open-weight models

Never tightly couple investment logic to one provider.

## Testing

- pytest
- Playwright
- frontend unit/component tests
- backend integration tests

---

# 5. Repository Structure

Use a monorepo.

Suggested structure:

```text
maximum-delta/

  README.md
  .env.example
  docker-compose.yml

  apps/
    web/
    api/

  packages/
    shared-types/
    ui/

  maximum_delta/
    portfolio/
    market_data/
    fundamentals/
    documents/
    features/
    screeners/
    hunters/
    research/
    agents/
    evidence/
    thesis/
    models/
    expected_returns/
    allocation/
    switching/
    regime/
    monitoring/
    backtesting/
    benchmarks/
    performance/
    decision_journal/
    model_router/
    broker/
    scheduler/

  data/
    raw/
    processed/
    documents/
    cache/

  tests/
    unit/
    integration/
    backtesting/
    e2e/

  scripts/

  docs/
    architecture.md
    data-sources.md
    agents.md
    backtesting.md
    portfolio-model.md
    model-routing.md
    local-setup.md
```

Adjust when justified, but maintain clear domain boundaries.

---

# 6. Configuration

All secrets and configurable values must come from environment variables/configuration.

Create:

```text
.env.example
```

Never commit secrets.

Configuration should include:

```text
Groww credentials

OpenAI API key
Anthropic API key
Google API key
Other model provider credentials

Database configuration

Initial capital

Review frequency

Enabled agents

Enabled hunters

Model routing configuration

AI monthly budget

Research thresholds

Liquidity thresholds
```

The application must remain functional when some AI providers are unavailable.

---

# 7. Broker Integration

Create a generic broker interface.

Example:

```python
class Broker:
    def get_holdings(...)
    def get_positions(...)
    def get_orders(...)
    def get_available_cash(...)
    def get_quote(...)
    def get_historical_data(...)
```

Implement Groww as the Phase 1 adapter.

Do not spread Groww-specific code throughout the system.

Phase 1 execution remains human-approved/manual.

Maximum Delta generates recommended trades.

The user executes them.

The system subsequently reconciles the actual broker portfolio.

---

# 8. Portfolio State Engine

Maintain authoritative state for:

```text
available cash
holdings
quantity
average acquisition price
current price
current market value
realized P&L
unrealized P&L
dividends
fees
tax estimates
capital contributions
withdrawals
corporate actions
```

Calculate:

```text
Current Capital =
Available Cash +
Market Value of Holdings
```

External contributions must NEVER be counted as investment performance.

Track:

- absolute P&L
- TWRR
- XIRR
- CAGR where meaningful
- realized/unrealized returns
- benchmark-relative performance

---

# 9. Security Master

Create a canonical instrument database.

Each instrument should contain where applicable:

```text
instrument_id
exchange
symbol
ISIN
company_name
instrument_type
sector
industry
market_cap
listing_date
status
liquidity metadata
ETF metadata
```

Support:

- NSE equities
- BSE equities
- approved ETFs
- cash pseudo-asset

Prevent duplicated NSE/BSE listings from being treated as separate companies where inappropriate.

---

# 10. Point-in-Time Data Architecture

This is mandatory.

Every important dataset must preserve:

```text
event_time
published_time
ingested_time
effective_time
source
revision/version
```

Historical simulations may only access information available at that simulated timestamp.

Prevent:

- look-ahead bias
- future financial results
- future index constituents
- future revisions
- survivorship bias where data permits

Create automated tests specifically targeting temporal leakage.

---

# 11. Market Data

Collect/cache where available:

```text
OHLCV
adjusted prices
volume
turnover
52-week values
market depth
corporate actions
indices
sector indices
ETF prices
```

Historical price data should be locally cached to avoid repeated API requests.

---

# 12. Fundamental Data

Store historical point-in-time fundamentals including:

```text
revenue
EBITDA
EBIT
PAT
EPS
margins
assets
liabilities
debt
cash
equity
cash flow
capex
working capital
ROE
ROCE
share count
valuation metrics
```

Preserve quarterly and annual histories.

---

# 13. Company Document Pipeline

Ingest and store where legally/technically available:

```text
quarterly results
annual reports
investor presentations
exchange announcements
shareholding reports
corporate actions
management commentary
credit-rating reports
earnings transcripts
```

Pipeline:

```text
download
→ normalize
→ extract
→ chunk
→ metadata
→ persist
→ semantic index
```

Every extracted claim must retain source traceability.

---

# 14. Feature Factory

Build deterministic features.

Do not use LLMs for calculations that Python can perform reliably.

## Price/Momentum

Include:

```text
1D
5D
10D
20D
60D
120D
252D returns

relative strength
momentum acceleration
moving-average relationships
distance from 52-week high
breakout strength
trend persistence
gap behaviour
ATR
realized volatility
drawdown
```

## Volume/Liquidity

```text
volume expansion
turnover
abnormal volume
average traded value
spread where available
liquidity
estimated market impact
```

## Fundamentals

```text
revenue growth
revenue acceleration
EPS growth
EPS acceleration
EBITDA growth
margin expansion
ROE
ROCE
FCF
cash conversion
debt change
working-capital trends
share dilution
```

## Valuation

```text
P/E
P/B
EV/EBITDA
FCF yield
historical valuation percentile
sector-relative valuation
```

## Ownership

Where data exists:

```text
promoter ownership
promoter changes
pledging
institutional ownership
institutional changes
```

## Sector

```text
sector momentum
sector relative strength
breadth
earnings momentum
```

## Regime

```text
market breadth
index momentum
volatility
risk-on/risk-off indicators
small/large-cap leadership
sector leadership
```

Feature calculations require unit tests.

---

# 15. Opportunity Hunters

Implement independent candidate generators.

Required Phase 1 hunters:

1. Momentum Hunter
2. Earnings Acceleration Hunter
3. Growth Hunter
4. Quality Hunter
5. Value Hunter
6. Turnaround Hunter
7. Catalyst Hunter
8. Breakout Hunter
9. Long-Term Compounder Hunter
10. Asymmetric/Multibagger Hunter
11. Sector Rotation Hunter
12. ETF Opportunity Hunter

Each hunter returns structured candidates:

```json
{
  "instrument": "...",
  "score": 0.0,
  "signals": [],
  "reasons": [],
  "time_horizon": "...",
  "data_timestamp": "..."
}
```

Hunters discover candidates.

They do NOT make final portfolio decisions.

---

# 16. Candidate Funnel

Do not send the entire market to expensive LLMs.

Conceptual funnel:

```text
Full eligible universe
        ↓
Data quality/liquidity filter
        ↓
Quantitative hunters
        ↓
Candidate union
        ↓
Cheap AI triage
        ↓
Research candidates
        ↓
Deep research
        ↓
Investment committee
        ↓
Capital allocator
```

All funnel thresholds must be configurable.

---

# 17. Model Router

Create:

```text
ModelRouter
```

Task metadata:

```text
task_type
importance
complexity
context_length
latency_requirement
budget
structured_output_required
```

Routing tiers:

## Tier 0

No LLM.

Use Python.

## Tier 1

Cheap/open model.

Tasks:

```text
document classification
announcement extraction
basic summarization
event tagging
news classification
basic sentiment
candidate triage
```

## Tier 2

Stronger model.

Tasks:

```text
company research
earnings analysis
industry analysis
catalyst analysis
management analysis
forensic review
```

## Tier 3

Frontier/multiple models.

Tasks:

```text
final thesis challenge
high-conviction candidate analysis
portfolio committee
major reallocation review
```

Store for every invocation:

```text
provider
model
prompt/version
input tokens
output tokens
cost
latency
result
confidence
task
timestamp
```

Add configurable daily/monthly AI budget controls.

---

# 18. Research Agents

Required Phase 1 agents:

## Fundamental Agent

Understand business/fundamental trajectory.

## Earnings Agent

Analyze:

```text
revenue
earnings
margins
guidance
surprises
acceleration/deceleration
```

## Industry Agent

Analyze industry structure and sector conditions.

## Management Agent

Analyze documented management execution, guidance history and capital allocation.

Avoid unsupported personality speculation.

## Catalyst Agent

Identify plausible events capable of changing market expectations.

## Valuation Agent

Analyze valuation relative to:

```text
history
peers
growth
quality
potential scenarios
```

## Momentum/Technical Agent

Analyze price/volume/relative-strength context.

## Ownership/Flow Agent

Analyze available ownership and institutional-flow information.

## Forensic Agent

Search for:

```text
accounting anomalies
cash-flow inconsistencies
related-party issues
debt problems
pledging
dilution
governance concerns
auditor issues
```

## News/Event Agent

Identify material developments.

## Regulatory Agent

Identify relevant regulatory/policy developments.

---

# 19. Structured Agent Contract

Agents must NOT primarily return free-form essays.

Use a structured schema similar to:

```json
{
  "candidate": "...",
  "claims": [
    {
      "claim": "...",
      "direction": "bullish|bearish|neutral",
      "confidence": 0.0,
      "evidence_ids": [],
      "counter_evidence_ids": [],
      "time_horizon": "..."
    }
  ],
  "catalysts": [],
  "risks": [],
  "unknowns": [],
  "thesis_breakers": []
}
```

Confidence means model confidence, not guaranteed market probability.

---

# 20. Evidence Store

Create first-class evidence objects.

Schema should include:

```text
evidence_id
instrument_id
claim
source
source_type
source_url/reference
published_time
retrieved_time
excerpt/structured_fact
reliability
agent
model
```

Every major recommendation must be explainable from evidence.

---

# 21. Bull/Bear System

For every finalist:

```text
Bull analysis
vs
Bear analysis
```

Bear analysis must actively attempt to falsify the thesis.

The final system should explicitly display:

```text
strongest bull argument
strongest bear argument
key uncertainty
thesis breaker
```

Do not allow the Bull Agent to simply answer the Bear Agent until disagreement disappears.

Preserve disagreement.

---

# 22. Living Thesis Engine

Every owned security must have a persistent thesis.

Schema:

```text
instrument
created_at
last_updated
why_owned
expected_value_creation
expected_horizon
supporting_claims
catalysts
risks
unknowns
conditions_to_add
conditions_to_hold
conditions_to_reduce
thesis_breakers
next_known_event
next_review
```

The monitoring engine checks whether these claims remain valid.

---

# 23. Expected Return Engine

Do not rely exclusively on LLM return forecasts.

Use:

- historical analogues
- cross-sectional models
- factor behaviour
- scenario analysis
- calibrated ML models where useful
- fundamental trajectories
- AI research as structured evidence

Support multiple horizons:

```text
1 week
1 month
3 months
6 months
1 year
3 years
5 years where meaningful
```

Represent outcomes as distributions/scenarios rather than a single number.

Example:

```text
Bear scenario
Base scenario
Bull scenario

Expected return
Uncertainty
Historical analogue count
Model confidence/calibration
```

Keep:

```text
Potential Payoff
Evidence Quality
Model Confidence
Uncertainty
```

as separate concepts.

---

# 24. Confidence Calibration

Track predictions against subsequent outcomes.

If recommendations labelled:

```text
High Confidence
```

do not outperform medium-confidence recommendations over sufficient observations, the confidence mechanism is broken.

Build calibration reports.

Never manufacture probabilities merely because an LLM outputs them.

---

# 25. Capital Allocation Engine

This is Maximum Delta's central decision engine.

Inputs:

```text
current holdings
available cash
new candidates
ETFs
expected-return distributions
confidence
uncertainty
correlation
liquidity
position capacity
transaction costs
tax impact
slippage
switching friction
market regime
```

Output:

```text
target portfolio
```

Do not output merely:

```text
Top stocks
```

The allocator determines:

```text
what to buy
what to hold
what to add
what to reduce
what to exit
what to replace
how much cash to retain
```

---

# 26. Position Sizing

Position size must be an output of the allocation process.

Consider:

```text
expected opportunity
evidence strength
uncertainty
liquidity
correlation
downside scenarios
portfolio concentration
capital size
```

Do not use arbitrary equal weighting by default.

Do not force diversification.

Also do not assume concentration is automatically optimal.

Let evidence and allocation logic determine it.

---

# 27. Liquidity & Capacity

For every candidate estimate:

```text
average traded value
expected slippage
reasonable maximum position
days required to enter
days required to exit
```

As portfolio capital grows, the investable opportunity set must adjust automatically.

A security suitable for ₹50,000 may not be suitable for ₹10 lakh.

---

# 28. Switching Engine

For each existing holding compare:

```text
KEEP
vs
REDUCE
vs
EXIT
vs
REPLACE
```

Account for:

```text
future opportunity of incumbent
future opportunity of alternative
tax
fees
spread
slippage
liquidity
uncertainty
```

Small predicted differences must not create excessive turnover.

Implement a configurable switching hurdle.

---

# 29. Market Regime Engine

Maintain probabilistic/descriptive regime state.

Possible dimensions:

```text
bull/bear/sideways
high/low volatility
risk-on/risk-off
small-cap/large-cap leadership
sector rotation
market breadth
liquidity conditions
```

Do not hardcode:

```text
bear = sell
bull = buy
```

Regime information is an input to opportunity estimation.

---

# 30. Review Scheduler

Support:

```text
daily
weekly
fortnightly
monthly
custom
AUTO
```

Default Phase 1 configuration may use weekly full review.

AUTO mode can adjust review frequency according to:

```text
portfolio stability
market volatility
number of events
thesis changes
opportunity changes
```

---

# 31. Event-Driven Monitoring

Between full reviews, monitor cheaper signals.

Trigger targeted re-research for:

```text
quarterly results
material exchange announcement
profit warning
management change
major order
order cancellation
regulatory event
corporate action
abnormal price movement
abnormal volume
major sector event
thesis breaker
exceptional new candidate
```

Do not rerun the entire expensive swarm for every event.

Research only affected securities first.

---

# 32. Decision Journal

Every capital decision must be immutable.

Store:

```text
decision_id
timestamp
portfolio_before
cash_before
information_cutoff
candidates_considered
current holdings considered
expected distributions
evidence
bull case
bear case
uncertainties
decision
target allocation
recommended trades
rejected alternatives
switching rationale
models used
cost of research
```

Never rewrite historical reasoning after observing the result.

---

# 33. Outcome Tracker

For every decision/candidate track future performance:

```text
1D
7D
30D
90D
180D
1Y
3Y where available
```

Also evaluate:

```text
what happened to bought securities?
what happened to sold securities?
what happened to rejected candidates?
what happened when cash was selected?
```

This data becomes the foundation for future learning.

---

# 34. Backtesting Engine

Phase 1 MUST include a proper backtesting environment.

Requirements:

```text
point-in-time data
walk-forward testing
transaction costs
slippage
corporate actions
liquidity constraints
capital constraints
historical constituents where possible
delisted securities where data exists
```

Prevent look-ahead bias.

Test hunters independently.

Test the portfolio allocator independently.

Test combinations.

Do not optimize exclusively for historical CAGR.

Evaluate robustness across unseen periods.

---

# 35. Backtesting Metrics

Track:

```text
CAGR
TWRR
total return
maximum drawdown
volatility
hit rate
profit factor
turnover
average holding period
transaction-cost drag
tax drag where modeled
benchmark-relative return
performance by regime
performance by strategy
performance by confidence bucket
```

---

# 36. Benchmarks

Support at minimum appropriate total-return benchmarks where data is available:

```text
Nifty 50 TRI
Nifty 500 TRI
relevant mid-cap benchmark
relevant small-cap benchmark
```

Also maintain simple strategy baselines.

---

# 37. Shadow Portfolios

Maintain parallel simulated portfolios:

```text
Maximum Delta
Quant-only
Momentum-only
Fundamental-only
Equal-weight candidate portfolio
Relevant benchmark
Previous portfolio without switching
```

The purpose is to determine whether complexity adds value.

---

# 38. Performance Attribution

Answer:

```text
Where did returns come from?

Which hunter?
Which agent?
Which sector?
Which regime?
Which holding?
Which decision type?
Which model?
```

Do not claim causality where only correlation exists.

---

# 39. Human Approval Workflow

Phase 1 must never autonomously execute trades.

Workflow:

```text
Maximum Delta researches
        ↓
Maximum Delta creates target portfolio
        ↓
Maximum Delta generates trade recommendations
        ↓
User reviews
        ↓
User approves/rejects
        ↓
User executes via Groww
        ↓
System reconciles broker state
```

Record rejected recommendations too.

---

# 40. Recommendation Format

Example:

```text
CURRENT CAPITAL
₹3,47,820

CURRENT
ABC     ₹1,20,000
XYZ     ₹1,00,000
Cash    ₹1,27,820

TARGET
ABC     ₹1,50,000
XYZ     ₹0
DEF     ₹1,00,000
Cash      ₹97,820

ACTIONS

ADD ABC       ₹30,000
EXIT XYZ     ₹1,00,000
BUY DEF      ₹1,00,000

Estimated switching cost
Estimated tax impact
Expected thesis
Primary catalyst
Primary risk
Strongest bear argument
Reason for each action
```

---

# 41. Dashboard

Build a polished local web application.

Main dashboard should show:

```text
Current Capital
External Contributions
Investment P&L
Invested Capital
Cash

TWRR
XIRR
CAGR
Benchmark Return
Relative Performance
Maximum Drawdown

Current Holdings
Target Portfolio
Recommended Actions

Current Opportunities
Current Market Regime
Active Alerts
Upcoming Catalysts
Next Review

Research Cost
Model Usage
```

---

# 42. Security Detail Page

For every security display:

```text
price chart
quant signals
fundamental trends
valuation
earnings
sector context
AI research
bull case
bear case
evidence
catalysts
risks
thesis breakers
expected-return scenarios
current portfolio status
decision history
```

---

# 43. Portfolio Page

Display:

```text
current allocation
target allocation
cash
position sizes
cost basis
P&L
thesis status
next catalyst
next review
switching alternatives
```

---

# 44. Opportunity Explorer

Allow filtering/ranking by:

```text
hunter
sector
market cap
liquidity
momentum
growth
valuation
quality
catalyst
expected return
evidence quality
uncertainty
```

The UI should explain why each candidate surfaced.

---

# 45. Research Chat

Provide a ChatGPT-style local research interface connected to Maximum Delta's actual data.

Example questions:

```text
Why do we own ABC?

Why aren't we buying XYZ?

What changed since last review?

What would make us sell ABC?

What are the strongest opportunities right now?

Why are we holding cash?

Compare ABC and XYZ.

Show evidence supporting this thesis.

Which holdings have deteriorated?

Which candidates have improved most recently?
```

The chat must retrieve real Maximum Delta state/evidence.

It must not hallucinate portfolio data.

---

# 46. Explainability

Every recommendation should support:

```text
WHY?
```

The user must be able to drill:

```text
Recommendation
→ Thesis
→ Claims
→ Evidence
→ Original source
```

---

# 47. Notifications

Because Phase 1 is local-only, implement in-app alerts first.

Optional simple integrations may include:

```text
desktop notification
email
Telegram
```

Only if easy and clean.

Do not let notification infrastructure delay the core system.

---

# 48. Local Operation

Provide simple commands such as:

```bash
make setup
make dev
make test
make backtest
make research
make review
```

or equivalent scripts.

Expected local workflow:

```text
git clone
↓
configure .env
↓
docker compose up database
↓
install dependencies
↓
run migrations
↓
start API
↓
start frontend
↓
open localhost
```

Document everything.

---

# 49. Data Caching

Since the system runs locally:

Cache aggressively.

Do not repeatedly download unchanged:

```text
historical candles
annual reports
quarterly reports
old announcements
fundamentals
embeddings
AI research
```

Use content hashes/versioning.

This reduces API costs substantially.

---

# 50. AI Cost Controls

Implement:

```text
per-request cost
daily cost
monthly cost
cost by model
cost by agent
cost by candidate
```

Allow configuration such as:

```text
AI_MONTHLY_SOFT_LIMIT
AI_MONTHLY_HARD_LIMIT
```

When budget is constrained:

```text
reduce low-value research
use cheaper models
preserve high-value committee analysis
```

---

# 51. Reliability Requirements

The system must fail safely.

Examples:

If market data is stale:

```text
DO NOT GENERATE NEW ALLOCATION
```

If portfolio synchronization fails:

```text
DO NOT ASSUME PORTFOLIO STATE
```

If AI provider fails:

```text
retry/fallback
```

If primary evidence cannot be retrieved:

```text
mark claim unverified
```

If expected-return engine fails:

```text
do not invent estimate
```

---

# 52. Data Freshness

Every important screen must expose:

```text
Last market update
Last portfolio sync
Last fundamentals update
Last research update
Last full review
```

Stale data must be visually obvious.

---

# 53. Testing Requirements

Codex must build tests alongside implementation.

## Unit tests

Cover:

```text
feature calculations
returns
capital calculations
TWRR
XIRR
transaction costs
switching hurdle
position sizing
portfolio reconciliation
temporal filtering
```

## Integration tests

Cover:

```text
market ingestion
broker integration
database
research pipeline
model routing
allocation pipeline
scheduler
```

## Backtest tests

Explicitly test:

```text
look-ahead leakage
future fundamentals
corporate actions
capital contributions
transaction costs
delisting handling where possible
```

## E2E tests

Use Playwright for critical flows:

```text
open dashboard
sync portfolio
view opportunity
research candidate
view evidence
run portfolio review
inspect recommendation
approve/reject recommendation
view decision journal
```

---

# 54. Observability

Local logs must be structured.

Track:

```text
pipeline execution
data failures
provider failures
agent execution
token usage
cost
scheduler runs
recommendation generation
portfolio reconciliation
```

Provide a local system-health page.

---

# 55. Reproducibility

A historical decision must be reproducible from:

```text
code version
configuration version
data cutoff
feature version
prompt version
model version
random seed where applicable
```

Store these identifiers in the Decision Journal.

---

# 56. Phase 1 Completion Definition

Phase 1 is complete only when the following workflow functions end-to-end:

```text
START
  ↓
Read current capital/portfolio
  ↓
Update market/company data
  ↓
Calculate features
  ↓
Scan eligible universe
  ↓
Generate candidates
  ↓
Run AI triage
  ↓
Perform deep research
  ↓
Build Bull/Bear evidence
  ↓
Update living theses
  ↓
Estimate opportunity distributions
  ↓
Compare existing holdings
      vs
new stocks
      vs
ETFs
      vs
cash
  ↓
Account for switching friction
  ↓
Generate target portfolio
  ↓
Explain recommendation
  ↓
Human review
  ↓
Record decision
  ↓
Monitor portfolio/events
  ↓
Track outcomes
  ↓
Measure performance
  ↓
Repeat
```

---

# 57. Phase 1 Non-Goals

Do NOT spend Phase 1 effort on:

```text
AWS deployment
Kubernetes
microservice decomposition
Kafka
enterprise SSO
multi-user support
mobile apps
social features
public SaaS architecture
high-frequency trading
autonomous trade execution
complex distributed systems
GPU self-hosting
satellite imagery
exotic alternative datasets
custom foundation-model training
reinforcement-learning trading agents
```

Unless a dependency becomes genuinely necessary, these belong outside the core build.

---

# 58. Phase 2 — Future Enhancements

Phase 2 exists only after Phase 1 is operating correctly.

Do NOT compromise Phase 1 architecture to prematurely implement these.

Potential Phase 2 features:

## Alternative Data

Potential sources:

```text
Google Trends
job postings
app rankings
web traffic
import/export datasets
government datasets
product pricing
channel checks
patent activity
supply-chain datasets
commodity relationships
```

Only adopt data that demonstrates incremental usefulness.

---

## Company Knowledge Graph

Create relationships such as:

```text
Company
→ Supplier
→ Customer
→ Competitor
→ Commodity
→ Geography
→ Regulation
→ Management
→ Product
```

Use this to detect second-order opportunities.

---

## Advanced ML

Evaluate:

```text
learning-to-rank
advanced ensembles
Bayesian updating
time-series models
regime-specific models
causal inference
representation learning
```

Adopt only when walk-forward evidence supports them.

---

## Counterfactual Learning Engine

Continuously evaluate:

```text
What if we had not sold?

What if we had bought the rejected candidate?

What if we had stayed in cash?

What if we had used different position sizing?

What if we had delayed switching?
```

Use this to discover systematic behavioural/model errors.

---

## Automated Agent Evaluation

Measure:

```text
agent contribution
agent calibration
model contribution
prompt contribution
research cost
subsequent outcomes
```

Reduce influence of consistently unhelpful agents.

---

## Automated Model Competition

Maintain evaluation sets for:

```text
earnings analysis
forensic accounting
document extraction
catalyst detection
industry analysis
investment synthesis
```

Periodically benchmark providers.

Route each task to the best cost/quality model.

---

## Advanced Management Intelligence

Evaluate:

```text
guidance accuracy
capital allocation history
execution consistency
historical promises vs delivery
```

Avoid unsupported psychological/personality conclusions.

---

## Advanced Industry Intelligence

Build deeper models for:

```text
industry cycles
supply/demand
pricing
capacity
competitor behaviour
regulatory effects
commodity relationships
```

---

## Advanced Portfolio Optimization

Research:

```text
scenario optimization
Bayesian portfolio construction
robust optimization
dynamic allocation
correlation-regime models
tax-aware multi-period optimization
```

Only replace simpler allocation logic if validated.

---

## Automated Research Experiments

Allow Maximum Delta to propose hypotheses:

```text
Does earnings acceleration + sector momentum predict stronger 6M outcomes?

Does promoter buying add information?

Does post-result volume expansion improve candidate quality?
```

Automatically backtest hypotheses.

Never deploy newly discovered strategies directly to live capital without validation.

---

## Semi-Automated Execution

Potential later workflow:

```text
Maximum Delta
      ↓
Target Portfolio
      ↓
Exact Order Plan
      ↓
USER APPROVES
      ↓
Broker Execution
```

Human authorization remains the default.

---

## Cloud Deployment

Only consider once local operation becomes limiting.

Possible future architecture:

```text
Cloud API
managed PostgreSQL
object storage
scheduled workers
monitoring
secret management
```

Do not assume AWS specifically.

Select infrastructure based on actual requirements at that time.

---

# 59. Engineering Principles

Codex must follow these principles.

## Simplicity

Prefer the simplest implementation that correctly satisfies the requirement.

## Modularity

Investment logic must not depend directly on UI, Groww, or a specific AI provider.

## Testability

Financial calculations and temporal logic require deterministic tests.

## Auditability

Every recommendation must be reconstructable.

## Evidence

AI-generated claims require traceability.

## Cost Awareness

Do not use frontier models for tasks deterministic code or cheap models can solve.

## No Premature Infrastructure

This is initially a single-user local application.

Optimize accordingly.

## No Fake Intelligence

Never generate random/fabricated:

```text
returns
probabilities
financial data
portfolio positions
news
fundamentals
evidence
```

Missing information must remain missing.

---

# 60. Codex Implementation Instructions

Do not attempt to generate the entire application in one giant coding step.

Work iteratively.

Recommended build order:

```text
1. Repository/bootstrap
2. Database/schema/migrations
3. Security master
4. Portfolio/capital engine
5. Groww adapter
6. Market-data ingestion
7. Fundamental/document ingestion
8. Point-in-time layer
9. Feature factory
10. Opportunity hunters
11. Backtesting engine
12. Model router
13. Research agents
14. Evidence store
15. Thesis engine
16. Bull/Bear pipeline
17. Expected-return engine
18. Market-regime engine
19. Switching engine
20. Capital allocator
21. Decision journal
22. Outcome tracker
23. Scheduler/event monitoring
24. Performance/benchmark engine
25. API endpoints
26. Dashboard
27. Opportunity explorer
28. Security research page
29. Portfolio/recommendation UI
30. Research chat
31. E2E testing
32. Documentation
```

After each major subsystem:

```text
implement
→ test
→ run
→ fix
→ document
→ commit-ready state
```

Do not leave major TODO placeholders in core functionality.

---

# 61. Required Documentation

Before declaring Phase 1 complete, produce:

```text
README.md
docs/architecture.md
docs/local-setup.md
docs/data-sources.md
docs/database.md
docs/features.md
docs/hunters.md
docs/agents.md
docs/model-routing.md
docs/backtesting.md
docs/allocation.md
docs/decision-journal.md
docs/testing.md
docs/troubleshooting.md
```

README must allow a developer unfamiliar with the repository to start Maximum Delta locally.

---

# 62. Final Product Philosophy

Maximum Delta is not:

```text
AI stock picker
```

It is:

```text
CAPITAL
   ↓
MARKET OBSERVATION
   ↓
QUANTITATIVE DISCOVERY
   ↓
AI RESEARCH
   ↓
EVIDENCE
   ↓
ADVERSARIAL ANALYSIS
   ↓
EXPECTED OPPORTUNITY
   ↓
OPPORTUNITY-COST COMPARISON
   ↓
CAPITAL ALLOCATION
   ↓
HUMAN EXECUTION
   ↓
MONITORING
   ↓
MEASUREMENT
   ↓
LEARNING
   ↺
```

The fundamental question is always:

> **Given every rupee currently controlled by Maximum Delta, where is that rupee best allocated now to maximize expected after-cost, after-tax compound growth?**

An existing holding remains when it continues to be the best economic use of capital after considering switching friction.

A new opportunity replaces it only when the prospective advantage is sufficiently large.

Cash remains valid when no investment clears the required threshold.

The system must never force:

- trading
- diversification
- concentration
- short-term investing
- long-term investing
- stocks over ETFs
- ETFs over stocks
- full deployment

Maximum Delta must allow empirical evidence and current opportunity economics to determine those choices.

---

# 63. Definition of Success

The engineering goal is NOT:

> Build an impressive AI application.

The engineering goal is:

> Build a reliable, reproducible, evidence-driven capital allocation research system whose decisions can be tested against reality.

Every subsystem should ultimately justify its existence by one of two things:

1. improving out-of-sample investment decision quality, or
2. improving reliability, auditability, explainability, data quality, or operational safety.

Anything that does neither should not be part of Phase 1.

---

# END OF SPECIFICATION

Codex should begin by:

1. reading this specification completely;
2. producing an implementation checklist mapped to these requirements;
3. identifying external APIs/data sources and credentials required;
4. establishing the repository architecture;
5. implementing Phase 1 incrementally;
6. maintaining automated tests throughout;
7. keeping `docs/implementation-status.md` updated with completed, in-progress, blocked, and remaining requirements;
8. never silently substitute mock financial data in production paths;
9. ask for credentials or user decisions only when genuinely required;
10. continue until the complete Phase 1 end-to-end workflow is locally runnable and documented.
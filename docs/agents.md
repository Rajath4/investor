# AI Agents (Quick Pointer)

For the full, easy-to-read guide on how all 10 roles work (4 local math engines + 6 Gemini AI roles), the step-by-step pipelines, cost controls, model choices, and fallbacks, head over to **[docs/ai-agents.md](ai-agents.md)**.

**The 30-second version:**
- Normal code does all the math and filtering first for ₹0.
- Gemini reads those verified numbers through bundled multi-role prompts (`StockCommittee`, `FinderMemo`), plus a portfolio-wide `CIOPortfolioSynthesis` and an on-demand `AdvisorChat`.
- A 14-day / 8% move Materiality Cache avoids paying twice for unchanged stocks, a hard monthly cap stops runaway spend, and any fallback model swap is always clearly labeled.

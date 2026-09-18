# Model routing and budget controls

`AI_PROVIDERS` is a JSON list of compatible endpoints, in fallback order. Each requires `name`, `base_url`, `api_key_env`, `model`, `input_per_million`, `output_per_million`, and optionally `max_context` (conservative character limit). Configure provider-published prices in USD per million tokens. Keys are read from the environment or the root `.env`.

The deterministic layer uses no LLM. Research requests identify tier 1 triage, tier 2 analysis or tier 3 challenge. Unavailable or malformed responses fall back to the next configured provider. The soft monthly limit suppresses lower-tier work; daily and monthly hard limits apply to all tiers. Native Anthropic and Google request protocols are not implemented; use an explicitly configured compatible gateway if desired.

An upper-bound cost reservation is committed before every paid request; timeouts remain charged conservatively. Model results store reported token counts and latency separately. Budget displays show reserved spend, not a provider invoice. This prevents an uncertain failed call from silently restoring spend capacity. Returned cost must be reconciled to invoices if precise billing is needed.

Provider calls have a 45-second timeout and 2,000-token output limit. The pipeline remains usable without AI, reporting missing research. Cost-aware task-specific model selection is rudimentary (ordered fallback rather than a trained routing policy). Secrets are excluded from dashboard and decision configuration snapshots.

# Model routing and budget controls

`AI_PROVIDERS` is a JSON list of compatible endpoints, in fallback order. Each requires `name`, `base_url`, `api_key_env`, `model`, `input_per_million`, `output_per_million`, and optionally `max_context` (conservative character limit). Configure provider-published prices in USD per million tokens. Keys are read from the environment or the root `.env`.

The deterministic layer uses no LLM. Research requests identify tier 1 triage, tier 2 analysis or tier 3 challenge. Unavailable or malformed responses fall back to the next configured provider. The soft monthly limit suppresses lower-tier work; daily and monthly hard limits apply to all tiers. Native Anthropic and Google request protocols are not implemented; use an explicitly configured compatible gateway if desired.

An upper-bound cost reservation is committed before every paid request; timeouts remain charged conservatively. Model results store reported token counts and latency separately. Budget displays show reserved spend, not a provider invoice. This prevents an uncertain failed call from silently restoring spend capacity. Returned cost must be reconciled to invoices if precise billing is needed.

Provider calls have a 45-second timeout and 2,000-token output limit. The pipeline remains usable without AI, reporting missing research. Cost-aware task-specific model selection is rudimentary (ordered fallback rather than a trained routing policy). Secrets are excluded from dashboard and decision configuration snapshots.


## Provider protocols and routing

Each provider may declare `protocol`: `compatible` (default), `anthropic`, or `gemini`. Configure a versioned base URL, model ID, key environment-variable name, and explicit current input/output prices. Native transports use [Anthropic Messages](https://platform.claude.com/docs/en/api/messages/create) or [Gemini generateContent](https://ai.google.dev/api/generate-content). Provider responses share the same citation-validated research schema and durable cost reservations.

Optional `tiers: [1, 2, 3]` restricts where a provider is eligible; list cheap triage providers before specialist/committee providers, using tier restrictions to prevent accidental frontier triage. Missing keys, unsupported tiers, failures, truncated results or invalid metadata do not silently count as completed research.

`ENABLED_AGENTS` is null (all 13) or a JSON array of role names. Bull and Bear remain mandatory. The enabled roles, provider identity/protocol and prompt version participate in cache invalidation. `ENABLED_HUNTERS` is null (all 12) or an explicit list; an empty list disables discovery while preserving incumbent evaluation.

Configured AI-assisted reviews require completed recent research for allocation eligibility. Incomplete incumbent research preserves the portfolio rather than causing an automatic liquidation. Without configured AI providers the app labels decisions `quant_only`; no AI completion is claimed.

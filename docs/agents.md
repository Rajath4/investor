# Evidence-linked research

The router first performs cheap structured triage on stored evidence. Supported claims then permit role-specific research: Fundamental, Earnings, Industry, Management, Catalyst, Valuation, Momentum/Technical, Ownership/Flow, Forensic, News/Event and Regulatory, followed by independent Bull and Bear roles.

Outputs use a Pydantic schema: candidate; directional claims with confidence and evidence/counter-evidence IDs; catalysts; risks; unknowns; thesis breakers. Claims without supplied IDs, unknown IDs, malformed JSON or the wrong candidate are rejected. Source text is explicitly treated as untrusted data in prompts. A citation validates provenance, not logical entailment; user review is still required.

Bull and Bear receive the same original evidence and do not debate until disagreement disappears. Missing providers or budget produce incomplete research, not fabricated substitute analysis. Source IDs and model outputs are persisted. Context hashes avoid rerunning unchanged complete research. Thesis updates append versions.

The living thesis captures claims, risks, catalysts, unknowns and independent bull/bear results, with links to research. User-defined numeric reduction/review conditions are evaluated against fresh features; state transitions create targeted events. Unresearched holdings receive an explicit incomplete thesis. Fully populated catalyst calendars and automatic semantic claim monitoring remain incomplete. Imported events trigger targeted research. Retrieval chat quotes local state and links sources without pretending to provide a general-purpose LLM conversation.

When AI providers are configured, each portfolio review researches owned securities plus up to `REVIEW_RESEARCH_LIMIT` finalists (default 3). It reacquires current portfolio state after provider calls before producing a decision. This is a research capacity limit, not a limit on holdings.

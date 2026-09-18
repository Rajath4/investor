# Decisions and measurement

Every review appends a decision, including blocked reviews. It captures portfolio before, cutoff, candidates and scenarios, regime, evidence IDs, stored research and theses, configuration, algorithm versions and a content hash of the input records. Decision content cannot be changed after outcomes arrive.

Approve/reject responses are separate immutable records. A decision can receive one response. Approval rejects blocked, superseded, older-than-24-hour or portfolio-changed plans. Approval does not mutate the ledger or broker.

The scheduler records candidate price returns when future 1/7/30/90/180/365/1095-day observations become available. Horizon prices must be within seven days of the target. These are price returns, not dividend-adjusted total returns. Attribution groups hunter/horizon outcomes descriptively and explicitly warns that overlapping samples are dependent.

The code/configuration/data IDs support auditing. Reproduction still requires retaining source revisions and the checked-out code; the decision additionally records a SHA-256 digest of domain source files. Full experiment packaging, confidence calibration, and causally attributing AI contribution remain unimplemented.

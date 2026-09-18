# Troubleshooting

- **API not connected:** start PostgreSQL, run `make migrate`, then start the API on 127.0.0.1:8000. The UI retries through its connection button.
- **Port 5432 busy:** change the Compose host port and `DATABASE_URL` together.
- **Groww sync failed:** verify entitlement, access-token validity and SDK compatibility. The app retains local portfolio history and records a failed sync. Reconcile successfully before allocation.
- **Quantity/cash mismatch:** import the actual missing transactions, fees, dividends or cash flows. Do not create a balancing contribution to hide unknown investment performance. Pending delivery, pledged stock or open intraday/derivative positions can require broker-side clarification.
- **No candidates:** freshness, liquidity, source evidence or return sample counts may be insufficient. Data absence does not justify lowering thresholds just to get a trade.
- **No AI research:** configure a compatible provider and explicit pricing, verify the named key, inspect budget reservations and import evidence. Incomplete runs are visible and can be retried.
- **No TWRR:** historical cash flows occurred without complete boundary quotes. XIRR may still be available. Import the genuine missing observations; do not fabricate marks.
- **Backtest stops:** fix missing held-security observations or provide explicit delisting recovery/corporate actions. This is intended fail-closed behavior.
- **Scheduler did not run overnight:** local execution requires the API process and awake computer. It resumes due checks on the next polling interval.
- **Build socket failure:** the package scripts use webpack to avoid sandbox restrictions on Turbopack worker sockets.
- **Record cannot be edited:** all data is append-only. Use a new revision with genuine publication metadata, or add a correcting real ledger event. Database-owner edits undermine audit guarantees.

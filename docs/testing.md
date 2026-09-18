# Testing

Run `make test` for Python tests, TypeScript validation and frontend formatting-unit tests. Run `cd apps/web && npm run build` for the production build. `npm run test:e2e` runs Playwright against an isolated temporary API database.

The Python suite covers cash-flow accounting, FIFO realization, splits, overdrafts, idempotency, TWRR/XIRR, source revisions, strict temporal filtering, database immutability, features, missing history, switching costs, tax estimates, cash allocation, reviews, approval, reconciliation, model citations/budget reservations, next-open backtests, scheduler idempotency and HTTP origin checks.

Synthetic securities are named as test fixtures and exist only in isolated databases. The production database starts empty. No live Groww or paid AI calls are used in tests.

Playwright needs Chromium (`npx playwright install chromium`). For an already installed compatible binary, set `PLAYWRIGHT_CHROMIUM_EXECUTABLE` to its absolute executable path. Tests cover opening capital, blocked reviews, journal, empty opportunity state and grounded chat, plus sourced import/research/manual approval flows.

Use `TEST_POSTGRES_URL` for optional real PostgreSQL transaction/immutability checks. Never point tests that reset schemas at a portfolio database; the included PostgreSQL smoke test uses rolled-back transactions and does not erase existing records.

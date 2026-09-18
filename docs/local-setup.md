# Local setup

Run the root README's five setup commands. The default PostgreSQL database is `maximum_delta` on localhost:5432. Docker's named volume preserves data across restarts. Do not run `docker compose down -v` unless intentionally deleting your data.

The backend reads root `.env`. The frontend's default proxy uses port 8000; if changing it, export `API_ORIGIN` before launching the frontend or put it in `apps/web/.env.local`. API origin controls permit default localhost ports only.

`make dev` starts both processes; Ctrl-C stops the API and frontend. Start them separately for debugging:

```sh
.venv/bin/uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
cd apps/web && npm run dev
```

For an explicitly selected lightweight local database, set `DATABASE_URL=sqlite:////absolute/path/delta.db`. PostgreSQL is the default and required for concurrent production use. SQLite is primarily a deterministic test option.

`REVIEW_FREQUENCY` supports daily, weekly, fortnightly, monthly (30-day interval), custom, auto. `REVIEW_HOURS` configures custom intervals. Scheduling requires a running API and awake computer; no cloud wakeup is installed. `SCHEDULER_ENABLED=false` disables it. Auto tightens review frequency to daily after new events.

Do not paste credentials into chat or browser forms. Store `GROWW_ACCESS_TOKEN` and model keys in the local ignored `.env`. Restart after changing configuration.

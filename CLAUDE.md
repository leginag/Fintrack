# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Self-hosted family ETF portfolio tracker: FastAPI + SQLite backend with a
scheduled yfinance data pipeline, Preact + Chart.js PWA frontend, shipped as a
single Docker image for a Synology NAS. Display currency is EUR only.

## Commands

```bash
# One-time setup
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements-dev.txt
cd frontend && npm install

# Backend tests (no network needed — yfinance is monkeypatched via fixtures)
cd backend && ../.venv/bin/python -m pytest tests/ -q
cd backend && ../.venv/bin/python -m pytest tests/test_api.py::test_portfolio_summary_pnl -q  # single test

# Run locally
cd backend && ../.venv/bin/uvicorn app.main:app --reload   # API on :8000
cd frontend && npm run dev                                  # Vite on :5173, proxies /api to :8000

# Frontend production build (output served by FastAPI from backend/../static or STATIC_DIR)
cd frontend && npm run build

# Probe real Yahoo Finance responses for tickers (needs internet; not run in CI)
cd backend && ../.venv/bin/python tests/smoke_yfinance.py WEBN.DE SPYI.DE
```

CI (`.github/workflows/ci.yml`) runs pytest + the frontend build, then
publishes a multi-arch Docker image to `ghcr.io/leginag/fintrack`.

## Architecture

**Data flow:** APScheduler jobs (in-process, `services/scheduler.py`) call
service functions → services fetch via `services/yf_client.py` → results are
upserted into SQLite → API routers read only from SQLite. The UI never
triggers a synchronous Yahoo fetch except when adding an ETF or an on-demand
benchmark ticker in `/api/compare`.

**Hard rules the design relies on:**

- **All yfinance access goes through `backend/app/services/yf_client.py`.**
  Nothing else imports yfinance. Its functions either return clean data or
  raise `YFError`/`TickerNotFound`; they never touch the database.
- **Last-good caching is structural.** A failed fetch must never delete or
  overwrite cached rows (`quotes`, `price_history`, `holdings`, ...) and never
  propagate an exception to a request handler. Timestamps (`fetched_at`) drive
  "as of" badges in the UI.
- **Every job run records a `fetch_log` row** via
  `services/joblog.record_job` — this powers Settings → Data refresh. Jobs are
  plain functions in `JOBS` (`services/scheduler.py`); the scheduler and the
  manual `POST /api/admin/refresh` endpoint call the same functions, guarded
  by per-job locks.
- **Weights are stored as percentages** (4.4 = 4.4%), not fractions. yfinance
  returns fractions; `yf_client` converts.

**Portfolio math** (`services/analytics.py`): the portfolio value series is
*reconstructed* on demand from `price_history` × cumulative shares by
`purchase_date` (forward-filling closes), so history is retroactively correct
when lots are added later. `portfolio_snapshots` is only a convenience cache.
Value/history series get the latest cached quote appended as a live "today"
point when it is fresher than the last daily close.

**Owners:** people live in `owners`; ownership is per lot (`lots.owner_id`),
never per ETF, because two people can hold the same fund and share its cached
prices. `NULL` means unassigned: counted for everyone, for no single person, and
surfaced in the UI rather than guessed. `/api/portfolio/*` (except `overlap`)
takes `?owner=<id>`; load lots through `analytics._load_lots` so the filter is
applied. This is a view filter, not access control. ETF removal is refused while
it would hide another person's lots.

**History backfill** is tracked per ETF (`etfs.history_backfilled`); the daily
history job retries the full `period="max"` backfill until it succeeds and
only then switches to incremental 5-day updates. Never assume history is
complete just because rows exist.

**Holdings/geo data:** Yahoo rarely has geographic weights for UCITS ETFs.
`services/fundsdata.py` merges yfinance data with a hand-editable override
file (`DATA_DIR/overrides/holdings.json`, format documented in
`overrides/holdings.example.json`); an override section wins per-section and
rows carry `source` = `yfinance` | `override`.

**Benchmark tickers** for `/api/compare` are cached as `etfs` rows with
`active=0` — most queries must filter `WHERE active=1`. ETF deletion is a
soft-delete (`active=0`) that keeps lots and history.

**Auth:** optional shared password (`FINTRACK_PASSWORD`; unset = auth off),
enforced by `AuthMiddleware` on `/api/*` except `PUBLIC_PATHS`, with signed
cookies (itsdangerous). The static SPA shell is always served.

**Frontend** (`frontend/src/`): hash routing (`#/`, `#/etf/:id`, ...) plus
`vite base: './'` plus *relative* fetch URLs (`api/...`, never `/api/...`) —
all three are required to stay reverse-proxy/sub-path safe. Views live in
`views/`, shared pieces in `components.jsx`; all Chart.js setup and theme
token reading is centralized in `charts.js`. Theme tokens are CSS custom
properties in `theme.css` (light default, `[data-theme='dark']` overrides);
charts re-render on the `themechange` window event. The selected person is kept
in `localStorage`, and views remount when it changes.

**Tests** (`backend/tests/`): `conftest.py` provides `client` (TestClient on a
temp DB, scheduler disabled) and `fake_yf` (monkeypatched yf_client with
deterministic prices). CI must stay network-free — anything touching real
Yahoo belongs in `smoke_yfinance.py`.

**Docker:** everything is baked into the image at build time; the container
must not download anything at startup (Synology DNS issues — its only outbound
traffic is Yahoo fetches at runtime). `docker/entrypoint.sh` handles
PUID/PGID: chowns `/data` as root, then drops privileges via gosu.

# Fintrack — Family ETF Portfolio Tracker

A small self-hosted web app so the family can follow the household's ETF
investments without logging into the broker. Runs as a single Docker container
on a Synology NAS; installable on phones as an app (PWA).

**What it does**

- Track any ETFs by Yahoo Finance ticker (e.g. `WEBN.DE`, `SPYI.DE`) — added
  and removed in the app.
- Enter purchase lots (shares, buy price, date) in the app.
- Keep each person's investments apart: every lot has an owner, and a switch at
  the top shows one person's portfolio or everyone's combined.
- Current price, estimated P&L per lot / per ETF / total, day change.
- Historical price charts (1M / 6M / 1Y / max) and a portfolio value-over-time
  chart with the invested amount overlaid.
- Top-10 holdings with weights, geographic distribution and sectors per ETF.
- Whole-portfolio allocation donut, combined geographic exposure, and overlap
  analysis between any two tracked ETFs.
- Benchmark comparison: any tracked ETF vs any Yahoo ticker, indexed % return.
- Light/dark theme, mobile-first layout, offline-capable (shows last-known
  data with "as of" timestamps).
- Optional shared family password.

Prices are **not live**: they refresh every 2 hours on trading days (Xetra
hours by default), daily history after close, holdings weekly — plus a
"Refresh now" button in Settings. All data comes from Yahoo Finance via the
free `yfinance` library; the app always keeps and shows the last good data if
a fetch fails.

---

## Deploying on a Synology NAS

Prerequisites: Container Manager (DSM 7.2+) or Docker package installed.

1. **Create the data folder** — in File Station create
   `/volume2/docker/fintrack/data` (or via SSH:
   `mkdir -p /volume2/docker/fintrack/data`).

2. **Find your user/group id** — SSH into the NAS and run `id <your-user>`.
   Typical values are `uid=1026` and `gid=100 (users)`.

3. **Create the project** — Container Manager → *Project* → *Create*, name it
   `fintrack`, set the path to `/volume2/docker/fintrack`, and paste
   [`docker-compose.yml`](docker-compose.yml). Adjust:
   - `PUID` / `PGID` to the values from step 2 (the container fixes file
     ownership on `/data` at startup and then drops root),
   - `FINTRACK_PASSWORD` to your family password (or remove the line for no
     login — fine if the NAS is LAN-only),
   - the port if `7117` is taken.

4. **Deploy.** The image `ghcr.io/leginag/fintrack:latest` is pulled once from
   GitHub Container Registry; everything is baked into the image, so the
   container downloads nothing at startup. Open `http://<nas-ip>:7117`.

5. **First data** — go to *Settings*, add your tickers (e.g. `WEBN.DE`,
   `SPYI.DE`), then open an ETF and add your purchase lots. Prices, full price
   history and holdings are fetched immediately when an ETF is added.

6. **Separate people (optional)**: under *Settings → People* add a name for
   each person (and e.g. "Joint" for shared investments). New lots then need an
   owner. Lots entered earlier are listed on the home page until you assign
   them. This keeps holdings apart but not private: everyone who can open the
   app can see and edit all lots.

7. **On the phones** — open the URL in the browser and "Add to Home Screen"
   to install it as an app.

**Updating:** Container Manager → Project → *Action* → *Pull* then rebuild.
The database lives on the mounted volume and survives updates.

### If price updates fail with DNS errors

The container needs to reach `query1.finance.yahoo.com` (and other Yahoo
hosts) for price updates — that is its only outbound traffic. If the *Data
refresh* table in Settings shows name-resolution errors, give the container
explicit DNS servers by uncommenting the `dns:` block in the compose file.

### If price history is incomplete

The full history is downloaded automatically when an ETF is added and retried
daily until it succeeds. If Yahoo keeps refusing (or you want data from
another source), import it manually: on the ETF's page press **Import CSV**
under the price chart. It accepts the Yahoo Finance "Historical Data"
download (finance.yahoo.com → your ticker → *Historical Data* → *Download*)
as well as German exports (ariva.de, boerse-frankfurt.de — semicolons,
`03.06.2024` dates and decimal commas are handled). Only the date and close
columns are used; re-importing overlapping dates is safe.

### Geographic distribution data

Yahoo provides prices, top holdings and sectors, but usually **no geographic
weights for European UCITS ETFs**. Fintrack reads those from a hand-editable
file on the volume: `/volume2/docker/fintrack/data/overrides/holdings.json`.
A documented example with starter values for WEBN/SPYI (from the issuer
factsheets) is placed at `data/overrides/holdings.example.json` on first run —
copy it to `holdings.json`, adjust to the current factsheet, and hit *Refresh
holdings* in Settings. Overrides win over Yahoo data per section
(`top_holdings`, `geo`, `sectors`) and are marked with an "override" source
badge in the UI.

---

## Configuration (environment variables)

| Variable | Default | Purpose |
|---|---|---|
| `FINTRACK_PASSWORD` | *(empty)* | Shared family password; empty disables login |
| `FINTRACK_SECRET` | auto-generated in `/data` | Session-cookie signing key |
| `PUID` / `PGID` | `1000` / `1000` | Owner of files on the `/data` volume |
| `TZ` | `Europe/Berlin` | Scheduler timezone (Xetra hours) |
| `FINTRACK_QUOTES_INTERVAL_HOURS` | `2` | Quote refresh cadence on trading days |
| `FINTRACK_MARKET_OPEN_HOUR` / `..._CLOSE_HOUR` | `9` / `18` | Trading window for quote refreshes |

---

## Development

```bash
# Backend (Python 3.11+)
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements-dev.txt
cd backend && ../.venv/bin/python -m pytest tests/ -q      # tests (no network)
../.venv/bin/uvicorn app.main:app --reload                  # API on :8000

# Frontend
cd frontend && npm install && npm run dev                   # Vite on :5173, proxies /api

# Check what Yahoo really returns for your tickers (needs internet)
cd backend && ../.venv/bin/python tests/smoke_yfinance.py WEBN.DE SPYI.DE
```

The GitHub Actions workflow runs the tests and publishes a multi-arch
(amd64 + arm64) image to `ghcr.io/leginag/fintrack` on every push to `main`.

### Architecture

- **Backend** — FastAPI + SQLite (WAL) on `/data/fintrack.db`. APScheduler
  inside the app process: quotes 2-hourly on trading days, daily close
  history at 18:30, portfolio snapshot at 18:45, holdings weekly (Sunday).
  Every job outcome is recorded in a `fetch_log` table (visible in Settings);
  failed fetches never overwrite cached data.
- **Frontend** — Preact + Chart.js, built with Vite, served as static files
  by the backend. Hash routing and relative URLs keep it working behind any
  reverse-proxy sub-path.
- **Auth** — optional shared password, signed session cookie (30 days).

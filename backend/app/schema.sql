PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS etfs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL DEFAULT '',
    currency TEXT NOT NULL DEFAULT 'EUR',
    added_at TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    history_backfilled INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS owners (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS lots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    etf_id INTEGER NOT NULL REFERENCES etfs(id),
    shares REAL NOT NULL,
    purchase_price REAL NOT NULL,
    purchase_date TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    owner_id INTEGER REFERENCES owners(id)  -- NULL = not assigned to a person yet
);

CREATE TABLE IF NOT EXISTS quotes (
    etf_id INTEGER PRIMARY KEY REFERENCES etfs(id),
    price REAL NOT NULL,
    prev_close REAL,
    fetched_at TEXT NOT NULL,
    market_time TEXT
);

CREATE TABLE IF NOT EXISTS price_history (
    etf_id INTEGER NOT NULL REFERENCES etfs(id),
    date TEXT NOT NULL,
    close REAL NOT NULL,
    PRIMARY KEY (etf_id, date)
);

CREATE TABLE IF NOT EXISTS portfolio_snapshots (
    date TEXT PRIMARY KEY,
    total_value REAL NOT NULL,
    total_cost REAL NOT NULL,
    detail_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS holdings (
    etf_id INTEGER NOT NULL REFERENCES etfs(id),
    symbol TEXT NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    weight REAL NOT NULL,
    rank INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT 'yfinance',
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (etf_id, symbol)
);

CREATE TABLE IF NOT EXISTS geo_weights (
    etf_id INTEGER NOT NULL REFERENCES etfs(id),
    region TEXT NOT NULL,
    weight REAL NOT NULL,
    source TEXT NOT NULL DEFAULT 'yfinance',
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (etf_id, region)
);

CREATE TABLE IF NOT EXISTS sector_weights (
    etf_id INTEGER NOT NULL REFERENCES etfs(id),
    sector TEXT NOT NULL,
    weight REAL NOT NULL,
    source TEXT NOT NULL DEFAULT 'yfinance',
    fetched_at TEXT NOT NULL,
    PRIMARY KEY (etf_id, sector)
);

CREATE TABLE IF NOT EXISTS fetch_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job TEXT NOT NULL,
    status TEXT NOT NULL,
    message TEXT NOT NULL DEFAULT '',
    started_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_lots_etf ON lots(etf_id);
CREATE INDEX IF NOT EXISTS idx_history_etf_date ON price_history(etf_id, date);
CREATE INDEX IF NOT EXISTS idx_fetch_log_job ON fetch_log(job, id);

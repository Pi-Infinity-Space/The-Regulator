CREATE TABLE IF NOT EXISTS envelopes (
  id TEXT PRIMARY KEY,
  tenant TEXT NOT NULL,
  hard_cap_usd TEXT NOT NULL,
  spent_usd TEXT NOT NULL DEFAULT '0',
  reserved_usd TEXT NOT NULL DEFAULT '0',
  version INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS reservations (
  id TEXT PRIMARY KEY,
  envelope_id TEXT NOT NULL,
  amount_usd TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  state TEXT NOT NULL CHECK (state IN ('open','debited','released','expired'))
);

CREATE TABLE IF NOT EXISTS ledger_entries (
  id TEXT PRIMARY KEY,
  envelope_id TEXT NOT NULL,
  debit_account TEXT NOT NULL,
  credit_account TEXT NOT NULL,
  amount_usd TEXT NOT NULL,
  kind TEXT NOT NULL,
  created_at TEXT NOT NULL,
  reservation_id TEXT
);

CREATE TABLE IF NOT EXISTS metering_events (
  id TEXT PRIMARY KEY,
  tenant TEXT NOT NULL,
  envelope_id TEXT NOT NULL,
  call_id TEXT,
  input_tokens INTEGER NOT NULL DEFAULT 0,
  output_tokens INTEGER NOT NULL DEFAULT 0,
  cost_usd TEXT NOT NULL,
  latency_ms INTEGER NOT NULL,
  provider TEXT NOT NULL,
  model TEXT NOT NULL,
  created_at TEXT NOT NULL
);

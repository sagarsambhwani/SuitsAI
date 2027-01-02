-- SuitsAI Phase 29B job bridge schema for Cloudflare D1 (suitsai-jobs-db / binding: JOBS_DB)
-- Zero-billing design: no R2, no Queue. Temporary PDFs and reports are chunked <= 512 KB per row.

CREATE TABLE IF NOT EXISTS storage_budget (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  active_pdf_bytes INTEGER NOT NULL DEFAULT 0 CHECK (active_pdf_bytes >= 0),
  active_pdf_jobs INTEGER NOT NULL DEFAULT 0 CHECK (active_pdf_jobs >= 0),
  used_report_bytes INTEGER NOT NULL DEFAULT 0 CHECK (used_report_bytes >= 0),
  max_pdf_bytes INTEGER NOT NULL DEFAULT 250000000,
  max_pdf_jobs INTEGER NOT NULL DEFAULT 15,
  max_report_bytes INTEGER NOT NULL DEFAULT 150000000,
  updated_at INTEGER NOT NULL
);

INSERT OR IGNORE INTO storage_budget (
  id, active_pdf_bytes, active_pdf_jobs, used_report_bytes,
  max_pdf_bytes, max_pdf_jobs, max_report_bytes, updated_at
) VALUES (1, 0, 0, 0, 250000000, 15, 150000000, 0);

CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY,
  owner TEXT NOT NULL,
  idempotency_key TEXT,
  title TEXT NOT NULL,
  approved_public_only INTEGER NOT NULL CHECK (approved_public_only = 1),
  state TEXT NOT NULL CHECK (
    state IN ('uploading', 'queued', 'leased', 'running', 'completed', 'failed', 'expired', 'cancelled')
  ),
  stage TEXT,
  rule_size INTEGER NOT NULL CHECK (rule_size BETWEEN 1 AND 8000000),
  rule_sha256 TEXT NOT NULL CHECK (length(rule_sha256) = 64),
  rule_chunks INTEGER NOT NULL CHECK (rule_chunks >= 1),
  policy_size INTEGER NOT NULL CHECK (policy_size BETWEEN 1 AND 8000000),
  policy_sha256 TEXT NOT NULL CHECK (length(policy_sha256) = 64),
  policy_chunks INTEGER NOT NULL CHECK (policy_chunks >= 1),
  reserved_pdf_bytes INTEGER NOT NULL DEFAULT 0 CHECK (reserved_pdf_bytes >= 0),
  attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
  max_attempts INTEGER NOT NULL DEFAULT 3 CHECK (max_attempts BETWEEN 1 AND 10),
  worker_id TEXT,
  lease_token_hash TEXT,
  lease_expires_at INTEGER,
  report_size INTEGER,
  report_sha256 TEXT,
  report_chunks INTEGER,
  report_bytes_charged INTEGER NOT NULL DEFAULT 0 CHECK (report_bytes_charged >= 0),
  error_code TEXT,
  error_message TEXT,
  expires_at INTEGER NOT NULL,
  upload_expires_at INTEGER NOT NULL,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL,
  completed_at INTEGER
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_owner_idempotency
  ON jobs(owner, idempotency_key)
  WHERE idempotency_key IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_jobs_state_created
  ON jobs(state, created_at);

CREATE INDEX IF NOT EXISTS idx_jobs_owner_created
  ON jobs(owner, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_jobs_expires
  ON jobs(expires_at);

CREATE INDEX IF NOT EXISTS idx_jobs_lease
  ON jobs(lease_expires_at)
  WHERE state IN ('leased', 'running');

CREATE TABLE IF NOT EXISTS pdf_chunks (
  job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
  side TEXT NOT NULL CHECK (side IN ('rule', 'policy')),
  chunk_index INTEGER NOT NULL CHECK (chunk_index >= 0),
  size_bytes INTEGER NOT NULL CHECK (size_bytes BETWEEN 1 AND 524288),
  sha256 TEXT NOT NULL CHECK (length(sha256) = 64),
  data BLOB NOT NULL,
  created_at INTEGER NOT NULL,
  PRIMARY KEY (job_id, side, chunk_index)
);

CREATE TABLE IF NOT EXISTS report_chunks (
  job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
  attempt INTEGER NOT NULL CHECK (attempt >= 1),
  chunk_index INTEGER NOT NULL CHECK (chunk_index >= 0),
  size_bytes INTEGER NOT NULL CHECK (size_bytes BETWEEN 1 AND 524288),
  sha256 TEXT NOT NULL CHECK (length(sha256) = 64),
  data BLOB NOT NULL,
  created_at INTEGER NOT NULL,
  PRIMARY KEY (job_id, attempt, chunk_index)
);

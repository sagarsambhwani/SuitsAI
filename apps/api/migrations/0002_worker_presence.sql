-- Optional lightweight worker presence column on existing storage_budget singleton row.
-- Zero new tables, zero extra infrastructure. Updated when the laptop poller calls /v1/worker/claim.

ALTER TABLE storage_budget ADD COLUMN worker_last_seen_at INTEGER;

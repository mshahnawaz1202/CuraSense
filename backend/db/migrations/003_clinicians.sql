-- =============================================================================
-- 003_clinicians.sql — clinician accounts for the auth layer.
--
-- Added after the 40% four-table schema at the project owner's request (the
-- Phase 15 auth scope). DDL matches Login_singup.txt exactly; IF NOT EXISTS
-- keeps the migration runner's re-apply behaviour idempotent.
--
-- Notes
--   * email is stored lower-cased by the API, so the UNIQUE constraint is
--     effectively case-insensitive for all rows written through the app.
--   * password_hash holds a bcrypt hash (cost 12); plaintext is never stored.
--   * full_name is intentionally nullable — signup may omit it.
-- =============================================================================

CREATE TABLE IF NOT EXISTS clinicians (
    clinician_id  SERIAL PRIMARY KEY,
    email         VARCHAR(255) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    full_name     VARCHAR(255),
    created_at    TIMESTAMP NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE  clinicians IS 'Clinician accounts (Phase 15 auth scope).';
COMMENT ON COLUMN clinicians.password_hash IS 'bcrypt hash, cost 12 — never the plaintext password.';

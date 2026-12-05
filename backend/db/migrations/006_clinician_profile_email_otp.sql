-- =============================================================================
-- 006_clinician_profile_email_otp.sql
--
-- Adds the state needed for the editable clinician profile and the verified
-- email-change flow:
--   * pending_email / pending_full_name hold an in-flight change until the
--     one-time code sent to the new address is verified.
--   * email_otp_hash stores only a bcrypt hash of the six-digit code.
--   * email_otp_expires_at and email_otp_attempts bound the code's lifetime and
--     how many guesses are accepted.
--   * email_otp_sent_at powers the resend cooldown.
--
-- The migration runner re-applies every file, so each statement is idempotent.
-- =============================================================================

ALTER TABLE clinicians
    ADD COLUMN IF NOT EXISTS pending_email TEXT,
    ADD COLUMN IF NOT EXISTS pending_full_name TEXT,
    ADD COLUMN IF NOT EXISTS email_otp_hash TEXT,
    ADD COLUMN IF NOT EXISTS email_otp_expires_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS email_otp_attempts INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS email_otp_sent_at TIMESTAMPTZ;

COMMENT ON COLUMN clinicians.pending_email IS
    'New email address awaiting one-time-code verification.';
COMMENT ON COLUMN clinicians.pending_full_name IS
    'Optional full-name change saved with the pending email change.';
COMMENT ON COLUMN clinicians.email_otp_hash IS
    'Bcrypt hash of the six-digit email verification code.';
COMMENT ON COLUMN clinicians.email_otp_expires_at IS
    'Expiry instant for the pending email verification code.';
COMMENT ON COLUMN clinicians.email_otp_attempts IS
    'Incorrect code attempts for the current pending email change.';
COMMENT ON COLUMN clinicians.email_otp_sent_at IS
    'When the current verification code was sent (used for the resend cooldown).';

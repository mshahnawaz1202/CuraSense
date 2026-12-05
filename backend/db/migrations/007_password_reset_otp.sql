-- =============================================================================
-- 007_password_reset_otp.sql
--
-- State for the unauthenticated "Forgot password" flow: a six-digit code is
-- emailed to the account address, then a short-lived reset token authorises the
-- new password. Kept separate from the email-change OTP columns in 006 so both
-- flows can be in flight without interfering.
--
-- The migration runner re-applies every file, so each statement is idempotent.
-- =============================================================================

ALTER TABLE clinicians
    ADD COLUMN IF NOT EXISTS password_reset_otp_hash TEXT,
    ADD COLUMN IF NOT EXISTS password_reset_otp_expires_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS password_reset_otp_attempts INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS password_reset_otp_sent_at TIMESTAMPTZ;

COMMENT ON COLUMN clinicians.password_reset_otp_hash IS
    'Bcrypt hash of the forgotten-password six-digit code.';
COMMENT ON COLUMN clinicians.password_reset_otp_expires_at IS
    'Expiry instant for the forgotten-password code.';
COMMENT ON COLUMN clinicians.password_reset_otp_attempts IS
    'Incorrect code attempts for the current forgotten-password request.';
COMMENT ON COLUMN clinicians.password_reset_otp_sent_at IS
    'When the forgotten-password code was sent (resend cooldown).';

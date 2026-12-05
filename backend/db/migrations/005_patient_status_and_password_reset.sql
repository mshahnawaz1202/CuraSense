-- =============================================================================
-- 005_patient_status_and_password_reset.sql
--
-- Two additive changes requested by the current dashboard iteration:
--   1. A clinician-editable patient status shown in the dashboard table and the
--      patient/recommendation view.
--   2. Daily attempt tracking for the reset-password flow. The API allows at
--      most two incorrect old-password attempts per calendar day per account.
--
-- Both columns are nullable/defaulted so existing rows keep working. The
-- migration runner re-applies every file, so each statement must stay
-- idempotent.
-- =============================================================================

ALTER TABLE patient
    ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'Stable';

COMMENT ON COLUMN patient.status IS
    'Clinician-editable patient status (Stable, Monitoring, Critical, Discharged).';

ALTER TABLE clinicians
    ADD COLUMN IF NOT EXISTS failed_reset_attempts INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS reset_attempt_date DATE;

COMMENT ON COLUMN clinicians.failed_reset_attempts IS
    'Incorrect old-password attempts for reset_attempt_date.';
COMMENT ON COLUMN clinicians.reset_attempt_date IS
    'Calendar date the reset-password attempt counter belongs to.';

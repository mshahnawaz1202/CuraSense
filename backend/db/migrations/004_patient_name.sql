-- =============================================================================
-- 004_patient_name.sql — human-readable patient name.
--
-- The 40% milestone identified patients by source id alone. The clinician
-- workflow now records a display name alongside the source id so the dashboard
-- and the per-patient sidebar can show who the record belongs to.
-- Idempotent: the migration runner re-applies every file.
-- =============================================================================

ALTER TABLE patient
    ADD COLUMN IF NOT EXISTS full_name TEXT;

COMMENT ON COLUMN patient.full_name IS 'Clinician-facing display name; optional.';

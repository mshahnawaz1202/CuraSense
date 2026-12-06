-- =============================================================================
-- 008_patient_owner.sql — per-clinician patient ownership.
--
-- Every patient belongs to exactly one clinician account. All patient reads and
-- writes are filtered by clinician_id in backend/app/repository.py, so a new
-- account starts with an empty dashboard and never sees another account's
-- patients. Idempotent, like the earlier migrations.
--
-- Data decision (Option B): the pre-ownership rows were disposable demo/test
-- data, so they were deleted before this migration ran. The database contained
-- zero patient rows when clinician_id became NOT NULL; the backfill below only
-- exists to keep the migration safe if it is ever replayed on an older copy.
-- =============================================================================

ALTER TABLE patient
    ADD COLUMN IF NOT EXISTS clinician_id INTEGER;

-- Existing rows (pre-multi-tenancy demo data) belong to the oldest account.
UPDATE patient
SET clinician_id = (
    SELECT clinician_id FROM clinicians ORDER BY clinician_id LIMIT 1
)
WHERE clinician_id IS NULL;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM patient WHERE clinician_id IS NULL) THEN
        ALTER TABLE patient ALTER COLUMN clinician_id SET NOT NULL;
    END IF;
END $$;

ALTER TABLE patient
    DROP CONSTRAINT IF EXISTS patient_clinician_id_fkey;

ALTER TABLE patient
    ADD CONSTRAINT patient_clinician_id_fkey
    FOREIGN KEY (clinician_id) REFERENCES clinicians (clinician_id)
    ON DELETE CASCADE;

CREATE INDEX IF NOT EXISTS patient_clinician_id_idx
    ON patient (clinician_id);

COMMENT ON COLUMN patient.clinician_id
    IS 'Owning clinician account; every patient query is scoped by this column.';

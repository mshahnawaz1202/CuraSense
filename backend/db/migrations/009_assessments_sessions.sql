-- =============================================================================
-- 009_assessments_sessions.sql — 100% milestone records.
--
-- Additive and idempotent, so the runner can re-apply it. Nothing here removes
-- or rewrites an existing identifier, state or recommendation.
--
-- New records
--   clinician_session            server-side login session (FR-48, NFR-24)
--   recommendation_safety        stored safety assessment (FR-13–15)
--   recommendation_uncertainty   confidence + OOD assessment (FR-16–18)
--   recommendation_explanation   grouped SHAP explanation (FR-19–20)
--   recommendation_alternative   ranked counterfactual actions (FR-21–22)
--   recommendation_assessment    per-recommendation completion state (FR-31)
--   simulation_run / _step       persisted rollouts (FR-23–27)
--   model_evaluation_run         offline policy metrics (FR-41–42, NFR-12)
--
-- Existing tables gain nullable/defaulted columns only. Older rows keep their
-- identifiers and are reported as "legacy" rather than being back-filled with
-- invented results.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Clinician sessions. The JWT carries the session id; the row is the authority
-- for revocation and inactivity expiry.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS clinician_session (
    session_id       UUID        NOT NULL,
    clinician_id     BIGINT      NOT NULL,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_activity_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at       TIMESTAMPTZ NOT NULL,
    revoked_at       TIMESTAMPTZ,

    CONSTRAINT clinician_session_pkey PRIMARY KEY (session_id),
    CONSTRAINT clinician_session_clinician_fkey
        FOREIGN KEY (clinician_id) REFERENCES clinicians (clinician_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS clinician_session_clinician_idx
    ON clinician_session (clinician_id, expires_at DESC);

COMMENT ON TABLE clinician_session IS
    'Server-side login session; revoked on logout and expired after inactivity (FR-48, NFR-24).';

-- -----------------------------------------------------------------------------
-- Assessment / model-reference columns on existing rows.
-- -----------------------------------------------------------------------------
ALTER TABLE patient_state_record
    ADD COLUMN IF NOT EXISTS observed_features JSONB NOT NULL DEFAULT '{}'::jsonb;

COMMENT ON COLUMN patient_state_record.observed_features IS
    'Per-feature observed flag, e.g. {"map_value": true, "lactate": false}. Missing values are imputed with the training rule and flagged here (NFR-04).';

ALTER TABLE treatment_recommendation_record
    ADD COLUMN IF NOT EXISTS model_version TEXT,
    ADD COLUMN IF NOT EXISTS candidate_action_id INTEGER,
    ADD COLUMN IF NOT EXISTS selection_reason TEXT,
    ADD COLUMN IF NOT EXISTS assessment_status TEXT NOT NULL DEFAULT 'legacy';

ALTER TABLE treatment_recommendation_record
    DROP CONSTRAINT IF EXISTS treatment_recommendation_record_candidate_action_fkey;

ALTER TABLE treatment_recommendation_record
    ADD CONSTRAINT treatment_recommendation_record_candidate_action_fkey
    FOREIGN KEY (candidate_action_id) REFERENCES treatment_action_record (action_id);

ALTER TABLE treatment_recommendation_record
    DROP CONSTRAINT IF EXISTS treatment_recommendation_record_assessment_status_check;

ALTER TABLE treatment_recommendation_record
    ADD CONSTRAINT treatment_recommendation_record_assessment_status_check
    CHECK (assessment_status IN ('legacy', 'pending', 'complete', 'partial', 'failed'));

-- -----------------------------------------------------------------------------
-- Safety result (one per recommendation).
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS recommendation_safety (
    recommendation_id          BIGINT      NOT NULL,
    status                     TEXT        NOT NULL,
    is_safe                    BOOLEAN     NOT NULL,
    rule_version               TEXT        NOT NULL,
    baseline_source            TEXT        NOT NULL,
    baseline_iv_fluid_level    SMALLINT,
    baseline_vasopressor_level SMALLINT,
    max_level_jump             SMALLINT    NOT NULL,
    candidate_action_id        INTEGER     NOT NULL,
    selected_action_id         INTEGER     NOT NULL,
    decision                   TEXT        NOT NULL,
    flag_reason                TEXT,
    created_at                 TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT recommendation_safety_pkey PRIMARY KEY (recommendation_id),
    CONSTRAINT recommendation_safety_recommendation_fkey
        FOREIGN KEY (recommendation_id)
        REFERENCES treatment_recommendation_record (recommendation_id) ON DELETE CASCADE,
    CONSTRAINT recommendation_safety_candidate_fkey
        FOREIGN KEY (candidate_action_id) REFERENCES treatment_action_record (action_id),
    CONSTRAINT recommendation_safety_selected_fkey
        FOREIGN KEY (selected_action_id) REFERENCES treatment_action_record (action_id),
    CONSTRAINT recommendation_safety_status_check
        CHECK (status IN ('safe', 'flagged', 'unavailable')),
    CONSTRAINT recommendation_safety_baseline_check
        CHECK (baseline_source IN ('previous_recommendation', 'none')),
    CONSTRAINT recommendation_safety_decision_check
        CHECK (decision IN ('kept', 'replaced', 'no_baseline'))
);

-- -----------------------------------------------------------------------------
-- Confidence / OOD result (one per recommendation).
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS recommendation_uncertainty (
    recommendation_id  BIGINT           NOT NULL,
    confidence_score   DOUBLE PRECISION NOT NULL,
    confidence_method  TEXT             NOT NULL,
    confidence_scale   DOUBLE PRECISION,
    q_margin           DOUBLE PRECISION,
    ood_flag           BOOLEAN          NOT NULL,
    ood_score          DOUBLE PRECISION NOT NULL,
    ood_threshold      DOUBLE PRECISION NOT NULL,
    reference_version  TEXT             NOT NULL,
    missing_features   TEXT[]           NOT NULL DEFAULT '{}',
    imputed_features   TEXT[]           NOT NULL DEFAULT '{}',
    details            JSONB            NOT NULL DEFAULT '{}'::jsonb,
    created_at         TIMESTAMPTZ      NOT NULL DEFAULT now(),

    CONSTRAINT recommendation_uncertainty_pkey PRIMARY KEY (recommendation_id),
    CONSTRAINT recommendation_uncertainty_recommendation_fkey
        FOREIGN KEY (recommendation_id)
        REFERENCES treatment_recommendation_record (recommendation_id) ON DELETE CASCADE,
    CONSTRAINT recommendation_uncertainty_score_check
        CHECK (confidence_score >= 0.0 AND confidence_score <= 1.0),
    CONSTRAINT recommendation_uncertainty_details_check
        CHECK (jsonb_typeof(details) = 'object')
);

-- -----------------------------------------------------------------------------
-- SHAP explanation for the final selected action (one per recommendation).
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS recommendation_explanation (
    recommendation_id   BIGINT           NOT NULL,
    explained_action_id INTEGER          NOT NULL,
    method              TEXT             NOT NULL,
    background_version  TEXT             NOT NULL,
    feature_names       TEXT[]           NOT NULL,
    feature_values      DOUBLE PRECISION[] NOT NULL,
    contributions       DOUBLE PRECISION[] NOT NULL,
    base_value          DOUBLE PRECISION NOT NULL,
    model_output        DOUBLE PRECISION NOT NULL,
    temporal_aggregation TEXT            NOT NULL,
    checksum_error      DOUBLE PRECISION NOT NULL,
    details             JSONB            NOT NULL DEFAULT '{}'::jsonb,
    created_at          TIMESTAMPTZ      NOT NULL DEFAULT now(),

    CONSTRAINT recommendation_explanation_pkey PRIMARY KEY (recommendation_id),
    CONSTRAINT recommendation_explanation_recommendation_fkey
        FOREIGN KEY (recommendation_id)
        REFERENCES treatment_recommendation_record (recommendation_id) ON DELETE CASCADE,
    CONSTRAINT recommendation_explanation_action_fkey
        FOREIGN KEY (explained_action_id) REFERENCES treatment_action_record (action_id),
    CONSTRAINT recommendation_explanation_details_check
        CHECK (jsonb_typeof(details) = 'object')
);

-- -----------------------------------------------------------------------------
-- Ranked candidates. Every action in the released grid is retained, so the
-- comparison can be replayed from storage.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS recommendation_alternative (
    recommendation_id BIGINT           NOT NULL,
    rank              SMALLINT         NOT NULL,
    action_id         INTEGER          NOT NULL,
    iv_fluid_level    SMALLINT         NOT NULL,
    vasopressor_level SMALLINT         NOT NULL,
    q_value           DOUBLE PRECISION NOT NULL,
    is_selected       BOOLEAN          NOT NULL,
    created_at        TIMESTAMPTZ      NOT NULL DEFAULT now(),

    CONSTRAINT recommendation_alternative_pkey PRIMARY KEY (recommendation_id, rank),
    CONSTRAINT recommendation_alternative_action_key UNIQUE (recommendation_id, action_id),
    CONSTRAINT recommendation_alternative_recommendation_fkey
        FOREIGN KEY (recommendation_id)
        REFERENCES treatment_recommendation_record (recommendation_id) ON DELETE CASCADE,
    CONSTRAINT recommendation_alternative_action_fkey
        FOREIGN KEY (action_id) REFERENCES treatment_action_record (action_id),
    CONSTRAINT recommendation_alternative_rank_check CHECK (rank >= 1)
);

-- -----------------------------------------------------------------------------
-- Completion state for the four linked assessments.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS recommendation_assessment (
    recommendation_id      BIGINT      NOT NULL,
    state_id               BIGINT      NOT NULL,
    model_version          TEXT        NOT NULL,
    status                 TEXT        NOT NULL,
    safety_status          TEXT,
    uncertainty_status     TEXT,
    explanation_status     TEXT,
    alternatives_status    TEXT,
    error                  TEXT,
    created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at             TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT recommendation_assessment_pkey PRIMARY KEY (recommendation_id),
    CONSTRAINT recommendation_assessment_recommendation_fkey
        FOREIGN KEY (recommendation_id)
        REFERENCES treatment_recommendation_record (recommendation_id) ON DELETE CASCADE,
    CONSTRAINT recommendation_assessment_state_fkey
        FOREIGN KEY (state_id) REFERENCES patient_state_record (state_id) ON DELETE CASCADE,
    CONSTRAINT recommendation_assessment_status_check
        CHECK (status IN ('pending', 'complete', 'partial', 'failed'))
);

-- -----------------------------------------------------------------------------
-- Simulation run and ordered steps.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS simulation_run (
    simulation_id        BIGINT      GENERATED BY DEFAULT AS IDENTITY,
    state_id             BIGINT      NOT NULL,
    steps_requested      SMALLINT    NOT NULL,
    model_version        TEXT        NOT NULL,
    transition_version   TEXT        NOT NULL,
    status               TEXT        NOT NULL,
    error                TEXT,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT simulation_run_pkey PRIMARY KEY (simulation_id),
    CONSTRAINT simulation_run_state_fkey
        FOREIGN KEY (state_id) REFERENCES patient_state_record (state_id) ON DELETE CASCADE,
    CONSTRAINT simulation_run_steps_check CHECK (steps_requested BETWEEN 1 AND 12),
    CONSTRAINT simulation_run_status_check CHECK (status IN ('complete', 'failed')),
    CONSTRAINT simulation_run_identity_key
        UNIQUE (state_id, steps_requested, model_version, transition_version)
);

CREATE TABLE IF NOT EXISTS simulation_step (
    simulation_id      BIGINT           NOT NULL,
    step_number        SMALLINT         NOT NULL,
    map_value          DOUBLE PRECISION NOT NULL,
    heart_rate         DOUBLE PRECISION NOT NULL,
    lactate            DOUBLE PRECISION NOT NULL,
    urine_output       DOUBLE PRECISION NOT NULL,
    creatinine         DOUBLE PRECISION NOT NULL,
    action_id          INTEGER          NOT NULL,
    iv_fluid_level     SMALLINT         NOT NULL,
    vasopressor_level  SMALLINT         NOT NULL,
    candidate_action_id INTEGER,
    selection_reason   TEXT,
    safety_status      TEXT             NOT NULL,
    safety_reason      TEXT,
    confidence_score   DOUBLE PRECISION NOT NULL,
    ood_flag           BOOLEAN          NOT NULL,
    created_at         TIMESTAMPTZ      NOT NULL DEFAULT now(),

    CONSTRAINT simulation_step_pkey PRIMARY KEY (simulation_id, step_number),
    CONSTRAINT simulation_step_run_fkey
        FOREIGN KEY (simulation_id) REFERENCES simulation_run (simulation_id) ON DELETE CASCADE,
    CONSTRAINT simulation_step_action_fkey
        FOREIGN KEY (action_id) REFERENCES treatment_action_record (action_id),
    CONSTRAINT simulation_step_candidate_fkey
        FOREIGN KEY (candidate_action_id) REFERENCES treatment_action_record (action_id),
    CONSTRAINT simulation_step_number_check CHECK (step_number >= 1),
    CONSTRAINT simulation_step_safety_check
        CHECK (safety_status IN ('safe', 'flagged', 'unavailable'))
);

-- -----------------------------------------------------------------------------
-- Offline policy-evaluation metrics, keyed by the model version that produced
-- them (NFR-12). Aggregate results only: no patient rows are stored here.
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS model_evaluation_run (
    evaluation_id    BIGINT      GENERATED BY DEFAULT AS IDENTITY,
    model_version    TEXT        NOT NULL,
    split_id         TEXT        NOT NULL,
    evaluator_version TEXT       NOT NULL,
    status           TEXT        NOT NULL,
    config           JSONB       NOT NULL,
    metrics          JSONB       NOT NULL,
    limitations      TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT model_evaluation_run_pkey PRIMARY KEY (evaluation_id),
    CONSTRAINT model_evaluation_run_status_check
        CHECK (status IN ('complete', 'insufficient_support', 'failed')),
    CONSTRAINT model_evaluation_run_config_check
        CHECK (jsonb_typeof(config) = 'object'),
    CONSTRAINT model_evaluation_run_metrics_check
        CHECK (jsonb_typeof(metrics) = 'object'),
    CONSTRAINT model_evaluation_run_identity_key
        UNIQUE (model_version, split_id, evaluator_version)
);

CREATE INDEX IF NOT EXISTS model_evaluation_run_version_idx
    ON model_evaluation_run (model_version, created_at DESC);

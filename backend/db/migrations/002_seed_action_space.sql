-- =============================================================================
-- 002_seed_action_space.sql — canonical 25-action space (Phase 3).
--
-- Values come from ML/artifacts/action_space.json:
--   action_id = iv_fluid_level * 5 + vasopressor_level
--   iv_fluid_level  0..4 = 0 / 1-250 / 251-500 / 501-1000 / >1000 mL per hour
--   vasopressor_level 0..4 = 0 / <=0.10 / <=0.20 / <=0.40 / >0.40 mcg/kg/min
--                            (norepinephrine-equivalent, research approximation)
--
-- Seed rows are reference data, not user data. ON CONFLICT DO NOTHING keeps the
-- file re-runnable and never rewrites an existing row, so action IDs stay stable
-- for every recommendation ever stored.
-- =============================================================================

INSERT INTO treatment_action_record (action_id, iv_fluid_level, vasopressor_level, description)
VALUES
    (0, 0, 0, 'IV fluid: 0 mL crystalloid (none); Vasopressor: no vasopressor'),
    (1, 0, 1, 'IV fluid: 0 mL crystalloid (none); Vasopressor: NE-equiv >0 to 0.10 mcg/kg/min'),
    (2, 0, 2, 'IV fluid: 0 mL crystalloid (none); Vasopressor: NE-equiv >0.10 to 0.20 mcg/kg/min'),
    (3, 0, 3, 'IV fluid: 0 mL crystalloid (none); Vasopressor: NE-equiv >0.20 to 0.40 mcg/kg/min'),
    (4, 0, 4, 'IV fluid: 0 mL crystalloid (none); Vasopressor: NE-equiv >0.40 mcg/kg/min'),
    (5, 1, 0, 'IV fluid: 1-250 mL crystalloid; Vasopressor: no vasopressor'),
    (6, 1, 1, 'IV fluid: 1-250 mL crystalloid; Vasopressor: NE-equiv >0 to 0.10 mcg/kg/min'),
    (7, 1, 2, 'IV fluid: 1-250 mL crystalloid; Vasopressor: NE-equiv >0.10 to 0.20 mcg/kg/min'),
    (8, 1, 3, 'IV fluid: 1-250 mL crystalloid; Vasopressor: NE-equiv >0.20 to 0.40 mcg/kg/min'),
    (9, 1, 4, 'IV fluid: 1-250 mL crystalloid; Vasopressor: NE-equiv >0.40 mcg/kg/min'),
    (10, 2, 0, 'IV fluid: 251-500 mL crystalloid; Vasopressor: no vasopressor'),
    (11, 2, 1, 'IV fluid: 251-500 mL crystalloid; Vasopressor: NE-equiv >0 to 0.10 mcg/kg/min'),
    (12, 2, 2, 'IV fluid: 251-500 mL crystalloid; Vasopressor: NE-equiv >0.10 to 0.20 mcg/kg/min'),
    (13, 2, 3, 'IV fluid: 251-500 mL crystalloid; Vasopressor: NE-equiv >0.20 to 0.40 mcg/kg/min'),
    (14, 2, 4, 'IV fluid: 251-500 mL crystalloid; Vasopressor: NE-equiv >0.40 mcg/kg/min'),
    (15, 3, 0, 'IV fluid: 501-1000 mL crystalloid; Vasopressor: no vasopressor'),
    (16, 3, 1, 'IV fluid: 501-1000 mL crystalloid; Vasopressor: NE-equiv >0 to 0.10 mcg/kg/min'),
    (17, 3, 2, 'IV fluid: 501-1000 mL crystalloid; Vasopressor: NE-equiv >0.10 to 0.20 mcg/kg/min'),
    (18, 3, 3, 'IV fluid: 501-1000 mL crystalloid; Vasopressor: NE-equiv >0.20 to 0.40 mcg/kg/min'),
    (19, 3, 4, 'IV fluid: 501-1000 mL crystalloid; Vasopressor: NE-equiv >0.40 mcg/kg/min'),
    (20, 4, 0, 'IV fluid: >1000 mL crystalloid; Vasopressor: no vasopressor'),
    (21, 4, 1, 'IV fluid: >1000 mL crystalloid; Vasopressor: NE-equiv >0 to 0.10 mcg/kg/min'),
    (22, 4, 2, 'IV fluid: >1000 mL crystalloid; Vasopressor: NE-equiv >0.10 to 0.20 mcg/kg/min'),
    (23, 4, 3, 'IV fluid: >1000 mL crystalloid; Vasopressor: NE-equiv >0.20 to 0.40 mcg/kg/min'),
    (24, 4, 4, 'IV fluid: >1000 mL crystalloid; Vasopressor: NE-equiv >0.40 mcg/kg/min')
ON CONFLICT DO NOTHING;

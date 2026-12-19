"""SQL for the 100% milestone records.

Every read is scoped through the recommendation/state/patient owner, so an
identifier from another account behaves exactly like a missing one. Writes are
idempotent where the runtime may retry (assessment rows keyed on the canonical
recommendation, simulations keyed on state + horizon + versions).
"""

from __future__ import annotations

import json
from typing import Any

from psycopg2.extras import execute_values


# ---------------------------------------------------------------------------
# Ownership-aware recommendation lookup
# ---------------------------------------------------------------------------
def fetch_recommendation_for_clinician(
    cur, recommendation_id: int, clinician_id: int
) -> dict[str, Any] | None:
    cur.execute(
        """
        SELECT r.recommendation_id, r.state_id, r.recommended_action_id,
               r.action_values, r.created_at, r.model_version,
               r.candidate_action_id, r.selection_reason, r.assessment_status,
               a.iv_fluid_level, a.vasopressor_level, s.patient_id,
               s."timestamp", s.observed_features
        FROM treatment_recommendation_record r
        JOIN patient_state_record s ON s.state_id = r.state_id
        JOIN patient p ON p.patient_id = s.patient_id
        JOIN treatment_action_record a ON a.action_id = r.recommended_action_id
        WHERE r.recommendation_id = %s AND p.clinician_id = %s
        """,
        (recommendation_id, clinician_id),
    )
    row = cur.fetchone()
    if row is None:
        return None
    keys = (
        "recommendation_id",
        "state_id",
        "recommended_action_id",
        "action_values",
        "created_at",
        "model_version",
        "candidate_action_id",
        "selection_reason",
        "assessment_status",
        "iv_fluid_level",
        "vasopressor_level",
        "patient_id",
        "state_timestamp",
        "observed_features",
    )
    data = dict(zip(keys, row))
    data["action_values"] = {
        str(key): float(value) for key, value in (data["action_values"] or {}).items()
    }
    return data


def update_assessment_status(cur, recommendation_id: int, status: str) -> None:
    cur.execute(
        "UPDATE treatment_recommendation_record SET assessment_status = %s "
        "WHERE recommendation_id = %s",
        (status, recommendation_id),
    )


# ---------------------------------------------------------------------------
# Safety
# ---------------------------------------------------------------------------
def insert_safety(
    cur,
    recommendation_id: int,
    assessment: dict[str, Any],
    candidate_action_id: int,
    selected_action_id: int,
    decision: str,
) -> None:
    cur.execute(
        """
        INSERT INTO recommendation_safety (
            recommendation_id, status, is_safe, rule_version, baseline_source,
            baseline_iv_fluid_level, baseline_vasopressor_level, max_level_jump,
            candidate_action_id, selected_action_id, decision, flag_reason
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (recommendation_id) DO NOTHING
        """,
        (
            recommendation_id,
            assessment["status"],
            bool(assessment["is_safe"]),
            assessment["rule_version"],
            assessment["safety_baseline"],
            assessment.get("baseline_iv_fluid_level"),
            assessment.get("baseline_vasopressor_level"),
            int(assessment["max_level_jump"]),
            candidate_action_id,
            selected_action_id,
            decision,
            assessment.get("flag_reason"),
        ),
    )


def fetch_safety(cur, recommendation_id: int) -> dict[str, Any] | None:
    cur.execute(
        """
        SELECT recommendation_id, status, is_safe, rule_version, baseline_source,
               baseline_iv_fluid_level, baseline_vasopressor_level, max_level_jump,
               candidate_action_id, selected_action_id, decision, flag_reason,
               created_at
        FROM recommendation_safety
        WHERE recommendation_id = %s
        """,
        (recommendation_id,),
    )
    row = cur.fetchone()
    if row is None:
        return None
    keys = (
        "recommendation_id",
        "status",
        "is_safe",
        "rule_version",
        "baseline_source",
        "baseline_iv_fluid_level",
        "baseline_vasopressor_level",
        "max_level_jump",
        "candidate_action_id",
        "selected_action_id",
        "decision",
        "flag_reason",
        "created_at",
    )
    return dict(zip(keys, row))


# ---------------------------------------------------------------------------
# Uncertainty
# ---------------------------------------------------------------------------
def insert_uncertainty(
    cur, recommendation_id: int, result: dict[str, Any]
) -> None:
    cur.execute(
        """
        INSERT INTO recommendation_uncertainty (
            recommendation_id, confidence_score, confidence_method,
            confidence_scale, q_margin, ood_flag, ood_score, ood_threshold,
            reference_version, missing_features, imputed_features, details
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (recommendation_id) DO NOTHING
        """,
        (
            recommendation_id,
            float(result["confidence_score"]),
            result["confidence_method"],
            result.get("confidence_scale"),
            result.get("q_margin"),
            bool(result["is_ood"]),
            float(result["ood_score"]),
            float(result["ood_threshold"]),
            result["reference_version"],
            list(result.get("missing_features") or []),
            list(result.get("imputed_features") or []),
            json.dumps(result.get("details") or {}),
        ),
    )


def fetch_uncertainty(cur, recommendation_id: int) -> dict[str, Any] | None:
    cur.execute(
        """
        SELECT recommendation_id, confidence_score, confidence_method,
               confidence_scale, q_margin, ood_flag, ood_score, ood_threshold,
               reference_version, missing_features, imputed_features, details,
               created_at
        FROM recommendation_uncertainty
        WHERE recommendation_id = %s
        """,
        (recommendation_id,),
    )
    row = cur.fetchone()
    if row is None:
        return None
    keys = (
        "recommendation_id",
        "confidence_score",
        "confidence_method",
        "confidence_scale",
        "q_margin",
        "is_ood",
        "ood_score",
        "ood_threshold",
        "reference_version",
        "missing_features",
        "imputed_features",
        "details",
        "created_at",
    )
    return dict(zip(keys, row))


# ---------------------------------------------------------------------------
# Explanation
# ---------------------------------------------------------------------------
def insert_explanation(
    cur, recommendation_id: int, result: dict[str, Any]
) -> None:
    cur.execute(
        """
        INSERT INTO recommendation_explanation (
            recommendation_id, explained_action_id, method, background_version,
            feature_names, feature_values, contributions, base_value,
            model_output, temporal_aggregation, checksum_error, details
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (recommendation_id) DO NOTHING
        """,
        (
            recommendation_id,
            int(result["explained_action_id"]),
            result["method"],
            result["background_version"],
            list(result["feature_names"]),
            [float(value) for value in result["feature_values"]],
            [float(value) for value in result["contributions"]],
            float(result["base_value"]),
            float(result["model_output"]),
            result["temporal_aggregation"],
            float(result["checksum_error"]),
            json.dumps({"features": result.get("features", [])}),
        ),
    )


def fetch_explanation(cur, recommendation_id: int) -> dict[str, Any] | None:
    cur.execute(
        """
        SELECT recommendation_id, explained_action_id, method, background_version,
               feature_names, feature_values, contributions, base_value,
               model_output, temporal_aggregation, checksum_error, details,
               created_at
        FROM recommendation_explanation
        WHERE recommendation_id = %s
        """,
        (recommendation_id,),
    )
    row = cur.fetchone()
    if row is None:
        return None
    keys = (
        "recommendation_id",
        "explained_action_id",
        "method",
        "background_version",
        "feature_names",
        "feature_values",
        "contributions",
        "base_value",
        "model_output",
        "temporal_aggregation",
        "checksum_error",
        "details",
        "created_at",
    )
    return dict(zip(keys, row))


# ---------------------------------------------------------------------------
# Ranked alternatives
# ---------------------------------------------------------------------------
def insert_alternatives(
    cur, recommendation_id: int, alternatives: list[dict[str, Any]]
) -> None:
    if not alternatives:
        return
    # One multi-row statement instead of 25 single inserts: the database is
    # remote, so each statement costs a full network round-trip.
    rows = [
        (
            recommendation_id,
            int(item["rank"]),
            int(item["action_id"]),
            int(item["iv_fluid_level"]),
            int(item["vasopressor_level"]),
            float(item["q_value"]),
            bool(item["is_selected"]),
        )
        for item in alternatives
    ]
    execute_values(
        cur,
        """
        INSERT INTO recommendation_alternative (
            recommendation_id, rank, action_id, iv_fluid_level,
            vasopressor_level, q_value, is_selected
        ) VALUES %s
        ON CONFLICT (recommendation_id, action_id) DO NOTHING
        """,
        rows,
        page_size=len(rows),
    )


def fetch_alternatives(cur, recommendation_id: int) -> list[dict[str, Any]]:
    cur.execute(
        """
        SELECT rank, action_id, iv_fluid_level, vasopressor_level, q_value,
               is_selected
        FROM recommendation_alternative
        WHERE recommendation_id = %s
        ORDER BY rank
        """,
        (recommendation_id,),
    )
    keys = ("rank", "action_id", "iv_fluid_level", "vasopressor_level", "q_value", "is_selected")
    return [dict(zip(keys, row)) for row in cur.fetchall()]


# ---------------------------------------------------------------------------
# Assessment completion
# ---------------------------------------------------------------------------
def upsert_assessment(
    cur,
    recommendation_id: int,
    state_id: int,
    model_version: str,
    status: str,
    statuses: dict[str, str | None],
    error: str | None = None,
) -> None:
    cur.execute(
        """
        INSERT INTO recommendation_assessment (
            recommendation_id, state_id, model_version, status, safety_status,
            uncertainty_status, explanation_status, alternatives_status, error,
            updated_at
        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, now())
        ON CONFLICT (recommendation_id) DO UPDATE SET
            status = EXCLUDED.status,
            safety_status = EXCLUDED.safety_status,
            uncertainty_status = EXCLUDED.uncertainty_status,
            explanation_status = EXCLUDED.explanation_status,
            alternatives_status = EXCLUDED.alternatives_status,
            error = EXCLUDED.error,
            updated_at = now()
        """,
        (
            recommendation_id,
            state_id,
            model_version,
            status,
            statuses.get("safety"),
            statuses.get("uncertainty"),
            statuses.get("explanation"),
            statuses.get("alternatives"),
            error,
        ),
    )


def fetch_assessment(cur, recommendation_id: int) -> dict[str, Any] | None:
    cur.execute(
        """
        SELECT recommendation_id, state_id, model_version, status, safety_status,
               uncertainty_status, explanation_status, alternatives_status,
               error, created_at, updated_at
        FROM recommendation_assessment
        WHERE recommendation_id = %s
        """,
        (recommendation_id,),
    )
    row = cur.fetchone()
    if row is None:
        return None
    keys = (
        "recommendation_id",
        "state_id",
        "model_version",
        "status",
        "safety_status",
        "uncertainty_status",
        "explanation_status",
        "alternatives_status",
        "error",
        "created_at",
        "updated_at",
    )
    return dict(zip(keys, row))


# ---------------------------------------------------------------------------
# Simulations
# ---------------------------------------------------------------------------
def fetch_simulation_for_clinician(
    cur, simulation_id: int, clinician_id: int
) -> dict[str, Any] | None:
    cur.execute(
        """
        SELECT r.simulation_id, r.state_id, r.steps_requested, r.model_version,
               r.transition_version, r.status, r.error, r.created_at
        FROM simulation_run r
        JOIN patient_state_record s ON s.state_id = r.state_id
        JOIN patient p ON p.patient_id = s.patient_id
        WHERE r.simulation_id = %s AND p.clinician_id = %s
        """,
        (simulation_id, clinician_id),
    )
    row = cur.fetchone()
    if row is None:
        return None
    keys = (
        "simulation_id",
        "state_id",
        "steps_requested",
        "model_version",
        "transition_version",
        "status",
        "error",
        "created_at",
    )
    return dict(zip(keys, row))


def fetch_simulation_for_state(
    cur, state_id: int, clinician_id: int
) -> dict[str, Any] | None:
    cur.execute(
        """
        SELECT r.simulation_id, r.state_id, r.steps_requested, r.model_version,
               r.transition_version, r.status, r.error, r.created_at
        FROM simulation_run r
        JOIN patient_state_record s ON s.state_id = r.state_id
        JOIN patient p ON p.patient_id = s.patient_id
        WHERE r.state_id = %s AND p.clinician_id = %s
        ORDER BY r.created_at DESC, r.simulation_id DESC
        LIMIT 1
        """,
        (state_id, clinician_id),
    )
    row = cur.fetchone()
    if row is None:
        return None
    keys = (
        "simulation_id",
        "state_id",
        "steps_requested",
        "model_version",
        "transition_version",
        "status",
        "error",
        "created_at",
    )
    return dict(zip(keys, row))


def fetch_all_simulations_for_state(
    cur, state_id: int, clinician_id: int
) -> list[dict[str, Any]]:
    """Every stored simulation run for one owned state, newest first."""
    cur.execute(
        """
        SELECT r.simulation_id, r.state_id, r.steps_requested, r.model_version,
               r.transition_version, r.status, r.error, r.created_at
        FROM simulation_run r
        JOIN patient_state_record s ON s.state_id = r.state_id
        JOIN patient p ON p.patient_id = s.patient_id
        WHERE r.state_id = %s AND p.clinician_id = %s
        ORDER BY r.created_at DESC, r.simulation_id DESC
        """,
        (state_id, clinician_id),
    )
    keys = (
        "simulation_id",
        "state_id",
        "steps_requested",
        "model_version",
        "transition_version",
        "status",
        "error",
        "created_at",
    )
    return [dict(zip(keys, row)) for row in cur.fetchall()]


def fetch_simulation_steps(cur, simulation_id: int) -> list[dict[str, Any]]:
    cur.execute(
        """
        SELECT step_number, map_value, heart_rate, lactate, urine_output,
               creatinine, action_id, iv_fluid_level, vasopressor_level,
               candidate_action_id, selection_reason, safety_status,
               safety_reason, confidence_score, ood_flag
        FROM simulation_step
        WHERE simulation_id = %s
        ORDER BY step_number
        """,
        (simulation_id,),
    )
    keys = (
        "step_number",
        "map_value",
        "heart_rate",
        "lactate",
        "urine_output",
        "creatinine",
        "action_id",
        "iv_fluid_level",
        "vasopressor_level",
        "candidate_action_id",
        "selection_reason",
        "safety_status",
        "safety_reason",
        "confidence_score",
        "ood_flag",
    )
    return [dict(zip(keys, row)) for row in cur.fetchall()]


def insert_simulation(
    cur,
    state_id: int,
    steps_requested: int,
    model_version: str,
    transition_version: str,
    status: str,
    error: str | None,
    steps: list[dict[str, Any]],
) -> int:
    cur.execute(
        """
        INSERT INTO simulation_run (
            state_id, steps_requested, model_version, transition_version,
            status, error
        ) VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (state_id, steps_requested, model_version, transition_version)
        DO UPDATE SET error = EXCLUDED.error
        RETURNING simulation_id
        """,
        (state_id, steps_requested, model_version, transition_version, status, error),
    )
    simulation_id = int(cur.fetchone()[0])
    if steps:
        rows = [
            (
                simulation_id,
                int(step["step_number"]),
                float(step["map_value"]),
                float(step["heart_rate"]),
                float(step["lactate"]),
                float(step["urine_output"]),
                float(step["creatinine"]),
                int(step["action_id"]),
                int(step["iv_fluid_level"]),
                int(step["vasopressor_level"]),
                step.get("candidate_action_id"),
                step.get("selection_reason"),
                step["safety_status"],
                step.get("safety_reason"),
                float(step["confidence_score"]),
                bool(step["is_ood"]),
            )
            for step in steps
        ]
        execute_values(
            cur,
            """
            INSERT INTO simulation_step (
                simulation_id, step_number, map_value, heart_rate, lactate,
                urine_output, creatinine, action_id, iv_fluid_level,
                vasopressor_level, candidate_action_id, selection_reason,
                safety_status, safety_reason, confidence_score, ood_flag
            ) VALUES %s
            ON CONFLICT (simulation_id, step_number) DO NOTHING
            """,
            rows,
            page_size=len(rows),
        )
    return simulation_id


# ---------------------------------------------------------------------------
# Offline evaluation
# ---------------------------------------------------------------------------
def upsert_evaluation(
    cur,
    model_version: str,
    split_id: str,
    evaluator_version: str,
    status: str,
    config: dict[str, Any],
    metrics: dict[str, Any],
    limitations: str | None,
) -> int:
    cur.execute(
        """
        INSERT INTO model_evaluation_run (
            model_version, split_id, evaluator_version, status, config, metrics,
            limitations
        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (model_version, split_id, evaluator_version) DO UPDATE SET
            status = EXCLUDED.status,
            config = EXCLUDED.config,
            metrics = EXCLUDED.metrics,
            limitations = EXCLUDED.limitations,
            created_at = now()
        RETURNING evaluation_id
        """,
        (
            model_version,
            split_id,
            evaluator_version,
            status,
            json.dumps(config),
            json.dumps(metrics),
            limitations,
        ),
    )
    return int(cur.fetchone()[0])


def fetch_evaluations(
    cur, model_version: str | None = None, limit: int = 20
) -> list[dict[str, Any]]:
    if model_version:
        cur.execute(
            """
            SELECT evaluation_id, model_version, split_id, evaluator_version,
                   status, config, metrics, limitations, created_at
            FROM model_evaluation_run
            WHERE model_version = %s
            ORDER BY created_at DESC, evaluation_id DESC
            LIMIT %s
            """,
            (model_version, limit),
        )
    else:
        cur.execute(
            """
            SELECT evaluation_id, model_version, split_id, evaluator_version,
                   status, config, metrics, limitations, created_at
            FROM model_evaluation_run
            ORDER BY created_at DESC, evaluation_id DESC
            LIMIT %s
            """,
            (limit,),
        )
    keys = (
        "evaluation_id",
        "model_version",
        "split_id",
        "evaluator_version",
        "status",
        "config",
        "metrics",
        "limitations",
        "created_at",
    )
    return [dict(zip(keys, row)) for row in cur.fetchall()]

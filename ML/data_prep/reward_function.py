"""
CuraSense — Phase 5: Reward Function
====================================

Defines the reward used to train the offline DRL policy.  The exact shaping
was confirmed with the project owner before implementation:

    r_t = 0.02 * (MAP_{t+1} - MAP_t)                    clipped to +/-0.50
        + 0.30 * (lactate_t - lactate_{t+1})            clipped to +/-1.00
        + 1.00 * (creatinine_t - creatinine_{t+1})      clipped to +/-1.00
        + 0.10 if urine_{t+1} >= 30 mL/h else -0.10
        - 0.02 * vasopressor_level_t
        - 0.005 * (iv_fluid_ml_t / 250)
        + (+10 survival / -10 in-hospital death)        terminal hour only

Sign conventions:
  - Falling lactate / creatinine and rising MAP are rewarded (clinical
    improvement).
  - Adequate urine output is rewarded; oliguria is penalized.
  - Higher vasopressor levels and larger fluid volumes carry a small cost, so
    the policy only escalates treatment when the physiological gain justifies
    it.  These are mild costs, not prohibitions.
  - Terminal outcome dominates the dense terms, as agreed.

The reward is computed per *transition* (state at hour t -> state at hour t+1)
using the action recorded during hour t.  Terminal rows get the in-hospital
mortality label from hosp/admissions.csv.gz (hospital_expire_flag).

Nothing here reads raw MIMIC files; the caller supplies aligned arrays.
"""

from __future__ import annotations

import json
import os
from typing import Mapping

import numpy as np

from preprocessing import FEATURE_COLUMNS

# Index map so callers can pass the full feature matrix in FEATURE_COLUMNS order.
FEATURE_INDEX = {name: i for i, name in enumerate(FEATURE_COLUMNS)}

DEFAULT_REWARD_CONFIG = {
    "map_weight": 0.02,
    "map_clip": 0.50,
    "lactate_weight": 0.30,
    "lactate_clip": 1.00,
    "creatinine_weight": 1.00,
    "creatinine_clip": 1.00,
    "urine_target_ml_per_hour": 30.0,
    "urine_bonus": 0.10,
    "urine_penalty": -0.10,
    "vasopressor_penalty_per_level": 0.02,
    "fluid_penalty_per_250ml": 0.005,
    "terminal_survival": 10.0,
    "terminal_death": -10.0,
}


def compute_rewards(
    current: np.ndarray,
    following: np.ndarray,
    iv_fluid_ml: np.ndarray,
    vasopressor_level: np.ndarray,
    done: np.ndarray,
    survived: np.ndarray,
    config: Mapping[str, float] | None = None,
) -> np.ndarray:
    """
    Compute per-transition rewards.

    Parameters
    ----------
    current, following : (n, 5) float arrays in FEATURE_COLUMNS order
        Raw (denormalized) state at hour t and hour t+1.
    iv_fluid_ml : (n,) float array
        Crystalloid volume recorded during hour t.
    vasopressor_level : (n,) int array
        0-4 vasopressor level of the action taken during hour t.
    done : (n,) bool array
        True on the final hour of the ICU stay.
    survived : (n,) bool array
        True if the patient survived to hospital discharge.  Only used where
        `done` is True.
    config : mapping, optional
        Overrides for DEFAULT_REWARD_CONFIG.

    Returns
    -------
    (n,) float32 rewards
    """
    cfg = dict(DEFAULT_REWARD_CONFIG)
    if config:
        cfg.update(config)

    current = np.asarray(current, dtype=np.float32)
    following = np.asarray(following, dtype=np.float32)
    iv_fluid_ml = np.asarray(iv_fluid_ml, dtype=np.float32)
    vasopressor_level = np.asarray(vasopressor_level, dtype=np.float32)
    done = np.asarray(done, dtype=bool)
    survived = np.asarray(survived, dtype=bool)

    n = len(current)
    if len(following) != n or len(iv_fluid_ml) != n or len(vasopressor_level) != n:
        raise ValueError("All reward inputs must have the same number of rows")

    map_t = current[:, FEATURE_INDEX["map_value"]]
    map_t1 = following[:, FEATURE_INDEX["map_value"]]
    lac_t = current[:, FEATURE_INDEX["lactate"]]
    lac_t1 = following[:, FEATURE_INDEX["lactate"]]
    cre_t = current[:, FEATURE_INDEX["creatinine"]]
    cre_t1 = following[:, FEATURE_INDEX["creatinine"]]
    urine_t1 = following[:, FEATURE_INDEX["urine_output"]]

    reward = np.zeros(n, dtype=np.float32)

    reward += np.clip(
        cfg["map_weight"] * (map_t1 - map_t), -cfg["map_clip"], cfg["map_clip"]
    ).astype(np.float32)

    reward += np.clip(
        cfg["lactate_weight"] * (lac_t - lac_t1), -cfg["lactate_clip"], cfg["lactate_clip"]
    ).astype(np.float32)

    reward += np.clip(
        cfg["creatinine_weight"] * (cre_t - cre_t1),
        -cfg["creatinine_clip"],
        cfg["creatinine_clip"],
    ).astype(np.float32)

    adequate_urine = urine_t1 >= cfg["urine_target_ml_per_hour"]
    reward += np.where(adequate_urine, cfg["urine_bonus"], cfg["urine_penalty"]).astype(np.float32)

    reward -= (cfg["vasopressor_penalty_per_level"] * vasopressor_level).astype(np.float32)
    reward -= (
        cfg["fluid_penalty_per_250ml"] * (iv_fluid_ml / 250.0)
    ).astype(np.float32)

    terminal_values = np.where(
        survived, cfg["terminal_survival"], cfg["terminal_death"]
    ).astype(np.float32)
    reward[done] += terminal_values[done]

    return reward.astype(np.float32)


def reward_metadata(config: Mapping[str, float] | None = None) -> dict:
    """Serializable description of the reward, stored with the policy."""
    cfg = dict(DEFAULT_REWARD_CONFIG)
    if config:
        cfg.update(config)
    return {
        "formula": (
            "clip(map_weight*(MAP_t1-MAP_t), +/-map_clip) "
            "+ clip(lactate_weight*(lactate_t-lactate_t1), +/-lactate_clip) "
            "+ clip(creatinine_weight*(creatinine_t-creatinine_t1), +/-creatinine_clip) "
            "+ urine_bonus if urine_t1 >= urine_target else urine_penalty "
            "- vasopressor_penalty_per_level*vasopressor_level "
            "- fluid_penalty_per_250ml*(iv_fluid_ml/250) "
            "+ terminal_survival if survived else terminal_death (terminal hour only)"
        ),
        "config": cfg,
        "terminal_label_source": "hosp/admissions.csv.gz:hospital_expire_flag",
        "units": {
            "map_value": "mmHg",
            "lactate": "mmol/L",
            "creatinine": "mg/dL",
            "urine_output": "mL/hour",
            "iv_fluid_ml": "mL/hour",
            "vasopressor_level": "0-4 NE-equivalent bin",
        },
        "note": (
            "Hand-set shaping confirmed with the project owner; a research "
            "prototype reward, not a validated clinical utility function."
        ),
    }


def save_reward_metadata(path: str, config: Mapping[str, float] | None = None) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(reward_metadata(config), handle, indent=2)

"""
CuraSense — Phase 3: Cleaning, Hourly States, Actions, Trajectories
===================================================================

Builds the offline trajectory dataset used by the temporal model (Phase 4)
and the offline DRL policy (Phase 5).

Pipeline:
  1. Resolve the exact itemids from icu/d_items.csv.gz and hosp/d_labitems.csv.gz
     (lookup tables are read FIRST, as required by Guide.md Section 2).
  2. Read the big event tables in chunks, filtered to the Phase 2 cohort's
     stay_ids/hadm_ids and to the resolved itemids.  No big table is ever
     loaded unfiltered.
  3. Clean and time-align observations into one row per (stay_id, hour).
  4. Build state -> action -> next state transitions with the confirmed
     5 x 5 = 25 discrete action space (1-hour timesteps).
  5. Save ML/artifacts/trajectories.parquet, action_space.json,
     preprocessing_stats.json, and itemids.json.

Leakage rules:
  - A state at hour t only uses observations charted in hours <= t.
  - Missing observations are forward-filled from earlier hours only.
  - "Next state" is the state at t+1 and is a training target, never an input.
  - No back-fill from future observations is used anywhere.

Raw MIMIC files are read in place as .csv.gz.  Nothing is extracted or copied.

Usage (from ML/, with MIMIC_DATA_PATH set):
    set MIMIC_DATA_PATH=D:\\FYP\\Code\\CuraSense\\data\\mimic-iv-3.1\\mimic-iv-3.1
    python data_prep/build_trajectories.py
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections import defaultdict

import numpy as np
import pandas as pd

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ML_DIR = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
ARTIFACTS_DIR = os.path.join(ML_DIR, "artifacts")

# Make `import preprocessing` work both when run as a script and as a module.
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
from preprocessing import (  # noqa: E402
    FEATURE_COLUMNS,
    FEATURE_LABELS,
    FEATURE_UNITS,
    PLAUSIBLE_RANGES,
    compute_feature_stats,
    save_feature_stats,
)

try:
    import psutil
except ImportError:  # pragma: no cover - psutil is present in the ML venv
    psutil = None


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
MIMIC_DATA_PATH = os.environ.get("MIMIC_DATA_PATH")
COHORT_PATH = os.path.join(ARTIFACTS_DIR, "cohort.parquet")
TRAJECTORY_PATH = os.path.join(ARTIFACTS_DIR, "trajectories.parquet")
ACTION_SPACE_PATH = os.path.join(ARTIFACTS_DIR, "action_space.json")
FEATURE_STATS_PATH = os.path.join(ARTIFACTS_DIR, "preprocessing_stats.json")
ITEMIDS_PATH = os.path.join(ARTIFACTS_DIR, "itemids.json")

HOURS = 1                      # timestep size in hours
ACTION_GRID = 5                # 5 fluid levels x 5 vasopressor levels
N_ACTIONS = ACTION_GRID * ACTION_GRID
CHUNK_SIZE = 1_000_000
URINE_SMOOTHING_HOURS = 6      # trailing urine-output averaging window

# --- Vital-sign itemids (chartevents) --------------------------------------
# MAP is charted directly in several places; systolic/diastolic are kept as a
# fallback and MAP is derived as (SBP + 2*DBP) / 3.
VITAL_KINDS = {
    220052: "map_direct",   # Arterial Blood Pressure mean
    220181: "map_direct",   # Non Invasive Blood Pressure mean
    225312: "map_direct",   # ART BP Mean
    220050: "sbp",          # Arterial Blood Pressure systolic
    220051: "dbp",          # Arterial Blood Pressure diastolic
    220179: "sbp",          # Non Invasive Blood Pressure systolic
    220180: "dbp",          # Non Invasive Blood Pressure diastolic
    220045: "heart_rate",   # Heart Rate
}
VITAL_RANGES = {
    220052: (20, 200), 220181: (20, 200), 225312: (20, 200),
    220050: (40, 300), 220051: (20, 200),
    220179: (40, 300), 220180: (20, 200),
    220045: (20, 250),
}

# --- Lab itemids (labevents) ----------------------------------------------
LAB_KINDS = {
    50813: "lactate",       # Lactate, blood gas
    52442: "lactate",       # Lactate, blood gas (newer item)
    53154: "lactate",       # Lactate, blood chemistry (newer item)
    50912: "creatinine",    # Creatinine, blood chemistry
    52546: "creatinine",    # Creatinine, blood chemistry (newer item)
}
LAB_RANGES = {
    50813: (0.1, 30), 52442: (0.1, 30), 53154: (0.1, 30),
    50912: (0.1, 25), 52546: (0.1, 25),
}

# --- Urine output itemids (outputevents) ----------------------------------
# Based on the standard MIMIC-IV urine-output concept.  227488 (GU irrigant
# volume in) is subtracted; 227489 is the combined irrigant/urine volume out.
URINE_ITEMIDS_POSITIVE = {
    226557,  # R Ureteral Stent
    226558,  # L Ureteral Stent
    226559,  # Foley
    226560,  # Void
    226561,  # Condom Cath
    226563,  # Suprapubic
    226564,  # R Nephrostomy
    226565,  # L Nephrostomy
    226567,  # Straight Cath
    226584,  # Ileoconduit
    227489,  # GU Irrigant/Urine Volume Out
}
URINE_ITEMIDS_NEGATIVE = {227488}  # GU Irrigant Volume In
URINE_ITEMIDS = URINE_ITEMIDS_POSITIVE | URINE_ITEMIDS_NEGATIVE

# --- Crystalloid fluids (inputevents), volumes in mL ----------------------
# Resuscitation/IV maintenance crystalloids only.  Dextrose-only solutions,
# free water, gastric meds, irrigants and nutritional fluids are excluded.
CRYSTALLOID_ITEMIDS = {
    225158,  # NaCl 0.9%
    225159,  # NaCl 0.45%
    225161,  # NaCl 3% (hypertonic saline)
    225823,  # D5 1/2NS
    225825,  # D5NS
    225827,  # D5LR
    225828,  # LR
    225941,  # D5 1/4NS
    220953,  # Ringers (legacy, usually empty)
    220955,  # Ringers Lactate (legacy, usually empty)
    220956,  # Ringers Acetate (legacy, usually empty)
}
# NOTE: 226364 (OR Crystalloid Intake) and 226375 (PACU Crystalloid Intake) are
# deliberately excluded: they store a whole-case total in a one-minute event,
# not an ICU hourly infusion, and would create impossible hourly fluid spikes.

# A single crystalloid order above this volume is treated as a charting error
# (e.g. the 1,000,400 mL/15 h entry present in the raw table) and dropped.
# Short 250-1000 mL boluses entered over one minute are legitimate and kept.
MAX_CRYSTALLOID_ORDER_ML = 20_000.0
# Safety ceiling on the assembled hourly fluid feature; values above this are
# clipped (not dropped) so the hour still records that fluids were running.
MAX_HOURLY_CRYSTALLOID_ML = 5_000.0

# --- Vasopressors (inputevents) -------------------------------------------
# Values are norepinephrine-equivalent conversion factors, applied to the
# charted rate.  These are documented approximations for a research prototype,
# not a validated clinical dosing protocol.
#   mcg/kg/min -> NE-equivalent mcg/kg/min
#   units/hour -> units/min * 2.5 (e.g. 0.03 units/min ~= 0.075 mcg/kg/min)
VASOPRESSOR_FACTORS = {
    221906: ("mcg/kg/min", 1.0),       # Norepinephrine
    221289: ("mcg/kg/min", 1.0),       # Epinephrine
    229617: ("mcg/kg/min", 1.0),       # Epinephrine.
    221662: ("mcg/kg/min", 0.01),      # Dopamine (per mcg/kg/min)
    221749: ("mcg/kg/min", 0.1),       # Phenylephrine
    229630: ("mcg/kg/min", 0.1),       # Phenylephrine (50/250)
    229632: ("mcg/kg/min", 0.1),       # Phenylephrine (200/250)
    222315: ("units/hour", 2.5 / 60.0),  # Vasopressin
}
# Raw-rate ceilings used to contain obvious charting errors (e.g. the
# 1,069 mcg/kg/min dopamine entry in the raw table).  Values above these are
# clipped, not dropped, so the hour still reflects that a vasopressor ran.
VASOPRESSOR_RATE_CAPS = {
    221906: 3.0,    # Norepinephrine, mcg/kg/min
    221289: 3.0,    # Epinephrine, mcg/kg/min
    229617: 3.0,    # Epinephrine., mcg/kg/min
    221662: 30.0,   # Dopamine, mcg/kg/min
    221749: 15.0,   # Phenylephrine, mcg/kg/min
    229630: 15.0,   # Phenylephrine (50/250), mcg/kg/min
    229632: 15.0,   # Phenylephrine (200/250), mcg/kg/min
    222315: 10.0,   # Vasopressin, units/hour
}
# Angiotensin II and inotropes (dobutamine, milrinone) are deliberately not
# converted: no broadly accepted NE-equivalent factor, and they are rare here.

# --- Action-space bin edges ------------------------------------------------
IV_FLUID_EDGES = [0, 250, 500, 1000]      # mL/hour; level 4 is > 1000
VASOPRESSOR_EDGES = [0, 0.1, 0.2, 0.4]    # NE-equivalent mcg/kg/min; level 4 is > 0.4


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------
def require_data_path() -> str:
    if not MIMIC_DATA_PATH:
        sys.exit(
            "ERROR: MIMIC_DATA_PATH is not set.\n"
            "Set it to the folder containing hosp/ and icu/, e.g.:\n"
            r"  set MIMIC_DATA_PATH=D:\FYP\Code\CuraSense\data\mimic-iv-3.1\mimic-iv-3.1"
        )
    if not os.path.isdir(MIMIC_DATA_PATH):
        sys.exit(f"ERROR: MIMIC_DATA_PATH does not exist: {MIMIC_DATA_PATH}")
    return MIMIC_DATA_PATH


def now() -> float:
    return time.time()


def log_mem(label: str, peak: dict) -> None:
    if psutil is None:
        return
    rss_gb = psutil.Process(os.getpid()).memory_info().rss / 1e9
    peak["gb"] = max(peak.get("gb", 0.0), rss_gb)
    print(f"  [memory] {label}: {rss_gb:.2f} GB current / {peak['gb']:.2f} GB peak")


def bin_levels(values: np.ndarray, edges: list[float]) -> np.ndarray:
    """
    Map continuous values to discrete levels.

    `edges` includes the zero point and the positive upper bounds, e.g.
    [0, 250, 500, 1000] -> levels 0, 1, 2, 3, 4.  searchsorted with side='left'
    keeps boundary values in the lower level (250 -> level 1, 250.1 -> level 2).
    """
    bounds = np.asarray(edges, dtype=float)
    levels = np.searchsorted(bounds, values, side="left")
    return np.clip(levels, 0, len(bounds)).astype(np.int8)


# ---------------------------------------------------------------------------
# Step 1 — resolve itemids from lookup tables first
# ---------------------------------------------------------------------------
def resolve_itemids(data_path: str) -> dict:
    items_path = os.path.join(data_path, "icu", "d_items.csv.gz")
    labs_path = os.path.join(data_path, "hosp", "d_labitems.csv.gz")

    d_items = pd.read_csv(
        items_path, compression="gzip",
        usecols=["itemid", "label", "linksto", "unitname"],
    )
    d_labitems = pd.read_csv(
        labs_path, compression="gzip",
        usecols=["itemid", "label", "fluid", "category"],
    )

    resolved = {}

    print("\n  Vitals / fluids / vasopressors (d_items):")
    for itemid in sorted(set(VITAL_KINDS) | CRYSTALLOID_ITEMIDS | set(VASOPRESSOR_FACTORS) | URINE_ITEMIDS):
        row = d_items.loc[d_items["itemid"] == itemid]
        if row.empty:
            print(f"    [WARNING] itemid {itemid} not found in d_items")
            continue
        record = row.iloc[0]
        resolved[str(itemid)] = {
            "label": str(record["label"]),
            "linksto": str(record["linksto"]),
            "unitname": str(record["unitname"]),
        }
        print(f"    {itemid:>8}  {record['linksto']:<12} {record['label']}  [{record['unitname']}]")

    print("\n  Labs (d_labitems):")
    for itemid in sorted(LAB_KINDS):
        row = d_labitems.loc[d_labitems["itemid"] == itemid]
        if row.empty:
            print(f"    [WARNING] itemid {itemid} not found in d_labitems")
            continue
        record = row.iloc[0]
        resolved[str(itemid)] = {
            "label": str(record["label"]),
            "linksto": "labevents",
            "unitname": None,
        }
        print(f"    {itemid:>8}  {record['label']}  ({record['fluid']} / {record['category']})")

    return resolved


# ---------------------------------------------------------------------------
# Cohort + hourly grid
# ---------------------------------------------------------------------------
def load_stays(data_path: str) -> pd.DataFrame:
    if not os.path.isfile(COHORT_PATH):
        sys.exit(f"ERROR: cohort file not found: {COHORT_PATH}\nRun cohort_selection.py first.")

    cohort = pd.read_parquet(COHORT_PATH)
    icu = pd.read_csv(
        os.path.join(data_path, "icu", "icustays.csv.gz"),
        compression="gzip",
        usecols=["stay_id", "intime", "outtime"],
        parse_dates=["intime", "outtime"],
    )
    stays = cohort.merge(icu, on="stay_id", how="left")
    missing_times = stays["intime"].isna() | stays["outtime"].isna()
    if missing_times.any():
        print(f"  [WARNING] dropping {int(missing_times.sum())} cohort stays with missing intime/outtime")
    stays = stays.loc[~missing_times].copy()

    duration_hours = (stays["outtime"] - stays["intime"]).dt.total_seconds() / 3600.0
    stays["n_hours"] = np.ceil(duration_hours).clip(lower=1).astype("int64")
    stays = stays.loc[stays["n_hours"] > 0].reset_index(drop=True)

    print(f"  cohort stays kept: {len(stays):,}")
    print(f"  total hourly rows: {int(stays['n_hours'].sum()):,}")
    return stays


def build_hour_grid(stays: pd.DataFrame) -> pd.DataFrame:
    counts = stays["n_hours"].to_numpy(dtype="int64")
    repeat_index = np.repeat(np.arange(len(stays)), counts)
    grid = stays.iloc[repeat_index][
        ["subject_id", "hadm_id", "stay_id", "intime", "outtime", "n_hours"]
    ].reset_index(drop=True)
    grid["hour_idx"] = np.concatenate([np.arange(n, dtype="int64") for n in counts])
    grid["timestamp"] = grid["intime"] + pd.to_timedelta(grid["hour_idx"], unit="h")
    return grid


# ---------------------------------------------------------------------------
# Step 2a — vitals from chartevents
# ---------------------------------------------------------------------------
def collect_vitals(data_path: str, stays: pd.DataFrame, peak: dict) -> pd.DataFrame:
    path = os.path.join(data_path, "icu", "chartevents.csv.gz")
    stay_ids = set(stays["stay_id"].tolist())
    intime_map = stays.set_index("stay_id")["intime"]
    n_hours_map = stays.set_index("stay_id")["n_hours"]
    lo_map = {k: v[0] for k, v in VITAL_RANGES.items()}
    hi_map = {k: v[1] for k, v in VITAL_RANGES.items()}

    parts = []
    raw_rows = 0
    kept_rows = 0
    started = now()

    for i, chunk in enumerate(pd.read_csv(
        path, compression="gzip", chunksize=CHUNK_SIZE,
        usecols=["stay_id", "charttime", "itemid", "valuenum"],
        dtype={"itemid": "int32"},
    )):
        raw_rows += len(chunk)
        chunk = chunk.loc[chunk["stay_id"].isin(stay_ids) & chunk["itemid"].isin(VITAL_KINDS)]
        if chunk.empty:
            continue
        chunk = chunk.copy()
        chunk["valuenum"] = pd.to_numeric(chunk["valuenum"], errors="coerce")
        chunk["charttime"] = pd.to_datetime(chunk["charttime"], errors="coerce")
        chunk = chunk.dropna(subset=["valuenum", "charttime"])
        if chunk.empty:
            continue

        chunk["intime"] = chunk["stay_id"].map(intime_map)
        chunk = chunk.dropna(subset=["intime"])
        offset = (chunk["charttime"] - chunk["intime"]).dt.total_seconds() / 3600.0
        chunk["hour_idx"] = np.floor(offset).astype("int64")
        chunk["n_hours"] = chunk["stay_id"].map(n_hours_map)
        chunk = chunk.loc[
            (chunk["hour_idx"] >= 0) & (chunk["hour_idx"] < chunk["n_hours"])
        ]
        if chunk.empty:
            continue

        lo = chunk["itemid"].map(lo_map)
        hi = chunk["itemid"].map(hi_map)
        chunk = chunk.loc[chunk["valuenum"].between(lo, hi)]
        if chunk.empty:
            continue

        chunk["kind"] = chunk["itemid"].map(VITAL_KINDS)
        kept_rows += len(chunk)
        parts.append(
            chunk.groupby(["stay_id", "hour_idx", "kind"], as_index=False)["valuenum"].mean()
        )

        if (i + 1) % 25 == 0:
            elapsed = now() - started
            print(f"    chunk {i + 1:,}: raw {raw_rows:,} | kept {kept_rows:,} | {elapsed:.0f}s")
            log_mem("chartevents", peak)

    if not parts:
        sys.exit("ERROR: no vital-sign rows found for the cohort.")

    vitals = pd.concat(parts, ignore_index=True)
    vitals = vitals.groupby(["stay_id", "hour_idx", "kind"], as_index=False)["valuenum"].mean()
    wide = vitals.pivot_table(
        index=["stay_id", "hour_idx"], columns="kind", values="valuenum", aggfunc="mean"
    ).reset_index()

    for col in ("map_direct", "sbp", "dbp", "heart_rate"):
        if col not in wide.columns:
            wide[col] = np.nan

    derived_map = (wide["sbp"] + 2.0 * wide["dbp"]) / 3.0
    wide["map_value"] = wide["map_direct"].fillna(derived_map)

    print(f"  chartevents: scanned {raw_rows:,} rows, kept {kept_rows:,} cohort rows")
    keep = ["stay_id", "hour_idx", "map_value", "heart_rate"]
    return wide[keep].copy()


# ---------------------------------------------------------------------------
# Step 2b — labs from labevents
# ---------------------------------------------------------------------------
def collect_labs(data_path: str, stays: pd.DataFrame, peak: dict) -> pd.DataFrame:
    path = os.path.join(data_path, "hosp", "labevents.csv.gz")
    hadm_ids = set(stays["hadm_id"].tolist())
    stay_intervals = stays[["hadm_id", "stay_id", "intime", "outtime"]].copy()
    lo_map = {k: v[0] for k, v in LAB_RANGES.items()}
    hi_map = {k: v[1] for k, v in LAB_RANGES.items()}

    parts = []
    raw_rows = 0
    kept_rows = 0
    started = now()

    for i, chunk in enumerate(pd.read_csv(
        path, compression="gzip", chunksize=CHUNK_SIZE,
        usecols=["hadm_id", "itemid", "charttime", "valuenum"],
        dtype={"itemid": "int32"},
    )):
        raw_rows += len(chunk)
        chunk = chunk.copy()
        chunk["hadm_id"] = pd.to_numeric(chunk["hadm_id"], errors="coerce")
        chunk = chunk.loc[chunk["hadm_id"].isin(hadm_ids) & chunk["itemid"].isin(LAB_KINDS)]
        if chunk.empty:
            continue

        chunk["valuenum"] = pd.to_numeric(chunk["valuenum"], errors="coerce")
        chunk["charttime"] = pd.to_datetime(chunk["charttime"], errors="coerce")
        chunk = chunk.dropna(subset=["hadm_id", "valuenum", "charttime"])
        if chunk.empty:
            continue

        merged = chunk.merge(stay_intervals, on="hadm_id", how="inner")
        merged = merged.loc[
            (merged["charttime"] >= merged["intime"]) & (merged["charttime"] <= merged["outtime"])
        ]
        if merged.empty:
            continue

        offset = (merged["charttime"] - merged["intime"]).dt.total_seconds() / 3600.0
        merged["hour_idx"] = np.floor(offset).astype("int64")

        lo = merged["itemid"].map(lo_map)
        hi = merged["itemid"].map(hi_map)
        merged = merged.loc[merged["valuenum"].between(lo, hi)]
        if merged.empty:
            continue

        merged["kind"] = merged["itemid"].map(LAB_KINDS)
        kept_rows += len(merged)
        parts.append(
            merged.groupby(["stay_id", "hour_idx", "kind"], as_index=False)["valuenum"].mean()
        )

        if (i + 1) % 25 == 0:
            print(f"    chunk {i + 1:,}: raw {raw_rows:,} | kept {kept_rows:,} | {now() - started:.0f}s")
            log_mem("labevents", peak)

    print(f"  labevents: scanned {raw_rows:,} rows, kept {kept_rows:,} cohort rows")
    if not parts:
        return pd.DataFrame(columns=["stay_id", "hour_idx", "lactate", "creatinine"])

    labs = pd.concat(parts, ignore_index=True)
    labs = labs.groupby(["stay_id", "hour_idx", "kind"], as_index=False)["valuenum"].mean()
    wide = labs.pivot_table(
        index=["stay_id", "hour_idx"], columns="kind", values="valuenum", aggfunc="mean"
    ).reset_index()
    for col in ("lactate", "creatinine"):
        if col not in wide.columns:
            wide[col] = np.nan
    return wide[["stay_id", "hour_idx", "lactate", "creatinine"]]


# ---------------------------------------------------------------------------
# Step 2c — urine output from outputevents
# ---------------------------------------------------------------------------
def collect_urine(data_path: str, stays: pd.DataFrame, peak: dict) -> pd.DataFrame:
    path = os.path.join(data_path, "icu", "outputevents.csv.gz")
    stay_ids = set(stays["stay_id"].tolist())
    intime_map = stays.set_index("stay_id")["intime"]
    n_hours_map = stays.set_index("stay_id")["n_hours"]

    parts = []
    raw_rows = 0
    kept_rows = 0
    started = now()

    for i, chunk in enumerate(pd.read_csv(
        path, compression="gzip", chunksize=CHUNK_SIZE,
        usecols=["stay_id", "charttime", "itemid", "value"],
        dtype={"itemid": "int32"},
    )):
        raw_rows += len(chunk)
        chunk = chunk.loc[chunk["stay_id"].isin(stay_ids) & chunk["itemid"].isin(URINE_ITEMIDS)]
        if chunk.empty:
            continue
        chunk = chunk.copy()
        chunk["value"] = pd.to_numeric(chunk["value"], errors="coerce")
        chunk["charttime"] = pd.to_datetime(chunk["charttime"], errors="coerce")
        chunk = chunk.dropna(subset=["value", "charttime"])
        chunk = chunk.loc[chunk["value"].between(0, 5000)]
        if chunk.empty:
            continue

        chunk["intime"] = chunk["stay_id"].map(intime_map)
        chunk = chunk.dropna(subset=["intime"])
        offset = (chunk["charttime"] - chunk["intime"]).dt.total_seconds() / 3600.0
        chunk["hour_idx"] = np.floor(offset).astype("int64")
        chunk["n_hours"] = chunk["stay_id"].map(n_hours_map)
        chunk = chunk.loc[
            (chunk["hour_idx"] >= 0) & (chunk["hour_idx"] < chunk["n_hours"])
        ]
        if chunk.empty:
            continue

        sign = np.where(chunk["itemid"].isin(URINE_ITEMIDS_NEGATIVE), -1.0, 1.0)
        chunk["volume_ml"] = chunk["value"].to_numpy() * sign
        kept_rows += len(chunk)
        parts.append(
            chunk.groupby(["stay_id", "hour_idx"], as_index=False)["volume_ml"].sum()
        )

        if (i + 1) % 25 == 0:
            print(f"    chunk {i + 1:,}: raw {raw_rows:,} | kept {kept_rows:,} | {now() - started:.0f}s")
            log_mem("outputevents", peak)

    print(f"  outputevents: scanned {raw_rows:,} rows, kept {kept_rows:,} cohort rows")
    if not parts:
        return pd.DataFrame(columns=["stay_id", "hour_idx", "urine_volume_ml"])
    urine = pd.concat(parts, ignore_index=True)
    return urine.groupby(["stay_id", "hour_idx"], as_index=False)["volume_ml"].sum().rename(
        columns={"volume_ml": "urine_volume_ml"}
    )


# ---------------------------------------------------------------------------
# Step 2d — treatments from inputevents
# ---------------------------------------------------------------------------
def allocate_treatments(
    frame: pd.DataFrame,
    values: np.ndarray,
    mode: str,
    stay_ids: set,
    intime_map: pd.Series,
    n_hours_map: pd.Series,
) -> pd.DataFrame:
    """
    Distribute each inputevent over the hourly bins it overlaps.

    mode='fluid': `values` are total mL; each hour receives a share proportional
                  to the fraction of the event's duration in that hour.
    mode='vaso' : `values` are NE-equivalent mcg/kg/min rates; each hour receives
                  rate * overlap_fraction (time-weighted rate over the hour).
    """
    if frame.empty:
        return pd.DataFrame(columns=["stay_id", "hour_idx", "value"])

    work = frame[["stay_id", "starttime", "endtime"]].copy()
    work["intime"] = work["stay_id"].map(intime_map)
    work["n_hours"] = work["stay_id"].map(n_hours_map)
    work = work.dropna(subset=["intime"])
    work = work.loc[work["stay_id"].isin(stay_ids)]
    if work.empty:
        return pd.DataFrame(columns=["stay_id", "hour_idx", "value"])

    start_off = (work["starttime"] - work["intime"]).dt.total_seconds().to_numpy() / 3600.0
    end_off = (work["endtime"] - work["intime"]).dt.total_seconds().to_numpy() / 3600.0
    n_hours = work["n_hours"].to_numpy()
    stay_arr = work["stay_id"].to_numpy()
    value_arr = np.asarray(values, dtype=float)

    # Missing / zero-length intervals: treat as a single-hour event.
    bad = ~np.isfinite(start_off) | ~np.isfinite(end_off) | (end_off <= start_off)
    end_off = np.where(bad, start_off + 1.0, end_off)

    start_off = np.clip(start_off, 0.0, n_hours)
    end_off = np.clip(end_off, 0.0, n_hours)
    duration = end_off - start_off
    valid = duration > 0
    if not valid.any():
        return pd.DataFrame(columns=["stay_id", "hour_idx", "value"])

    acc = defaultdict(float)
    for idx in np.flatnonzero(valid):
        sid = stay_arr[idx]
        s = start_off[idx]
        e = end_off[idx]
        value = value_arr[idx]
        if not np.isfinite(value):
            continue
        first = int(np.floor(s))
        last = int(np.ceil(e)) - 1
        span = e - s
        for hour in range(first, last + 1):
            overlap = min(e, hour + 1.0) - max(s, float(hour))
            if overlap <= 0:
                continue
            if mode == "fluid":
                acc[(sid, hour)] += value * (overlap / span)
            else:  # vaso: time-weighted rate over the one-hour bin
                acc[(sid, hour)] += value * overlap

    if not acc:
        return pd.DataFrame(columns=["stay_id", "hour_idx", "value"])

    out = pd.DataFrame(
        [(sid, hour, val) for (sid, hour), val in acc.items()],
        columns=["stay_id", "hour_idx", "value"],
    )
    return out.groupby(["stay_id", "hour_idx"], as_index=False)["value"].sum()


def collect_treatments(data_path: str, stays: pd.DataFrame, peak: dict):
    path = os.path.join(data_path, "icu", "inputevents.csv.gz")
    stay_ids = set(stays["stay_id"].tolist())
    intime_map = stays.set_index("stay_id")["intime"]
    n_hours_map = stays.set_index("stay_id")["n_hours"]
    treatment_ids = CRYSTALLOID_ITEMIDS | set(VASOPRESSOR_FACTORS)

    fluid_parts = []
    vaso_parts = []
    raw_rows = 0
    fluid_rows = 0
    vaso_rows = 0
    skipped_units = defaultdict(int)
    started = now()

    for i, chunk in enumerate(pd.read_csv(
        path, compression="gzip", chunksize=CHUNK_SIZE,
        usecols=[
            "stay_id", "starttime", "endtime", "itemid",
            "amount", "amountuom", "rate", "rateuom", "patientweight",
        ],
        dtype={"itemid": "int32"},
    )):
        raw_rows += len(chunk)
        chunk = chunk.loc[chunk["stay_id"].isin(stay_ids) & chunk["itemid"].isin(treatment_ids)]
        if chunk.empty:
            continue
        chunk = chunk.copy()
        chunk["starttime"] = pd.to_datetime(chunk["starttime"], errors="coerce")
        chunk["endtime"] = pd.to_datetime(chunk["endtime"], errors="coerce")
        chunk = chunk.dropna(subset=["starttime"])

        # --- crystalloid fluids ---
        fluids = chunk.loc[chunk["itemid"].isin(CRYSTALLOID_ITEMIDS)].copy()
        if not fluids.empty:
            fluids["amount"] = pd.to_numeric(fluids["amount"], errors="coerce")
            fluids = fluids.dropna(subset=["amount"])
            fluids = fluids.loc[fluids["amount"] > 0]
            unit_ok = fluids["amountuom"].astype(str).str.lower().eq("ml")
            skipped_units["fluid_non_ml"] += int((~unit_ok).sum())
            fluids = fluids.loc[unit_ok]
            if not fluids.empty:
                # Drop single orders with an implausible total volume.
                bad_amount = fluids["amount"].to_numpy() > MAX_CRYSTALLOID_ORDER_ML
                skipped_units["fluid_implausible_amount"] += int(bad_amount.sum())
                fluids = fluids.loc[~bad_amount]
            if not fluids.empty:
                allocated = allocate_treatments(
                    fluids, fluids["amount"].to_numpy(), "fluid",
                    stay_ids, intime_map, n_hours_map,
                )
                allocated = allocated.rename(columns={"value": "iv_fluid_ml"})
                fluid_parts.append(allocated)
                fluid_rows += len(fluids)

        # --- vasopressors ---
        vaso = chunk.loc[chunk["itemid"].isin(VASOPRESSOR_FACTORS)].copy()
        if not vaso.empty:
            vaso["rate"] = pd.to_numeric(vaso["rate"], errors="coerce")
            vaso["patientweight"] = pd.to_numeric(vaso["patientweight"], errors="coerce")
            vaso = vaso.dropna(subset=["rate"])
            vaso = vaso.loc[vaso["rate"] > 0]
            if not vaso.empty:
                # Contain obvious charting errors before unit conversion.
                caps = vaso["itemid"].map(VASOPRESSOR_RATE_CAPS)
                clipped = vaso["rate"] > caps
                skipped_units["vaso_rate_clipped"] += int(clipped.sum())
                vaso["rate"] = np.minimum(vaso["rate"].to_numpy(), caps.to_numpy())

                expected_units = vaso["itemid"].map(lambda x: VASOPRESSOR_FACTORS[x][0])
                factors = vaso["itemid"].map(lambda x: VASOPRESSOR_FACTORS[x][1])
                units = vaso["rateuom"].astype(str).str.lower().str.strip()
                ne_rate = np.full(len(vaso), np.nan, dtype=float)

                mcg_kg_min = units.eq("mcg/kg/min")
                mcg_min = units.eq("mcg/min")
                units_hour = units.eq("units/hour")

                ne_rate[mcg_kg_min.to_numpy()] = (
                    vaso.loc[mcg_kg_min, "rate"].to_numpy() * factors.loc[mcg_kg_min].to_numpy()
                )
                # mcg/min -> mcg/kg/min using the charted patient weight.
                weight = vaso.loc[mcg_min, "patientweight"].to_numpy()
                ne_rate[mcg_min.to_numpy()] = np.divide(
                    vaso.loc[mcg_min, "rate"].to_numpy() * factors.loc[mcg_min].to_numpy(),
                    weight,
                    out=np.full(int(mcg_min.sum()), np.nan),
                    where=(weight > 0),
                )
                ne_rate[units_hour.to_numpy()] = (
                    vaso.loc[units_hour, "rate"].to_numpy() * factors.loc[units_hour].to_numpy()
                )

                unexpected = ~(mcg_kg_min | mcg_min | units_hour)
                skipped_units["vaso_unexpected_rateuom"] += int(unexpected.sum())
                # Confirm the unit matches what the conversion factor expects.
                mismatch = units.ne(expected_units.astype(str).str.lower())
                skipped_units["vaso_unit_mismatch"] += int(mismatch.sum())
                ne_rate[mismatch.to_numpy()] = np.nan
                ne_rate[~np.isfinite(ne_rate)] = np.nan

                usable = np.isfinite(ne_rate)
                if usable.any():
                    allocated = allocate_treatments(
                        vaso.loc[usable], ne_rate[usable], "vaso",
                        stay_ids, intime_map, n_hours_map,
                    )
                    allocated = allocated.rename(columns={"value": "vasopressor_ne_rate"})
                    vaso_parts.append(allocated)
                    vaso_rows += int(usable.sum())

        if (i + 1) % 10 == 0:
            print(f"    chunk {i + 1:,}: raw {raw_rows:,} | fluids {fluid_rows:,} | vaso {vaso_rows:,} | {now() - started:.0f}s")
            log_mem("inputevents", peak)

    print(f"  inputevents: scanned {raw_rows:,} rows; usable fluids {fluid_rows:,}, vasopressors {vaso_rows:,}")
    if skipped_units:
        print(f"  inputevents skipped/flagged: {dict(skipped_units)}")

    fluid_df = (
        pd.concat(fluid_parts, ignore_index=True).groupby(["stay_id", "hour_idx"], as_index=False)["iv_fluid_ml"].sum()
        if fluid_parts else pd.DataFrame(columns=["stay_id", "hour_idx", "iv_fluid_ml"])
    )
    vaso_df = (
        pd.concat(vaso_parts, ignore_index=True).groupby(["stay_id", "hour_idx"], as_index=False)["vasopressor_ne_rate"].sum()
        if vaso_parts else pd.DataFrame(columns=["stay_id", "hour_idx", "vasopressor_ne_rate"])
    )
    return fluid_df, vaso_df


# ---------------------------------------------------------------------------
# Step 3 — assemble trajectories
# ---------------------------------------------------------------------------
def assemble(
    grid: pd.DataFrame,
    vitals: pd.DataFrame,
    labs: pd.DataFrame,
    urine: pd.DataFrame,
    fluids: pd.DataFrame,
    vaso: pd.DataFrame,
) -> pd.DataFrame:
    traj = grid.copy()
    traj = traj.merge(vitals, on=["stay_id", "hour_idx"], how="left")
    traj = traj.merge(labs, on=["stay_id", "hour_idx"], how="left")
    traj = traj.merge(urine, on=["stay_id", "hour_idx"], how="left")
    traj = traj.merge(fluids, on=["stay_id", "hour_idx"], how="left")
    traj = traj.merge(vaso, on=["stay_id", "hour_idx"], how="left")
    traj = traj.sort_values(["stay_id", "hour_idx"]).reset_index(drop=True)

    # --- urine: trailing average hourly rate; missing hours count as zero ---
    traj["urine_volume_ml"] = traj["urine_volume_ml"].fillna(0.0)
    rolling_urine = traj.groupby("stay_id")["urine_volume_ml"].transform(
        lambda s: s.rolling(URINE_SMOOTHING_HOURS, min_periods=1).sum()
    )
    divisor = np.minimum(traj["hour_idx"].to_numpy() + 1, URINE_SMOOTHING_HOURS)
    traj["urine_output"] = rolling_urine.to_numpy() / divisor

    # --- vitals / labs: past-only forward fill, then cohort median ---
    for col in ("map_value", "heart_rate", "lactate", "creatinine"):
        traj[col] = traj.groupby("stay_id")[col].ffill()
        median = float(traj[col].median())
        traj[col] = traj[col].fillna(median)

    for col in FEATURE_COLUMNS:
        lo, hi = PLAUSIBLE_RANGES[col]
        traj[col] = traj[col].clip(lo, hi)

    # --- actions: no recorded treatment in an hour means level 0 -----------
    traj["iv_fluid_ml"] = traj["iv_fluid_ml"].fillna(0.0).clip(lower=0.0)
    capped_fluid_hours = int((traj["iv_fluid_ml"] > MAX_HOURLY_CRYSTALLOID_ML).sum())
    if capped_fluid_hours:
        print(f"  capped {capped_fluid_hours:,} hourly fluid values at "
              f"{MAX_HOURLY_CRYSTALLOID_ML:.0f} mL/h")
    traj["iv_fluid_ml"] = traj["iv_fluid_ml"].clip(upper=MAX_HOURLY_CRYSTALLOID_ML)
    traj["vasopressor_ne_rate"] = traj["vasopressor_ne_rate"].fillna(0.0).clip(lower=0.0)

    traj["iv_fluid_level"] = bin_levels(traj["iv_fluid_ml"].to_numpy(), IV_FLUID_EDGES).astype("int8")
    traj["vasopressor_level"] = bin_levels(
        traj["vasopressor_ne_rate"].to_numpy(), VASOPRESSOR_EDGES
    ).astype("int8")
    traj["action_id"] = (
        traj["iv_fluid_level"].astype("int16") * ACTION_GRID
        + traj["vasopressor_level"].astype("int16")
    ).astype("int16")

    # --- next state: shift within each stay; terminal rows repeat current ---
    for col in FEATURE_COLUMNS:
        traj[f"next_{col}"] = traj.groupby("stay_id")[col].shift(-1)
    traj["done"] = traj["hour_idx"] >= traj.groupby("stay_id")["hour_idx"].transform("max")
    for col in FEATURE_COLUMNS:
        terminal = traj["done"].to_numpy()
        traj.loc[terminal, f"next_{col}"] = traj.loc[terminal, col]

    # Compact numeric dtypes for the artifact.
    for col in FEATURE_COLUMNS + [f"next_{c}" for c in FEATURE_COLUMNS]:
        traj[col] = traj[col].astype("float32")
    traj["iv_fluid_ml"] = traj["iv_fluid_ml"].astype("float32")
    traj["vasopressor_ne_rate"] = traj["vasopressor_ne_rate"].astype("float32")
    traj["done"] = traj["done"].astype(bool)

    columns = [
        "subject_id", "hadm_id", "stay_id", "hour_idx", "timestamp",
        *FEATURE_COLUMNS,
        "iv_fluid_ml", "vasopressor_ne_rate",
        "iv_fluid_level", "vasopressor_level", "action_id",
        *[f"next_{c}" for c in FEATURE_COLUMNS],
        "done",
    ]
    return traj[columns].copy()


# ---------------------------------------------------------------------------
# Step 4 — save artifacts + structural checks
# ---------------------------------------------------------------------------
def save_metadata(itemids: dict) -> None:
    action_space = {
        "time_step_hours": HOURS,
        "n_actions": N_ACTIONS,
        "grid": f"{ACTION_GRID}x{ACTION_GRID}",
        "action_id_formula": "iv_fluid_level * 5 + vasopressor_level",
        "iv_fluid": {
            "unit": "mL during the hour",
            "levels": {
                "0": "0 mL (no crystalloid)",
                "1": "1-250 mL",
                "2": "251-500 mL",
                "3": "501-1000 mL",
                "4": "> 1000 mL",
            },
            "upper_bounds": IV_FLUID_EDGES[1:],
        },
        "vasopressor": {
            "unit": "norepinephrine-equivalent mcg/kg/min (hourly time-weighted average)",
            "levels": {
                "0": "0 (no vasopressor)",
                "1": "0 < x <= 0.10",
                "2": "0.10 < x <= 0.20",
                "3": "0.20 < x <= 0.40",
                "4": "x > 0.40",
            },
            "upper_bounds": VASOPRESSOR_EDGES[1:],
            "conversion_factors": {
                str(itemid): {"unit": unit, "factor": factor}
                for itemid, (unit, factor) in VASOPRESSOR_FACTORS.items()
            },
            "note": (
                "NE-equivalent conversion is a documented research approximation, "
                "not a validated clinical dosing protocol. Angiotensin II and "
                "inotropes are excluded."
            ),
        },
        "crystalloid_itemids": sorted(CRYSTALLOID_ITEMIDS),
        "excluded_fluid_itemids": {
            "226364": "OR Crystalloid Intake — whole-case total, not hourly",
            "226375": "PACU Crystalloid Intake — whole-case total, not hourly",
        },
        "max_crystalloid_order_ml": MAX_CRYSTALLOID_ORDER_ML,
        "max_hourly_crystalloid_ml": MAX_HOURLY_CRYSTALLOID_ML,
        "vasopressor_rate_caps": {str(k): v for k, v in VASOPRESSOR_RATE_CAPS.items()},
        "urine_itemids": {
            "positive": sorted(URINE_ITEMIDS_POSITIVE),
            "negative": sorted(URINE_ITEMIDS_NEGATIVE),
        },
        "urine_output_definition": (
            f"trailing {URINE_SMOOTHING_HOURS}-hour average urine rate (mL/hour); "
            "hours with no charted output count as zero"
        ),
    }
    with open(ACTION_SPACE_PATH, "w", encoding="utf-8") as handle:
        json.dump(action_space, handle, indent=2)

    with open(ITEMIDS_PATH, "w", encoding="utf-8") as handle:
        json.dump(itemids, handle, indent=2)


def structural_checks(traj: pd.DataFrame) -> None:
    """Cheap structural checks that the trajectory table is well-formed."""
    print("\n  Structural checks:")
    print(f"    rows: {len(traj):,} | stays: {traj['stay_id'].nunique():,}")

    contiguous = (
        traj.groupby("stay_id")["hour_idx"]
        .agg(lambda s: bool((s.diff().iloc[1:] == 1).all()))
        .all()
    )
    print(f"    hourly indices contiguous per stay: {bool(contiguous)}")

    terminal_ok = bool((traj.groupby("stay_id")["done"].sum() == 1).all())
    print(f"    one terminal row per stay: {terminal_ok}")

    # next_state must exactly equal the following row's current state.
    check_cols = ["map_value", "heart_rate", "lactate", "urine_output", "creatinine"]
    shifted = traj.groupby("stay_id")[check_cols].shift(-1)
    non_terminal = ~traj["done"].to_numpy()
    matches = []
    for col in check_cols:
        actual = traj.loc[non_terminal, f"next_{col}"].to_numpy()
        expected = shifted.loc[non_terminal, col].to_numpy()
        matches.append(np.allclose(actual, expected, equal_nan=True))
    print(f"    next_state == next row's state: {bool(np.all(matches))}")

    print("    leakage rule: states use only observations from hours <= t;")
    print("    forward-fill is past-only; no back-fill is used.")

    action_counts = traj["action_id"].value_counts().reindex(range(N_ACTIONS), fill_value=0)
    print("\n  Action distribution (action_id: rows):")
    for action_id, count in action_counts.items():
        print(f"    A{action_id:>2}: {int(count):>9,}")


def main():
    data_path = require_data_path()
    peak = {}

    print("CuraSense — Phase 3: Cleaning, Trajectories, Action Space")
    print(f"Data path: {data_path}")
    print(f"Timestep: {HOURS}h | action space: {ACTION_GRID}x{ACTION_GRID} = {N_ACTIONS}")
    print(f"Artifacts: {ARTIFACTS_DIR}")
    print("\nReading lookup tables first (d_items, d_labitems) ...")
    itemids = resolve_itemids(data_path)

    print("\n1. Loading Phase 2 cohort and building the hourly grid ...")
    stays = load_stays(data_path)
    grid = build_hour_grid(stays)
    log_mem("hour grid", peak)

    print("\n2. Reading vitals from icu/chartevents.csv.gz (chunked, filtered) ...")
    vitals = collect_vitals(data_path, stays, peak)
    log_mem("after chartevents", peak)

    print("\n3. Reading labs from hosp/labevents.csv.gz (chunked, filtered) ...")
    labs = collect_labs(data_path, stays, peak)
    log_mem("after labevents", peak)

    print("\n4. Reading urine output from icu/outputevents.csv.gz (chunked, filtered) ...")
    urine = collect_urine(data_path, stays, peak)
    log_mem("after outputevents", peak)

    print("\n5. Reading treatments from icu/inputevents.csv.gz (chunked, filtered) ...")
    fluids, vaso = collect_treatments(data_path, stays, peak)
    log_mem("after inputevents", peak)

    print("\n6. Assembling hourly state-action-next-state trajectories ...")
    traj = assemble(grid, vitals, labs, urine, fluids, vaso)
    log_mem("assembled trajectories", peak)

    print("\n7. Saving artifacts (raw MIMIC data is not copied or extracted) ...")
    os.makedirs(ARTIFACTS_DIR, exist_ok=True)
    traj.to_parquet(TRAJECTORY_PATH, index=False, compression="zstd")

    stats = compute_feature_stats(traj[FEATURE_COLUMNS])
    save_feature_stats(stats, FEATURE_STATS_PATH)
    save_metadata(itemids)

    print(f"  trajectories:            {TRAJECTORY_PATH}")
    print(f"  action space:            {ACTION_SPACE_PATH}")
    print(f"  preprocessing stats:     {FEATURE_STATS_PATH}")
    print(f"  resolved itemids:        {ITEMIDS_PATH}")

    structural_checks(traj)

    print("\n" + "=" * 70)
    print("PHASE 3 SUMMARY")
    print("=" * 70)
    print(f"  Trajectory rows:  {len(traj):,}")
    print(f"  ICU stays:        {traj['stay_id'].nunique():,}")
    print(f"  Patients:         {traj['subject_id'].nunique():,}")
    print(f"  Actions:          {N_ACTIONS} (5 fluid x 5 vasopressor)")
    print(f"  Terminal rows:    {int(traj['done'].sum()):,}")
    print(f"  Feature medians:  { {c: round(stats[c]['median'], 3) for c in FEATURE_COLUMNS} }")
    if psutil is not None:
        print(f"  Peak process RSS: {peak.get('gb', 0.0):.2f} GB")
    print("\nDone. This phase used only chunked, filtered reads of the .csv.gz files.")


if __name__ == "__main__":
    main()

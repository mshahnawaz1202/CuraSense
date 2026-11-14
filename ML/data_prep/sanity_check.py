"""
CuraSense — Phase 1: MIMIC-IV v3.1 Sanity Check
=================================================
Reads each expected .csv.gz file (header + 5-row sample, never the full file)
and confirms the expected key columns exist.

Usage (from ML/):
    python data_prep/sanity_check.py

Reads MIMIC_DATA_PATH from environment or falls back to the default project path.
All files are .csv.gz — we read them directly with compression="gzip".
DO NOT extract to raw .csv first.
"""

import os
import sys
import pandas as pd

# ---------------------------------------------------------------------------
# Data root — from env var, else default project path
# ---------------------------------------------------------------------------
MIMIC_DATA_PATH = os.environ.get(
    "MIMIC_DATA_PATH",
    r"D:\FYP\Code\CuraSense\data\mimic-iv-3.1\mimic-iv-3.1",
)

# ---------------------------------------------------------------------------
# Expected files and the key columns we need from each
# ---------------------------------------------------------------------------
EXPECTED_FILES = [
    # (relative path inside MIMIC_DATA_PATH, list of key columns to verify)
    ("hosp/patients.csv.gz",          ["subject_id"]),
    ("hosp/admissions.csv.gz",        ["subject_id", "hadm_id"]),
    ("hosp/diagnoses_icd.csv.gz",     ["subject_id", "hadm_id", "icd_code", "icd_version"]),
    ("hosp/d_icd_diagnoses.csv.gz",   ["icd_code", "icd_version"]),
    ("hosp/labevents.csv.gz",         ["subject_id", "hadm_id", "itemid"]),
    ("hosp/d_labitems.csv.gz",        ["itemid"]),
    ("icu/icustays.csv.gz",           ["subject_id", "hadm_id", "stay_id"]),
    ("icu/chartevents.csv.gz",        ["subject_id", "hadm_id", "stay_id", "itemid"]),
    ("icu/d_items.csv.gz",            ["itemid"]),
    ("icu/outputevents.csv.gz",       ["subject_id", "hadm_id", "stay_id"]),
    ("icu/inputevents.csv.gz",        ["subject_id", "hadm_id", "stay_id", "itemid"]),
]


def check_file(rel_path, key_columns):
    """Read header + 5 rows of a .csv.gz file and verify key columns."""
    full_path = os.path.join(MIMIC_DATA_PATH, rel_path)

    if not os.path.isfile(full_path):
        return False, f"MISSING: {full_path}"

    try:
        df = pd.read_csv(full_path, compression="gzip", nrows=5)
    except Exception as exc:
        return False, f"ERROR reading {full_path}: {exc}"

    cols = list(df.columns)
    missing_cols = [c for c in key_columns if c not in cols]

    print(f"\n{'='*70}")
    print(f"FILE: {rel_path}")
    print(f"  Path:    {full_path}")
    print(f"  Columns: {cols}")
    print(f"  Sample ({len(df)} rows):")
    print(df.to_string(index=False, max_colwidth=30))

    if missing_cols:
        print(f"  [WARNING] MISSING expected columns: {missing_cols}")
        return False, f"{rel_path}: missing columns {missing_cols}"

    print(f"  [OK] All key columns present: {key_columns}")
    return True, None


def main():
    print(f"MIMIC-IV v3.1 Sanity Check")
    print(f"Data path: {MIMIC_DATA_PATH}")
    print(f"Checking {len(EXPECTED_FILES)} files...\n")

    if not os.path.isdir(MIMIC_DATA_PATH):
        print(f"ERROR: Data directory does not exist: {MIMIC_DATA_PATH}")
        sys.exit(1)

    results = []
    for rel_path, key_cols in EXPECTED_FILES:
        ok, err = check_file(rel_path, key_cols)
        results.append((rel_path, ok, err))

    # --- Summary ---
    print(f"\n{'='*70}")
    print("SUMMARY")
    print(f"{'='*70}")
    passed = [r for r in results if r[1]]
    failed = [r for r in results if not r[1]]

    for rel_path, ok, _ in results:
        status = "[PASS]" if ok else "[FAIL]"
        print(f"  {status} {rel_path}")

    print(f"\n{len(passed)}/{len(results)} files OK.")

    if failed:
        print("\nISSUES:")
        for rel_path, _, err in failed:
            print(f"  - {err}")
        sys.exit(1)
    else:
        print("\nAll files found and verified. Ready for Phase 2 (cohort extraction).")


if __name__ == "__main__":
    main()

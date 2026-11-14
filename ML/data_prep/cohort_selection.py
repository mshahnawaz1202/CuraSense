"""
CuraSense — Phase 2: Sepsis Cohort Extraction
=============================================

Builds a pragmatic, ICD-code-based sepsis cohort from MIMIC-IV v3.1 and saves
the resulting (subject_id, hadm_id, stay_id) cohort to ML/artifacts/cohort.parquet.

Cohort definition (pragmatic proxy, NOT full Sepsis-3):
  ICD-10 diagnoses beginning with:
      A41*    — other/unspecified sepsis
      R65.2*  — severe sepsis
  ICD-9 diagnoses beginning with:
      038*    — septicaemia
      995.9*  — systemic inflammatory response syndrome (SIRS)

A full Sepsis-3 definition (suspected infection + SOFA score increase) is more
rigorous. It is deliberately NOT implemented here: this ICD-code proxy is a
defensible FYP-stage cohort, and the tradeoff should be flagged in the report
rather than silently upgraded later. See Guide.md Section 2.

Usage (from ML/, with MIMIC_DATA_PATH set):
    set MIMIC_DATA_PATH=D:\\FYP\\Code\\CuraSense\\data\\mimic-iv-3.1\\mimic-iv-3.1
    python data_prep/cohort_selection.py

All files are .csv.gz and are read directly with compression="gzip".
DO NOT extract them to raw .csv first.
"""

import os
import sys

import pandas as pd

# ---------------------------------------------------------------------------
# Paths / configuration
# ---------------------------------------------------------------------------
MIMIC_DATA_PATH = os.environ.get("MIMIC_DATA_PATH")

# ML/artifacts/ — gitignored; created on first run.
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ARTIFACTS_DIR = os.path.normpath(os.path.join(SCRIPT_DIR, "..", "artifacts"))
COHORT_PATH = os.path.join(ARTIFACTS_DIR, "cohort.parquet")

# ICD prefix matching, by ICD version. Codes in MIMIC-IV are stored without
# decimal points (e.g. "99591" for 995.91), so prefixes are written that way.
ICD10_PREFIXES = ("A41", "R652")
ICD9_PREFIXES = ("038", "9959")

# Chunk size for the (still modest) diagnoses table. Chunking keeps the script's
# memory profile flat and mirrors the pattern needed for the big event tables.
CHUNK_SIZE = 1_000_000


def require_data_path():
    """Return MIMIC_DATA_PATH, failing loudly if it is not configured."""
    if not MIMIC_DATA_PATH:
        sys.exit(
            "ERROR: MIMIC_DATA_PATH is not set.\n"
            "Set it to the folder that contains hosp/ and icu/, e.g.:\n"
            r"  set MIMIC_DATA_PATH=D:\FYP\Code\CuraSense\data\mimic-iv-3.1\mimic-iv-3.1"
        )
    if not os.path.isdir(MIMIC_DATA_PATH):
        sys.exit(f"ERROR: MIMIC_DATA_PATH does not exist: {MIMIC_DATA_PATH}")
    return MIMIC_DATA_PATH


def normalize_code(series):
    """Uppercase, trim, and remove decimal points from ICD code strings."""
    return series.astype("string").str.strip().str.upper().str.replace(".", "", regex=False)


def is_sepsis_code(codes, versions):
    """
    Vectorized sepsis-code predicate.

    ICD-10 codes are matched against ICD10_PREFIXES, ICD-9 codes against
    ICD9_PREFIXES. The version-specific split avoids false matches across
    coding systems (e.g. ICD-9 "038" vs ICD-10 "A41").
    """
    icd10 = versions.eq("10")
    icd9 = versions.eq("9")

    code10 = codes[icd10].fillna("")
    code9 = codes[icd9].fillna("")

    match10 = code10.str.startswith(ICD10_PREFIXES, na=False)
    match9 = code9.str.startswith(ICD9_PREFIXES, na=False)

    result = pd.Series(False, index=codes.index, dtype=bool)
    result.loc[match10.index] = match10.to_numpy(dtype=bool)
    result.loc[match9.index] = match9.to_numpy(dtype=bool)
    return result


def select_sepsis_admissions(data_path):
    """
    Scan hosp/diagnoses_icd.csv.gz in chunks and return one row per
    (subject_id, hadm_id) admission that carries a sepsis-related code,
    plus the set of matched codes for reporting.

    Only the sepsis-matching rows are retained — the full table is never
    materialized in memory.
    """
    dx_path = os.path.join(data_path, "hosp", "diagnoses_icd.csv.gz")
    if not os.path.isfile(dx_path):
        sys.exit(f"ERROR: missing required file: {dx_path}")

    matched_frames = []
    total_rows = 0

    for chunk in pd.read_csv(
        dx_path,
        compression="gzip",
        dtype=str,
        chunksize=CHUNK_SIZE,
        usecols=["subject_id", "hadm_id", "icd_code", "icd_version"],
    ):
        total_rows += len(chunk)
        chunk["icd_code"] = normalize_code(chunk["icd_code"])
        chunk["icd_version"] = chunk["icd_version"].astype(str).str.strip()
        chunk["subject_id"] = pd.to_numeric(chunk["subject_id"], errors="coerce")
        chunk["hadm_id"] = pd.to_numeric(chunk["hadm_id"], errors="coerce")

        mask = is_sepsis_code(chunk["icd_code"], chunk["icd_version"])
        if mask.any():
            matched_frames.append(chunk.loc[mask].copy())

    if not matched_frames:
        sys.exit("ERROR: no sepsis-related diagnoses found — check the data and code filters.")

    matches = pd.concat(matched_frames, ignore_index=True)
    matches = matches.dropna(subset=["subject_id", "hadm_id"]).copy()
    matches["subject_id"] = matches["subject_id"].astype("int64")
    matches["hadm_id"] = matches["hadm_id"].astype("int64")

    print(f"  scanned diagnosis rows: {total_rows:,}")
    print(f"  sepsis diagnosis rows:  {len(matches):,}")
    print(f"  unique admissions:      {matches['hadm_id'].nunique():,}")
    return matches


def describe_matches(matches, data_path):
    """
    Sanity-check matched codes against hosp/d_icd_diagnoses.csv.gz so we can
    confirm the ICD prefixes really resolve to sepsis / severe sepsis / SIRS.
    """
    d_path = os.path.join(data_path, "hosp", "d_icd_diagnoses.csv.gz")
    if not os.path.isfile(d_path):
        print(f"  [WARNING] lookup table not found, skipping descriptions: {d_path}")
        return

    lookup = pd.read_csv(
        d_path,
        compression="gzip",
        dtype={"icd_code": str, "icd_version": str, "long_title": str},
        usecols=["icd_code", "icd_version", "long_title"],
    )
    lookup["icd_code"] = normalize_code(lookup["icd_code"])
    lookup["icd_version"] = lookup["icd_version"].astype(str).str.strip()

    matched_codes = matches[["icd_code", "icd_version"]].drop_duplicates()
    joined = matched_codes.merge(lookup, on=["icd_code", "icd_version"], how="left")

    missing_titles = joined["long_title"].isna().sum()
    if missing_titles:
        print(f"  [WARNING] {missing_titles} matched code(s) had no lookup description")

    top_titles = (
        joined["long_title"]
        .fillna("(no description)")
        .value_counts()
        .head(10)
    )
    print("\n  Top matched sepsis code descriptions (distinct codes):")
    for title, count in top_titles.items():
        print(f"    {count:>3}x  {title}")


def build_cohort(matches, data_path):
    """
    Join sepsis admissions to icu/icustays.csv.gz to obtain ICU episodes.
    One admission can have multiple ICU stays, so all stays are kept.
    """
    stays_path = os.path.join(data_path, "icu", "icustays.csv.gz")
    if not os.path.isfile(stays_path):
        sys.exit(f"ERROR: missing required file: {stays_path}")

    stays = pd.read_csv(
        stays_path,
        compression="gzip",
        usecols=["subject_id", "hadm_id", "stay_id"],
    )
    for col in ("subject_id", "hadm_id", "stay_id"):
        stays[col] = pd.to_numeric(stays[col], errors="coerce")
    stays = stays.dropna(subset=["subject_id", "hadm_id", "stay_id"]).astype("int64")

    sepsis_hadm_ids = matches["hadm_id"].drop_duplicates()

    cohort = stays[stays["hadm_id"].isin(sepsis_hadm_ids)].copy()
    cohort = cohort.drop_duplicates(subset=["stay_id"]).reset_index(drop=True)
    cohort = cohort[["subject_id", "hadm_id", "stay_id"]]

    print(f"\n  ICU stays total:        {len(stays):,}")
    print(f"  sepsis admissions with ICU stay: "
          f"{cohort['hadm_id'].nunique():,} / {sepsis_hadm_ids.nunique():,}")
    return cohort


def main():
    data_path = require_data_path()

    print("CuraSense — Phase 2: Sepsis Cohort Extraction")
    print(f"Data path: {data_path}")
    print(f"ICD-10 prefixes: {ICD10_PREFIXES}")
    print(f"ICD-9 prefixes:  {ICD9_PREFIXES}")
    print("\nNOTE: this is a pragmatic ICD-code proxy for sepsis, NOT full")
    print("Sepsis-3 criteria (suspected infection + SOFA increase).\n")

    print("1. Scanning hosp/diagnoses_icd.csv.gz ...")
    matches = select_sepsis_admissions(data_path)

    print("\n2. Sanity-checking matched codes against hosp/d_icd_diagnoses.csv.gz ...")
    describe_matches(matches, data_path)

    print("\n3. Joining matched admissions to icu/icustays.csv.gz ...")
    cohort = build_cohort(matches, data_path)

    if cohort.empty:
        sys.exit("ERROR: cohort is empty after the ICU-stay join.")

    os.makedirs(ARTIFACTS_DIR, exist_ok=True)
    cohort.to_parquet(COHORT_PATH, index=False)

    print("\n" + "=" * 70)
    print("COHORT SUMMARY")
    print("=" * 70)
    print(f"  Patients (subject_id): {cohort['subject_id'].nunique():,}")
    print(f"  Admissions (hadm_id):  {cohort['hadm_id'].nunique():,}")
    print(f"  ICU stays (stay_id):   {cohort['stay_id'].nunique():,}")
    print(f"  Saved to:              {COHORT_PATH}")
    print("\nSanity note: full MIMIC-IV sepsis cohorts are typically in the")
    print("tens of thousands of ICU stays. A wildly different count is worth")
    print("double-checking before continuing to Phase 3.")


if __name__ == "__main__":
    main()

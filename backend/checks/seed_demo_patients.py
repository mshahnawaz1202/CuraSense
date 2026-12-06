#!/usr/bin/env python
"""Seed named demo patients for ONE clinician account (optional, manual).

The script is not run automatically: a fresh account always starts with an empty
dashboard, and every patient belongs to the account that created it. This helper
is for intentionally populating a demo account.

The clinical values are illustrative demo data, not records of real people.
Each patient gets three hourly states, and the newest state is scored by the
same frozen policy artifact the API uses. Running the script again is safe:
states are matched by (patient_id, timestamp) and an existing recommendation is
left untouched.

Example:
    backend\\venv\\Scripts\\python.exe backend\\checks\\seed_demo_patients.py --email shahnawaz@clinician.com
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import numpy as np  # noqa: E402

from app import model_service, repository  # noqa: E402
from app.db import get_connection, load_env  # noqa: E402

BASE_TIME = datetime(2026, 11, 14, 8, 0, tzinfo=timezone.utc)

# (patient_id, name, bed, age, sex, weight_kg, sepsis_day, hours_post_triage,
#  [(MAP, HR, lactate, urine, creatinine), ...] oldest to newest)
DEMO_PATIENTS = [
    (
        900001,
        "Ali Hassan",
        "ICU-01",
        64,
        "Male",
        78,
        2,
        6,
        [
            (66.0, 118.0, 4.2, 14.0, 1.70),
            (67.0, 115.0, 4.0, 16.0, 1.65),
            (68.0, 112.0, 3.8, 18.0, 1.60),
        ],
    ),
    (
        900002,
        "Haider Abbas",
        "ICU-02",
        72,
        "Male",
        85,
        3,
        6,
        [
            (56.0, 128.0, 5.5, 8.0, 2.40),
            (57.0, 126.0, 5.3, 9.0, 2.35),
            (58.0, 124.0, 5.1, 10.0, 2.30),
        ],
    ),
    (
        900003,
        "Muhammad Ahmad",
        "ICU-03",
        55,
        "Male",
        90,
        1,
        6,
        [
            (72.0, 102.0, 2.8, 31.0, 1.20),
            (73.0, 100.0, 2.6, 33.0, 1.15),
            (74.0, 98.0, 2.4, 35.0, 1.10),
        ],
    ),
    (
        900004,
        "Jahanzaib Ahmad",
        "ICU-04",
        39,
        "Male",
        70,
        2,
        6,
        [
            (61.0, 122.0, 4.6, 12.0, 2.00),
            (62.0, 120.0, 4.4, 13.0, 1.95),
            (63.0, 118.0, 4.2, 15.0, 1.90),
        ],
    ),
    (
        900005,
        "Hamza Ismail",
        "ICU-05",
        46,
        "Male",
        82,
        1,
        6,
        [
            (70.0, 106.0, 3.1, 28.0, 1.30),
            (69.0, 108.0, 3.0, 26.0, 1.35),
            (68.0, 110.0, 2.9, 24.0, 1.40),
        ],
    ),
    (
        900006,
        "Zaid Hassan",
        "ICU-06",
        58,
        "Male",
        76,
        2,
        6,
        [
            (64.0, 116.0, 4.0, 18.0, 1.80),
            (63.0, 118.0, 4.1, 17.0, 1.85),
            (62.0, 120.0, 4.2, 16.0, 1.90),
        ],
    ),
    (
        900007,
        "Ayesha Siddiqui",
        "ICU-07",
        58,
        "Female",
        68,
        2,
        6,
        [
            (63.0, 114.0, 4.4, 17.0, 1.95),
            (62.0, 112.0, 4.2, 19.0, 1.90),
            (63.0, 110.0, 4.0, 21.0, 1.85),
        ],
    ),
    (
        900008,
        "Fatima Noor",
        "ICU-08",
        34,
        "Female",
        60,
        1,
        6,
        [
            (71.0, 104.0, 2.9, 30.0, 1.10),
            (72.0, 102.0, 2.7, 32.0, 1.05),
            (73.0, 100.0, 2.5, 34.0, 1.00),
        ],
    ),
    (
        900009,
        "Bilal Khan",
        "ICU-09",
        49,
        "Male",
        88,
        3,
        6,
        [
            (55.0, 130.0, 5.8, 6.0, 2.50),
            (56.0, 128.0, 5.6, 7.0, 2.45),
            (57.0, 126.0, 5.4, 8.0, 2.40),
        ],
    ),
    (
        900010,
        "Sana Malik",
        "ICU-10",
        41,
        "Female",
        72,
        2,
        6,
        [
            (65.0, 112.0, 4.1, 18.0, 1.75),
            (64.0, 114.0, 4.3, 16.0, 1.80),
            (63.0, 116.0, 4.4, 15.0, 1.85),
        ],
    ),
    (
        900011,
        "Usman Tariq",
        "ICU-11",
        67,
        "Male",
        80,
        4,
        6,
        [
            (58.0, 124.0, 5.2, 9.0, 2.30),
            (59.0, 122.0, 5.0, 10.0, 2.25),
            (60.0, 120.0, 4.8, 12.0, 2.20),
        ],
    ),
    (
        900012,
        "Hira Shah",
        "ICU-12",
        29,
        "Female",
        55,
        1,
        6,
        [
            (74.0, 96.0, 2.4, 36.0, 0.95),
            (75.0, 94.0, 2.2, 38.0, 0.90),
            (76.0, 92.0, 2.0, 40.0, 0.85),
        ],
    ),
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="validate the data and model without writing to PostgreSQL",
    )
    parser.add_argument(
        "--email",
        default="shahnawaz@clinician.com",
        help="clinician account that will own the demo patients",
    )
    return parser.parse_args()


def find_state_id(cur, patient_id: int, timestamp: datetime) -> int | None:
    cur.execute(
        """
        SELECT state_id
        FROM patient_state_record
        WHERE patient_id = %s AND "timestamp" = %s
        """,
        (patient_id, timestamp),
    )
    row = cur.fetchone()
    return None if row is None else int(row[0])


def build_window(cur, patient_id: int, timestamp: datetime) -> np.ndarray:
    window_hours = model_service.get_bundle().window_hours
    rows = repository.fetch_window(cur, patient_id, timestamp, window_hours)
    states = np.asarray(rows, dtype=np.float32)
    if states.shape[0] < window_hours:
        states = np.concatenate(
            [np.repeat(states[:1], window_hours - states.shape[0], axis=0), states],
            axis=0,
        )
    return states


def seed_patient(cur, clinician_id: int, spec, dry_run: bool) -> str:
    (
        patient_id,
        full_name,
        bed_number,
        age,
        sex,
        weight_kg,
        sepsis_day,
        hours_post_triage,
        series,
    ) = spec

    if not dry_run:
        repository.get_or_create_patient(cur, clinician_id, patient_id, full_name)

    latest_state_id = None
    latest_timestamp = None

    for hour, (map_value, heart_rate, lactate, urine, creatinine) in enumerate(series):
        timestamp = BASE_TIME + timedelta(hours=hour)
        state_id = None if dry_run else find_state_id(cur, patient_id, timestamp)
        if state_id is None and not dry_run:
            state_id = repository.insert_state(
                cur,
                patient_id,
                {
                    "timestamp": timestamp,
                    "map_value": map_value,
                    "heart_rate": heart_rate,
                    "lactate": lactate,
                    "urine_output": urine,
                    "creatinine": creatinine,
                    "additional_features": {
                        "full_name": full_name,
                        "bed_number": bed_number,
                        "age": age,
                        "sex": sex,
                        "weight_kg": weight_kg,
                        "sepsis_day": sepsis_day,
                        "hours_post_triage": hours_post_triage + hour,
                    },
                },
            )
        latest_state_id = state_id
        latest_timestamp = timestamp

    if dry_run:
        return f"{full_name}: would seed {len(series)} states"

    if repository.fetch_recommendation(cur, latest_state_id) is None:
        window = build_window(cur, patient_id, latest_timestamp)
        action_id, action_values, version = model_service.recommend(window)
        repository.insert_recommendation(cur, latest_state_id, action_id, action_values)
        return (
            f"{full_name}: {len(series)} states, A{action_id} "
            f"(IV {action_id // 5}, vaso {action_id % 5}) from {version}"
        )

    return f"{full_name}: already seeded, recommendation kept"


def main() -> int:
    args = parse_args()
    load_env()

    failures = 0
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT clinician_id FROM clinicians WHERE lower(email) = lower(%s)",
                (args.email,),
            )
            row = cur.fetchone()
            if row is None:
                raise SystemExit(
                    f"ERROR: no clinician with email {args.email!r}. "
                    "Create the account first (backend/checks/seed_clinician.py)."
                )
            clinician_id = int(row[0])

            for spec in DEMO_PATIENTS:
                try:
                    print(seed_patient(cur, clinician_id, spec, args.dry_run))
                except Exception as exc:  # keep going so one bad row is visible
                    failures += 1
                    print(f"{spec[1]}: FAILED — {exc}", file=sys.stderr)

    if args.dry_run:
        print("\nDry run complete; no rows were written.")
    elif failures == 0:
        print("\nDemo patients are ready in the dashboard.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python
"""Publish the offline evaluation artefact into the ``model_evaluation_run`` table.

The evaluation is built offline by
``ML/evaluation/build_analysis_artifacts.py`` and written to
``ML/artifacts/analysis/<version>/evaluation_v1.json``. This script upserts that
document so ``GET /evaluations`` returns the same numbers that are committed to
the repository.

Usage (from the repository root):
    backend\\venv\\Scripts\\python.exe ML\\evaluation\\publish_evaluation.py
    backend\\venv\\Scripts\\python.exe ML\\evaluation\\publish_evaluation.py --dry-run
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
for path in (str(BACKEND_DIR), str(ROOT)):
    if path not in sys.path:
        sys.path.insert(0, path)

from app import analysis_repository  # noqa: E402
from app.db import get_connection  # noqa: E402
from app.model_service import artifact_version  # noqa: E402

DEFAULT_ARTIFACT = ROOT / "ML" / "artifacts" / "analysis" / "v0.1.0" / "evaluation_v1.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", type=Path, default=DEFAULT_ARTIFACT)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    document = json.loads(args.artifact.read_text(encoding="utf-8"))
    model_version = document["model_version"]
    if model_version != artifact_version():
        print(
            f"WARNING: artefact is for model {model_version}, "
            f"the loaded model is {artifact_version()}"
        )

    print(
        f"{document['model_version']} | split={document['split_id']} | "
        f"evaluator={document['evaluator_version']} | status={document['status']}"
    )
    print(
        "  WIS value={wis[value]} ess_fraction={wis[ess_fraction]} "
        "agreement={det} ood={ood}".format(
            wis=document["metrics"]["wis"],
            det=document["metrics"]["deterministic_match"]["agreement_rate"],
            ood=document["metrics"]["shift"]["ood_fraction"],
        )
    )

    if args.dry_run:
        print("Dry run: nothing written.")
        return 0

    with get_connection() as conn:
        with conn.cursor() as cur:
            evaluation_id = analysis_repository.upsert_evaluation(
                cur,
                model_version=model_version,
                split_id=document["split_id"],
                evaluator_version=document["evaluator_version"],
                status=document["status"],
                config=document.get("config") or {},
                metrics=document.get("metrics") or {},
                limitations=document.get("limitations"),
            )
    print(f"Stored evaluation_id={evaluation_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

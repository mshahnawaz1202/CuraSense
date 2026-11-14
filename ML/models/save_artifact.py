"""
CuraSense — Phase 6: Model Storage & Versioning
===============================================

Saves the trained temporal encoder and the DRL policy together under a version
identifier in Model Storage:

    <MODEL_STORAGE_PATH or ML/artifacts/models>/<version>/

Hard rules (NFR-14):
  - An existing version folder is NEVER overwritten, modified, or reused.
    Saving under a taken version fails loudly and leaves the folder untouched.
  - Files are written to a hidden staging folder first and renamed into place,
    so a failed save cannot leave a partial version behind.
  - `load_model(version)` verifies file hashes from `manifest.json` and fails
    with an explicit error on corruption or a missing artifact.

The versioned folder is self-contained for runtime use:
    encoder.pt  encoder_config.json  policy.pt  policy_config.json
    reward.json  preprocessing_stats.json  manifest.json

The 300 MB embedding cache used during DRL training is deliberately NOT copied:
it is derived training data, not a model artifact.

CLI:
    python ML\\models\\save_artifact.py --version v0.1.0 --notes "baseline"
    python ML\\models\\save_artifact.py                 # timestamp version
    python ML\\models\\save_artifact.py --list          # list saved versions

Loader (used by the backend later):
    from save_artifact import load_model
    bundle = load_model("v0.1.0")
    bundle.predict_action(window_states)   # (window_hours, n_features) -> action
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass, field

import numpy as np
import torch

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ML_DIR = os.path.normpath(os.path.join(SCRIPT_DIR, ".."))
DEFAULT_STORAGE_ROOT = os.path.join(ML_DIR, "artifacts", "models")
DEFAULT_TEMPORAL_DIR = os.path.join(ML_DIR, "artifacts", "temporal_model")
DEFAULT_DRL_DIR = os.path.join(ML_DIR, "artifacts", "drl_policy")

# Files copied into every version folder.
TEMPORAL_FILES = ("encoder.pt", "encoder_config.json")
DRL_FILES = ("policy.pt", "policy_config.json", "reward.json", "preprocessing_stats.json")

_VERSION_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def default_storage_root() -> str:
    """MODEL_STORAGE_PATH wins when set (documented in docs/9. SETUP.md)."""
    return os.environ.get("MODEL_STORAGE_PATH") or DEFAULT_STORAGE_ROOT


def validate_version(version: str) -> str:
    if not version:
        raise SystemExit("ERROR: version must not be empty.")
    if version == "latest":
        raise SystemExit("ERROR: 'latest' is reserved for the loader; use an explicit version.")
    if not _VERSION_PATTERN.match(version):
        raise SystemExit(
            f"ERROR: invalid version {version!r}. Use letters, digits, '.', '_' or '-' "
            "(must start with a letter or digit, max 64 chars)."
        )
    return version


def timestamp_version() -> str:
    return "v" + time.strftime("%Y%m%d-%H%M%S", time.gmtime())


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_json(path: str):
    if not os.path.isfile(path):
        return None
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def git_provenance() -> dict:
    """Best-effort commit info; never fails the save."""
    info = {"commit": None, "dirty": None}
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=ML_DIR, capture_output=True, text=True, timeout=10
        )
        if commit.returncode == 0:
            info["commit"] = commit.stdout.strip()
            status = subprocess.run(
                ["git", "status", "--porcelain"], cwd=ML_DIR, capture_output=True, text=True, timeout=10
            )
            if status.returncode == 0:
                info["dirty"] = bool(status.stdout.strip())
    except Exception:  # pragma: no cover - git is optional
        pass
    return info


def copy_into(src: str, dst: str) -> dict:
    if not os.path.isfile(src):
        raise SystemExit(f"ERROR: required artifact not found: {src}")
    shutil.copy2(src, dst)
    return {
        "source": os.path.abspath(src),
        "bytes": os.path.getsize(dst),
        "sha256": sha256_file(dst),
    }


def _compatibility_report(encoder_payload: dict, policy_payload: dict) -> dict:
    """Validate cross-artifact agreement and return the runtime contract."""
    encoder_config = encoder_payload["config"]
    policy_config = policy_payload["config"]
    encoder_ref = policy_payload.get("encoder", {})
    action_space = policy_payload.get("action_space", {})

    problems = []
    if str(encoder_config.get("model_type", "")).upper() != "LSTM":
        problems.append(f"encoder model_type is {encoder_config.get('model_type')!r}, expected LSTM")
    if int(policy_config.get("embedding_size", -1)) != int(encoder_config.get("hidden_size", -2)):
        problems.append("policy embedding size does not match encoder hidden size")
    if int(encoder_ref.get("window_hours", -1)) != int(encoder_config.get("window_hours", -2)):
        problems.append("policy was trained against a different encoder window length")
    if encoder_ref.get("feature_columns") != encoder_payload.get("feature_columns"):
        problems.append("policy and encoder disagree on feature order")
    if int(policy_config.get("n_actions", -1)) != int(action_space.get("n_actions", -2)):
        problems.append("policy action count does not match the action space")
    if int(policy_config.get("action_grid", 0)) ** 2 != int(action_space.get("n_actions", -1)):
        problems.append("action grid does not match the action space")

    if problems:
        raise SystemExit(
            "ERROR: artifacts are not compatible; refusing to save a version:\n  - "
            + "\n  - ".join(problems)
        )

    return {
        "feature_columns": encoder_payload.get("feature_columns", []),
        "window_hours": int(encoder_config["window_hours"]),
        "embedding_size": int(encoder_config["hidden_size"]),
        "n_actions": int(policy_config["n_actions"]),
        "action_grid": int(policy_config["action_grid"]),
        "gamma": float(policy_config["gamma"]),
        "cql_alpha": float(policy_config["cql_alpha"]),
    }


# ---------------------------------------------------------------------------
# Save
# ---------------------------------------------------------------------------
def save_artifact(
    version: str | None = None,
    storage_root: str | None = None,
    temporal_dir: str = DEFAULT_TEMPORAL_DIR,
    drl_dir: str = DEFAULT_DRL_DIR,
    notes: str | None = None,
) -> str:
    """Save both models under `version`. Returns the created folder."""
    version = validate_version(version or timestamp_version())
    root = os.path.abspath(storage_root or default_storage_root())
    final_dir = os.path.join(root, version)

    if os.path.exists(final_dir):
        raise SystemExit(
            f"ERROR: version already exists and will NOT be overwritten:\n  {final_dir}\n"
            "Choose a new version (or omit --version for a timestamp)."
        )

    encoder_path = os.path.join(temporal_dir, "encoder.pt")
    policy_path = os.path.join(drl_dir, "policy.pt")
    encoder_payload = torch.load(encoder_path, map_location="cpu", weights_only=False)
    policy_payload = torch.load(policy_path, map_location="cpu", weights_only=False)
    compatibility = _compatibility_report(encoder_payload, policy_payload)

    os.makedirs(root, exist_ok=True)
    staging_dir = os.path.join(root, f".staging-{version}-{os.getpid()}-{uuid.uuid4().hex[:8]}")

    try:
        os.makedirs(staging_dir, exist_ok=False)

        files = {}
        for name in TEMPORAL_FILES:
            files[name] = copy_into(os.path.join(temporal_dir, name), os.path.join(staging_dir, name))
        for name in DRL_FILES:
            files[name] = copy_into(os.path.join(drl_dir, name), os.path.join(staging_dir, name))

        temporal_metrics = read_json(os.path.join(temporal_dir, "metrics.json"))
        temporal_training = read_json(os.path.join(temporal_dir, "training_config.json"))
        drl_metrics = read_json(os.path.join(drl_dir, "metrics.json"))
        drl_training = read_json(os.path.join(drl_dir, "training_config.json"))

        trajectories_path = os.path.join(ML_DIR, "artifacts", "trajectories.parquet")
        action_space_path = os.path.join(ML_DIR, "artifacts", "action_space.json")
        data_info = {
            "trajectories": {
                "path": os.path.abspath(trajectories_path),
                "sha256": sha256_file(trajectories_path) if os.path.isfile(trajectories_path) else None,
            },
            "action_space": {
                "path": os.path.abspath(action_space_path),
                "sha256": sha256_file(action_space_path) if os.path.isfile(action_space_path) else None,
            },
            "excluded": {
                "state_embeddings.f16.npy": (
                    "derived DRL training cache (trailing-window embeddings); "
                    "regenerated from encoder.pt + trajectories on demand"
                )
            },
        }

        manifest = {
            "artifact_schema": 1,
            "version": version,
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "notes": notes or "",
            "compatibility": compatibility,
            "files": files,
            "temporal_model": {
                "config": encoder_payload["config"],
                "extra": encoder_payload.get("extra", {}),
                "training": {
                    key: temporal_training.get(key)
                    for key in ("seed", "epochs", "batch_size", "learning_rate", "window",
                                "hidden_size", "max_train_windows", "num_threads", "device")
                } if temporal_training else None,
                "metrics": temporal_metrics,
            },
            "drl_policy": {
                "config": policy_payload["config"],
                "extra": policy_payload.get("extra", {}),
                "training": {
                    key: drl_training.get(key)
                    for key in ("seed", "epochs", "batch_size", "learning_rate", "gamma",
                                "cql_alpha", "hidden_size", "target_update",
                                "max_train_transitions", "num_threads", "device")
                } if drl_training else None,
                "metrics": drl_metrics,
            },
            "reward": policy_payload.get("reward", {}),
            "data": data_info,
            "environment": {
                "python": sys.version.split()[0],
                "torch": torch.__version__,
                "numpy": np.__version__,
                "platform": platform.platform(),
            },
            "git": git_provenance(),
        }

        manifest_path = os.path.join(staging_dir, "manifest.json")
        with open(manifest_path, "w", encoding="utf-8") as handle:
            json.dump(manifest, handle, indent=2)
        files["manifest.json"] = {
            "source": "generated",
            "bytes": os.path.getsize(manifest_path),
            "sha256": None,  # hash of the manifest itself is meaningless
        }

        # Move into place atomically. os.rename fails if the target exists, which
        # is the final non-overwrite guard behind the pre-check above.
        os.rename(staging_dir, final_dir)
    except BaseException:
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise

    return final_dir


# ---------------------------------------------------------------------------
# Load
# ---------------------------------------------------------------------------
@dataclass
class ModelBundle:
    """Both models plus the runtime contract, loaded from one version."""

    version: str
    storage_root: str
    manifest: dict
    encoder: torch.nn.Module
    policy: torch.nn.Module
    encoder_payload: dict = field(repr=False)
    policy_payload: dict = field(repr=False)

    # ---- contract accessors ------------------------------------------------
    @property
    def feature_columns(self) -> list[str]:
        return list(self.manifest["compatibility"]["feature_columns"])

    @property
    def window_hours(self) -> int:
        return int(self.manifest["compatibility"]["window_hours"])

    @property
    def embedding_size(self) -> int:
        return int(self.manifest["compatibility"]["embedding_size"])

    @property
    def n_actions(self) -> int:
        return int(self.manifest["compatibility"]["n_actions"])

    @property
    def action_grid(self) -> int:
        return int(self.manifest["compatibility"]["action_grid"])

    @property
    def feature_stats(self) -> dict:
        return self.encoder_payload["feature_stats"]["stats"]

    @property
    def action_space(self) -> dict:
        return self.policy_payload.get("action_space", {})

    @property
    def reward(self) -> dict:
        return self.policy_payload.get("reward", {})

    # ---- inference --------------------------------------------------------
    @torch.no_grad()
    def embed(self, window_states, normalize: bool = False) -> np.ndarray:
        """
        Embed one window (window_hours, n_features) or a batch
        (n, window_hours, n_features).

        Inputs are assumed to be normalized with this bundle's training
        statistics.  Set normalize=True to z-score raw clinical values instead.
        Returns float32 (n_features_embedding,) or (n, embedding_size).
        """
        states = np.asarray(window_states, dtype=np.float32)
        single = states.ndim == 2
        batched = states[None, :, :] if single else states
        if batched.ndim != 3:
            raise ValueError(f"expected 2-D or 3-D window input, got {batched.shape}")
        if batched.shape[1] != self.window_hours:
            raise ValueError(
                f"expected {self.window_hours} hourly rows, got {batched.shape[1]}"
            )
        if batched.shape[2] != len(self.feature_columns):
            raise ValueError(
                f"expected {len(self.feature_columns)} features, got {batched.shape[2]}"
            )
        if normalize:
            means = np.array(
                [self.feature_stats[c]["mean"] for c in self.feature_columns], dtype=np.float32
            )
            stds = np.array(
                [self.feature_stats[c]["std"] or 1.0 for c in self.feature_columns],
                dtype=np.float32,
            )
            batched = (batched - means) / stds

        self.encoder.eval()
        embeddings = self.encoder(torch.from_numpy(np.ascontiguousarray(batched))).numpy()
        return embeddings[0] if single else embeddings

    def recommend(self, embedding: np.ndarray, top_k: int = 3) -> dict:
        """Deterministic arg-max recommendation for one embedding."""
        from drl_policy import recommend_action

        return recommend_action(self.policy, embedding, grid=self.action_grid, top_k=top_k)

    def predict_action(self, window_states, normalize: bool = False, top_k: int = 3) -> dict:
        """Convenience path: window -> embedding -> deterministic action."""
        embedding = self.embed(window_states, normalize=normalize)
        result = dict(self.recommend(embedding, top_k=top_k))
        result["version"] = self.version
        return result


def resolve_version_dir(version: str, storage_root: str | None = None) -> str:
    root = os.path.abspath(storage_root or default_storage_root())
    if version == "latest":
        latest = latest_version(storage_root=root)
        if latest is None:
            raise FileNotFoundError(f"No model versions found under {root}")
        version = latest
    else:
        validate_version(version)

    version_dir = os.path.join(root, version)
    if not os.path.isdir(version_dir):
        available = list_versions(storage_root=root)
        raise FileNotFoundError(
            f"Model version {version!r} not found under {root}. "
            f"Available: {available or 'none'}"
        )
    return version_dir


def load_model(
    version: str,
    storage_root: str | None = None,
    verify_hashes: bool = True,
) -> ModelBundle:
    """
    Load a saved model version. Used by the backend at startup.

    Raises FileNotFoundError when the version folder/manifest is missing and
    RuntimeError on hash mismatch, so runtime failures are explicit rather than
    silent (docs/2. DESIGN.md).
    """
    version_dir = resolve_version_dir(version, storage_root)
    resolved_version = os.path.basename(version_dir)

    manifest_path = os.path.join(version_dir, "manifest.json")
    if not os.path.isfile(manifest_path):
        raise FileNotFoundError(f"manifest.json missing in {version_dir}")
    with open(manifest_path, "r", encoding="utf-8") as handle:
        manifest = json.load(handle)

    if verify_hashes:
        for name, info in manifest.get("files", {}).items():
            expected = info.get("sha256")
            if not expected:
                continue
            path = os.path.join(version_dir, name)
            if not os.path.isfile(path):
                raise RuntimeError(f"Version {resolved_version} is missing {name}")
            actual = sha256_file(path)
            if actual != expected:
                raise RuntimeError(
                    f"Hash mismatch for {name} in version {resolved_version}: "
                    f"expected {expected[:12]}..., got {actual[:12]}..."
                )

    # Import here so the module stays usable as a pure save script.
    if SCRIPT_DIR not in sys.path:
        sys.path.insert(0, SCRIPT_DIR)
    from temporal_model import load_encoder
    from drl_policy import load_policy

    encoder, encoder_payload = load_encoder(os.path.join(version_dir, "encoder.pt"))
    policy, policy_payload = load_policy(os.path.join(version_dir, "policy.pt"))

    compatibility = manifest.get("compatibility", {})
    if encoder_payload.get("feature_columns") != compatibility.get("feature_columns"):
        raise RuntimeError(
            f"Version {resolved_version}: encoder feature order does not match the manifest"
        )
    if int(encoder_payload["config"]["hidden_size"]) != int(compatibility.get("embedding_size", -1)):
        raise RuntimeError(
            f"Version {resolved_version}: encoder embedding size does not match the manifest"
        )

    return ModelBundle(
        version=resolved_version,
        storage_root=os.path.dirname(version_dir),
        manifest=manifest,
        encoder=encoder,
        policy=policy,
        encoder_payload=encoder_payload,
        policy_payload=policy_payload,
    )


def list_versions(storage_root: str | None = None) -> list[str]:
    root = os.path.abspath(storage_root or default_storage_root())
    if not os.path.isdir(root):
        return []
    versions = []
    for name in os.listdir(root):
        path = os.path.join(root, name)
        if name.startswith(".") or not os.path.isdir(path):
            continue
        if os.path.isfile(os.path.join(path, "manifest.json")):
            versions.append(name)
    return sorted(versions)


def latest_version(storage_root: str | None = None) -> str | None:
    versions = list_versions(storage_root)
    if not versions:
        return None
    root = os.path.abspath(storage_root or default_storage_root())

    def created(name: str) -> str:
        manifest = read_json(os.path.join(root, name, "manifest.json")) or {}
        return str(manifest.get("created_at", ""))

    return max(versions, key=lambda name: (created(name), name))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Save/load versioned CuraSense model artifacts.")
    parser.add_argument("--version", default=None, help="Version id (default: UTC timestamp)")
    parser.add_argument("--storage-root", default=None,
                        help="Model Storage root (default: MODEL_STORAGE_PATH or ML/artifacts/models)")
    parser.add_argument("--temporal-dir", default=DEFAULT_TEMPORAL_DIR)
    parser.add_argument("--drl-dir", default=DEFAULT_DRL_DIR)
    parser.add_argument("--notes", default=None)
    parser.add_argument("--list", action="store_true", help="List saved versions and exit")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    root = os.path.abspath(args.storage_root or default_storage_root())

    if args.list:
        versions = list_versions(storage_root=root)
        print(f"Model Storage: {root}")
        if not versions:
            print("  (no versions saved)")
            return
        for name in versions:
            manifest = read_json(os.path.join(root, name, "manifest.json")) or {}
            metrics = (manifest.get("drl_policy", {}) or {}).get("metrics", {}) or {}
            test = metrics.get("test", {}) or {}
            print(f"  {name}  created {manifest.get('created_at', '?')}  "
                  f"test_td_mse={test.get('td_mse', 'n/a')}  "
                  f"notes={manifest.get('notes', '')!r}")
        return

    created = save_artifact(
        version=args.version,
        storage_root=root,
        temporal_dir=args.temporal_dir,
        drl_dir=args.drl_dir,
        notes=args.notes,
    )
    print(f"Saved model version -> {created}")

    bundle = load_model(os.path.basename(created), storage_root=root)
    print(f"Reload check: encoder {bundle.encoder_payload['config']['model_type']}, "
          f"embedding {bundle.embedding_size}, actions {bundle.n_actions}, "
          f"window {bundle.window_hours}h")


if __name__ == "__main__":
    main()

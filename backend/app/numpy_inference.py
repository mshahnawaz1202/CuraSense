"""Pure-NumPy inference for a saved CuraSense model version.

This is the deployment fallback used when PyTorch is not installed (for
example on Vercel Functions, where the torch wheel is too large).  It loads the
same weights exported by ``ML/models/export_numpy.py`` and reproduces the two
networks exactly:

* ``TemporalEncoder``: one-layer LSTM (5 -> 64) followed by LayerNorm.
* ``DuelingQNetwork``: 64 -> 256 -> 256 -> (value, advantage).

Only NumPy is required.  The public surface mirrors ``save_artifact.ModelBundle``
so ``app.model_service`` can use either loader unchanged.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass

import numpy as np

_VERSION_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_LAYER_NORM_EPS = 1e-5

_GATE_I = 0
_GATE_F = 1
_GATE_G = 2
_GATE_O = 3


def sha256_file(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _read_json(path: str):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _latest_version(root: str) -> str:
    candidates: list[tuple[str, str]] = []
    if not os.path.isdir(root):
        raise FileNotFoundError(f"Model Storage root not found: {root}")
    for name in os.listdir(root):
        path = os.path.join(root, name)
        manifest = os.path.join(path, "manifest.json")
        if name.startswith(".") or not os.path.isdir(path) or not os.path.isfile(manifest):
            continue
        try:
            data = _read_json(manifest)
        except (OSError, ValueError):
            continue
        candidates.append((str(data.get("created_at", "")), name))
    if not candidates:
        raise FileNotFoundError(f"No model versions found under {root}")
    return max(candidates)[1]


def _resolve_version_dir(version: str, storage_root: str) -> str:
    root = os.path.abspath(storage_root)
    if version == "latest":
        version = _latest_version(root)
    elif not _VERSION_PATTERN.match(version):
        raise ValueError(f"Invalid model version: {version!r}")
    version_dir = os.path.join(root, version)
    if not os.path.isdir(version_dir):
        available = sorted(
            name for name in os.listdir(root)
            if os.path.isfile(os.path.join(root, name, "manifest.json"))
        ) if os.path.isdir(root) else []
        raise FileNotFoundError(
            f"Model version {version!r} not found under {root}. "
            f"Available: {available or 'none'}"
        )
    return version_dir


def _layer_norm(x: np.ndarray, weight: np.ndarray, bias: np.ndarray) -> np.ndarray:
    mean = x.mean(axis=-1, keepdims=True, dtype=np.float32)
    variance = ((x - mean) ** 2).mean(axis=-1, keepdims=True, dtype=np.float32)
    return (x - mean) / np.sqrt(variance + np.float32(_LAYER_NORM_EPS)) * weight + bias


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return np.float32(1.0) / (np.float32(1.0) + np.exp(-x))


@dataclass
class NumpyModelBundle:
    """NumPy twin of ``save_artifact.ModelBundle`` (inference subset)."""

    version: str
    storage_root: str
    manifest: dict
    encoder_config: dict
    policy_config: dict
    feature_stats: dict
    weights: dict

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
    def action_space(self) -> dict:
        return self.policy_config.get("action_space", {})

    # ---- networks ----------------------------------------------------------
    def _lstm(self, window: np.ndarray) -> np.ndarray:
        """window: (batch, hours, features) float32 -> (batch, hidden)."""
        w_ih = self.weights["lstm_weight_ih_l0"]
        w_hh = self.weights["lstm_weight_hh_l0"]
        b_ih = self.weights["lstm_bias_ih_l0"]
        b_hh = self.weights["lstm_bias_hh_l0"]

        batch, hours, _ = window.shape
        hidden = w_hh.shape[1]
        h = np.zeros((batch, hidden), dtype=np.float32)
        c = np.zeros((batch, hidden), dtype=np.float32)

        for t in range(hours):
            gates = window[:, t, :] @ w_ih.T + b_ih + h @ w_hh.T + b_hh
            i = _sigmoid(gates[:, _GATE_I * hidden:(_GATE_I + 1) * hidden])
            f = _sigmoid(gates[:, _GATE_F * hidden:(_GATE_F + 1) * hidden])
            g = np.tanh(gates[:, _GATE_G * hidden:(_GATE_G + 1) * hidden])
            o = _sigmoid(gates[:, _GATE_O * hidden:(_GATE_O + 1) * hidden])
            c = f * c + i * g
            h = o * np.tanh(c)

        return _layer_norm(h, self.weights["encoder_norm_weight"], self.weights["encoder_norm_bias"])

    def _q_network(self, embedding: np.ndarray) -> np.ndarray:
        w = self.weights
        x = embedding @ w["policy_trunk_0_weight"].T + w["policy_trunk_0_bias"]
        x = _layer_norm(x, w["policy_trunk_1_weight"], w["policy_trunk_1_bias"])
        x = np.maximum(x, np.float32(0.0))
        x = x @ w["policy_trunk_3_weight"].T + w["policy_trunk_3_bias"]
        x = _layer_norm(x, w["policy_trunk_4_weight"], w["policy_trunk_4_bias"])
        x = np.maximum(x, np.float32(0.0))

        value = x @ w["policy_value_head_weight"].T + w["policy_value_head_bias"]
        advantage = x @ w["policy_advantage_head_weight"].T + w["policy_advantage_head_bias"]
        return value + advantage - advantage.mean(axis=1, keepdims=True)

    # ---- inference ---------------------------------------------------------
    def embed(self, window_states, normalize: bool = False) -> np.ndarray:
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

        embeddings = self._lstm(np.ascontiguousarray(batched))
        return embeddings[0] if single else embeddings

    def predict_action(self, window_states, normalize: bool = False, top_k: int = 3) -> dict:
        embedding = self.embed(window_states, normalize=normalize)
        scores = self._q_network(np.asarray(embedding, dtype=np.float32)[None, :])[0]
        ranking = np.argsort(-scores)[:max(1, int(top_k))]

        best = int(ranking[0])
        grid = self.action_grid
        return {
            "recommended_action_id": best,
            "iv_fluid_level": best // grid,
            "vasopressor_level": best % grid,
            "q_value": float(scores[best]),
            "deterministic": True,
            "top_actions": [
                {
                    "action_id": int(a),
                    "iv_fluid_level": int(a) // grid,
                    "vasopressor_level": int(a) % grid,
                    "q_value": float(scores[a]),
                }
                for a in ranking
            ],
            "version": self.version,
        }


def load_model(version: str, storage_root: str, verify_hashes: bool = True) -> NumpyModelBundle:
    """Load a saved version without PyTorch."""
    version_dir = _resolve_version_dir(version, storage_root)

    manifest_path = os.path.join(version_dir, "manifest.json")
    if not os.path.isfile(manifest_path):
        raise FileNotFoundError(f"manifest.json missing in {version_dir}")
    manifest = _read_json(manifest_path)

    if verify_hashes:
        for name, info in manifest.get("files", {}).items():
            expected = info.get("sha256")
            if not expected:
                continue
            path = os.path.join(version_dir, name)
            if not os.path.isfile(path):
                raise RuntimeError(f"Version {version} is missing {name}")
            actual = sha256_file(path)
            if actual != expected:
                raise RuntimeError(
                    f"Hash mismatch for {name} in version {version}: "
                    f"expected {expected[:12]}..., got {actual[:12]}..."
                )

    encoder_config = _read_json(os.path.join(version_dir, "encoder_config.json"))
    policy_config = _read_json(os.path.join(version_dir, "policy_config.json"))

    weights_path = os.path.join(version_dir, "numpy_weights.npz")
    if not os.path.isfile(weights_path):
        raise FileNotFoundError(
            f"{weights_path} is missing. Run ML/models/export_numpy.py for this version."
        )
    with np.load(weights_path) as loaded:
        weights = {name: loaded[name].astype(np.float32) for name in loaded.files}

    compatibility = manifest.get("compatibility", {})
    feature_stats = encoder_config.get("feature_stats", {})
    feature_columns = feature_stats.get("feature_columns", [])
    if feature_columns != compatibility.get("feature_columns"):
        raise RuntimeError(f"Version {version}: encoder feature order does not match the manifest")
    if int(encoder_config["config"]["hidden_size"]) != int(compatibility.get("embedding_size", -1)):
        raise RuntimeError(f"Version {version}: encoder embedding size does not match the manifest")

    return NumpyModelBundle(
        version=os.path.basename(version_dir),
        storage_root=os.path.dirname(version_dir),
        manifest=manifest,
        encoder_config=encoder_config,
        policy_config=policy_config,
        feature_stats=feature_stats.get("stats", {}),
        weights=weights,
    )

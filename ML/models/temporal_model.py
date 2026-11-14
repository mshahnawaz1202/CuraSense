"""
CuraSense — Phase 4: Baseline Temporal Model
============================================

A small LSTM encoder that takes a window of recent hourly patient states and
produces a fixed-size temporal embedding.

Why LSTM:
  - Selected for this project (the guide allows either LSTM or GRU).
  - LSTM's separate cell state gives it more capacity to retain longer-range
    physiological history, which suits deteriorating sepsis trajectories.
  - The network is deliberately small (1 layer, 64 hidden units) because this
    machine is CPU-only with ~8 GB RAM; the goal is a working baseline
    embedding, not a tuned model.

Training objective (implemented in train_temporal.py):
  - Self-supervised next-hour state prediction.  Given states for hours
    [t-W+1 ... t], predict the normalized state at hour t+1.
  - This forces the encoder to represent recent physiological dynamics without
    needing outcome labels, and it matches how the embedding will be used by
    the offline DRL policy in Phase 5.

Input contract:
  - window: (batch, W, 5) float32, feature order from preprocessing.FEATURE_COLUMNS
  - output embedding: (batch, hidden_size) float32

This module is deliberately functional at the pipeline level; only the
PyTorch network itself is class-based, because nn.Module requires it.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass

import numpy as np
import torch
import torch.nn as nn

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DEFAULT_CONFIG = {
    "model_type": "LSTM",
    "input_size": 5,
    "hidden_size": 64,
    "num_layers": 1,
    "dropout": 0.1,
    "window_hours": 12,
    "output_size": 5,
}


@dataclass
class TemporalConfig:
    """Serializable model configuration."""

    model_type: str = "LSTM"
    input_size: int = 5
    hidden_size: int = 64
    num_layers: int = 1
    dropout: float = 0.1
    window_hours: int = 12
    output_size: int = 5

    @classmethod
    def from_dict(cls, payload: dict) -> "TemporalConfig":
        allowed = {field: payload[field] for field in cls.__dataclass_fields__ if field in payload}
        return cls(**allowed)


# ---------------------------------------------------------------------------
# Networks
# ---------------------------------------------------------------------------
class TemporalEncoder(nn.Module):
    """
    LSTM temporal encoder.

    Returns the final hidden state (after LayerNorm) as a fixed-size embedding.
    The embedding is the only thing the DRL policy needs at inference time.
    """

    def __init__(self, config: TemporalConfig):
        super().__init__()
        if config.model_type.upper() != "LSTM":
            raise ValueError(f"Unsupported model_type: {config.model_type}")

        self.config = config
        self.lstm = nn.LSTM(
            input_size=config.input_size,
            hidden_size=config.hidden_size,
            num_layers=config.num_layers,
            batch_first=True,
            dropout=config.dropout if config.num_layers > 1 else 0.0,
        )
        self.output_norm = nn.LayerNorm(config.hidden_size)

    def forward(self, window: torch.Tensor) -> torch.Tensor:
        if window.ndim != 3:
            raise ValueError(f"Expected (batch, window, features), got {tuple(window.shape)}")
        outputs, (hidden, cell) = self.lstm(window)
        return self.output_norm(hidden[-1])


class TemporalNextStateModel(nn.Module):
    """Encoder plus a linear head used only for Phase 4 training."""

    def __init__(self, config: TemporalConfig):
        super().__init__()
        self.encoder = TemporalEncoder(config)
        self.next_state_head = nn.Linear(config.hidden_size, config.output_size)

    def forward(self, window: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        embedding = self.encoder(window)
        next_state = self.next_state_head(embedding)
        return embedding, next_state


# ---------------------------------------------------------------------------
# Build / save / load
# ---------------------------------------------------------------------------
def build_model(config: TemporalConfig, with_head: bool = True) -> nn.Module:
    """Build the encoder (default) or the training model with the prediction head."""
    return TemporalNextStateModel(config) if with_head else TemporalEncoder(config)


def save_encoder(
    path: str,
    encoder: TemporalEncoder,
    config: TemporalConfig,
    feature_stats: dict,
    extra: dict | None = None,
) -> None:
    """
    Save a deployable encoder checkpoint.

    `feature_stats` must be the training-split statistics used to normalize
    inputs; runtime inference uses exactly the same statistics.
    """
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    payload = {
        "model_state_dict": encoder.state_dict(),
        "config": asdict(config),
        "feature_columns": feature_stats.get("feature_columns", []),
        "feature_stats": feature_stats,
        "extra": extra or {},
    }
    torch.save(payload, path)
    with open(os.path.splitext(path)[0] + "_config.json", "w", encoding="utf-8") as handle:
        json.dump(
            {"config": payload["config"], "feature_stats": feature_stats, "extra": extra or {}},
            handle,
            indent=2,
        )


def load_encoder(path: str, map_location: str = "cpu") -> tuple[TemporalEncoder, dict]:
    """Load an encoder checkpoint saved by save_encoder (CPU-safe by default)."""
    payload = torch.load(path, map_location=map_location, weights_only=False)
    config = TemporalConfig.from_dict(payload["config"])
    encoder = TemporalEncoder(config)
    encoder.load_state_dict(payload["model_state_dict"])
    encoder.eval()
    return encoder, payload


def count_parameters(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters() if p.requires_grad)


def build_state_window(
    states: np.ndarray,
    end_row: int,
    stay_start_row: int,
    window: int,
) -> np.ndarray:
    """
    Build the encoder input window for one row (runtime and offline).

    Rows [end_row-window+1 .. end_row] are used.  If the stay has fewer than
    `window` hours of history, the earliest available state is repeated on the
    left (edge padding).  The offline pipeline in train_drl.py uses the exact
    same padding rule, so training-time and runtime inputs match.

    `states` must be normalized with the checkpoint's training statistics.
    """
    if window < 1:
        raise ValueError("window must be >= 1")
    start = max(int(stay_start_row), int(end_row) - window + 1)
    window_states = states[start:int(end_row) + 1]
    missing = window - len(window_states)
    if missing > 0:
        pad = np.repeat(window_states[:1], missing, axis=0)
        window_states = np.concatenate([pad, window_states], axis=0)
    return np.asarray(window_states, dtype=np.float32)

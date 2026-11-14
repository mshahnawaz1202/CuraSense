"""
CuraSense — Phase 5: Offline DRL Policy
=======================================

A discrete-action, dueling Q-network trained with Conservative Q-Learning
(CQL) on the Phase 3 historical trajectories.

Why CQL and not Dueling DDQN:
  - The policy is trained fully offline; no live interaction is allowed.
    Standard Q-learning systematically over-estimates the value of actions that
    are rare or absent in the behaviour data.
  - CQL adds a penalty that pushes down Q-values of out-of-distribution actions
    while pushing up Q-values of actions observed in the data, which is the
    standard fix for offline over-estimation.
  - A dueling head (value + advantage) is still used because it improves value
    estimation with 25 actions, but the algorithm is CQL.

Policy state:
  - The 64-dim temporal embedding produced by the frozen Phase 4 encoder over
    the trailing 12 hourly states (see temporal_model.build_state_window).
  - The embedding is the only policy input; the Phase 4 encoder is never
    fine-tuned during DRL training.

Action space:
  - 25 discrete actions: action_id = iv_fluid_level * 5 + vasopressor_level,
    exactly as defined in ML/artifacts/action_space.json.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass

import numpy as np
import torch
import torch.nn as nn


@dataclass
class PolicyConfig:
    """Serializable Q-network / algorithm configuration."""

    embedding_size: int = 64
    hidden_size: int = 256
    n_actions: int = 25
    action_grid: int = 5
    gamma: float = 0.99
    cql_alpha: float = 0.5
    dueling: bool = True

    @classmethod
    def from_dict(cls, payload: dict) -> "PolicyConfig":
        allowed = {f: payload[f] for f in cls.__dataclass_fields__ if f in payload}
        return cls(**allowed)


class DuelingQNetwork(nn.Module):
    """
    Dueling Q-network over the temporal embedding.

    Q(s, a) = V(s) + A(s, a) - mean_a A(s, a)

    The dueling decomposition is used for value-estimation quality; the
    *training algorithm* is CQL (see train_drl.py).
    """

    def __init__(self, config: PolicyConfig):
        super().__init__()
        self.config = config
        hidden = config.hidden_size

        self.trunk = nn.Sequential(
            nn.Linear(config.embedding_size, hidden),
            nn.LayerNorm(hidden),
            nn.ReLU(),
            nn.Linear(hidden, hidden),
            nn.LayerNorm(hidden),
            nn.ReLU(),
        )
        self.value_head = nn.Linear(hidden, 1)
        self.advantage_head = nn.Linear(hidden, config.n_actions)

    def forward(self, embedding: torch.Tensor) -> torch.Tensor:
        if embedding.ndim != 2:
            raise ValueError(
                f"Expected (batch, embedding_size), got {tuple(embedding.shape)}"
            )
        features = self.trunk(embedding)
        value = self.value_head(features)
        advantage = self.advantage_head(features)
        if self.config.dueling:
            return value + advantage - advantage.mean(dim=1, keepdim=True)
        return value + advantage


# ---------------------------------------------------------------------------
# Save / load / recommend
# ---------------------------------------------------------------------------
def save_policy(
    path: str,
    network: DuelingQNetwork,
    config: PolicyConfig,
    encoder_info: dict,
    action_space: dict,
    reward_metadata: dict,
    extra: dict | None = None,
) -> None:
    """Save the deployable policy plus everything needed to reproduce inputs."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    payload = {
        "model_state_dict": network.state_dict(),
        "config": asdict(config),
        "encoder": encoder_info,
        "action_space": action_space,
        "reward": reward_metadata,
        "extra": extra or {},
    }
    torch.save(payload, path)
    with open(os.path.splitext(path)[0] + "_config.json", "w", encoding="utf-8") as handle:
        json.dump(
            {
                "config": payload["config"],
                "encoder": encoder_info,
                "action_space": action_space,
                "reward": reward_metadata,
                "extra": extra or {},
            },
            handle,
            indent=2,
        )


def load_policy(path: str, map_location: str = "cpu") -> tuple[DuelingQNetwork, dict]:
    """Load a policy saved by save_policy."""
    payload = torch.load(path, map_location=map_location, weights_only=False)
    config = PolicyConfig.from_dict(payload["config"])
    network = DuelingQNetwork(config)
    network.load_state_dict(payload["model_state_dict"])
    network.eval()
    return network, payload


@torch.no_grad()
def q_values(network: DuelingQNetwork, embedding: np.ndarray) -> np.ndarray:
    """Return (n_actions,) or (batch, n_actions) Q-values for an embedding."""
    single = np.asarray(embedding, dtype=np.float32)
    batched = single[None, :] if single.ndim == 1 else single
    tensor = torch.from_numpy(batched)
    return network(tensor).cpu().numpy()


def action_to_levels(action_id: int, grid: int = 5) -> dict:
    """Decode a flat action id into its fluid / vasopressor levels."""
    return {
        "iv_fluid_level": int(action_id) // grid,
        "vasopressor_level": int(action_id) % grid,
    }


def recommend_action(
    network: DuelingQNetwork,
    embedding: np.ndarray,
    grid: int = 5,
    top_k: int = 3,
) -> dict:
    """
    Deterministic action recommendation for one policy state.

    The recommendation is the arg-max of the Q-network, so repeated calls on
    the same embedding always return the same action.
    """
    q = q_values(network, embedding)
    scores = np.asarray(q).reshape(-1)
    ranking = np.argsort(-scores)[:max(1, top_k)]

    best = int(ranking[0])
    return {
        "recommended_action_id": best,
        **action_to_levels(best, grid),
        "q_value": float(scores[best]),
        "deterministic": True,
        "top_actions": [
            {
                "action_id": int(a),
                **action_to_levels(int(a), grid),
                "q_value": float(scores[a]),
            }
            for a in ranking
        ],
    }


def count_parameters(model: nn.Module) -> int:
    return sum(p.numel() for p in model.parameters() if p.requires_grad)

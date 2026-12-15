// Pure helpers for interpreting real recommendation data. Nothing here invents
// values: absent backend fields map to an explicit "unavailable" state.

export function safetyState(recommendation) {
  if (!recommendation) {
    return {
      label: "Safety —",
      tone: "neutral",
      title: "No recommendation is loaded.",
    };
  }
  if (recommendation.safety_baseline === "none") {
    return {
      label: "Not assessed",
      tone: "neutral",
      title:
        "No earlier recommendation exists for this patient, so the level-jump check has no baseline.",
    };
  }
  if (recommendation.is_safe) {
    return {
      label: "Safe",
      tone: "safe",
      title:
        "Within the configured level-jump threshold of the previous recommendation. Basic check only — not clinically validated.",
    };
  }
  return {
    label: "Flagged",
    tone: "flag",
    title: recommendation.flag_reason || "The level-jump check flagged this action.",
  };
}

// Dashboard-facing assessment status. Only three states exist in the stored
// data, so no "critical" category is invented here. A stored recommendation is
// always a completed assessment; the baseline only affects the safety check.
export function assessmentStatus(recommendation) {
  if (!recommendation) {
    return {
      label: "Not assessed",
      tone: "neutral",
      title: "No recommendation has been generated for this patient yet.",
    };
  }
  if (!recommendation.is_safe) {
    return {
      label: "Safety warning",
      tone: "flag",
      title:
        recommendation.flag_reason ||
        "The level-jump check flagged this recommendation.",
    };
  }
  return {
    label: "Assessment completed",
    tone: "safe",
    title:
      recommendation.safety_baseline === "none"
        ? "A recommendation was generated. No earlier recommendation exists yet, so the level-jump check had no baseline."
        : "The level-jump check passed against the previous recommendation. Basic check only — not clinically validated.",
  };
}

export function confidenceState(recommendation) {
  const score = recommendation?.confidence_score;
  if (typeof score !== "number") {
    return {
      label: "Confidence —",
      tone: "neutral",
      value: null,
      isOod: false,
      title:
        "No confidence score is stored for this recommendation (it predates the persisted assessment).",
    };
  }
  const percent = Math.round(score * 100);
  return {
    label: `${percent}%`,
    tone: score >= 0.6 && !recommendation.is_ood ? "safe" : "flag",
    value: percent,
    isOod: Boolean(recommendation.is_ood),
    title: recommendation.is_ood
      ? `Model flagged this state as out-of-distribution (score ${Number(
          recommendation.ood_score,
        ).toFixed(2)} > threshold ${Number(
          recommendation.ood_threshold,
        ).toFixed(2)}).`
      : "Model decisiveness score from the Q-value margin. Not a calibrated probability of clinical correctness.",
  };
}

// Persisted SHAP contributions for the selected action. Returns null when the
// recommendation predates the linked explanation or the part is unavailable.
export function explanationState(recommendation) {
  const explanation = recommendation?.assessment?.explanation;
  if (!explanation) return null;
  return {
    method: explanation.method,
    baseValue: explanation.base_value,
    modelOutput: explanation.model_output,
    checksumError: explanation.checksum_error,
    temporalAggregation: explanation.temporal_aggregation,
    contributions: [...(explanation.contributions ?? [])].sort(
      (a, b) => Math.abs(b.contribution) - Math.abs(a.contribution),
    ),
  };
}

// Persisted ranked alternatives when present, otherwise the stored Q-values.
export function alternativeRows(recommendation) {
  const persisted = recommendation?.alternatives;
  if (Array.isArray(persisted) && persisted.length > 0) {
    return persisted.map((item) => ({
      id: item.action_id,
      label: item.action_label || `A${item.action_id}`,
      value: Number(item.q_value),
      iv: item.iv_fluid_level,
      vaso: item.vasopressor_level,
      rank: item.rank,
      isSelected: Boolean(item.is_selected),
    }));
  }
  return rankedActions(recommendation?.action_values).map((action, index) => ({
    ...action,
    rank: index + 1,
    isSelected: action.label === recommendation?.action_label,
  }));
}

export function assessmentStatusLabel(recommendation) {
  const status = recommendation?.assessment_status;
  if (!status) return { label: "Not assessed", tone: "neutral" };
  if (status === "legacy") {
    return { label: "Legacy record", tone: "neutral" };
  }
  if (status === "complete") return { label: "Assessment completed", tone: "safe" };
  if (status === "partial") return { label: "Partial assessment", tone: "flag" };
  if (status === "failed") return { label: "Assessment failed", tone: "flag" };
  return { label: "Assessment pending", tone: "neutral" };
}

// action_id = iv_fluid_level * 5 + vasopressor_level (docs/4. DATABASE.md).
export function actionLevels(actionId) {
  return {
    iv: Math.floor(actionId / 5),
    vaso: actionId % 5,
  };
}

export function rankedActions(actionValues) {
  if (!actionValues || typeof actionValues !== "object") return [];
  return Object.entries(actionValues)
    .map(([id, value]) => {
      const numericId = Number(id);
      const { iv, vaso } = actionLevels(numericId);
      return {
        id: numericId,
        label: `A${numericId}`,
        value: Number(value),
        iv,
        vaso,
      };
    })
    .sort((a, b) => b.value - a.value || a.id - b.id);
}

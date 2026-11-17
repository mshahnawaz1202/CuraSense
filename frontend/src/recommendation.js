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
        "Confidence/OOD is not implemented in this build, so no score is shown.",
    };
  }
  const percent = Math.round(score * 100);
  return {
    label: `${percent}%`,
    tone: score >= 0.6 ? "safe" : "flag",
    value: percent,
    isOod: Boolean(recommendation.is_ood),
    title: recommendation.is_ood
      ? "Model flagged this state as out-of-distribution."
      : "Model confidence score.",
  };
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

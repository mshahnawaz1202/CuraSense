import { Info, Shield, ShieldAlert, ShieldCheck } from "lucide-react";
import { confidenceState, safetyState } from "../recommendation";

// Safety badges are teal only when the basic check actually passed and had a
// baseline; amber when flagged; neutral when nothing could be assessed.
export function SafetyBadge({ recommendation, className = "" }) {
  const state = safetyState(recommendation);
  const Icon =
    state.tone === "safe"
      ? ShieldCheck
      : state.tone === "flag"
        ? ShieldAlert
        : Shield;

  return (
    <span
      className={`badge badge--${state.tone} ${className}`.trim()}
      title={state.title}
    >
      <Icon size={12} aria-hidden="true" />
      {state.label}
    </span>
  );
}

export function ConfidenceBadge({ recommendation, className = "" }) {
  const state = confidenceState(recommendation);
  const label =
    state.value === null ? "Confidence n/a" : `Confidence ${state.label}`;

  return (
    <span
      className={`badge badge--${state.tone} ${className}`.trim()}
      title={state.title}
    >
      <Info size={12} aria-hidden="true" />
      {label}
    </span>
  );
}

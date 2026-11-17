import { useNavigate } from "react-router-dom";
import {
  Activity,
  ArrowLeft,
  ArrowRight,
  Droplets,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Syringe,
} from "lucide-react";
import RequireStep from "../../wizard/RequireStep";
import WizardLayout from "../../wizard/WizardLayout";
import { useWizard } from "../../wizard/WizardContext";
import { confidenceState, safetyState } from "../../recommendation";
import TrendChart from "../../components/TrendChart";

function LevelBar({ level, tone = "teal" }) {
  return (
    <div
      className={`segments segments--${tone}`}
      aria-label={`Level ${level} of 4`}
    >
      {[0, 1, 2, 3, 4].map((index) => (
        <span
          key={index}
          className={`segment${index <= level ? " segment--on" : ""}`}
        />
      ))}
    </div>
  );
}

function RecommendationBody() {
  const navigate = useNavigate();
  const {
    recommendation,
    history,
    detailError,
    mode,
    completeStep,
  } = useWizard();

  const safety = safetyState(recommendation);
  const confidence = confidenceState(recommendation);
  const iv = recommendation.iv_fluid_level;
  const vaso = recommendation.vasopressor_level;

  const hasBaseline = recommendation.safety_baseline !== "none";
  const safetyTone = hasBaseline ? safety.tone : "neutral";
  const safetyLabel = hasBaseline ? safety.label : "Awaiting baseline data";
  const SafetyIcon =
    safetyTone === "safe"
      ? ShieldCheck
      : safetyTone === "flag"
        ? ShieldAlert
        : Shield;

  function handleNext() {
    completeStep(3);
    navigate("/wizard/counterfactual");
  }

  return (
    <WizardLayout
      icon={Activity}
      title="Recommendation"
      subtitle="The policy's suggested fluid and vasopressor levels for this patient state."
      actions={
        <>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() =>
              navigate(mode === "existing" ? "/dashboard" : "/wizard/confirm")
            }
          >
            <ArrowLeft size={15} aria-hidden="true" />
            Back
          </button>
          <div className="wizard-actions-right">
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleNext}
            >
              Next: View Alternatives (Counterfactual)
              <ArrowRight size={15} aria-hidden="true" />
            </button>
          </div>
        </>
      }
    >
      <div className="rec-grid">
        <article className="rec-card rec-card--iv">
          <header className="rec-card-head">
            <span className="rec-icon" aria-hidden="true">
              <Droplets size={18} />
            </span>
            <p className="rec-eyebrow">Recommended IV fluid</p>
          </header>
          <div className="rec-hero">
            <span className="rec-hero-value">{iv}</span>
            <span className="rec-hero-suffix">of 4</span>
          </div>
          <LevelBar level={iv} tone="teal" />
          <p className="rec-caption">
            Policy action {recommendation.action_label}. Infusion volume and rate
            are not returned by this build.
          </p>
        </article>

        <article className="rec-card rec-card--vaso">
          <header className="rec-card-head">
            <span className="rec-icon" aria-hidden="true">
              <Syringe size={18} />
            </span>
            <p className="rec-eyebrow">Recommended vasopressor</p>
          </header>
          <div className="rec-hero">
            <span className="rec-hero-value">{vaso}</span>
            <span className="rec-hero-suffix">of 4</span>
          </div>
          <LevelBar level={vaso} tone="blue" />
          <p className="rec-caption">
            Policy action {recommendation.action_label}. Drug dose and titration
            are not returned by this build.
          </p>
        </article>

        <article className={`rec-card rec-card--${safetyTone}`}>
          <header className="rec-card-head">
            <span className="rec-icon" aria-hidden="true">
              <SafetyIcon size={18} />
            </span>
            <p className="rec-eyebrow">Safety check</p>
          </header>
          <p className={`rec-status rec-status--${safetyTone}`}>
            {safetyLabel}
          </p>
          <p className="rec-caption">
            {hasBaseline
              ? "Level-jump check against this patient's previous recommendation."
              : "A second assessment gives this check a previous recommendation to compare against."}
          </p>
          {!recommendation.is_safe && recommendation.flag_reason && (
            <p className="rec-flag">{recommendation.flag_reason}</p>
          )}
        </article>

        <article className="rec-card rec-card--muted">
          <header className="rec-card-head">
            <span className="rec-icon" aria-hidden="true">
              <Sparkles size={18} />
            </span>
            <p className="rec-eyebrow">Model confidence</p>
          </header>
          {confidence.value === null ? (
            <>
              <p className="rec-status rec-status--neutral">Coming soon</p>
              <p className="rec-caption">
                Confidence scoring is not part of this build yet.
              </p>
            </>
          ) : (
            <>
              <p className={`rec-status rec-status--${confidence.tone}`}>
                {confidence.label}
              </p>
              <p className="rec-caption">{confidence.title}</p>
              {confidence.isOod && (
                <span className="badge badge--flag">Out of distribution</span>
              )}
            </>
          )}
        </article>
      </div>

      <section className="card card--soft">
        <div className="card-head">
          <div>
            <h2 className="card-title">Physiological Trajectory</h2>
            <p className="card-subtitle">
              Stored time steps for this patient, oldest to newest.
            </p>
          </div>
        </div>
        {detailError && (
          <p className="inline-error">Trend history unavailable: {detailError}</p>
        )}
        <TrendChart history={history} />
      </section>
    </WizardLayout>
  );
}

export default function RecommendationStep() {
  return (
    <RequireStep step={3} title="Recommendation" icon={Activity}>
      <RecommendationBody />
    </RequireStep>
  );
}

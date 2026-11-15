import { useNavigate } from "react-router-dom";
import { Activity, ArrowLeft, ArrowRight, Info, Shield } from "lucide-react";
import RequireStep from "../../wizard/RequireStep";
import WizardLayout from "../../wizard/WizardLayout";
import { useWizard } from "../../wizard/WizardContext";
import { confidenceState, safetyState } from "../../recommendation";
import TrendChart from "../../components/TrendChart";

function LevelBar({ level }) {
  return (
    <div className="segments" aria-label={`Level ${level} of 4`}>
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

  function handleNext() {
    completeStep(3);
    navigate("/wizard/counterfactual");
  }

  return (
    <WizardLayout
      icon={Activity}
      title="Recommendation"
      subtitle="The frozen policy's action for this stored patient state."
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
      <div className="stat-grid">
        <article className="stat-card">
          <p className="eyebrow">Recommended IV Fluid</p>
          <div className="stat-big">{iv}</div>
          <LevelBar level={iv} />
          <p className="stat-detail">
            Level {iv} of 4 · policy action {recommendation.action_label}
          </p>
          <p className="stat-caption">
            Infusion volume and rate are not returned by this policy build.
          </p>
        </article>

        <article className="stat-card">
          <p className="eyebrow">Recommended Vasopressor</p>
          <div className="stat-big">{vaso}</div>
          <LevelBar level={vaso} />
          <p className="stat-detail">
            Level {vaso} of 4 · policy action {recommendation.action_label}
          </p>
          <p className="stat-caption">
            Drug dose and titration are not returned by this policy build.
          </p>
        </article>

        <article className="stat-card">
          <div className="stat-label-row">
            <p className="eyebrow">Safety Engine</p>
            <Shield size={16} aria-hidden="true" />
          </div>
          <div className={`stat-big stat-big--${safety.tone}`}>
            {safety.label}
          </div>
          <p className="stat-caption">
            {recommendation.safety_baseline === "none"
              ? "No earlier recommendation exists, so the level-jump check has no baseline."
              : "Basic level-jump check against this patient's previous recommendation."}
          </p>
          {!recommendation.is_safe && recommendation.flag_reason && (
            <p className="stat-detail stat-detail--flag">
              {recommendation.flag_reason}
            </p>
          )}
        </article>

        <article className="stat-card">
          <div className="stat-label-row">
            <p className="eyebrow">Model Confidence</p>
            <Info size={16} aria-hidden="true" />
          </div>
          {confidence.value === null ? (
            <>
              <div className="stat-big stat-big--neutral">Not available</div>
              <p className="stat-caption">
                Confidence/OOD scoring (Guide Phase 11) is not implemented in
                this build, so no percentage is shown.
              </p>
            </>
          ) : (
            <>
              <div className={`stat-big stat-big--${confidence.tone}`}>
                {confidence.label}
              </div>
              <p className="stat-caption">{confidence.title}</p>
              {confidence.isOod && (
                <span className="badge badge--flag">Out of distribution</span>
              )}
            </>
          )}
        </article>
      </div>

      <section className="card">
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

      <p className="footnote">{recommendation.note}</p>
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

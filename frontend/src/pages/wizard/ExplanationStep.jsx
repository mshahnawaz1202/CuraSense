import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  FlaskConical,
  Info,
  SlidersHorizontal,
} from "lucide-react";
import RequireStep from "../../wizard/RequireStep";
import WizardLayout from "../../wizard/WizardLayout";
import { useWizard } from "../../wizard/WizardContext";
import { rankedActions } from "../../recommendation";

function ExplanationBody() {
  const navigate = useNavigate();
  const { recommendation, completeStep } = useWizard();
  const [feedbackNote, setFeedbackNote] = useState(null);
  const topAction = rankedActions(recommendation.action_values)[0] ?? null;

  function handleNext() {
    completeStep(5);
    navigate("/wizard/simulation");
  }

  // The feedback-capture endpoint does not exist in this build. This is a
  // deliberate visible no-op that tells the clinician instead of pretending.
  function handleFeedback() {
    setFeedbackNote(
      "Feedback capture is not available in this build, so no weighting feedback was sent.",
    );
  }

  return (
    <WizardLayout
      icon={FlaskConical}
      title="Explanation"
      subtitle="Feature attribution for why the policy selected this action."
      actions={
        <>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => navigate("/wizard/counterfactual")}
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
              Next: Run Simulation
              <ArrowRight size={15} aria-hidden="true" />
            </button>
          </div>
        </>
      }
    >
      <div className="banner" role="status">
        <Info size={16} aria-hidden="true" />
        <span>
          <strong>Not implemented yet.</strong> Feature attribution requires the
          SHAP explanation service, which this build does not include.
        </span>
      </div>

      <section className="card">
        <div className="card-head">
          <div>
            <h2 className="card-title">Why this recommendation</h2>
            <p className="card-subtitle">
              Attribution of the selected action to the input features.
            </p>
          </div>
          <span className="tag">SHAP Attribution</span>
        </div>

        <div className="placeholder-panel">
          <Info size={22} aria-hidden="true" />
          <h3>Not implemented yet</h3>
          <p>
            The SHAP attribution endpoint (Guide Phase 12) is not implemented
            yet, so no feature contributions are displayed rather than
            inventing them.
          </p>
        </div>
      </section>

      <section className="card">
        <div className="card-head">
          <h2 className="card-title">What is known</h2>
        </div>
        <dl className="summary-grid">
          <div className="summary-item">
            <dt className="eyebrow">Policy choice</dt>
            <dd className="summary-value">
              {recommendation.action_label} · IV level{" "}
              {recommendation.iv_fluid_level} · Vasopressor level{" "}
              {recommendation.vasopressor_level}
            </dd>
          </div>
          <div className="summary-item">
            <dt className="eyebrow">Top estimated value</dt>
            <dd className="summary-value">
              {topAction ? `${topAction.value.toFixed(4)} (${topAction.label})` : "—"}
            </dd>
          </div>
        </dl>

        <div className="feedback-row">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={handleFeedback}
          >
            <SlidersHorizontal size={15} aria-hidden="true" />
            Validate / Disagree with Weighting
          </button>
          {feedbackNote && <p className="inline-note">{feedbackNote}</p>}
        </div>
      </section>
    </WizardLayout>
  );
}

export default function ExplanationStep() {
  return (
    <RequireStep step={5} title="Explanation" icon={FlaskConical}>
      <ExplanationBody />
    </RequireStep>
  );
}

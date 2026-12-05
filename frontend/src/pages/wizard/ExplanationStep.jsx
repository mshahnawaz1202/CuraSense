import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  FlaskConical,
  MessageSquare,
  Search,
  Sparkles,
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

  // Feedback capture is not part of this build. The button still responds, but
  // it says so plainly instead of pretending a message was sent.
  function handleFeedback() {
    setFeedbackNote("Feedback is coming soon, so nothing was sent.");
  }

  return (
    <WizardLayout
      icon={FlaskConical}
      title="Explanation"
      subtitle="A plain-language view of why this recommendation was chosen."
      actionsTop={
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
      <div className="preview-banner" role="status">
        <span className="preview-banner-icon" aria-hidden="true">
          <Sparkles size={16} />
        </span>
        <div>
          <strong>Coming soon</strong>
          <p>
            Feature attribution is on the roadmap. Here is a preview of what
            this screen will show.
          </p>
        </div>
      </div>

      <section className="card card--soft">
        <div className="card-head">
          <div>
            <h2 className="card-title">Why this recommendation</h2>
            <p className="card-subtitle">
              A feature-by-feature breakdown of what drove this choice.
            </p>
          </div>
          <span className="tag">Feature breakdown</span>
        </div>

        <div className="preview-panel">
          <span className="preview-illustration" aria-hidden="true">
            <Search size={26} />
          </span>
          <h3 className="preview-title">We&apos;re building the X-ray view</h3>
          <p className="preview-text">
            Soon, you&apos;ll see exactly why the AI made this recommendation,
            broken down by specific patient features.
          </p>
        </div>
      </section>

      <section className="card card--soft">
        <div className="card-head">
          <h2 className="card-title">What is known</h2>
        </div>

        <div className="known-hero">
          <div>
            <p className="eyebrow">Policy choice</p>
            <p className="known-action">{recommendation.action_label}</p>
            <p className="known-levels">
              IV fluid level {recommendation.iv_fluid_level} · Vasopressor level{" "}
              {recommendation.vasopressor_level}
            </p>
          </div>

          {topAction && (
            <div className="known-value">
              <p className="eyebrow">Top estimated value</p>
              <p className="known-value-number">
                {topAction.value.toFixed(4)}
              </p>
              <p className="known-value-label">Action {topAction.label}</p>
            </div>
          )}
        </div>

        <div className="feedback-row">
          <button
            type="button"
            className="btn btn-secondary"
            onClick={handleFeedback}
          >
            <MessageSquare size={15} aria-hidden="true" />
            Provide Feedback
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

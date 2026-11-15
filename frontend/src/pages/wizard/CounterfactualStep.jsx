import { useNavigate } from "react-router-dom";
import { ArrowLeft, ArrowRight, GitCompare, Info } from "lucide-react";
import RequireStep from "../../wizard/RequireStep";
import WizardLayout from "../../wizard/WizardLayout";
import { useWizard } from "../../wizard/WizardContext";
import { rankedActions } from "../../recommendation";

function CounterfactualBody() {
  const navigate = useNavigate();
  const { recommendation, completeStep } = useWizard();
  const actions = rankedActions(recommendation.action_values);

  function handleNext() {
    completeStep(4);
    navigate("/wizard/explanation");
  }

  return (
    <WizardLayout
      icon={GitCompare}
      title="Counterfactual"
      subtitle="How every candidate action in the policy's fixed action space is valued for this state."
      actions={
        <>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => navigate("/wizard/recommendation")}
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
              Next: View Explanation (SHAP)
              <ArrowRight size={15} aria-hidden="true" />
            </button>
          </div>
        </>
      }
    >
      <div className="banner">
        <Info size={16} aria-hidden="true" />
        <span>
          Model-based policy analysis — not causal proof that an alternative
          would change the clinical outcome.
        </span>
      </div>

      <section className="card">
        <div className="card-head">
          <div>
            <h2 className="card-title">Alternative Actions</h2>
            <p className="card-subtitle">
              All 25 IV-fluid / vasopressor combinations, sorted by estimated
              policy value.
            </p>
          </div>
          <span className="badge badge--neutral">{actions.length} actions</span>
        </div>

        <div className="ranked-list" role="list">
          <div className="ranked-row ranked-row--header" aria-hidden="true">
            <span className="rank-index">#</span>
            <span>Action</span>
            <span className="rank-value">Policy value</span>
            <span />
          </div>

          {actions.map((action, index) => {
            const recommended = action.label === recommendation.action_label;
            return (
              <div
                key={action.id}
                className={`ranked-row${
                  recommended ? " ranked-row--recommended" : ""
                }`}
                role="listitem"
              >
                <span className="rank-index">{index + 1}</span>
                <span className="rank-action">
                  <span className="cell-strong">{action.label}</span>
                  <span className="cell-muted">
                    IV level {action.iv} · Vasopressor level {action.vaso}
                  </span>
                </span>
                <span className="rank-value">{action.value.toFixed(4)}</span>
                {recommended ? (
                  <span className="badge badge--safe">Recommended</span>
                ) : (
                  <span />
                )}
              </div>
            );
          })}
        </div>
      </section>

      <p className="footnote">
        Values are the frozen policy's estimated action values (Q-values) for
        this patient state. Higher values indicate the policy's stated
        preference, not a predicted clinical benefit.
      </p>
    </WizardLayout>
  );
}

export default function CounterfactualStep() {
  return (
    <RequireStep step={4} title="Counterfactual" icon={GitCompare}>
      <CounterfactualBody />
    </RequireStep>
  );
}

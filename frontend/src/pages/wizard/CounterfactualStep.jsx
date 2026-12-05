import { useNavigate } from "react-router-dom";
import { ArrowLeft, ArrowRight, CircleCheck, GitCompare } from "lucide-react";
import RequireStep from "../../wizard/RequireStep";
import WizardLayout from "../../wizard/WizardLayout";
import { useWizard } from "../../wizard/WizardContext";
import { rankedActions } from "../../recommendation";

function CounterfactualBody() {
  const navigate = useNavigate();
  const { recommendation, completeStep } = useWizard();
  const actions = rankedActions(recommendation.action_values).map(
    (action, index) => ({ ...action, rank: index + 1 }),
  );

  const recommendedAction =
    actions.find((action) => action.label === recommendation.action_label) ??
    actions[0] ??
    null;
  const otherActions = recommendedAction
    ? actions.filter((action) => action.id !== recommendedAction.id)
    : actions;

  function handleNext() {
    completeStep(4);
    navigate("/wizard/explanation");
  }

  return (
    <WizardLayout
      icon={GitCompare}
      title="Counterfactual"
      subtitle="How every candidate action in the policy's fixed action space is valued for this state."
      actionsTop={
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

        {recommendedAction && (
          <section className="recommend-card" aria-label="Recommended action">
            <div className="recommend-main">
              <span className="recommend-check" aria-hidden="true">
                <CircleCheck size={19} />
              </span>
              <div className="recommend-copy">
                <span className="recommend-eyebrow">Recommended</span>
                <span className="recommend-action">
                  {recommendedAction.label}
                </span>
              </div>
            </div>

            <div className="recommend-metric">
              <span className="dose-label">IV fluid</span>
              <span className="recommend-metric-value">
                Level {recommendedAction.iv}
              </span>
            </div>

            <div className="recommend-metric">
              <span className="dose-label">Vasopressor</span>
              <span className="recommend-metric-value">
                Level {recommendedAction.vaso}
              </span>
            </div>

            <div className="recommend-value">
              <span className="dose-label">Policy value</span>
              <span className="recommend-value-number">
                {recommendedAction.value.toFixed(4)}
              </span>
            </div>
          </section>
        )}

        <div className="ranked-list" role="list">
          <div className="ranked-row ranked-row--header" aria-hidden="true">
            <span className="rank-index">#</span>
            <span>Action</span>
            <span className="rank-col">IV fluid</span>
            <span className="rank-col">Vasopressor</span>
            <span className="rank-value">Policy value</span>
          </div>

          {otherActions.map((action) => (
            <div key={action.id} className="ranked-row" role="listitem">
              <span className="rank-index">{action.rank}</span>
              <span className="cell-strong">{action.label}</span>
              <span className="rank-dose">{action.iv}</span>
              <span className="rank-dose">{action.vaso}</span>
              <span
                className={`rank-value${
                  action.value < 0 ? " rank-value--negative" : ""
                }`}
              >
                {action.value.toFixed(4)}
              </span>
            </div>
          ))}
        </div>
      </section>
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

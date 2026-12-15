import { useNavigate } from "react-router-dom";
import { ArrowLeft, ArrowRight, CircleCheck, GitCompare } from "lucide-react";
import RequireStep from "../../wizard/RequireStep";
import WizardLayout from "../../wizard/WizardLayout";
import { useWizard } from "../../wizard/WizardContext";
import { alternativeRows } from "../../recommendation";

function CounterfactualBody() {
  const navigate = useNavigate();
  const { recommendation, completeStep } = useWizard();
  const actions = alternativeRows(recommendation);

  const selected =
    actions.find((action) => action.isSelected) ??
    actions.find((action) => action.label === recommendation.action_label) ??
    actions[0] ??
    null;
  const otherActions = selected
    ? actions.filter((action) => action.id !== selected.id)
    : actions;
  const candidateLabel =
    recommendation.candidate_action_label ?? recommendation.action_label;

  function handleNext() {
    completeStep(4);
    navigate("/wizard/explanation");
  }

  return (
    <WizardLayout
      icon={GitCompare}
      title="Counterfactual"
      subtitle="Compare alternative treatment options for this patient."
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
              Next: Explanation
              <ArrowRight size={15} aria-hidden="true" />
            </button>
          </div>
        </>
      }
    >
      <section className="card card--soft">
        <div className="card-head">
          <div>
            <h2 className="card-title">Alternative Actions</h2>
            <p className="card-subtitle">
              All {actions.length || 25} fluid and vasopressor combinations,
              ordered by estimated policy value.
            </p>
          </div>
          <span className="badge badge--neutral">{actions.length} actions</span>
        </div>

        {selected && (
          <section className="recommend-card" aria-label="Selected action">
            <div className="recommend-main">
              <span className="recommend-check" aria-hidden="true">
                <CircleCheck size={19} />
              </span>
              <div className="recommend-copy">
                <span className="recommend-eyebrow">
                  {recommendation.was_replaced
                    ? "Selected (after safety rule)"
                    : "Selected"}
                </span>
                <span className="recommend-action">{selected.label}</span>
              </div>
            </div>

            <div className="recommend-metric">
              <span className="dose-label">IV fluid</span>
              <span className="level-pill level-pill--iv">
                Level {selected.iv}
              </span>
            </div>

            <div className="recommend-metric">
              <span className="dose-label">Vasopressor</span>
              <span className="level-pill level-pill--vaso">
                Level {selected.vaso}
              </span>
            </div>

            <div className="recommend-value">
              <span className="dose-label">Policy value</span>
              <span
                className={`recommend-value-number${
                  selected.value < 0 ? " recommend-value-number--negative" : ""
                }`}
              >
                {selected.value.toFixed(4)}
              </span>
            </div>
          </section>
        )}

        {recommendation.was_replaced && (
          <p className="inline-note">
            The policy candidate was {candidateLabel}.{" "}
            {recommendation.selection_reason ??
              "It exceeded the level-jump limit, so the next safe action was selected."}
          </p>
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
              <span className="rank-dose">
                <span className="level-pill level-pill--iv">{action.iv}</span>
              </span>
              <span className="rank-dose">
                <span className="level-pill level-pill--vaso">{action.vaso}</span>
              </span>
              <span className="rank-value">
                <span
                  className={`rank-value-pill ${
                    action.value < 0
                      ? "rank-value-pill--negative"
                      : "rank-value-pill--positive"
                  }`}
                >
                  {action.value.toFixed(4)}
                </span>
              </span>
            </div>
          ))}
        </div>

        <p className="card-subtitle">
          These are model-based policy values for each action, not causal
          estimates of this patient&apos;s individual outcome. The ranked list is
          stored with the recommendation and is reproduced exactly on reload.
        </p>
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

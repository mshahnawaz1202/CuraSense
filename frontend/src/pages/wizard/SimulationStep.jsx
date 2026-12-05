import { useNavigate } from "react-router-dom";
import { ArrowLeft, Sparkles, TrendingUp } from "lucide-react";
import RequireStep from "../../wizard/RequireStep";
import WizardLayout from "../../wizard/WizardLayout";
import { useWizard } from "../../wizard/WizardContext";

function SimulationBody() {
  const navigate = useNavigate();
  const { reset } = useWizard();

  function handleFinish() {
    reset();
    navigate("/dashboard");
  }

  return (
    <WizardLayout
      icon={TrendingUp}
      title="Simulation"
      subtitle="A preview of how the next hours could unfold."
      actionsTop={
        <>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => navigate("/wizard/explanation")}
          >
            <ArrowLeft size={15} aria-hidden="true" />
            Back
          </button>
          <div className="wizard-actions-right">
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleFinish}
            >
              Finish &amp; Return to Dashboard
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
          <strong>In development</strong>
          <p>
            Simulation is on our roadmap. Here is a preview of what this screen
            will do.
          </p>
        </div>
      </div>

      <section className="card card--soft">
        <div className="card-head">
          <div>
            <h2 className="card-title">Run Simulation</h2>
            <p className="card-subtitle">
              See how the next hours could unfold, one step at a time.
            </p>
          </div>
        </div>

        <div className="preview-panel preview-panel--sim">
          <span
            className="preview-illustration preview-illustration--sim"
            aria-hidden="true"
          >
            <TrendingUp size={26} />
          </span>
          <h3 className="preview-title">
            Time-travel your patient&apos;s care
          </h3>
          <p className="preview-text">
            In the next update, you&apos;ll be able to simulate hourly steps to
            see how different actions change the outcome.
          </p>
        </div>
      </section>
    </WizardLayout>
  );
}

export default function SimulationStep() {
  return (
    <RequireStep step={6} title="Simulation" icon={TrendingUp}>
      <SimulationBody />
    </RequireStep>
  );
}

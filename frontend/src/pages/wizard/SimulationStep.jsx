import { useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  Info,
  TrendingUp,
} from "lucide-react";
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
      subtitle="Forward evaluation of the policy over a requested number of time steps."
      actions={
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
      <div className="banner" role="status">
        <Info size={16} aria-hidden="true" />
        <span>
          <strong>Not implemented yet.</strong> The simulation endpoint (Guide
          Phase 19) is not part of this build, so no forward trajectory can be
          generated.
        </span>
      </div>

      <section className="card">
        <div className="card-head">
          <div>
            <h2 className="card-title">Run Simulation</h2>
            <p className="card-subtitle">
              Choose how many hourly steps the policy should be rolled forward.
            </p>
          </div>
        </div>

        <div className="placeholder-panel">
          <TrendingUp size={22} aria-hidden="true" />
          <h3>Not implemented yet</h3>
          <p>
            When the simulation service exists, this screen will show each
            hourly step, the selected action, safety status and confidence. No
            result rows are fabricated while the endpoint is unavailable.
          </p>
        </div>
      </section>

      <p className="footnote">
        Simulation results are model-based estimates, not clinical predictions
        of actual outcomes.
      </p>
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

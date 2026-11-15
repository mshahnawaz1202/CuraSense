import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  Info,
  Play,
  TrendingUp,
} from "lucide-react";
import RequireStep from "../../wizard/RequireStep";
import WizardLayout from "../../wizard/WizardLayout";
import { useWizard } from "../../wizard/WizardContext";

function SimulationBody() {
  const navigate = useNavigate();
  const { reset } = useWizard();
  const [steps, setSteps] = useState("6");
  const [ran, setRan] = useState(false);

  const numericSteps = Number(steps);
  const valid =
    steps.trim() !== "" &&
    Number.isInteger(numericSteps) &&
    numericSteps >= 1 &&
    numericSteps <= 24;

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
      <div className="banner">
        <Info size={16} aria-hidden="true" />
        <span>
          Model-based estimate — not a clinical prediction of actual outcomes.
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

        <div className="simulation-controls">
          <label className="field simulation-steps">
            <span className="field-label">Step count</span>
            <input
              className="input"
              type="number"
              min={1}
              max={24}
              step={1}
              value={steps}
              onChange={(event) => {
                setSteps(event.target.value);
                setRan(false);
              }}
            />
            <span className="field-hint">Between 1 and 24 hourly steps.</span>
          </label>

          <button
            type="button"
            className="btn btn-primary"
            onClick={() => setRan(true)}
            disabled={!valid}
          >
            <Play size={14} aria-hidden="true" />
            Run Simulation
          </button>
        </div>

        {!ran && (
          <div className="placeholder-panel">
            <TrendingUp size={22} aria-hidden="true" />
            <h3>No simulation has been run</h3>
            <p>
              Enter a step count and run the simulation. Results will appear
              here if the simulation service is available.
            </p>
          </div>
        )}

        {ran && (
          <div className="banner" role="status">
            <Info size={16} aria-hidden="true" />
            <span>
              The simulation endpoint (Guide Phase 19) is not implemented in
              this build, so no {numericSteps}-step trajectory was generated and
              no result rows are displayed.
            </span>
          </div>
        )}
      </section>

      <p className="footnote">
        Simulation results would list each step, the selected action, safety
        status and confidence. Those values are not fabricated when the
        endpoint is unavailable.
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

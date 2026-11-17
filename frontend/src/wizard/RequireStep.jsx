import { Link, useNavigate } from "react-router-dom";
import { Sparkles, UserPlus } from "lucide-react";
import { useWizard } from "./WizardContext";
import WizardLayout from "./WizardLayout";

const STEPS = [
  "Add the patient's details",
  "Confirm the assessment",
  "Generate the recommendation",
];

// Linear-flow guard: renders its children only when every earlier step is
// complete for the patient in this session. Otherwise it offers a friendly
// starting point instead of an empty technical panel.
export default function RequireStep({ step, title, icon, children }) {
  const wizard = useWizard();
  const navigate = useNavigate();

  if (wizard.isReady(step)) return children;

  const hasPatient = Boolean(
    wizard.patient ||
      wizard.patientId !== null ||
      (wizard.draft?.full_name ?? "").trim(),
  );

  const resumePath = wizard.recommendation
    ? "/wizard/recommendation"
    : wizard.draftValid
      ? "/wizard/confirm"
      : "/wizard/add";

  function handlePrimary() {
    if (hasPatient) {
      navigate(resumePath);
      return;
    }
    wizard.beginNew();
    navigate("/wizard/add");
  }

  return (
    <WizardLayout
      icon={icon}
      title={title}
      subtitle={
        hasPatient
          ? "Finish the earlier steps and this page will fill in."
          : "Add a patient to start this assessment."
      }
    >
      <div className="getting-started">
        <span className="getting-started-illustration" aria-hidden="true">
          <UserPlus size={27} />
          <span className="getting-started-spark">
            <Sparkles size={13} />
          </span>
        </span>

        <h2 className="getting-started-title">
          {hasPatient
            ? "Let's finish the earlier step first"
            : "Looks like we need a patient first!"}
        </h2>
        <p className="getting-started-text">
          {hasPatient
            ? "This page fills in automatically once the earlier steps for this patient are complete."
            : "Add a patient and we'll walk you through the assessment together — no paperwork pile-up, just a few clear steps."}
        </p>

        <ol className="getting-started-steps">
          {STEPS.map((label, index) => (
            <li key={label}>
              <span className="getting-started-step-number">{index + 1}</span>
              {label}
            </li>
          ))}
        </ol>

        <div className="getting-started-actions">
          <button
            type="button"
            className="btn btn-primary getting-started-btn"
            onClick={handlePrimary}
          >
            <UserPlus size={16} aria-hidden="true" />
            {hasPatient ? "Continue Assessment" : "Add New Patient"}
          </button>
        </div>

        <Link className="getting-started-link" to="/dashboard">
          Back to Dashboard
        </Link>
      </div>
    </WizardLayout>
  );
}

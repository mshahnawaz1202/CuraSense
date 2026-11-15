import { Link } from "react-router-dom";
import { Info } from "lucide-react";
import { useWizard } from "./WizardContext";
import WizardLayout from "./WizardLayout";

// Linear-flow guard: renders its children only when every earlier step is
// complete for the patient in this session. Otherwise it explains why the step
// is empty instead of inventing data.
export default function RequireStep({ step, title, icon, children }) {
  const wizard = useWizard();

  if (wizard.isReady(step)) return children;

  return (
    <WizardLayout
      icon={icon}
      title={title}
      subtitle="This step needs data from an earlier step."
    >
      <div className="placeholder-panel">
        <Info size={22} aria-hidden="true" />
        <h3>No data for this step yet</h3>
        <p>
          Start a new patient and complete the earlier steps, or open an
          existing patient from the dashboard. Nothing is displayed here
          because the required data is not in this session.
        </p>
        <div className="placeholder-actions">
          <Link className="btn btn-secondary" to="/dashboard">
            Back to Dashboard
          </Link>
          <Link
            className="btn btn-primary"
            to="/wizard/add"
            onClick={() => wizard.beginNew()}
          >
            Start a New Patient
          </Link>
        </div>
      </div>
    </WizardLayout>
  );
}

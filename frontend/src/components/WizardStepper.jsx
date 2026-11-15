import { useLocation, useNavigate } from "react-router-dom";
import {
  Activity,
  Check,
  FlaskConical,
  GitCompare,
  TrendingUp,
  UserPlus,
} from "lucide-react";
import { useWizard } from "../wizard/WizardContext";

// Confirm Details is a review screen inside the Add Patient flow, so it is
// intentionally not repeated in the sidebar.
const WIZARD_STEPS = [
  { number: 1, label: "Add Patient", icon: UserPlus, path: "/wizard/add" },
  { number: 3, label: "Recommendation", icon: Activity, path: "/wizard/recommendation" },
  { number: 4, label: "Counterfactual", icon: GitCompare, path: "/wizard/counterfactual" },
  { number: 5, label: "Explanation", icon: FlaskConical, path: "/wizard/explanation" },
  { number: 6, label: "Simulation", icon: TrendingUp, path: "/wizard/simulation" },
];

export default function WizardStepper() {
  const navigate = useNavigate();
  const location = useLocation();
  const { completed } = useWizard();

  return (
    <nav
      className="wizard-stepper wizard-stepper--vertical"
      aria-label="Patient workflow"
    >
      {WIZARD_STEPS.map((step) => {
        const current =
          location.pathname === step.path ||
          (step.number === 1 && location.pathname === "/wizard/confirm");
        const done = completed.includes(step.number);
        const clickable = done;
        const Icon = step.icon;
        const classes = [
          "wizard-step",
          current ? "wizard-step--current" : "",
          done ? "wizard-step--done" : "",
          clickable ? "wizard-step--clickable" : "",
          !current && !done ? "wizard-step--future" : "",
        ]
          .filter(Boolean)
          .join(" ");

        return (
          <button
            type="button"
            key={step.number}
            className={classes}
            onClick={() => {
              if (clickable) navigate(step.path);
            }}
            disabled={!clickable}
            aria-current={current ? "step" : undefined}
            title={
              clickable
                ? `Go to ${step.label}`
                : current
                  ? "Current step"
                  : "Complete the earlier steps first"
            }
          >
            <span className="step-circle">
              {done ? (
                <Check size={15} aria-hidden="true" />
              ) : (
                <Icon size={15} aria-hidden="true" />
              )}
            </span>
            <span className="step-label">{step.label}</span>
          </button>
        );
      })}
    </nav>
  );
}

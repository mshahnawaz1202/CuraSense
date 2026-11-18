import { useLocation, useNavigate } from "react-router-dom";
import {
  Activity,
  Check,
  FlaskConical,
  GitCompare,
  TrendingUp,
} from "lucide-react";
import { useWizard } from "../wizard/WizardContext";

// Add Patient has its own primary tab, and Confirm Details is a review screen
// inside that flow, so neither is repeated in the workflow list.
const WIZARD_STEPS = [
  { number: 3, label: "Recommendation", icon: Activity, path: "/wizard/recommendation" },
  { number: 4, label: "Counterfactual", icon: GitCompare, path: "/wizard/counterfactual" },
  { number: 5, label: "Explanation", icon: FlaskConical, path: "/wizard/explanation" },
  { number: 6, label: "Simulation", icon: TrendingUp, path: "/wizard/simulation" },
];

export default function WizardStepper({ onNavigate }) {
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
          location.pathname === step.path;
        const done = completed.includes(step.number);
        const Icon = step.icon;
        const classes = [
          "wizard-step",
          current ? "wizard-step--current" : "",
          done ? "wizard-step--done" : "",
          "wizard-step--clickable",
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
              navigate(step.path);
              onNavigate?.();
            }}
            aria-current={current ? "step" : undefined}
            title={`Go to ${step.label}`}
          >
            <span className="step-circle">
              {done ? (
                <Check size={15} strokeWidth={2.2} aria-hidden="true" />
              ) : (
                <Icon size={15} strokeWidth={1.8} aria-hidden="true" />
              )}
            </span>
            <span className="step-label">{step.label}</span>
          </button>
        );
      })}
    </nav>
  );
}

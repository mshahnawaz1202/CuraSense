import { Fragment } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  Activity,
  Check,
  CircleCheck,
  FlaskConical,
  GitCompare,
  TrendingUp,
  UserPlus,
} from "lucide-react";
import { useWizard } from "../wizard/WizardContext";

export const WIZARD_STEPS = [
  { number: 1, label: "Add Patient", icon: UserPlus, path: "/wizard/add" },
  { number: 2, label: "Confirm Details", icon: CircleCheck, path: "/wizard/confirm" },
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
    <nav className="wizard-stepper" aria-label="Patient workflow">
      {WIZARD_STEPS.map((step, index) => {
        const current = location.pathname === step.path;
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
          <Fragment key={step.number}>
            {index > 0 && <span className="step-connector" aria-hidden="true" />}
            <button
              type="button"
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
          </Fragment>
        );
      })}
    </nav>
  );
}

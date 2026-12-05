import { useLocation, useNavigate } from "react-router-dom";
import { ChevronRight, Menu, Stethoscope } from "lucide-react";
import { loadSession } from "../auth";
import { displayName, initials } from "../format";

const BREADCRUMBS = {
  "/dashboard": "Dashboard",
  "/profile": "Profile",
  "/profile/reset-password": "Reset Password",
  "/wizard/add": "Add Patient",
  "/wizard/confirm": "Confirm Details",
  "/wizard/recommendation": "Recommendation",
  "/wizard/counterfactual": "Counterfactual",
  "/wizard/explanation": "Explanation",
  "/wizard/simulation": "Simulation",
};

export default function TopBar({ onOpenMenu }) {
  const navigate = useNavigate();
  const location = useLocation();
  const session = loadSession();
  const clinician = session?.clinician ?? null;

  const crumb = BREADCRUMBS[location.pathname] ?? "Dashboard";

  return (
    <header className="topbar">
      <button
        type="button"
        className="menu-button"
        onClick={onOpenMenu}
        aria-label="Open navigation"
      >
        <Menu size={19} aria-hidden="true" />
      </button>

      <nav className="breadcrumb" aria-label="Breadcrumb">
        <span className="breadcrumb-label">Clinical Overview</span>
        <ChevronRight size={12} aria-hidden="true" />
        <span className="breadcrumb-current">{crumb}</span>
      </nav>

      <span className="mode-pill">
        <Stethoscope size={14} aria-hidden="true" />
        Sepsis Decision Support
      </span>

      <div className="topbar-right">
        <button
          type="button"
          className="avatar-button"
          onClick={() => navigate("/profile")}
          aria-label={`Open profile for ${displayName(clinician)}`}
          title="Open profile"
        >
          <span className="avatar" aria-hidden="true">
            {initials(clinician)}
          </span>
        </button>
      </div>
    </header>
  );
}

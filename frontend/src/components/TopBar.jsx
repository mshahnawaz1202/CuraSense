import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ChevronRight, Info, LogOut, Menu } from "lucide-react";
import * as api from "../api";
import { clearSession, loadSession } from "../auth";
import { displayName, initials } from "../format";
import { useWizard } from "../wizard/WizardContext";
import Logo from "./Logo";
import { ConfidenceBadge, SafetyBadge } from "./StatusBadges";

const STATUS_STEPS = new Set([
  "/wizard/counterfactual",
  "/wizard/explanation",
  "/wizard/simulation",
]);

const BREADCRUMBS = {
  "/dashboard": "Dashboard",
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
  const { recommendation } = useWizard();
  const [leaving, setLeaving] = useState(false);
  const session = loadSession();
  const clinician = session?.clinician ?? null;

  const showStatus = STATUS_STEPS.has(location.pathname) && Boolean(recommendation);

  const crumb = BREADCRUMBS[location.pathname] ?? "Dashboard";

  async function handleLogout() {
    setLeaving(true);
    try {
      if (session?.token) await api.logout(session.token);
    } catch {
      // Tokens are stateless: a failed call still means drop the client copy.
    } finally {
      clearSession();
      navigate("/login", { replace: true });
    }
  }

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
      <Logo variant="topbar" to="/dashboard" />

      <nav className="breadcrumb" aria-label="Breadcrumb">
        <span className="breadcrumb-label">Clinical Overview</span>
        <ChevronRight size={12} aria-hidden="true" />
        <span className="breadcrumb-current">{crumb}</span>
      </nav>

      <span className="mode-pill">
        <Info size={13} aria-hidden="true" />
        Clinical Decision Support
      </span>

      <div className="topbar-right">
        {showStatus && (
          <div className="topbar-badges">
            <SafetyBadge recommendation={recommendation} />
            <ConfidenceBadge recommendation={recommendation} />
          </div>
        )}

        <div className="topbar-clinician">
          <span className="avatar" aria-hidden="true">
            {initials(clinician)}
          </span>
          <span className="clinician-name">{displayName(clinician)}</span>
        </div>

        <button
          type="button"
          className="btn btn-ghost btn-sm"
          onClick={handleLogout}
          disabled={leaving}
        >
          <LogOut size={15} aria-hidden="true" />
          {leaving ? "Signing out…" : "Sign out"}
        </button>
      </div>
    </header>
  );
}

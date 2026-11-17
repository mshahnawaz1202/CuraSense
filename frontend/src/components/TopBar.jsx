import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ChevronRight, Info, LogOut, Menu } from "lucide-react";
import * as api from "../api";
import { clearSession, loadSession } from "../auth";
import { displayName, initials } from "../format";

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
  const [leaving, setLeaving] = useState(false);
  const session = loadSession();
  const clinician = session?.clinician ?? null;

  const crumb = BREADCRUMBS[location.pathname] ?? "Dashboard";
  const firstName =
    clinician?.full_name?.trim().split(/\s+/)[0] || displayName(clinician);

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
        <div className="topbar-clinician">
          <span className="avatar" aria-hidden="true">
            {initials(clinician)}
          </span>
          <span className="clinician-meta">
            <span className="clinician-greeting">Welcome,</span>
            <span className="clinician-name">{firstName}</span>
          </span>
        </div>

        <button
          type="button"
          className="logout-button"
          onClick={handleLogout}
          disabled={leaving}
          title={leaving ? "Signing out…" : "Sign out"}
          aria-label={leaving ? "Signing out" : "Sign out"}
        >
          <LogOut
            size={16}
            aria-hidden="true"
            className={leaving ? "spin" : undefined}
          />
        </button>
      </div>
    </header>
  );
}

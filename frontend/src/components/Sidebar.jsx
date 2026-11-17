import { NavLink, useLocation, useNavigate } from "react-router-dom";
import { LayoutGrid, UserPlus } from "lucide-react";
import { useWizard } from "../wizard/WizardContext";
import Logo from "./Logo";
import SidebarGettingStarted from "./SidebarGettingStarted";
import SidebarPatientStats from "./SidebarPatientStats";
import WizardStepper from "./WizardStepper";

export default function Sidebar({ open = false, onNavigate }) {
  const location = useLocation();
  const navigate = useNavigate();
  const { beginNew, patient, draft } = useWizard();
  const inWizard = location.pathname.startsWith("/wizard");
  const inAddPatient = location.pathname === "/wizard/add";

  // An untouched draft has no name yet, so the patient panel would only show
  // placeholders. Offer the step checklist instead.
  const hasPatient = Boolean(
    patient?.full_name || (draft?.full_name ?? "").trim(),
  );

  // A dedicated tab starts a clean draft, so a previous patient never leaks
  // into the next assessment.
  function startNewPatient() {
    beginNew();
    navigate("/wizard/add");
    onNavigate?.();
  }

  return (
    <aside className={`sidebar${open ? " sidebar--open" : ""}`}>
      <div className="sidebar-logo">
        <Logo variant="sidebar" to="/dashboard" />
      </div>
      <nav aria-label="Primary">
        <NavLink
          to="/dashboard"
          onClick={onNavigate}
          className={({ isActive }) =>
            `nav-item${isActive ? " nav-item--active" : ""}`
          }
        >
          <LayoutGrid size={18} aria-hidden="true" />
          <span className="nav-label">Patient Dashboard</span>
        </NavLink>

        <button
          type="button"
          onClick={startNewPatient}
          className={`nav-item${inAddPatient ? " nav-item--active" : ""}`}
        >
          <UserPlus size={18} aria-hidden="true" />
          <span className="nav-label">Add New Patient</span>
        </button>
      </nav>

      <div className="sidebar-divider" aria-hidden="true" />

      <div className="sidebar-workflow">
        <p className="sidebar-label sidebar-label--workflow">Patient Workflow</p>
        <WizardStepper onNavigate={onNavigate} />
      </div>

      {inWizard &&
        (hasPatient ? <SidebarPatientStats /> : <SidebarGettingStarted />)}

      <div className="sidebar-spacer" />

      <section className="evidence-card" aria-label="Clinical use">
        <p className="evidence-title">Clinical Use</p>
        <p className="evidence-meta">
          Decision support only. Every recommendation requires clinician review
          before any change in care.
        </p>
      </section>
    </aside>
  );
}

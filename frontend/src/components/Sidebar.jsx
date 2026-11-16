import { NavLink, useLocation } from "react-router-dom";
import { FileText, LayoutGrid } from "lucide-react";
import { useModelInfo } from "../modelInfo";
import SidebarPatientStats from "./SidebarPatientStats";
import WizardStepper from "./WizardStepper";

export default function Sidebar({ open = false, onNavigate }) {
  const { version } = useModelInfo();
  const location = useLocation();
  const inWizard = location.pathname.startsWith("/wizard");

  return (
    <aside className={`sidebar${open ? " sidebar--open" : ""}`}>
      <p className="sidebar-label">Clinical Navigation</p>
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
      </nav>

      <div className="sidebar-divider" aria-hidden="true" />

      <div className="sidebar-workflow">
        <p className="sidebar-label sidebar-label--workflow">Patient Workflow</p>
        <WizardStepper onNavigate={onNavigate} />
      </div>

      {inWizard && <SidebarPatientStats />}

      <div className="sidebar-spacer" />

      <section className="evidence-card" aria-label="Evidence base">
        <p className="evidence-title">Evidence Base</p>
        <div className="evidence-row">
          <FileText size={14} aria-hidden="true" />
          <span>SSC 2021 Protocol</span>
        </div>
        <div className="evidence-row">
          <FileText size={14} aria-hidden="true" />
          <span>MIMIC-IV Cohort v2.2</span>
        </div>
        <p className="evidence-meta">
          {version ? `Model ${version} · Read Only` : "Model artifact unavailable"}
        </p>
      </section>
    </aside>
  );
}

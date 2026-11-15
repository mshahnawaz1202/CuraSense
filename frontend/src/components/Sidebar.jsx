import { NavLink } from "react-router-dom";
import { FileText, LayoutGrid } from "lucide-react";
import { useModelInfo } from "../modelInfo";

export default function Sidebar() {
  const { version } = useModelInfo();

  return (
    <aside className="sidebar">
      <p className="sidebar-label">Clinical Navigation</p>
      <nav aria-label="Primary">
        <NavLink
          to="/dashboard"
          className={({ isActive }) =>
            `nav-item${isActive ? " nav-item--active" : ""}`
          }
        >
          <LayoutGrid size={18} aria-hidden="true" />
          <span className="nav-label">Patient Dashboard</span>
        </NavLink>
      </nav>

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

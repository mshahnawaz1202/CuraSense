import { ClipboardList } from "lucide-react";

const STEPS = [
  "Add patient details",
  "Confirm the assessment",
  "Generate recommendation",
  "Review alternatives",
];

// Shown in place of the patient panel before a patient exists, so the sidebar
// still helps instead of displaying an empty "Unnamed patient" card.
export default function SidebarGettingStarted() {
  return (
    <section className="sidebar-guide" aria-label="Getting started">
      <div className="sidebar-guide-head">
        <span className="sidebar-guide-icon" aria-hidden="true">
          <ClipboardList size={13} />
        </span>
        <p className="sidebar-guide-title">Getting Started</p>
      </div>

      <p className="sidebar-guide-text">
        A recommendation comes together in a few quick steps.
      </p>

      <ol className="sidebar-guide-steps">
        {STEPS.map((label, index) => (
          <li key={label}>
            <span className="sidebar-guide-step-number">{index + 1}</span>
            <span>{label}</span>
          </li>
        ))}
      </ol>

      <p className="sidebar-guide-hint">Start with Add New Patient above.</p>
    </section>
  );
}

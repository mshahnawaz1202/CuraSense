import { CanvasRoot, CanvasSection, CanvasTitle, CanvasSubtitle, CanvasDivider, CanvasTable, CanvasTableRow, CanvasTableCell, CanvasBadge, CanvasTag, CanvasList, CanvasListItem, CanvasCodeBlock } from "cursor/canvas";

const patientStats = [
  { label: "Total Patients", value: "9", trend: "↑ 3 from yesterday", tone: "teal" },
  { label: "Registered", value: "6 demo patients", tone: "teal" },
  { label: "Assessment Status", value: "All caught up", tone: "teal" },
  { label: "Safety Alerts", value: "0 open alerts", tone: "teal" },
  { label: "Pending Assessments", value: "0 awaiting evaluation", tone: "teal" },
];

const statCards = [
  { title: "Total Patients", value: "9", clickable: true, subtitle: "Registered patients · click to view", tone: "teal", icon: "Users" },
  { title: "Recommendations", value: "12", clickable: false, subtitle: "Generated assessments", tone: "gray" },
  { title: "Safety Alerts", value: "0", clickable: false, subtitle: "No open alerts", tone: "gray" },
  { title: "Pending Assessments", value: "0", clickable: false, subtitle: "Nothing waiting", tone: "gray" },
];

const wizardSteps = [
  { step: 1, title: "Add Patient", subtitle: "Record patient details and bedside values", completed: true, icon: "UserPlus" },
  { step: 2, title: "Confirm Details", subtitle: "Review recorded values before policy run", completed: true, icon: "CheckCircle" },
  { step: 3, title: "Recommendation", subtitle: "Policy action: IV fluid & vasopressor levels", completed: true, icon: "Activity" },
  { step: 4, title: "Counterfactual", subtitle: "25 alternative actions sorted by policy value", completed: false, icon: "GitCompare" },
  { step: 5, title: "Explanation", subtitle: "Feature attribution coming soon", completed: false, icon: "FlaskConical" },
  { step: 6, title: "Simulation", subtitle: "Time-travel care preview", completed: false, icon: "TrendingUp" },
];

const authFlow = [
  { step: "signup", title: "Create Account", fields: ["Full Name (English only)", "Gmail-only email", "Password (8+ chars, letter+number)"], suggestPassword: true },
  { step: "login", title: "Sign In", fields: ["Email", "Password"], eyeToggle: true },
  { step: "reset-password", title: "Reset Password", fields: ["Old Password", "New Password", "Confirm New Password"], lockout: "max 2 attempts/day", successRedirect: "/dashboard" },
];

const tableColumns = [
  { field: "name", mobile: true, desktop: true, label: "Patient", badges: true },
  { field: "bed", mobile: false, desktop: true, label: "Bed", badges: false },
  { field: "mrn", mobile: false, desktop: true, label: "MRN", badges: false },
  { field: "status", mobile: true, desktop: true, label: "Status", badges: true },
  { field: "lastAssessment", mobile: true, desktop: true, label: "Last Assessment", badges: true },
  { field: "actions", mobile: true, desktop: true, label: "Actions", badges: false },
];

const mobileOnly = ["Bed", "MRN", "Demographics", "Sepsis Day / Hour"];
const desktopOnly = ["Name", "Status", "Last Assessment", "View"];

const featureScope = [
  { id: "fs1", title: "Patient Dashboard", description: "View patients with search, bed/status filters, sortable columns, clickable rows, mobile-adaptive table" },
  { id: "fs2", title: "Add New Patient", description: "Prefixed MRN (# + 6 digits), Bed (ICU- + digits), English-only name, numeric sanitization, 6-digit MRN padding" },
  { id: "fs3", title: "Edit Patient Details", description: "Prefilled edit mode; baseline signature comparison: unchanged → reuse existing recommendation; any change → new recommendation; status editable" },
  { id: "fs4", title: "Total Patients Modal", description: "Complete roster independent of table filters; opens as popup; shows editable status and View action for each patient" },
  { id: "fs5", title: "Patient Status Editing", description: "Edit status from table or patient view; color-coded badges; persisted via PATCH /patients/{id}/status; reflects in recommendation baseline" },
  { id: "fs6", title: "Reset Password", description: "Old → New → Confirm flow; max 2 incorrect attempts per calendar day; lockout until next day; exact error 'Password does not match.'; success → Dashboard" },
  { id: "fs7", title: "Profile Management", description: "View clinician details (name, email, member since, ID); avatar navigation; logout on Profile only; verified session badge" },
  { id: "fs8", title: "Signup & Login", description: "Gmail-only validation; password strength (8+ chars, letter+number); Suggest Password with Generate/Use; larger auth inputs; autocomplete attributes" },
  { id: "fs9", title: "Recommendation Workflow", description: "Add patient → Confirm Details → Generate; assessment summary/status editing; notes layout; 'Physiological Trajectory' chart removed" },
];

const guiPolish = [
  { id: "gp1", title: "Larger Input Text (Auth Pages Only)", description: "Increased min-height: 42px, padding: 9px 12px, font-size: 14px on .auth-page .input and .auth-page .password-input" },
  { id: "gp2", title: "Native Autofill Attributes", description: "autocomplete='current-password', 'new-password', 'email', 'name' on all password and form fields; inputMode='email' on email fields" },
  { id: "gp3", title: "Header Pill Rename", description: "Clinical Decision Support → Sepsis Decision Support; removed header Log out; avatar beside Log out; logout only on Profile page" },
  { id: "gp4", title: "Suggest Password Field", description: "On Signup and Reset Password pages; Generate/Use buttons; strong random password; fills both new_password and confirm_password on Use" },
  { id: "gp5", title: "Calm Dashboard Animations", description: "Count-up: 440ms cubic-bezier(0.22, 0.61, 0.36, 1), non-looping; stat-card load: 0.42s fade+translate; hover: 0.18s transform+box-shadow" },
  { id: "gp6", title: "Recommendation Page Improvements", description: "Removed Physiological Trajectory chart; improved content layout/scrolling; assessment summary/status editing and notes layout; no trajectory chart" },
  { id: "gp7", title: "Mobile Table Column Hiding", description: "At max-width: 700px: .col-bed, .col-mrn, .col-demographics, .col-sepsis → display: none; .cell-name → white-space: normal; action column stays at width: 1%" },
  { id: "gp8", title: "Stat-Card Clickability", description: "Only 'Total Patients' stat card is clickable (opens modal); other three stat cards are static with subtle hover animations" },
];

export default function ProjectOverview() {
  return (
    <CanvasRoot>
      <CanvasSection>
        <CanvasTitle>CuraSense — Project Overview & Implementation Status</CanvasTitle>
        <CanvasSubtitle>Dashboard Iteration • GUI Polish • Backend • v8 • React + FastAPI</CanvasSubtitle>
      </CanvasSection>

      <CanvasDivider />

      {/* =============================================================
          PROJECT ARCHITECTURE
          ============================================================= -->
      <CanvasSection>
        <CanvasTitle>Architecture</CanvasTitle>
        <CanvasSubtitle>FastAPI + React • PostgreSQL • Vite • bcrypt + JWT</CanvasSubtitle>

        <CanvasList>
          <CanvasListItem>
            <strong>Frontend:</strong> React + Vite • React Router • ProtectedRoute • WizardProvider • AppShell • TopBar • PatientDashboard • Profile • ResetPassword • Signup • Login • Wizard steps (add/confirm/recommend/counterfactual/explanation/simulation) • Components: PatientTable • PasswordField • SuggestPassword • PatientStatusSelect • SuggestPassword • format.js helpers
          </CanvasListItem>
          <CanvasListItem>
            <strong>Backend:</strong> FastAPI • PostgreSQL • bcrypt (cost 12) • JWT HS256 • Pydantic models • SQL migrations (001-007) • Endpoints: /auth/*, /patients/*, /recommendations/, /dashboard/stats • Dependency: current_clinician token gate
          </CanvasListItem>
          <CanvasListItem>
            <strong>Database:</strong> PostgreSQL curasense_db • Tables: patient, patient_state_record, clinicians • Columns added: patient.status, clinicians.failed_reset_attempts, clinicians.reset_attempt_date, clinicians.pending_email, clinicians.pending_full_name, clinicians.email_otp_*, clinicians.password_reset_otp_*
          </CanvasListItem>
        </CanvasList>
      </CanvasSection>

      <CanvasDivider />

      {/* =============================================================
          FEATURE SCOPE SUMMARY
          ============================================================= -->
      <CanvasSection>
        <CanvasTitle>Feature Scope — 9 Workflows</CanvasTitle>

        <CanvasTable>
          <CanvasTableRow>
            <CanvasTableCell>Use Case</CanvasTableCell>
            <CanvasTableCell>Description</CanvasTableCell>
          </CanvasTableRow>
          {featureScope.map((item) => (
            <CanvasTableRow key={item.id}>
              <CanvasTableCell>
                <CanvasTag>{item.id}</CanvasTag> {item.title}
              </CanvasTableCell>
              <CanvasTableCell>{item.description}</CanvasTableCell>
            </CanvasTableRow>
          ))}
        </CanvasTable>
      </CanvasSection>

      <CanvasDivider />

      {/* =============================================================
          GUI POLISH SCOPE SUMMARY
          ============================================================= -->
      <CanvasSection>
        <CanvasTitle>GUI Polish Scope — 8 Improvements</CanvasTitle>

        <CanvasTable>
          <CanvasTableRow>
            <CanvasTableCell>Polish Item</CanvasTableCell>
            <CanvasTableCell>Description</CanvasTableCell>
          </CanvasTableRow>
          {guiPolish.map((item) => (
            <CanvasTableRow key={item.id}>
              <CanvasTableCell>
                <CanvasTag>{item.id}</CanvasTag> {item.title}
              </CanvasTableCell>
              <CanvasTableCell>{item.description}</CanvasTableCell>
            </CanvasTableRow>
          ))}
        </CanvasTable>
      </CanvasSection>

      <CanvasDivider />

      {/* =============================================================
          KEY IMPLEMENTATIONS
          ============================================================= -->
      <CanvasSection>
        <CanvasTitle>Key Implementations</CanvasTitle>

        <CanvasAccordions>
          <CanvasAccordion>
            <CanvasAccordionButton>MRN Validation</CanvasAccordionButton>
            <CanvasAccordionContent>
              <CanvasSubtitle>fixed # prefix, numeric only, exactly 6 digits, max length 6, inline error if fewer than 6, no spinner arrows</CanvasSubtitle>
            </CanvasAccordionContent>
          </CanvasAccordion>

          <CanvasAccordion>
            <CanvasAccordionButton>Bed Number Validation</CanvasAccordionButton>
            <CanvasAccordionContent>
              <CanvasSubtitle>fixed ICU- prefix, numeric only; reject letters/symbols/spaces</CanvasSubtitle>
            </CanvasAccordionContent>
          </CanvasAccordion>

          <CanvasAccordion>
            <CanvasAccordionButton>Reset Password Daily Lockout</CanvasAccordionButton>
            <CanvasAccordionContent>
              <CanvasSubtitle>max 2 incorrect old-password attempts per calendar day; lockout until next day; exact error 'Password does not match.' on same-password submit; success → Dashboard</CanvasSubtitle>
            </CanvasAccordionContent>
          </CanvasAccordion>

          <CanvasAccordion>
            <CanvasAccordionButton>Mobile Table Columns</CanvasAccordionButton>
            <CanvasAccordionContent>
              <CanvasSubtitle>At max-width: 700px: Bed/MRN/Demographics/Sepsis Day-Hour hidden; only Name/Status/Last Assessment/View visible; action column stays</CanvasSubtitle>
            </CanvasAccordionContent>
          </CanvasAccordion>

          <CanvasAccordion>
            <CanvasAccordionButton>Total Patients Modal</CanvasAccordionButton>
            <CanvasAccordionContent>
              <CanvasSubtitle>Complete roster independent of table filters; opens as popup from stat card; each row has View action and editable status</CanvasSubtitle>
            </CanvasAccordionContent>
          </CanvasAccordion>

          <CanvasAccordion>
            <CanvasAccordionButton>Status Editing</CanvasAccordionButton>
            <CanvasAccordionContent>
              <CanvasSubtitle>Editable from table or patient view; 4 states: Stable/Monitoring/Critical/Discharged; persists via PATCH /patients/{id}/status; baseline for recommendation reuse</CanvasSubtitle>
            </CanvasAccordionContent>
          </CanvasAccordion>

          <CanvasAccordion>
            <CanvasAccordionButton>Wizard Navigation (Top Buttons)</CanvasAccordionButton>
            <CanvasAccordionContent>
              <CanvasSubtitle>Back/Next buttons moved to top of wizard pages via WizardLayout.actionsTop; Confirm Step: 'Save Changes & Generate Recommendation' / 'View Existing Recommendation'</CanvasSubtitle>
            </CanvasAccordionContent>
          </CanvasAccordion>

          <CanvasAccordion>
            <CanvasAccordionButton>Header & Auth Polish</CanvasAccordionButton>
            <CanvasAccordionContent>
              <CanvasSubtitle>Pill: 'Sepsis Decision Support'; avatar beside Log out; header Log out removed; larger auth inputs; Suggest Password; autofill; English-only names; Gmail validation</CanvasSubtitle>
            </CanvasAccordionContent>
          </CanvasAccordion>

          <CanvasAccordion>
            <CanvasAccordionButton>Recommendation Page</CanvasAccordionButton>
            <CanvasAccordionContent>
              <CanvasSubtitle>"Physiological Trajectory" chart removed; improved content layout/scrolling; assessment summary/status editing and notes layout; counterfactual/explanation/simulation steps available</CanvasSubtitle>
            </CanvasAccordionContent>
          </CanvasAccordion>
        </CanvasAccordions>
      </CanvasSection>

      <CanvasDivider />

      {/* =============================================================
          WORKFLOW PATHS
          ============================================================= -->
      <CanvasSection>
        <CanvasTitle>Typical Clinician Workflows</CanvasTitle>

        <CanvasList>
          <CanvasListItem>
            <strong>Start New Assessment</strong>: Dashboard → Add New Patient → Fill MRN/Bed/Name/Info → Confirm Details → Generate Recommendation → View assessment summary
          </CanvasListItem>
          <CanvasListItem>
            <strong>Mid-Workflow Reset</strong>: Navigating to Dashboard from any wizard step clears the visit (wizard.reset())
          </CanvasListItem>
          <CanvasListItem>
            <strong>Edit Existing Patient</strong>: Open patient → Pre-filled Edit Patient Details → Any change → New recommendation; No change → Reuse existing without regenerating
          </CanvasListItem>
          <CanvasListItem>
            <strong>Password Reset</strong>: Profile → Reset Password → Enter Old Password → New Password → Confirm → max 2 attempts/day → success → Dashboard; 3rd attempt → lock until next day
          </CanvasListItem>
          <CanvasListItem>
            <strong>View Patient</strong>: Dashboard row → View → Edit Patient Details prefilled; or Mobile: row's "View" action only
          </CanvasListItem>
          <CanvasListItem>
            <strong>Profile Security</strong>: Avatar → Profile → See clinician details → Reset Password → Log out (on Profile only)
          </CanvasListItem>
        </CanvasList>
      </CanvasSection>

      <CanvasDivider />

      {/* =============================================================
          SESSION INFO
          ============================================================= -->
      <CanvasSection>
        <CanvasTitle>Session Information</CanvasTitle>
        <CanvasSubtitle>Date: December 2026 • Branch: main • Commits: 31+ (original + dashboard iteration)</CanvasSubtitle>
        <CanvasList>
          <CanvasListItem>All feature scope workflows implemented and build-passing</CanvasListItem>
          <CanvasListItem>GUI polish scope implemented and build-passing</CanvasListItem>
          <CanvasListItem>Backend migrations 005 & 007 applied; email OTP flow scaffolded</CanvasListItem>
          <CanvasListItem>npm run lint && npm run build pass cleanly</CanvasListItem>
          <CanvasListItem>Backend python -m compileall -q app passes</CanvasListItem>
        </CanvasList>
      </CanvasSection>
    </CanvasRoot>
  );
}
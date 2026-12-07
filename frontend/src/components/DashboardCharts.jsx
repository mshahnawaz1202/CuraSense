import { patientName } from "../format";
import { PATIENT_STATUSES } from "../patientStatus";
import { assessmentStatus } from "../recommendation";

// Only the closed palette from index.css is used. Teal and amber keep their
// safety meaning; slate-blue and muted tone cover the neutral categories.
const TEAL = "#0F7A6D";
const AMBER = "#C98A2C";
const SLATE = "#4C5B74";
const MUTED = "#9AA6B8";

const ASSESSMENT_COLORS = {
  safe: TEAL,
  flag: AMBER,
  neutral: MUTED,
};

const PATIENT_STATUS_COLORS = {
  Stable: TEAL,
  Monitoring: SLATE,
  Critical: AMBER,
  Discharged: MUTED,
};

// Every metric is shown at once, each with its own unit. They intentionally
// share no axis: heart rate in bpm and creatinine in mg/dL are not comparable
// magnitudes.
const BEDSIDE_METRICS = [
  { key: "map_value", label: "MAP", unit: "mmHg" },
  { key: "heart_rate", label: "Heart Rate", unit: "bpm" },
  { key: "lactate", label: "Lactate", unit: "mmol/L" },
  { key: "urine_output", label: "Urine Output", unit: "mL/hr" },
  { key: "creatinine", label: "Creatinine", unit: "mg/dL" },
];

function assessmentCounts(rows) {
  const counts = { neutral: 0, safe: 0, flag: 0 };
  for (const item of rows) {
    const tone = assessmentStatus(item.latest_recommendation).tone;
    counts[tone] += 1;
  }
  return counts;
}

function patientStatusCounts(rows) {
  const counts = Object.fromEntries(
    PATIENT_STATUSES.map((status) => [status, 0]),
  );
  for (const item of rows) {
    const status = item.patient?.status ?? "Stable";
    counts[status] = (counts[status] ?? 0) + 1;
  }
  return counts;
}

function formatMetric(value) {
  if (value === null || value === undefined || value === "") return "—";
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  return number.toLocaleString("en-US", { maximumFractionDigits: 2 });
}

function CountCard({ title, subtitle, entries, total, emptyText }) {
  return (
    <section className="card chart-card">
      <div className="card-head">
        <div>
          <h2 className="card-title">{title}</h2>
          <p className="card-subtitle">{subtitle}</p>
        </div>
      </div>

      {total === 0 ? (
        <p className="chart-note">{emptyText}</p>
      ) : (
        <div className="kpi-grid">
          {entries.map((entry) => (
            <div className="kpi-card" key={entry.key}>
              <span className="kpi-label">
                <span
                  className="kpi-dot"
                  style={{ background: entry.color }}
                  aria-hidden="true"
                />
                <span>{entry.label}</span>
              </span>
              <span className="kpi-value">{entry.count}</span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

export default function DashboardCharts({ rows }) {
  const patients = rows ?? [];
  const total = patients.length;

  const assessments = assessmentCounts(patients);
  const statuses = patientStatusCounts(patients);

  const assessmentEntries = [
    {
      key: "safe",
      label: "Assessment completed",
      count: assessments.safe,
      color: ASSESSMENT_COLORS.safe,
    },
    {
      key: "flag",
      label: "Safety warning",
      count: assessments.flag,
      color: ASSESSMENT_COLORS.flag,
    },
    {
      key: "neutral",
      label: "Not assessed",
      count: assessments.neutral,
      color: ASSESSMENT_COLORS.neutral,
    },
  ];

  const statusEntries = PATIENT_STATUSES.map((status) => ({
    key: status,
    label: status,
    count: statuses[status] ?? 0,
    color: PATIENT_STATUS_COLORS[status],
  }));

  return (
    <div className="dashboard-charts">
      <CountCard
        title="Assessment Status"
        subtitle="Whether a recommendation has been generated for each patient. This does not reflect the patient's clinical condition."
        entries={assessmentEntries}
        total={total}
        emptyText="No patient records are available yet."
      />

      <CountCard
        title="Patient Status"
        subtitle="The clinician's own clinical judgment for each patient, set and updated manually."
        entries={statusEntries}
        total={total}
        emptyText="No patient records are available yet."
      />

      <section className="card chart-card chart-card--wide">
        <div className="card-head">
          <div>
            <h2 className="card-title">Latest Bedside Values by Patient</h2>
            <p className="card-subtitle">
              Most recent recorded values for every patient, shown together with
              each column's own unit. Missing values appear as —.
            </p>
          </div>
        </div>

        {total === 0 ? (
          <p className="chart-note">
            No patient records are available yet. Values appear after clinical
            measurements are saved.
          </p>
        ) : (
          <div className="bedside-table-scroll" tabIndex={0}>
            <table className="bedside-table">
              <caption className="sr-only">
                Latest bedside values for every patient
              </caption>
              <thead>
                <tr>
                  <th scope="col">Patient</th>
                  {BEDSIDE_METRICS.map((metric) => (
                    <th scope="col" key={metric.key}>
                      {metric.label}
                      <span className="bedside-unit">{metric.unit}</span>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {patients.map((item) => {
                  const name = patientName(item.patient);
                  return (
                    <tr key={item.patient.patient_id}>
                      <th
                        scope="row"
                        className="bedside-patient"
                        title={name}
                      >
                        {name}
                      </th>
                      {BEDSIDE_METRICS.map((metric) => (
                        <td key={metric.key}>
                          {formatMetric(item.latest_state?.[metric.key])}
                        </td>
                      ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

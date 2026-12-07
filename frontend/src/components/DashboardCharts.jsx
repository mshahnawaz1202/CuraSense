import { useState } from "react";
import {
  Bar,
  BarChart,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { patientName } from "../format";
import { PATIENT_STATUSES } from "../patientStatus";
import { assessmentStatus } from "../recommendation";

// Only the closed palette from index.css is used. Slate-blue is reserved for
// secondary measurement series; teal and amber keep their safety meaning.
const TEAL = "#0F7A6D";
const AMBER = "#C98A2C";
const SLATE = "#4C5B74";
const MUTED = "#9AA6B8";
const BORDER = "#1A2233";
const CANVAS = "#F7F8FA";

const ASSESSMENT_COLORS = {
  neutral: MUTED,
  safe: TEAL,
  flag: AMBER,
};

const PATIENT_STATUS_COLORS = {
  Stable: TEAL,
  Monitoring: SLATE,
  Critical: AMBER,
  Discharged: MUTED,
};

const BEDSIDE_METRICS = [
  { key: "lactate", label: "Lactate", unit: "mmol/L" },
  { key: "map_value", label: "MAP", unit: "mmHg" },
  { key: "heart_rate", label: "Heart Rate", unit: "bpm" },
  { key: "urine_output", label: "Urine Output", unit: "mL/hr" },
  { key: "creatinine", label: "Creatinine", unit: "mg/dL" },
];

const tooltipStyle = {
  background: CANVAS,
  border: `1px solid ${BORDER}`,
  borderRadius: 8,
  fontSize: 12,
  color: BORDER,
};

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

function metricSeries(rows, metricKey) {
  return rows
    .filter((item) => item.latest_state?.[metricKey] != null)
    .map((item) => ({
      name: patientName(item.patient),
      value: Number(item.latest_state[metricKey]),
    }))
    .filter((item) => Number.isFinite(item.value))
    .sort((a, b) => b.value - a.value);
}

function DonutCard({
  title,
  subtitle,
  total,
  data,
  legend,
  emptyText,
}) {
  const visible = data.filter((entry) => entry.value > 0);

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
        <div className="donut-layout">
          <div className="donut-chart">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={visible}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={52}
                  outerRadius={74}
                  paddingAngle={2}
                  stroke="none"
                >
                  {visible.map((entry) => (
                    <Cell key={entry.key} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={tooltipStyle}
                  formatter={(value) => [`${value} patients`, ""]}
                />
              </PieChart>
            </ResponsiveContainer>
            <div className="donut-total" aria-hidden="true">
              <span>{total}</span>
              <small>patients</small>
            </div>
          </div>

          <ul className="status-legend">
            {legend.map((entry) => (
              <li className="status-legend-row" key={entry.key}>
                <span
                  className="status-dot"
                  style={{ background: entry.color }}
                  aria-hidden="true"
                />
                <span>{entry.label}</span>
                <span className="status-legend-count">{entry.count}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}

export default function DashboardCharts({ rows }) {
  const patients = rows ?? [];
  const total = patients.length;
  const [metricKey, setMetricKey] = useState(BEDSIDE_METRICS[0].key);
  const metric =
    BEDSIDE_METRICS.find((entry) => entry.key === metricKey) ??
    BEDSIDE_METRICS[0];

  const assessments = assessmentCounts(patients);
  const statuses = patientStatusCounts(patients);

  const assessmentData = [
    { key: "safe", name: "Assessment completed", value: assessments.safe, color: ASSESSMENT_COLORS.safe },
    { key: "flag", name: "Safety warning", value: assessments.flag, color: ASSESSMENT_COLORS.flag },
    { key: "neutral", name: "Not assessed", value: assessments.neutral, color: ASSESSMENT_COLORS.neutral },
  ];

  const statusData = PATIENT_STATUSES.map((status) => ({
    key: status,
    name: status,
    value: statuses[status] ?? 0,
    color: PATIENT_STATUS_COLORS[status],
  }));

  const metricData = metricSeries(patients, metric.key);
  const chartHeight = Math.max(220, metricData.length * 34 + 24);

  return (
    <div className="dashboard-charts">
      <DonutCard
        title="Assessment Status"
        subtitle="Latest safety assessment per registered patient."
        total={total}
        data={assessmentData}
        legend={assessmentData.map((entry) => ({
          key: entry.key,
          label: entry.name,
          color: entry.color,
          count: entry.value,
        }))}
        emptyText="No patient records are available yet."
      />

      <DonutCard
        title="Patient Status"
        subtitle="Clinician-set status for every registered patient."
        total={total}
        data={statusData}
        legend={statusData.map((entry) => ({
          key: entry.key,
          label: entry.name,
          color: entry.color,
          count: entry.value,
        }))}
        emptyText="No patient records are available yet."
      />

      <section className="card chart-card chart-card--wide">
        <div className="card-head">
          <div>
            <h2 className="card-title">Latest Bedside Values by Patient</h2>
            <p className="card-subtitle">
              Most recent recorded {metric.label}, {metric.unit}.
            </p>
          </div>
          <label className="chart-metric">
            <span className="sr-only">Bedside metric</span>
            <select
              className="select chart-metric-select"
              value={metricKey}
              onChange={(event) => setMetricKey(event.target.value)}
              aria-label="Bedside metric"
            >
              {BEDSIDE_METRICS.map((entry) => (
                <option key={entry.key} value={entry.key}>
                  {entry.label}
                </option>
              ))}
            </select>
          </label>
        </div>

        {metricData.length === 0 ? (
          <p className="chart-note">
            No {metric.label} values are recorded yet. They appear after clinical
            measurements are saved.
          </p>
        ) : (
          <div className="chart-scroll">
            <div
              className="chart-wrap chart-wrap--dashboard"
              style={{ height: chartHeight }}
            >
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={metricData}
                  layout="vertical"
                  margin={{ top: 4, right: 20, bottom: 0, left: 4 }}
                >
                  <XAxis
                    type="number"
                    allowDecimals
                    tick={{ fill: SLATE, fontSize: 11 }}
                    axisLine={{ stroke: BORDER, strokeOpacity: 0.25 }}
                    tickLine={false}
                  />
                  <YAxis
                    type="category"
                    dataKey="name"
                    width={150}
                    interval={0}
                    tick={{ fill: SLATE, fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <Tooltip
                    contentStyle={tooltipStyle}
                    formatter={(value) => [
                      `${value} ${metric.unit}`,
                      metric.label,
                    ]}
                    cursor={{ fill: "rgba(76, 91, 116, 0.08)" }}
                  />
                  <Bar
                    dataKey="value"
                    fill={SLATE}
                    radius={[0, 4, 4, 0]}
                    barSize={14}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}

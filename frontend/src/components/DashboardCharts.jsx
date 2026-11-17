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
import { assessmentStatus } from "../recommendation";

// Only the closed palette from index.css is used. Slate-blue is reserved for
// secondary measurement series; teal and amber keep their safety meaning.
const TEAL = "#0F7A6D";
const AMBER = "#C98A2C";
const SLATE = "#4C5B74";
const MUTED = "#9AA6B8";
const BORDER = "#1A2233";
const CANVAS = "#F7F8FA";

const STATUS_COLORS = {
  neutral: MUTED,
  safe: TEAL,
  flag: AMBER,
};

const tooltipStyle = {
  background: CANVAS,
  border: `1px solid ${BORDER}`,
  borderRadius: 8,
  fontSize: 12,
  color: BORDER,
};

function statusCounts(rows) {
  const counts = { neutral: 0, safe: 0, flag: 0 };
  for (const item of rows) {
    const tone = assessmentStatus(item.latest_recommendation).tone;
    counts[tone] += 1;
  }
  return counts;
}

function lactateSeries(rows) {
  return rows
    .filter((item) => item.latest_state?.lactate != null)
    .map((item) => ({
      name: item.patient.full_name ?? `#${item.patient.patient_id}`,
      lactate: Number(item.latest_state.lactate),
    }))
    .sort((a, b) => b.lactate - a.lactate);
}

export default function DashboardCharts({ rows }) {
  const patients = rows ?? [];
  const counts = statusCounts(patients);
  const total = patients.length;

  const statusData = [
    { key: "safe", name: "Assessment completed", value: counts.safe },
    { key: "flag", name: "Safety warning", value: counts.flag },
    { key: "neutral", name: "Not assessed", value: counts.neutral },
  ].filter((entry) => entry.value > 0);

  const lactateData = lactateSeries(patients);

  return (
    <div className="dashboard-charts">
      <section className="card chart-card">
        <div className="card-head">
          <div>
            <h2 className="card-title">Assessment Status</h2>
            <p className="card-subtitle">
              Latest safety assessment per registered patient.
            </p>
          </div>
        </div>

        {total === 0 ? (
          <p className="chart-note">No patient records are available yet.</p>
        ) : (
          <div className="donut-layout">
            <div className="donut-chart">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={statusData}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={52}
                    outerRadius={74}
                    paddingAngle={2}
                    stroke="none"
                  >
                    {statusData.map((entry) => (
                      <Cell
                        key={entry.key}
                        fill={STATUS_COLORS[entry.key]}
                      />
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
              {[
                { key: "safe", label: "Assessment completed" },
                { key: "flag", label: "Safety warning" },
                { key: "neutral", label: "Not assessed" },
              ].map((entry) => (
                <li className="status-legend-row" key={entry.key}>
                  <span
                    className="status-dot"
                    style={{ background: STATUS_COLORS[entry.key] }}
                    aria-hidden="true"
                  />
                  <span>{entry.label}</span>
                  <span className="status-legend-count">
                    {counts[entry.key]}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>

      <section className="card chart-card">
        <div className="card-head">
          <div>
            <h2 className="card-title">Latest Lactate by Patient</h2>
            <p className="card-subtitle">
              Most recent recorded lactate value, mmol/L.
            </p>
          </div>
        </div>

        {lactateData.length === 0 ? (
          <p className="chart-note">
            Lactate values appear after clinical measurements are recorded.
          </p>
        ) : (
          <div className="chart-wrap chart-wrap--dashboard">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={lactateData}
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
                  width={108}
                  tick={{ fill: SLATE, fontSize: 11 }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  contentStyle={tooltipStyle}
                  formatter={(value) => [`${value} mmol/L`, "Lactate"]}
                  cursor={{ fill: "rgba(76, 91, 116, 0.08)" }}
                />
                <Bar
                  dataKey="lactate"
                  fill={SLATE}
                  radius={[0, 4, 4, 0]}
                  barSize={14}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>
    </div>
  );
}

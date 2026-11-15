import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

// Palette values from the design system. Slate-blue is used only for secondary
// chart data; teal marks the primary MAP series.
const TEAL = "#0F7A6D";
const SLATE = "#4C5B74";
const BORDER = "#1A2233";
const CANVAS = "#F7F8FA";

function shortTime(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleTimeString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
  });
}

// MAP and lactate only: patient_state_record stores no fluid-volume series, so
// inventing bars would violate the no-fabricated-data rule.
export default function TrendChart({ history }) {
  const data = (history ?? [])
    .slice()
    .sort((a, b) => new Date(a.timestamp) - new Date(b.timestamp))
    .map((state) => ({
      label: shortTime(state.timestamp),
      map: Number(state.map_value),
      lactate: Number(state.lactate),
    }));

  if (data.length < 2) {
    return (
      <p className="chart-note">
        Trend data will appear after more time steps are recorded.
      </p>
    );
  }

  return (
    <>
      <div className="chart-wrap">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 8, right: 12, bottom: 0, left: -8 }}>
            <CartesianGrid
              stroke={BORDER}
              strokeOpacity={0.1}
              vertical={false}
            />
            <XAxis
              dataKey="label"
              tick={{ fill: SLATE, fontSize: 11 }}
              axisLine={{ stroke: BORDER, strokeOpacity: 0.25 }}
              tickLine={false}
              minTickGap={24}
            />
            <YAxis
              yAxisId="map"
              tick={{ fill: SLATE, fontSize: 11 }}
              axisLine={false}
              tickLine={false}
              width={44}
              label={{
                value: "MAP (mmHg)",
                angle: -90,
                position: "insideLeft",
                fill: SLATE,
                fontSize: 10,
              }}
            />
            <YAxis
              yAxisId="lactate"
              orientation="right"
              tick={{ fill: SLATE, fontSize: 11 }}
              axisLine={false}
              tickLine={false}
              width={40}
              label={{
                value: "Lactate (mmol/L)",
                angle: 90,
                position: "insideRight",
                fill: SLATE,
                fontSize: 10,
              }}
            />
            <Tooltip
              contentStyle={{
                background: CANVAS,
                border: `1px solid ${BORDER}`,
                borderRadius: 8,
                fontSize: 12,
                color: BORDER,
              }}
              labelStyle={{ color: SLATE, fontSize: 11 }}
            />
            <Line
              yAxisId="map"
              type="monotone"
              dataKey="map"
              name="MAP"
              stroke={TEAL}
              strokeWidth={2}
              dot={{ r: 2.5, fill: TEAL, strokeWidth: 0 }}
              activeDot={{ r: 4 }}
            />
            <Line
              yAxisId="lactate"
              type="monotone"
              dataKey="lactate"
              name="Lactate"
              stroke={SLATE}
              strokeWidth={1.75}
              strokeDasharray="5 4"
              dot={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <p className="chart-note">
        MAP (solid, left axis) and lactate (dashed, right axis) from the stored
        time steps. Fluid volumes are not recorded per time step in this build,
        so no fluid series is plotted.
      </p>
    </>
  );
}

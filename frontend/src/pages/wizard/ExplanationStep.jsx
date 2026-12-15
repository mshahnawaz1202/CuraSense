import { useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  ChevronDown,
  FlaskConical,
  MessageSquare,
  Search,
  TrendingDown,
  TrendingUp,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import RequireStep from "../../wizard/RequireStep";
import WizardLayout from "../../wizard/WizardLayout";
import { useWizard } from "../../wizard/WizardContext";
import { explanationState, rankedActions } from "../../recommendation";

const TEAL = "#0F7A6D";
const AMBER = "#C98A2C";
const SLATE = "#4C5B74";
const NAVY = "#121826";
const BORDER = "#1A2233";

// Plain-language labels for the grouped physiological features.
const FRIENDLY_NAMES = {
  map_value: "Blood Pressure (MAP)",
  heart_rate: "Heart Rate",
  lactate: "Blood Lactate",
  urine_output: "Urine Output",
  creatinine: "Creatinine",
};

function friendlyName(item) {
  return FRIENDLY_NAMES[item.feature] ?? item.label ?? item.feature;
}

function ShapTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const row = payload[0].payload;
  const positive = row.value >= 0;
  return (
    <div className="shap-tooltip">
      <div className="shap-tooltip-head">{row.name}</div>
      <p className="shap-tooltip-note">
        Measured {Number(row.rawValue).toFixed(2)}
        {row.unit ? ` ${row.unit}` : ""} &middot; {row.key}
      </p>
      <p className={positive ? "shap-tooltip-pos" : "shap-tooltip-neg"}>
        {positive ? "+" : ""}
        {row.value.toFixed(4)} to policy value
      </p>
    </div>
  );
}

function AxisLabelTick({ x, y, payload, rows }) {
  const row = rows.find((item) => item.name === payload.value);
  return (
    <g transform={`translate(${x},${y})`}>
      <text
        x={-10}
        y={-3}
        textAnchor="end"
        fill={NAVY}
        fontSize={12.5}
        fontWeight={600}
      >
        {payload.value}
      </text>
      <text x={-10} y={12} textAnchor="end" fill={SLATE} fontSize={10.5}>
        {row?.direction}
      </text>
    </g>
  );
}

function ExplanationBody() {
  const navigate = useNavigate();
  const { recommendation, completeStep } = useWizard();
  const explanation = explanationState(recommendation);
  const topAction = rankedActions(recommendation.action_values)[0] ?? null;

  const rows = (explanation?.contributions ?? []).map((item) => {
    const value = Number(item.contribution);
    return {
      key: item.feature,
      name: friendlyName(item),
      direction: value < 0 ? "argues against" : "supports",
      value,
      rawValue: Number(item.value),
      unit: item.unit,
    };
  });
  const maxAbs = Math.max(
    ...rows.map((row) => Math.abs(row.value)),
    1e-9,
  );
  const domain = [-maxAbs * 1.18, maxAbs * 1.18];
  const topDriver = rows[0] ?? null;
  const driverSupports = topDriver ? topDriver.value >= 0 : false;
  const driverColor = driverSupports ? TEAL : AMBER;
  const driverSoft = driverSupports
    ? "color-mix(in srgb, #0F7A6D 10%, transparent)"
    : "color-mix(in srgb, #C98A2C 12%, transparent)";
  const totalImpact = rows.reduce(
    (sum, row) => sum + Math.abs(row.value),
    0,
  );
  const driverShare = topDriver && totalImpact > 0
    ? Math.abs(topDriver.value) / totalImpact
    : 0;
  const driverBarWidth = `${Math.max(5, Math.min(50, driverShare * 50))}%`;

  function handleNext() {
    completeStep(5);
    navigate("/wizard/simulation");
  }

  return (
    <WizardLayout
      icon={FlaskConical}
      title="Explanation"
      subtitle="Why the model favors this option for this patient."
      actionsTop={
        <>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => navigate("/wizard/counterfactual")}
          >
            <ArrowLeft size={15} aria-hidden="true" />
            Back
          </button>
          <div className="wizard-actions-right">
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleNext}
            >
              Next: Run Simulation
              <ArrowRight size={15} aria-hidden="true" />
            </button>
          </div>
        </>
      }
    >
      {!explanation && (
        <div className="preview-banner" role="status">
          <span className="preview-banner-icon" aria-hidden="true">
            <Search size={16} />
          </span>
          <div>
            <strong>
              {recommendation.assessment_status === "legacy"
                ? "Legacy recommendation"
                : "Explanation unavailable"}
            </strong>
            <p>
              {recommendation.assessment_status === "legacy"
                ? "This recommendation was stored before explanations were introduced. Generate a new assessment to see what influenced it."
                : "The explanation could not be produced or loaded. The rest of the assessment is unaffected."}
            </p>
          </div>
        </div>
      )}

      {explanation && topDriver && (
        <section
          className="card card--soft"
          aria-label="Key clinical driver"
          style={{
            marginBottom: 16,
            padding: "22px 24px",
            borderColor: `color-mix(in srgb, ${driverColor} 22%, transparent)`,
            background: `linear-gradient(135deg, ${driverSupports ? "rgba(15,122,109,0.055)" : "rgba(201,138,44,0.065)"} 0%, #fbfcfd 62%)`,
          }}
        >
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              gap: 20,
              flexWrap: "wrap",
            }}
          >
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: 16,
                minWidth: 260,
                flex: "1 1 300px",
              }}
            >
              <span
                aria-hidden="true"
                style={{
                  width: 48,
                  height: 48,
                  borderRadius: 14,
                  display: "grid",
                  placeItems: "center",
                  background: driverSoft,
                  color: driverColor,
                  flex: "0 0 auto",
                }}
              >
                {driverSupports ? (
                  <TrendingUp size={22} />
                ) : (
                  <TrendingDown size={22} />
                )}
              </span>
              <div>
                <p className="eyebrow" style={{ marginBottom: 4 }}>
                  Key clinical driver
                </p>
                <p
                  style={{
                    margin: 0,
                    fontSize: 21,
                    fontWeight: 700,
                    lineHeight: 1.2,
                    color: NAVY,
                  }}
                >
                  {topDriver.name}
                </p>
                <p
                  style={{
                    margin: "5px 0 0",
                    fontSize: 13,
                    fontWeight: 600,
                    color: driverColor,
                  }}
                >
                  {driverSupports
                    ? "Supports this recommendation"
                    : "Argues against this recommendation"}
                  <span style={{ color: SLATE, fontWeight: 400 }}>
                    {" "}
                    &middot; measured {topDriver.rawValue.toFixed(2)}
                    {topDriver.unit ? ` ${topDriver.unit}` : ""}
                  </span>
                </p>
              </div>
            </div>

            <div style={{ textAlign: "right", minWidth: 148 }}>
              <p className="eyebrow" style={{ marginBottom: 2 }}>
                Impact on policy value
              </p>
              <p
                style={{
                  margin: 0,
                  fontSize: 32,
                  fontWeight: 700,
                  lineHeight: 1.05,
                  letterSpacing: "-0.02em",
                  color: driverColor,
                  fontVariantNumeric: "tabular-nums",
                }}
              >
                {topDriver.value > 0 ? "+" : ""}
                {topDriver.value.toFixed(3)}
              </p>
              <p style={{ margin: "3px 0 0", fontSize: 11.5, color: SLATE }}>
                {Math.round(driverShare * 100)}% of total influence &middot;{" "}
                {rows.length} factors
              </p>
            </div>
          </div>

          <div style={{ marginTop: 16 }}>
            <div
              style={{
                position: "relative",
                height: 8,
                borderRadius: 999,
                background: "rgba(18, 24, 38, 0.06)",
                overflow: "hidden",
              }}
            >
              <span
                aria-hidden="true"
                style={{
                  position: "absolute",
                  top: 0,
                  bottom: 0,
                  left: "50%",
                  width: 1,
                  background: "rgba(18, 24, 38, 0.14)",
                }}
              />
              <span
                style={{
                  position: "absolute",
                  top: 0,
                  bottom: 0,
                  left: driverSupports ? "50%" : undefined,
                  right: driverSupports ? undefined : "50%",
                  width: driverBarWidth,
                  background: driverColor,
                  borderRadius: 999,
                }}
              />
            </div>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                marginTop: 5,
                fontSize: 10.5,
                color: SLATE,
              }}
            >
              <span>Argues against</span>
              <span>Supports</span>
            </div>
          </div>
        </section>
      )}

      <section className="card card--soft">
        <div className="card-head">
          <div>
            <h2 className="card-title">What influenced this recommendation</h2>
            <p className="card-subtitle">
              How each physiological factor pushes the selected action&apos;s
              value up or down.
            </p>
          </div>
          <span className="tag">Feature breakdown</span>
        </div>

        {explanation ? (
          <>
            <div className="shap-chart" style={{ height: Math.max(230, rows.length * 62) }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={rows}
                  layout="vertical"
                  margin={{ top: 6, right: 28, bottom: 6, left: 8 }}
                  barCategoryGap={20}
                >
                  <CartesianGrid
                    stroke={BORDER}
                    strokeOpacity={0.06}
                    horizontal={false}
                  />
                  <XAxis
                    type="number"
                    domain={domain}
                    tickFormatter={(value) => Number(value).toFixed(2)}
                    tick={{ fill: SLATE, fontSize: 11 }}
                    axisLine={{ stroke: BORDER, strokeOpacity: 0.2 }}
                    tickLine={false}
                  />
                  <YAxis
                    type="category"
                    dataKey="name"
                    width={172}
                    axisLine={false}
                    tickLine={false}
                    tick={(props) => <AxisLabelTick {...props} rows={rows} />}
                  />
                  <Tooltip
                    content={<ShapTooltip />}
                    cursor={{ fill: "rgba(18, 24, 38, 0.04)" }}
                  />
                  <ReferenceLine x={0} stroke={BORDER} strokeOpacity={0.35} />
                  <Bar dataKey="value" radius={[4, 4, 4, 4]} isAnimationActive={false}>
                    {rows.map((row) => (
                      <Cell
                        key={row.key}
                        fill={row.value < 0 ? AMBER : TEAL}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>

            <div className="shap-chart-legend" aria-label="Chart legend">
              <span className="shap-legend-item">
                <span className="shap-swatch shap-swatch--pos" aria-hidden="true" />
                Supports the selected action
              </span>
              <span className="shap-legend-item">
                <span className="shap-swatch shap-swatch--neg" aria-hidden="true" />
                Argues against the selected action
              </span>
            </div>

            <details className="tech-drawer tech-drawer--inline">
              <summary className="tech-drawer-summary">
                <span className="tech-drawer-label">Technical details</span>
                <ChevronDown
                  size={16}
                  className="tech-drawer-chevron"
                  aria-hidden="true"
                />
              </summary>
              <div className="tech-drawer-body">
                <dl className="assessment-grid">
                  <div className="assessment-item">
                    <dt className="eyebrow">Base value</dt>
                    <dd>{Number(explanation.baseValue).toFixed(4)}</dd>
                  </div>
                  <div className="assessment-item">
                    <dt className="eyebrow">Model output</dt>
                    <dd>{Number(explanation.modelOutput).toFixed(4)}</dd>
                  </div>
                  <div className="assessment-item">
                    <dt className="eyebrow">Method</dt>
                    <dd>{explanation.method}</dd>
                  </div>
                  <div className="assessment-item">
                    <dt className="eyebrow">Additivity error</dt>
                    <dd>{Number(explanation.checksumError).toExponential(2)}</dd>
                  </div>
                </dl>
                <p className="card-subtitle">
                  {explanation.temporalAggregation} The contributions sum to the
                  difference between the observed window and the stored
                  background, within the additivity error above.
                </p>
              </div>
            </details>
          </>
        ) : (
          <div className="preview-panel">
            <span className="preview-illustration" aria-hidden="true">
              <Search size={26} />
            </span>
            <h3 className="preview-title">No stored attribution</h3>
            <p className="preview-text">
              The selected action and its values are still shown below. A new
              assessment will include the explanation.
            </p>
          </div>
        )}
      </section>

      <section className="card card--soft">
        <div className="card-head">
          <h2 className="card-title">What is known</h2>
        </div>

        <div className="known-hero">
          <div>
            <p className="eyebrow">Selected action</p>
            <p className="known-action">{recommendation.action_label}</p>
            <p className="known-levels">
              <span className="level-pill level-pill--iv">
                IV {recommendation.iv_fluid_level}
              </span>
              <span className="level-pill level-pill--vaso">
                Vaso {recommendation.vasopressor_level}
              </span>
            </p>
          </div>

          {topAction && (
            <div className="known-value">
              <p className="eyebrow">Top estimated value</p>
              <p className="known-value-number">
                {topAction.value.toFixed(4)}
              </p>
              <p className="known-value-label">Action {topAction.label}</p>
            </div>
          )}
        </div>

        <div className="feedback-row">
          <button type="button" className="btn btn-secondary" disabled>
            <MessageSquare size={15} aria-hidden="true" />
            Feedback not part of this release
          </button>
        </div>
      </section>
    </WizardLayout>
  );
}

export default function ExplanationStep() {
  return (
    <RequireStep step={5} title="Explanation" icon={FlaskConical}>
      <ExplanationBody />
    </RequireStep>
  );
}

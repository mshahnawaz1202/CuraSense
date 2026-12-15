import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  ChevronDown,
  FlaskConical,
  Play,
  RefreshCw,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import RequireStep from "../../wizard/RequireStep";
import WizardLayout from "../../wizard/WizardLayout";
import { useWizard } from "../../wizard/WizardContext";
import { clearSession, loadSession } from "../../auth";
import * as api from "../../api";

const STEP_OPTIONS = [1, 2, 3, 4, 5, 6, 8, 12];

// Closed design palette: teal and amber keep their semantic safety meaning.
const TEAL = "#0F7A6D";
const AMBER = "#C98A2C";
const BLUE = "#2563EB";
const VIOLET = "#6D5BD0";
const SLATE = "#4C5B74";
const BORDER = "#1A2233";

// Each series is min-max normalized to 0-100% across the visible horizon so
// four vitals with different units share one timeline.
// Distinct color + dash pattern per measurement so overlapping normalized
// trajectories stay readable on the single combined chart.
const SERIES = [
  { key: "map", rawKey: "mapValue", label: "MAP", unit: "mmHg", color: TEAL, dash: undefined },
  { key: "hr", rawKey: "hrValue", label: "Heart Rate", unit: "bpm", color: BLUE, dash: "7 4" },
  { key: "lactate", rawKey: "lactateValue", label: "Lactate", unit: "mmol/L", color: AMBER, dash: "2 4" },
  { key: "urine", rawKey: "urineValue", label: "Urine Output", unit: "mL/hr", color: VIOLET, dash: "10 3 2 3" },
];

function metric(value, digits = 2) {
  return typeof value === "number" ? value.toFixed(digits) : "\u2014";
}

function stepIsFlagged(step) {
  return step.safety_status === "flagged" || Boolean(step.is_ood);
}

function SimTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const row = payload[0].payload;
  const flagged = row.safety_status === "flagged";
  return (
    <div className="sim-tooltip">
      <div className="sim-tooltip-head">Hour +{row.step_number}</div>
      <ul>
        <li>
          <span>MAP</span>
          <strong>{metric(row.mapValue, 1)} mmHg</strong>
        </li>
        <li>
          <span>Heart rate</span>
          <strong>{metric(row.hrValue, 1)} bpm</strong>
        </li>
        <li>
          <span>Lactate</span>
          <strong>{metric(row.lactateValue, 2)} mmol/L</strong>
        </li>
        <li>
          <span>Urine output</span>
          <strong>{metric(row.urineValue, 1)} mL/hr</strong>
        </li>
      </ul>
      <div className="sim-tooltip-foot">
        <span>
          {row.action_label} &middot; IV {row.iv_fluid_level} &middot; Vaso{" "}
          {row.vasopressor_level}
        </span>
        <span className={flagged ? "sim-tooltip-flag" : "sim-tooltip-safe"}>
          {flagged
            ? "Safety flagged"
            : row.is_ood
              ? "OOD"
              : row.safety_status === "unavailable"
                ? "No baseline"
                : "Safe"}
        </span>
      </div>
    </div>
  );
}

function TreatmentTimeline({ steps }) {
  return (
    <div className="sim-timeline" role="list" aria-label="Treatment by hour">
      {steps.map((step) => {
        const flagged = step.safety_status === "flagged";
        const ood = Boolean(step.is_ood);
        const unavailable =
          !flagged && !ood && step.safety_status === "unavailable";
        const markerTone = flagged || ood ? "flag" : unavailable ? "neutral" : "safe";
        return (
          <div
            key={step.step_number}
            className={`sim-step${flagged ? " sim-step--flag" : ""}`}
            role="listitem"
          >
            <span className="sim-step-hour">+{step.step_number}h</span>
            <div className="sim-step-pills">
              <span className="level-pill level-pill--iv">
                IV {step.iv_fluid_level}
              </span>
              <span className="level-pill level-pill--vaso">
                Vaso {step.vasopressor_level}
              </span>
            </div>
            <span className="sim-step-action">{step.action_label}</span>
            <span
              className={`sim-marker sim-marker--${markerTone}`}
              style={unavailable ? { color: SLATE } : undefined}
            >
              <span
                className="sim-marker-dot"
                style={unavailable ? { background: SLATE } : undefined}
                aria-hidden="true"
              />
              {flagged ? "Flagged" : ood ? "OOD" : unavailable ? "No baseline" : "Safe"}
            </span>
          </div>
        );
      })}
    </div>
  );
}

function SimulationBody() {
  const navigate = useNavigate();
  const { recommendation, stateId, reset } = useWizard();
  const effectiveStateId = recommendation?.state_id ?? stateId;

  const [steps, setSteps] = useState(6);
  const [simulation, setSimulation] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [evaluation, setEvaluation] = useState(null);

  const loadLatest = useCallback(async () => {
    if (!effectiveStateId) return;
    const token = loadSession()?.token;
    if (!token) return;
    try {
      const result = await api.getLatestSimulation(effectiveStateId, token);
      setSimulation(result);
      setSteps(result.steps_requested);
    } catch (failure) {
      if (failure.status === 401) {
        clearSession();
        navigate("/login", { replace: true, state: { expired: true } });
        return;
      }
      if (failure.status !== 404) setError(api.errorText(failure));
    }
  }, [effectiveStateId, navigate]);

  useEffect(() => {
    let cancelled = false;
    async function restoreLatest() {
      if (!effectiveStateId) return;
      const token = loadSession()?.token;
      if (!token) return;
      try {
        const result = await api.getLatestSimulation(effectiveStateId, token);
        if (cancelled) return;
        setSimulation(result);
        setSteps(result.steps_requested);
      } catch (failure) {
        if (cancelled) return;
        if (failure.status === 401) {
          clearSession();
          navigate("/login", { replace: true, state: { expired: true } });
          return;
        }
        if (failure.status !== 404) setError(api.errorText(failure));
      }
    }
    restoreLatest();
    return () => {
      cancelled = true;
    };
  }, [effectiveStateId, navigate]);

  useEffect(() => {
    const token = loadSession()?.token;
    if (!token) return;
    const version = recommendation?.model_version;
    api
      .getEvaluations(token, version)
      .then((rows) => setEvaluation(rows?.[0] ?? null))
      .catch(() => setEvaluation(null));
  }, [recommendation?.model_version]);

  async function runSimulation() {
    if (!effectiveStateId) {
      setError("No stored patient state is available for this recommendation.");
      return;
    }
    const token = loadSession()?.token;
    if (!token) {
      clearSession();
      navigate("/login", { replace: true, state: { expired: true } });
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const result = await api.createSimulation(effectiveStateId, steps, token);
      setSimulation(result);
    } catch (failure) {
      if (failure.status === 401) {
        clearSession();
        navigate("/login", { replace: true, state: { expired: true } });
        return;
      }
      setError(api.errorText(failure));
    } finally {
      setLoading(false);
    }
  }

  function handleFinish() {
    reset();
    navigate("/dashboard");
  }

  const rawRows = (simulation?.steps ?? []).map((step) => ({
    ...step,
    mapValue: Number(step.map_value),
    hrValue: Number(step.heart_rate),
    lactateValue: Number(step.lactate),
    urineValue: Number(step.urine_output),
  }));

  function normalize(rawKey) {
    const values = rawRows.map((row) => row[rawKey]);
    const min = Math.min(...values);
    const max = Math.max(...values);
    return rawRows.map((row) =>
      max === min ? 50 : ((row[rawKey] - min) / (max - min)) * 100,
    );
  }

  const normalized = {};
  for (const series of SERIES) {
    normalized[series.key] = normalize(series.rawKey);
  }
  const chartData = rawRows.map((row, index) => ({
    ...row,
    hour: `+${row.step_number}h`,
    map: normalized.map[index],
    hr: normalized.hr[index],
    lactate: normalized.lactate[index],
    urine: normalized.urine[index],
  }));
  const lastStep = chartData[chartData.length - 1] ?? null;

  return (
    <WizardLayout
      icon={TrendingUp}
      title="Simulation"
      subtitle="Projected hourly course under the recommended treatment."
      actionsTop={
        <>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => navigate("/wizard/explanation")}
          >
            <ArrowLeft size={15} aria-hidden="true" />
            Back
          </button>
          <div className="wizard-actions-right">
            <button
              type="button"
              className="btn btn-primary"
              onClick={handleFinish}
            >
              Finish &amp; Return to Dashboard
            </button>
          </div>
        </>
      }
    >
      <section className="card card--soft">
        <div className="card-head">
          <div>
            <h2 className="card-title">Hourly forecast</h2>
            <p className="card-subtitle">
              Choose a horizon, then run or reload the stored forecast.
            </p>
          </div>
          <span className="tag">Model-based</span>
        </div>

        <div className="sim-controls">
          <label className="field">
            <span className="field-label">Hours</span>
            <select
              className="input"
              value={steps}
              onChange={(event) => setSteps(Number(event.target.value))}
              disabled={loading}
            >
              {STEP_OPTIONS.map((option) => (
                <option key={option} value={option}>
                  {option} {option === 1 ? "hour" : "hours"}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            className="btn btn-primary"
            onClick={runSimulation}
            disabled={loading}
          >
            {loading ? (
              <>
                <RefreshCw size={15} aria-hidden="true" /> Running…
              </>
            ) : (
              <>
                <Play size={15} aria-hidden="true" /> Run simulation
              </>
            )}
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={loadLatest}
            disabled={loading}
          >
            <RefreshCw size={15} aria-hidden="true" /> Reload stored run
          </button>
        </div>

        {error && <p className="inline-error">{error}</p>}

        {simulation && (
          <>
            <div className="sim-meta">
              <span
                className={`badge ${
                  simulation.status === "complete"
                    ? "badge--safe"
                    : "badge--flag"
                }`}
              >
                {simulation.status}
              </span>
              <span className="badge badge--neutral">
                {simulation.steps.length} hours
              </span>
              <span className="badge badge--neutral">
                Run {simulation.simulation_id}
              </span>
            </div>

            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                gap: "10px 18px",
                margin: "2px 0 10px",
              }}
              aria-label="Trajectory legend"
            >
              {SERIES.map((series) => (
                <span
                  key={series.key}
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 7,
                    fontSize: 12,
                    color: SLATE,
                  }}
                >
                  <span
                    aria-hidden="true"
                    style={{
                      width: 18,
                      height: 3,
                      borderRadius: 999,
                      background: series.color,
                      display: "inline-block",
                    }}
                  />
                  <span style={{ color: "#121826", fontWeight: 600 }}>
                    {series.label}
                  </span>
                  <span>
                    {lastStep
                      ? `${metric(lastStep[series.rawKey], series.key === "lactate" ? 2 : 1)} ${series.unit}`
                      : series.unit}
                  </span>
                </span>
              ))}
            </div>

            <figure
              className="sim-chart"
              style={{ marginBottom: 8, padding: "16px 18px 10px" }}
            >
              <div style={{ width: "100%", height: 320 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={chartData}
                    margin={{ top: 12, right: 18, bottom: 4, left: -8 }}
                  >
                    <CartesianGrid
                      stroke={BORDER}
                      strokeOpacity={0.08}
                      vertical={false}
                    />
                    {chartData.map((row) => (
                      <ReferenceArea
                        key={`zone-${row.step_number}`}
                        x1={row.step_number - 0.42}
                        x2={row.step_number + 0.42}
                        y1={0}
                        y2={100}
                        fill={stepIsFlagged(row) ? AMBER : TEAL}
                        fillOpacity={stepIsFlagged(row) ? 0.13 : 0.045}
                        stroke="none"
                      />
                    ))}
                    <XAxis
                      type="number"
                      dataKey="step_number"
                      domain={[
                        Math.min(...chartData.map((row) => row.step_number)) - 0.5,
                        Math.max(...chartData.map((row) => row.step_number)) + 0.5,
                      ]}
                      ticks={chartData.map((row) => row.step_number)}
                      tickFormatter={(value) => `+${value}h`}
                      tick={{ fill: SLATE, fontSize: 11 }}
                      axisLine={{ stroke: BORDER, strokeOpacity: 0.2 }}
                      tickLine={false}
                    />
                    <YAxis
                      domain={[0, 100]}
                      ticks={[0, 25, 50, 75, 100]}
                      tickFormatter={(value) => `${value}%`}
                      tick={{ fill: SLATE, fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                      width={46}
                    />
                    <Tooltip
                      content={<SimTooltip />}
                      cursor={{ stroke: BORDER, strokeOpacity: 0.15 }}
                    />
                    {SERIES.map((series) => (
                      <Line
                        key={series.key}
                        type="monotone"
                        dataKey={series.key}
                        name={series.label}
                        stroke={series.color}
                        strokeWidth={2.6}
                        strokeDasharray={series.dash}
                        dot={{ r: 3, fill: series.color, stroke: "#fff", strokeWidth: 1 }}
                        activeDot={{ r: 5, fill: series.color, stroke: "#fff", strokeWidth: 1.5 }}
                        isAnimationActive={false}
                      />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </figure>

            <div className="sim-legend" aria-label="Chart legend">
              <span className="sim-legend-item">
                <span className="sim-marker-dot sim-marker-dot--safe" />
                Within safety limits
              </span>
              <span className="sim-legend-item">
                <span className="sim-marker-dot sim-marker-dot--flag" />
                Safety flagged / OOD hour
              </span>
              <span className="sim-legend-item">
                Each line is scaled to its own 0&ndash;100% range over the
                horizon; hover for actual values.
              </span>
            </div>

            <h3 className="sim-timeline-title">Treatment by hour</h3>
            <TreatmentTimeline steps={simulation.steps} />

            {simulation.steps.some((step) => step.safety_reason) && (
              <ul className="sim-notes">
                {simulation.steps
                  .filter((step) => step.safety_reason)
                  .map((step) => (
                    <li key={step.step_number}>
                      Hour +{step.step_number}: {step.safety_reason}
                    </li>
                  ))}
              </ul>
            )}

            {simulation.error && (
              <p className="inline-error">{simulation.error}</p>
            )}
          </>
        )}

        {!simulation && !loading && !error && (
          <div className="preview-panel preview-panel--sim">
            <span
              className="preview-illustration preview-illustration--sim"
              aria-hidden="true"
            >
              <Sparkles size={26} />
            </span>
            <h3 className="preview-title">No stored rollout yet</h3>
            <p className="preview-text">
              Choose a horizon and run the simulation. The run is saved, so
              returning to this screen reloads the same rollout.
            </p>
          </div>
        )}
      </section>

      <details className="tech-drawer">
        <summary className="tech-drawer-summary">
          <span className="tech-drawer-label">
            <FlaskConical size={16} aria-hidden="true" />
            Technical Model Details
          </span>
          <ChevronDown
            size={16}
            className="tech-drawer-chevron"
            aria-hidden="true"
          />
        </summary>

        <div className="tech-drawer-body">
          {simulation && (
            <div className="tech-section">
              <div className="sim-meta">
                <span className="badge badge--neutral">
                  Model {simulation.model_version}
                </span>
                <span className="badge badge--neutral">
                  Transition {simulation.transition_version}
                </span>
              </div>
              <p className="card-subtitle">
                {simulation.interpretation_limit}
              </p>
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Hour</th>
                      <th>MAP</th>
                      <th>HR</th>
                      <th>Lactate</th>
                      <th>Urine</th>
                      <th>Creatinine</th>
                      <th>Action</th>
                      <th>IV</th>
                      <th>Vaso</th>
                      <th>Confidence</th>
                    </tr>
                  </thead>
                  <tbody>
                    {simulation.steps.map((step) => (
                      <tr key={step.step_number}>
                        <td>+{step.step_number}h</td>
                        <td>{metric(step.map_value, 1)}</td>
                        <td>{metric(step.heart_rate, 1)}</td>
                        <td>{metric(step.lactate, 2)}</td>
                        <td>{metric(step.urine_output, 1)}</td>
                        <td>{metric(step.creatinine, 2)}</td>
                        <td className="cell-strong">{step.action_label}</td>
                        <td>{step.iv_fluid_level}</td>
                        <td>{step.vasopressor_level}</td>
                        <td>{Math.round(step.confidence_score * 100)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <div className="tech-section">
            <h3 className="tech-section-title">Offline evaluation</h3>
            {evaluation ? (
              <>
                <div className="sim-meta">
                  <span
                    className={`badge ${
                      evaluation.status === "complete"
                        ? "badge--safe"
                        : "badge--flag"
                    }`}
                  >
                    {evaluation.status.replace("_", " ")}
                  </span>
                  <span className="badge badge--neutral">
                    Split {evaluation.split_id}
                  </span>
                  <span className="badge badge--neutral">
                    Evaluator {evaluation.evaluator_version}
                  </span>
                </div>
                <dl className="assessment-grid">
                  <div className="assessment-item">
                    <dt className="eyebrow">WIS value</dt>
                    <dd>{metric(evaluation.metrics?.wis?.value, 4)}</dd>
                  </div>
                  <div className="assessment-item">
                    <dt className="eyebrow">ESS fraction</dt>
                    <dd>
                      {metric(evaluation.metrics?.wis?.ess_fraction * 100, 2)}%
                    </dd>
                  </div>
                  <div className="assessment-item">
                    <dt className="eyebrow">Behaviour agreement</dt>
                    <dd>
                      {metric(
                        evaluation.metrics?.deterministic_match
                          ?.agreement_rate * 100,
                        2,
                      )}
                      %
                    </dd>
                  </div>
                  <div className="assessment-item">
                    <dt className="eyebrow">OOD rate (test)</dt>
                    <dd>
                      {metric(evaluation.metrics?.shift?.ood_fraction * 100, 2)}%
                    </dd>
                  </div>
                  <div className="assessment-item">
                    <dt className="eyebrow">Safety flags</dt>
                    <dd>
                      {metric(
                        evaluation.metrics?.safety?.flagged_fraction * 100,
                        2,
                      )}
                      %
                    </dd>
                  </div>
                  <div className="assessment-item">
                    <dt className="eyebrow">Noise stability</dt>
                    <dd>
                      {metric(
                        evaluation.metrics?.robustness?.action_stability_noise *
                          100,
                        2,
                      )}
                      %
                    </dd>
                  </div>
                </dl>
                <p className="card-subtitle">{evaluation.limitations}</p>
              </>
            ) : (
              <p className="card-subtitle">
                No stored evaluation run was returned for this model version.
              </p>
            )}
          </div>
        </div>
      </details>
    </WizardLayout>
  );
}

export default function SimulationStep() {
  return (
    <RequireStep step={6} title="Simulation" icon={TrendingUp}>
      <SimulationBody />
    </RequireStep>
  );
}

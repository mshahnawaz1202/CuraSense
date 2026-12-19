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
const CORAL = "#D64550";
const SLATE = "#4C5B74";
const BORDER = "#1A2233";

// Each vital is plotted with its own units and a clearly distinct color, so
// measurements such as heart rate and urine output can never be confused even
// when they move in the same direction.
const SERIES = [
  { key: "map", rawKey: "mapValue", label: "MAP", unit: "mmHg", digits: 1, color: TEAL },
  { key: "hr", rawKey: "hrValue", label: "Heart Rate", unit: "bpm", digits: 1, color: CORAL },
  { key: "lactate", rawKey: "lactateValue", label: "Lactate", unit: "mmol/L", digits: 2, color: AMBER },
  { key: "urine", rawKey: "urineValue", label: "Urine Output", unit: "mL/hr", digits: 1, color: BLUE },
];

function metric(value, digits = 2) {
  return typeof value === "number" && Number.isFinite(value)
    ? value.toFixed(digits)
    : "\u2014";
}

function stepIsFlagged(step) {
  return step.safety_status === "flagged" || Boolean(step.is_ood);
}

function MetricTooltip({ active, payload, series }) {
  if (!active || !payload?.length) return null;
  const row = payload[0].payload;
  return (
    <div className="sim-tooltip">
      <div className="sim-tooltip-head">Hour +{row.step_number}</div>
      <ul>
        <li>
          <span>{series.label}</span>
          <strong>
            {metric(Number(payload[0].value), series.digits)} {series.unit}
          </strong>
        </li>
      </ul>
      <div className="sim-tooltip-foot">
        <span>
          {row.action_label} &middot; IV {row.iv_fluid_level} &middot; Vaso{" "}
          {row.vasopressor_level}
        </span>
        <span
          className={
            stepIsFlagged(row) ? "sim-tooltip-flag" : "sim-tooltip-safe"
          }
        >
          {row.safety_status === "flagged"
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

function seriesDomain(rows, rawKey) {
  const values = rows
    .map((row) => Number(row[rawKey]))
    .filter((value) => Number.isFinite(value));
  if (values.length === 0) return [0, 1];
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || Math.max(Math.abs(max) * 0.1, 1);
  return [min - span * 0.18, max + span * 0.18];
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
  const lastStep = rawRows[rawRows.length - 1] ?? null;
  const stepNumbers = rawRows.map((row) => row.step_number);
  const xDomain =
    stepNumbers.length > 0
      ? [
          Math.min(...stepNumbers) - 0.5,
          Math.max(...stepNumbers) + 0.5,
        ]
      : [0, 1];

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
              <span className="meta-text">
                {simulation.steps.length} hours
              </span>
              <span className="meta-text">
                Run {simulation.simulation_id}
              </span>
            </div>

            <div className="sim-chart-grid">
              {SERIES.map((series) => {
                const domain = seriesDomain(rawRows, series.rawKey);
                return (
                  <figure className="sim-chart" key={series.key}>
                    <figcaption className="sim-chart-head">
                      <span
                        className="sim-chart-swatch"
                        style={{ background: series.color }}
                        aria-hidden="true"
                      />
                      <span className="sim-chart-name">{series.label}</span>
                      <span className="sim-chart-unit">
                        {lastStep
                          ? `${metric(Number(lastStep[series.rawKey]), series.digits)} ${series.unit}`
                          : series.unit}
                      </span>
                    </figcaption>
                    <div className="sim-chart-body">
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart
                          data={rawRows}
                          margin={{ top: 8, right: 14, bottom: 0, left: -10 }}
                        >
                          <CartesianGrid
                            stroke={BORDER}
                            strokeOpacity={0.08}
                            vertical={false}
                          />
                          {rawRows
                            .filter((row) => stepIsFlagged(row))
                            .map((row) => (
                              <ReferenceArea
                                key={`zone-${row.step_number}`}
                                x1={row.step_number - 0.42}
                                x2={row.step_number + 0.42}
                                y1={domain[0]}
                                y2={domain[1]}
                                fill={AMBER}
                                fillOpacity={0.14}
                                stroke="none"
                              />
                            ))}
                          <XAxis
                            type="number"
                            dataKey="step_number"
                            domain={xDomain}
                            ticks={stepNumbers}
                            tickFormatter={(value) => `+${value}h`}
                            tick={{ fill: SLATE, fontSize: 11 }}
                            axisLine={{ stroke: BORDER, strokeOpacity: 0.2 }}
                            tickLine={false}
                          />
                          <YAxis
                            domain={domain}
                            tick={{ fill: SLATE, fontSize: 11 }}
                            tickFormatter={(value) =>
                              metric(Number(value), series.digits)
                            }
                            axisLine={false}
                            tickLine={false}
                            width={52}
                          />
                          <Tooltip
                            content={<MetricTooltip series={series} />}
                            cursor={{ stroke: BORDER, strokeOpacity: 0.15 }}
                          />
                          <Line
                            type="monotone"
                            dataKey={series.rawKey}
                            name={series.label}
                            stroke={series.color}
                            strokeWidth={2.6}
                            dot={{
                              r: 3,
                              fill: series.color,
                              stroke: "#fff",
                              strokeWidth: 1,
                            }}
                            activeDot={{
                              r: 5,
                              fill: series.color,
                              stroke: "#fff",
                              strokeWidth: 1.5,
                            }}
                            isAnimationActive={false}
                          />
                        </LineChart>
                      </ResponsiveContainer>
                    </div>
                  </figure>
                );
              })}
            </div>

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
                Each chart uses its own clinical units; hover for the value at a
                given hour.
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
              No trajectory is stored for this state yet. Choose a horizon and
              run the simulation. The run is saved, so returning to this screen
              reloads the same rollout.
            </p>
            <button
              type="button"
              className="btn btn-primary preview-action"
              onClick={runSimulation}
              disabled={loading || !effectiveStateId}
            >
              <Play size={15} aria-hidden="true" />
              Run simulation
            </button>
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
                <span className="meta-text">
                  Model {simulation.model_version}
                </span>
                <span className="meta-text">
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
                  <span className="meta-text">
                    Split {evaluation.split_id}
                  </span>
                  <span className="meta-text">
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

import { useState } from "react";
import * as api from "../api";

// The five measurements the model consumes, with the units it expects.
// Ranges mirror the backend contract (docs/5. API.md, 422 on out-of-range).
const MEASUREMENTS = [
  { name: "map_value", label: "MAP", unit: "mmHg", min: 20, max: 200, step: "0.1" },
  { name: "heart_rate", label: "Heart rate", unit: "bpm", min: 20, max: 250, step: "1" },
  { name: "lactate", label: "Lactate", unit: "mmol/L", min: 0.1, max: 30, step: "0.1" },
  { name: "urine_output", label: "Urine output", unit: "mL/hour", min: 0, max: 2000, step: "0.1" },
  { name: "creatinine", label: "Creatinine", unit: "mg/dL", min: 0.1, max: 25, step: "0.01" },
];

const EMPTY_FORM = {
  patient_id: "",
  map_value: "",
  heart_rate: "",
  lactate: "",
  urine_output: "",
  creatinine: "",
};

// "YYYY-MM-DDTHH:mm" in local time, which is what <input type="datetime-local"> wants.
function toLocalInputValue(date) {
  const pad = (value) => String(value).padStart(2, "0");
  return (
    `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}` +
    `T${pad(date.getHours())}:${pad(date.getMinutes())}`
  );
}

export default function PatientStateForm({ onClose, onStored }) {
  const [form, setForm] = useState(() => ({
    ...EMPTY_FORM,
    timestamp: toLocalInputValue(new Date()),
  }));
  const [saved, setSaved] = useState(null); // {stateId, patientId, at}
  const [recommendation, setRecommendation] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(null); // "state" | "recommendation" | null

  function handleChange(event) {
    setForm({ ...form, [event.target.name]: event.target.value });
  }

  async function handleSubmitState(event) {
    event.preventDefault();
    setError(null);
    setRecommendation(null);
    setSaved(null);

    const timestamp = new Date(form.timestamp);
    if (Number.isNaN(timestamp.getTime())) {
      setError("timestamp: enter a valid date and time");
      return;
    }

    setBusy("state");
    try {
      const payload = {
        patient_id: Number(form.patient_id),
        map_value: Number(form.map_value),
        heart_rate: Number(form.heart_rate),
        lactate: Number(form.lactate),
        urine_output: Number(form.urine_output),
        creatinine: Number(form.creatinine),
        timestamp: timestamp.toISOString(),
      };
      const created = await api.createPatientState(payload);
      setSaved({
        stateId: created.state_id,
        patientId: payload.patient_id,
        at: timestamp.toLocaleString(),
      });
      onStored?.();
    } catch (err) {
      setError(api.errorText(err));
    } finally {
      setBusy(null);
    }
  }

  async function handleGetRecommendation() {
    if (!saved) return;
    setError(null);
    setBusy("recommendation");
    try {
      const data = await api.createRecommendation(saved.stateId);
      setRecommendation(data);
      onStored?.();
    } catch (err) {
      setError(api.errorText(err));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div>
      <p className="muted" style={{ marginBottom: 18 }}>
        The patient ID is your own identifier. A new patient row is created on
        first use; states for an existing patient are append-only.
      </p>

      <form onSubmit={handleSubmitState}>
        <div className="form-grid">
          <label className="field">
            <span>Patient ID</span>
            <input
              name="patient_id"
              type="number"
              min="1"
              step="1"
              value={form.patient_id}
              onChange={handleChange}
              required
            />
          </label>

          {MEASUREMENTS.map((field) => (
            <label className="field" key={field.name}>
              <span>
                {field.label} <small>({field.unit})</small>
              </span>
              <input
                name={field.name}
                type="number"
                min={field.min}
                max={field.max}
                step={field.step}
                value={form[field.name]}
                onChange={handleChange}
                required
              />
            </label>
          ))}

          <label className="field">
            <span>Measurement time</span>
            <input
              name="timestamp"
              type="datetime-local"
              value={form.timestamp}
              onChange={handleChange}
              required
            />
          </label>
        </div>

        <div className="form-actions">
          <button
            type="submit"
            className="button button-primary"
            disabled={busy !== null}
          >
            {busy === "state" ? "Saving…" : "Save patient state"}
          </button>
          {onClose && (
            <button
              type="button"
              className="button button-ghost"
              onClick={onClose}
              disabled={busy !== null}
            >
              Cancel
            </button>
          )}
        </div>
      </form>

      {saved && (
        <div className="alert alert-success" style={{ marginTop: 18 }}>
          Stored as state <strong>#{saved.stateId}</strong> for patient{" "}
          <strong>{saved.patientId}</strong> at {saved.at}.
          <div style={{ marginTop: 10 }}>
            <button
              type="button"
              className="button"
              onClick={handleGetRecommendation}
              disabled={busy !== null}
            >
              {busy === "recommendation"
                ? "Computing…"
                : "Get recommendation"}
            </button>
          </div>
        </div>
      )}

      {recommendation && (
        <div className="recommendation">
          <h3>Recommended action {recommendation.action_label}</h3>
          <div className="level-list">
            <div className="level">
              <strong>{recommendation.iv_fluid_level} / 4</strong>
              IV-fluid level
            </div>
            <div className="level">
              <strong>{recommendation.vasopressor_level} / 4</strong>
              Vasopressor level
            </div>
            <div className="level">
              <strong>#{recommendation.recommendation_id}</strong>
              Record ID
            </div>
          </div>

          <details>
            <summary>
              Action values (
              {Object.keys(recommendation.action_values).length} actions)
            </summary>
            <pre>{JSON.stringify(recommendation.action_values, null, 2)}</pre>
          </details>

          <p className="note">{recommendation.note}</p>
        </div>
      )}

      {error && (
        <div className="alert alert-error" role="alert" style={{ marginTop: 18 }}>
          {error}
        </div>
      )}
    </div>
  );
}

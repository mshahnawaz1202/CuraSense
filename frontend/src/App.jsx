import { useState } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export default function App() {
  const [form, setForm] = useState({
    patient_id: "",
    map_value: "",
    heart_rate: "",
    lactate: "",
    urine_output: "",
    creatinine: "",
  });
  const [stateId, setStateId] = useState(null);
  const [recommendation, setRecommendation] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);

  function handleChange(e) {
    setForm({ ...form, [e.target.name]: e.target.value });
  }

  async function handleSubmitState(e) {
    e.preventDefault();
    setError(null);
    setRecommendation(null);
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/patient-states`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          patient_id: Number(form.patient_id),
          map_value: Number(form.map_value),
          heart_rate: Number(form.heart_rate),
          lactate: Number(form.lactate),
          urine_output: Number(form.urine_output),
          creatinine: Number(form.creatinine),
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(JSON.stringify(data.errors || data.detail));
      } else {
        setStateId(data.state_id);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleGetRecommendation() {
    setError(null);
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/recommendations`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ state_id: stateId }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail);
      } else {
        setRecommendation(data);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={{ maxWidth: 480, margin: "40px auto", fontFamily: "sans-serif" }}>
      <h2>CuraSense — 40% Milestone Demo</h2>

      <form onSubmit={handleSubmitState}>
        {["patient_id", "map_value", "heart_rate", "lactate", "urine_output", "creatinine"].map((field) => (
          <div key={field} style={{ marginBottom: 10 }}>
            <label style={{ display: "block", fontSize: 13 }}>{field}</label>
            <input
              name={field}
              value={form[field]}
              onChange={handleChange}
              required
              style={{ width: "100%", padding: 6 }}
            />
          </div>
        ))}
        <button type="submit" disabled={loading}>Submit Patient State</button>
      </form>

      {stateId && (
        <div style={{ marginTop: 20 }}>
          <p> Stored. state_id = {stateId}</p>
          <button onClick={handleGetRecommendation} disabled={loading}>
            Get Recommendation
          </button>
        </div>
      )}

      {recommendation && (
        <div style={{ marginTop: 20, padding: 12, background: "#f4f4f4" }}>
          <p><strong>IV-fluid level:</strong> {recommendation.iv_fluid_level}</p>
          <p><strong>Vasopressor level:</strong> {recommendation.vasopressor_level}</p>
          <p style={{ fontSize: 12, color: "#a00" }}>{recommendation.note}</p>
        </div>
      )}

      {error && (
        <p style={{ color: "red", marginTop: 20 }}>{error}</p>
      )}
    </div>
  );
}
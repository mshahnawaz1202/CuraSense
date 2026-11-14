import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import * as api from "../api";
import { clearSession, loadSession } from "../auth";
import PatientStateForm from "../components/PatientStateForm";

function formatTimestamp(value) {
  if (!value) return null;
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toLocaleString();
}

function StatCard({ label, value }) {
  return (
    <div className="stat-card">
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  );
}

export default function Dashboard() {
  const navigate = useNavigate();
  const token = loadSession()?.token ?? "";
  const [stats, setStats] = useState(null);
  const [statsError, setStatsError] = useState(null);
  const [loadingStats, setLoadingStats] = useState(true);
  const [formOpen, setFormOpen] = useState(false);

  const loadStats = useCallback(async () => {
    if (!token) return;
    try {
      const data = await api.getDashboardStats(token);
      setStats(data);
      setStatsError(null);
    } catch (error) {
      if (error.status === 401) {
        clearSession();
        navigate("/login", { replace: true, state: { expired: true } });
        return;
      }
      setStatsError(api.errorText(error));
    } finally {
      setLoadingStats(false);
    }
  }, [navigate, token]);

  useEffect(() => {
    // Initial fetch from the API. Every state update in loadStats happens after
    // the request resolves, so this is not a synchronous setState in an effect
    // (the rule cannot see across the await).
    // eslint-disable-next-line react-hooks/set-state-in-effect
    loadStats();
  }, [loadStats]);

  function handleRefresh() {
    setLoadingStats(true);
    loadStats();
  }

  const latest = stats ? formatTimestamp(stats.latest_state_at) : null;
  const value = (key) => (stats ? stats[key] : "—");

  return (
    <main className="page">
      <div className="page-header">
        <div>
          <h1 className="page-title">Dashboard</h1>
          <p className="page-subtitle">
            Sepsis treatment prototype — research use only, not medical advice.
          </p>
        </div>
      </div>

      <section className="panel">
        <div className="panel-header">
          <h2>Patient statistics</h2>
          <div className="panel-actions">
            <button
              type="button"
              className="button button-ghost"
              onClick={handleRefresh}
              disabled={loadingStats}
            >
              {loadingStats ? "Refreshing…" : "Refresh"}
            </button>
            <button
              type="button"
              className="button button-primary"
              onClick={() => setFormOpen(true)}
              disabled={formOpen}
            >
              Add new patient
            </button>
          </div>
        </div>

        <div className="panel-body">
          {statsError && (
            <div className="alert alert-error" role="alert">
              {statsError}
            </div>
          )}

          <div className="stat-grid">
            <StatCard label="Patients" value={value("patients")} />
            <StatCard label="Patient states" value={value("states")} />
            <StatCard
              label="Recommendations"
              value={value("recommendations")}
            />
            <StatCard label="Clinicians" value={value("clinicians")} />
          </div>

          <p className="stat-note">
            {latest
              ? `Latest recorded patient state: ${latest}`
              : "No patient states recorded yet."}
          </p>
        </div>
      </section>

      {formOpen && (
        <section className="panel">
          <div className="panel-header">
            <h2>New patient</h2>
            <button
              type="button"
              className="button button-ghost"
              onClick={() => setFormOpen(false)}
            >
              Close
            </button>
          </div>
          <div className="panel-body">
            <PatientStateForm
              onClose={() => setFormOpen(false)}
              onStored={loadStats}
            />
          </div>
        </section>
      )}
    </main>
  );
}

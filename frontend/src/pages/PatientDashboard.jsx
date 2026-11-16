import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ChevronRight,
  Filter,
  Loader2,
  Search,
  UserPlus,
  Users,
} from "lucide-react";
import * as api from "../api";
import { clearSession, loadSession } from "../auth";
import { demographic } from "../format";
import { useWizard } from "../wizard/WizardContext";
import { prefillDraft } from "../wizard/draft";

function sepsisCell(patient) {
  if (patient.sepsis_day == null && patient.hours_post_triage == null) {
    return "—";
  }
  return `Day ${patient.sepsis_day ?? "—"} · Hour ${
    patient.hours_post_triage ?? "—"
  }`;
}

function patientName(patient) {
  return patient.full_name ?? "Unnamed patient";
}

function statusLabel(recommendation) {
  if (!recommendation) return { label: "Not assessed", tone: "neutral" };
  if (recommendation.safety_baseline === "none")
    return { label: "Not assessed", tone: "neutral" };
  return recommendation.is_safe
    ? { label: "Assessment complete", tone: "safe" }
    : { label: "Safety warning", tone: "flag" };
}

export default function PatientDashboard() {
  const navigate = useNavigate();
  const token = loadSession()?.token ?? "";
  const wizard = useWizard();

  const [patients, setPatients] = useState(null);
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [openingId, setOpeningId] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  // Table filters / search
  const [searchQuery, setSearchQuery] = useState("");
  const [bedFilter, setBedFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");

  useEffect(() => {
    let cancelled = false;

    async function load() {
      setLoading(true);
      try {
        const [patientsData, statsData] = await Promise.all([
          api.getPatients(token),
          api.getDashboardStats(token),
        ]);
        if (!cancelled) {
          setPatients(patientsData.patients ?? []);
          setStats(statsData);
          setError(null);
        }
      } catch (failure) {
        if (cancelled) return;
        if (failure.status === 401) {
          clearSession();
          navigate("/login", { replace: true, state: { expired: true } });
          return;
        }
        setError(api.errorText(failure));
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [navigate, reloadKey, token]);

  function startNewPatient() {
    wizard.beginNew();
    navigate("/wizard/add");
  }

  async function openPatient(item) {
    setActionError(null);

    if (!item.latest_recommendation) {
      wizard.beginNew(prefillDraft(item));
      navigate("/wizard/add");
      return;
    }

    setOpeningId(item.patient.patient_id);
    try {
      const detail = await api.getPatientDetail(item.patient.patient_id, token);
      wizard.startExisting(item);
      wizard.hydrate(detail);
      navigate("/wizard/recommendation");
    } catch (failure) {
      if (failure.status === 401) {
        clearSession();
        navigate("/login", { replace: true, state: { expired: true } });
        return;
      }
      setActionError(api.errorText(failure));
    } finally {
      setOpeningId(null);
    }
  }

  const rows = useMemo(() => {
    const all = patients ?? [];
    const q = searchQuery.trim().toLowerCase();
    return all.filter((item) => {
      const patient = item.patient;
      const name = patientName(patient).toLowerCase();
      const mrn = String(patient.patient_id);
      const bed = (patient.bed_number ?? "").toLowerCase();

      const matchesSearch =
        !q || name.includes(q) || mrn.includes(q) || bed.includes(q);

      const matchesBed =
        bedFilter === "all" || patient.bed_number === bedFilter;

      const rec = item.latest_recommendation;
      const status = statusLabel(rec);
      const matchesStatus =
        statusFilter === "all" ||
        (statusFilter === "not-assessed" && status.tone === "neutral") ||
        (statusFilter === "complete" && status.tone === "safe") ||
        (statusFilter === "warning" && status.tone === "flag");

      return matchesSearch && matchesBed && matchesStatus;
    });
  }, [patients, searchQuery, bedFilter, statusFilter]);

  const totalPatients = stats?.patients ?? rows.length;
  const totalRecommendations = stats?.recommendations ?? 0;
  const safetyAlerts = rows.filter(
    (item) => item.latest_recommendation && statusLabel(item.latest_recommendation).tone === "flag"
  ).length;
  const pendingAssessments = rows.filter(
    (item) => !item.latest_recommendation || statusLabel(item.latest_recommendation).tone === "neutral"
  ).length;

  const beds = useMemo(
    () =>
      [...new Set((patients ?? []).map((i) => i.patient.bed_number).filter(Boolean))].sort(),
    [patients]
  );

  return (
    <div className="page">
      <header className="page-heading">
        <div>
          <p className="eyebrow">Clinical Overview</p>
          <h1 className="page-title">Patient Dashboard</h1>
          <p className="page-subtitle">
            Monitor patients and review their latest clinical assessments.
          </p>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          onClick={startNewPatient}
        >
          <UserPlus size={16} aria-hidden="true" />
          Add New Patient
        </button>
      </header>

      {actionError && (
        <div className="banner" role="alert">
          <span>{actionError}</span>
        </div>
      )}

      {!loading && stats && (
        <div className="stat-grid">
          <div className="stat-card">
            <div className="stat-value">{totalPatients}</div>
            <div className="stat-label">Total Patients</div>
            <div className="stat-note">Registered patients</div>
          </div>
          <div className="stat-card">
            <div className="stat-value">{totalRecommendations}</div>
            <div className="stat-label">Recommendations</div>
            <div className="stat-note">Generated assessments</div>
          </div>
          <div className="stat-card stat-card--alert">
            <div className="stat-value">{safetyAlerts}</div>
            <div className="stat-label">Safety Alerts</div>
            <div className="stat-note">Require review</div>
          </div>
          <div className="stat-card stat-card--pending">
            <div className="stat-value">{pendingAssessments}</div>
            <div className="stat-label">Pending Assessments</div>
            <div className="stat-note">Awaiting evaluation</div>
          </div>
        </div>
      )}

      {loading && (
        <div className="card loading-state">
          <Loader2 size={18} className="spin" aria-hidden="true" />
          <span>Loading patients…</span>
        </div>
      )}

      {!loading && error && (
        <div className="card">
          <div className="banner" role="alert">
            <span>{error}</span>
          </div>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => setReloadKey((key) => key + 1)}
          >
            Retry
          </button>
        </div>
      )}

      {!loading && !error && rows.length === 0 && (
        <div className="empty-state">
          <span className="empty-icon">
            <Users size={20} aria-hidden="true" />
          </span>
          <h2 className="empty-title">No patients match your filters</h2>
          <p className="empty-text">
            Try clearing the search or filters to see all patients.
          </p>
          <button
            type="button"
            className="btn btn-primary"
            onClick={startNewPatient}
          >
            <UserPlus size={16} aria-hidden="true" />
            Add New Patient
          </button>
        </div>
      )}

      {!loading && !error && rows.length > 0 && (
        <div className="card table-card">
          <div className="table-controls">
            <div className="filter-group">
              <Search size={14} aria-hidden="true" />
              <input
                className="input input--search"
                type="text"
                placeholder="Search by name or MRN…"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
              />
            </div>
            <div className="filter-group">
              <Filter size={14} aria-hidden="true" />
              <select
                className="select"
                value={bedFilter}
                onChange={(e) => setBedFilter(e.target.value)}
              >
                <option value="all">All beds</option>
                {beds.map((bed) => (
                  <option key={bed} value={bed}>
                    {bed}
                  </option>
                ))}
              </select>
            </div>
            <div className="filter-group">
              <select
                className="select"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
              >
                <option value="all">All statuses</option>
                <option value="not-assessed">Not assessed</option>
                <option value="complete">Assessment complete</option>
                <option value="warning">Safety warning</option>
              </select>
            </div>
          </div>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Patient</th>
                  <th>Bed</th>
                  <th>MRN</th>
                  <th>Demographics</th>
                  <th>Sepsis Day / Hour</th>
                  <th>Status</th>
                  <th aria-label="Actions" />
                </tr>
              </thead>
              <tbody>
                {rows.map((item) => {
                  const patient = item.patient;
                  const recommendation = item.latest_recommendation;
                  const status = statusLabel(recommendation);
                  return (
                    <tr
                      key={patient.patient_id}
                      className="row-clickable"
                      onClick={() => openPatient(item)}
                    >
                      <td className="cell-strong">
                        {patientName(patient)}
                      </td>
                      <td>{patient.bed_number ?? "—"}</td>
                      <td className="cell-strong">#{patient.patient_id}</td>
                      <td>{demographic(patient)}</td>
                      <td className="cell-muted">{sepsisCell(patient)}</td>
                      <td>
                        <span className={`badge badge--${status.tone}`}>
                          {status.label}
                        </span>
                      </td>
                      <td className="cell-action">
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={(e) => {
                            e.stopPropagation();
                            openPatient(item);
                          }}
                          disabled={openingId === patient.patient_id}
                        >
                          {openingId === patient.patient_id ? (
                            <Loader2
                              size={14}
                              className="spin"
                              aria-hidden="true"
                            />
                          ) : (
                            <ChevronRight size={14} aria-hidden="true" />
                          )}
                          View
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

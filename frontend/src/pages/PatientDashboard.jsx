import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowUpDown,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  ClipboardList,
  Clock3,
  Filter,
  HeartPulse,
  Loader2,
  Search,
  ShieldAlert,
  UserPlus,
  Users,
} from "lucide-react";
import * as api from "../api";
import { clearSession, loadSession } from "../auth";
import DashboardCharts from "../components/DashboardCharts";
import { demographic, displayName, formatDateTime } from "../format";
import { assessmentStatus } from "../recommendation";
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

const STATUS_RANK = { neutral: 0, safe: 1, flag: 2 };

function lastAssessed(recommendation) {
  return recommendation?.created_at
    ? formatDateTime(recommendation.created_at)
    : "—";
}

function sortValue(item, key) {
  const patient = item.patient;
  const recommendation = item.latest_recommendation;
  switch (key) {
    case "name":
      return patientName(patient).toLowerCase();
    case "bed":
      return (patient.bed_number ?? "").toLowerCase();
    case "mrn":
      return Number(patient.patient_id);
    case "status":
      return STATUS_RANK[assessmentStatus(recommendation).tone] ?? 0;
    case "assessed":
      return recommendation?.created_at
        ? new Date(recommendation.created_at).getTime()
        : 0;
    default:
      return 0;
  }
}

function SortHeader({ label, sortKey, sort, onSort }) {
  const active = sort.key === sortKey;
  const Icon = active
    ? sort.dir === "asc"
      ? ChevronUp
      : ChevronDown
    : ArrowUpDown;

  return (
    <th
      aria-sort={
        active ? (sort.dir === "asc" ? "ascending" : "descending") : "none"
      }
    >
      <button
        type="button"
        className={`th-sort${active ? " th-sort--active" : ""}`}
        onClick={() => onSort(sortKey)}
      >
        {label}
        <Icon size={12} aria-hidden="true" />
      </button>
    </th>
  );
}

export default function PatientDashboard() {
  const navigate = useNavigate();
  const session = loadSession();
  const token = session?.token ?? "";
  const clinician = session?.clinician ?? null;
  const wizard = useWizard();

  const [patients, setPatients] = useState(null);
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [openingId, setOpeningId] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);

  // Table filters / search / sort
  const [searchQuery, setSearchQuery] = useState("");
  const [bedFilter, setBedFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [sort, setSort] = useState({ key: "name", dir: "asc" });

  function toggleSort(key) {
    setSort((previous) =>
      previous.key === key
        ? { key, dir: previous.dir === "asc" ? "desc" : "asc" }
        : { key, dir: key === "assessed" ? "desc" : "asc" },
    );
  }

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
    const filtered = all.filter((item) => {
      const patient = item.patient;
      const name = patientName(patient).toLowerCase();
      const mrn = String(patient.patient_id);
      const bed = (patient.bed_number ?? "").toLowerCase();

      const matchesSearch =
        !q || name.includes(q) || mrn.includes(q) || bed.includes(q);

      const matchesBed =
        bedFilter === "all" || patient.bed_number === bedFilter;

      const rec = item.latest_recommendation;
      const status = assessmentStatus(rec);
      const matchesStatus =
        statusFilter === "all" ||
        (statusFilter === "not-assessed" && status.tone === "neutral") ||
        (statusFilter === "complete" && status.tone === "safe") ||
        (statusFilter === "warning" && status.tone === "flag");

      return matchesSearch && matchesBed && matchesStatus;
    });

    return [...filtered].sort((a, b) => {
      const left = sortValue(a, sort.key);
      const right = sortValue(b, sort.key);
      if (left < right) return sort.dir === "asc" ? -1 : 1;
      if (left > right) return sort.dir === "asc" ? 1 : -1;
      return 0;
    });
  }, [patients, searchQuery, bedFilter, statusFilter, sort]);

  const totalPatients = stats?.patients ?? patients?.length ?? 0;
  const totalRecommendations = stats?.recommendations ?? 0;
  const safetyAlerts = (patients ?? []).filter(
    (item) => assessmentStatus(item.latest_recommendation).tone === "flag"
  ).length;
  const pendingAssessments = (patients ?? []).filter(
    (item) => assessmentStatus(item.latest_recommendation).tone === "neutral"
  ).length;

  const beds = useMemo(
    () =>
      [...new Set((patients ?? []).map((i) => i.patient.bed_number).filter(Boolean))].sort(),
    [patients]
  );

  const hasFilters =
    searchQuery.trim() !== "" ||
    bedFilter !== "all" ||
    statusFilter !== "all";

  function clearFilters() {
    setSearchQuery("");
    setBedFilter("all");
    setStatusFilter("all");
  }

  return (
    <div className="page">
      <header className="page-heading">
        <div>
          <p className="eyebrow">Clinical Overview</p>
          <h1 className="page-title">Welcome back, {displayName(clinician)}</h1>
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
        <div className="stat-grid stat-grid--dashboard">
          <div className="stat-card stat-card--metric stat-card--patients">
            <div className="stat-card-head">
              <div className="stat-label">Total Patients</div>
              <span className="stat-icon" aria-hidden="true">
                <Users size={16} />
              </span>
            </div>
            <div className="stat-value">
              {totalPatients > 0 ? totalPatients : "—"}
            </div>
            <div className="stat-note">Registered patients</div>
          </div>
          <div className="stat-card stat-card--metric stat-card--recommendations">
            <div className="stat-card-head">
              <div className="stat-label">Recommendations</div>
              <span className="stat-icon" aria-hidden="true">
                <ClipboardList size={16} />
              </span>
            </div>
            <div className="stat-value">
              {totalRecommendations > 0 ? totalRecommendations : "—"}
            </div>
            <div className="stat-note">Generated assessments</div>
          </div>
          <div className="stat-card stat-card--metric stat-card--alerts">
            <div className="stat-card-head">
              <div className="stat-label">Safety Alerts</div>
              <span className="stat-icon" aria-hidden="true">
                <ShieldAlert size={16} />
              </span>
            </div>
            <div
              className={`stat-value${
                safetyAlerts === 0 ? " stat-value--text" : ""
              }`}
            >
              {safetyAlerts === 0 ? "All clear" : safetyAlerts}
            </div>
            <div className="stat-note">
              {safetyAlerts === 0 ? "No open alerts" : "Require review"}
            </div>
          </div>
          <div className="stat-card stat-card--metric stat-card--pending">
            <div className="stat-card-head">
              <div className="stat-label">Pending Assessments</div>
              <span className="stat-icon" aria-hidden="true">
                <Clock3 size={16} />
              </span>
            </div>
            <div
              className={`stat-value${
                pendingAssessments === 0 ? " stat-value--text" : ""
              }`}
            >
              {pendingAssessments === 0 ? "All caught up" : pendingAssessments}
            </div>
            <div className="stat-note">
              {pendingAssessments === 0 ? "Nothing waiting" : "Awaiting evaluation"}
            </div>
          </div>
        </div>
      )}

      {!loading && stats && patients && patients.length > 0 && (
        <DashboardCharts rows={patients} />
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
          <span className="empty-illustration" aria-hidden="true">
            <span className="empty-icon">
              <Users size={24} />
            </span>
            <span className="empty-pulse">
              <HeartPulse size={14} />
            </span>
          </span>
          <h2 className="empty-title">
            {hasFilters ? "No patients match these filters" : "Your patient list is clear"}
          </h2>
          <p className="empty-text">
            {hasFilters
              ? "Try a different search, or clear the filters to see every patient."
              : "Add your first patient to begin a clinical assessment."}
          </p>
          <div className="empty-actions">
            {hasFilters && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={clearFilters}
              >
                Clear filters
              </button>
            )}
            <button
              type="button"
              className="btn btn-primary"
              onClick={startNewPatient}
            >
              <UserPlus size={16} aria-hidden="true" />
              Add New Patient
            </button>
          </div>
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
                <option value="complete">Assessment completed</option>
                <option value="warning">Safety warning</option>
              </select>
            </div>
          </div>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <SortHeader
                    label="Patient"
                    sortKey="name"
                    sort={sort}
                    onSort={toggleSort}
                  />
                  <SortHeader
                    label="Bed"
                    sortKey="bed"
                    sort={sort}
                    onSort={toggleSort}
                  />
                  <SortHeader
                    label="MRN"
                    sortKey="mrn"
                    sort={sort}
                    onSort={toggleSort}
                  />
                  <th>Demographics</th>
                  <th>Sepsis Day / Hour</th>
                  <SortHeader
                    label="Status"
                    sortKey="status"
                    sort={sort}
                    onSort={toggleSort}
                  />
                  <SortHeader
                    label="Last assessed"
                    sortKey="assessed"
                    sort={sort}
                    onSort={toggleSort}
                  />
                  <th aria-label="Actions" />
                </tr>
              </thead>
              <tbody>
                {rows.map((item) => {
                  const patient = item.patient;
                  const recommendation = item.latest_recommendation;
                  const status = assessmentStatus(recommendation);
                  return (
                    <tr
                      key={patient.patient_id}
                      className="row-clickable"
                      onClick={() => openPatient(item)}
                    >
                      <td className="cell-name">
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
                      <td className="cell-muted">
                        {lastAssessed(recommendation)}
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

import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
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
import Pagination, { PAGE_SIZE } from "../components/Pagination";
import PatientTable from "../components/PatientTable";
import TotalPatientsModal from "../components/TotalPatientsModal";
import { displayName, patientName } from "../format";
import { PATIENT_STATUSES } from "../patientStatus";
import { assessmentStatus } from "../recommendation";
import { useWizard } from "../wizard/WizardContext";

const STATUS_RANK = {
  Stable: 0,
  Monitoring: 1,
  Critical: 2,
  Discharged: 3,
};

function compareRows(left, right, sort) {
  const a = sortValue(left, sort.key);
  const b = sortValue(right, sort.key);
  if (a < b) return sort.dir === "asc" ? -1 : 1;
  if (a > b) return sort.dir === "asc" ? 1 : -1;
  return 0;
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
      return STATUS_RANK[patient.status] ?? 0;
    case "assessed":
      return recommendation?.created_at
        ? new Date(recommendation.created_at).getTime()
        : 0;
    default:
      return 0;
  }
}

// Short, calm count-up used once when the dashboard values arrive. Setting the
// final zero through requestAnimationFrame keeps the effect free of the
// synchronous setState that React warns about.
function CountUp({ value }) {
  const target = Math.max(0, Number(value) || 0);
  const [display, setDisplay] = useState(0);

  useEffect(() => {
    if (target <= 0) {
      const frame = requestAnimationFrame(() => setDisplay(0));
      return () => cancelAnimationFrame(frame);
    }

    let frame = 0;
    const start = performance.now();
    const duration = 440;

    const tick = (now) => {
      const progress = Math.min(1, (now - start) / duration);
      const eased = 1 - (1 - progress) ** 3;
      setDisplay(Math.round(target * eased));
      if (progress < 1) frame = requestAnimationFrame(tick);
    };

    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [target]);

  return <>{display}</>;
}

export default function PatientDashboard() {
  const navigate = useNavigate();
  const session = loadSession();
  const token = session?.token ?? "";
  const clinician = session?.clinician ?? null;
  const wizard = useWizard();
  const { reset: resetWorkflow } = wizard;

  const [patients, setPatients] = useState(null);
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [openingId, setOpeningId] = useState(null);
  const [statusUpdatingId, setStatusUpdatingId] = useState(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [patientsModalOpen, setPatientsModalOpen] = useState(false);

  // Table filters / search / sort
  const [searchQuery, setSearchQuery] = useState("");
  const [bedFilter, setBedFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [sort, setSort] = useState({ key: "name", dir: "asc" });
  const [page, setPage] = useState(1);

  // Reaching the dashboard from any mid-workflow step clears the visit.
  useEffect(() => {
    resetWorkflow();
  }, [resetWorkflow]);

  function toggleSort(key) {
    setPage(1);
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

  function handleUnauthorised(failure) {
    if (failure.status !== 401) return false;
    clearSession();
    navigate("/login", { replace: true, state: { expired: true } });
    return true;
  }

  function startNewPatient() {
    wizard.beginNew();
    navigate("/wizard/add");
  }

  // "View" opens Edit Patient Details with every Add New Patient field filled.
  async function openPatient(item) {
    setActionError(null);
    setOpeningId(item.patient.patient_id);
    try {
      const detail = await api.getPatientDetail(item.patient.patient_id, token);
      wizard.startExisting(item);
      wizard.hydrate(detail);
      navigate("/wizard/add");
    } catch (failure) {
      if (handleUnauthorised(failure)) return;
      setActionError(api.errorText(failure));
    } finally {
      setOpeningId(null);
    }
  }

  async function changeStatus(item, status) {
    const patientId = item.patient.patient_id;
    if (item.patient.status === status) return;
    setActionError(null);
    setStatusUpdatingId(patientId);
    setPatients((previous) =>
      (previous ?? []).map((row) =>
        row.patient.patient_id === patientId
          ? { ...row, patient: { ...row.patient, status } }
          : row,
      ),
    );

    try {
      const updated = await api.updatePatientStatus(patientId, status, token);
      setPatients((previous) =>
        (previous ?? []).map((row) =>
          row.patient.patient_id === patientId
            ? { ...row, patient: { ...row.patient, ...updated } }
            : row,
        ),
      );
    } catch (failure) {
      if (handleUnauthorised(failure)) return;
      setActionError(api.errorText(failure));
      setReloadKey((key) => key + 1);
    } finally {
      setStatusUpdatingId(null);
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

      const matchesStatus =
        statusFilter === "all" || (patient.status ?? "Stable") === statusFilter;

      return matchesSearch && matchesBed && matchesStatus;
    });

    return [...filtered].sort((a, b) => compareRows(a, b, sort));
  }, [patients, searchQuery, bedFilter, statusFilter, sort]);

  const pageCount = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const currentPage = Math.min(page, pageCount);
  const pagedRows = useMemo(
    () =>
      rows.slice(
        (currentPage - 1) * PAGE_SIZE,
        currentPage * PAGE_SIZE,
      ),
    [rows, currentPage],
  );

  const totalPatients = stats?.patients ?? patients?.length ?? 0;
  const totalRecommendations = stats?.recommendations ?? 0;
  const safetyAlerts = (patients ?? []).filter(
    (item) => assessmentStatus(item.latest_recommendation).tone === "flag",
  ).length;
  const pendingAssessments = (patients ?? []).filter(
    (item) => assessmentStatus(item.latest_recommendation).tone === "neutral",
  ).length;

  const beds = useMemo(
    () =>
      [
        ...new Set(
          (patients ?? []).map((item) => item.patient.bed_number).filter(Boolean),
        ),
      ].sort(),
    [patients],
  );

  const hasFilters =
    searchQuery.trim() !== "" ||
    bedFilter !== "all" ||
    statusFilter !== "all";

  function clearFilters() {
    setSearchQuery("");
    setBedFilter("all");
    setStatusFilter("all");
    setPage(1);
  }

  // Open the full patient list in a modal with its own pagination.
  function openAllPatients() {
    clearFilters();
    setPatientsModalOpen(true);
  }

  function openPatientFromModal(item) {
    setPatientsModalOpen(false);
    openPatient(item);
  }

  return (
    <div className="page">
      <header className="page-heading">
        <div>
          <p className="eyebrow">Clinical Overview</p>
          <h1 className="page-title">
            Welcome back, Dr. {displayName(clinician)}
          </h1>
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
          <button
            type="button"
            className="stat-card stat-card--metric stat-card--patients stat-card--clickable"
            onClick={openAllPatients}
            aria-label={`Show all ${totalPatients} patients in the table`}
          >
            <div className="stat-card-head">
              <div className="stat-label">Total Patients</div>
              <span className="stat-icon" aria-hidden="true">
                <Users size={16} />
              </span>
            </div>
            <div className="stat-value">
              {totalPatients > 0 ? <CountUp value={totalPatients} /> : "—"}
            </div>
            <div className="stat-note">Registered patients · click to view list</div>
          </button>
          <div className="stat-card stat-card--metric stat-card--recommendations stat-card--static">
            <div className="stat-card-head">
              <div className="stat-label">Recommendations</div>
              <span className="stat-icon" aria-hidden="true">
                <ClipboardList size={16} />
              </span>
            </div>
            <div className="stat-value">
              {totalRecommendations > 0 ? (
                <CountUp value={totalRecommendations} />
              ) : (
                "—"
              )}
            </div>
            <div className="stat-note">Generated assessments</div>
          </div>
          <div className="stat-card stat-card--metric stat-card--alerts stat-card--static">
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
              {safetyAlerts === 0 ? (
                "All clear"
              ) : (
                <CountUp value={safetyAlerts} />
              )}
            </div>
            <div className="stat-note">
              {safetyAlerts === 0 ? "No open alerts" : "Require review"}
            </div>
          </div>
          <div className="stat-card stat-card--metric stat-card--pending stat-card--static">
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
              {pendingAssessments === 0 ? (
                "All caught up"
              ) : (
                <CountUp value={pendingAssessments} />
              )}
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
            {hasFilters
              ? "No patients match these filters"
              : "Your patient list is clear"}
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
                onChange={(e) => {
                  // Name or MRN only: letters, digits and spaces.
                  setSearchQuery(e.target.value.replace(/[^A-Za-z0-9 ]/g, ""));
                  setPage(1);
                }}
                autoComplete="off"
              />
            </div>
            <div className="filter-group">
              <Filter size={14} aria-hidden="true" />
              <select
                className="select"
                value={bedFilter}
                onChange={(e) => {
                  setBedFilter(e.target.value);
                  setPage(1);
                }}
                aria-label="Filter by bed"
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
              <Filter size={14} aria-hidden="true" />
              <select
                className="select"
                value={statusFilter}
                onChange={(e) => {
                  setStatusFilter(e.target.value);
                  setPage(1);
                }}
                aria-label="Filter by patient status"
              >
                <option value="all">All statuses</option>
                {PATIENT_STATUSES.map((status) => (
                  <option key={status} value={status}>
                    {status}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <PatientTable
            rows={pagedRows}
            sort={sort}
            onSort={toggleSort}
            onOpen={openPatient}
            onStatusChange={changeStatus}
            openingId={openingId}
            statusUpdatingId={statusUpdatingId}
          />

          <Pagination
            page={currentPage}
            pageCount={pageCount}
            total={rows.length}
            onPageChange={setPage}
          />
        </div>
      )}

      {patientsModalOpen && (
        <TotalPatientsModal
          open
          rows={rows}
          onClose={() => setPatientsModalOpen(false)}
          onOpenPatient={openPatientFromModal}
        />
      )}
    </div>
  );
}

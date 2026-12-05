import {
  ArrowUpDown,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Loader2,
} from "lucide-react";
import {
  demographic,
  formatMrn,
  lastAssessed,
  patientName,
  sepsisCell,
} from "../format";
import PatientStatusSelect from "./PatientStatusSelect";

function SortHeader({ label, sortKey, sort, onSort, className }) {
  const active = sort.key === sortKey;
  const Icon = active
    ? sort.dir === "asc"
      ? ChevronUp
      : ChevronDown
    : ArrowUpDown;

  return (
    <th
      className={className}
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

export default function PatientTable({
  rows,
  sort,
  onSort,
  onOpen,
  onStatusChange,
  openingId,
  statusUpdatingId,
  label = "Patients",
}) {
  return (
    <div className="table-wrap">
      <table className="data-table" aria-label={label}>
        <thead>
          <tr>
            <SortHeader
              label="Patient"
              sortKey="name"
              sort={sort}
              onSort={onSort}
            />
            <SortHeader
              label={
                <>
                  <span className="th-label-web">Bed</span>
                  <span className="th-label-mobile">ICU</span>
                </>
              }
              sortKey="bed"
              sort={sort}
              onSort={onSort}
              className="col-bed"
            />
            <SortHeader
              label="MRN"
              sortKey="mrn"
              sort={sort}
              onSort={onSort}
              className="col-mrn"
            />
            <th className="col-demographics">Demographics</th>
            <th className="col-sepsis">Sepsis Day / Hour</th>
            <SortHeader
              label="Status"
              sortKey="status"
              sort={sort}
              onSort={onSort}
              className="col-status"
            />
            <SortHeader
              label="Last Assessment"
              sortKey="assessed"
              sort={sort}
              onSort={onSort}
              className="col-assessed"
            />
            <th aria-label="Actions" />
          </tr>
        </thead>
        <tbody>
          {rows.map((item) => {
            const patient = item.patient;
            const recommendation = item.latest_recommendation;
            const busy = openingId === patient.patient_id;
            return (
              <tr key={patient.patient_id}>
                <td className="cell-name">{patientName(patient)}</td>
                <td className="col-bed">{patient.bed_number ?? "—"}</td>
                <td className="cell-strong col-mrn">
                  #{formatMrn(patient.patient_id)}
                </td>
                <td className="col-demographics">{demographic(patient)}</td>
                <td className="cell-muted col-sepsis">
                  {sepsisCell(patient)}
                </td>
                <td className="col-status">
                  <PatientStatusSelect
                    value={patient.status}
                    onChange={(status) => onStatusChange(item, status)}
                    disabled={statusUpdatingId === patient.patient_id}
                  />
                </td>
                <td className="cell-muted col-assessed">
                  {lastAssessed(recommendation)}
                </td>
                <td className="cell-action">
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => onOpen(item)}
                    disabled={busy}
                  >
                    {busy ? (
                      <Loader2 size={14} className="spin" aria-hidden="true" />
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
  );
}

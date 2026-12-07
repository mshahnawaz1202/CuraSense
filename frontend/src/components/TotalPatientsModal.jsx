import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { ChevronRight, X } from "lucide-react";
import { formatMrn, patientName } from "../format";
import {
  DEFAULT_PATIENT_STATUS,
  statusTone,
} from "../patientStatus";
import Pagination, { PAGE_SIZE } from "./Pagination";

export default function TotalPatientsModal({
  open,
  rows,
  onClose,
  onOpenPatient,
}) {
  const [page, setPage] = useState(1);
  const total = rows.length;
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const currentPage = Math.min(page, pageCount);
  const visible = rows.slice(
    (currentPage - 1) * PAGE_SIZE,
    currentPage * PAGE_SIZE,
  );

  useEffect(() => {
    if (!open) return undefined;

    function handleKeyDown(event) {
      if (event.key === "Escape") onClose();
    }

    document.body.classList.add("modal-open");
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.classList.remove("modal-open");
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [open, onClose]);

  if (!open) return null;

  return createPortal(
    <div
      className="modal-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <section
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="total-patients-title"
      >
        <header className="modal-head">
          <div>
            <h2 className="modal-title" id="total-patients-title">
              All Patients
            </h2>
            <p className="modal-subtitle">
              {total} registered patient{total === 1 ? "" : "s"} · status
              updates here match the dashboard table.
            </p>
          </div>
          <button
            type="button"
            className="icon-button modal-close"
            onClick={onClose}
            aria-label="Close patient list"
          >
            <X size={17} aria-hidden="true" />
          </button>
        </header>

        {total === 0 ? (
          <p className="chart-note">No patients are registered yet.</p>
        ) : (
          <>
            <ul className="modal-patient-list">
              {visible.map((item) => {
                const patient = item.patient;
                const status = patient.status ?? DEFAULT_PATIENT_STATUS;
                return (
                  <li className="modal-patient-row" key={patient.patient_id}>
                    <div className="modal-patient-main">
                      <span className="modal-patient-name">
                        {patientName(patient)}
                      </span>
                      <span className="modal-patient-meta">
                        Bed {patient.bed_number ?? "—"} · MRN #
                        {formatMrn(patient.patient_id)}
                      </span>
                    </div>
                    <span className={`badge badge--${statusTone(status)}`}>
                      {status}
                    </span>
                    <button
                      type="button"
                      className="btn btn-secondary btn-sm"
                      onClick={() => onOpenPatient(item)}
                    >
                      <ChevronRight size={14} aria-hidden="true" />
                      View
                    </button>
                  </li>
                );
              })}
            </ul>

            <Pagination
              page={currentPage}
              pageCount={pageCount}
              total={total}
              onPageChange={setPage}
              label="patient list"
            />
          </>
        )}
      </section>
    </div>,
    document.body,
  );
}

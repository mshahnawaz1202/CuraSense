import { ChevronLeft, ChevronRight } from "lucide-react";

export const PAGE_SIZE = 15;

function pageItems(current, totalPages) {
  if (totalPages <= 7) {
    return Array.from({ length: totalPages }, (_, index) => index + 1);
  }

  const items = [1];
  const start = Math.max(2, current - 1);
  const end = Math.min(totalPages - 1, current + 1);

  if (start > 2) items.push("start-ellipsis");
  for (let page = start; page <= end; page += 1) items.push(page);
  if (end < totalPages - 1) items.push("end-ellipsis");
  items.push(totalPages);

  return items;
}

export default function Pagination({
  page,
  pageCount,
  total,
  onPageChange,
  label = "patients",
}) {
  const current = Math.min(Math.max(1, page), pageCount);
  const start = total === 0 ? 0 : (current - 1) * PAGE_SIZE + 1;
  const end = Math.min(total, current * PAGE_SIZE);

  return (
    <nav className="pagination" aria-label={`${label} pagination`}>
      <span className="pagination-info">
        Showing {start}–{end} of {total}
      </span>
      <div className="pagination-controls">
        <button
          type="button"
          className="pagination-button"
          onClick={() => onPageChange(current - 1)}
          disabled={current <= 1}
          aria-label="Previous page"
        >
          <ChevronLeft size={15} aria-hidden="true" />
        </button>

        {pageItems(current, pageCount).map((item, index) =>
          typeof item === "number" ? (
            <button
              key={item}
              type="button"
              className={`pagination-button${
                item === current ? " pagination-button--active" : ""
              }`}
              onClick={() => onPageChange(item)}
              aria-label={`Page ${item}`}
              aria-current={item === current ? "page" : undefined}
            >
              {item}
            </button>
          ) : (
            <span className="pagination-ellipsis" key={`${item}-${index}`}>
              …
            </span>
          ),
        )}

        <button
          type="button"
          className="pagination-button"
          onClick={() => onPageChange(current + 1)}
          disabled={current >= pageCount}
          aria-label="Next page"
        >
          <ChevronRight size={15} aria-hidden="true" />
        </button>
      </div>
    </nav>
  );
}

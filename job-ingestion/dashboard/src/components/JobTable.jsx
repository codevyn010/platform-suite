import { useState } from 'react';

const PAGE_SIZE = 25;

const COLUMNS = [
  { key: 'title',           label: 'Title' },
  { key: 'employer',        label: 'Employer' },
  { key: 'location',        label: 'Location' },
  { key: 'employment_type', label: 'Type' },
  { key: 'category',        label: 'Category' },
  { key: 'posted_date',     label: 'Posted' },
  { key: 'closing_date',    label: 'Closes' },
  { key: 'salary_text',     label: 'Salary' },
  { key: 'application_url', label: 'Apply' },
];

function Cell({ col, value }) {
  if (col === 'application_url') {
    return value && value !== '' ? (
      <a
        href={value}
        target="_blank"
        rel="noopener noreferrer"
        className="text-green-primary hover:underline text-xs font-medium"
      >
        Apply →
      </a>
    ) : (
      <span className="text-text-muted text-xs">—</span>
    );
  }

  const display = value || '—';
  return (
    <span className="text-xs text-text-dark" title={display}>
      {display}
    </span>
  );
}

export default function JobTable({ jobs }) {
  const [page, setPage] = useState(1);
  const totalPages = Math.max(1, Math.ceil(jobs.length / PAGE_SIZE));

  // Reset to page 1 when filters change and the current page no longer exists.
  const safePage = Math.min(page, totalPages);
  const pageJobs = jobs.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  return (
    <div>
      <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-surface-border">
              {COLUMNS.map((col) => (
                <th
                  key={col.key}
                  className="pb-2 pr-4 text-xs font-bold uppercase tracking-widest text-text-muted whitespace-nowrap"
                >
                  {col.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {pageJobs.map((job, i) => (
              <tr
                key={`${job.title}-${job.employer}-${i}`}
                className="border-b border-surface-border last:border-0 hover:bg-green-light/30 transition-colors"
              >
                {COLUMNS.map((col) => (
                  <td key={col.key} className="py-2.5 pr-4 max-w-[200px] truncate">
                    <Cell col={col.key} value={job[col.key]} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex items-center justify-between mt-4">
          <p className="text-xs text-text-muted">
            Showing {((safePage - 1) * PAGE_SIZE) + 1}–{Math.min(safePage * PAGE_SIZE, jobs.length)} of {jobs.length.toLocaleString()} jobs
          </p>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={safePage === 1}
              className="px-3 py-1.5 text-xs border border-surface-border rounded hover:bg-surface-bg disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            >
              ← Prev
            </button>
            <span className="text-xs text-text-muted">
              Page {safePage} / {totalPages}
            </span>
            <button
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              disabled={safePage === totalPages}
              className="px-3 py-1.5 text-xs border border-surface-border rounded hover:bg-surface-bg disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            >
              Next →
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

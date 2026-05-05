import { subDays, parseISO, isValid, startOfDay } from 'date-fns';

/**
 * Count occurrences of each unique value in `field`, return top N sorted descending.
 * @param {object[]} jobs
 * @param {string}   field
 * @param {number}   n
 * @returns {{ name: string, value: number }[]}
 */
export function topN(jobs, field, n = 10) {
  const counts = {};
  for (const job of jobs) {
    const val = (job[field] || 'Unknown').trim();
    counts[val] = (counts[val] || 0) + 1;
  }
  return Object.entries(counts)
    .sort((a, b) => b[1] - a[1])
    .slice(0, n)
    .map(([name, value]) => ({ name, value }))
    .reverse(); // ascending for horizontal bar charts (smallest at top → largest at bottom)
}

/**
 * Group jobs by posted_date (YYYY-MM-DD string), return a sorted daily count array.
 * @param {object[]} jobs
 * @returns {{ date: string, jobs: number }[]}
 */
export function groupByDay(jobs) {
  const counts = {};
  for (const job of jobs) {
    if (!job.posted_date) continue;
    const day = job.posted_date.slice(0, 10);
    counts[day] = (counts[day] || 0) + 1;
  }
  return Object.entries(counts)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([date, jobs]) => ({ date, jobs }));
}

/**
 * Return sorted unique non-empty values from `field` across all jobs.
 * @param {object[]} jobs
 * @param {string}   field
 * @returns {string[]}
 */
export function uniqueValues(jobs, field) {
  const set = new Set();
  for (const job of jobs) {
    const val = (job[field] || '').trim();
    if (val && val !== 'Not Specified' && val !== 'Uncategorized' && val !== 'Unknown') {
      set.add(val);
    }
  }
  return [...set].sort();
}

/**
 * Apply all four filters to a job array.
 * The date filter operates on `posted_date` (ISO string, lexicographically comparable).
 *
 * @param {object[]} jobs
 * @param {{ category: string, employment: string, location: string, days: number }} filters
 * @returns {object[]}
 */
export function applyFilters(jobs, { category, employment, location, days }) {
  const cutoff = startOfDay(subDays(new Date(), days)).toISOString().slice(0, 10);

  return jobs.filter((job) => {
    if (category   !== 'All' && job.category        !== category)   return false;
    if (employment !== 'All' && job.employment_type !== employment) return false;
    if (location   !== 'All' && job.location        !== location)   return false;

    // Exclude jobs with no posted_date; keep only those within the window.
    if (!job.posted_date) return false;
    return job.posted_date.slice(0, 10) >= cutoff;
  });
}

/**
 * Find the most recent timestamp across multiple datetime fields.
 * Fields may contain ISO strings or null.
 * @param {object[]} jobs
 * @param {string[]} fields
 * @returns {Date|null}
 */
export function latestTimestamp(jobs, fields) {
  let latest = null;
  for (const job of jobs) {
    for (const field of fields) {
      const raw = job[field];
      if (!raw) continue;
      const d = typeof raw === 'string' ? parseISO(raw) : new Date(raw);
      if (isValid(d) && (!latest || d > latest)) latest = d;
    }
  }
  return latest;
}

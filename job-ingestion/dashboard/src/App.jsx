import { useState, useEffect, useMemo, useCallback } from 'react';
import { format, parseISO } from 'date-fns';
import Header       from './components/Header.jsx';
import MetricCard   from './components/MetricCard.jsx';
import Filters      from './components/Filters.jsx';
import CategoryChart    from './components/charts/CategoryChart.jsx';
import EmploymentChart  from './components/charts/EmploymentChart.jsx';
import LocationChart    from './components/charts/LocationChart.jsx';
import TimelineChart    from './components/charts/TimelineChart.jsx';
import JobTable     from './components/JobTable.jsx';
import { applyFilters, uniqueValues, latestTimestamp } from './utils/data.js';

const DEFAULT_DAYS = 30;

export default function App() {
  const [allJobs,    setAllJobs]    = useState([]);
  const [fetchedAt,  setFetchedAt]  = useState(null);
  const [loading,    setLoading]    = useState(true);
  const [error,      setError]      = useState(null);

  const [category,   setCategory]   = useState('All');
  const [employment, setEmployment] = useState('All');
  const [location,   setLocation]   = useState('All');
  const [days,       setDays]       = useState(DEFAULT_DAYS);

  const fetchJobs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch('/api/jobs');
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.error || `HTTP ${res.status}`);
      }
      const data = await res.json();
      setAllJobs(data.jobs || []);
      setFetchedAt(data.fetchedAt || null);
    } catch (err) {
      // Store the error for the banner but don't block the UI —
      // the dashboard renders normally with an empty dataset.
      setError(err.message);
      setAllJobs([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { fetchJobs(); }, [fetchJobs]);

  // Derive filter option lists from the full unfiltered dataset so that
  // dropdowns always show all possible values (not just those in the current window).
  const categoryOptions   = useMemo(() => uniqueValues(allJobs, 'category'),        [allJobs]);
  const employmentOptions = useMemo(() => uniqueValues(allJobs, 'employment_type'), [allJobs]);
  const locationOptions   = useMemo(() => uniqueValues(allJobs, 'location'),        [allJobs]);

  // Apply all four filters together — every chart and table uses this single array.
  const filtered = useMemo(
    () => applyFilters(allJobs, { category, employment, location, days }),
    [allJobs, category, employment, location, days]
  );

  const latestUpdate = useMemo(
    () => latestTimestamp(allJobs, ['updated_at', 'last_checked_at', 'created_at']),
    [allJobs]
  );

  const avgPerDay = filtered.length > 0 ? (filtered.length / days).toFixed(1) : '0';

  const formattedFetchedAt = fetchedAt
    ? format(parseISO(fetchedAt), 'dd MMM yyyy, HH:mm') + ' UTC'
    : null;

  const formattedLatestUpdate = latestUpdate
    ? format(latestUpdate, 'dd MMM yyyy, HH:mm') + ' UTC'
    : null;

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-surface-bg">
        <div className="text-center">
          <div className="w-10 h-10 border-4 border-green-primary border-t-transparent rounded-full animate-spin mx-auto mb-4" />
          <p className="text-text-muted text-sm">Connecting to MongoDB…</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-surface-bg">
      <div className="max-w-screen-2xl mx-auto px-6 py-5 space-y-4">

        <Header
          totalInCollection={allJobs.length}
          lastUpdated={formattedLatestUpdate}
          fetchedAt={formattedFetchedAt}
          onRefresh={fetchJobs}
        />

        {/* Subtle banner when data could not be loaded — no raw error text shown */}
        {error && (
          <div className="flex items-center justify-between gap-4 px-4 py-3 bg-surface-card border border-surface-border rounded text-sm text-text-muted">
            <span>No data available at the moment. Check your MongoDB connection or try again shortly.</span>
            <button
              onClick={fetchJobs}
              className="flex-shrink-0 px-3 py-1.5 text-xs border border-surface-border rounded hover:bg-surface-bg transition-colors"
            >
              Retry
            </button>
          </div>
        )}

        <Filters
          categoryOptions={categoryOptions}
          employmentOptions={employmentOptions}
          locationOptions={locationOptions}
          category={category}
          employment={employment}
          location={location}
          days={days}
          onCategory={setCategory}
          onEmployment={setEmployment}
          onLocation={setLocation}
          onDays={setDays}
        />

        {/* Metric cards */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <MetricCard label={`Jobs (Last ${days}d)`}  value={filtered.length.toLocaleString()} />
          <MetricCard label="Avg per Day"              value={avgPerDay} />
          <MetricCard label="Categories"               value={[...new Set(filtered.map(j => j.category))].length.toLocaleString()} />
          <MetricCard label="Locations"                value={[...new Set(filtered.map(j => j.location))].length.toLocaleString()} />
        </div>

        {filtered.length === 0 ? (
          <div className="card p-10 text-center text-text-muted text-sm">
            {allJobs.length === 0
              ? 'No job data available. The database may be empty or the connection could not be established.'
              : 'No jobs match the selected filters. Try widening the date range or clearing a filter.'}
          </div>
        ) : (
          <>
            {/* Charts row 1 */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="card p-4">
                <h3 className="text-sm font-semibold text-text-dark mb-3">Jobs by Category</h3>
                <CategoryChart jobs={filtered} />
              </div>
              <div className="card p-4">
                <h3 className="text-sm font-semibold text-text-dark mb-3">Jobs by Employment Type</h3>
                <EmploymentChart jobs={filtered} />
              </div>
            </div>

            {/* Charts row 2 */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="card p-4">
                <h3 className="text-sm font-semibold text-text-dark mb-3">Top Locations</h3>
                <LocationChart jobs={filtered} />
              </div>
              <div className="card p-4">
                <h3 className="text-sm font-semibold text-text-dark mb-3">
                  Jobs Posted — Last {days} Days
                </h3>
                <TimelineChart jobs={filtered} />
              </div>
            </div>

            {/* Table */}
            <div className="card p-4">
              <h3 className="text-sm font-semibold text-text-dark mb-3">
                Job Listings
                <span className="ml-2 text-xs font-normal text-text-muted">
                  {filtered.length.toLocaleString()} results
                </span>
              </h3>
              <JobTable jobs={filtered} />
            </div>
          </>
        )}

      </div>
    </div>
  );
}

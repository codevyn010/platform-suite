export default function Header({ totalInCollection, lastUpdated, fetchedAt, onRefresh }) {
  return (
    <div className="card p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
      <div>
        <h1 className="text-xl font-bold text-text-dark">
          <span className="text-green-primary">Zambia Jobs</span> Insights Dashboard
        </h1>
        <p className="text-xs text-text-muted mt-0.5">
          {totalInCollection.toLocaleString()} total jobs in collection
          {lastUpdated && <> &middot; Last scraped: {lastUpdated}</>}
          {fetchedAt    && <> &middot; Data loaded: {fetchedAt}</>}
        </p>
      </div>
      <button
        onClick={onRefresh}
        className="flex-shrink-0 px-4 py-2 bg-green-primary text-white text-sm font-medium rounded hover:bg-green-hover active:scale-95 transition-all"
      >
        Refresh data
      </button>
    </div>
  );
}

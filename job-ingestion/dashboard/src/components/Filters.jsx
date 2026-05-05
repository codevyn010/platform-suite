function Select({ label, value, options, onChange }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="section-label">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-full px-3 py-2 text-sm border border-surface-border rounded bg-white text-text-dark focus:outline-none focus:ring-2 focus:ring-green-primary focus:border-transparent"
      >
        <option value="All">All</option>
        {options.map((opt) => (
          <option key={opt} value={opt}>{opt}</option>
        ))}
      </select>
    </div>
  );
}

export default function Filters({
  categoryOptions, employmentOptions, locationOptions,
  category, employment, location, days,
  onCategory, onEmployment, onLocation, onDays,
}) {
  return (
    <div className="card p-4">
      <p className="section-label mb-3">Filters</p>
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">

        <Select
          label="Category"
          value={category}
          options={categoryOptions}
          onChange={onCategory}
        />

        <Select
          label="Employment Type"
          value={employment}
          options={employmentOptions}
          onChange={onEmployment}
        />

        <Select
          label="Location"
          value={location}
          options={locationOptions}
          onChange={onLocation}
        />

        <div className="flex flex-col gap-1">
          <span className="section-label">Posted in Last N Days</span>
          <div className="flex items-center gap-3 mt-1">
            <input
              type="range"
              min={1}
              max={90}
              value={days}
              onChange={(e) => onDays(Number(e.target.value))}
              className="flex-1 accent-green-primary cursor-pointer"
            />
            <span className="text-sm font-semibold text-green-primary w-10 text-right">
              {days}d
            </span>
          </div>
        </div>

      </div>
    </div>
  );
}

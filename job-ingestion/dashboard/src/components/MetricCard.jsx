export default function MetricCard({ label, value }) {
  return (
    <div className="card-top-accent p-4 text-center">
      <p className="text-3xl font-bold text-green-primary leading-tight">{value}</p>
      <p className="text-xs font-bold uppercase tracking-widest text-text-muted mt-1">{label}</p>
    </div>
  );
}

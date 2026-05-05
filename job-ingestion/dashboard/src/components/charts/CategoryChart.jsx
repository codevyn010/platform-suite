import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
} from 'recharts';
import { topN } from '../../utils/data.js';

const GREEN = '#28A745';

export default function CategoryChart({ jobs }) {
  const data = topN(jobs, 'category', 10);

  if (data.length === 0) {
    return <EmptyState />;
  }

  const barHeight = 36;
  const height = Math.max(280, data.length * barHeight);

  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} layout="vertical" margin={{ top: 4, right: 16, bottom: 4, left: 4 }}>
        <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#f0f0f0" />
        <XAxis type="number" tick={{ fontSize: 11, fill: '#6c757d' }} axisLine={false} tickLine={false} />
        <YAxis
          type="category"
          dataKey="name"
          width={180}
          tick={{ fontSize: 12, fill: GREEN }}
          axisLine={false}
          tickLine={false}
        />
        <Tooltip
          formatter={(value) => [value.toLocaleString(), 'Jobs']}
          contentStyle={{ fontSize: 13, borderRadius: 4 }}
          cursor={{ fill: '#f0f0f0' }}
        />
        <Bar dataKey="value" fill={GREEN} radius={[0, 3, 3, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}

function EmptyState() {
  return (
    <div className="flex items-center justify-center h-48 text-text-muted text-sm">
      No data for selected filters
    </div>
  );
}

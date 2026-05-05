import { PieChart, Pie, Cell, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import { topN } from '../../utils/data.js';

// Green palette from dark → light
const COLORS = ['#1a6b2e', '#28A745', '#48bb68', '#6fcf86', '#9fdcac', '#c8edcf'];

export default function EmploymentChart({ jobs }) {
  // topN returns ascending — reverse for pie so largest slice is first
  const data = topN(jobs, 'employment_type', 6).reverse();

  if (data.length === 0) {
    return <EmptyState />;
  }

  return (
    <ResponsiveContainer width="100%" height={300}>
      <PieChart>
        <Pie
          data={data}
          dataKey="value"
          nameKey="name"
          cx="50%"
          cy="50%"
          innerRadius="45%"
          outerRadius="70%"
          paddingAngle={2}
          label={({ name, percent }) =>
            percent > 0.04 ? `${(percent * 100).toFixed(0)}%` : ''
          }
          labelLine={false}
        >
          {data.map((_, i) => (
            <Cell key={i} fill={COLORS[i % COLORS.length]} />
          ))}
        </Pie>
        <Tooltip
          formatter={(value, name) => [value.toLocaleString() + ' jobs', name]}
          contentStyle={{ fontSize: 13, borderRadius: 4 }}
        />
        <Legend
          iconType="circle"
          iconSize={8}
          wrapperStyle={{ fontSize: 12 }}
        />
      </PieChart>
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

import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Dot,
} from 'recharts';
import { format, parseISO } from 'date-fns';
import { groupByDay } from '../../utils/data.js';

const GREEN = '#28A745';

function CustomDot({ cx, cy }) {
  return <circle cx={cx} cy={cy} r={3} fill={GREEN} stroke="white" strokeWidth={1.5} />;
}

export default function TimelineChart({ jobs }) {
  const data = groupByDay(jobs);

  if (data.length === 0) {
    return <EmptyState />;
  }

  return (
    <ResponsiveContainer width="100%" height={300}>
      <LineChart data={data} margin={{ top: 4, right: 16, bottom: 4, left: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#f0f0f0" />
        <XAxis
          dataKey="date"
          tick={{ fontSize: 11, fill: '#6c757d' }}
          tickFormatter={(d) => {
            try { return format(parseISO(d), 'MMM d'); } catch { return d; }
          }}
          axisLine={false}
          tickLine={false}
          interval="preserveStartEnd"
        />
        <YAxis
          tick={{ fontSize: 11, fill: '#6c757d' }}
          axisLine={false}
          tickLine={false}
          allowDecimals={false}
        />
        <Tooltip
          labelFormatter={(d) => {
            try { return format(parseISO(d), 'dd MMM yyyy'); } catch { return d; }
          }}
          formatter={(value) => [value.toLocaleString(), 'Jobs posted']}
          contentStyle={{ fontSize: 13, borderRadius: 4 }}
        />
        <Line
          type="monotone"
          dataKey="jobs"
          stroke={GREEN}
          strokeWidth={2}
          dot={<CustomDot />}
          activeDot={{ r: 5, fill: GREEN }}
        />
      </LineChart>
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

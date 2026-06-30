import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

const tooltipStyle = {
  contentStyle: { background: '#1e293b', border: '1px solid #334155', borderRadius: 6 },
  labelStyle: { color: '#f1f5f9', fontWeight: 600 },
  itemStyle: { color: '#94a3b8' },
};

export default function DriftChart({ data = [] }) {
  if (!data.length) {
    return <div className="empty-state">No drift data — load historical data with open + closing odds first.</div>;
  }

  // Aggregate to one bar per bookmaker
  const agg = {};
  for (const row of data) {
    if (!agg[row.bookmaker]) agg[row.bookmaker] = { total: 0, count: 0, kind: row.kind };
    agg[row.bookmaker].total += row.avg_drift;
    agg[row.bookmaker].count += 1;
  }

  const chartData = Object.entries(agg)
    .map(([name, { total, count, kind }]) => ({
      name,
      drift: parseFloat(((total / count) * 100).toFixed(3)),
      kind,
    }))
    .sort((a, b) => b.drift - a.drift);

  return (
    <ResponsiveContainer width="100%" height={Math.max(220, chartData.length * 42 + 60)}>
      <BarChart
        data={chartData}
        layout="vertical"
        margin={{ top: 10, right: 50, left: 90, bottom: 10 }}
      >
        <CartesianGrid strokeDasharray="3 3" stroke="#1e3a5f" horizontal={false} />
        <XAxis
          type="number"
          tickFormatter={v => `${v.toFixed(1)}%`}
          tick={{ fill: '#94a3b8', fontSize: 11 }}
          axisLine={{ stroke: '#334155' }}
          tickLine={false}
          label={{ value: 'Avg Open→Close Drift (L1 / 2 × 100)', position: 'insideBottomRight', offset: -4, fill: '#64748b', fontSize: 11 }}
        />
        <YAxis
          type="category"
          dataKey="name"
          tick={{ fill: '#94a3b8', fontSize: 12 }}
          axisLine={false}
          tickLine={false}
          width={85}
        />
        <Tooltip
          {...tooltipStyle}
          formatter={v => [`${v}%`, 'Avg Drift']}
        />
        <Bar dataKey="drift" radius={[0, 4, 4, 0]} maxBarSize={28}>
          {chartData.map(entry => (
            <Cell
              key={entry.name}
              fill={entry.kind === 'sharp' ? '#22c55e' : '#38bdf8'}
            />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

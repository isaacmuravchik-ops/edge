import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

const BOOK_COLORS = {
  Pinnacle: '#22c55e',
  Bet365: '#3b82f6',
  'William Hill': '#f97316',
  'VC Bet': '#a855f7',
  BetWin: '#ef4444',
  Interwetten: '#eab308',
};

const FALLBACK_COLORS = ['#38bdf8', '#f472b6', '#34d399', '#fb923c', '#a78bfa'];

function bookColor(name, idx) {
  return BOOK_COLORS[name] || FALLBACK_COLORS[idx % FALLBACK_COLORS.length];
}

const tooltipStyle = {
  contentStyle: { background: '#1e293b', border: '1px solid #334155', borderRadius: 6 },
  labelStyle: { color: '#f1f5f9', fontWeight: 600 },
  itemStyle: { color: '#94a3b8' },
};

export default function MarginChart({ data = [] }) {
  if (!data.length) {
    return <div className="empty-state">No margin data — load historical data first.</div>;
  }

  // Aggregate to one bar per bookmaker (average across leagues + seasons)
  const agg = {};
  for (const row of data) {
    if (row.avg_margin == null) continue;
    if (!agg[row.bookmaker]) agg[row.bookmaker] = { total: 0, count: 0 };
    agg[row.bookmaker].total += row.avg_margin;
    agg[row.bookmaker].count += 1;
  }

  const chartData = Object.entries(agg)
    .map(([name, { total, count }]) => ({
      name,
      margin: parseFloat(((total / count) * 100).toFixed(2)),
    }))
    .sort((a, b) => b.margin - a.margin);

  return (
    <ResponsiveContainer width="100%" height={320}>
      <BarChart data={chartData} margin={{ top: 16, right: 20, left: 16, bottom: 40 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="#1e3a5f" vertical={false} />
        <XAxis
          dataKey="name"
          tick={{ fill: '#94a3b8', fontSize: 12 }}
          axisLine={{ stroke: '#334155' }}
          tickLine={false}
          angle={-15}
          textAnchor="end"
          interval={0}
          dy={6}
        />
        <YAxis
          tickFormatter={v => `${v}%`}
          tick={{ fill: '#94a3b8', fontSize: 11 }}
          axisLine={false}
          tickLine={false}
          label={{ value: 'Avg Margin (%)', angle: -90, position: 'insideLeft', fill: '#64748b', fontSize: 12, dx: -8 }}
        />
        <Tooltip
          {...tooltipStyle}
          formatter={v => [`${v}%`, 'Average Margin']}
        />
        <Bar dataKey="margin" radius={[4, 4, 0, 0]} maxBarSize={60}>
          {chartData.map((entry, i) => (
            <Cell key={entry.name} fill={bookColor(entry.name, i)} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

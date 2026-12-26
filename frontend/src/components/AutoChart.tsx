import React from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { SQLResult } from '../types';
import { CHART_COLORS, prettyLabel } from '../utils/format';

interface AutoChartProps {
  result: SQLResult;
  mode: 'bar' | 'line';
  height?: number;
}

export const AutoChart: React.FC<AutoChartProps> = ({ result, mode, height = 280 }) => {
  const { x, y } = result.chart_hint;
  if (!x || !y.length || result.rows.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-slate-200 py-10 text-center text-xs text-slate-500">
        Chart view requires at least one category/time column and one numeric column. Switch to Table view to inspect results.
      </div>
    );
  }

  const data = result.rows.slice(0, 40).map((r) => {
    const pt: Record<string, unknown> = { _x: String(r[x] ?? '—') };
    y.forEach((col) => {
      pt[col] = typeof r[col] === 'number' ? r[col] : Number(r[col] ?? 0);
    });
    return pt;
  });

  return (
    <div style={{ width: '100%', height }} className="bg-white rounded-lg border border-slate-200 p-3">
      <ResponsiveContainer width="100%" height="100%">
        {mode === 'line' ? (
          <LineChart data={data} margin={{ top: 10, right: 20, left: 10, bottom: 20 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis dataKey="_x" tick={{ fontSize: 11, fill: '#64748b' }} angle={data.length > 10 ? -25 : 0} textAnchor={data.length > 10 ? 'end' : 'middle'} />
            <YAxis tick={{ fontSize: 11, fill: '#64748b' }} width={64} tickFormatter={(v) => (Math.abs(v) >= 1000 ? `${(v / 1000).toFixed(0)}k` : String(v))} />
            <Tooltip
              contentStyle={{ fontSize: 12, borderRadius: 8, border: '1px solid #e2e8f0', boxShadow: '0 4px 12px rgba(15,23,42,.08)' }}
              formatter={(value: unknown) => (typeof value === 'number' ? value.toLocaleString(undefined, { maximumFractionDigits: 2 }) : String(value))}
            />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            {y.map((col, idx) => (
              <Line
                key={col}
                type="monotone"
                dataKey={col}
                name={prettyLabel(col)}
                stroke={CHART_COLORS[idx % CHART_COLORS.length]}
                strokeWidth={2.3}
                dot={{ r: 3 }}
                activeDot={{ r: 5 }}
              />
            ))}
          </LineChart>
        ) : (
          <BarChart data={data} margin={{ top: 10, right: 20, left: 10, bottom: 24 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
            <XAxis dataKey="_x" tick={{ fontSize: 11, fill: '#64748b' }} angle={data.length > 7 ? -22 : 0} textAnchor={data.length > 7 ? 'end' : 'middle'} interval={0} />
            <YAxis tick={{ fontSize: 11, fill: '#64748b' }} width={64} tickFormatter={(v) => (Math.abs(v) >= 1000 ? `${(v / 1000).toFixed(0)}k` : String(v))} />
            <Tooltip
              contentStyle={{ fontSize: 12, borderRadius: 8, border: '1px solid #e2e8f0', boxShadow: '0 4px 12px rgba(15,23,42,.08)' }}
              formatter={(value: unknown) => (typeof value === 'number' ? value.toLocaleString(undefined, { maximumFractionDigits: 2 }) : String(value))}
            />
            <Legend wrapperStyle={{ fontSize: 11 }} />
            {y.map((col, idx) => (
              <Bar
                key={col}
                dataKey={col}
                name={prettyLabel(col)}
                fill={CHART_COLORS[idx % CHART_COLORS.length]}
                radius={[4, 4, 0, 0]}
              />
            ))}
          </BarChart>
        )}
      </ResponsiveContainer>
    </div>
  );
};

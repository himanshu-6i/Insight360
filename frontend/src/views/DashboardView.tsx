import React, { useCallback, useEffect, useState } from 'react';
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertCircle,
  ChevronDown,
  ChevronUp,
  Filter,
  Loader2,
  RotateCcw,
  SlidersHorizontal,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import { api } from '../api';
import { DataTable } from '../components/DataTable';
import type { DashboardResponse, DatasetMeta } from '../types';
import { CHART_COLORS, formatMetric, prettyLabel } from '../utils/format';

interface DashboardViewProps {
  dataset: DatasetMeta;
  onJumpToCleaning: () => void;
}

export const DashboardView: React.FC<DashboardViewProps> = ({ dataset, onJumpToCleaning }) => {
  const [data, setData] = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [granularity, setGranularity] = useState<'month' | 'quarter' | 'year'>('month');
  const [showRolling, setShowRolling] = useState(true);
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [filters, setFilters] = useState<Record<string, string[]>>({});
  const [showMapper, setShowMapper] = useState(false);
  const [showPreview, setShowPreview] = useState(false);

  const [primaryMetric, setPrimaryMetric] = useState<string>('');
  const [secondaryMetric, setSecondaryMetric] = useState<string>('');
  const [primaryDim, setPrimaryDim] = useState<string>('');
  const [secondaryDim, setSecondaryDim] = useState<string>('');

  // Reset overrides when switching dataset
  useEffect(() => {
    setFilters({});
    setDateFrom('');
    setDateTo('');
    setPrimaryMetric('');
    setSecondaryMetric('');
    setPrimaryDim('');
    setSecondaryDim('');
  }, [dataset.id]);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const resp = await api.dashboard({
        dataset_id: dataset.id,
        granularity,
        date_from: dateFrom || null,
        date_to: dateTo || null,
        filters,
        primary_metric: primaryMetric || null,
        secondary_metric: secondaryMetric || null,
        primary_dimension: primaryDim || null,
        secondary_dimension: secondaryDim || null,
      });
      setData(resp);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load dashboard');
    } finally {
      setLoading(false);
    }
  }, [dataset.id, granularity, dateFrom, dateTo, filters, primaryMetric, secondaryMetric, primaryDim, secondaryDim]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const toggleFilterValue = (col: string | null | undefined, val: string) => {
    if (!col) return;
    setFilters((prev) => {
      const existing = prev[col] || [];
      const exists = existing.includes(val);
      const nextVals = exists ? existing.filter((x) => x !== val) : [...existing, val];
      const next = { ...prev };
      if (nextVals.length === 0) {
        delete next[col];
      } else {
        next[col] = nextVals;
      }
      return next;
    });
  };

  const clearAllFilters = () => {
    setFilters({});
    setDateFrom('');
    setDateTo('');
  };

  const activeFilterCount =
    Object.values(filters).reduce((acc, arr) => acc + arr.length, 0) + (dateFrom ? 1 : 0) + (dateTo ? 1 : 0);

  if (error) {
    return (
      <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 flex items-center gap-3 text-rose-800">
        <AlertCircle className="h-5 w-5 shrink-0" />
        <div className="text-sm">{error}</div>
      </div>
    );
  }

  const primaryIsCurrency = Boolean(data?.config.is_currency_primary);
  const fmtPrimary = (v: number) => formatMetric(v, primaryIsCurrency ? 'currency' : 'number');

  return (
    <div className="space-y-4">
      {/* Low data quality banner */}
      {dataset.quality_score < 88 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50/90 px-4 py-3 text-xs text-amber-900">
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 text-amber-600 shrink-0" />
            <span>
              <strong>Data Quality Alert ({dataset.quality_score}/100):</strong> This dataset contains formatting, duplicate, or missing-value issues. Clean it first for reliable BI aggregation.
            </span>
          </div>
          <button
            onClick={onJumpToCleaning}
            className="rounded-lg bg-amber-600 px-3 py-1.5 font-semibold text-white hover:bg-amber-700 transition-colors"
          >
            Open Data Cleaning
          </button>
        </div>
      )}

      {/* Power BI Slicer & Control Ribbon */}
      <div className="rounded-xl border border-slate-200 bg-white p-3.5 shadow-card space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-700 mr-1">
              <Filter className="h-3.5 w-3.5 text-deloitte-greenDark" />
              <span>Slicers</span>
            </div>

            {data?.date_bounds.min && (
              <>
                <input
                  type="date"
                  value={dateFrom}
                  min={data.date_bounds.min || undefined}
                  max={data.date_bounds.max || undefined}
                  onChange={(e) => setDateFrom(e.target.value)}
                  className="rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-[11.5px] text-slate-700 focus:border-deloitte-greenDark focus:outline-none"
                  title="From Date"
                />
                <span className="text-xs text-slate-400">to</span>
                <input
                  type="date"
                  value={dateTo}
                  min={data.date_bounds.min || undefined}
                  max={data.date_bounds.max || undefined}
                  onChange={(e) => setDateTo(e.target.value)}
                  className="rounded-md border border-slate-200 bg-slate-50 px-2 py-1 text-[11.5px] text-slate-700 focus:border-deloitte-greenDark focus:outline-none"
                  title="To Date"
                />
              </>
            )}

            {/* Quick dropdown slicers */}
            {data &&
              Object.entries(data.slicer_options)
                .slice(0, 3)
                .map(([col, vals]) => {
                  const selected = filters[col]?.[0] || '';
                  return (
                    <select
                      key={col}
                      value={selected}
                      onChange={(e) => {
                        const v = e.target.value;
                        setFilters((prev) => {
                          const next = { ...prev };
                          if (!v) delete next[col];
                          else next[col] = [v];
                          return next;
                        });
                      }}
                      className={`rounded-md border px-2.5 py-1 text-[11.5px] font-medium outline-none cursor-pointer transition-colors ${
                        selected
                          ? 'border-deloitte-greenDark bg-deloitte-greenSoft text-deloitte-greenDeep'
                          : 'border-slate-200 bg-slate-50 text-slate-700'
                      }`}
                    >
                      <option value="">All {prettyLabel(col)}</option>
                      {vals.map((v) => (
                        <option key={v} value={v}>
                          {v}
                        </option>
                      ))}
                    </select>
                  );
                })}
          </div>

          <div className="flex items-center gap-2">
            {/* Period Granularity Toggle */}
            <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-[11px] font-semibold">
              {(['month', 'quarter', 'year'] as const).map((g) => (
                <button
                  key={g}
                  onClick={() => setGranularity(g)}
                  className={`rounded-md px-2.5 py-1 capitalize transition-all ${
                    granularity === g ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-800'
                  }`}
                >
                  {g}
                </button>
              ))}
            </div>

            <button
              onClick={() => setShowMapper((s) => !s)}
              className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-[11.5px] font-semibold transition-colors ${
                showMapper
                  ? 'border-slate-900 bg-slate-900 text-white'
                  : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-50'
              }`}
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              <span>Fields</span>
            </button>

            {activeFilterCount > 0 && (
              <button
                onClick={clearAllFilters}
                className="inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-rose-50 px-2.5 py-1.5 text-[11.5px] font-semibold text-rose-700 hover:bg-rose-100"
              >
                <RotateCcw className="h-3 w-3" />
                Clear ({activeFilterCount})
              </button>
            )}
          </div>
        </div>

        {/* Active Cross-Filter Chips */}
        {activeFilterCount > 0 && (
          <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-slate-100">
            <span className="text-[11px] text-slate-400 mr-1">Active cross-filters:</span>
            {Object.entries(filters).map(([col, vals]) =>
              vals.map((v) => (
                <button
                  key={`${col}-${v}`}
                  onClick={() => toggleFilterValue(col, v)}
                  className="inline-flex items-center gap-1 rounded-full bg-deloitte-greenSoft border border-deloitte-green/40 px-2.5 py-0.5 text-[11px] font-semibold text-deloitte-greenDeep hover:bg-lime-100"
                >
                  <span>{prettyLabel(col)}:</span>
                  <span>{v}</span>
                  <span className="ml-0.5 text-slate-500">×</span>
                </button>
              ))
            )}
            <span className="ml-auto text-[11px] font-medium text-slate-500 tabular-nums">
              Showing {data?.filtered_row_count.toLocaleString()} / {data?.total_row_count.toLocaleString()} rows
            </span>
          </div>
        )}

        {/* Dynamic Field Mapper Drawer (supports ANY uploaded Excel/CSV!) */}
        {showMapper && data && (
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 pt-3 border-t border-slate-100">
            <label className="text-[11px] font-semibold text-slate-600">
              Primary Metric
              <select
                value={primaryMetric || data.config.primary_metric || ''}
                onChange={(e) => setPrimaryMetric(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-200 bg-slate-50 px-2 py-1.5 text-xs text-slate-800"
              >
                {data.available_fields.measures.map((m) => (
                  <option key={m} value={m}>{prettyLabel(m)}</option>
                ))}
              </select>
            </label>
            <label className="text-[11px] font-semibold text-slate-600">
              Secondary Metric
              <select
                value={secondaryMetric || data.config.secondary_metric || ''}
                onChange={(e) => setSecondaryMetric(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-200 bg-slate-50 px-2 py-1.5 text-xs text-slate-800"
              >
                <option value="">None</option>
                {data.available_fields.measures.map((m) => (
                  <option key={m} value={m}>{prettyLabel(m)}</option>
                ))}
              </select>
            </label>
            <label className="text-[11px] font-semibold text-slate-600">
              Bar Dimension (Click-filter)
              <select
                value={primaryDim || data.config.primary_dimension || ''}
                onChange={(e) => setPrimaryDim(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-200 bg-slate-50 px-2 py-1.5 text-xs text-slate-800"
              >
                {data.available_fields.dimensions.map((d) => (
                  <option key={d} value={d}>{prettyLabel(d)}</option>
                ))}
              </select>
            </label>
            <label className="text-[11px] font-semibold text-slate-600">
              Mix Donut Dimension
              <select
                value={secondaryDim || data.config.secondary_dimension || ''}
                onChange={(e) => setSecondaryDim(e.target.value)}
                className="mt-1 w-full rounded-md border border-slate-200 bg-slate-50 px-2 py-1.5 text-xs text-slate-800"
              >
                {data.available_fields.dimensions.map((d) => (
                  <option key={d} value={d}>{prettyLabel(d)}</option>
                ))}
              </select>
            </label>
          </div>
        )}
      </div>

      {loading && !data ? (
        <div className="flex items-center justify-center py-24 text-slate-500 gap-2 text-sm">
          <Loader2 className="h-5 w-5 animate-spin text-deloitte-greenDark" />
          Computing executive analytics...
        </div>
      ) : data ? (
        <>
          {/* KPI Ribbon */}
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-3.5">
            {data.kpis.map((kpi, idx) => {
              const positive = (kpi.delta_pct ?? 0) >= 0;
              const sparkData = kpi.sparkline.map((v, i) => ({ i, v }));
              return (
                <div
                  key={kpi.id}
                  className="relative overflow-hidden rounded-xl border border-slate-200 bg-white p-4 shadow-card hover:shadow-cardHover transition-shadow"
                >
                  <div
                    className="absolute top-0 left-0 right-0 h-0.5"
                    style={{ backgroundColor: idx === 0 ? '#86BC25' : CHART_COLORS[idx % CHART_COLORS.length] }}
                  />
                  <div className="flex items-start justify-between gap-2">
                    <span className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                      {kpi.label}
                    </span>
                    {kpi.delta_pct !== null && (
                      <span
                        className={`inline-flex items-center gap-0.5 rounded-full px-1.5 py-0.5 text-[10px] font-bold tabular-nums ${
                          positive ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'
                        }`}
                      >
                        {positive ? <TrendingUp className="h-2.5 w-2.5" /> : <TrendingDown className="h-2.5 w-2.5" />}
                        {positive ? '+' : ''}
                        {kpi.delta_pct.toFixed(1)}%
                      </span>
                    )}
                  </div>
                  <div className="mt-1.5 text-[24px] font-bold tracking-tight text-slate-900 tabular-nums">
                    {formatMetric(kpi.value, kpi.format)}
                  </div>
                  <div className="mt-1 flex items-end justify-between gap-2">
                    <span className="text-[11px] text-slate-400">{kpi.delta_label}</span>
                    {sparkData.length > 2 && (
                      <div className="h-7 w-20">
                        <ResponsiveContainer width="100%" height="100%">
                          <LineChart data={sparkData}>
                            <Line
                              type="monotone"
                              dataKey="v"
                              stroke={idx === 0 ? '#86BC25' : '#0284C7'}
                              strokeWidth={1.8}
                              dot={false}
                            />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          {/* Primary Trend + Region Cross-Filter Row */}
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
            {/* Revenue & Profit Combo Trend */}
            <div className="xl:col-span-8 rounded-xl border border-slate-200 bg-white p-4 shadow-card">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                <div>
                  <h2 className="text-sm font-bold text-slate-900">
                    {prettyLabel(data.config.primary_metric)}
                    {data.config.secondary_metric ? ` & ${prettyLabel(data.config.secondary_metric)}` : ''} Trend
                  </h2>
                  <p className="text-[11px] text-slate-500">
                    Aggregated by {granularity} • Hover for period variance & margin
                  </p>
                </div>
                <label className="inline-flex items-center gap-1.5 text-[11px] font-medium text-slate-600 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={showRolling}
                    onChange={(e) => setShowRolling(e.target.checked)}
                    className="rounded accent-deloitte-greenDark"
                  />
                  3-Period Moving Avg
                </label>
              </div>
              {data.trend.length === 0 ? (
                <div className="py-20 text-center text-xs text-slate-400">
                  No date column available for time-series charting.
                </div>
              ) : (
                <div className="h-[290px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <ComposedChart data={data.trend} margin={{ top: 8, right: 16, left: 4, bottom: 8 }}>
                      <defs>
                        <linearGradient id="revGrad" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#86BC25" stopOpacity={0.28} />
                          <stop offset="95%" stopColor="#86BC25" stopOpacity={0.02} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                      <XAxis dataKey="period" tick={{ fontSize: 10.5, fill: '#64748b' }} minTickGap={18} />
                      <YAxis
                        tick={{ fontSize: 10.5, fill: '#64748b' }}
                        width={62}
                        tickFormatter={(v) => formatMetric(v, primaryIsCurrency ? 'currency' : 'number')}
                      />
                      <Tooltip
                        contentStyle={{
                          fontSize: 12,
                          borderRadius: 10,
                          border: '1px solid #e2e8f0',
                          boxShadow: '0 8px 24px rgba(15,23,42,.08)',
                        }}
                        formatter={(val: unknown, name: string) => [
                          typeof val === 'number' ? fmtPrimary(val) : String(val),
                          name,
                        ]}
                      />
                      <Area
                        type="monotone"
                        dataKey="primary"
                        name={prettyLabel(data.config.primary_metric)}
                        stroke="#4F770D"
                        strokeWidth={2.2}
                        fill="url(#revGrad)"
                      />
                      {data.config.secondary_metric && (
                        <Line
                          type="monotone"
                          dataKey="secondary"
                          name={prettyLabel(data.config.secondary_metric)}
                          stroke="#0284C7"
                          strokeWidth={2}
                          dot={false}
                        />
                      )}
                      {showRolling && (
                        <Line
                          type="monotone"
                          dataKey="rolling_avg"
                          name="3-Period Avg"
                          stroke="#0F172A"
                          strokeWidth={1.6}
                          strokeDasharray="5 4"
                          dot={false}
                        />
                      )}
                    </ComposedChart>
                  </ResponsiveContainer>
                </div>
              )}
            </div>

            {/* Click-to-Cross-Filter Bar Chart */}
            <div className="xl:col-span-4 rounded-xl border border-slate-200 bg-white p-4 shadow-card">
              <div className="mb-3">
                <h2 className="text-sm font-bold text-slate-900">
                  By {prettyLabel(data.config.primary_dimension)}
                </h2>
                <p className="text-[11px] text-slate-500">Click any bar to cross-filter entire dashboard</p>
              </div>
              <div className="h-[290px]">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={data.primary_breakdown}
                    layout="vertical"
                    margin={{ top: 4, right: 20, left: 6, bottom: 4 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                    <XAxis
                      type="number"
                      tick={{ fontSize: 10, fill: '#64748b' }}
                      tickFormatter={(v) => formatMetric(v, primaryIsCurrency ? 'currency' : 'number')}
                    />
                    <YAxis
                      type="category"
                      dataKey="name"
                      width={96}
                      tick={{ fontSize: 11, fill: '#334155', fontWeight: 500 }}
                    />
                    <Tooltip
                      contentStyle={{ fontSize: 12, borderRadius: 8, border: '1px solid #e2e8f0' }}
                      formatter={(val: unknown) => fmtPrimary(Number(val))}
                    />
                    <Bar
                      dataKey="value"
                      radius={[0, 5, 5, 0]}
                      className="cursor-pointer"
                      onClick={(entry) => entry?.name && toggleFilterValue(data.config.primary_dimension, String(entry.name))}
                    >
                      {data.primary_breakdown.map((entry, i) => {
                        const dim = data.config.primary_dimension || '';
                        const activeVals = filters[dim] || [];
                        const isDimmed = activeVals.length > 0 && !activeVals.includes(entry.name);
                        return (
                          <Cell
                            key={entry.name}
                            fill={i === 0 ? '#86BC25' : '#0F172A'}
                            fillOpacity={isDimmed ? 0.25 : i === 0 ? 1 : Math.max(0.55, 0.92 - i * 0.08)}
                          />
                        );
                      })}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Second Row: Donut Mix + Power BI Matrix Heatmap + Leaderboard */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            {/* Mix Donut */}
            <div className="lg:col-span-4 rounded-xl border border-slate-200 bg-white p-4 shadow-card">
              <div className="mb-2">
                <h2 className="text-sm font-bold text-slate-900">
                  {prettyLabel(data.config.secondary_dimension)} Mix
                </h2>
                <p className="text-[11px] text-slate-500">Click slice to slice KPIs & visuals</p>
              </div>
              <div className="h-[220px]">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={data.secondary_breakdown}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="50%"
                      innerRadius={56}
                      outerRadius={86}
                      paddingAngle={2}
                      className="cursor-pointer"
                      onClick={(entry) =>
                        entry?.name && toggleFilterValue(data.config.secondary_dimension, String(entry.name))
                      }
                    >
                      {data.secondary_breakdown.map((entry, i) => (
                        <Cell key={entry.name} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip
                      contentStyle={{ fontSize: 12, borderRadius: 8, border: '1px solid #e2e8f0' }}
                      formatter={(val: unknown) => fmtPrimary(Number(val))}
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div className="grid grid-cols-2 gap-x-3 gap-y-1.5 mt-1">
                {data.secondary_breakdown.slice(0, 6).map((item, idx) => (
                  <button
                    key={item.name}
                    onClick={() => toggleFilterValue(data.config.secondary_dimension, item.name)}
                    className="flex items-center justify-between text-left text-[11px] rounded px-1.5 py-0.5 hover:bg-slate-50 transition-colors"
                  >
                    <span className="flex items-center gap-1.5 truncate">
                      <span
                        className="h-2.5 w-2.5 rounded-sm shrink-0"
                        style={{ backgroundColor: CHART_COLORS[idx % CHART_COLORS.length] }}
                      />
                      <span className="truncate text-slate-700 font-medium">{item.name}</span>
                    </span>
                    <span className="font-semibold text-slate-900 tabular-nums ml-1">{item.share_pct}%</span>
                  </button>
                ))}
              </div>
            </div>

            {/* Segment × Category Matrix Heatmap */}
            <div className="lg:col-span-5 rounded-xl border border-slate-200 bg-white p-4 shadow-card overflow-hidden">
              <div className="mb-3">
                <h2 className="text-sm font-bold text-slate-900">
                  Performance Matrix ({prettyLabel(data.matrix.row_dim)} × {prettyLabel(data.matrix.col_dim)})
                </h2>
                <p className="text-[11px] text-slate-500">Conditional formatting scaled to cell intensity</p>
              </div>
              {data.matrix.rows.length === 0 ? (
                <div className="py-16 text-center text-xs text-slate-400">
                  Upload at least 2 categorical columns to display matrix heatmap.
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full border-collapse text-[11px]">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-500">
                        <th className="py-2 pr-2 text-left font-semibold">{prettyLabel(data.matrix.row_dim)}</th>
                        {data.matrix.columns.map((c) => (
                          <th key={c} className="px-2 py-2 text-right font-semibold whitespace-nowrap">
                            {c.split(' ')[0]}
                          </th>
                        ))}
                        <th className="pl-2 py-2 text-right font-bold text-slate-700">Total</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {data.matrix.rows.map((r) => (
                        <tr key={r.label}>
                          <td className="py-2 pr-2 font-semibold text-slate-800 whitespace-nowrap">{r.label}</td>
                          {data.matrix.columns.map((c) => {
                            const val = r.cells[c] ?? 0;
                            const ratio = data.matrix.max_value ? val / data.matrix.max_value : 0;
                            const bgAlpha = Math.max(0.05, Math.min(0.68, ratio * 0.72));
                            return (
                              <td
                                key={c}
                                className="px-2 py-2 text-right tabular-nums font-medium border border-white rounded"
                                style={{
                                  backgroundColor: `rgba(134, 188, 37, ${bgAlpha.toFixed(2)})`,
                                  color: ratio > 0.62 ? '#1a2e05' : '#1e293b',
                                }}
                                title={`${r.label} / ${c}: ${fmtPrimary(val)}`}
                              >
                                {fmtPrimary(val)}
                              </td>
                            );
                          })}
                          <td className="pl-2 py-2 text-right font-bold tabular-nums text-slate-900 bg-slate-50/70">
                            {fmtPrimary(r.total)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {/* Top Leaderboard with embedded data bars */}
            <div className="lg:col-span-3 rounded-xl border border-slate-200 bg-white p-4 shadow-card">
              <div className="mb-3">
                <h2 className="text-sm font-bold text-slate-900">
                  Top {prettyLabel(data.config.leader_column)}
                </h2>
                <p className="text-[11px] text-slate-500">Ranked by {prettyLabel(data.config.primary_metric)}</p>
              </div>
              <div className="space-y-2.5">
                {data.leaderboard.slice(0, 6).map((item, idx) => {
                  const maxVal = data.leaderboard[0]?.value || 1;
                  const pctWidth = Math.max(6, Math.round((item.value / maxVal) * 100));
                  return (
                    <div key={item.name} className="space-y-1">
                      <div className="flex items-center justify-between text-[11.5px] gap-2">
                        <span className="font-medium text-slate-800 truncate">
                          <span className="text-slate-400 mr-1.5 tabular-nums">{idx + 1}.</span>
                          {item.name}
                        </span>
                        <span className="font-bold text-slate-900 tabular-nums shrink-0">
                          {fmtPrimary(item.value)}
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        <div className="flex-1 h-1.5 rounded-full bg-slate-100 overflow-hidden">
                          <div
                            className="h-full rounded-full transition-all duration-300"
                            style={{
                              width: `${pctWidth}%`,
                              backgroundColor: idx === 0 ? '#86BC25' : '#0284C7',
                            }}
                          />
                        </div>
                        {item.margin_pct !== undefined && (
                          <span className="text-[10px] font-semibold text-slate-500 tabular-nums w-10 text-right">
                            {item.margin_pct}%
                          </span>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>

          {/* Collapsible Drill-Through Table */}
          <div className="rounded-xl border border-slate-200 bg-white shadow-card overflow-hidden">
            <button
              onClick={() => setShowPreview((p) => !p)}
              className="flex w-full items-center justify-between px-4 py-3 text-left hover:bg-slate-50 transition-colors"
            >
              <div>
                <span className="text-sm font-bold text-slate-900">Transaction Drill-Through Preview</span>
                <span className="ml-2 text-xs text-slate-500">
                  ({data.filtered_row_count.toLocaleString()} matching records)
                </span>
              </div>
              {showPreview ? <ChevronUp className="h-4 w-4 text-slate-500" /> : <ChevronDown className="h-4 w-4 text-slate-500" />}
            </button>
            {showPreview && (
              <div className="px-4 pb-4">
                <DataTable
                  columns={Object.keys(data.preview_rows[0] || {})}
                  rows={data.preview_rows}
                  compact
                  maxHeightClass="max-h-[300px]"
                />
              </div>
            )}
          </div>
        </>
      ) : null}
    </div>
  );
};

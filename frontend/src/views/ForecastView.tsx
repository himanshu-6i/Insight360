import React, { useCallback, useEffect, useState } from 'react';
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AlertCircle, Award, Download, Loader2, Sliders, TrendingUp } from 'lucide-react';
import { api } from '../api';
import type { DatasetMeta, ForecastResponse } from '../types';
import { exportRowsToCsv, formatMetric, prettyLabel } from '../utils/format';

interface ForecastViewProps {
  dataset: DatasetMeta;
}

export const ForecastView: React.FC<ForecastViewProps> = ({ dataset }) => {
  const [targetCol, setTargetCol] = useState(dataset.roles.default_primary_measure || '');
  const [dateCol, setDateCol] = useState(dataset.roles.default_date || '');
  const [frequency, setFrequency] = useState<'W' | 'ME' | 'QE'>('ME');
  const [horizon, setHorizon] = useState(6);
  const [model, setModel] = useState('auto');
  const [confidence, setConfidence] = useState<80 | 90 | 95>(90);
  const [growthPct, setGrowthPct] = useState(0);
  const [filterCol, setFilterCol] = useState('');
  const [filterVal, setFilterVal] = useState('');

  const [data, setData] = useState<ForecastResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setTargetCol(dataset.roles.default_primary_measure || '');
    setDateCol(dataset.roles.default_date || '');
    setFilterCol('');
    setFilterVal('');
    setGrowthPct(0);
  }, [dataset.id, dataset.roles.default_date, dataset.roles.default_primary_measure]);

  const run = useCallback(async () => {
    if (!dateCol || !targetCol) {
      setError('This dataset needs at least one date column and one numeric measure for forecasting.');
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await api.forecast({
        dataset_id: dataset.id,
        date_column: dateCol,
        target_column: targetCol,
        frequency,
        horizon,
        model,
        confidence_level: confidence,
        filter_column: filterCol && filterVal ? filterCol : null,
        filter_value: filterCol && filterVal ? filterVal : null,
        growth_scenario_pct: growthPct,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Forecast failed');
    } finally {
      setLoading(false);
    }
  }, [dataset.id, dateCol, targetCol, frequency, horizon, model, confidence, filterCol, filterVal, growthPct]);

  useEffect(() => {
    run();
  }, [run]);

  const isCurr = Boolean(
    targetCol && /revenue|sales|profit|cost|amount|price|income|budget|value/i.test(targetCol)
  );
  const fmt = (v: number) => formatMetric(v, isCurr ? 'currency' : 'number');

  // Bridge last actual point into forecast line so visual line connects seamlessly
  const chartData = (data?.timeline || []).map((pt, idx, arr) => {
    const isLastActual = !pt.is_future && idx + 1 < arr.length && arr[idx + 1].is_future;
    return {
      ...pt,
      forecastLine: isLastActual ? pt.actual : pt.forecast,
      scenarioLine: isLastActual ? pt.actual : pt.scenario_forecast,
      band: pt.lower !== null && pt.upper !== null ? [pt.lower, pt.upper] : null,
    };
  });

  return (
    <div className="space-y-4">
      {/* Control Panel */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-card space-y-3">
        <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3 text-[11px]">
          <label className="font-semibold text-slate-600">
            Target Metric
            <select
              value={targetCol}
              onChange={(e) => setTargetCol(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-800"
            >
              {dataset.roles.measure_columns.map((m) => (
                <option key={m} value={m}>{prettyLabel(m)}</option>
              ))}
            </select>
          </label>
          <label className="font-semibold text-slate-600">
            Frequency
            <select
              value={frequency}
              onChange={(e) => setFrequency(e.target.value as 'W' | 'ME' | 'QE')}
              className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-800"
            >
              <option value="W">Weekly</option>
              <option value="ME">Monthly</option>
              <option value="QE">Quarterly</option>
            </select>
          </label>
          <label className="font-semibold text-slate-600">
            Horizon (Periods)
            <select
              value={horizon}
              onChange={(e) => setHorizon(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-800"
            >
              {[3, 6, 9, 12, 18].map((h) => (
                <option key={h} value={h}>{h} periods</option>
              ))}
            </select>
          </label>
          <label className="font-semibold text-slate-600">
            ML Model
            <select
              value={model}
              onChange={(e) => setModel(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-800"
            >
              <option value="auto">Auto-Select Best (Backtest)</option>
              <option value="ensemble">Weighted Ensemble Blend</option>
              <option value="ridge">Ridge + Fourier Seasonality</option>
              <option value="random_forest">Random Forest Regressor</option>
              <option value="gradient_boosting">Gradient Boosting</option>
              <option value="seasonal_naive">Seasonal Naive + Drift</option>
            </select>
          </label>
          <label className="font-semibold text-slate-600">
            Confidence Band
            <select
              value={confidence}
              onChange={(e) => setConfidence(Number(e.target.value) as 80 | 90 | 95)}
              className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-800"
            >
              <option value={80}>80% Interval</option>
              <option value={90}>90% Interval</option>
              <option value={95}>95% Interval</option>
            </select>
          </label>
          <label className="font-semibold text-slate-600">
            Segment Scope
            <select
              value={filterCol && filterVal ? `${filterCol}::${filterVal}` : ''}
              onChange={(e) => {
                const v = e.target.value;
                if (!v) {
                  setFilterCol('');
                  setFilterVal('');
                } else {
                  const [c, val] = v.split('::');
                  setFilterCol(c);
                  setFilterVal(val);
                }
              }}
              className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-xs text-slate-800"
            >
              <option value="">Full Portfolio</option>
              {Object.entries(data?.filter_options || {}).map(([col, vals]) => (
                <optgroup key={col} label={prettyLabel(col)}>
                  {vals.map((val) => (
                    <option key={`${col}-${val}`} value={`${col}::${val}`}>
                      {val}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>
          </label>
        </div>

        {/* What-If Scenario Planning Slider */}
        <div className="flex flex-wrap items-center gap-4 pt-2 border-t border-slate-100">
          <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-700">
            <Sliders className="h-3.5 w-3.5 text-deloitte-greenDark" />
            <span>What-If Growth Scenario:</span>
          </div>
          <input
            type="range"
            min={-30}
            max={50}
            step={5}
            value={growthPct}
            onChange={(e) => setGrowthPct(Number(e.target.value))}
            className="flex-1 min-w-[160px] max-w-[320px] accent-deloitte-greenDark cursor-pointer"
          />
          <span
            className={`rounded-full px-2.5 py-0.5 text-xs font-bold tabular-nums ${
              growthPct > 0
                ? 'bg-emerald-50 text-emerald-700'
                : growthPct < 0
                ? 'bg-rose-50 text-rose-700'
                : 'bg-slate-100 text-slate-700'
            }`}
          >
            {growthPct > 0 ? '+' : ''}
            {growthPct}% vs baseline
          </span>
          {data && (
            <button
              onClick={() =>
                exportRowsToCsv(
                  `insight360_forecast_${targetCol}.csv`,
                  ['period', 'forecast', 'scenario_forecast', 'lower', 'upper'],
                  data.forecast_rows
                )
              }
              className="ml-auto inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" /> Export Forecast CSV
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading && !data ? (
        <div className="flex items-center justify-center py-24 text-sm text-slate-500 gap-2">
          <Loader2 className="h-5 w-5 animate-spin text-deloitte-greenDark" /> Training Scikit-learn models & running walk-forward backtest...
        </div>
      ) : data ? (
        <>
          {/* KPI Summary Strip */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-card">
              <div className="text-[11px] font-semibold uppercase text-slate-500">
                Projected Total ({data.horizon}p)
              </div>
              <div className="mt-1 text-2xl font-bold text-slate-900 tabular-nums">
                {fmt(data.summary.scenario_forecast_total)}
              </div>
              <div className="text-[11px] text-slate-400 mt-0.5">
                Baseline: {fmt(data.summary.base_forecast_total)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-card">
              <div className="text-[11px] font-semibold uppercase text-slate-500">Projected Growth</div>
              <div
                className={`mt-1 text-2xl font-bold tabular-nums flex items-center gap-1.5 ${
                  data.summary.projected_growth_pct >= 0 ? 'text-emerald-700' : 'text-rose-700'
                }`}
              >
                <TrendingUp className="h-5 w-5" />
                {data.summary.projected_growth_pct >= 0 ? '+' : ''}
                {data.summary.projected_growth_pct}%
              </div>
              <div className="text-[11px] text-slate-400 mt-0.5">vs prior {data.horizon} periods</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-card">
              <div className="text-[11px] font-semibold uppercase text-slate-500">Backtest MAPE / R²</div>
              <div className="mt-1 text-2xl font-bold text-slate-900 tabular-nums">
                {data.metrics.mape}%
              </div>
              <div className="text-[11px] text-slate-400 mt-0.5">
                R² {data.metrics.r2} • RMSE {fmt(data.metrics.rmse)}
              </div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-card">
              <div className="text-[11px] font-semibold uppercase text-slate-500">Peak Forecast Period</div>
              <div className="mt-1 text-2xl font-bold text-slate-900 tabular-nums">
                {data.summary.peak_period || '—'}
              </div>
              <div className="text-[11px] text-deloitte-greenDark font-semibold mt-0.5 truncate">
                {data.selected_model_label}
              </div>
            </div>
          </div>

          {/* Forecast Fan Chart */}
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-card">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
              <div>
                <h2 className="text-sm font-bold text-slate-900">
                  Actual, Holdout Backtest & {data.horizon}-Period Forecast ({data.scope})
                </h2>
                <p className="text-[11px] text-slate-500">
                  Shaded envelope represents empirical {data.confidence_level}% prediction interval expanding over horizon
                </p>
              </div>
              {loading && <Loader2 className="h-4 w-4 animate-spin text-deloitte-greenDark" />}
            </div>
            <div className="h-[340px]">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={chartData} margin={{ top: 12, right: 20, left: 6, bottom: 16 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="period" tick={{ fontSize: 10.5, fill: '#64748b' }} minTickGap={16} />
                  <YAxis tick={{ fontSize: 10.5, fill: '#64748b' }} width={64} tickFormatter={(v) => fmt(Number(v))} />
                  <Tooltip
                    contentStyle={{ fontSize: 12, borderRadius: 10, border: '1px solid #e2e8f0' }}
                    formatter={(val: unknown, name: string) => {
                      if (Array.isArray(val)) return [`${fmt(Number(val[0]))} – ${fmt(Number(val[1]))}`, name];
                      if (typeof val === 'number') return [fmt(val), name];
                      return [String(val), name];
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: 11.5 }} />
                  <Area
                    type="monotone"
                    dataKey="band"
                    name={`${data.confidence_level}% Confidence Band`}
                    fill="#86BC25"
                    fillOpacity={0.18}
                    stroke="none"
                  />
                  <Line
                    type="monotone"
                    dataKey="actual"
                    name="Actual Historical"
                    stroke="#0F172A"
                    strokeWidth={2.4}
                    dot={{ r: 2.5 }}
                    connectNulls={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="backtest"
                    name="Holdout Backtest"
                    stroke="#0284C7"
                    strokeWidth={2}
                    strokeDasharray="4 4"
                    dot={false}
                    connectNulls={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="forecastLine"
                    name="Baseline Forecast"
                    stroke="#4F770D"
                    strokeWidth={2.4}
                    dot={{ r: 3 }}
                    connectNulls={false}
                  />
                  {growthPct !== 0 && (
                    <Line
                      type="monotone"
                      dataKey="scenarioLine"
                      name={`Scenario (${growthPct > 0 ? '+' : ''}${growthPct}%)`}
                      stroke="#D97706"
                      strokeWidth={2.2}
                      strokeDasharray="6 3"
                      dot={{ r: 3 }}
                      connectNulls={false}
                    />
                  )}
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* Model Leaderboard & Drivers */}
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
            <div className="xl:col-span-7 rounded-xl border border-slate-200 bg-white p-5 shadow-card overflow-x-auto">
              <div className="flex items-center gap-2 mb-3">
                <Award className="h-4 w-4 text-deloitte-greenDark" />
                <h2 className="text-sm font-bold text-slate-900">
                  Walk-Forward Model Comparison ({data.holdout_periods}-period holdout)
                </h2>
              </div>
              <table className="w-full text-xs border-collapse">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500 text-left">
                    <th className="py-2 pr-3 font-semibold">Model</th>
                    <th className="py-2 px-2 text-right font-semibold">MAPE %</th>
                    <th className="py-2 px-2 text-right font-semibold">RMSE</th>
                    <th className="py-2 px-2 text-right font-semibold">MAE</th>
                    <th className="py-2 pl-2 text-right font-semibold">R²</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {data.leaderboard.map((row, idx) => {
                    const isSelected = row.model === data.selected_model;
                    return (
                      <tr
                        key={row.model}
                        onClick={() => setModel(row.model)}
                        className={`cursor-pointer transition-colors ${
                          isSelected ? 'bg-deloitte-greenSoft/60' : 'hover:bg-slate-50'
                        }`}
                      >
                        <td className="py-2.5 pr-3 font-semibold text-slate-800">
                          {row.label}
                          {idx === 0 && (
                            <span className="ml-2 rounded bg-deloitte-green/20 px-1.5 py-0.5 text-[9.5px] font-bold uppercase text-deloitte-greenDeep">
                              Best
                            </span>
                          )}
                        </td>
                        <td className="py-2.5 px-2 text-right tabular-nums font-bold text-slate-900">{row.mape}%</td>
                        <td className="py-2.5 px-2 text-right tabular-nums text-slate-600">{fmt(row.rmse)}</td>
                        <td className="py-2.5 px-2 text-right tabular-nums text-slate-600">{fmt(row.mae)}</td>
                        <td className="py-2.5 pl-2 text-right tabular-nums text-slate-700">{row.r2}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="xl:col-span-5 rounded-xl border border-slate-200 bg-white p-5 shadow-card space-y-3">
              <h2 className="text-sm font-bold text-slate-900">Key Trend & Planning Insights</h2>
              <ul className="space-y-2 text-xs text-slate-700 leading-relaxed">
                {data.drivers.map((d, i) => (
                  <li key={i} className="rounded-lg bg-slate-50 border border-slate-100 px-3 py-2">
                    {d}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
};

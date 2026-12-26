import React, { useCallback, useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts';
import { AlertOctagon, AlertTriangle, CheckCircle2, Download, Loader2, ShieldAlert } from 'lucide-react';
import { api } from '../api';
import type { AnomalyItem, AnomalyResponse, DatasetMeta } from '../types';
import { exportRowsToCsv, formatMetric, prettyLabel } from '../utils/format';

interface AnomalyViewProps {
  dataset: DatasetMeta;
}

export const AnomalyView: React.FC<AnomalyViewProps> = ({ dataset }) => {
  const [method, setMethod] = useState<'ensemble' | 'isolation_forest' | 'modified_zscore' | 'iqr'>('ensemble');
  const [contamination, setContamination] = useState(0.05);
  const [groupBy, setGroupBy] = useState('');
  const [data, setData] = useState<AnomalyResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedAnomaly, setSelectedAnomaly] = useState<AnomalyItem | null>(null);
  const [statusFilter, setStatusFilter] = useState<'All' | 'Open' | 'Reviewed' | 'Dismissed'>('All');

  const runDetect = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.detectAnomalies({
        dataset_id: dataset.id,
        method,
        contamination,
        group_by: groupBy || null,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Anomaly detection failed');
    } finally {
      setLoading(false);
    }
  }, [dataset.id, method, contamination, groupBy]);

  useEffect(() => {
    setSelectedAnomaly(null);
    runDetect();
  }, [runDetect]);

  const handleStatusChange = async (rowKey: string, nextStatus: 'Open' | 'Reviewed' | 'Dismissed') => {
    try {
      await api.updateAnomalyStatus(dataset.id, rowKey, nextStatus);
      setData((prev) => {
        if (!prev) return prev;
        const updated = prev.anomalies.map((a) =>
          a.row_key === rowKey ? { ...a, status: nextStatus } : a
        );
        return {
          ...prev,
          anomalies: updated,
          summary: {
            ...prev.summary,
            open_count: updated.filter((a) => a.status === 'Open').length,
          },
        };
      });
      if (selectedAnomaly?.row_key === rowKey) {
        setSelectedAnomaly({ ...selectedAnomaly, status: nextStatus });
      }
    } catch {
      // ignore silently
    }
  };

  const normalPts = data?.scatter.points.filter((p) => !p.is_anomaly) || [];
  const anomPts = data?.scatter.points.filter((p) => p.is_anomaly) || [];

  const filteredAnomalies = (data?.anomalies || []).filter(
    (a) => statusFilter === 'All' || a.status === statusFilter
  );

  return (
    <div className="space-y-4">
      {/* Control Toolbar */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-card flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-wrap items-end gap-3 text-[11px]">
          <label className="font-semibold text-slate-600">
            Detection Method
            <select
              value={method}
              onChange={(e) => setMethod(e.target.value as typeof method)}
              className="mt-1 block rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs text-slate-800"
            >
              <option value="ensemble">Ensemble Consensus (≥2 of 3)</option>
              <option value="isolation_forest">Isolation Forest (Multivariate ML)</option>
              <option value="modified_zscore">Modified Z-Score (MAD)</option>
              <option value="iqr">IQR Fence (Tukey Method)</option>
            </select>
          </label>
          <label className="font-semibold text-slate-600">
            Group Baseline By
            <select
              value={groupBy}
              onChange={(e) => setGroupBy(e.target.value)}
              className="mt-1 block rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs text-slate-800"
            >
              <option value="">Whole Dataset</option>
              {(data?.available_dimensions || dataset.roles.dimension_columns).slice(0, 6).map((d) => (
                <option key={d} value={d}>{prettyLabel(d)}</option>
              ))}
            </select>
          </label>
          <label className="font-semibold text-slate-600 min-w-[170px]">
            Sensitivity: <span className="text-slate-900 tabular-nums">{Math.round(contamination * 100)}%</span>
            <input
              type="range"
              min={0.01}
              max={0.15}
              step={0.01}
              value={contamination}
              onChange={(e) => setContamination(Number(e.target.value))}
              className="mt-2 block w-full accent-deloitte-greenDark cursor-pointer"
            />
          </label>
        </div>

        {data && (
          <button
            onClick={() =>
              exportRowsToCsv(
                `insight360_anomalies_${dataset.table_name}.csv`,
                ['row_key', 'severity', 'score', 'driver_feature', 'driver_value', 'status', 'reason'],
                filteredAnomalies.map((a) => ({
                  row_key: a.row_key,
                  severity: a.severity,
                  score: a.score,
                  driver_feature: a.driver_feature,
                  driver_value: a.driver_value,
                  status: a.status,
                  reason: a.reason,
                }))
              )
            }
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Download className="h-3.5 w-3.5" /> Export Alerts CSV
          </button>
        )}
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800">
          <AlertTriangle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading && !data ? (
        <div className="flex items-center justify-center py-24 text-sm text-slate-500 gap-2">
          <Loader2 className="h-5 w-5 animate-spin text-deloitte-greenDark" /> Running Isolation Forest, MAD & IQR detectors...
        </div>
      ) : data ? (
        <>
          {/* Summary KPI Ribbon */}
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3.5">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-card">
              <div className="text-[11px] font-semibold uppercase text-slate-500">Flagged Anomalies</div>
              <div className="mt-1 text-2xl font-bold text-slate-900 tabular-nums">
                {data.summary.anomaly_count}
              </div>
              <div className="text-[11px] text-slate-400">
                of {data.summary.total_records.toLocaleString()} records ({data.summary.anomaly_rate_pct}%)
              </div>
            </div>
            <div className="rounded-xl border border-rose-200 bg-rose-50/40 p-4 shadow-card">
              <div className="text-[11px] font-semibold uppercase text-rose-700 flex items-center gap-1">
                <AlertOctagon className="h-3.5 w-3.5" /> Critical Alerts
              </div>
              <div className="mt-1 text-2xl font-bold text-rose-700 tabular-nums">
                {data.summary.critical_count}
              </div>
              <div className="text-[11px] text-rose-600/80">High: {data.summary.high_count} • Med: {data.summary.medium_count}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-card">
              <div className="text-[11px] font-semibold uppercase text-slate-500">Negative Profit Exposure</div>
              <div className="mt-1 text-2xl font-bold text-slate-900 tabular-nums">
                {formatMetric(data.summary.negative_profit_exposure, 'currency')}
              </div>
              <div className="text-[11px] text-slate-400">Direct flagged deal losses</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-card">
              <div className="text-[11px] font-semibold uppercase text-slate-500">Open Reviews</div>
              <div className="mt-1 text-2xl font-bold text-amber-700 tabular-nums">
                {data.summary.open_count}
              </div>
              <div className="text-[11px] text-slate-400">Triage persisted in SQLite</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-card">
              <div className="text-[11px] font-semibold uppercase text-slate-500">Detector Votes</div>
              <div className="mt-1.5 space-y-0.5 text-[11px] text-slate-600 tabular-nums">
                <div className="flex justify-between"><span>Isolation Forest</span><strong>{data.method_counts.isolation_forest}</strong></div>
                <div className="flex justify-between"><span>MAD Z-Score</span><strong>{data.method_counts.modified_zscore}</strong></div>
                <div className="flex justify-between"><span>IQR Tukey</span><strong>{data.method_counts.iqr}</strong></div>
              </div>
            </div>
          </div>

          {/* Visuals Row: Multivariate Scatter + Breakdown Bar */}
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
            <div className="xl:col-span-7 rounded-xl border border-slate-200 bg-white p-4 shadow-card">
              <div className="mb-2">
                <h2 className="text-sm font-bold text-slate-900">
                  Anomaly Cluster Map: {prettyLabel(data.scatter.x_label)} vs {prettyLabel(data.scatter.y_label)}
                </h2>
                <p className="text-[11px] text-slate-500">Crimson points denote flagged outliers against normal slate baseline</p>
              </div>
              <div className="h-[270px]">
                <ResponsiveContainer width="100%" height="100%">
                  <ScatterChart margin={{ top: 10, right: 16, bottom: 16, left: 4 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis type="number" dataKey="x" name={prettyLabel(data.scatter.x_label)} tick={{ fontSize: 10.5, fill: '#64748b' }} />
                    <YAxis type="number" dataKey="y" name={prettyLabel(data.scatter.y_label)} tick={{ fontSize: 10.5, fill: '#64748b' }} />
                    <ZAxis type="number" dataKey="score" range={[28, 120]} />
                    <Tooltip
                      cursor={{ strokeDasharray: '3 3' }}
                      contentStyle={{ fontSize: 12, borderRadius: 8, border: '1px solid #e2e8f0' }}
                    />
                    <Scatter name="Normal Records" data={normalPts} fill="#94A3B8" fillOpacity={0.45} />
                    <Scatter name="Flagged Anomalies" data={anomPts} fill="#DC2626" fillOpacity={0.85} />
                  </ScatterChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="xl:col-span-5 rounded-xl border border-slate-200 bg-white p-4 shadow-card">
              <div className="mb-2">
                <h2 className="text-sm font-bold text-slate-900">
                  Anomalies by {prettyLabel(data.breakdown_dim)}
                </h2>
                <p className="text-[11px] text-slate-500">Concentration of risk flags across segments</p>
              </div>
              <div className="h-[270px]">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.breakdown} margin={{ top: 10, right: 16, left: 0, bottom: 20 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                    <XAxis dataKey="dim" tick={{ fontSize: 10.5, fill: '#475569' }} angle={-15} textAnchor="end" interval={0} />
                    <YAxis tick={{ fontSize: 10.5, fill: '#64748b' }} />
                    <Tooltip contentStyle={{ fontSize: 12, borderRadius: 8, border: '1px solid #e2e8f0' }} />
                    <Bar dataKey="anomalies" name="Flagged Alerts" fill="#DC2626" radius={[5, 5, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Root-Cause Investigation Table */}
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-card space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <ShieldAlert className="h-4 w-4 text-rose-600" />
                <h2 className="text-sm font-bold text-slate-900">Root-Cause Investigation Queue</h2>
              </div>
              <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-[11px] font-semibold">
                {(['All', 'Open', 'Reviewed', 'Dismissed'] as const).map((st) => (
                  <button
                    key={st}
                    onClick={() => setStatusFilter(st)}
                    className={`rounded px-2.5 py-1 transition-colors ${
                      statusFilter === st ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500'
                    }`}
                  >
                    {st}
                  </button>
                ))}
              </div>
            </div>

            <div className="overflow-auto max-h-[420px] rounded-lg border border-slate-200">
              <table className="min-w-full text-left text-xs border-collapse">
                <thead className="sticky top-0 bg-slate-50 border-b border-slate-200 text-slate-600">
                  <tr>
                    <th className="px-3 py-2.5 font-semibold">Record ID</th>
                    <th className="px-3 py-2.5 font-semibold">Severity</th>
                    <th className="px-3 py-2.5 font-semibold">Risk Score</th>
                    <th className="px-3 py-2.5 font-semibold">Detectors</th>
                    <th className="px-3 py-2.5 font-semibold">Root-Cause Explanation</th>
                    <th className="px-3 py-2.5 font-semibold">Triage Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredAnomalies.map((a) => (
                    <tr
                      key={a.row_key}
                      onClick={() => setSelectedAnomaly(a)}
                      className="cursor-pointer hover:bg-slate-50 transition-colors"
                    >
                      <td className="px-3 py-2.5 font-mono text-[11px] font-bold text-slate-800 whitespace-nowrap">
                        {a.row_key}
                        {a.date && <div className="font-sans text-[10px] font-normal text-slate-400">{a.date}</div>}
                      </td>
                      <td className="px-3 py-2.5 whitespace-nowrap">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                            a.severity === 'Critical'
                              ? 'bg-rose-100 text-rose-700'
                              : a.severity === 'High'
                              ? 'bg-amber-100 text-amber-800'
                              : 'bg-slate-100 text-slate-700'
                          }`}
                        >
                          {a.severity}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 whitespace-nowrap tabular-nums">
                        <div className="flex items-center gap-2">
                          <span className="font-bold text-slate-900 w-9">{a.score.toFixed(0)}</span>
                          <div className="w-16 h-1.5 rounded-full bg-slate-100 overflow-hidden">
                            <div
                              className="h-full rounded-full"
                              style={{
                                width: `${a.score}%`,
                                backgroundColor: a.score >= 75 ? '#DC2626' : a.score >= 52 ? '#D97706' : '#64748B',
                              }}
                            />
                          </div>
                        </div>
                      </td>
                      <td className="px-3 py-2.5 whitespace-nowrap">
                        <div className="flex flex-wrap gap-1">
                          {a.methods_hit.map((m) => (
                            <span
                              key={m}
                              className="rounded bg-slate-100 px-1.5 py-0.5 text-[9.5px] font-semibold text-slate-600"
                            >
                              {m.split(' ')[0]}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td className="px-3 py-2.5 text-slate-700 max-w-[380px] leading-snug">{a.reason}</td>
                      <td className="px-3 py-2.5 whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                        <select
                          value={a.status}
                          onChange={(e) =>
                            handleStatusChange(a.row_key, e.target.value as 'Open' | 'Reviewed' | 'Dismissed')
                          }
                          className={`rounded-md border px-2 py-1 text-[11px] font-semibold outline-none cursor-pointer ${
                            a.status === 'Reviewed'
                              ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                              : a.status === 'Dismissed'
                              ? 'border-slate-200 bg-slate-100 text-slate-600'
                              : 'border-amber-200 bg-amber-50 text-amber-800'
                          }`}
                        >
                          <option value="Open">Open</option>
                          <option value="Reviewed">Reviewed</option>
                          <option value="Dismissed">Dismissed</option>
                        </select>
                      </td>
                    </tr>
                  ))}
                  {filteredAnomalies.length === 0 && (
                    <tr>
                      <td colSpan={6} className="py-10 text-center text-slate-400">
                        <CheckCircle2 className="mx-auto h-5 w-5 text-emerald-500 mb-1" />
                        No anomalies match the selected filter.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Detail Modal Drawer */}
          {selectedAnomaly && (
            <div className="rounded-xl border border-slate-300 bg-slate-900 text-slate-100 p-5 shadow-xl space-y-3">
              <div className="flex items-start justify-between">
                <div>
                  <div className="text-[10.5px] uppercase tracking-widest text-deloitte-green font-bold">
                    Full Record Inspection — {selectedAnomaly.row_key}
                  </div>
                  <div className="text-sm font-semibold text-white mt-0.5">{selectedAnomaly.reason}</div>
                </div>
                <button
                  onClick={() => setSelectedAnomaly(null)}
                  className="rounded-lg bg-slate-800 px-3 py-1 text-xs font-semibold hover:bg-slate-700"
                >
                  Close
                </button>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-2.5">
                {Object.entries(selectedAnomaly.record).map(([k, v]) => (
                  <div key={k} className="rounded-lg bg-slate-800/80 border border-slate-700/70 p-2">
                    <div className="text-[9.5px] uppercase tracking-wider text-slate-400 truncate">{k}</div>
                    <div className="text-xs font-semibold text-white mt-0.5 truncate">
                      {v === null || v === undefined ? 'NULL' : String(v)}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      ) : null}
    </div>
  );
};

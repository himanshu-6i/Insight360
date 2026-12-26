import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  Download,
  FileBarChart2,
  FileCode2,
  FileText,
  Loader2,
  Printer,
  Sparkles,
} from 'lucide-react';
import { api } from '../api';
import type { BusinessReport, DatasetMeta } from '../types';
import { formatMetric } from '../utils/format';

interface ReportsViewProps {
  dataset: DatasetMeta;
}

export const ReportsView: React.FC<ReportsViewProps> = ({ dataset }) => {
  const [title, setTitle] = useState('');
  const [focusArea, setFocusArea] = useState<'executive' | 'sales_growth' | 'risk_governance' | 'operations'>('executive');
  const [horizon, setHorizon] = useState(6);
  const [reports, setReports] = useState<BusinessReport[]>([]);
  const [active, setActive] = useState<BusinessReport | null>(null);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadReports = useCallback(async () => {
    try {
      const res = await api.listReports(dataset.id);
      setReports(res.reports);
      if (res.reports.length > 0 && !active) {
        setActive(res.reports[0]);
      }
    } catch {
      // ignore
    }
  }, [dataset.id, active]);

  useEffect(() => {
    setActive(null);
    loadReports();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dataset.id]);

  const handleGenerate = async () => {
    setGenerating(true);
    setError(null);
    try {
      const rep = await api.generateReport({
        dataset_id: dataset.id,
        title: title.trim() || null,
        focus_area: focusArea,
        horizon,
        use_llm: true,
      });
      setActive(rep);
      setReports((prev) => [rep, ...prev]);
      setTitle('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Report generation failed');
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* Generator Toolbar */}
      <div className="no-print rounded-xl border border-slate-200 bg-white p-4 shadow-card space-y-3">
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
          <label className="md:col-span-5 text-[11px] font-semibold text-slate-600">
            Report Title (Optional)
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder={`Executive Intelligence Brief — ${dataset.name}`}
              className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-800 focus:border-deloitte-greenDark focus:outline-none"
            />
          </label>
          <label className="md:col-span-3 text-[11px] font-semibold text-slate-600">
            Strategic Focus
            <select
              value={focusArea}
              onChange={(e) => setFocusArea(e.target.value as typeof focusArea)}
              className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-800"
            >
              <option value="executive">Executive Board Summary</option>
              <option value="sales_growth">Sales & Growth Opportunities</option>
              <option value="risk_governance">Risk, Margin & Governance</option>
              <option value="operations">Forecast & Operations Plan</option>
            </select>
          </label>
          <label className="md:col-span-2 text-[11px] font-semibold text-slate-600">
            Forecast Horizon
            <select
              value={horizon}
              onChange={(e) => setHorizon(Number(e.target.value))}
              className="mt-1 w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-800"
            >
              <option value={3}>3 periods</option>
              <option value={6}>6 periods</option>
              <option value={12}>12 periods</option>
            </select>
          </label>
          <div className="md:col-span-2">
            <button
              onClick={handleGenerate}
              disabled={generating}
              className="w-full inline-flex items-center justify-center gap-1.5 rounded-lg bg-deloitte-navy py-2 px-3 text-xs font-bold text-white hover:bg-slate-800 disabled:opacity-60"
            >
              {generating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5 text-deloitte-green" />}
              Generate Brief
            </button>
          </div>
        </div>

        {/* Saved history strip */}
        {reports.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-slate-100">
            <span className="text-[10.5px] font-semibold uppercase tracking-wider text-slate-400">Saved:</span>
            {reports.slice(0, 6).map((r) => (
              <button
                key={r.id}
                onClick={() => setActive(r)}
                className={`rounded-full px-3 py-1 text-[11px] font-medium border transition-colors ${
                  active?.id === r.id
                    ? 'border-deloitte-greenDark bg-deloitte-greenSoft text-deloitte-greenDeep font-semibold'
                    : 'border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100'
                }`}
              >
                {r.title.slice(0, 34)} ({r.created_at.slice(0, 10)})
              </button>
            ))}
          </div>
        )}
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-800">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Rendered Executive Consulting Report */}
      {!active ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white/70 py-16 text-center space-y-3">
          <FileBarChart2 className="mx-auto h-9 w-9 text-slate-300" />
          <div className="text-sm font-bold text-slate-700">Generate an Executive AI Business Brief</div>
          <p className="text-xs text-slate-500 max-w-md mx-auto">
            Synthesizes live SQL KPIs, Scikit-learn forecasts, anomaly exposure, data quality scores, and prioritized P1/P2/P3 consulting recommendations into a board-ready PDF, HTML, or Markdown report.
          </p>
          <button
            onClick={handleGenerate}
            disabled={generating}
            className="inline-flex items-center gap-2 rounded-lg bg-deloitte-greenDark px-4 py-2 text-xs font-bold text-white hover:bg-deloitte-greenDeep"
          >
            {generating ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
            Generate Report Now
          </button>
        </div>
      ) : (
        <div className="print-full max-w-[960px] mx-auto rounded-2xl border border-slate-200 bg-white shadow-card overflow-hidden">
          {/* Export bar */}
          <div className="no-print flex flex-wrap items-center justify-between gap-2 bg-slate-50 border-b border-slate-200 px-5 py-2.5">
            <span className="text-[11px] font-semibold text-slate-600">
              Engine: <strong className="text-slate-900">{active.engine}</strong>
            </span>
            <div className="flex flex-wrap items-center gap-1.5">
              <a
                href={`/api/reports/${active.id}/export?format=pdf`}
                className="inline-flex items-center gap-1 rounded-md bg-deloitte-navy px-2.5 py-1.5 text-[11px] font-bold text-white hover:bg-slate-800"
              >
                <Download className="h-3.5 w-3.5 text-deloitte-green" /> PDF
              </a>
              <a
                href={`/api/reports/${active.id}/export?format=html`}
                className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
              >
                <FileCode2 className="h-3.5 w-3.5" /> HTML
              </a>
              <a
                href={`/api/reports/${active.id}/export?format=md`}
                className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
              >
                <FileText className="h-3.5 w-3.5" /> Markdown
              </a>
              <button
                onClick={() => window.print()}
                className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
              >
                <Printer className="h-3.5 w-3.5" /> Print
              </button>
            </div>
          </div>

          {/* Navy Banner */}
          <div className="bg-deloitte-navy text-white px-8 py-7 border-b-4 border-deloitte-green">
            <div className="text-[10.5px] font-bold uppercase tracking-[0.16em] text-deloitte-green">
              Insight360 • Enterprise Intelligence Brief
            </div>
            <h1 className="text-2xl font-bold tracking-tight mt-1.5">{active.title}</h1>
            <div className="text-xs text-slate-300 mt-2">
              Dataset: {active.dataset_name} &nbsp;|&nbsp; Report ID: {active.id} &nbsp;|&nbsp; Generated: {active.created_at}
            </div>
          </div>

          {/* Report Body */}
          <div className="p-8 space-y-6">
            <section>
              <h2 className="text-sm font-bold uppercase tracking-wider text-slate-900 mb-2">
                Executive Summary
              </h2>
              <p className="text-[13.5px] leading-relaxed text-slate-700 bg-slate-50 border border-slate-200 rounded-xl p-4">
                {active.executive_summary}
              </p>
            </section>

            <section className="grid grid-cols-2 md:grid-cols-4 gap-3">
              {active.kpi_scorecard.slice(0, 4).map((k) => (
                <div key={k.id} className="rounded-xl border border-slate-200 p-3.5 bg-white">
                  <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">{k.label}</div>
                  <div className="text-xl font-bold text-slate-900 tabular-nums mt-1">
                    {formatMetric(k.value, k.format)}
                  </div>
                  <div className="text-[11px] font-semibold text-deloitte-greenDark mt-0.5">
                    {k.delta_pct !== null ? `${k.delta_pct >= 0 ? '+' : ''}${k.delta_pct}% ${k.delta_label}` : k.delta_label}
                  </div>
                </div>
              ))}
            </section>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {active.sections.map((sec) => (
                <section key={sec.heading} className="space-y-2">
                  <h2 className="text-sm font-bold text-slate-900 border-l-4 border-deloitte-green pl-2.5">
                    {sec.heading}
                  </h2>
                  <ul className="space-y-1.5 text-[12.5px] text-slate-700 leading-relaxed pl-4 list-disc">
                    {sec.bullets.map((b, i) => (
                      <li key={i}>{b}</li>
                    ))}
                  </ul>
                </section>
              ))}
            </div>

            <section className="space-y-3 pt-2 border-t border-slate-100">
              <h2 className="text-sm font-bold text-slate-900 border-l-4 border-sky-600 pl-2.5">
                Prioritized Strategic Recommendations
              </h2>
              <div className="space-y-2.5">
                {active.recommendations.map((rec, i) => (
                  <div
                    key={i}
                    className="rounded-xl border border-slate-200 border-l-4 border-l-sky-600 bg-slate-50/70 p-4"
                  >
                    <div className="text-[10.5px] font-bold uppercase tracking-wider text-sky-700">
                      {rec.priority}
                    </div>
                    <div className="text-sm font-bold text-slate-900 mt-0.5">{rec.title}</div>
                    <div className="text-xs text-slate-700 mt-1 leading-relaxed">{rec.action}</div>
                    <div className="text-xs font-semibold text-deloitte-greenDark mt-2">
                      Expected Impact: {rec.expected_impact}
                    </div>
                  </div>
                ))}
              </div>
            </section>

            <div className="pt-4 border-t border-slate-200 flex items-center justify-between text-[10.5px] text-slate-400">
              <span>Insight360 — Data Analytics & Enterprise AI Platform</span>
              <span>Zero hallucinated figures • Strictly grounded in live SQLite & ML outputs</span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

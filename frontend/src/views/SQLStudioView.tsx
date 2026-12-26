import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  BarChart2,
  Clock,
  Download,
  LineChart as LineChartIcon,
  Loader2,
  Play,
  ShieldCheck,
  Table2,
  Terminal,
} from 'lucide-react';
import { api } from '../api';
import { AutoChart } from '../components/AutoChart';
import { DataTable } from '../components/DataTable';
import type { DatasetMeta, SQLResult, SQLTemplate } from '../types';
import { exportRowsToCsv } from '../utils/format';

interface SQLStudioViewProps {
  dataset: DatasetMeta;
  initialSql?: string;
}

export const SQLStudioView: React.FC<SQLStudioViewProps> = ({ dataset, initialSql }) => {
  const [schemaTables, setSchemaTables] = useState<
    { dataset_id: string; name: string; table_name: string; row_count: number; columns: DatasetMeta['schema'] }[]
  >([]);
  const [templates, setTemplates] = useState<SQLTemplate[]>([]);
  const [history, setHistory] = useState<
    { id: number; sql_text: string; row_count: number; execution_ms: number; source: string; prompt: string | null }[]
  >([]);
  const [leftTab, setLeftTab] = useState<'schema' | 'templates' | 'history'>('templates');

  const [sql, setSql] = useState(
    initialSql ||
      `SELECT *\nFROM "${dataset.table_name}"\nLIMIT 25;`
  );
  const [result, setResult] = useState<SQLResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [viewMode, setViewMode] = useState<'table' | 'bar' | 'line'>('table');

  useEffect(() => {
    if (initialSql) {
      setSql(initialSql);
    }
  }, [initialSql]);

  const loadSidebars = useCallback(async () => {
    const [sRes, tRes, hRes] = await Promise.all([
      api.sqlSchema(),
      api.sqlTemplates(dataset.id),
      api.sqlHistory(),
    ]);
    setSchemaTables(sRes.tables);
    setTemplates(tRes.templates);
    setHistory(hRes.history);
    if (!initialSql && tRes.templates.length > 0) {
      setSql(tRes.templates[0].sql);
    }
  }, [dataset.id, initialSql]);

  useEffect(() => {
    loadSidebars().catch(() => {});
  }, [loadSidebars]);

  const runQuery = async (overrideSql?: string) => {
    const queryText = (overrideSql ?? sql).trim();
    if (!queryText) return;
    setRunning(true);
    setError(null);
    try {
      const res = await api.sqlExecute(queryText, dataset.id, 500);
      setResult(res);
      setViewMode(res.chart_hint.type === 'line' ? 'line' : res.chart_hint.type === 'bar' ? 'bar' : 'table');
      api.sqlHistory().then((h) => setHistory(h.history)).catch(() => {});
    } catch (err) {
      setError(err instanceof Error ? err.message : 'SQL execution failed');
    } finally {
      setRunning(false);
    }
  };

  const insertSnippet = (text: string) => {
    setSql((prev) => (prev.endsWith(' ') || prev.endsWith('\n') ? `${prev}${text}` : `${prev} ${text}`));
  };

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
      {/* Left Explorer Panel */}
      <div className="xl:col-span-3 rounded-xl border border-slate-200 bg-white shadow-card flex flex-col max-h-[calc(100vh-140px)] overflow-hidden">
        <div className="grid grid-cols-3 border-b border-slate-200 bg-slate-50 text-[11px] font-semibold">
          {(['templates', 'schema', 'history'] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setLeftTab(tab)}
              className={`py-2.5 capitalize border-b-2 transition-colors ${
                leftTab === tab
                  ? 'border-deloitte-greenDark text-slate-900 bg-white'
                  : 'border-transparent text-slate-500 hover:text-slate-800'
              }`}
            >
              {tab}
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-y-auto p-3 space-y-2">
          {leftTab === 'templates' &&
            templates.map((tpl) => (
              <button
                key={tpl.id}
                onClick={() => {
                  setSql(tpl.sql);
                  runQuery(tpl.sql);
                }}
                className="w-full text-left rounded-lg border border-slate-200 bg-slate-50/70 p-2.5 hover:border-deloitte-greenDark hover:bg-deloitte-greenSoft/40 transition-colors"
              >
                <div className="text-[10px] font-bold uppercase tracking-wider text-deloitte-greenDark">
                  {tpl.category}
                </div>
                <div className="text-xs font-bold text-slate-900 mt-0.5">{tpl.title}</div>
                <div className="text-[11px] text-slate-500 mt-0.5 leading-snug">{tpl.description}</div>
              </button>
            ))}

          {leftTab === 'schema' &&
            schemaTables.map((tbl) => (
              <div key={tbl.dataset_id} className="rounded-lg border border-slate-200 overflow-hidden">
                <button
                  onClick={() => insertSnippet(`"${tbl.table_name}"`)}
                  className="w-full flex items-center justify-between bg-slate-50 px-2.5 py-2 text-left hover:bg-slate-100"
                >
                  <span className="font-mono text-[11px] font-bold text-slate-800 truncate">{tbl.table_name}</span>
                  <span className="text-[10px] text-slate-500 tabular-nums shrink-0">{tbl.row_count}</span>
                </button>
                <div className="divide-y divide-slate-100">
                  {tbl.columns.map((c) => (
                    <button
                      key={c.name}
                      onClick={() => insertSnippet(`"${c.name}"`)}
                      className="w-full flex items-center justify-between px-2.5 py-1 text-[10.5px] hover:bg-deloitte-greenSoft/40 text-left"
                    >
                      <span className="font-mono text-slate-700 truncate">{c.name}</span>
                      <span className="text-[9.5px] font-semibold text-slate-400 shrink-0 ml-1">{c.sql_type}</span>
                    </button>
                  ))}
                </div>
              </div>
            ))}

          {leftTab === 'history' &&
            (history.length === 0 ? (
              <div className="py-10 text-center text-xs text-slate-400">No queries executed yet.</div>
            ) : (
              history.map((h) => (
                <button
                  key={h.id}
                  onClick={() => setSql(h.sql_text)}
                  className="w-full text-left rounded-lg border border-slate-200 p-2.5 hover:bg-slate-50"
                >
                  <div className="flex items-center justify-between text-[10px] text-slate-500 mb-1">
                    <span className="font-semibold uppercase text-deloitte-greenDark">{h.source}</span>
                    <span className="tabular-nums">{h.execution_ms} ms • {h.row_count} rows</span>
                  </div>
                  <div className="font-mono text-[10.5px] text-slate-700 line-clamp-3">{h.sql_text}</div>
                </button>
              ))
            ))}
        </div>
      </div>

      {/* Main Editor & Results */}
      <div className="xl:col-span-9 space-y-4">
        <div className="rounded-xl border border-slate-200 bg-white shadow-card overflow-hidden">
          <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 border-b border-slate-200 bg-slate-50">
            <div className="flex items-center gap-2 text-xs font-semibold text-slate-700">
              <Terminal className="h-4 w-4 text-deloitte-greenDark" />
              <span>SQLite Analytical Editor</span>
              <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] font-bold text-emerald-700">
                <ShieldCheck className="h-3 w-3" /> Read-Only Sandbox
              </span>
            </div>
            <div className="flex items-center gap-2">
              <span className="hidden sm:inline text-[11px] text-slate-400">Ctrl+Enter to run</span>
              <button
                onClick={() => runQuery()}
                disabled={running}
                className="inline-flex items-center gap-1.5 rounded-lg bg-deloitte-greenDark px-3.5 py-1.5 text-xs font-bold text-white hover:bg-deloitte-greenDeep disabled:opacity-60"
              >
                {running ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5 fill-current" />}
                Run Query
              </button>
            </div>
          </div>
          <textarea
            value={sql}
            onChange={(e) => setSql(e.target.value)}
            onKeyDown={(e) => {
              if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
                e.preventDefault();
                runQuery();
              }
            }}
            spellCheck={false}
            className="w-full h-[210px] bg-slate-950 p-4 font-mono text-[12.5px] leading-relaxed text-slate-100 outline-none resize-y"
          />
        </div>

        {error && (
          <div className="flex items-start gap-2.5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
            <AlertCircle className="h-4 w-4 text-rose-600 shrink-0 mt-0.5" />
            <div>
              <div className="font-bold">Query Rejected / Execution Error</div>
              <div className="font-mono mt-0.5">{error}</div>
            </div>
          </div>
        )}

        {result && (
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-card space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3 text-xs">
                <span className="font-bold text-slate-900 tabular-nums">
                  {result.row_count.toLocaleString()} rows{result.truncated ? ' (capped)' : ''}
                </span>
                <span className="inline-flex items-center gap-1 text-slate-500 tabular-nums">
                  <Clock className="h-3.5 w-3.5" /> {result.execution_ms} ms
                </span>
              </div>
              <div className="flex items-center gap-2">
                <div className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-[11px] font-semibold">
                  <button
                    onClick={() => setViewMode('table')}
                    className={`inline-flex items-center gap-1 rounded px-2 py-1 ${viewMode === 'table' ? 'bg-white shadow-sm text-slate-900' : 'text-slate-500'}`}
                  >
                    <Table2 className="h-3.5 w-3.5" /> Table
                  </button>
                  <button
                    onClick={() => setViewMode('bar')}
                    className={`inline-flex items-center gap-1 rounded px-2 py-1 ${viewMode === 'bar' ? 'bg-white shadow-sm text-slate-900' : 'text-slate-500'}`}
                  >
                    <BarChart2 className="h-3.5 w-3.5" /> Bar
                  </button>
                  <button
                    onClick={() => setViewMode('line')}
                    className={`inline-flex items-center gap-1 rounded px-2 py-1 ${viewMode === 'line' ? 'bg-white shadow-sm text-slate-900' : 'text-slate-500'}`}
                  >
                    <LineChartIcon className="h-3.5 w-3.5" /> Line
                  </button>
                </div>
                <button
                  onClick={() => exportRowsToCsv(`insight360_sql_${Date.now()}.csv`, result.columns, result.rows)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  <Download className="h-3.5 w-3.5" /> Export CSV
                </button>
              </div>
            </div>

            {viewMode === 'table' ? (
              <DataTable columns={result.columns} rows={result.rows} maxHeightClass="max-h-[420px]" />
            ) : (
              <AutoChart result={result} mode={viewMode} height={320} />
            )}
          </div>
        )}
      </div>
    </div>
  );
};

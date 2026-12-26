import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  BarChart2,
  Check,
  Copy,
  Download,
  ExternalLink,
  Loader2,
  Send,
  Sparkles,
  Table2,
} from 'lucide-react';
import { api } from '../api';
import { AutoChart } from '../components/AutoChart';
import { DataTable } from '../components/DataTable';
import type { DatasetMeta, NL2SQLResponse } from '../types';
import { exportRowsToCsv } from '../utils/format';

interface NL2SQLViewProps {
  dataset: DatasetMeta;
  onOpenInSqlStudio: (sql: string) => void;
}

export const NL2SQLView: React.FC<NL2SQLViewProps> = ({ dataset, onOpenInSqlStudio }) => {
  const [question, setQuestion] = useState('');
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [items, setItems] = useState<NL2SQLResponse[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);
  const [chartToggle, setChartToggle] = useState<Record<number, boolean>>({});

  useEffect(() => {
    setItems([]);
    api.nl2sqlSuggestions(dataset.id)
      .then((res) => setSuggestions(res.suggestions))
      .catch(() => {});
  }, [dataset.id]);

  const ask = async (promptText?: string) => {
    const q = (promptText ?? question).trim();
    if (!q) return;
    setLoading(true);
    setError(null);
    setQuestion('');
    try {
      const res = await api.nl2sql(dataset.id, q);
      setItems((prev) => [res, ...prev]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not translate question');
    } finally {
      setLoading(false);
    }
  };

  const copySql = (sql: string, idx: number) => {
    navigator.clipboard.writeText(sql);
    setCopiedIdx(idx);
    setTimeout(() => setCopiedIdx(null), 1500);
  };

  return (
    <div className="space-y-4">
      {/* Prompt Input Card */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-card space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-deloitte-greenDark" />
              Natural-Language-to-SQL Intelligence
            </h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Ask business questions about <span className="font-semibold text-slate-700">{dataset.name}</span>. Every generated query is validated inside our read-only SQLite sandbox before execution.
            </p>
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            ask();
          }}
          className="flex gap-2"
        >
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="e.g., Show top 5 products by total revenue and profit margin"
            className="flex-1 rounded-xl border border-slate-300 bg-slate-50/60 px-4 py-3 text-sm text-slate-900 placeholder:text-slate-400 focus:border-deloitte-greenDark focus:bg-white focus:outline-none"
          />
          <button
            type="submit"
            disabled={loading || !question.trim()}
            className="inline-flex items-center gap-2 rounded-xl bg-deloitte-navy px-5 py-3 text-xs font-bold text-white hover:bg-slate-800 disabled:opacity-50 transition-colors shrink-0"
          >
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4 text-deloitte-green" />}
            Ask & Execute
          </button>
        </form>

        {/* Suggested Prompts */}
        <div className="space-y-1.5">
          <div className="text-[10.5px] font-semibold uppercase tracking-wider text-slate-400">
            Try asking
          </div>
          <div className="flex flex-wrap gap-2">
            {suggestions.map((s) => (
              <button
                key={s}
                onClick={() => ask(s)}
                disabled={loading}
                className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-[11.5px] font-medium text-slate-700 hover:border-deloitte-greenDark hover:bg-deloitte-greenSoft hover:text-deloitte-greenDeep transition-colors"
              >
                {s}
              </button>
            ))}
          </div>
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Results Feed */}
      {items.length === 0 && !loading && (
        <div className="rounded-xl border border-dashed border-slate-300 bg-white/60 py-14 text-center space-y-2">
          <Sparkles className="mx-auto h-7 w-7 text-slate-300" />
          <div className="text-sm font-semibold text-slate-600">Ask a question above to translate English into verified SQL</div>
          <div className="text-xs text-slate-400">
            Supports aggregations, CTE growth trends, distinct value matching, year filters, top-N rankings & null audits.
          </div>
        </div>
      )}

      <div className="space-y-4">
        {items.map((item, idx) => {
          const canChart = item.result && item.result.chart_hint.type !== 'table';
          const showChart = chartToggle[idx] ?? Boolean(canChart);
          return (
            <div key={`${idx}-${item.question}`} className="rounded-xl border border-slate-200 bg-white p-5 shadow-card space-y-3.5">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">Question</div>
                  <div className="text-[15px] font-bold text-slate-900 mt-0.5">“{item.question}”</div>
                </div>
                <span className="rounded-full border border-deloitte-green/40 bg-deloitte-greenSoft px-2.5 py-0.5 text-[10.5px] font-bold text-deloitte-greenDeep">
                  {item.engine}
                </span>
              </div>

              <p className="text-xs text-slate-600">{item.explanation}</p>

              {/* Generated SQL */}
              <div className="rounded-lg bg-slate-950 overflow-hidden">
                <div className="flex items-center justify-between px-3 py-1.5 bg-slate-900 border-b border-slate-800 text-[10.5px] text-slate-400">
                  <span className="font-mono font-semibold text-deloitte-green">Generated Verified SQL</span>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => copySql(item.sql, idx)}
                      className="inline-flex items-center gap-1 hover:text-white"
                    >
                      {copiedIdx === idx ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                      {copiedIdx === idx ? 'Copied' : 'Copy'}
                    </button>
                    <button
                      onClick={() => onOpenInSqlStudio(item.sql)}
                      className="inline-flex items-center gap-1 hover:text-white"
                    >
                      <ExternalLink className="h-3 w-3" /> Open in SQL Studio
                    </button>
                  </div>
                </div>
                <pre className="p-3.5 font-mono text-[11.5px] leading-relaxed text-slate-100 overflow-x-auto">
                  {item.sql}
                </pre>
              </div>

              {/* Execution Result */}
              {item.result && (
                <div className="space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-semibold text-slate-700 tabular-nums">
                      {item.result.row_count} rows returned in {item.result.execution_ms} ms
                    </span>
                    <div className="flex items-center gap-2">
                      {canChart && (
                        <button
                          onClick={() => setChartToggle((p) => ({ ...p, [idx]: !showChart }))}
                          className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                        >
                          {showChart ? <Table2 className="h-3.5 w-3.5" /> : <BarChart2 className="h-3.5 w-3.5" />}
                          {showChart ? 'Show Table' : 'Show Chart'}
                        </button>
                      )}
                      <button
                        onClick={() => exportRowsToCsv('insight360_nl2sql.csv', item.result!.columns, item.result!.rows)}
                        className="inline-flex items-center gap-1 rounded-md border border-slate-200 px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-50"
                      >
                        <Download className="h-3.5 w-3.5" /> CSV
                      </button>
                    </div>
                  </div>
                  {showChart && canChart ? (
                    <AutoChart
                      result={item.result}
                      mode={item.result.chart_hint.type === 'line' ? 'line' : 'bar'}
                      height={260}
                    />
                  ) : (
                    <DataTable columns={item.result.columns} rows={item.result.rows} compact maxHeightClass="max-h-[280px]" />
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};

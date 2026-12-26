import React, { useEffect, useState } from 'react';
import { Check, Code2, Copy, Download, FileSpreadsheet, Layers, Palette } from 'lucide-react';
import { api } from '../api';
import type { DatasetMeta } from '../types';

interface PowerBIViewProps {
  dataset: DatasetMeta;
}

export const PowerBIView: React.FC<PowerBIViewProps> = ({ dataset }) => {
  const [dax, setDax] = useState('');
  const [pq, setPq] = useState('');
  const [theme, setTheme] = useState('');
  const [copied, setCopied] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      api.fetchText(`/api/datasets/${dataset.id}/powerbi/dax`),
      api.fetchText(`/api/datasets/${dataset.id}/powerbi/m-script`),
      api.fetchText(`/api/datasets/${dataset.id}/powerbi/theme`),
    ])
      .then(([d, m, t]) => {
        setDax(d);
        setPq(m);
        setTheme(t);
      })
      .catch(() => {});
  }, [dataset.id]);

  const copyText = (key: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopied(key);
    setTimeout(() => setCopied(null), 1500);
  };

  return (
    <div className="space-y-5">
      {/* Download Pack Cards */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-card space-y-4">
        <div>
          <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <Layers className="h-4 w-4 text-deloitte-greenDark" />
            Power BI Desktop Integration Pack — {dataset.name}
          </h2>
          <p className="text-xs text-slate-500 mt-1">
            Because <code className="font-mono bg-slate-100 px-1 rounded">.pbix</code> is a proprietary Microsoft binary format, Insight360 generates a complete Star-Schema Excel workbook, custom JSON theme, DAX measures pack, and live Power Query M connector ready for instant import into Power BI Desktop.
          </p>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
          {[
            {
              title: 'Star-Schema Workbook',
              subtitle: 'Fact_Data, Dim_Date, KPI_Summary & Data_Dictionary sheets',
              href: `/api/datasets/${dataset.id}/powerbi/xlsx`,
              btn: 'Download .xlsx',
              icon: FileSpreadsheet,
            },
            {
              title: 'Power BI JSON Theme',
              subtitle: 'Deloitte-inspired enterprise palette, borders & typography',
              href: `/api/datasets/${dataset.id}/powerbi/theme`,
              btn: 'Download Theme',
              icon: Palette,
            },
            {
              title: 'DAX Measures Pack',
              subtitle: 'Revenue, Gross Margin %, YTD, PY & Rolling 3M formulas',
              href: `/api/datasets/${dataset.id}/powerbi/dax`,
              btn: 'Download .dax',
              icon: Code2,
            },
            {
              title: 'Power Query (M) Script',
              subtitle: 'Connect Power BI Desktop directly to FastAPI CSV feed',
              href: `/api/datasets/${dataset.id}/powerbi/m-script`,
              btn: 'Download .pq',
              icon: Download,
            },
          ].map((card) => {
            const Icon = card.icon;
            return (
              <div key={card.title} className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 flex flex-col justify-between gap-3">
                <div>
                  <Icon className="h-5 w-5 text-deloitte-greenDark mb-2" />
                  <div className="text-xs font-bold text-slate-900">{card.title}</div>
                  <div className="text-[11px] text-slate-500 mt-1 leading-snug">{card.subtitle}</div>
                </div>
                <a
                  href={card.href}
                  download
                  className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-deloitte-navy px-3 py-2 text-[11px] font-bold text-white hover:bg-slate-800 transition-colors"
                >
                  <Download className="h-3.5 w-3.5 text-deloitte-green" />
                  {card.btn}
                </a>
              </div>
            );
          })}
        </div>
      </div>

      {/* Live Code Previews */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <div className="rounded-xl border border-slate-200 bg-white overflow-hidden shadow-card">
          <div className="flex items-center justify-between bg-slate-900 px-4 py-2.5 text-xs text-slate-200">
            <span className="font-mono font-semibold text-deloitte-green">DAX Measures Pack</span>
            <button
              onClick={() => copyText('dax', dax)}
              className="inline-flex items-center gap-1 text-[11px] hover:text-white"
            >
              {copied === 'dax' ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              {copied === 'dax' ? 'Copied' : 'Copy'}
            </button>
          </div>
          <pre className="bg-slate-950 p-4 font-mono text-[11.5px] leading-relaxed text-slate-100 overflow-x-auto max-h-[260px]">
            {dax || '// Loading DAX measures...'}
          </pre>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white overflow-hidden shadow-card">
          <div className="flex items-center justify-between bg-slate-900 px-4 py-2.5 text-xs text-slate-200">
            <span className="font-mono font-semibold text-deloitte-green">Power Query (M) Connector</span>
            <button
              onClick={() => copyText('pq', pq)}
              className="inline-flex items-center gap-1 text-[11px] hover:text-white"
            >
              {copied === 'pq' ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              {copied === 'pq' ? 'Copied' : 'Copy'}
            </button>
          </div>
          <pre className="bg-slate-950 p-4 font-mono text-[11.5px] leading-relaxed text-slate-100 overflow-x-auto max-h-[260px]">
            {pq || '// Loading Power Query M script...'}
          </pre>
        </div>
      </div>

      {/* Theme JSON + Architecture Tech Stack */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="xl:col-span-5 rounded-xl border border-slate-200 bg-white overflow-hidden shadow-card">
          <div className="flex items-center justify-between bg-slate-900 px-4 py-2.5 text-xs text-slate-200">
            <span className="font-mono font-semibold text-deloitte-green">insight360-powerbi-theme.json</span>
            <button
              onClick={() => copyText('theme', theme)}
              className="inline-flex items-center gap-1 text-[11px] hover:text-white"
            >
              {copied === 'theme' ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              {copied === 'theme' ? 'Copied' : 'Copy'}
            </button>
          </div>
          <pre className="bg-slate-950 p-4 font-mono text-[11px] leading-relaxed text-slate-100 overflow-x-auto max-h-[260px]">
            {theme || '// Loading theme JSON...'}
          </pre>
        </div>

        <div className="xl:col-span-7 rounded-xl border border-slate-200 bg-white p-5 shadow-card space-y-3">
          <h3 className="text-sm font-bold text-slate-900">Enterprise Platform Architecture & Tech Stack</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            {[
              { layer: 'Data Engineering', tech: 'Python • Pandas • NumPy • OpenPyXL', desc: 'Multi-sheet Excel/CSV ingestion, type inference, semantic roles, automated cleaning & IQR Winsorization.' },
              { layer: 'Analytical Storage & SQL', tech: 'SQLite (WAL + Read-Only URI) • SQLAlchemy', desc: 'Indexed typed tables with strict read-only authorizer blocking DDL/DML/multi-statements & runaway queries.' },
              { layer: 'Machine Learning & AI', tech: 'Scikit-learn • Ridge • RF • GBR • Isolation Forest', desc: 'Walk-forward backtesting, weighted ensemble forecasts, What-If scenarios, MAD/IQR/IF consensus anomalies.' },
              { layer: 'NL2SQL & Reporting', tech: 'Schema Semantic Engine • Gemini API • fpdf2', desc: 'Offline semantic NL2SQL + optional Gemini hybrid upgrade; zero-hallucination consulting reports & PDF export.' },
              { layer: 'API Backend', tech: 'FastAPI • Pydantic v2 • Uvicorn • Pytest', desc: 'Strongly typed REST endpoints with OpenAPI docs and automated end-to-end integration tests.' },
              { layer: 'BI Presentation Layer', tech: 'React • TypeScript • Tailwind • Recharts • Power BI', desc: 'Cross-filtered KPI canvas, matrix heatmap, star-schema .xlsx, DAX, M connector & custom Power BI theme.' },
            ].map((b) => (
              <div key={b.layer} className="rounded-lg border border-slate-100 bg-slate-50/70 p-3">
                <div className="text-[10.5px] font-bold uppercase tracking-wider text-deloitte-greenDark">{b.layer}</div>
                <div className="font-semibold text-slate-900 mt-0.5">{b.tech}</div>
                <div className="text-[11px] text-slate-600 mt-1 leading-snug">{b.desc}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};

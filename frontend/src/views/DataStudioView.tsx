import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Loader2,
  Sparkles,
  Trash2,
  UploadCloud,
  Wand2,
} from 'lucide-react';
import { api } from '../api';
import { DataTable } from '../components/DataTable';
import type { CleaningAudit, DatasetMeta, ProfileData } from '../types';
import { scoreBadgeClass } from '../utils/format';

interface DataStudioViewProps {
  datasets: DatasetMeta[];
  activeDataset: DatasetMeta;
  onSelectDataset: (id: string) => void;
  onDatasetsChanged: (selectId?: string) => Promise<void>;
}

export const DataStudioView: React.FC<DataStudioViewProps> = ({
  datasets,
  activeDataset,
  onSelectDataset,
  onDatasetsChanged,
}) => {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [pendingFile, setPendingFile] = useState<File | null>(null);
  const [sheetOptions, setSheetOptions] = useState<string[]>([]);
  const [selectedSheet, setSelectedSheet] = useState('');
  const [uploadName, setUploadName] = useState('');
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const [sampleFiles, setSampleFiles] = useState<{ filename: string; size_kb: number; url: string }[]>([]);
  const [profile, setProfile] = useState<ProfileData | null>(null);
  const [preview, setPreview] = useState<{ columns: string[]; rows: Record<string, unknown>[] } | null>(null);
  const [loadingProfile, setLoadingProfile] = useState(false);

  // Cleaning rule config
  const [dropDuplicates, setDropDuplicates] = useState(true);
  const [trimWhitespace, setTrimWhitespace] = useState(true);
  const [standardizeCase, setStandardizeCase] = useState<'none' | 'title' | 'upper' | 'lower'>('title');
  const [parseNumeric, setParseNumeric] = useState(true);
  const [parseDates, setParseDates] = useState(true);
  const [numImpute, setNumImpute] = useState<'median' | 'mean' | 'zero' | 'drop' | 'none'>('median');
  const [catImpute, setCatImpute] = useState<'mode' | 'unknown' | 'drop' | 'none'>('unknown');
  const [capOutliers, setCapOutliers] = useState(false);
  const [saveAsNew, setSaveAsNew] = useState(true);
  const [cleaning, setCleaning] = useState(false);
  const [lastAudit, setLastAudit] = useState<CleaningAudit | null>(null);
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  const loadDetails = useCallback(async (id: string) => {
    setLoadingProfile(true);
    try {
      const [pRes, prevRes] = await Promise.all([
        api.profileDataset(id),
        api.previewDataset(id, 40, 0),
      ]);
      setProfile(pRes.profile);
      setPreview({ columns: prevRes.columns, rows: prevRes.rows });
    } catch {
      setProfile(null);
    } finally {
      setLoadingProfile(false);
    }
  }, []);

  useEffect(() => {
    loadDetails(activeDataset.id);
    setLastAudit(null);
  }, [activeDataset.id, loadDetails]);

  useEffect(() => {
    api.listSampleFiles().then((r) => setSampleFiles(r.files)).catch(() => {});
  }, []);

  const handleFileChosen = async (file: File) => {
    setUploadError(null);
    setPendingFile(file);
    setUploadName(file.name.replace(/\.(csv|xlsx|xlsm|tsv)$/i, '').replace(/[_-]+/g, ' '));
    setSheetOptions([]);
    setSelectedSheet('');

    if (file.name.toLowerCase().endsWith('.xlsx') || file.name.toLowerCase().endsWith('.xlsm')) {
      try {
        const res = await api.inspectSheets(file);
        if (res.sheets.length > 0) {
          setSheetOptions(res.sheets);
          setSelectedSheet(res.sheets[0]);
        }
      } catch (err) {
        setUploadError(err instanceof Error ? err.message : 'Unable to inspect workbook sheets');
      }
    }
  };

  const handleUploadSubmit = async () => {
    if (!pendingFile) return;
    setUploading(true);
    setUploadError(null);
    try {
      const res = await api.uploadDataset(pendingFile, uploadName || undefined, selectedSheet || undefined);
      setPendingFile(null);
      setSheetOptions([]);
      setActionMsg(`Uploaded "${res.dataset.name}" (${res.dataset.row_count.toLocaleString()} rows) to SQLite.`);
      await onDatasetsChanged(res.dataset.id);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Upload failed');
    } finally {
      setUploading(false);
    }
  };

  const handleRunCleaning = async () => {
    setCleaning(true);
    setActionMsg(null);
    setUploadError(null);
    try {
      const res = await api.cleanDataset(activeDataset.id, {
        drop_duplicates: dropDuplicates,
        trim_whitespace: trimWhitespace,
        standardize_case: standardizeCase,
        parse_numeric_strings: parseNumeric,
        parse_dates: parseDates,
        numeric_imputation: numImpute,
        categorical_imputation: catImpute,
        cap_outliers_iqr: capOutliers,
        save_as_new: saveAsNew,
      });
      setLastAudit(res.audit);
      setActionMsg(
        `Cleaning complete! Data Quality improved ${res.audit.before_score} → ${res.audit.after_score} (${res.audit.cells_modified} cells updated, ${res.audit.rows_removed} rows removed).`
      );
      await onDatasetsChanged(res.dataset.id);
      if (!saveAsNew) {
        loadDetails(res.dataset.id);
      }
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Cleaning failed');
    } finally {
      setCleaning(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm('Delete this dataset and its SQL table?')) return;
    await api.deleteDataset(id);
    const remaining = datasets.filter((d) => d.id !== id);
    await onDatasetsChanged(remaining[0]?.id);
  };

  return (
    <div className="space-y-5">
      {actionMsg && (
        <div className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs font-medium text-emerald-800">
          <CheckCircle2 className="h-4 w-4 text-emerald-600 shrink-0" />
          <span>{actionMsg}</span>
        </div>
      )}
      {uploadError && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-800">
          <AlertTriangle className="h-4 w-4 text-rose-600 shrink-0" />
          <span>{uploadError}</span>
        </div>
      )}

      {/* Top Row: Upload Dropzone + Dataset Registry */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        <div className="xl:col-span-5 rounded-xl border border-slate-200 bg-white p-5 shadow-card space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Upload Excel / CSV Dataset</h2>
              <p className="text-[11px] text-slate-500">Auto-normalizes schema, infers types & indexes SQLite table</p>
            </div>
            <FileSpreadsheet className="h-5 w-5 text-deloitte-greenDark" />
          </div>

          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              const f = e.dataTransfer.files?.[0];
              if (f) handleFileChosen(f);
            }}
            onClick={() => fileInputRef.current?.click()}
            className={`cursor-pointer rounded-xl border-2 border-dashed p-6 text-center transition-all ${
              dragging
                ? 'border-deloitte-greenDark bg-deloitte-greenSoft'
                : 'border-slate-300 bg-slate-50/70 hover:border-deloitte-greenDark hover:bg-slate-50'
            }`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".csv,.tsv,.xlsx,.xlsm"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) handleFileChosen(f);
              }}
            />
            <UploadCloud className="mx-auto h-8 w-8 text-slate-400 mb-2" />
            <div className="text-xs font-semibold text-slate-800">
              Drop `.xlsx` or `.csv` file here, or click to browse
            </div>
            <div className="mt-1 text-[11px] text-slate-500">
              Multi-sheet Excel workbooks supported • Up to 25 MB
            </div>
          </div>

          {pendingFile && (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5 space-y-2.5">
              <div className="text-xs font-semibold text-slate-800 truncate">
                Selected: {pendingFile.name} ({(pendingFile.size / 1024).toFixed(1)} KB)
              </div>
              <input
                type="text"
                value={uploadName}
                onChange={(e) => setUploadName(e.target.value)}
                placeholder="Display name"
                className="w-full rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs focus:border-deloitte-greenDark focus:outline-none"
              />
              {sheetOptions.length > 1 && (
                <label className="block text-[11px] font-semibold text-slate-600">
                  Excel Sheet
                  <select
                    value={selectedSheet}
                    onChange={(e) => setSelectedSheet(e.target.value)}
                    className="mt-1 w-full rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs"
                  >
                    {sheetOptions.map((s) => (
                      <option key={s} value={s}>{s}</option>
                    ))}
                  </select>
                </label>
              )}
              <div className="flex gap-2">
                <button
                  onClick={handleUploadSubmit}
                  disabled={uploading}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-deloitte-greenDark px-3.5 py-2 text-xs font-semibold text-white hover:bg-deloitte-greenDeep disabled:opacity-60"
                >
                  {uploading && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                  Ingest to SQLite
                </button>
                <button
                  onClick={() => setPendingFile(null)}
                  className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-semibold text-slate-600 hover:bg-slate-100"
                >
                  Cancel
                </button>
              </div>
            </div>
          )}

          {/* Downloadable sample files */}
          {sampleFiles.length > 0 && (
            <div className="pt-2 border-t border-slate-100">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 mb-2">
                Download Sample Datasets to Test Upload
              </div>
              <div className="flex flex-wrap gap-2">
                {sampleFiles.map((f) => (
                  <a
                    key={f.filename}
                    href={f.url}
                    download
                    className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:border-deloitte-greenDark hover:text-deloitte-greenDeep"
                  >
                    <Download className="h-3 w-3" />
                    {f.filename} ({f.size_kb} KB)
                  </a>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Registered Datasets */}
        <div className="xl:col-span-7 rounded-xl border border-slate-200 bg-white p-5 shadow-card">
          <div className="flex items-center justify-between mb-3">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Workspace Datasets ({datasets.length})</h2>
              <p className="text-[11px] text-slate-500">Click any dataset to activate it across Dashboard, SQL & ML modules</p>
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 max-h-[300px] overflow-y-auto pr-1">
            {datasets.map((ds) => {
              const isSelected = ds.id === activeDataset.id;
              return (
                <div
                  key={ds.id}
                  onClick={() => onSelectDataset(ds.id)}
                  className={`cursor-pointer rounded-xl border p-3.5 transition-all ${
                    isSelected
                      ? 'border-deloitte-greenDark bg-deloitte-greenSoft/40 ring-1 ring-deloitte-green/30'
                      : 'border-slate-200 bg-white hover:border-slate-300'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="text-xs font-bold text-slate-900 truncate">{ds.name}</div>
                      <div className="font-mono text-[10px] text-slate-500 truncate mt-0.5">
                        table: {ds.table_name}
                      </div>
                    </div>
                    <span
                      className={`shrink-0 rounded-md border px-1.5 py-0.5 text-[10px] font-bold tabular-nums ${scoreBadgeClass(
                        ds.quality_score
                      )}`}
                    >
                      {ds.quality_score.toFixed(0)}/100
                    </span>
                  </div>
                  <div className="mt-2.5 flex items-center justify-between text-[11px] text-slate-500">
                    <span className="tabular-nums">
                      {ds.row_count.toLocaleString()} rows • {ds.column_count} cols
                    </span>
                    <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                      <a
                        href={`/api/datasets/${ds.id}/export?format=csv`}
                        className="rounded px-1.5 py-0.5 text-[10px] font-semibold bg-slate-100 text-slate-700 hover:bg-slate-200"
                        title="Export CSV"
                      >
                        CSV
                      </a>
                      <a
                        href={`/api/datasets/${ds.id}/export?format=xlsx`}
                        className="rounded px-1.5 py-0.5 text-[10px] font-semibold bg-slate-100 text-slate-700 hover:bg-slate-200"
                        title="Export Excel"
                      >
                        XLSX
                      </a>
                      {!ds.is_sample && (
                        <button
                          onClick={() => handleDelete(ds.id)}
                          className="rounded p-1 text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                          title="Delete dataset"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* Before vs After Cleaning Result Banner */}
      {lastAudit && (
        <div className="rounded-xl border border-emerald-200 bg-white p-5 shadow-card space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-emerald-100 text-emerald-700">
                <Sparkles className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-sm font-bold text-slate-900">Automated Cleaning Audit Summary</h3>
                <p className="text-xs text-slate-600">
                  {lastAudit.cells_modified.toLocaleString()} cells standardized • {lastAudit.rows_removed} duplicate/empty rows removed
                </p>
              </div>
            </div>
            <div className="flex items-center gap-3">
              <div className="text-center rounded-lg bg-slate-50 border border-slate-200 px-3 py-1.5">
                <div className="text-[10px] uppercase text-slate-500 font-semibold">Before</div>
                <div className="text-lg font-bold text-slate-700 tabular-nums">{lastAudit.before_score}</div>
              </div>
              <ArrowRight className="h-4 w-4 text-emerald-600" />
              <div className="text-center rounded-lg bg-emerald-50 border border-emerald-200 px-3 py-1.5">
                <div className="text-[10px] uppercase text-emerald-700 font-semibold">After</div>
                <div className="text-lg font-bold text-emerald-700 tabular-nums">{lastAudit.after_score}</div>
              </div>
              <div className="rounded-full bg-emerald-600 px-2.5 py-1 text-xs font-bold text-white tabular-nums">
                {lastAudit.score_delta >= 0 ? '+' : ''}
                {lastAudit.score_delta} pts
              </div>
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2">
            {lastAudit.steps.map((st, idx) => (
              <div key={idx} className="rounded-lg border border-slate-100 bg-slate-50 p-2.5 text-[11.5px]">
                <div className="flex items-center justify-between font-semibold text-slate-800">
                  <span>{st.step}</span>
                  <span className="text-deloitte-greenDark tabular-nums">{st.affected}</span>
                </div>
                <div className="text-slate-500 mt-0.5">{st.detail}</div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Data Quality Profile & Automated Cleaning Pipeline */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
        {/* Profile Panel */}
        <div className="xl:col-span-7 rounded-xl border border-slate-200 bg-white p-5 shadow-card space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-slate-900">Data Quality Profile — {activeDataset.name}</h2>
              <p className="text-[11px] text-slate-500">Automated Pandas/NumPy audit across 4 enterprise governance pillars</p>
            </div>
            {profile && (
              <span className={`rounded-lg border px-2.5 py-1 text-sm font-bold tabular-nums ${scoreBadgeClass(profile.quality_score)}`}>
                {profile.quality_score}/100
              </span>
            )}
          </div>

          {loadingProfile || !profile ? (
            <div className="py-12 text-center text-xs text-slate-400 flex items-center justify-center gap-2">
              <Loader2 className="h-4 w-4 animate-spin" /> Profiling dataset...
            </div>
          ) : (
            <>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                {Object.entries(profile.dimensions).map(([dim, val]) => (
                  <div key={dim} className="rounded-lg border border-slate-100 bg-slate-50/70 p-3">
                    <div className="text-[10.5px] uppercase font-semibold text-slate-500">{dim.replace('_', ' ')}</div>
                    <div className="text-lg font-bold text-slate-900 tabular-nums mt-0.5">{val}%</div>
                    <div className="mt-1.5 h-1.5 w-full rounded-full bg-slate-200 overflow-hidden">
                      <div
                        className="h-full rounded-full transition-all"
                        style={{
                          width: `${val}%`,
                          backgroundColor: val >= 90 ? '#86BC25' : val >= 75 ? '#D97706' : '#DC2626',
                        }}
                      />
                    </div>
                  </div>
                ))}
              </div>

              {/* Issues list */}
              {profile.issues.length === 0 ? (
                <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800 flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4" />
                  No structural data hygiene issues detected — dataset is BI & ML ready!
                </div>
              ) : (
                <div className="space-y-1.5 max-h-[220px] overflow-y-auto pr-1">
                  {profile.issues.map((iss, idx) => (
                    <div
                      key={idx}
                      className="flex items-start justify-between gap-3 rounded-lg border border-slate-100 bg-slate-50/60 px-3 py-2 text-xs"
                    >
                      <div>
                        <span
                          className={`inline-block mr-2 rounded px-1.5 py-0.5 text-[10px] font-bold uppercase ${
                            iss.severity === 'high'
                              ? 'bg-rose-100 text-rose-700'
                              : iss.severity === 'medium'
                              ? 'bg-amber-100 text-amber-800'
                              : 'bg-slate-200 text-slate-700'
                          }`}
                        >
                          {iss.severity}
                        </span>
                        <span className="font-semibold text-slate-800">{iss.category}</span>
                        <span className="font-mono text-[10.5px] text-slate-500 ml-1.5">[{iss.column}]</span>
                        <div className="text-[11px] text-slate-600 mt-0.5">{iss.message}</div>
                      </div>
                      <span className="text-[11px] font-bold text-slate-700 tabular-nums shrink-0">{iss.count}</span>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </div>

        {/* Automated Cleaning Controls */}
        <div className="xl:col-span-5 rounded-xl border border-slate-200 bg-white p-5 shadow-card space-y-4">
          <div className="flex items-center gap-2">
            <Wand2 className="h-4 w-4 text-deloitte-greenDark" />
            <div>
              <h2 className="text-sm font-bold text-slate-900">Automated Cleaning Pipeline</h2>
              <p className="text-[11px] text-slate-500">Select rules to execute and record an auditable change log</p>
            </div>
          </div>

          <div className="space-y-2 text-xs">
            {[
              { label: 'Remove exact duplicate rows', val: dropDuplicates, set: setDropDuplicates },
              { label: 'Trim excess leading/trailing whitespace', val: trimWhitespace, set: setTrimWhitespace },
              { label: 'Parse currency ($) & percentage (%) text to numeric', val: parseNumeric, set: setParseNumeric },
              { label: 'Standardize mixed date formats to ISO YYYY-MM-DD', val: parseDates, set: setParseDates },
              { label: 'Cap extreme numeric outliers (IQR Winsorization)', val: capOutliers, set: setCapOutliers },
              { label: 'Save as a new dataset version (preserve raw)', val: saveAsNew, set: setSaveAsNew },
            ].map((item) => (
              <label
                key={item.label}
                className="flex items-center justify-between rounded-lg border border-slate-100 bg-slate-50/70 px-3 py-2 cursor-pointer hover:bg-slate-50"
              >
                <span className="text-slate-700 font-medium">{item.label}</span>
                <input
                  type="checkbox"
                  checked={item.val}
                  onChange={(e) => item.set(e.target.checked)}
                  className="h-4 w-4 accent-deloitte-greenDark rounded"
                />
              </label>
            ))}
          </div>

          <div className="grid grid-cols-3 gap-2 text-[11px]">
            <label className="font-semibold text-slate-600">
              Text Casing
              <select
                value={standardizeCase}
                onChange={(e) => setStandardizeCase(e.target.value as 'none' | 'title' | 'upper' | 'lower')}
                className="mt-1 w-full rounded-md border border-slate-200 bg-slate-50 px-2 py-1.5 text-xs text-slate-800"
              >
                <option value="title">Title / Canonical</option>
                <option value="upper">UPPERCASE</option>
                <option value="lower">lowercase</option>
                <option value="none">Keep As-Is</option>
              </select>
            </label>
            <label className="font-semibold text-slate-600">
              Numeric Nulls
              <select
                value={numImpute}
                onChange={(e) => setNumImpute(e.target.value as 'median' | 'mean' | 'zero' | 'drop' | 'none')}
                className="mt-1 w-full rounded-md border border-slate-200 bg-slate-50 px-2 py-1.5 text-xs text-slate-800"
              >
                <option value="median">Median</option>
                <option value="mean">Mean</option>
                <option value="zero">Zero</option>
                <option value="drop">Drop Rows</option>
                <option value="none">Skip</option>
              </select>
            </label>
            <label className="font-semibold text-slate-600">
              Text Nulls
              <select
                value={catImpute}
                onChange={(e) => setCatImpute(e.target.value as 'mode' | 'unknown' | 'drop' | 'none')}
                className="mt-1 w-full rounded-md border border-slate-200 bg-slate-50 px-2 py-1.5 text-xs text-slate-800"
              >
                <option value="unknown">"Unknown"</option>
                <option value="mode">Mode</option>
                <option value="drop">Drop Rows</option>
                <option value="none">Skip</option>
              </select>
            </label>
          </div>

          <button
            onClick={handleRunCleaning}
            disabled={cleaning}
            className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-deloitte-navy py-2.5 text-xs font-bold text-white shadow-sm hover:bg-slate-800 disabled:opacity-60 transition-colors"
          >
            {cleaning ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4 text-deloitte-green" />}
            Run Automated Cleaning Pipeline
          </button>
        </div>
      </div>

      {/* Data Preview Table */}
      {preview && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-card space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-bold text-slate-900">Raw Table Preview (first 40 rows)</h2>
            <span className="font-mono text-[11px] text-slate-500">{activeDataset.table_name}</span>
          </div>
          <DataTable columns={preview.columns} rows={preview.rows} compact maxHeightClass="max-h-[340px]" />
        </div>
      )}
    </div>
  );
};

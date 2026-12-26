import type {
  AnomalyResponse,
  BusinessReport,
  DashboardResponse,
  DatasetMeta,
  ForecastResponse,
  HealthInfo,
  NL2SQLResponse,
  ProfileData,
  SQLResult,
  SQLTemplate,
  CleaningAudit,
} from './types';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body && typeof body.detail === 'string') msg = body.detail;
    } catch {
      // ignore parse failure
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => request<HealthInfo>('/api/health'),

  listDatasets: () => request<{ datasets: DatasetMeta[] }>('/api/datasets'),

  previewDataset: (id: string, limit = 50, offset = 0) =>
    request<{ columns: string[]; rows: Record<string, unknown>[]; total_rows: number }>(
      `/api/datasets/${id}/preview?limit=${limit}&offset=${offset}`
    ),

  deleteDataset: (id: string) =>
    request<{ deleted: boolean }>(`/api/datasets/${id}`, { method: 'DELETE' }),

  inspectSheets: async (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<{ filename: string; sheets: string[] }>('/api/datasets/inspect-sheets', {
      method: 'POST',
      body: fd,
    });
  },

  uploadDataset: async (file: File, name?: string, sheetName?: string) => {
    const fd = new FormData();
    fd.append('file', file);
    if (name) fd.append('name', name);
    if (sheetName) fd.append('sheet_name', sheetName);
    return request<{ dataset: DatasetMeta; profile: ProfileData }>('/api/datasets/upload', {
      method: 'POST',
      body: fd,
    });
  },

  listSampleFiles: () =>
    request<{ files: { filename: string; size_kb: number; url: string }[] }>('/api/samples/files'),

  profileDataset: (id: string) =>
    request<{ dataset_id: string; dataset_name: string; profile: ProfileData }>(`/api/datasets/${id}/profile`),

  cleanDataset: (id: string, rules: Record<string, unknown>) =>
    request<{ dataset: DatasetMeta; audit: CleaningAudit }>(`/api/datasets/${id}/clean`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(rules),
    }),

  cleaningLogs: (datasetId?: string) =>
    request<{
      logs: {
        id: number;
        dataset_id: string;
        target_dataset_id: string;
        before_score: number;
        after_score: number;
        rows_before: number;
        rows_after: number;
        cells_modified: number;
        steps: { step: string; column: string; affected: number; detail: string }[];
        created_at: string;
      }[];
    }>(datasetId ? `/api/cleaning/logs?dataset_id=${datasetId}` : '/api/cleaning/logs'),

  sqlSchema: () =>
    request<{
      tables: {
        dataset_id: string;
        name: string;
        table_name: string;
        row_count: number;
        quality_score: number;
        columns: DatasetMeta['schema'];
      }[];
    }>('/api/sql/schema'),

  sqlTemplates: (datasetId: string) =>
    request<{ templates: SQLTemplate[] }>(`/api/sql/templates/${datasetId}`),

  sqlHistory: () =>
    request<{
      history: {
        id: number;
        dataset_id: string | null;
        source: string;
        prompt: string | null;
        sql_text: string;
        row_count: number;
        execution_ms: number;
        created_at: string;
      }[];
    }>('/api/sql/history'),

  sqlExecute: (sql: string, datasetId?: string, limit = 500) =>
    request<SQLResult>('/api/sql/execute', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ sql, dataset_id: datasetId, limit, source: 'sql_studio' }),
    }),

  dashboard: (payload: Record<string, unknown>) =>
    request<DashboardResponse>('/api/dashboard', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  forecast: (payload: Record<string, unknown>) =>
    request<ForecastResponse>('/api/forecast', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  detectAnomalies: (payload: Record<string, unknown>) =>
    request<AnomalyResponse>('/api/anomalies/detect', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  updateAnomalyStatus: (datasetId: string, rowKey: string, status: string, note = '') =>
    request<{ status: string }>('/api/anomalies/status', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ dataset_id: datasetId, row_key: rowKey, status, note }),
    }),

  nl2sqlSuggestions: (datasetId: string) =>
    request<{ suggestions: string[]; engine_mode: string }>(`/api/nl2sql/suggestions/${datasetId}`),

  nl2sql: (datasetId: string, question: string) =>
    request<NL2SQLResponse>('/api/nl2sql', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ dataset_id: datasetId, question, execute: true, use_llm: true }),
    }),

  generateReport: (payload: Record<string, unknown>) =>
    request<BusinessReport>('/api/reports/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),

  listReports: (datasetId?: string) =>
    request<{ reports: BusinessReport[] }>(
      datasetId ? `/api/reports?dataset_id=${datasetId}` : '/api/reports'
    ),

  fetchText: async (url: string) => {
    const res = await fetch(url);
    if (!res.ok) throw new Error(`Failed to fetch ${url}`);
    return res.text();
  },
};

export type NavTab =
  | 'dashboard'
  | 'data'
  | 'sql'
  | 'nl2sql'
  | 'forecast'
  | 'anomaly'
  | 'reports'
  | 'powerbi';

export interface ColumnSchema {
  name: string;
  dtype: string;
  sql_type: string;
  role: 'date' | 'measure' | 'dimension' | 'id' | 'text';
  null_count: number;
  null_pct: number;
  unique_count: number;
  sample_values: (string | number | boolean | null)[];
}

export interface DatasetRoles {
  date_columns: string[];
  measure_columns: string[];
  dimension_columns: string[];
  id_columns: string[];
  default_date: string | null;
  default_primary_measure: string | null;
  default_secondary_measure: string | null;
  default_primary_dimension: string | null;
  default_secondary_dimension: string | null;
}

export interface DatasetMeta {
  id: string;
  name: string;
  table_name: string;
  source_filename: string;
  row_count: number;
  column_count: number;
  quality_score: number;
  schema: ColumnSchema[];
  roles: DatasetRoles;
  parent_dataset_id?: string | null;
  is_sample: boolean;
  description: string;
  created_at: string;
}

export interface HealthInfo {
  status: string;
  app: string;
  version: string;
  ai_mode: 'gemini_hybrid' | 'grounded_offline';
  gemini_model: string | null;
  datasets_count: number;
}

export interface KPIItem {
  id: string;
  label: string;
  value: number;
  format: 'currency' | 'number' | 'integer' | 'percent' | 'score';
  delta_pct: number | null;
  delta_label: string;
  sparkline: number[];
}

export interface BreakdownItem {
  name: string;
  value: number;
  count: number;
  share_pct: number;
  secondary?: number;
  margin_pct?: number;
}

export interface DashboardResponse {
  dataset_id: string;
  dataset_name: string;
  quality_score: number;
  filtered_row_count: number;
  total_row_count: number;
  config: {
    date_column: string | null;
    primary_metric: string | null;
    secondary_metric: string | null;
    primary_dimension: string | null;
    secondary_dimension: string | null;
    matrix_row_dim: string | null;
    matrix_col_dim: string | null;
    granularity: 'month' | 'quarter' | 'year';
    leader_column: string | null;
    is_currency_primary: boolean;
    is_currency_secondary: boolean;
  };
  available_fields: {
    dates: string[];
    measures: string[];
    dimensions: string[];
  };
  date_bounds: { min: string | null; max: string | null };
  slicer_options: Record<string, string[]>;
  active_filters: Record<string, string[]>;
  kpis: KPIItem[];
  trend: {
    period: string;
    count: number;
    primary: number;
    secondary?: number;
    rolling_avg: number;
    ratio_pct?: number;
  }[];
  primary_breakdown: BreakdownItem[];
  secondary_breakdown: BreakdownItem[];
  matrix: {
    row_dim: string | null;
    col_dim: string | null;
    columns: string[];
    rows: { label: string; total: number; cells: Record<string, number> }[];
    max_value: number;
  };
  leaderboard: BreakdownItem[];
  preview_rows: Record<string, unknown>[];
}

export interface ProfileIssue {
  severity: 'high' | 'medium' | 'low';
  category: string;
  column: string;
  count: number;
  message: string;
  recommended_action: string;
}

export interface ColumnProfile {
  name: string;
  dtype: string;
  null_count: number;
  null_pct: number;
  unique_count: number;
  kind: string;
  issues: string[];
  stats: Record<string, number | null>;
  top_values: { value: string; count: number }[];
}

export interface ProfileData {
  row_count: number;
  column_count: number;
  duplicate_rows: number;
  total_missing_cells: number;
  missing_pct: number;
  whitespace_issues: number;
  casing_conflicts: number;
  formatted_numeric_columns: number;
  mixed_date_cells: number;
  outlier_cells: number;
  quality_score: number;
  dimensions: {
    completeness: number;
    uniqueness: number;
    consistency: number;
    type_validity: number;
  };
  issues: ProfileIssue[];
  columns: ColumnProfile[];
}

export interface CleaningStep {
  step: string;
  column: string;
  affected: number;
  detail: string;
}

export interface CleaningAudit {
  before_score: number;
  after_score: number;
  score_delta: number;
  rows_before: number;
  rows_after: number;
  rows_removed: number;
  cells_modified: number;
  steps: CleaningStep[];
  before_profile: ProfileData;
  after_profile: ProfileData;
}

export interface SQLResult {
  sql: string;
  columns: string[];
  rows: Record<string, unknown>[];
  row_count: number;
  truncated: boolean;
  execution_ms: number;
  chart_hint: {
    type: 'table' | 'bar' | 'line';
    x: string | null;
    y: string[];
  };
}

export interface SQLTemplate {
  id: string;
  title: string;
  category: string;
  description: string;
  sql: string;
}

export interface NL2SQLResponse {
  question: string;
  dataset_id: string;
  table_name: string;
  engine: string;
  sql: string;
  explanation: string;
  metadata: { intent?: string; filters?: string[] };
  result: SQLResult | null;
  suggestions: string[];
}

export interface ForecastResponse {
  dataset_id: string;
  scope: string;
  date_column: string;
  target_column: string;
  frequency: 'W' | 'ME' | 'QE';
  horizon: number;
  confidence_level: number;
  growth_scenario_pct: number;
  selected_model: string;
  selected_model_label: string;
  holdout_periods: number;
  history_periods: number;
  metrics: { mape: number; rmse: number; mae: number; r2: number };
  summary: {
    recent_total: number;
    base_forecast_total: number;
    scenario_forecast_total: number;
    projected_growth_pct: number;
    trend_direction: string;
    slope_per_period: number;
    peak_period: string | null;
  };
  leaderboard: {
    model: string;
    label: string;
    mape: number;
    rmse: number;
    mae: number;
    r2: number;
    weights?: Record<string, number>;
  }[];
  timeline: {
    period: string;
    actual: number | null;
    backtest: number | null;
    forecast: number | null;
    scenario_forecast: number | null;
    lower: number | null;
    upper: number | null;
    is_future: boolean;
  }[];
  forecast_rows: {
    period: string;
    forecast: number;
    scenario_forecast: number;
    lower: number;
    upper: number;
  }[];
  drivers: string[];
  filter_options: Record<string, string[]>;
}

export interface AnomalyItem {
  row_key: string;
  score: number;
  severity: 'Critical' | 'High' | 'Medium';
  votes: number;
  methods_hit: string[];
  driver_feature: string;
  driver_value: number;
  driver_zscore: number;
  reason: string;
  status: 'Open' | 'Reviewed' | 'Dismissed';
  note: string;
  date: string | null;
  record: Record<string, unknown>;
}

export interface AnomalyResponse {
  dataset_id: string;
  method: string;
  features: string[];
  available_features: string[];
  group_by: string | null;
  available_dimensions: string[];
  contamination: number;
  summary: {
    total_records: number;
    anomaly_count: number;
    anomaly_rate_pct: number;
    critical_count: number;
    high_count: number;
    medium_count: number;
    negative_profit_exposure: number;
    open_count: number;
  };
  method_counts: {
    isolation_forest: number;
    modified_zscore: number;
    iqr: number;
    ensemble: number;
  };
  scatter: {
    x_label: string;
    y_label: string;
    points: { x: number; y: number; is_anomaly: boolean; score: number; label: string }[];
  };
  breakdown_dim: string | null;
  breakdown: { dim: string; total: number; anomalies: number; rate_pct: number }[];
  timeline: { period: string; total: number; anomalies: number }[];
  anomalies: AnomalyItem[];
}

export interface BusinessReport {
  id: string;
  dataset_id: string;
  dataset_name: string;
  title: string;
  focus_area: string;
  engine: string;
  created_at: string;
  executive_summary: string;
  kpi_scorecard: KPIItem[];
  sections: { heading: string; bullets: string[] }[];
  recommendations: {
    priority: string;
    title: string;
    action: string;
    expected_impact: string;
  }[];
  top_breakdown: BreakdownItem[];
  forecast_metrics: { mape: number; rmse: number; mae: number; r2: number } | null;
  anomaly_summary: AnomalyResponse['summary'] | null;
}

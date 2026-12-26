export function formatMetric(
  value: number | null | undefined,
  format: 'currency' | 'number' | 'integer' | 'percent' | 'score' = 'number',
  compact = true
): string {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—';
  const v = Number(value);
  if (format === 'percent') return `${v.toFixed(1)}%`;
  if (format === 'score') return `${v.toFixed(1)}/100`;
  if (format === 'integer') return Math.round(v).toLocaleString();
  if (format === 'currency') {
    if (compact) {
      if (Math.abs(v) >= 1_000_000_000) return `$${(v / 1_000_000_000).toFixed(2)}B`;
      if (Math.abs(v) >= 1_000_000) return `$${(v / 1_000_000).toFixed(2)}M`;
      if (Math.abs(v) >= 1_000) return `$${(v / 1_000).toFixed(1)}K`;
    }
    return `$${v.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
  }
  if (compact) {
    if (Math.abs(v) >= 1_000_000) return `${(v / 1_000_000).toFixed(2)}M`;
    if (Math.abs(v) >= 1_000) return `${(v / 1_000).toFixed(1)}K`;
  }
  return v.toLocaleString(undefined, { maximumFractionDigits: 2 });
}

export function prettyLabel(col: string | null | undefined): string {
  if (!col) return 'Value';
  return col
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (m) => m.toUpperCase())
    .replace(/\bPct\b/g, '%')
    .replace(/\bId\b/g, 'ID');
}

export function exportRowsToCsv(filename: string, columns: string[], rows: Record<string, unknown>[]) {
  const escape = (val: unknown) => {
    const s = val === null || val === undefined ? '' : String(val);
    if (/[",\n\r]/.test(s)) return `"${s.replace(/"/g, '""')}"`;
    return s;
  };
  const header = columns.map(escape).join(',');
  const body = rows.map((r) => columns.map((c) => escape(r[c])).join(',')).join('\n');
  const blob = new Blob([`${header}\n${body}`], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export const CHART_COLORS = [
  '#86BC25', // Deloitte enterprise green
  '#0F172A', // Deep navy slate
  '#0284C7', // Steel blue
  '#0D9488', // Teal
  '#4F770D', // Forest green
  '#D97706', // Amber
  '#64748B', // Slate gray
  '#DC2626', // Crimson
];

export function scoreBadgeClass(score: number): string {
  if (score >= 92) return 'bg-emerald-50 text-emerald-700 border-emerald-200';
  if (score >= 78) return 'bg-amber-50 text-amber-700 border-amber-200';
  return 'bg-rose-50 text-rose-700 border-rose-200';
}

import React, { useMemo, useState } from 'react';
import { ArrowDown, ArrowUp } from 'lucide-react';

interface DataTableProps {
  columns: string[];
  rows: Record<string, unknown>[];
  maxHeightClass?: string;
  compact?: boolean;
  onRowClick?: (row: Record<string, unknown>) => void;
}

export const DataTable: React.FC<DataTableProps> = ({
  columns,
  rows,
  maxHeightClass = 'max-h-[420px]',
  compact = false,
  onRowClick,
}) => {
  const [sortCol, setSortCol] = useState<string | null>(null);
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');

  const sortedRows = useMemo(() => {
    if (!sortCol) return rows;
    const copy = [...rows];
    copy.sort((a, b) => {
      const va = a[sortCol];
      const vb = b[sortCol];
      if (va === null || va === undefined) return 1;
      if (vb === null || vb === undefined) return -1;
      if (typeof va === 'number' && typeof vb === 'number') {
        return sortDir === 'asc' ? va - vb : vb - va;
      }
      return sortDir === 'asc'
        ? String(va).localeCompare(String(vb))
        : String(vb).localeCompare(String(va));
    });
    return copy;
  }, [rows, sortCol, sortDir]);

  const handleSort = (col: string) => {
    if (sortCol === col) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortCol(col);
      setSortDir('desc');
    }
  };

  if (!columns.length) {
    return (
      <div className="rounded-lg border border-dashed border-slate-200 py-10 text-center text-sm text-slate-500">
        No columns to display.
      </div>
    );
  }

  return (
    <div className={`overflow-auto rounded-lg border border-slate-200 bg-white ${maxHeightClass}`}>
      <table className="min-w-full border-collapse text-left text-xs">
        <thead className="sticky top-0 z-10 bg-slate-50/95 backdrop-blur border-b border-slate-200">
          <tr>
            {columns.map((col) => (
              <th
                key={col}
                onClick={() => handleSort(col)}
                className={`cursor-pointer select-none whitespace-nowrap font-semibold text-slate-700 hover:bg-slate-100 transition-colors ${
                  compact ? 'px-2.5 py-2' : 'px-3.5 py-2.5'
                }`}
              >
                <div className="inline-flex items-center gap-1">
                  <span>{col}</span>
                  {sortCol === col &&
                    (sortDir === 'asc' ? (
                      <ArrowUp className="h-3 w-3 text-deloitte-greenDark" />
                    ) : (
                      <ArrowDown className="h-3 w-3 text-deloitte-greenDark" />
                    ))}
                </div>
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {sortedRows.length === 0 ? (
            <tr>
              <td colSpan={columns.length} className="px-4 py-8 text-center text-slate-400">
                Query returned 0 rows.
              </td>
            </tr>
          ) : (
            sortedRows.map((row, idx) => (
              <tr
                key={idx}
                onClick={() => onRowClick?.(row)}
                className={`hover:bg-slate-50/80 transition-colors ${
                  onRowClick ? 'cursor-pointer' : ''
                }`}
              >
                {columns.map((col) => {
                  const val = row[col];
                  const isNum = typeof val === 'number';
                  return (
                    <td
                      key={col}
                      className={`whitespace-nowrap ${
                        compact ? 'px-2.5 py-1.5' : 'px-3.5 py-2'
                      } ${isNum ? 'tabular-nums font-medium text-slate-800' : 'text-slate-600'}`}
                    >
                      {val === null || val === undefined ? (
                        <span className="text-slate-300 italic">NULL</span>
                      ) : isNum ? (
                        Number.isInteger(val)
                          ? val.toLocaleString()
                          : val.toLocaleString(undefined, { maximumFractionDigits: 2 })
                      ) : (
                        String(val)
                      )}
                    </td>
                  );
                })}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
};

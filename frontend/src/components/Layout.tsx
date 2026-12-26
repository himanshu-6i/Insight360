import React, { useState } from 'react';
import {
  Activity,
  BarChart3,
  Bot,
  ChevronLeft,
  ChevronRight,
  Database,
  FileBarChart2,
  Layers,
  Menu,
  Sparkles,
  TerminalSquare,
  TrendingUp,
  Upload,
  X,
} from 'lucide-react';
import type { DatasetMeta, HealthInfo, NavTab } from '../types';
import { scoreBadgeClass } from '../utils/format';

interface LayoutProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  datasets: DatasetMeta[];
  activeDatasetId: string;
  onSelectDataset: (id: string) => void;
  health: HealthInfo | null;
  children: React.ReactNode;
}

const NAV_ITEMS: { id: NavTab; label: string; subtitle: string; icon: React.ComponentType<{ className?: string }> }[] = [
  { id: 'dashboard', label: 'Executive Dashboard', subtitle: 'Power BI-style cross-filtered canvas', icon: BarChart3 },
  { id: 'data', label: 'Data Studio & Cleaning', subtitle: 'Upload CSV/Excel, profile & clean', icon: Database },
  { id: 'sql', label: 'SQL Analytics Studio', subtitle: 'Read-only CTE & window queries', icon: TerminalSquare },
  { id: 'nl2sql', label: 'NL2SQL Assistant', subtitle: 'Plain-English to verified SQL', icon: Sparkles },
  { id: 'forecast', label: 'Business Forecasting', subtitle: 'Scikit-learn models & scenarios', icon: TrendingUp },
  { id: 'anomaly', label: 'Anomaly Detection', subtitle: 'Isolation Forest, MAD & IQR', icon: Activity },
  { id: 'reports', label: 'AI Business Reports', subtitle: 'Consulting briefs & PDF exports', icon: FileBarChart2 },
  { id: 'powerbi', label: 'Power BI & Architecture', subtitle: 'Star schema, DAX & M pack', icon: Layers },
];

export const Layout: React.FC<LayoutProps> = ({
  activeTab,
  onSelectTab,
  datasets,
  activeDatasetId,
  onSelectDataset,
  health,
  children,
}) => {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const activeNav = NAV_ITEMS.find((n) => n.id === activeTab) || NAV_ITEMS[0];
  const activeDataset = datasets.find((d) => d.id === activeDatasetId);

  const renderSidebarContent = (isMobile = false) => (
    <div className="flex h-full flex-col bg-deloitte-navy text-slate-200 select-none">
      {/* Brand header */}
      <div className="flex h-16 items-center justify-between px-4 border-b border-slate-800/80">
        <div className="flex items-center gap-2.5 overflow-hidden">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-slate-800 border border-slate-700/80">
            <span className="text-sm font-bold tracking-tight text-white">I3</span>
            <span className="ml-0.5 h-2 w-2 rounded-full bg-deloitte-green" />
          </div>
          {(!collapsed || isMobile) && (
            <div className="leading-tight min-w-0">
              <div className="flex items-center gap-1.5">
                <span className="font-bold text-[15px] tracking-tight text-white">Insight360</span>
                <span className="h-1.5 w-1.5 rounded-full bg-deloitte-green" />
              </div>
              <div className="text-[10px] font-medium uppercase tracking-widest text-slate-400 truncate">
                Enterprise Intelligence
              </div>
            </div>
          )}
        </div>
        {isMobile ? (
          <button
            onClick={() => setMobileOpen(false)}
            className="p-1.5 rounded-md text-slate-400 hover:text-white hover:bg-slate-800"
          >
            <X className="h-5 w-5" />
          </button>
        ) : (
          <button
            onClick={() => setCollapsed((c) => !c)}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="hidden lg:flex p-1.5 rounded-md text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        )}
      </div>

      {/* Navigation */}
      <nav className="flex-1 overflow-y-auto px-2.5 py-4 space-y-1">
        {(!collapsed || isMobile) && (
          <div className="px-2.5 pb-2 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
            Analytics Workspace
          </div>
        )}
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive = activeTab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => {
                onSelectTab(item.id);
                if (isMobile) setMobileOpen(false);
              }}
              title={collapsed && !isMobile ? item.label : undefined}
              className={`group relative flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left text-[13px] font-medium transition-all ${
                isActive
                  ? 'bg-slate-800/95 text-white shadow-sm'
                  : 'text-slate-400 hover:bg-slate-800/50 hover:text-slate-100'
              }`}
            >
              {isActive && (
                <span className="absolute left-0 top-1.5 bottom-1.5 w-1 rounded-r-full bg-deloitte-green" />
              )}
              <Icon
                className={`h-4 w-4 shrink-0 transition-colors ${
                  isActive ? 'text-deloitte-green' : 'text-slate-400 group-hover:text-slate-200'
                }`}
              />
              {(!collapsed || isMobile) && <span className="truncate">{item.label}</span>}
            </button>
          );
        })}
      </nav>

      {/* Footer status */}
      <div className="border-t border-slate-800/80 p-3">
        {(!collapsed || isMobile) ? (
          <div className="rounded-lg bg-slate-800/60 border border-slate-700/60 p-3 space-y-2">
            <div className="flex items-center gap-2 text-xs font-medium text-slate-200">
              <Bot className="h-3.5 w-3.5 text-deloitte-green shrink-0" />
              <span className="truncate">
                {health?.ai_mode === 'gemini_hybrid' ? 'Gemini Hybrid Mode' : 'Grounded Offline AI'}
              </span>
            </div>
            <div className="text-[11px] leading-snug text-slate-400">
              Read-only SQL sandbox • Python ML • Star-schema Power BI export
            </div>
          </div>
        ) : (
          <div className="flex justify-center" title={health?.ai_mode === 'gemini_hybrid' ? 'Gemini Hybrid AI' : 'Grounded Offline AI'}>
            <div className="h-2.5 w-2.5 rounded-full bg-deloitte-green" />
          </div>
        )}
      </div>
    </div>
  );

  return (
    <div className="flex h-screen overflow-hidden bg-canvas">
      {/* Desktop sidebar */}
      <aside
        className={`hidden lg:block shrink-0 transition-all duration-200 ${
          collapsed ? 'w-[70px]' : 'w-[252px]'
        }`}
      >
        {renderSidebarContent(false)}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="w-[260px] h-full shadow-2xl">{renderSidebarContent(true)}</div>
          <div className="flex-1 bg-slate-950/50" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      {/* Main area */}
      <div className="flex flex-1 flex-col min-w-0 overflow-hidden">
        {/* Top Command Bar */}
        <header className="no-print flex h-16 shrink-0 items-center justify-between gap-4 border-b border-slate-200 bg-white px-4 lg:px-6">
          <div className="flex items-center gap-3 min-w-0">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-lg text-slate-600 hover:bg-slate-100"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <h1 className="text-[16px] lg:text-[18px] font-bold tracking-tight text-slate-900 truncate">
                {activeNav.label}
              </h1>
              <p className="hidden sm:block text-[11.5px] text-slate-500 truncate">
                {activeNav.subtitle}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            {/* Global Dataset Selector */}
            <div className="hidden md:flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50/80 pl-2.5 pr-1.5 py-1">
              <Database className="h-3.5 w-3.5 text-slate-500 shrink-0" />
              <select
                value={activeDatasetId}
                onChange={(e) => onSelectDataset(e.target.value)}
                aria-label="Active dataset"
                className="bg-transparent text-xs font-semibold text-slate-800 outline-none max-w-[210px] truncate cursor-pointer pr-1"
              >
                {datasets.map((ds) => (
                  <option key={ds.id} value={ds.id}>
                    {ds.name} ({ds.row_count.toLocaleString()} rows)
                  </option>
                ))}
              </select>
              {activeDataset && (
                <span
                  title="Data Quality Score"
                  className={`rounded-md border px-1.5 py-0.5 text-[10px] font-bold tabular-nums ${scoreBadgeClass(
                    activeDataset.quality_score
                  )}`}
                >
                  Q {activeDataset.quality_score.toFixed(0)}
                </span>
              )}
            </div>

            <button
              onClick={() => onSelectTab('data')}
              className="inline-flex items-center gap-1.5 rounded-lg bg-deloitte-greenDark px-3 py-2 text-xs font-semibold text-white shadow-sm hover:bg-deloitte-greenDeep transition-colors"
            >
              <Upload className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Upload Data</span>
            </button>
          </div>
        </header>

        {/* Scrollable page body */}
        <main className="flex-1 overflow-y-auto px-4 py-5 lg:px-6 lg:py-6">
          <div className="mx-auto max-w-[1440px]">{children}</div>
        </main>
      </div>
    </div>
  );
};

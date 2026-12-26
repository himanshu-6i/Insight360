import { useCallback, useEffect, useState } from 'react';
import { AlertCircle, Loader2 } from 'lucide-react';
import { api } from './api';
import { Layout } from './components/Layout';
import type { DatasetMeta, HealthInfo, NavTab } from './types';
import { AnomalyView } from './views/AnomalyView';
import { DashboardView } from './views/DashboardView';
import { DataStudioView } from './views/DataStudioView';
import { ForecastView } from './views/ForecastView';
import { NL2SQLView } from './views/NL2SQLView';
import { PowerBIView } from './views/PowerBIView';
import { ReportsView } from './views/ReportsView';
import { SQLStudioView } from './views/SQLStudioView';

export function App() {
  const [activeTab, setActiveTab] = useState<NavTab>('dashboard');
  const [datasets, setDatasets] = useState<DatasetMeta[]>([]);
  const [activeDatasetId, setActiveDatasetId] = useState<string>('');
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [bootError, setBootError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [sqlHandoff, setSqlHandoff] = useState<string | undefined>(undefined);

  const loadWorkspace = useCallback(async (preferredId?: string) => {
    try {
      const [h, dsRes] = await Promise.all([api.health(), api.listDatasets()]);
      setHealth(h);
      setDatasets(dsRes.datasets);
      setBootError(null);
      if (dsRes.datasets.length > 0) {
        setActiveDatasetId((curr) => {
          if (preferredId && dsRes.datasets.some((d) => d.id === preferredId)) return preferredId;
          if (curr && dsRes.datasets.some((d) => d.id === curr)) return curr;
          return dsRes.datasets[0].id;
        });
      }
    } catch (err) {
      setBootError(
        err instanceof Error
          ? err.message
          : 'Unable to reach Insight360 FastAPI backend on port 8000.'
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadWorkspace();
  }, [loadWorkspace]);

  const activeDataset = datasets.find((d) => d.id === activeDatasetId) || datasets[0];

  const handleOpenInSqlStudio = (sql: string) => {
    setSqlHandoff(sql);
    setActiveTab('sql');
  };

  if (loading) {
    return (
      <div className="flex h-screen flex-col items-center justify-center bg-canvas gap-3 text-slate-600">
        <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-deloitte-navy text-white font-bold text-lg shadow-lg">
          I3<span className="ml-0.5 h-2 w-2 rounded-full bg-deloitte-green" />
        </div>
        <div className="flex items-center gap-2 text-sm font-medium">
          <Loader2 className="h-4 w-4 animate-spin text-deloitte-greenDark" />
          Initializing Insight360 Enterprise Intelligence Platform...
        </div>
      </div>
    );
  }

  if (bootError || !activeDataset) {
    return (
      <div className="flex h-screen items-center justify-center bg-canvas p-6">
        <div className="max-w-md rounded-2xl border border-rose-200 bg-white p-6 shadow-card space-y-3">
          <div className="flex items-center gap-2 text-rose-700 font-bold text-sm">
            <AlertCircle className="h-5 w-5" /> Backend Connection Unavailable
          </div>
          <p className="text-xs text-slate-600 leading-relaxed">
            {bootError || 'No datasets loaded yet.'} Start the FastAPI server with{' '}
            <code className="font-mono bg-slate-100 px-1.5 py-0.5 rounded">
              uvicorn app.main:app --reload --port 8000
            </code>{' '}
            inside <code className="font-mono bg-slate-100 px-1 rounded">backend/</code>.
          </p>
          <button
            onClick={() => {
              setLoading(true);
              loadWorkspace();
            }}
            className="rounded-lg bg-deloitte-navy px-4 py-2 text-xs font-bold text-white hover:bg-slate-800"
          >
            Retry Connection
          </button>
        </div>
      </div>
    );
  }

  return (
    <Layout
      activeTab={activeTab}
      onSelectTab={setActiveTab}
      datasets={datasets}
      activeDatasetId={activeDataset.id}
      onSelectDataset={(id) => {
        setActiveDatasetId(id);
        setSqlHandoff(undefined);
      }}
      health={health}
    >
      {activeTab === 'dashboard' && (
        <DashboardView dataset={activeDataset} onJumpToCleaning={() => setActiveTab('data')} />
      )}
      {activeTab === 'data' && (
        <DataStudioView
          datasets={datasets}
          activeDataset={activeDataset}
          onSelectDataset={setActiveDatasetId}
          onDatasetsChanged={loadWorkspace}
        />
      )}
      {activeTab === 'sql' && (
        <SQLStudioView dataset={activeDataset} initialSql={sqlHandoff} />
      )}
      {activeTab === 'nl2sql' && (
        <NL2SQLView dataset={activeDataset} onOpenInSqlStudio={handleOpenInSqlStudio} />
      )}
      {activeTab === 'forecast' && <ForecastView dataset={activeDataset} />}
      {activeTab === 'anomaly' && <AnomalyView dataset={activeDataset} />}
      {activeTab === 'reports' && <ReportsView dataset={activeDataset} />}
      {activeTab === 'powerbi' && <PowerBIView dataset={activeDataset} />}
    </Layout>
  );
}

export default App;

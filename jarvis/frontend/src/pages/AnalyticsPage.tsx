import { useEffect, useState } from 'react';
import { AlertTriangle, BarChart3, Play, Table } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AppShell } from '../components/layout/AppShell';
import { ActionButton, SurfacePanel } from '../components/ui/WorkspacePrimitives';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';

const SAMPLE_CSV = `month,region,revenue,orders
2026-01,North,10200,45
2026-02,North,10800,49
2026-03,North,11100,51
2026-04,North,10950,50
2026-05,North,38500,162
2026-01,South,8400,34
2026-02,South,8750,36
2026-03,South,9100,38`;

export function AnalyticsPage() {
  const [datasetName, setDatasetName] = useState('regional_revenue_2026.csv');
  const [csvText, setCsvText] = useState(SAMPLE_CSV);
  const [question, setQuestion] = useState('Show total revenue by region');
  const [customSql, setCustomSql] = useState('');
  const [result, setResult] = useState<any>(null);
  const [artifacts, setArtifacts] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);

  const loadArtifacts = async () => {
    const res = await api.get<{ artifacts?: any[] }>('/api/analytics/artifacts');
    if (res.ok) setArtifacts(res.data.artifacts || []);
  };

  useEffect(() => {
    void loadArtifacts();
  }, []);

  const handleAnalyze = async () => {
    setLoading(true);
    try {
      const res = await api.post('/api/analytics/analyze', {
        dataset_name: datasetName.trim() || 'uploaded.csv',
        csv_text: csvText,
        question: question.trim(),
        custom_sql: customSql.trim() || undefined,
      });
      if (res.ok) {
        setResult(res.data);
        await loadArtifacts();
      } else {
        toast({ title: 'Query blocked / error', description: res.detail, variant: 'destructive' });
      }
    } finally {
      setLoading(false);
    }
  };

  const chart = result?.chart_spec;

  return (
    <AppShell
      title="Analytics Studio"
      subtitle="Read-only CSV & SQL analytics, anomaly detection, and grounded charts"
    >
      <div className="max-w-7xl mx-auto space-y-5">
        <SurfacePanel title="Dataset & Read-Only SQL Query">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <div className="space-y-2">
              <label className="text-xs text-[var(--j-slate)]">Dataset name & CSV content</label>
              <input
                value={datasetName}
                onChange={(e) => setDatasetName(e.target.value)}
                className="w-full px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
              />
              <textarea
                value={csvText}
                onChange={(e) => setCsvText(e.target.value)}
                rows={7}
                className="w-full px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
              />
            </div>
            <div className="flex flex-col gap-2.5">
              <label className="text-xs text-[var(--j-slate)]">Analytical question</label>
              <input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="e.g., Show average revenue by region"
                className="px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
              />
              <label className="text-xs text-[var(--j-slate)]">Optional read-only SQL (table: dataset)</label>
              <textarea
                value={customSql}
                onChange={(e) => setCustomSql(e.target.value)}
                rows={3}
                placeholder='SELECT "region", SUM("revenue") AS total_rev FROM "dataset" GROUP BY "region"'
                className="px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
              />
              <ActionButton variant="primary" size="md" onClick={() => void handleAnalyze()} disabled={loading} className="mt-auto">
                <Play size={13} /> {loading ? 'Executing read-only query...' : 'Run Grounded Analysis'}
              </ActionButton>
            </div>
          </div>
        </SurfacePanel>

        {result?.status === 'clarification_needed' && (
          <div className="p-4 rounded-xl bg-[var(--j-warning)]/10 border border-[var(--j-warning)]/35 text-xs text-[var(--j-warning)]">
            <strong>Clarification required:</strong> {result.clarification}
          </div>
        )}

        {result?.status === 'completed' && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <SurfacePanel title="Grounded Visualization" action={<BarChart3 size={14} className="text-[var(--j-cyan)]" />}>
              <div className="space-y-3">
                {chart?.data?.length > 0 ? (
                  <div className="h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      {chart.chart_type === 'line' ? (
                        <LineChart data={chart.data}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#222835" />
                          <XAxis dataKey={chart.x_key} stroke="#97a3b6" fontSize={11} />
                          <YAxis stroke="#97a3b6" fontSize={11} />
                          <Tooltip contentStyle={{ backgroundColor: '#12161f', borderColor: '#31394b' }} />
                          {chart.y_keys.map((k: string) => (
                            <Line key={k} type="monotone" dataKey={k} stroke="#38d2f4" strokeWidth={2} />
                          ))}
                        </LineChart>
                      ) : (
                        <BarChart data={chart.data}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#222835" />
                          <XAxis dataKey={chart.x_key} stroke="#97a3b6" fontSize={11} />
                          <YAxis stroke="#97a3b6" fontSize={11} />
                          <Tooltip contentStyle={{ backgroundColor: '#12161f', borderColor: '#31394b' }} />
                          {chart.y_keys.map((k: string) => (
                            <Bar key={k} dataKey={k} fill="#38d2f4" radius={[4, 4, 0, 0]} />
                          ))}
                        </BarChart>
                      )}
                    </ResponsiveContainer>
                  </div>
                ) : (
                  <p className="text-xs text-[var(--j-muted)]">No numeric series returned.</p>
                )}
                <div className="text-xs text-[var(--j-slate)]">{result.explanation}</div>
                <pre className="p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-[11px] font-mono text-[var(--j-cyan)] overflow-x-auto">
                  {result.executed_sql}
                </pre>
              </div>
            </SurfacePanel>

            <SurfacePanel title={`Query Results (${result.result_rows?.length || 0} rows)`} action={<Table size={14} className="text-[var(--j-cyan)]" />}>
              <div className="space-y-3">
                <div className="overflow-auto max-h-56">
                  <table className="w-full text-left text-xs font-mono">
                    <thead>
                      <tr className="border-b border-[var(--j-border)] text-[var(--j-muted)]">
                        {result.result_rows?.[0] &&
                          Object.keys(result.result_rows[0]).map((col) => (
                            <th key={col} className="py-1.5 pr-3">
                              {col}
                            </th>
                          ))}
                      </tr>
                    </thead>
                    <tbody>
                      {(result.result_rows || []).map((row: any, idx: number) => (
                        <tr key={idx} className="border-b border-[var(--j-border)]/50 text-[var(--j-ice)]">
                          {Object.values(row).map((val: any, j) => (
                            <td key={j} className="py-1.5 pr-3 tabular-nums">
                              {String(val)}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {result.anomalies?.length > 0 && (
                  <div className="p-3 rounded-lg bg-[var(--j-warning)]/10 border border-[var(--j-warning)]/35 text-xs">
                    <div className="font-medium text-[var(--j-warning)] flex items-center gap-1.5 mb-1">
                      <AlertTriangle size={14} /> Statistical anomalies ({result.anomalies.length})
                    </div>
                    {result.anomalies.map((a: any, i: number) => (
                      <div key={i} className="font-mono text-[11px] text-[var(--j-slate)]">
                        row {a.row_index}: {a.column} = {a.value} (z={a.z_score})
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </SurfacePanel>
          </div>
        )}

        {artifacts.length > 0 && (
          <SurfacePanel title={`Recent Persisted Artifacts (${artifacts.length})`}>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5 text-xs">
              {artifacts.slice(0, 6).map((a) => (
                <div key={a.artifact_id} className="p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]">
                  <div className="text-[var(--j-ice)] font-medium truncate">{a.dataset_name}</div>
                  <div className="text-[11px] text-[var(--j-muted)] truncate">{a.question || a.executed_sql}</div>
                </div>
              ))}
            </div>
          </SurfacePanel>
        )}
      </div>
    </AppShell>
  );
}

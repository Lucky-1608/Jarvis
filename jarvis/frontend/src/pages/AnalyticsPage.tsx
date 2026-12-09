import { useEffect, useState } from 'react';
import { PageShell } from '../components/ui/PageShell';
import { PageHeader } from '../components/ui/PageHeader';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';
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
    loadArtifacts().catch(() => {});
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
        loadArtifacts().catch(() => {});
      } else {
        toast({ title: 'Query Blocked / Error', description: res.detail, variant: 'destructive' });
      }
    } finally {
      setLoading(false);
    }
  };

  const chart = result?.chart_spec;

  return (
    <PageShell>
      <PageHeader
        title="Analytics Studio"
        description="Read-only CSV & SQL analytics with strict query validation, statistical anomaly detection, and grounded Recharts visualizations"
      />
      <div className="p-6 max-w-7xl mx-auto w-full flex flex-col gap-6">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 p-4 rounded-lg bg-black/35 border border-white/10">
          <div className="flex flex-col gap-2">
            <label className="text-xs text-zinc-400">Dataset Name & CSV Content</label>
            <input
              value={datasetName}
              onChange={(e) => setDatasetName(e.target.value)}
              className="px-3 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white font-mono"
            />
            <textarea
              value={csvText}
              onChange={(e) => setCsvText(e.target.value)}
              rows={7}
              className="px-3 py-2 rounded bg-black/50 border border-white/15 text-xs text-white font-mono"
            />
          </div>
          <div className="flex flex-col gap-2.5">
            <label className="text-xs text-zinc-400">Analytical Question</label>
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="e.g., Show average revenue by region"
              className="px-3 py-2 rounded bg-black/50 border border-white/15 text-xs text-white"
            />
            <label className="text-xs text-zinc-400">Optional Read-Only SQL (table name: dataset)</label>
            <textarea
              value={customSql}
              onChange={(e) => setCustomSql(e.target.value)}
              rows={3}
              placeholder='SELECT "region", SUM("revenue") AS total_rev FROM "dataset" GROUP BY "region"'
              className="px-3 py-2 rounded bg-black/50 border border-white/15 text-xs text-white font-mono"
            />
            <button
              onClick={handleAnalyze}
              disabled={loading}
              className="mt-auto px-4 py-2 rounded bg-[var(--accent-cyan)]/20 border border-[var(--accent-cyan)]/40 text-[var(--accent-cyan)] text-xs font-semibold flex items-center justify-center gap-2"
            >
              <Play size={14} /> {loading ? 'Executing Read-Only Query...' : 'Run Grounded Analysis'}
            </button>
          </div>
        </div>

        {result?.status === 'clarification_needed' && (
          <div className="p-4 rounded-lg bg-amber-500/10 border border-amber-500/40 text-xs text-amber-200">
            <strong>Clarification Required:</strong> {result.clarification}
          </div>
        )}

        {result?.status === 'completed' && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="p-4 rounded-lg bg-black/35 border border-white/10 flex flex-col gap-3">
              <h3 className="text-xs uppercase tracking-wider text-zinc-400 flex items-center gap-2">
                <BarChart3 size={14} /> Grounded Chart
              </h3>
              {chart?.data?.length > 0 ? (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    {chart.chart_type === 'line' ? (
                      <LineChart data={chart.data}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#27272a" />
                        <XAxis dataKey={chart.x_key} stroke="#a1a1aa" fontSize={11} />
                        <YAxis stroke="#a1a1aa" fontSize={11} />
                        <Tooltip contentStyle={{ backgroundColor: '#09090b', borderColor: '#27272a' }} />
                        {chart.y_keys.map((k: string) => (
                          <Line key={k} type="monotone" dataKey={k} stroke="#00d4ff" strokeWidth={2} />
                        ))}
                      </LineChart>
                    ) : (
                      <BarChart data={chart.data}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#27272a" />
                        <XAxis dataKey={chart.x_key} stroke="#a1a1aa" fontSize={11} />
                        <YAxis stroke="#a1a1aa" fontSize={11} />
                        <Tooltip contentStyle={{ backgroundColor: '#09090b', borderColor: '#27272a' }} />
                        {chart.y_keys.map((k: string) => (
                          <Bar key={k} dataKey={k} fill="#00d4ff" radius={[4, 4, 0, 0]} />
                        ))}
                      </BarChart>
                    )}
                  </ResponsiveContainer>
                </div>
              ) : (
                <p className="text-xs text-zinc-500">No numeric series returned for chart plotting.</p>
              )}
              <div className="text-xs text-zinc-300">{result.explanation}</div>
              <pre className="p-2.5 rounded bg-black/60 border border-white/10 text-[11px] text-[var(--accent-cyan)] overflow-x-auto">
                {result.executed_sql}
              </pre>
            </div>

            <div className="p-4 rounded-lg bg-black/35 border border-white/10 flex flex-col gap-3">
              <h3 className="text-xs uppercase tracking-wider text-zinc-400 flex items-center gap-2">
                <Table size={14} /> Query Results ({result.result_rows?.length || 0} rows)
              </h3>
              <div className="overflow-auto max-h-48">
                <table className="w-full text-left text-xs font-mono">
                  <thead>
                    <tr className="border-b border-white/10 text-zinc-400">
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
                      <tr key={idx} className="border-b border-white/5 text-zinc-200">
                        {Object.values(row).map((val: any, j) => (
                          <td key={j} className="py-1.5 pr-3">
                            {String(val)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {result.anomalies?.length > 0 && (
                <div className="p-3 rounded bg-amber-500/10 border border-amber-500/30 text-xs text-amber-200">
                  <div className="font-semibold flex items-center gap-1.5 mb-1">
                    <AlertTriangle size={14} /> Statistical Anomalies ({result.anomalies.length})
                  </div>
                  {result.anomalies.map((a: any, i: number) => (
                    <div key={i} className="font-mono text-[11px]">
                      row {a.row_index}: {a.column} = {a.value} (z={a.z_score})
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {artifacts.length > 0 && (
          <div className="p-4 rounded-lg bg-black/30 border border-white/10 text-xs">
            <div className="text-zinc-400 uppercase tracking-wider mb-2">Recent Persisted Artifacts ({artifacts.length})</div>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
              {artifacts.slice(0, 6).map((a) => (
                <div key={a.artifact_id} className="p-2 rounded bg-black/40 border border-white/5">
                  <div className="text-zinc-200 font-medium truncate">{a.dataset_name}</div>
                  <div className="text-[11px] text-zinc-500 truncate">{a.question || a.executed_sql}</div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </PageShell>
  );
}

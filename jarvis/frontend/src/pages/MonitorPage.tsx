import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity,
  Bell,
  Cpu,
  HeartPulse,
  RefreshCw,
  ScrollText,
  Server,
  ShieldCheck,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import {
  ActionButton,
  EmptyState,
  ErrorBanner,
  LoadingState,
  MetricTile,
  StatusPill,
  SurfaceCard,
  SurfacePanel,
  TabBar,
  VirtualList,
} from '../components/ui/WorkspacePrimitives';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';

export function MonitorPage() {
  const [tab, setTab] = useState<'system' | 'logs' | 'notifications'>(() => {
    const h = window.location.hash;
    if (h.includes('tab=logs')) return 'logs';
    if (h.includes('tab=notifications')) return 'notifications';
    return 'system';
  });
  const [providers, setProviders] = useState<any>(null);
  const [sysMetrics, setSysMetrics] = useState<any>(null);
  const [diagnostics, setDiagnostics] = useState<any>(null);
  const [selfEval, setSelfEval] = useState<any>(null);
  const [logs, setLogs] = useState<any>(null);
  const [notifications, setNotifications] = useState<any[]>([]);
  const [logSearch, setLogSearch] = useState('');
  const [checking, setChecking] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    const [pRes, sRes, dRes, evRes, lRes, nRes] = await Promise.all([
      api.get('/api/models/providers'),
      api.get('/api/observability/system'),
      api.get('/api/observability/diagnostics'),
      api.get('/api/observability/self-eval'),
      api.get('/api/observability/logs?limit=120'),
      api.get('/api/personal/notifications'),
    ]);
    if (!sRes.ok && !dRes.ok) setError(sRes.detail || 'Could not load observability telemetry.');
    if (pRes.ok) setProviders(pRes.data);
    if (sRes.ok) setSysMetrics(sRes.data);
    if (dRes.ok) setDiagnostics(dRes.data);
    if (evRes.ok) setSelfEval(evRes.data);
    if (lRes.ok) setLogs(lRes.data);
    if (nRes.ok) setNotifications(nRes.data.notifications || []);
    setLoading(false);
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    const onHash = () => {
      if (window.location.hash.includes('tab=logs')) setTab('logs');
      else if (window.location.hash.includes('tab=notifications')) setTab('notifications');
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  const runSelfHeal = async () => {
    setChecking(true);
    const res = await api.post('/api/observability/self-heal', {});
    setChecking(false);
    if (res.ok) {
      toast({
        title: 'Self-heal sweep complete',
        description: `${(res.data.actions_taken || []).length} recovery action(s) applied.`,
      });
      await loadAll();
    } else {
      toast({ title: 'Self-heal failed', description: res.detail, variant: 'destructive' });
    }
  };

  const filteredToolLogs = useMemo(() => {
    const list = logs?.tool_calls || [];
    const q = logSearch.trim().toLowerCase();
    if (!q) return list;
    return list.filter((t: any) => JSON.stringify(t).toLowerCase().includes(q));
  }, [logs, logSearch]);

  const filteredModelLogs = useMemo(() => {
    const list = logs?.model_calls || [];
    const q = logSearch.trim().toLowerCase();
    if (!q) return list;
    return list.filter((m: any) => JSON.stringify(m).toLowerCase().includes(q));
  }, [logs, logSearch]);

  return (
    <AppShell
      title="System & Execution Logs"
      subtitle="Host telemetry, redacted execution traces, diagnostics, self-healing & notifications"
      actions={
        <div className="flex items-center gap-1.5">
          <ActionButton size="xs" variant="success" onClick={() => void runSelfHeal()} disabled={checking}>
            <HeartPulse size={12} /> {checking ? 'Checking...' : 'Self-Heal'}
          </ActionButton>
          <ActionButton size="xs" variant="ghost" onClick={() => void loadAll()} title="Refresh">
            <RefreshCw size={13} />
          </ActionButton>
        </div>
      }
      subbar={
        <TabBar
          tabs={[
            { id: 'system', label: 'System Monitoring' },
            { id: 'logs', label: 'Execution Logs' },
            { id: 'notifications', label: 'Notifications', count: notifications.length },
          ]}
          active={tab}
          onChange={(id) => setTab(id as typeof tab)}
        />
      }
    >
      <div className="max-w-7xl mx-auto space-y-5">
        {error && <ErrorBanner message={error} onRetry={() => void loadAll()} />}

        {loading ? (
          <LoadingState rows={3} label="Loading system monitoring" />
        ) : tab === 'system' ? (
          <div className="space-y-5">
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
              <MetricTile
                label="Primary Provider"
                value={providers?.primary_provider || '—'}
                tone="cyan"
                icon={<Server size={14} />}
              />
              <MetricTile
                label="CPU / Memory"
                value={sysMetrics?.cpu_percent != null && sysMetrics?.memory?.percent != null
                  ? `${sysMetrics?.cpu_percent}% · ${sysMetrics?.memory?.percent}%`
                  : 'Unavailable'}
                meta={sysMetrics?.cpu_count ? `${sysMetrics.cpu_count} logical cores` : undefined}
                icon={<Cpu size={14} />}
              />
              <MetricTile
                label="Process RSS"
                value={sysMetrics?.process?.rss_mb != null ? `${sysMetrics?.process?.rss_mb} MB` : 'Unavailable'}
                meta={sysMetrics?.disk?.percent !== undefined ? `Disk ${sysMetrics.disk.percent}% used` : undefined}
                icon={<Activity size={14} />}
              />
              <MetricTile
                label="Platform Health"
                value={diagnostics?.healthy ? 'Healthy' : 'Attention'}
                tone={diagnostics?.healthy ? 'success' : 'warning'}
                icon={<ShieldCheck size={14} />}
              />
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              <SurfacePanel title="Subsystem Diagnostics" subtitle="Real database, router, desktop engine, and queue checks">
                {diagnostics ? (
                  <div className="space-y-2 text-xs">
                    {Object.entries(diagnostics)
                      .filter(([k]) => k !== 'timestamp')
                      .map(([key, val]) => (
                        <div
                          key={key}
                          className="flex items-center justify-between gap-2 p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]"
                        >
                          <span className="font-mono text-[var(--j-slate)]">{key}</span>
                          {typeof val === 'boolean' ? (
                            <StatusPill tone={val ? 'success' : 'danger'} dot>
                              {val ? 'OK' : 'Issue'}
                            </StatusPill>
                          ) : typeof val === 'object' && val !== null ? (
                            <span className="font-mono text-[11px] text-[var(--j-ice)] truncate max-w-[240px]">
                              {JSON.stringify(val)}
                            </span>
                          ) : (
                            <span className="font-mono text-[var(--j-ice)]">{String(val)}</span>
                          )}
                        </div>
                      ))}
                  </div>
                ) : (
                  <p className="text-xs text-[var(--j-muted)]">No diagnostics returned.</p>
                )}
              </SurfacePanel>

              <SurfacePanel title="Self-Evaluation Engine (A56)" subtitle="Observed reliability and verification metrics">
                {selfEval ? (
                  <div className="space-y-2 text-xs">
                    {Object.entries(selfEval).map(([key, val]) => (
                      <div
                        key={key}
                        className="flex items-center justify-between gap-2 p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]"
                      >
                        <span className="font-mono text-[var(--j-slate)]">{key}</span>
                        <span className="font-mono text-[11px] text-[var(--j-cyan)] truncate max-w-[240px]">
                          {typeof val === 'object' ? JSON.stringify(val) : String(val)}
                        </span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-xs text-[var(--j-muted)]">No self-evaluation metrics recorded yet.</p>
                )}
              </SurfacePanel>
            </div>
          </div>
        ) : tab === 'logs' ? (
          <SurfacePanel
            title="Redacted Execution Logs"
            subtitle="Trace-correlated tool invocations and model calls"
            action={
              <div className="flex items-center gap-2 bg-[var(--j-canvas)] border border-[var(--j-border)] rounded-lg px-2.5 py-1">
                <ScrollText size={13} className="text-[var(--j-cyan)]" />
                <input
                  value={logSearch}
                  onChange={(e) => setLogSearch(e.target.value)}
                  placeholder="Filter trace, tool, model..."
                  aria-label="Filter execution logs"
                  className="bg-transparent text-xs font-mono text-[var(--j-ice)] focus:outline-none w-48"
                />
              </div>
            }
          >
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="rounded-lg border border-[var(--j-border)] bg-[var(--j-canvas)] overflow-hidden">
                <div className="px-3 py-2 border-b border-[var(--j-border)] text-[11px] font-mono text-[var(--j-muted)]">
                  Tool Executions ({filteredToolLogs.length})
                </div>
                <VirtualList
                  items={filteredToolLogs}
                  itemHeight={58}
                  height={420}
                  empty={<div className="p-6 text-center text-xs text-[var(--j-muted)]">No tool logs matched.</div>}
                  renderItem={(t: any) => (
                    <div className="px-3 py-2.5 border-b border-[var(--j-border)]/60 text-[11px] font-mono">
                      <div className="flex justify-between text-[var(--j-cyan)]">
                        <span className="truncate">{t.tool_id || t.tool_name}</span>
                        <span className="tabular-nums shrink-0">
                          {t.duration_ms ?? 0}ms · {t.status}
                        </span>
                      </div>
                      <div className="text-[10px] text-[var(--j-muted)] truncate mt-0.5">trace={t.trace_id || '—'}</div>
                    </div>
                  )}
                />
              </div>

              <div className="rounded-lg border border-[var(--j-border)] bg-[var(--j-canvas)] overflow-hidden">
                <div className="px-3 py-2 border-b border-[var(--j-border)] text-[11px] font-mono text-[var(--j-muted)]">
                  Model Calls ({filteredModelLogs.length})
                </div>
                <VirtualList
                  items={filteredModelLogs}
                  itemHeight={58}
                  height={420}
                  empty={<div className="p-6 text-center text-xs text-[var(--j-muted)]">No model logs matched.</div>}
                  renderItem={(m: any) => (
                    <div className="px-3 py-2.5 border-b border-[var(--j-border)]/60 text-[11px] font-mono">
                      <div className="flex justify-between text-[var(--j-violet)]">
                        <span className="truncate">
                          {m.provider} · {m.model}
                        </span>
                        <span className="tabular-nums shrink-0">
                          {m.total_tokens ?? 0} tok · {m.latency_ms ?? 0}ms
                        </span>
                      </div>
                      <div className="text-[10px] text-[var(--j-muted)] truncate mt-0.5">trace={m.trace_id || '—'}</div>
                    </div>
                  )}
                />
              </div>
            </div>
          </SurfacePanel>
        ) : (
          <SurfacePanel title={`Notifications (${notifications.length})`}>
            {notifications.length === 0 ? (
              <EmptyState title="No notifications queued" description="Proactive reminders, watcher alerts, and approval notices appear here." />
            ) : (
              <div className="space-y-2">
                {notifications.map((n) => (
                  <SurfaceCard key={n.id} className="p-3 text-xs flex items-start gap-3">
                    <Bell size={14} className="text-[var(--j-cyan)] mt-0.5 shrink-0" />
                    <div className="min-w-0">
                      <div className="font-medium text-[var(--j-ice)]">{n.title}</div>
                      <div className="text-[var(--j-slate)] mt-0.5">{n.content}</div>
                    </div>
                  </SurfaceCard>
                ))}
              </div>
            )}
          </SurfacePanel>
        )}
      </div>
    </AppShell>
  );
}

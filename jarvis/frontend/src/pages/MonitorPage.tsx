import { useEffect, useState } from 'react';
import { Activity, Bell, Cpu, HeartPulse, RefreshCw, ScrollText, Server, ShieldCheck } from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { PageHeader } from '../components/ui/PageHeader';
import { StatusPill, SurfaceCard, TabBar } from '../components/ui/WorkspacePrimitives';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';

export function MonitorPage() {
  const [tab, setTab] = useState<'system' | 'logs' | 'notifications'>(() =>
    window.location.hash.includes('tab=logs') ? 'logs' : 'system'
  );
  const [providers, setProviders] = useState<any>(null);
  const [sysMetrics, setSysMetrics] = useState<any>(null);
  const [diagnostics, setDiagnostics] = useState<any>(null);
  const [selfEval, setSelfEval] = useState<any>(null);
  const [logs, setLogs] = useState<any>(null);
  const [notifications, setNotifications] = useState<any[]>([]);
  const [logSearch, setLogSearch] = useState('');
  const [checking, setChecking] = useState(false);

  const loadAll = async () => {
    const [pRes, sRes, dRes, evRes, lRes, nRes] = await Promise.all([
      api.get('/api/models/providers'),
      api.get('/api/observability/system'),
      api.get('/api/observability/diagnostics'),
      api.get('/api/observability/self-eval'),
      api.get('/api/observability/logs?limit=60'),
      api.get('/api/personal/notifications'),
    ]);
    if (pRes.ok) setProviders(pRes.data);
    if (sRes.ok) setSysMetrics(sRes.data);
    if (dRes.ok) setDiagnostics(dRes.data);
    if (evRes.ok) setSelfEval(evRes.data);
    if (lRes.ok) setLogs(lRes.data);
    if (nRes.ok) setNotifications(nRes.data.notifications || []);
  };

  useEffect(() => {
    loadAll().catch(() => {});
  }, []);

  const runSelfHeal = async () => {
    setChecking(true);
    const res = await api.post('/api/observability/self-heal', {});
    setChecking(false);
    if (res.ok) {
      toast({
        title: 'Self-Heal Sweep Complete',
        description: `${(res.data.actions_taken || []).length} recovery action(s) applied.`,
      });
      await loadAll();
    }
  };

  return (
    <AppShell
      title="Monitoring, Logs & Self-Healing"
      subtitle="System Telemetry, Redacted Execution Logs, Diagnostics & Notifications"
      actions={
        <TabBar
          tabs={[
            { id: 'system', label: 'System & Health' },
            { id: 'logs', label: 'Execution Logs' },
            { id: 'notifications', label: 'Notifications', count: notifications.length },
          ]}
          active={tab}
          onChange={(id) => setTab(id as typeof tab)}
        />
      }
    >
      <div className="max-w-7xl mx-auto space-y-5">
        <PageHeader
          title="System Intelligence & Observability"
          description="Live CPU/RAM/Disk/Process telemetry, model latency, redacted execution traces, and controlled recovery"
          actions={
            <div className="flex gap-2">
              <button
                type="button"
                onClick={runSelfHeal}
                disabled={checking}
                className="px-3 py-1.5 rounded-lg bg-[#68c998]/15 border border-[#68c998]/40 text-[#68c998] text-xs flex items-center gap-1.5"
              >
                <HeartPulse size={13} /> Controlled Self-Heal
              </button>
              <button
                type="button"
                onClick={() => void loadAll()}
                className="px-3 py-1.5 rounded-lg bg-[#151821] border border-[#252936] text-xs flex items-center gap-1.5"
              >
                <RefreshCw size={13} /> Refresh
              </button>
            </div>
          }
        />

        {tab === 'system' && (
          <div className="space-y-5">
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
              <SurfaceCard>
                <div className="text-[#9ea5b3] flex items-center gap-1"><Server size={12} /> Primary Provider</div>
                <div className="text-base font-mono text-[#5ed0f5] mt-1">{providers?.primary_provider || '—'}</div>
              </SurfaceCard>
              <SurfaceCard>
                <div className="text-[#9ea5b3] flex items-center gap-1"><Cpu size={12} /> CPU / RAM</div>
                <div className="text-base font-mono mt-1">
                  {sysMetrics?.cpu_percent ?? 0}% · {sysMetrics?.memory?.percent ?? 0}%
                </div>
              </SurfaceCard>
              <SurfaceCard>
                <div className="text-[#9ea5b3] flex items-center gap-1"><Activity size={12} /> Process RSS</div>
                <div className="text-base font-mono mt-1">{sysMetrics?.process?.rss_mb ?? 0} MB</div>
              </SurfaceCard>
              <SurfaceCard>
                <div className="text-[#9ea5b3] flex items-center gap-1"><ShieldCheck size={12} /> Diagnostics</div>
                <div className="mt-1">
                  <StatusPill tone={diagnostics?.healthy ? 'success' : 'warning'}>
                    {diagnostics?.healthy ? 'Healthy' : 'Attention'}
                  </StatusPill>
                </div>
              </SurfaceCard>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              <SurfaceCard className="space-y-2">
                <div className="text-xs font-medium">Diagnostic Report</div>
                <pre className="p-3 rounded bg-[#090b0f] border border-[#252936] font-mono text-[11px] max-h-64 overflow-auto">
                  {JSON.stringify(diagnostics, null, 2)}
                </pre>
              </SurfaceCard>
              <SurfaceCard className="space-y-2">
                <div className="text-xs font-medium">Self-Evaluation Metrics (A56)</div>
                <pre className="p-3 rounded bg-[#090b0f] border border-[#252936] font-mono text-[11px] max-h-64 overflow-auto">
                  {JSON.stringify(selfEval, null, 2)}
                </pre>
              </SurfaceCard>
            </div>
          </div>
        )}

        {tab === 'logs' && (
          <SurfaceCard className="space-y-4">
            <div className="flex items-center gap-2">
              <ScrollText size={14} className="text-[#5ed0f5]" />
              <input
                value={logSearch}
                onChange={(e) => setLogSearch(e.target.value)}
                placeholder="Filter trace ID, tool, model, or audit action..."
                className="flex-1 px-3 py-1.5 rounded bg-[#090b0f] border border-[#252936] text-xs font-mono"
              />
            </div>
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div className="space-y-1.5 max-h-96 overflow-y-auto">
                <div className="text-[11px] font-mono text-[#666d7d]">TOOL EXECUTIONS</div>
                {(logs?.tool_calls || [])
                  .filter((t: any) => !logSearch || JSON.stringify(t).toLowerCase().includes(logSearch.toLowerCase()))
                  .map((t: any) => (
                    <div key={t.id} className="p-2.5 rounded bg-[#101218] border border-[#252936] text-[11px] font-mono">
                      <div className="flex justify-between text-[#5ed0f5]">
                        <span>{t.tool_id}</span>
                        <span>{t.duration_ms}ms · {t.status}</span>
                      </div>
                      <div className="text-[#666d7d] truncate">trace={t.trace_id}</div>
                    </div>
                  ))}
              </div>
              <div className="space-y-1.5 max-h-96 overflow-y-auto">
                <div className="text-[11px] font-mono text-[#666d7d]">MODEL CALLS</div>
                {(logs?.model_calls || [])
                  .filter((m: any) => !logSearch || JSON.stringify(m).toLowerCase().includes(logSearch.toLowerCase()))
                  .map((m: any) => (
                    <div key={m.id} className="p-2.5 rounded bg-[#101218] border border-[#252936] text-[11px] font-mono">
                      <div className="flex justify-between text-[#9b8afb]">
                        <span>{m.provider} · {m.model}</span>
                        <span>{m.total_tokens} tok · {m.latency_ms}ms</span>
                      </div>
                      <div className="text-[#666d7d] truncate">trace={m.trace_id}</div>
                    </div>
                  ))}
              </div>
            </div>
          </SurfaceCard>
        )}

        {tab === 'notifications' && (
          <SurfaceCard className="space-y-2">
            {notifications.length === 0 ? (
              <div className="text-xs text-[#666d7d]">No notifications queued.</div>
            ) : (
              notifications.map((n) => (
                <div key={n.id} className="p-3 rounded-lg bg-[#101218] border border-[#252936] text-xs flex items-start gap-2.5">
                  <Bell size={14} className="text-[#5ed0f5] mt-0.5 shrink-0" />
                  <div>
                    <div className="font-medium">{n.title}</div>
                    <div className="text-[#9ea5b3]">{n.content}</div>
                  </div>
                </div>
              ))
            )}
          </SurfaceCard>
        )}
      </div>
    </AppShell>
  );
}

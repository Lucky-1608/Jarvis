import { useEffect, useState } from 'react';
import { PageShell } from '../components/ui/PageShell';
import { PageHeader } from '../components/ui/PageHeader';
import { api } from '../lib/api';
import { Activity, Cpu, RefreshCw, Server, ShieldCheck } from 'lucide-react';

export function MonitorPage() {
  const [providers, setProviders] = useState<any>(null);
  const [healthDetails, setHealthDetails] = useState<any>(null);
  const [emergency, setEmergency] = useState<any>(null);
  const [checking, setChecking] = useState(false);

  const loadAll = async () => {
    const [pRes, hRes, eRes] = await Promise.all([
      api.get('/api/models/providers'),
      api.get('/api/health/details'),
      api.get('/api/trust/emergency/status'),
    ]);
    if (pRes.ok) setProviders(pRes.data);
    if (hRes.ok) setHealthDetails(hRes.data);
    if (eRes.ok) setEmergency(eRes.data);
  };

  useEffect(() => {
    loadAll().catch(() => {});
  }, []);

  const runHealthProbe = async () => {
    setChecking(true);
    await api.get('/api/models/health');
    await loadAll();
    setChecking(false);
  };

  return (
    <PageShell>
      <PageHeader
        title="System Monitor"
        description="Real-time model gateway telemetry, measured latency, circuit-breaker states, rate limits, and system diagnostics"
        actions={
          <button
            onClick={runHealthProbe}
            disabled={checking}
            className="px-3 py-1.5 rounded bg-[var(--accent-cyan)]/20 border border-[var(--accent-cyan)]/40 text-[var(--accent-cyan)] text-xs flex items-center gap-1.5"
          >
            <RefreshCw size={13} className={checking ? 'animate-spin' : ''} /> Probe Providers
          </button>
        }
      />

      <div className="p-6 max-w-7xl mx-auto w-full flex flex-col gap-6">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
          <div className="p-3 rounded bg-black/35 border border-white/10">
            <div className="text-zinc-500 flex items-center gap-1"><Server size={12} /> Primary Provider</div>
            <div className="text-base font-mono text-[var(--accent-cyan)] mt-1">
              {providers?.primary || '—'}
            </div>
          </div>
          <div className="p-3 rounded bg-black/35 border border-white/10">
            <div className="text-zinc-500 flex items-center gap-1"><Activity size={12} /> Configured RPM Cap</div>
            <div className="text-base font-mono text-white mt-1">{providers?.rpm_limit ?? 40} req/min</div>
          </div>
          <div className="p-3 rounded bg-black/35 border border-white/10">
            <div className="text-zinc-500 flex items-center gap-1"><Cpu size={12} /> Runtime Status</div>
            <div className="text-base font-mono text-green-400 mt-1">{healthDetails?.status || 'online'}</div>
          </div>
          <div className="p-3 rounded bg-black/35 border border-white/10">
            <div className="text-zinc-500 flex items-center gap-1"><ShieldCheck size={12} /> Autonomy State</div>
            <div className={`text-base font-mono mt-1 ${emergency?.autonomous_paused ? 'text-red-400' : 'text-green-400'}`}>
              {emergency?.autonomous_paused ? 'PAUSED' : 'ACTIVE'}
            </div>
          </div>
        </div>

        <div className="p-4 rounded-lg bg-black/35 border border-white/10">
          <h3 className="text-xs uppercase tracking-wider text-zinc-400 mb-3">
            Model Providers — Live Capabilities, Latency & Circuit Breakers (Zero Secrets Exposed)
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead>
                <tr className="border-b border-white/10 text-zinc-400">
                  <th className="py-2 pr-3">Provider</th>
                  <th className="py-2 pr-3">Circuit</th>
                  <th className="py-2 pr-3">Requests</th>
                  <th className="py-2 pr-3">Errors</th>
                  <th className="py-2 pr-3">Avg Latency</th>
                  <th className="py-2 pr-3">Capabilities</th>
                </tr>
              </thead>
              <tbody>
                {(providers?.providers || []).map((p: any) => (
                  <tr key={p.name} className="border-b border-white/5 text-zinc-200">
                    <td className="py-2 pr-3 text-[var(--accent-cyan)]">{p.name}</td>
                    <td className="py-2 pr-3">
                      <span className={p.circuit_state === 'closed' ? 'text-green-400' : 'text-red-400'}>
                        {p.circuit_state || 'closed'}
                      </span>
                    </td>
                    <td className="py-2 pr-3">{p.requests ?? 0}</td>
                    <td className="py-2 pr-3">{p.errors ?? 0}</td>
                    <td className="py-2 pr-3">{p.avg_latency_ms ? `${Math.round(p.avg_latency_ms)} ms` : '—'}</td>
                    <td className="py-2 pr-3 text-[11px] text-zinc-400">
                      {[
                        p.capabilities?.supports_tools && 'tools',
                        p.capabilities?.supports_vision && 'vision',
                        p.capabilities?.supports_embeddings && 'embed',
                        p.capabilities?.is_local && 'local',
                      ]
                        .filter(Boolean)
                        .join(', ') || 'chat'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {healthDetails && (
          <div className="p-4 rounded-lg bg-black/35 border border-white/10">
            <h3 className="text-xs uppercase tracking-wider text-zinc-400 mb-2">Backend Diagnostics</h3>
            <pre className="p-3 rounded bg-black/60 text-[11px] text-zinc-300 overflow-x-auto max-h-64">
              {JSON.stringify(healthDetails, null, 2)}
            </pre>
          </div>
        )}
      </div>
    </PageShell>
  );
}

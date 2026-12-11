import { useEffect, useState } from 'react';
import { PageShell } from '../components/ui/PageShell';
import { PageHeader } from '../components/ui/PageHeader';
import { api } from '../lib/api';
import { Bot, GitCompareArrows, Layers, Users } from 'lucide-react';

export function AgentsPage() {
  const [agents, setAgents] = useState<any[]>([]);
  const [definitions, setDefinitions] = useState<any[]>([]);
  const [roles, setRoles] = useState<any[]>([]);
  const [handoffs, setHandoffs] = useState<any[]>([]);
  const [tab, setTab] = useState<'roster' | 'roles' | 'collaborate'>(() =>
    window.location.hash.includes('tab=inspector') ? 'collaborate' : 'roster'
  );
  const [plans, setPlans] = useState<Array<{ id: string; goal: string }>>([]);
  const [planId, setPlanId] = useState('');

  const loadAll = async () => {
    const [aRes, dRes, rRes, hRes] = await Promise.all([
      api.get('/api/agents'),
      api.get('/api/agents/definitions'),
      api.get('/api/agents/roles'),
      api.get('/api/plans?limit=20'),
    ]);
    if (aRes.ok) setAgents(aRes.data.agents || []);
    if (dRes.ok) setDefinitions(dRes.data.definitions || []);
    if (rRes.ok) setRoles(rRes.data.roles || []);
    if (hRes.ok) setPlans(hRes.data.plans || []);
  };

  useEffect(() => {
    loadAll().catch(() => {});
  }, []);

  useEffect(() => {
    if (!planId) {
      setHandoffs([]);
      return;
    }
    let current = true;
    void api.get(`/api/agents/handoffs?plan_id=${encodeURIComponent(planId)}`).then(result => {
      if (current) setHandoffs(result.ok ? result.data.handoffs : []);
    });
    return () => { current = false; };
  }, [planId]);

  return (
    <PageShell>
      <PageHeader
        title="Agent Studio"
        description="Typed specialist definitions, 56-role capability catalog + Desktop Agent, persisted handoffs, and bounded collaboration"
        actions={
          <div className="flex gap-1 bg-white/5 p-1 rounded-lg text-xs">
            <button onClick={() => setTab('roster')} className={`px-3 py-1.5 rounded flex items-center gap-1.5 ${tab === 'roster' ? 'bg-[var(--accent-cyan)]/20 text-[var(--accent-cyan)]' : 'text-zinc-400'}`}>
              <Users size={13} /> Agents ({definitions.length || agents.length})
            </button>
            <button onClick={() => setTab('roles')} className={`px-3 py-1.5 rounded flex items-center gap-1.5 ${tab === 'roles' ? 'bg-[var(--accent-cyan)]/20 text-[var(--accent-cyan)]' : 'text-zinc-400'}`}>
              <Layers size={13} /> 56+ Roles ({roles.length})
            </button>
            <button onClick={() => setTab('collaborate')} className={`px-3 py-1.5 rounded flex items-center gap-1.5 ${tab === 'collaborate' ? 'bg-[var(--accent-cyan)]/20 text-[var(--accent-cyan)]' : 'text-zinc-400'}`}>
              <GitCompareArrows size={13} /> Execution Inspector ({handoffs.length})
            </button>
          </div>
        }
      />

      <div className="p-6 max-w-7xl mx-auto w-full flex flex-col gap-6">
        {tab === 'roster' && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {(definitions.length > 0 ? definitions : agents).map((a: any) => (
              <div key={a.agent_id || a.id} className="p-4 rounded-lg bg-black/35 border border-white/10 flex flex-col gap-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-white flex items-center gap-1.5">
                    <Bot size={14} className="text-[var(--accent-cyan)]" /> {a.name}
                  </span>
                  <span className="text-[10px] font-mono text-zinc-400">{a.agent_id || a.id}</span>
                </div>
                <p className="text-zinc-400 line-clamp-2">{a.description || a.responsibility || a.persona}</p>
                <div className="text-[10px] text-zinc-500 flex flex-wrap gap-1.5 mt-auto pt-2 border-t border-white/5">
                  <span>Model: {a.model_tier || 'reasoning'}</span>
                  <span>• Max iters: {a.max_iterations || 4}</span>
                  <span>• Timeout: {a.timeout_s || 60}s</span>
                </div>
              </div>
            ))}
          </div>
        )}

        {tab === 'roles' && (
          <div className="p-4 rounded-lg bg-black/35 border border-white/10 overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead>
                <tr className="border-b border-white/10 text-zinc-400">
                  <th className="py-2 pr-3">#</th>
                  <th className="py-2 pr-3">Logical Role</th>
                  <th className="py-2 pr-3">Domain</th>
                  <th className="py-2 pr-3">Execution Mode</th>
                  <th className="py-2 pr-3">Mapped Implementation</th>
                </tr>
              </thead>
              <tbody>
                {roles.map((r: any, idx: number) => (
                  <tr key={r.id || idx} className="border-b border-white/5 text-zinc-200">
                    <td className="py-1.5 pr-3 text-zinc-500">{idx + 1}</td>
                    <td className="py-1.5 pr-3 text-white">{r.role}</td>
                    <td className="py-1.5 pr-3 text-zinc-400">{r.category}</td>
                    <td className="py-1.5 pr-3">
                      <span className={r.kind === 'deterministic' ? 'text-emerald-400' : 'text-[var(--accent-cyan)]'}>
                        {r.kind}
                      </span>
                    </td>
                    <td className="py-1.5 pr-3 text-zinc-300">{r.mapped_to}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === 'collaborate' && (
          <div className="flex flex-col gap-3">
            <label className="flex max-w-xl flex-col gap-2 text-sm">
              Workflow
              <select value={planId} onChange={e => setPlanId(e.target.value)}
                className="rounded border border-white/15 bg-black/50 p-2">
                <option value="">Choose a saved workflow</option>
                {plans.map(plan => <option key={plan.id} value={plan.id}>{plan.goal.slice(0, 120)}</option>)}
              </select>
            </label>
            {planId && handoffs.length === 0 && <p className="text-sm text-zinc-400">No specialist handoffs were saved for this workflow.</p>}
            {handoffs.map(handoff => (
              <details key={handoff.id} className="rounded border border-white/10 bg-black/35 p-3 text-sm">
                <summary className="cursor-pointer text-cyan-200">
                  {handoff.from_agent} to {handoff.to_agent} ({handoff.status})
                </summary>
                <p className="mt-2 text-zinc-300">{handoff.task_summary}</p>
                {handoff.artifact?.protocol && (
                  <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap text-xs text-zinc-300">
                    {JSON.stringify(handoff.artifact, null, 2)}
                  </pre>
                )}
              </details>
            ))}
          </div>
        )}
      </div>
    </PageShell>
  );
}

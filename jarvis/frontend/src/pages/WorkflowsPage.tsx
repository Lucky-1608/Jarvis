import { useEffect, useState } from 'react';
import { PageShell } from '../components/ui/PageShell';
import { PageHeader } from '../components/ui/PageHeader';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';
import { Briefcase, Network, Play, Plus, StopCircle } from 'lucide-react';

export function WorkflowsPage() {
  const [activeTab, setActiveTab] = useState<'plans' | 'business'>('plans');
  const [plans, setPlans] = useState<any[]>([]);
  const [templates, setTemplates] = useState<any[]>([]);
  const [bizWorkflows, setBizWorkflows] = useState<any[]>([]);
  const [bizDash, setBizDash] = useState<any>(null);
  const [payloadJson, setPayloadJson] = useState(
    JSON.stringify({ invoice_text: 'Vendor: Acme Cloud\nInvoice #INV-1042\nTotal: $1500.00' }, null, 2),
  );
  const [lastRun, setLastRun] = useState<any>(null);

  const loadAll = async () => {
    const [pRes, tRes, wRes, dRes] = await Promise.all([
      api.get('/api/plans'),
      api.get('/api/automation/templates'),
      api.get('/api/automation/workflows'),
      api.get('/api/automation/dashboard'),
    ]);
    if (pRes.ok) setPlans(pRes.data.plans || []);
    if (tRes.ok) setTemplates(tRes.data.templates || []);
    if (wRes.ok) setBizWorkflows(wRes.data.workflows || []);
    if (dRes.ok) setBizDash(dRes.data);
  };

  useEffect(() => {
    loadAll().catch(() => {});
  }, []);

  const cancelPlan = async (planId: string) => {
    const res = await api.post(`/api/plans/${planId}/cancel`);
    if (res.ok) {
      toast({ title: 'Plan Cancelled', description: `Plan ${planId} cancelled.` });
      loadAll().catch(() => {});
    }
  };

  const createFromTemplate = async (templateKey: string) => {
    const res = await api.post('/api/automation/workflows', { template_key: templateKey });
    if (res.ok) {
      toast({ title: 'Workflow Created', description: `${res.data.name} ready.` });
      loadAll().catch(() => {});
    } else {
      toast({ title: 'RBAC / Error', description: res.detail, variant: 'destructive' });
    }
  };

  const runBizWorkflow = async (wfId: string) => {
    try {
      const payload = JSON.parse(payloadJson);
      const res = await api.post(`/api/automation/workflows/${wfId}/run`, {
        payload,
        trigger_source: 'manual',
      });
      if (res.ok) {
        setLastRun(res.data);
        loadAll().catch(() => {});
      } else {
        toast({ title: 'Execution Failed', description: res.detail, variant: 'destructive' });
      }
    } catch {
      toast({ title: 'Invalid JSON', description: 'Check your workflow payload JSON.', variant: 'destructive' });
    }
  };

  return (
    <PageShell>
      <PageHeader
        title="Automation Studio"
        description="Persistent DAG execution plans with cancellation & recovery, plus RBAC business workflow automation"
        actions={
          <div className="flex gap-1 bg-white/5 p-1 rounded-lg text-xs">
            <button onClick={() => setActiveTab('plans')} className={`px-3 py-1.5 rounded flex items-center gap-1.5 ${activeTab === 'plans' ? 'bg-[var(--accent-cyan)]/20 text-[var(--accent-cyan)]' : 'text-zinc-400'}`}>
              <Network size={13} /> DAG Execution Plans ({plans.length})
            </button>
            <button onClick={() => setActiveTab('business')} className={`px-3 py-1.5 rounded flex items-center gap-1.5 ${activeTab === 'business' ? 'bg-[var(--accent-cyan)]/20 text-[var(--accent-cyan)]' : 'text-zinc-400'}`}>
              <Briefcase size={13} /> Business Automation ({bizWorkflows.length})
            </button>
          </div>
        }
      />

      {activeTab === 'plans' ? (
        <div className="p-6 max-w-7xl mx-auto w-full flex flex-col gap-3">
          {plans.length === 0 ? (
            <div className="p-8 rounded-lg bg-black/30 border border-white/10 text-center text-xs text-zinc-500">
              No persisted DAG plans yet. Submit a goal in Command Center or Multimodal Center.
            </div>
          ) : (
            plans.map((p) => (
              <div key={p.plan_id} className="p-4 rounded-lg bg-black/35 border border-white/10 text-xs flex flex-col gap-2">
                <div className="flex items-center justify-between gap-2">
                  <div>
                    <span className="font-mono text-zinc-500 mr-2">{p.plan_id}</span>
                    <span className="text-sm font-semibold text-white">{p.goal}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 rounded bg-white/10 font-mono text-[var(--accent-cyan)]">{p.status}</span>
                    {(p.status === 'running' || p.status === 'pending' || p.status === 'awaiting_approval') && (
                      <button onClick={() => cancelPlan(p.plan_id)} className="px-2 py-1 rounded bg-red-500/20 text-red-300 flex items-center gap-1">
                        <StopCircle size={12} /> Cancel
                      </button>
                    )}
                  </div>
                </div>
                {p.summary && <div className="text-zinc-400">{p.summary}</div>}
              </div>
            ))
          )}
        </div>
      ) : (
        <div className="p-6 max-w-7xl mx-auto w-full flex flex-col gap-6">
          {bizDash && (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
              <div className="p-3 rounded bg-black/35 border border-white/10">
                <div className="text-zinc-500">Processed</div>
                <div className="text-xl font-mono text-green-400">{bizDash.counts?.processed ?? 0}</div>
              </div>
              <div className="p-3 rounded bg-black/35 border border-white/10">
                <div className="text-zinc-500">Pending / Approval</div>
                <div className="text-xl font-mono text-amber-400">{bizDash.counts?.pending ?? 0}</div>
              </div>
              <div className="p-3 rounded bg-black/35 border border-white/10">
                <div className="text-zinc-500">Escalated</div>
                <div className="text-xl font-mono text-purple-300">{bizDash.counts?.escalated ?? 0}</div>
              </div>
              <div className="p-3 rounded bg-black/35 border border-white/10">
                <div className="text-zinc-500">Failed</div>
                <div className="text-xl font-mono text-red-400">{bizDash.counts?.failed ?? 0}</div>
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="p-4 rounded-lg bg-black/35 border border-white/10 flex flex-col gap-3 text-xs">
              <h3 className="uppercase tracking-wider text-zinc-400">Workflow Templates</h3>
              {templates.map((t) => (
                <div key={t.template_key} className="p-3 rounded bg-black/45 border border-white/5 flex items-center justify-between gap-2">
                  <div>
                    <div className="text-white font-medium">{t.name}</div>
                    <div className="text-zinc-400">{t.description}</div>
                  </div>
                  <button
                    onClick={() => createFromTemplate(t.template_key)}
                    className="px-2.5 py-1.5 rounded bg-[var(--accent-cyan)]/20 text-[var(--accent-cyan)] shrink-0 flex items-center gap-1"
                  >
                    <Plus size={12} /> Deploy
                  </button>
                </div>
              ))}
            </div>

            <div className="p-4 rounded-lg bg-black/35 border border-white/10 flex flex-col gap-3 text-xs">
              <h3 className="uppercase tracking-wider text-zinc-400">Run Active Business Workflow</h3>
              <textarea
                value={payloadJson}
                onChange={(e) => setPayloadJson(e.target.value)}
                rows={4}
                className="px-3 py-2 rounded bg-black/50 border border-white/15 text-white font-mono"
              />
              {bizWorkflows.map((w) => (
                <div key={w.id} className="p-2.5 rounded bg-black/45 border border-white/5 flex items-center justify-between">
                  <div>
                    <div className="text-white font-medium">{w.name}</div>
                    <div className="text-[10px] text-zinc-500 font-mono">{w.id} • v{w.version} • {w.trigger_type}</div>
                  </div>
                  <button
                    onClick={() => runBizWorkflow(w.id)}
                    className="px-3 py-1 rounded bg-emerald-500/20 text-emerald-300 flex items-center gap-1"
                  >
                    <Play size={12} /> Run
                  </button>
                </div>
              ))}
              {lastRun && (
                <pre className="p-2.5 rounded bg-black/60 text-[11px] text-zinc-200 overflow-auto max-h-52">
                  {JSON.stringify(lastRun, null, 2)}
                </pre>
              )}
            </div>
          </div>
        </div>
      )}
    </PageShell>
  );
}

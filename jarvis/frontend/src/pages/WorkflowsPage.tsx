import { useEffect, useMemo, useState } from 'react';
import {
  Background,
  Controls,
  Edge,
  Node,
  ReactFlow,
} from '@xyflow/react';
import { Briefcase, Eye, Network, Pause, Play, Plus, RotateCcw, StopCircle, Trash2 } from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { PageHeader } from '../components/ui/PageHeader';
import { StatusPill, SurfaceCard, TabBar } from '../components/ui/WorkspacePrimitives';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';

export function WorkflowsPage() {
  const [activeTab, setActiveTab] = useState<'plans' | 'builder' | 'business' | 'watchers'>(() =>
    window.location.hash.includes('tab=builder') ? 'builder' : 'plans'
  );
  const [plans, setPlans] = useState<any[]>([]);
  const [selectedPlanId, setSelectedPlanId] = useState<string>('');
  const [templates, setTemplates] = useState<any[]>([]);
  const [bizWorkflows, setBizWorkflows] = useState<any[]>([]);
  const [bizDash, setBizDash] = useState<any>(null);
  const [watchers, setWatchers] = useState<any[]>([]);
  const [watcherKind, setWatcherKind] = useState<'file' | 'repo' | 'website' | 'api' | 'cert'>('repo');
  const [watcherTarget, setWatcherTarget] = useState('.');
  const [payloadJson, setPayloadJson] = useState(
    JSON.stringify({ invoice_text: 'Vendor: Acme Cloud\nInvoice #INV-1042\nTotal: $1500.00' }, null, 2)
  );
  const [lastRun, setLastRun] = useState<any>(null);

  const loadAll = async () => {
    const [pRes, tRes, wRes, dRes, wtRes] = await Promise.all([
      api.get('/api/plans'),
      api.get('/api/automation/templates'),
      api.get('/api/automation/workflows'),
      api.get('/api/automation/dashboard'),
      api.get('/api/automation/watchers'),
    ]);
    if (pRes.ok) {
      const list = pRes.data.plans || [];
      setPlans(list);
      if (!selectedPlanId && list.length > 0) setSelectedPlanId(list[0].id);
    }
    if (tRes.ok) setTemplates(tRes.data.templates || []);
    if (wRes.ok) setBizWorkflows(wRes.data.workflows || []);
    if (dRes.ok) setBizDash(dRes.data);
    if (wtRes.ok) setWatchers(wtRes.data.watchers || []);
  };

  useEffect(() => {
    loadAll().catch(() => {});
  }, []);

  const selectedPlan = useMemo(
    () => plans.find((p) => p.id === selectedPlanId) || plans[0] || null,
    [plans, selectedPlanId]
  );

  const { flowNodes, flowEdges } = useMemo(() => {
    const steps: any[] = selectedPlan?.steps || [];
    const nodes: Node[] = steps.map((s, idx) => ({
      id: String(s.id),
      position: { x: 40 + (idx % 3) * 260, y: 40 + Math.floor(idx / 3) * 140 },
      data: {
        label: `${s.id}. ${s.description?.slice(0, 42) || 'Step'} [${s.status}]`,
      },
      style: {
        background: '#151821',
        color: '#f0f2f7',
        border: `1px solid ${
          s.status === 'completed'
            ? '#68c998'
            : s.status === 'failed'
              ? '#e47b83'
              : s.status === 'awaiting_approval'
                ? '#e2b568'
                : '#343949'
        }`,
        borderRadius: 10,
        fontSize: 11,
        width: 220,
      },
    }));
    const edges: Edge[] = [];
    for (const s of steps) {
      for (const dep of s.depends_on || []) {
        edges.push({
          id: `e-${dep}-${s.id}`,
          source: String(dep),
          target: String(s.id),
          animated: s.status === 'running',
          style: { stroke: '#5ed0f5' },
        });
      }
    }
    return { flowNodes: nodes, flowEdges: edges };
  }, [selectedPlan]);

  const planAction = async (planId: string, action: 'execute' | 'pause' | 'resume' | 'cancel' | 'rerun') => {
    const res = await api.post(`/api/plans/${planId}/${action}`);
    if (res.ok) {
      toast({ title: `Plan ${action}`, description: `Plan ${planId} updated.` });
      await loadAll();
    } else {
      toast({ title: 'Action Failed', description: res.detail, variant: 'destructive' });
    }
  };

  const createFromTemplate = async (templateKey: string) => {
    const res = await api.post('/api/automation/workflows', { template_key: templateKey });
    if (res.ok) {
      toast({ title: 'Workflow Created', description: `${res.data.name} ready.` });
      await loadAll();
    } else {
      toast({ title: 'Error', description: res.detail, variant: 'destructive' });
    }
  };

  const rollbackWorkflow = async (wfId: string) => {
    const res = await api.post(`/api/automation/workflows/${wfId}/rollback`, {});
    if (res.ok) {
      toast({ title: 'Rolled Back', description: `Workflow reverted to v${res.data.version}.` });
      await loadAll();
    } else {
      toast({ title: 'Rollback Info', description: res.detail, variant: 'destructive' });
    }
  };

  const createWatcher = async () => {
    const res = await api.post('/api/automation/watchers', { kind: watcherKind, target: watcherTarget });
    if (res.ok) {
      toast({ title: 'Watcher Registered', description: `${watcherKind}: ${watcherTarget}` });
      await loadAll();
    } else {
      toast({ title: 'Invalid Watcher', description: res.detail, variant: 'destructive' });
    }
  };

  const checkWatcher = async (id: string) => {
    const res = await api.post(`/api/automation/watchers/${id}/check`, {});
    if (res.ok) {
      toast({ title: 'Watcher Checked', description: `Status: ${res.data.last_status}` });
      await loadAll();
    }
  };

  return (
    <AppShell title="Automation Studio" subtitle="DAG Plans, React Flow Visual Builder, Business Workflows & Watchers">
      <div className="max-w-7xl mx-auto space-y-5">
        <PageHeader
          title="Automation & Workflow Orchestration"
          description="Checkpointed DAG plans, visual workflow topology, business automation versioning, and live watchers"
          actions={
            <TabBar
              tabs={[
                { id: 'plans', label: 'DAG Plans', count: plans.length },
                { id: 'builder', label: 'Visual Builder' },
                { id: 'business', label: 'Business Flows', count: bizWorkflows.length },
                { id: 'watchers', label: 'Watchers', count: watchers.length },
              ]}
              active={activeTab}
              onChange={(id) => setActiveTab(id as typeof activeTab)}
            />
          }
        />

        {activeTab === 'plans' && (
          <div className="space-y-3">
            {plans.length === 0 ? (
              <SurfaceCard className="text-xs text-[#666d7d]">No persisted execution plans yet.</SurfaceCard>
            ) : (
              plans.map((p) => (
                <SurfaceCard key={p.id} className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs text-[#5ed0f5]">{p.id}</span>
                        <StatusPill
                          tone={
                            p.status === 'completed'
                              ? 'success'
                              : p.status === 'failed'
                                ? 'danger'
                                : p.status === 'awaiting_approval' || p.status === 'paused'
                                  ? 'warning'
                                  : 'info'
                          }
                        >
                          {p.status}
                        </StatusPill>
                        <span className="font-mono text-[10px] text-[#666d7d]">v{p.version ?? 1}</span>
                      </div>
                      <div className="text-sm font-medium mt-1">{p.goal}</div>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {p.status === 'running' && (
                        <button
                          type="button"
                          onClick={() => void planAction(p.id, 'pause')}
                          className="px-2.5 py-1 rounded bg-[#1c202b] border border-[#343949] text-xs flex items-center gap-1"
                        >
                          <Pause size={12} /> Pause
                        </button>
                      )}
                      {p.status === 'paused' && (
                        <button
                          type="button"
                          onClick={() => void planAction(p.id, 'resume')}
                          className="px-2.5 py-1 rounded bg-[#68c998]/15 border border-[#68c998] text-[#68c998] text-xs flex items-center gap-1"
                        >
                          <Play size={12} /> Resume
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => void planAction(p.id, 'rerun')}
                        className="px-2.5 py-1 rounded bg-[#1c202b] border border-[#252936] text-xs flex items-center gap-1"
                      >
                        <RotateCcw size={12} /> Rerun
                      </button>
                      {['pending', 'running', 'paused', 'awaiting_approval'].includes(p.status) && (
                        <button
                          type="button"
                          onClick={() => void planAction(p.id, 'cancel')}
                          className="px-2.5 py-1 rounded bg-[#e47b83]/15 border border-[#e47b83]/40 text-[#e47b83] text-xs flex items-center gap-1"
                        >
                          <StopCircle size={12} /> Cancel
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => {
                          setSelectedPlanId(p.id);
                          setActiveTab('builder');
                        }}
                        className="px-2.5 py-1 rounded bg-[#5ed0f5]/15 border border-[#5ed0f5]/40 text-[#5ed0f5] text-xs flex items-center gap-1"
                      >
                        <Network size={12} /> Graph
                      </button>
                    </div>
                  </div>
                </SurfaceCard>
              ))
            )}
          </div>
        )}

        {activeTab === 'builder' && (
          <SurfaceCard className="space-y-3">
            <div className="flex items-center justify-between">
              <div className="text-xs font-medium">Interactive DAG Topology (React Flow)</div>
              <select
                value={selectedPlan?.id || ''}
                onChange={(e) => setSelectedPlanId(e.target.value)}
                className="px-2.5 py-1 rounded bg-[#090b0f] border border-[#252936] text-xs font-mono"
              >
                {plans.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.id} — {p.goal?.slice(0, 40)}
                  </option>
                ))}
              </select>
            </div>
            <div className="h-[460px] rounded-xl border border-[#252936] bg-[#090b0f] overflow-hidden">
              <ReactFlow nodes={flowNodes} edges={flowEdges} fitView>
                <Background color="#252936" gap={20} />
                <Controls />
              </ReactFlow>
            </div>
          </SurfaceCard>
        )}

        {activeTab === 'business' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <SurfaceCard className="lg:col-span-5 space-y-3">
              <div className="text-xs font-medium">Workflow Templates</div>
              {templates.map((t) => (
                <div key={t.template_key} className="p-3 rounded-lg bg-[#101218] border border-[#252936] space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium">{t.name}</span>
                    <button
                      type="button"
                      onClick={() => void createFromTemplate(t.template_key)}
                      className="px-2 py-1 rounded bg-[#5ed0f5]/15 text-[#5ed0f5] text-[11px] flex items-center gap-1"
                    >
                      <Plus size={11} /> Create
                    </button>
                  </div>
                  <p className="text-[11px] text-[#666d7d]">{t.description}</p>
                </div>
              ))}
            </SurfaceCard>

            <SurfaceCard className="lg:col-span-7 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium">Active Business Workflows</span>
                {bizDash && (
                  <span className="font-mono text-[11px] text-[#9ea5b3]">
                    Runs: {bizDash.total_runs ?? 0} · Pending Approvals: {bizDash.awaiting_approval ?? 0}
                  </span>
                )}
              </div>
              <textarea
                rows={3}
                value={payloadJson}
                onChange={(e) => setPayloadJson(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-[#090b0f] border border-[#252936] font-mono text-xs"
              />
              <div className="space-y-2">
                {bizWorkflows.map((wf) => (
                  <div key={wf.id} className="p-3 rounded-lg bg-[#101218] border border-[#252936] flex items-center justify-between gap-2">
                    <div>
                      <div className="text-xs font-medium">
                        {wf.name} <span className="font-mono text-[10px] text-[#666d7d]">v{wf.version}</span>
                      </div>
                      <div className="text-[11px] text-[#666d7d]">{wf.trigger_type}</div>
                    </div>
                    <div className="flex gap-1.5">
                      <button
                        type="button"
                        onClick={() => void rollbackWorkflow(wf.id)}
                        className="px-2.5 py-1 rounded bg-[#1c202b] border border-[#252936] text-xs"
                      >
                        Rollback
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          void api
                            .post(`/api/automation/workflows/${wf.id}/run`, {
                              payload: JSON.parse(payloadJson),
                              trigger_source: 'manual',
                            })
                            .then((r) => {
                              if (r.ok) setLastRun(r.data);
                            })
                        }
                        className="px-2.5 py-1 rounded bg-[#68c998] text-[#090b0f] text-xs font-medium flex items-center gap-1"
                      >
                        <Briefcase size={11} /> Run
                      </button>
                    </div>
                  </div>
                ))}
              </div>
              {lastRun && (
                <pre className="p-3 rounded bg-[#090b0f] border border-[#252936] font-mono text-[11px] overflow-x-auto">
                  {JSON.stringify(lastRun, null, 2)}
                </pre>
              )}
            </SurfaceCard>
          </div>
        )}

        {activeTab === 'watchers' && (
          <SurfaceCard className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <select
                value={watcherKind}
                onChange={(e) => setWatcherKind(e.target.value as typeof watcherKind)}
                className="px-2.5 py-1.5 rounded bg-[#090b0f] border border-[#252936] text-xs"
              >
                <option value="repo">Git Repo Watcher</option>
                <option value="file">File Watcher</option>
                <option value="website">Website Monitor</option>
                <option value="api">API Monitor</option>
                <option value="cert">TLS Certificate Expiry</option>
              </select>
              <input
                value={watcherTarget}
                onChange={(e) => setWatcherTarget(e.target.value)}
                placeholder="Path or HTTPS URL"
                className="flex-1 px-3 py-1.5 rounded bg-[#090b0f] border border-[#252936] text-xs font-mono"
              />
              <button
                type="button"
                onClick={() => void createWatcher()}
                className="px-3.5 py-1.5 rounded bg-[#5ed0f5] text-[#090b0f] text-xs font-medium"
              >
                Add Watcher
              </button>
            </div>
            <div className="space-y-2">
              {watchers.map((w) => (
                <div key={w.id} className="p-3 rounded-lg bg-[#101218] border border-[#252936] flex items-center justify-between text-xs">
                  <div>
                    <div className="font-medium">
                      [{w.kind}] {w.target}
                    </div>
                    <div className="font-mono text-[10px] text-[#666d7d]">
                      Status: {w.last_status} · Last checked: {w.last_checked_at || 'never'}
                    </div>
                  </div>
                  <div className="flex gap-1.5">
                    <button
                      type="button"
                      onClick={() => void checkWatcher(w.id)}
                      className="px-2.5 py-1 rounded bg-[#1c202b] border border-[#343949] text-xs flex items-center gap-1"
                    >
                      <Eye size={12} /> Probe
                    </button>
                    <button
                      type="button"
                      onClick={() => void api.delete(`/api/automation/watchers/${w.id}`).then(loadAll)}
                      className="px-2 py-1 rounded bg-[#1c202b] border border-[#252936] text-[#e47b83]"
                    >
                      <Trash2 size={12} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </SurfaceCard>
        )}
      </div>
    </AppShell>
  );
}

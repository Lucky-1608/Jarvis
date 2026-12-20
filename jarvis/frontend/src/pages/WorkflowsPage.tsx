import { useCallback, useEffect, useMemo, useState } from 'react';
import { Background, Controls, Edge, Node, ReactFlow } from '@xyflow/react';
import {
  Briefcase,
  Eye,
  Network,
  Pause,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  StopCircle,
  Trash2,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import {
  ActionButton,
  EmptyState,
  ErrorBanner,
  LoadingState,
  StatusPill,
  SurfaceCard,
  SurfacePanel,
  TabBar,
} from '../components/ui/WorkspacePrimitives';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';

export function WorkflowsPage() {
  const [activeTab, setActiveTab] = useState<'plans' | 'builder' | 'business' | 'watchers'>(() =>
    window.location.hash.includes('tab=builder') ? 'builder' : 'plans'
  );
  const [plans, setPlans] = useState<any[]>([]);
  const [selectedPlanId, setSelectedPlanId] = useState<string>('');
  const [newGoal, setNewGoal] = useState('');
  const [creatingPlan, setCreatingPlan] = useState(false);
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
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    const [pRes, tRes, wRes, dRes, wtRes] = await Promise.all([
      api.get('/api/plans'),
      api.get('/api/automation/templates'),
      api.get('/api/automation/workflows'),
      api.get('/api/automation/dashboard'),
      api.get('/api/automation/watchers'),
    ]);
    if (!pRes.ok && !tRes.ok) setError(pRes.detail || 'Could not load automation studio data.');
    if (pRes.ok) {
      const list = pRes.data.plans || [];
      setPlans(list);
      if (!selectedPlanId && list.length > 0) setSelectedPlanId(list[0].id);
    }
    if (tRes.ok) setTemplates(tRes.data.templates || []);
    if (wRes.ok) setBizWorkflows(wRes.data.workflows || []);
    if (dRes.ok) setBizDash(dRes.data);
    if (wtRes.ok) setWatchers(wtRes.data.watchers || []);
    setLoading(false);
  }, [selectedPlanId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    const onHash = () => {
      if (window.location.hash.includes('tab=builder')) setActiveTab('builder');
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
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
        label: `${s.id}. ${s.description?.slice(0, 48) || 'Step'} [${s.status}]`,
      },
      style: {
        background: '#12161f',
        color: '#edf2f8',
        border: `1px solid ${
          s.status === 'completed'
            ? '#4cc38a'
            : s.status === 'failed'
              ? '#e56b7a'
              : s.status === 'awaiting_approval'
                ? '#e5b567'
                : '#31394b'
        }`,
        borderRadius: 10,
        fontSize: 11,
        width: 225,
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
          style: { stroke: '#38d2f4' },
        });
      }
    }
    return { flowNodes: nodes, flowEdges: edges };
  }, [selectedPlan]);

  const handleCreatePlan = async () => {
    if (newGoal.trim().length < 3) return;
    setCreatingPlan(true);
    const res = await api.post('/api/plans', { goal: newGoal.trim(), auto_execute: false });
    setCreatingPlan(false);
    if (res.ok) {
      setNewGoal('');
      setSelectedPlanId(res.data.id);
      toast({ title: 'DAG plan generated', description: `Plan ${res.data.id} ready for review.` });
      await loadAll();
    } else {
      toast({ title: 'Plan creation failed', description: res.detail, variant: 'destructive' });
    }
  };

  const planAction = async (planId: string, action: 'execute' | 'pause' | 'resume' | 'cancel' | 'rerun') => {
    const res = await api.post(`/api/plans/${planId}/${action}`);
    if (res.ok) {
      toast({ title: `Plan ${action}`, description: `Plan ${planId} updated.` });
      await loadAll();
    } else {
      toast({ title: 'Action failed', description: res.detail, variant: 'destructive' });
    }
  };

  const createFromTemplate = async (templateKey: string) => {
    const res = await api.post('/api/automation/workflows', { template_key: templateKey });
    if (res.ok) {
      toast({ title: 'Workflow created', description: `${res.data.name} ready.` });
      await loadAll();
    } else {
      toast({ title: 'Error', description: res.detail, variant: 'destructive' });
    }
  };

  const runBusinessWorkflow = async (wfId: string) => {
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(payloadJson);
    } catch {
      toast({ title: 'Invalid JSON payload', description: 'Fix JSON syntax before running workflow.', variant: 'destructive' });
      return;
    }
    const res = await api.post(`/api/automation/workflows/${wfId}/run`, {
      payload: parsed,
      trigger_source: 'manual',
    });
    if (res.ok) {
      setLastRun(res.data);
      toast({ title: 'Workflow executed', description: `Run status: ${res.data.status || 'ok'}` });
      await loadAll();
    } else {
      toast({ title: 'Run failed', description: res.detail, variant: 'destructive' });
    }
  };

  const rollbackWorkflow = async (wfId: string) => {
    const res = await api.post(`/api/automation/workflows/${wfId}/rollback`, {});
    if (res.ok) {
      toast({ title: 'Rolled back', description: `Workflow reverted to v${res.data.version}.` });
      await loadAll();
    } else {
      toast({ title: 'Rollback info', description: res.detail, variant: 'destructive' });
    }
  };

  const createWatcher = async () => {
    const res = await api.post('/api/automation/watchers', { kind: watcherKind, target: watcherTarget });
    if (res.ok) {
      toast({ title: 'Watcher registered', description: `${watcherKind}: ${watcherTarget}` });
      await loadAll();
    } else {
      toast({ title: 'Invalid watcher', description: res.detail, variant: 'destructive' });
    }
  };

  const checkWatcher = async (id: string) => {
    const res = await api.post(`/api/automation/watchers/${id}/check`, {});
    if (res.ok) {
      toast({ title: 'Watcher probed', description: `Status: ${res.data.last_status}` });
      await loadAll();
    }
  };

  return (
    <AppShell
      title="Automation Studio"
      subtitle="Checkpointed DAG plans, visual workflow builder, business flows & watchers"
      actions={
        <ActionButton size="xs" variant="ghost" onClick={() => void loadAll()} title="Refresh">
          <RefreshCw size={13} />
        </ActionButton>
      }
      subbar={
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
    >
      <div className="max-w-7xl mx-auto space-y-5">
        {error && <ErrorBanner message={error} onRetry={() => void loadAll()} />}

        {loading ? (
          <LoadingState rows={3} label="Loading automation studio" />
        ) : activeTab === 'plans' ? (
          <div className="space-y-4">
            <SurfaceCard className="flex flex-wrap gap-2">
              <input
                value={newGoal}
                onChange={(e) => setNewGoal(e.target.value)}
                placeholder="Describe a multi-step goal to synthesize into a DAG plan..."
                aria-label="New DAG plan goal"
                className="w-full sm:w-auto sm:flex-1 sm:min-w-[220px] px-3 py-2 sm:py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs text-[var(--j-ice)]"
              />
              <ActionButton variant="primary" onClick={() => void handleCreatePlan()} disabled={creatingPlan || newGoal.trim().length < 3}>
                <Plus size={13} /> {creatingPlan ? 'Synthesizing...' : 'Create Plan'}
              </ActionButton>
            </SurfaceCard>

            {plans.length === 0 ? (
              <EmptyState title="No persisted DAG plans" description="Synthesize a plan above or issue a complex goal in AI Chat." />
            ) : (
              <div className="space-y-3">
                {plans.map((p) => (
                  <SurfaceCard key={p.id} className="space-y-2.5">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs text-[var(--j-cyan)]">{p.id}</span>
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
                            dot
                          >
                            {p.status}
                          </StatusPill>
                          <span className="font-mono text-[10px] text-[var(--j-muted)]">
                            v{p.version ?? 1} · {(p.steps || []).length} steps
                          </span>
                        </div>
                        <div className="text-sm font-medium text-[var(--j-ice)] mt-1">{p.goal}</div>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {p.status === 'pending' && (
                          <ActionButton size="xs" variant="success" onClick={() => void planAction(p.id, 'execute')}>
                            <Play size={12} /> Execute
                          </ActionButton>
                        )}
                        {p.status === 'running' && (
                          <ActionButton size="xs" variant="secondary" onClick={() => void planAction(p.id, 'pause')}>
                            <Pause size={12} /> Pause
                          </ActionButton>
                        )}
                        {p.status === 'paused' && (
                          <ActionButton size="xs" variant="success" onClick={() => void planAction(p.id, 'resume')}>
                            <Play size={12} /> Resume
                          </ActionButton>
                        )}
                        <ActionButton size="xs" variant="secondary" onClick={() => void planAction(p.id, 'rerun')}>
                          <RotateCcw size={12} /> Rerun
                        </ActionButton>
                        {['pending', 'running', 'paused', 'awaiting_approval'].includes(p.status) && (
                          <ActionButton size="xs" variant="danger" onClick={() => void planAction(p.id, 'cancel')}>
                            <StopCircle size={12} /> Cancel
                          </ActionButton>
                        )}
                        <ActionButton
                          size="xs"
                          variant="primary"
                          onClick={() => {
                            setSelectedPlanId(p.id);
                            setActiveTab('builder');
                          }}
                        >
                          <Network size={12} /> Inspect DAG
                        </ActionButton>
                      </div>
                    </div>
                  </SurfaceCard>
                ))}
              </div>
            )}
          </div>
        ) : activeTab === 'builder' ? (
          <SurfacePanel
            title="Visual Workflow Builder (React Flow)"
            subtitle={selectedPlan ? `Goal: ${selectedPlan.goal}` : 'Select a plan to inspect DAG topology'}
            action={
              <select
                value={selectedPlan?.id || ''}
                onChange={(e) => setSelectedPlanId(e.target.value)}
                aria-label="Select workflow plan"
                className="px-2.5 py-1 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
              >
                {plans.length === 0 && <option value="">No plans available</option>}
                {plans.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.id} — {p.goal?.slice(0, 45)}
                  </option>
                ))}
              </select>
            }
            noPadding
          >
            <div className="h-[480px] bg-[var(--j-canvas)]">
              <ReactFlow nodes={flowNodes} edges={flowEdges} fitView>
                <Background color="#222835" gap={20} />
                <Controls />
              </ReactFlow>
            </div>
          </SurfacePanel>
        ) : activeTab === 'business' ? (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <SurfacePanel className="lg:col-span-5" title="Workflow Templates" subtitle="Versioned automation blueprints">
              <div className="space-y-2.5">
                {templates.map((t) => (
                  <div key={t.template_key} className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-medium text-[var(--j-ice)]">{t.name}</span>
                      <ActionButton size="xs" variant="secondary" onClick={() => void createFromTemplate(t.template_key)}>
                        <Plus size={11} /> Create
                      </ActionButton>
                    </div>
                    <p className="text-[11px] text-[var(--j-slate)]">{t.description}</p>
                  </div>
                ))}
              </div>
            </SurfacePanel>

            <SurfacePanel
              className="lg:col-span-7"
              title="Active Business Workflows"
              subtitle={
                bizDash
                  ? `Runs: ${bizDash.total_runs ?? 0} · Awaiting approval: ${bizDash.awaiting_approval ?? 0}`
                  : undefined
              }
            >
              <div className="space-y-3">
                <textarea
                  rows={3}
                  value={payloadJson}
                  onChange={(e) => setPayloadJson(e.target.value)}
                  aria-label="Workflow run payload JSON"
                  className="w-full px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] font-mono text-xs text-[var(--j-ice)]"
                />
                {bizWorkflows.length === 0 ? (
                  <EmptyState title="No active workflows" description="Instantiate a template on the left to test and version business automations." />
                ) : (
                  <div className="space-y-2">
                    {bizWorkflows.map((wf) => (
                      <div
                        key={wf.id}
                        className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] flex items-center justify-between gap-2"
                      >
                        <div>
                          <div className="text-xs font-medium text-[var(--j-ice)]">
                            {wf.name} <span className="font-mono text-[10px] text-[var(--j-muted)]">v{wf.version}</span>
                          </div>
                          <div className="text-[11px] text-[var(--j-slate)]">{wf.trigger_type}</div>
                        </div>
                        <div className="flex gap-1.5">
                          <ActionButton size="xs" variant="secondary" onClick={() => void rollbackWorkflow(wf.id)}>
                            Rollback
                          </ActionButton>
                          <ActionButton size="xs" variant="success" onClick={() => void runBusinessWorkflow(wf.id)}>
                            <Briefcase size={11} /> Run
                          </ActionButton>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
                {lastRun && (
                  <pre className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] font-mono text-[11px] overflow-x-auto text-[var(--j-slate)]">
                    {JSON.stringify(lastRun, null, 2)}
                  </pre>
                )}
              </div>
            </SurfacePanel>
          </div>
        ) : (
          <SurfacePanel title="Background Watchers" subtitle="SSRF-guarded file, repository, HTTP, API, and TLS certificate monitors">
            <div className="space-y-4">
              <div className="flex flex-wrap gap-2">
                <select
                  value={watcherKind}
                  onChange={(e) => setWatcherKind(e.target.value as typeof watcherKind)}
                  aria-label="Watcher type"
                  className="px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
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
                  placeholder="Workspace path or HTTPS URL"
                  aria-label="Watcher target"
                  className="w-full sm:w-auto sm:flex-1 sm:min-w-[200px] px-3 py-2 sm:py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
                />
                <ActionButton variant="primary" onClick={() => void createWatcher()}>
                  Add Watcher
                </ActionButton>
              </div>
              {watchers.length === 0 ? (
                <EmptyState title="No watchers registered" description="Register a repository, file, or endpoint monitor above." />
              ) : (
                <div className="space-y-2">
                  {watchers.map((w) => (
                    <div
                      key={w.id}
                      className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] flex items-center justify-between text-xs"
                    >
                      <div>
                        <div className="font-medium text-[var(--j-ice)]">
                          [{w.kind}] {w.target}
                        </div>
                        <div className="font-mono text-[10px] text-[var(--j-muted)]">
                          Status: {w.last_status} · Checked: {w.last_checked_at || 'never'}
                        </div>
                      </div>
                      <div className="flex gap-1.5">
                        <ActionButton size="xs" variant="secondary" onClick={() => void checkWatcher(w.id)}>
                          <Eye size={12} /> Probe
                        </ActionButton>
                        <ActionButton
                          size="xs"
                          variant="danger"
                          onClick={() => void api.delete(`/api/automation/watchers/${w.id}`).then(loadAll)}
                        >
                          <Trash2 size={12} />
                        </ActionButton>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </SurfacePanel>
        )}
      </div>
    </AppShell>
  );
}

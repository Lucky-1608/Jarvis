import { useCallback, useEffect, useMemo, useState } from 'react';
import { Background, Controls, Edge, Node, ReactFlow } from '@xyflow/react';
import {
  Activity,
  Bot,
  GitCompareArrows,
  Layers,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  Search,
  Send,
  ShieldAlert,
  StopCircle,
  Users,
  Wrench,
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

interface PlanTrace {
  plan: {
    id: string;
    goal: string;
    status: string;
    version?: number;
    steps: Array<{
      id: number;
      description: string;
      agent_id?: string;
      tool_name?: string | null;
      status: string;
      depends_on?: number[];
      attempts?: number;
      error?: string | null;
      approval_id?: string | null;
      risk_level?: string;
    }>;
  };
  events: Array<{ id: number; type: string; data: Record<string, unknown> }>;
  artifacts: Array<Record<string, unknown>>;
  tool_calls: Array<{
    id: string;
    tool: string;
    task_id?: number;
    status: string;
    parameters?: Record<string, unknown>;
    result?: string;
    error?: string;
  }>;
}

function cleanAgentSummary(a: any): string {
  const candidates = [a.responsibility, a.persona, a.description]
    .map((v) =>
      String(v || '')
        .replace(/^ROLE:\s*/i, '')
        .replace(/\s+/g, ' ')
        .trim()
    )
    .filter((v) => v.length > 4);
  return candidates[0] || 'Specialist agent ready for orchestration.';
}

export function AgentsPage() {
  const [tab, setTab] = useState<'roster' | 'roles' | 'inspector'>(() =>
    window.location.hash.includes('tab=inspector') ? 'inspector' : 'roster'
  );
  const [agents, setAgents] = useState<any[]>([]);
  const [definitions, setDefinitions] = useState<any[]>([]);
  const [roles, setRoles] = useState<any[]>([]);
  const [stats, setStats] = useState<any>(null);
  const [plans, setPlans] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Studio filter & selected agent
  const [search, setSearch] = useState('');
  const [roleDomain, setRoleDomain] = useState('all');
  const [selectedAgent, setSelectedAgent] = useState<any | null>(null);
  const [taskGoal, setTaskGoal] = useState('');
  const [spawning, setSpawning] = useState(false);

  // Execution Inspector state
  const [selectedPlanId, setSelectedPlanId] = useState('');
  const [trace, setTrace] = useState<PlanTrace | null>(null);
  const [handoffs, setHandoffs] = useState<any[]>([]);
  const [traceLoading, setTraceLoading] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    const [aRes, dRes, rRes, sRes, pRes] = await Promise.all([
      api.get('/api/agents'),
      api.get('/api/agents/definitions'),
      api.get('/api/agents/roles'),
      api.get('/api/agents/stats'),
      api.get('/api/plans?limit=30'),
    ]);
    if (!aRes.ok && !dRes.ok) {
      setError(aRes.detail || 'Could not load agent registry.');
    }
    if (aRes.ok) setAgents(aRes.data.agents || []);
    if (dRes.ok) setDefinitions(dRes.data.definitions || []);
    if (rRes.ok) setRoles(rRes.data.roles || []);
    if (sRes.ok) setStats(sRes.data);
    if (pRes.ok) {
      const list = pRes.data.plans || [];
      setPlans(list);
      if (!selectedPlanId && list.length > 0) setSelectedPlanId(list[0].id);
    }
    setLoading(false);
  }, [selectedPlanId]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  // Listen to hash changes for ?tab=inspector
  useEffect(() => {
    const onHash = () => {
      if (window.location.hash.includes('tab=inspector')) setTab('inspector');
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  const loadTrace = useCallback(async (planId: string) => {
    if (!planId) {
      setTrace(null);
      setHandoffs([]);
      return;
    }
    setTraceLoading(true);
    const [tRes, hRes] = await Promise.all([
      api.get<PlanTrace>(`/api/plans/${encodeURIComponent(planId)}/trace`),
      api.get<{ handoffs?: any[] }>(`/api/agents/handoffs?plan_id=${encodeURIComponent(planId)}`),
    ]);
    if (tRes.ok) setTrace(tRes.data);
    else setTrace(null);
    if (hRes.ok) setHandoffs(hRes.data.handoffs || []);
    setTraceLoading(false);
  }, []);

  useEffect(() => {
    if (tab === 'inspector' && selectedPlanId) {
      void loadTrace(selectedPlanId);
    }
  }, [tab, selectedPlanId, loadTrace]);

  const mergedAgents = useMemo(() => {
    const statusMap = new Map<string, any>();
    agents.forEach((a) => {
      statusMap.set(String(a.name || '').toLowerCase(), a);
      statusMap.set(String(a.id || '').toLowerCase(), a);
    });
    const base = definitions.length > 0 ? definitions : agents;
    return base.map((d) => {
      const runtime =
        statusMap.get(String(d.name || '').toLowerCase()) ||
        statusMap.get(String(d.agent_id || d.id || '').toLowerCase());
      return {
        ...d,
        id: d.agent_id || d.id || d.name,
        status: runtime?.status || d.status || 'unknown',
        task: runtime?.task || 'No recorded task',
      };
    });
  }, [agents, definitions]);

  const filteredAgents = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return mergedAgents;
    return mergedAgents.filter(
      (a) =>
        String(a.name || '').toLowerCase().includes(q) ||
        String(a.description || a.responsibility || a.persona || '').toLowerCase().includes(q) ||
        String(a.model_tier || '').toLowerCase().includes(q)
    );
  }, [mergedAgents, search]);

  const roleDomains = useMemo(() => {
    const set = new Set<string>(['all']);
    roles.forEach((r) => {
      if (r.category) set.add(r.category);
    });
    return Array.from(set);
  }, [roles]);

  const filteredRoles = useMemo(() => {
    const q = search.trim().toLowerCase();
    return roles.filter((r) => {
      const domainOk = roleDomain === 'all' || r.category === roleDomain;
      const qOk =
        !q ||
        String(r.role || '').toLowerCase().includes(q) ||
        String(r.mapped_to || '').toLowerCase().includes(q) ||
        String(r.code || '').toLowerCase().includes(q);
      return domainOk && qOk;
    });
  }, [roles, roleDomain, search]);

  const { dagNodes, dagEdges } = useMemo(() => {
    const steps = trace?.plan?.steps || [];
    const nodes: Node[] = steps.map((s, idx) => ({
      id: String(s.id),
      position: { x: 30 + (idx % 3) * 255, y: 28 + Math.floor(idx / 3) * 125 },
      data: {
        label: `#${s.id} · ${s.agent_id || 'orchestrator'}\n${s.description.slice(0, 48)} [${s.status}]`,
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
                : s.status === 'running'
                  ? '#38d2f4'
                  : '#31394b'
        }`,
        borderRadius: 10,
        fontSize: 11,
        width: 220,
        whiteSpace: 'pre-wrap' as const,
      },
    }));
    const edges: Edge[] = [];
    steps.forEach((s) => {
      (s.depends_on || []).forEach((dep) => {
        edges.push({
          id: `e-${dep}-${s.id}`,
          source: String(dep),
          target: String(s.id),
          animated: s.status === 'running',
          style: { stroke: '#38d2f4' },
        });
      });
    });
    return { dagNodes: nodes, dagEdges: edges };
  }, [trace]);

  const handleDelegateTask = async () => {
    if (!taskGoal.trim()) return;
    setSpawning(true);
    const res = await api.post('/api/agents/spawn', {
      name: selectedAgent?.name || 'Research Agent',
      task: taskGoal.trim(),
    });
    setSpawning(false);
    if (res.ok) {
      toast({
        title: 'Task executed',
        description: res.data.plan?.id ? `Plan ${res.data.plan.id} recorded.` : 'Agent finished responding.',
      });
      setTaskGoal('');
      await loadAll();
      if (res.data.plan?.id) {
        setSelectedPlanId(res.data.plan.id);
        setTab('inspector');
      }
    } else {
      toast({ title: 'Delegation failed', description: res.detail, variant: 'destructive' });
    }
  };

  const handlePlanControl = async (action: 'pause' | 'resume' | 'cancel' | 'rerun') => {
    if (!selectedPlanId) return;
    const res = await api.post(`/api/plans/${encodeURIComponent(selectedPlanId)}/${action}`, {});
    if (res.ok) {
      toast({ title: `Plan ${action}d`, description: selectedPlanId });
      await loadAll();
      await loadTrace(selectedPlanId);
    } else {
      toast({ title: 'Plan action failed', description: res.detail, variant: 'destructive' });
    }
  };

  return (
    <AppShell
      title="Agent Studio"
      subtitle="Registered specialists, 56+ capability catalog, and execution inspector"
      actions={
        <ActionButton size="xs" variant="ghost" onClick={() => void loadAll()} title="Refresh">
          <RefreshCw size={13} />
        </ActionButton>
      }
      subbar={
        <TabBar
          tabs={[
            { id: 'roster', label: 'Agents', count: mergedAgents.length, icon: <Users size={12} /> },
            { id: 'roles', label: 'Roles', count: roles.length, icon: <Layers size={12} /> },
            { id: 'inspector', label: 'Execution Inspector', count: plans.length, icon: <GitCompareArrows size={12} /> },
          ]}
          active={tab}
          onChange={(id) => setTab(id as typeof tab)}
        />
      }
    >
      <div className="max-w-7xl mx-auto space-y-5">
        {error && <ErrorBanner message={error} onRetry={() => void loadAll()} />}

        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
          <MetricTile label="Registered Agents" value={stats?.registered ?? (definitions.length || '—')} icon={<Bot size={14} />} />
          <MetricTile label="Active / Running" value={stats?.running ?? '—'} tone="cyan" icon={<Activity size={14} />} />
          <MetricTile label="Mapped Roles" value={stats?.logical_roles_mapped ?? roles.length} icon={<Layers size={14} />} />
          <MetricTile label="Recorded Plans" value={plans.length} icon={<GitCompareArrows size={14} />} />
        </div>

        {loading ? (
          <LoadingState rows={4} label="Loading agent studio" />
        ) : tab === 'roster' ? (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <div className="lg:col-span-8 space-y-3">
              <div className="flex items-center gap-2 px-3 py-2 rounded-lg bg-[var(--j-surface)] border border-[var(--j-border)]">
                <Search size={14} className="text-[var(--j-muted)]" />
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Filter agents by name, capability, or model tier..."
                  aria-label="Filter registered agents"
                  className="flex-1 bg-transparent text-xs text-[var(--j-ice)] placeholder-[var(--j-muted)] focus:outline-none"
                />
              </div>

              {filteredAgents.length === 0 ? (
                <EmptyState title="No matching agents" description="Try clearing the search query to inspect all registered specialists." />
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {filteredAgents.map((a) => {
                    const isSelected = selectedAgent?.id === a.id;
                    return (
                      <button
                        key={a.id}
                        type="button"
                        onClick={() => setSelectedAgent(a)}
                        className={`text-left p-4 rounded-xl border transition-colors flex flex-col gap-2.5 cursor-pointer ${
                          isSelected
                            ? 'bg-[var(--j-interactive)] border-[var(--j-cyan)]/60'
                            : 'bg-[var(--j-surface)] border-[var(--j-border)] hover:border-[var(--j-border-strong)]'
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="text-xs font-semibold text-[var(--j-ice)] flex items-center gap-1.5 truncate">
                              <Bot size={14} className="text-[var(--j-cyan)] shrink-0" />
                              <span className="truncate">{a.name}</span>
                            </div>
                            <div className="font-mono text-[10px] text-[var(--j-muted)] mt-0.5 truncate">{a.id}</div>
                          </div>
                          <StatusPill tone={a.status === 'running' ? 'success' : 'neutral'} dot>
                            {a.status}
                          </StatusPill>
                        </div>

                        <p className="text-xs text-[var(--j-slate)] line-clamp-2 leading-relaxed">
                          {cleanAgentSummary(a)}
                        </p>

                        <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-[var(--j-border)] font-mono text-[10px] text-[var(--j-muted)]">
                          <span>tier: {a.model_tier || 'reasoning'}</span>
                          <span>·</span>
                          <span>iters: {a.max_iterations || 4}</span>
                          <span>·</span>
                          <span>{a.timeout_s || 60}s</span>
                          {a.supports_cancellation !== false && <StatusPill tone="info">cancellable</StatusPill>}
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Right Detail & Delegation Panel */}
            <div className="lg:col-span-4 space-y-4">
              <SurfacePanel
                title={selectedAgent ? selectedAgent.name : 'Agent Inspector'}
                subtitle={selectedAgent ? selectedAgent.id : 'Select a registered agent to inspect configuration'}
              >
                {selectedAgent ? (
                  <div className="space-y-3 text-xs">
                    <p className="text-[var(--j-slate)] leading-relaxed">
                      {cleanAgentSummary(selectedAgent)}
                    </p>
                    <div className="rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] p-3 space-y-1.5 font-mono text-[11px]">
                      <div className="flex justify-between">
                        <span className="text-[var(--j-muted)]">Status</span>
                        <span className="text-[var(--j-cyan)]">{selectedAgent.status}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-[var(--j-muted)]">Model tier</span>
                        <span>{selectedAgent.model_tier || 'reasoning'}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-[var(--j-muted)]">Timeout / Retries</span>
                        <span>{selectedAgent.timeout_s || 60}s / {selectedAgent.max_iterations || 4}</span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-[var(--j-muted)]">Current task</span>
                        <span className="truncate max-w-[140px]">{selectedAgent.task}</span>
                      </div>
                    </div>

                    {Array.isArray(selectedAgent.allowed_tools) && selectedAgent.allowed_tools.length > 0 && (
                      <div>
                        <div className="text-[11px] font-medium text-[var(--j-muted)] mb-1.5">Permitted tools</div>
                        <div className="flex flex-wrap gap-1">
                          {selectedAgent.allowed_tools.slice(0, 12).map((t: string) => (
                            <span
                              key={t}
                              className="px-2 py-0.5 rounded bg-[var(--j-rail)] border border-[var(--j-border)] font-mono text-[10px] text-[var(--j-slate)]"
                            >
                              {t}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}

                    {selectedAgent.safety_disclaimer && (
                      <div className="p-2.5 rounded-lg bg-[var(--j-warning)]/10 border border-[var(--j-warning)]/30 text-[11px] text-[var(--j-warning)] flex items-start gap-2">
                        <ShieldAlert size={13} className="shrink-0 mt-0.5" />
                        <span>{selectedAgent.safety_disclaimer}</span>
                      </div>
                    )}

                    <div className="pt-3 border-t border-[var(--j-border)] space-y-2">
                      <label htmlFor="agent-delegate-goal" className="block text-[11px] font-medium text-[var(--j-slate)]">
                        Delegate task through orchestrator
                      </label>
                      <textarea
                        id="agent-delegate-goal"
                        rows={3}
                        value={taskGoal}
                        onChange={(e) => setTaskGoal(e.target.value)}
                        placeholder={`Assign a bounded task for ${selectedAgent.name}...`}
                        className="w-full px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs text-[var(--j-ice)] focus:border-[var(--j-cyan)] focus:outline-none"
                      />
                      <ActionButton
                        variant="primary"
                        onClick={() => void handleDelegateTask()}
                        disabled={spawning || !taskGoal.trim()}
                        className="w-full"
                      >
                        <Send size={12} /> {spawning ? 'Executing...' : 'Run Task'}
                      </ActionButton>
                    </div>
                  </div>
                ) : (
                  <EmptyState
                    title="No agent selected"
                    description="Click any specialist card to inspect model configuration, permissions, tools, and delegate a task."
                  />
                )}
              </SurfacePanel>
            </div>
          </div>
        ) : tab === 'roles' ? (
          <SurfacePanel
            title="56+ Logical Role Capability Directory"
            subtitle="Every historical target role mapped to its deterministic service or specialist reasoning agent"
            action={
              <div className="flex flex-wrap items-center gap-2">
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search roles..."
                  aria-label="Search logical roles"
                  className="px-2.5 py-1 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs text-[var(--j-ice)]"
                />
                <select
                  value={roleDomain}
                  onChange={(e) => setRoleDomain(e.target.value)}
                  aria-label="Filter by domain"
                  className="px-2.5 py-1 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs text-[var(--j-ice)]"
                >
                  {roleDomains.map((d) => (
                    <option key={d} value={d}>
                      Domain: {d}
                    </option>
                  ))}
                </select>
              </div>
            }
            noPadding
          >
            <div className="grid grid-cols-12 gap-2 px-4 py-2 border-b border-[var(--j-border)] bg-[var(--j-rail)] text-[11px] font-mono text-[var(--j-muted)]">
              <div className="col-span-1">Code</div>
              <div className="col-span-4">Logical Role</div>
              <div className="col-span-2">Domain</div>
              <div className="col-span-2">Mode</div>
              <div className="col-span-3">Mapped Implementation</div>
            </div>
            <VirtualList
              items={filteredRoles}
              itemHeight={42}
              height={460}
              empty={<div className="p-6 text-center text-xs text-[var(--j-muted)]">No roles match the filter.</div>}
              renderItem={(r, idx) => (
                <div className="grid grid-cols-12 gap-2 px-4 py-2.5 border-b border-[var(--j-border)]/60 items-center text-xs hover:bg-[var(--j-interactive)]/40">
                  <div className="col-span-1 font-mono text-[11px] text-[var(--j-muted)]">{r.code || idx + 1}</div>
                  <div className="col-span-4 font-medium text-[var(--j-ice)] truncate">{r.role}</div>
                  <div className="col-span-2 text-[var(--j-slate)] truncate">{r.category}</div>
                  <div className="col-span-2">
                    <StatusPill tone={r.kind === 'deterministic' ? 'success' : 'info'}>{r.kind}</StatusPill>
                  </div>
                  <div className="col-span-3 font-mono text-[11px] text-[var(--j-slate)] truncate">{r.mapped_to}</div>
                </div>
              )}
            />
          </SurfacePanel>
        ) : (
          /* Agent Execution Inspector */
          <div className="space-y-4">
            <SurfaceCard className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2.5 min-w-0">
                <label htmlFor="inspector-plan-select" className="text-xs text-[var(--j-slate)]">
                  Execution Plan
                </label>
                <select
                  id="inspector-plan-select"
                  value={selectedPlanId}
                  onChange={(e) => setSelectedPlanId(e.target.value)}
                  className="px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono text-[var(--j-ice)] max-w-md"
                >
                  {plans.length === 0 && <option value="">No persisted plans yet</option>}
                  {plans.map((p) => (
                    <option key={p.id} value={p.id}>
                      [{p.status}] {p.id} — {String(p.goal || '').slice(0, 70)}
                    </option>
                  ))}
                </select>
                {trace?.plan?.status && (
                  <StatusPill
                    tone={
                      trace.plan.status === 'completed'
                        ? 'success'
                        : trace.plan.status === 'failed'
                          ? 'danger'
                          : trace.plan.status === 'awaiting_approval' || trace.plan.status === 'paused'
                            ? 'warning'
                            : 'info'
                    }
                    dot
                  >
                    {trace.plan.status}
                  </StatusPill>
                )}
              </div>

              {selectedPlanId && (
                <div className="flex flex-wrap items-center gap-1.5">
                  <ActionButton size="xs" variant="secondary" onClick={() => void handlePlanControl('pause')}>
                    <Pause size={12} /> Pause
                  </ActionButton>
                  <ActionButton size="xs" variant="success" onClick={() => void handlePlanControl('resume')}>
                    <Play size={12} /> Resume
                  </ActionButton>
                  <ActionButton size="xs" variant="secondary" onClick={() => void handlePlanControl('rerun')}>
                    <RotateCcw size={12} /> Rerun
                  </ActionButton>
                  <ActionButton size="xs" variant="danger" onClick={() => void handlePlanControl('cancel')}>
                    <StopCircle size={12} /> Cancel
                  </ActionButton>
                </div>
              )}
            </SurfaceCard>

            {traceLoading ? (
              <LoadingState rows={3} label="Loading execution trace" />
            ) : !trace ? (
              <EmptyState
                title="No execution plan selected"
                description="Run a multi-step goal from Command Center, AI Chat, or Agent Studio to inspect real DAG dependencies, handoffs, tool calls, and verification outcomes."
              />
            ) : (
              <>
                {/* Dependency Graph Visualization */}
                <SurfacePanel
                  title="Task Dependency Graph"
                  subtitle={`Plan ${trace.plan.id} · ${trace.plan.steps.length} steps (private model reasoning is never exposed)`}
                  noPadding
                >
                  <div className="h-[300px] bg-[var(--j-canvas)]">
                    <ReactFlow nodes={dagNodes} edges={dagEdges} fitView>
                      <Background color="#222835" gap={20} />
                      <Controls />
                    </ReactFlow>
                  </div>
                </SurfacePanel>

                <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                  {/* Execution Timeline */}
                  <SurfacePanel title="Execution Timeline" subtitle={`${trace.events.length} persisted events`}>
                    <div className="space-y-2 max-h-80 overflow-y-auto">
                      {trace.events.length === 0 ? (
                        <p className="text-xs text-[var(--j-muted)]">No workflow events recorded.</p>
                      ) : (
                        trace.events.map((ev) => (
                          <div
                            key={ev.id}
                            className="p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                          >
                            <div className="flex justify-between font-mono text-[10.5px]">
                              <span className="text-[var(--j-cyan)]">{ev.type}</span>
                              <span className="text-[var(--j-muted)]">#{ev.id}</span>
                            </div>
                            {Object.keys(ev.data || {}).length > 0 && (
                              <div className="font-mono text-[10px] text-[var(--j-slate)] mt-1 truncate">
                                {Object.entries(ev.data)
                                  .filter(([k]) => !k.toLowerCase().includes('reasoning') && !k.toLowerCase().includes('thought'))
                                  .map(([k, v]) => `${k}=${String(v)}`)
                                  .join(' · ')}
                              </div>
                            )}
                          </div>
                        ))
                      )}
                    </div>
                  </SurfacePanel>

                  {/* Agent Handoffs */}
                  <SurfacePanel title="Agent Handoffs" subtitle={`${handoffs.length} specialist handoffs`}>
                    <div className="space-y-2 max-h-80 overflow-y-auto">
                      {handoffs.length === 0 ? (
                        <p className="text-xs text-[var(--j-muted)]">No specialist handoffs recorded for this plan.</p>
                      ) : (
                        handoffs.map((h) => (
                          <div
                            key={h.id}
                            className="p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs space-y-1"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-medium text-[var(--j-ice)] truncate">
                                {h.from_agent} → {h.to_agent}
                              </span>
                              <StatusPill tone={h.status === 'completed' ? 'success' : 'info'}>{h.status}</StatusPill>
                            </div>
                            <p className="text-[11px] text-[var(--j-slate)]">{h.task_summary}</p>
                          </div>
                        ))
                      )}
                    </div>
                  </SurfacePanel>

                  {/* Tool Invocations & Verification */}
                  <SurfacePanel title="Tool Invocations" subtitle={`${trace.tool_calls.length} recorded calls`}>
                    <div className="space-y-2 max-h-80 overflow-y-auto">
                      {trace.tool_calls.length === 0 ? (
                        <p className="text-xs text-[var(--j-muted)]">No tool calls recorded for this plan.</p>
                      ) : (
                        trace.tool_calls.map((tc) => (
                          <div
                            key={tc.id}
                            className="p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs space-y-1"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-mono text-[var(--j-cyan)] flex items-center gap-1 truncate">
                                <Wrench size={11} /> {tc.tool}
                              </span>
                              <StatusPill tone={tc.status === 'error' || tc.error ? 'danger' : 'success'}>
                                {tc.status}
                              </StatusPill>
                            </div>
                            {(tc.error || tc.result) && (
                              <p className="text-[11px] text-[var(--j-slate)] line-clamp-3">
                                {tc.error || tc.result}
                              </p>
                            )}
                          </div>
                        ))
                      )}
                    </div>
                  </SurfacePanel>
                </div>
              </>
            )}
          </div>
        )}
      </div>
    </AppShell>
  );
}

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Background, Controls, Edge, MarkerType, Node, ReactFlow } from '@xyflow/react';
import {
  AlertTriangle,
  Brain,
  Check,
  Clock,
  Download,
  Edit3,
  Layers,
  Network,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  UserCheck,
  X,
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
} from '../components/ui/WorkspacePrimitives';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';

const CATEGORIES = ['all', 'semantic', 'preference', 'goal', 'project', 'episodic', 'procedural', 'working', 'conversation'];

export function MemoryPage() {
  const [tab, setTab] = useState<'explorer' | 'graph' | 'experience' | 'twin'>(() => {
    const h = window.location.hash;
    if (h.includes('tab=graph')) return 'graph';
    if (h.includes('tab=experience')) return 'experience';
    return 'explorer';
  });
  const [memories, setMemories] = useState<any[]>([]);
  const [stats, setStats] = useState<any>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [newContent, setNewContent] = useState('');
  const [newCategory, setNewCategory] = useState('semantic');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingContent, setEditingContent] = useState('');
  const [editingCategory, setEditingCategory] = useState('semantic');
  const [contradictions, setContradictions] = useState<any[]>([]);

  // Knowledge Graph
  const [projects, setProjects] = useState<string[]>([]);
  const [activeProj, setActiveProj] = useState('');
  const graphRequest = useRef(0);
  const [projectName, setProjectName] = useState('');
  const [sourceDir, setSourceDir] = useState('');
  const [building, setBuilding] = useState(false);
  const [graphQuery, setGraphQuery] = useState('');
  const [graphHits, setGraphHits] = useState<any[]>([]);
  const [graphStats, setGraphStats] = useState<any>(null);
  const [explainedEntity, setExplainedEntity] = useState<any>(null);

  // Experience & Time-Travel
  const [experiences, setExperiences] = useState<any[]>([]);
  const [expSummary, setExpSummary] = useState<any>(null);
  const [expSubject, setExpSubject] = useState('');
  const [expSummaryText, setExpSummaryText] = useState('');
  const [expKind, setExpKind] = useState<'correction' | 'decision' | 'outcome' | 'convention' | 'error_pattern'>('decision');
  const [snapshots, setSnapshots] = useState<any[]>([]);
  const [snapLabel, setSnapLabel] = useState('Manual Checkpoint');

  // Digital Twin
  const [twin, setTwin] = useState<any>(null);
  const [twinName, setTwinName] = useState('');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    const [mRes, sRes, gRes, eRes, snRes, tRes] = await Promise.all([
      api.get('/api/memory/recent?limit=60'),
      api.get('/api/memory/stats'),
      api.get('/api/graph/projects'),
      api.get('/api/memory/experience?limit=40'),
      api.get('/api/memory/snapshots'),
      api.get('/api/memory/digital-twin'),
    ]);
    if (!mRes.ok && !sRes.ok) setError(mRes.detail || 'Could not load memory platform.');
    if (mRes.ok) setMemories(mRes.data.results || []);
    if (sRes.ok) setStats(sRes.data);
    if (gRes.ok) {
      const ps = gRes.data.projects || [];
      setProjects(ps);
      if (!activeProj && ps.length > 0) setActiveProj(ps[0]);
    }
    if (eRes.ok) {
      setExperiences(eRes.data.experiences || []);
      setExpSummary(eRes.data.summary || null);
    }
    if (snRes.ok) setSnapshots(snRes.data.snapshots || []);
    if (tRes.ok) {
      setTwin(tRes.data);
      setTwinName(tRes.data.display_name || '');
    }
    setLoading(false);
  }, [activeProj]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    const onHash = () => {
      if (window.location.hash.includes('tab=graph')) setTab('graph');
      else if (window.location.hash.includes('tab=experience')) setTab('experience');
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  useEffect(() => {
    let current = true;
    graphRequest.current++;
    setGraphHits([]);
    setExplainedEntity(null);
    setGraphStats(null);
    if (tab === 'graph' && activeProj) {
      void api.get(`/api/graph/stats?project_name=${encodeURIComponent(activeProj)}`).then((r) => {
        if (current && r.ok) setGraphStats(r.data);
      });
    }
    return () => { current = false; };
  }, [tab, activeProj]);

  const visibleMemories = useMemo(() => {
    if (categoryFilter === 'all') return memories;
    return memories.filter((m) => m.category === categoryFilter);
  }, [memories, categoryFilter]);

  const handleSearch = async () => {
    if (!searchQuery.trim()) return loadAll();
    const cat = categoryFilter !== 'all' ? `&category=${encodeURIComponent(categoryFilter)}` : '';
    const res = await api.get(`/api/memory/search?query=${encodeURIComponent(searchQuery.trim())}&limit=40${cat}`);
    if (res.ok) setMemories(res.data.results || []);
  };

  const handleAdd = async () => {
    if (!newContent.trim()) return;
    const [cRes, addRes] = await Promise.all([
      api.post('/api/memory/contradictions', { statement: newContent.trim(), category: newCategory }),
      api.post('/api/memory', { content: newContent.trim(), category: newCategory }),
    ]);
    if (cRes.ok && cRes.data.contradictions?.length > 0) {
      setContradictions(cRes.data.contradictions);
    } else {
      setContradictions([]);
    }
    if (addRes.ok) {
      setNewContent('');
      toast({ title: 'Memory stored' });
      await loadAll();
    } else {
      toast({ title: 'Blocked', description: addRes.detail, variant: 'destructive' });
    }
  };

  const handleSaveEdit = async () => {
    if (!editingId || !editingContent.trim()) return;
    const res = await api.put(`/api/memory/${encodeURIComponent(editingId)}`, {
      content: editingContent.trim(),
      category: editingCategory,
    });
    if (res.ok) {
      setEditingId(null);
      toast({ title: 'Memory updated' });
      await loadAll();
    } else {
      toast({ title: 'Update failed', description: res.detail, variant: 'destructive' });
    }
  };

  const handleConsolidate = async () => {
    const res = await api.post('/api/memory/consolidate', {
      category: categoryFilter === 'all' ? 'episodic' : categoryFilter,
    });
    if (res.ok) {
      toast({ title: 'Memory consolidated', description: JSON.stringify(res.data).slice(0, 120) });
      await loadAll();
    } else {
      toast({ title: 'Consolidation info', description: res.detail, variant: 'destructive' });
    }
  };

  const handleExport = async (format: 'json' | 'markdown') => {
    const res = await api.get(`/api/memory/export?format=${format}`);
    if (res.ok) {
      const content =
        format === 'markdown'
          ? typeof res.data === 'string'
            ? res.data
            : res.data.markdown || JSON.stringify(res.data, null, 2)
          : JSON.stringify(res.data, null, 2);
      const blob = new Blob([content], { type: format === 'markdown' ? 'text/markdown' : 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `jarvis-memory-export.${format === 'markdown' ? 'md' : 'json'}`;
      a.click();
      URL.revokeObjectURL(url);
    }
  };

  const buildGraph = async () => {
    const name = projectName.trim();
    if (building || !name || !sourceDir.trim()) return;
    setBuilding(true);
    try {
      const result = await api.post(projects.includes(name) ? '/api/graph/build' : '/api/graph/project', {
        project_name: name,
        directory: sourceDir.trim(),
      });
      if (!result.ok) {
        toast({ title: 'Could not index code', description: result.detail, variant: 'destructive' });
        return;
      }
      graphRequest.current++;
      setGraphHits([]);
      setExplainedEntity(null);
      setActiveProj(name);
      if (result.data.nodes) setGraphStats(result.data);
      setProjectName('');
      setSourceDir('');
      toast({ title: 'Code graph saved', description: name });
      if (name === activeProj) await loadAll();
    } finally {
      setBuilding(false);
    }
  };

  const handleGraphQuery = async () => {
    if (!activeProj || !graphQuery.trim()) return;
    const queryId = ++graphRequest.current;
    setGraphHits([]);
    setExplainedEntity(null);
    const project = encodeURIComponent(activeProj);
    const res = await api.get(
      '/api/graph/query?project_name=' + project + '&q=' + encodeURIComponent(graphQuery.trim()) + '&limit=20'
    );
    if (graphRequest.current !== queryId) return;
    if (!res.ok) {
      toast({ title: 'Graph search failed', description: res.detail, variant: 'destructive' });
      return;
    }
    const hits = res.data.results || [];
    setGraphHits(hits);
    if (!hits.length) {
      toast({ title: 'No matching entities' });
      return;
    }
    const ex = await api.get('/api/graph/explain/' + encodeURIComponent(hits[0].id) + '?project_name=' + project);
    if (graphRequest.current !== queryId) return;
    if (ex.ok) setExplainedEntity(ex.data);
    else toast({ title: 'Entity details unavailable', description: ex.detail, variant: 'destructive' });
  };

  const { kgNodes, kgEdges } = useMemo(() => {
    const nodes: Node[] = [];
    const edges: Edge[] = [];
    const seen = new Set<string>();
    if (explainedEntity?.id && Array.isArray(explainedEntity.connections)) {
      const rootId = String(explainedEntity.id);
      const centerLabel = explainedEntity.attributes?.label || rootId;
      nodes.push({
        id: rootId,
        position: { x: 260, y: 170 },
        data: { label: centerLabel },
        style: {
          background: '#161b26',
          color: '#38d2f4',
          border: '1.5px solid #38d2f4',
          borderRadius: 10,
          fontSize: 11,
          fontWeight: 600,
        },
      });
      seen.add(rootId);

      const connections = explainedEntity.connections.slice(0, 12);
      connections.forEach((link: { neighbor: string; relation: string; direction: string }, idx: number) => {
        const id = String(link.neighbor);
        if (seen.has(id)) return;
        seen.add(id);
        const angle = (idx / connections.length) * Math.PI * 2;
        const rx = 240;
        const ry = 140;
        nodes.push({
          id,
          position: { x: Math.round(260 + Math.cos(angle) * rx), y: Math.round(170 + Math.sin(angle) * ry) },
          data: { label: id.slice(0, 36) },
          style: {
            background: '#12161f',
            color: '#edf2f8',
            border: '1px solid #31394b',
            borderRadius: 8,
            fontSize: 11,
          },
        });
        edges.push({
          id: `e-${rootId}-${id}`,
          source: link.direction === 'in' ? id : rootId,
          target: link.direction === 'in' ? rootId : id,
          label: link.relation,
          markerEnd: { type: MarkerType.ArrowClosed, color: '#38d2f4' },
          style: { stroke: '#38d2f4' },
        });
      });
    }
    return { kgNodes: nodes, kgEdges: edges };
  }, [explainedEntity]);

  const handleRecordExperience = async () => {
    if (expSubject.trim().length < 2 || expSummaryText.trim().length < 2) return;
    const res = await api.post('/api/memory/experience', {
      kind: expKind,
      subject: expSubject.trim(),
      summary: expSummaryText.trim(),
      outcome: 'recorded',
    });
    if (res.ok) {
      setExpSubject('');
      setExpSummaryText('');
      toast({ title: 'Experience recorded' });
      await loadAll();
    } else {
      toast({ title: 'Error', description: res.detail, variant: 'destructive' });
    }
  };

  const handleCreateSnapshot = async () => {
    const res = await api.post('/api/memory/snapshots', { label: snapLabel });
    if (res.ok) {
      toast({ title: 'Snapshot saved', description: `v${res.data.version} (${res.data.node_count} nodes)` });
      await loadAll();
    }
  };

  const handleRestoreSnapshot = async (id: string) => {
    const res = await api.post(`/api/memory/snapshots/${id}/restore`, {});
    if (res.ok) {
      toast({ title: 'Snapshot restored', description: `Restored ${res.data.restored_count} entries.` });
      await loadAll();
    }
  };

  const handleUpdateTwin = async (toggleOptIn?: boolean) => {
    const res = await api.put('/api/memory/digital-twin', {
      opt_in_enabled: toggleOptIn ? !twin?.opt_in_enabled : twin?.opt_in_enabled,
      display_name: twinName.trim() || twin?.display_name,
    });
    if (res.ok) {
      setTwin(res.data);
      toast({ title: 'Digital Twin updated' });
    }
  };

  return (
    <AppShell
      title="Memory & Knowledge Graph"
      subtitle="Hybrid memory explorer, graph visualization, experience timeline, snapshots & digital twin"
      actions={
        <div className="flex items-center gap-1.5">
          <ActionButton size="xs" variant="secondary" onClick={() => void handleExport('json')}>
            <Download size={12} /> JSON
          </ActionButton>
          <ActionButton size="xs" variant="secondary" onClick={() => void handleExport('markdown')}>
            <Download size={12} /> MD
          </ActionButton>
        </div>
      }
      subbar={
        <TabBar
          tabs={[
            { id: 'explorer', label: 'Memory Explorer', count: stats?.total ?? memories.length },
            { id: 'graph', label: 'Knowledge Graph', count: projects.length },
            { id: 'experience', label: 'Experience & Snapshots', count: experiences.length },
            { id: 'twin', label: 'Digital Twin' },
          ]}
          active={tab}
          onChange={(id) => setTab(id as typeof tab)}
        />
      }
    >
      <div className="max-w-7xl mx-auto space-y-5">
        {error && <ErrorBanner message={error} onRetry={() => void loadAll()} />}

        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
          <MetricTile label="Total Memories" value={stats?.total ?? memories.length} icon={<Brain size={14} />} tone="cyan" />
          <MetricTile label="Graph Projects" value={projects.length} icon={<Network size={14} />} />
          <MetricTile label="Experience Records" value={experiences.length} icon={<Sparkles size={14} />} />
          <MetricTile label="Time-Travel Snapshots" value={snapshots.length} icon={<Clock size={14} />} />
        </div>

        {loading ? (
          <LoadingState rows={3} label="Loading memory explorer" />
        ) : tab === 'explorer' ? (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <SurfacePanel className="lg:col-span-4" title="Store Verified Memory" subtitle="Checked for contradictions before persistence">
              <div className="space-y-3">
                <select
                  value={newCategory}
                  onChange={(e) => setNewCategory(e.target.value)}
                  aria-label="Memory category"
                  className="w-full px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                >
                  {CATEGORIES.filter((c) => c !== 'all').map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
                <textarea
                  rows={4}
                  value={newContent}
                  onChange={(e) => setNewContent(e.target.value)}
                  placeholder="Enter a fact, preference, architecture decision, or routine..."
                  aria-label="New memory content"
                  className="w-full px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs text-[var(--j-ice)]"
                />
                <div className="flex gap-2">
                  <ActionButton variant="primary" onClick={() => void handleAdd()} disabled={!newContent.trim()} className="flex-1">
                    <Plus size={13} /> Store Memory
                  </ActionButton>
                  <ActionButton variant="secondary" onClick={() => void handleConsolidate()} title="Consolidate similar entries">
                    <Layers size={13} /> Consolidate
                  </ActionButton>
                </div>

                {contradictions.length > 0 && (
                  <div className="p-3 rounded-lg bg-[var(--j-warning)]/10 border border-[var(--j-warning)]/35 text-xs space-y-1">
                    <div className="font-medium text-[var(--j-warning)] flex items-center gap-1.5">
                      <AlertTriangle size={13} /> Potential contradiction detected
                    </div>
                    {contradictions.slice(0, 3).map((c, idx) => (
                      <div key={idx} className="text-[11px] text-[var(--j-slate)]">
                        • {c.existing_content || c.content || JSON.stringify(c)}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </SurfacePanel>

            <SurfacePanel
              className="lg:col-span-8"
              title="Scoped Hybrid Memory Explorer"
              subtitle="Semantic + keyword retrieval with provenance, inline editing, and deletion"
              action={
                <ActionButton
                  size="xs"
                  variant="ghost"
                  aria-label="Refresh memory entries"
                  title="Refresh memory entries"
                  onClick={() => void loadAll()}
                >
                  <RefreshCw size={12} />
                </ActionButton>
              }
            >
              <div className="space-y-3">
                <div className="flex flex-wrap gap-2">
                  <input
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && void handleSearch()}
                    placeholder="Hybrid semantic + keyword memory search..."
                    aria-label="Search memories"
                    className="w-full sm:w-auto sm:flex-1 sm:min-w-[200px] px-3 py-2 sm:py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs text-[var(--j-ice)]"
                  />
                  <select
                    value={categoryFilter}
                    onChange={(e) => setCategoryFilter(e.target.value)}
                    aria-label="Filter memory category"
                    className="px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                  >
                    {CATEGORIES.map((c) => (
                      <option key={c} value={c}>
                        {c === 'all' ? 'All categories' : c}
                      </option>
                    ))}
                  </select>
                  <ActionButton variant="secondary" onClick={() => void handleSearch()}>
                    <Search size={13} /> Search
                  </ActionButton>
                </div>

                {visibleMemories.length === 0 ? (
                  <EmptyState title="No memories in view" description="Store a memory on the left or widen your category filter." />
                ) : (
                  <div className="space-y-2 max-h-[480px] overflow-y-auto pr-1">
                    {visibleMemories.map((m) => (
                      <div
                        key={m.id}
                        className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] space-y-2"
                      >
                        <div className="flex items-start justify-between gap-3">
                          <div className="flex flex-wrap items-center gap-2">
                            <StatusPill tone="violet">{m.category}</StatusPill>
                            {m.score !== undefined && (
                              <span className="font-mono text-[10px] text-[var(--j-cyan)] tabular-nums">
                                relevance {Number(m.score).toFixed(2)}
                              </span>
                            )}
                            {m.source_trust && (
                              <span className="font-mono text-[10px] text-[var(--j-muted)]">
                                trust: {m.source_trust}
                              </span>
                            )}
                            {m.project_id && (
                              <span className="font-mono text-[10px] text-[var(--j-muted)]">
                                project: {m.project_id}
                              </span>
                            )}
                          </div>
                          <div className="flex items-center gap-1 shrink-0">
                            <button
                              type="button"
                              aria-label="Edit memory"
                              onClick={() => {
                                setEditingId(m.id);
                                setEditingContent(m.content);
                                setEditingCategory(m.category || 'semantic');
                              }}
                              className="p-1 text-[var(--j-muted)] hover:text-[var(--j-cyan)] cursor-pointer"
                            >
                              <Edit3 size={13} />
                            </button>
                            <button
                              type="button"
                              aria-label="Delete memory"
                              onClick={() => void api.delete(`/api/memory/${m.id}`).then(loadAll)}
                              className="p-1 text-[var(--j-muted)] hover:text-[var(--j-danger)] cursor-pointer"
                            >
                              <Trash2 size={13} />
                            </button>
                          </div>
                        </div>

                        {editingId === m.id ? (
                          <div className="space-y-2">
                            <textarea
                              rows={3}
                              value={editingContent}
                              onChange={(e) => setEditingContent(e.target.value)}
                              className="w-full px-2.5 py-1.5 rounded bg-[var(--j-rail)] border border-[var(--j-cyan)]/50 text-xs text-[var(--j-ice)]"
                            />
                            <div className="flex items-center justify-end gap-2">
                              <ActionButton size="xs" variant="ghost" onClick={() => setEditingId(null)}>
                                <X size={12} /> Cancel
                              </ActionButton>
                              <ActionButton size="xs" variant="primary" onClick={() => void handleSaveEdit()}>
                                <Check size={12} /> Save edit
                              </ActionButton>
                            </div>
                          </div>
                        ) : (
                          <div className="text-xs text-[var(--j-ice)] leading-relaxed">{m.content}</div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </SurfacePanel>
          </div>
        ) : tab === 'graph' ? (
          <div className="space-y-4">
            <details className="text-xs text-[var(--j-muted)]">
              <summary className="cursor-pointer">Index an authorized code folder</summary>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <input aria-label="Graph project name" value={projectName} placeholder="Project name"
                  onChange={(e) => setProjectName(e.target.value)} maxLength={80}
                  className="rounded-lg border border-[var(--j-border)] bg-[var(--j-canvas)] px-3 py-2" />
                <input aria-label="Source directory" value={sourceDir} placeholder="Folder inside file root"
                  onChange={(e) => setSourceDir(e.target.value)}
                  className="rounded-lg border border-[var(--j-border)] bg-[var(--j-canvas)] px-3 py-2" />
                <ActionButton variant="primary" disabled={!sourceDir.trim() || !projectName.trim() || building}
                  onClick={() => void buildGraph()}>
                  {building ? 'Indexing…' : projects.includes(projectName.trim()) ? 'Rebuild graph' : 'Add project'}
                </ActionButton>
              </div>
            </details>
            <SurfaceCard className="flex flex-wrap items-center gap-2">
              <select
                value={activeProj}
                onChange={(e) => setActiveProj(e.target.value)}
                aria-label="Select Knowledge Graph project"
                className="px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
              >
                {projects.length === 0 && <option value="">No Graphify projects registered</option>}
                {projects.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
              <input
                value={graphQuery}
                onChange={(e) => setGraphQuery(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && void handleGraphQuery()}
                placeholder="Query knowledge graph entity (e.g. JarvisBrain, PolicyEngine, AIRouter)..."
                aria-label="Knowledge graph search query"
                className="w-full sm:w-auto sm:flex-1 sm:min-w-[220px] px-3 py-2 sm:py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
              />
              <ActionButton variant="primary" onClick={() => void handleGraphQuery()} disabled={!activeProj || !graphQuery.trim()}>
                <Network size={13} /> Visualize Entity
              </ActionButton>
              {graphStats && (
                <StatusPill tone="info">
                  {graphStats.nodes ?? graphStats.node_count ?? 0} nodes · {graphStats.edges ?? graphStats.edge_count ?? 0} edges
                </StatusPill>
              )}
            </SurfaceCard>

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
              <SurfacePanel className="lg:col-span-8" title="Interactive Knowledge Graph" noPadding>
                <div className="h-[420px] bg-[var(--j-canvas)]">
                  {kgNodes.length > 0 ? (
                    <ReactFlow nodes={kgNodes} edges={kgEdges} fitView>
                      <Background color="#222835" gap={20} />
                      <Controls />
                    </ReactFlow>
                  ) : (
                    <div className="h-full flex items-center justify-center p-6">
                      <EmptyState
                        title="Query an entity to render its neighborhood"
                        description="Select a Graphify project and enter an entity name above to inspect connected nodes."
                        icon={<Network size={22} />}
                      />
                    </div>
                  )}
                </div>
              </SurfacePanel>

              <SurfacePanel className="lg:col-span-4" title="Entity Details" subtitle={`${graphHits.length} matched entities`}>
                <div className="max-h-[380px] overflow-y-auto space-y-2 text-xs">
                  {graphHits.length === 0 ? (
                    <p className="text-[var(--j-muted)]">Matching graph entities and provenance appear here.</p>
                  ) : (
                    graphHits.map((g, i) => (
                      <div key={i} className="p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] space-y-1">
                        <div className="font-mono text-[var(--j-cyan)] truncate">{g.label || g.name || g.id}</div>
                        {g.file_path && <div className="font-mono text-[10px] text-[var(--j-muted)] truncate">{g.file_path}</div>}
                        {g.kind && <StatusPill tone="neutral">{g.kind}</StatusPill>}
                      </div>
                    ))
                  )}
                </div>
              </SurfacePanel>
            </div>
          </div>
        ) : tab === 'experience' ? (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <SurfacePanel
              title="Experience Timeline"
              subtitle={expSummary ? `Total recorded: ${expSummary.total_experiences ?? experiences.length}` : 'Persisted task outcomes, corrections, and conventions'}
            >
              <div className="space-y-3">
                <div className="p-3 rounded-lg bg-[var(--j-rail)] border border-[var(--j-border)] space-y-2">
                  <div className="flex gap-2">
                    <select
                      value={expKind}
                      onChange={(e) => setExpKind(e.target.value as typeof expKind)}
                      aria-label="Experience kind"
                      className="px-2 py-1.5 rounded bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                    >
                      <option value="decision">Decision</option>
                      <option value="correction">Correction</option>
                      <option value="convention">Convention</option>
                      <option value="outcome">Outcome</option>
                      <option value="error_pattern">Error pattern</option>
                    </select>
                    <input
                      value={expSubject}
                      onChange={(e) => setExpSubject(e.target.value)}
                      placeholder="Subject..."
                      className="flex-1 px-2.5 py-1.5 rounded bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                    />
                  </div>
                  <div className="flex gap-2">
                    <input
                      value={expSummaryText}
                      onChange={(e) => setExpSummaryText(e.target.value)}
                      placeholder="Lesson learned or rule to remember..."
                      className="flex-1 px-2.5 py-1.5 rounded bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                    />
                    <ActionButton size="xs" variant="primary" onClick={() => void handleRecordExperience()}>
                      Record
                    </ActionButton>
                  </div>
                </div>

                <div className="space-y-2 max-h-96 overflow-y-auto">
                  {experiences.length === 0 ? (
                    <EmptyState title="No experience entries yet" description="Record architectural decisions or user corrections above." />
                  ) : (
                    experiences.map((e) => (
                      <div key={e.id} className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs space-y-1">
                        <div className="flex justify-between items-center">
                          <StatusPill tone={e.outcome === 'failed' ? 'danger' : 'info'}>{e.kind}</StatusPill>
                          <span className="font-mono text-[10px] text-[var(--j-muted)]">{e.outcome}</span>
                        </div>
                        <div className="font-medium text-[var(--j-ice)]">{e.subject}</div>
                        <div className="text-[var(--j-slate)]">{e.summary}</div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </SurfacePanel>

            <SurfacePanel title="Time-Travel Memory Snapshots" subtitle="Versioned checkpoints for deterministic memory restore">
              <div className="space-y-3">
                <div className="flex gap-2">
                  <input
                    value={snapLabel}
                    onChange={(e) => setSnapLabel(e.target.value)}
                    aria-label="Snapshot label"
                    className="flex-1 px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                  />
                  <ActionButton variant="primary" onClick={() => void handleCreateSnapshot()}>
                    Create Snapshot
                  </ActionButton>
                </div>
                <div className="space-y-2 max-h-96 overflow-y-auto">
                  {snapshots.length === 0 ? (
                    <EmptyState title="No snapshots saved" description="Create a checkpoint before major consolidation or experiments." />
                  ) : (
                    snapshots.map((s) => (
                      <div
                        key={s.id}
                        className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] flex items-center justify-between text-xs"
                      >
                        <div>
                          <div className="font-medium text-[var(--j-ice)]">
                            v{s.version} — {s.label}
                          </div>
                          <div className="font-mono text-[10px] text-[var(--j-muted)]">{s.node_count} nodes</div>
                        </div>
                        <ActionButton size="xs" variant="secondary" onClick={() => void handleRestoreSnapshot(s.id)}>
                          Restore
                        </ActionButton>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </SurfacePanel>
          </div>
        ) : (
          <SurfacePanel
            className="max-w-2xl"
            title="Opt-In Personal Digital Twin"
            subtitle="Explicit user-editable preferences and working conventions — never inferred covertly"
            action={
              <ActionButton
                variant={twin?.opt_in_enabled ? 'success' : 'secondary'}
                onClick={() => void handleUpdateTwin(true)}
              >
                <UserCheck size={13} />
                {twin?.opt_in_enabled ? 'Opt-In Enabled' : 'Enable Opt-In'}
              </ActionButton>
            }
          >
            <div className="space-y-4 text-xs">
              <div className="flex gap-2">
                <input
                  value={twinName}
                  onChange={(e) => setTwinName(e.target.value)}
                  placeholder="Preferred operator display name"
                  aria-label="Digital twin display name"
                  className="flex-1 px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                />
                <ActionButton variant="primary" onClick={() => void handleUpdateTwin(false)}>
                  Save Profile
                </ActionButton>
              </div>
              <div className="rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] p-3 space-y-2">
                <div className="flex justify-between">
                  <span className="text-[var(--j-slate)]">Consent status</span>
                  <StatusPill tone={twin?.opt_in_enabled ? 'success' : 'neutral'}>
                    {twin?.opt_in_enabled ? 'Active (Opted In)' : 'Disabled'}
                  </StatusPill>
                </div>
                <div className="flex justify-between">
                  <span className="text-[var(--j-slate)]">Display name</span>
                  <span className="font-mono text-[var(--j-ice)]">{twin?.display_name || 'Not set'}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-[var(--j-slate)]">Configured routines</span>
                  <span className="font-mono tabular-nums">{(twin?.routines || []).length}</span>
                </div>
              </div>
            </div>
          </SurfacePanel>
        )}
      </div>
    </AppShell>
  );
}

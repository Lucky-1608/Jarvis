import { useEffect, useState } from 'react';
import { Brain, Clock, Download, Network, Plus, Search, Sparkles, Trash2, UserCheck } from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { PageHeader } from '../components/ui/PageHeader';
import { StatusPill, SurfaceCard, TabBar } from '../components/ui/WorkspacePrimitives';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';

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
  const [newContent, setNewContent] = useState('');
  const [newCategory, setNewCategory] = useState('semantic');

  // Knowledge Graph
  const [projects, setProjects] = useState<string[]>([]);
  const [activeProj, setActiveProj] = useState('');
  const [graphQuery, setGraphQuery] = useState('');
  const [graphHits, setGraphHits] = useState<any[]>([]);

  // Experience & Time-Travel
  const [experiences, setExperiences] = useState<any[]>([]);
  const [snapshots, setSnapshots] = useState<any[]>([]);
  const [snapLabel, setSnapLabel] = useState('Manual Checkpoint');

  // Digital Twin
  const [twin, setTwin] = useState<any>(null);

  const loadAll = async () => {
    const [mRes, sRes, gRes, eRes, snRes, tRes] = await Promise.all([
      api.get('/api/memory/recent?limit=40'),
      api.get('/api/memory/stats'),
      api.get('/api/graph/projects'),
      api.get('/api/memory/experience?limit=30'),
      api.get('/api/memory/snapshots'),
      api.get('/api/memory/digital-twin'),
    ]);
    if (mRes.ok) setMemories(mRes.data.results || []);
    if (sRes.ok) setStats(sRes.data);
    if (gRes.ok) {
      const ps = gRes.data.projects || [];
      setProjects(ps);
      if (!activeProj && ps.length > 0) setActiveProj(ps[0]);
    }
    if (eRes.ok) setExperiences(eRes.data.experiences || []);
    if (snRes.ok) setSnapshots(snRes.data.snapshots || []);
    if (tRes.ok) setTwin(tRes.data);
  };

  useEffect(() => {
    loadAll().catch(() => {});
  }, []);

  const handleSearch = async () => {
    if (!searchQuery.trim()) return loadAll();
    const res = await api.get(`/api/memory/search?query=${encodeURIComponent(searchQuery.trim())}&limit=30`);
    if (res.ok) setMemories(res.data.results || []);
  };

  const handleAdd = async () => {
    if (!newContent.trim()) return;
    const res = await api.post('/api/memory', { content: newContent.trim(), category: newCategory });
    if (res.ok) {
      setNewContent('');
      toast({ title: 'Memory Stored' });
      await loadAll();
    } else {
      toast({ title: 'Blocked', description: res.detail, variant: 'destructive' });
    }
  };

  const handleExport = async () => {
    const res = await api.get('/api/memory/export?format=json');
    if (res.ok) {
      const blob = new Blob([JSON.stringify(res.data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `jarvis-memory-export.json`;
      a.click();
      URL.revokeObjectURL(url);
    }
  };

  const handleGraphQuery = async () => {
    if (!activeProj || !graphQuery.trim()) return;
    const res = await api.get(
      `/api/graph/query?project_name=${encodeURIComponent(activeProj)}&q=${encodeURIComponent(graphQuery.trim())}`
    );
    if (res.ok) setGraphHits(res.data.results || []);
  };

  const handleCreateSnapshot = async () => {
    const res = await api.post('/api/memory/snapshots', { label: snapLabel });
    if (res.ok) {
      toast({ title: 'Snapshot Saved', description: `v${res.data.version} (${res.data.node_count} nodes)` });
      await loadAll();
    }
  };

  const handleRestoreSnapshot = async (id: string) => {
    const res = await api.post(`/api/memory/snapshots/${id}/restore`, {});
    if (res.ok) {
      toast({ title: 'Snapshot Restored', description: `Restored ${res.data.restored_count} entries.` });
      await loadAll();
    }
  };

  const handleToggleTwin = async () => {
    if (!twin) return;
    const res = await api.put('/api/memory/digital-twin', {
      opt_in_enabled: !twin.opt_in_enabled,
      display_name: twin.display_name,
    });
    if (res.ok) setTwin(res.data);
  };

  return (
    <AppShell
      title="Memory & Knowledge Graph"
      subtitle="Scoped Hybrid Memory, Graphify Explorer, Experience Timeline, Time-Travel & Digital Twin"
      actions={
        <TabBar
          tabs={[
            { id: 'explorer', label: 'Memory Explorer', count: stats?.total ?? memories.length },
            { id: 'graph', label: 'Knowledge Graph', count: projects.length },
            { id: 'experience', label: 'Experience & Snapshots' },
            { id: 'twin', label: 'Digital Twin' },
          ]}
          active={tab}
          onChange={(id) => setTab(id as typeof tab)}
        />
      }
    >
      <div className="max-w-7xl mx-auto space-y-5">
        <PageHeader
          title="Cognitive Memory Platform"
          description="User-isolated 8-category vector/keyword memory with versioning, consolidation, knowledge graphs, and snapshots"
          actions={
            <button
              type="button"
              onClick={handleExport}
              className="px-3 py-1.5 rounded-lg bg-[#151821] border border-[#252936] text-xs flex items-center gap-1.5"
            >
              <Download size={13} /> Export JSON
            </button>
          }
        />

        {tab === 'explorer' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <SurfaceCard className="lg:col-span-4 space-y-3">
              <div className="text-xs font-medium flex items-center gap-1.5">
                <Plus size={14} className="text-[#5ed0f5]" /> Store Verified Memory
              </div>
              <select
                value={newCategory}
                onChange={(e) => setNewCategory(e.target.value)}
                className="w-full px-2.5 py-1.5 rounded bg-[#090b0f] border border-[#252936] text-xs"
              >
                {['semantic', 'preference', 'goal', 'project', 'episodic', 'procedural', 'working'].map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
              <textarea
                rows={4}
                value={newContent}
                onChange={(e) => setNewContent(e.target.value)}
                placeholder="Store a new user-approved memory..."
                className="w-full px-3 py-2 rounded bg-[#090b0f] border border-[#252936] text-xs"
              />
              <button
                type="button"
                onClick={handleAdd}
                className="w-full py-2 rounded-lg bg-[#5ed0f5] text-[#090b0f] font-medium text-xs"
              >
                Save Memory
              </button>
            </SurfaceCard>

            <SurfaceCard className="lg:col-span-8 space-y-3">
              <div className="flex gap-2">
                <input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Semantic + keyword hybrid memory search..."
                  className="flex-1 px-3 py-1.5 rounded bg-[#090b0f] border border-[#252936] text-xs"
                />
                <button
                  type="button"
                  onClick={handleSearch}
                  className="px-3 py-1.5 rounded bg-[#1c202b] border border-[#343949] text-xs flex items-center gap-1"
                >
                  <Search size={13} /> Search
                </button>
              </div>
              <div className="space-y-2 max-h-[460px] overflow-y-auto">
                {memories.map((m) => (
                  <div key={m.id} className="p-3 rounded-lg bg-[#101218] border border-[#252936] flex justify-between gap-3">
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <StatusPill tone="violet">{m.category}</StatusPill>
                        {m.score !== undefined && (
                          <span className="font-mono text-[10px] text-[#5ed0f5]">score {m.score}</span>
                        )}
                      </div>
                      <div className="text-xs text-[#f0f2f7]">{m.content}</div>
                    </div>
                    <button
                      type="button"
                      onClick={() => void api.delete(`/api/memory/${m.id}`).then(loadAll)}
                      className="text-[#666d7d] hover:text-[#e47b83] shrink-0"
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                ))}
              </div>
            </SurfaceCard>
          </div>
        )}

        {tab === 'graph' && (
          <SurfaceCard className="space-y-4">
            <div className="flex flex-wrap gap-2">
              <select
                value={activeProj}
                onChange={(e) => setActiveProj(e.target.value)}
                className="px-2.5 py-1.5 rounded bg-[#090b0f] border border-[#252936] text-xs font-mono"
              >
                {projects.length === 0 && <option value="">No Graphify projects loaded</option>}
                {projects.map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>
              <input
                value={graphQuery}
                onChange={(e) => setGraphQuery(e.target.value)}
                placeholder="Query Knowledge Graph entity..."
                className="flex-1 px-3 py-1.5 rounded bg-[#090b0f] border border-[#252936] text-xs"
              />
              <button
                type="button"
                onClick={handleGraphQuery}
                className="px-3.5 py-1.5 rounded bg-[#5ed0f5] text-[#090b0f] text-xs font-medium flex items-center gap-1"
              >
                <Network size={13} /> Query Graph
              </button>
            </div>
            <div className="space-y-2">
              {graphHits.map((g, i) => (
                <pre key={i} className="p-3 rounded bg-[#101218] border border-[#252936] font-mono text-[11px] overflow-x-auto">
                  {JSON.stringify(g, null, 2)}
                </pre>
              ))}
            </div>
          </SurfaceCard>
        )}

        {tab === 'experience' && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <SurfaceCard className="space-y-3">
              <div className="text-xs font-medium flex items-center gap-1.5">
                <Sparkles size={14} className="text-[#9b8afb]" /> Experience Engine Timeline
              </div>
              <div className="space-y-2 max-h-96 overflow-y-auto">
                {experiences.length === 0 ? (
                  <div className="text-xs text-[#666d7d]">No recorded experience items yet.</div>
                ) : (
                  experiences.map((e) => (
                    <div key={e.id} className="p-3 rounded-lg bg-[#101218] border border-[#252936] text-xs space-y-1">
                      <div className="flex justify-between">
                        <StatusPill tone={e.outcome === 'failed' ? 'danger' : 'info'}>{e.kind}</StatusPill>
                        <span className="font-mono text-[10px] text-[#666d7d]">{e.outcome}</span>
                      </div>
                      <div className="font-medium">{e.subject}</div>
                      <div className="text-[#9ea5b3]">{e.summary}</div>
                    </div>
                  ))
                )}
              </div>
            </SurfaceCard>

            <SurfaceCard className="space-y-3">
              <div className="text-xs font-medium flex items-center gap-1.5">
                <Clock size={14} className="text-[#5ed0f5]" /> Time-Travel Memory Snapshots
              </div>
              <div className="flex gap-2">
                <input
                  value={snapLabel}
                  onChange={(e) => setSnapLabel(e.target.value)}
                  className="flex-1 px-3 py-1.5 rounded bg-[#090b0f] border border-[#252936] text-xs"
                />
                <button
                  type="button"
                  onClick={handleCreateSnapshot}
                  className="px-3 py-1.5 rounded bg-[#5ed0f5] text-[#090b0f] text-xs font-medium"
                >
                  Create Snapshot
                </button>
              </div>
              <div className="space-y-2 max-h-80 overflow-y-auto">
                {snapshots.map((s) => (
                  <div key={s.id} className="p-3 rounded-lg bg-[#101218] border border-[#252936] flex items-center justify-between text-xs">
                    <div>
                      <div className="font-medium">
                        v{s.version} — {s.label}
                      </div>
                      <div className="font-mono text-[10px] text-[#666d7d]">{s.node_count} nodes</div>
                    </div>
                    <button
                      type="button"
                      onClick={() => void handleRestoreSnapshot(s.id)}
                      className="px-2.5 py-1 rounded bg-[#1c202b] border border-[#343949] text-xs"
                    >
                      Restore
                    </button>
                  </div>
                ))}
              </div>
            </SurfaceCard>
          </div>
        )}

        {tab === 'twin' && (
          <SurfaceCard className="space-y-4 max-w-2xl">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-sm font-medium">
                <UserCheck size={16} className="text-[#68c998]" /> Opt-In Personal Digital Twin
              </div>
              <button
                type="button"
                onClick={handleToggleTwin}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${
                  twin?.opt_in_enabled
                    ? 'bg-[#68c998]/15 text-[#68c998] border-[#68c998]'
                    : 'bg-[#1c202b] text-[#9ea5b3] border-[#343949]'
                }`}
              >
                {twin?.opt_in_enabled ? 'Opt-In Enabled' : 'Disabled (Opt-In)'}
              </button>
            </div>
            <p className="text-xs text-[#9ea5b3]">
              Stores explicit user-editable working hours, coding conventions, and routines. Never infers sensitive traits without consent.
            </p>
            <pre className="p-3 rounded bg-[#090b0f] border border-[#252936] font-mono text-xs overflow-x-auto">
              {JSON.stringify(twin, null, 2)}
            </pre>
          </SurfaceCard>
        )}
      </div>
    </AppShell>
  );
}

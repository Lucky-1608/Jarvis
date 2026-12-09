import { useEffect, useState } from 'react';
import { PageShell } from '../components/ui/PageShell';
import { PageHeader } from '../components/ui/PageHeader';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';
import { Brain, Edit3, Plus, Search, Shield, Trash2 } from 'lucide-react';

const CATEGORIES = [
  'All',
  'conversation',
  'preferences',
  'goals',
  'project',
  'episodic',
  'procedural',
  'semantic',
  'working',
];

export function MemoryPage() {
  const [memories, setMemories] = useState<any[]>([]);
  const [stats, setStats] = useState<any>(null);
  const [retention, setRetention] = useState<{ enabled: boolean }>({ enabled: true });
  const [category, setCategory] = useState('All');
  const [searchQuery, setSearchQuery] = useState('');
  const [newContent, setNewContent] = useState('');
  const [newCategory, setNewCategory] = useState('semantic');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [editContent, setEditContent] = useState('');

  const loadAll = async () => {
    const [mRes, sRes, rRes] = await Promise.all([
      api.get('/api/memory/recent?limit=40'),
      api.get('/api/memory/stats'),
      api.get('/api/memory/retention'),
    ]);
    if (mRes.ok) setMemories(mRes.data.results || []);
    if (sRes.ok) setStats(sRes.data);
    if (rRes.ok && typeof rRes.data?.retention_enabled === 'boolean') {
      setRetention({ enabled: rRes.data.retention_enabled });
    }
  };

  useEffect(() => {
    loadAll().catch(() => {});
  }, []);

  const handleSearch = async () => {
    if (!searchQuery.trim()) {
      loadAll().catch(() => {});
      return;
    }
    const res = await api.get(`/api/memory/search?query=${encodeURIComponent(searchQuery.trim())}&limit=30`);
    if (res.ok) setMemories(res.data.results || []);
  };

  const handleAdd = async () => {
    if (!newContent.trim()) return;
    const res = await api.post('/api/memory', { content: newContent.trim(), memory_type: newCategory });
    if (res.ok) {
      setNewContent('');
      toast({ title: 'Memory Stored', description: `Saved under ${newCategory}.` });
      loadAll().catch(() => {});
    } else {
      toast({ title: 'Memory Blocked / Error', description: res.detail, variant: 'destructive' });
    }
  };

  const handleToggleRetention = async () => {
    const next = !retention.enabled;
    const res = await api.put('/api/memory/retention', { retention_enabled: next });
    if (res.ok) {
      setRetention({ enabled: next });
      toast({ title: next ? 'Memory Retention Enabled' : 'Memory Retention Paused' });
    }
  };

  const handleUpdate = async () => {
    if (!selectedId) return;
    const res = await api.put(`/api/memory/${selectedId}`, { content: editContent });
    if (res.ok) {
      toast({ title: 'Updated', description: 'Memory synced.' });
      loadAll().catch(() => {});
    }
  };

  const handleDelete = async (id: string) => {
    const res = await api.delete(`/api/memory/${id}`);
    if (res.ok) {
      if (selectedId === id) setSelectedId(null);
      toast({ title: 'Deleted' });
      loadAll().catch(() => {});
    }
  };

  const filtered = memories.filter((m) => category === 'All' || (m.memory_type || m.category) === category);
  const selected = memories.find((m) => m.id === selectedId) || null;

  return (
    <PageShell>
      <PageHeader
        title="Memory Manager"
        description="User-scoped long-term memory across 8 categories with prompt-injection guards, editing, deletion, and retention controls"
        actions={
          <button
            onClick={handleToggleRetention}
            className={`px-3 py-1.5 rounded text-xs border flex items-center gap-1.5 ${
              retention.enabled
                ? 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300'
                : 'bg-amber-500/15 border-amber-500/40 text-amber-300'
            }`}
          >
            <Shield size={13} /> Retention: {retention.enabled ? 'ENABLED' : 'OPTED OUT'}
          </button>
        }
      />

      <div className="p-6 max-w-7xl mx-auto w-full flex flex-col gap-6">
        {/* Real category stats */}
        {stats && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
            <div className="p-3 rounded bg-black/35 border border-white/10">
              <div className="text-zinc-500">Total Stored Memories</div>
              <div className="text-xl font-mono text-[var(--accent-cyan)]">{stats.total_memories ?? memories.length}</div>
            </div>
            <div className="p-3 rounded bg-black/35 border border-white/10">
              <div className="text-zinc-500">Categories Active</div>
              <div className="text-xl font-mono text-white">{Object.keys(stats.by_category || stats.collections || {}).length}</div>
            </div>
            <div className="p-3 rounded bg-black/35 border border-white/10">
              <div className="text-zinc-500">Isolation Scope</div>
              <div className="text-sm font-mono text-emerald-300 mt-1">User + Org + Project</div>
            </div>
            <div className="p-3 rounded bg-black/35 border border-white/10">
              <div className="text-zinc-500">Untrusted Content Guard</div>
              <div className="text-sm font-mono text-emerald-300 mt-1">Active</div>
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 flex flex-col gap-4">
            {/* Add Memory */}
            <div className="p-3.5 rounded-lg bg-black/35 border border-white/10 flex flex-col md:flex-row gap-2 text-xs">
              <input
                value={newContent}
                onChange={(e) => setNewContent(e.target.value)}
                placeholder="Store a new user-approved memory..."
                className="flex-1 px-3 py-2 rounded bg-black/50 border border-white/15 text-white"
              />
              <select
                value={newCategory}
                onChange={(e) => setNewCategory(e.target.value)}
                className="px-2 py-2 rounded bg-black/50 border border-white/15 text-white"
              >
                {CATEGORIES.filter((c) => c !== 'All').map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
              <button onClick={handleAdd} className="px-3 py-2 rounded bg-[var(--accent-cyan)]/20 border border-[var(--accent-cyan)]/40 text-[var(--accent-cyan)] flex items-center gap-1">
                <Plus size={13} /> Save
              </button>
            </div>

            {/* Search & Category Filter */}
            <div className="flex gap-2">
              <div className="relative flex-1">
                <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-zinc-500" />
                <input
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && handleSearch()}
                  placeholder="Semantic + keyword memory search..."
                  className="w-full pl-9 pr-3 py-2 rounded bg-black/40 border border-white/15 text-xs text-white"
                />
              </div>
              <button onClick={handleSearch} className="px-3 py-2 rounded bg-white/10 text-xs text-white">Search</button>
            </div>

            <div className="flex gap-1.5 overflow-x-auto pb-1">
              {CATEGORIES.map((c) => (
                <button
                  key={c}
                  onClick={() => setCategory(c)}
                  className={`px-2.5 py-1 rounded-full text-xs capitalize border ${
                    category === c ? 'bg-white/15 border-white/25 text-white' : 'border-transparent text-zinc-400'
                  }`}
                >
                  {c}
                </button>
              ))}
            </div>

            <div className="flex flex-col gap-2 max-h-[480px] overflow-y-auto">
              {filtered.length === 0 ? (
                <p className="text-xs text-zinc-500 p-4 text-center">No memories in this category.</p>
              ) : (
                filtered.map((m) => (
                  <div
                    key={m.id}
                    onClick={() => {
                      setSelectedId(m.id);
                      setEditContent(m.content || '');
                    }}
                    className={`p-3 rounded-lg border cursor-pointer text-xs ${
                      selectedId === m.id ? 'bg-white/10 border-[var(--accent-cyan)]/50' : 'bg-black/35 border-white/10'
                    }`}
                  >
                    <div className="flex justify-between mb-1">
                      <span className="text-[10px] uppercase font-mono text-[var(--accent-cyan)]">
                        {m.memory_type || m.category || 'memory'}
                      </span>
                      <span className="text-[10px] text-zinc-500 font-mono">{m.id}</span>
                    </div>
                    <p className="text-zinc-200 line-clamp-2">{m.content}</p>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Inspector */}
          <div className="p-4 rounded-lg bg-black/35 border border-white/10 h-fit flex flex-col gap-3 text-xs">
            <h3 className="uppercase tracking-wider text-zinc-400 flex items-center gap-1.5">
              <Brain size={14} /> Memory Inspector
            </h3>
            {selected ? (
              <>
                <textarea
                  value={editContent}
                  onChange={(e) => setEditContent(e.target.value)}
                  rows={6}
                  className="w-full p-2.5 rounded bg-black/50 border border-white/15 text-zinc-200"
                />
                <div className="flex gap-2">
                  <button
                    onClick={handleUpdate}
                    className="flex-1 py-2 rounded bg-[var(--accent-cyan)]/20 border border-[var(--accent-cyan)]/40 text-[var(--accent-cyan)] flex items-center justify-center gap-1"
                  >
                    <Edit3 size={13} /> Save Edit
                  </button>
                  <button
                    onClick={() => handleDelete(selected.id)}
                    className="flex-1 py-2 rounded bg-red-500/20 border border-red-500/40 text-red-300 flex items-center justify-center gap-1"
                  >
                    <Trash2 size={13} /> Delete
                  </button>
                </div>
              </>
            ) : (
              <p className="text-zinc-500 py-8 text-center">Select a memory entry to inspect, edit, or delete.</p>
            )}
          </div>
        </div>
      </div>
    </PageShell>
  );
}

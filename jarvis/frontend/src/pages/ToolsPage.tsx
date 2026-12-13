import { useEffect, useMemo, useState } from 'react';
import { Link } from 'wouter';
import { Activity, BarChart3, Boxes, Headphones, Plug, Search, Sparkles, Wrench } from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import {
  ActionButton,
  EmptyState,
  StatusPill,
  SurfaceCard,
  SurfacePanel,
  TabBar,
  VirtualList,
} from '../components/ui/WorkspacePrimitives';
import { api } from '../lib/api';

export function ToolsPage() {
  const [tools, setTools] = useState<any[]>([]);
  const [executions, setExecutions] = useState<any[]>([]);
  const [mcpServers, setMcpServers] = useState<any[]>([]);
  const [plugins, setPlugins] = useState<any[]>([]);
  const [connectors, setConnectors] = useState<any[]>([]);
  const [activeTab, setActiveTab] = useState<'registry' | 'plugins' | 'connectors' | 'inspector'>(() => {
    const h = window.location.hash;
    if (h.includes('tab=plugins')) return 'plugins';
    if (h.includes('tab=connectors')) return 'connectors';
    return 'registry';
  });
  const [searchQuery, setSearchQuery] = useState('');
  const [riskFilter, setRiskFilter] = useState('all');

  const loadAll = async () => {
    const [tRes, eRes, mRes, pRes, cRes] = await Promise.all([
      api.get('/api/tools'),
      api.get('/api/tools/executions'),
      api.get('/api/tools/mcp'),
      api.get('/api/plugins'),
      api.get('/api/plugins/connectors'),
    ]);
    if (tRes.ok) setTools(tRes.data.tools || []);
    if (eRes.ok) setExecutions(eRes.data.executions || []);
    if (mRes.ok) setMcpServers(mRes.data.servers || []);
    if (pRes.ok) setPlugins(pRes.data.plugins || []);
    if (cRes.ok) setConnectors(cRes.data.connectors || []);
  };

  useEffect(() => {
    void loadAll();
  }, []);

  useEffect(() => {
    const onHash = () => {
      if (window.location.hash.includes('tab=plugins')) setActiveTab('plugins');
      else if (window.location.hash.includes('tab=connectors')) setActiveTab('connectors');
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  const filteredTools = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return tools.filter((t) => {
      const risk = t.effective_risk_level || t.risk_level || 'low';
      const riskOk = riskFilter === 'all' || risk === riskFilter;
      const qOk =
        !q ||
        String(t.name || '').toLowerCase().includes(q) ||
        String(t.description || '').toLowerCase().includes(q);
      return riskOk && qOk;
    });
  }, [tools, searchQuery, riskFilter]);

  const togglePlugin = async (id: string, enabled: boolean) => {
    await api.post(`/api/plugins/${id}/${enabled ? 'disable' : 'enable'}`, {});
    await loadAll();
  };

  return (
    <AppShell
      title="Tools & Ecosystem"
      subtitle="Tool registry, versioned plugin catalog, external integration status & MCP servers"
      subbar={
        <TabBar
          tabs={[
            { id: 'registry', label: 'Tool Registry', count: tools.length },
            { id: 'plugins', label: 'Plugin Catalog', count: plugins.length },
            { id: 'connectors', label: 'Integration Center', count: connectors.length },
            { id: 'inspector', label: 'Executions', count: executions.length },
          ]}
          active={activeTab}
          onChange={(id) => setActiveTab(id as typeof activeTab)}
        />
      }
    >
      <div className="max-w-7xl mx-auto space-y-5">
        {activeTab === 'registry' && (
          <SurfacePanel
            title="Schema-Validated Tool Registry"
            subtitle="Every tool call is risk-classified and evaluated through PolicyEngine"
            action={
              <div className="flex flex-wrap items-center gap-2">
                <div className="flex items-center gap-1.5 bg-[var(--j-canvas)] border border-[var(--j-border)] rounded-lg px-2.5 py-1">
                  <Search size={13} className="text-[var(--j-muted)]" />
                  <input
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    placeholder="Search tools..."
                    aria-label="Search registered tools"
                    className="bg-transparent text-xs text-[var(--j-ice)] focus:outline-none w-40"
                  />
                </div>
                <select
                  value={riskFilter}
                  onChange={(e) => setRiskFilter(e.target.value)}
                  aria-label="Filter by risk level"
                  className="px-2.5 py-1 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                >
                  <option value="all">All risks</option>
                  <option value="low">Low risk</option>
                  <option value="medium">Medium risk</option>
                  <option value="high">High risk</option>
                </select>
              </div>
            }
            noPadding
          >
            <VirtualList
              items={filteredTools}
              itemHeight={64}
              height={490}
              empty={<div className="p-6"><EmptyState title="No tools match filter" description="Adjust your search or risk filter." /></div>}
              renderItem={(t) => {
                const risk = t.effective_risk_level || t.risk_level || 'low';
                return (
                  <div className="px-4 py-3 border-b border-[var(--j-border)]/70 flex items-start justify-between gap-4 hover:bg-[var(--j-interactive)]/35">
                    <div className="min-w-0">
                      <div className="font-mono text-xs font-medium text-[var(--j-cyan)] flex items-center gap-1.5">
                        <Wrench size={12} className="shrink-0" />
                        <span className="truncate">{t.name}</span>
                      </div>
                      <p className="text-xs text-[var(--j-slate)] line-clamp-1 mt-0.5">{t.description}</p>
                    </div>
                    <StatusPill tone={risk === 'high' ? 'danger' : risk === 'medium' ? 'warning' : 'success'}>
                      {risk}
                    </StatusPill>
                  </div>
                );
              }}
            />
          </SurfacePanel>
        )}

        {activeTab === 'plugins' && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {plugins.map((p) => (
              <SurfaceCard key={p.plugin_id} className="flex flex-col justify-between gap-3">
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-1.5 font-medium text-xs text-[var(--j-ice)]">
                      <Boxes size={14} className="text-[var(--j-violet)]" /> {p.name}
                    </span>
                    <StatusPill tone={p.enabled ? 'success' : 'neutral'} dot>
                      v{p.version}
                    </StatusPill>
                  </div>
                  <p className="text-xs text-[var(--j-slate)] leading-relaxed">{p.description}</p>
                </div>
                <div className="flex justify-between items-center pt-2 border-t border-[var(--j-border)]">
                  <span className="font-mono text-[10px] text-[var(--j-muted)]">SDK {p.sdk_version}</span>
                  <ActionButton size="xs" variant="secondary" onClick={() => void togglePlugin(p.plugin_id, p.enabled)}>
                    {p.enabled ? 'Disable' : 'Enable'}
                  </ActionButton>
                </div>
              </SurfaceCard>
            ))}
          </div>
        )}

        {activeTab === 'connectors' && (
          <div className="space-y-5">
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
              {connectors.map((c) => (
                <SurfaceCard key={c.id} className="space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-medium text-[var(--j-ice)] flex items-center gap-1.5">
                      <Plug size={13} className="text-[var(--j-cyan)]" /> {c.name}
                    </span>
                    <StatusPill tone={c.configured ? 'success' : 'warning'} dot>
                      {c.status}
                    </StatusPill>
                  </div>
                  <div className="font-mono text-[10.5px] text-[var(--j-muted)]">Requires: {c.required_env}</div>
                </SurfaceCard>
              ))}
            </div>

            <SurfacePanel title={`Registered MCP Servers (${mcpServers.length})`}>
              {mcpServers.length === 0 ? (
                <p className="text-xs text-[var(--j-muted)]">No external MCP servers registered.</p>
              ) : (
                <pre className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] font-mono text-[11px] overflow-x-auto text-[var(--j-slate)]">
                  {JSON.stringify(mcpServers, null, 2)}
                </pre>
              )}
            </SurfacePanel>

            {/* Quick access to specialized domain suites */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
              <Link href="/analytics" className="block">
                <SurfaceCard className="hover:border-[var(--j-cyan)]/40 transition-colors">
                  <div className="flex items-center gap-2 text-xs font-semibold text-[var(--j-ice)]">
                    <BarChart3 size={14} className="text-[var(--j-cyan)]" /> Analytics Studio
                  </div>
                  <p className="text-xs text-[var(--j-slate)] mt-1">Read-only CSV & SQL analytics with Recharts.</p>
                </SurfaceCard>
              </Link>
              <Link href="/support" className="block">
                <SurfaceCard className="hover:border-[var(--j-cyan)]/40 transition-colors">
                  <div className="flex items-center gap-2 text-xs font-semibold text-[var(--j-ice)]">
                    <Headphones size={14} className="text-[var(--j-cyan)]" /> Customer Operations
                  </div>
                  <p className="text-xs text-[var(--j-slate)] mt-1">Policy-grounded support desk and lead qualification.</p>
                </SurfaceCard>
              </Link>
              <Link href="/multimodal" className="block">
                <SurfaceCard className="hover:border-[var(--j-cyan)]/40 transition-colors">
                  <div className="flex items-center gap-2 text-xs font-semibold text-[var(--j-ice)]">
                    <Sparkles size={14} className="text-[var(--j-cyan)]" /> Multimodal Hub
                  </div>
                  <p className="text-xs text-[var(--j-slate)] mt-1">Opt-in sensor ingestion and editable understanding.</p>
                </SurfaceCard>
              </Link>
            </div>
          </div>
        )}

        {activeTab === 'inspector' && (
          <SurfacePanel title={`Tool Execution History (${executions.length})`}>
            {executions.length === 0 ? (
              <EmptyState title="No tool executions recorded" description="Protected tool calls will appear here with redacted arguments." />
            ) : (
              <div className="space-y-2 max-h-[520px] overflow-y-auto">
                {executions.map((ex) => (
                  <div
                    key={ex.id}
                    className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <div className="font-mono text-[var(--j-cyan)] flex items-center gap-1.5">
                        <Activity size={12} /> {ex.tool_name}
                      </div>
                      <div className="text-[11px] font-mono text-[var(--j-muted)] truncate mt-0.5">
                        {JSON.stringify(ex.redacted_args)}
                      </div>
                    </div>
                    <StatusPill tone={ex.status === 'success' ? 'success' : 'danger'}>{ex.status}</StatusPill>
                  </div>
                ))}
              </div>
            )}
          </SurfacePanel>
        )}
      </div>
    </AppShell>
  );
}

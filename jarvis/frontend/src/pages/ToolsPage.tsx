import { useEffect, useState } from 'react';
import { Activity, Boxes, Plug, Search, Wrench } from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { PageHeader } from '../components/ui/PageHeader';
import { StatusPill, SurfaceCard, TabBar } from '../components/ui/WorkspacePrimitives';
import { api } from '../lib/api';

export function ToolsPage() {
  const [tools, setTools] = useState<any[]>([]);
  const [executions, setExecutions] = useState<any[]>([]);
  const [mcpServers, setMcpServers] = useState<any[]>([]);
  const [plugins, setPlugins] = useState<any[]>([]);
  const [connectors, setConnectors] = useState<any[]>([]);
  const [activeTab, setActiveTab] = useState<'registry' | 'plugins' | 'connectors' | 'inspector'>(() =>
    window.location.hash.includes('tab=plugins') ? 'plugins' : 'registry'
  );
  const [searchQuery, setSearchQuery] = useState('');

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
    loadAll().catch(() => {});
  }, []);

  const q = searchQuery.trim().toLowerCase();
  const filteredTools = tools.filter(
    (t) => !q || t.name.toLowerCase().includes(q) || t.description.toLowerCase().includes(q)
  );

  const togglePlugin = async (id: string, enabled: boolean) => {
    await api.post(`/api/plugins/${id}/${enabled ? 'disable' : 'enable'}`, {});
    await loadAll();
  };

  return (
    <AppShell
      title="Tools, Plugins & Integrations"
      subtitle="Tool Registry, Versioned Plugin SDK Catalog, Honest External Connectors & MCP"
      actions={
        <TabBar
          tabs={[
            { id: 'registry', label: 'Tool Registry', count: tools.length },
            { id: 'plugins', label: 'Plugin Catalog', count: plugins.length },
            { id: 'connectors', label: 'Integrations', count: connectors.length },
            { id: 'inspector', label: 'Executions', count: executions.length },
          ]}
          active={activeTab}
          onChange={(id) => setActiveTab(id as typeof activeTab)}
        />
      }
    >
      <div className="max-w-7xl mx-auto space-y-5">
        <PageHeader
          title="Tool & Integration Platform"
          description="Schema-validated tool gateway, versioned plugin manifests, MCP servers, and live connector readiness"
        />

        {activeTab === 'registry' && (
          <SurfaceCard className="space-y-4">
            <div className="flex items-center gap-2 bg-[#090b0f] border border-[#252936] rounded-lg px-3 py-2">
              <Search size={14} className="text-[#666d7d]" />
              <input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search registered tools..."
                className="flex-1 bg-transparent text-xs text-[#f0f2f7] focus:outline-none"
              />
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3 max-h-[520px] overflow-y-auto">
              {filteredTools.map((t) => (
                <div key={t.name} className="p-3 rounded-lg bg-[#101218] border border-[#252936] space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-medium text-[#5ed0f5] truncate flex items-center gap-1">
                      <Wrench size={11} /> {t.name}
                    </span>
                    <StatusPill tone={t.effective_risk_level === 'high' ? 'danger' : t.effective_risk_level === 'medium' ? 'warning' : 'success'}>
                      {t.effective_risk_level || t.risk_level || 'low'}
                    </StatusPill>
                  </div>
                  <p className="text-[11px] text-[#9ea5b3] line-clamp-2">{t.description}</p>
                </div>
              ))}
            </div>
          </SurfaceCard>
        )}

        {activeTab === 'plugins' && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {plugins.map((p) => (
              <SurfaceCard key={p.plugin_id} className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-1.5 font-medium text-xs">
                    <Boxes size={14} className="text-[#9b8afb]" /> {p.name}
                  </div>
                  <StatusPill tone={p.enabled ? 'success' : 'neutral'}>
                    v{p.version} · {p.enabled ? 'Enabled' : 'Disabled'}
                  </StatusPill>
                </div>
                <p className="text-[11px] text-[#666d7d]">{p.description}</p>
                <div className="flex justify-between items-center pt-1">
                  <span className="font-mono text-[10px] text-[#666d7d]">SDK {p.sdk_version}</span>
                  <button
                    type="button"
                    onClick={() => void togglePlugin(p.plugin_id, p.enabled)}
                    className="px-2.5 py-1 rounded bg-[#1c202b] border border-[#343949] text-[11px]"
                  >
                    {p.enabled ? 'Disable' : 'Enable'}
                  </button>
                </div>
              </SurfaceCard>
            ))}
          </div>
        )}

        {activeTab === 'connectors' && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
              {connectors.map((c) => (
                <SurfaceCard key={c.id} className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-medium flex items-center gap-1.5">
                      <Plug size={13} className="text-[#5ed0f5]" /> {c.name}
                    </span>
                    <StatusPill tone={c.configured ? 'success' : 'warning'}>
                      {c.status}
                    </StatusPill>
                  </div>
                  <div className="font-mono text-[10px] text-[#666d7d]">Requires: {c.required_env}</div>
                </SurfaceCard>
              ))}
            </div>
            <SurfaceCard className="space-y-2">
              <div className="text-xs font-medium">Registered MCP Servers ({mcpServers.length})</div>
              <pre className="p-3 rounded bg-[#090b0f] border border-[#252936] font-mono text-[11px] overflow-x-auto">
                {JSON.stringify(mcpServers, null, 2)}
              </pre>
            </SurfaceCard>
          </div>
        )}

        {activeTab === 'inspector' && (
          <SurfaceCard className="space-y-2 max-h-[540px] overflow-y-auto">
            {executions.map((ex) => (
              <div key={ex.id} className="p-3 rounded-lg bg-[#101218] border border-[#252936] text-xs flex justify-between">
                <div>
                  <div className="font-mono text-[#5ed0f5] flex items-center gap-1.5">
                    <Activity size={12} /> {ex.tool_name}
                  </div>
                  <div className="text-[11px] text-[#666d7d] mt-0.5">{JSON.stringify(ex.redacted_args)}</div>
                </div>
                <StatusPill tone={ex.status === 'success' ? 'success' : 'danger'}>{ex.status}</StatusPill>
              </div>
            ))}
          </SurfaceCard>
        )}
      </div>
    </AppShell>
  );
}

import { useEffect, useState } from 'react';
import { PageShell } from '../components/ui/PageShell';
import { PageHeader } from '../components/ui/PageHeader';
import { api } from '../lib/api';
import { Activity, Plug, Search, ShieldAlert, TerminalSquare, Wrench } from 'lucide-react';

interface ToolParameter {
  name: string;
  type: string;
  description: string;
  required: boolean;
}

interface Tool {
  name: string;
  description: string;
  category: string;
  dangerous: boolean;
  risk_level?: string;
  side_effects?: string;
  parameters: ToolParameter[];
}

export function ToolsPage() {
  const [tools, setTools] = useState<Tool[]>([]);
  const [executions, setExecutions] = useState<any[]>([]);
  const [mcpServers, setMcpServers] = useState<any[]>([]);
  const [activeTab, setActiveTab] = useState<'registry' | 'inspector' | 'mcp'>('registry');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedTool, setSelectedTool] = useState<string | null>(null);
  const [filter, setFilter] = useState('All');

  const loadAll = async () => {
    const [tRes, eRes, mRes] = await Promise.all([
      api.get('/api/tools'),
      api.get('/api/tools/executions'),
      api.get('/api/tools/mcp'),
    ]);
    if (tRes.ok && tRes.data?.tools) setTools(tRes.data.tools);
    if (eRes.ok && eRes.data?.executions) setExecutions(eRes.data.executions);
    if (mRes.ok && mRes.data?.servers) setMcpServers(mRes.data.servers);
  };

  useEffect(() => {
    loadAll().catch(() => {});
  }, []);

  const activeTool = tools.find((t) => t.name === selectedTool) || null;
  const categories = ['All', ...Array.from(new Set(tools.map((t) => t.category)))];
  const q = searchQuery.trim().toLowerCase();
  const filteredTools = tools.filter(
    (t) =>
      (filter === 'All' || t.category === filter) &&
      (!q || t.name.toLowerCase().includes(q) || t.description.toLowerCase().includes(q)),
  );

  return (
    <PageShell>
      <PageHeader
        title="Integration Hub"
        description="Universal tool gateway, schema inspection, MCP servers, and live redacted tool execution audit"
        actions={
          <div className="flex gap-1 bg-white/5 p-1 rounded-lg text-xs">
            <button
              onClick={() => setActiveTab('registry')}
              className={`px-3 py-1.5 rounded flex items-center gap-1.5 ${activeTab === 'registry' ? 'bg-[var(--accent-cyan)]/20 text-[var(--accent-cyan)]' : 'text-zinc-400'}`}
            >
              <Wrench size={13} /> Tools ({tools.length})
            </button>
            <button
              onClick={() => setActiveTab('inspector')}
              className={`px-3 py-1.5 rounded flex items-center gap-1.5 ${activeTab === 'inspector' ? 'bg-[var(--accent-cyan)]/20 text-[var(--accent-cyan)]' : 'text-zinc-400'}`}
            >
              <Activity size={13} /> Execution Inspector ({executions.length})
            </button>
            <button
              onClick={() => setActiveTab('mcp')}
              className={`px-3 py-1.5 rounded flex items-center gap-1.5 ${activeTab === 'mcp' ? 'bg-[var(--accent-cyan)]/20 text-[var(--accent-cyan)]' : 'text-zinc-400'}`}
            >
              <Plug size={13} /> MCP ({mcpServers.length})
            </button>
          </div>
        }
      />

      {activeTab === 'registry' && (
        <div className="flex-1 flex flex-col xl:flex-row p-6 gap-6 max-w-7xl mx-auto w-full">
          <div className="w-full xl:w-[62%] flex flex-col gap-4">
            <div className="relative">
              <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-zinc-500" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search registered tools by name or description..."
                className="w-full bg-black/40 border border-white/15 rounded-md py-2 pl-9 pr-4 text-xs text-white focus:border-[var(--accent-cyan)] outline-none"
              />
            </div>

            <div className="flex gap-2 overflow-x-auto pb-1">
              {categories.map((c) => (
                <button
                  key={c}
                  onClick={() => setFilter(c)}
                  className={`px-3 py-1 rounded-full text-xs capitalize border ${
                    filter === c
                      ? 'bg-white/15 border-white/25 text-white'
                      : 'border-transparent text-zinc-400 hover:bg-white/5'
                  }`}
                >
                  {c}
                </button>
              ))}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 max-h-[580px] overflow-y-auto pr-1">
              {filteredTools.map((tool) => (
                <div
                  key={tool.name}
                  onClick={() => setSelectedTool(tool.name)}
                  className={`p-3.5 rounded-lg border cursor-pointer transition-colors ${
                    selectedTool === tool.name
                      ? 'bg-white/10 border-[var(--accent-cyan)]/50'
                      : 'bg-black/35 border-white/10 hover:border-white/20'
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <span className="font-mono text-xs text-white font-semibold truncate">{tool.name}</span>
                    <span
                      className={`text-[10px] uppercase px-1.5 py-0.5 rounded font-mono ${
                        tool.risk_level === 'prohibited' || tool.risk_level === 'high' || tool.dangerous
                          ? 'bg-red-500/20 text-red-300'
                          : tool.risk_level === 'medium'
                            ? 'bg-amber-500/20 text-amber-300'
                            : 'bg-emerald-500/15 text-emerald-300'
                      }`}
                    >
                      {tool.risk_level || (tool.dangerous ? 'high' : 'low')}
                    </span>
                  </div>
                  <p className="text-xs text-zinc-400 line-clamp-2">{tool.description}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="w-full xl:w-[38%] p-5 rounded-lg bg-black/35 border border-white/10 h-fit">
            {activeTool ? (
              <div className="flex flex-col gap-3 text-xs">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-mono text-[var(--accent-cyan)] font-bold">{activeTool.name}</h3>
                  {activeTool.dangerous && (
                    <span className="flex items-center gap-1 text-red-300">
                      <ShieldAlert size={13} /> Approval Gated
                    </span>
                  )}
                </div>
                <p className="text-zinc-300">{activeTool.description}</p>
                <div className="text-zinc-500">
                  Category: <span className="text-zinc-200">{activeTool.category}</span> • Side effects:{' '}
                  <span className="text-zinc-200">{activeTool.side_effects || 'declared'}</span>
                </div>
                <div className="border-t border-white/10 pt-3">
                  <div className="text-[10px] uppercase tracking-wider text-zinc-400 mb-2">JSON Schema Parameters</div>
                  {activeTool.parameters.length === 0 ? (
                    <p className="text-zinc-500">No parameters required.</p>
                  ) : (
                    <div className="flex flex-col gap-2">
                      {activeTool.parameters.map((p) => (
                        <div key={p.name} className="p-2 rounded bg-black/45 border border-white/5">
                          <div className="font-mono text-white">
                            {p.name} <span className="text-[var(--accent-cyan)]">({p.type})</span>{' '}
                            {p.required && <span className="text-amber-300">*</span>}
                          </div>
                          <div className="text-zinc-400 mt-0.5">{p.description}</div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <div className="flex flex-col items-center justify-center py-12 text-zinc-500 text-xs">
                <TerminalSquare size={32} className="mb-2 opacity-40" />
                Select a tool to inspect its schema, risk level, and permissions.
              </div>
            )}
          </div>
        </div>
      )}

      {activeTab === 'inspector' && (
        <div className="p-6 max-w-7xl mx-auto w-full">
          <div className="p-4 rounded-lg bg-black/35 border border-white/10 overflow-x-auto">
            <h3 className="text-xs uppercase tracking-wider text-zinc-400 mb-3">
              Live Tool Execution Inspector (Sensitive Arguments Redacted)
            </h3>
            {executions.length === 0 ? (
              <p className="text-xs text-zinc-500">No tool executions persisted yet.</p>
            ) : (
              <table className="w-full text-left text-xs font-mono">
                <thead>
                  <tr className="border-b border-white/10 text-zinc-400">
                    <th className="py-2 pr-3">Tool</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 pr-3">Duration</th>
                    <th className="py-2 pr-3">Redacted Args</th>
                    <th className="py-2 pr-3">Output / Error</th>
                  </tr>
                </thead>
                <tbody>
                  {executions.map((ex) => (
                    <tr key={ex.id} className="border-b border-white/5 text-zinc-200">
                      <td className="py-2 pr-3 text-[var(--accent-cyan)]">{ex.tool_name}</td>
                      <td className="py-2 pr-3">
                        <span className={ex.success ? 'text-green-400' : 'text-red-400'}>
                          {ex.status || (ex.success ? 'completed' : 'failed')}
                        </span>
                      </td>
                      <td className="py-2 pr-3">{ex.duration_ms ? `${Math.round(ex.duration_ms)}ms` : '—'}</td>
                      <td className="py-2 pr-3 max-w-xs truncate">{JSON.stringify(ex.arguments || {})}</td>
                      <td className="py-2 pr-3 max-w-xs truncate text-zinc-400">{ex.error || ex.output_preview || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      )}

      {activeTab === 'mcp' && (
        <div className="p-6 max-w-7xl mx-auto w-full">
          <div className="p-4 rounded-lg bg-black/35 border border-white/10 text-xs">
            <h3 className="uppercase tracking-wider text-zinc-400 mb-3">Registered MCP Servers</h3>
            {mcpServers.length === 0 ? (
              <p className="text-zinc-500">No external MCP servers currently connected. Register via MCPManager or POST /api/tools/mcp.</p>
            ) : (
              <pre className="p-3 rounded bg-black/60 text-zinc-200 overflow-x-auto">
                {JSON.stringify(mcpServers, null, 2)}
              </pre>
            )}
          </div>
        </div>
      )}
    </PageShell>
  );
}

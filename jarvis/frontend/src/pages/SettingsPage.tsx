import { useCallback, useEffect, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Box,
  CheckCircle2,
  Cpu,
  Database,
  Download,
  Key,
  Link as LinkIcon,
  MessageSquare,
  RefreshCw,
  Send,
  Server,
  Shield,
  Webhook,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import {
  ActionButton,
  EmptyState,
  MetricTile,
  StatusPill,
  SurfaceCard,
  SurfacePanel,
  TabBar,
} from '../components/ui/WorkspacePrimitives';
import { api, getBaseUrl } from '../lib/api';
import { useToast } from '../hooks/use-toast';
import { useUpdateStore } from '../store/updateStore';
import { UpdateService } from '../services/UpdateService';

export function SettingsPage() {
  const { toast } = useToast();
  const updateStore = useUpdateStore();

  const [activeTab, setActiveTab] = useState<'models' | 'providers' | 'integrations' | 'updates'>(() => {
    const h = window.location.hash;
    if (h.includes('tab=providers')) return 'providers';
    if (h.includes('tab=integrations')) return 'integrations';
    if (h.includes('tab=updates')) return 'updates';
    return 'models';
  });

  // Model Management state
  const [providerSummary, setProviderSummary] = useState<any>(null);
  const [discoveredModels, setDiscoveredModels] = useState<Record<string, Array<{ id: string; capability?: string }>>>({});
  const [providerHealth, setProviderHealth] = useState<Record<string, any>>({});
  const [budget, setBudget] = useState<any>(null);
  const [usage, setUsage] = useState<any[]>([]);
  const [probingHealth, setProbingHealth] = useState(false);

  // Provider Keys & Plugins state
  const [keys, setKeys] = useState({ opencode: '', nvidia: '', groq: '', gemini: '', jina: '' });
  const [plugins, setPlugins] = useState({
    github_token: '',
    homeassistant_url: '',
    eth_rpc_url: '',
    database_url: '',
  });
  const [system, setSystem] = useState({ ai_tool_selector_enabled: true });

  // Integrations state (no window.prompt!)
  const [integrations, setIntegrations] = useState<{
    google: { id: number; account_id: string; label?: string; scopes?: string; token_active?: boolean }[];
    notion: { id: number; account_id: string }[];
    github: { id: number; account_id: string }[];
    whatsapp: boolean;
    telegram: boolean;
  }>({ google: [], notion: [], github: [], whatsapp: false, telegram: false });
  const [waNumberInput, setWaNumberInput] = useState('');
  const [tgTokenInput, setTgTokenInput] = useState('');

  const loadAll = useCallback(async () => {
    const [pRes, dRes, bRes, uRes, kRes, iRes, plRes, sRes] = await Promise.all([
      api.get('/api/models/providers'),
      api.get('/api/models/discover'),
      api.get('/api/models/budget'),
      api.get('/api/models/usage?limit=25'),
      api.get('/api/settings/keys'),
      api.get('/api/settings/integrations'),
      api.get('/api/settings/plugins'),
      api.get('/api/settings/system'),
    ]);

    if (pRes.ok) setProviderSummary(pRes.data);
    if (dRes.ok) setDiscoveredModels(dRes.data.models || {});
    if (bRes.ok) setBudget(bRes.data);
    if (uRes.ok) setUsage(uRes.data.usage || []);
    if (kRes.ok && kRes.data) {
      setKeys({
        opencode: kRes.data.opencode || '',
        nvidia: kRes.data.nvidia || '',
        groq: kRes.data.groq || '',
        gemini: kRes.data.gemini || '',
        jina: kRes.data.jina || '',
      });
    }
    if (iRes.ok && iRes.data) setIntegrations(iRes.data);
    if (plRes.ok && plRes.data) setPlugins(plRes.data);
    if (sRes.ok && sRes.data) setSystem(sRes.data);
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    const onHash = () => {
      if (window.location.hash.includes('tab=providers')) setActiveTab('providers');
      else if (window.location.hash.includes('tab=models')) setActiveTab('models');
      else if (window.location.hash.includes('tab=integrations')) setActiveTab('integrations');
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  const probeProviderHealth = async () => {
    setProbingHealth(true);
    const res = await api.get('/api/models/health');
    setProbingHealth(false);
    if (res.ok) {
      setProviderHealth(res.data.providers || {});
      toast({ title: 'Provider health probed' });
    }
  };

  const handleUpdateKey = async (key: string, value: string) => {
    const res = await api.post('/api/settings/keys', { [key]: value });
    if (res.ok) toast({ title: 'API key saved', description: `${key} encrypted and stored.` });
    else toast({ title: 'Save failed', description: res.detail, variant: 'destructive' });
  };

  const handleUpdatePlugin = async (key: string, value: string) => {
    const res = await api.post('/api/settings/plugins', { [key]: value });
    if (res.ok) {
      toast({ title: 'Configuration saved', description: `Updated ${key}.` });
      await loadAll();
    } else {
      toast({ title: 'Update failed', description: res.detail, variant: 'destructive' });
    }
  };

  const handleSystemToggle = async () => {
    const next = !system.ai_tool_selector_enabled;
    setSystem({ ...system, ai_tool_selector_enabled: next });
    const res = await api.post('/api/settings/system', { ai_tool_selector_enabled: next });
    if (!res.ok) {
      setSystem({ ...system, ai_tool_selector_enabled: !next });
      toast({ title: 'Error', description: res.detail, variant: 'destructive' });
    }
  };

  const handleOAuthLogin = async (provider: string) => {
    const baseUrl = await getBaseUrl();
    let url = `${baseUrl}/api/oauth/login/${provider}`;
    if (url.startsWith('/')) url = `${window.location.origin}${url}`;
    window.open(url, `${provider}_oauth`);
  };

  const discoveredEntries = Object.entries(discoveredModels);

  return (
    <AppShell
      title="Models & Settings"
      subtitle="Model management, provider configuration, encrypted keys, OAuth integrations & updates"
      subbar={
        <TabBar
          tabs={[
            { id: 'models', label: 'Model Management' },
            { id: 'providers', label: 'Provider Config & Keys' },
            { id: 'integrations', label: 'Integrations' },
            { id: 'updates', label: 'App Updates' },
          ]}
          active={activeTab}
          onChange={(id) => setActiveTab(id as typeof activeTab)}
        />
      }
    >
      <div className="max-w-6xl mx-auto space-y-5">
        {activeTab === 'models' && (
          <div className="space-y-5">
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3.5">
              <MetricTile
                label="Primary Provider"
                value={providerSummary?.primary_provider || '—'}
                tone="cyan"
                icon={<Server size={14} />}
              />
              <MetricTile
                label="Fallback Chain"
                value={`${(providerSummary?.fallback_chain || []).length} providers`}
                meta={(providerSummary?.fallback_chain || []).slice(0, 3).join(', ') || 'None'}
                icon={<Cpu size={14} />}
              />
              <MetricTile
                label="Vision Model"
                value={providerSummary?.vision_provider || 'unconfigured'}
                meta={providerSummary?.vision_model || 'No vision model'}
                icon={<Activity size={14} />}
              />
              <MetricTile
                label="Daily Budget"
                value={
                  budget?.daily_cost_ceiling_usd
                    ? `$${Number(budget.daily_spend_usd || 0).toFixed(2)} / $${budget.daily_cost_ceiling_usd}`
                    : 'Free / Uncapped'
                }
                meta={budget?.budget_enforced ? 'Enforced in AIRouter' : 'Tracking active'}
                icon={<Shield size={14} />}
              />
            </div>

            <SurfacePanel
              title="Discovered Models & Live Provider Health"
              subtitle="Live capability catalog queried from configured local and cloud runtimes"
              action={
                <ActionButton size="xs" variant="primary" onClick={() => void probeProviderHealth()} disabled={probingHealth}>
                  <RefreshCw size={12} className={probingHealth ? 'animate-spin' : ''} />
                  {probingHealth ? 'Probing...' : 'Probe Health'}
                </ActionButton>
              }
            >
              {discoveredEntries.length === 0 ? (
                <EmptyState
                  title="No models discovered"
                  description="Configure a local Ollama instance or cloud provider API key in Provider Config & Keys."
                />
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                  {discoveredEntries.map(([provider, list]) => {
                    const health = providerHealth[provider];
                    return (
                      <SurfaceCard key={provider} className="space-y-2.5">
                        <div className="flex items-center justify-between">
                          <span className="font-mono text-xs font-semibold text-[var(--j-ice)]">{provider}</span>
                          {health ? (
                            <StatusPill tone={health.available ? 'success' : 'danger'} dot>
                              {health.available ? `${health.latency_ms}ms` : 'unreachable'}
                            </StatusPill>
                          ) : (
                            <StatusPill tone="neutral">{list.length} model(s)</StatusPill>
                          )}
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {list.slice(0, 10).map((m) => (
                            <span
                              key={m.id}
                              className="px-2 py-0.5 rounded bg-[var(--j-canvas)] border border-[var(--j-border)] font-mono text-[10.5px] text-[var(--j-slate)]"
                            >
                              {m.id}
                            </span>
                          ))}
                        </div>
                      </SurfaceCard>
                    );
                  })}
                </div>
              )}
            </SurfacePanel>

            <SurfacePanel title="Recent Model Usage" subtitle={`${usage.length} recorded requests`}>
              {usage.length === 0 ? (
                <p className="text-xs text-[var(--j-muted)]">Model token and latency records appear here after inference calls.</p>
              ) : (
                <div className="space-y-1.5 max-h-64 overflow-y-auto font-mono text-[11px]">
                  {usage.map((u) => (
                    <div
                      key={u.id}
                      className="flex flex-wrap items-center justify-between gap-2 p-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]"
                    >
                      <span className="text-[var(--j-cyan)]">
                        {u.provider} · {u.model}
                      </span>
                      <span className="text-[var(--j-slate)] tabular-nums">
                        {u.total_tokens} tok · {Math.round(u.latency_ms || 0)}ms
                      </span>
                      <StatusPill tone={u.success ? 'success' : 'danger'}>
                        {u.success ? 'ok' : u.error_code || 'error'}
                      </StatusPill>
                    </div>
                  ))}
                </div>
              )}
            </SurfacePanel>
          </div>
        )}

        {activeTab === 'providers' && (
          <div className="space-y-5">
            <SurfacePanel title="Core Runtime Behavior">
              <div className="flex items-center justify-between gap-4 p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]">
                <div>
                  <div className="text-xs font-semibold text-[var(--j-ice)]">Intelligent Tool Selector</div>
                  <p className="text-xs text-[var(--j-slate)] mt-0.5">
                    Dynamically narrows tool context per prompt to lower latency and token overhead.
                  </p>
                </div>
                <button
                  type="button"
                  role="switch"
                  aria-checked={system.ai_tool_selector_enabled}
                  onClick={() => void handleSystemToggle()}
                  className={`relative inline-flex h-6 w-11 items-center rounded-full transition-colors cursor-pointer ${
                    system.ai_tool_selector_enabled ? 'bg-[var(--j-cyan)]' : 'bg-[var(--j-border-strong)]'
                  }`}
                >
                  <span
                    className={`inline-block h-4 w-4 transform rounded-full bg-[#07090d] transition-transform ${
                      system.ai_tool_selector_enabled ? 'translate-x-6' : 'translate-x-1'
                    }`}
                  />
                </button>
              </div>
            </SurfacePanel>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              <SurfacePanel
                title="Provider API Keys"
                subtitle="Encrypted at rest using Fernet AES encryption"
                action={<Key size={14} className="text-[var(--j-cyan)]" />}
              >
                <div className="space-y-3">
                  {(
                    [
                      ['opencode', 'OpenCode', 'sk-...'],
                      ['nvidia', 'NVIDIA NIM', 'nvapi-...'],
                      ['groq', 'Groq', 'gsk-...'],
                      ['gemini', 'Google Gemini', 'AI...'],
                      ['jina', 'Jina AI', 'jina_...'],
                    ] as const
                  ).map(([field, label, placeholder]) => (
                    <div key={field} className="space-y-1">
                      <label htmlFor={`key-${field}`} className="text-[11px] text-[var(--j-slate)]">
                        {label}
                      </label>
                      <div className="flex gap-2">
                        <input
                          id={`key-${field}`}
                          type="password"
                          value={keys[field]}
                          onChange={(e) => setKeys({ ...keys, [field]: e.target.value })}
                          placeholder={placeholder}
                          className="flex-1 px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
                        />
                        <ActionButton size="xs" variant="secondary" onClick={() => void handleUpdateKey(field, keys[field])}>
                          Save
                        </ActionButton>
                      </div>
                    </div>
                  ))}
                </div>
              </SurfacePanel>

              <SurfacePanel
                title="Plugin & Service Endpoints"
                subtitle="External connector tokens and local service URLs"
                action={<Box size={14} className="text-[var(--j-violet)]" />}
              >
                <div className="space-y-3">
                  {(
                    [
                      ['database_url', 'Database URL', 'postgresql://...', Database],
                      ['github_token', 'GitHub Token', 'ghp_...', Webhook],
                      ['homeassistant_url', 'HomeAssistant URL', 'http://homeassistant.local:8123', Box],
                      ['eth_rpc_url', 'Ethereum RPC URL', 'https://...', LinkIcon],
                    ] as const
                  ).map(([field, label, placeholder]) => (
                    <div key={field} className="space-y-1">
                      <label htmlFor={`plug-${field}`} className="text-[11px] text-[var(--j-slate)]">
                        {label}
                      </label>
                      <div className="flex gap-2">
                        <input
                          id={`plug-${field}`}
                          type={field.includes('token') ? 'password' : 'text'}
                          value={plugins[field]}
                          onChange={(e) => setPlugins({ ...plugins, [field]: e.target.value })}
                          placeholder={placeholder}
                          className="flex-1 px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
                        />
                        <ActionButton size="xs" variant="secondary" onClick={() => void handleUpdatePlugin(field, plugins[field])}>
                          Save
                        </ActionButton>
                      </div>
                    </div>
                  ))}
                </div>
              </SurfacePanel>
            </div>
          </div>
        )}

        {activeTab === 'integrations' && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <SurfacePanel title="Google Workspace" subtitle="Gmail, Calendar, and Drive OAuth access">
              <div className="space-y-3 text-xs">
                {integrations.google.map((acc) => (
                  <div
                    key={acc.id}
                    className="p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] flex items-center justify-between gap-2"
                  >
                    <span className="font-medium text-[var(--j-ice)] truncate">{acc.account_id}</span>
                    <div className="flex items-center gap-1.5">
                      <StatusPill tone={acc.token_active ? 'success' : 'danger'}>
                        {acc.token_active ? 'Active' : 'Expired'}
                      </StatusPill>
                      <ActionButton
                        size="xs"
                        variant="ghost"
                        onClick={() => void api.post(`/api/oauth/google/${acc.account_id}/refresh`, {}).then(loadAll)}
                      >
                        Refresh
                      </ActionButton>
                      <ActionButton
                        size="xs"
                        variant="danger"
                        onClick={() => void api.delete(`/api/oauth/google/${acc.account_id}`).then(loadAll)}
                      >
                        Disconnect
                      </ActionButton>
                    </div>
                  </div>
                ))}
                <ActionButton variant="primary" onClick={() => void handleOAuthLogin('google')} className="w-full">
                  {integrations.google.length > 0 ? 'Add Another Google Account' : 'Connect Google Workspace'}
                </ActionButton>
              </div>
            </SurfacePanel>

            <SurfacePanel title="Notion & GitHub OAuth" subtitle="Workspace knowledge and repository automation">
              <div className="space-y-3 text-xs">
                <div className="flex items-center justify-between p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]">
                  <span>Notion ({integrations.notion.length} connected)</span>
                  <ActionButton size="xs" variant="secondary" onClick={() => void handleOAuthLogin('notion')}>
                    Connect Notion
                  </ActionButton>
                </div>
                <div className="flex items-center justify-between p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]">
                  <span>GitHub ({integrations.github.length} connected)</span>
                  <ActionButton size="xs" variant="secondary" onClick={() => void handleOAuthLogin('github')}>
                    Connect GitHub
                  </ActionButton>
                </div>
              </div>
            </SurfacePanel>

            <SurfacePanel
              title="WhatsApp Bridge"
              action={
                <StatusPill tone={integrations.whatsapp ? 'success' : 'neutral'} dot>
                  {integrations.whatsapp ? 'Configured' : 'Disconnected'}
                </StatusPill>
              }
            >
              <div className="space-y-2.5 text-xs">
                <div className="flex gap-2">
                  <input
                    value={waNumberInput}
                    onChange={(e) => setWaNumberInput(e.target.value)}
                    placeholder="Owner phone number (e.g. 15551234567)"
                    aria-label="WhatsApp owner phone number"
                    className="flex-1 px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] font-mono text-xs"
                  />
                  <ActionButton
                    size="xs"
                    variant="primary"
                    onClick={() => void handleUpdatePlugin('whatsapp_owner_number', waNumberInput)}
                  >
                    <MessageSquare size={12} /> Save
                  </ActionButton>
                </div>
                {integrations.whatsapp && (
                  <ActionButton
                    size="xs"
                    variant="danger"
                    onClick={() => void api.post('/api/whatsapp/reset').then(loadAll)}
                  >
                    Reset Session & Fresh QR
                  </ActionButton>
                )}
              </div>
            </SurfacePanel>

            <SurfacePanel
              title="Telegram Bot"
              action={
                <StatusPill tone={integrations.telegram ? 'success' : 'neutral'} dot>
                  {integrations.telegram ? 'Configured' : 'Disconnected'}
                </StatusPill>
              }
            >
              <div className="space-y-2.5 text-xs">
                <div className="flex gap-2">
                  <input
                    type="password"
                    value={tgTokenInput}
                    onChange={(e) => setTgTokenInput(e.target.value)}
                    placeholder="BotFather token..."
                    aria-label="Telegram bot token"
                    className="flex-1 px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] font-mono text-xs"
                  />
                  <ActionButton
                    size="xs"
                    variant="primary"
                    onClick={() => void handleUpdatePlugin('telegram_bot_token', tgTokenInput)}
                  >
                    <Send size={12} /> Save
                  </ActionButton>
                </div>
              </div>
            </SurfacePanel>
          </div>
        )}

        {activeTab === 'updates' && (
          <SurfacePanel
            title="Application Updates"
            subtitle="Release version verification and Tauri installer management"
            action={
              <ActionButton
                size="xs"
                variant="secondary"
                disabled={updateStore.isChecking}
                onClick={async () => {
                  const hasUpdate = await UpdateService.checkForUpdates(false);
                  if (!hasUpdate) {
                    toast({ title: 'Up to date', description: `Running v${updateStore.currentVersion}.` });
                  }
                }}
              >
                <RefreshCw size={12} className={updateStore.isChecking ? 'animate-spin' : ''} />
                Check for Updates
              </ActionButton>
            }
          >
            <div className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3.5">
                <MetricTile label="Installed Version" value={`v${updateStore.currentVersion}`} />
                <MetricTile label="Latest Release" value={`v${updateStore.latestVersion}`} tone="cyan" />
                <MetricTile
                  label="Status"
                  value={updateStore.updateAvailable ? 'Update Available' : 'Up to Date'}
                  tone={updateStore.updateAvailable ? 'warning' : 'success'}
                  icon={updateStore.updateAvailable ? <AlertTriangle size={14} /> : <CheckCircle2 size={14} />}
                />
              </div>
              {updateStore.updateAvailable && (
                <div className="flex gap-2">
                  <ActionButton
                    variant="primary"
                    onClick={() => UpdateService.startUpdateInstallation()}
                    disabled={updateStore.isUpdating}
                  >
                    <Download size={13} /> Install Update
                  </ActionButton>
                </div>
              )}
            </div>
          </SurfacePanel>
        )}
      </div>
    </AppShell>
  );
}

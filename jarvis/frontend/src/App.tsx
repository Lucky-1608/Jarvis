import { lazy, Suspense, useEffect, useState } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Toaster } from './components/ui/toaster';
import { TooltipProvider } from './components/ui/tooltip';
import { ErrorBoundary } from './components/ErrorBoundary';
import NotFound from './pages/not-found';
import { Route, Router as WouterRouter, Switch } from 'wouter';
import { Home } from './pages/Home';
import { CompanionService } from './services/CompanionService';
import {
  api,
  clearAuthSession,
  configuredNativeOrigin,
  nativeOrigin,
  getApiKey,
  getBaseUrl,
  getWebSocketTicket,
  isAuthenticated,
  resetBaseUrlCache,
  setAuthSession,
} from './lib/api';
import { Capacitor } from '@capacitor/core';
import { DeviceHands } from './lib/device-bridge';
import { UpdateService } from './services/UpdateService';
import { MandatoryUpdateModal } from './components/ui/MandatoryUpdateModal';
import { KeyRound, ShieldCheck, Terminal } from 'lucide-react';

// Code-split workspaces for fast initial load on integrated graphics
const ChatPage = lazy(() => import('./pages/ChatPage').then((m) => ({ default: m.ChatPage })));
const DesktopControlPage = lazy(() => import('./pages/DesktopControlPage').then((m) => ({ default: m.DesktopControlPage })));
const MemoryPage = lazy(() => import('./pages/MemoryPage').then((m) => ({ default: m.MemoryPage })));
const VisionPage = lazy(() => import('./pages/VisionPage').then((m) => ({ default: m.VisionPage })));
const VoicePage = lazy(() => import('./pages/VoicePage').then((m) => ({ default: m.VoicePage })));
const ToolsPage = lazy(() => import('./pages/ToolsPage').then((m) => ({ default: m.ToolsPage })));
const AgentsPage = lazy(() => import('./pages/AgentsPage').then((m) => ({ default: m.AgentsPage })));
const WorkflowsPage = lazy(() => import('./pages/WorkflowsPage').then((m) => ({ default: m.WorkflowsPage })));
const SettingsPage = lazy(() => import('./pages/SettingsPage').then((m) => ({ default: m.SettingsPage })));
const ResearchPage = lazy(() => import('./pages/ResearchPage').then((m) => ({ default: m.ResearchPage })));
const DeveloperPage = lazy(() => import('./pages/DeveloperPage').then((m) => ({ default: m.DeveloperPage })));
const PersonalPage = lazy(() => import('./pages/PersonalPage').then((m) => ({ default: m.PersonalPage })));
const SupportPage = lazy(() => import('./pages/SupportPage').then((m) => ({ default: m.SupportPage })));
const AnalyticsPage = lazy(() => import('./pages/AnalyticsPage').then((m) => ({ default: m.AnalyticsPage })));
const TrustPage = lazy(() => import('./pages/TrustPage').then((m) => ({ default: m.TrustPage })));
const MultimodalPage = lazy(() => import('./pages/MultimodalPage').then((m) => ({ default: m.MultimodalPage })));
const MonitorPage = lazy(() => import('./pages/MonitorPage').then((m) => ({ default: m.MonitorPage })));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      refetchOnWindowFocus: false,
      retry: 1,
    },
  },
});

function useHashLocation() {
  const [loc, setLoc] = useState(() => {
    const hash = window.location.hash.replace(/^#/, '') || '/';
    return hash.split('?')[0];
  });

  useEffect(() => {
    const handler = () => {
      const hash = window.location.hash.replace(/^#/, '') || '/';
      setLoc(hash.split('?')[0]);
    };
    window.addEventListener('hashchange', handler);
    return () => window.removeEventListener('hashchange', handler);
  }, []);

  const navigate = (to: string) => {
    window.location.hash = to;
  };
  return [loc, navigate] as [string, (to: string) => void];
}

function WorkspaceFallback() {
  return (
    <div
      role="status"
      aria-busy="true"
      className="flex flex-col items-center justify-center gap-3 h-screen bg-[var(--j-canvas)] text-[var(--j-slate)]"
    >
      <div className="w-6 h-6 rounded-full border-2 border-[var(--j-border-strong)] border-t-[var(--j-cyan)] animate-spin" />
      <span className="text-xs font-mono text-[var(--j-muted)]">Loading workspace...</span>
    </div>
  );
}

function Router() {
  return (
    <ErrorBoundary>
      <Suspense fallback={<WorkspaceFallback />}>
        <Switch>
          <Route path="/" component={Home} />
          <Route path="/chat" component={ChatPage} />
          <Route path="/desktop" component={DesktopControlPage} />
          <Route path="/agents" component={AgentsPage} />
          <Route path="/tools" component={ToolsPage} />
          <Route path="/workflows" component={WorkflowsPage} />
          <Route path="/research" component={ResearchPage} />
          <Route path="/developer" component={DeveloperPage} />
          <Route path="/personal" component={PersonalPage} />
          <Route path="/support" component={SupportPage} />
          <Route path="/analytics" component={AnalyticsPage} />
          <Route path="/trust" component={TrustPage} />
          <Route path="/multimodal" component={MultimodalPage} />
          <Route path="/monitor" component={MonitorPage} />
          <Route path="/memory" component={MemoryPage} />
          <Route path="/vision" component={VisionPage} />
          <Route path="/voice" component={VoicePage} />
          <Route path="/settings" component={SettingsPage} />
          <Route component={NotFound} />
        </Switch>
      </Suspense>
    </ErrorBoundary>
  );
}

function App() {
  const [authed, setAuthed] = useState<boolean>(() => isAuthenticated());
  const [skipAutoOwner, setSkipAutoOwner] = useState(false);
  const [authMode, setAuthMode] = useState<'login' | 'register' | 'apikey'>('login');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [apiKeyInput, setApiKeyInput] = useState('');
  const [authError, setAuthError] = useState('');
  const [authBusy, setAuthBusy] = useState(false);
  const [resolvedServer, setResolvedServer] = useState<string>('');
  const [serverReachable, setServerReachable] = useState<boolean | null>(null);
  const mobile = Capacitor.isNativePlatform();
  const origin = mobile ? configuredNativeOrigin() : '';
  const [server, setServer] = useState(origin);

  const probeServerAndSession = async (forceRefresh = false) => {
    if (mobile && !origin) return;
    if (forceRefresh) resetBaseUrlCache();
    try {
      const base = await getBaseUrl(forceRefresh);
      const displayBase = base || window.location.origin;
      setResolvedServer(displayBase);
      const health = await api.get('/api/health');
      setServerReachable(health.ok);
      if (health.ok && !mobile && !isAuthenticated() && !skipAutoOwner) {
        const me = await api.get<{
          auth_type?: string;
          user_id?: number;
          username?: string;
          role?: string;
          organization_id?: number | null;
        }>('/api/auth/me');
        if (me.ok && me.data?.auth_type === 'local_owner') {
          try {
            localStorage.setItem(
              'JARVIS_AUTH_USER',
              JSON.stringify({
                id: me.data.user_id ?? 1,
                username: me.data.username || 'local_owner',
                role: me.data.role || 'admin',
                organization_id: me.data.organization_id ?? 1,
              }),
            );
          } catch {
            // ignore storage errors
          }
          setAuthed(true);
        }
      }
    } catch {
      setServerReachable(false);
    }
  };

  useEffect(() => {
    if (!authed) {
      void probeServerAndSession(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authed, mobile, origin]);
  const saveServer = async (event: React.FormEvent) => {
    event.preventDefault();
    const next = nativeOrigin(server);
    if (!next) {
      setAuthError('Enter an HTTPS origin without a path or credentials.');
      return;
    }
    setAuthBusy(true);
    try {
      await DeviceHands.setBackendApiKey({ apiKey: '' });
      await DeviceHands.setBackendUrl({ url: next });
      clearAuthSession();
      localStorage.setItem('JARVIS_BACKEND_URL', next);
      window.location.reload();
    } catch {
      setAuthError('Unable to save the server on this device.');
      setAuthBusy(false);
    }
  };

  useEffect(() => {
    const onUnauthorized = () => {
      setSkipAutoOwner(true);
      setAuthed(false);
    };
    window.addEventListener('jarvis:unauthorized', onUnauthorized);
    return () => window.removeEventListener('jarvis:unauthorized', onUnauthorized);
  }, []);

  useEffect(() => {
    return UpdateService.initialize();
  }, []);

  useEffect(() => {
    let companion: CompanionService | null = null;
    let isMounted = true;

    const onVisibilityChange = () => {
      if (document.visibilityState === 'visible' && companion) {
        companion.reconnectIfNeeded();
      }
    };

    const onManualReconnect = () => {
      if (companion) {
        companion.reconnectIfNeeded();
      }
    };

    if (authed && (!mobile || origin)) {
      getBaseUrl().then(async (baseUrl) => {
        if (!isMounted) return;
        const targetUrl = baseUrl || window.location.origin;
        const ticket = await getWebSocketTicket('/api/ws/companion');
        if (!isMounted) return;
        companion = new CompanionService(targetUrl, ticket);
        companion.connect();

        if (Capacitor.isNativePlatform() && targetUrl) {
          void DeviceHands.setBackendUrl({ url: targetUrl })
            .then(() => DeviceHands.setBackendApiKey({ apiKey: isMounted ? getApiKey() : '' }))
            .catch(() => console.warn('Mobile companion configuration failed'));
        }
        document.addEventListener('visibilitychange', onVisibilityChange);
        window.addEventListener('jarvis:companion-reconnect', onManualReconnect);
      });
    }

    return () => {
      isMounted = false;
      document.removeEventListener('visibilitychange', onVisibilityChange);
      window.removeEventListener('jarvis:companion-reconnect', onManualReconnect);
      if (companion) companion.disconnect();
    };
  }, [authed, mobile, origin]);

  const handleLoginOrRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthError('');
    setAuthBusy(true);
    try {
      const endpoint = authMode === 'register' ? '/api/auth/register' : '/api/auth/login';
      const res = await api.post<any>(endpoint, { username: username.trim(), password });
      if (res.ok && res.data?.access_token) {
        setAuthSession({
          access_token: res.data.access_token,
          refresh_token: res.data.refresh_token,
          user: res.data.user,
        });
        setAuthed(true);
      } else {
        setAuthError(
          res.ok
            ? 'Unexpected auth response.'
            : res.status === 0
              ? `Cannot reach server (${resolvedServer || 'http://127.0.0.1:8000'}). Start "jarvis serve" locally or check your server URL.`
              : res.detail,
        );
      }
    } finally {
      setAuthBusy(false);
    }
  };

  const handleDemoLogin = async () => {
    setAuthError('');
    setAuthBusy(true);
    try {
      const res = await api.post<any>('/api/auth/demo-login', {});
      if (res.ok && res.data?.access_token) {
        setAuthSession({
          access_token: res.data.access_token,
          refresh_token: res.data.refresh_token,
          user: res.data.user,
        });
        setAuthed(true);
      } else {
        setAuthError(
          res.ok
            ? 'Demo login unavailable.'
            : res.status === 0
              ? `Cannot reach server (${resolvedServer || 'http://127.0.0.1:8000'}). Start "jarvis serve" locally or check your server URL.`
              : res.detail,
        );
      }
    } finally {
      setAuthBusy(false);
    }
  };

  const handleApiKeySubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const key = apiKeyInput.trim();
    if (!key || authBusy) return;
    setAuthError('');
    setAuthBusy(true);
    try {
      const res = await api.get<{ auth_type: string }>('/api/auth/me', {
        headers: { 'X-API-Key': key },
      });
      if (!res.ok || !res.data.auth_type) {
        setAuthError(
          res.ok
            ? 'The server did not return a session.'
            : res.status === 0
              ? `Cannot reach server (${resolvedServer || 'http://127.0.0.1:8000'}). Start "jarvis serve" locally or check your server URL.`
              : res.detail,
        );
        return;
      }
      localStorage.setItem('JARVIS_API_KEY', key);
      setApiKeyInput('');
      setAuthed(true);
    } catch {
      setAuthError('Unable to store this session. Check browser storage permissions.');
    } finally {
      setAuthBusy(false);
    }
  };

  if (!authed || (mobile && !origin)) {
    return (
      <>
        <MandatoryUpdateModal />
        <div
          className="flex flex-col justify-center items-center min-h-[100dvh] bg-[var(--j-canvas)] text-[var(--j-ice)] px-5 py-8"
          style={{ paddingTop: 'calc(2rem + var(--sat))', paddingBottom: 'calc(2rem + var(--sab))' }}
        >
          <div className="w-full max-w-md rounded-2xl bg-[var(--j-rail)] border border-[var(--j-border)] p-6 sm:p-7 shadow-2xl">
            <div className="mb-6">
              <div className="flex items-center gap-2.5 mb-3">
                <div className="w-8 h-8 rounded-lg bg-[var(--j-surface)] border border-[var(--j-border-strong)] flex items-center justify-center">
                  <span
                    className="w-2.5 h-2.5 rounded-full bg-[var(--j-cyan)]"
                    style={{ boxShadow: '0 0 12px rgba(56,210,244,0.65)' }}
                  />
                </div>
                <div>
                  <div className="font-brand font-semibold text-sm tracking-tight">JARVIS OS</div>
                  <div className="font-mono text-[10px] text-[var(--j-muted)]">AI Operating Platform</div>
                </div>
              </div>
              <h1 className="font-brand text-xl font-semibold text-[var(--j-ice)]">Sign in to workspace</h1>
              <p className="text-xs text-[var(--j-slate)] mt-1 leading-relaxed">
                Authenticate with your operator account, connect via API key, or launch an isolated sandbox session.
              </p>
            </div>

            {!mobile && resolvedServer && (
              <div className="mb-4 flex items-center justify-between gap-2 rounded-lg border border-[var(--j-border)] bg-[var(--j-canvas)] px-3 py-2 text-[11px]">
                <div className="flex items-center gap-2 min-w-0">
                  <span
                    className={`w-2 h-2 rounded-full shrink-0 ${
                      serverReachable === true
                        ? 'bg-[var(--j-success)]'
                        : serverReachable === false
                          ? 'bg-[var(--j-danger)]'
                          : 'bg-[var(--j-muted)]'
                    }`}
                  />
                  <span className="font-mono text-[var(--j-slate)] truncate">{resolvedServer}</span>
                </div>
                <button
                  type="button"
                  onClick={() => void probeServerAndSession(true)}
                  className="text-[var(--j-cyan)] hover:underline shrink-0 cursor-pointer"
                >
                  Retry
                </button>
              </div>
            )}

            {mobile && (
              <form className="mb-4 space-y-2" onSubmit={saveServer}>
                <label htmlFor="native-origin" className="text-xs text-[var(--j-slate)]">Trusted HTTPS server</label>
                <div className="flex gap-2">
                  <input id="native-origin" type="url" required value={server}
                    placeholder="https://your-server.example"
                    onChange={(event) => setServer(event.target.value)}
                    className="min-w-0 flex-1 rounded-lg border border-[var(--j-border)] bg-[var(--j-canvas)] px-3 py-2 text-sm text-[var(--j-ice)]" />
                  <button disabled={authBusy || nativeOrigin(server) === origin} type="submit"
                    className="px-3 py-2 rounded-lg border border-[var(--j-border)] bg-[var(--j-surface)] text-xs font-medium text-[var(--j-cyan)] disabled:opacity-45">Save</button>
                </div>
              </form>
            )}
            <fieldset disabled={mobile && (!origin || nativeOrigin(server) !== origin)} className="min-w-0">
            <div
              role="tablist"
              aria-label="Authentication method"
              className="grid grid-cols-3 gap-1 bg-[var(--j-canvas)] p-1 rounded-lg border border-[var(--j-border)] text-xs mb-5"
            >
              {(['login', 'register', 'apikey'] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  role="tab"
                  aria-selected={authMode === m}
                  onClick={() => {
                    setAuthMode(m);
                    setAuthError('');
                  }}
                  className={`py-1.5 rounded-md font-medium transition-colors cursor-pointer ${
                    authMode === m
                      ? 'bg-[var(--j-interactive)] text-[var(--j-ice)] border border-[var(--j-border-strong)]'
                      : 'text-[var(--j-slate)] hover:text-[var(--j-ice)]'
                  }`}
                >
                  {m === 'login' ? 'Sign in' : m === 'register' ? 'Register' : 'API key'}
                </button>
              ))}
            </div>

            {authMode === 'apikey' ? (
              <form onSubmit={handleApiKeySubmit} className="space-y-3">
                <div className="space-y-1.5">
                  <label htmlFor="jarvis-apikey" className="block text-xs text-[var(--j-slate)]">
                    Owner secret key
                  </label>
                  <input
                    id="jarvis-apikey"
                    type="password"
                    value={apiKeyInput}
                    onChange={(e) => setApiKeyInput(e.target.value)}
                    placeholder="Configured JARVIS_SECRET_KEY"
                    className="w-full px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] focus:border-[var(--j-cyan)] text-xs font-mono text-[var(--j-ice)]"
                    autoFocus
                  />
                </div>
                <button
                  type="submit"
                  className="w-full py-2.5 rounded-lg bg-[var(--j-cyan)] text-[#07090d] font-semibold text-xs hover:brightness-110 flex items-center justify-center gap-1.5 cursor-pointer"
                >
                  <KeyRound size={14} /> Connect with API key
                </button>
              </form>
            ) : (
              <form onSubmit={handleLoginOrRegister} className="space-y-3">
                <div className="space-y-1.5">
                  <label htmlFor="jarvis-username" className="block text-xs text-[var(--j-slate)]">
                    Username
                  </label>
                  <input
                    id="jarvis-username"
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="operator"
                    required
                    className="w-full px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] focus:border-[var(--j-cyan)] text-xs text-[var(--j-ice)]"
                    autoFocus
                  />
                </div>
                <div className="space-y-1.5">
                  <label htmlFor="jarvis-password" className="block text-xs text-[var(--j-slate)]">
                    Password
                  </label>
                  <input
                    id="jarvis-password"
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Minimum 8 characters"
                    required
                    className="w-full px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] focus:border-[var(--j-cyan)] text-xs text-[var(--j-ice)]"
                  />
                </div>
                <button
                  type="submit"
                  disabled={authBusy}
                  className="w-full py-2.5 rounded-lg bg-[var(--j-cyan)] text-[#07090d] font-semibold text-xs hover:brightness-110 disabled:opacity-50 flex items-center justify-center gap-1.5 cursor-pointer"
                >
                  <ShieldCheck size={14} />
                  {authBusy ? 'Authenticating...' : authMode === 'register' ? 'Create operator account' : 'Sign in'}
                </button>
              </form>
            )}

            <div className="mt-4 pt-4 border-t border-[var(--j-border)]">
              <button
                type="button"
                onClick={handleDemoLogin}
                disabled={authBusy}
                className="w-full py-2 rounded-lg bg-[var(--j-surface)] hover:bg-[var(--j-interactive)] text-xs text-[var(--j-ice)] border border-[var(--j-border)] flex items-center justify-center gap-1.5 transition-colors cursor-pointer disabled:opacity-50"
              >
                <Terminal size={13} className="text-[var(--j-cyan)]" />
                Launch isolated demo sandbox
              </button>
            </div>

            {authError && (
              <div
                role="alert"
                className="mt-3 p-2.5 rounded-lg bg-[var(--j-danger)]/12 border border-[var(--j-danger)]/35 text-xs text-[var(--j-danger)] text-center"
              >
                {authError}
              </div>
            )}
            </fieldset>
          </div>
        </div>
      </>
    );
  }

  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider>
        <MandatoryUpdateModal />
        <WouterRouter hook={useHashLocation}>
          <Router />
        </WouterRouter>
        <Toaster />
      </TooltipProvider>
    </QueryClientProvider>
  );
}

export default App;

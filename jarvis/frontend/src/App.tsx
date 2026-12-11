import { lazy, Suspense, useEffect, useState } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Toaster } from './components/ui/toaster';
import { TooltipProvider } from './components/ui/tooltip';
import NotFound from './pages/not-found';
import { Route, Router as WouterRouter, Switch } from 'wouter';
import { Home } from './pages/Home';
import { CompanionService } from './services/CompanionService';
import {
  api,
  getApiKey,
  getBaseUrl,
  getWebSocketTicket,
  isAuthenticated,
  setAuthSession,
} from './lib/api';
import { Capacitor } from '@capacitor/core';
import { DeviceHands } from './lib/device-bridge';
import { UpdateService } from './services/UpdateService';
import { MandatoryUpdateModal } from './components/ui/MandatoryUpdateModal';

// Code-split workspaces for fast initial load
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

const queryClient = new QueryClient();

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
    <div className="flex items-center justify-center h-screen bg-[#020408] text-[var(--accent-cyan)] text-xs font-mono tracking-widest">
      LOADING WORKSPACE...
    </div>
  );
}

function Router() {
  return (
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
  );
}

function App() {
  const [authed, setAuthed] = useState<boolean>(() => isAuthenticated());
  const [authMode, setAuthMode] = useState<'login' | 'register' | 'apikey'>('login');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [apiKeyInput, setApiKeyInput] = useState('');
  const [authError, setAuthError] = useState('');
  const [authBusy, setAuthBusy] = useState(false);

  useEffect(() => {
    const onUnauthorized = () => setAuthed(false);
    window.addEventListener('jarvis:unauthorized', onUnauthorized);
    return () => window.removeEventListener('jarvis:unauthorized', onUnauthorized);
  }, []);

  useEffect(() => {
    UpdateService.initialize();
  }, []);

  useEffect(() => {
    let companion: CompanionService | null = null;
    let isMounted = true;

    const onVisibilityChange = () => {
      if (document.visibilityState === 'visible' && companion) {
        companion.reconnectIfNeeded();
      }
    };

    if (authed) {
      getBaseUrl().then(async (baseUrl) => {
        if (!isMounted) return;
        const targetUrl = baseUrl || window.location.origin;
        const ticket = await getWebSocketTicket('/api/ws/companion');
        companion = new CompanionService(targetUrl, ticket);
        companion.connect();

        if (Capacitor.isNativePlatform() && targetUrl) {
          DeviceHands.setBackendUrl({ url: targetUrl }).catch(() => {});
          DeviceHands.setBackendApiKey({ apiKey: getApiKey() }).catch(() => {});
        }
        document.addEventListener('visibilitychange', onVisibilityChange);
      });
    }

    return () => {
      isMounted = false;
      document.removeEventListener('visibilitychange', onVisibilityChange);
      if (companion) companion.disconnect();
    };
  }, [authed]);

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
        setAuthError(res.ok ? 'Unexpected auth response' : res.detail);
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
        setAuthError(res.ok ? 'Demo login unavailable' : res.detail);
      }
    } finally {
      setAuthBusy(false);
    }
  };

  const handleApiKeySubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (apiKeyInput.trim()) {
      localStorage.setItem('JARVIS_API_KEY', apiKeyInput.trim());
      setAuthed(true);
    }
  };

  if (!authed) {
    return (
      <>
        <MandatoryUpdateModal />
        <div className="flex flex-col justify-center items-center min-h-screen bg-[#040814] text-white p-4">
          <div className="w-full max-w-md p-7 rounded-2xl bg-white/[0.04] border border-white/10 backdrop-blur-xl shadow-2xl">
            <div className="text-center mb-6">
              <div className="text-xs font-mono tracking-[0.4em] text-[var(--accent-cyan)]">J.A.R.V.I.S. OS</div>
              <h2 className="text-xl font-semibold mt-1">Authorized Workspace Sign In</h2>
              <p className="text-xs text-zinc-400 mt-1">
                Sign in with your user account, launch an isolated demo sandbox, or use an owner API key.
              </p>
            </div>

            <div className="grid grid-cols-3 gap-1 bg-black/40 p-1 rounded-lg text-xs mb-5">
              <button
                type="button"
                onClick={() => setAuthMode('login')}
                className={`py-1.5 rounded ${authMode === 'login' ? 'bg-[var(--accent-cyan)]/20 text-[var(--accent-cyan)]' : 'text-zinc-400'}`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => setAuthMode('register')}
                className={`py-1.5 rounded ${authMode === 'register' ? 'bg-[var(--accent-cyan)]/20 text-[var(--accent-cyan)]' : 'text-zinc-400'}`}
              >
                Register
              </button>
              <button
                type="button"
                onClick={() => setAuthMode('apikey')}
                className={`py-1.5 rounded ${authMode === 'apikey' ? 'bg-[var(--accent-cyan)]/20 text-[var(--accent-cyan)]' : 'text-zinc-400'}`}
              >
                API Key
              </button>
            </div>

            {authMode === 'apikey' ? (
              <form onSubmit={handleApiKeySubmit} className="flex flex-col gap-3">
                <input
                  type="password"
                  value={apiKeyInput}
                  onChange={(e) => setApiKeyInput(e.target.value)}
                  placeholder="Enter configured JARVIS_SECRET_KEY..."
                  className="px-3 py-2.5 rounded-lg bg-black/50 border border-white/15 text-sm text-white"
                  autoFocus
                />
                <button
                  type="submit"
                  className="py-2.5 rounded-lg bg-[var(--accent-cyan)] text-black font-semibold text-sm hover:opacity-90"
                >
                  Connect with API Key
                </button>
              </form>
            ) : (
              <form onSubmit={handleLoginOrRegister} className="flex flex-col gap-3">
                <input
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="Username"
                  required
                  className="px-3 py-2.5 rounded-lg bg-black/50 border border-white/15 text-sm text-white"
                  autoFocus
                />
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Password (min 8 chars)"
                  required
                  className="px-3 py-2.5 rounded-lg bg-black/50 border border-white/15 text-sm text-white"
                />
                <button
                  type="submit"
                  disabled={authBusy}
                  className="py-2.5 rounded-lg bg-[var(--accent-cyan)] text-black font-semibold text-sm hover:opacity-90 disabled:opacity-50"
                >
                  {authBusy ? 'Authenticating...' : authMode === 'register' ? 'Create Account' : 'Sign In'}
                </button>
              </form>
            )}

            <div className="mt-4 pt-4 border-t border-white/10">
              <button
                type="button"
                onClick={handleDemoLogin}
                disabled={authBusy}
                className="w-full py-2 rounded-lg bg-white/10 hover:bg-white/15 text-xs text-zinc-200 border border-white/10"
              >
                Launch Isolated Public Demo Sandbox
              </button>
            </div>

            {authError && (
              <div className="mt-3 p-2.5 rounded bg-red-500/15 border border-red-500/30 text-xs text-red-300 text-center">
                {authError}
              </div>
            )}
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

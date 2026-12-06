import { useState, useEffect } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Toaster } from './components/ui/toaster';
import { TooltipProvider } from './components/ui/tooltip';
import NotFound from './pages/not-found';
import { Route, Switch, Router as WouterRouter } from 'wouter';
import { Home } from './pages/Home';
import { MemoryPage } from './pages/MemoryPage';
import { VisionPage } from './pages/VisionPage';
import { VoicePage } from './pages/VoicePage';
import { ToolsPage } from './pages/ToolsPage';
import { AgentsPage } from './pages/AgentsPage';
import { WorkflowsPage } from './pages/WorkflowsPage';
import { SettingsPage } from './pages/SettingsPage';

import { CompanionService } from './services/CompanionService';
import { getBaseUrl, getApiKey, getWebSocketTicket } from './lib/api';
import { Capacitor } from '@capacitor/core';
import { DeviceHands } from './lib/device-bridge';
import { UpdateService } from './services/UpdateService';
import { MandatoryUpdateModal } from './components/ui/MandatoryUpdateModal';

const queryClient = new QueryClient();

// Custom robust hash location hook to handle query params and exact path matching safely
function useHashLocation() {
  const [loc, setLoc] = useState(() => {
    const hash = window.location.hash.replace(/^#/, '') || '/';
    return hash.split('?')[0]; // Strip query string for route matching
  });

  useEffect(() => {
    const handler = () => {
      const hash = window.location.hash.replace(/^#/, '') || '/';
      setLoc(hash.split('?')[0]);
    };
    window.addEventListener('hashchange', handler);
    return () => window.removeEventListener('hashchange', handler);
  }, []);

  const navigate = (to: string) => { window.location.hash = to; };
  return [loc, navigate] as [string, (to: string) => void];
}

function Router() {
  return (
    <Switch>
      <Route path="/" component={Home} />
      <Route path="/memory" component={MemoryPage} />
      <Route path="/vision" component={VisionPage} />
      <Route path="/voice" component={VoicePage} />
      <Route path="/tools" component={ToolsPage} />
      <Route path="/agents" component={AgentsPage} />
      <Route path="/workflows" component={WorkflowsPage} />
      <Route path="/settings" component={SettingsPage} />
      <Route component={NotFound} />
    </Switch>
  );
}

function App() {
  const [location] = useHashLocation();
  const [hasKey, setHasKey] = useState(() => {
    try {
      let stored = localStorage.getItem('JARVIS_API_KEY')?.trim();
      if (stored === 'A9dj3vvXJVot08OKUYDpffkuIOkk0OjJDk0LjdY1Vf8=') {
        localStorage.removeItem('JARVIS_API_KEY');
        stored = undefined;
      }
      if (stored) return true;
      const defaultKey = (import.meta.env.VITE_JARVIS_SECRET_KEY as string | undefined)?.trim();
      if (defaultKey && defaultKey !== 'A9dj3vvXJVot08OKUYDpffkuIOkk0OjJDk0LjdY1Vf8=') {
        localStorage.setItem('JARVIS_API_KEY', defaultKey);
        return true;
      }
      return false;
    } catch (e) {
      return false;
    }
  });
  const [inputValue, setInputValue] = useState('');

  useEffect(() => {
    const onUnauthorized = () => {
      setHasKey(false);
    };
    window.addEventListener('jarvis:unauthorized', onUnauthorized);
    return () => window.removeEventListener('jarvis:unauthorized', onUnauthorized);
  }, []);

  useEffect(() => {
    UpdateService.initialize();
  }, []);

  useEffect(() => {
    let companion: CompanionService | null = null;
    let isMounted = true;

    // Page Visibility handler — reconnect WebSocket when app resumes from background
    const onVisibilityChange = () => {
      if (document.visibilityState === 'visible' && companion) {
        companion.reconnectIfNeeded();
      }
    };

    if (hasKey) {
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

        // Listen for app resume events (mobile backgrounding, desktop tray restore)
        document.addEventListener('visibilitychange', onVisibilityChange);
      });
    }


    return () => {
      isMounted = false;
      document.removeEventListener('visibilitychange', onVisibilityChange);
      if (companion) {
        companion.disconnect();
      }
    };
  }, [hasKey]);

  const handleKeySubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (inputValue.trim()) {
      localStorage.setItem('JARVIS_API_KEY', inputValue.trim());
      setHasKey(true);
      window.location.reload();
    }
  };


  if (!hasKey) {
    return (
      <>
        <MandatoryUpdateModal />
        <div style={{ display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: 'center', height: '100vh', backgroundColor: '#060c18', color: 'white', fontFamily: 'sans-serif', gap: '1rem' }}>
          <div style={{ padding: '2rem', backgroundColor: 'rgba(255,255,255,0.05)', borderRadius: '1rem', border: '1px solid rgba(255,255,255,0.1)', textAlign: 'center' }}>
            <h2 style={{ marginBottom: '1rem' }}>Authentication Required</h2>
            <p style={{ marginBottom: '1.5rem', color: '#a1a1aa' }}>Please enter your Jarvis Secret Key to access the system.</p>
            <form onSubmit={handleKeySubmit} style={{ display: 'flex', gap: '0.5rem' }}>
              <input 
                type="password" 
                value={inputValue}
                onChange={(e) => setInputValue(e.target.value)}
                placeholder="Enter JARVIS_SECRET_KEY..."
                style={{ flex: 1, padding: '0.5rem 1rem', borderRadius: '0.5rem', border: '1px solid rgba(255,255,255,0.2)', backgroundColor: 'rgba(0,0,0,0.5)', color: 'white' }}
                autoFocus
              />
              <button type="submit" style={{ padding: '0.5rem 1rem', borderRadius: '0.5rem', backgroundColor: '#7c3aed', color: 'white', border: 'none', cursor: 'pointer' }}>
                Connect
              </button>
            </form>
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

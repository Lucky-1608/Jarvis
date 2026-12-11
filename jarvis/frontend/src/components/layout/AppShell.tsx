import React, { useEffect, useMemo, useState } from 'react';
import { Link, useLocation } from 'wouter';
import {
  Activity,
  BarChart3,
  BookOpen,
  Bot,
  Brain,
  Code2,
  Command,
  Eye,
  Home,
  LogOut,
  Menu,
  MessageSquare,
  Mic,
  Monitor,
  Network,
  OctagonAlert,
  PanelLeftClose,
  PanelLeftOpen,
  PanelRightClose,
  PanelRightOpen,
  Search,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Target,
  Wrench,
  X,
} from 'lucide-react';
import { clearAuthSession, getCurrentUser, apiFetch } from '../../lib/api';
import { useJarvisStore } from '../../store/jarvisStore';
import { AI_CORE_STATE_SPECS } from '../core/JarvisCore3D';
import { ErrorBoundary } from '../ErrorBoundary';
import { StatusPill } from '../ui/WorkspacePrimitives';

export interface NavItem {
  id: string;
  label: string;
  path: string;
  icon: React.ComponentType<{ size?: number; className?: string }>;
  keywords?: string;
}

export const NAV_SECTIONS: Array<{ title: string; items: NavItem[] }> = [
  {
    title: 'Core Platform',
    items: [
      { id: 'command', label: 'Command Center', path: '/', icon: Home, keywords: 'home core dashboard' },
      { id: 'chat', label: 'AI Chat', path: '/chat', icon: MessageSquare, keywords: 'conversation stream markdown' },
      { id: 'voice', label: 'Voice Mode', path: '/voice', icon: Mic, keywords: 'speech wake word barge-in' },
      { id: 'agents', label: 'Agent Studio', path: '/agents', icon: Bot, keywords: '56 roles handoffs inspector' },
    ],
  },
  {
    title: 'Desktop & Vision',
    items: [
      { id: 'desktop', label: 'Desktop Control', path: '/desktop', icon: Monitor, keywords: 'typing sendinput uia window' },
      { id: 'vision', label: 'Screen & Vision', path: '/vision', icon: Eye, keywords: 'screenshot ocr camera' },
    ],
  },
  {
    title: 'Engineering & Research',
    items: [
      { id: 'developer', label: 'Coding & Terminal', path: '/developer', icon: Code2, keywords: 'monaco editor worktree files ast' },
      { id: 'research', label: 'Research Lab', path: '/research', icon: BookOpen, keywords: 'citations bookmarks search' },
      { id: 'workflows', label: 'Automation Studio', path: '/workflows', icon: Network, keywords: 'workflow builder dag watchers' },
    ],
  },
  {
    title: 'Knowledge & Personal',
    items: [
      { id: 'memory', label: 'Memory & Graph', path: '/memory', icon: Brain, keywords: 'kg experience time-travel twin' },
      { id: 'personal', label: 'Personal & Goals', path: '/personal', icon: Target, keywords: 'tasks habits subscriptions meetings' },
      { id: 'analytics', label: 'Analytics & Support', path: '/analytics', icon: BarChart3, keywords: 'sql csv charts crm' },
      { id: 'multimodal', label: 'Multimodal Hub', path: '/multimodal', icon: Sparkles, keywords: 'pipeline media' },
    ],
  },
  {
    title: 'Governance & Runtime',
    items: [
      { id: 'tools', label: 'Tools & Plugins', path: '/tools', icon: Wrench, keywords: 'registry catalog connectors mcp' },
      { id: 'trust', label: 'Approvals & Security', path: '/trust', icon: ShieldCheck, keywords: 'audit emergency stop' },
      { id: 'monitor', label: 'Monitoring & Logs', path: '/monitor', icon: Activity, keywords: 'logs self-heal diagnostics notifications' },
      { id: 'settings', label: 'Models & Settings', path: '/settings', icon: Settings, keywords: 'providers router budget' },
    ],
  },
];

const COMMAND_PALETTE_EXTRA: Array<{ label: string; path: string; hint: string }> = [
  { label: 'Live Screen Viewer', path: '/desktop?tab=screen', hint: 'Desktop & Vision' },
  { label: 'Visual Workflow Builder (React Flow)', path: '/workflows?tab=builder', hint: 'Automation' },
  { label: 'Agent Execution Inspector', path: '/agents?tab=inspector', hint: 'Agent Studio' },
  { label: 'Knowledge Graph Explorer', path: '/memory?tab=graph', hint: 'Memory' },
  { label: 'Experience Timeline & Time-Travel', path: '/memory?tab=experience', hint: 'Memory' },
  { label: 'File Explorer & Terminal Runner', path: '/developer?tab=terminal', hint: 'Engineering' },
  { label: 'Plugin Catalog & Connectors', path: '/tools?tab=plugins', hint: 'Integrations' },
  { label: 'Execution Logs Inspector', path: '/monitor?tab=logs', hint: 'Observability' },
  { label: 'Customer Support & Sales Ops', path: '/support', hint: 'Operations' },
];

export function AppShell({
  children,
  title,
  subtitle,
  actions,
}: {
  children: React.ReactNode;
  title?: string;
  subtitle?: string;
  actions?: React.ReactNode;
}) {
  const [location, setLocation] = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [paletteQuery, setPaletteQuery] = useState('');

  const sidebarCollapsed = useJarvisStore((s) => s.sidebarCollapsed);
  const toggleSidebar = useJarvisStore((s) => s.toggleSidebar);
  const inspectorOpen = useJarvisStore((s) => s.inspectorOpen);
  const toggleInspector = useJarvisStore((s) => s.toggleInspector);
  const paletteOpen = useJarvisStore((s) => s.commandPaletteOpen);
  const setPaletteOpen = useJarvisStore((s) => s.setCommandPaletteOpen);

  const aiState = useJarvisStore((s) => s.aiState);
  const backendConnected = useJarvisStore((s) => s.backendConnected);
  const emergencyStopped = useJarvisStore((s) => s.emergencyStopped);
  const triggerEmergencyStop = useJarvisStore((s) => s.triggerEmergencyStop);
  const pendingApprovalsCount = useJarvisStore((s) => s.pendingApprovalsCount);
  const setPendingApprovalsCount = useJarvisStore((s) => s.setPendingApprovalsCount);
  const executionEvents = useJarvisStore((s) => s.executionEvents);
  const recentTools = useJarvisStore((s) => s.recentTools);
  const desktopTyping = useJarvisStore((s) => s.desktopTyping);
  const selectedModel = useJarvisStore((s) => s.selectedModel);
  const connectWebSocket = useJarvisStore((s) => s.connectWebSocket);
  const setBackendConnected = useJarvisStore((s) => s.setBackendConnected);

  const user = getCurrentUser();
  const stateSpec = AI_CORE_STATE_SPECS[aiState] ?? AI_CORE_STATE_SPECS.idle;

  useEffect(() => {
    connectWebSocket();
    void apiFetch<{ count: number }>('/api/trust/approvals?status=pending&limit=20').then((res) => {
      if (res.ok) {
        setBackendConnected(true);
        setPendingApprovalsCount(res.data.count || 0);
      }
    });
  }, [connectWebSocket, setBackendConnected, setPendingApprovalsCount]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen(!paletteOpen);
        setPaletteQuery('');
      } else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'b') {
        e.preventDefault();
        toggleSidebar();
      } else if (e.key === 'Escape') {
        setPaletteOpen(false);
        setMobileOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [paletteOpen, setPaletteOpen, toggleSidebar]);

  const paletteMatches = useMemo(() => {
    const q = paletteQuery.trim().toLowerCase();
    const baseItems = NAV_SECTIONS.flatMap((s) =>
      s.items.map((item) => ({ label: item.label, path: item.path, hint: s.title, keywords: item.keywords || '' }))
    );
    const all = [
      ...baseItems,
      ...COMMAND_PALETTE_EXTRA.map((x) => ({ ...x, keywords: x.hint })),
    ];
    if (!q) return all;
    return all.filter(
      (x) =>
        x.label.toLowerCase().includes(q) ||
        x.hint.toLowerCase().includes(q) ||
        x.keywords.toLowerCase().includes(q)
    );
  }, [paletteQuery]);

  const handleSignOut = () => {
    clearAuthSession();
    window.dispatchEvent(new CustomEvent('jarvis:unauthorized'));
  };

  const renderNav = (compact: boolean) => (
    <nav aria-label="Primary Navigation" className="flex-1 overflow-y-auto px-2 py-3 space-y-4">
      {NAV_SECTIONS.map((sec) => (
        <div key={sec.title}>
          {!compact && (
            <div className="px-2.5 pb-1 text-[10px] font-mono uppercase tracking-[0.16em] text-[#666d7d]">
              {sec.title}
            </div>
          )}
          <div className="space-y-0.5">
            {sec.items.map((item) => {
              const active = location === item.path;
              const Icon = item.icon;
              return (
                <Link
                  key={item.id}
                  href={item.path}
                  onClick={() => setMobileOpen(false)}
                  className={`flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-xs font-medium transition-colors ${
                    active
                      ? 'bg-[#1c202b] text-[#f0f2f7] border border-[#343949]'
                      : 'text-[#9ea5b3] hover:text-[#f0f2f7] hover:bg-[#151821] border border-transparent'
                  }`}
                  title={compact ? item.label : undefined}
                >
                  <Icon size={15} className={active ? 'text-[#5ed0f5] shrink-0' : 'shrink-0'} />
                  {!compact && <span className="truncate">{item.label}</span>}
                </Link>
              );
            })}
          </div>
        </div>
      ))}
    </nav>
  );

  return (
    <div className="flex h-[100dvh] w-full bg-[#090b0f] text-[#f0f2f7] overflow-hidden">
      {/* Desktop Collapsible Left Rail */}
      <aside
        className={`hidden md:flex flex-col border-r border-[#252936] bg-[#101218] transition-all duration-200 shrink-0 ${
          sidebarCollapsed ? 'w-14' : 'w-60'
        }`}
      >
        <div className="h-14 flex items-center justify-between px-3 border-b border-[#252936] shrink-0">
          {!sidebarCollapsed && (
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="w-7 h-7 rounded-lg bg-[#151821] border border-[#343949] flex items-center justify-center shrink-0">
                <span
                  className="w-2.5 h-2.5 rounded-full"
                  style={{ backgroundColor: stateSpec.primary, boxShadow: `0 0 10px ${stateSpec.primary}` }}
                />
              </div>
              <div className="truncate">
                <div className="font-brand font-semibold text-sm tracking-tight text-[#f0f2f7]">JARVIS OS</div>
                <div className="font-mono text-[9px] uppercase tracking-widest text-[#666d7d]">Production Core</div>
              </div>
            </div>
          )}
          <button
            type="button"
            onClick={toggleSidebar}
            className="p-1.5 rounded-md text-[#9ea5b3] hover:text-[#f0f2f7] hover:bg-[#1c202b]"
            title="Toggle Sidebar (Ctrl+B)"
          >
            {sidebarCollapsed ? <PanelLeftOpen size={15} /> : <PanelLeftClose size={15} />}
          </button>
        </div>

        {renderNav(sidebarCollapsed)}

        <div className="p-2.5 border-t border-[#252936] flex items-center justify-between gap-2">
          {!sidebarCollapsed && (
            <div className="min-w-0">
              <div className="text-xs font-medium text-[#f0f2f7] truncate">{user?.username || 'Operator'}</div>
              <div className="text-[10px] font-mono uppercase text-[#666d7d]">{user?.role || 'admin'}</div>
            </div>
          )}
          <button
            type="button"
            onClick={handleSignOut}
            className="p-1.5 rounded-md text-[#9ea5b3] hover:text-[#e47b83] hover:bg-[#1c202b]"
            title="Sign Out"
          >
            <LogOut size={14} />
          </button>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 md:hidden flex">
          <div className="w-64 bg-[#101218] border-r border-[#252936] flex flex-col h-full">
            <div className="h-14 flex items-center justify-between px-3 border-b border-[#252936]">
              <span className="font-brand font-semibold text-sm">JARVIS OS</span>
              <button type="button" onClick={() => setMobileOpen(false)} className="p-1.5 text-[#9ea5b3]">
                <X size={16} />
              </button>
            </div>
            {renderNav(false)}
          </div>
          <div className="flex-1 bg-black/60" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      {/* Main Column */}
      <div className="flex-1 flex flex-col min-w-0 h-full overflow-hidden">
        {/* Top Bar */}
        <header className="h-14 border-b border-[#252936] bg-[#101218]/90 backdrop-blur-md px-4 flex items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="md:hidden p-1.5 rounded-md text-[#9ea5b3] hover:text-[#f0f2f7]"
              aria-label="Open menu"
            >
              <Menu size={18} />
            </button>
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h1 className="font-brand font-semibold text-sm sm:text-base text-[#f0f2f7] truncate">
                  {title || 'Command Center'}
                </h1>
                <StatusPill tone={backendConnected ? 'info' : 'danger'}>
                  <span
                    className="w-1.5 h-1.5 rounded-full"
                    style={{ backgroundColor: backendConnected ? stateSpec.primary : '#e47b83' }}
                  />
                  {backendConnected ? stateSpec.label : 'Offline'}
                </StatusPill>
              </div>
              {subtitle && <p className="text-[11px] text-[#666d7d] truncate">{subtitle}</p>}
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {actions}
            <button
              type="button"
              onClick={() => {
                setPaletteOpen(true);
                setPaletteQuery('');
              }}
              className="hidden sm:flex items-center gap-2 px-2.5 py-1.5 rounded-lg bg-[#151821] border border-[#252936] hover:border-[#343949] text-xs text-[#9ea5b3]"
              title="Command Palette (Ctrl+K)"
            >
              <Search size={13} />
              <span>Search</span>
              <kbd className="font-mono text-[10px] px-1 rounded bg-[#090b0f] text-[#666d7d]">Ctrl+K</kbd>
            </button>

            <Link
              href="/trust"
              className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-[#151821] border border-[#252936] hover:border-[#e2b568]/50 text-xs"
            >
              <ShieldAlert size={13} className={pendingApprovalsCount > 0 ? 'text-[#e2b568]' : 'text-[#9ea5b3]'} />
              <span className="font-mono text-[11px]">{pendingApprovalsCount}</span>
            </Link>

            <button
              type="button"
              onClick={() => void triggerEmergencyStop()}
              className={`flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                emergencyStopped
                  ? 'bg-[#e47b83]/20 text-[#e47b83] border-[#e47b83]'
                  : 'bg-[#151821] text-[#e47b83] border-[#252936] hover:border-[#e47b83]'
              }`}
              title="Global Emergency Stop: Halts autonomous execution and desktop input immediately"
            >
              <OctagonAlert size={13} />
              <span className="hidden lg:inline">{emergencyStopped ? 'E-STOP ACTIVE' : 'E-Stop'}</span>
            </button>

            <button
              type="button"
              onClick={toggleInspector}
              className="hidden xl:flex p-1.5 rounded-lg bg-[#151821] border border-[#252936] text-[#9ea5b3] hover:text-[#f0f2f7]"
              title="Toggle Telemetry Inspector"
            >
              {inspectorOpen ? <PanelRightClose size={15} /> : <PanelRightOpen size={15} />}
            </button>
          </div>
        </header>

        {/* Workspace + Right Inspector */}
        <div className="flex-1 flex min-h-0 overflow-hidden">
          <main className="flex-1 overflow-y-auto p-4 sm:p-6">
            <ErrorBoundary>{children}</ErrorBoundary>
          </main>

          {inspectorOpen && (
            <aside className="hidden xl:flex flex-col w-72 border-l border-[#252936] bg-[#101218] p-3 overflow-y-auto shrink-0 space-y-4">
              <div>
                <div className="text-[10px] font-mono uppercase tracking-[0.16em] text-[#666d7d] mb-2">
                  Runtime Telemetry
                </div>
                <div className="rounded-lg bg-[#151821] border border-[#252936] p-3 space-y-2 text-xs">
                  <div className="flex justify-between">
                    <span className="text-[#9ea5b3]">Core State</span>
                    <span className="font-mono text-[#5ed0f5]">{stateSpec.label}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#9ea5b3]">Active Model</span>
                    <span className="font-mono text-[#f0f2f7] truncate max-w-[130px]">{selectedModel}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#9ea5b3]">Approvals</span>
                    <span className="font-mono text-[#e2b568]">{pendingApprovalsCount} pending</span>
                  </div>
                </div>
              </div>

              {desktopTyping && desktopTyping.state !== 'idle' && (
                <div>
                  <div className="text-[10px] font-mono uppercase tracking-[0.16em] text-[#666d7d] mb-2">
                    Desktop Typing
                  </div>
                  <div className="rounded-lg bg-[#151821] border border-[#252936] p-3 space-y-1.5 text-xs">
                    <div className="flex justify-between">
                      <span className="text-[#9ea5b3]">Status</span>
                      <span className="font-mono text-[#68c998]">{desktopTyping.state}</span>
                    </div>
                    <div className="flex justify-between">
                      <span className="text-[#9ea5b3]">Progress</span>
                      <span className="font-mono">{desktopTyping.chars_typed}/{desktopTyping.chars_queued}</span>
                    </div>
                    <div className="w-full h-1.5 rounded-full bg-[#090b0f] overflow-hidden">
                      <div
                        className="h-full bg-[#68c998]"
                        style={{ width: `${Math.min(100, desktopTyping.progress_pct || 0)}%` }}
                      />
                    </div>
                  </div>
                </div>
              )}

              <div>
                <div className="text-[10px] font-mono uppercase tracking-[0.16em] text-[#666d7d] mb-2">
                  Recent Tool Activity
                </div>
                <div className="space-y-1.5">
                  {recentTools.length === 0 ? (
                    <div className="text-xs text-[#666d7d]">No recent tool invocations.</div>
                  ) : (
                    recentTools.slice(0, 6).map((tc) => (
                      <div
                        key={tc.id}
                        className="flex items-center justify-between px-2.5 py-1.5 rounded-md bg-[#151821] border border-[#252936] text-xs"
                      >
                        <span className="font-mono truncate text-[#f0f2f7]">{tc.tool}</span>
                        <span
                          className={`font-mono text-[10px] ${
                            tc.status === 'error'
                              ? 'text-[#e47b83]'
                              : tc.status === 'success'
                                ? 'text-[#68c998]'
                                : 'text-[#5ed0f5]'
                          }`}
                        >
                          {tc.status}
                        </span>
                      </div>
                    ))
                  )}
                </div>
              </div>

              <div>
                <div className="text-[10px] font-mono uppercase tracking-[0.16em] text-[#666d7d] mb-2">
                  Live Execution Feed
                </div>
                <div className="space-y-1.5">
                  {executionEvents.length === 0 ? (
                    <div className="text-xs text-[#666d7d]">Awaiting events...</div>
                  ) : (
                    executionEvents.slice(0, 8).map((ev) => (
                      <div key={ev.id} className="px-2.5 py-1.5 rounded-md bg-[#151821] border border-[#252936] text-[11px]">
                        <div className="flex justify-between font-mono text-[10px] text-[#666d7d]">
                          <span className="text-[#81b4e8] truncate">{ev.type}</span>
                          <span>{ev.timestamp}</span>
                        </div>
                        <div className="text-[#9ea5b3] truncate mt-0.5">{ev.summary}</div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </aside>
          )}
        </div>
      </div>

      {/* Cmd/Ctrl+K Command Palette */}
      {paletteOpen && (
        <div
          className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-start justify-center pt-20 px-4"
          onClick={() => setPaletteOpen(false)}
        >
          <div
            className="w-full max-w-lg rounded-xl bg-[#101218] border border-[#343949] shadow-2xl overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-2.5 px-3.5 py-3 border-b border-[#252936]">
              <Command size={15} className="text-[#5ed0f5]" />
              <input
                autoFocus
                value={paletteQuery}
                onChange={(e) => setPaletteQuery(e.target.value)}
                placeholder="Jump to workspace, screen, or action..."
                className="flex-1 bg-transparent text-sm text-[#f0f2f7] placeholder-[#666d7d] focus:outline-none"
              />
              <kbd className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-[#151821] text-[#666d7d]">ESC</kbd>
            </div>
            <div className="max-h-80 overflow-y-auto p-1.5 space-y-0.5">
              {paletteMatches.map((item) => (
                <button
                  key={item.path + item.label}
                  type="button"
                  onClick={() => {
                    setLocation(item.path);
                    setPaletteOpen(false);
                  }}
                  className="w-full flex items-center justify-between px-3 py-2 rounded-lg text-left text-xs hover:bg-[#1c202b] transition-colors"
                >
                  <span className="text-[#f0f2f7] font-medium">{item.label}</span>
                  <span className="font-mono text-[10px] text-[#666d7d]">{item.hint}</span>
                </button>
              ))}
              {paletteMatches.length === 0 && (
                <div className="py-6 text-center text-xs text-[#666d7d]">No matching workspaces.</div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

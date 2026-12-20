import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useLocation } from 'wouter';
import {
  Activity,
  Bell,
  BookOpen,
  Bot,
  Brain,
  Check,
  ChevronRight,
  ChevronsUpDown,
  Code2,
  Command,
  Home,
  Keyboard,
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
  Plus,
  RotateCcw,
  Search,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Target,
  Wrench,
  X,
} from 'lucide-react';
import { api, apiFetch, clearAuthSession, getCurrentUser } from '../../lib/api';
import { useJarvisStore } from '../../store/jarvisStore';
import { AI_CORE_STATE_SPECS } from '../core/coreStates';
import { LivingCoreViewport } from '../core/LivingCoreViewport';
import { ErrorBoundary } from '../ErrorBoundary';
import { ActionButton, OfflineBanner, StatusPill } from '../ui/WorkspacePrimitives';

export interface NavItem {
  id: string;
  label: string;
  path: string;
  icon: React.ComponentType<{ size?: number; className?: string }>;
  keywords?: string;
}

/**
 * Grouped contextual navigation — keeps sidebar calm and uncluttered while
 * all 30 workspaces remain reachable via contextual tabs and Cmd/Ctrl+K.
 */
export const NAV_SECTIONS: Array<{ id: string; title: string; defaultOpen?: boolean; items: NavItem[] }> = [
  {
    id: 'core',
    title: 'Core',
    defaultOpen: true,
    items: [
      { id: 'command', label: 'Command Center', path: '/', icon: Home, keywords: 'home core dashboard overview' },
      { id: 'chat', label: 'AI Chat', path: '/chat', icon: MessageSquare, keywords: 'conversation stream markdown attachments' },
      { id: 'voice', label: 'Voice Mode', path: '/voice', icon: Mic, keywords: 'speech wake word barge-in audio' },
    ],
  },
  {
    id: 'autonomy',
    title: 'Autonomy',
    defaultOpen: true,
    items: [
      { id: 'agents', label: 'Agent Studio', path: '/agents', icon: Bot, keywords: '56 roles handoffs execution inspector dag' },
      { id: 'desktop', label: 'Desktop & Screen', path: '/desktop', icon: Monitor, keywords: 'typing sendinput uia window live screen viewer vision' },
      { id: 'workflows', label: 'Automation Studio', path: '/workflows', icon: Network, keywords: 'workflow builder dag watchers schedules' },
    ],
  },
  {
    id: 'workspaces',
    title: 'Workspaces',
    defaultOpen: true,
    items: [
      { id: 'developer', label: 'Engineering', path: '/developer', icon: Code2, keywords: 'coding monaco editor project file explorer terminal worktree devops' },
      { id: 'research', label: 'Research Lab', path: '/research', icon: BookOpen, keywords: 'citations bookmarks collections universal search' },
      { id: 'memory', label: 'Memory & Graph', path: '/memory', icon: Brain, keywords: 'memory explorer knowledge graph experience timeline snapshots digital twin' },
      { id: 'personal', label: 'Goals & Tasks', path: '/personal', icon: Target, keywords: 'goal manager task manager habits subscriptions invoices meetings' },
    ],
  },
  {
    id: 'platform',
    title: 'Platform',
    defaultOpen: true,
    items: [
      { id: 'tools', label: 'Tools & Ecosystem', path: '/tools', icon: Wrench, keywords: 'tool registry plugin catalog integration center connectors mcp analytics support' },
      { id: 'trust', label: 'Approvals & Security', path: '/trust', icon: ShieldCheck, keywords: 'approval center security center audit receipts emergency stop' },
      { id: 'monitor', label: 'System & Logs', path: '/monitor', icon: Activity, keywords: 'system monitoring execution logs notifications self-heal diagnostics' },
      { id: 'settings', label: 'Models & Settings', path: '/settings', icon: Settings, keywords: 'model management provider configuration keys oauth updates' },
    ],
  },
];

interface PaletteEntry {
  id: string;
  label: string;
  hint: string;
  keywords: string;
  path?: string;
  action?: () => void;
  category: 'workspace' | 'subview' | 'action';
}

const SUBVIEW_SHORTCUTS: Array<{ label: string; path: string; hint: string; keywords: string }> = [
  { label: 'Agent Execution Inspector', path: '/agents?tab=inspector', hint: 'Agent Studio', keywords: 'timeline handoffs dag' },
  { label: 'Live Screen Viewer & UIA', path: '/desktop?tab=screen', hint: 'Desktop & Screen', keywords: 'capture monitor screenshot' },
  { label: 'Vision Systems Lab', path: '/vision', hint: 'Desktop & Screen', keywords: 'ocr scene errors camera' },
  { label: 'Visual Workflow Builder (React Flow)', path: '/workflows?tab=builder', hint: 'Automation Studio', keywords: 'dag graph nodes' },
  { label: 'Project & File Explorer', path: '/developer?tab=workspace', hint: 'Engineering', keywords: 'files ast symbols tree' },
  { label: 'Terminal Workspace & Pytest', path: '/developer?tab=terminal', hint: 'Engineering', keywords: 'console tests runner' },
  { label: 'Knowledge Graph Visualization', path: '/memory?tab=graph', hint: 'Memory & Graph', keywords: 'entities relationships' },
  { label: 'Experience Timeline & Snapshots', path: '/memory?tab=experience', hint: 'Memory & Graph', keywords: 'time-travel restore' },
  { label: 'Task Manager & Schedules', path: '/personal?tab=tasks', hint: 'Goals & Tasks', keywords: 'jobs reminders' },
  { label: 'Plugin Catalog', path: '/tools?tab=plugins', hint: 'Tools & Ecosystem', keywords: 'manifests sdk' },
  { label: 'Integration Center & MCP', path: '/tools?tab=connectors', hint: 'Tools & Ecosystem', keywords: 'github google notion' },
  { label: 'Model Management', path: '/settings?tab=models', hint: 'Models & Settings', keywords: 'discover budget usage' },
  { label: 'Provider Configuration', path: '/settings?tab=providers', hint: 'Models & Settings', keywords: 'api keys ollama gemini groq' },
  { label: 'Approval Center', path: '/trust?tab=approvals', hint: 'Approvals & Security', keywords: 'pending approve reject' },
  { label: 'Security Center & Audit', path: '/trust?tab=security', hint: 'Approvals & Security', keywords: 'audit receipts revoke' },
  { label: 'Execution Logs Inspector', path: '/monitor?tab=logs', hint: 'System & Logs', keywords: 'traces tool calls model calls' },
  { label: 'Notifications Center', path: '/monitor?tab=notifications', hint: 'System & Logs', keywords: 'alerts feed' },
  { label: 'Analytics Studio (SQL & CSV)', path: '/analytics', hint: 'Specialized', keywords: 'charts anomalies' },
  { label: 'Customer Operations & CRM', path: '/support', hint: 'Specialized', keywords: 'tickets leads' },
  { label: 'Multimodal Pipeline Hub', path: '/multimodal', hint: 'Specialized', keywords: 'audio camera document' },
];

const KEYBOARD_SHORTCUTS = [
  { keys: 'Ctrl + K', desc: 'Open command palette & global search' },
  { keys: 'Ctrl + B', desc: 'Toggle navigation sidebar' },
  { keys: 'Ctrl + I', desc: 'Toggle context-aware inspector' },
  { keys: 'Ctrl + Shift + E', desc: 'Trigger global emergency stop' },
  { keys: '?', desc: 'Show keyboard shortcuts' },
  { keys: 'Esc', desc: 'Close active overlay, popover, or drawer' },
];

interface PendingApproval {
  id: string;
  redacted_args?: Record<string, unknown>;
  target_resource?: string;
  tool_name: string;
  risk_level: string;
  reason?: string;
  status: string;
}

function getInitials(name: string | undefined): string {
  const src = (name || 'OP').trim();
  const parts = src.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  return src.slice(0, 2).toUpperCase();
}

export function AppShell({
  children,
  title,
  subtitle,
  actions,
  subbar,
}: {
  children: React.ReactNode;
  title?: string;
  subtitle?: string;
  actions?: React.ReactNode;
  subbar?: React.ReactNode;
}) {
  const [location, setLocation] = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [paletteQuery, setPaletteQuery] = useState('');
  const [paletteIndex, setPaletteIndex] = useState(0);
  const [globalHits, setGlobalHits] = useState<{ memories: any[]; research_sessions: any[]; code_hits: any[] } | null>(null);
  const [searchingGlobal, setSearchingGlobal] = useState(false);

  const [collapsedGroups, setCollapsedGroups] = useState<Record<string, boolean>>({});
  const [accountOpen, setAccountOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [approvalsOpen, setApprovalsOpen] = useState(false);
  const [pendingApprovals, setPendingApprovals] = useState<PendingApproval[]>([]);

  const accountRef = useRef<HTMLDivElement | null>(null);
  const notifRef = useRef<HTMLDivElement | null>(null);
  const approvalsRef = useRef<HTMLDivElement | null>(null);

  const sidebarCollapsed = useJarvisStore((s) => s.sidebarCollapsed);
  const toggleSidebar = useJarvisStore((s) => s.toggleSidebar);
  const inspectorOpen = useJarvisStore((s) => s.inspectorOpen);
  const toggleInspector = useJarvisStore((s) => s.toggleInspector);
  const paletteOpen = useJarvisStore((s) => s.commandPaletteOpen);
  const setPaletteOpen = useJarvisStore((s) => s.setCommandPaletteOpen);
  const shortcutsOpen = useJarvisStore((s) => s.shortcutsOpen);
  const setShortcutsOpen = useJarvisStore((s) => s.setShortcutsOpen);

  const aiState = useJarvisStore((s) => s.aiState);
  const backendConnected = useJarvisStore((s) => s.backendConnected);
  const emergencyStopped = useJarvisStore((s) => s.emergencyStopped);
  const triggerEmergencyStop = useJarvisStore((s) => s.triggerEmergencyStop);
  const resetEmergencyStop = useJarvisStore((s) => s.resetEmergencyStop);
  const pendingApprovalsCount = useJarvisStore((s) => s.pendingApprovalsCount);
  const setPendingApprovalsCount = useJarvisStore((s) => s.setPendingApprovalsCount);
  const executionEvents = useJarvisStore((s) => s.executionEvents);
  const recentTools = useJarvisStore((s) => s.recentTools);
  const desktopTyping = useJarvisStore((s) => s.desktopTyping);
  const selectedModel = useJarvisStore((s) => s.selectedModel);
  const selectedAgent = useJarvisStore((s) => s.selectedAgent);
  const lowPowerMode = useJarvisStore((s) => s.lowPowerMode);
  const setLowPowerMode = useJarvisStore((s) => s.setLowPowerMode);
  const reducedMotion = useJarvisStore((s) => s.reducedMotion);
  const setReducedMotion = useJarvisStore((s) => s.setReducedMotion);
  const notifications = useJarvisStore((s) => s.notifications);
  const setServerNotifications = useJarvisStore((s) => s.setServerNotifications);
  const markNotificationsRead = useJarvisStore((s) => s.markNotificationsRead);
  const createSession = useJarvisStore((s) => s.createSession);
  const connectWebSocket = useJarvisStore((s) => s.connectWebSocket);
  const reconnectBackend = useJarvisStore((s) => s.reconnectBackend);
  const setBackendConnected = useJarvisStore((s) => s.setBackendConnected);

  const user = getCurrentUser();
  const stateSpec = AI_CORE_STATE_SPECS[aiState] ?? AI_CORE_STATE_SPECS.idle;
  const unreadCount = useMemo(() => notifications.filter((n) => !n.read).length, [notifications]);

  const refreshApprovals = useCallback(async () => {
    const res = await apiFetch<{ count?: number; approvals?: PendingApproval[] }>(
      '/api/trust/approvals?status=pending&limit=20'
    );
    if (res.ok) {
      setBackendConnected(true);
      const list = res.data.approvals || [];
      setPendingApprovals(list);
      setPendingApprovalsCount(res.data.count ?? list.length);
    }
  }, [setBackendConnected, setPendingApprovalsCount]);

  useEffect(() => {
    connectWebSocket();
    void refreshApprovals();
    void apiFetch('/api/health').then((res) => {
      if (!res.ok) setBackendConnected(false);
    });
    const onRetryApprovals = () => { void refreshApprovals(); };
    window.addEventListener('jarvis:approvals-changed', onRetryApprovals);
    const onOffline = () => setBackendConnected(false);
    const onOnline = () => {
      void apiFetch('/api/health').then((res) => setBackendConnected(res.ok));
    };
    window.addEventListener('offline', onOffline);
    window.addEventListener('online', onOnline);
    void apiFetch<{ notifications?: Array<{ id: string | number; title: string; content: string; status?: string }> }>(
      '/api/personal/notifications'
    ).then((res) => {
      if (res.ok && res.data.notifications) {
        setServerNotifications(res.data.notifications);
      }
    });
    return () => {
      window.removeEventListener('jarvis:approvals-changed', onRetryApprovals);
      window.removeEventListener('offline', onOffline);
      window.removeEventListener('online', onOnline);
    };
  }, [connectWebSocket, refreshApprovals, setBackendConnected, setServerNotifications]);

  // Close popovers on outside click
  useEffect(() => {
    const onPointerDown = (e: MouseEvent) => {
      const target = e.target as Node;
      if (accountOpen && accountRef.current && !accountRef.current.contains(target)) setAccountOpen(false);
      if (notifOpen && notifRef.current && !notifRef.current.contains(target)) setNotifOpen(false);
      if (approvalsOpen && approvalsRef.current && !approvalsRef.current.contains(target)) setApprovalsOpen(false);
    };
    window.addEventListener('mousedown', onPointerDown);
    return () => window.removeEventListener('mousedown', onPointerDown);
  }, [accountOpen, notifOpen, approvalsOpen]);

  // Global keyboard shortcuts
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const inInput =
        target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.tagName === 'SELECT' || target.isContentEditable);

      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPaletteOpen(!paletteOpen);
        setPaletteQuery('');
        setPaletteIndex(0);
        setGlobalHits(null);
      } else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'b') {
        e.preventDefault();
        toggleSidebar();
      } else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'i') {
        e.preventDefault();
        toggleInspector();
      } else if ((e.metaKey || e.ctrlKey) && e.shiftKey && e.key.toLowerCase() === 'e') {
        e.preventDefault();
        void triggerEmergencyStop();
      } else if (!inInput && e.key === '?') {
        e.preventDefault();
        setShortcutsOpen(!shortcutsOpen);
      } else if (e.key === 'Escape') {
        setPaletteOpen(false);
        setShortcutsOpen(false);
        setMobileOpen(false);
        setAccountOpen(false);
        setNotifOpen(false);
        setApprovalsOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [paletteOpen, shortcutsOpen, setPaletteOpen, setShortcutsOpen, toggleSidebar, toggleInspector, triggerEmergencyStop]);

  const paletteEntries = useMemo<PaletteEntry[]>(() => {
    const q = paletteQuery.trim().toLowerCase();
    const actionsList: PaletteEntry[] = [
      {
        id: 'act-new-chat',
        label: 'Start new AI conversation',
        hint: 'Action',
        keywords: 'new chat session clear',
        category: 'action',
        action: () => {
          createSession();
          setLocation('/chat');
        },
      },
      {
        id: 'act-eco',
        label: lowPowerMode ? 'Switch 3D Core to Full WebGL' : 'Switch 3D Core to iGPU Eco Mode',
        hint: 'Performance',
        keywords: 'gpu power eco 3d',
        category: 'action',
        action: () => setLowPowerMode(!lowPowerMode),
      },
      {
        id: 'act-motion',
        label: reducedMotion ? 'Enable full motion & 3D Core' : 'Enable reduced motion (2D Core)',
        hint: 'Accessibility',
        keywords: 'motion accessibility a11y',
        category: 'action',
        action: () => setReducedMotion(!reducedMotion),
      },
      {
        id: 'act-shortcuts',
        label: 'View keyboard shortcuts',
        hint: 'Help',
        keywords: 'keys hotkeys help',
        category: 'action',
        action: () => setShortcutsOpen(true),
      },
      {
        id: 'act-estop',
        label: 'Trigger Global Emergency Stop',
        hint: 'Safety',
        keywords: 'halt stop cancel desktop kill switch',
        category: 'action',
        action: () => void triggerEmergencyStop(),
      },
    ];

    const workspaceList: PaletteEntry[] = NAV_SECTIONS.flatMap((s) =>
      s.items.map((item) => ({
        id: `nav-${item.id}`,
        label: item.label,
        hint: s.title,
        path: item.path,
        keywords: item.keywords || '',
        category: 'workspace' as const,
      }))
    );

    const subviewList: PaletteEntry[] = SUBVIEW_SHORTCUTS.map((sv, idx) => ({
      id: `sub-${idx}`,
      label: sv.label,
      hint: sv.hint,
      path: sv.path,
      keywords: sv.keywords,
      category: 'subview' as const,
    }));

    const all = [...workspaceList, ...subviewList, ...actionsList];
    if (!q) return all;
    return all.filter(
      (x) =>
        x.label.toLowerCase().includes(q) ||
        x.hint.toLowerCase().includes(q) ||
        x.keywords.toLowerCase().includes(q)
    );
  }, [
    paletteQuery,
    createSession,
    setLocation,
    lowPowerMode,
    setLowPowerMode,
    reducedMotion,
    setReducedMotion,
    setShortcutsOpen,
    triggerEmergencyStop,
  ]);

  const executePaletteEntry = (entry: PaletteEntry) => {
    if (entry.action) entry.action();
    else if (entry.path) setLocation(entry.path);
    setPaletteOpen(false);
  };

  const runGlobalSearch = async () => {
    const q = paletteQuery.trim();
    if (q.length < 2) return;
    setSearchingGlobal(true);
    const res = await api.post<{ memories: any[]; research_sessions: any[]; code_hits: any[] }>(
      '/api/research/search-all',
      { query: q }
    );
    setSearchingGlobal(false);
    if (res.ok) setGlobalHits(res.data);
  };

  const handleQuickApproval = async (approvalId: string, approve: boolean) => {
    const endpoint = approve
      ? `/api/trust/approvals/${approvalId}/approve`
      : `/api/trust/approvals/${approvalId}/reject`;
    const res = await api.post(endpoint, {});
    if (res.ok) {
      await refreshApprovals();
    }
  };

  const handleSignOut = () => {
    clearAuthSession();
    window.dispatchEvent(new CustomEvent('jarvis:unauthorized'));
  };

  // Determine context-aware inspector focus
  const inspectorMode = useMemo(() => {
    if (location.startsWith('/desktop') || location.startsWith('/vision')) return 'desktop';
    if (location.startsWith('/agents') || location.startsWith('/workflows')) return 'execution';
    if (location.startsWith('/chat') || location === '/') return 'conversation';
    return 'telemetry';
  }, [location]);

  const renderNav = (compact: boolean) => (
    <nav aria-label="Primary workspaces" className="flex-1 overflow-y-auto px-2 py-2.5 space-y-3">
      <button
        type="button"
        onClick={() => {
          createSession();
          setLocation('/chat');
          setMobileOpen(false);
        }}
        title={compact ? 'New conversation' : undefined}
        className={`w-full flex h-8 items-center gap-2 rounded-lg border border-[var(--j-border-strong)] bg-[var(--j-surface)] hover:border-[var(--j-cyan)]/50 text-xs font-medium text-[var(--j-ice)] transition-colors cursor-pointer ${
          compact ? 'justify-center px-0' : 'px-2.5'
        }`}
      >
        <Plus size={14} className="text-[var(--j-cyan)] shrink-0" aria-hidden="true" />
        {compact ? <span className="sr-only">New conversation</span> : <span>New conversation</span>}
      </button>

      {NAV_SECTIONS.map((sec) => {
        const isGroupCollapsed = !compact && Boolean(collapsedGroups[sec.id]);
        return (
          <div key={sec.id} className={compact ? 'border-t border-[var(--j-border)] pt-2 first:border-t-0 first:pt-0' : ''}>
            {!compact && (
              <button
                type="button"
                onClick={() => setCollapsedGroups((prev) => ({ ...prev, [sec.id]: !prev[sec.id] }))}
                aria-expanded={!isGroupCollapsed}
                className="flex w-full items-center gap-1 px-2 py-1 text-[11px] font-medium text-[var(--j-muted)] hover:text-[var(--j-slate)] transition-colors cursor-pointer"
              >
                <ChevronRight
                  size={12}
                  className={`transition-transform duration-150 ${isGroupCollapsed ? '' : 'rotate-90'}`}
                  aria-hidden="true"
                />
                <span>{sec.title}</span>
              </button>
            )}
            {!isGroupCollapsed && (
              <div className="space-y-0.5 mt-0.5">
                {sec.items.map((item) => {
                  const active = location === item.path;
                  const Icon = item.icon;
                  return (
                    <Link
                      key={item.id}
                      href={item.path}
                      onClick={() => setMobileOpen(false)}
                      aria-current={active ? 'page' : undefined}
                      title={compact ? item.label : undefined}
                      className={`flex h-8 items-center justify-between gap-2 rounded-lg text-[12.5px] font-medium transition-colors ${
                        compact ? 'justify-center px-0' : 'px-2.5'
                      } ${
                        active
                          ? 'bg-[var(--j-interactive)] text-[var(--j-ice)] border border-[var(--j-border-strong)]'
                          : 'text-[var(--j-slate)] hover:text-[var(--j-ice)] hover:bg-[var(--j-surface)] border border-transparent'
                      }`}
                    >
                      <span className="flex items-center gap-2.5 min-w-0">
                        <Icon
                          size={15}
                          className={active ? 'text-[var(--j-cyan)] shrink-0' : 'text-[var(--j-muted)] shrink-0'}
                        />
                        {compact ? <span className="sr-only">{item.label}</span> : <span className="truncate">{item.label}</span>}
                      </span>
                      {!compact && item.id === 'trust' && pendingApprovalsCount > 0 && (
                        <span className="font-mono tabular-nums text-[10px] px-1.5 py-0.5 rounded bg-[var(--j-warning)]/15 text-[var(--j-warning)]">
                          {pendingApprovalsCount}
                        </span>
                      )}
                    </Link>
                  );
                })}
              </div>
            )}
          </div>
        );
      })}
    </nav>
  );

  return (
    <div className="flex h-[100dvh] w-full bg-[var(--j-canvas)] text-[var(--j-ice)] overflow-hidden">
      <a href="#main-workspace" className="skip-link">
        Skip to workspace
      </a>

      {/* Desktop Collapsible Left Rail */}
      <aside
        aria-label="Workspace sidebar"
        className={`hidden md:flex flex-col border-r border-[var(--j-border)] bg-[var(--j-rail)] transition-[width] duration-200 shrink-0 ${
          sidebarCollapsed ? 'w-14' : 'w-60'
        }`}
      >
        <div className={`h-13 flex items-center border-b border-[var(--j-border)] px-3 shrink-0 ${sidebarCollapsed ? 'justify-center' : 'justify-between'}`}>
          {!sidebarCollapsed && (
            <Link href="/" className="flex items-center gap-2.5 min-w-0 group">
              <div className="w-7 h-7 rounded-lg bg-[var(--j-surface)] border border-[var(--j-border-strong)] flex items-center justify-center shrink-0">
                <span
                  className="w-2.5 h-2.5 rounded-full transition-colors"
                  style={{
                    backgroundColor: backendConnected ? stateSpec.primary : '#e56b7a',
                    boxShadow: backendConnected ? `0 0 10px ${stateSpec.primary}` : 'none',
                  }}
                />
              </div>
              <div className="truncate">
                <div className="font-brand font-semibold text-sm tracking-tight text-[var(--j-ice)]">
                  JARVIS
                </div>
                <div className="font-mono text-[9.5px] text-[var(--j-muted)]">AI Operating Platform</div>
              </div>
            </Link>
          )}
          <button
            type="button"
            onClick={toggleSidebar}
            aria-label={sidebarCollapsed ? 'Expand navigation' : 'Collapse navigation'}
            title={`${sidebarCollapsed ? 'Expand' : 'Collapse'} sidebar (Ctrl+B)`}
            className="p-1.5 rounded-md text-[var(--j-muted)] hover:text-[var(--j-ice)] hover:bg-[var(--j-surface)] transition-colors cursor-pointer"
          >
            {sidebarCollapsed ? <PanelLeftOpen size={15} /> : <PanelLeftClose size={15} />}
          </button>
        </div>

        {renderNav(sidebarCollapsed)}

        {/* Operator Account Popover Footer */}
        <div ref={accountRef} className="relative p-2 border-t border-[var(--j-border)] shrink-0">
          {accountOpen && (
            <div
              role="menu"
              aria-label="Operator account menu"
              className="absolute bottom-full left-2 right-2 mb-2 min-w-[216px] rounded-xl border border-[var(--j-border-strong)] bg-[var(--j-surface-elevated)] p-1.5 shadow-2xl z-50"
            >
              <div className="px-2.5 py-2 border-b border-[var(--j-border)]">
                <div className="text-xs font-medium text-[var(--j-ice)] truncate">{user?.username || 'Operator'}</div>
                <div className="text-[11px] text-[var(--j-muted)] font-mono">{user?.role || 'admin'} session</div>
              </div>
              <div className="py-1 space-y-0.5">
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setAccountOpen(false);
                    setLocation('/settings');
                  }}
                  className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-xs text-[var(--j-slate)] hover:bg-[var(--j-interactive)] hover:text-[var(--j-ice)] cursor-pointer"
                >
                  <Settings size={13} /> User & model settings
                </button>
                <button
                  type="button"
                  role="menuitem"
                  onClick={() => {
                    setAccountOpen(false);
                    setShortcutsOpen(true);
                  }}
                  className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-xs text-[var(--j-slate)] hover:bg-[var(--j-interactive)] hover:text-[var(--j-ice)] cursor-pointer"
                >
                  <Keyboard size={13} /> Keyboard shortcuts
                </button>
              </div>
              <div className="pt-1 border-t border-[var(--j-border)]">
                <button
                  type="button"
                  role="menuitem"
                  onClick={handleSignOut}
                  className="flex w-full items-center gap-2 rounded-md px-2.5 py-1.5 text-xs text-[var(--j-danger)] hover:bg-[var(--j-danger)]/10 cursor-pointer"
                >
                  <LogOut size={13} /> Sign out
                </button>
              </div>
            </div>
          )}

          <button
            type="button"
            onClick={() => setAccountOpen((v) => !v)}
            aria-haspopup="menu"
            aria-expanded={accountOpen}
            aria-label="Operator account menu"
            className={`w-full flex items-center gap-2.5 rounded-lg p-1.5 hover:bg-[var(--j-surface)] transition-colors cursor-pointer ${
              sidebarCollapsed ? 'justify-center' : 'justify-between'
            }`}
          >
            <span className="flex items-center gap-2 min-w-0">
              <span className="w-7 h-7 rounded-md border border-[var(--j-border-strong)] bg-[var(--j-surface)] flex items-center justify-center font-mono text-[11px] font-medium text-[var(--j-cyan)] shrink-0">
                {getInitials(user?.username)}
              </span>
              {!sidebarCollapsed && (
                <span className="min-w-0 text-left">
                  <span className="block text-xs font-medium text-[var(--j-ice)] truncate">
                    {user?.username || 'Operator'}
                  </span>
                  <span className="block text-[10px] font-mono text-[var(--j-muted)] truncate">
                    {user?.role || 'admin'}
                  </span>
                </span>
              )}
            </span>
            {!sidebarCollapsed && <ChevronsUpDown size={13} className="text-[var(--j-muted)] shrink-0" />}
          </button>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-50 md:hidden flex"
          role="dialog"
          aria-modal="true"
          aria-label="Navigation drawer"
        >
          <div
            className="w-[min(82vw,300px)] bg-[var(--j-rail)] border-r border-[var(--j-border)] flex flex-col h-full shadow-2xl"
            style={{ paddingTop: 'var(--sat)', paddingBottom: 'var(--sab)' }}
          >
            <div className="h-14 flex items-center justify-between px-4 border-b border-[var(--j-border)] shrink-0">
              <div className="flex items-center gap-2.5">
                <span
                  className="w-2.5 h-2.5 rounded-full"
                  style={{
                    backgroundColor: backendConnected ? stateSpec.primary : '#e56b7a',
                    boxShadow: backendConnected ? `0 0 10px ${stateSpec.primary}` : 'none',
                  }}
                />
                <span className="font-brand font-semibold text-sm tracking-tight">JARVIS OS</span>
              </div>
              <button
                type="button"
                aria-label="Close navigation"
                onClick={() => setMobileOpen(false)}
                className="p-2 rounded-lg text-[var(--j-slate)] hover:text-[var(--j-ice)] hover:bg-[var(--j-surface)] cursor-pointer"
              >
                <X size={18} />
              </button>
            </div>
            <div className="flex-1 flex flex-col min-h-0 overflow-hidden [&_a]:h-10 [&_a]:text-[13px] [&>nav]:px-3 [&>nav]:py-3 [&>nav]:space-y-4">
              {renderNav(false)}
            </div>
            <div className="p-3 border-t border-[var(--j-border)] flex items-center justify-between gap-2 shrink-0 bg-[var(--j-canvas)]/50">
              <div className="flex items-center gap-2.5 min-w-0">
                <span className="w-8 h-8 rounded-lg border border-[var(--j-border-strong)] bg-[var(--j-surface)] flex items-center justify-center font-mono text-xs font-medium text-[var(--j-cyan)] shrink-0">
                  {getInitials(user?.username)}
                </span>
                <div className="min-w-0">
                  <div className="text-xs font-medium text-[var(--j-ice)] truncate">
                    {user?.username || 'Operator'}
                  </div>
                  <div className="text-[10px] font-mono text-[var(--j-muted)] truncate">
                    {user?.role || 'admin'}
                  </div>
                </div>
              </div>
              <button
                type="button"
                onClick={() => {
                  setMobileOpen(false);
                  handleSignOut();
                }}
                aria-label="Sign out"
                className="px-2.5 py-2 rounded-lg text-xs font-medium text-[var(--j-danger)] bg-[var(--j-danger)]/10 hover:bg-[var(--j-danger)]/20 flex items-center gap-1.5 cursor-pointer shrink-0"
              >
                <LogOut size={13} /> Sign out
              </button>
            </div>
          </div>
          <button
            type="button"
            aria-label="Close navigation backdrop"
            className="flex-1 bg-black/65 backdrop-blur-xs"
            onClick={() => setMobileOpen(false)}
          />
        </div>
      )}

      {/* Main Column */}
      <div className="flex-1 flex flex-col min-w-0 h-full overflow-hidden">
        {/* Top Architectural Bar — single crisp row on mobile, zero wrapping or overlap */}
        <header
          className="min-h-14 sm:h-13 border-b border-[var(--j-border)] bg-[var(--j-rail)]/95 backdrop-blur-md px-3.5 sm:px-5 flex items-center justify-between gap-2.5 sm:gap-3 shrink-0 z-30"
          style={{ paddingTop: 'var(--sat)' }}
        >
          <div className="flex items-center gap-2.5 min-w-0 flex-1">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="md:hidden p-2 -ml-1 rounded-lg text-[var(--j-slate)] hover:text-[var(--j-ice)] hover:bg-[var(--j-surface)] shrink-0 cursor-pointer"
              aria-label="Open navigation menu"
              aria-expanded={mobileOpen}
            >
              <Menu size={19} />
            </button>
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2 min-w-0">
                <h1 className="font-brand font-semibold text-[15px] text-[var(--j-ice)] truncate">
                  {title || 'Command Center'}
                </h1>
                <span aria-live="polite" className="shrink-0">
                  <span
                    className="sm:hidden inline-block w-2 h-2 rounded-full"
                    title={backendConnected ? (emergencyStopped ? 'Halted' : stateSpec.label) : 'Offline'}
                    style={{
                      backgroundColor: backendConnected
                        ? emergencyStopped
                          ? '#e56b7a'
                          : stateSpec.primary
                        : '#e56b7a',
                      boxShadow: backendConnected && !emergencyStopped ? `0 0 8px ${stateSpec.primary}` : 'none',
                    }}
                  />
                  <span className="hidden sm:inline-flex">
                    <StatusPill tone={backendConnected ? (emergencyStopped ? 'danger' : 'info') : 'danger'}>
                      <span
                        className="w-1.5 h-1.5 rounded-full shrink-0"
                        style={{
                          backgroundColor: backendConnected
                            ? emergencyStopped
                              ? '#e56b7a'
                              : stateSpec.primary
                            : '#e56b7a',
                        }}
                      />
                      {backendConnected ? (emergencyStopped ? 'Halted' : stateSpec.label) : 'Offline'}
                    </StatusPill>
                  </span>
                </span>
              </div>
              {subtitle && <p className="hidden md:block text-[11px] text-[var(--j-muted)] truncate">{subtitle}</p>}
            </div>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
            {actions && <div className="hidden md:flex items-center gap-1.5">{actions}</div>}

            {/* Global Search / Command Palette Trigger */}
            <button
              type="button"
              onClick={() => {
                setPaletteOpen(true);
                setPaletteQuery('');
                setPaletteIndex(0);
                setGlobalHits(null);
              }}
              className="flex items-center justify-center gap-2 p-2 sm:px-2.5 sm:py-1.5 rounded-lg bg-[var(--j-surface)] border border-[var(--j-border)] hover:border-[var(--j-border-strong)] text-xs text-[var(--j-slate)] hover:text-[var(--j-ice)] transition-colors cursor-pointer"
              aria-label="Open command palette and search"
              title="Command palette & global search (Ctrl+K)"
            >
              <Search size={14} aria-hidden="true" />
              <span className="hidden sm:inline">Search</span>
              <kbd className="hidden md:inline font-mono text-[10px] px-1 rounded bg-[var(--j-canvas)] text-[var(--j-muted)] border border-[var(--j-border)]">
                Ctrl+K
              </kbd>
            </button>

            {/* Quick Approval Center Popover */}
            <div ref={approvalsRef} className="relative">
              <button
                type="button"
                onClick={() => {
                  const next = !approvalsOpen;
                  setApprovalsOpen(next);
                  setNotifOpen(false);
                  if (next) void refreshApprovals();
                }}
                aria-label={`Approval center (${pendingApprovalsCount} pending)`}
                aria-expanded={approvalsOpen}
                className={`flex items-center gap-1.5 p-2 sm:px-2.5 sm:py-1.5 rounded-lg bg-[var(--j-surface)] border text-xs transition-colors cursor-pointer ${
                  pendingApprovalsCount > 0
                    ? 'border-[var(--j-warning)]/45 text-[var(--j-warning)]'
                    : 'border-[var(--j-border)] text-[var(--j-slate)] hover:text-[var(--j-ice)]'
                }`}
                title="Approval Center"
              >
                <ShieldAlert size={14} aria-hidden="true" />
                <span className="font-mono tabular-nums text-[11px]">{pendingApprovalsCount}</span>
              </button>

              {approvalsOpen && (
                <>
                  <div
                    className="fixed inset-0 z-40 bg-black/50 backdrop-blur-xs sm:hidden"
                    onClick={() => setApprovalsOpen(false)}
                    aria-hidden="true"
                  />
                  <div
                    role="dialog"
                    aria-label="Pending approvals"
                    className="fixed inset-x-4 top-[calc(4.25rem+var(--sat))] sm:inset-x-auto sm:top-auto sm:absolute sm:right-0 sm:mt-2 sm:w-96 rounded-xl border border-[var(--j-border-strong)] bg-[var(--j-surface-elevated)] shadow-2xl z-50 overflow-hidden"
                  >
                    <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--j-border)] bg-[var(--j-rail)]">
                      <span className="text-xs font-medium text-[var(--j-ice)]">Approval Center</span>
                      <Link
                        href="/trust"
                        onClick={() => setApprovalsOpen(false)}
                        className="text-[11px] text-[var(--j-cyan)] hover:underline"
                      >
                        Open Trust Center
                      </Link>
                    </div>
                    <div className="max-h-[60dvh] sm:max-h-72 overflow-y-auto p-2.5 space-y-2.5">
                      {pendingApprovals.length === 0 ? (
                        <div className="py-6 text-center text-xs text-[var(--j-muted)]">
                          No actions waiting for approval.
                        </div>
                      ) : (
                        pendingApprovals.map((a) => (
                          <div
                            key={a.id}
                            className="p-3 rounded-lg bg-[var(--j-surface)] border border-[var(--j-border)] space-y-2 text-xs"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-mono text-[var(--j-ice)] truncate">{a.tool_name}</span>
                              <StatusPill tone="warning">{a.risk_level}</StatusPill>
                            </div>
                            <pre className="max-h-32 overflow-auto whitespace-pre-wrap break-all text-[11px]">
                              {JSON.stringify({ target: a.target_resource, arguments: a.redacted_args }, null, 2)}
                            </pre>
                            {a.reason && <p className="text-[11px] text-[var(--j-slate)] line-clamp-2">{a.reason}</p>}
                            <div className="flex items-center gap-2">
                              <ActionButton
                                size="xs"
                                variant="success"
                                onClick={() => void handleQuickApproval(a.id, true)}
                                className="flex-1"
                              >
                                <Check size={12} /> Approve
                              </ActionButton>
                              <ActionButton
                                size="xs"
                                variant="danger"
                                onClick={() => void handleQuickApproval(a.id, false)}
                                className="flex-1"
                              >
                                <X size={12} /> Reject
                              </ActionButton>
                            </div>
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                </>
              )}
            </div>

            {/* Notification Center Popover */}
            <div ref={notifRef} className="relative">
              <button
                type="button"
                onClick={() => {
                  const next = !notifOpen;
                  setNotifOpen(next);
                  setApprovalsOpen(false);
                  if (next) markNotificationsRead();
                }}
                aria-label={`Notifications (${unreadCount} unread)`}
                aria-expanded={notifOpen}
                className="relative p-2 sm:p-1.5 rounded-lg bg-[var(--j-surface)] border border-[var(--j-border)] hover:border-[var(--j-border-strong)] text-[var(--j-slate)] hover:text-[var(--j-ice)] transition-colors cursor-pointer"
                title="Notifications"
              >
                <Bell size={14} aria-hidden="true" />
                {unreadCount > 0 && (
                  <span className="absolute -top-1 -right-1 w-2 h-2 rounded-full bg-[var(--j-cyan)]" />
                )}
              </button>

              {notifOpen && (
                <>
                  <div
                    className="fixed inset-0 z-40 bg-black/50 backdrop-blur-xs sm:hidden"
                    onClick={() => setNotifOpen(false)}
                    aria-hidden="true"
                  />
                  <div
                    role="dialog"
                    aria-label="Notification center"
                    className="fixed inset-x-4 top-[calc(4.25rem+var(--sat))] sm:inset-x-auto sm:top-auto sm:absolute sm:right-0 sm:mt-2 sm:w-80 rounded-xl border border-[var(--j-border-strong)] bg-[var(--j-surface-elevated)] shadow-2xl z-50 overflow-hidden"
                  >
                    <div className="flex items-center justify-between px-4 py-3 border-b border-[var(--j-border)] bg-[var(--j-rail)]">
                      <span className="text-xs font-medium text-[var(--j-ice)]">Notifications</span>
                      <Link
                        href="/monitor?tab=notifications"
                        onClick={() => setNotifOpen(false)}
                        className="text-[11px] text-[var(--j-cyan)] hover:underline"
                      >
                        View all
                      </Link>
                    </div>
                    <div className="max-h-[60dvh] sm:max-h-72 overflow-y-auto p-2.5 space-y-2">
                      {notifications.length === 0 ? (
                        <div className="py-6 text-center text-xs text-[var(--j-muted)]">
                          All quiet. No notifications yet.
                        </div>
                      ) : (
                        notifications.slice(0, 10).map((n) => (
                          <div
                            key={n.id}
                            className="p-3 rounded-lg bg-[var(--j-surface)] border border-[var(--j-border)] text-xs"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-medium text-[var(--j-ice)] truncate">{n.title}</span>
                              {n.timestamp && (
                                <span className="font-mono text-[10px] text-[var(--j-muted)] shrink-0">{n.timestamp}</span>
                              )}
                            </div>
                            {n.content && <p className="text-[11px] text-[var(--j-slate)] mt-1 line-clamp-2">{n.content}</p>}
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                </>
              )}
            </div>

            {/* Emergency Stop / Reset */}
            <button
              type="button"
              onClick={() => void (emergencyStopped ? resetEmergencyStop() : triggerEmergencyStop())}
              aria-label={emergencyStopped ? 'Reset Emergency Stop' : 'Global Emergency Stop'}
              className={`flex items-center gap-1.5 p-2 sm:px-2.5 sm:py-1.5 rounded-lg text-xs font-medium border transition-colors cursor-pointer ${
                emergencyStopped
                  ? 'bg-[var(--j-danger)]/20 text-[var(--j-danger)] border-[var(--j-danger)]'
                  : 'bg-[var(--j-surface)] text-[var(--j-danger)] border-[var(--j-border)] hover:border-[var(--j-danger)]/60'
              }`}
              title={
                emergencyStopped
                  ? 'Emergency Stop Active — click to reset (Admin)'
                  : 'Global Emergency Stop (Ctrl+Shift+E)'
              }
            >
              {emergencyStopped ? <RotateCcw size={14} /> : <OctagonAlert size={14} />}
              <span className="hidden lg:inline">{emergencyStopped ? 'Reset E-Stop' : 'E-Stop'}</span>
            </button>

            {/* Right Inspector Toggle (desktop/tablet) */}
            <button
              type="button"
              onClick={toggleInspector}
              aria-label={inspectorOpen ? 'Hide context inspector' : 'Show context inspector'}
              title="Toggle Context Inspector (Ctrl+I)"
              className={`hidden sm:inline-flex p-1.5 rounded-lg border transition-colors cursor-pointer ${
                inspectorOpen
                  ? 'bg-[var(--j-interactive)] border-[var(--j-border-strong)] text-[var(--j-ice)]'
                  : 'bg-[var(--j-surface)] border-[var(--j-border)] text-[var(--j-slate)] hover:text-[var(--j-ice)]'
              }`}
            >
              {inspectorOpen ? <PanelRightClose size={15} /> : <PanelRightOpen size={15} />}
            </button>
          </div>
        </header>

        {/* Optional Workspace Sub-navigation Bar (single-row scrollable tabs) */}
        {subbar && (
          <div className="border-b border-[var(--j-border)] bg-[var(--j-rail)]/70 px-3.5 sm:px-5 py-2.5 sm:py-2 flex items-center gap-3 overflow-x-auto hide-scrollbar shrink-0">
            {subbar}
          </div>
        )}

        {/* Honest Offline Connection Banner */}
        {!backendConnected && <OfflineBanner onReconnect={() => void reconnectBackend()} />}

        {/* Main Workspace + Context-Aware Right Inspector */}
        <div className="flex-1 flex min-h-0 overflow-hidden relative">
          <main
            id="main-workspace"
            tabIndex={-1}
            className="flex-1 overflow-y-auto px-4 pt-5 pb-28 sm:p-6 md:pb-6 focus:outline-none"
          >
            {/* Mobile Page Context Header & Actions (scrolls cleanly with content, zero top-bar crowding) */}
            {(subtitle || actions) && (
              <div className="md:hidden mb-5 space-y-3">
                {subtitle && (
                  <p className="text-xs text-[var(--j-slate)] leading-relaxed">{subtitle}</p>
                )}
                {actions && (
                  <div className="flex flex-wrap items-center gap-2">{actions}</div>
                )}
              </div>
            )}
            <ErrorBoundary>{children}</ErrorBoundary>
          </main>

          {inspectorOpen && (
            <>
              <button
                type="button"
                aria-label="Close inspector backdrop"
                onClick={toggleInspector}
                className="fixed inset-0 z-30 bg-black/55 backdrop-blur-xs xl:hidden"
              />
              <aside
                aria-label="Context-aware inspector"
                className="fixed inset-y-0 right-0 z-40 xl:static flex flex-col w-72 border-l border-[var(--j-border)] bg-[var(--j-rail)] shrink-0 shadow-2xl xl:shadow-none"
              >
              <div className="h-11 flex items-center justify-between px-3.5 border-b border-[var(--j-border)]">
                <span className="text-xs font-medium text-[var(--j-ice)] capitalize">
                  {inspectorMode === 'desktop'
                    ? 'Desktop Context'
                    : inspectorMode === 'execution'
                      ? 'Execution Context'
                      : inspectorMode === 'conversation'
                        ? 'Session Context'
                        : 'Runtime Telemetry'}
                </span>
                <button
                  type="button"
                  onClick={toggleInspector}
                  aria-label="Close inspector"
                  className="p-1 rounded text-[var(--j-muted)] hover:text-[var(--j-ice)] cursor-pointer"
                >
                  <X size={14} />
                </button>
              </div>

              <div className="flex-1 overflow-y-auto p-3.5 space-y-4 text-xs">
                {/* Compact Workspace AI Core Mode (avoid duplicate WebGL canvas on Home/Voice) */}
                {location !== '/' && location !== '/voice' && (
                  <div className="h-28 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] overflow-hidden">
                    <LivingCoreViewport mode="compact" showBadge={false} />
                  </div>
                )}

                {/* Core Status */}
                <div className="rounded-lg bg-[var(--j-surface)] border border-[var(--j-border)] p-3 space-y-2">
                  <div className="flex justify-between items-center">
                    <span className="text-[var(--j-slate)]">Core state</span>
                    <span className="font-mono text-[var(--j-cyan)]">{stateSpec.label}</span>
                  </div>
                  <div className="flex justify-between items-center">
                    <span className="text-[var(--j-slate)]">Model</span>
                    <span className="font-mono text-[var(--j-ice)] truncate max-w-[130px]">{selectedModel}</span>
                  </div>
                  <div className="flex justify-between items-center">
                    <span className="text-[var(--j-slate)]">Agent</span>
                    <span className="text-[var(--j-ice)] truncate max-w-[130px]">{selectedAgent}</span>
                  </div>
                  <div className="flex justify-between items-center">
                    <span className="text-[var(--j-slate)]">Approvals</span>
                    <Link href="/trust" className="font-mono text-[var(--j-warning)] hover:underline tabular-nums">
                      {pendingApprovalsCount} pending
                    </Link>
                  </div>
                </div>

                {/* Desktop Typing Context */}
                {(inspectorMode === 'desktop' || (desktopTyping && desktopTyping.state !== 'idle')) && (
                  <div className="rounded-lg bg-[var(--j-surface)] border border-[var(--j-border)] p-3 space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-[var(--j-ice)]">Desktop Engine</span>
                      <StatusPill tone={desktopTyping?.state === 'typing' ? 'success' : 'neutral'}>
                        {desktopTyping?.state || 'idle'}
                      </StatusPill>
                    </div>
                    {desktopTyping ? (
                      <>
                        <div className="flex justify-between text-[11px]">
                          <span className="text-[var(--j-slate)]">Target</span>
                          <span className="font-mono truncate max-w-[140px]">
                            {desktopTyping.target_process || desktopTyping.target_title || 'foreground'}
                          </span>
                        </div>
                        <div className="flex justify-between text-[11px]">
                          <span className="text-[var(--j-slate)]">Progress</span>
                          <span className="font-mono tabular-nums">
                            {desktopTyping.chars_typed}/{desktopTyping.chars_queued} ({Math.round(desktopTyping.wpm_actual || 0)} WPM)
                          </span>
                        </div>
                        <div className="w-full h-1.5 rounded-full bg-[var(--j-canvas)] overflow-hidden">
                          <div
                            className="h-full bg-[var(--j-success)] transition-all"
                            style={{ width: `${Math.min(100, desktopTyping.progress_pct || 0)}%` }}
                          />
                        </div>
                      </>
                    ) : (
                      <p className="text-[11px] text-[var(--j-muted)]">No active typing operation.</p>
                    )}
                  </div>
                )}

                {/* Recent Tool Activity */}
                <div>
                  <div className="text-[11px] font-medium text-[var(--j-muted)] mb-2">Recent tool activity</div>
                  {recentTools.length === 0 ? (
                    <div className="text-[11px] text-[var(--j-muted)] px-2 py-2 rounded-lg border border-dashed border-[var(--j-border)]">
                      Tool invocations appear here in real time.
                    </div>
                  ) : (
                    <div className="space-y-1.5">
                      {recentTools.slice(0, 7).map((tc) => (
                        <div
                          key={tc.id}
                          className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-lg bg-[var(--j-surface)] border border-[var(--j-border)]"
                        >
                          <span className="font-mono text-[11px] truncate text-[var(--j-ice)]">{tc.tool}</span>
                          <StatusPill
                            tone={tc.status === 'error' ? 'danger' : tc.status === 'success' ? 'success' : 'info'}
                          >
                            {tc.status}
                          </StatusPill>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* Live Execution Feed */}
                <div>
                  <div className="text-[11px] font-medium text-[var(--j-muted)] mb-2">Execution events</div>
                  {executionEvents.length === 0 ? (
                    <div className="text-[11px] text-[var(--j-muted)] px-2 py-2 rounded-lg border border-dashed border-[var(--j-border)]">
                      Listening for orchestration events.
                    </div>
                  ) : (
                    <div className="space-y-1.5">
                      {executionEvents.slice(0, 8).map((ev) => (
                        <div
                          key={ev.id}
                          className="px-2.5 py-1.5 rounded-lg bg-[var(--j-surface)] border border-[var(--j-border)] text-[11px]"
                        >
                          <div className="flex justify-between font-mono text-[10px] text-[var(--j-muted)]">
                            <span className="text-[var(--j-cyan)] truncate">{ev.type}</span>
                            <span className="tabular-nums">{ev.timestamp}</span>
                          </div>
                          <div className="text-[var(--j-slate)] truncate mt-0.5">{ev.summary}</div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </aside>
            </>
          )}
        </div>

        {/* Mobile Bottom Navigation Dock — spacious thumb-zone navigation */}
        <nav
          aria-label="Mobile quick navigation"
          className="md:hidden fixed bottom-0 inset-x-0 z-30 border-t border-[var(--j-border)] bg-[var(--j-rail)]/95 backdrop-blur-lg"
          style={{ paddingBottom: 'var(--sab)' }}
        >
          <div className="grid grid-cols-5 h-16 px-2">
            {[
              { id: 'home', label: 'Core', path: '/', icon: Home },
              { id: 'chat', label: 'Chat', path: '/chat', icon: MessageSquare },
              { id: 'voice', label: 'Voice', path: '/voice', icon: Mic },
              { id: 'desktop', label: 'Desktop', path: '/desktop', icon: Monitor },
            ].map((item) => {
              const Icon = item.icon;
              const active = location === item.path;
              return (
                <Link
                  key={item.id}
                  href={item.path}
                  aria-current={active ? 'page' : undefined}
                  className={`flex flex-col items-center justify-center gap-1 rounded-xl mx-0.5 my-1.5 transition-colors ${
                    active
                      ? 'text-[var(--j-cyan)] bg-[var(--j-cyan)]/10'
                      : 'text-[var(--j-slate)] hover:text-[var(--j-ice)]'
                  }`}
                >
                  <Icon size={18} aria-hidden="true" />
                  <span className="text-[10.5px] font-medium leading-none">{item.label}</span>
                </Link>
              );
            })}
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open all workspaces"
              className={`flex flex-col items-center justify-center gap-1 rounded-xl mx-0.5 my-1.5 transition-colors cursor-pointer ${
                mobileOpen
                  ? 'text-[var(--j-cyan)] bg-[var(--j-cyan)]/10'
                  : 'text-[var(--j-slate)] hover:text-[var(--j-ice)]'
              }`}
            >
              <Menu size={18} aria-hidden="true" />
              <span className="text-[10.5px] font-medium leading-none">More</span>
            </button>
          </div>
        </nav>
      </div>

      {/* Cmd/Ctrl+K Command Palette & Global Search */}
      {paletteOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Command palette and global search"
          className="fixed inset-0 z-50 bg-black/70 backdrop-blur-xs flex items-start justify-center pt-16 sm:pt-20 px-4"
          onClick={() => setPaletteOpen(false)}
        >
          <div
            className="w-full max-w-xl rounded-xl bg-[var(--j-surface-elevated)] border border-[var(--j-border-strong)] shadow-2xl overflow-hidden"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center gap-2.5 px-3.5 py-3 border-b border-[var(--j-border)]">
              <Command size={15} className="text-[var(--j-cyan)] shrink-0" aria-hidden="true" />
              <input
                autoFocus
                aria-label="Search workspaces and content"
                value={paletteQuery}
                onChange={(e) => {
                  setPaletteQuery(e.target.value);
                  setPaletteIndex(0);
                }}
                onKeyDown={(e) => {
                  if (e.key === 'ArrowDown') {
                    e.preventDefault();
                    setPaletteIndex((i) => Math.min(paletteEntries.length - 1, i + 1));
                  } else if (e.key === 'ArrowUp') {
                    e.preventDefault();
                    setPaletteIndex((i) => Math.max(0, i - 1));
                  } else if (e.key === 'Enter' && paletteEntries[paletteIndex]) {
                    e.preventDefault();
                    executePaletteEntry(paletteEntries[paletteIndex]);
                  }
                }}
                placeholder="Jump to workspace, run action, or search memory & code..."
                className="flex-1 bg-transparent text-sm text-[var(--j-ice)] placeholder-[var(--j-muted)] focus:outline-none"
              />
              {paletteQuery.trim().length >= 2 && (
                <ActionButton size="xs" variant="secondary" onClick={() => void runGlobalSearch()} disabled={searchingGlobal}>
                  <Sparkles size={11} /> {searchingGlobal ? 'Searching...' : 'Deep Search'}
                </ActionButton>
              )}
              <kbd className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-[var(--j-canvas)] border border-[var(--j-border)] text-[var(--j-muted)]">
                ESC
              </kbd>
            </div>

            <div className="max-h-96 overflow-y-auto p-1.5 space-y-0.5">
              {paletteEntries.slice(0, 20).map((item, idx) => (
                <button
                  key={item.id}
                  type="button"
                  onMouseEnter={() => setPaletteIndex(idx)}
                  onClick={() => executePaletteEntry(item)}
                  className={`w-full flex items-center justify-between px-3 py-2 rounded-lg text-left text-xs transition-colors cursor-pointer ${
                    idx === paletteIndex
                      ? 'bg-[var(--j-interactive)] text-[var(--j-ice)]'
                      : 'text-[var(--j-slate)] hover:bg-[var(--j-surface)]'
                  }`}
                >
                  <span className="font-medium truncate">{item.label}</span>
                  <span className="font-mono text-[10px] text-[var(--j-muted)] shrink-0 ml-2">{item.hint}</span>
                </button>
              ))}

              {globalHits && (
                <div className="mt-2 pt-2 border-t border-[var(--j-border)] px-2 pb-2 space-y-2 text-xs">
                  <div className="text-[11px] font-medium text-[var(--j-cyan)]">
                    Global Search Results ({globalHits.memories.length} memories · {globalHits.code_hits.length} code · {globalHits.research_sessions.length} research)
                  </div>
                  {globalHits.memories.slice(0, 3).map((m: any) => (
                    <button
                      key={m.id}
                      type="button"
                      onClick={() => {
                        setLocation('/memory');
                        setPaletteOpen(false);
                      }}
                      className="w-full text-left p-2 rounded-lg bg-[var(--j-surface)] border border-[var(--j-border)] hover:border-[var(--j-cyan)]/40"
                    >
                      <div className="font-mono text-[10px] text-[var(--j-violet)]">Memory · {m.category}</div>
                      <div className="text-[var(--j-ice)] truncate mt-0.5">{m.content}</div>
                    </button>
                  ))}
                  {globalHits.code_hits.slice(0, 3).map((c: any, i: number) => (
                    <button
                      key={i}
                      type="button"
                      onClick={() => {
                        setLocation('/developer');
                        setPaletteOpen(false);
                      }}
                      className="w-full text-left p-2 rounded-lg bg-[var(--j-surface)] border border-[var(--j-border)] hover:border-[var(--j-cyan)]/40"
                    >
                      <div className="font-mono text-[10px] text-[var(--j-cyan)]">{c.file}:{c.line}</div>
                      <div className="font-mono text-[11px] text-[var(--j-slate)] truncate mt-0.5">{c.snippet}</div>
                    </button>
                  ))}
                </div>
              )}

              {paletteEntries.length === 0 && !globalHits && (
                <div className="py-8 text-center text-xs text-[var(--j-muted)]">
                  No matching workspace. Click Deep Search to query memory, research, and codebase.
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Keyboard Shortcuts Modal */}
      {shortcutsOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Keyboard shortcuts"
          className="fixed inset-0 z-50 bg-black/70 backdrop-blur-xs flex items-center justify-center p-4"
          onClick={() => setShortcutsOpen(false)}
        >
          <div
            className="w-full max-w-md rounded-xl bg-[var(--j-surface-elevated)] border border-[var(--j-border-strong)] p-5 shadow-2xl space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 font-brand text-sm font-semibold">
                <Keyboard size={15} className="text-[var(--j-cyan)]" /> Keyboard Shortcuts
              </div>
              <button
                type="button"
                aria-label="Close shortcuts"
                onClick={() => setShortcutsOpen(false)}
                className="p-1 rounded text-[var(--j-muted)] hover:text-[var(--j-ice)]"
              >
                <X size={15} />
              </button>
            </div>
            <div className="space-y-2">
              {KEYBOARD_SHORTCUTS.map((s) => (
                <div
                  key={s.keys}
                  className="flex items-center justify-between gap-4 py-1.5 border-b border-[var(--j-border)] last:border-b-0 text-xs"
                >
                  <span className="text-[var(--j-slate)]">{s.desc}</span>
                  <kbd className="font-mono text-[11px] px-2 py-0.5 rounded bg-[var(--j-canvas)] border border-[var(--j-border-strong)] text-[var(--j-ice)] shrink-0">
                    {s.keys}
                  </kbd>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

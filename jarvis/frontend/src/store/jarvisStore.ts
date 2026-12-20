import { create } from 'zustand';
import { apiFetch, checkBackendHealth, getBaseUrl, getWebSocketTicket } from '../lib/api';
import { EffortLevel, HudLook, mapPresenceToAIState } from '../lib/orbStates';

export type AIState =
  | 'idle'
  | 'listening'
  | 'transcribing'
  | 'thinking'
  | 'planning'
  | 'researching'
  | 'coding'
  | 'executing'
  | 'desktop_typing'
  | 'speaking'
  | 'awaiting_approval'
  | 'paused'
  | 'success'
  | 'error'
  | 'offline';

export interface TaskStep {
  id: string;
  label: string;
  status: 'pending' | 'in-progress' | 'completed' | 'error' | 'awaiting_approval';
}

export interface CurrentTask {
  planId?: string;
  title: string;
  progress: number;
  steps: TaskStep[];
}

export interface Agent {
  id: string;
  name: string;
  type: string;
  status: 'active' | 'idle' | 'thinking';
  description: string;
}

export interface ToolCall {
  id: string;
  tool: string;
  timestamp: string;
  status: 'success' | 'running' | 'error';
  summary?: string;
}

export interface MemoryFragment {
  id: string;
  content: string;
  relevance: number;
}

export interface ChatAttachment {
  name: string;
  mimeType: string;
  isImage: boolean;
  previewUrl?: string;
  sizeBytes?: number;
}

export interface ChatToolResult {
  tool?: string;
  tool_name?: string;
  status?: string;
  summary?: string;
  output?: unknown;
  error?: string;
  approval_id?: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'jarvis';
  text: string;
  timestamp: string;
  provider?: string;
  model?: string;
  agent?: string;
  latencyMs?: number;
  planId?: string;
  plan?: Record<string, unknown> | null;
  toolResults?: ChatToolResult[];
  citations?: Array<{ id?: string; title?: string; url?: string; excerpt?: string }>;
  attachments?: ChatAttachment[];
  error?: boolean;
}

export interface ChatSession {
  id: string;
  title: string;
  projectContext: string;
  createdAt: string;
  updatedAt: string;
  messages: ChatMessage[];
}

export interface NotificationItem {
  id: string;
  title: string;
  content: string;
  level: 'info' | 'warning' | 'error' | 'success';
  timestamp: string;
  read: boolean;
}

export interface LogEntry {
  id: string;
  message: string;
  timestamp: string;
  type?: 'info' | 'warning' | 'error';
}

export interface ExecutionEvent {
  id: string;
  type: string;
  summary: string;
  timestamp: string;
}

export interface AudioFrequencies {
  bass: number;
  mid: number;
  high: number;
}

export interface DesktopTypingProgress {
  session_id: string;
  state: string;
  chars_queued: number;
  chars_typed: number;
  progress_pct: number;
  wpm_actual: number;
  target_title?: string;
  target_process: string;
}

const SESSIONS_STORAGE_KEY = 'JARVIS_CHAT_SESSIONS_V2';

function makeId(prefix = 'id'): string {
  return `${prefix}_${Math.random().toString(36).slice(2, 10)}`;
}

function nowTime(): string {
  return new Date().toLocaleTimeString('en-US', { hour12: false });
}

function createEmptySession(projectContext = ''): ChatSession {
  const iso = new Date().toISOString();
  return {
    id: makeId('sess'),
    title: 'New conversation',
    projectContext,
    createdAt: iso,
    updatedAt: iso,
    messages: [],
  };
}

function loadSavedSessions(): ChatSession[] {
  try {
    const raw = localStorage.getItem(SESSIONS_STORAGE_KEY);
    if (!raw) return [createEmptySession()];
    const parsed = JSON.parse(raw);
    if (Array.isArray(parsed) && parsed.length > 0) return parsed;
  } catch {
    // ignore corrupted storage
  }
  return [createEmptySession()];
}

function persistSessions(sessions: ChatSession[]): void {
  try {
    // Strip large base64 previews beyond 150 KB before persisting to localStorage
    const compact = sessions.slice(0, 25).map((s) => ({
      ...s,
      messages: s.messages.slice(-80).map((m) => ({
        ...m,
        attachments: m.attachments?.map((a) => ({
          ...a,
          previewUrl: a.previewUrl && a.previewUrl.length < 120_000 ? a.previewUrl : undefined,
        })),
      })),
    }));
    localStorage.setItem(SESSIONS_STORAGE_KEY, JSON.stringify(compact));
  } catch {
    // ignore storage quota errors
  }
}

function initialBoolPref(key: string, fallback: boolean): boolean {
  try {
    const saved = localStorage.getItem(key);
    if (saved !== null) return saved === 'true';
    if (key === 'JARVIS_REDUCED_MOTION' && typeof window !== 'undefined') {
      return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    }
    return fallback;
  } catch {
    return fallback;
  }
}

interface JarvisStore {
  aiState: AIState;
  setAIState: (state: AIState) => void;
  hudLook: HudLook;
  presenceEffort: EffortLevel;
  setHudLook: (look: HudLook) => void;
  fetchPresence: () => Promise<void>;
  toggleSentinelMode: (on?: boolean) => Promise<void>;
  syncPresenceState: (state: string, effort?: EffortLevel) => Promise<void>;
  workflowId: string | null;
  workflowRevision: number;
  activeCorrelationId: string | null;
  beginCommand: (correlationId: string) => void;
  finishCommand: (correlationId: string) => void;
  showWorkflow: (id: string) => void;

  reducedMotion: boolean;
  setReducedMotion: (v: boolean) => void;
  lowPowerMode: boolean;
  setLowPowerMode: (v: boolean) => void;

  sidebarCollapsed: boolean;
  toggleSidebar: () => void;
  inspectorOpen: boolean;
  toggleInspector: () => void;
  commandPaletteOpen: boolean;
  setCommandPaletteOpen: (open: boolean) => void;
  shortcutsOpen: boolean;
  setShortcutsOpen: (open: boolean) => void;

  selectedModel: string;
  setSelectedModel: (model: string) => void;
  selectedAgent: string;
  setSelectedAgent: (agent: string) => void;

  pendingApprovalsCount: number;
  setPendingApprovalsCount: (n: number) => void;
  emergencyStopped: boolean;
  setEmergencyStopped: (v: boolean) => void;
  desktopTyping: DesktopTypingProgress | null;
  setDesktopTyping: (p: DesktopTypingProgress | null) => void;

  currentTask: CurrentTask | null;
  setCurrentTask: (task: CurrentTask | null) => void;

  agents: Agent[];
  setAgents: (agents: Agent[]) => void;

  recentTools: ToolCall[];
  addToolCall: (call: ToolCall) => void;

  executionEvents: ExecutionEvent[];
  addExecutionEvent: (evt: Omit<ExecutionEvent, 'id' | 'timestamp'>) => void;

  notifications: NotificationItem[];
  addNotification: (n: Omit<NotificationItem, 'id' | 'timestamp' | 'read'>) => void;
  setServerNotifications: (items: Array<{ id: string | number; title: string; content: string; status?: string }>) => void;
  markNotificationsRead: () => void;

  memories: MemoryFragment[];

  // Multi-session chat history
  sessions: ChatSession[];
  activeSessionId: string;
  messages: ChatMessage[];
  createSession: (projectContext?: string) => string;
  selectSession: (sessionId: string) => void;
  deleteSession: (sessionId: string) => void;
  setSessionProjectContext: (projectContext: string) => void;
  addMessage: (
    text: string,
    isUser: boolean,
    meta?: Partial<Omit<ChatMessage, 'id' | 'role' | 'text' | 'timestamp'>>
  ) => void;
  updateLastJarvisMessage: (
    text: string,
    meta?: Partial<Omit<ChatMessage, 'id' | 'role' | 'text' | 'timestamp'>>
  ) => void;
  clearMessages: () => void;

  audioAmplitude: number;
  setAudioAmplitude: (amp: number) => void;
  audioFrequencies: AudioFrequencies;
  setAudioFrequencies: (freq: AudioFrequencies) => void;

  logs: LogEntry[];
  addLog: (log: Omit<LogEntry, 'id' | 'timestamp'>) => void;

  alertActive: boolean;
  alertMessage: string | null;

  whatsappStatus: 'disconnected' | 'waiting_qr' | 'connected';
  whatsappQr: string | null;
  whatsappPairingCode: string | null;
  telegramStatus: 'disconnected' | 'connected';

  backendConnected: boolean;
  setBackendConnected: (connected: boolean) => void;

  connectWebSocket: () => void;
  reconnectBackend: () => Promise<boolean>;
  triggerEmergencyStop: () => Promise<void>;
  resetEmergencyStop: () => Promise<boolean>;
}

let wsInstance: WebSocket | null = null;
let sseInstance: EventSource | null = null;

const initialSessions = loadSavedSessions();
const initialActiveId = initialSessions[0].id;

export const useJarvisStore = create<JarvisStore>((set, get) => ({
  aiState: 'idle',
  setAIState: (state) => set({ aiState: state }),
  workflowId: null,
  workflowRevision: 0,
  hudLook: 'orb',
  presenceEffort: 'easy',
  setHudLook: (hudLook) => set({ hudLook }),
  fetchPresence: async () => {
    try {
      const res = await apiFetch('/api/presence');
      if (!res.ok) return;
      const data = res.data as { look?: string; effort?: string; state?: string } | undefined;
      if (!data) return;
      const look: HudLook = data.look === 'humanoid' ? 'humanoid' : 'orb';
      const effort: EffortLevel =
        data.effort === 'hard' || data.effort === 'normal' ? data.effort : 'easy';
      set({ hudLook: look, presenceEffort: effort });
      if (data.state && data.state !== 'idle') {
        set({ aiState: mapPresenceToAIState(data.state) });
      }
    } catch {
      // ignore offline presence fetch
    }
  },
  toggleSentinelMode: async (on) => {
    const nextOn = typeof on === 'boolean' ? on : get().hudLook !== 'humanoid';
    const nextLook: HudLook = nextOn ? 'humanoid' : 'orb';
    set({ hudLook: nextLook });
    try {
      const res = await apiFetch('/api/presence/sentinel', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ on: nextOn }),
      });
      if (res.ok) {
        const data = res.data as { look?: string } | undefined;
        set({ hudLook: data?.look === 'humanoid' ? 'humanoid' : 'orb' });
      }
    } catch {
      // keep optimistic local look if offline
    }
  },
  syncPresenceState: async (state, effort) => {
    try {
      await apiFetch('/api/presence', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          state,
          ...(effort ? { effort } : {}),
          source: 'web_hud',
        }),
      });
    } catch {
      // best-effort sync
    }
  },
  activeCorrelationId: null,
  beginCommand: (activeCorrelationId) => set({ activeCorrelationId, aiState: 'thinking', workflowId: null }),
  finishCommand: (correlationId) => {
    if (get().activeCorrelationId === correlationId) set({ activeCorrelationId: null });
  },
  showWorkflow: (workflowId) => set((state) => ({ workflowId, workflowRevision: state.workflowRevision + 1 })),

  reducedMotion: initialBoolPref('JARVIS_REDUCED_MOTION', false),
  setReducedMotion: (v) => {
    try {
      localStorage.setItem('JARVIS_REDUCED_MOTION', String(v));
    } catch {
      // ignore
    }
    set({ reducedMotion: v });
  },

  lowPowerMode: initialBoolPref('JARVIS_LOW_POWER_MODE', false),
  setLowPowerMode: (v) => {
    try {
      localStorage.setItem('JARVIS_LOW_POWER_MODE', String(v));
    } catch {
      // ignore
    }
    set({ lowPowerMode: v });
  },

  sidebarCollapsed: initialBoolPref('JARVIS_SIDEBAR_COLLAPSED', false),
  toggleSidebar: () =>
    set((s) => {
      const next = !s.sidebarCollapsed;
      try {
        localStorage.setItem('JARVIS_SIDEBAR_COLLAPSED', String(next));
      } catch {
        // ignore
      }
      return { sidebarCollapsed: next };
    }),

  inspectorOpen: initialBoolPref('JARVIS_INSPECTOR_OPEN', false),
  toggleInspector: () =>
    set((s) => {
      const next = !s.inspectorOpen;
      try {
        localStorage.setItem('JARVIS_INSPECTOR_OPEN', String(next));
      } catch {
        // ignore
      }
      return { inspectorOpen: next };
    }),

  commandPaletteOpen: false,
  setCommandPaletteOpen: (open) => set({ commandPaletteOpen: open }),
  shortcutsOpen: false,
  setShortcutsOpen: (open) => set({ shortcutsOpen: open }),

  selectedModel: 'auto',
  setSelectedModel: (selectedModel) => set({ selectedModel }),
  selectedAgent: 'Jarvis Orchestrator',
  setSelectedAgent: (selectedAgent) => set({ selectedAgent }),

  pendingApprovalsCount: 0,
  setPendingApprovalsCount: (pendingApprovalsCount) => set({ pendingApprovalsCount }),
  emergencyStopped: false,
  setEmergencyStopped: (emergencyStopped) => set({ emergencyStopped }),
  desktopTyping: null,
  setDesktopTyping: (desktopTyping) => set({ desktopTyping }),

  currentTask: null,
  setCurrentTask: (task) => set({ currentTask: task }),

  agents: [],
  setAgents: (agents) => set({ agents }),

  recentTools: [],
  addToolCall: (call) => set((state) => ({ recentTools: [call, ...state.recentTools].slice(0, 30) })),

  executionEvents: [],
  addExecutionEvent: (evt) =>
    set((state) => ({
      executionEvents: [
        {
          ...evt,
          id: makeId('evt'),
          timestamp: nowTime(),
        },
        ...state.executionEvents,
      ].slice(0, 50),
    })),

  notifications: [],
  addNotification: (n) =>
    set((state) => ({
      notifications: [
        { ...n, id: makeId('ntf'), timestamp: nowTime(), read: false },
        ...state.notifications,
      ].slice(0, 40),
    })),
  setServerNotifications: (items) =>
    set((state) => {
      const existingIds = new Set(state.notifications.map((n) => n.id));
      const merged = [...state.notifications];
      for (const item of items) {
        const sid = `srv_${item.id}`;
        if (!existingIds.has(sid)) {
          merged.push({
            id: sid,
            title: item.title || 'Notification',
            content: item.content || '',
            level: item.status === 'failed' ? 'error' : 'info',
            timestamp: '',
            read: item.status === 'read' || item.status === 'sent',
          });
        }
      }
      return { notifications: merged.slice(0, 50) };
    }),
  markNotificationsRead: () =>
    set((state) => ({
      notifications: state.notifications.map((n) => ({ ...n, read: true })),
    })),

  memories: [],

  sessions: initialSessions,
  activeSessionId: initialActiveId,
  messages: initialSessions[0].messages,

  createSession: (projectContext = '') => {
    const fresh = createEmptySession(projectContext);
    set((state) => {
      const nextSessions = [fresh, ...state.sessions];
      persistSessions(nextSessions);
      return {
        sessions: nextSessions,
        activeSessionId: fresh.id,
        messages: fresh.messages,
      };
    });
    return fresh.id;
  },

  selectSession: (sessionId) => {
    const found = get().sessions.find((s) => s.id === sessionId);
    if (!found) return;
    set({ activeSessionId: found.id, messages: found.messages });
  },

  deleteSession: (sessionId) => {
    set((state) => {
      const remaining = state.sessions.filter((s) => s.id !== sessionId);
      const nextSessions = remaining.length > 0 ? remaining : [createEmptySession()];
      const active =
        state.activeSessionId === sessionId ? nextSessions[0] : nextSessions.find((s) => s.id === state.activeSessionId) || nextSessions[0];
      persistSessions(nextSessions);
      return {
        sessions: nextSessions,
        activeSessionId: active.id,
        messages: active.messages,
      };
    });
  },

  setSessionProjectContext: (projectContext) => {
    set((state) => {
      const nextSessions = state.sessions.map((s) =>
        s.id === state.activeSessionId ? { ...s, projectContext, updatedAt: new Date().toISOString() } : s
      );
      persistSessions(nextSessions);
      return { sessions: nextSessions };
    });
  },

  addMessage: (text, isUser, meta) =>
    set((state) => {
      const msg: ChatMessage = {
        id: makeId('msg'),
        role: isUser ? 'user' : 'jarvis',
        text,
        timestamp: nowTime(),
        ...meta,
      };
      const nextMessages = [...state.messages, msg];
      const nextSessions = state.sessions.map((s) => {
        if (s.id !== state.activeSessionId) return s;
        const derivedTitle =
          s.title === 'New conversation' && isUser && text.trim()
            ? text.replace(/^\[Attached:[^\]]+\]\s*/i, '').trim().slice(0, 56) || 'New conversation'
            : s.title;
        return {
          ...s,
          title: derivedTitle,
          updatedAt: new Date().toISOString(),
          messages: nextMessages,
        };
      });
      persistSessions(nextSessions);
      return { messages: nextMessages, sessions: nextSessions };
    }),

  updateLastJarvisMessage: (text, meta) =>
    set((state) => {
      const copy = [...state.messages];
      let updated = false;
      for (let i = copy.length - 1; i >= 0; i--) {
        if (copy[i].role === 'jarvis') {
          copy[i] = { ...copy[i], text, ...meta };
          updated = true;
          break;
        }
      }
      if (!updated) {
        copy.push({
          id: makeId('msg'),
          role: 'jarvis',
          text,
          timestamp: nowTime(),
          ...meta,
        });
      }
      const nextSessions = state.sessions.map((s) =>
        s.id === state.activeSessionId
          ? { ...s, updatedAt: new Date().toISOString(), messages: copy }
          : s
      );
      persistSessions(nextSessions);
      return { messages: copy, sessions: nextSessions };
    }),

  clearMessages: () =>
    set((state) => {
      const nextSessions = state.sessions.map((s) =>
        s.id === state.activeSessionId
          ? { ...s, title: 'New conversation', updatedAt: new Date().toISOString(), messages: [] }
          : s
      );
      persistSessions(nextSessions);
      return { messages: [], sessions: nextSessions };
    }),

  audioAmplitude: 0,
  setAudioAmplitude: (amp) => set({ audioAmplitude: amp }),
  audioFrequencies: { bass: 0, mid: 0, high: 0 },
  setAudioFrequencies: (audioFrequencies) => set({ audioFrequencies }),

  logs: [],
  addLog: (log) =>
    set((state) => ({
      logs: [
        ...state.logs,
        {
          ...log,
          id: makeId('log'),
          timestamp: nowTime(),
        },
      ].slice(-100),
    })),

  alertActive: false,
  alertMessage: null,

  whatsappStatus: 'disconnected',
  whatsappQr: null,
  whatsappPairingCode: null,
  telegramStatus: 'disconnected',

  backendConnected: false,
  setBackendConnected: (connected: boolean) =>
    set((s) => ({
      backendConnected: connected,
      aiState: !connected ? 'offline' : s.aiState === 'offline' ? 'idle' : s.aiState,
    })),

  triggerEmergencyStop: async () => {
    const res = await apiFetch('/api/desktop/emergency-stop', { method: 'POST' });
    if (res.ok) {
      set({ emergencyStopped: true, aiState: 'paused' });
      get().addLog({ message: 'Emergency stop active: autonomous and desktop execution halted.', type: 'warning' });
      get().addNotification({
        title: 'Emergency stop activated',
        content: 'Autonomous plans and desktop input are halted until an admin resets execution.',
        level: 'warning',
      });
    }
  },

  resetEmergencyStop: async () => {
    const res = await apiFetch('/api/desktop/emergency-reset', { method: 'POST' });
    if (res.ok) {
      set({ emergencyStopped: false, aiState: 'idle' });
      get().addLog({ message: 'Emergency stop cleared. Execution ready.', type: 'info' });
      return true;
    }
    return false;
  },

  reconnectBackend: async () => {
    const ok = await checkBackendHealth();
    get().setBackendConnected(ok);
    if (ok) {
      if (wsInstance) {
        try {
          wsInstance.close();
        } catch {
          // ignore
        }
        wsInstance = null;
      }
      get().connectWebSocket();
    }
    return ok;
  },

  connectWebSocket: async () => {
    if (wsInstance) return;
    get().addLog({ message: 'Establishing real-time telemetry link...' });

    const base = await getBaseUrl();
    const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = base ? base.replace(/^http/, 'ws') : `${wsProtocol}//${window.location.host}`;

    const ticket = await getWebSocketTicket('/api/hud/ws');
    if (!ticket) return;
    const wsUrl = new URL(`${host}/api/hud/ws`);
    wsUrl.searchParams.set('ticket', ticket);
    wsInstance = new WebSocket(wsUrl.toString());

    const handleEventPayload = (msg: any) => {
      if (!msg || !msg.type) return;
      if (msg.type.startsWith('approval.') || msg.type === 'workflow.cancelled') {
        window.dispatchEvent(new Event('jarvis:approvals-changed'));
      }
      const workflowId = msg.data?.plan_id;
      const current = get();
      const matchesCommand = current.activeCorrelationId && msg.data?.correlation_id === current.activeCorrelationId;
      const matchesWorkflow = workflowId && workflowId === current.workflowId;

      if (workflowId && !current.activeCorrelationId && msg.type === 'planner.plan_created') {
        get().showWorkflow(workflowId);
      }
      if (workflowId && (matchesCommand || matchesWorkflow)) {
        if (msg.type === 'intent.resolved' && msg.data.complexity === 'workflow') set({ aiState: 'planning' });
        if (msg.type === 'planner.plan_created' || matchesWorkflow) get().showWorkflow(workflowId);
        if (msg.type === 'agent.started' || msg.type === 'executor.tool_started') {
          const aid = String(msg.data?.agent_id || '').toLowerCase();
          if (aid.includes('research')) set({ aiState: 'researching' });
          else if (aid.includes('coding') || aid.includes('backend') || aid.includes('frontend')) set({ aiState: 'coding' });
          else set({ aiState: 'executing' });
        }
        if (msg.type === 'approval.required') {
          set({ aiState: 'awaiting_approval' });
          get().addNotification({
            title: 'Approval required',
            content: msg.data?.reason || msg.data?.tool_name || 'A protected action awaits review.',
            level: 'warning',
          });
        }
        if (msg.type === 'workflow.paused') set({ aiState: 'paused' });
        if (msg.type === 'workflow.completed') set({ aiState: 'success' });
        if (msg.type === 'workflow.failed') set({ aiState: 'error' });
        if (msg.type === 'workflow.cancelled') set({ aiState: 'idle' });
      }

      if (msg.type === 'voice.wake_word' && msg.source === 'wake_word') {
        get().addNotification({
          title: 'Wake phrase detected',
          content: 'Open Voice and press the microphone to speak. No command was sent.',
          level: 'info',
        });
      } else if (msg.type === 'presence.updated') {
        const look: HudLook = msg.data?.look === 'humanoid' ? 'humanoid' : 'orb';
        const effort: EffortLevel =
          msg.data?.effort === 'hard' || msg.data?.effort === 'normal' ? msg.data.effort : 'easy';
        set({
          hudLook: look,
          presenceEffort: effort,
          aiState: mapPresenceToAIState(msg.data?.state),
        });
      } else if (msg.type === 'voice.state_changed') {
        const vs = msg.data?.state;
        if (vs === 'processing') set({ aiState: 'thinking' });
        else if (['idle', 'listening', 'transcribing', 'executing', 'speaking', 'error'].includes(vs)) {
          set({ aiState: vs });
        }
      } else if (msg.type.startsWith('desktop.typing_')) {
        set({ desktopTyping: msg.data as DesktopTypingProgress });
        if (msg.type === 'desktop.typing_started' || msg.type === 'desktop.typing_progress') {
          set({ aiState: 'desktop_typing' });
        } else if (msg.type === 'desktop.typing_completed') {
          const state = msg.data?.state;
          set({ aiState: state === 'completed' ? 'success' : state === 'cancelled' ? 'idle' : 'error' });
        } else if (msg.type === 'desktop.typing_error') {
          set({ aiState: 'error' });
        }
      } else if (msg.type === 'system.ready') {
        get().addLog({ message: `Core ready. Tools loaded: ${msg.data?.tools_registered || 0}` });
      } else if (msg.type === 'whatsapp.qr') {
        set({ whatsappStatus: 'waiting_qr', whatsappQr: msg.data.payload });
      } else if (msg.type === 'whatsapp.pairing_code') {
        set({ whatsappStatus: 'waiting_qr', whatsappPairingCode: msg.data.payload });
      } else if (msg.type === 'whatsapp.error') {
        get().addLog({ message: `[WhatsApp] ${msg.data.payload || 'Connection error'}`, type: 'error' });
      } else if (msg.type === 'whatsapp.status') {
        set({
          whatsappStatus: msg.data.payload,
          ...(msg.data.payload === 'connected' ? { whatsappQr: null, whatsappPairingCode: null } : {}),
        });
      } else if (msg.type === 'telegram.status') {
        set({ telegramStatus: msg.data.payload });
      } else if (['executor.tool_started', 'executor.tool_completed', 'executor.tool_failed'].includes(msg.type)) {
        const toolName = msg.data?.tool || msg.data?.tool_name || 'tool';
        get().addToolCall({
          id: makeId('tc'),
          tool: toolName,
          timestamp: nowTime(),
          status: msg.type === 'executor.tool_failed' ? 'error' : msg.type === 'executor.tool_completed' ? 'success' : 'running',
          summary: msg.data?.summary || msg.data?.error || undefined,
        });
        get().addExecutionEvent({ type: msg.type, summary: `${toolName} · ${msg.type.split('.')[1]}` });
      } else if (msg.type.startsWith('planner.') || msg.type.startsWith('agent.') || msg.type.startsWith('approval.') || msg.type.startsWith('watcher.')) {
        get().addExecutionEvent({
          type: msg.type,
          summary: msg.data?.description || msg.data?.goal || msg.data?.agent_id || msg.type,
        });
      } else if (['hud.notification', 'reminder.triggered', 'recommendation.available'].includes(msg.type)) {
        const { title, message, level } = msg.data || {};
        get().addNotification({
          title: title || 'Jarvis Update',
          content: message || '',
          level: level === 'error' ? 'error' : level === 'warning' ? 'warning' : 'info',
        });
        get().addLog({
          message: `[${String(level || 'info').toUpperCase()}] ${title}: ${message}`,
          type: level === 'error' || level === 'warning' ? 'error' : 'info',
        });
        if (level === 'warning' || level === 'error') {
          set({ alertActive: true, alertMessage: title });
          setTimeout(() => set({ alertActive: false, alertMessage: null }), 5000);
        }
      }
    };

    wsInstance.onopen = () => {
      set((s) => ({
        backendConnected: true,
        aiState: s.aiState === 'offline' ? 'idle' : s.aiState,
      }));
      void get().fetchPresence();
      get().addLog({ message: 'Live telemetry WebSocket connected.' });
    };

    wsInstance.onmessage = (event) => {
      try {
        handleEventPayload(JSON.parse(event.data));
      } catch (err) {
        console.error('Error parsing WS message:', err);
      }
    };

    wsInstance.onclose = async () => {
      set({ backendConnected: false });
      wsInstance = null;
      if (!sseInstance && typeof EventSource !== 'undefined') {
        try {
          const sseTicket = await getWebSocketTicket('/api/hud/events/stream');
          if (sseTicket) {
            const sseUrl = `${base}/api/hud/events/stream?ticket=${encodeURIComponent(sseTicket)}`;
            sseInstance = new EventSource(sseUrl);
            sseInstance.onmessage = (e) => {
              try {
                handleEventPayload(JSON.parse(e.data));
              } catch {
                // ignore heartbeat
              }
            };
            sseInstance.onerror = () => {
              sseInstance?.close();
              sseInstance = null;
            };
          }
        } catch {
          // ignore
        }
      }
      setTimeout(() => {
        get().connectWebSocket();
      }, 5000);
    };
  },
}));

import { create } from 'zustand';
import { apiFetch, getBaseUrl, getWebSocketTicket } from '../lib/api';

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

interface TaskStep {
  id: string;
  label: string;
  status: 'pending' | 'in-progress' | 'completed' | 'error' | 'awaiting_approval';
}

interface CurrentTask {
  planId?: string;
  title: string;
  progress: number;
  steps: TaskStep[];
}

interface Agent {
  id: string;
  name: string;
  type: string;
  status: 'active' | 'idle' | 'thinking';
  description: string;
}

interface ToolCall {
  id: string;
  tool: string;
  timestamp: string;
  status: 'success' | 'running' | 'error';
}

interface MemoryFragment {
  id: string;
  content: string;
  relevance: number;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'jarvis';
  text: string;
  timestamp: string;
  provider?: string;
  model?: string;
  planId?: string;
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
  target_title: string;
  target_process: string;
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

  memories: MemoryFragment[];

  messages: ChatMessage[];
  addMessage: (text: string, isUser: boolean, meta?: { provider?: string; model?: string; planId?: string }) => void;
  updateLastJarvisMessage: (text: string, meta?: { provider?: string; model?: string; planId?: string }) => void;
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
  triggerEmergencyStop: () => Promise<void>;
}

let wsInstance: WebSocket | null = null;
let sseInstance: EventSource | null = null;

export const useJarvisStore = create<JarvisStore>((set, get) => ({
  aiState: 'idle',
  setAIState: (state) => set({ aiState: state }),
  workflowId: null,
  workflowRevision: 0,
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

  inspectorOpen: initialBoolPref('JARVIS_INSPECTOR_OPEN', true),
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
  addToolCall: (call) => set((state) => ({ recentTools: [call, ...state.recentTools].slice(0, 20) })),

  executionEvents: [],
  addExecutionEvent: (evt) =>
    set((state) => ({
      executionEvents: [
        {
          ...evt,
          id: Math.random().toString(36).substring(2, 9),
          timestamp: new Date().toLocaleTimeString('en-US', { hour12: false }),
        },
        ...state.executionEvents,
      ].slice(0, 40),
    })),

  memories: [],

  messages: [],
  addMessage: (text, isUser, meta) =>
    set((state) => ({
      messages: [
        ...state.messages,
        {
          id: Math.random().toString(36).substring(2, 9),
          role: isUser ? 'user' : 'jarvis',
          text,
          timestamp: new Date().toLocaleTimeString('en-US', { hour12: false }),
          ...meta,
        },
      ],
    })),
  updateLastJarvisMessage: (text, meta) =>
    set((state) => {
      const copy = [...state.messages];
      for (let i = copy.length - 1; i >= 0; i--) {
        if (copy[i].role === 'jarvis') {
          copy[i] = { ...copy[i], text, ...meta };
          return { messages: copy };
        }
      }
      copy.push({
        id: Math.random().toString(36).substring(2, 9),
        role: 'jarvis',
        text,
        timestamp: new Date().toLocaleTimeString('en-US', { hour12: false }),
        ...meta,
      });
      return { messages: copy };
    }),
  clearMessages: () => set({ messages: [] }),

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
          id: Math.random().toString(36).substring(2, 9),
          timestamp: new Date().toLocaleTimeString('en-US', { hour12: false }),
        },
      ].slice(-80),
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
    await apiFetch('/api/desktop/emergency-stop', { method: 'POST' });
    set({ emergencyStopped: true, aiState: 'paused' });
    get().addLog({ message: 'EMERGENCY STOP triggered: autonomous & desktop actions halted.', type: 'warning' });
  },

  connectWebSocket: async () => {
    if (wsInstance) return;
    get().addLog({ message: 'Establishing real-time telemetry link to Core...' });

    const base = await getBaseUrl();
    const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = base ? base.replace(/^http/, 'ws') : `${wsProtocol}//${window.location.host}`;

    const ticket = await getWebSocketTicket('/api/hud/ws');
    const wsUrl = new URL(`${host}/api/hud/ws`);
    if (ticket) wsUrl.searchParams.set('ticket', ticket);
    wsInstance = new WebSocket(wsUrl.toString());

    const handleEventPayload = (msg: any) => {
      if (!msg || !msg.type) return;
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
        if (msg.type === 'approval.required') set({ aiState: 'awaiting_approval' });
        if (msg.type === 'workflow.paused') set({ aiState: 'paused' });
        if (msg.type === 'workflow.completed') set({ aiState: 'success' });
        if (msg.type === 'workflow.failed') set({ aiState: 'error' });
        if (msg.type === 'workflow.cancelled') set({ aiState: 'idle' });
      }

      if (msg.type === 'voice.state_changed') {
        const vs = msg.data?.state as AIState | undefined;
        if (vs) set({ aiState: vs });
      } else if (msg.type.startsWith('desktop.typing_')) {
        set({ desktopTyping: msg.data as DesktopTypingProgress });
        if (msg.type === 'desktop.typing_started' || msg.type === 'desktop.typing_progress') {
          set({ aiState: 'desktop_typing' });
        } else if (msg.type === 'desktop.typing_completed') {
          set({ aiState: 'success' });
        } else if (msg.type === 'desktop.typing_error') {
          set({ aiState: 'error' });
        }
      } else if (msg.type === 'system.ready') {
        get().addLog({ message: `Core system ready. Tools loaded: ${msg.data?.tools_registered || 0}` });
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
          id: Math.random().toString(36).slice(2, 8),
          tool: toolName,
          timestamp: new Date().toLocaleTimeString('en-US', { hour12: false }),
          status: msg.type === 'executor.tool_failed' ? 'error' : msg.type === 'executor.tool_completed' ? 'success' : 'running',
        });
        get().addExecutionEvent({ type: msg.type, summary: `${toolName}: ${msg.type.split('.')[1]}` });
      } else if (msg.type.startsWith('planner.') || msg.type.startsWith('agent.') || msg.type.startsWith('approval.') || msg.type.startsWith('watcher.')) {
        get().addExecutionEvent({
          type: msg.type,
          summary: msg.data?.description || msg.data?.goal || msg.data?.agent_id || msg.type,
        });
      } else if (['hud.notification', 'reminder.triggered', 'recommendation.available'].includes(msg.type)) {
        const { title, message, level } = msg.data;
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
      get().addLog({ message: 'WebSocket connected. Live execution telemetry active.' });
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

import { create } from 'zustand';
import { getBaseUrl, getWebSocketTicket } from '../lib/api';

export type AIState = 'idle' | 'listening' | 'thinking' | 'planning' | 'executing' | 'awaiting_approval' | 'speaking' | 'error' | 'success';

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

interface ChatMessage {
  id: string;
  role: 'user' | 'jarvis';
  text: string;
  timestamp: string;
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

function initialReducedMotion(): boolean {
  try {
    const saved = localStorage.getItem('JARVIS_REDUCED_MOTION');
    if (saved !== null) return saved === 'true';
    return typeof window !== 'undefined' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  } catch {
    return false;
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
  addMessage: (text: string, isUser: boolean) => void;

  audioAmplitude: number;
  setAudioAmplitude: (amp: number) => void;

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
  showWorkflow: (workflowId) => set(state => ({ workflowId, workflowRevision: state.workflowRevision + 1 })),

  reducedMotion: initialReducedMotion(),
  setReducedMotion: (v) => {
    try {
      localStorage.setItem('JARVIS_REDUCED_MOTION', String(v));
    } catch {
      // ignore
    }
    set({ reducedMotion: v });
  },

  currentTask: null,
  setCurrentTask: (task) => set({ currentTask: task }),

  agents: [],
  setAgents: (agents) => set({ agents }),

  recentTools: [],
  addToolCall: (call) => set((state) => ({ recentTools: [call, ...state.recentTools].slice(0, 15) })),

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
      ].slice(0, 30),
    })),

  memories: [],

  messages: [],
  addMessage: (text, isUser) =>
    set((state) => {
      const newMessage: ChatMessage = {
        id: Math.random().toString(36).substring(7),
        role: isUser ? 'user' : 'jarvis',
        text,
        timestamp: new Date().toLocaleTimeString('en-US', { hour12: false }),
      };
      return { messages: [...state.messages, newMessage] };
    }),

  audioAmplitude: 0,
  setAudioAmplitude: (amp) => set({ audioAmplitude: amp }),

  logs: [],
  addLog: (log) =>
    set((state) => {
      const newLog: LogEntry = {
        ...log,
        id: Math.random().toString(36).substring(7),
        timestamp: new Date().toLocaleTimeString('en-US', { hour12: false }),
      };
      return { logs: [...state.logs, newLog].slice(-50) };
    }),

  alertActive: false,
  alertMessage: null,

  whatsappStatus: 'disconnected',
  whatsappQr: null,
  whatsappPairingCode: null,
  telegramStatus: 'disconnected',

  backendConnected: false,
  setBackendConnected: (connected: boolean) => set({ backendConnected: connected }),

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
        if (msg.type === 'agent.started' || msg.type === 'executor.tool_started') set({ aiState: 'executing' });
        if (msg.type === 'approval.required') set({ aiState: 'awaiting_approval' });
        if (msg.type === 'workflow.completed') set({ aiState: 'success' });
        if (msg.type === 'workflow.failed') set({ aiState: 'error' });
        if (msg.type === 'workflow.cancelled') set({ aiState: 'idle' });
      }
      if (msg.type === 'system.ready') {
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
      } else if (msg.type.startsWith('planner.') || msg.type.startsWith('agent.') || msg.type.startsWith('approval.')) {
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
      set({ backendConnected: true });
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
      // Attempt SSE fallback once if WS drops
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
          // ignore SSE setup failure
        }
      }
      setTimeout(() => {
        get().connectWebSocket();
      }, 5000);
    };
  },
}));

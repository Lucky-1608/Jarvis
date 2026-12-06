import { create } from 'zustand';
import { getBaseUrl, getWebSocketTicket, getApiKey } from '../lib/api';

export type AIState = 'idle' | 'listening' | 'thinking' | 'executing' | 'speaking' | 'error' | 'success';

interface TaskStep {
  id: string;
  label: string;
  status: 'pending' | 'in-progress' | 'completed' | 'error';
}

interface CurrentTask {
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

interface SystemStats {
  brainCore: number;
  router: number;
  visionEngine: number;
  voiceEngine: number;
  disk?: number;
}

export interface LogEntry {
  id: string;
  message: string;
  timestamp: string;
  type?: 'info' | 'warning' | 'error';
}

interface JarvisStore {
  aiState: AIState;
  setAIState: (state: AIState) => void;
  
  currentTask: CurrentTask | null;
  setCurrentTask: (task: CurrentTask | null) => void;
  
  agents: Agent[];
  setAgents: (agents: Agent[]) => void;
  
  recentTools: ToolCall[];
  addToolCall: (call: ToolCall) => void;
  
  memories: MemoryFragment[];
  
  messages: ChatMessage[];
  addMessage: (text: string, isUser: boolean) => void;

  systemStats: SystemStats;
  updateVisionStatus: (val: number) => void;
  updateSystemStats: (stats: Partial<SystemStats>) => void;
  fetchSystemStats: () => Promise<void>;
  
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

// Initial mock data removed

let wsInstance: WebSocket | null = null;

export const useJarvisStore = create<JarvisStore>((set, get) => ({
  aiState: 'idle',
  setAIState: (state) => set({ aiState: state }),
  
  currentTask: null,
  setCurrentTask: (task) => set({ currentTask: task }),
  
  agents: [],
  setAgents: (agents) => set({ agents }),
  
  recentTools: [],
  addToolCall: (call) => set((state) => ({ recentTools: [call, ...state.recentTools].slice(0, 10) })),
  
  memories: [],
  
  messages: [],
  addMessage: (text, isUser) => set((state) => {
    const newMessage: ChatMessage = {
      id: Math.random().toString(36).substring(7),
      role: isUser ? 'user' : 'jarvis',
      text,
      timestamp: new Date().toLocaleTimeString('en-US', { hour12: false })
    };
    return { messages: [...state.messages, newMessage] };
  }),
  
  systemStats: {
    brainCore: 15,
    router: 30,
    visionEngine: 100,
    voiceEngine: 100
  },
  updateVisionStatus: (val) => set((state) => ({ systemStats: { ...state.systemStats, visionEngine: val } })),
  updateSystemStats: (stats) => set((state) => ({ systemStats: { ...state.systemStats, ...stats } })),
  fetchSystemStats: async () => {
    try {
      const base = await getBaseUrl();
      const token = getApiKey();
      const res = await fetch(`${base}/api/system/stats`, {
        headers: { 'X-API-Key': token },
        signal: AbortSignal.timeout(3000),
      });
      if (res.ok) {
        const data = await res.json();
        set((state) => ({
          systemStats: {
            ...state.systemStats,
            brainCore: data.brain_core ?? state.systemStats.brainCore,
            router: data.router ?? state.systemStats.router,
            visionEngine: data.vision_engine ?? state.systemStats.visionEngine,
            voiceEngine: data.voice_engine ?? state.systemStats.voiceEngine,
            disk: data.disk ?? state.systemStats.disk,
          }
        }));
      }
    } catch {
      // offline / demo fallback
    }
  },
  
  audioAmplitude: 0,
  setAudioAmplitude: (amp) => set({ audioAmplitude: amp }),

  logs: [],
  addLog: (log) => set((state) => {
    const newLog: LogEntry = {
      ...log,
      id: Math.random().toString(36).substring(7),
      timestamp: new Date().toLocaleTimeString('en-US', { hour12: false })
    };
    return { logs: [...state.logs, newLog].slice(-50) };
  }),

  alertActive: false,
  alertMessage: null,

  whatsappStatus: 'disconnected',
  whatsappQr: null,
  whatsappPairingCode: null,
  telegramStatus: 'disconnected',

  backendConnected: false as boolean,
  setBackendConnected: (connected: boolean) => set({ backendConnected: connected }),

  connectWebSocket: async () => {
    if (wsInstance) return;

    get().addLog({ message: 'Establishing WebSocket connection to Core...' });
    
    const base = await getBaseUrl();
    const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = base ? base.replace(/^http/, 'ws') : `${wsProtocol}//${window.location.host}`;
    
    const ticket = await getWebSocketTicket('/api/hud/ws');
    const wsUrl = new URL(`${host}/api/hud/ws`);
    if (ticket) wsUrl.searchParams.set('ticket', ticket);
    wsInstance = new WebSocket(wsUrl.toString());
    
    wsInstance.onopen = () => {
      set({ backendConnected: true });
      get().addLog({ message: 'WebSocket connected. Listening for telemetry...' });
    };

    wsInstance.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        if (msg.type === 'system.ready') {
          get().addLog({ message: `Core system ready. Tools loaded: ${msg.data?.tools_registered || 0}` });
        } else if (msg.type === 'system.stats') {
          const stats = msg.data || {};
          set((state) => ({
            systemStats: {
              ...state.systemStats,
              brainCore: stats.brain_core ?? state.systemStats.brainCore,
              router: stats.router ?? state.systemStats.router,
              visionEngine: stats.vision_engine ?? state.systemStats.visionEngine,
              voiceEngine: stats.voice_engine ?? state.systemStats.voiceEngine,
              disk: stats.disk ?? state.systemStats.disk,
            }
          }));
        } else if (msg.type === 'vision.started') {
          set((state) => ({ systemStats: { ...state.systemStats, visionEngine: 75 } }));
        } else if (msg.type === 'vision.completed') {
          set((state) => ({ systemStats: { ...state.systemStats, visionEngine: 100 } }));
        } else if (msg.type === 'tts' || msg.type === 'voice.tts_started') {
          set((state) => ({ systemStats: { ...state.systemStats, voiceEngine: 85 } }));
        } else if (msg.type === 'voice.tts_completed') {
          set((state) => ({ systemStats: { ...state.systemStats, voiceEngine: 100 } }));
        } else if (msg.type === 'whatsapp.qr') {
          set({ whatsappStatus: 'waiting_qr', whatsappQr: msg.data.payload });
        } else if (msg.type === 'whatsapp.pairing_code') {
          set({ whatsappStatus: 'waiting_qr', whatsappPairingCode: msg.data.payload });
        } else if (msg.type === 'whatsapp.status') {
          set({ 
            whatsappStatus: msg.data.payload,
            ...(msg.data.payload === 'connected' ? { whatsappQr: null, whatsappPairingCode: null } : {})
          });
        } else if (msg.type === 'telegram.status') {
          set({ telegramStatus: msg.data.payload });
        } else if (msg.type === 'hud.notification') {
          const { title, message, level } = msg.data;
          get().addLog({ 
            message: `[${level.toUpperCase()}] ${title}: ${message}`,
            type: level === 'error' || level === 'warning' ? 'error' : 'info'
          });
          
          if (level === 'warning' || level === 'error') {
            set({ alertActive: true, alertMessage: title });
            setTimeout(() => {
              set({ alertActive: false, alertMessage: null });
            }, 5000);
          }
        }
      } catch (err) {
        console.error("Error parsing WS message:", err);
      }
    };

    wsInstance.onclose = () => {
      set({ backendConnected: false });
      get().addLog({ message: 'WebSocket disconnected. Retrying in 5s...', type: 'warning' });
      wsInstance = null;
      setTimeout(() => {
        get().connectWebSocket();
      }, 5000);
    };
  }
}));

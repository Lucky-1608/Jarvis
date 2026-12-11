import { useEffect, useMemo, useRef, useState } from 'react';
import { Download, Paperclip, RotateCcw, Search, Send, Square, Trash2 } from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { StatusPill, SurfaceCard } from '../components/ui/WorkspacePrimitives';
import { apiFetch, getBaseUrl, getWebSocketTicket } from '../lib/api';
import { useJarvisStore } from '../store/jarvisStore';

export function ChatPage() {
  const [input, setInput] = useState('');
  const [search, setSearch] = useState('');
  const [streaming, setStreaming] = useState(false);
  const [attachmentPayload, setAttachmentPayload] = useState<string>('');
  const [attachmentName, setAttachmentName] = useState<string>('');
  const [models, setModels] = useState<string[]>(['auto']);
  const [agents, setAgents] = useState<string[]>(['Jarvis Orchestrator']);

  const wsRef = useRef<WebSocket | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const messages = useJarvisStore((s) => s.messages);
  const addMessage = useJarvisStore((s) => s.addMessage);
  const updateLastJarvisMessage = useJarvisStore((s) => s.updateLastJarvisMessage);
  const clearMessages = useJarvisStore((s) => s.clearMessages);
  const selectedModel = useJarvisStore((s) => s.selectedModel);
  const setSelectedModel = useJarvisStore((s) => s.setSelectedModel);
  const selectedAgent = useJarvisStore((s) => s.selectedAgent);
  const setSelectedAgent = useJarvisStore((s) => s.setSelectedAgent);
  const setAIState = useJarvisStore((s) => s.setAIState);

  useEffect(() => {
    void apiFetch<{ models: Record<string, Array<{ id: string }>> }>('/api/models/discover').then((res) => {
      if (res.ok) {
        const ids = new Set<string>(['auto']);
        Object.values(res.data.models || {}).forEach((list) => list.forEach((m) => ids.add(m.id)));
        setModels(Array.from(ids));
      }
    });
    void apiFetch<{ agents: Array<{ name: string }> }>('/api/agents').then((res) => {
      if (res.ok) {
        setAgents(['Jarvis Orchestrator', ...res.data.agents.map((a) => a.name)]);
      }
    });
  }, []);

  const filteredMessages = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return messages;
    return messages.filter((m) => m.text.toLowerCase().includes(q));
  }, [messages, search]);

  const handleFileAttach = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = String(reader.result || '');
      const envelope = `--- File: ${file.name} ---\n${dataUrl}\n--- End File ---`;
      setAttachmentPayload(envelope);
      setAttachmentName(file.name);
    };
    reader.readAsDataURL(file);
  };

  const stopGeneration = () => {
    abortRef.current?.abort();
    wsRef.current?.close();
    wsRef.current = null;
    setStreaming(false);
    setAIState('idle');
  };

  const sendMessage = async (overrideText?: string) => {
    const raw = (overrideText ?? input).trim();
    if (!raw && !attachmentPayload) return;
    const composed = [attachmentPayload, raw].filter(Boolean).join('\n\n');
    const displayText = attachmentName ? `[Attached: ${attachmentName}]\n${raw}` : raw;

    if (!overrideText) {
      setInput('');
      setAttachmentPayload('');
      setAttachmentName('');
    }
    addMessage(displayText, true);
    addMessage('', false, { model: selectedModel });
    setStreaming(true);
    setAIState('thinking');

    try {
      const base = await getBaseUrl();
      const ticket = await getWebSocketTicket('/api/chat/stream');
      if (ticket) {
        const wsProto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const host = base ? base.replace(/^http/, 'ws') : `${wsProto}//${window.location.host}`;
        const ws = new WebSocket(`${host}/api/chat/stream?ticket=${encodeURIComponent(ticket)}`);
        wsRef.current = ws;
        let acc = '';
        await new Promise<void>((resolve) => {
          ws.onopen = () => ws.send(JSON.stringify({ message: composed }));
          ws.onmessage = (ev) => {
            const payload = JSON.parse(ev.data);
            if (payload.error) {
              updateLastJarvisMessage(`Error: ${payload.error}`);
              setAIState('error');
              ws.close();
              resolve();
              return;
            }
            if (payload.chunk) {
              acc += payload.chunk;
              updateLastJarvisMessage(acc, { provider: payload.provider, model: payload.model });
            }
            if (payload.done) {
              setAIState('success');
              ws.close();
              resolve();
            }
          };
          ws.onerror = () => resolve();
          ws.onclose = () => resolve();
        });
        wsRef.current = null;
        if (acc) {
          setStreaming(false);
          return;
        }
      }

      // REST fallback
      const ctrl = new AbortController();
      abortRef.current = ctrl;
      const res = await apiFetch<{ content: string; provider: string; model: string; plan?: { id?: string } }>(
        '/api/chat',
        {
          method: 'POST',
          signal: ctrl.signal,
          body: JSON.stringify({ message: composed, channel: 'web' }),
        }
      );
      if (res.ok) {
        updateLastJarvisMessage(res.data.content, {
          provider: res.data.provider,
          model: res.data.model,
          planId: res.data.plan?.id,
        });
        setAIState('success');
      } else {
        updateLastJarvisMessage(`Request failed: ${res.detail}`);
        setAIState('error');
      }
    } catch {
      setAIState('error');
    } finally {
      setStreaming(false);
    }
  };

  const retryLast = () => {
    const lastUser = [...messages].reverse().find((m) => m.role === 'user');
    if (lastUser) void sendMessage(lastUser.text);
  };

  const exportMarkdown = () => {
    const md = messages.map((m) => `### ${m.role.toUpperCase()} (${m.timestamp})\n\n${m.text}\n`).join('\n---\n\n');
    const blob = new Blob([md], { type: 'text/markdown' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `jarvis-chat-${Date.now()}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <AppShell
      title="AI Chat Workspace"
      subtitle="Streaming conversations, attachments, citations & tool execution"
      actions={
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={exportMarkdown}
            className="px-2.5 py-1.5 rounded-lg bg-[#151821] border border-[#252936] text-xs text-[#9ea5b3] hover:text-[#f0f2f7] flex items-center gap-1"
          >
            <Download size={13} /> Export
          </button>
          <button
            type="button"
            onClick={clearMessages}
            className="px-2.5 py-1.5 rounded-lg bg-[#151821] border border-[#252936] text-xs text-[#9ea5b3] hover:text-[#e47b83] flex items-center gap-1"
          >
            <Trash2 size={13} /> Clear
          </button>
        </div>
      }
    >
      <div className="max-w-5xl mx-auto h-full flex flex-col gap-3">
        {/* Controls Toolbar */}
        <SurfaceCard className="flex flex-wrap items-center justify-between gap-3 py-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={selectedModel}
              onChange={(e) => setSelectedModel(e.target.value)}
              className="px-2.5 py-1.5 rounded-md bg-[#090b0f] border border-[#252936] text-xs font-mono text-[#f0f2f7]"
              aria-label="Select Model"
            >
              {models.map((m) => (
                <option key={m} value={m}>
                  Model: {m}
                </option>
              ))}
            </select>
            <select
              value={selectedAgent}
              onChange={(e) => setSelectedAgent(e.target.value)}
              className="px-2.5 py-1.5 rounded-md bg-[#090b0f] border border-[#252936] text-xs text-[#f0f2f7]"
              aria-label="Select Agent"
            >
              {agents.slice(0, 30).map((a) => (
                <option key={a} value={a}>
                  Agent: {a}
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-center gap-2 bg-[#090b0f] border border-[#252936] rounded-md px-2.5 py-1">
            <Search size={13} className="text-[#666d7d]" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search session..."
              className="bg-transparent text-xs text-[#f0f2f7] placeholder-[#666d7d] focus:outline-none w-36"
            />
          </div>
        </SurfaceCard>

        {/* Messages */}
        <SurfaceCard className="flex-1 overflow-y-auto space-y-3 min-h-[360px]">
          {filteredMessages.length === 0 ? (
            <div className="h-full flex items-center justify-center text-xs text-[#666d7d] py-16">
              Start a conversation or attach a file/image to analyze.
            </div>
          ) : (
            filteredMessages.map((m) => (
              <div
                key={m.id}
                className={`p-3.5 rounded-xl border text-xs leading-relaxed ${
                  m.role === 'user'
                    ? 'bg-[#1c202b] border-[#343949] ml-10'
                    : 'bg-[#101218] border-[#252936] mr-10'
                }`}
              >
                <div className="flex items-center justify-between mb-1.5">
                  <div className="flex items-center gap-2 font-mono text-[10px] text-[#666d7d]">
                    <span className={m.role === 'user' ? 'text-[#5ed0f5]' : 'text-[#9b8afb]'}>
                      {m.role === 'user' ? 'USER' : 'JARVIS'}
                    </span>
                    {m.provider && <StatusPill tone="info">{m.provider}</StatusPill>}
                    {m.model && <span className="text-[#9ea5b3]">{m.model}</span>}
                    {m.planId && <StatusPill tone="violet">Plan {m.planId}</StatusPill>}
                  </div>
                  <span className="font-mono text-[10px] text-[#666d7d]">{m.timestamp}</span>
                </div>
                <pre className="whitespace-pre-wrap font-sans text-[#f0f2f7]">{m.text || '...'}</pre>
              </div>
            ))
          )}
        </SurfaceCard>

        {/* Composer */}
        <SurfaceCard className="p-3">
          {attachmentName && (
            <div className="mb-2 flex items-center justify-between px-2.5 py-1 rounded bg-[#1c202b] text-xs">
              <span className="font-mono text-[#5ed0f5]">Attached: {attachmentName}</span>
              <button
                type="button"
                onClick={() => {
                  setAttachmentName('');
                  setAttachmentPayload('');
                }}
                className="text-[#e47b83]"
              >
                Remove
              </button>
            </div>
          )}
          <div className="flex items-end gap-2">
            <label className="p-2 rounded-lg bg-[#090b0f] border border-[#252936] hover:border-[#343949] cursor-pointer text-[#9ea5b3]">
              <Paperclip size={15} />
              <input type="file" className="hidden" onChange={handleFileAttach} />
            </label>
            <textarea
              rows={2}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  void sendMessage();
                }
              }}
              placeholder="Message Jarvis... (Enter to send, Shift+Enter for newline)"
              className="flex-1 bg-[#090b0f] border border-[#252936] focus:border-[#5ed0f5] rounded-lg px-3 py-2 text-xs text-[#f0f2f7] placeholder-[#666d7d] resize-none focus:outline-none"
            />
            {streaming ? (
              <button
                type="button"
                onClick={stopGeneration}
                className="px-3.5 py-2 rounded-lg bg-[#e47b83] text-[#090b0f] font-medium text-xs flex items-center gap-1.5"
              >
                <Square size={13} /> Stop
              </button>
            ) : (
              <>
                <button
                  type="button"
                  onClick={retryLast}
                  className="p-2 rounded-lg bg-[#1c202b] border border-[#252936] text-[#9ea5b3] hover:text-[#f0f2f7]"
                  title="Retry last message"
                >
                  <RotateCcw size={15} />
                </button>
                <button
                  type="button"
                  onClick={() => void sendMessage()}
                  className="px-4 py-2 rounded-lg bg-[#5ed0f5] text-[#090b0f] font-medium text-xs flex items-center gap-1.5"
                >
                  <Send size={13} /> Send
                </button>
              </>
            )}
          </div>
        </SurfaceCard>
      </div>
    </AppShell>
  );
}

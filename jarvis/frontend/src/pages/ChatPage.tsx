import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'wouter';
import {
  Check,
  Download,
  FileText,
  FolderGit2,
  Image as ImageIcon,
  MessageSquarePlus,
  Paperclip,
  PanelLeft,
  RotateCcw,
  Search,
  Send,
  ShieldAlert,
  SlidersHorizontal,
  Square,
  Trash2,
  Wrench,
  X,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { MarkdownRenderer } from '../components/ui/MarkdownRenderer';
import {
  ActionButton,
  EmptyState,
  ErrorBanner,
  StatusPill,
  SurfaceCard,
} from '../components/ui/WorkspacePrimitives';
import { api, apiFetch, getBaseUrl, getWebSocketTicket } from '../lib/api';
import { ChatAttachment, useJarvisStore } from '../store/jarvisStore';
import { toast } from '../hooks/use-toast';

interface StagedAttachment extends ChatAttachment {
  payloadEnvelope: string;
}

export function ChatPage() {
  const [input, setInput] = useState('');
  const [search, setSearch] = useState('');
  const [sessionSearch, setSessionSearch] = useState('');
  const [historyOpen, setHistoryOpen] = useState(() =>
    typeof window !== 'undefined' ? window.innerWidth >= 1024 : true
  );
  const [controlsOpen, setControlsOpen] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [streamError, setStreamError] = useState<string | null>(null);
  const [attachments, setAttachments] = useState<StagedAttachment[]>([]);
  const [models, setModels] = useState<{ provider: string; model: string }[]>([]);
  const [agents, setAgents] = useState<string[]>(['Jarvis Orchestrator']);
  const [projects, setProjects] = useState<string[]>([]);

  const wsRef = useRef<WebSocket | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => () => {
    abortRef.current?.abort();
    wsRef.current?.close();
  }, []);

  const sessions = useJarvisStore((s) => s.sessions);
  const activeSessionId = useJarvisStore((s) => s.activeSessionId);
  const messages = useJarvisStore((s) => s.messages);
  const createSession = useJarvisStore((s) => s.createSession);
  const selectSession = useJarvisStore((s) => s.selectSession);
  const deleteSession = useJarvisStore((s) => s.deleteSession);
  const setSessionProjectContext = useJarvisStore((s) => s.setSessionProjectContext);
  const addMessage = useJarvisStore((s) => s.addMessage);
  const updateLastJarvisMessage = useJarvisStore((s) => s.updateLastJarvisMessage);
  const clearMessages = useJarvisStore((s) => s.clearMessages);
  const selectedModel = useJarvisStore((s) => s.selectedModel);
  const setSelectedModel = useJarvisStore((s) => s.setSelectedModel);
  const selectedAgent = useJarvisStore((s) => s.selectedAgent);
  const setSelectedAgent = useJarvisStore((s) => s.setSelectedAgent);
  const setAIState = useJarvisStore((s) => s.setAIState);
  const setPendingApprovalsCount = useJarvisStore((s) => s.setPendingApprovalsCount);

  const activeSession = useMemo(
    () => sessions.find((s) => s.id === activeSessionId) || sessions[0],
    [sessions, activeSessionId]
  );

  useEffect(() => {
    void apiFetch<{ models: Record<string, Array<{ id: string }>> }>('/api/models/discover').then((res) => {
      if (res.ok) {
        setModels(Object.entries(res.data.models || {}).flatMap(([provider, list]) =>
          list.map(({ id }) => ({ provider, model: id }))
        ));
      }
    });
    void apiFetch<{ definitions: Array<{ name: string }> }>('/api/agents/definitions').then((res) => {
      if (res.ok) {
        setAgents(['Jarvis Orchestrator', ...res.data.definitions.map((a) => a.name)]);
      }
    });
    void apiFetch<{ projects: string[] }>('/api/graph/projects').then((res) => {
      if (res.ok) setProjects(res.data.projects || []);
    });
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages.length, streaming]);

  const filteredSessions = useMemo(() => {
    const q = sessionSearch.trim().toLowerCase();
    if (!q) return sessions;
    return sessions.filter(
      (s) =>
        s.title.toLowerCase().includes(q) ||
        s.projectContext.toLowerCase().includes(q) ||
        s.messages.some((m) => m.text.toLowerCase().includes(q))
    );
  }, [sessions, sessionSearch]);

  const filteredMessages = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return messages;
    return messages.filter((m) => m.text.toLowerCase().includes(q));
  }, [messages, search]);

  const handleFileAttach = (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files || []);
    if (files.length === 0) return;

    files.forEach((file) => {
      const isImage = file.type.startsWith('image/');
      const reader = new FileReader();
      reader.onload = () => {
        const result = String(reader.result || '');
        const envelope = `--- File: ${file.name} (${file.type || 'application/octet-stream'}) ---\n${result}\n--- End File ---`;
        setAttachments((prev) => [
          ...prev,
          {
            name: file.name,
            mimeType: file.type || 'application/octet-stream',
            isImage,
            previewUrl: isImage ? result : undefined,
            sizeBytes: file.size,
            payloadEnvelope: envelope,
          },
        ]);
      };
      if (isImage) {
        reader.readAsDataURL(file);
      } else {
        reader.readAsText(file);
      }
    });
    e.target.value = '';
  };

  const stopGeneration = () => {
    abortRef.current?.abort();
    wsRef.current?.close();
    wsRef.current = null;
    setStreaming(false);
    setAIState('idle');
  };

  const approveInline = async (approvalId: string, approve: boolean) => {
    const path = approve
      ? `/api/trust/approvals/${approvalId}/approve`
      : `/api/trust/approvals/${approvalId}/reject`;
    const res = await api.post(path, {});
    if (res.ok) {
      toast({ title: approve ? 'Action approved' : 'Action rejected', description: approvalId });
      const countRes = await api.get<{ count?: number }>('/api/trust/approvals?status=pending');
      if (countRes.ok) setPendingApprovalsCount(countRes.data.count || 0);
    } else {
      toast({ title: 'Approval update failed', description: res.detail, variant: 'destructive' });
    }
  };

  const sendMessage = async (overrideText?: string) => {
    const raw = (overrideText ?? input).trim();
    const staged = overrideText ? [] : attachments;
    if (streaming || (!raw && staged.length === 0)) return;
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    setStreamError(null);

    const contextDirectives: string[] = [];
    if (activeSession?.projectContext) {
      contextDirectives.push(`[Project Context: ${activeSession.projectContext}]`);
    }
    const specialist = selectedAgent !== 'Jarvis Orchestrator' ? selectedAgent : '';
    const chosen = models.find((entry) => JSON.stringify(entry) === selectedModel);
    if (selectedModel !== 'auto' && !chosen) {
      setStreamError('The selected endpoint is unavailable. Choose another model.');
      abortRef.current = null;
      return;
    }
    if ((chosen || specialist) && staged.length) {
      setStreamError('Select automatic routing to include attachments.');
      abortRef.current = null;
      return;
    }

    const composed = [
      ...contextDirectives,
      ...staged.map((a) => a.payloadEnvelope),
      raw,
    ]
      .filter(Boolean)
      .join('\n\n');

    if (!overrideText) {
      setInput('');
      setAttachments([]);
    }

    addMessage(raw || `Attached ${staged.map((a) => a.name).join(', ')}`, true, {
      attachments: staged.map(({ payloadEnvelope: _, ...meta }) => meta),
    });
    addMessage('', false, { agent: selectedAgent });
    setStreaming(true);
    setAIState('thinking');

    try {
      if (specialist) {
        const reply = await api.post<{
          result: string; success: boolean; provider?: string; model?: string;
          plan?: { id?: string; steps?: any[]; status?: string };
        }>('/api/agents/spawn', { name: specialist, task: composed }, { signal: ctrl.signal });
        if (ctrl.signal.aborted) return;
        if (!reply.ok) throw new Error(reply.detail || 'Specialist request failed.');
        updateLastJarvisMessage(reply.data.result, {
          agent: specialist, model: reply.data.model, provider: reply.data.provider,
          plan: reply.data.plan, planId: reply.data.plan?.id, error: !reply.data.success,
        });
        setAIState(reply.data.success ? 'success' : 'error');
        return;
      }
      const base = await getBaseUrl();
      const ticket = await getWebSocketTicket('/api/chat/stream');
      if (ctrl.signal.aborted) return;
      if (ticket) {
        const wsProto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const host = base ? base.replace(/^http/, 'ws') : `${wsProto}//${window.location.host}`;
        const ws = new WebSocket(`${host}/api/chat/stream?ticket=${encodeURIComponent(ticket)}`);
        wsRef.current = ws;
        let acc = '';
        let dispatched = false;
        let terminal = false;

        await new Promise<void>((resolve) => {
          ws.onopen = () => {
            if (ctrl.signal.aborted) {
              ws.close();
              resolve();
              return;
            }
            ws.send(JSON.stringify({ message: composed, ...chosen }));
            dispatched = true;
          };
          ws.onmessage = (ev) => {
            if (ctrl.signal.aborted || terminal) return;
            try {
              const payload = JSON.parse(ev.data);
              if (payload.error) {
                terminal = true;
                setStreamError(payload.error);
                if (!acc) updateLastJarvisMessage(`Request error: ${payload.error}`, { error: true });
                setAIState('error');
                ws.close();
                resolve();
                return;
              }
              if (payload.chunk) {
                acc += payload.chunk;
                updateLastJarvisMessage(acc, {
                  provider: payload.provider,
                  model: payload.model,
                  planId: payload.plan?.id,
                  plan: payload.plan,
                });
              }
              if (payload.done) {
                terminal = true;
                setAIState('success');
                ws.close();
                resolve();
              }
            } catch {
              ws.close();
              resolve();
            }
          };
          ws.onerror = () => { ws.close(); resolve(); };
          ws.onclose = () => resolve();
        });
        if (wsRef.current === ws) wsRef.current = null;
        if (ctrl.signal.aborted || terminal) return;
        if (dispatched) {
          const detail = 'Connection interrupted. Check the execution history before retrying.';
          setStreamError(detail);
          if (!acc) updateLastJarvisMessage(detail, { error: true });
          setAIState('error');
          return;
        }
      }

      // HTTP is safe only before the WebSocket has dispatched the request.
      if (ctrl.signal.aborted) return;
      const res = await apiFetch<{
        content: string;
        provider: string;
        model: string;
        latency_ms?: number;
        plan?: { id?: string; steps?: any[]; status?: string } | null;
        tool_results?: any[];
      }>('/api/chat', {
        method: 'POST',
        signal: ctrl.signal,
        body: JSON.stringify({ message: composed, channel: 'web', ...chosen }),
      });

      if (ctrl.signal.aborted) return;
      if (res.ok) {
        updateLastJarvisMessage(res.data.content, {
          provider: res.data.provider,
          model: res.data.model,
          latencyMs: res.data.latency_ms,
          planId: res.data.plan?.id,
          plan: res.data.plan,
          toolResults: res.data.tool_results,
          error: false,
        });
        setAIState('success');
      } else {
        setStreamError(res.detail);
        updateLastJarvisMessage(`Request failed (${res.status}): ${res.detail}`, { error: true });
        setAIState('error');
      }
    } catch (err: any) {
      if (!ctrl.signal.aborted && err?.name !== 'AbortError') {
        const msg = err?.message || 'Connection interrupted during response generation.';
        setStreamError(msg);
        updateLastJarvisMessage(msg, { error: true });
        setAIState('error');
      }
    } finally {
      if (abortRef.current === ctrl) {
        abortRef.current = null;
        setStreaming(false);
      }
    }
  };

  const retryLast = () => {
    const lastUser = [...messages].reverse().find((m) => m.role === 'user');
    if (lastUser) void sendMessage(lastUser.text);
  };

  const exportSession = (format: 'md' | 'json') => {
    if (format === 'json') {
      const blob = new Blob([JSON.stringify(activeSession, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `jarvis-session-${activeSessionId}.json`;
      a.click();
      URL.revokeObjectURL(url);
      return;
    }
    const header = `# ${activeSession?.title || 'Jarvis Conversation'}\n\n`;
    const md =
      header +
      messages
        .map(
          (m) =>
            `### ${m.role === 'user' ? 'Operator' : 'Jarvis'} (${m.timestamp})${m.model ? ` · ${m.model}` : ''}\n\n${m.text}\n`
        )
        .join('\n---\n\n');
    const blob = new Blob([md], { type: 'text/markdown' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `jarvis-chat-${activeSessionId}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <AppShell
      title="AI Chat"
      subtitle="Streaming Markdown, attachments, specialist routing & execution activity"
      actions={
        <div className="flex items-center gap-1.5">
          <ActionButton size="xs" variant="ghost" onClick={() => setHistoryOpen((v) => !v)} title="Toggle session history">
            <PanelLeft size={14} /> <span className="hidden md:inline">History</span>
          </ActionButton>
          <ActionButton size="xs" variant="secondary" onClick={() => exportSession('md')}>
            <Download size={12} /> <span className="hidden sm:inline">Export MD</span>
          </ActionButton>
          <ActionButton size="xs" variant="ghost" onClick={clearMessages} title="Clear active thread">
            <Trash2 size={13} />
          </ActionButton>
        </div>
      }
    >
      <div className="max-w-7xl mx-auto h-[calc(100dvh-14.5rem)] sm:h-[calc(100dvh-12rem)] md:h-[calc(100dvh-7.5rem)] min-h-[420px] md:min-h-[520px] flex gap-4 relative">
        {/* Mobile Session History Slide-Over Drawer */}
        {historyOpen && (
          <div
            className="fixed inset-0 z-50 lg:hidden flex"
            role="dialog"
            aria-modal="true"
            aria-label="Conversation sessions"
          >
            <aside
              className="w-[min(82vw,300px)] bg-[var(--j-rail)] border-r border-[var(--j-border)] flex flex-col h-full shadow-2xl"
              style={{ paddingTop: 'var(--sat)', paddingBottom: 'var(--sab)' }}
            >
              <div className="h-14 flex items-center justify-between px-4 border-b border-[var(--j-border)] shrink-0">
                <span className="text-sm font-medium text-[var(--j-ice)]">Chat Sessions</span>
                <button
                  type="button"
                  aria-label="Close sessions"
                  onClick={() => setHistoryOpen(false)}
                  className="p-2 rounded-lg text-[var(--j-slate)] hover:text-[var(--j-ice)] cursor-pointer"
                >
                  <X size={16} />
                </button>
              </div>
              <div className="p-3.5 border-b border-[var(--j-border)] space-y-2.5">
                <ActionButton
                  variant="primary"
                  size="sm"
                  onClick={() => {
                    createSession(activeSession?.projectContext || '');
                    setHistoryOpen(false);
                  }}
                  className="w-full"
                >
                  <MessageSquarePlus size={14} /> New session
                </ActionButton>
                <div className="flex items-center gap-2 px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]">
                  <Search size={13} className="text-[var(--j-muted)] shrink-0" />
                  <input
                    value={sessionSearch}
                    onChange={(e) => setSessionSearch(e.target.value)}
                    placeholder="Search sessions..."
                    aria-label="Search conversation sessions"
                    className="w-full bg-transparent text-xs text-[var(--j-ice)] placeholder-[var(--j-muted)] focus:outline-none"
                  />
                </div>
              </div>
              <div className="flex-1 overflow-y-auto p-3 space-y-1.5">
                {filteredSessions.map((sess) => {
                  const isActive = sess.id === activeSessionId;
                  return (
                    <div
                      key={sess.id}
                      className={`flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl text-xs transition-colors ${
                        isActive
                          ? 'bg-[var(--j-interactive)] border border-[var(--j-border-strong)] text-[var(--j-ice)]'
                          : 'border border-transparent text-[var(--j-slate)] hover:bg-[var(--j-surface)]'
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => {
                          selectSession(sess.id);
                          setHistoryOpen(false);
                        }}
                        className="flex-1 min-w-0 text-left cursor-pointer"
                      >
                        <div className="font-medium truncate">{sess.title}</div>
                        <div className="text-[10.5px] font-mono text-[var(--j-muted)] truncate mt-0.5">
                          {sess.messages.length} msgs{sess.projectContext ? ` · ${sess.projectContext}` : ''}
                        </div>
                      </button>
                      {sessions.length > 1 && (
                        <button
                          type="button"
                          aria-label={`Delete session ${sess.title}`}
                          onClick={() => deleteSession(sess.id)}
                          className="p-1.5 text-[var(--j-muted)] hover:text-[var(--j-danger)] cursor-pointer"
                        >
                          <Trash2 size={13} />
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            </aside>
            <button
              type="button"
              aria-label="Close session drawer backdrop"
              className="flex-1 bg-black/60 backdrop-blur-xs"
              onClick={() => setHistoryOpen(false)}
            />
          </div>
        )}

        {/* Desktop Searchable Session History Sidebar */}
        {historyOpen && (
          <aside
            aria-label="Conversation sessions"
            className="hidden lg:flex flex-col w-64 shrink-0 rounded-xl border border-[var(--j-border)] bg-[var(--j-rail)] overflow-hidden"
          >
            <div className="p-3 border-b border-[var(--j-border)] space-y-2">
              <ActionButton
                variant="primary"
                size="sm"
                onClick={() => createSession(activeSession?.projectContext || '')}
                className="w-full"
              >
                <MessageSquarePlus size={14} /> New session
              </ActionButton>
              <div className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]">
                <Search size={12} className="text-[var(--j-muted)]" />
                <input
                  value={sessionSearch}
                  onChange={(e) => setSessionSearch(e.target.value)}
                  placeholder="Search sessions..."
                  aria-label="Search conversation sessions"
                  className="w-full bg-transparent text-xs text-[var(--j-ice)] placeholder-[var(--j-muted)] focus:outline-none"
                />
              </div>
            </div>

            <div className="flex-1 overflow-y-auto p-2 space-y-1">
              {filteredSessions.map((sess) => {
                const isActive = sess.id === activeSessionId;
                return (
                  <div
                    key={sess.id}
                    className={`group flex items-center justify-between gap-2 px-2.5 py-2 rounded-lg text-xs transition-colors ${
                      isActive
                        ? 'bg-[var(--j-interactive)] border border-[var(--j-border-strong)] text-[var(--j-ice)]'
                        : 'border border-transparent text-[var(--j-slate)] hover:bg-[var(--j-surface)]'
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => selectSession(sess.id)}
                      className="flex-1 min-w-0 text-left cursor-pointer"
                    >
                      <div className="font-medium truncate">{sess.title}</div>
                      <div className="text-[10px] font-mono text-[var(--j-muted)] truncate mt-0.5">
                        {sess.messages.length} msgs{sess.projectContext ? ` · ${sess.projectContext}` : ''}
                      </div>
                    </button>
                    {sessions.length > 1 && (
                      <button
                        type="button"
                        aria-label={`Delete session ${sess.title}`}
                        onClick={() => deleteSession(sess.id)}
                        className="opacity-0 group-hover:opacity-100 p-1 text-[var(--j-muted)] hover:text-[var(--j-danger)] transition-opacity cursor-pointer"
                      >
                        <Trash2 size={12} />
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </aside>
        )}

        {/* Main Conversation Column */}
        <div className="flex-1 flex flex-col min-w-0 gap-3.5 sm:gap-3">
          {/* Controls Toolbar: collapsible on mobile to keep message feed open & airy */}
          <SurfaceCard className="p-3 sm:py-2.5 sm:px-3.5 space-y-3 md:space-y-0">
            <div className="flex md:hidden items-center justify-between gap-2">
              <span className="text-xs font-mono text-[var(--j-slate)] truncate">
                {selectedAgent} · {selectedModel === 'auto' ? 'auto' : 'custom'}
              </span>
              <button
                type="button"
                onClick={() => setControlsOpen((v) => !v)}
                aria-expanded={controlsOpen}
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs text-[var(--j-ice)] shrink-0 cursor-pointer"
              >
                <SlidersHorizontal size={12} className="text-[var(--j-cyan)]" />
                {controlsOpen ? 'Hide options' : 'Options'}
              </button>
            </div>

            <div className={`${controlsOpen ? 'flex' : 'hidden'} md:flex flex-col md:flex-row md:flex-wrap md:items-center justify-between gap-2.5`}>
              <div className="flex flex-col sm:flex-row sm:flex-wrap items-stretch sm:items-center gap-2">
                <select
                  value={selectedModel}
                  disabled={streaming}
                  onChange={(e) => {
                    setSelectedModel(e.target.value);
                    if (e.target.value !== 'auto') setSelectedAgent('Jarvis Orchestrator');
                  }}
                  aria-label="Select model"
                  className="w-full sm:w-auto px-3 py-2 sm:px-2.5 sm:py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono text-[var(--j-ice)]"
                >
                  <option value="auto">Model: auto</option>
                  {models.map((m) => (
                    <option key={JSON.stringify(m)} value={JSON.stringify(m)}>
                      {m.provider} · {m.model} (text only)
                    </option>
                  ))}
                </select>

                <select
                  value={selectedAgent}
                  disabled={streaming}
                  onChange={(e) => {
                    setSelectedAgent(e.target.value);
                    if (e.target.value !== 'Jarvis Orchestrator') setSelectedModel('auto');
                  }}
                  aria-label="Select specialist agent"
                  className="w-full sm:w-auto px-3 py-2 sm:px-2.5 sm:py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs text-[var(--j-ice)]"
                >
                  {agents.map((a) => (
                    <option key={a} value={a}>
                      Agent: {a}
                    </option>
                  ))}
                </select>

                <div className="flex items-center gap-1.5 px-3 py-2 sm:px-2.5 sm:py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs">
                  <FolderGit2 size={13} className="text-[var(--j-muted)] shrink-0" />
                  <input
                    list="jarvis-project-list"
                    value={activeSession?.projectContext || ''}
                    onChange={(e) => setSessionProjectContext(e.target.value)}
                    placeholder="Project context..."
                    aria-label="Project context"
                    className="bg-transparent text-xs text-[var(--j-ice)] placeholder-[var(--j-muted)] focus:outline-none w-full sm:w-32"
                  />
                  <datalist id="jarvis-project-list">
                    {projects.map((p) => (
                      <option key={p} value={p} />
                    ))}
                  </datalist>
                </div>
              </div>

              <div className="flex items-center gap-2 bg-[var(--j-canvas)] border border-[var(--j-border)] rounded-lg px-3 py-2 sm:px-2.5 sm:py-1.5">
                <Search size={13} className="text-[var(--j-muted)] shrink-0" />
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Filter messages..."
                  aria-label="Filter messages in active conversation"
                  className="bg-transparent text-xs text-[var(--j-ice)] placeholder-[var(--j-muted)] focus:outline-none w-full sm:w-40"
                />
              </div>
            </div>
          </SurfaceCard>

          {streamError && (
            <ErrorBanner title="Generation error" message={streamError} onRetry={retryLast} />
          )}

          {/* Message Feed */}
          <SurfaceCard className="flex-1 overflow-y-auto space-y-4 min-h-0">
            {filteredMessages.length === 0 ? (
              <EmptyState
                title={messages.length === 0 ? 'Start a conversation' : 'No matching messages'}
                description={
                  messages.length === 0
                    ? 'Ask a question, attach source files or screenshots, or route work to a specialist agent.'
                    : 'Adjust your search query to inspect messages in this thread.'
                }
              />
            ) : (
              filteredMessages.map((m) => (
                <article
                  key={m.id}
                  className={`p-3.5 sm:p-4 rounded-xl border ${
                    m.role === 'user'
                      ? 'bg-[var(--j-interactive)] border-[var(--j-border-strong)] ml-3 sm:ml-14'
                      : m.error
                        ? 'bg-[var(--j-danger)]/8 border-[var(--j-danger)]/35 mr-1 sm:mr-10'
                        : 'bg-[var(--j-rail)] border-[var(--j-border)] mr-1 sm:mr-10'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                    <div className="flex flex-wrap items-center gap-2 font-mono text-[10.5px]">
                      <span className={m.role === 'user' ? 'text-[var(--j-cyan)] font-semibold' : 'text-[var(--j-ice)] font-semibold'}>
                        {m.role === 'user' ? 'Operator' : m.agent || 'Jarvis'}
                      </span>
                      {m.provider && <StatusPill tone="info">{m.provider}</StatusPill>}
                      {m.model && m.model !== 'auto' && (
                        <span className="text-[var(--j-slate)]">{m.model}</span>
                      )}
                      {m.latencyMs !== undefined && m.latencyMs > 0 && (
                        <span className="text-[var(--j-muted)] tabular-nums">{Math.round(m.latencyMs)}ms</span>
                      )}
                      {m.planId && (
                        <Link href="/agents?tab=inspector">
                          <StatusPill tone="violet">Plan {m.planId}</StatusPill>
                        </Link>
                      )}
                    </div>
                    <span className="font-mono text-[10px] text-[var(--j-muted)] tabular-nums">{m.timestamp}</span>
                  </div>

                  {/* Attached Images & Files */}
                  {m.attachments && m.attachments.length > 0 && (
                    <div className="flex flex-wrap gap-2 mb-2.5">
                      {m.attachments.map((att, idx) => (
                        <div
                          key={idx}
                          className="rounded-lg border border-[var(--j-border)] bg-[var(--j-canvas)] p-1.5 flex items-center gap-2 text-[11px]"
                        >
                          {att.isImage && att.previewUrl ? (
                            <img
                              src={att.previewUrl}
                              alt={att.name}
                              className="w-12 h-12 rounded object-cover border border-[var(--j-border)]"
                            />
                          ) : (
                            <FileText size={14} className="text-[var(--j-cyan)]" />
                          )}
                          <span className="font-mono text-[var(--j-slate)] max-w-[160px] truncate">{att.name}</span>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Body with full Markdown & Syntax Highlighting */}
                  {m.role === 'jarvis' ? (
                    m.text ? (
                      <MarkdownRenderer content={m.text} />
                    ) : (
                      <div className="flex items-center gap-2 text-xs text-[var(--j-cyan)] font-mono">
                        <span className="w-2 h-2 rounded-full bg-[var(--j-cyan)] animate-pulse" />
                        Generating response...
                      </div>
                    )
                  ) : (
                    <div className="whitespace-pre-wrap text-[13px] leading-relaxed text-[var(--j-ice)]">
                      {m.text}
                    </div>
                  )}

                  {/* Tool Activity & Inline Approvals */}
                  {m.toolResults && m.toolResults.length > 0 && (
                    <div className="mt-3 pt-3 border-t border-[var(--j-border)] space-y-1.5">
                      <div className="text-[11px] font-medium text-[var(--j-muted)] flex items-center gap-1.5">
                        <Wrench size={12} /> Tool activity ({m.toolResults.length})
                      </div>
                      {m.toolResults.map((tr, i) => (
                        <div
                          key={i}
                          className="p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs space-y-1.5"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono text-[var(--j-cyan)]">{tr.tool || tr.tool_name || 'tool'}</span>
                            <StatusPill
                              tone={
                                tr.status === 'error' || tr.error
                                  ? 'danger'
                                  : tr.approval_id
                                    ? 'warning'
                                    : 'success'
                              }
                            >
                              {tr.approval_id ? 'awaiting approval' : tr.status || 'completed'}
                            </StatusPill>
                          </div>
                          {(tr.summary || tr.error) && (
                            <p className="text-[11px] text-[var(--j-slate)] break-words">{tr.error || tr.summary}</p>
                          )}
                          {tr.approval_id && (
                            <div className="flex items-center gap-2 pt-1">
                              <ShieldAlert size={13} className="text-[var(--j-warning)]" />
                              <span className="font-mono text-[10px] text-[var(--j-warning)]">{tr.approval_id}</span>
                              <ActionButton size="xs" variant="success" onClick={() => void approveInline(tr.approval_id!, true)}>
                                <Check size={11} /> Approve
                              </ActionButton>
                              <ActionButton size="xs" variant="danger" onClick={() => void approveInline(tr.approval_id!, false)}>
                                <X size={11} /> Reject
                              </ActionButton>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Error Recovery Inline Action */}
                  {m.error && (
                    <div className="mt-2.5 pt-2 border-t border-[var(--j-danger)]/20 flex items-center justify-end">
                      <ActionButton size="xs" variant="secondary" onClick={retryLast}>
                        <RotateCcw size={12} /> Retry request
                      </ActionButton>
                    </div>
                  )}
                </article>
              ))
            )}
            <div ref={endRef} />
          </SurfaceCard>

          {/* Composer */}
          <SurfaceCard className="p-3 space-y-2.5">
            {attachments.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {attachments.map((att, idx) => (
                  <div
                    key={`${att.name}-${idx}`}
                    className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg bg-[var(--j-interactive)] border border-[var(--j-border-strong)] text-xs"
                  >
                    {att.isImage && att.previewUrl ? (
                      <img src={att.previewUrl} alt={att.name} className="w-7 h-7 rounded object-cover" />
                    ) : (
                      <ImageIcon size={13} className="text-[var(--j-cyan)]" />
                    )}
                    <span className="font-mono text-[11px] text-[var(--j-ice)] max-w-[150px] truncate">{att.name}</span>
                    <button
                      type="button"
                      aria-label={`Remove ${att.name}`}
                      onClick={() => setAttachments((prev) => prev.filter((_, i) => i !== idx))}
                      className="text-[var(--j-muted)] hover:text-[var(--j-danger)] cursor-pointer"
                    >
                      <X size={13} />
                    </button>
                  </div>
                ))}
              </div>
            )}

            <div className="flex items-end gap-2">
              <label
                className="p-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] hover:border-[var(--j-border-strong)] cursor-pointer text-[var(--j-slate)] hover:text-[var(--j-ice)] transition-colors shrink-0"
                title="Attach files or images"
              >
                <Paperclip size={15} />
                <span className="sr-only">Attach files or images</span>
                <input
                  type="file"
                  multiple
                  accept="image/*,.txt,.md,.json,.csv,.py,.ts,.tsx,.js,.yaml,.yml,.log"
                  className="hidden"
                  onChange={handleFileAttach}
                />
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
                aria-label="Message Jarvis"
                placeholder="Message Jarvis..."
                className="min-w-0 flex-1 bg-[var(--j-canvas)] border border-[var(--j-border)] focus:border-[var(--j-cyan)] rounded-lg px-3 py-2 text-xs text-[var(--j-ice)] placeholder-[var(--j-muted)] resize-none focus:outline-none"
              />

              {streaming ? (
                <ActionButton variant="danger" size="md" onClick={stopGeneration} className="shrink-0">
                  <Square size={13} /> <span className="hidden sm:inline">Stop</span>
                </ActionButton>
              ) : (
                <>
                  <ActionButton
                    variant="secondary"
                    size="md"
                    onClick={retryLast}
                    title="Retry last prompt"
                    disabled={messages.length === 0}
                    className="hidden sm:inline-flex shrink-0"
                  >
                    <RotateCcw size={14} />
                  </ActionButton>
                  <ActionButton
                    variant="primary"
                    size="md"
                    onClick={() => void sendMessage()}
                    disabled={!input.trim() && attachments.length === 0}
                    className="shrink-0"
                  >
                    <Send size={13} /> <span className="hidden sm:inline">Send</span>
                  </ActionButton>
                </>
              )}
            </div>
          </SurfaceCard>
        </div>
      </div>
    </AppShell>
  );
}

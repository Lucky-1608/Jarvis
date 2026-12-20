import { useEffect, useState } from 'react';
import { Link } from 'wouter';
import {
  Activity,
  ArrowRight,
  Bot,
  Code2,
  Cpu,
  MessageSquare,
  Mic,
  Monitor,
  Send,
  ShieldCheck,
  Sparkles,
  Wrench,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { LivingCoreViewport } from '../components/core/LivingCoreViewport';
import { MarkdownRenderer } from '../components/ui/MarkdownRenderer';
import { ActionButton, MetricTile, StatusPill, SurfaceCard } from '../components/ui/WorkspacePrimitives';
import { apiFetch, checkBackendHealth } from '../lib/api';
import { useJarvisStore } from '../store/jarvisStore';

export function Home() {
  const [prompt, setPrompt] = useState('');
  const [sending, setSending] = useState(false);
  const [agentCount, setAgentCount] = useState<number | null>(null);
  const [toolCount, setToolCount] = useState<number | null>(null);
  const [primaryProvider, setPrimaryProvider] = useState<string>('checking...');
  const [healthy, setHealthy] = useState<boolean | null>(null);

  const messages = useJarvisStore((s) => s.messages);
  const addMessage = useJarvisStore((s) => s.addMessage);
  const setAIState = useJarvisStore((s) => s.setAIState);
  const reducedMotion = useJarvisStore((s) => s.reducedMotion);
  const setReducedMotion = useJarvisStore((s) => s.setReducedMotion);
  const lowPowerMode = useJarvisStore((s) => s.lowPowerMode);
  const setLowPowerMode = useJarvisStore((s) => s.setLowPowerMode);
  const pendingApprovalsCount = useJarvisStore((s) => s.pendingApprovalsCount);
  const setBackendConnected = useJarvisStore((s) => s.setBackendConnected);

  useEffect(() => {
    void checkBackendHealth().then((ok) => {
      setBackendConnected(ok);
      setHealthy(ok);
    });
    void apiFetch<{ count: number }>('/api/agents/definitions').then((r) => {
      if (r.ok) setAgentCount(r.data.count);
    });
    void apiFetch<{ count: number }>('/api/tools').then((r) => {
      if (r.ok) setToolCount(r.data.count);
    });
    void apiFetch<{ primary_provider: string }>('/api/models/providers').then((r) => {
      if (r.ok && r.data.primary_provider) setPrimaryProvider(r.data.primary_provider);
      else setPrimaryProvider('unavailable');
    });
  }, [setBackendConnected]);

  const handleQuickSend = async (e: React.FormEvent) => {
    e.preventDefault();
    const text = prompt.trim();
    if (!text || sending) return;
    setPrompt('');
    addMessage(text, true);
    setSending(true);
    setAIState('thinking');
    try {
      const res = await apiFetch<{
        content: string;
        provider: string;
        model: string;
        latency_ms?: number;
        plan?: { id?: string } | null;
        tool_results?: any[];
      }>('/api/chat', {
        method: 'POST',
        body: JSON.stringify({ message: text, channel: 'web' }),
      });
      if (res.ok) {
        addMessage(res.data.content, false, {
          provider: res.data.provider,
          model: res.data.model,
          latencyMs: res.data.latency_ms,
          planId: res.data.plan?.id,
          plan: res.data.plan,
          toolResults: res.data.tool_results,
        });
        setAIState('success');
      } else {
        addMessage(`Request failed (${res.status}): ${res.detail}`, false, { error: true });
        setAIState('error');
      }
    } finally {
      setSending(false);
    }
  };

  return (
    <AppShell
      title="Command Center"
      subtitle="Ask Jarvis or open a workspace"
      actions={
        <div className="hidden xl:flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setLowPowerMode(!lowPowerMode)}
            className={`px-2.5 py-1 rounded-md text-[11px] font-mono border transition-colors cursor-pointer ${
              lowPowerMode
                ? 'bg-[var(--j-success)]/12 text-[var(--j-success)] border-[var(--j-success)]/35'
                : 'bg-[var(--j-surface)] text-[var(--j-slate)] border-[var(--j-border)] hover:border-[var(--j-border-strong)]'
            }`}
            title="Toggle integrated GPU eco rendering profile"
          >
            {lowPowerMode ? 'iGPU Eco' : 'Full 3D'}
          </button>
          <button
            type="button"
            onClick={() => setReducedMotion(!reducedMotion)}
            className="px-2.5 py-1 rounded-md text-[11px] font-mono bg-[var(--j-surface)] text-[var(--j-slate)] border border-[var(--j-border)] hover:border-[var(--j-border-strong)] cursor-pointer"
            title="Toggle 2D reduced-motion core"
          >
            {reducedMotion ? '2D Core' : 'WebGL'}
          </button>
        </div>
      }
    >
      <div className="max-w-6xl mx-auto space-y-6 sm:space-y-6">
        {/* Hero Stage: Living AI Core + Direct Command Thread */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 sm:gap-6 items-stretch">
          <SurfaceCard className="lg:col-span-5 flex flex-col items-center justify-between gap-4 min-h-[320px] sm:min-h-[360px] relative overflow-hidden bg-gradient-to-b from-[#111622] via-[#0c1018] to-[#080a0e]">
            <div className="w-full flex items-center justify-between gap-2 text-[11px] font-mono text-[var(--j-muted)] z-10">
              <span>JARVIS CORE</span>
              <span className="text-[var(--j-cyan)] truncate max-w-[160px]">{primaryProvider}</span>
            </div>

            <div className="w-full h-[210px] sm:h-[250px] my-1">
              <LivingCoreViewport mode="command" scale={1.04} cameraZ={4.6} showFps />
            </div>

            <div className="w-full grid grid-cols-2 sm:flex sm:items-center sm:justify-center gap-2.5 z-10 pt-3 border-t border-[var(--j-border)]/70">
              <Link
                href="/voice"
                className="px-3.5 py-2.5 sm:py-1.5 rounded-xl sm:rounded-lg bg-[var(--j-interactive)] border border-[var(--j-border-strong)] hover:border-[var(--j-cyan)]/50 text-xs font-medium flex items-center justify-center gap-2 transition-colors"
              >
                <Mic size={14} className="text-[var(--j-cyan)] shrink-0" />
                <span>Voice Mode</span>
              </Link>
              <Link
                href="/desktop"
                className="px-3.5 py-2.5 sm:py-1.5 rounded-xl sm:rounded-lg bg-[var(--j-interactive)] border border-[var(--j-border-strong)] hover:border-[var(--j-success)]/50 text-xs font-medium flex items-center justify-center gap-2 transition-colors"
              >
                <Monitor size={14} className="text-[var(--j-success)] shrink-0" />
                <span>Desktop</span>
              </Link>
            </div>
          </SurfaceCard>

          <SurfaceCard className="lg:col-span-7 flex flex-col justify-between gap-4 min-h-[340px] sm:min-h-[360px]">
            <div className="flex items-center justify-between gap-3 pb-3 border-b border-[var(--j-border)]">
              <div className="flex items-center gap-2 min-w-0">
                <Sparkles size={15} className="text-[var(--j-cyan)] shrink-0" />
                <span className="text-sm font-medium text-[var(--j-ice)] truncate">Direct Command</span>
              </div>
              <Link href="/chat" className="text-xs text-[var(--j-cyan)] hover:underline inline-flex items-center gap-1 shrink-0">
                Open Chat <ArrowRight size={12} />
              </Link>
            </div>

            <div className="flex-1 overflow-y-auto py-2 space-y-3.5 max-h-[280px] sm:max-h-[235px]">
              {messages.length === 0 ? (
                <div className="py-6 sm:py-10 text-center space-y-4">
                  <p className="text-xs text-[var(--j-slate)] max-w-md mx-auto leading-relaxed">
                    Issue a goal, delegate to specialist agents, query memory, or launch a policy-gated desktop workflow.
                  </p>
                  <div className="flex flex-col sm:flex-row sm:flex-wrap justify-center gap-2">
                    {[
                      'Summarize system diagnostics and provider health',
                      'Search codebase for PolicyEngine approval rules',
                      'Review pending goals and upcoming deadlines',
                    ].map((suggestion) => (
                      <button
                        key={suggestion}
                        type="button"
                        onClick={() => setPrompt(suggestion)}
                        className="px-3 py-2 sm:px-2.5 sm:py-1.5 rounded-lg sm:rounded-md bg-[var(--j-rail)] border border-[var(--j-border)] hover:border-[var(--j-cyan)]/40 text-xs sm:text-[11px] text-[var(--j-slate)] hover:text-[var(--j-ice)] text-left sm:text-center transition-colors cursor-pointer"
                      >
                        {suggestion}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                messages.slice(-6).map((m) => (
                  <div
                    key={m.id}
                    className={`px-3.5 py-3 rounded-xl border text-xs ${
                      m.role === 'user'
                        ? 'bg-[var(--j-interactive)] border-[var(--j-border-strong)] ml-4 sm:ml-8'
                        : m.error
                          ? 'bg-[var(--j-danger)]/8 border-[var(--j-danger)]/35 mr-2 sm:mr-6'
                          : 'bg-[var(--j-rail)] border-[var(--j-border)] mr-2 sm:mr-6'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 text-[10px] font-mono text-[var(--j-muted)] mb-1.5">
                      <span className="truncate">{m.role === 'user' ? 'Operator' : `Jarvis${m.model ? ` · ${m.model}` : ''}`}</span>
                      <span className="tabular-nums shrink-0">{m.timestamp}</span>
                    </div>
                    {m.role === 'jarvis' ? (
                      <MarkdownRenderer content={m.text} className="text-xs" />
                    ) : (
                      <div className="whitespace-pre-wrap text-[var(--j-ice)] leading-relaxed">{m.text}</div>
                    )}
                  </div>
                ))
              )}
            </div>

            <form onSubmit={handleQuickSend} className="pt-3 border-t border-[var(--j-border)] flex flex-col sm:flex-row gap-2.5 sm:gap-2">
              <input
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                aria-label="Direct command prompt"
                placeholder="What would you like to do?"
                className="min-w-0 flex-1 px-3.5 py-2.5 sm:px-3 sm:py-2 rounded-xl sm:rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] focus:border-[var(--j-cyan)] text-xs text-[var(--j-ice)] placeholder-[var(--j-muted)] focus:outline-none"
              />
              <ActionButton type="submit" variant="primary" disabled={sending || !prompt.trim()} className="w-full sm:w-auto">
                <Send size={13} />
                {sending ? 'Running...' : 'Execute'}
              </ActionButton>
            </form>
          </SurfaceCard>
        </div>

        {/* Live Platform Telemetry (100% real backend counts) */}
        <div className="grid grid-cols-1 min-[400px]:grid-cols-2 lg:grid-cols-4 gap-3.5 sm:gap-4">
          <Link href="/agents" className="block">
            <MetricTile
              label="Registered Agents"
              value={agentCount ?? '—'}
              meta="56 logical roles + Desktop"
              icon={<Bot size={15} className="text-[var(--j-violet)]" />}
            />
          </Link>
          <Link href="/tools" className="block">
            <MetricTile
              label="Tool Registry"
              value={toolCount ?? '—'}
              meta="Registered tool definitions"
              icon={<Wrench size={15} className="text-[var(--j-cyan)]" />}
              tone="cyan"
            />
          </Link>
          <Link href="/settings" className="block">
            <MetricTile
              label="Configured provider"
              value={primaryProvider}
              meta={healthy === false ? 'Backend unreachable' : 'Check availability in Settings'}
              icon={<Cpu size={15} className="text-[var(--j-success)]" />}
              tone={healthy === false ? 'danger' : 'default'}
            />
          </Link>
          <Link href="/trust" className="block">
            <MetricTile
              label="Pending Approvals"
              value={pendingApprovalsCount}
              meta="Review in Approval Center"
              icon={<ShieldCheck size={15} className="text-[var(--j-warning)]" />}
              tone={pendingApprovalsCount > 0 ? 'warning' : 'success'}
            />
          </Link>
        </div>

        {/* Focused Workspace Launchers */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            {
              title: 'AI Chat Workspace',
              desc: 'Streaming Markdown, code blocks, attachments, history & tool calls.',
              path: '/chat',
              icon: MessageSquare,
              badge: 'Interactive',
            },
            {
              title: 'Desktop Control Center',
              desc: 'Native Win32 SendInput typing, UIA tree & live screen preview.',
              path: '/desktop',
              icon: Monitor,
              badge: 'Win32 Engine',
            },
            {
              title: 'Engineering Studio',
              desc: 'Monaco diff editor, AST file explorer, worktrees & sandboxed pytest.',
              path: '/developer',
              icon: Code2,
              badge: 'DevOps',
            },
            {
              title: 'System & Execution Logs',
              desc: 'Real-time CPU/RAM telemetry, traces, diagnostics & self-healing.',
              path: '/monitor',
              icon: Activity,
              badge: 'Observability',
            },
          ].map((card) => {
            const Icon = card.icon;
            return (
              <Link key={card.path} href={card.path} className="block">
                <SurfaceCard className="h-full hover:border-[var(--j-cyan)]/40 transition-colors flex flex-col justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                      <span className="flex items-center gap-2 text-xs font-semibold text-[var(--j-ice)]">
                        <Icon size={14} className="text-[var(--j-cyan)] shrink-0" />
                        {card.title}
                      </span>
                      <StatusPill tone="neutral">{card.badge}</StatusPill>
                    </div>
                    <p className="text-xs text-[var(--j-slate)] leading-relaxed">{card.desc}</p>
                  </div>
                </SurfaceCard>
              </Link>
            );
          })}
        </div>
      </div>
    </AppShell>
  );
}

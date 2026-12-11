import { useEffect, useState } from 'react';
import { Link } from 'wouter';
import {
  Activity,
  ArrowRight,
  Bot,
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
import { StatusPill, SurfaceCard } from '../components/ui/WorkspacePrimitives';
import { apiFetch, checkBackendHealth } from '../lib/api';
import { useJarvisStore } from '../store/jarvisStore';

export function Home() {
  const [prompt, setPrompt] = useState('');
  const [sending, setSending] = useState(false);
  const [agentCount, setAgentCount] = useState<number | null>(null);
  const [toolCount, setToolCount] = useState<number | null>(null);
  const [primaryProvider, setPrimaryProvider] = useState<string>('auto');

  const messages = useJarvisStore((s) => s.messages);
  const addMessage = useJarvisStore((s) => s.addMessage);
  const setAIState = useJarvisStore((s) => s.setAIState);
  const reducedMotion = useJarvisStore((s) => s.reducedMotion);
  const setReducedMotion = useJarvisStore((s) => s.setReducedMotion);
  const lowPowerMode = useJarvisStore((s) => s.lowPowerMode);
  const setLowPowerMode = useJarvisStore((s) => s.setLowPowerMode);
  const setBackendConnected = useJarvisStore((s) => s.setBackendConnected);

  useEffect(() => {
    void checkBackendHealth().then((ok) => setBackendConnected(ok));
    void apiFetch<{ count: number }>('/api/agents').then((r) => {
      if (r.ok) setAgentCount(r.data.count);
    });
    void apiFetch<{ count: number }>('/api/tools').then((r) => {
      if (r.ok) setToolCount(r.data.count);
    });
    void apiFetch<{ primary_provider: string }>('/api/models/providers').then((r) => {
      if (r.ok && r.data.primary_provider) setPrimaryProvider(r.data.primary_provider);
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
      const res = await apiFetch<{ content: string; provider: string; model: string; plan?: { id?: string } }>(
        '/api/chat',
        {
          method: 'POST',
          body: JSON.stringify({ message: text, channel: 'web' }),
        }
      );
      if (res.ok) {
        addMessage(res.data.content, false, {
          provider: res.data.provider,
          model: res.data.model,
          planId: res.data.plan?.id,
        });
        setAIState('success');
      } else {
        addMessage(`Request failed (${res.status}): ${res.detail}`, false);
        setAIState('error');
      }
    } finally {
      setSending(false);
    }
  };

  return (
    <AppShell
      title="Jarvis Command Center"
      subtitle="Unified Multi-Agent Operating Platform"
      actions={
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setLowPowerMode(!lowPowerMode)}
            className={`px-2.5 py-1 rounded-md text-[11px] font-mono border transition-colors ${
              lowPowerMode
                ? 'bg-[#68c998]/15 text-[#68c998] border-[#68c998]/40'
                : 'bg-[#151821] text-[#9ea5b3] border-[#252936]'
            }`}
            title="Adaptive particle & DPR limit for integrated GPUs"
          >
            {lowPowerMode ? 'iGPU Eco' : 'Full 3D'}
          </button>
          <button
            type="button"
            onClick={() => setReducedMotion(!reducedMotion)}
            className="px-2.5 py-1 rounded-md text-[11px] font-mono bg-[#151821] text-[#9ea5b3] border border-[#252936] hover:border-[#343949]"
          >
            {reducedMotion ? '2D Core' : 'WebGL'}
          </button>
        </div>
      }
    >
      <div className="max-w-6xl mx-auto space-y-6">
        {/* Living AI Core Stage + Command Input */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-stretch">
          <SurfaceCard className="lg:col-span-5 flex flex-col items-center justify-between min-h-[340px] relative overflow-hidden bg-gradient-to-b from-[#131722] to-[#0d1017]">
            <div className="w-full flex items-center justify-between text-[11px] font-mono text-[#666d7d] z-10">
              <span>JARVIS CORE v2.0</span>
              <span className="text-[#81b4e8]">{primaryProvider}</span>
            </div>
            <div className="w-full h-[260px]">
              <LivingCoreViewport scale={1.05} cameraZ={4.6} />
            </div>
            <div className="w-full flex items-center justify-center gap-2 z-10">
              <Link
                href="/voice"
                className="px-3 py-1.5 rounded-lg bg-[#1c202b] border border-[#343949] hover:border-[#5ed0f5] text-xs flex items-center gap-1.5"
              >
                <Mic size={13} className="text-[#5ed0f5]" />
                Voice Mode
              </Link>
              <Link
                href="/desktop"
                className="px-3 py-1.5 rounded-lg bg-[#1c202b] border border-[#343949] hover:border-[#68c998] text-xs flex items-center gap-1.5"
              >
                <Monitor size={13} className="text-[#68c998]" />
                Desktop Control
              </Link>
            </div>
          </SurfaceCard>

          <SurfaceCard className="lg:col-span-7 flex flex-col justify-between min-h-[340px]">
            <div className="flex items-center justify-between pb-3 border-b border-[#252936]">
              <div className="flex items-center gap-2">
                <Sparkles size={15} className="text-[#5ed0f5]" />
                <span className="text-sm font-medium">Direct Command & Live Thread</span>
              </div>
              <Link href="/chat" className="text-xs text-[#5ed0f5] hover:underline flex items-center gap-1">
                Full Chat Workspace <ArrowRight size={12} />
              </Link>
            </div>

            <div className="flex-1 overflow-y-auto py-3 space-y-2.5 max-h-[220px]">
              {messages.length === 0 ? (
                <div className="text-xs text-[#666d7d] py-8 text-center">
                  Issue a goal, invoke a specialist workflow, or ask Jarvis to inspect your workspace or desktop.
                </div>
              ) : (
                messages.slice(-6).map((m) => (
                  <div
                    key={m.id}
                    className={`px-3 py-2 rounded-lg text-xs leading-relaxed ${
                      m.role === 'user'
                        ? 'bg-[#1c202b] border border-[#343949] ml-8 text-[#f0f2f7]'
                        : 'bg-[#101218] border border-[#252936] mr-8 text-[#d8dce6]'
                    }`}
                  >
                    <div className="flex items-center justify-between text-[10px] font-mono text-[#666d7d] mb-1">
                      <span>{m.role === 'user' ? 'OPERATOR' : `JARVIS${m.model ? ` · ${m.model}` : ''}`}</span>
                      <span>{m.timestamp}</span>
                    </div>
                    <div className="whitespace-pre-wrap">{m.text}</div>
                  </div>
                ))
              )}
            </div>

            <form onSubmit={handleQuickSend} className="pt-3 border-t border-[#252936] flex gap-2">
              <input
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder="Ask Jarvis to research, edit code, automate, or control desktop..."
                className="flex-1 px-3 py-2 rounded-lg bg-[#090b0f] border border-[#252936] focus:border-[#5ed0f5] text-xs text-[#f0f2f7] placeholder-[#666d7d] focus:outline-none"
              />
              <button
                type="submit"
                disabled={sending || !prompt.trim()}
                className="px-4 py-2 rounded-lg bg-[#5ed0f5] text-[#090b0f] font-medium text-xs hover:opacity-90 disabled:opacity-40 flex items-center gap-1.5"
              >
                <Send size={13} />
                {sending ? 'Running...' : 'Execute'}
              </button>
            </form>
          </SurfaceCard>
        </div>

        {/* Real Platform Metrics */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <Link href="/agents">
            <SurfaceCard className="hover:border-[#343949] transition-colors cursor-pointer">
              <div className="flex items-center justify-between text-xs text-[#9ea5b3] mb-1">
                <span>Registered Agents</span>
                <Bot size={14} className="text-[#9b8afb]" />
              </div>
              <div className="text-2xl font-brand font-semibold">{agentCount ?? '—'}</div>
              <div className="text-[11px] font-mono text-[#666d7d] mt-1">56 roles + Desktop mapped</div>
            </SurfaceCard>
          </Link>

          <Link href="/tools">
            <SurfaceCard className="hover:border-[#343949] transition-colors cursor-pointer">
              <div className="flex items-center justify-between text-xs text-[#9ea5b3] mb-1">
                <span>Tool Registry</span>
                <Wrench size={14} className="text-[#5ed0f5]" />
              </div>
              <div className="text-2xl font-brand font-semibold">{toolCount ?? '—'}</div>
              <div className="text-[11px] font-mono text-[#666d7d] mt-1">Schema & policy gated</div>
            </SurfaceCard>
          </Link>

          <Link href="/settings">
            <SurfaceCard className="hover:border-[#343949] transition-colors cursor-pointer">
              <div className="flex items-center justify-between text-xs text-[#9ea5b3] mb-1">
                <span>Primary Runtime</span>
                <Cpu size={14} className="text-[#68c998]" />
              </div>
              <div className="text-lg font-mono font-semibold truncate">{primaryProvider}</div>
              <div className="text-[11px] font-mono text-[#666d7d] mt-1">Circuit-breaker protected</div>
            </SurfaceCard>
          </Link>

          <Link href="/trust">
            <SurfaceCard className="hover:border-[#343949] transition-colors cursor-pointer">
              <div className="flex items-center justify-between text-xs text-[#9ea5b3] mb-1">
                <span>Governance & Audit</span>
                <ShieldCheck size={14} className="text-[#e2b568]" />
              </div>
              <div className="mt-1">
                <StatusPill tone="success">PolicyEngine Active</StatusPill>
              </div>
              <div className="text-[11px] font-mono text-[#666d7d] mt-2">Single-use SHA-256 approvals</div>
            </SurfaceCard>
          </Link>
        </div>

        {/* Quick Workspace Launchers */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {[
            { title: 'AI Chat Workspace', desc: 'Streaming markdown, attachments, model/agent selection', path: '/chat', icon: MessageSquare },
            { title: 'Desktop Control Center', desc: 'Win32 SendInput typing, UIA tree, live screen viewer', path: '/desktop', icon: Monitor },
            { title: 'Coding & Terminal', desc: 'AST index, Monaco diff workspace, worktrees & pytest', path: '/developer', icon: Cpu },
            { title: 'Monitoring & Logs', desc: 'Trace logs, system health, self-healing diagnostics', path: '/monitor', icon: Activity },
          ].map((card) => {
            const Icon = card.icon;
            return (
              <Link key={card.path} href={card.path}>
                <SurfaceCard className="h-full hover:border-[#5ed0f5]/40 transition-colors cursor-pointer">
                  <div className="flex items-center gap-2 text-sm font-medium text-[#f0f2f7] mb-1">
                    <Icon size={15} className="text-[#5ed0f5]" />
                    {card.title}
                  </div>
                  <p className="text-xs text-[#666d7d]">{card.desc}</p>
                </SurfaceCard>
              </Link>
            );
          })}
        </div>
      </div>
    </AppShell>
  );
}

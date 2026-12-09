import { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { useJarvisStore } from '../../store/jarvisStore';
import { api } from '../../lib/api';
import { CheckCircle2, CircleDashed, Clock, Smartphone, WifiOff, Wifi, Send, RefreshCw, KeyRound, ShieldAlert, StopCircle, Activity } from 'lucide-react';
import { Link } from 'wouter';

export function RightPanelContent({ className = '' }: { className?: string }) {
  const { currentTask, executionEvents, recentTools, whatsappStatus, whatsappQr, whatsappPairingCode, telegramStatus, backendConnected } = useJarvisStore();
  const [isResetting, setIsResetting] = useState(false);
  const [isPairingLoading, setIsPairingLoading] = useState(false);
  const [pendingApprovals, setPendingApprovals] = useState<number>(0);
  const [recentPlans, setRecentPlans] = useState<any[]>([]);

  const loadCommandCenterTelemetry = async () => {
    const [appRes, planRes] = await Promise.all([
      api.get<{ approvals?: any[] }>('/api/trust/approvals?status=pending'),
      api.get<{ plans?: any[] }>('/api/plans'),
    ]);
    if (appRes.ok) setPendingApprovals((appRes.data?.approvals || []).length);
    if (planRes.ok) setRecentPlans((planRes.data?.plans || []).slice(0, 3));
  };

  useEffect(() => {
    loadCommandCenterTelemetry().catch(() => {});
  }, []);

  const handleCancelPlan = async (planId: string) => {
    await api.post(`/api/plans/${planId}/cancel`);
    loadCommandCenterTelemetry().catch(() => {});
  };

  const handleResetWhatsApp = async () => {
    setIsResetting(true);
    try {
      await api.post('/api/whatsapp/reset');
    } catch (e) {
      console.error('Failed to reset WhatsApp session:', e);
    } finally {
      setTimeout(() => setIsResetting(false), 2000);
    }
  };

  const handleRequestPairingCode = async () => {
    setIsPairingLoading(true);
    try {
      const res = await api.post<{ status: string; pairing_code?: string }>('/api/whatsapp/pairing-code');
      if (res.ok && res.data?.pairing_code) {
        useJarvisStore.setState({ whatsappPairingCode: res.data.pairing_code });
      }
    } catch (e) {
      console.error('Failed to request pairing code:', e);
    } finally {
      setIsPairingLoading(false);
    }
  };

  return (
    <div className={`flex flex-col gap-8 ${className}`}>
      
      {/* Current Task */}
      {currentTask && (
        <section>
          <h3 className="text-[10px] uppercase tracking-widest text-[var(--text-muted)] font-semibold mb-3">Current Task</h3>
          <div className="bg-[rgba(0,0,0,0.3)] rounded-lg p-3 border border-[rgba(255,255,255,0.05)] relative overflow-hidden">
            <div className="absolute top-0 left-0 w-full h-1 bg-zinc-800">
              <motion.div 
                className="h-full bg-[var(--accent-cyan)] shadow-[0_0_10px_rgba(0,212,255,0.5)]"
                initial={{ width: 0 }}
                animate={{ width: `${currentTask.progress}%` }}
                transition={{ type: "spring", stiffness: 50 }}
              />
            </div>
            <h4 className="text-sm font-medium text-[var(--text-primary)] mt-1 mb-3">{currentTask.title}</h4>
            <div className="flex flex-col gap-2">
              {currentTask.steps.map(step => (
                <div key={step.id} className="flex items-center gap-2 text-xs">
                  {step.status === 'completed' ? (
                    <CheckCircle2 size={14} className="text-green-500" />
                  ) : step.status === 'in-progress' ? (
                    <motion.div animate={{ rotate: 360 }} transition={{ repeat: Infinity, duration: 2, ease: "linear" }}>
                      <CircleDashed size={14} className="text-[var(--accent-cyan)]" />
                    </motion.div>
                  ) : (
                    <CircleDashed size={14} className="text-zinc-600" />
                  )}
                  <span className={step.status === 'pending' ? 'text-zinc-500' : 'text-zinc-300'}>{step.label}</span>
                </div>
              ))}
            </div>
          </div>
        </section>
      )}



      {/* Pending Approvals Alert + Live Plans */}
      <section>
        <div className="flex items-center justify-between mb-2">
          <h3 className="text-[10px] uppercase tracking-widest text-[var(--text-muted)] font-semibold">Command Control</h3>
          <button onClick={loadCommandCenterTelemetry} className="text-[10px] text-zinc-400 hover:text-[var(--accent-cyan)]">Refresh</button>
        </div>
        <Link href="/trust" className="block mb-2">
          <div className={`p-2.5 rounded-md border flex items-center justify-between text-xs ${pendingApprovals > 0 ? 'border-amber-500/40 bg-amber-500/10 text-amber-300' : 'border-white/5 bg-black/20 text-zinc-400'}`}>
            <span className="flex items-center gap-2"><ShieldAlert size={14} /> Pending Approvals</span>
            <span className="font-mono font-bold">{pendingApprovals}</span>
          </div>
        </Link>
        {recentPlans.length > 0 && (
          <div className="flex flex-col gap-1.5">
            {recentPlans.map((p) => (
              <div key={p.plan_id} className="p-2 rounded bg-black/30 border border-white/5 text-[11px] flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <div className="text-zinc-200 truncate">{p.goal}</div>
                  <div className="text-[10px] text-zinc-500 font-mono">{p.status}</div>
                </div>
                {(p.status === 'running' || p.status === 'pending' || p.status === 'awaiting_approval') && (
                  <button
                    onClick={() => handleCancelPlan(p.plan_id)}
                    title="Cancel plan"
                    className="p-1 rounded text-red-400 hover:bg-red-500/20"
                  >
                    <StopCircle size={14} />
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Live Execution Trace */}
      {(executionEvents.length > 0 || recentTools.length > 0) && (
        <section>
          <h3 className="text-[10px] uppercase tracking-widest text-[var(--text-muted)] font-semibold mb-2 flex items-center gap-1.5">
            <Activity size={12} /> Live Execution Trace
          </h3>
          <div className="flex flex-col gap-1.5 font-mono text-[11px]">
            {executionEvents.slice(0, 6).map((ev) => (
              <div key={ev.id} className="p-1.5 rounded bg-black/25 border border-white/5 text-zinc-300 truncate">
                <span className="text-zinc-500 mr-1.5">{ev.timestamp}</span>
                <span className="text-[var(--accent-cyan)]">{ev.summary}</span>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* System Logs */}
      <section>
        <h3 className="text-[10px] uppercase tracking-widest text-[var(--text-muted)] font-semibold mb-3">System Logs</h3>
        <div className="flex flex-col gap-2 font-mono">
          {useJarvisStore().logs.slice().reverse().slice(0, 10).map(log => (
            <div key={log.id} className={`flex flex-col gap-1 text-xs py-1 ${log.type === 'error' ? 'text-red-400' : log.type === 'warning' ? 'text-yellow-400' : 'text-zinc-300'}`}>
              <div className="flex items-center gap-2">
                <span className="text-[10px] opacity-70 flex items-center gap-1"><Clock size={10} />{log.timestamp}</span>
                {log.type === 'error' && <CircleDashed size={12} className="text-red-500" />}
              </div>
              <div className="pl-1 border-l border-zinc-700/50 break-words">{log.message}</div>
            </div>
          ))}
        </div>
      </section>

      {/* Backend Connection Status */}
      <section className="mt-auto">
        <h3 className="text-[10px] uppercase tracking-widest text-[var(--text-muted)] font-semibold mb-3">Backend Connection</h3>
        <div 
          onClick={() => {
            useJarvisStore.getState().connectWebSocket();
          }}
          className="bg-[rgba(0,0,0,0.2)] hover:bg-[rgba(255,255,255,0.03)] cursor-pointer transition-colors p-3 rounded-md border border-[rgba(255,255,255,0.03)] flex items-center justify-between"
          title="Click to test connection / reconnect"
        >
          <div className="flex items-center gap-2 text-xs font-medium">
            {backendConnected ? (
              <><Wifi size={14} className="text-green-400" /> <span className="text-green-400">Connected</span></>
            ) : (
              <><WifiOff size={14} className="text-red-400" /> <span className="text-red-400">Offline</span></>
            )}
          </div>
          <span className="text-[10px] text-zinc-500">
            API: {backendConnected ? '8000' : '—'}
          </span>
        </div>
      </section>

      {/* Integrations */}
      <section>
        <h3 className="text-[10px] uppercase tracking-widest text-[var(--text-muted)] font-semibold mb-3">Integrations</h3>
        <div className="bg-[rgba(0,0,0,0.2)] p-3 rounded-md border border-[rgba(255,255,255,0.03)] flex flex-col gap-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs text-white font-medium">
              <Smartphone size={14} className="text-zinc-400" /> WhatsApp Bridge
            </div>
            <div className="flex items-center gap-1.5 text-[10px]">
              {whatsappStatus === 'connected' ? (
                <><div className="w-1.5 h-1.5 rounded-full bg-green-500 animate-pulse" /> Linked</>
              ) : whatsappStatus === 'waiting_qr' ? (
                <><div className="w-1.5 h-1.5 rounded-full bg-yellow-500 animate-pulse" /> Scan QR</>
              ) : (
                <><div className="w-1.5 h-1.5 rounded-full bg-red-500" /> Offline</>
              )}
            </div>
          </div>
          
          {whatsappStatus === 'waiting_qr' && (
            <div className="flex flex-col items-center gap-2 mt-2 pb-2">
              {whatsappQr ? (
                <div className="bg-white p-2 rounded-lg inline-block shadow-lg">
                  <img src={whatsappQr} alt="WhatsApp QR Code" className="w-32 h-32 object-contain" />
                </div>
              ) : (
                <div className="w-32 h-32 rounded-lg border border-dashed border-zinc-700 flex flex-col items-center justify-center text-zinc-500 text-[10px] text-center p-2">
                  <CircleDashed size={20} className="animate-spin mb-1 text-[var(--accent-cyan)]" />
                  Generating QR...
                </div>
              )}

              {whatsappPairingCode ? (
                <div className="w-full bg-zinc-900/90 border border-[var(--accent-cyan)]/50 rounded-lg p-2.5 text-center mt-1">
                  <div className="text-[10px] text-zinc-300 font-medium mb-1">WhatsApp Pairing Code</div>
                  <div className="font-mono text-sm tracking-widest text-[var(--accent-cyan)] font-bold select-all bg-black/50 py-1 px-2 rounded border border-[var(--accent-cyan)]/30">
                    {whatsappPairingCode}
                  </div>
                  <div className="text-[9px] text-zinc-400 mt-1">
                    WhatsApp &gt; Linked Devices &gt; Link with phone number instead
                  </div>
                </div>
              ) : null}

              <div className="flex items-center gap-2 mt-1">
                <button
                  onClick={handleResetWhatsApp}
                  disabled={isResetting}
                  className="text-[10px] px-2.5 py-1 rounded bg-zinc-800 hover:bg-zinc-700 text-zinc-300 flex items-center gap-1.5 transition-colors border border-zinc-700"
                  title="Clears stale session credentials on server and generates a fresh QR"
                >
                  <RefreshCw size={11} className={isResetting ? "animate-spin text-[var(--accent-cyan)]" : ""} />
                  {isResetting ? "Resetting..." : "Reset Session"}
                </button>

                <button
                  onClick={handleRequestPairingCode}
                  disabled={isPairingLoading}
                  className="text-[10px] px-2.5 py-1 rounded bg-[rgba(0,212,255,0.1)] hover:bg-[rgba(0,212,255,0.2)] text-[var(--accent-cyan)] flex items-center gap-1.5 transition-colors border border-[rgba(0,212,255,0.3)]"
                  title="Link device with phone number instead of scanning QR"
                >
                  <KeyRound size={11} className={isPairingLoading ? "animate-spin" : ""} />
                  {isPairingLoading ? "Generating..." : "Pairing Code"}
                </button>
              </div>

              <span className="text-[9px] text-zinc-400 text-center leading-tight mt-0.5">
                Scan QR or click <b>Pairing Code</b> to link by phone number.
              </span>
            </div>
          )}

          {/* Telegram Integration */}
          <div className="flex items-center justify-between border-t border-[rgba(255,255,255,0.05)] pt-3 mt-1">
            <div className="flex items-center gap-2 text-xs text-white font-medium">
              <Send size={14} className="text-blue-400" /> Telegram Bot
            </div>
            <div className="flex items-center gap-1.5 text-[10px]">
              {telegramStatus === 'connected' ? (
                <><div className="w-1.5 h-1.5 rounded-full bg-green-500 animate-pulse" /> Linked</>
              ) : (
                <><div className="w-1.5 h-1.5 rounded-full bg-red-500" /> Offline</>
              )}
            </div>
          </div>

        </div>
      </section>

    </div>
  );
}

export function RightPanel() {
  return (
    <motion.div 
      initial={{ x: 100, opacity: 0 }}
      animate={{ x: 0, opacity: 1 }}
      transition={{ type: 'spring', stiffness: 100, damping: 20, delay: 0.2 }}
      className="hidden lg:flex w-80 h-full border-l border-[var(--border-subtle)] bg-[var(--bg-panel)] backdrop-blur-xl flex-col z-10 shrink-0 overflow-y-auto"
    >
      <div className="p-5">
        <RightPanelContent />
      </div>
    </motion.div>
  );
}
import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Camera,
  Command,
  Crosshair,
  Eye,
  Keyboard,
  MousePointer2,
  OctagonAlert,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  ScrollText,
  Server,
  Shield,
  Square,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import {
  ActionButton,
  EmptyState,
  ErrorBanner,
  StatusPill,
  SurfaceCard,
  SurfacePanel,
  TabBar,
  UnavailableState,
} from '../components/ui/WorkspacePrimitives';
import { useJarvisStore } from '../store/jarvisStore';
import { apiFetch, clearAuthSession, getBaseUrl } from '../lib/api';

interface DesktopStatus {
  native_engine_available: boolean;
  platform?: string;
  profiles?: Record<string, { sentence_pause_ms: number; paragraph_pause_ms: number }>;

  transport?: 'local_dll' | 'pc_companion' | 'none';
  companion_connected?: boolean;
  emergency_stopped: boolean;
  global_paused: boolean;
  cursor?: { x: number; y: number };
  mouse_status?: {
    action?: string;
    x?: number | null;
    y?: number | null;
    target?: string;
    clicks?: number;
    status?: string;
  };
  foreground_window: {
    hwnd?: number;
    pid?: number;
    process?: string;
    title?: string;
    elevated?: boolean;
    error?: string;
  };
  focused_element: {
    available?: boolean;
    name?: string;
    is_password?: boolean;
    control_type?: number;
  };
  monitors: Array<{ index: number; device: string; width: number; height: number; primary: boolean }>;
  typing: {
    state: string;
    chars_queued: number;
    chars_typed: number;
    progress_pct: number;
    wpm_actual: number;
    target_title: string;
    target_process: string;
    error?: string | null;
  };
}

interface WinInfo {
  hwnd: number;
  pid: number;
  process: string;
  title: string;
  width: number;
  height: number;
}

export function DesktopControlPage() {
  const [tab, setTab] = useState<'control' | 'pointer' | 'screen' | 'logs'>(() =>
    window.location.hash.includes('tab=screen') ? 'screen' : 'control'
  );
  const [activeBackendUrl, setActiveBackendUrl] = useState<string>('');
  const [status, setStatus] = useState<DesktopStatus | null>(null);
  const [windows, setWindows] = useState<WinInfo[]>([]);
  const [uiaElements, setUiaElements] = useState<Array<Record<string, unknown>>>([]);
  const [desktopLogs, setDesktopLogs] = useState<any[]>([]);
  const [screenshotB64, setScreenshotB64] = useState<string>('');
  const [captureBounds, setCaptureBounds] = useState<{ width: number; height: number } | null>(null);
  const [monitorIdx, setMonitorIdx] = useState(0);
  const [capturing, setCapturing] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [relayEnabled, setRelayEnabled] = useState<boolean | null>(null);
  const [relayBusy, setRelayBusy] = useState(false);

  const isTauriDesktop =
    typeof window !== 'undefined' &&
    ('__TAURI_INTERNALS__' in window || '__TAURI__' in window);

  const invokeTauri = useCallback(async <T = Record<string, unknown>>(cmd: string, args: Record<string, unknown> = {}): Promise<T | null> => {
    if (!isTauriDesktop) return null;
    const tauri = (window as any).__TAURI_INTERNALS__ || (window as any).__TAURI__?.core;
    if (!tauri || typeof tauri.invoke !== 'function') return null;
    return (await tauri.invoke(cmd, args)) as T;
  }, [isTauriDesktop]);

  // Typing & punctuation-pause configuration
  const [textToType, setTextToType] = useState('');
  const [streamPrompt, setStreamPrompt] = useState('');
  const [profile, setProfile] = useState('natural');
  const [customWpm, setCustomWpm] = useState('65');
  const [useCustomWpm, setUseCustomWpm] = useState(false);
  const [sentencePauseMs, setSentencePauseMs] = useState('130');
  const [paragraphPauseMs, setParagraphPauseMs] = useState('240');
  const [target, setTarget] = useState<WinInfo | null>(null);
  const [arming, setArming] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  const stopped = useJarvisStore((state) => state.emergencyStopped);
  const [targetTitle, setTargetTitle] = useState('');
  const [targetProcess, setTargetProcess] = useState('');
  const [approvalId, setApprovalId] = useState('');
  const [actionMsg, setActionMsg] = useState('');
  const [actionError, setActionError] = useState(false);

  // Pointer, Drag-Select, UIA Click & Hotkey controls
  const [ptrX, setPtrX] = useState('400');
  const [ptrY, setPtrY] = useState('300');
  const [ptrButton, setPtrButton] = useState<'left' | 'right' | 'middle'>('left');
  const [dragEndX, setDragEndX] = useState('760');
  const [dragEndY, setDragEndY] = useState('300');
  const [uiaTargetName, setUiaTargetName] = useState('');
  const [hotkeyInput, setHotkeyInput] = useState('ctrl, c');

  const refresh = useCallback(async () => {
    const resolved = await getBaseUrl();
    setActiveBackendUrl(resolved || window.location.origin);
    if (isTauriDesktop) {
      try {
        const localRelay = await invokeTauri<{ relay_enabled?: boolean }>('desktop_relay_status');
        if (localRelay && typeof localRelay.relay_enabled === 'boolean') {
          setRelayEnabled(localRelay.relay_enabled);
        }
      } catch {
        // ignore IPC probe failures
      }
    }
    const [st, wins, execs] = await Promise.all([
      apiFetch<DesktopStatus>('/api/desktop/status'),
      apiFetch<{ windows: WinInfo[] }>('/api/desktop/windows'),
      apiFetch<{ executions: any[] }>('/api/tools/executions?limit=40'),
    ]);
    if (st.ok) {
      setStatus(st.data);
      setLoadError(null);
    } else {
      setStatus(null);
      setLoadError(st.detail);
    }
    setWindows(wins.ok ? wins.data.windows || [] : []);
    if (execs.ok) {
      const filtered = (execs.data.executions || []).filter((e: any) =>
        String(e.tool_name || '').toLowerCase().includes('desktop') ||
        String(e.tool_name || '').toLowerCase().includes('screen') ||
        String(e.tool_name || '').toLowerCase().includes('window')
      );
      setDesktopLogs(filtered);
    }
  }, [invokeTauri, isTauriDesktop]);

  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), 3000);
    return () => clearInterval(timer);
  }, [refresh]);

  useEffect(() => {
    const onHash = () => {
      if (window.location.hash.includes('tab=screen')) setTab('screen');
    };
    window.addEventListener('hashchange', onHash);
    return () => window.removeEventListener('hashchange', onHash);
  }, []);

  const disarm = useCallback(() => {
    window.clearTimeout(timer.current);
    timer.current = undefined;
    setArming(false);
  }, []);

  useEffect(() => {
    disarm();
    return () => window.clearTimeout(timer.current);
  }, [disarm, stopped, status?.emergency_stopped, tab]);

  type ActionResponse = {
    status?: string;
    approval_id?: string;
    state?: string;
    error?: string;
    image_b64?: string;
    image_base64?: string;
    bounds?: { width: number; height: number };
  };

  const sendAction = async (route: string, body: Record<string, unknown>) => {
    setActionError(false);
    const response = await apiFetch<ActionResponse>('/api/desktop/' + route, {
      method: 'POST',
      body: JSON.stringify({ ...body, approval_id: approvalId || undefined }),
    });
    if (!response.ok) {
      setActionError(true);
      setActionMsg(response.detail);
      if (response.status === 403) setApprovalId('');
      return;
    }
    const result = response.data;
    if (result.status === 'awaiting_approval' && result.approval_id) {
      setApprovalId(result.approval_id);
      setActionMsg('Review the pending request in the approval menu above. After approval, repeat the same action.');
      return;
    }
    setApprovalId('');
    const capturedB64 = result.image_b64 || result.image_base64 || '';
    if (route === 'screenshot' && capturedB64) {
      setScreenshotB64(capturedB64);
      setCaptureBounds(result.bounds || { width: 0, height: 0 });
      setActionMsg('Frame captured.');
    } else if (result.error || (result.status !== 'success' && result.state !== 'completed')) {
      setActionError(true);
      setActionMsg(result.error || result.state || 'The server did not confirm this operation.');
    } else {
      setActionMsg('Desktop operation completed.');
    }
    void refresh();
  };

  const armInput = (route: string, body: Record<string, unknown>) => {
    if (timer.current !== undefined) return;
    if (stopped || status?.emergency_stopped || !target) {
      setActionError(true);
      setActionMsg('Check the emergency stop and select a window under Control Center before sending input.');
      return;
    }
    setActionError(false);
    setArming(true);
    setActionMsg('Focus the selected window now. Jarvis checks the target in five seconds.');
    timer.current = window.setTimeout(() => {
      disarm();
      if (!useJarvisStore.getState().emergencyStopped) {
        setActionMsg('Checking the selected target…');
        void sendAction(route, body);
      }
    }, 5000);
  };

  const handleStartTyping = (stream: boolean) => {
    const wpm = useCustomWpm || profile === 'custom' ? Number(customWpm) : undefined;
    if (wpm !== undefined && (!Number.isFinite(wpm) || wpm < 10 || wpm > 600)) {
      setActionError(true);
      setActionMsg('Enter a speed between 10 and 600 WPM.');
      return;
    }
    armInput('type', {
      text: stream ? undefined : textToType,
      stream_prompt: stream ? streamPrompt : undefined,
      profile, wpm, sentence_pause_ms: Number(sentencePauseMs),
      paragraph_pause_ms: Number(paragraphPauseMs),
      expected_hwnd: target?.hwnd, expected_pid: target?.pid,
      expected_title: targetTitle || undefined, expected_process: targetProcess || undefined,
    });
  };

  const handleCaptureScreen = async () => {
    setCapturing(true);
    setScreenshotB64('');
    setActionError(false);
    if (isTauriDesktop) {
      setActionMsg('Requesting capture — approve the Windows dialog if prompted...');
    }
    try {
      await sendAction('screenshot', { monitor_index: monitorIdx });
    } finally {
      setCapturing(false);
    }
  };

  const control = async (action: 'pause' | 'resume' | 'cancel' | 'emergency-reset') => {
    disarm();
    const res = await apiFetch<{ state?: string }>('/api/desktop/' + action, { method: 'POST' });
    if (res.ok && action === 'emergency-reset') useJarvisStore.getState().setEmergencyStopped(false);
    setActionError(!res.ok);
    setActionMsg(res.ok ? res.data.state || 'Emergency stop cleared.' : res.detail);
    void refresh();
  };

  const handleInspectUIA = async () => {
    const res = await apiFetch<{ elements: Array<Record<string, unknown>> }>('/api/desktop/uia');
    setUiaElements(res.ok ? res.data.elements || [] : []);
    if (!res.ok) {
      setActionError(true);
      setActionMsg(res.detail);
    }
  };

  const handleToggleRelay = async (enabled: boolean) => {
    if (!isTauriDesktop) return;
    setRelayBusy(true);
    setActionError(false);
    try {
      const res = await invokeTauri<{ relay_enabled?: boolean }>('desktop_set_relay_enabled', { enabled });
      const active = Boolean(res?.relay_enabled);
      setRelayEnabled(active);
      setActionMsg(
        active
          ? 'Pure-Rust Windows Desktop Relay enabled for this session.'
          : 'Desktop Relay paused and held inputs released.'
      );
      window.dispatchEvent(new CustomEvent('jarvis:companion-reconnect'));
      await refresh();
    } catch (err: any) {
      setActionError(true);
      setActionMsg(err?.message || String(err) || 'Desktop Relay approval was declined.');
    } finally {
      setRelayBusy(false);
    }
  };

  const handleReconnectCompanion = async () => {
    setActionError(false);
    setActionMsg('Reconnecting desktop companion over /api/ws/companion...');
    window.dispatchEvent(new CustomEvent('jarvis:companion-reconnect'));
    window.setTimeout(() => void refresh(), 800);
  };

  const handleConnectLocalWindows = async () => {
    try {
      localStorage.setItem('JARVIS_BACKEND_URL', 'http://127.0.0.1:8000');
    } catch {
      // ignore storage failures
    }
    clearAuthSession();
    window.location.reload();
  };

  const handleMouseAction = (payload: Record<string, unknown>) =>
    armInput('mouse', { ...payload, hwnd: target?.hwnd });
  const handleHotkey = (keys: string[]) =>
    armInput('hotkey', { keys, expected_hwnd: target?.hwnd });

  const isRemoteHost = Boolean(
    (status?.platform && status.platform !== 'win32') ||
    (activeBackendUrl && !activeBackendUrl.includes('127.0.0.1') && !activeBackendUrl.includes('localhost'))
  );
  const relayDiagnostic = status?.foreground_window?.error || '';
  const relayPausedOnPc = Boolean(
    (isTauriDesktop && relayEnabled === false) ||
    (status?.companion_connected && /disabled|paused/i.test(relayDiagnostic))
  );

  const typingPct = Math.min(100, Math.max(0, status?.typing?.progress_pct || 0));

  return (
    <AppShell
      title="Desktop Control Center"
      subtitle="Native Win32 SendInput typing engine, UI Automation, and live screen preview"
      actions={
        <div className="flex items-center gap-1.5">
          {isTauriDesktop && relayEnabled !== null && (
            <ActionButton
              size="xs"
              variant={relayEnabled ? 'secondary' : 'primary'}
              disabled={relayBusy}
              onClick={() => void handleToggleRelay(!relayEnabled)}
            >
              <Shield size={12} /> {relayEnabled ? 'Pause Relay' : 'Enable Relay'}
            </ActionButton>
          )}
          <ActionButton size="xs" variant="ghost" onClick={() => void refresh()} title="Refresh status">
            <RefreshCw size={13} />
          </ActionButton>
          {status?.emergency_stopped && (
            <ActionButton
              size="xs"
              variant="success"
              onClick={() => void control('emergency-reset')}
            >
              <RotateCcw size={12} /> Reset E-Stop
            </ActionButton>
          )}
        </div>
      }
      subbar={
        <TabBar
          tabs={[
            { id: 'control', label: 'Control Center' },
            { id: 'pointer', label: 'Pointer, Select & Hotkeys' },
            { id: 'screen', label: 'Live Screen Viewer' },
            { id: 'logs', label: 'Execution Logs', count: desktopLogs.length },
          ]}
          active={tab}
          onChange={(id) => { disarm(); setTab(id as typeof tab); }}
        />
      }
    >
      <div className="max-w-7xl mx-auto space-y-5">
        {target && (
          <div className="flex flex-wrap items-center gap-3 text-xs text-[var(--j-ice)]">
            <span className="truncate">Target · {target.title} · PID {target.pid}</span>
            <ActionButton size="xs" variant="secondary" disabled={arming}
              onClick={() => void sendAction('window/activate', { hwnd: target.hwnd, title: target.title })}>
              Activate window
            </ActionButton>
          </div>
        )}
        {arming && <ActionButton size="xs" variant="secondary" onClick={() => {
          disarm();
          setActionMsg('Pending input cancelled.');
        }}>Cancel pending input</ActionButton>}
        {approvalId && <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="break-all">Approval · {approvalId}</span>
          <button type="button" className="underline" onClick={() => {
            disarm();
            setApprovalId('');
            setActionMsg('Approval detached. Reject any unused request in the approval menu.');
          }}>Use a new request</button>
        </div>}
        {actionMsg && (
          <div
            role="status"
            className={`px-3.5 py-2.5 rounded-lg border text-xs font-mono ${
              actionError
                ? 'bg-[var(--j-danger)]/10 border-[var(--j-danger)]/35 text-[var(--j-danger)]'
                : 'bg-[var(--j-rail)] border-[var(--j-border-strong)] text-[var(--j-cyan)]'
            }`}
          >
            {actionMsg}
          </div>
        )}
        {loadError && <ErrorBanner message={loadError} onRetry={() => void refresh()} />}

        {status && !status.native_engine_available && (
          <div className="space-y-2.5">
            <UnavailableState
              capability={
                relayPausedOnPc
                  ? 'Pure-Rust Windows Desktop Relay (Paused)'
                  : 'Pure-Rust Windows Desktop Companion'
              }
              reason={
                relayPausedOnPc
                  ? `Connected to ${activeBackendUrl || 'your Jarvis backend'}, and the pure-Rust Win32 engine is installed on this PC, but Desktop Relay is paused by default for safety.${relayDiagnostic ? ` (${relayDiagnostic})` : ''}`
                  : status.companion_connected && relayDiagnostic
                    ? `Windows companion is connected to ${activeBackendUrl || 'cloud'}, but returned: ${relayDiagnostic}`
                    : isRemoteHost
                      ? `Connected to remote backend (${activeBackendUrl || 'cloud'}, OS: ${status.platform || 'linux'}), and no Windows companion with Desktop Relay enabled is connected over /api/ws/companion.`
                      : 'No pure-Rust Windows Desktop Companion is connected to this backend yet. Desktop input, UI control inspection, and FrameGuard screen capture execute directly in the local Jarvis desktop app.'
              }
              remediation={
                isTauriDesktop
                  ? relayEnabled === false
                    ? 'Click "Enable Pure-Rust Desktop Relay" below (or right-click the Jarvis Windows tray icon) and approve the native Windows confirmation prompt.'
                    : 'Click "Reconnect Companion" below to re-register this Windows app with the active backend.'
                  : 'Open the Jarvis Windows desktop app (jarvis.exe), sign in to this server, and enable Desktop Relay from this page or the Windows system tray.'
              }
            />
            <div className="flex flex-wrap items-center gap-2">
              {isTauriDesktop && relayEnabled === false && (
                <ActionButton
                  variant="primary"
                  size="sm"
                  disabled={relayBusy}
                  onClick={() => void handleToggleRelay(true)}
                >
                  <Shield size={13} /> {relayBusy ? 'Waiting for Windows approval...' : 'Enable Pure-Rust Desktop Relay'}
                </ActionButton>
              )}
              {isTauriDesktop && (
                <ActionButton variant="secondary" size="sm" onClick={() => void handleReconnectCompanion()}>
                  <RefreshCw size={13} /> Reconnect Companion
                </ActionButton>
              )}
              <ActionButton variant="ghost" size="sm" onClick={() => void handleConnectLocalWindows()}>
                <Server size={13} /> Switch to Local Backend (127.0.0.1:8000)
              </ActionButton>
              <span className="text-[11px] font-mono text-[var(--j-muted)]">
                Active backend: {activeBackendUrl || 'resolving...'} ({status.platform || 'unknown OS'})
                {status.companion_connected ? ' · companion WS connected' : ''}
              </span>
            </div>
          </div>
        )}

        {tab === 'control' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            {/* Left Column: Live Telemetry, Controls, Screen Preview, Open Windows */}
            <div className="lg:col-span-5 space-y-4">
              <SurfacePanel
                title="Live Engine Telemetry"
                action={
                  <StatusPill tone={status?.native_engine_available ? 'success' : 'danger'} dot>
                    {status?.native_engine_available
                      ? status.transport === 'pc_companion'
                        ? 'Pure-Rust Win32 Companion Active'
                        : 'Win32 Engine Active'
                      : 'Unavailable'}
                  </StatusPill>
                }
              >
                <div className="space-y-3 text-xs">
                  <div className="flex flex-col sm:flex-row sm:justify-between gap-1 sm:gap-2">
                    <span className="text-[var(--j-slate)] shrink-0">Current Application</span>
                    <span className="font-mono text-[var(--j-ice)] truncate">
                      {status?.foreground_window?.process || '—'}
                      {status?.foreground_window?.pid ? ` (PID ${status.foreground_window.pid})` : ''}
                    </span>
                  </div>
                  <div className="flex flex-col sm:flex-row sm:justify-between gap-1 sm:gap-2">
                    <span className="text-[var(--j-slate)] shrink-0">Target Window</span>
                    <span className="font-mono text-[var(--j-ice)] truncate sm:max-w-[200px]">
                      {targetTitle || status?.foreground_window?.title || '—'}
                    </span>
                  </div>
                  <div className="flex flex-wrap justify-between items-center gap-2">
                    <span className="text-[var(--j-slate)]">Permission & Safety</span>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <StatusPill tone={status?.focused_element?.is_password ? 'warning' : 'success'}>
                        <Shield size={11} />
                        {status?.focused_element?.is_password ? 'Password Blocked' : 'Safe Field'}
                      </StatusPill>
                      {status?.global_paused && <StatusPill tone="danger">Paused</StatusPill>}
                    </div>
                  </div>
                  <div className="flex flex-wrap justify-between items-center gap-2">
                    <span className="text-[var(--j-slate)]">Active Operation</span>
                    <StatusPill tone={status?.typing?.state === 'typing' ? 'info' : 'neutral'}>
                      {status?.typing?.state || 'idle'} · {profile}
                    </StatusPill>
                  </div>
                  <div className="flex flex-wrap justify-between items-center gap-2">
                    <span className="text-[var(--j-slate)]">Cursor & Mouse</span>
                    <span className="font-mono text-[11px] text-[var(--j-ice)] tabular-nums">
                      ({status?.cursor?.x ?? 0}, {status?.cursor?.y ?? 0}) · {status?.mouse_status?.action || 'idle'}
                    </span>
                  </div>
                  <div className="space-y-1 pt-1">
                    <div className="flex justify-between font-mono text-[11px] tabular-nums">
                      <span className="text-[var(--j-slate)]">
                        Processed: {status?.typing?.chars_typed ?? 0} / {status?.typing?.chars_queued ?? 0} chars
                      </span>
                      <span className="text-[var(--j-cyan)]">{Math.round(status?.typing?.wpm_actual ?? 0)} WPM</span>
                    </div>
                    <div
                      role="progressbar"
                      aria-valuenow={Math.round(typingPct)}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      className="w-full h-1.5 rounded-full bg-[var(--j-canvas)] overflow-hidden"
                    >
                      <div
                        className="h-full bg-[var(--j-cyan)] transition-all duration-200"
                        style={{ width: `${typingPct}%` }}
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 pt-2">
                    <ActionButton
                      variant="secondary"
                      onClick={() => void control('pause')}
                    >
                      <Pause size={12} /> Pause
                    </ActionButton>
                    <ActionButton
                      variant="success"
                      onClick={() => void control('resume')}
                    >
                      <Play size={12} /> Resume
                    </ActionButton>
                    <ActionButton
                      variant="danger"
                      onClick={() => void control('cancel')}
                    >
                      <Square size={12} /> Cancel
                    </ActionButton>
                  </div>
                </div>
              </SurfacePanel>

              {/* Inline Live Screen Preview */}
              <SurfacePanel
                title="Live Screen Preview"
                subtitle={captureBounds ? `${captureBounds.width} × ${captureBounds.height}` : 'Authorized monitor snapshot'}
                action={
                  <ActionButton size="xs" variant="secondary" onClick={() => void handleCaptureScreen()} disabled={capturing}>
                    <Camera size={12} /> {capturing ? 'Capturing...' : 'Capture'}
                  </ActionButton>
                }
              >
                {screenshotB64 ? (
                  <img
                    src={`data:image/png;base64,${screenshotB64}`}
                    alt="Live desktop preview"
                    className="w-full rounded-lg border border-[var(--j-border)] object-contain max-h-44 bg-black cursor-pointer"
                    onClick={() => setTab('screen')}
                  />
                ) : (
                  <div className="h-28 flex items-center justify-center rounded-lg border border-dashed border-[var(--j-border)] text-xs text-[var(--j-muted)]">
                    Click Capture to preview the active monitor.
                  </div>
                )}
              </SurfacePanel>

              {/* Open Windows Target Selector */}
              <SurfacePanel title={`Open Windows (${windows.length})`} subtitle="Select a target window for focus guard">
                <div className="max-h-56 overflow-y-auto space-y-1.5">
                  {windows.length === 0 ? (
                    <p className="text-xs text-[var(--j-muted)]">No visible windows reported.</p>
                  ) : (
                    windows.map((w) => (
                      <div
                        key={w.hwnd}
                        className="flex items-center justify-between gap-2 px-2.5 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                      >
                        <div className="min-w-0">
                          <div className="truncate font-medium text-[var(--j-ice)]">{w.title}</div>
                          <div className="font-mono text-[10px] text-[var(--j-muted)]">
                            {w.process} · PID {w.pid}
                          </div>
                        </div>
                        <ActionButton
                          size="xs"
                          variant="secondary"
                          onClick={() => {
                            setTargetTitle(w.title);
                            setTargetProcess(w.process);
                            disarm();
                            setApprovalId('');
                            setTarget(w);
                            setActionError(false);
                            setActionMsg('Window selected. Input waits five seconds for you to focus the intended field.');
                          }}
                        >
                          Target
                        </ActionButton>
                      </div>
                    ))
                  )}
                </div>
              </SurfacePanel>
            </div>

            {/* Right Column: Typing Profile, Custom WPM, Punctuation Pauses & Launcher */}
            <SurfacePanel
              className="lg:col-span-7"
              title="Character-by-Character SendInput Controller"
              subtitle="Unicode UTF-16 keystroke synthesis — never uses clipboard paste"
              action={<Keyboard size={15} className="text-[var(--j-cyan)]" />}
            >
              <div className="space-y-4">
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div className="space-y-1">
                    <label htmlFor="typing-profile" className="text-[11px] text-[var(--j-slate)]">
                      Typing profile
                    </label>
                    <select
                      id="typing-profile"
                      value={profile}
                      onChange={(e) => {
                        const name = e.target.value;
                        setProfile(name);
                        const preset = status?.profiles?.[name];
                        if (preset) {
                          setSentencePauseMs(String(preset.sentence_pause_ms));
                          setParagraphPauseMs(String(preset.paragraph_pause_ms));
                        }
                      }}
                      className="w-full px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs text-[var(--j-ice)]"
                    >
                      <option value="slow">Slow (35 WPM)</option>
                      <option value="natural">Natural (65 WPM)</option>
                      <option value="fast">Fast (115 WPM)</option>
                      <option value="turbo">Turbo (240 WPM)</option>
                      <option value="custom">Custom WPM</option>
                    </select>
                  </div>

                  <div className="space-y-1">
                    <div className="flex items-center justify-between text-[11px] text-[var(--j-slate)]">
                      <label htmlFor="custom-wpm">Custom WPM</label>
                      <label className="flex items-center gap-1 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={useCustomWpm}
                          onChange={(e) => setUseCustomWpm(e.target.checked)}
                        />
                        <span>Override</span>
                      </label>
                    </div>
                    <input
                      id="custom-wpm"
                      type="number"
                      min={10}
                      max={600}
                      disabled={!useCustomWpm && profile !== 'custom'}
                      value={customWpm}
                      onChange={(e) => setCustomWpm(e.target.value)}
                      className="w-full px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono text-[var(--j-ice)] disabled:opacity-45"
                    />
                  </div>

                  <div className="space-y-1">
                    <label htmlFor="approval-id" className="text-[11px] text-[var(--j-slate)]">
                      Approval ID (if required)
                    </label>
                    <input
                      id="approval-id"
                      value={approvalId}
                      onChange={(e) => setApprovalId(e.target.value)}
                      placeholder="apr_..."
                      className="w-full px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono text-[var(--j-ice)]"
                    />
                  </div>
                </div>

                {/* Punctuation-Pause Configuration */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 p-3 rounded-lg bg-[var(--j-rail)] border border-[var(--j-border)]">
                  <div className="space-y-1">
                    <div className="flex justify-between text-[11px]">
                      <label htmlFor="sentence-pause" className="text-[var(--j-slate)]">
                        Sentence punctuation pause (. ! ?)
                      </label>
                      <span className="font-mono text-[var(--j-cyan)] tabular-nums">{sentencePauseMs} ms</span>
                    </div>
                    <input
                      id="sentence-pause"
                      type="range"
                      min={0}
                      max={1500}
                      step={20}
                      value={sentencePauseMs}
                      onChange={(e) => setSentencePauseMs(e.target.value)}
                      className="w-full"
                    />
                  </div>
                  <div className="space-y-1">
                    <div className="flex justify-between text-[11px]">
                      <label htmlFor="paragraph-pause" className="text-[var(--j-slate)]">
                        Paragraph newline pause
                      </label>
                      <span className="font-mono text-[var(--j-cyan)] tabular-nums">{paragraphPauseMs} ms</span>
                    </div>
                    <input
                      id="paragraph-pause"
                      type="range"
                      min={0}
                      max={3000}
                      step={50}
                      value={paragraphPauseMs}
                      onChange={(e) => setParagraphPauseMs(e.target.value)}
                      className="w-full"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <input
                    value={targetTitle}
                    onChange={(e) => setTargetTitle(e.target.value)}
                    placeholder="Expected window title (focus guard)"
                    aria-label="Expected window title"
                    className="px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs text-[var(--j-ice)]"
                  />
                  <input
                    value={targetProcess}
                    onChange={(e) => setTargetProcess(e.target.value)}
                    placeholder="Expected process (e.g. notepad.exe)"
                    aria-label="Expected target process"
                    className="px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono text-[var(--j-ice)]"
                  />
                </div>

                <div className="space-y-2">
                  <label htmlFor="direct-unicode-text" className="text-xs text-[var(--j-slate)]">
                    Direct Unicode text
                  </label>
                  <textarea
                    id="direct-unicode-text"
                    rows={4}
                    value={textToType}
                    onChange={(e) => setTextToType(e.target.value)}
                    placeholder="Enter text to synthesize keystroke-by-keystroke into the target window..."
                    className="w-full px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono text-[var(--j-ice)] focus:border-[var(--j-cyan)] focus:outline-none"
                  />
                  <ActionButton
                    variant="success"
                    size="md"
                    onClick={() => void handleStartTyping(false)}
                    disabled={arming || !textToType}
                  >
                    <Keyboard size={13} /> Type text natively
                  </ActionButton>
                </div>

                <div className="pt-3 border-t border-[var(--j-border)] space-y-2">
                  <label htmlFor="stream-type-prompt" className="text-xs text-[var(--j-slate)]">
                    Streaming LLM-to-typing prompt
                  </label>
                  <div className="flex gap-2">
                    <input
                      id="stream-type-prompt"
                      value={streamPrompt}
                      onChange={(e) => setStreamPrompt(e.target.value)}
                      placeholder="Draft a concise engineering update directly into the active editor..."
                      className="flex-1 px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs text-[var(--j-ice)]"
                    />
                    <ActionButton
                      variant="primary"
                      size="md"
                      onClick={() => void handleStartTyping(true)}
                      disabled={arming || !streamPrompt.trim()}
                    >
                      Stream & type
                    </ActionButton>
                  </div>
                </div>


              </div>
            </SurfacePanel>
          </div>
        )}

        {tab === 'pointer' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <SurfacePanel
              className="lg:col-span-6"
              title="Pure-Rust Win32 Cursor, Click & Drag-Select"
              subtitle="Smooth ease-in-out Win32 SendInput pointer choreography across monitors"
              action={<MousePointer2 size={15} className="text-[var(--j-cyan)]" />}
            >
              <div className="space-y-4">
                <div className="flex items-center justify-between px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs">
                  <span className="text-[var(--j-slate)]">Live Cursor Position</span>
                  <span className="font-mono text-[var(--j-cyan)] tabular-nums">
                    X: {status?.cursor?.x ?? 0} · Y: {status?.cursor?.y ?? 0}
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div>
                    <label htmlFor="ptr-x" className="text-[11px] text-[var(--j-slate)]">Target / Start X</label>
                    <input
                      id="ptr-x"
                      type="number"
                      value={ptrX}
                      onChange={(e) => setPtrX(e.target.value)}
                      className="w-full mt-1 px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono text-[var(--j-ice)]"
                    />
                  </div>
                  <div>
                    <label htmlFor="ptr-y" className="text-[11px] text-[var(--j-slate)]">Target / Start Y</label>
                    <input
                      id="ptr-y"
                      type="number"
                      value={ptrY}
                      onChange={(e) => setPtrY(e.target.value)}
                      className="w-full mt-1 px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono text-[var(--j-ice)]"
                    />
                  </div>
                  <div>
                    <label htmlFor="ptr-btn" className="text-[11px] text-[var(--j-slate)]">Button</label>
                    <select
                      id="ptr-btn"
                      value={ptrButton}
                      onChange={(e) => setPtrButton(e.target.value as 'left' | 'right' | 'middle')}
                      className="w-full mt-1 px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs text-[var(--j-ice)]"
                    >
                      <option value="left">Left</option>
                      <option value="right">Right</option>
                      <option value="middle">Middle</option>
                    </select>
                  </div>
                </div>

                <div className="flex flex-wrap gap-2">
                  <ActionButton
                    variant="secondary"
                    size="sm"
                    onClick={() => void handleMouseAction({ action: 'smooth_move', x: Number(ptrX), y: Number(ptrY), duration: 0.25 })}
                  >
                    <Crosshair size={12} /> Smooth Move
                  </ActionButton>
                  <ActionButton
                    variant="primary"
                    size="sm"
                    onClick={() => void handleMouseAction({ action: 'click', x: Number(ptrX), y: Number(ptrY), button: ptrButton, clicks: 1 })}
                  >
                    Click
                  </ActionButton>
                  <ActionButton
                    variant="secondary"
                    size="sm"
                    onClick={() => void handleMouseAction({ action: 'click', x: Number(ptrX), y: Number(ptrY), button: ptrButton, clicks: 2 })}
                  >
                    Double-Click
                  </ActionButton>
                  <ActionButton
                    variant="ghost"
                    size="sm"
                    onClick={() => void handleMouseAction({ action: 'scroll', clicks: 5 })}
                  >
                    Scroll Up
                  </ActionButton>
                  <ActionButton
                    variant="ghost"
                    size="sm"
                    onClick={() => void handleMouseAction({ action: 'scroll', clicks: -5 })}
                  >
                    Scroll Down
                  </ActionButton>
                </div>

                <div className="pt-3 border-t border-[var(--j-border)] space-y-2.5">
                  <div className="text-xs text-[var(--j-slate)]">Drag & Select Region</div>
                  <div className="grid grid-cols-2 gap-2.5">
                    <div>
                      <label htmlFor="drag-end-x" className="text-[11px] text-[var(--j-slate)]">End X</label>
                      <input
                        id="drag-end-x"
                        type="number"
                        value={dragEndX}
                        onChange={(e) => setDragEndX(e.target.value)}
                        className="w-full mt-1 px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono text-[var(--j-ice)]"
                      />
                    </div>
                    <div>
                      <label htmlFor="drag-end-y" className="text-[11px] text-[var(--j-slate)]">End Y</label>
                      <input
                        id="drag-end-y"
                        type="number"
                        value={dragEndY}
                        onChange={(e) => setDragEndY(e.target.value)}
                        className="w-full mt-1 px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono text-[var(--j-ice)]"
                      />
                    </div>
                  </div>
                  <ActionButton
                    variant="success"
                    size="sm"
                    onClick={() =>
                      void handleMouseAction({
                        action: 'drag_select',
                        start_x: Number(ptrX),
                        start_y: Number(ptrY),
                        end_x: Number(dragEndX),
                        end_y: Number(dragEndY),
                        button: ptrButton,
                        duration: 0.3,
                      })
                    }
                  >
                    Drag-Select ({ptrX},{ptrY}) → ({dragEndX},{dragEndY})
                  </ActionButton>
                </div>
              </div>
            </SurfacePanel>

            <SurfacePanel
              className="lg:col-span-6"
              title="UIA Semantic Click & Hotkey Chords"
              subtitle="Click controls by accessibility name or trigger Win32 key combinations"
              action={<Command size={15} className="text-[var(--j-cyan)]" />}
            >
              <div className="space-y-4">
                <div className="space-y-2">
                  <label htmlFor="uia-target" className="text-xs text-[var(--j-slate)]">
                    Click UI Automation element by Name or AutomationId
                  </label>
                  <div className="flex gap-2">
                    <input
                      id="uia-target"
                      value={uiaTargetName}
                      onChange={(e) => setUiaTargetName(e.target.value)}
                      placeholder="e.g. Save, File, Send, Search..."
                      className="flex-1 px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs text-[var(--j-ice)]"
                    />
                    <ActionButton
                      variant="primary"
                      size="sm"
                      disabled={!uiaTargetName.trim()}
                      onClick={() =>
                        void handleMouseAction({
                          action: 'uia_click',
                          element_name: uiaTargetName.trim(),
                          button: ptrButton,
                          clicks: 1,
                        })
                      }
                    >
                      Click Element
                    </ActionButton>
                  </div>
                </div>

                <div className="pt-3 border-t border-[var(--j-border)] space-y-2.5">
                  <div className="text-xs text-[var(--j-slate)]">Quick Win32 Hotkey Chords</div>
                  <div className="flex flex-wrap gap-1.5">
                    {[
                      { label: 'Select All (Ctrl+A)', keys: ['ctrl', 'a'] },
                      { label: 'Copy (Ctrl+C)', keys: ['ctrl', 'c'] },
                      { label: 'Paste (Ctrl+V)', keys: ['ctrl', 'v'] },
                      { label: 'Undo (Ctrl+Z)', keys: ['ctrl', 'z'] },
                      { label: 'Save (Ctrl+S)', keys: ['ctrl', 's'] },
                      { label: 'Switch App (Alt+Tab)', keys: ['alt', 'tab'] },
                    ].map((hk) => (
                      <ActionButton
                        key={hk.label}
                        variant="secondary"
                        size="xs"
                        onClick={() => void handleHotkey(hk.keys)}
                      >
                        {hk.label}
                      </ActionButton>
                    ))}
                  </div>
                  <div className="flex gap-2 pt-1">
                    <input
                      value={hotkeyInput}
                      onChange={(e) => setHotkeyInput(e.target.value)}
                      placeholder="Comma-separated keys: ctrl, shift, p"
                      aria-label="Custom hotkey chord"
                      className="flex-1 px-3 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono text-[var(--j-ice)]"
                    />
                    <ActionButton
                      variant="primary"
                      size="sm"
                      disabled={!hotkeyInput.trim()}
                      onClick={() =>
                        void handleHotkey(
                          hotkeyInput
                            .split(',')
                            .map((k) => k.trim())
                            .filter(Boolean)
                        )
                      }
                    >
                      Send Hotkey
                    </ActionButton>
                  </div>
                </div>

                <div className="p-3 rounded-lg bg-[var(--j-rail)] border border-[var(--j-border)] text-[11px] text-[var(--j-slate)] space-y-1">
                  <div className="font-medium text-[var(--j-ice)]">Agent Autonomous Laptop Control Tools</div>
                  <p>
                    Registered in PolicyEngine for autonomous agents when you ask Jarvis to type, move the cursor,
                    select text, click UI buttons, or monitor your screen:
                  </p>
                  <div className="font-mono text-[10px] text-[var(--j-cyan)] leading-relaxed">
                    desktop_keyboard_type · desktop_mouse_move · desktop_mouse_click · desktop_mouse_drag ·
                    desktop_get_cursor · desktop_scroll · desktop_keyboard_hotkey · desktop_uia_inspect ·
                    desktop_uia_click · desktop_read_clipboard · desktop_window_manager · desktop_screen_capture
                  </div>
                </div>


              </div>
            </SurfacePanel>
          </div>
        )}

        {tab === 'screen' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <SurfacePanel
              className="lg:col-span-8"
              title="Live Screen Viewer"
              subtitle="Authorized native GDI BitBlt monitor capture"
              action={
                <div className="flex items-center gap-2">
                  <select
                    value={monitorIdx}
                    onChange={(e) => setMonitorIdx(Number(e.target.value))}
                    aria-label="Select monitor"
                    className="px-2.5 py-1 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
                  >
                    {(status?.monitors?.length
                      ? status.monitors
                      : [{ index: 0, device: 'DISPLAY1', width: 1920, height: 1080, primary: true }]
                    ).map((m) => (
                      <option key={m.index} value={m.index}>
                        Monitor {m.index} ({m.width}×{m.height})
                      </option>
                    ))}
                  </select>
                  <ActionButton variant="primary" size="xs" onClick={() => void handleCaptureScreen()} disabled={capturing}>
                    <Camera size={12} /> {capturing ? 'Capturing...' : 'Capture Frame'}
                  </ActionButton>
                </div>
              }
            >
              {screenshotB64 ? (
                <img
                  src={`data:image/png;base64,${screenshotB64}`}
                  alt="Desktop capture preview"
                  className="w-full rounded-lg border border-[var(--j-border)] object-contain max-h-[540px] bg-black"
                />
              ) : (
                <EmptyState
                  title="No frame captured yet"
                  description="Select a monitor and click Capture Frame to capture a native screenshot."
                  icon={<Camera size={22} />}
                />
              )}
            </SurfacePanel>

            <SurfacePanel
              className="lg:col-span-4"
              title="UI Automation Tree"
              subtitle="Inspect structured accessibility nodes before vision calls"
              action={
                <ActionButton size="xs" variant="secondary" onClick={() => void handleInspectUIA()}>
                  <Eye size={12} /> Inspect
                </ActionButton>
              }
            >
              <div className="max-h-[500px] overflow-y-auto space-y-1.5">
                {uiaElements.length === 0 ? (
                  <p className="text-xs text-[var(--j-muted)]">Click Inspect to walk the active window UIA tree.</p>
                ) : (
                  uiaElements.map((el, idx) => (
                    <div
                      key={idx}
                      className="px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-[11px]"
                    >
                      <div className="font-mono text-[var(--j-cyan)] truncate">
                        {'· '.repeat(Number(el.depth || 0))}
                        {String(el.name || el.class_name || el.control_type)}
                      </div>
                      <div className="font-mono text-[10px] text-[var(--j-muted)]">
                        type={String(el.control_type)} {el.is_password ? '· PASSWORD GUARD' : ''}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </SurfacePanel>
          </div>
        )}

        {tab === 'logs' && (
          <SurfacePanel
            title="Desktop Execution Logs"
            subtitle="Recent redacted desktop, window, and screen tool invocations"
            action={<ScrollText size={14} className="text-[var(--j-cyan)]" />}
          >
            {desktopLogs.length === 0 ? (
              <EmptyState
                title="No desktop executions logged"
                description="Policy-evaluated typing, window activation, and screen capture calls will appear here."
              />
            ) : (
              <div className="space-y-2 max-h-[480px] overflow-y-auto">
                {desktopLogs.map((log) => (
                  <SurfaceCard key={log.id} className="p-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="min-w-0">
                      <div className="font-mono text-[var(--j-cyan)]">{log.tool_name}</div>
                      <div className="font-mono text-[10.5px] text-[var(--j-muted)] truncate max-w-2xl mt-0.5">
                        {JSON.stringify(log.redacted_args || {})}
                      </div>
                    </div>
                    <StatusPill tone={log.status === 'success' ? 'success' : 'danger'}>{log.status}</StatusPill>
                  </SurfaceCard>
                ))}
              </div>
            )}
          </SurfacePanel>
        )}
      </div>
    </AppShell>
  );
}

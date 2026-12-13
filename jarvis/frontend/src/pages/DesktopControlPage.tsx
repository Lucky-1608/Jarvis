import { useCallback, useEffect, useState } from 'react';
import {
  Camera,
  Eye,
  Keyboard,
  OctagonAlert,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  ScrollText,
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
import { apiFetch } from '../lib/api';

interface DesktopStatus {
  native_engine_available: boolean;
  emergency_stopped: boolean;
  global_paused: boolean;
  foreground_window: {
    hwnd?: number;
    pid?: number;
    process?: string;
    title?: string;
    elevated?: boolean;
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
  const [tab, setTab] = useState<'control' | 'screen' | 'logs'>(() =>
    window.location.hash.includes('tab=screen') ? 'screen' : 'control'
  );
  const [status, setStatus] = useState<DesktopStatus | null>(null);
  const [windows, setWindows] = useState<WinInfo[]>([]);
  const [uiaElements, setUiaElements] = useState<Array<Record<string, unknown>>>([]);
  const [desktopLogs, setDesktopLogs] = useState<any[]>([]);
  const [screenshotB64, setScreenshotB64] = useState<string>('');
  const [captureBounds, setCaptureBounds] = useState<{ width: number; height: number } | null>(null);
  const [monitorIdx, setMonitorIdx] = useState(0);
  const [capturing, setCapturing] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Typing & punctuation-pause configuration
  const [textToType, setTextToType] = useState('');
  const [streamPrompt, setStreamPrompt] = useState('');
  const [profile, setProfile] = useState('natural');
  const [customWpm, setCustomWpm] = useState('65');
  const [useCustomWpm, setUseCustomWpm] = useState(false);
  const [sentencePauseMs, setSentencePauseMs] = useState('180');
  const [paragraphPauseMs, setParagraphPauseMs] = useState('420');
  const [targetTitle, setTargetTitle] = useState('');
  const [targetProcess, setTargetProcess] = useState('');
  const [approvalId, setApprovalId] = useState('');
  const [actionMsg, setActionMsg] = useState('');
  const [actionError, setActionError] = useState(false);

  const refresh = useCallback(async () => {
    const [st, wins, execs] = await Promise.all([
      apiFetch<DesktopStatus>('/api/desktop/status'),
      apiFetch<{ windows: WinInfo[] }>('/api/desktop/windows'),
      apiFetch<{ executions: any[] }>('/api/tools/executions?limit=40'),
    ]);
    if (st.ok) {
      setStatus(st.data);
      setLoadError(null);
    } else {
      setLoadError(st.detail);
    }
    if (wins.ok) setWindows(wins.data.windows || []);
    if (execs.ok) {
      const filtered = (execs.data.executions || []).filter((e: any) =>
        String(e.tool_name || '').toLowerCase().includes('desktop') ||
        String(e.tool_name || '').toLowerCase().includes('screen') ||
        String(e.tool_name || '').toLowerCase().includes('window')
      );
      setDesktopLogs(filtered);
    }
  }, []);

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

  const handleStartTyping = async (useStream: boolean) => {
    setActionMsg('');
    setActionError(false);
    const parsedWpm = useCustomWpm ? Number(customWpm) : undefined;
    const parsedSentence = sentencePauseMs.trim() !== '' ? Number(sentencePauseMs) : undefined;
    const parsedParagraph = paragraphPauseMs.trim() !== '' ? Number(paragraphPauseMs) : undefined;

    const res = await apiFetch<{ status?: string; approval_id?: string; state?: string; error?: string }>(
      '/api/desktop/type',
      {
        method: 'POST',
        body: JSON.stringify({
          text: useStream ? undefined : textToType,
          stream_prompt: useStream ? streamPrompt : undefined,
          profile,
          wpm: parsedWpm && !Number.isNaN(parsedWpm) ? parsedWpm : undefined,
          sentence_pause_ms: parsedSentence !== undefined && !Number.isNaN(parsedSentence) ? parsedSentence : undefined,
          paragraph_pause_ms: parsedParagraph !== undefined && !Number.isNaN(parsedParagraph) ? parsedParagraph : undefined,
          expected_title: targetTitle || undefined,
          expected_process: targetProcess || undefined,
          approval_id: approvalId || undefined,
        }),
      }
    );
    if (res.ok) {
      if (res.data.status === 'awaiting_approval' && res.data.approval_id) {
        setApprovalId(res.data.approval_id);
        setActionMsg(`Approval required (${res.data.approval_id}). Approve via the Approval Center popover or Trust Center, then retry.`);
      } else {
        setActionMsg(`Operation finished: ${res.data.state || 'completed'}${res.data.error ? ` (${res.data.error})` : ''}`);
      }
    } else {
      setActionError(true);
      setActionMsg(res.detail);
    }
    void refresh();
  };

  const handleCaptureScreen = async () => {
    setCapturing(true);
    const res = await apiFetch<{ image_b64: string; bounds: { width: number; height: number } }>(
      '/api/desktop/screenshot',
      {
        method: 'POST',
        body: JSON.stringify({ monitor_index: monitorIdx }),
      }
    );
    setCapturing(false);
    if (res.ok) {
      setScreenshotB64(res.data.image_b64);
      setCaptureBounds(res.data.bounds);
    } else {
      setActionError(true);
      setActionMsg(`Capture failed: ${res.detail}`);
    }
  };

  const handleInspectUIA = async () => {
    const res = await apiFetch<{ elements: Array<Record<string, unknown>> }>('/api/desktop/uia');
    if (res.ok) setUiaElements(res.data.elements || []);
  };

  const typingPct = Math.min(100, Math.max(0, status?.typing?.progress_pct || 0));

  return (
    <AppShell
      title="Desktop Control Center"
      subtitle="Native Win32 SendInput typing engine, UI Automation, and live screen preview"
      actions={
        <div className="flex items-center gap-1.5">
          <ActionButton size="xs" variant="ghost" onClick={() => void refresh()} title="Refresh status">
            <RefreshCw size={13} />
          </ActionButton>
          {status?.emergency_stopped && (
            <ActionButton
              size="xs"
              variant="success"
              onClick={() => void apiFetch('/api/desktop/emergency-reset', { method: 'POST' }).then(refresh)}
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
            { id: 'screen', label: 'Live Screen Viewer' },
            { id: 'logs', label: 'Execution Logs', count: desktopLogs.length },
          ]}
          active={tab}
          onChange={(id) => setTab(id as typeof tab)}
        />
      }
    >
      <div className="max-w-7xl mx-auto space-y-5">
        {loadError && <ErrorBanner message={loadError} onRetry={() => void refresh()} />}

        {status && !status.native_engine_available && (
          <UnavailableState
            capability="Native Win32 Desktop Engine"
            reason="jarvis_desktop.dll is not loaded on this host. Keyboard injection, UIA inspection, and GDI capture require Windows with the compiled native DLL."
            remediation="Build jarvis/automation/desktop/native/jarvis_desktop.cpp with MSVC on Windows."
          />
        )}

        {tab === 'control' && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            {/* Left Column: Live Telemetry, Controls, Screen Preview, Open Windows */}
            <div className="lg:col-span-5 space-y-4">
              <SurfacePanel
                title="Live Engine Telemetry"
                action={
                  <StatusPill tone={status?.native_engine_available ? 'success' : 'danger'} dot>
                    {status?.native_engine_available ? 'Win32 DLL Active' : 'Unavailable'}
                  </StatusPill>
                }
              >
                <div className="space-y-2.5 text-xs">
                  <div className="flex justify-between gap-2">
                    <span className="text-[var(--j-slate)]">Current Application</span>
                    <span className="font-mono text-[var(--j-ice)] truncate">
                      {status?.foreground_window?.process || '—'}
                      {status?.foreground_window?.pid ? ` (PID ${status.foreground_window.pid})` : ''}
                    </span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span className="text-[var(--j-slate)]">Target Window</span>
                    <span className="font-mono text-[var(--j-ice)] truncate max-w-[200px]">
                      {targetTitle || status?.foreground_window?.title || '—'}
                    </span>
                  </div>
                  <div className="flex justify-between items-center gap-2">
                    <span className="text-[var(--j-slate)]">Permission & Safety</span>
                    <div className="flex items-center gap-1.5">
                      <StatusPill tone={status?.focused_element?.is_password ? 'warning' : 'success'}>
                        <Shield size={11} />
                        {status?.focused_element?.is_password ? 'Password Blocked' : 'Safe Field'}
                      </StatusPill>
                      {status?.global_paused && <StatusPill tone="danger">Paused</StatusPill>}
                    </div>
                  </div>
                  <div className="flex justify-between items-center gap-2">
                    <span className="text-[var(--j-slate)]">Active Operation</span>
                    <StatusPill tone={status?.typing?.state === 'typing' ? 'info' : 'neutral'}>
                      {status?.typing?.state || 'idle'} · {profile}
                    </StatusPill>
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

                  <div className="grid grid-cols-3 gap-2 pt-2">
                    <ActionButton
                      variant="secondary"
                      onClick={() => void apiFetch('/api/desktop/pause', { method: 'POST' }).then(refresh)}
                    >
                      <Pause size={12} /> Pause
                    </ActionButton>
                    <ActionButton
                      variant="success"
                      onClick={() => void apiFetch('/api/desktop/resume', { method: 'POST' }).then(refresh)}
                    >
                      <Play size={12} /> Resume
                    </ActionButton>
                    <ActionButton
                      variant="danger"
                      onClick={() => void apiFetch('/api/desktop/cancel', { method: 'POST' }).then(refresh)}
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
                    windows.slice(0, 25).map((w) => (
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
                            void apiFetch('/api/desktop/window/activate', {
                              method: 'POST',
                              body: JSON.stringify({ hwnd: w.hwnd }),
                            }).then(refresh);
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
                      onChange={(e) => setProfile(e.target.value)}
                      className="w-full px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs text-[var(--j-ice)]"
                    >
                      <option value="slow">Slow (35 WPM)</option>
                      <option value="natural">Natural (65 WPM)</option>
                      <option value="fast">Fast (115 WPM)</option>
                      <option value="turbo">Turbo (240 WPM)</option>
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
                      disabled={!useCustomWpm}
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
                    disabled={!textToType.trim()}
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
                      disabled={!streamPrompt.trim()}
                    >
                      Stream & type
                    </ActionButton>
                  </div>
                </div>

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

import { useCallback, useEffect, useState } from 'react';
import { Camera, Eye, Keyboard, OctagonAlert, Pause, Play, RefreshCw, Shield, Square } from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { StatusPill, SurfaceCard, TabBar } from '../components/ui/WorkspacePrimitives';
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
  const [tab, setTab] = useState<'control' | 'screen'>(() =>
    window.location.hash.includes('tab=screen') ? 'screen' : 'control'
  );
  const [status, setStatus] = useState<DesktopStatus | null>(null);
  const [windows, setWindows] = useState<WinInfo[]>([]);
  const [uiaElements, setUiaElements] = useState<Array<Record<string, unknown>>>([]);
  const [screenshotB64, setScreenshotB64] = useState<string>('');
  const [monitorIdx, setMonitorIdx] = useState(0);

  const [textToType, setTextToType] = useState('');
  const [streamPrompt, setStreamPrompt] = useState('');
  const [profile, setProfile] = useState('natural');
  const [customWpm, setCustomWpm] = useState('');
  const [targetTitle, setTargetTitle] = useState('');
  const [targetProcess, setTargetProcess] = useState('');
  const [approvalId, setApprovalId] = useState('');
  const [actionMsg, setActionMsg] = useState('');

  const refresh = useCallback(async () => {
    const [st, wins] = await Promise.all([
      apiFetch<DesktopStatus>('/api/desktop/status'),
      apiFetch<{ windows: WinInfo[] }>('/api/desktop/windows'),
    ]);
    if (st.ok) setStatus(st.data);
    if (wins.ok) setWindows(wins.data.windows || []);
  }, []);

  useEffect(() => {
    void refresh();
    const timer = setInterval(() => void refresh(), 3000);
    return () => clearInterval(timer);
  }, [refresh]);

  const handleStartTyping = async (useStream: boolean) => {
    setActionMsg('');
    const res = await apiFetch<{ status?: string; approval_id?: string; state?: string; error?: string }>(
      '/api/desktop/type',
      {
        method: 'POST',
        body: JSON.stringify({
          text: useStream ? undefined : textToType,
          stream_prompt: useStream ? streamPrompt : undefined,
          profile,
          wpm: customWpm ? Number(customWpm) : undefined,
          expected_title: targetTitle || undefined,
          expected_process: targetProcess || undefined,
          approval_id: approvalId || undefined,
        }),
      }
    );
    if (res.ok) {
      if (res.data.status === 'awaiting_approval' && res.data.approval_id) {
        setApprovalId(res.data.approval_id);
        setActionMsg(`Approval required (${res.data.approval_id}). Approve in Trust Center then execute.`);
      } else {
        setActionMsg(`Typing finished: ${res.data.state || 'ok'}${res.data.error ? ` (${res.data.error})` : ''}`);
      }
    } else {
      setActionMsg(`Error: ${res.detail}`);
    }
    void refresh();
  };

  const handleCaptureScreen = async () => {
    const res = await apiFetch<{ image_b64: string; bounds: { width: number; height: number } }>(
      '/api/desktop/screenshot',
      {
        method: 'POST',
        body: JSON.stringify({ monitor_index: monitorIdx }),
      }
    );
    if (res.ok) setScreenshotB64(res.data.image_b64);
  };

  const handleInspectUIA = async () => {
    const res = await apiFetch<{ elements: Array<Record<string, unknown>> }>('/api/desktop/uia');
    if (res.ok) setUiaElements(res.data.elements || []);
  };

  return (
    <AppShell
      title="Desktop Control Center"
      subtitle="Native Win32 SendInput character-by-character typing, UI Automation & Screen Viewer"
      actions={
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void refresh()}
            className="px-2.5 py-1.5 rounded-lg bg-[#151821] border border-[#252936] text-xs flex items-center gap-1"
          >
            <RefreshCw size={13} /> Refresh
          </button>
          <button
            type="button"
            onClick={() => void apiFetch('/api/desktop/emergency-stop', { method: 'POST' }).then(refresh)}
            className="px-3 py-1.5 rounded-lg bg-[#e47b83]/15 border border-[#e47b83] text-[#e47b83] text-xs font-medium flex items-center gap-1"
          >
            <OctagonAlert size={13} /> Emergency Stop
          </button>
        </div>
      }
    >
      <div className="max-w-6xl mx-auto space-y-5">
        <TabBar
          tabs={[
            { id: 'control', label: 'Typing & Window Control' },
            { id: 'screen', label: 'Live Screen & UIA Viewer' },
          ]}
          active={tab}
          onChange={(id) => setTab(id as 'control' | 'screen')}
        />

        {tab === 'control' ? (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            {/* Left: Target & Live Telemetry */}
            <div className="lg:col-span-5 space-y-4">
              <SurfaceCard className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium">Native Engine Status</span>
                  <StatusPill tone={status?.native_engine_available ? 'success' : 'danger'}>
                    {status?.native_engine_available ? 'Win32 DLL Loaded' : 'Unavailable'}
                  </StatusPill>
                </div>
                <div className="space-y-1.5 text-xs">
                  <div className="flex justify-between">
                    <span className="text-[#9ea5b3]">Foreground Process</span>
                    <span className="font-mono">{status?.foreground_window?.process || '—'}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#9ea5b3]">Foreground Title</span>
                    <span className="font-mono truncate max-w-[190px]">{status?.foreground_window?.title || '—'}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#9ea5b3]">Password Guard</span>
                    <StatusPill tone={status?.focused_element?.is_password ? 'warning' : 'success'}>
                      <Shield size={11} />
                      {status?.focused_element?.is_password ? 'Password Blocked' : 'Safe Field'}
                    </StatusPill>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#9ea5b3]">Typing State</span>
                    <span className="font-mono text-[#5ed0f5]">{status?.typing?.state || 'idle'}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#9ea5b3]">Characters</span>
                    <span className="font-mono">
                      {status?.typing?.chars_typed ?? 0} / {status?.typing?.chars_queued ?? 0} ({status?.typing?.wpm_actual ?? 0} WPM)
                    </span>
                  </div>
                </div>
                <div className="flex gap-2 pt-2">
                  <button
                    type="button"
                    onClick={() => void apiFetch('/api/desktop/pause', { method: 'POST' }).then(refresh)}
                    className="flex-1 py-1.5 rounded bg-[#1c202b] border border-[#252936] text-xs flex items-center justify-center gap-1"
                  >
                    <Pause size={12} /> Pause
                  </button>
                  <button
                    type="button"
                    onClick={() => void apiFetch('/api/desktop/resume', { method: 'POST' }).then(refresh)}
                    className="flex-1 py-1.5 rounded bg-[#1c202b] border border-[#252936] text-xs flex items-center justify-center gap-1"
                  >
                    <Play size={12} /> Resume
                  </button>
                  <button
                    type="button"
                    onClick={() => void apiFetch('/api/desktop/cancel', { method: 'POST' }).then(refresh)}
                    className="flex-1 py-1.5 rounded bg-[#1c202b] border border-[#252936] text-xs flex items-center justify-center gap-1 text-[#e47b83]"
                  >
                    <Square size={12} /> Cancel
                  </button>
                </div>
              </SurfaceCard>

              <SurfaceCard className="space-y-2.5">
                <div className="text-xs font-medium">Open Windows ({windows.length})</div>
                <div className="max-h-64 overflow-y-auto space-y-1.5">
                  {windows.slice(0, 20).map((w) => (
                    <div
                      key={w.hwnd}
                      className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded bg-[#101218] border border-[#252936] text-xs"
                    >
                      <div className="min-w-0">
                        <div className="truncate font-medium">{w.title}</div>
                        <div className="font-mono text-[10px] text-[#666d7d]">{w.process} · PID {w.pid}</div>
                      </div>
                      <button
                        type="button"
                        onClick={() => {
                          setTargetTitle(w.title);
                          setTargetProcess(w.process);
                          void apiFetch('/api/desktop/window/activate', {
                            method: 'POST',
                            body: JSON.stringify({ hwnd: w.hwnd }),
                          }).then(refresh);
                        }}
                        className="px-2 py-1 rounded bg-[#1c202b] border border-[#343949] text-[10px] font-mono shrink-0 hover:border-[#5ed0f5]"
                      >
                        Target
                      </button>
                    </div>
                  ))}
                </div>
              </SurfaceCard>
            </div>

            {/* Right: Real-Time Character-by-Character Typing */}
            <SurfaceCard className="lg:col-span-7 space-y-4">
              <div className="flex items-center gap-2 text-sm font-medium">
                <Keyboard size={15} className="text-[#68c998]" />
                Character-by-Character SendInput Launcher
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                <select
                  value={profile}
                  onChange={(e) => setProfile(e.target.value)}
                  className="px-2.5 py-1.5 rounded bg-[#090b0f] border border-[#252936] text-xs"
                >
                  <option value="slow">Profile: Slow (35 WPM)</option>
                  <option value="natural">Profile: Natural (65 WPM)</option>
                  <option value="fast">Profile: Fast (115 WPM)</option>
                  <option value="turbo">Profile: Turbo (240 WPM)</option>
                </select>
                <input
                  value={customWpm}
                  onChange={(e) => setCustomWpm(e.target.value)}
                  placeholder="Custom WPM (optional)"
                  className="px-2.5 py-1.5 rounded bg-[#090b0f] border border-[#252936] text-xs font-mono"
                />
                <input
                  value={approvalId}
                  onChange={(e) => setApprovalId(e.target.value)}
                  placeholder="Approval ID (apr_...)"
                  className="px-2.5 py-1.5 rounded bg-[#090b0f] border border-[#252936] text-xs font-mono"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                <input
                  value={targetTitle}
                  onChange={(e) => setTargetTitle(e.target.value)}
                  placeholder="Target Window Title (e.g. Notepad)"
                  className="px-2.5 py-1.5 rounded bg-[#090b0f] border border-[#252936] text-xs"
                />
                <input
                  value={targetProcess}
                  onChange={(e) => setTargetProcess(e.target.value)}
                  placeholder="Target Process (e.g. notepad.exe)"
                  className="px-2.5 py-1.5 rounded bg-[#090b0f] border border-[#252936] text-xs font-mono"
                />
              </div>

              <div className="space-y-2">
                <label className="text-xs text-[#9ea5b3]">Direct Unicode Text (never clipboard paste)</label>
                <textarea
                  rows={4}
                  value={textToType}
                  onChange={(e) => setTextToType(e.target.value)}
                  placeholder="Enter multiline text or Unicode characters to type keystroke-by-keystroke..."
                  className="w-full px-3 py-2 rounded-lg bg-[#090b0f] border border-[#252936] text-xs font-mono"
                />
                <button
                  type="button"
                  onClick={() => void handleStartTyping(false)}
                  disabled={!textToType.trim()}
                  className="px-4 py-2 rounded-lg bg-[#68c998] text-[#090b0f] font-medium text-xs disabled:opacity-40"
                >
                  Type Text Natively
                </button>
              </div>

              <div className="pt-3 border-t border-[#252936] space-y-2">
                <label className="text-xs text-[#9ea5b3]">Real-Time LLM-to-Typing Stream Prompt</label>
                <div className="flex gap-2">
                  <input
                    value={streamPrompt}
                    onChange={(e) => setStreamPrompt(e.target.value)}
                    placeholder="e.g. Draft a concise project status memo..."
                    className="flex-1 px-3 py-2 rounded-lg bg-[#090b0f] border border-[#252936] text-xs"
                  />
                  <button
                    type="button"
                    onClick={() => void handleStartTyping(true)}
                    disabled={!streamPrompt.trim()}
                    className="px-4 py-2 rounded-lg bg-[#5ed0f5] text-[#090b0f] font-medium text-xs disabled:opacity-40"
                  >
                    Stream & Type
                  </button>
                </div>
              </div>

              {actionMsg && (
                <div className="px-3 py-2 rounded-lg bg-[#101218] border border-[#343949] text-xs font-mono text-[#5ed0f5]">
                  {actionMsg}
                </div>
              )}
            </SurfaceCard>
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <SurfaceCard className="lg:col-span-8 space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-sm font-medium">
                  <Camera size={15} className="text-[#5ed0f5]" /> Live Native Screen Preview
                </div>
                <div className="flex items-center gap-2">
                  <select
                    value={monitorIdx}
                    onChange={(e) => setMonitorIdx(Number(e.target.value))}
                    className="px-2 py-1 rounded bg-[#090b0f] border border-[#252936] text-xs font-mono"
                  >
                    {(status?.monitors || [{ index: 0, device: 'DISPLAY1', width: 1920, height: 1080 }]).map((m) => (
                      <option key={m.index} value={m.index}>
                        Monitor {m.index} ({m.width}x{m.height})
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    onClick={() => void handleCaptureScreen()}
                    className="px-3 py-1.5 rounded-lg bg-[#5ed0f5] text-[#090b0f] text-xs font-medium"
                  >
                    Capture Frame
                  </button>
                </div>
              </div>
              {screenshotB64 ? (
                <img
                  src={`data:image/png;base64,${screenshotB64}`}
                  alt="Desktop capture preview"
                  className="w-full rounded-lg border border-[#252936] object-contain max-h-[520px] bg-black"
                />
              ) : (
                <div className="h-72 flex items-center justify-center rounded-lg border border-dashed border-[#252936] text-xs text-[#666d7d]">
                  Click Capture Frame to snapshot the authorized monitor via native GDI BitBlt.
                </div>
              )}
            </SurfaceCard>

            <SurfaceCard className="lg:col-span-4 space-y-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-sm font-medium">
                  <Eye size={15} className="text-[#9b8afb]" /> UIA Accessibility Tree
                </div>
                <button
                  type="button"
                  onClick={() => void handleInspectUIA()}
                  className="px-2.5 py-1 rounded bg-[#1c202b] border border-[#343949] text-xs"
                >
                  Inspect
                </button>
              </div>
              <div className="max-h-[480px] overflow-y-auto space-y-1.5">
                {uiaElements.length === 0 ? (
                  <div className="text-xs text-[#666d7d]">Click Inspect to walk the active window UIA tree.</div>
                ) : (
                  uiaElements.map((el, idx) => (
                    <div key={idx} className="px-2.5 py-1.5 rounded bg-[#101218] border border-[#252936] text-[11px]">
                      <div className="font-mono text-[#81b4e8] truncate">
                        {'· '.repeat(Number(el.depth || 0))}
                        {String(el.name || el.class_name || el.control_type)}
                      </div>
                      <div className="font-mono text-[10px] text-[#666d7d]">
                        type={String(el.control_type)} {el.is_password ? '· PASSWORD' : ''}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </SurfaceCard>
          </div>
        )}
      </div>
    </AppShell>
  );
}

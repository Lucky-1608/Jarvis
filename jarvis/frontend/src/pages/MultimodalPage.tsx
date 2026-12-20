import { useEffect, useState } from 'react';
import { Link } from 'wouter';
import { Camera, CheckCircle2, Edit3, Eye, Mic, Play, Sparkles } from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { ActionButton, StatusPill, SurfacePanel } from '../components/ui/WorkspacePrimitives';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';

export function MultimodalPage() {
  const [caps, setCaps] = useState<any>(null);
  const [modality, setModality] = useState<'document' | 'image' | 'audio' | 'camera' | 'text'>('document');
  const [textInput, setTextInput] = useState('');
  const [docText, setDocText] = useState('');
  const [optIn, setOptIn] = useState(false);
  const [responseModality, setResponseModality] = useState<'text' | 'audio'>('text');
  const [session, setSession] = useState<any>(null);
  const [editGoal, setEditGoal] = useState('');
  const [execution, setExecution] = useState<any>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void api.get('/api/multimodal/capabilities').then((res) => {
      if (res.ok) setCaps(res.data);
    });
  }, []);

  const handleIngest = async () => {
    setBusy(true);
    setExecution(null);
    const res = await api.post('/api/multimodal/ingest', {
      modality,
      text: textInput || undefined,
      document_text: modality === 'document' ? docText : undefined,
      caption_hint: modality !== 'document' ? docText : undefined,
      opt_in_confirmed: optIn,
      response_modality: responseModality,
    });
    setBusy(false);
    if (res.ok) {
      setSession(res.data);
      setEditGoal(res.data.extracted_understanding?.goal || '');
    } else {
      toast({ title: 'Ingestion blocked / failed', description: res.detail, variant: 'destructive' });
    }
  };

  const handleCorrect = async () => {
    if (!session?.session_id) return;
    const res = await api.post(`/api/multimodal/${session.session_id}/correct`, {
      corrected_goal: editGoal,
    });
    if (res.ok) {
      setSession(res.data);
      toast({ title: 'Understanding updated' });
    }
  };

  const handleExecute = async () => {
    if (!session?.session_id) return;
    setBusy(true);
    const res = await api.post(`/api/multimodal/${session.session_id}/execute`, {
      response_modality: responseModality,
    });
    setBusy(false);
    if (res.ok) setExecution(res.data);
    else toast({ title: 'Execution failed', description: res.detail, variant: 'destructive' });
  };

  return (
    <AppShell
      title="Multimodal Pipeline Hub"
      subtitle="Opt-in sensors, editable understanding, authorized execution, and text fallback"
      actions={
        <div className="flex gap-2">
          <Link
            href="/vision"
            className="px-2.5 py-1.5 rounded-lg bg-[var(--j-surface)] border border-[var(--j-border)] text-xs flex items-center gap-1.5 hover:border-[var(--j-cyan)]/40"
          >
            <Eye size={13} /> Vision Lab
          </Link>
          <Link
            href="/voice"
            className="px-2.5 py-1.5 rounded-lg bg-[var(--j-surface)] border border-[var(--j-border)] text-xs flex items-center gap-1.5 hover:border-[var(--j-cyan)]/40"
          >
            <Mic size={13} /> Voice Mode
          </Link>
        </div>
      }
    >
      <div className="max-w-7xl mx-auto grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-8 space-y-4">
          <SurfacePanel title="1. Ingest & Analyze">
            <div className="space-y-3 text-xs">
              <div className="flex flex-wrap gap-1.5">
                {(['document', 'image', 'text', 'audio', 'camera'] as const).map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setModality(m)}
                    className={`px-3 py-1.5 rounded-lg capitalize border transition-colors cursor-pointer ${
                      modality === m
                        ? 'bg-[var(--j-interactive)] border-[var(--j-cyan)]/60 text-[var(--j-cyan)]'
                        : 'bg-[var(--j-canvas)] border-[var(--j-border)] text-[var(--j-slate)]'
                    }`}
                  >
                    {m}
                  </button>
                ))}
              </div>

              {(modality === 'camera' || modality === 'audio') && (
                <label className="p-2.5 rounded-lg bg-[var(--j-warning)]/10 border border-[var(--j-warning)]/35 text-[var(--j-warning)] flex items-center gap-2 cursor-pointer">
                  <input type="checkbox" checked={optIn} onChange={(e) => setOptIn(e.target.checked)} />
                  {modality === 'camera' ? <Camera size={14} /> : <Mic size={14} />}
                  <span>I explicitly opt in to {modality} capture (covert capture is disabled).</span>
                </label>
              )}

              <input
                value={textInput}
                onChange={(e) => setTextInput(e.target.value)}
                placeholder="Instruction or question about the input..."
                className="w-full px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]"
              />
              <textarea
                value={docText}
                onChange={(e) => setDocText(e.target.value)}
                rows={4}
                placeholder="Paste document text or image/audio notes..."
                className="w-full px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] font-mono"
              />
              <div className="flex items-center justify-between gap-2">
                <label className="flex items-center gap-2 text-[var(--j-slate)]">
                  Response:
                  <select
                    value={responseModality}
                    onChange={(e) => setResponseModality(e.target.value as 'text' | 'audio')}
                    className="px-2 py-1 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-[var(--j-ice)]"
                  >
                    <option value="text">Text</option>
                    <option value="audio">Audio (auto text fallback)</option>
                  </select>
                </label>
                <ActionButton variant="primary" onClick={() => void handleIngest()} disabled={busy}>
                  <Sparkles size={13} /> Analyze Understanding
                </ActionButton>
              </div>
            </div>
          </SurfacePanel>

          {session && (
            <SurfacePanel title="2. Editable Understanding" action={<Edit3 size={14} className="text-[var(--j-cyan)]" />}>
              <div className="space-y-3 text-xs">
                {session.fallback_used && (
                  <StatusPill tone="warning">Fallback active: {session.fallback_reason}</StatusPill>
                )}
                <div className="flex flex-wrap gap-2">
                  <input
                    value={editGoal}
                    onChange={(e) => setEditGoal(e.target.value)}
                    className="w-full sm:w-auto sm:flex-1 sm:min-w-[200px] px-3 py-2 sm:py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)]"
                  />
                  <ActionButton size="xs" variant="secondary" onClick={() => void handleCorrect()}>
                    Save Correction
                  </ActionButton>
                  <ActionButton size="xs" variant="success" onClick={() => void handleExecute()} disabled={busy}>
                    <Play size={12} /> Execute & Verify
                  </ActionButton>
                </div>
                <pre className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] font-mono text-[11px] overflow-x-auto text-[var(--j-slate)]">
                  {JSON.stringify(session.extracted_understanding, null, 2)}
                </pre>
              </div>
            </SurfacePanel>
          )}

          {execution && (
            <SurfacePanel
              title="3. Verified Output"
              action={
                <StatusPill tone="success" dot>
                  <CheckCircle2 size={11} /> {execution.verification?.count || 0} checks
                </StatusPill>
              }
            >
              <pre className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs whitespace-pre-wrap text-[var(--j-ice)]">
                {execution.response?.text}
              </pre>
            </SurfacePanel>
          )}
        </div>

        <SurfacePanel className="lg:col-span-4 h-fit" title="Speech & Sensor Profile">
          {caps ? (
            <div className="space-y-2.5 text-xs">
              <div className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] space-y-1">
                <div className="font-mono text-[10px] text-[var(--j-muted)]">Hardware Target</div>
                <div className="text-[var(--j-ice)]">{caps.speech?.hardware_profile?.target}</div>
                <div className="font-mono text-[11px] text-[var(--j-cyan)]">
                  GPU Required: {String(caps.speech?.hardware_profile?.gpu_required)}
                </div>
              </div>
              <div className="p-3 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] space-y-1 text-[var(--j-slate)]">
                <div className="font-mono text-[10px] text-[var(--j-muted)]">Offline Speech Engines</div>
                <div>STT: {caps.speech?.stt?.offline_available ? 'Installed' : 'Fallback active'}</div>
                <div>TTS: {caps.speech?.tts?.offline_available ? 'Installed' : 'Fallback active'}</div>
                <div>Wake-word: {caps.speech?.wake_word?.offline_available ? 'Installed' : 'Not installed'}</div>
              </div>
              <StatusPill tone="success">Opt-in required · Text fallback active</StatusPill>
            </div>
          ) : (
            <p className="text-xs text-[var(--j-muted)]">Loading capabilities...</p>
          )}
        </SurfacePanel>
      </div>
    </AppShell>
  );
}

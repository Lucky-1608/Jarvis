import { useEffect, useState } from 'react';
import { PageShell } from '../components/ui/PageShell';
import { PageHeader } from '../components/ui/PageHeader';
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';
import { Camera, CheckCircle2, Edit3, Eye, Mic, Play, Sparkles } from 'lucide-react';
import { Link } from 'wouter';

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
    api.get('/api/multimodal/capabilities').then((res) => {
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
      toast({ title: 'Ingestion Blocked / Failed', description: res.detail, variant: 'destructive' });
    }
  };

  const handleCorrect = async () => {
    if (!session?.session_id) return;
    const res = await api.post(`/api/multimodal/${session.session_id}/correct`, {
      corrected_goal: editGoal,
    });
    if (res.ok) {
      setSession(res.data);
      toast({ title: 'Understanding Updated', description: 'Your correction will guide execution.' });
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
    else toast({ title: 'Execution Failed', description: res.detail, variant: 'destructive' });
  };

  return (
    <PageShell>
      <PageHeader
        title="Multimodal Center"
        description="Unified 9-step multimodal pipeline: explicit opt-in sensors, editable understanding, authorized tool execution, verification, and text fallback"
        actions={
          <div className="flex gap-2">
            <Link href="/vision" className="px-3 py-1.5 rounded bg-white/10 text-xs text-white flex items-center gap-1.5">
              <Eye size={13} /> Vision Lab
            </Link>
            <Link href="/voice" className="px-3 py-1.5 rounded bg-white/10 text-xs text-white flex items-center gap-1.5">
              <Mic size={13} /> Voice Studio
            </Link>
          </div>
        }
      />

      <div className="p-6 max-w-7xl mx-auto w-full grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 flex flex-col gap-4">
          <div className="p-4 rounded-lg bg-black/35 border border-white/10 flex flex-col gap-3">
            <div className="flex flex-wrap items-center gap-2">
              {(['document', 'image', 'text', 'audio', 'camera'] as const).map((m) => (
                <button
                  key={m}
                  onClick={() => setModality(m)}
                  className={`px-3 py-1.5 rounded text-xs capitalize border ${
                    modality === m
                      ? 'bg-[var(--accent-cyan)]/20 border-[var(--accent-cyan)] text-[var(--accent-cyan)]'
                      : 'bg-black/40 border-white/10 text-zinc-400'
                  }`}
                >
                  {m}
                </button>
              ))}
            </div>

            {(modality === 'camera' || modality === 'audio') && (
              <label className="p-2.5 rounded bg-amber-500/10 border border-amber-500/30 text-xs text-amber-200 flex items-center gap-2">
                <input type="checkbox" checked={optIn} onChange={(e) => setOptIn(e.target.checked)} />
                {modality === 'camera' ? <Camera size={14} /> : <Mic size={14} />}
                <span>
                  I explicitly opt in to {modality} capture (visible indicator active; covert capture is disabled).
                </span>
              </label>
            )}

            <input
              value={textInput}
              onChange={(e) => setTextInput(e.target.value)}
              placeholder="Instruction or question about the input..."
              className="px-3 py-2 rounded bg-black/50 border border-white/15 text-xs text-white"
            />
            <textarea
              value={docText}
              onChange={(e) => setDocText(e.target.value)}
              rows={4}
              placeholder="Paste document text, announcement requirements, or image/audio notes (e.g., deadline 2026-06-15, budget 250 + 350, distance 4000 m to km)..."
              className="px-3 py-2 rounded bg-black/50 border border-white/15 text-xs text-white font-mono"
            />
            <div className="flex items-center justify-between">
              <label className="text-xs text-zinc-400 flex items-center gap-2">
                Response Modality:
                <select
                  value={responseModality}
                  onChange={(e) => setResponseModality(e.target.value as 'text' | 'audio')}
                  className="px-2 py-1 rounded bg-black/60 border border-white/15 text-white"
                >
                  <option value="text">Text</option>
                  <option value="audio">Audio (auto text fallback)</option>
                </select>
              </label>
              <button
                onClick={handleIngest}
                disabled={busy}
                className="px-4 py-2 rounded bg-[var(--accent-cyan)]/20 border border-[var(--accent-cyan)]/40 text-[var(--accent-cyan)] text-xs font-semibold flex items-center gap-1.5"
              >
                <Sparkles size={14} /> 1. Analyze & Preview Understanding
              </button>
            </div>
          </div>

          {session && (
            <div className="p-4 rounded-lg bg-black/35 border border-white/10 flex flex-col gap-3">
              <h3 className="text-xs uppercase tracking-wider text-zinc-400 flex items-center gap-2">
                <Edit3 size={14} /> 2. What JARVIS Understood (Editable)
              </h3>
              {session.fallback_used && (
                <div className="text-xs text-amber-300 bg-amber-500/10 border border-amber-500/30 p-2 rounded">
                  Fallback active: {session.fallback_reason}
                </div>
              )}
              <div className="flex gap-2">
                <input
                  value={editGoal}
                  onChange={(e) => setEditGoal(e.target.value)}
                  className="flex-1 px-3 py-1.5 rounded bg-black/50 border border-white/15 text-xs text-white"
                />
                <button onClick={handleCorrect} className="px-3 py-1.5 rounded bg-white/10 text-xs text-white">
                  Save Correction
                </button>
                <button
                  onClick={handleExecute}
                  disabled={busy}
                  className="px-3 py-1.5 rounded bg-emerald-500/20 border border-emerald-500/40 text-emerald-300 text-xs flex items-center gap-1"
                >
                  <Play size={13} /> 3. Plan, Execute & Verify
                </button>
              </div>
              <pre className="p-2.5 rounded bg-black/60 text-[11px] text-zinc-300 overflow-x-auto">
                {JSON.stringify(session.extracted_understanding, null, 2)}
              </pre>
            </div>
          )}

          {execution && (
            <div className="p-4 rounded-lg bg-black/35 border border-emerald-500/30 flex flex-col gap-2 text-xs">
              <div className="font-semibold text-emerald-300 flex items-center gap-1.5">
                <CheckCircle2 size={14} /> Executed & Verified ({execution.verification?.count || 0} checks)
              </div>
              <pre className="p-2.5 rounded bg-black/60 text-zinc-200 whitespace-pre-wrap">
                {execution.response?.text}
              </pre>
            </div>
          )}
        </div>

        {/* Capabilities & Hardware Profile */}
        <div className="p-4 rounded-lg bg-black/35 border border-white/10 h-fit flex flex-col gap-3 text-xs">
          <h3 className="uppercase tracking-wider text-zinc-400">Runtime Speech & Sensor Profile</h3>
          {caps ? (
            <div className="space-y-2.5 text-zinc-300">
              <div className="p-2.5 rounded bg-black/40 border border-white/5">
                <div className="text-zinc-500 text-[10px]">HARDWARE TARGET</div>
                <div>{caps.speech?.hardware_profile?.target}</div>
                <div className="text-[11px] text-[var(--accent-cyan)]">
                  GPU Required: {String(caps.speech?.hardware_profile?.gpu_required)}
                </div>
              </div>
              <div className="p-2.5 rounded bg-black/40 border border-white/5">
                <div className="text-zinc-500 text-[10px]">OFFLINE SPEECH ENGINES</div>
                <div>STT (faster-whisper): {caps.speech?.stt?.offline_available ? 'Installed' : 'Not installed (cloud/text fallback)'}</div>
                <div>TTS (piper/kokoro/pyttsx3): {caps.speech?.tts?.offline_available ? 'Installed' : 'Not installed (cloud/text fallback)'}</div>
                <div>Wake-word (openWakeWord): {caps.speech?.wake_word?.offline_available ? 'Installed' : 'Not installed'}</div>
              </div>
              <div className="p-2.5 rounded bg-black/40 border border-white/5 text-emerald-300">
                Covert monitoring disabled • Opt-in required • Text fallback always available
              </div>
            </div>
          ) : (
            <p className="text-zinc-500">Loading capabilities...</p>
          )}
        </div>
      </div>
    </PageShell>
  );
}

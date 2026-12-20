import { setVoiceOutput, sinkKey, stopPlayback } from '../lib/speechOutput';
import { useState, useRef, useCallback, useEffect } from 'react';
import {
  Activity,
  Download,
  Loader2,
  MessageSquare,
  Mic,
  MicOff,
  Play,
  Radio,
  RotateCcw,
  Sparkles,
  Square,
  Trash2,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { AppShell } from '../components/layout/AppShell';
import { LivingCoreViewport } from '../components/core/LivingCoreViewport';
import {
  ActionButton,
  EmptyState,
  ErrorBanner,
  StatusPill,
  SurfaceCard,
  SurfacePanel,
} from '../components/ui/WorkspacePrimitives';
import { api, apiFetch } from '../lib/api';
import { toast } from '../hooks/use-toast';
import { useVoiceRecorder } from '../hooks/useVoiceRecorder';
import { supportsOutputSelection, useAudioAnalyzer } from '../hooks/useAudioAnalyzer';
import { useJarvisStore } from '../store/jarvisStore';

interface TranscriptEntry {
  id: string;
  speaker: 'USER' | 'JARVIS';
  text: string;
  time: string;
}

export function VoicePage() {
  const [ttsText, setTtsText] = useState('');
  const [transcripts, setTranscripts] = useState<TranscriptEntry[]>([]);
  const [voices, setVoices] = useState<{ name: string; gender: string }[]>([]);
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [deviceId, setDeviceId] = useState('');
  const [outputId, setOutputId] = useState(() => sessionStorage.getItem(sinkKey) || '');
  const inputs = devices.filter((d) => d.kind === 'audioinput');
  const outputs = supportsOutputSelection()
    ? devices.filter((d) => d.kind === 'audiooutput' && !['default', 'communications'].includes(d.deviceId))
    : [];
  const missingOutput = !!outputId && !outputs.some((d) => d.deviceId === outputId);
  const [browserRecognition, setBrowserRecognition] = useState(false);
  const [preparing, setPreparing] = useState(false);
  const [draft, setDraft] = useState<string | null>(null);
  const [checkingNote, setCheckingNote] = useState(false);
  const [noteError, setNoteError] = useState('');
  const noteRequest = useRef<AbortController | null>(null);
  const synthesis = useRef<AbortController | null>(null);
  const conversation = useRef<AbortController | null>(null);
  const [selectedVoice, setSelectedVoice] = useState('en-US-GuyNeural');
  const [capabilities, setCapabilities] = useState<{ stt_engine?: string; tts_engine?: string } | null>(null);
  const [ttsLoading, setTtsLoading] = useState(false);
  const [isJarvisThinking, setIsJarvisThinking] = useState(false);
  const [isJarvisSpeaking, setIsJarvisSpeaking] = useState(false);
  const [voiceOutputEnabled, setVoiceOutputEnabled] = useState(
    () => localStorage.getItem('JARVIS_VOICE_OUTPUT') !== 'false'
  );
  const [handsFreeMode, setHandsFreeMode] = useState(false);

  const currentAudioRef = useRef<HTMLAudioElement | null>(null);
  const processUserSpeechRef = useRef<(text: string) => Promise<void>>(async () => {});
  const isProcessingSpeechRef = useRef(false);

  const submitVoiceSpeech = useCallback(async (text: string) => {
    if (isProcessingSpeechRef.current || !text.trim()) return;
    isProcessingSpeechRef.current = true;
    try {
      await processUserSpeechRef.current(text.trim());
    } finally {
      isProcessingSpeechRef.current = false;
    }
  }, []);

  const {
    isRecording,
    recordingWake,
    cancelRecording,
    transcript,
    interimTranscript,
    fullTranscript,
    audioLevel,
    startRecording,
    stopRecording,
    error: micError,
  } = useVoiceRecorder({
    autoStopOnSilence: true,
    browserRecognition,
    deviceId,
    silenceDurationMs: 2200,
    onSilence: (finalText: string) => void submitVoiceSpeech(finalText),
  });

  const { attachAudioElement, stop: stopAudioAnalyzer } = useAudioAnalyzer();
  const session = useRef({ handsFreeMode, isRecording, startRecording, voiceOutputEnabled, outputId, missingOutput });
  session.current = { handsFreeMode, isRecording, startRecording, voiceOutputEnabled, outputId, missingOutput };

  useEffect(() => {
    let live = true;
    let revision = 0;
    const update = async () => {
      const id = ++revision;
      const list = await navigator.mediaDevices?.enumerateDevices().catch(() => []);
      if (live && revision === id) setDevices((list || []).filter((d) => d.deviceId));
    };
    void update();
    navigator.mediaDevices?.addEventListener('devicechange', update);
    return () => {
      live = false;
      navigator.mediaDevices?.removeEventListener('devicechange', update);
    };
  }, [isRecording]);
  const setAudioAmplitude = useJarvisStore((s) => s.setAudioAmplitude);
  const setAIState = useJarvisStore((s) => s.setAIState);
  const hudLook = useJarvisStore((s) => s.hudLook);
  const fetchPresence = useJarvisStore((s) => s.fetchPresence);
  const toggleSentinelMode = useJarvisStore((s) => s.toggleSentinelMode);
  const syncPresenceState = useJarvisStore((s) => s.syncPresenceState);

  useEffect(() => {
    void fetchPresence();
  }, [fetchPresence]);

  useEffect(() => {
    setAudioAmplitude(Math.min(1, audioLevel || 0));
  }, [audioLevel, setAudioAmplitude]);

  useEffect(() => {
    const next = checkingNote
      ? 'transcribing'
      : isRecording
        ? 'listening'
        : isJarvisThinking
          ? 'thinking'
          : isJarvisSpeaking
            ? 'speaking'
            : 'idle';
    setAIState(next);
    void syncPresenceState(next === 'transcribing' ? 'thinking' : next);
  }, [checkingNote, isRecording, isJarvisThinking, isJarvisSpeaking, setAIState, syncPresenceState]);

  useEffect(() => {
    void Promise.all([
      api.get<any>('/api/voice/voices'),
      api.get<any>('/api/voice/capabilities'),
    ]).then(([vRes, cRes]) => {
      if (vRes.ok && vRes.data?.voices?.length) {
        setVoices(vRes.data.voices);
        const hasGuy = vRes.data.voices.some((v: any) => v.name === 'en-US-GuyNeural');
        setSelectedVoice(hasGuy ? 'en-US-GuyNeural' : vRes.data.voices[0].name);
      }
      if (cRes.ok) setCapabilities(cRes.data);
    });
  }, []);

  const releaseSpeech = useCallback(() => {
    synthesis.current?.abort();
    synthesis.current = null;
    stopAudioAnalyzer();
    const audio = currentAudioRef.current;
    if (audio) {
      audio.onended = audio.onerror = null;
      audio.pause();
      audio.removeAttribute('src');
      currentAudioRef.current = null;
    }
  }, [stopAudioAnalyzer]);

  useEffect(() => () => {
    noteRequest.current?.abort();
    conversation.current?.abort();
    releaseSpeech();
  }, [releaseSpeech]);

  const stopJarvisSpeech = useCallback(() => {
    releaseSpeech();
    setIsJarvisSpeaking(false);
    setPreparing(false);
  }, [releaseSpeech]);

  useEffect(() => {
    if (missingOutput) stopJarvisSpeech();
  }, [missingOutput, stopJarvisSpeech]);

  const speakText = useCallback(
    async (text: string, resumeListening = false) => {
      if (!session.current.voiceOutputEnabled || session.current.missingOutput || !text.trim()) return false;
      stopPlayback();
      releaseSpeech();
      setIsJarvisSpeaking(false);
      setPreparing(true);
      const request = new AbortController();
      synthesis.current = request;
      const failed = () => {
        if (request.signal.aborted) return;
        releaseSpeech();
        setIsJarvisSpeaking(false);
        setPreparing(false);
        toast({ title: 'Speech unavailable', description: 'Check the configured voice engine and playback permissions.', variant: 'destructive' });
      };
      try {
        const res = await api.post<{ audio_base64: string; format?: string }>('/api/voice/speak', {
          text,
          voice: selectedVoice,
        }, { signal: request.signal });
        if (request.signal.aborted) return false;
        if (!res.ok || !res.data?.audio_base64) {
          failed();
          return false;
        }
        const mime = res.data.format === 'wav' ? 'audio/wav' : 'audio/mpeg';
        const audio = new Audio('data:' + mime + ';base64,' + res.data.audio_base64);
        currentAudioRef.current = audio;
        attachAudioElement(audio, session.current.outputId, failed);
        audio.onended = () => {
          if (request.signal.aborted) return;
          releaseSpeech();
          setIsJarvisSpeaking(false);
          const now = session.current;
          if (resumeListening && now.handsFreeMode && !now.isRecording) void now.startRecording();
        };
        audio.onerror = failed;
        await audio.play();
        if (request.signal.aborted) return false;
        setPreparing(false);
        setIsJarvisSpeaking(true);
        return true;
      } catch {
        failed();
        return false;
      }
    },
    [selectedVoice, releaseSpeech, attachAudioElement]
  );

  const processUserSpeech = useCallback(
    async (spokenText: string) => {
      if (!spokenText.trim()) return;
      setTranscripts((prev) => [
        ...prev,
        { id: Math.random().toString(36).slice(2, 8), speaker: 'USER', text: spokenText.trim(), time: new Date().toLocaleTimeString() },
      ]);
      setIsJarvisThinking(true);
      conversation.current?.abort();
      const request = new AbortController();
      conversation.current = request;
      const res = await api.post<{ content: string }>('/api/chat', {
        message: spokenText.trim(), channel: 'voice', stream: false,
      }, { signal: request.signal });
      if (request.signal.aborted) return;
      setIsJarvisThinking(false);
      if (!res.ok) {
        const errText = res.detail || 'Could not process voice command.';
        setTranscripts((prev) => [
          ...prev,
          { id: Math.random().toString(36).slice(2, 8), speaker: 'JARVIS', text: errText, time: new Date().toLocaleTimeString() },
        ]);
        toast({ title: 'Voice command error', description: errText, variant: 'destructive' });
        return;
      }
      const reply = res.data?.content?.trim();
      if (!reply) {
        toast({ title: 'No voice reply received', variant: 'destructive' });
        return;
      }
      setTranscripts((prev) => [
        ...prev,
        { id: Math.random().toString(36).slice(2, 8), speaker: 'JARVIS', text: reply, time: new Date().toLocaleTimeString() },
      ]);
      await speakText(reply, handsFreeMode);
    },
    [speakText, handsFreeMode]
  );

  processUserSpeechRef.current = processUserSpeech;

  const handleToggleRecord = useCallback(async () => {
    if (isRecording) {
      const finalSpoken = await stopRecording();
      if (finalSpoken && finalSpoken.trim()) await submitVoiceSpeech(finalSpoken);
    } else {
      conversation.current?.abort();
      setIsJarvisThinking(false);
      isProcessingSpeechRef.current = false;
      stopJarvisSpeech();
      startRecording();
    }
  }, [isRecording, stopRecording, submitVoiceSpeech, stopJarvisSpeech, startRecording]);

  const cancelNote = () => {
    noteRequest.current?.abort();
    noteRequest.current = null;
    setCheckingNote(false);
    setDraft(null);
    setNoteError('');
  };

  const reviewNote = async (file: File) => {
    cancelNote();
    if (file.size > 6 * 1024 * 1024) {
      setNoteError('Choose a WAV file of 6 MB or less.');
      return;
    }
    const ctrl = new AbortController();
    noteRequest.current = ctrl;
    setCheckingNote(true);
    const body = new FormData();
    body.append('file', file, 'note.wav');
    try {
      const res = await apiFetch<{ detected: boolean; command: string }>('/api/voice/wake', {
        method: 'POST', body, signal: ctrl.signal,
      });
      if (ctrl.signal.aborted) return;
      if (!res.ok) setNoteError(res.detail || 'Could not check this recording.');
      else if (res.data?.detected === true && typeof res.data.command === 'string') {
        setDraft(res.data.command);
      } else setNoteError('No wake phrase detected. Check the local speech engine and start with “Hey Jarvis”.');
    } catch {
      if (!ctrl.signal.aborted) setNoteError('Could not check this recording.');
    } finally {
      if (noteRequest.current === ctrl) {
        noteRequest.current = null;
        setCheckingNote(false);
      }
    }
  };

  const noteBusy = recordingWake || isRecording || isJarvisThinking || isJarvisSpeaking || preparing;
  const handleManualSpeak = async () => {
    if (!ttsText.trim()) return;
    setTtsLoading(true);
    const started = await speakText(ttsText);
    if (started) setTranscripts((prev) => [
      ...prev,
      { id: Math.random().toString(36).slice(2, 8), speaker: 'JARVIS', text: ttsText, time: new Date().toLocaleTimeString() },
    ]);
    setTtsLoading(false);
  };

  return (
    <AppShell
      title="Immersive Voice Mode"
      subtitle="Voice input, playback and interruption"
      actions={
        <div className="flex items-center gap-1.5">
          <ActionButton
            size="xs"
            variant={voiceOutputEnabled ? 'secondary' : 'ghost'}
            onClick={() => {
              const next = !voiceOutputEnabled;
              setVoiceOutputEnabled(next);
              setVoiceOutput(next);
              if (!next) stopJarvisSpeech();
            }}
          >
            {voiceOutputEnabled ? <Volume2 size={13} className="text-[var(--j-cyan)]" /> : <VolumeX size={13} />}
            <span>{voiceOutputEnabled ? 'Voice On' : 'Muted'}</span>
          </ActionButton>
          <ActionButton
            size="xs"
            variant={hudLook === 'humanoid' ? 'primary' : 'secondary'}
            onClick={() => void toggleSentinelMode()}
          >
            <Sparkles size={13} /> {hudLook === 'humanoid' ? 'Sentinel 3D' : 'Orb Look'}
          </ActionButton>
          <ActionButton
            size="xs"
            variant={handsFreeMode ? 'primary' : 'secondary'}
            disabled={recordingWake || checkingNote || draft !== null}
            onClick={() => setHandsFreeMode((v) => !v)}
          >
            <Radio size={13} /> {handsFreeMode ? 'Hands-Free' : 'Push-to-Talk'}
          </ActionButton>
        </div>
      }
    >
      <div className="max-w-6xl mx-auto space-y-6">
        {micError && (
          <div className="space-y-2">
            <ErrorBanner title="Microphone access" message={micError} />
            {typeof window !== 'undefined' &&
              ('__TAURI_INTERNALS__' in window || '__TAURI__' in window) && (
                <ActionButton
                  size="xs"
                  variant="secondary"
                  onClick={() => {
                    const tauri = (window as any).__TAURI_INTERNALS__ || (window as any).__TAURI__?.core;
                    if (tauri && typeof tauri.invoke === 'function') {
                      void tauri.invoke('open_mic_settings').catch(() => {});
                    }
                  }}
                >
                  Open Windows Microphone Settings
                </ActionButton>
              )}
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Left: Core Stage + Controls */}
          <div className="lg:col-span-5 space-y-5">
            <SurfaceCard className="flex flex-col items-center gap-5 bg-gradient-to-b from-[#111622] to-[#080a0e]">
              <div className="w-full flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-[var(--j-muted)]">
                <StatusPill
                  tone={isRecording ? 'danger' : isJarvisSpeaking ? 'info' : isJarvisThinking ? 'violet' : 'success'}
                  dot
                >
                  {isRecording
                    ? 'Listening'
                    : isJarvisThinking
                      ? 'Thinking'
                      : isJarvisSpeaking
                        ? 'Speaking'
                        : preparing ? 'Preparing speech' : 'Ready'}
                </StatusPill>
                <span>{handsFreeMode ? 'Auto-silence' : 'Manual trigger'}</span>
              </div>

              <div className="w-48 h-48 sm:w-56 sm:h-52" style={{ maskImage: 'radial-gradient(ellipse, black 55%, transparent 73%)' }}>
                <LivingCoreViewport mode="voice" scale={1.04} cameraZ={4.5} showBadge={false} />
              </div>

              <div className="flex flex-wrap items-center justify-center gap-3">
                <button
                  type="button"
                  onClick={() => void handleToggleRecord()}
                  disabled={checkingNote || (recordingWake && !isRecording)}
                  aria-label={isRecording ? 'Stop recording' : 'Start speaking'}
                  className={`w-20 h-20 sm:w-16 sm:h-16 rounded-full flex items-center justify-center border transition-all cursor-pointer ${
                    isRecording
                      ? 'bg-[var(--j-danger)]/20 border-[var(--j-danger)] text-[var(--j-danger)]'
                      : 'bg-[var(--j-interactive)] border-[var(--j-border-strong)] hover:border-[var(--j-cyan)] text-[var(--j-ice)]'
                  }`}
                >
                  {isRecording ? (
                    <Square size={22} />
                  ) : isJarvisThinking ? (
                    <Loader2 size={22} className="animate-spin text-[var(--j-violet)]" />
                  ) : (
                    <Mic size={22} className="text-[var(--j-cyan)]" />
                  )}
                </button>
                {(isJarvisSpeaking || preparing) && (
                  <ActionButton size="sm" variant="danger" onClick={stopJarvisSpeech}>
                    <MicOff size={13} /> Barge-In / Stop
                  </ActionButton>
                )}
              </div>

              <div className="w-full min-h-[48px] px-3.5 py-2.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs text-center flex items-center justify-center">
                {isRecording ? (
                  <span>
                    {transcript} <span className="text-[var(--j-cyan)]">{interimTranscript || (!transcript ? 'Listening...' : '')}</span>
                  </span>
                ) : fullTranscript ? (
                  <span className="text-[var(--j-slate)]">Heard: "{fullTranscript}"</span>
                ) : (
                  <span className="text-[var(--j-muted)]">Click the microphone to speak a command.</span>
                )}
              </div>
            </SurfaceCard>

            <SurfacePanel title="Recorded command" subtitle="Review a voice note before sending it">
              <div className="space-y-3 text-xs text-[var(--j-slate)]">
                <p>Start with “Hey Jarvis”. Record up to 8 seconds or choose a 16-bit WAV up to 30 seconds. The server checks it offline. Owner only.</p>
                {recordingWake ? (
                  <ActionButton variant="danger" onClick={cancelRecording}>
                    <MicOff size={13} /> Cancel wake recording
                  </ActionButton>
                ) : (
                  <ActionButton variant="secondary" disabled={checkingNote || noteBusy || handsFreeMode}
                    onClick={() => { cancelNote(); void startRecording(reviewNote); }}>
                    <Mic size={13} /> Record wake phrase
                  </ActionButton>
                )}
                {handsFreeMode && <p>Switch to push-to-talk to review a recording.</p>}
                <input
                  className="w-full file:mr-3 file:text-[var(--j-cyan)] file:cursor-pointer"
                  type="file" accept=".wav,audio/wav" aria-label="Choose voice note"
                  disabled={checkingNote || noteBusy || handsFreeMode}
                  onChange={(event) => {
                    const file = event.currentTarget.files?.[0];
                    event.currentTarget.value = '';
                    if (file) void reviewNote(file);
                  }}
                />
                {noteError && <p role="alert" className="text-[var(--j-danger)]">{noteError}</p>}
                {checkingNote && <p role="status">Checking wake phrase…</p>}
                {draft !== null && (
                  <textarea
                    className="w-full rounded-lg p-3 bg-[var(--j-canvas)] border border-[var(--j-border)]"
                    aria-label="Review voice command" placeholder="Wake phrase detected. Enter your command."
                    value={draft} onChange={(event) => setDraft(event.target.value)}
                  />
                )}
                {(checkingNote || draft !== null) && (
                  <div className="flex gap-2">
                    {draft !== null && (
                      <ActionButton variant="primary" disabled={noteBusy || handsFreeMode || !draft.trim()}
                        onClick={() => { setDraft(null); void submitVoiceSpeech(draft); }}>
                        Send command
                      </ActionButton>
                    )}
                    <ActionButton variant="secondary" onClick={cancelNote}>
                      {checkingNote ? 'Cancel check' : 'Discard note'}
                    </ActionButton>
                  </div>
                )}
              </div>
            </SurfacePanel>

            <SurfacePanel title="Voice & Audio Configuration" subtitle={capabilities?.stt_engine ? `STT: ${capabilities.stt_engine} · TTS: ${capabilities.tts_engine || 'edge-tts'}` : 'Neural synthesis & input devices'}>
              <div className="space-y-3 text-xs">
                <div className="flex flex-col sm:flex-row gap-2">
                  <select
                    value={selectedVoice}
                    onChange={(e) => setSelectedVoice(e.target.value)}
                    aria-label="Output voice"
                    disabled={!voices.length}
                    className="min-w-0 flex-1 px-3 py-2 sm:px-2.5 sm:py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                  >
                    {voices.length > 0 ? (
                      voices.map((v) => (
                        <option key={v.name} value={v.name}>
                          {v.name} ({v.gender})
                        </option>
                      ))
                    ) : (
                      <option value="en-US-GuyNeural">Configured engine default</option>
                    )}
                  </select>
                  <ActionButton
                    size="xs"
                    variant="secondary"
                    onClick={() => void speakText('Jarvis voice channel online.')}
                    disabled={isJarvisSpeaking || preparing || !voiceOutputEnabled || missingOutput || isRecording}
                  >
                    <Play size={12} /> Preview
                  </ActionButton>
                </div>

                {inputs.length > 0 && (
                  <label className="block space-y-1 text-[var(--j-slate)]">
                    <span>Microphone</span>
                    <select
                      aria-label="Audio input device"
                      value={deviceId}
                      disabled={isRecording}
                      onChange={(e) => setDeviceId(e.target.value)}
                      className="w-full px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs text-[var(--j-ice)] focus-visible:outline-[var(--j-cyan)]"
                    >
                      <option value="">System default microphone</option>
                      {inputs.map((d, i) => (
                        <option key={d.deviceId} value={d.deviceId}>
                          {d.label || `Device ${i}`}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                <label className="block space-y-1 text-[var(--j-slate)]">
                  <span>Play speech through</span>
                  <select
                    aria-label="Audio output device"
                    value={outputId}
                    disabled={!outputs.length && !outputId}
                    onChange={(e) => {
                      stopJarvisSpeech();
                      stopPlayback();
                      setOutputId(e.target.value);
                      sessionStorage.setItem(sinkKey, e.target.value);
                    }}
                    className="w-full px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs text-[var(--j-ice)] focus-visible:outline-[var(--j-cyan)]"
                  >
                    <option value="">System default output</option>
                    {missingOutput && <option value={outputId} disabled>Selected output unavailable</option>}
                    {outputs.map((d, i) => (
                      <option key={d.deviceId} value={d.deviceId}>{d.label || `Output ${i + 1}`}</option>
                    ))}
                  </select>
                </label>
                {missingOutput && (
                  <p role="alert" className="text-[var(--j-ice)]">
                    Speech paused. Reconnect your output device or choose another one.
                  </p>
                )}
                {!missingOutput && !outputs.length && (
                  <p className="text-[var(--j-slate)]">Choose the playback device in system sound settings.</p>
                )}

                <label className="flex gap-2 items-start text-[var(--j-slate)]">
                  <input type="checkbox" checked={browserRecognition} disabled={isRecording}
                    onChange={(e) => setBrowserRecognition(e.target.checked)} />
                  Allow browser speech recognition for this session. Your browser may send audio to its provider.
                </label>
                <textarea
                  rows={2}
                  value={ttsText}
                  onChange={(e) => setTtsText(e.target.value)}
                  placeholder="Type text to synthesize through Jarvis speech engine..."
                  className="w-full px-3 py-2 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs resize-none"
                />
                <ActionButton
                  variant="primary"
                  onClick={() => void handleManualSpeak()}
                  disabled={ttsLoading || !ttsText.trim() || !voiceOutputEnabled || missingOutput || isRecording || preparing}
                  className="w-full"
                >
                  <Activity size={13} /> Speak Text
                </ActionButton>
              </div>
            </SurfacePanel>
          </div>

          {/* Right: Transcript History */}
          <SurfacePanel
            className="lg:col-span-7 flex flex-col min-h-[280px] lg:min-h-[500px]"
            title={`Voice Session (${transcripts.length})`}
            action={
              <div className="flex items-center gap-1.5">
                <ActionButton
                  size="xs"
                  variant="ghost"
                  onClick={() => {
                    const txt = transcripts.map((t) => `[${t.time}] ${t.speaker}: ${t.text}`).join('\n\n');
                    if (txt) {
                      void navigator.clipboard.writeText(txt);
                      toast({ title: 'Transcript copied' });
                    }
                  }}
                >
                  <Download size={12} /> Copy
                </ActionButton>
                <ActionButton
                  size="xs"
                  variant="ghost"
                  aria-label="Clear voice transcript"
                  title="Clear voice transcript"
                  onClick={() => setTranscripts([])}
                >
                  <Trash2 size={12} />
                </ActionButton>
              </div>
            }
          >
            {transcripts.length === 0 ? (
              <EmptyState
                title="Voice channel ready"
                description="Spoken commands and synthesized responses appear here with one-click replay."
                icon={<Sparkles size={20} />}
              />
            ) : (
              <div className="space-y-3 max-h-[520px] overflow-y-auto">
                {transcripts.map((msg) => (
                  <div
                    key={msg.id}
                    className={`p-3.5 rounded-xl border text-xs ${
                      msg.speaker === 'USER'
                        ? 'bg-[var(--j-interactive)] border-[var(--j-border-strong)] ml-3 sm:ml-8'
                        : 'bg-[var(--j-canvas)] border-[var(--j-border)] mr-3 sm:mr-8'
                    }`}
                  >
                    <div className="flex justify-between font-mono text-[10px] text-[var(--j-muted)] mb-1">
                      <span className={msg.speaker === 'USER' ? 'text-[var(--j-cyan)]' : 'text-[var(--j-ice)]'}>
                        {msg.speaker === 'USER' ? 'Operator' : 'Jarvis'}
                      </span>
                      <span>{msg.time}</span>
                    </div>
                    <p className="text-[var(--j-ice)] leading-relaxed">{msg.text}</p>
                    {msg.speaker === 'JARVIS' && (
                      <button
                        type="button"
                        onClick={() => void speakText(msg.text)}
                        className="mt-2 inline-flex items-center gap-1 text-[11px] text-[var(--j-slate)] hover:text-[var(--j-cyan)] cursor-pointer"
                      >
                        <RotateCcw size={11} /> Replay audio
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </SurfacePanel>
        </div>
      </div>
    </AppShell>
  );
}

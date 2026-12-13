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
import { api } from '../lib/api';
import { toast } from '../hooks/use-toast';
import { useVoiceRecorder } from '../hooks/useVoiceRecorder';
import { useAudioAnalyzer } from '../hooks/useAudioAnalyzer';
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
  const [devices, setDevices] = useState<any[]>([]);
  const [selectedVoice, setSelectedVoice] = useState('en-US-GuyNeural');
  const [capabilities, setCapabilities] = useState<any>(null);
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
    transcript,
    interimTranscript,
    fullTranscript,
    audioLevel,
    startRecording,
    stopRecording,
    error: micError,
  } = useVoiceRecorder({
    autoStopOnSilence: true,
    silenceDurationMs: 2200,
    onSilence: (finalText: string) => void submitVoiceSpeech(finalText),
  });

  const { attachAudioElement, stop: stopAudioAnalyzer } = useAudioAnalyzer();
  const setAudioAmplitude = useJarvisStore((s) => s.setAudioAmplitude);
  const setAIState = useJarvisStore((s) => s.setAIState);

  useEffect(() => {
    setAudioAmplitude(Math.min(1, audioLevel || 0));
  }, [audioLevel, setAudioAmplitude]);

  useEffect(() => {
    if (isRecording) setAIState('listening');
    else if (isJarvisThinking) setAIState('thinking');
    else if (isJarvisSpeaking) setAIState('speaking');
    else setAIState('idle');
  }, [isRecording, isJarvisThinking, isJarvisSpeaking, setAIState]);

  useEffect(() => {
    void Promise.all([
      api.get<any>('/api/voice/voices'),
      api.get<any>('/api/voice/capabilities'),
      api.get<any>('/api/voice/devices'),
    ]).then(([vRes, cRes, dRes]) => {
      if (vRes.ok && vRes.data?.voices?.length) {
        setVoices(vRes.data.voices);
        const hasGuy = vRes.data.voices.some((v: any) => v.name === 'en-US-GuyNeural');
        setSelectedVoice(hasGuy ? 'en-US-GuyNeural' : vRes.data.voices[0].name);
      }
      if (cRes.ok) setCapabilities(cRes.data);
      if (dRes.ok) setDevices(dRes.data.devices || []);
    });
  }, []);

  const stopJarvisSpeech = useCallback(() => {
    stopAudioAnalyzer();
    if (currentAudioRef.current) {
      currentAudioRef.current.pause();
      currentAudioRef.current = null;
    }
    if ('speechSynthesis' in window) window.speechSynthesis.cancel();
    void api.post('/api/voice/interrupt', {});
    setIsJarvisSpeaking(false);
  }, [stopAudioAnalyzer]);

  const speakText = useCallback(
    async (text: string) => {
      if (!voiceOutputEnabled || !text.trim()) return;
      stopJarvisSpeech();
      setIsJarvisSpeaking(true);
      try {
        const res = await api.post<{ audio_base64: string; format?: string }>('/api/voice/speak', {
          text,
          voice: selectedVoice,
        });
        if (res.ok && res.data?.audio_base64) {
          const mime = res.data.format === 'wav' ? 'audio/wav' : 'audio/mpeg';
          const audio = new Audio(`data:${mime};base64,${res.data.audio_base64}`);
          currentAudioRef.current = audio;
          try {
            attachAudioElement(audio);
          } catch {
            // ignore
          }
          audio.onended = () => {
            setIsJarvisSpeaking(false);
            if (handsFreeMode && !isRecording) startRecording();
          };
          audio.onerror = () => setIsJarvisSpeaking(false);
          await audio.play().catch(() => setIsJarvisSpeaking(false));
        } else if ('speechSynthesis' in window) {
          const utter = new SpeechSynthesisUtterance(text);
          utter.onend = () => setIsJarvisSpeaking(false);
          window.speechSynthesis.speak(utter);
        } else {
          setIsJarvisSpeaking(false);
        }
      } catch {
        setIsJarvisSpeaking(false);
      }
    },
    [voiceOutputEnabled, selectedVoice, stopJarvisSpeech, attachAudioElement, handsFreeMode, isRecording, startRecording]
  );

  const processUserSpeech = useCallback(
    async (spokenText: string) => {
      if (!spokenText.trim()) return;
      setTranscripts((prev) => [
        ...prev,
        { id: Math.random().toString(36).slice(2, 8), speaker: 'USER', text: spokenText.trim(), time: new Date().toLocaleTimeString() },
      ]);
      setIsJarvisThinking(true);
      const res = await api.post<any>('/api/chat', { message: spokenText.trim(), channel: 'voice', stream: false });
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
      const reply = res.data?.content || 'Understood.';
      setTranscripts((prev) => [
        ...prev,
        { id: Math.random().toString(36).slice(2, 8), speaker: 'JARVIS', text: reply, time: new Date().toLocaleTimeString() },
      ]);
      await speakText(reply);
    },
    [speakText]
  );

  processUserSpeechRef.current = processUserSpeech;

  const handleToggleRecord = useCallback(async () => {
    if (isRecording) {
      const finalSpoken = await stopRecording();
      if (finalSpoken && finalSpoken.trim()) await submitVoiceSpeech(finalSpoken);
    } else {
      isProcessingSpeechRef.current = false;
      stopJarvisSpeech();
      startRecording();
    }
  }, [isRecording, stopRecording, submitVoiceSpeech, stopJarvisSpeech, startRecording]);

  const handleManualSpeak = async () => {
    if (!ttsText.trim()) return;
    setTtsLoading(true);
    await speakText(ttsText);
    setTranscripts((prev) => [
      ...prev,
      { id: Math.random().toString(36).slice(2, 8), speaker: 'JARVIS', text: ttsText, time: new Date().toLocaleTimeString() },
    ]);
    setTtsLoading(false);
  };

  return (
    <AppShell
      title="Immersive Voice Mode"
      subtitle="Live speech-to-text, barge-in interruption, and neural voice synthesis"
      actions={
        <div className="flex items-center gap-1.5">
          <ActionButton
            size="xs"
            variant={voiceOutputEnabled ? 'secondary' : 'ghost'}
            onClick={() => {
              const next = !voiceOutputEnabled;
              setVoiceOutputEnabled(next);
              localStorage.setItem('JARVIS_VOICE_OUTPUT', String(next));
              if (!next) stopJarvisSpeech();
            }}
          >
            {voiceOutputEnabled ? <Volume2 size={13} className="text-[var(--j-cyan)]" /> : <VolumeX size={13} />}
            <span>{voiceOutputEnabled ? 'Voice On' : 'Muted'}</span>
          </ActionButton>
          <ActionButton
            size="xs"
            variant={handsFreeMode ? 'primary' : 'secondary'}
            onClick={() => setHandsFreeMode((v) => !v)}
          >
            <Radio size={13} /> {handsFreeMode ? 'Hands-Free' : 'Push-to-Talk'}
          </ActionButton>
        </div>
      }
    >
      <div className="max-w-6xl mx-auto space-y-5">
        {micError && <ErrorBanner title="Microphone access" message={micError} />}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Left: Core Stage + Controls */}
          <div className="lg:col-span-5 space-y-4">
            <SurfaceCard className="flex flex-col items-center gap-4 bg-gradient-to-b from-[#111622] to-[#080a0e]">
              <div className="w-full flex items-center justify-between text-[11px] font-mono text-[var(--j-muted)]">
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
                        : 'Ready'}
                </StatusPill>
                <span>{handsFreeMode ? 'Auto-silence' : 'Manual trigger'}</span>
              </div>

              <div className="w-56 h-52">
                <LivingCoreViewport mode="voice" scale={1.04} cameraZ={4.5} showBadge={false} />
              </div>

              <div className="flex items-center gap-2.5">
                <button
                  type="button"
                  onClick={() => void handleToggleRecord()}
                  aria-label={isRecording ? 'Stop recording' : 'Start speaking'}
                  className={`w-16 h-16 rounded-full flex items-center justify-center border transition-all cursor-pointer ${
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
                {isJarvisSpeaking && (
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

            <SurfacePanel title="Voice & Audio Configuration" subtitle={capabilities?.stt_engine ? `STT: ${capabilities.stt_engine} · TTS: ${capabilities.tts_engine || 'edge-tts'}` : 'Neural synthesis & input devices'}>
              <div className="space-y-3 text-xs">
                <div className="flex gap-2">
                  <select
                    value={selectedVoice}
                    onChange={(e) => setSelectedVoice(e.target.value)}
                    aria-label="Output voice"
                    className="flex-1 px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs"
                  >
                    {voices.length > 0 ? (
                      voices.map((v) => (
                        <option key={v.name} value={v.name}>
                          {v.name} ({v.gender})
                        </option>
                      ))
                    ) : (
                      <option value="en-US-GuyNeural">en-US-GuyNeural (Default)</option>
                    )}
                  </select>
                  <ActionButton
                    size="xs"
                    variant="secondary"
                    onClick={() => void speakText('Jarvis voice channel online.')}
                    disabled={isJarvisSpeaking}
                  >
                    <Play size={12} /> Preview
                  </ActionButton>
                </div>

                {devices.length > 0 && (
                  <select
                    aria-label="Audio input device"
                    onChange={(e) => void api.post('/api/voice/devices/select', { device_index: Number(e.target.value) })}
                    className="w-full px-2.5 py-1.5 rounded-lg bg-[var(--j-canvas)] border border-[var(--j-border)] text-xs font-mono"
                  >
                    {devices.map((d, i) => (
                      <option key={i} value={d.index ?? i}>
                        {d.name || `Device ${i}`}
                      </option>
                    ))}
                  </select>
                )}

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
                  disabled={ttsLoading || !ttsText.trim()}
                  className="w-full"
                >
                  <Activity size={13} /> Speak Text
                </ActionButton>
              </div>
            </SurfacePanel>
          </div>

          {/* Right: Transcript History */}
          <SurfacePanel
            className="lg:col-span-7 flex flex-col min-h-[500px]"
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
                        ? 'bg-[var(--j-interactive)] border-[var(--j-border-strong)] ml-8'
                        : 'bg-[var(--j-canvas)] border-[var(--j-border)] mr-8'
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

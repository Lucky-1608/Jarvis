import { useState, useRef, useCallback, useEffect } from 'react';
import { useJarvisStore } from '../store/jarvisStore';
import { getBaseUrl, apiFetch, getWebSocketTicket } from '../lib/api';

export interface UseVoiceRecorderOptions {
  onTranscription?: (text: string, isFinal?: boolean) => void;
  onInterim?: (text: string) => void;
  onSilence?: (finalText: string) => void;
  continuous?: boolean;
  browserRecognition?: boolean;
  deviceId?: string;
  autoStopOnSilence?: boolean; // When true, considers any pause/stop after speech as the end of input (default: true)
  silenceDurationMs?: number; // Duration of silence/pause in ms to consider input ended (default: 2200ms)
  silenceThreshold?: number; // Audio level threshold (0 to 1) below which is considered silence (default: 0.025)
  initialSilenceTimeoutMs?: number; // Timeout in ms if no speech is detected at all (default: 10000ms)
}

const HALLUCINATION_PHRASES = new Set([
  'thank you',
  'thank you very much',
  'thanks',
  'thanks for watching',
  'thank you for watching',
  'thanks for listening',
  'thank you for listening',
  'please subscribe',
  'like and subscribe',
  'subtitles by the amara org community',
  'subtitles by',
  'transcribed by',
  'you',
  'bye',
  'bye bye',
  'mbc',
]);

function cleanTranscriptionText(raw: string): string {
  if (!raw) return '';
  const trimmed = raw.trim();
  const normalized = trimmed.toLowerCase().replace(/[^\w\s]/g, '').trim();
  if (!normalized || HALLUCINATION_PHRASES.has(normalized)) {
    return '';
  }
  // Catch repeated Whisper silence hallucinations like "Thank you. Thank you."
  if (/^(?:(?:thank you(?:\s+(?:very|so)\s+much)?|thanks(?:\s+for\s+(?:watching|listening))?|you|bye)[.,!?\s]*)+$/i.test(trimmed)) {
    return '';
  }
  // Strip leading "Thank you." if Whisper hallucinated it on initial silence before actual speech
  return trimmed
    .replace(/^(?:(?:thank you(?:\s+(?:very|so)\s+much)?|thanks(?:\s+for\s+(?:watching|listening))?)[.,!?\s]+)+(?=\w)/i, '')
    .trim();
}

// Decode only a short MediaRecorder clip from our own capture. Send bounded,
// mono PCM to the same offline-only endpoint as an uploaded wake note.
async function wakeWav(clip: Blob): Promise<File> {
  const decoder = new OfflineAudioContext(1, 1, 16000);
  const decoded = await decoder.decodeAudioData(await clip.arrayBuffer());
  if (decoded.duration > 10 || !decoded.length) throw new Error('Invalid wake clip duration');
  const samples = decoded.getChannelData(0);
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const tag = (start: number, text: string) =>
    new Uint8Array(buffer, start, text.length).set(new TextEncoder().encode(text));
  tag(0, 'RIFF');
  view.setUint32(4, buffer.byteLength - 8, true);
  tag(8, 'WAVEfmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, decoded.sampleRate, true);
  view.setUint32(28, decoded.sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  tag(36, 'data');
  view.setUint32(40, buffer.byteLength - 44, true);
  samples.forEach((v, i) => view.setInt16(44 + 2 * i, Math.max(-1, Math.min(1, v)) * 32767, true));
  return new File([buffer], 'wake.wav', { type: 'audio/wav' });
}

export function useVoiceRecorder(
  callbackOrOptions?: ((text: string) => void) | UseVoiceRecorderOptions
) {
  const options: UseVoiceRecorderOptions = typeof callbackOrOptions === 'function'
    ? { onTranscription: callbackOrOptions }
    : (callbackOrOptions || {});

  const [isRecording, setIsRecording] = useState(false);
  const [transcript, setTranscript] = useState('');
  const [interimTranscript, setInterimTranscript] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [audioLevel, setAudioLevel] = useState(0);

  const isRecordingRef = useRef(false);
  const captureId = useRef(0);
  const wakeClip = useRef<((clip: File) => void) | null>(null);
  const wakeTimer = useRef<number | undefined>(undefined);
  const [recordingWake, setRecordingWake] = useState(false);
  const transcribeRequest = useRef<AbortController | null>(null);
  const isStoppingRef = useRef(false);
  const stoppingPromiseRef = useRef<Promise<string> | null>(null);
  const hasSpokenRef = useRef(false);
  const hasAudioSpeechRef = useRef(false);
  const webSpeechWorkingRef = useRef(false);
  const wsBusyRef = useRef(false);
  const mimeTypeRef = useRef<string>('audio/webm');
  const lastSpeechTimeRef = useRef<number>(0);
  const silenceTimerRef = useRef<any>(null);
  const initialSilenceTimerRef = useRef<any>(null);

  const mediaRecorder = useRef<MediaRecorder | null>(null);
  const recognitionRef = useRef<any>(null);
  const ws = useRef<WebSocket | null>(null);
  const chunks = useRef<Blob[]>([]);
  const recognizedTextRef = useRef('');
  const mediaStreamRef = useRef<MediaStream | null>(null);

  // Audio analysis refs
  const audioContext = useRef<AudioContext | null>(null);
  const animationFrameId = useRef<number | null>(null);

  const optionsRef = useRef(options);
  optionsRef.current = options;

  const clearSilenceTimers = useCallback(() => {
    window.clearTimeout(wakeTimer.current);
    if (silenceTimerRef.current) {
      clearTimeout(silenceTimerRef.current);
      silenceTimerRef.current = null;
    }
    if (initialSilenceTimerRef.current) {
      clearTimeout(initialSilenceTimerRef.current);
      initialSilenceTimerRef.current = null;
    }
  }, []);

  const cancelRecording = useCallback(() => {
    captureId.current++;
    wakeClip.current = null;
    setRecordingWake(false);
    transcribeRequest.current?.abort();
    clearSilenceTimers();
    isStoppingRef.current = false;
    isRecordingRef.current = false;
    stoppingPromiseRef.current = null;
    hasSpokenRef.current = false;
    hasAudioSpeechRef.current = false;
    webSpeechWorkingRef.current = false;
    wsBusyRef.current = false;

    if (animationFrameId.current) {
      cancelAnimationFrame(animationFrameId.current);
      animationFrameId.current = null;
    }
    if (audioContext.current) {
      audioContext.current.close().catch(console.error);
      audioContext.current = null;
    }
    setAudioLevel(0);
    useJarvisStore.getState().setAudioAmplitude(0);
    useJarvisStore.getState().setAudioFrequencies({ bass: 0, mid: 0, high: 0 });

    if (recognitionRef.current) {
      const rec = recognitionRef.current;
      recognitionRef.current = null;
      try {
        rec.stop();
      } catch {}
    }

    if (mediaRecorder.current && mediaRecorder.current.state !== 'inactive') {
      try {
        mediaRecorder.current.onstop = null;
        mediaRecorder.current.stop();
      } catch {}
    }

    if (mediaStreamRef.current) {
      mediaStreamRef.current.getTracks().forEach((t) => t.stop());
      mediaStreamRef.current = null;
    }

    if (ws.current) {
      try {
        ws.current.close();
      } catch {}
      ws.current = null;
    }

    chunks.current = [];
    recognizedTextRef.current = '';
    setIsRecording(false);
    setInterimTranscript('');
  }, [clearSilenceTimers]);

  const stopRecording = useCallback((): Promise<string> => {
    clearSilenceTimers();

    if (stoppingPromiseRef.current) {
      return stoppingPromiseRef.current;
    }

    isStoppingRef.current = true;
    isRecordingRef.current = false;

    const id = captureId.current;
    const stopPromise = new Promise<string>((resolve) => {
      // Clean up audio context and animation frame
      if (animationFrameId.current) {
        cancelAnimationFrame(animationFrameId.current);
        animationFrameId.current = null;
      }
      if (audioContext.current) {
        audioContext.current.close().catch(console.error);
        audioContext.current = null;
      }
      setAudioLevel(0);
      useJarvisStore.getState().setAudioAmplitude(0);
      useJarvisStore.getState().setAudioFrequencies({ bass: 0, mid: 0, high: 0 });

      if (recognitionRef.current) {
        const rec = recognitionRef.current;
        recognitionRef.current = null;
        try {
          rec.stop();
        } catch {}
      }

      const finish = async () => {
        if (id !== captureId.current) return resolve('');
        if (ws.current) {
          try {
            ws.current.close();
          } catch {}
          ws.current = null;
        }

        let finalText = webSpeechWorkingRef.current ? cleanTranscriptionText(recognizedTextRef.current) : '';

        // When using backend STT (e.g. Companion App / Tauri / Mobile where WebSpeech doesn't produce full text),
        // always transcribe the complete recorded audio blob so no words at the end or middle are lost.
        const shouldTranscribeFullAudio =
          chunks.current.length > 0 && (!webSpeechWorkingRef.current || !finalText);

        const review = wakeClip.current;
        if (review) {
          try {
            const file = await wakeWav(new Blob(chunks.current, { type: mimeTypeRef.current }));
            if (id === captureId.current) review(file);
          } catch {
            if (id === captureId.current) setError('Could not decode the wake recording.');
          }
          if (id !== captureId.current) return resolve('');
          wakeClip.current = null;
          setRecordingWake(false);
          finalText = '';
        } else if (shouldTranscribeFullAudio) {
          try {
            const activeMime = mimeTypeRef.current || 'audio/webm';
            const ext = activeMime.includes('mp4') ? 'mp4' : 'webm';
            const audioBlob = new Blob(chunks.current, { type: activeMime });
            if (audioBlob.size > 500) {
              const formData = new FormData();
              formData.append('file', audioBlob, `recording.${ext}`);
              const ctrl = new AbortController();
              transcribeRequest.current = ctrl;
              const res = await apiFetch<{ text: string }>('/api/voice/transcribe', {
                signal: ctrl.signal,
                method: 'POST',
                body: formData,
              });
              if (ctrl.signal.aborted || id !== captureId.current) return resolve('');
              if (!res.ok) setError(res.detail || 'Transcription failed.');
              if (res.ok) {
                const data = res.data;
                const cleaned = cleanTranscriptionText(data?.text || '');
                if (cleaned) {
                  finalText = cleaned;
                  recognizedTextRef.current = finalText;
                }
              }
            }
          } catch (err) {
            console.warn('Full audio STT error:', err);
          }
        }

        if (id !== captureId.current) return resolve('');
        transcribeRequest.current = null;

        chunks.current = [];
        setIsRecording(false);
        isRecordingRef.current = false;
        isStoppingRef.current = false;
        stoppingPromiseRef.current = null;
        wsBusyRef.current = false;
        setInterimTranscript('');
        setTranscript(finalText);

        if (optionsRef.current.onTranscription && finalText) {
          optionsRef.current.onTranscription(finalText, true);
        }

        resolve(finalText);
      };

      // MediaRecorder posts its final data and stop events asynchronously.
      // Never keep a physical mic open while waiting for either event.
      const stream = mediaStreamRef.current;
      mediaStreamRef.current = null;
      if (mediaRecorder.current && mediaRecorder.current.state !== 'inactive') {
        mediaRecorder.current.onstop = () => {
          finish();
        };
        try {
          mediaRecorder.current.stop();
        } catch {
          finish();
        } finally {
          stream?.getTracks().forEach((track) => track.stop());
        }
      } else {
        stream?.getTracks().forEach((track) => track.stop());
        finish();
      }
    });

    stoppingPromiseRef.current = stopPromise;
    return stopPromise;
  }, [clearSilenceTimers]);

  const triggerSilenceEnd = useCallback(async () => {
    clearSilenceTimers();
    if (!isRecordingRef.current || isStoppingRef.current) return;

    const currentText = cleanTranscriptionText(recognizedTextRef.current);
    if (!hasSpokenRef.current && !hasAudioSpeechRef.current && !currentText) {
      cancelRecording();
      return;
    }

    try {
      const finalText = await stopRecording();
      if (finalText && optionsRef.current.onSilence) {
        optionsRef.current.onSilence(finalText);
      }
    } catch (err) {
      console.warn('[useVoiceRecorder] Error ending voice input on silence:', err);
    }
  }, [clearSilenceTimers, cancelRecording, stopRecording]);

  const notifySpeechActivity = useCallback((isConfirmedSpeech: boolean = false) => {
    if (!isRecordingRef.current || isStoppingRef.current) return;

    lastSpeechTimeRef.current = Date.now();

    if (isConfirmedSpeech || recognizedTextRef.current.trim().length > 0) {
      hasSpokenRef.current = true;
      if (initialSilenceTimerRef.current) {
        clearTimeout(initialSilenceTimerRef.current);
        initialSilenceTimerRef.current = null;
      }
    }

    // Reset silence timer on active speech so we never cut off mid-sentence
    if (silenceTimerRef.current) {
      clearTimeout(silenceTimerRef.current);
      silenceTimerRef.current = null;
    }

    const autoStop = optionsRef.current.autoStopOnSilence !== false;
    if (hasSpokenRef.current && autoStop) {
      const silenceDuration = optionsRef.current.silenceDurationMs ?? 2200;
      silenceTimerRef.current = setTimeout(() => {
        triggerSilenceEnd();
      }, silenceDuration);
    }
  }, [triggerSilenceEnd]);

  const startRecording = useCallback(async (review?: (clip: File) => void) => {
    if (isRecordingRef.current || isStoppingRef.current) return;
    wakeClip.current = review ?? null;
    setRecordingWake(!!review);
    const id = ++captureId.current;
    clearSilenceTimers();
    isStoppingRef.current = false;
    stoppingPromiseRef.current = null;
    hasSpokenRef.current = false;
    hasAudioSpeechRef.current = false;
    webSpeechWorkingRef.current = false;
    wsBusyRef.current = false;
    lastSpeechTimeRef.current = Date.now();
    isRecordingRef.current = true;

    recognizedTextRef.current = '';
    setTranscript('');
    setInterimTranscript('');
    setError(null);

    // Initial timeout if user opens mic and never speaks
    const initialTimeout = optionsRef.current.initialSilenceTimeoutMs ?? 10000;
    initialSilenceTimerRef.current = setTimeout(() => {
      if (
        isRecordingRef.current &&
        !hasSpokenRef.current &&
        !hasAudioSpeechRef.current &&
        !recognizedTextRef.current.trim()
      ) {
        console.debug('[useVoiceRecorder] Initial timeout without speech.');
        cancelRecording();
      }
    }, initialTimeout);

    // Browser speech engines can upload audio to a third party. Require separate opt-in.
    const isTauriEnv =
      typeof window !== 'undefined' &&
      ('__TAURI_INTERNALS__' in window || '__TAURI__' in window);
    const SpeechRecognitionClass =
      !review && optionsRef.current.browserRecognition && !isTauriEnv &&
      ((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition);

    if (SpeechRecognitionClass) {
      try {
        const recognition = new SpeechRecognitionClass();
        recognition.continuous = true;
        recognition.interimResults = true;
        recognition.lang = 'en-US';

        recognition.onresult = (event: any) => {
          if (captureId.current !== id || !isRecordingRef.current) return;
          let interim = '';
          let final = '';

          for (let i = 0; i < event.results.length; ++i) {
            const res = event.results[i];
            if (res.isFinal) {
              final += res[0].transcript;
            } else {
              interim += res[0].transcript;
            }
          }

          const combined = cleanTranscriptionText(
            (final + (interim ? ' ' + interim : '')).trim()
          );
          if (!combined) return;

          webSpeechWorkingRef.current = true;
          hasAudioSpeechRef.current = true;
          recognizedTextRef.current = combined;
          setInterimTranscript(interim.trim());
          if (final.trim()) {
            setTranscript(cleanTranscriptionText(final));
          }

          if (optionsRef.current.onInterim) {
            optionsRef.current.onInterim(interim.trim());
          }

          if (optionsRef.current.onTranscription) {
            optionsRef.current.onTranscription(combined, !interim);
          }

          notifySpeechActivity(true);
        };

        recognition.onerror = (e: any) => {
          if (captureId.current !== id) return;
          const errCode = e?.error || '';
          if (
            errCode === 'network' ||
            errCode === 'not-allowed' ||
            errCode === 'service-not-allowed' ||
            errCode === 'audio-capture'
          ) {
            // Disable broken WebSpeech so backend STT handles everything cleanly
            webSpeechWorkingRef.current = false;
            recognitionRef.current = null;
            try {
              recognition.stop();
            } catch {}
          } else if (errCode !== 'no-speech' && errCode !== 'aborted') {
            console.warn('SpeechRecognition error:', errCode || e);
          }
        };

        recognition.onend = () => {
          if (captureId.current === id && isRecordingRef.current && !isStoppingRef.current && recognitionRef.current === recognition) {
            try {
              recognition.start();
            } catch {}
          }
        };

        recognition.start();
        recognitionRef.current = recognition;
      } catch (err) {
        console.warn('SpeechRecognition init failed, falling back to server STT:', err);
      }
    }

    // 2. MediaRecorder for live audio visualizer & backend neural STT
    try {
      const baseConstraints: MediaTrackConstraints = {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      };
      let stream: MediaStream;
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          audio: optionsRef.current.deviceId
            ? { ...baseConstraints, deviceId: { exact: optionsRef.current.deviceId } }
            : baseConstraints,
        });
      } catch (firstErr: any) {
        if (
          optionsRef.current.deviceId &&
          (firstErr?.name === 'OverconstrainedError' || firstErr?.name === 'NotFoundError')
        ) {
          stream = await navigator.mediaDevices.getUserMedia({ audio: baseConstraints });
        } else {
          throw firstErr;
        }
      }
      if (captureId.current !== id || !isRecordingRef.current) {
        stream.getTracks().forEach((track) => track.stop());
        return;
      }
      if (review && document.hidden) {
        stream.getTracks().forEach((track) => track.stop());
        cancelRecording();
        return;
      }
      mediaStreamRef.current = stream;
      if (review) {
        wakeTimer.current = window.setTimeout(() => {
          if (id === captureId.current) void stopRecording();
        }, 8000);
      }

      const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
        ? 'audio/webm;codecs=opus'
        : MediaRecorder.isTypeSupported('audio/webm')
        ? 'audio/webm'
        : 'audio/mp4';
      mimeTypeRef.current = mimeType;

      mediaRecorder.current = new MediaRecorder(stream, { mimeType });
      chunks.current = [];

      // Audio analysis for real-time waveform visualizer & accurate RMS voice detection
      try {
        const AudioContextClass = window.AudioContext || (window as any).webkitAudioContext;
        audioContext.current = new AudioContextClass();
        if (audioContext.current.state === 'suspended') {
          audioContext.current.resume().catch(() => {});
        }
        const analyser = audioContext.current.createAnalyser();
        const source = audioContext.current.createMediaStreamSource(stream);
        source.connect(analyser);
        analyser.fftSize = 256;
        const freqData = new Uint8Array(analyser.frequencyBinCount);
        const timeData = new Uint8Array(analyser.fftSize);
        let activeSpeechFrames = 0;

        const updateAmplitude = () => {
          if (!analyser || !isRecordingRef.current) return;

          analyser.getByteFrequencyData(freqData);
          let freqSum = 0;
          const third = Math.max(1, Math.floor(freqData.length / 3));
          let bassSum = 0;
          let midSum = 0;
          let highSum = 0;
          for (let i = 0; i < freqData.length; i++) {
            freqSum += freqData[i];
            if (i < third) bassSum += freqData[i];
            else if (i < third * 2) midSum += freqData[i];
            else highSum += freqData[i];
          }
          const freqNorm = Math.min(1, freqSum / freqData.length / 128);
          const bassNorm = Math.min(1, bassSum / (third * 255));
          const midNorm = Math.min(1, midSum / (third * 255));
          const highNorm = Math.min(1, highSum / (Math.max(1, freqData.length - third * 2) * 255));

          analyser.getByteTimeDomainData(timeData);
          let sumSquares = 0;
          for (let i = 0; i < timeData.length; i++) {
            const sample = (timeData[i] - 128) / 128;
            sumSquares += sample * sample;
          }
          const rms = Math.sqrt(sumSquares / timeData.length);
          const visualLevel = Math.min(1, Math.max(freqNorm, rms * 3.2));

          setAudioLevel(visualLevel);
          useJarvisStore.getState().setAudioAmplitude(visualLevel);
          useJarvisStore.getState().setAudioFrequencies({ bass: bassNorm, mid: midNorm, high: highNorm });

          const threshold = optionsRef.current.silenceThreshold ?? 0.018;

          if (rms > threshold || freqNorm > threshold * 1.4) {
            activeSpeechFrames += 1;
            if (activeSpeechFrames >= 3) {
              hasAudioSpeechRef.current = true;
            }
            // Sustained speech (~200ms) arms hasSpoken; once armed, any voice activity keeps resetting silence timer
            if (activeSpeechFrames >= 12 || (hasSpokenRef.current && activeSpeechFrames >= 2)) {
              notifySpeechActivity(true);
            }
          } else {
            activeSpeechFrames = 0;
          }

          animationFrameId.current = requestAnimationFrame(updateAmplitude);
        };

        updateAmplitude();
      } catch (err) {
        console.warn('Could not set up audio context for visualization:', err);
      }

      // Wake review never opens a streaming STT or browser speech connection.
      if (!review) {
        try {
          const base = await getBaseUrl();
          const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
          const host = base ? base.replace(/^http/, 'ws') : `${protocol}//${window.location.host}`;
          const ticket = await getWebSocketTicket('/api/voice/stream');
          if (captureId.current !== id || !isRecordingRef.current) return;
          const wsUrl = new URL(`${host}/api/voice/stream`);
          if (ticket) wsUrl.searchParams.set('ticket', ticket);
          const socket = new WebSocket(wsUrl.toString());
          ws.current = socket;

          socket.onmessage = (event) => {
            if (captureId.current !== id || !isRecordingRef.current) return;
            wsBusyRef.current = false;
            try {
              const data = JSON.parse(event.data);
              if (data.text !== undefined) {
                const text = cleanTranscriptionText(data.text);
                if (!text) return;

                // Update whenever local WebSpeech isn't actively driving transcription
                if (!webSpeechWorkingRef.current) {
                  recognizedTextRef.current = text;
                  setTranscript(text);
                  setInterimTranscript('');
                  if (optionsRef.current.onTranscription) {
                    optionsRef.current.onTranscription(text, false);
                  }
                  notifySpeechActivity(true);
                }
              }
            } catch (e) {
              console.error('Failed to parse STT websocket message', e);
            }
          };

          socket.onerror = () => {
            wsBusyRef.current = false;
            console.debug('STT WebSocket stream unavailable, will transcribe on stop.');
          };

          socket.onclose = () => {
            wsBusyRef.current = false;
          };
        } catch {
          // Full-clip transcription is still available after a streaming failure.
          wsBusyRef.current = false;
        }
      }

      if (captureId.current !== id || !isRecordingRef.current) return;
      const startedAt = performance.now();
      mediaRecorder.current.ondataavailable = (e) => {
        if (captureId.current !== id) return;
        if (performance.now() - startedAt > 120000) {
          cancelRecording();
          setError('Voice clip exceeded two minutes. Record a shorter command.');
          return;
        }
        if (e.data.size > 0) {
          chunks.current.push(e.data);
          // Only stream to backend STT after speech energy has been detected, and don't overlap requests
          if (
            hasAudioSpeechRef.current &&
            !isStoppingRef.current &&
            !webSpeechWorkingRef.current &&
            !wsBusyRef.current &&
            ws.current?.readyState === WebSocket.OPEN
          ) {
            const blob = new Blob(chunks.current, { type: mimeType });
            if (blob.size > 1000) {
              wsBusyRef.current = true;
              ws.current.send(blob);
            }
          }
        }
      };

      mediaRecorder.current.start(900); // 900ms chunks for live streaming
      setIsRecording(true);
      isRecordingRef.current = true;
      setError(null);
    } catch (err: any) {
      if (captureId.current !== id) return;
      cancelRecording();
      const rawMsg = String(err?.message || '');
      const isDenied =
        err?.name === 'NotAllowedError' ||
        err?.name === 'PermissionDeniedError' ||
        /permission denied/i.test(rawMsg);
      setError(
        isDenied
          ? 'Microphone permission denied. Check Windows Settings → Privacy & security → Microphone → "Let desktop apps access your microphone" (or grant mic access in your browser/device settings).'
          : rawMsg || 'Microphone access denied or not available.'
      );
      setIsRecording(false);
      isRecordingRef.current = false;
      clearSilenceTimers();
    }
  }, [clearSilenceTimers, cancelRecording, notifySpeechActivity, stopRecording]);

  useEffect(() => {
    if (!recordingWake) return;
    const hide = () => { if (document.hidden) cancelRecording(); };
    document.addEventListener('visibilitychange', hide);
    return () => document.removeEventListener('visibilitychange', hide);
  }, [recordingWake, cancelRecording]);

  useEffect(() => {
    return () => {
      captureId.current++;
      wakeClip.current = null;
      isRecordingRef.current = false;
      transcribeRequest.current?.abort();
      clearSilenceTimers();
      if (animationFrameId.current) {
        cancelAnimationFrame(animationFrameId.current);
      }
      if (audioContext.current) {
        audioContext.current.close().catch(() => {});
      }
      if (mediaStreamRef.current) {
        mediaStreamRef.current.getTracks().forEach((t) => t.stop());
      }
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch {}
      }
      if (ws.current) {
        try {
          ws.current.close();
        } catch {}
      }
    };
  }, [clearSilenceTimers]);

  return {
    isRecording,
    recordingWake,
    transcript,
    interimTranscript,
    fullTranscript: (transcript + ' ' + interimTranscript).trim(),
    audioLevel,
    startRecording,
    stopRecording,
    cancelRecording,
    error,
  };
}

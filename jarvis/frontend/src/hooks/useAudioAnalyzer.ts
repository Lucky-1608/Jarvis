import { useCallback, useEffect, useRef } from 'react';
import { useJarvisStore } from '../store/jarvisStore';

export function supportsOutputSelection() {
  return typeof AudioContext !== 'undefined' && 'sinkId' in AudioContext.prototype;
}

/**
 * Real Web Audio frequency & amplitude analyzer for microphone listening
 * and synthesized TTS audio playback. Drives the 3D Living AI Core smoothly.
 */
export function useAudioAnalyzer() {
  const setAudioAmplitude = useJarvisStore((s) => s.setAudioAmplitude);
  const setAudioFrequencies = useJarvisStore((s) => s.setAudioFrequencies);

  const ctxRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const rafRef = useRef<number>(0);
  const streamRef = useRef<MediaStream | null>(null);
  const sourceNodeRef = useRef<AudioNode | null>(null);

  const stop = useCallback(() => {
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = 0;
    }
    if (sourceNodeRef.current) {
      try {
        sourceNodeRef.current.disconnect();
      } catch {
        // ignore
      }
      sourceNodeRef.current = null;
    }
    analyserRef.current?.disconnect();
    analyserRef.current = null;
    if (ctxRef.current) {
      void ctxRef.current.close().catch(() => {});
      ctxRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setAudioAmplitude(0);
    setAudioFrequencies({ bass: 0, mid: 0, high: 0 });
  }, [setAudioAmplitude, setAudioFrequencies]);

  const startPump = useCallback(() => {
    const analyser = analyserRef.current;
    if (!analyser) return;
    const bins = new Uint8Array(analyser.frequencyBinCount);

    const tick = () => {
      if (!analyserRef.current) return;
      analyser.getByteFrequencyData(bins);
      const third = Math.max(1, Math.floor(bins.length / 3));
      let bass = 0;
      let mid = 0;
      let high = 0;
      for (let i = 0; i < third; i++) bass += bins[i];
      for (let i = third; i < third * 2; i++) mid += bins[i];
      for (let i = third * 2; i < bins.length; i++) high += bins[i];

      const bNorm = Math.min(1, bass / (third * 255));
      const mNorm = Math.min(1, mid / (third * 255));
      const hNorm = Math.min(1, high / (Math.max(1, bins.length - third * 2) * 255));
      const overall = Math.min(1, bNorm * 0.45 + mNorm * 0.4 + hNorm * 0.15);

      setAudioAmplitude(overall);
      setAudioFrequencies({ bass: bNorm, mid: mNorm, high: hNorm });
      rafRef.current = requestAnimationFrame(tick);
    };
    rafRef.current = requestAnimationFrame(tick);
  }, [setAudioAmplitude, setAudioFrequencies]);

  const attachMediaStream = useCallback(
    (stream: MediaStream) => {
      stop();
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (!AudioCtx) return;
      if (!ctxRef.current) ctxRef.current = new AudioCtx();
      const ctx = ctxRef.current;
      if (ctx.state === 'suspended') void ctx.resume();
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 128;
      analyser.smoothingTimeConstant = 0.78;
      const src = ctx.createMediaStreamSource(stream);
      src.connect(analyser);
      analyserRef.current = analyser;
      sourceNodeRef.current = src;
      streamRef.current = stream;
      startPump();
    },
    [startPump, stop]
  );

  const attachAudioElement = useCallback(
    (audioEl: HTMLAudioElement, sinkId: string, onRouteLost: () => void) => {
      stop();
      const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      if (sinkId && !supportsOutputSelection()) throw new Error('Cannot select audio output');
      if (!AudioCtx) return;
      // Web Audio owns the destination after createMediaElementSource. Route it
      // before connecting the source, including on the very first frame.
      const options: AudioContextOptions & { sinkId?: string } = sinkId ? { sinkId } : {};
      const ctx = new AudioCtx(options) as AudioContext & { readonly sinkId?: unknown };
      ctxRef.current = ctx;
      if (sinkId) {
        if (ctx.sinkId !== sinkId) throw new Error('Audio output unavailable');
        const fail = () => { if (ctxRef.current === ctx) onRouteLost(); };
        ctx.addEventListener('sinkchange', () => { if (ctx.sinkId !== sinkId) fail(); });
        ctx.addEventListener('error', fail);
      }
      if (ctx.state === 'suspended') void ctx.resume();
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 128;
      analyser.smoothingTimeConstant = 0.75;
      const src = ctx.createMediaElementSource(audioEl);
      src.connect(analyser);
      analyser.connect(ctx.destination);
      analyserRef.current = analyser;
      sourceNodeRef.current = src;
      startPump();
    },
    [startPump, stop]
  );

  useEffect(() => stop, [stop]);

  return { attachMediaStream, attachAudioElement, stop };
}

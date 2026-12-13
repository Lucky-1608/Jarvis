import { useEffect, useRef } from 'react';
import { useJarvisStore } from '../../store/jarvisStore';

const STATE_COLORS: Record<string, { primary: string; secondary: string; glow: string }> = {
  idle: { primary: '#38d2f4', secondary: '#7ab8f5', glow: 'rgba(56,210,244,0.28)' },
  listening: { primary: '#7be7ff', secondary: '#38d2f4', glow: 'rgba(123,231,255,0.38)' },
  transcribing: { primary: '#7ab8f5', secondary: '#9b8afb', glow: 'rgba(122,184,245,0.36)' },
  thinking: { primary: '#9b8afb', secondary: '#6c5ce7', glow: 'rgba(155,138,251,0.38)' },
  planning: { primary: '#a89afc', secondary: '#38d2f4', glow: 'rgba(168,154,252,0.36)' },
  researching: { primary: '#69c9d0', secondary: '#7ab8f5', glow: 'rgba(105,201,208,0.36)' },
  coding: { primary: '#38d2f4', secondary: '#4cc38a', glow: 'rgba(76,195,138,0.36)' },
  executing: { primary: '#7ab8f5', secondary: '#38d2f4', glow: 'rgba(122,184,245,0.42)' },
  desktop_typing: { primary: '#4cc38a', secondary: '#38d2f4', glow: 'rgba(76,195,138,0.42)' },
  speaking: { primary: '#38d2f4', secondary: '#9b8afb', glow: 'rgba(56,210,244,0.38)' },
  awaiting_approval: { primary: '#e5b567', secondary: '#d97706', glow: 'rgba(229,181,103,0.38)' },
  paused: { primary: '#97a3b6', secondary: '#687387', glow: 'rgba(151,163,182,0.22)' },
  success: { primary: '#4cc38a', secondary: '#38d2f4', glow: 'rgba(76,195,138,0.36)' },
  error: { primary: '#e56b7a', secondary: '#ef4444', glow: 'rgba(229,107,122,0.42)' },
  offline: { primary: '#525866', secondary: '#31394b', glow: 'rgba(82,88,102,0.18)' },
};

export function WebGLFallbackBlob() {
  const aiState = useJarvisStore((s) => s.aiState);
  const reducedMotion = useJarvisStore((s) => s.reducedMotion);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const animRef = useRef<number>(0);

  const colors = STATE_COLORS[aiState] ?? STATE_COLORS.idle;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const SIZE = 480;
    canvas.width = SIZE;
    canvas.height = SIZE;
    const cx = SIZE / 2;
    const cy = SIZE / 2;

    const drawFrame = (t: number) => {
      ctx.clearRect(0, 0, SIZE, SIZE);

      // Subtle atmospheric halo
      const halo = ctx.createRadialGradient(cx, cy, 24, cx, cy, 195);
      halo.addColorStop(0, colors.glow);
      halo.addColorStop(0.55, 'rgba(56, 210, 244, 0.05)');
      halo.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = halo;
      ctx.beginPath();
      ctx.arc(cx, cy, 195, 0, Math.PI * 2);
      ctx.fill();

      // Precision orbital rings
      for (let r = 0; r < 2; r++) {
        ctx.save();
        ctx.translate(cx, cy);
        ctx.rotate((r === 0 ? 1 : -1) * t * 0.15 + r * 0.8);
        ctx.strokeStyle = r === 0 ? 'rgba(237,242,248,0.14)' : 'rgba(56,210,244,0.22)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.ellipse(0, 0, 128 + r * 18, 108 + r * 12, 0, 0, Math.PI * 2);
        ctx.stroke();
        ctx.restore();
      }

      // Smooth liquid-glass sphere (96-segment smooth contour)
      const R = 96;
      const SEGMENTS = 96;
      const amp = reducedMotion ? 0 : 0.035;
      ctx.beginPath();
      for (let i = 0; i <= SEGMENTS; i++) {
        const theta = (i / SEGMENTS) * Math.PI * 2;
        const wave =
          Math.sin(theta * 3 + t * 1.1) * amp + Math.cos(theta * 5 - t * 0.8) * (amp * 0.5);
        const rad = R * (1 + wave);
        const x = cx + Math.cos(theta) * rad;
        const y = cy + Math.sin(theta) * rad;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.closePath();

      const bodyGrd = ctx.createRadialGradient(cx - 26, cy - 30, 8, cx, cy, R * 1.15);
      bodyGrd.addColorStop(0, '#edf2f8');
      bodyGrd.addColorStop(0.28, colors.primary);
      bodyGrd.addColorStop(0.75, colors.secondary);
      bodyGrd.addColorStop(1, 'rgba(8,10,14,0.85)');
      ctx.fillStyle = bodyGrd;
      ctx.fill();

      // Crisp Fresnel rim
      ctx.strokeStyle = 'rgba(237,242,248,0.45)';
      ctx.lineWidth = 1.5;
      ctx.stroke();
    };

    if (reducedMotion) {
      drawFrame(0);
      return;
    }

    let start = performance.now();
    const tick = (now: number) => {
      const elapsed = (now - start) / 1000;
      drawFrame(elapsed);
      animRef.current = requestAnimationFrame(tick);
    };
    animRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(animRef.current);
  }, [aiState, colors, reducedMotion]);

  return (
    <div className="relative flex items-center justify-center w-full h-full" aria-label={`Jarvis Core state: ${aiState}`}>
      <canvas
        ref={canvasRef}
        className="w-[240px] h-[240px] max-w-full max-h-full pointer-events-none"
      />
    </div>
  );
}

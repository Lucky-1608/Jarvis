import { lazy, Suspense, useCallback, useEffect, useRef, useState } from 'react';
import { useJarvisStore } from '../../store/jarvisStore';
import { AI_CORE_STATE_SPECS } from './coreStates';
import { WebGLErrorBoundary, webGLAvailable } from './WebGLErrorBoundary';
import { WebGLFallbackBlob } from './WebGLFallbackBlob';

const LivingCoreCanvas = lazy(() => import('./LivingCoreCanvas'));

export type CoreViewportMode = 'command' | 'voice' | 'compact';

export function LivingCoreViewport({
  scale,
  cameraZ,
  showBadge = true,
  mode = 'command',
  showFps = false,
  className = '',
}: {
  scale?: number;
  cameraZ?: number;
  showBadge?: boolean;
  mode?: CoreViewportMode;
  showFps?: boolean;
  className?: string;
}) {
  const [hasWebGL, setHasWebGL] = useState<boolean | null>(null);
  const [hidden, setHidden] = useState(() => document.hidden);
  const [adaptiveEco, setAdaptiveEco] = useState(false);
  const slowSamples = useRef(0);
  const onFps = useCallback((fps: number) => {
    if (document.hidden) return;
    if (showFps) setMeasuredFps(fps);
    slowSamples.current = fps < 32 ? slowSamples.current + 1 : 0;
    if (slowSamples.current >= 3) setAdaptiveEco(true);
  }, [showFps]);
  const [measuredFps, setMeasuredFps] = useState<number | null>(null);

  const aiState = useJarvisStore((s) => s.aiState);
  const reducedMotion = useJarvisStore((s) => s.reducedMotion);
  const lowPowerMode = useJarvisStore((s) => s.lowPowerMode);

  useEffect(() => {
    setHasWebGL(webGLAvailable());
    const onVis = () => setHidden(document.visibilityState === 'hidden');
    document.addEventListener('visibilitychange', onVis);
    return () => document.removeEventListener('visibilitychange', onVis);
  }, []);

  const sampling = Boolean(hasWebGL && !reducedMotion && !hidden && showFps);
  useEffect(() => {
    if (!sampling) {
      setMeasuredFps(null);
      slowSamples.current = 0;
      return;
    }
    if (measuredFps !== null) window.__JARVIS_CORE_FPS__ = measuredFps;
    return () => { delete window.__JARVIS_CORE_FPS__; };
  }, [sampling, measuredFps]);

  const spec = AI_CORE_STATE_SPECS[aiState] ?? AI_CORE_STATE_SPECS.idle;
  const isCompact = mode === 'compact';
  const resolvedScale = scale ?? (mode === 'voice' ? 1.06 : isCompact ? 0.85 : 1.0);
  const resolvedCameraZ = cameraZ ?? (mode === 'voice' ? 4.4 : isCompact ? 5.0 : 4.6);
  const eco = adaptiveEco || lowPowerMode;
  const maxDpr = eco || isCompact ? 1.0 : 1.5;

  return (
    <div
      data-core-mode={mode}
      data-core-state={aiState}
      data-core-renderer={hasWebGL && !reducedMotion ? 'webgl-5layer' : 'canvas-2d-fallback'}
      className={`relative w-full h-full flex items-center justify-center ${className}`}
    >
      {hasWebGL && !reducedMotion ? (
        <WebGLErrorBoundary onError={() => setHasWebGL(false)} fallback={<WebGLFallbackBlob />}>
          <Suspense fallback={<WebGLFallbackBlob />}>
            <LivingCoreCanvas
              scale={resolvedScale}
              cameraZ={resolvedCameraZ}
              maxDpr={maxDpr}
              hidden={hidden}
              lowPowerMode={eco}
              compact={isCompact}
              onFpsSample={onFps}
            />
          </Suspense>
        </WebGLErrorBoundary>
      ) : (
        <WebGLFallbackBlob />
      )}

      {showBadge && !isCompact && (
        <div className="pointer-events-none absolute bottom-3 left-1/2 -translate-x-1/2 flex items-center gap-2 px-3 py-1 rounded-full bg-[#101218]/80 border border-[#252936] backdrop-blur-md">
          <span
            className="w-2 h-2 rounded-full"
            style={{ backgroundColor: spec.primary, boxShadow: `0 0 8px ${spec.primary}` }}
          />
          <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-[#9ea5b3]">
            {spec.label}
          </span>
          {sampling && measuredFps !== null && (
            <span className="font-mono text-[10px] text-[#687387] border-l border-[#252936] pl-2 tabular-nums">
              {measuredFps} FPS{adaptiveEco ? ' · Auto Eco' : ''}
            </span>
          )}
        </div>
      )}
    </div>
  );
}

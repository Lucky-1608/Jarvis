import { lazy, Suspense, useEffect, useState } from 'react';
import { useJarvisStore } from '../../store/jarvisStore';
import { AI_CORE_STATE_SPECS } from './coreStates';
import { WebGLErrorBoundary, webGLAvailable } from './WebGLErrorBoundary';
import { WebGLFallbackBlob } from './WebGLFallbackBlob';

const LivingCoreCanvas = lazy(() => import('./LivingCoreCanvas'));

export function LivingCoreViewport({
  scale = 1.0,
  cameraZ = 4.6,
  showBadge = true,
  className = '',
}: {
  scale?: number;
  cameraZ?: number;
  showBadge?: boolean;
  className?: string;
}) {
  const [hasWebGL, setHasWebGL] = useState<boolean | null>(null);
  const [hidden, setHidden] = useState(false);

  const aiState = useJarvisStore((s) => s.aiState);
  const reducedMotion = useJarvisStore((s) => s.reducedMotion);
  const lowPowerMode = useJarvisStore((s) => s.lowPowerMode);

  useEffect(() => {
    setHasWebGL(webGLAvailable());
    const onVis = () => setHidden(document.visibilityState === 'hidden');
    document.addEventListener('visibilitychange', onVis);
    return () => document.removeEventListener('visibilitychange', onVis);
  }, []);

  const spec = AI_CORE_STATE_SPECS[aiState] ?? AI_CORE_STATE_SPECS.idle;
  const maxDpr = lowPowerMode ? 1.0 : 1.5;

  return (
    <div className={`relative w-full h-full flex items-center justify-center ${className}`}>
      {hasWebGL && !reducedMotion ? (
        <WebGLErrorBoundary fallback={<WebGLFallbackBlob />}>
          <Suspense fallback={<WebGLFallbackBlob />}>
            <LivingCoreCanvas
              scale={scale}
              cameraZ={cameraZ}
              maxDpr={maxDpr}
              hidden={hidden}
              lowPowerMode={lowPowerMode}
            />
          </Suspense>
        </WebGLErrorBoundary>
      ) : (
        <WebGLFallbackBlob />
      )}

      {showBadge && (
        <div className="pointer-events-none absolute bottom-3 left-1/2 -translate-x-1/2 flex items-center gap-2 px-3 py-1 rounded-full bg-[#101218]/80 border border-[#252936] backdrop-blur-md">
          <span
            className="w-2 h-2 rounded-full"
            style={{ backgroundColor: spec.primary, boxShadow: `0 0 8px ${spec.primary}` }}
          />
          <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-[#9ea5b3]">
            {spec.label}
          </span>
        </div>
      )}
    </div>
  );
}

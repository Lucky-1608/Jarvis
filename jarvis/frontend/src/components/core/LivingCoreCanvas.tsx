import { Canvas } from '@react-three/fiber';
import { Bloom, EffectComposer } from '@react-three/postprocessing';
import { useJarvisStore } from '../../store/jarvisStore';
import { JarvisCore3D } from './JarvisCore3D';
import { SentinelHologram3D } from './SentinelHologram3D';

export default function LivingCoreCanvas({
  scale,
  cameraZ,
  maxDpr,
  hidden,
  lowPowerMode,
  compact = false,
  onFpsSample,
}: {
  scale: number;
  cameraZ: number;
  maxDpr: number;
  hidden: boolean;
  lowPowerMode: boolean;
  compact?: boolean;
  onFpsSample?: (fps: number) => void;
}) {
  const hudLook = useJarvisStore((s) => s.hudLook);
  return (
    <Canvas
      dpr={[1, maxDpr]}
      frameloop={hidden ? 'never' : 'always'}
      camera={{ position: [0, 0, cameraZ], fov: 42 }}
      gl={{
        antialias: !lowPowerMode && !compact,
        alpha: true,
        powerPreference: lowPowerMode || compact ? 'low-power' : 'high-performance',
      }}
    >
      {hudLook === 'humanoid' ? (
        <SentinelHologram3D lowPowerMode={lowPowerMode} scale={scale} compact={compact} onFpsSample={onFpsSample} />
      ) : (
        <JarvisCore3D lowPowerMode={lowPowerMode} scale={scale} compact={compact} onFpsSample={onFpsSample} />
      )}
      {!lowPowerMode && !compact && (
        <EffectComposer multisampling={0}>
          <Bloom luminanceThreshold={0.34} luminanceSmoothing={0.88} intensity={0.68} mipmapBlur />
        </EffectComposer>
      )}
    </Canvas>
  );
}

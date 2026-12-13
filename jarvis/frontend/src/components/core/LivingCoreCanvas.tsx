import { Canvas } from '@react-three/fiber';
import { Bloom, EffectComposer } from '@react-three/postprocessing';
import { JarvisCore3D } from './JarvisCore3D';

export default function LivingCoreCanvas({
  scale,
  cameraZ,
  maxDpr,
  hidden,
  lowPowerMode,
}: {
  scale: number;
  cameraZ: number;
  maxDpr: number;
  hidden: boolean;
  lowPowerMode: boolean;
}) {
  return (
    <Canvas
      dpr={[1, maxDpr]}
      frameloop={hidden ? 'never' : 'always'}
      camera={{ position: [0, 0, cameraZ], fov: 42 }}
      gl={{ antialias: !lowPowerMode, powerPreference: lowPowerMode ? 'low-power' : 'high-performance' }}
    >
      <JarvisCore3D scale={scale} />
      {!lowPowerMode && (
        <EffectComposer multisampling={0}>
          <Bloom luminanceThreshold={0.28} luminanceSmoothing={0.85} intensity={0.85} mipmapBlur />
        </EffectComposer>
      )}
    </Canvas>
  );
}

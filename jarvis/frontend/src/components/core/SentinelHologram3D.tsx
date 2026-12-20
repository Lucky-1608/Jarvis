import { useEffect, useMemo, useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import * as THREE from 'three';
import { useJarvisStore } from '../../store/jarvisStore';
import { AI_CORE_STATE_SPECS } from './coreStates';
import { EFFORT_SPECS } from '../../lib/orbStates';

function createHologramPointCloud(count: number): THREE.BufferGeometry {
  const positions = new Float32Array(count * 3);
  for (let i = 0; i < count; i++) {
    const t = i / Math.max(1, count - 1);
    const angle = i * 2.3999632;
    let y: number;
    let radius: number;
    if (t < 0.32) {
      // Cranium & visor contour
      const local = t / 0.32;
      y = 0.65 + (local - 0.5) * 0.62;
      radius = Math.sin(local * Math.PI) * 0.36;
    } else if (t < 0.45) {
      // Neck collar
      const local = (t - 0.32) / 0.13;
      y = 0.34 - local * 0.16;
      radius = 0.16 + local * 0.06;
    } else {
      // Torso & armored shoulder silhouette
      const local = (t - 0.45) / 0.55;
      y = 0.18 - local * 1.15;
      radius = 0.54 * (1.0 - local * 0.35) + Math.cos(angle * 2.0) * 0.08 * (1.0 - local);
    }
    positions[i * 3] = Math.cos(angle) * radius;
    positions[i * 3 + 1] = y;
    positions[i * 3 + 2] = Math.sin(angle) * radius * 0.72;
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  return geo;
}

/**
 * Sentinel 3D Humanoid Hologram.
 * Reacts in real time to Jarvis's AIState, reasoning effort tier, and live
 * audio amplitude / frequency bands from both web and desktop tray sessions.
 */
export function SentinelHologram3D({
  scale = 1.0,
  lowPowerMode = false,
  compact = false,
  onFpsSample,
}: {
  scale?: number;
  lowPowerMode?: boolean;
  compact?: boolean;
  onFpsSample?: (fps: number) => void;
}) {
  const aiState = useJarvisStore((s) => s.aiState);
  const effort = useJarvisStore((s) => s.presenceEffort);
  const audioAmplitude = useJarvisStore((s) => s.audioAmplitude);
  const audioFreq = useJarvisStore((s) => s.audioFrequencies);

  const rootRef = useRef<THREE.Group>(null);
  const headRef = useRef<THREE.Group>(null);
  const ringARef = useRef<THREE.Mesh>(null);
  const ringBRef = useRef<THREE.Mesh>(null);
  const scanRingRef = useRef<THREE.Mesh>(null);
  const coreRef = useRef<THREE.Mesh>(null);
  const visorRef = useRef<THREE.Mesh>(null);

  const livePrimary = useRef(new THREE.Color(AI_CORE_STATE_SPECS.idle.primary));
  const liveSecondary = useRef(new THREE.Color(AI_CORE_STATE_SPECS.idle.secondary));
  const targetPrimary = useMemo(() => new THREE.Color(), []);
  const targetSecondary = useMemo(() => new THREE.Color(), []);
  const fpsFramesRef = useRef(0);
  const fpsElapsedRef = useRef(0);

  const pointCount = compact ? 550 : lowPowerMode ? 900 : 1800;

  const geos = useMemo(
    () => ({
      head: new THREE.IcosahedronGeometry(0.35, 2),
      visor: new THREE.TorusGeometry(0.24, 0.032, 12, 36, Math.PI * 0.78),
      torso: new THREE.CylinderGeometry(0.44, 0.28, 0.92, 12, 1, true),
      shoulderL: new THREE.OctahedronGeometry(0.18, 1),
      shoulderR: new THREE.OctahedronGeometry(0.18, 1),
      chestCore: new THREE.OctahedronGeometry(0.15, 2),
      ringA: new THREE.TorusGeometry(0.95, 0.014, 10, 64),
      ringB: new THREE.TorusGeometry(1.16, 0.01, 10, 64),
      scanRing: new THREE.RingGeometry(0.56, 0.61, 48),
      cloud: createHologramPointCloud(pointCount),
    }),
    [pointCount]
  );

  const mats = useMemo(
    () => ({
      wire: new THREE.MeshBasicMaterial({
        color: '#38d2f4',
        wireframe: true,
        transparent: true,
        opacity: 0.42,
      }),
      visor: new THREE.MeshBasicMaterial({
        color: '#7be7ff',
        transparent: true,
        opacity: 0.92,
      }),
      core: new THREE.MeshBasicMaterial({
        color: '#7be7ff',
        transparent: true,
        opacity: 0.9,
      }),
      ring: new THREE.MeshBasicMaterial({
        color: '#38d2f4',
        transparent: true,
        opacity: 0.5,
      }),
      scan: new THREE.MeshBasicMaterial({
        color: '#9b8afb',
        transparent: true,
        opacity: 0.45,
        side: THREE.DoubleSide,
      }),
      points: new THREE.PointsMaterial({
        color: '#38d2f4',
        size: compact ? 0.024 : 0.028,
        transparent: true,
        opacity: 0.78,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      }),
    }),
    [compact]
  );

  useEffect(() => {
    return () => {
      Object.values(geos).forEach((g) => g.dispose());
      Object.values(mats).forEach((m) => m.dispose());
    };
  }, [geos, mats]);

  useFrame((state, delta) => {
    const dt = Math.min(delta, 0.05);
    const t = state.clock.getElapsedTime();

    fpsFramesRef.current += 1;
    fpsElapsedRef.current += delta;
    if (fpsElapsedRef.current >= 0.75) {
      const fps = Math.round(fpsFramesRef.current / fpsElapsedRef.current);
      window.__JARVIS_CORE_FPS__ = fps;
      onFpsSample?.(fps);
      fpsFramesRef.current = 0;
      fpsElapsedRef.current = 0;
    }

    const spec = AI_CORE_STATE_SPECS[aiState] ?? AI_CORE_STATE_SPECS.idle;
    const eff = EFFORT_SPECS[effort] ?? EFFORT_SPECS.easy;
    const amp = Math.min(1, audioAmplitude);

    targetPrimary.set(spec.primary);
    targetSecondary.set(effort === 'hard' ? eff.accentHex : spec.secondary);
    livePrimary.current.lerp(targetPrimary, 0.08);
    liveSecondary.current.lerp(targetSecondary, 0.08);

    mats.wire.color.copy(livePrimary.current);
    mats.wire.opacity = THREE.MathUtils.lerp(mats.wire.opacity, 0.34 + spec.glow * 0.28, 0.1);
    mats.visor.color.copy(liveSecondary.current);
    mats.core.color.copy(livePrimary.current);
    mats.ring.color.copy(livePrimary.current);
    mats.scan.color.copy(liveSecondary.current);
    mats.points.color.copy(livePrimary.current);

    if (rootRef.current) {
      rootRef.current.position.y = Math.sin(t * 1.4 * eff.pulseMultiplier) * 0.05;
      rootRef.current.rotation.y = Math.sin(t * 0.35) * 0.24;
      const targetScale = scale * (0.94 + amp * 0.08 + audioFreq.bass * 0.03);
      rootRef.current.scale.setScalar(
        THREE.MathUtils.lerp(rootRef.current.scale.x, targetScale, 0.14)
      );
    }
    if (headRef.current) {
      headRef.current.rotation.y = Math.sin(t * 0.7) * 0.12;
      headRef.current.rotation.x = Math.sin(t * 0.5) * 0.05 - (aiState === 'listening' ? 0.08 : 0);
    }
    if (coreRef.current) {
      const pulse = 1.0 + Math.sin(t * 4.2 * eff.pulseMultiplier) * 0.12 + amp * 0.38;
      coreRef.current.scale.setScalar(pulse);
      coreRef.current.rotation.y += dt * (1.2 + spec.energy * 1.8) * eff.spinMultiplier;
    }
    if (visorRef.current) {
      const vScale = 1.0 + amp * 0.15 + audioFreq.mid * 0.1;
      visorRef.current.scale.set(vScale, 1.0 + amp * 0.25, 1.0);
    }
    if (ringARef.current) {
      ringARef.current.rotation.z += dt * (0.32 + spec.energy * 0.65) * eff.spinMultiplier;
      ringARef.current.rotation.x = Math.PI * 0.42 + Math.sin(t * 0.6) * 0.12;
    }
    if (ringBRef.current) {
      ringBRef.current.rotation.z -= dt * (0.22 + spec.energy * 0.45) * eff.spinMultiplier;
      ringBRef.current.rotation.y = t * 0.25;
    }
    if (scanRingRef.current) {
      scanRingRef.current.position.y = Math.sin(t * (1.2 + spec.energy * 1.4)) * 0.78;
      scanRingRef.current.rotation.x = Math.PI / 2;
    }
  });

  return (
    <group ref={rootRef} scale={scale}>
      {/* Holographic point-cloud humanoid silhouette */}
      <points geometry={geos.cloud} material={mats.points} />

      {/* Head + glowing visor */}
      <group ref={headRef} position={[0, 0.66, 0]}>
        <mesh geometry={geos.head} material={mats.wire} />
        <mesh
          ref={visorRef}
          geometry={geos.visor}
          material={mats.visor}
          position={[0, 0.02, 0.12]}
          rotation={[0, 0, Math.PI * 0.11]}
        />
      </group>

      {/* Armored holographic torso & shoulders */}
      <mesh geometry={geos.torso} material={mats.wire} position={[0, -0.26, 0]} />
      <mesh geometry={geos.shoulderL} material={mats.wire} position={[-0.56, 0.08, 0]} />
      <mesh geometry={geos.shoulderR} material={mats.wire} position={[0.56, 0.08, 0]} />

      {/* Chest arc-reactor core */}
      <mesh ref={coreRef} geometry={geos.chestCore} material={mats.core} position={[0, -0.08, 0.24]} />

      {/* Gyroscopic telemetry rings & vertical scan plane */}
      <mesh ref={ringARef} geometry={geos.ringA} material={mats.ring} />
      <mesh ref={ringBRef} geometry={geos.ringB} material={mats.ring} />
      <mesh ref={scanRingRef} geometry={geos.scanRing} material={mats.scan} />
    </group>
  );
}

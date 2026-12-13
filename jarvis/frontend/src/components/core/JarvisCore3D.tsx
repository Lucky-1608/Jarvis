import { useEffect, useMemo, useRef } from 'react';
import { useFrame, useThree } from '@react-three/fiber';
import * as THREE from 'three';
import { useJarvisStore } from '../../store/jarvisStore';
import {
  atmosphereFragmentShader,
  atmosphereVertexShader,
  energyCurrentFragmentShader,
  energyCurrentVertexShader,
  innerCoreFragmentShader,
  innerCoreVertexShader,
  liquidGlassFragmentShader,
  liquidGlassVertexShader,
  neuralParticleFragmentShader,
  neuralParticleVertexShader,
} from './shaders/livingCoreShaders';

import { AI_CORE_STATE_SPECS } from './coreStates';
export { AI_CORE_STATE_SPECS } from './coreStates';

function createFibonacciParticleGeometry(count: number): THREE.BufferGeometry {
  const positions = new Float32Array(count * 3);
  const seeds = new Float32Array(count);
  const layers = new Float32Array(count);
  const goldenAngle = Math.PI * (3 - Math.sqrt(5));

  for (let i = 0; i < count; i++) {
    const y = 1 - (i / Math.max(1, count - 1)) * 2;
    const r = Math.sqrt(Math.max(0, 1 - y * y));
    const theta = goldenAngle * i;
    positions[i * 3] = Math.cos(theta) * r;
    positions[i * 3 + 1] = y;
    positions[i * 3 + 2] = Math.sin(theta) * r;
    seeds[i] = (i * 0.6180339887) % 10.0;
    layers[i] = i % 3 === 0 ? 1.0 : 0.0;
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  geo.setAttribute('aSeed', new THREE.BufferAttribute(seeds, 1));
  geo.setAttribute('aLayer', new THREE.BufferAttribute(layers, 1));
  return geo;
}

declare global {
  interface Window {
    __JARVIS_CORE_FPS__?: number;
  }
}

export function JarvisCore3D({
  scale = 1.0,
  compact = false,
  onFpsSample,
}: {
  scale?: number;
  compact?: boolean;
  onFpsSample?: (fps: number) => void;
}) {
  const aiState = useJarvisStore((s) => s.aiState);
  const lowPowerMode = useJarvisStore((s) => s.lowPowerMode);
  const audioAmplitude = useJarvisStore((s) => s.audioAmplitude);
  const audioFreq = useJarvisStore((s) => s.audioFrequencies);
  const { gl } = useThree();

  const groupRef = useRef<THREE.Group>(null);
  const currentMeshRef = useRef<THREE.Mesh>(null);
  const primaryColor = useRef(new THREE.Color(AI_CORE_STATE_SPECS.idle.primary));
  const secondaryColor = useRef(new THREE.Color(AI_CORE_STATE_SPECS.idle.secondary));
  const targetPrimary = useMemo(() => new THREE.Color(), []);
  const targetSecondary = useMemo(() => new THREE.Color(), []);

  // Real FPS measurement accumulator (never fabricated)
  const fpsFramesRef = useRef(0);
  const fpsElapsedRef = useRef(0);

  const particleCount = compact ? 700 : lowPowerMode ? 1100 : 3000;
  const shellDetail = compact ? 2 : lowPowerMode ? 3 : 4;
  const innerDetail = compact ? 2 : lowPowerMode ? 2 : 3;

  // Geometries for all 5 layers
  const innerGeo = useMemo(() => new THREE.IcosahedronGeometry(1.0, innerDetail), [innerDetail]);
  const shellGeo = useMemo(() => new THREE.IcosahedronGeometry(1.0, shellDetail), [shellDetail]);
  const currentGeo = useMemo(() => new THREE.IcosahedronGeometry(1.0, innerDetail), [innerDetail]);
  const particleGeo = useMemo(() => createFibonacciParticleGeometry(particleCount), [particleCount]);
  const atmosphereGeo = useMemo(() => new THREE.IcosahedronGeometry(1.0, 2), []);

  // Layer 1: Organic energy core
  const innerMat = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader: innerCoreVertexShader,
        fragmentShader: innerCoreFragmentShader,
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        uniforms: {
          uTime: { value: 0 },
          uEnergy: { value: 0.22 },
          uAmplitude: { value: 0 },
          uBass: { value: 0 },
          uGlow: { value: 0.45 },
          uPrimaryColor: { value: new THREE.Color(AI_CORE_STATE_SPECS.idle.primary) },
          uSecondaryColor: { value: new THREE.Color(AI_CORE_STATE_SPECS.idle.secondary) },
        },
      }),
    []
  );

  // Layer 2: Translucent liquid-glass shell
  const glassMat = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader: liquidGlassVertexShader,
        fragmentShader: liquidGlassFragmentShader,
        transparent: true,
        depthWrite: false,
        blending: THREE.NormalBlending,
        uniforms: {
          uTime: { value: 0 },
          uEnergy: { value: 0.22 },
          uTurbulence: { value: 0.18 },
          uAmplitude: { value: 0 },
          uBass: { value: 0 },
          uMid: { value: 0 },
          uPrimaryColor: { value: new THREE.Color(AI_CORE_STATE_SPECS.idle.primary) },
          uSecondaryColor: { value: new THREE.Color(AI_CORE_STATE_SPECS.idle.secondary) },
          uGlow: { value: 0.45 },
        },
      }),
    []
  );

  // Layer 3: Internal energy currents (neural filaments)
  const currentMat = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader: energyCurrentVertexShader,
        fragmentShader: energyCurrentFragmentShader,
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        side: THREE.DoubleSide,
        uniforms: {
          uTime: { value: 0 },
          uEnergy: { value: 0.22 },
          uOrder: { value: 0.2 },
          uMid: { value: 0 },
          uPrimaryColor: { value: new THREE.Color(AI_CORE_STATE_SPECS.idle.primary) },
          uSecondaryColor: { value: new THREE.Color(AI_CORE_STATE_SPECS.idle.secondary) },
        },
      }),
    []
  );

  // Layer 4: Neural particle halo
  const particleMat = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader: neuralParticleVertexShader,
        fragmentShader: neuralParticleFragmentShader,
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
        uniforms: {
          uTime: { value: 0 },
          uEnergy: { value: 0.22 },
          uOrder: { value: 0.2 },
          uContraction: { value: 0.0 },
          uAmplitude: { value: 0 },
          uHigh: { value: 0 },
          uPixelRatio: { value: Math.min(gl.getPixelRatio(), lowPowerMode || compact ? 1.0 : 1.5) },
          uPrimaryColor: { value: new THREE.Color(AI_CORE_STATE_SPECS.idle.primary) },
          uSecondaryColor: { value: new THREE.Color(AI_CORE_STATE_SPECS.idle.secondary) },
        },
      }),
    [gl, lowPowerMode, compact]
  );

  // Layer 5: Atmospheric illumination corona
  const atmosphereMat = useMemo(
    () =>
      new THREE.ShaderMaterial({
        vertexShader: atmosphereVertexShader,
        fragmentShader: atmosphereFragmentShader,
        transparent: true,
        depthWrite: false,
        side: THREE.BackSide,
        blending: THREE.AdditiveBlending,
        uniforms: {
          uPrimaryColor: { value: new THREE.Color(AI_CORE_STATE_SPECS.idle.primary) },
          uSecondaryColor: { value: new THREE.Color(AI_CORE_STATE_SPECS.idle.secondary) },
          uGlow: { value: 0.45 },
          uAmplitude: { value: 0 },
        },
      }),
    []
  );

  // Explicit GPU resource disposal on unmount
  useEffect(() => {
    return () => {
      innerGeo.dispose();
      shellGeo.dispose();
      currentGeo.dispose();
      particleGeo.dispose();
      atmosphereGeo.dispose();
      innerMat.dispose();
      glassMat.dispose();
      currentMat.dispose();
      particleMat.dispose();
      atmosphereMat.dispose();
    };
  }, [
    innerGeo,
    shellGeo,
    currentGeo,
    particleGeo,
    atmosphereGeo,
    innerMat,
    glassMat,
    currentMat,
    particleMat,
    atmosphereMat,
  ]);

  useFrame(({ clock }, delta) => {
    const dt = Math.min(0.05, delta);
    const spec = AI_CORE_STATE_SPECS[aiState] ?? AI_CORE_STATE_SPECS.idle;
    targetPrimary.set(spec.primary);
    targetSecondary.set(spec.secondary);

    primaryColor.current.lerp(targetPrimary, 0.08);
    secondaryColor.current.lerp(targetSecondary, 0.08);

    const t = clock.getElapsedTime();
    const amp = Math.min(1, audioAmplitude);

    // Measure actual FPS every ~0.75s
    fpsFramesRef.current += 1;
    fpsElapsedRef.current += delta;
    if (fpsElapsedRef.current >= 0.75) {
      const measured = Math.round(fpsFramesRef.current / fpsElapsedRef.current);
      window.__JARVIS_CORE_FPS__ = measured;
      onFpsSample?.(measured);
      fpsFramesRef.current = 0;
      fpsElapsedRef.current = 0;
    }

    // Layer 1 uniforms
    innerMat.uniforms.uTime.value = t;
    innerMat.uniforms.uEnergy.value = THREE.MathUtils.lerp(innerMat.uniforms.uEnergy.value, spec.energy, 0.08);
    innerMat.uniforms.uAmplitude.value = THREE.MathUtils.lerp(innerMat.uniforms.uAmplitude.value, amp, 0.22);
    innerMat.uniforms.uBass.value = THREE.MathUtils.lerp(innerMat.uniforms.uBass.value, audioFreq.bass, 0.22);
    innerMat.uniforms.uGlow.value = THREE.MathUtils.lerp(innerMat.uniforms.uGlow.value, spec.glow, 0.08);
    innerMat.uniforms.uPrimaryColor.value.copy(primaryColor.current);
    innerMat.uniforms.uSecondaryColor.value.copy(secondaryColor.current);

    // Layer 2 uniforms
    glassMat.uniforms.uTime.value = t;
    glassMat.uniforms.uEnergy.value = THREE.MathUtils.lerp(glassMat.uniforms.uEnergy.value, spec.energy, 0.08);
    glassMat.uniforms.uTurbulence.value = THREE.MathUtils.lerp(glassMat.uniforms.uTurbulence.value, spec.turbulence, 0.08);
    glassMat.uniforms.uAmplitude.value = THREE.MathUtils.lerp(glassMat.uniforms.uAmplitude.value, amp, 0.2);
    glassMat.uniforms.uBass.value = THREE.MathUtils.lerp(glassMat.uniforms.uBass.value, audioFreq.bass, 0.2);
    glassMat.uniforms.uMid.value = THREE.MathUtils.lerp(glassMat.uniforms.uMid.value, audioFreq.mid, 0.2);
    glassMat.uniforms.uGlow.value = THREE.MathUtils.lerp(glassMat.uniforms.uGlow.value, spec.glow, 0.08);
    glassMat.uniforms.uPrimaryColor.value.copy(primaryColor.current);
    glassMat.uniforms.uSecondaryColor.value.copy(secondaryColor.current);

    // Layer 3 uniforms
    currentMat.uniforms.uTime.value = t;
    currentMat.uniforms.uEnergy.value = THREE.MathUtils.lerp(currentMat.uniforms.uEnergy.value, spec.energy, 0.08);
    currentMat.uniforms.uOrder.value = THREE.MathUtils.lerp(currentMat.uniforms.uOrder.value, spec.order, 0.08);
    currentMat.uniforms.uMid.value = THREE.MathUtils.lerp(currentMat.uniforms.uMid.value, audioFreq.mid, 0.2);
    currentMat.uniforms.uPrimaryColor.value.copy(primaryColor.current);
    currentMat.uniforms.uSecondaryColor.value.copy(secondaryColor.current);

    // Layer 4 uniforms
    particleMat.uniforms.uTime.value = t;
    particleMat.uniforms.uEnergy.value = THREE.MathUtils.lerp(particleMat.uniforms.uEnergy.value, spec.energy, 0.08);
    particleMat.uniforms.uOrder.value = THREE.MathUtils.lerp(particleMat.uniforms.uOrder.value, spec.order, 0.08);
    particleMat.uniforms.uContraction.value = THREE.MathUtils.lerp(particleMat.uniforms.uContraction.value, spec.contraction, 0.08);
    particleMat.uniforms.uAmplitude.value = THREE.MathUtils.lerp(particleMat.uniforms.uAmplitude.value, amp, 0.2);
    particleMat.uniforms.uHigh.value = THREE.MathUtils.lerp(particleMat.uniforms.uHigh.value, audioFreq.high, 0.22);
    particleMat.uniforms.uPrimaryColor.value.copy(primaryColor.current);
    particleMat.uniforms.uSecondaryColor.value.copy(secondaryColor.current);

    // Layer 5 uniforms
    atmosphereMat.uniforms.uPrimaryColor.value.copy(primaryColor.current);
    atmosphereMat.uniforms.uSecondaryColor.value.copy(secondaryColor.current);
    atmosphereMat.uniforms.uGlow.value = THREE.MathUtils.lerp(atmosphereMat.uniforms.uGlow.value, spec.glow, 0.08);
    atmosphereMat.uniforms.uAmplitude.value = THREE.MathUtils.lerp(atmosphereMat.uniforms.uAmplitude.value, amp, 0.2);

    if (currentMeshRef.current) {
      currentMeshRef.current.rotation.y -= dt * (0.18 + spec.energy * 0.42);
      currentMeshRef.current.rotation.z += dt * (0.08 + spec.energy * 0.16);
    }

    if (groupRef.current) {
      groupRef.current.rotation.y += dt * (0.12 + spec.energy * 0.32 + audioFreq.high * 0.25);
      groupRef.current.rotation.x = Math.sin(t * 0.28) * 0.07;
      const targetScale = scale * (1.0 + amp * 0.13 + audioFreq.bass * 0.04);
      groupRef.current.scale.setScalar(THREE.MathUtils.lerp(groupRef.current.scale.x, targetScale, 0.16));
    }
  });

  return (
    <group ref={groupRef} scale={scale}>
      {/* Layer 5: Atmospheric illumination corona */}
      <mesh geometry={atmosphereGeo} material={atmosphereMat} />
      {/* Layer 1: Organic plasma nucleus */}
      <mesh geometry={innerGeo} material={innerMat} />
      {/* Layer 3: Counter-rotating internal neural energy currents */}
      <mesh ref={currentMeshRef} geometry={currentGeo} material={currentMat} />
      {/* Layer 2: Translucent liquid-glass outer shell */}
      <mesh geometry={shellGeo} material={glassMat} />
      {/* Layer 4: Dual-shell neural particle halo */}
      <points geometry={particleGeo} material={particleMat} />
    </group>
  );
}

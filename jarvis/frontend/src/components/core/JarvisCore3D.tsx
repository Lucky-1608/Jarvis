import { useEffect, useMemo, useRef } from 'react';
import { useFrame, useThree } from '@react-three/fiber';
import * as THREE from 'three';
import { AIState, useJarvisStore } from '../../store/jarvisStore';
import {
  liquidGlassFragmentShader,
  liquidGlassVertexShader,
  neuralParticleFragmentShader,
  neuralParticleVertexShader,
} from './shaders/livingCoreShaders';

interface StateVisualSpec {
  primary: string;
  secondary: string;
  energy: number;
  turbulence: number;
  order: number;
  contraction: number;
  glow: number;
  label: string;
}

export const AI_CORE_STATE_SPECS: Record<AIState, StateVisualSpec> = {
  idle: { primary: '#5ed0f5', secondary: '#81b4e8', energy: 0.22, turbulence: 0.18, order: 0.2, contraction: 0.0, glow: 0.45, label: 'Ready' },
  listening: { primary: '#7be7ff', secondary: '#5ed0f5', energy: 0.52, turbulence: 0.35, order: 0.35, contraction: 0.28, glow: 0.68, label: 'Listening' },
  transcribing: { primary: '#81b4e8', secondary: '#9b8afb', energy: 0.65, turbulence: 0.42, order: 0.55, contraction: 0.15, glow: 0.72, label: 'Transcribing' },
  thinking: { primary: '#9b8afb', secondary: '#6c5ce7', energy: 0.78, turbulence: 0.56, order: 0.65, contraction: 0.2, glow: 0.85, label: 'Thinking' },
  planning: { primary: '#a89afc', secondary: '#5ed0f5', energy: 0.7, turbulence: 0.4, order: 0.88, contraction: 0.1, glow: 0.8, label: 'Planning' },
  researching: { primary: '#69c9d0', secondary: '#81b4e8', energy: 0.74, turbulence: 0.45, order: 0.75, contraction: 0.05, glow: 0.78, label: 'Researching' },
  coding: { primary: '#5ed0f5', secondary: '#68c998', energy: 0.82, turbulence: 0.38, order: 0.92, contraction: 0.08, glow: 0.84, label: 'Coding' },
  executing: { primary: '#81b4e8', secondary: '#5ed0f5', energy: 0.95, turbulence: 0.62, order: 0.8, contraction: -0.05, glow: 0.92, label: 'Executing' },
  desktop_typing: { primary: '#68c998', secondary: '#5ed0f5', energy: 0.86, turbulence: 0.34, order: 0.94, contraction: 0.04, glow: 0.86, label: 'Desktop Typing' },
  speaking: { primary: '#5ed0f5', secondary: '#9b8afb', energy: 0.72, turbulence: 0.48, order: 0.45, contraction: -0.1, glow: 0.82, label: 'Speaking' },
  awaiting_approval: { primary: '#e2b568', secondary: '#d97706', energy: 0.36, turbulence: 0.25, order: 0.95, contraction: 0.18, glow: 0.75, label: 'Awaiting Approval' },
  paused: { primary: '#9ea5b3', secondary: '#666d7d', energy: 0.08, turbulence: 0.08, order: 0.9, contraction: 0.22, glow: 0.28, label: 'Paused' },
  success: { primary: '#68c998', secondary: '#5ed0f5', energy: 0.45, turbulence: 0.22, order: 0.85, contraction: -0.06, glow: 0.88, label: 'Completed' },
  error: { primary: '#e47b83', secondary: '#ef4444', energy: 0.9, turbulence: 0.85, order: 0.15, contraction: 0.12, glow: 0.95, label: 'Attention Required' },
  offline: { primary: '#525866', secondary: '#343949', energy: 0.04, turbulence: 0.05, order: 0.5, contraction: 0.28, glow: 0.15, label: 'Offline' },
};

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

export function JarvisCore3D({ scale = 1.0 }: { scale?: number }) {
  const aiState = useJarvisStore((s) => s.aiState);
  const lowPowerMode = useJarvisStore((s) => s.lowPowerMode);
  const audioAmplitude = useJarvisStore((s) => s.audioAmplitude);
  const audioFreq = useJarvisStore((s) => s.audioFrequencies);
  const { gl } = useThree();

  const groupRef = useRef<THREE.Group>(null);
  const primaryColor = useRef(new THREE.Color(AI_CORE_STATE_SPECS.idle.primary));
  const secondaryColor = useRef(new THREE.Color(AI_CORE_STATE_SPECS.idle.secondary));
  const targetPrimary = useMemo(() => new THREE.Color(), []);
  const targetSecondary = useMemo(() => new THREE.Color(), []);

  const particleCount = lowPowerMode ? 1100 : 3200;
  const icosaDetail = lowPowerMode ? 3 : 4;

  const sphereGeo = useMemo(() => new THREE.IcosahedronGeometry(1.0, icosaDetail), [icosaDetail]);
  const particleGeo = useMemo(() => createFibonacciParticleGeometry(particleCount), [particleCount]);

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
          uPrimaryColor: { value: new THREE.Color(AI_CORE_STATE_SPECS.idle.primary) },
          uSecondaryColor: { value: new THREE.Color(AI_CORE_STATE_SPECS.idle.secondary) },
          uGlow: { value: 0.45 },
        },
      }),
    []
  );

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
          uPixelRatio: { value: Math.min(gl.getPixelRatio(), lowPowerMode ? 1.0 : 1.5) },
          uPrimaryColor: { value: new THREE.Color(AI_CORE_STATE_SPECS.idle.primary) },
          uSecondaryColor: { value: new THREE.Color(AI_CORE_STATE_SPECS.idle.secondary) },
        },
      }),
    [gl, lowPowerMode]
  );

  // Explicit GPU resource disposal on unmount
  useEffect(() => {
    return () => {
      sphereGeo.dispose();
      particleGeo.dispose();
      glassMat.dispose();
      particleMat.dispose();
    };
  }, [sphereGeo, particleGeo, glassMat, particleMat]);

  useFrame(({ clock }, delta) => {
    const dt = Math.min(0.05, delta);
    const spec = AI_CORE_STATE_SPECS[aiState] ?? AI_CORE_STATE_SPECS.idle;
    targetPrimary.set(spec.primary);
    targetSecondary.set(spec.secondary);

    primaryColor.current.lerp(targetPrimary, 0.08);
    secondaryColor.current.lerp(targetSecondary, 0.08);

    const t = clock.getElapsedTime();
    const amp = Math.min(1, audioAmplitude);

    glassMat.uniforms.uTime.value = t;
    glassMat.uniforms.uEnergy.value = THREE.MathUtils.lerp(glassMat.uniforms.uEnergy.value, spec.energy, 0.08);
    glassMat.uniforms.uTurbulence.value = THREE.MathUtils.lerp(glassMat.uniforms.uTurbulence.value, spec.turbulence, 0.08);
    glassMat.uniforms.uAmplitude.value = THREE.MathUtils.lerp(glassMat.uniforms.uAmplitude.value, amp, 0.2);
    glassMat.uniforms.uBass.value = THREE.MathUtils.lerp(glassMat.uniforms.uBass.value, audioFreq.bass, 0.2);
    glassMat.uniforms.uGlow.value = THREE.MathUtils.lerp(glassMat.uniforms.uGlow.value, spec.glow, 0.08);
    glassMat.uniforms.uPrimaryColor.value.copy(primaryColor.current);
    glassMat.uniforms.uSecondaryColor.value.copy(secondaryColor.current);

    particleMat.uniforms.uTime.value = t;
    particleMat.uniforms.uEnergy.value = THREE.MathUtils.lerp(particleMat.uniforms.uEnergy.value, spec.energy, 0.08);
    particleMat.uniforms.uOrder.value = THREE.MathUtils.lerp(particleMat.uniforms.uOrder.value, spec.order, 0.08);
    particleMat.uniforms.uContraction.value = THREE.MathUtils.lerp(particleMat.uniforms.uContraction.value, spec.contraction, 0.08);
    particleMat.uniforms.uAmplitude.value = THREE.MathUtils.lerp(particleMat.uniforms.uAmplitude.value, amp, 0.2);
    particleMat.uniforms.uPrimaryColor.value.copy(primaryColor.current);
    particleMat.uniforms.uSecondaryColor.value.copy(secondaryColor.current);

    if (groupRef.current) {
      groupRef.current.rotation.y += dt * (0.14 + spec.energy * 0.35 + audioFreq.high * 0.25);
      groupRef.current.rotation.x = Math.sin(t * 0.3) * 0.08;
      const targetScale = scale * (1.0 + amp * 0.12);
      groupRef.current.scale.setScalar(THREE.MathUtils.lerp(groupRef.current.scale.x, targetScale, 0.15));
    }
  });

  return (
    <group ref={groupRef} scale={scale}>
      <mesh geometry={sphereGeo} material={glassMat} />
      <points geometry={particleGeo} material={particleMat} />
    </group>
  );
}

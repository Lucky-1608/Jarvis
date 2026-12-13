/**
 * Jarvis Living AI Core — 5-Layer Ultra-Realistic GLSL Shader Suite
 *
 * Layer 1: Organic Energy Core (volumetric plasma nucleus)
 * Layer 2: Translucent Liquid-Glass Shell (Fresnel + chromatic refraction + specular lighting)
 * Layer 3: Internal Energy Currents (ridged-noise neural filaments inside the shell)
 * Layer 4: Neural Particle Halo (dual-shell Fibonacci GPU particles)
 * Layer 5: Atmospheric Illumination (volumetric BackSide corona)
 *
 * Optimized for Intel Core Ultra 7 integrated graphics & 16 GB RAM.
 */

const SIMPLEX_NOISE_GLSL = /* glsl */ `
vec3 mod289(vec3 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 mod289(vec4 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 permute(vec4 x){return mod289(((x*34.0)+1.0)*x);}
vec4 taylorInvSqrt(vec4 r){return 1.79284291400159-0.85373472095314*r;}

float snoise(vec3 v){
  const vec2 C=vec2(1.0/6.0,1.0/3.0);
  const vec4 D=vec4(0.0,0.5,1.0,2.0);
  vec3 i=floor(v+dot(v,C.yyy));
  vec3 x0=v-i+dot(i,C.xxx);
  vec3 g=step(x0.yzx,x0.xyz);
  vec3 l=1.0-g;
  vec3 i1=min(g.xyz,l.zxy);
  vec3 i2=max(g.xyz,l.zxy);
  vec3 x1=x0-i1+C.xxx;
  vec3 x2=x0-i2+C.yyy;
  vec3 x3=x0-D.yyy;
  i=mod289(i);
  vec4 p=permute(permute(permute(
    i.z+vec4(0.0,i1.z,i2.z,1.0))
    +i.y+vec4(0.0,i1.y,i2.y,1.0))
    +i.x+vec4(0.0,i1.x,i2.x,1.0));
  float n_=0.142857142857;
  vec3 ns=n_*D.wyz-D.xzx;
  vec4 j=p-49.0*floor(p*ns.z*ns.z);
  vec4 x_=floor(j*ns.z);
  vec4 y_=floor(j-7.0*x_);
  vec4 x=x_*ns.x+ns.yyyy;
  vec4 y=y_*ns.x+ns.yyyy;
  vec4 h=1.0-abs(x)-abs(y);
  vec4 b0=vec4(x.xy,y.xy);
  vec4 b1=vec4(x.zw,y.zw);
  vec4 s0=floor(b0)*2.0+1.0;
  vec4 s1=floor(b1)*2.0+1.0;
  vec4 sh=-step(h,vec4(0.0));
  vec4 a0=b0.xzyw+s0.xzyw*sh.xxyy;
  vec4 a1=b1.xzyw+s1.xzyw*sh.zzww;
  vec3 p0=vec3(a0.xy,h.x);
  vec3 p1=vec3(a0.zw,h.y);
  vec3 p2=vec3(a1.xy,h.z);
  vec3 p3=vec3(a1.zw,h.w);
  vec4 norm=taylorInvSqrt(vec4(dot(p0,p0),dot(p1,p1),dot(p2,p2),dot(p3,p3)));
  p0*=norm.x;p1*=norm.y;p2*=norm.z;p3*=norm.w;
  vec4 m=max(0.6-vec4(dot(x0,x0),dot(x1,x1),dot(x2,x2),dot(x3,x3)),0.0);
  m=m*m;
  return 42.0*dot(m*m,vec4(dot(p0,x0),dot(p1,x1),dot(p2,x2),dot(p3,x3)));
}
`;

// ── Layer 1: Organic Energy Core (Inner Plasma Nucleus) ──────────────────────

export const innerCoreVertexShader = /* glsl */ `
uniform float uTime;
uniform float uEnergy;
uniform float uAmplitude;
uniform float uBass;
varying vec3 vNormal;
varying vec3 vViewPos;
varying float vPulse;
${SIMPLEX_NOISE_GLSL}

void main(){
  float t = uTime * (0.35 + uEnergy * 0.7);
  float n = snoise(normal * 2.1 + vec3(t * 0.5, -t * 0.4, t * 0.35));
  float breath = sin(uTime * (1.2 + uEnergy * 1.4)) * 0.025;
  float disp = n * (0.06 + uEnergy * 0.06 + uBass * 0.11) + breath + uAmplitude * 0.07;
  vec3 p = position * (0.56 + disp);
  vPulse = 0.5 + 0.5 * n;
  vNormal = normalize(normalMatrix * normal);
  vec4 mv = modelViewMatrix * vec4(p, 1.0);
  vViewPos = -mv.xyz;
  gl_Position = projectionMatrix * mv;
}
`;

export const innerCoreFragmentShader = /* glsl */ `
uniform vec3 uPrimaryColor;
uniform vec3 uSecondaryColor;
uniform float uGlow;
uniform float uAmplitude;
varying vec3 vNormal;
varying vec3 vViewPos;
varying float vPulse;

void main(){
  vec3 N = normalize(vNormal);
  vec3 V = normalize(vViewPos);
  float center = pow(clamp(dot(N, V), 0.0, 1.0), 1.65);
  vec3 hotCore = mix(uPrimaryColor, vec3(0.94, 0.98, 1.0), center * 0.72);
  vec3 plasma = mix(uSecondaryColor * 0.65, hotCore, clamp(vPulse * 0.65 + center * 0.55, 0.0, 1.0));
  float intensity = (0.42 + uGlow * 0.55 + uAmplitude * 0.45) * (0.35 + center * 0.75);
  gl_FragColor = vec4(plasma * intensity, clamp(center * 0.85, 0.12, 0.92));
}
`;

// ── Layer 2: Translucent Liquid-Glass Shell ──────────────────────────────────

export const liquidGlassVertexShader = /* glsl */ `
uniform float uTime;
uniform float uEnergy;
uniform float uTurbulence;
uniform float uAmplitude;
uniform float uBass;
uniform float uMid;
varying vec3 vNormal;
varying vec3 vViewPos;
varying vec3 vWorldPos;
varying float vDisp;
${SIMPLEX_NOISE_GLSL}

float sampleDisp(vec3 dir){
  float t = uTime * (0.24 + uEnergy * 0.52);
  float lowFreq = snoise(dir * 1.42 + vec3(t * 0.42, -t * 0.28, t * 0.34));
  float midFreq = snoise(dir * 2.85 + vec3(-t * 0.65, t * 0.55, -t * 0.38));
  float highFreq = snoise(dir * 4.6 + vec3(t * 0.95, -t * 0.7, t * 0.6));
  float d = lowFreq * (0.095 + uTurbulence * 0.13)
          + midFreq * (0.032 + uMid * 0.075)
          + highFreq * (0.015 + uAmplitude * 0.065);
  d += sin(dir.y * 5.5 + uTime * (1.8 + uEnergy * 1.1)) * (uBass * 0.075);
  return d;
}

void main(){
  vec3 dir = normalize(position);
  float disp = sampleDisp(dir);

  // Finite-difference perturbed normal for realistic liquid-glass specular sheen
  float eps = 0.03;
  vec3 up = abs(dir.y) < 0.99 ? vec3(0.0, 1.0, 0.0) : vec3(1.0, 0.0, 0.0);
  vec3 tangent = normalize(cross(up, dir));
  vec3 bitangent = normalize(cross(dir, tangent));
  vec3 p0 = dir * (1.0 + disp);
  vec3 p1 = normalize(dir + tangent * eps) * (1.0 + sampleDisp(normalize(dir + tangent * eps)));
  vec3 p2 = normalize(dir + bitangent * eps) * (1.0 + sampleDisp(normalize(dir + bitangent * eps)));
  vec3 perturbedNormal = normalize(cross(p1 - p0, p2 - p0));
  if (dot(perturbedNormal, dir) < 0.0) perturbedNormal = -perturbedNormal;

  vDisp = disp;
  vNormal = normalize(normalMatrix * perturbedNormal);
  vec4 mv = modelViewMatrix * vec4(p0, 1.0);
  vViewPos = -mv.xyz;
  vWorldPos = p0;
  gl_Position = projectionMatrix * mv;
}
`;

export const liquidGlassFragmentShader = /* glsl */ `
uniform float uTime;
uniform vec3 uPrimaryColor;
uniform vec3 uSecondaryColor;
uniform float uGlow;
uniform float uAmplitude;
varying vec3 vNormal;
varying vec3 vViewPos;
varying vec3 vWorldPos;
varying float vDisp;

void main(){
  vec3 N = normalize(vNormal);
  vec3 V = normalize(vViewPos);
  float ndotv = clamp(dot(N, V), 0.0, 1.0);
  float fresnel = pow(1.0 - ndotv, 2.85);

  // Subtle chromatic edge dispersion across Fresnel grazing angle
  float fresnelR = pow(1.0 - clamp(ndotv + 0.025, 0.0, 1.0), 2.75);
  float fresnelB = pow(1.0 - clamp(ndotv - 0.025, 0.0, 1.0), 2.95);
  vec3 dispersion = vec3(fresnelR * 0.72, fresnel * 0.96, fresnelB * 1.12);

  // Key & rim studio lights (restrained cool-white & cyan reflections)
  vec3 L1 = normalize(vec3(0.65, 0.85, 0.75));
  vec3 L2 = normalize(vec3(-0.75, -0.4, 0.55));
  vec3 H1 = normalize(L1 + V);
  vec3 H2 = normalize(L2 + V);
  float specKey = pow(max(dot(N, H1), 0.0), 42.0) * 0.58;
  float specRim = pow(max(dot(N, H2), 0.0), 18.0) * 0.24;

  float internalWave = smoothstep(-0.32, 0.42, sin(vWorldPos.y * 3.4 + uTime * 1.15) * 0.45 + vDisp * 3.4);
  vec3 bodyCol = mix(vec3(0.03, 0.05, 0.09), uSecondaryColor * 0.34, 0.55);
  bodyCol = mix(bodyCol, uPrimaryColor * 0.52, internalWave * 0.65);

  vec3 rimCol = mix(uPrimaryColor, vec3(0.92, 0.96, 1.0), 0.48);
  vec3 color = bodyCol + rimCol * dispersion * (0.72 + uGlow * 0.38);
  color += vec3(0.92, 0.97, 1.0) * specKey + uPrimaryColor * specRim;
  color += uPrimaryColor * (0.06 + uAmplitude * 0.24) * (1.0 - fresnel * 0.55);

  float alpha = clamp(0.28 + fresnel * 0.64 + specKey * 0.25 + uAmplitude * 0.09, 0.24, 0.94);
  gl_FragColor = vec4(color, alpha);
}
`;

// ── Layer 3: Internal Energy Currents (Neural Filaments) ─────────────────────

export const energyCurrentVertexShader = /* glsl */ `
uniform float uTime;
uniform float uEnergy;
uniform float uMid;
varying vec3 vNormal;
varying vec3 vViewPos;
varying vec3 vDir;
${SIMPLEX_NOISE_GLSL}

void main(){
  vec3 dir = normalize(position);
  float t = uTime * (0.28 + uEnergy * 0.62);
  float wave = snoise(dir * 2.2 + vec3(-t * 0.55, t * 0.48, t * 0.32));
  float radius = 0.83 + wave * (0.06 + uMid * 0.07);
  vec3 p = dir * radius;
  vDir = dir;
  vNormal = normalize(normalMatrix * normal);
  vec4 mv = modelViewMatrix * vec4(p, 1.0);
  vViewPos = -mv.xyz;
  gl_Position = projectionMatrix * mv;
}
`;

export const energyCurrentFragmentShader = /* glsl */ `
uniform float uTime;
uniform float uEnergy;
uniform float uOrder;
uniform float uMid;
uniform vec3 uPrimaryColor;
uniform vec3 uSecondaryColor;
varying vec3 vNormal;
varying vec3 vViewPos;
varying vec3 vDir;
${SIMPLEX_NOISE_GLSL}

void main(){
  float t = uTime * (0.3 + uEnergy * 0.65);
  float n1 = snoise(vDir * 3.2 + vec3(t * 0.5, -t * 0.35, t * 0.4));
  float n2 = snoise(vDir * 5.8 + vec3(-t * 0.7, t * 0.55, -t * 0.45));
  float ridge1 = pow(clamp(1.0 - abs(n1), 0.0, 1.0), 4.2);
  float ridge2 = pow(clamp(1.0 - abs(n2), 0.0, 1.0), 5.0);
  float latBands = pow(0.5 + 0.5 * sin(vDir.y * 14.0 + uTime * 1.4), 6.0);

  float filament = mix(ridge1 * 0.85 + ridge2 * 0.55, (ridge1 + latBands) * 0.65, uOrder * 0.55);
  if (filament < 0.08) discard;

  vec3 N = normalize(vNormal);
  vec3 V = normalize(vViewPos);
  float viewFade = smoothstep(0.0, 0.55, abs(dot(N, V)));

  vec3 col = mix(uSecondaryColor, mix(uPrimaryColor, vec3(0.95, 0.98, 1.0), 0.35), clamp(ridge1, 0.0, 1.0));
  float alpha = filament * viewFade * (0.28 + uEnergy * 0.38 + uMid * 0.32);
  gl_FragColor = vec4(col * (0.9 + uEnergy * 0.4), clamp(alpha, 0.0, 0.72));
}
`;

// ── Layer 4: Neural Particle Halo (Dual-Shell Fibonacci) ─────────────────────

export const neuralParticleVertexShader = /* glsl */ `
uniform float uTime;
uniform float uEnergy;
uniform float uOrder;
uniform float uContraction;
uniform float uAmplitude;
uniform float uHigh;
uniform float uPixelRatio;
attribute float aSeed;
attribute float aLayer;
varying float vGlow;
varying float vLayer;
${SIMPLEX_NOISE_GLSL}

void main(){
  vec3 dir = normalize(position);
  float t = uTime * (0.09 + uEnergy * 0.25);
  float broad = snoise(dir * 1.2 + vec3(t * 0.55, t * 0.35, -t * 0.45));
  float fine = snoise(dir * 3.5 + vec3(-t, t * 0.7, t * 1.2) + aSeed);
  float organic = broad * 0.24 + fine * 0.07 * (1.0 + uEnergy);
  float bands = sin(dir.y * 16.0 + uTime * 0.65 * uEnergy) * 0.035;
  float disp = mix(organic, organic * 0.45 + bands, uOrder);
  disp += (uAmplitude * 0.34 + uHigh * 0.16) * (0.5 + 0.5 * fine);

  float radius = mix(1.52, 1.12, aLayer) * (1.0 - uContraction * 0.16) + disp * mix(1.0, 0.45, aLayer);
  vec3 p = dir * radius;
  vec4 mv = modelViewMatrix * vec4(p, 1.0);
  gl_Position = projectionMatrix * mv;
  float depth = clamp(1.0 - (-mv.z - 2.6) / 3.2, 0.0, 1.0);
  vGlow = depth * (0.55 + 0.45 * smoothstep(-0.3, 0.45, broad));
  vLayer = aLayer;
  gl_PointSize = (1.3 + depth * 2.0 + uAmplitude * 1.7 + uHigh * 0.9) * uPixelRatio * mix(1.0, 1.32, aLayer);
}
`;

export const neuralParticleFragmentShader = /* glsl */ `
uniform vec3 uPrimaryColor;
uniform vec3 uSecondaryColor;
varying float vGlow;
varying float vLayer;

void main(){
  vec2 c = gl_PointCoord - 0.5;
  float d = length(c);
  if (d > 0.5) discard;
  float soft = smoothstep(0.5, 0.0, d);
  vec3 base = mix(uSecondaryColor, uPrimaryColor, vLayer * 0.75 + (1.0 - vGlow) * 0.25);
  float alpha = soft * vGlow * mix(0.8, 0.5, vLayer);
  gl_FragColor = vec4(base, alpha);
}
`;

// ── Layer 5: Atmospheric Illumination (Volumetric Corona) ────────────────────

export const atmosphereVertexShader = /* glsl */ `
varying vec3 vNormal;
varying vec3 vViewPos;

void main(){
  vNormal = normalize(normalMatrix * normal);
  vec4 mv = modelViewMatrix * vec4(position * 1.48, 1.0);
  vViewPos = -mv.xyz;
  gl_Position = projectionMatrix * mv;
}
`;

export const atmosphereFragmentShader = /* glsl */ `
uniform vec3 uPrimaryColor;
uniform vec3 uSecondaryColor;
uniform float uGlow;
uniform float uAmplitude;
varying vec3 vNormal;
varying vec3 vViewPos;

void main(){
  vec3 N = normalize(vNormal);
  vec3 V = normalize(vViewPos);
  // BackSide normal points inward; rim intensity peaks near inner limb and fades outward
  float rim = clamp(0.68 - dot(-N, V), 0.0, 1.0);
  float halo = pow(rim, 3.2);
  vec3 col = mix(uSecondaryColor, uPrimaryColor, 0.65);
  float alpha = halo * (0.22 + uGlow * 0.28 + uAmplitude * 0.22);
  gl_FragColor = vec4(col, clamp(alpha, 0.0, 0.55));
}
`;

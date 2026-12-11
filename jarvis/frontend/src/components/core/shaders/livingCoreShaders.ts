/**
 * Jarvis Living AI Core — Liquid-Glass + Fresnel + Dual-Shell Neural Particle GLSL Shaders.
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

export const liquidGlassVertexShader = /* glsl */ `
uniform float uTime;
uniform float uEnergy;
uniform float uTurbulence;
uniform float uAmplitude;
uniform float uBass;
varying vec3 vNormal;
varying vec3 vViewPos;
varying vec3 vWorldPos;
varying float vDisp;
${SIMPLEX_NOISE_GLSL}

void main(){
  float t = uTime * (0.28 + uEnergy * 0.55);
  float lowFreq = snoise(normal * 1.45 + vec3(t * 0.45, -t * 0.3, t * 0.35));
  float highFreq = snoise(normal * 3.8 + vec3(-t * 0.9, t * 0.7, t * 0.5));
  float disp = (lowFreq * (0.11 + uTurbulence * 0.14)) + (highFreq * (0.03 + uAmplitude * 0.09));
  disp += sin(position.y * 6.0 + uTime * 2.2) * (uBass * 0.08);
  vec3 newPos = position + normal * disp;
  vDisp = disp;
  vNormal = normalize(normalMatrix * normal);
  vec4 mv = modelViewMatrix * vec4(newPos, 1.0);
  vViewPos = -mv.xyz;
  vWorldPos = newPos;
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
  float fresnel = pow(1.0 - ndotv, 2.75);

  float internalWave = smoothstep(-0.35, 0.45, sin(vWorldPos.y * 3.0 + uTime * 1.2) * 0.5 + vDisp * 3.0);
  vec3 coreCol = mix(uSecondaryColor * 0.38, uPrimaryColor, internalWave);
  vec3 rimCol = mix(uPrimaryColor, vec3(0.92, 0.96, 1.0), 0.45);

  vec3 color = mix(coreCol, rimCol, fresnel * (0.78 + uGlow * 0.35));
  color += uPrimaryColor * (0.12 + uAmplitude * 0.35) * (1.0 - fresnel * 0.5);

  float alpha = clamp(0.46 + fresnel * 0.52 + uAmplitude * 0.12, 0.38, 0.96);
  gl_FragColor = vec4(color, alpha);
}
`;

export const neuralParticleVertexShader = /* glsl */ `
uniform float uTime;
uniform float uEnergy;
uniform float uOrder;
uniform float uContraction;
uniform float uAmplitude;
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
  disp += uAmplitude * 0.38 * (0.5 + 0.5 * fine);

  float radius = mix(1.52, 1.12, aLayer) * (1.0 - uContraction * 0.16) + disp * mix(1.0, 0.45, aLayer);
  vec3 p = dir * radius;
  vec4 mv = modelViewMatrix * vec4(p, 1.0);
  gl_Position = projectionMatrix * mv;
  float depth = clamp(1.0 - (-mv.z - 2.6) / 3.2, 0.0, 1.0);
  vGlow = depth * (0.55 + 0.45 * smoothstep(-0.3, 0.45, broad));
  vLayer = aLayer;
  gl_PointSize = (1.35 + depth * 2.1 + uAmplitude * 1.8) * uPixelRatio * mix(1.0, 1.35, aLayer);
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
  float alpha = soft * vGlow * mix(0.82, 0.52, vLayer);
  gl_FragColor = vec4(base, alpha);
}
`;

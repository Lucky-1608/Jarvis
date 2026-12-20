/**
 * Jarvis OS — Sentinel & Neural Orb Presence State Mapping.
 *
 * Bridges live voice states (web sessions + desktop tray wake-word events)
 * and reasoning effort tiers ("easy" | "normal" | "hard") into reactive 3D
 * HUD animation parameters for both the neural orb and Sentinel hologram.
 */

import type { AIState } from '../store/jarvisStore';

export type HudLook = 'orb' | 'humanoid';
export type EffortLevel = 'easy' | 'normal' | 'hard';
export type PresenceVoiceState =
  | 'idle'
  | 'listening'
  | 'hearing'
  | 'thinking'
  | 'speaking'
  | 'error'
  | 'paused';

export interface PresenceSnapshot {
  look: HudLook;
  state: PresenceVoiceState | string;
  effort: EffortLevel;
  source?: string;
  updated_at?: number;
}

export interface EffortSpec {
  spinMultiplier: number;
  pulseMultiplier: number;
  glowMultiplier: number;
  accentHex: string;
}

export const EFFORT_SPECS: Record<EffortLevel, EffortSpec> = {
  easy: {
    spinMultiplier: 1.0,
    pulseMultiplier: 1.0,
    glowMultiplier: 1.0,
    accentHex: '#38d2f4',
  },
  normal: {
    spinMultiplier: 1.45,
    pulseMultiplier: 1.35,
    glowMultiplier: 1.18,
    accentHex: '#9b8afb',
  },
  hard: {
    spinMultiplier: 2.15,
    pulseMultiplier: 1.85,
    glowMultiplier: 1.4,
    accentHex: '#f59e0b',
  },
};

export function mapPresenceToAIState(state: string | undefined): AIState {
  switch ((state || '').toLowerCase()) {
    case 'listening':
    case 'hearing':
      return 'listening';
    case 'thinking':
    case 'processing':
      return 'thinking';
    case 'speaking':
      return 'speaking';
    case 'error':
      return 'error';
    case 'paused':
      return 'paused';
    default:
      return 'idle';
  }
}

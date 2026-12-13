import { AIState } from '../../store/jarvisStore';

export interface StateVisualSpec {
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
  idle: { primary: '#38d2f4', secondary: '#7ab8f5', energy: 0.22, turbulence: 0.18, order: 0.2, contraction: 0.0, glow: 0.45, label: 'Ready' },
  listening: { primary: '#7be7ff', secondary: '#38d2f4', energy: 0.52, turbulence: 0.35, order: 0.35, contraction: 0.28, glow: 0.68, label: 'Listening' },
  transcribing: { primary: '#7ab8f5', secondary: '#9b8afb', energy: 0.65, turbulence: 0.42, order: 0.55, contraction: 0.15, glow: 0.72, label: 'Transcribing' },
  thinking: { primary: '#9b8afb', secondary: '#6c5ce7', energy: 0.78, turbulence: 0.56, order: 0.65, contraction: 0.2, glow: 0.85, label: 'Thinking' },
  planning: { primary: '#a89afc', secondary: '#38d2f4', energy: 0.7, turbulence: 0.4, order: 0.88, contraction: 0.1, glow: 0.8, label: 'Planning' },
  researching: { primary: '#69c9d0', secondary: '#7ab8f5', energy: 0.74, turbulence: 0.45, order: 0.75, contraction: 0.05, glow: 0.78, label: 'Researching' },
  coding: { primary: '#38d2f4', secondary: '#4cc38a', energy: 0.82, turbulence: 0.38, order: 0.92, contraction: 0.08, glow: 0.84, label: 'Coding' },
  executing: { primary: '#7ab8f5', secondary: '#38d2f4', energy: 0.95, turbulence: 0.62, order: 0.8, contraction: -0.05, glow: 0.92, label: 'Executing' },
  desktop_typing: { primary: '#4cc38a', secondary: '#38d2f4', energy: 0.86, turbulence: 0.34, order: 0.94, contraction: 0.04, glow: 0.86, label: 'Desktop Typing' },
  speaking: { primary: '#38d2f4', secondary: '#9b8afb', energy: 0.72, turbulence: 0.48, order: 0.45, contraction: -0.1, glow: 0.82, label: 'Speaking' },
  awaiting_approval: { primary: '#e5b567', secondary: '#d97706', energy: 0.36, turbulence: 0.25, order: 0.95, contraction: 0.18, glow: 0.75, label: 'Awaiting Approval' },
  paused: { primary: '#97a3b6', secondary: '#687387', energy: 0.08, turbulence: 0.08, order: 0.9, contraction: 0.22, glow: 0.28, label: 'Paused' },
  success: { primary: '#4cc38a', secondary: '#38d2f4', energy: 0.45, turbulence: 0.22, order: 0.85, contraction: -0.06, glow: 0.88, label: 'Completed' },
  error: { primary: '#e56b7a', secondary: '#ef4444', energy: 0.9, turbulence: 0.85, order: 0.15, contraction: 0.12, glow: 0.95, label: 'Attention Required' },
  offline: { primary: '#525866', secondary: '#31394b', energy: 0.04, turbulence: 0.05, order: 0.5, contraction: 0.28, glow: 0.15, label: 'Offline' },
};

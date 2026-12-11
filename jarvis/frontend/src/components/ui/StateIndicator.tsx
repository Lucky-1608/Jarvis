import { motion, AnimatePresence } from 'framer-motion';
import { AIState, useJarvisStore } from '../../store/jarvisStore';

const stateLabels: Record<AIState, string> = {
  idle: 'SYSTEM STANDBY',
  listening: 'LISTENING',
  transcribing: 'TRANSCRIBING',
  thinking: 'ANALYZING',
  planning: 'PLANNING',
  researching: 'RESEARCHING',
  coding: 'CODING',
  executing: 'EXECUTING',
  desktop_typing: 'DESKTOP TYPING',
  awaiting_approval: 'AWAITING APPROVAL',
  paused: 'PAUSED',
  speaking: 'SYNTHESIZING',
  error: 'SYSTEM FAULT',
  success: 'TASK COMPLETE',
  offline: 'OFFLINE',
};

const stateColors: Record<AIState, string> = {
  idle: 'text-zinc-400 bg-zinc-900/50 border-zinc-800',
  listening: 'text-[var(--accent-cyan)] bg-[rgba(94,208,245,0.1)] border-[rgba(94,208,245,0.3)]',
  transcribing: 'text-[#81b4e8] bg-[#81b4e8]/10 border-[#81b4e8]/30',
  thinking: 'text-[var(--accent-violet)] bg-[rgba(155,138,251,0.1)] border-[rgba(155,138,251,0.3)]',
  planning: 'text-[var(--accent-violet)] bg-violet-500/10 border-violet-500/30',
  researching: 'text-teal-300 bg-teal-500/10 border-teal-500/30',
  coding: 'text-emerald-300 bg-emerald-500/10 border-emerald-500/30',
  executing: 'text-white bg-white/10 border-white/30',
  desktop_typing: 'text-emerald-300 bg-emerald-500/10 border-emerald-500/30',
  awaiting_approval: 'text-[var(--accent-gold)] bg-amber-500/10 border-amber-500/30',
  paused: 'text-zinc-400 bg-zinc-800/40 border-zinc-700',
  speaking: 'text-[var(--accent-cyan)] bg-[rgba(94,208,245,0.1)] border-[rgba(94,208,245,0.3)]',
  error: 'text-red-400 bg-red-500/10 border-red-500/30',
  success: 'text-emerald-300 bg-emerald-500/10 border-emerald-500/30',
  offline: 'text-zinc-500 bg-zinc-900/60 border-zinc-800',
};

export function StateIndicator() {
  const aiState = useJarvisStore((s) => s.aiState);

  return (
    <motion.div 
      initial={{ y: -20, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      transition={{ type: 'spring', stiffness: 100, damping: 20, delay: 0.3 }}
      className="absolute top-24 left-1/2 -translate-x-1/2 z-20 flex flex-col items-center gap-2 pointer-events-none"
    >
      <div className={`px-4 py-1.5 rounded-full border backdrop-blur-md transition-all duration-500 flex items-center gap-2 ${stateColors[aiState]}`}>
        {aiState !== 'idle' && aiState !== 'error' && aiState !== 'success' && (
          <div className="flex gap-1">
            {[0, 1, 2].map((i) => (
              <motion.div
                key={i}
                className="w-1 h-1 rounded-full bg-current"
                animate={{
                  scale: [1, 1.5, 1],
                  opacity: [0.5, 1, 0.5]
                }}
                transition={{
                  duration: 1,
                  repeat: Infinity,
                  delay: i * 0.2
                }}
              />
            ))}
          </div>
        )}
        <AnimatePresence mode="wait">
          <motion.span
            key={aiState}
            initial={{ opacity: 0, y: 5 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -5 }}
            className="text-xs font-bold tracking-[0.2em]"
          >
            {stateLabels[aiState]}
          </motion.span>
        </AnimatePresence>
      </div>
      
      {/* Subtle JARVIS wordmark at the very top, part of the main stage, not the pill */}
    </motion.div>
  );
}

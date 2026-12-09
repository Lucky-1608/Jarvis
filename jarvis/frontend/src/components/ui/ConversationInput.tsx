import { useState, useEffect, useRef, useCallback } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { Mic, Paperclip, Send, Square, X, File as FileIcon, Volume2, VolumeX } from 'lucide-react';
import { useJarvisStore } from '../../store/jarvisStore';
import { apiFetch } from '../../lib/api';
import { useVoiceRecorder } from '../../hooks/useVoiceRecorder';
import { useToast } from '../../hooks/use-toast';

export function ConversationInput() {
  const [value, setValue] = useState('');
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [reviewPlan, setReviewPlan] = useState(false);
  const [voiceOutput, setVoiceOutput] = useState(() => {
    try {
      return localStorage.getItem('JARVIS_VOICE_OUTPUT') === 'true';
    } catch {
      return false;
    }
  });
  const fileInputRef = useRef<HTMLInputElement>(null);
  
  const setAIState = useJarvisStore((s) => s.setAIState);
  const aiState = useJarvisStore((s) => s.aiState);
  const { toast } = useToast();
  
  // Track if we should auto-send after recording stops
  const shouldAutoSend = useRef(false);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      setSelectedFiles(prev => [...prev, ...Array.from(e.target.files!)]);
    }
    // reset input so same file can be selected again
    e.target.value = '';
  };

  const removeFile = (idx: number) => {
    setSelectedFiles(prev => prev.filter((_, i) => i !== idx));
  };

  const handleSend = useCallback(async (textToSend: string = value, isVoiceInteraction: boolean = false) => {
    let finalMessage = textToSend.trim();
    if (!finalMessage && selectedFiles.length === 0) return;

    let userDisplayMessage = finalMessage;
    if (selectedFiles.length > 0) {
      userDisplayMessage += `\n\n[Attached ${selectedFiles.length} file(s)]`;
      
      const fileContents = await Promise.all(selectedFiles.map(async (file) => {
        return new Promise<string>((resolve) => {
          const reader = new FileReader();
          reader.onload = (e) => {
            const content = e.target?.result as string;
            resolve(`\n\n--- File: ${file.name} ---\n${content}\n--- End of ${file.name} ---`);
          };
          reader.onerror = () => resolve(`\n\n--- File: ${file.name} (Could not read) ---`);
          
          if (!file.type.startsWith('text/') && !/\.(txt|md|csv|json|log)$/i.test(file.name)) {
            reader.readAsDataURL(file);
          } else {
            reader.readAsText(file);
          }
        });
      }));
      finalMessage += fileContents.join('');
    }

    if (!finalMessage.trim()) return;

    setValue('');
    setSelectedFiles([]);
    const store = useJarvisStore.getState();
    const correlationId = Array.from(crypto.getRandomValues(new Uint8Array(16)),
      byte => byte.toString(16).padStart(2, '0')).join('');
    store.beginCommand(correlationId);
    store.addMessage(userDisplayMessage, true);
    store.addLog({ message: `User command received${selectedFiles.length > 0 ? ` with ${selectedFiles.length} files` : ''}.` });

    const channel = isVoiceInteraction ? 'voice' : '__TAURI_INTERNALS__' in window ? 'desktop' :
      'Capacitor' in window ? 'mobile' : 'web';
    const result = await apiFetch<{ content: string; plan?: { id: string; status: string } }>('/api/chat', {
      method: 'POST',
      headers: { 'X-Correlation-ID': correlationId },
      body: JSON.stringify({ message: finalMessage, channel, review_plan: reviewPlan })
    });
    store.finishCommand(correlationId);

    if (result.ok && result.data.content) {
      if (result.data.plan) store.showWorkflow(result.data.plan.id);
      setAIState(result.data.plan?.status === 'awaiting_approval' ? 'awaiting_approval' :
        result.data.plan?.status === 'failed' ? 'error' : 'idle');
      store.addMessage(result.data.content, false);
      
      // Voice output strictly when the input is voice (or override enabled)
      if (isVoiceInteraction || voiceOutput) {
        store.addLog({ message: 'Synthesizing voice response...' });
        try {
          const ttsResult = await apiFetch<{ audio_base64: string; format: string }>('/api/voice/speak', {
            method: 'POST',
            body: JSON.stringify({ text: result.data.content, voice: 'en-US-GuyNeural' })
          });
          if (ttsResult.ok && ttsResult.data.audio_base64) {
            const format = ttsResult.data.format || 'mp3';
            const mime = (format === 'mp3' || format === 'mpeg') ? 'audio/mpeg' : `audio/${format}`;
            const audio = new Audio(`data:${mime};base64,${ttsResult.data.audio_base64}`);
            audio.onplaying = () => setAIState('speaking');
            audio.onended = () => setAIState(result.data.plan?.status === 'awaiting_approval' ? 'awaiting_approval' : 'idle');
            audio.play().catch(e => {
              console.warn("Audio play blocked, using SpeechSynthesis fallback:", e);
              if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
                const utterance = new SpeechSynthesisUtterance(result.data.content);
                window.speechSynthesis.speak(utterance);
              }
            });
          } else if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
            const utterance = new SpeechSynthesisUtterance(result.data.content);
            window.speechSynthesis.speak(utterance);
          }
        } catch (e) {
          console.warn("TTS fetch failed, using SpeechSynthesis fallback:", e);
          if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
            const utterance = new SpeechSynthesisUtterance(result.data.content);
            window.speechSynthesis.speak(utterance);
          }
        }
      }

      if (store.aiState === 'error') {
        setAIState('idle');
      }
    } else if (!result.ok) {
      setAIState('idle');

      let userMessage: string;
      let logMessage: string;
      let logType: 'warning' | 'error' = 'error';
      let toastTitle: string;

      if (result.status === 0) {
        // Network error — backend is completely unreachable
        userMessage = 'Unable to reach the backend server. Please ensure it is running and try again.';
        logMessage = 'Backend not reachable — connection failed.';
        logType = 'warning';
        toastTitle = 'Server Connection Failed';
      } else if (result.status === 401) {
        userMessage = 'AI provider authentication failed. Please check your API key configuration in the .env file.';
        logMessage = `Authentication error: ${result.detail}`;
        toastTitle = 'Authentication Error';
      } else if (result.status === 429) {
        userMessage = 'All AI providers are currently rate-limited. Please wait a moment before trying again.';
        logMessage = `Rate limited: ${result.detail}`;
        logType = 'warning';
        toastTitle = 'Rate Limit Exceeded';
      } else if (result.status === 502) {
        userMessage = 'Could not connect to any AI provider. Please check your network and provider settings.';
        logMessage = `Provider connection failed: ${result.detail}`;
        toastTitle = 'AI Provider Unreachable';
      } else if (result.status === 503) {
        userMessage = 'No AI provider is configured. Please set up a provider and API key in your .env file.';
        logMessage = `No provider configured: ${result.detail}`;
        toastTitle = 'Provider Not Configured';
      } else if (result.status === 504) {
        userMessage = 'The AI provider took too long to respond. Please try again.';
        logMessage = `Provider timeout: ${result.detail}`;
        toastTitle = 'Request Timeout';
      } else if (result.status >= 500) {
        userMessage = `An internal error occurred: ${result.detail || 'Unknown server error'}`;
        logMessage = `Server error ${result.status}: ${result.detail}`;
        toastTitle = 'Server Error';
      } else {
        userMessage = `Request failed: ${result.detail || 'Unknown error'}`;
        logMessage = `API error ${result.status}: ${result.detail}`;
        toastTitle = 'Request Error';
      }

      store.addMessage(userMessage, false);
      store.addLog({ message: logMessage, type: logType });
      toast({
        title: toastTitle,
        description: userMessage,
        variant: 'destructive',
      });
    }
  }, [value, selectedFiles, setAIState, voiceOutput, reviewPlan, toast]);

  const initialTextRef = useRef('');
  const wasVoiceInputRef = useRef(false);
  const handleSendRef = useRef(handleSend);
  handleSendRef.current = handleSend;
  const isSubmittingVoiceRef = useRef(false);

  const submitVoiceInput = useCallback((finalText: string) => {
    if (isSubmittingVoiceRef.current) return;
    const fullVal = (initialTextRef.current ? initialTextRef.current + ' ' : '') + (finalText || '');
    const textToSend = fullVal.trim();
    if (textToSend || selectedFiles.length > 0) {
      isSubmittingVoiceRef.current = true;
      setValue(textToSend);
      handleSendRef.current(textToSend, true);
      wasVoiceInputRef.current = false;
      setTimeout(() => {
        isSubmittingVoiceRef.current = false;
      }, 500);
    } else {
      setValue(initialTextRef.current);
    }
  }, [selectedFiles.length]);

  const { isRecording, startRecording, stopRecording, error } = useVoiceRecorder({
    autoStopOnSilence: true,
    silenceDurationMs: 2200,
    onTranscription: (text: string) => {
      const finalVal = (initialTextRef.current ? initialTextRef.current + ' ' : '') + text;
      setValue(finalVal);
      wasVoiceInputRef.current = true;
    },
    onSilence: (finalText: string) => {
      submitVoiceInput(finalText);
    },
  });

  useEffect(() => {
    if (error) {
      toast({
        title: "Voice Error",
        description: error,
        variant: "destructive"
      });
      if (useJarvisStore.getState().aiState === 'listening') {
        setAIState('idle');
      }
      if (isRecording) {
        stopRecording();
      }
    }
  }, [error, toast, isRecording, stopRecording, setAIState]);

  useEffect(() => {
    if (isRecording && !error && aiState !== 'listening') {
      setAIState('listening');
    } else if (!isRecording && aiState === 'listening') {
      // It will quickly transition to 'thinking' if auto-sending, otherwise idle
      setAIState('idle');
    }
  }, [isRecording, error, aiState, setAIState]);

  const toggleRecording = async () => {
    if (isRecording) {
      wasVoiceInputRef.current = true;
      const spoken = await stopRecording();
      submitVoiceInput(spoken);
    } else {
      initialTextRef.current = value;
      isSubmittingVoiceRef.current = false;
      await startRecording();
    }
  };
  const isGenerating = ['thinking', 'planning', 'executing', 'listening'].includes(aiState);

  return (
    <motion.div 
      initial={{ y: 50, opacity: 0 }}
      animate={{ y: 0, opacity: 1 }}
      transition={{ type: 'spring', stiffness: 100, damping: 20, delay: 0.4 }}
      className="absolute bottom-12 left-1/2 -translate-x-1/2 w-full max-w-2xl px-4 z-20"
    >
      <div className="relative group">
        
        {/* Selected Files Row */}
        <AnimatePresence>
          {selectedFiles.length > 0 && (
            <motion.div 
              initial={{ opacity: 0, y: 10, height: 0 }}
              animate={{ opacity: 1, y: 0, height: 'auto' }}
              exit={{ opacity: 0, y: 10, height: 0 }}
              className="absolute bottom-full left-0 mb-3 flex flex-wrap gap-2 w-full"
            >
              {selectedFiles.map((file, idx) => (
                <div key={idx} className="flex items-center gap-1.5 bg-[rgba(10,15,30,0.8)] backdrop-blur-xl border border-[rgba(255,255,255,0.1)] px-3 py-1.5 rounded-lg shadow-xl">
                  <FileIcon size={12} className="text-[var(--accent-cyan)]" />
                  <span className="text-xs text-zinc-300 max-w-[150px] truncate">{file.name}</span>
                  <button 
                    onClick={() => removeFile(idx)}
                    className="ml-1 text-zinc-500 hover:text-red-400 transition-colors"
                  >
                    <X size={12} />
                  </button>
                </div>
              ))}
            </motion.div>
          )}
        </AnimatePresence>

        {/* Animated border glow */}
        <div className={`absolute -inset-0.5 rounded-2xl blur-md opacity-20 group-hover:opacity-40 transition duration-1000 group-hover:duration-200 ${isGenerating || isRecording ? 'bg-gradient-to-r from-[var(--accent-cyan)] via-[var(--accent-violet)] to-[var(--accent-cyan)] animate-pulse' : 'bg-[var(--accent-cyan)]'}`} />
        
        <div className="relative flex items-center bg-[rgba(10,15,30,0.6)] backdrop-blur-xl border border-[rgba(255,255,255,0.1)] rounded-2xl p-2 shadow-2xl">
          
          <input 
            type="file" 
            ref={fileInputRef}
            onChange={handleFileChange}
            multiple 
            accept="*/*"
            className="hidden" 
          />
          <button 
            onClick={() => fileInputRef.current?.click()}
            className="p-3 text-zinc-400 hover:text-[var(--accent-cyan)] transition-colors rounded-xl hover:bg-[rgba(255,255,255,0.05)]"
          >
            <Paperclip size={20} />
          </button>
          
          <input
            type="text"
            value={value}
            onChange={(e) => setValue(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                handleSend(value, wasVoiceInputRef.current);
                wasVoiceInputRef.current = false;
              }
            }}
            placeholder={isRecording ? "Listening... (pause to send)" : (isGenerating ? "Processing instruction..." : "Ask Jarvis anything...")}
            disabled={isGenerating || isRecording}
            className="flex-1 bg-transparent border-none outline-none text-white placeholder-zinc-500 px-2 font-medium tracking-wide disabled:opacity-50"
          />
          
          <div className="flex items-center gap-1.5 pr-1">
            <button 
              type="button"
              onClick={() => {
                const next = !voiceOutput;
                setVoiceOutput(next);
                try {
                  localStorage.setItem('JARVIS_VOICE_OUTPUT', String(next));
                } catch {}
                toast({
                  title: next ? 'Voice Output Always ON' : 'Voice Output Dynamic',
                  description: next ? 'Jarvis will speak responses for all inputs.' : 'Jarvis will only speak when input is voice.',
                });
              }}
              title={voiceOutput ? "Voice output active for all inputs (click for voice-only)" : "Voice output active when input is voice"}
              className={`p-3 transition-colors rounded-xl ${voiceOutput ? 'text-[var(--accent-cyan)] hover:bg-[rgba(0,212,255,0.1)]' : 'text-zinc-500 hover:text-zinc-300 hover:bg-[rgba(255,255,255,0.05)]'}`}
            >
              {voiceOutput ? <Volume2 size={20} /> : <VolumeX size={20} />}
            </button>
            <button 
              onClick={toggleRecording}
              disabled={isGenerating && !isRecording}
              className={`p-3 transition-colors rounded-xl ${isRecording ? 'text-red-500 bg-red-500/10 hover:bg-red-500/20 shadow-[0_0_15px_rgba(239,68,68,0.4)] animate-pulse' : 'text-zinc-400 hover:text-[var(--accent-cyan)] hover:bg-[rgba(255,255,255,0.05)]'} disabled:opacity-50`}
            >
              {isRecording ? <Square size={20} className="fill-current" /> : <Mic size={20} />}
            </button>
            <button 
              onClick={() => {
                handleSend(value, wasVoiceInputRef.current);
                wasVoiceInputRef.current = false;
              }}
              disabled={isGenerating || (!value.trim() && !isRecording && selectedFiles.length === 0)}
              className={`p-3 rounded-xl transition-all duration-300 ${(value.trim() || isRecording || selectedFiles.length > 0) && !isGenerating ? 'bg-[var(--accent-cyan)] text-black shadow-[0_0_15px_rgba(0,212,255,0.4)]' : 'bg-[rgba(255,255,255,0.05)] text-zinc-500'}`}
            >
              <Send size={20} className={(value.trim() || isRecording || selectedFiles.length > 0) && !isGenerating ? 'translate-x-0.5 -translate-y-0.5' : ''} />
            </button>
          </div>
        </div>
        <label className="relative mt-2 ml-1 inline-flex items-center gap-2 text-xs text-zinc-300">
          <input type="checkbox" checked={reviewPlan} onChange={e => setReviewPlan(e.target.checked)}
            className="accent-cyan-400" />
          Review plan before running
        </label>
      </div>
    </motion.div>
  );
}

// Speech outside the Voice workspace must use the same device and mute policy.
// The OS speech synthesizer cannot be bound to a particular output endpoint.
export const sinkKey = 'JARVIS_VOICE_SINK';
const preferenceKey = 'JARVIS_VOICE_OUTPUT';

let active: AbortController | undefined;

export function stopPlayback() {
  active?.abort();
  active = undefined;
}

export function setVoiceOutput(enabled: boolean) {
  if (!enabled) stopPlayback();
  localStorage.setItem(preferenceKey, String(enabled));
}

export async function playSpeech(
  bytes?: string,
  format = 'mp3',
  text?: string,
  onState?: (speaking: boolean) => void,
): Promise<void> {
  stopPlayback();
  const sink = sessionStorage.getItem(sinkKey) || '';
  const request = new AbortController();
  active = request;
  const assertAllowed = () => {
    if (request.signal.aborted || localStorage.getItem(preferenceKey) === 'false' ||
        (sessionStorage.getItem(sinkKey) || '') !== sink) {
      throw new Error('Voice output stopped or muted');
    }
  };
  const checkDevice = async () => {
    if (!sink) return;
    const list = await navigator.mediaDevices?.enumerateDevices().catch(() => []);
    if (!list?.some(d => d.kind === 'audiooutput' && d.deviceId === sink)) request.abort();
  };
  const onStorage = (event: StorageEvent) => {
    if (event.key === preferenceKey && event.newValue === 'false') request.abort();
  };
  const end = () => {
    if (active === request) active = undefined;
    request.abort();
  };
  const options = { signal: request.signal };
  try {
    assertAllowed();
    window.addEventListener('storage', onStorage, options);
    window.addEventListener('pagehide', end, options);
    if (!bytes) {
      const engine = window.speechSynthesis;
      const voice = !sink && engine?.getVoices().find(v => v.localService);
      if (!voice || !text) throw new Error('Local speech output unavailable');
      const utterance = new SpeechSynthesisUtterance(text);
      utterance.voice = voice;
      utterance.onend = utterance.onerror = end;
      request.signal.addEventListener('abort', () => {
        utterance.onend = utterance.onerror = null;
        engine.cancel();
        onState?.(false);
      }, { once: true });
      engine.speak(utterance);
      onState?.(true);
      return;
    }
    if (!/^(mp3|mpeg|wav|ogg|webm|aac|flac|mp4)$/i.test(format)) throw new Error('Invalid speech format');
    const audio = new Audio();
    audio.onended = audio.onerror = end;
    request.signal.addEventListener('abort', () => {
      audio.onended = audio.onerror = null;
      audio.pause();
      audio.removeAttribute('src');
      onState?.(false);
    }, { once: true });
    if (sink) {
      navigator.mediaDevices?.addEventListener('devicechange', checkDevice, options);
      await checkDevice();
      assertAllowed();
      await audio.setSinkId(sink);
      if (audio.sinkId !== sink) throw new Error('Playback device unavailable');
    }
    assertAllowed();
    audio.src = `data:audio/${format === 'mp3' ? 'mpeg' : format};base64,${bytes}`;
    await audio.play();
    assertAllowed();
    onState?.(true);
  } catch (error) {
    end();
    throw error;
  }
}

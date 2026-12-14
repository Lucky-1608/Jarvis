// Node 24 unit checks only. The live browser harness is audit_voice_device.py.
import test from 'node:test';
import assert from 'node:assert/strict';
import { playSpeech, setVoiceOutput, stopPlayback } from '../jarvis/frontend/src/lib/speechOutput.ts';

function setup(t) {
  const events = [];
  const devices = new EventTarget();
  devices.enumerateDevices = async () => [{ kind: 'audiooutput', deviceId: 'headset' }];
  const storage = new Map();
  storage.getItem = key => storage.get(key) ?? null;
  storage.setItem = (key, value) => storage.set(key, value);
  const win = new EventTarget();
  win.speechSynthesis = {
    getVoices: () => [{ localService: true }],
    speak: () => events.push('unrouted speech'),
  };
  class Media {
    async setSinkId(id) { this.sinkId = id; events.push(id); }
    async play() { events.push('start'); }
    pause() { events.push('stop'); }
    removeAttribute() {}
  }
  const globals = {
    window: win, navigator: { mediaDevices: devices }, Audio: Media,
    sessionStorage: storage, localStorage: storage,
  };
  const originals = Object.getOwnPropertyDescriptors(globalThis);
  for (const [key, value] of Object.entries(globals)) {
    Object.defineProperty(globalThis, key, { value, configurable: true });
  }
  t.after(() => {
    stopPlayback();
    for (const key of Object.keys(globals)) {
      if (originals[key]) Object.defineProperty(globalThis, key, originals[key]);
      else delete globalThis[key];
    }
  });
  storage.set('JARVIS_VOICE_SINK', 'headset');
  return { events, devices, Media };
}

test('routes before play and stops on removal', async t => {
  const { events, devices } = setup(t);
  await playSpeech('YWJj', 'wav');
  assert.deepEqual(events, ['headset', 'start']);
  devices.enumerateDevices = async () => [];
  devices.dispatchEvent(new Event('devicechange'));
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(events, ['headset', 'start', 'stop']);
});

test('missing device and refused route never speak through the default output', async t => {
  const { events, Media, devices } = setup(t);
  Media.prototype.setSinkId = async () => { throw new Error('refused'); };
  await assert.rejects(playSpeech('YWJj', 'wav', 'sample'), /refused/);
  await assert.rejects(playSpeech('', 'wav', 'sample'), /unavailable/);
  devices.enumerateDevices = async () => [];
  await assert.rejects(playSpeech('YWJj', 'wav'), /muted/);
  assert.deepEqual(events, ['stop', 'stop']);
});

test('mute wins a race with pending selection and persists for the next request', async t => {
  const { events } = setup(t);
  const attempt = playSpeech('YWJj', 'wav');
  setVoiceOutput(false);
  await assert.rejects(attempt, /muted/);
  await assert.rejects(playSpeech('YWJj', 'wav'), /muted/);
  assert.deepEqual(events, ['stop']);
});

# Cursor integration handoff

Implementation commit: `97d1ffe` (`feat(voice): add scoped audio telemetry and device routing`).

## Implemented

- Local recording honors the authenticated voice session's selected input device.
- WAV playback honors the selected output and uses callback playback so speaker activity is measured from emitted PCM.
- `voice.audio_activity` events contain measured `rms`, `peak` and dominant frequency, and are tagged with user/organization scope.
- STT responses disclose the backend and whether audio was sent to a cloud STT provider.
- TTS events omit speech text and report actual backend, status and whether text was sent to a cloud TTS service.
- An explicitly configured offline TTS provider does not silently fall back to cloud synthesis when local synthesis fails.
- Cancellation during recording stops the recorder/TTS and recovers the voice state to idle.
- MP3 synthesis output is decoded with optional ffmpeg before playback on a specifically selected local output device; absent decoder or device failures are reported rather than silently switching devices.

## Integration boundary

This does not implement a browser microphone session, continuous transcription,
Kokoro/OpenVINO acceleration, visual indicator, or frontend blob. The browser
and native audio-device flows still need an authorized integration and live
device verification. No fake audio activity is generated.

The current worktree still has unrelated concurrent changes in shared settings,
plugin validation, memory, developer and MCP modules. They were not staged in
the voice commit. A combined integration test run encountered
`docker_controller` plugin capability validation errors in those shared
changes; the voice-only acceptance suite passes.

## Next agent

1. Reconcile the uncommitted plugin capability registry changes with the plugin manifests, then rerun the complete suite.
2. Verify input/output selection and waveform events on a controlled Windows microphone and speaker.
3. Connect the scoped activity event to Antigravity's authenticated audio-reactive UI.
4. Have Codex review the native desktop path; no native engine changes were made here.
5. Resume final release integration when reviewed agent branches and provider credentials are available.

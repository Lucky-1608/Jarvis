"""Synthesize one local utterance to memory. No microphone or speaker is opened."""

import asyncio
import base64
import io
import os
import time
import wave


async def check_audio() -> None:
    from jarvis.server.auth import local_owner_principal
    from jarvis.server.routes.voice import SpeakRequest, speak_text

    start = time.perf_counter()
    result = await speak_text(
        SpeakRequest(text="Jarvis offline audio test"), local_owner_principal()
    )
    assert result["text_sent_to_cloud"] is False
    assert result["backend"] == os.environ["TTS_PROVIDER"]
    if result["text_fallback"]:
        raise RuntimeError("Local synthesizer did not return audio")
    assert result["format"] == "wav"
    data = base64.b64decode(result["audio_base64"], validate=True)
    with wave.open(io.BytesIO(data)) as clip:
        frames = clip.readframes(clip.getnframes())
        assert clip.getnframes() > 0 and len(set(frames)) > 1
        print("frames", clip.getnframes(), "Hz", clip.getframerate())
    print("synthesis_ms", round((time.perf_counter() - start) * 1000, 2))


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    os.environ["TTS_PROVIDER"] = "pyttsx3"
    asyncio.run(check_audio())

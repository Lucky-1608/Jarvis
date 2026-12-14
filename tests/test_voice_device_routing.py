"""Safety checks for the opt-in live audio harness. No devices are opened."""

import sys

import pytest
from audit_voice_device import main, output_index


def test_named_output_must_resolve_to_one_wasapi_sink():
    hosts = [{"name": "MME"}, {"name": "Windows WASAPI"}]
    devices = [
        {"name": "Earphones", "hostapi": 0, "max_output_channels": 2},
        {"name": "Earphones Mic", "hostapi": 1, "max_output_channels": 0},
        {"name": "Earphones", "hostapi": 1, "max_output_channels": 2},
    ]
    assert output_index("earphones", devices, hosts) == 2
    with pytest.raises(RuntimeError):
        output_index("", devices, hosts)
    with pytest.raises(RuntimeError):
        output_index("earphones", devices[:-1], hosts)
    with pytest.raises(RuntimeError):
        output_index("earphones", [*devices, devices[-1]], hosts)


@pytest.mark.parametrize("mode", ["--speak-live", "--play-aloud", "--preflight"])
def test_harness_refuses_missing_opt_in_or_device(mode, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["voice", mode])
    monkeypatch.setenv("JARVIS_AUDIO_DEVICE", "Earphones")
    monkeypatch.delenv("JARVIS_AUDIO_ACCEPTANCE", raising=False)
    with pytest.raises(SystemExit, match="No audio started"):
        main()
    monkeypatch.setenv("JARVIS_AUDIO_ACCEPTANCE", "1")
    monkeypatch.delenv("JARVIS_AUDIO_DEVICE")
    with pytest.raises(SystemExit, match="No audio started"):
        main()

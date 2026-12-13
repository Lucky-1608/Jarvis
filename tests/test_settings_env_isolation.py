"""Settings must not treat ambient environment variables as nested model payloads."""

from __future__ import annotations

import pytest

from jarvis.config.settings import JarvisSettings, get_settings

NESTED_FIELD_NAMES = (
    "OPENCODE",
    "OLLAMA_CLOUD",
    "OLLAMA_GATEWAY",
    "OLLAMA_LOCAL",
    "OPENROUTER",
    "OPENAI_COMPAT",
    "NVIDIA",
    "GROQ",
    "GEMINI",
    "ELEVENLABS",
    "AZURE_SPEECH",
    "OBSIDIAN",
    "MEMORY",
    "SERVER",
)


@pytest.fixture(autouse=True)
def _clear_settings_cache():
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_ambient_names_do_not_override_nested_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unrelated variables such as ``OPENCODE=1`` must not crash or override defaults.

    The OpenCode/Morphy host sets ``OPENCODE=1``.  Before the alias guard this
    raised ``ValidationError`` and every command failed at import time.
    """
    for name in NESTED_FIELD_NAMES:
        monkeypatch.setenv(name, "1")

    settings = JarvisSettings()

    assert settings.opencode.api_key == ""
    assert settings.opencode.base_url == "https://opencode.ai/zen/v1"
    assert settings.server.port == 8000
    assert settings.memory.max_context_memories == 10
    assert settings.gemini.api_key == ""


def test_prefixed_provider_variables_still_load(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENCODE_API_KEY", "sk-opencode-test")
    monkeypatch.setenv("OPENCODE_MODEL", "test-model")
    monkeypatch.setenv("JARVIS_SECRET_KEY", "x" * 32)
    monkeypatch.setenv("JARVIS_PORT", "9123")

    settings = JarvisSettings()

    assert settings.opencode.api_key == "sk-opencode-test"
    assert settings.opencode.model == "test-model"
    assert settings.server.secret_key == "x" * 32
    assert settings.server.port == 9123


def test_root_scalar_environment_names_are_preserved(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AI_PRIMARY_PROVIDER", "groq")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")

    settings = JarvisSettings()

    assert settings.ai_primary_provider == "groq"
    assert settings.log_level == "DEBUG"


def test_nested_override_uses_namespaced_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JARVIS_OPENCODE", '{"api_key": "from-alias", "timeout": 5}')

    settings = JarvisSettings()

    assert settings.opencode.api_key == "from-alias"
    assert settings.opencode.timeout == 5

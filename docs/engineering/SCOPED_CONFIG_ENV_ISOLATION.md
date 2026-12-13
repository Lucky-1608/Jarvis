# Scoped record · configuration environment isolation

## Scope

Base revision `86eab8e`; work committed as `debc820` and `c53265b` on
`engineering/verification-baseline`. This record covers startup configuration
only. It does not change provider credentials, routing or stored data.

## Symptom

The host that runs this session exports `OPENCODE=1`. With that variable
present, importing `jarvis.config.settings` raised:

```
pydantic_core._pydantic_core.ValidationError: 1 validation error for JarvisSettings
opencode
  Input should be a valid dictionary or instance of OpenCodeSettings
  [type=model_type, input_value=1, input_type=int]
```

Every pytest module that imports the application failed during collection, and
`jarvis` could not start in that environment.

## Root cause

`JarvisSettings` has no `env_prefix`, and its composed fields are named after
their providers (`opencode`, `server`, `memory`, `gemini`, `groq`, `nvidia`,
and so on). Pydantic Settings resolves environment variables by field name, so
a plain `OPENCODE` variable was parsed as the whole nested model. The failure
therefore depends only on the caller's environment, not on Jarvis
configuration. `SERVER`, `MEMORY` and `GEMINI` carry the same risk.

## Change

- Added `validation_alias="JARVIS_<SECTION>"` to all 14 composed fields in
  `jarvis/config/settings.py`. Only a namespaced variable can now supply a
  whole nested payload. Plain ambient names are ignored, matching `extra="ignore"`.
- Provider variables keep their documented prefixes. `OPENCODE_API_KEY`,
  `OPENCODE_MODEL` and the other `*_` names are read by each nested settings
  object exactly as before. Root scalar names such as `AI_PRIMARY_PROVIDER`
  and `LOG_LEVEL` are unchanged.
- Wrapped one pre-existing over-length line in the same file.
- Set `asyncio_default_fixture_loop_scope = "function"` in `pyproject.toml` to
  remove the pytest-asyncio deprecation warning. This only pins the scope that
  the plugin was already using.

No credential, endpoint or deployment default changed.

## Verification

Run from the repository root with `OPENCODE=1` still set:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_settings_env_isolation.py -q
.\.venv\Scripts\python.exe -m pytest -q --tb=short `
  --deselect=tests/test_native_desktop_engine.py::test_native_win32_dll_and_live_notepad_typing
.\.venv\Scripts\python.exe -m ruff check jarvis/config/settings.py tests/test_settings_env_isolation.py
```

Observed:

- Four new settings cases passed: ambient names ignored, prefixed provider
  variables loaded, root scalar names preserved, namespaced nested override
  parsed.
- Full suite: 72 passed, 1 deselected in 67.17 s (the four new cases plus the
  68 reported at `261428d`).
- Ruff passed on both changed Python paths.
- Direct construction with `OPENCODE=1`, `SERVER=127.0.0.1:9`, `MEMORY=foo`,
  `GEMINI=x` and `OPENCODE_API_KEY=sk-test` produced defaults for the nested
  objects and still read the provider key.

## Limits and compatibility

- A bare `OPENCODE`, `SERVER` or similar variable containing a JSON object was
  never documented; it is now ignored instead of being parsed. Whole-object
  overrides must use the `JARVIS_<SECTION>` name.
- Precedence among environment, `.env`, defaults and explicit arguments is
  otherwise unchanged and was not re-audited for every provider.
- No live provider request was made. Only SQLite-backed tests ran.

## Next action

Check `.env.example` and deployment templates for any remaining plain nested
section names, then continue with the blocker list. Do not rename the
documented provider prefixes.

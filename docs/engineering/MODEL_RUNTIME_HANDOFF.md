# Model Runtime Upgrade — Handoff & Verification Record

Date: 2026-12-13
Branch: `engineering/verification-baseline`
Scope: provider adapters, streaming infrastructure, routing engine, usage
accounting, structured output. No existing feature was removed or rewritten.

## What changed

### Contracts (`jarvis/providers/base.py`)

- `StreamChunk` extended with `type` (`text|tool_call|done|error|cancelled`),
  `tool_calls`, `usage`, `finish_reason`, `error`. Legacy `content`/`done`
  consumers keep working.
- New exceptions: `RequestCancelledError`, `ProviderStreamError`,
  `StructuredOutputError`.
- `AIProvider.chat_stream` signature now accepts `tools` and `response_format`
  so streaming honors the same request contract as `chat`.

### Streaming (`jarvis/providers/sse.py`, new)

- `stream_openai_sse`: buffered tool-call deltas, usage, finish reason, error
  payloads → `ProviderStreamError`, tolerant of malformed/comment frames.
- `stream_ollama_ndjson`: native Ollama streaming including tool calls and
  `prompt_eval_count`/`eval_count` usage.
- All adapters (`openai_compat`, `ollama_gateway`, `ollama_cloud`, `groq`,
  `nvidia`, `gemini`, `opencode`) now delegate to these parsers. Duplicated
  parsing code was deleted, not layered over.

### Credential policy

- Removed key rotation on HTTP 401/402 in `groq`, `nvidia`, `gemini`,
  `opencode`, `ollama_cloud`; 429 now always ends the attempt in cooldown.
  (Previously every retry exhausted the whole key list, which is exactly the
  limit-evasion pattern the requirements forbid.)
- Adapters already redacted secrets from raised messages; that is preserved.

### Router (`jarvis/router/ai_router.py`)

- Task→capability routing (`capability_for_task`, `TASK_CAPABILITIES`).
- `chat`/`chat_stream` gain `task=`, `cancel=`, `user_id=`, `correlation_id=`;
  streaming gains `tools=`/`response_format=`.
- Streaming records usage/latency/cost from the terminal event, publishes
  `router.provider_stream_completed`, and closes the upstream generator in a
  `finally` block.
- Cancellation: pre-flight for `chat`, post-chunk terminal `cancelled` event for
  streams (already-received text is not dropped).
- Per-provider RPM from `JARVIS_PROVIDER_RPM_LIMITS`.
- Cost from `JARVIS_PROVIDER_PRICES` (per 1K tokens); no fabricated defaults.
  `get_budget_status()` exposes `cost_basis`, `prices_configured` and effective
  per-provider RPM.
- `chat_structured()` + `get_capability_matrix()`.

### Brain & desktop integration

- `JarvisBrain.process_stream` forwards `cancelled` and does not persist the
  cancelled turn or restart full orchestration.
- `jarvis/server/routes/desktop.py` already consumes only `chunk.content`, so
  `tool_call`/`cancelled`/`done` events type nothing extra. No duplicate output
  path was introduced.

### API

- `GET /api/models/capabilities` exposes the declared matrix, chain membership,
  configured endpoints (no credentials), effective RPM and price config.
- `GET /api/models/budget` now reports `cost_basis`, `prices_configured`,
  `provider_rpm_limits`.

### Settings

- `JARVIS_PROVIDER_RPM_LIMITS` (default empty → declared/default caps).
- `JARVIS_PROVIDER_PRICES` (default empty → cost reported as not configured).

## Verification

Commands (run from `Jarvis/` with `OPENCODE=1` exported to keep the env-collision
regression live):

```powershell
$env:OPENCODE='1'
.\.venv\Scripts\python.exe -m pytest tests/test_model_gateway.py -q
.\.venv\Scripts\python.exe -m pytest -q --basetemp="$env:TEMP\pt-model" `
  --deselect "tests/test_native_desktop_engine.py::test_native_win32_dll_and_live_notepad_typing"
```

Results:

- `tests/test_model_gateway.py`: **18 passed**.
- Full suite: **111 passed, 1 deselected**.
- `ruff check` clean on the new/rewritten modules (pre-existing E501 lines in
  untouched adapter bodies remain; they predate this change).

Coverage added for: fallback with served-provider identity, circuit breaker,
configurable RPM scheduling, price parsing and cost reporting, task→capability
routing, structured validation success/failure/unsupported-schema, SSE text +
tool-call + usage + finish reason, mid-stream error payloads, missing `[DONE]`,
Ollama NDJSON, pre-first-token fallback, mid-stream failure without duplicate
output, cancellation event + provider close, cancelled non-streaming request,
401 without second-key rotation or secret leakage, capability matrix without
credentials, stream-completion event.

### Note on test temp dirs

`--basetemp` must not live under `.venv`: the knowledge indexer ignores
`.venv`, which makes `tests/test_universal_knowledge.py` see zero files. That was
a harness artifact, not a product failure (verified by re-running that test with
a temp dir outside the repo).

## Remaining work / blockers

1. **No live credentials or endpoints were authorized**, so nothing here was
   verified against a real provider. Required before calling the matrix
   "verified": one authorization per provider, then run the live checklist
   below.
2. **Live checklist** (per provider): health endpoint, non-streaming chat, stream
   with usage, tool call, JSON-mode call, 429 behavior, invalid-key behavior
   (must not rotate), interruption mid-stream, cancellation, budget row.
3. **Pricing table** is operator-supplied. No provider price was assumed, so cost
   stays `0.0`/`not_configured` until `JARVIS_PROVIDER_PRICES` is set.
4. **Embeddings** are declared only for local Ollama and OpenAI-compatible
   providers; no live embedding call was made.
5. **Vision** routing is declared, not exercised with a real image model.
6. PostgreSQL/pgvector and the Windows desktop input test remain external
   dependencies; `test_native_win32_dll_and_live_notepad_typing` stays deselected
   for that reason.
7. `jsonschema` is not installed, so structured output uses the documented
   subset validator. If a full validator is added later, it should replace the
   subset rather than run alongside it.

## Files

New: `jarvis/providers/sse.py`, `jarvis/providers/structured.py`,
`tests/test_model_gateway.py`,
`docs/engineering/MODEL_RUNTIME_GATEWAY.md`,
`docs/engineering/MODEL_RUNTIME_CAPABILITY_MATRIX.md`,
`docs/engineering/MODEL_RUNTIME_HANDOFF.md`.

Modified: `jarvis/providers/{base,openai_compat,ollama_gateway,ollama_cloud,groq,nvidia,gemini,opencode}.py`,
`jarvis/router/ai_router.py`, `jarvis/brain/jarvis_brain.py`,
`jarvis/events/bus.py`, `jarvis/config/settings.py`,
`jarvis/server/routes/models.py`.

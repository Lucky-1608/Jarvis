# Universal Model Gateway — Runtime Contract

Scope: `jarvis/providers/*`, `jarvis/router/ai_router.py`. Status: implemented and
covered by `tests/test_model_gateway.py` with fake providers and mock transports.
No live provider credentials were available; every cloud path below is verified
only against recorded wire formats, not against a real account.

## 1. Provider adapters

One abstraction (`AIProvider`) serves every backend:

| Adapter | Transport | Wire format |
| --- | --- | --- |
| `OllamaGatewayProvider` | `GET /v1/models`, `POST /v1/chat/completions` | OpenAI SSE |
| `LocalOllamaProvider` | Ollama root (`/api/chat`, `/api/tags`, `/api/embed`) | NDJSON or OpenAI SSE |
| `OpenAICompatibleProvider` | OpenAI-compatible base URL | OpenAI SSE |
| `OpenRouterProvider` | OpenRouter base URL | OpenAI SSE |
| `GroqProvider`, `NvidiaNimProvider`, `GeminiProvider`, `OpenCodeProvider` | provider base URL | OpenAI SSE |
| `OllamaCloudProvider` | remote Ollama `/api/chat` | NDJSON |

Endpoints, model names and credentials all come from settings
(`JARVIS_OPENAI_COMPAT__*`, `JARVIS_GROQ__*`, …). No model or URL is hardcoded in
adapter logic.

### 1.1 Identity

A response or stream chunk carries the provider that actually served it and the
model id reported by the upstream payload. Adapters do not relabel a served
model as the requested model; `ChatResponse.provider` is never rewritten by the
router.

### 1.2 Credential policy

Multiple authorized keys may be configured per provider. Keys are rotated only
for **quota/credit exhaustion that the provider itself signals as key-scoped**,
never for HTTP 401 (invalid credentials) or 402 (payment required). A 429 places
the provider on cooldown and fails the request; it never triggers a key switch,
so the gateway cannot be used to evade account or provider rate limits.
Error strings are passed through `redact_secrets` before logging or raising.

## 2. Streaming event contract

`StreamChunk.type` is one of:

| type | payload | terminal |
| --- | --- | --- |
| `text` | `content` | no |
| `tool_call` | `tool_calls` (normalized OpenAI objects) | no |
| `done` | `usage`, `finish_reason`, `model`, `provider` | yes |
| `cancelled` | `provider`, `model` | yes |
| `error` | `error` (raised by parsers today; reserved for adapters that yield) | yes |

Guarantees:

- Text is incremental and ordered; each `text` chunk appends exactly once.
- Tool calls are buffered across deltas and emitted as complete calls before
  `done`, with JSON arguments merged from fragments.
- `done` always includes usage when the upstream reports it, plus a
  `finish_reason` (`stop`, `tool_calls`, `length`, …).
- A missing `[DONE]` marker still terminates with `done`; a genuine
  `{"error": …}` payload raises `ProviderStreamError` instead of being rendered.
- Malformed frames are skipped, never fatal.

Shared parsers live in `jarvis/providers/sse.py`
(`stream_openai_sse`, `stream_ollama_ndjson`) so adapters cannot drift.

### 2.1 Fallback and duplicate-output safety

`AIRouter.chat_stream` tracks whether any text or tool call was emitted for the
current provider. If a provider fails **before** the first payload, the router
falls through to the next candidate. Once anything was emitted, the exception is
re-raised: the typing queue and chat consumer never see replayed text from a
second provider for the same request.

### 2.2 Cancellation

Callers pass `cancel: asyncio.Event` to `chat` or `chat_stream`.

- Non-streaming: checked before each provider attempt; raises
  `RequestCancelledError` without calling the provider.
- Streaming: a chunk that already arrived is delivered first, then the upstream
  generator is closed and a single terminal `cancelled` chunk is yielded. The
  brain forwards it and does **not** persist the cancelled turn or restart
  orchestration.

## 3. Routing

- `provider=` pins a provider (still subject to health, rate limits and
  breakers).
- `capability=` selects providers whose declared capability is enabled.
- `task=` is mapped through `TASK_CAPABILITIES` (e.g. `code|debug|review →
  coding`, `vision|image|screenshot → vision`, `planning|analysis →
  reasoning`, `summarization|classification → fast`, `tool → tools`).
- `privacy_local_only=True` restricts candidates to local providers.
- Default chain is primary + configured fallbacks; `ollama_local` is inserted
  first when local-first privacy is enabled.

Candidates that are cooling down, whose circuit breaker is open, or whose
sliding-window RPM budget is exhausted are skipped for that request. Breaker
state, RPM caps and concurrency semaphores are per provider.

## 4. Health, limits and resilience

- Circuit breaker: opens after 3 consecutive failures, half-opens after 30 s.
- Backoff: `backoff_delay(attempt)` with jitter, used by adapter retry loops;
  retries are bounded by `*_max_retries` and never retried on 4xx client errors
  or auth/billing failures.
- Rate limits: default RPM is `JARVIS_SERVER__RATE_LIMIT_RPM` (40 by default),
  overridable per provider with
  `JARVIS_PROVIDER_RPM_LIMITS="groq=30,openrouter=40"`. Local providers keep
  their own higher local cap. A request that cannot be scheduled within 2 s
  moves to the next candidate.
- Health endpoints: `GET /api/models/providers`, `/api/models/health`,
  `/api/models/discover`, `/api/models/budget`, `/api/models/usage`,
  `/api/models/capabilities`.

## 5. Budget and usage accounting

Every request records provider, model, capability, prompt/completion/total
tokens, latency, success, error code and — only when configured — cost.

Cost is **not guessed**. `JARVIS_PROVIDER_PRICES` accepts per-1K-token prices:

```json
{"groq": {"prompt": 0.0001, "completion": 0.0002}}
```

With no prices configured, `get_budget_status()` reports
`"cost_basis": "not_configured"` and `daily_cost_usd` stays `0.0`. Streaming
usage is persisted from the terminal `done` event. The optional
`JARVIS_SERVER__DAILY_COST_CEILING_USD` ceiling is enforced only when prices are
configured; token totals are always tracked.

## 6. Structured output

`AIRouter.chat_structured(messages, schema)` sends an OpenAI
`json_schema` `response_format`, parses the reply and validates it with
`jarvis/providers/structured.py`.

The validator implements an explicit JSON Schema subset (`type`, `properties`,
`required`, `additionalProperties`, `items`, `enum`, `const`, numeric bounds,
string length/pattern, `minItems`/`maxItems`, `anyOf`/`allOf`/`oneOf`, local
`$ref`). Unknown **validation** keywords fail closed with
`UnsupportedSchemaError`; annotation keywords are ignored. Failures raise
`StructuredOutputError` carrying every validation message — the router never
returns unvalidated JSON as if it were validated. `jsonschema` is not installed
in this environment, which is why the subset exists.

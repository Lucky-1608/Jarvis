# Provider Capability Matrix

Source of truth: `PROVIDER_CAPABILITIES` in `jarvis/router/ai_router.py`.
Live endpoint: `GET /api/models/capabilities`.

Read this as **declared** capability. The gateway routes on these flags; it does
not probe a model to discover them. Vision/reasoning support depends on the
model the operator configured, so a provider marked capable can still be
configured with a model that lacks the feature. Nothing below was verified
against a live account.

## Adapters

| Provider | Local | Chat | Stream | Tools | JSON mode | Reasoning | Coding | Fast | Vision | Embeddings | Default RPM |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `ollama_gateway` | no | yes | yes | yes | yes | yes | yes | no | yes | no | 40 |
| `ollama_local` | yes | yes | yes | yes | yes | yes | yes | yes | yes | yes | 120 |
| `ollama_cloud` | no | yes | yes | yes | yes | yes | yes | yes | yes | no | 40 |
| `opencode` | no | yes | yes | yes | yes | yes | yes | yes | no | no | 40 |
| `openrouter` | no | yes | yes | yes | yes | yes | yes | yes | yes | no | 40 |
| `groq` | no | yes | yes | yes | yes | no | yes | yes | no | no | 40 |
| `nvidia` | no | yes | yes | yes | yes | yes | yes | yes | yes | no | 40 |
| `gemini` | no | yes | yes | yes | yes | yes | yes | yes | yes | no | 40 |
| `openai_compat` | no | yes | yes | yes | yes | yes | yes | yes | yes | yes | 40 |

`Default RPM` is the ceiling used when no per-provider override is configured:
cloud providers are capped at `min(declared, JARVIS_SERVER__RATE_LIMIT_RPM)`;
local providers use their own ceiling. Override with
`JARVIS_PROVIDER_RPM_LIMITS` (`provider=limit` pairs, comma or semicolon
separated).

## Task vocabulary

| Task alias | Capability |
| --- | --- |
| `chat`, `conversation` | chat |
| `code`, `coding`, `debug`, `review` | coding |
| `vision`, `image`, `screenshot` | vision |
| `embedding`, `embeddings` | embeddings |
| `reasoning`, `planning`, `analysis` | reasoning |
| `fast`, `summarization`, `classification` | fast |
| `tool`, `tools` | tools |
| anything else | chat |

## Known limits / not verified

- Vision routing requires the configured model to actually accept images;
  Ollama adapters additionally need the image bytes embedded as base64 content
  parts, which is implemented but untested against a live multimodal model.
- `gemini` capability flags assume a vision-capable Gemini model is configured;
  the adapter itself routes to the OpenAI-compatible endpoint.
- Embeddings are declared only for `ollama_local` and `openai_compat`. Other
  providers reject embedding requests rather than silently returning chat text.
- No provider has been exercised live in this environment (no authorized
  credentials). Treat `configured` in `/api/models/capabilities` as "settings
  present", not "reachable".

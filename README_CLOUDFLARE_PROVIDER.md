# Cloudflare Workers AI Provider

Za3bour supports two chat providers, selected only through environment
variables:

```env
AI_PROVIDER=groq        # or: cloudflare
```

The Groq path is unchanged. Both providers implement the same
`BaseAIClient` interface (`ask`, `ask_detailed`, `ask_vision`,
`extract_facts`, `get_embedding`, `is_rate_limited`, `supports_vision`), so
all Za3bour systems keep working without edits.

## Required settings for Cloudflare

```env
AI_PROVIDER=cloudflare
CLOUDFLARE_API_TOKEN=...
CLOUDFLARE_ACCOUNT_ID=...
CLOUDFLARE_MODEL=@cf/meta/llama-3.1-8b-instruct
```

`CLOUDFLARE_BASE_URL` is optional; when empty it is built as:

```
https://api.cloudflare.com/client/v4/accounts/{CLOUDFLARE_ACCOUNT_ID}/ai/v1
```

Authentication is `Authorization: Bearer $CLOUDFLARE_API_TOKEN`. The API token
needs Workers AI access for the account (Workers AI Read is enough for
inference).

## Switching models

`CLOUDFLARE_MODEL` accepts any Workers AI model ID from
<https://developers.cloudflare.com/workers-ai/models/>. No Python file needs to
change. The adapter starts from a conservative profile:

- `model`, `messages`, `temperature`, `max_completion_tokens`, `stream` only.
- No reasoning, JSON, tools or image parameters are sent unless the model
  profile says they are supported.

Known model families get slightly richer built-in profiles (for example,
GPT-OSS text models keep tools/JSON, and models whose ID contains `vision`,
`llava` or `moondream` keep image input). Anything else stays conservative.

Extend any model without touching code:

```env
CLOUDFLARE_MODEL_PROFILES={"@cf/vendor/model": {"supports_vision": true, "supports_json_object": true, "reasoning_effort_values": ["low", "high"], "max_completion_tokens": 8192}}
```

Supported override fields are the fields of `AIModelCapabilities` in
`bot.py` (`supports_vision`, `supports_json_object`, `supports_tools`,
`reasoning_effort_values`, `max_completion_tokens`, `context_window`, ...).

## Native `/ai/run` adapter

Most Workers AI text models work through the OpenAI-compatible
`/chat/completions` endpoint. If a model is only served by the native
Workers AI run endpoint, set:

```env
CLOUDFLARE_USE_RUN_ENDPOINT=true
```

`auto` (default) tries Chat Completions first and falls back once to
`/ai/run/{model}` when the endpoint rejects the model. The native adapter is
text-only and supports both `messages` and a `prompt` retry for models that
require the older input shape. `false` disables the native path.

## Parameters actually sent

| Parameter | When it is sent |
|---|---|
| `model`, `messages` | always |
| `temperature` | always, clamped to 0..2 |
| `max_completion_tokens` | always, capped by the profile |
| `stream` | `false` in this bot |
| `response_format` | only if the profile supports JSON mode |
| `tools` / `tool_choice` | only if the profile supports tools |
| `reasoning_effort` | only if the profile lists that value |
| `reasoning_format` | only if the profile supports it |
| `include_reasoning` | only if supported and `reasoning_format` is absent |

## Embeddings are separate

Embeddings never use the chat model:

```env
EMBEDDING_PROVIDER=gemini      # default, existing behaviour
# or
EMBEDDING_PROVIDER=cloudflare
CLOUDFLARE_EMBEDDING_MODEL=@cf/baai/bge-base-en-v1.5
EMBEDDING_DIMENSIONS=768
```

The database column is `vector(768)`. Changing the embedding provider changes
the vector space, so old stored vectors must be regenerated before RAG
similarity search is meaningful. The bot logs a warning if the configured
dimensions do not match the database.

## Gemma 4 thinking mode

For `@cf/google/gemma-4-26b-a4b-it` the adapter sends the official Workers AI
switch:

```json
{"chat_template_kwargs": {"enable_thinking": false}}
```

This disables reasoning tokens for that model only. The exact model ID is
checked, so no other Cloudflare model ever receives a Gemma-specific setting.
The same value is included in the native `/ai/run` payload when that transport
is used. `max_tokens` is not used as a substitute for disabling thinking.

## Errors and logs

Cloudflare requests use the same safe logging as Groq:

- `[CLOUDFLARE] Request started`
- `[CLOUDFLARE] Request succeeded`
- `[CLOUDFLARE] Request failed`
- `[CLOUDFLARE] Timeout`
- `[CLOUDFLARE] Rate limit reached`

HTTP status, provider error type/code/param/message, model, task label and
duration are logged. API tokens, bearer headers, prompts and member content are
never logged. Authentication, account, model-not-found, 400, 401/403, 429,
timeout, network and context-length errors are handled separately. The
provider is never switched automatically.

## Render setup

Add the variables under the Render service's **Environment** tab, then
redeploy. Use `AI_PROVIDER=cloudflare` for Workers AI or `AI_PROVIDER=groq`
to return to Groq. The model can be changed later by editing only
`CLOUDFLARE_MODEL` (or `GROQ_MODEL`) and restarting.

## Tests

`python -m unittest discover -s tests` covers both adapters and the provider
factory with doubles: Groq payloads, Cloudflare payloads, capability overrides,
vision gating, JSON-mode gating, native `/ai/run` parsing and routing, 400
handling, redacted logging, Timeout, Rate Limit and Context Length. Live
Cloudflare inference was not run here because no Cloudflare token is available
in this environment.

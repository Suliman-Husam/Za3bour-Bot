# Za3bour AI - GroqCloud Migration

> **Update:** the AI layer now also supports **Cloudflare Workers AI** through
> `AI_PROVIDER=cloudflare`. See `README_CLOUDFLARE_PROVIDER.md`. The Groq setup
> below stays the default and is unchanged.

## Summary (ملخص)

Za3bour now runs its AI on **GroqCloud** using the OpenAI-compatible endpoint.
The model is chosen by **`GROQ_MODEL`** (default `qwen/qwen3.8-27b`; for example
`openai/gpt-oss-120b` is also supported). Changing the model requires only an
environment change on Render - no Python edit.

Za3bour's personality, rules, system prompt, conversation memory, user
profiles, mood, lifestyle, moderation, anti-nuke and slash commands were not
changed. Only the AI transport layer was migrated.

## Verified model facts

Checked against the official GroqCloud documentation
(`console.groq.com/docs/model/qwen/qwen3.8-27b`) before coding:

| Property | Value |
|---|---|
| Model ID | `qwen/qwen3.8-27b` (Preview) |
| Input / output | text, images / text |
| Capabilities | tool use, JSON object mode, JSON schema mode, reasoning, vision |
| Context window | 131,072 tokens |
| Max completion | 16,384 tokens |
| Images | max 3 per request, 20 MB each, 2048 input tokens per image |

The API base URL is `https://api.groq.com/openai/v1` and authentication is
`Authorization: Bearer $GROQ_API_KEY`, as documented on Groq's OpenAI
compatibility page.

## What was migrated

| Feature | Call site | Client method |
|---|---|---|
| Normal Discord chat | `ZaboorBot._do_process_message` | `GroqClient.ask_detailed` |
| `/zaboor_ask` | slash command | `GroqClient.ask_detailed` |
| Image understanding | `on_message` vision path | `GroqClient.ask_vision` |
| Fact extraction | `_extract_and_store_facts` | `GroqClient.extract_facts` |
| RAG summaries | `RAGManager._summarize_and_store` | `GroqClient.ask` |
| Daily diary | `_diary_loop` | `GroqClient.ask` |
| Lifestyle / movies | `LifestyleManager` | `GroqClient.ask` |
| Proactive messages | `ProactiveManager` | `GroqClient.ask` |
| Deep search | `_run_deep_search` | `GroqClient.ask` / `ask_detailed` |

The old `GeminiClient` and the `OpenRouterClient` fallback were removed from
these paths. All call sites kept their existing signatures and behaviour.

## Compatibility decisions

- **Messages** keep their original structure and order: `system`, then the
  stored `user` / `assistant` history (with the member name prefix preserved),
  then the current `user` message.
- **`max_completion_tokens`** is used because it is the parameter documented by
  Groq (the old code used `max_tokens`). Values are capped at the model's
  16,384-token limit.
- **`temperature`**, **`stream=False`** and **`response_format`** are passed
  only where they are used. JSON object mode is enabled for fact extraction.
- **`tools` / `tool_choice`**: the project had no tool-calling flow before, so
  they are not sent.
- **Reasoning**: `reasoning_format=hidden` keeps any reasoning out of the
  Discord-visible text. `reasoning_effort` defaults to `none` (fast chat) and
  can be changed through `GROQ_REASONING_EFFORT`.
- **Web grounding**: `use_grounding` is still accepted by the client for
  backwards compatibility, but this model has no native web-search tool on
  Groq. The bot answers normally and shows the existing honest "no reliable
  source" notice instead of inventing sources. Deep search additionally tells
  the model not to claim a search or invent URLs.

## Separate integration kept

- **Embeddings (RAG)**: Groq exposes no embeddings endpoint. The existing
  pgvector memory therefore keeps using Gemini embeddings *only* when
  `GEMINI_API_KEY` is configured. Without that key, RAG retrieval is skipped
  gracefully; chat, memory saving, mood and everything else keep working.
  A dedicated embeddings provider can replace it later without touching the
  rest of the bot.

## Universal model compatibility

`GroqModelAdapter` builds every request from a capability profile instead of
assuming that all Groq models accept the same parameters.

| Model family | Reasoning effort | `reasoning_format` | Vision | JSON object | Max output |
|---|---|---|---|---|---|
| Qwen (`qwen/...`) | `none`, `default`, `low`, `medium`, `high` | yes | yes | yes | 16,384 |
| GPT-OSS (`openai/gpt-oss-...`) | `low`, `medium`, `high` | **no** | no | yes | 65,536 |
| Unknown / new model | none sent by default | no | no | no | 4,096 |

Rules:

- Known families get their documented capabilities; unknown models get a
  conservative core payload (`model`, `messages`, `temperature`,
  `max_completion_tokens`, `stream`) and are never rejected just for being
  unknown.
- Optional parameters are dropped per model, never sent blindly. Every drop
  is logged with the model name and reason.
- `GROQ_MODEL_PROFILES` is a JSON object that extends or overrides any
  capability for a new model without code changes, for example:
  `{"vendor/model": {"supports_vision": true, "reasoning_effort_values": ["low", "high"], "max_completion_tokens": 8192}}`.
- `response_format` is only sent to models that support JSON mode.
- Image input is only sent to models that support vision; otherwise the bot
  explains it in Discord and does not consume the image quota.
- The model is never switched automatically.

### Why `openai/gpt-oss-120b` returned HTTP 400

The previous payload sent two parameters to every model:

- `reasoning_format=hidden` - documented as **not supported** by GPT-OSS.
- `reasoning_effort=none` - only supported by Qwen; GPT-OSS accepts
  `low`/`medium`/`high`.

Both were rejected by Groq before any generation happened (hence the
instant 400 on `label=chat` and `label=facts`). The adapter now removes both
for GPT-OSS while keeping them for Qwen.

## Reliability

`GroqClient` adds:

- a configurable request timeout (`GROQ_REQUEST_TIMEOUT`);
- a limited retry loop (`GROQ_MAX_RETRIES`) with exponential backoff and
  jitter (`GROQ_RETRY_BASE_DELAY`, `GROQ_MAX_RETRY_WAIT`);
- rate-limit handling that honours the provider's `Retry-After` header when
  present and pauses AI calls for `GROQ_RATE_LIMIT_COOLDOWN` seconds;
- one history-trimming retry when the provider reports a context-length error;
- explicit handling for authentication, model-not-found, rate limit, timeout,
  network, server, invalid-request and context-length errors;
- structured logs: `[GROQ] Request started`, `[GROQ] Request succeeded`,
  `[GROQ] Request failed`, `[GROQ] Timeout`, `[GROQ] Rate limit reached` with
  duration, error class and model name. Prompts, message contents and keys are
  never logged.

Members always receive a natural Shami reply; technical details stay in logs.

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `GROQ_API_KEY` | required | GroqCloud API key (never committed) |
| `GROQ_MODEL` | `qwen/qwen3.8-27b` | model ID |
| `GROQ_BASE_URL` | `https://api.groq.com/openai/v1` | OpenAI-compatible endpoint |
| `GROQ_REQUEST_TIMEOUT` | `60` | seconds per request |
| `GROQ_MAX_RETRIES` | `2` | retries after the first attempt |
| `GROQ_RETRY_BASE_DELAY` | `1.5` | first backoff delay (seconds) |
| `GROQ_MAX_RETRY_WAIT` | `30` | upper bound for one wait |
| `GROQ_RATE_LIMIT_COOLDOWN` | `60` | pause after a rate limit |
| `GROQ_REASONING_EFFORT` | `none` | `none`, `default`, `low`, `medium`, `high` (model-dependent) |
| `GROQ_REASONING_FORMAT` | `hidden` | keep reasoning out of the reply (not sent to GPT-OSS) |
| `GROQ_INCLUDE_REASONING` | unset | optional flag; never sent with `reasoning_format` |
| `GROQ_MODEL_PROFILES` | unset | JSON capability overrides for new/unknown models |
| `GROQ_MAX_OUTPUT_TOKENS` | `65536` | absolute output ceiling (per-model limits are smaller) |
| `GEMINI_API_KEY` | unset | optional, embeddings only |
| `EMBEDDING_MODEL` | `text-embedding-004` | embeddings model |

`DISCORD_TOKEN` and `DATABASE_URL` are unchanged. See `.env.example`.

## `.env` parsing warning (line 14)

`python-dotenv could not parse statement starting at line 14` comes from a line
written as a Windows shell command:

```
set DISCORD_REDIRECT_URI=...
```

dotenv expects `KEY=value`, so the key becomes `set DISCORD_REDIRECT_URI`
(with a space) and the statement is rejected. Remove the leading `set `:

```
DISCORD_REDIRECT_URI=...
```

The value itself does not need to change. On Render it is better to set
`DISCORD_REDIRECT_URI` in the dashboard and keep `.env` out of the repository.
The local project folder has no `.env`; the warning comes from the deployed
environment.

## Tests

Run:

```
python -m unittest discover -s tests -v
```

The suite covers the existing Za3bour regressions plus the Groq client:
message structure, request parameters, success, refusal, rate-limit retry,
rate-limit exhaustion, timeout, authentication/model errors without retries,
context-length trimming, vision payload shape, fact extraction and the
optional embedding fallback. It also verifies per-model payloads for
`openai/gpt-oss-120b`, `qwen/qwen3.8-27b` and an unknown model, the one-shot
400 correction, capability overrides from the environment, and that error
logs keep Groq's real error details while redacting API keys and message text
(40 tests, all passing).

Live Groq, Discord and PostgreSQL calls were not run in this environment
because no API key, Discord token or database is available here. The model ID
itself was verified in the official GroqCloud documentation.

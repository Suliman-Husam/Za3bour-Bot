# Za3bour AI - GroqCloud Migration

## Summary (ملخص)

Za3bour now runs its AI on **GroqCloud** using the OpenAI-compatible endpoint.
The model is **`qwen/qwen3.8-27b`**, configurable through `GROQ_MODEL`.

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
| `GROQ_REASONING_EFFORT` | `none` | `none`, `default`, `low`, `medium`, `high` |
| `GROQ_REASONING_FORMAT` | `hidden` | keep reasoning out of the reply |
| `GEMINI_API_KEY` | unset | optional, embeddings only |
| `EMBEDDING_MODEL` | `text-embedding-004` | embeddings model |

`DISCORD_TOKEN` and `DATABASE_URL` are unchanged. See `.env.example`.

## Tests

Run:

```
python -m unittest discover -s tests -v
```

The suite covers the existing Za3bour regressions plus the Groq client:
message structure, request parameters, success, refusal, rate-limit retry,
rate-limit exhaustion, timeout, authentication/model errors without retries,
context-length trimming, vision payload shape, fact extraction and the
optional embedding fallback.

Live Groq, Discord and PostgreSQL calls were not run in this environment
because no API key, Discord token or database is available here. The model ID
itself was verified in the official GroqCloud documentation.

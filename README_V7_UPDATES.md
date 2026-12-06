# Za3bour AI — V7 Development Report

> **Note:** the AI provider has since migrated from Gemini/OpenRouter to
> **GroqCloud** (`qwen/qwen3.8-27b`). See `README_GROQ_MIGRATION.md` for the
> current setup. This file is kept as the historical V7 report.

## 1. What changed

| Area | Change |
|---|---|
| Rule refusals | `GeminiClient.ask_detailed()` classifies results as `ok` / `refusal` / `error`. `build_ai_reply()` uses a varied Shami refusal pool for rule refusals and a **separate** technical-failure pool. Moderation still runs first and is untouched. |
| English Discord presentation | Mood/activity names shown in Discord are English (`Happy`, `Sad`, `Tired`, `Sick`, `Bored`, `Gaming`, `Watching a Movie`, `Idle`, `Resting`). Conversation text remains Arabic/Shami. `🎮 \| /zaboor` removed from Presence. |
| `/zaboor_mood` | No internal emotion vector fields anymore (`affection=…`, `العواطف النشطة` removed from the public embed). Image is resolved from a single mood/activity snapshot. |
| Mood images | Explicit map in `activity_core.py`, absolute paths relative to `BASE_DIR`, fallback to `mood/normal.png`, error logged if an image is missing. Movie activity always uses `mood/Movie.jpg`. Fixed dominant-mood ties by resetting other emotion axes on explicit mood changes. |
| Memory | `memory_core.py` + `ZaboorBot._remember_explicit_information()` detect explicit save requests, extract Barbie/Horror preferences, merge values without duplicates, persist `share_scope` (`private` / `on_ask` / `public`), confirm only after a successful write. `_resolve_fact_target()` uses mentions first, then names — never the asker by default. `/zaboor_ask` and message context use viewer-aware facts. |
| Daily image limit | Atomic DB upsert (`consume_image_slot`) with per-member/day UTC+zone quota (default 2, `Europe/Berlin`). Excess attachments removed via `message.edit(attachments=…)` first; message deletion only as a last resort, and notices never claim a deletion that failed. In-memory lock fallback if DB is down. |
| Proactive | Up to 3 generated attempts with rotating style hints, similarity check against 20 stored messages, DB-backed fingerprints, deterministic Shami fallback pool. Channel selection/permissions unchanged. |
| Bored interaction | One 10% daily roll per guild, posted only when idle, using `mood/bored.jpg`, two randomly-labelled buttons (2–4 words). First click wins atomically; later clicks get a short ephemeral reply. Both mood and images update; actor + result stored in DB; affinity/annoyance adjusted in a bounded way. Views restored after restart. |
| `/zaboor_knowledge` | Admin-only group (`add`, `update`, `delete`, `search`, `list`) with scope/category choices, source + timestamps, duplicate prevention, secret-like value rejection, and injection into the AI context that never outranks the rules. |
| Web search | Grounding enabled only for questions that plausibly need fresh data (`web_core.needs_web_search`). Real grounding metadata is extracted and rendered as numbered sources (title, site, URL). No invented URLs. |
| `/deep_search` | Topic select → modal → review/confirm → grounded two-stage research → paginated embeds with sources and date. Per-user sessions with owner checks, state locking, and timeout handling; no search before confirmation. |
| Lifestyle | Movie names are AI-generated (no fixed in-code list used for selection), deduplicated by normalized key + similarity + DB history, existence-checked with grounding, max 2 per 24h with minimum gap persisted in `movie_schedule`. Gaming weight raised to 0.50 vs movies 0.20. |
| Health / deployment | `Dockerfile` now runs `server.py` (was the non-existent `bot3.py`); health flags are updated from `on_ready`/`close`. `aiohttp` declared explicitly in `requirements.txt`. |
| Render hotfix | `record_movie` no longer calls the non-existent `make_interval(hours => double precision)`; it uses `interval * double precision`. A Gemini 429/quota error now pauses all AI calls for `GEMINI_RATE_LIMIT_COOLDOWN` seconds and returns a dedicated natural reply instead of repeated error logs. |
| Provider fallback | When Gemini is rate-limited, `OpenRouterClient` replies through an OpenAI-compatible OpenRouter endpoint using keys from environment variables only (primary + up to 10 numbered keys with per-key cooldown). Gemini stays the first choice; fallback only runs on quota/429 or when Gemini is unavailable. |

## 2. Files modified

- `bot.py`
- `database.py`
- `requirements.txt`
- `Dockerfile`

## 3. New files

- `memory_core.py`
- `activity_core.py`
- `web_core.py`
- `migrations/001_v7_features.sql`
- `tests/test_regression.py`
- `README_V7_UPDATES.md`

All files were backed up before editing to `C:\Users\Sulim\Desktop\Za3bour\Za3bour-Bot-master-backup-20261129-170536`.

## 4. Database migration

`database.py` applies the additive migration automatically at startup; `migrations/001_v7_features.sql` contains the same statements for manual application. No `DROP`, `TRUNCATE` or bulk delete is used. New tables: `daily_image_counts`, `zaboor_knowledge`, `proactive_history`, `movie_history`, `movie_schedule`, `bored_daily_roll`, `bored_interactions`; new column `user_facts.share_scope` defaults to `private`.

## 5. Environment variables

Required (unchanged): `DISCORD_TOKEN`, `GEMINI_API_KEY`, `DATABASE_URL`.

New optional variables with defaults:

| Variable | Default | Purpose |
|---|---|---|
| `IMAGE_DAILY_LIMIT` | `2` | images allowed per member per day |
| `IMAGE_LIMIT_TIMEZONE` | `Europe/Berlin` | quota day boundary (falls back to UTC) |
| `BORED_DAILY_PROBABILITY` | `0.10` | daily bored-message chance |
| `BORED_CHECK_INTERVAL_SECONDS` | `300` | bored-loop check interval |
| `BORED_CHANNEL_ID` | `0` | explicit bored channel (falls back to guild config `bored_channel_id`, then `ai_chat_channel_id`) |
| `WEB_SEARCH_ENABLED` | `true` | enable grounded web search |
| `GEMINI_RATE_LIMIT_COOLDOWN` | `120` | seconds to pause Gemini after a 429/quota response |
| `OPENROUTER_API_KEY`, `OPENROUTER_API_KEY_1` … `_10` | unset | fallback provider keys; never hard-coded |
| `OPENROUTER_MODEL` | `openrouter/free` | fallback model slug — must be `provider/model` (bare `:free` is invalid and auto-corrected to the default) |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | fallback endpoint |
| `OPENROUTER_REQUEST_TIMEOUT` | `60` | fallback request timeout |
| `OPENROUTER_KEY_COOLDOWN` | `60` | per-key cooldown after failure |
| `DEEP_SEARCH_TIMEOUT_SECONDS` | `600` | interactive session timeout |
| `DEEP_SEARCH_MAX_TOKENS` | `4000` | deep report token cap |
| `MOVIE_MIN_GAP_HOURS` | `6` | minimum gap between movies |
| `MOVIE_MAX_PER_24H` | `2` | movie cap per 24h |
| `MOVIE_SUGGEST_ATTEMPTS` | `4` | max AI attempts to find a fresh movie |
| `PROACTIVE_MAX_ATTEMPTS` | `3` | max proactive generation attempts |
| `PROACTIVE_SIMILARITY_THRESHOLD` | `0.72` | duplicate rejection threshold |

Existing variables (`GEMINI_MODEL`, `GEMINI_REQUEST_TIMEOUT`, `LIFESTYLE_WEIGHT_*`, etc.) are unchanged in meaning; lifestyle weight defaults were rebalanced.

## 6. Tests actually executed

Command: `python -m unittest discover -s tests -v` — **17 tests, all passing** (exit code 0).

Included: the exact Lara save/restart/mention/retrieval scenario, viewer-scope privacy, refusal vs. technical separation, mood/image mapping with real files present, English-only presentation, absence of internal emotion fields in `/zaboor_mood`, concurrent image-quota enforcement, proactive variety, concurrent single-winner bored claim, button-label word counts, knowledge secret rejection, web-source formatting, movie deduplication, and static safety guards (no `bot3.py`, no `DROP TABLE`, no `TRUNCATE`).

## 7. Honest limitations

- No live Discord gateway, live Gemini calls, or live PostgreSQL instance were available here. Tests use a DB double and dummy credentials; end-to-end behaviour on the real server still needs a live smoke test.
- Image deletion of a single attachment depends on Discord's `Message.edit(attachments=…)` support; if that fails the bot deletes the whole message as a last resort and says so explicitly.
- Web sources depend on Gemini actually returning grounding metadata; if none is returned, a "no reliable source" notice is shown instead of invented links.
- `نسخة.txt`, `نسخة 2.txt`, `مجلد جديد/` and the notes files are historical archives and were left untouched. The notes file that contains plaintext API keys was not modified — those keys should be rotated by the owner.
- No secrets or API keys were added to any delivered file.

# Za3bour AI — Memory & Context Engineering Upgrade

هذا التقرير يشرح التنفيذ الفعلي للأولويات الأربع: إصلاح Diary، Context Compiler + Metrics،
Fact Versioning + Correction Protocol، وEpisodic Memory Ledger. كل ما هو مذكور هنا مبني
على فحص الكود الحالي واختبارات فعلية، وليس على افتراضات.

---

## 1. الملفات

| الملف | النوع |التغيير |
|---|---|---|
| `bot.py` | معدّل | إصلاح Diary، دمج Context Compiler، بروتوكول التصحيح، Episodic Ledger، Metrics |
| `database.py` | معدّل | جداول وطرق جديدة: `diary_posts`, `user_fact_history`, `memory_episodes`، إصدارات الحقائق، استرجاع الأحداث |
| `memory_core.py` | معدّل | `plan_fact_write`, `detect_correction_request`, `remove_fact_items`, `score_fact_match`, `episode_salience` |
| `context_core.py` | **جديد** | `ContextCompiler`, `ContextBudget`, `ContextMetrics`, `ContextCache` |
| `migrations/002_memory_context.sql` | **جديد** | Migration إضافي وآمن (بدون DROP/DELETE/TRUNCATE) |
| `tests/test_context_core.py` | **جديد** | اختبارات الميزانية والترتيب والحذف والـCache |
| `tests/test_memory_context.py` | **جديد** | اختبارات الإصدارات والتصحيح وأهمية المواقف |
| `tests/test_regression.py` | معدّل | اختبارات Diary، التصحيح، وEpisodic |
| `.env.example` | معدّل | متغيرات السياق والذاكرة الاختيارية |

لا مكتبات جديدة، ولا تغيير في Java أو Node أو أي جزء غير بايثون.

---

## 2. الأولوية الأولى: إصلاح تسريب `_diary_loop`

### 2.1 تتبع مسار البيانات الفعلي

الكود القديم كان:

```python
channel = self.get_channel(diary_channel_id)          # ليس مقيّدًا بالسيرفر
rows = await conn.fetch(
    "SELECT user_id, fact_value FROM user_facts "
    "WHERE guild_id=$1 ORDER BY RANDOM() LIMIT 3", int(guild_id_str))
recent_facts = [f"عضو: {r['fact_value']}" for r in rows]
prompt += "بعض الأشياء التي عرفتها عن الأعضاء مؤخراً:\n" + ...
```

المشاكل المؤكدة:

1. **تسريب بين الأعضاء:** الاستعلام لم يقرأ `share_scope` إطلاقًا، فحقائق `private` و`on_ask`
   كانت تُحقن في تدوينة تُنشر في قناة عامة.
2. **تسريب بين السيرفرات:** `self.get_channel()` يبحث في كل السيرفرات، فقد تعود قناة من سيرفر
   آخر إذا تكرر المعرف أو أخطأ الإعداد.
3. **`user_id` مقروء لكن غير مستخدم**، ما يدل على أن العزل لم يكن جزءًا من التصميم.
4. **لا Idempotency:** إعادة تشغيل المهمة أو إعادة اتصال Discord قد تنشر تدوينة مكررة.
5. **خطأ سيرفر واحد يوقف الدورة كلها** وينام 12 ساعة.

### 2.2 الإصلاح

- القناة تُحل داخل سيرفرها فقط:
  `guild = self.get_guild(guild_id)` ثم `channel = guild.get_channel(diary_channel_id)`.
- الحقائق المسموح قراءتها:
  `WHERE guild_id=$1 AND share_scope='public' AND status='active'` فقط.
  `private` و`on_ask` ممنوعتان من التدوينة نهائيًا.
- كل قيمة تمر عبر `_sanitize_memory_fact()`، ولا يُذكر `user_id` في الـPrompt.
- تعليمات صريحة للنموذج: ممنوع ذكر أسماء أو IDs أو معلومات خاصة.
- Slot واحد لكل 12 ساعة:
  - في الذاكرة `_diary_posted_slots` مع `asyncio.Lock` لحجز الـSlot قبل أي طلب AI.
  - في قاعدة البيانات جدول `diary_posts (guild_id, slot_key)` بمفتاح أساسي يمنع التكرار بعد إعادة التشغيل.
- `_diary_running` يمنع تشغيل أكثر من Loop في نفس العملية.
- كل سيرفر داخل `try/except` مستقل، فلا يوقف خطأ سيرفر آخر.
- عند فشل الطلب أو الإرسال يُفرج عن الـSlot في الذاكرة.

### 2.3 اختبارات الخصوصية

- `test_diary_reads_only_public_facts_from_its_own_guild`: يضع حقيقة `private`، وأخرى `on_ask`،
  وأخرى `public`، وحقيقة `public` من سيرفر آخر، ثم يتحقق أن الـPrompt يحتوي العامة فقط.
- `test_diary_does_not_repeat_after_restart_or_concurrent_calls`: استدعاءان متزامنان
  و`asyncio.gather` ثم إعادة تشغيل جديدة بنفس التخزين: تدوينة واحدة فقط.

كلاهما ناجح.

---

## 3. الأولوية الثانية: Context Compiler + Metrics

### 3.1 البنية

`context_core.py` وحدة مستقلة بلا Discord أو DB، وقابلة للاختبار:

- `ContextSection`: مقطع سياق بحقول `kind`, `priority`, `relevance`, `recency`,
  `reliability`, `importance`, `protected`, `scope`, `source`, `tokens`.
- `ContextBudget`: ميزانية من سعة الموديل الفعلية:
  `available = context_window - reserved_output - safety_margin - fixed_tokens`.
  `fixed_tokens` هي الـSystem Prompt الثابت (الشخصية + القواعد) حتى لا تُحسب مرتين.
- `ContextCompiler`:
  - إزالة التكرار عبر SHA-1 للمحتوى.
  - المقاطع `protected` تبقى دائمًا.
  - الباقي يُرتّب بـ`0.45*priority + 0.20*relevance + 0.10*recency + 0.10*reliability + 0.15*importance`.
  - الجشع يختار ما يتسع للميزانية، ويسجل ما حُذف.
  - Fail-open: إذا فشل الترتيب، تُرسل كل المقاطع مرتبة بالأولوية بدل فقدان القواعد.
- `ContextMetrics`: كل الحقول المطلوبة (Build Time, Context Tokens, History Tokens,
  Memory Tokens, Facts, Episodes, Retrieval Time, Cache Hits, Truncations, Failures)
  مع `log_line()` لا يحتوي أي نص محادثة أو ذكرى.
- `ContextCache`: TTL 15 ثانية افتراضيًا، مفتاح إلزامي النطاق، وإبطال عبر Prefix.

### 3.2 الدمج الفعلي

- في `_do_process_message`:
  - `server_context`, `rag_summaries`, `facts_block`, `memory_save_result`,
    `correction_result`, `episodes`, `user_profile` تُجمع كـ`ContextSection` بدل سلاسل نصية عشوائية.
  - الميزانية تُشتق من `self.ai_client.adapter.capabilities.context_window`.
  - يُسجل سطر `[CONTEXT]` بالمعرفات والإحصاءات فقط.
- في `BaseAIClient._chat_completion`:
  - Preflight Trim إذا تجاوز الـPrompt ميزانية الموديل، قبل انتظار خطأ 400.
  - سطر بدء الطلب يحتوي `context_tokens~` و`max_output`.
- إعادة استخدام Embedding:
  - يُحسب مرة واحدة لكل رسالة ويُستخدم في RAG وEpisodic، بدل حسابين.
- Cache:
  - `server_context` بمفتاح `(guild, user, mood, hash(message))`، TTL قصير.
  - `facts_block` بمفتاح `(guild, target, viewer)`.
  - `embedding` بمفتاح `(guild, user, hash(message))`.
  - الإبطال عند أي كتابة حقائق أو تصحيح.

### 3.3 قياس فعلي للـCompiler

بيانات صناعية (Static Prompt ≈ 5868 Token، Dynamic ≈ 2042 Token). القياس شغّل الكود الفعلي:

| Context Window | Budget | Kept | Dropped | Context Tokens | Truncations |
|---|---|---|---|---|---|
| 10000 | 620 | facts, episodes, profile | server, rag | 493 | 2 |
| 11000 | 1620 | facts, server, episodes | profile, rag | 1588 | 2 |
| 12000 | 2620 | كلها | — | 2043 | 0 |
| 32768 | 23388 | كلها | — | 2043 | 0 |

هذا قياس لمنطق الميزانية وليس لزمن الاستجابة الحي؛ لا يوجد Token حقيقي أو Discord هنا.
عند وجود نافذة صغيرة جدًا قد يستهلك الـSystem Prompt الثابت الميزانية كلها؛ لهذا السبب
تظهر Truncations بدل إرسال طلب يتجاوز الحد.

---

## 4. الأولوية الثالثة: Fact Versioning + Correction Protocol

### 4.1 التخزين

`user_facts` يبقى جدول الحالة الحالية (نسخة واحدة لكل مفتاح)، وأُضيفت أعمدة:

`category`, `importance`, `source_message_id`, `version`, `status`, `superseded_at`.

وجدول جديد `user_fact_history` Append-only يحتوي كل نسخة سابقة مع السبب والمصدر.
لا يوجد أي حذف للتاريخ. `get_user_facts` و`get_user_facts_for_viewer` يستبعدان
`superseded` و`retracted`.

### 4.2 `plan_fact_write`

قرار نقي وقابل للاختبار:

- لا توجد حقيقة → `insert`.
- نفس القيمة والحالة → `touch` (بدون أرشفة).
- قيمة جديدة → `supersede` مع أرشفة النسخة القديمة و`version + 1`.
- `retracted` / `disputed` → `retract` / `dispute` مع أرشفة الحالة السابقة.
- حقيقة كتبها العضو بنفسه + تخمين AI بثقة أقل من 0.95 → `ignore`، أي لا يمسح كلام العضو.

هذه القاعدة الأخيرة تعالج مشكلة أن `GREATEST(confidence)` القديمة كانت تحمي الثقة الخاطئة.

### 4.3 بروتوكول التصحيح

`detect_correction_request` يتعرف على صيغ مثل:
«كانت مزحة»، «مو صحيح»، «صحح»، «لم أعد أحب...»، «اسمي الصحيح...»، «توقفت عن...».

في `_apply_member_correction`:

1. صاحب المعلومة هو كاتب الرسالة افتراضيًا.
2. إذا ذكر عضوًا آخر: يُرفض إلا إذا كان الكاتب Administrator والسيرفر واضح.
3. تُسترجع حقائق الهدف فقط، وتُرتّب بـ`score_fact_match`.
4. إذا لم تتجاوز الثقة الحد 0.45 → لا تدخل، ويجيب النموذج طبيعيًا.
5. نوع العملية:
   - إلغاء → `retracted`.
   - «لم أعد/ما عاد/توقفت» → حذف العنصر من القيمة، وإذا فرغت → `retracted`.
   - قيمة جديدة واضحة → إصدار جديد `active`.
   - غامضة → `disputed` وطلب التوضيح، بدون اختراع Value.
6. لا يُؤكد النجاح إلا بعد `saved=True` من قاعدة البيانات.
7. يُبطل Cache الحقائق والسياق.

### 4.4 الاختبارات

- تصحيح لارا من الألعاب إلى «Horror games» مع بقاء «Barbie games» في التاريخ.
- تصحيح الاسم إلى «محمد».
- عضو غير مخوّل يحاول تعديل حقائق لارا → رفض.
- تصحيح غامض → `disputed` وبنفس القيمة القديمة.

كلها ناجحة.

---

## 5. الأولوية الرابعة: Episodic Memory Ledger

### 5.1 التخزين

جدول `memory_episodes` يحتوي: `owner_user_id`, `participants BIGINT[]`,
`source_message_ids BIGINT[]`, `summary`, `importance`, `confidence`,
`visibility_scope`, `related_fact_keys`, `related_episode_ids`, `content_hash UNIQUE`,
`embedding VECTOR(768)`, `event_timestamp`, `access_count`.

### 5.2 متى يُحفظ الموقف؟

لا تُرسل كل رسالة. `EpisodicMemoryLedger` يجمع نافذة محدودة لكل قناة
(`EPISODIC_BUFFER_SIZE=12`)، ويحفظ فقط إذا:

- عدد الرسائل ≥ 4.
- مرّت مدة كافية (`EPISODIC_MIN_INTERVAL_SECONDS=600`).
- `episode_salience` ≥ 0.55: إشارات مثل الضحك، «موقف»، «وعد»، «فزت»، فعالية، عدد مشاركين.
- محادثة فردية تحتاج أهمية أعلى (+0.15)، أو طلبًا صريحًا («احفظ هذا الموقف»).

الملخص يُولّد مرة واحدة (`max_tokens=180`)، ويُخزّن مع Embedding، لا النص الكامل.
`content_hash` يمنع التكرار عند إعادة المعالجة.

### 5.3 الاسترجاع

عند كل رسالة، نفس Embedding المستخدم في RAG يُستخدم للبحث:

- فلترة `guild_id` إلزامية.
- `visibility_scope='server_public'` أو العضو ضمن `participants` أو مالك `private`.
- `max_distance` يمنع ذكر مواقف غير مرتبطة.
- يُحدّث `last_accessed_at` و`access_count` بعد الاسترجاع.
- يُضاف سياق `[مواقف سابقة من ذاكرتي]` إلى الـCompiler بأولوية 65.

### 5.4 الخصوصية

- الحدث المشترك لا يصبح متاحًا للجميع تلقائيًا؛ الافتراضي `participants`.
- ربط الحقائق يقتصر على الحقائق `public` فقط.
- طلب الحذف عبر `/zaboor_profile_delete` يحذف أحداث العضو كمالك، ويزيله من المشاركين
  في أحداث الآخرين دون حذفها.
- الملخص ممنوع من إعادة أسرار أو أسماء أو معرفات.

### 5.5 الاختبارات

- لا موقف من رسالتين عاديتين.
- موقف واحد من نافذة حيّة متعددة المشاركين، والمشاركون صحيحون.
- لا تكرار عند إعادة المعالجة.
- عضو غريب لا يرى الموقف الخاص، ويرى العام فقط.

---

## 6. التكامل بين الأنظمة

```text
Diary Privacy  →  Context Compiler  →  Fact Versioning  →  Episodic Memory
      │                  │                    │                    │
      └── share_scope ───┴── Token Budget ────┴── status/version ──┴── participants
```

في كل رسالة:

1. مدقّق المحتوى يبقى أولًا، والقواعد لا تتحرك.
2. Correction Protocol يعمل قبل حفظ الحقائق الجديدة.
3. Context Compiler يجمع (الخادم + الحقائق + المواقف + RAG + البروفايل + نتيجة الحفظ).
4. AI يُستدعى.
5. الحقائق الجديدة تُستخرج فقط إذا لم يكن هناك تصحيح، وتُحفظ بالنسخ.
6. نافذة الموقف تُسجل في الـLedger.

لا توجد دورة تعيد حفظ نفس الموقف: `content_hash` والحجز بالقفل يمنعان ذلك.

---

## 7. نتائج الاختبارات الفعلية

```text
python -m unittest discover -s tests
Ran 81 tests in 20.5s
OK
```

توزيعها: 57 اختبارًا سابقًا + 2 Diary + 4 تصحيح + 2 Episodic + 8 Context + 8 Memory/Context pure.

لم تُشغّل اختبارات حية على Discord أو PostgreSQL أو مزود AI: لا توجد Token أو قاعدة بيانات
في هذه البيئة. الاختبارات تستخدم Double لقاعدة البيانات وSDK وهميًا، كما كانت الاختبارات السابقة.

---

## 8. معالجة البيانات التي قد تكون تسربت سابقًا

لم يُحذف أو يُعاد ربط أي شيء تلقائيًا، لأن الملكية غير مؤكدة. التوصيات للإدارة:

1. راجع قناة المذكرات يدويًا بحثًا عن تدوينات قديمة تحتوي معلومات أعضاء.
2. لا تحذف رسائل تلقائيًا؛ احذف فقط ما تتأكد أنه خاص.
3. الحقائق القديمة المصدر `ai` وثقتها منخفضة يمكن مراجعتها:
   `SELECT fact_key, confidence, updated_at FROM user_facts WHERE source='ai' ORDER BY confidence ASC;`
4. بعد النشر، أي تدوينة جديدة لا تقرأ إلا الحقائق `public`.
5. إذا شككت في تسريب محدد، استخدم `/zaboor_profile_delete` للعضو المعني بعد موافقته.

---

## 9. التفعيل

- Migration: `database.py` يطبّقها تلقائيًا عند الاتصال. للتطبيق اليدوي:
  `psql "$DATABASE_URL" -f migrations/002_memory_context.sql`.
- المتغيرات الجديدة كلها اختيارية ولها Defaults في `.env.example`.
- لا تحتاج أي مكتبة إضافية: `asyncpg`, `pgvector`, `aiohttp`, `discord.py`, `openai` موجودة سابقًا.

---

## 10. حدود صادقة

- لم أختبر زمن استجابة حي قبل/بعد؛ القياسات الحية تحتاج تشغيلًا على Render مع Token وقاعدة بيانات.
- الـToken Estimate تقريبي (3 أحرف لكل Token) ومتعمّد التحفظ.
- استرجاع المواقف يعتمد على Embedding؛ إذا كان مزود الـEmbedding غير مهيأ، تُتخطى المواقف بهدوء.
- الـLedger يرى الرسائل التي يرد عليها البوت في القنوات المفعّلة، لا كل رسائل السيرفر.
- الـCache في الذاكرة وينتهي مع العملية؛ لا يشارك بين نسخ البوت.
- المذكرات اليومية تُنشر في القناة المحددة؛ إذا كانت القناة عامة فالمحتوى عام، لذلك منعنا الحقائق غير العامة.

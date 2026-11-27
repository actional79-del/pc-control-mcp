# Performance — PC Control MCP 1.3.2

<p><b>English</b> · <a href="#العربية-132">العربية</a></p>

## 1.3.2 against 1.3.1: whole tasks (same PC, same run)

Measured on 2026-11-26 with `tools/bench_tasks.py --runs 30`, each build in a throw-away configuration over local HTTP:
**30 runs per task and build, all correct.** Time = from the first request until the result is in hand or on screen;
p95 = nearest-rank 95th percentile. **These are PC measurements, not ChatGPT measurements.** The last column is an
**estimate**: requests × 2.5 s (the field report's cost per request in ChatGPT) + the measured time.
Raw data: [bench/tasks.json](bench/tasks.json).

| Task | runs | 1.3.1 median / p95 | 1.3.2 median / p95 | requests 1.3.1 → 1.3.2 | pictures KiB 1.3.1 → 1.3.2 | through ChatGPT (estimate) |
|---|---:|---:|---:|---:|---:|---:|
| Find one existing file deep in a 32,000-file folder | 30 + 30 | 2.74 / 2.83 s | 0.95 / 0.98 s | 1 → 1 | — → — | 5.2 → 3.5 s |
| Read two 200-line pages of a 5,000-line file | 30 + 30 | 0.03 / 0.06 s | 0.03 / 0.06 s | 2 → 2 | — → — | 5.0 → 5.0 s |
| Open Calculator, show 2 + 3 = 5, with a picture | 30 + 30 | 1.40 / 1.46 s | 1.19 / 1.48 s | 5 → 4 | 13.0 → 13.0 | 13.9 → 11.2 s |
| Open a program window, tick an option, confirm it in the picture | 30 + 30 | 1.55 / 1.60 s | 1.52 / 1.58 s | 6 → 5 | 8.1 → 8.1 | 16.6 → 14.0 s |

The number of requests includes waiting for the window to appear (`list_windows`), which can vary by one between runs;
the median over 30 runs is shown.

### Through the public tunnel (measured) and in ChatGPT (measured once)

| Request (1.3.2, through the public tunnel, read-only) | runs | median | p95 | reply KiB |
|---|---:|---:|---:|---:|
| one request (server_info) | 30 | 0.25 s | 0.32 s | 3.3 |
| find the app shortcut on the real Desktop (search_files) | 30 | 2.28 s | 2.54 s | 1.6 |
| window picture, preview (take_screenshot) | 30 | 0.43 s | 0.76 s | 90.1 |

In ChatGPT itself (the owner's live checks, two single samples): the same read-only search answered in **3.32 s**, and
in the final review in **4.41 s**, of which **2.015 s** inside the server (the search's ~2 s quick answer). The rest is the
tunnel and ChatGPT; ChatGPT's share cannot be measured from this PC. In 1.3.0 the same request timed out after 120.83 s.

## Long use: processor, memory and logs

`tools/longrun_check.py soak` on the ZIP that was tested (SHA-256 `b85acb3b…`, same `app/` code as the release),
started like the desktop shortcut, 20 cores. Processor = share of the **whole** processor (all cores) used by the app
and its status window. One run per state: 10 + 10 minutes with the window open, 5 + 5 minutes with it closed.

| Window | phase | duration | CPU of the whole processor: median / max | Private Bytes MB: start / end / max | screenshot: median / p95 (n) | log growth |
|---|---|---:|---:|---:|---:|---:|
| open | idle | 10 min | 0.14 % / 1.45 % | 599.0 / 372.0 / 603.7 | — | 0.0 KiB |
| open | screenshot every second | 10 min | 2.24 % / 2.61 % | 371.7 / 400.3 / 402.9 | 107 / 147 ms (600) | 386.9 KiB |
| closed (background) | idle | 5 min | 0.00 % / 0.08 % | 20.6 / 20.6 / 20.8 | — | 0.0 KiB |
| closed (background) | screenshot every second | 5 min | 0.26 % / 0.33 % | 21.5 / 22.7 / 31.7 | 97 / 133 ms (300) | 193.2 KiB |

**Before the window fix** (same window as in 1.3.1): idle 9.56 % of the whole processor (max 12.48 %), 10.95 % while
taking screenshots. Cause: a 7-pixel pulsing dot inside a blurred glass card made Edge redraw the blur on every frame
(about 1.3 cores in the renderer and 0.5 in its GPU process); the page now has no endless animation.

Memory: the Python part stays at 21–31 MB of private memory; 2,000 screenshots in one process: 19 → 29.5 MB by the
750th, then flat (no leak). The status window (Microsoft Edge) holds about 350–600 MB; **Close window, keep running**
frees it (about 21–24 MB in total), while the emergency key, the red frame and approvals keep working.
Log growth: about 660 bytes per request (audit + timing), nothing while idle.

What changed:
- **Search:** an ordinary file or folder inside an already checked folder no longer opens a file handle to find its real
  path (links, junctions and other reparse points still get the full check; protected names and folders stay hidden —
  tested). A full walk of 34,000 entries takes 1.2 s on the PC.
- **Look, act and check in one request:** `input_sequence` with `screenshot_after` returns the target window's picture
  after the last step; the window (position, size, still open) and the permission are checked again before every step;
  when it stops it returns `last_completed_step` so no click is repeated.
- **Window and pane pictures:** `take_screenshot` with `hwnd` returns only that window (its own picture, even when other
  windows cover it), also a pane such as an editor's game view (`list_windows` `children_of`), and `region` inside it.
  A click with an old `shot_id` after the window moved is refused: **STALE SCREENSHOT**, nothing clicked.
- The number of requests in the Calculator and option tasks includes waiting for the window to appear (`list_windows`),
  which varies by one between runs.

## The tool list in ChatGPT

`tools/upgrade_check.py` connects like ChatGPT (dynamic registration, OAuth with PKCE, the approval code) to the OLD
build, keeps the token, updates to the new build on the same configuration and uses the same token:

| Connection made with | after the update, same token | new connection |
|---|---|---|
| 1.3.0 (30 tools) | 31 tools, `input_sequence` works, search page 2 continues page 1 with the cursor, no repeats | 31 tools, same list |
| 1.3.1 (31 tools) | 31 tools, the same checks pass | same list |

So the server always sends the full list; a shorter list in ChatGPT is ChatGPT's saved copy. ChatGPT documents that it
keeps a snapshot of the tools and re-reads them only on **Refresh** (guide, section 5.1). `server_info` now reports
`tools.count` and `tools.list_version` so ChatGPT (or you) can see that its copy is old. The live check in ChatGPT
needs the owner's account: [CHATGPT-CHECK.md](CHATGPT-CHECK.md).

## Two screens with different scaling

Not tested here: this PC has one screen (2560×1600 at 125 %). The capture works in physical pixels with per-monitor DPI
awareness, so a window on a 150 % screen is captured and clicked in its own real pixels. `tools/monitor_check.py` moves a
test window to every connected screen, clicks its button through a window screenshot and checks that a screenshot from the
previous screen is refused after the move. On this PC: 1 screen, click correct.

---

<div dir="rtl">

<a id="العربية-132"></a>

## 1.3.2 مقابل 1.3.1: مهام كاملة (الحاسوب نفسه والتشغيل نفسه)

قيست في 26 نوفمبر 2026 بالأمر `tools/bench_tasks.py --runs 30`، وكل بناء بإعدادات مؤقتة عبر HTTP محلي.
- **30 تشغيلًا لكل مهمة ولكل بناء، وكلها صحيحة.**
- الزمن من أول طلب حتى تصبح النتيجة في اليد أو على الشاشة، وp95 هو المئين 95 بالترتيب الأقرب.
- **هذه قياسات على الحاسوب، لا قياسات من ChatGPT.**
- العمود الأخير **تقدير**: الطلبات × 2.5 ثانية (كلفة الطلب في ChatGPT حسب التقرير الميداني) + الزمن المقيس.
- البيانات الخام: [bench/tasks.json](bench/tasks.json).

| المهمة | العينات | 1.3.1 الوسيط / p95 | 1.3.2 الوسيط / p95 | الطلبات 1.3.1 ← 1.3.2 | الصور KiB 1.3.1 ← 1.3.2 | عبر ChatGPT (تقدير) |
|---|---:|---:|---:|---:|---:|---:|
| إيجاد ملف موجود في عمق مجلد فيه 32000 ملف | 30 + 30 | 2.74 / 2.83 s | 0.95 / 0.98 s | 1 ← 1 | — ← — | 5.2 ← 3.5 s |
| قراءة صفحتين من 200 سطر من ملف فيه 5000 سطر | 30 + 30 | 0.03 / 0.06 s | 0.03 / 0.06 s | 2 ← 2 | — ← — | 5.0 ← 5.0 s |
| فتح الحاسبة وإظهار 2 + 3 = 5 مع صورة | 30 + 30 | 1.40 / 1.46 s | 1.19 / 1.48 s | 5 ← 4 | 13.0 ← 13.0 | 13.9 ← 11.2 s |
| فتح نافذة برنامج وتفعيل خيار والتحقق منه في الصورة | 30 + 30 | 1.55 / 1.60 s | 1.52 / 1.58 s | 6 ← 5 | 8.1 ← 8.1 | 16.6 ← 14.0 s |

عدد الطلبات يشمل انتظار ظهور النافذة (`list_windows`)، وقد يختلف بطلب واحد بين التشغيلات، والمعروض هو الوسيط على 30 تشغيلًا.

### عبر النفق العام (مقيس) وفي ChatGPT (مقيس مرة واحدة)

| الطلب (1.3.2، عبر النفق العام، قراءة فقط) | العينات | الوسيط | p95 | الرد KiB |
|---|---:|---:|---:|---:|
| one request (server_info) | 30 | 0.25 s | 0.32 s | 3.3 |
| find the app shortcut on the real Desktop (search_files) | 30 | 2.28 s | 2.54 s | 1.6 |
| window picture, preview (take_screenshot) | 30 | 0.43 s | 0.76 s | 90.1 |

في ChatGPT نفسه (فحصان حيّان أجراهما المالك، كل منهما عيّنة واحدة):
- أجاب البحث نفسه في وضع القراءة خلال **3.32 ثانية**.
- وفي المراجعة النهائية خلال **4.41 ثانية**، منها **2.015 ثانية** داخل الخادم، وهي الإجابة السريعة للبحث بعد نحو ثانيتين.
- الباقي للنفق وChatGPT، ولا يمكن قياس نصيب ChatGPT من هذا الحاسوب.
- في 1.3.0 انتهت مهلة الطلب نفسه بعد 120.83 ثانية.

## الاستخدام الطويل: المعالج والذاكرة والسجلات

القياس بالأمر `tools/longrun_check.py soak` على الحزمة التي اختُبرت (SHA-256 `b85acb3b…`، بكود `app/` نفسه الموجود في الإصدار)، بعد تشغيلها كما يشغّلها اختصار سطح المكتب، على 20 نواة.
- المعالج = نصيب الأداة ونافذة حالتها من **المعالج كله** (كل الأنوية).
- تشغيل واحد لكل حالة: 10 + 10 دقائق والنافذة مفتوحة، و5 + 5 دقائق والنافذة مغلقة.

| الحالة | المرحلة | المدة | المعالج من الإجمالي: الوسيط / الأعلى | Private Bytes MB: البداية / النهاية / الأعلى | لقطة: الوسيط / p95 (العدد) | نمو السجل |
|---|---|---:|---:|---:|---:|---:|
| مفتوحة | خمول | 10 min | 0.14 % / 1.45 % | 599.0 / 372.0 / 603.7 | — | 0.0 KiB |
| مفتوحة | لقطة كل ثانية | 10 min | 2.24 % / 2.61 % | 371.7 / 400.3 / 402.9 | 107 / 147 ms (600) | 386.9 KiB |
| مغلقة (في الخلفية) | خمول | 5 min | 0.00 % / 0.08 % | 20.6 / 20.6 / 20.8 | — | 0.0 KiB |
| مغلقة (في الخلفية) | لقطة كل ثانية | 5 min | 0.26 % / 0.33 % | 21.5 / 22.7 / 31.7 | 97 / 133 ms (300) | 193.2 KiB |

**قبل إصلاح النافذة** (النافذة نفسها الموجودة في 1.3.1): 9.56% من المعالج كله أثناء الخمول (والأعلى 12.48%)، و10.95% أثناء التقاط الصور.
- السبب: نقطة نابضة بحجم 7 بكسلات داخل بطاقة زجاجية ضبابية جعلت Edge يعيد رسم الضبابية في كل إطار.
- كلّف ذلك نحو 1.3 نواة في عملية العرض و0.5 نواة في عملية الرسوميات.
- لم تعد في الصفحة أي حركة لا تنتهي.

الذاكرة:
- جزء Python يبقى بين 21 و31 MB من الذاكرة الخاصة.
- 2000 لقطة في عملية واحدة: من 19 إلى 29.5 MB حتى اللقطة 750، ثم ثبات تام، فلا تسرّب.
- نافذة الحالة (Microsoft Edge) تحجز نحو 350 إلى 600 MB. زر **أغلق النافذة واستمر بالعمل** يحرّرها (نحو 21 إلى 24 MB في المجموع)، ويبقى مفتاح الطوارئ والإطار الأحمر والموافقات تعمل.

نمو السجل: نحو 660 بايت لكل طلب (التدقيق والأزمنة)، ولا شيء أثناء الخمول.

ما الذي تغيّر:
- **البحث:** الملف أو المجلد العادي داخل مجلد فُحص من قبل لم يعد يُفتح لمعرفة مساره الحقيقي. أما الوصلات والـjunctions ونقاط إعادة التوجيه الأخرى فتخضع للفحص الكامل، وتبقى الأسماء والمجلدات المحمية مخفية، وقد اختُبر ذلك. الاجتياز الكامل لـ34000 مدخل يستغرق الآن 1.2 ثانية على الحاسوب.
- **شاهد ونفّذ وتحقّق في طلب واحد:**
  - `input_sequence` مع `screenshot_after` تعيد صورة النافذة المستهدفة بعد آخر خطوة.
  - قبل كل خطوة تُفحص النافذة من جديد (موضعها وحجمها وأنها ما زالت مفتوحة)، وتُفحص الصلاحية.
  - عند التوقف تعيد `last_completed_step`، فلا تتكرر أي نقرة.
- **صور النوافذ والأجزاء:**
  - `take_screenshot` مع `hwnd` تعيد تلك النافذة وحدها، أي صورتها الخاصة حتى لو غطّتها نوافذ أخرى.
  - تعمل أيضًا على جزء من برنامج مثل مساحة اللعبة في المحرر (`list_windows` مع `children_of`)، ومع `region` داخلها.
  - النقر بـ `shot_id` قديم بعد تحريك النافذة يُرفض بالرسالة **STALE SCREENSHOT**، ولا يُنقر شيء.
- عدد الطلبات في مهمتي الحاسبة والخيار يشمل انتظار ظهور النافذة (`list_windows`)، ويختلف بطلب واحد بين التشغيلات.

## قائمة الأدوات في ChatGPT

تتصل الأداة `tools/upgrade_check.py` كما يتصل ChatGPT بالبناء القديم: تسجيل ديناميكي، وOAuth مع PKCE، ورمز الموافقة. تحتفظ بالرمز، ثم تحدّث إلى البناء الجديد على الإعدادات نفسها، وتستخدم الرمز نفسه:

| الاتصال أُنشئ مع | بعد التحديث بالرمز نفسه | اتصال جديد |
|---|---|---|
| 1.3.0 (30 أداة) | 31 أداة، و`input_sequence` تعمل، والصفحة 2 من البحث تكمل الصفحة 1 بالـ`cursor` بلا تكرار | 31 أداة، والقائمة نفسها |
| 1.3.1 (31 أداة) | 31 أداة، ونجحت الفحوص نفسها | القائمة نفسها |

إذن الخادم يرسل القائمة كاملة دائمًا، والقائمة الأقصر في ChatGPT هي نسخة ChatGPT المحفوظة.
- يوثّق ChatGPT أنه يحتفظ بلقطة من الأدوات، ولا يعيد قراءتها إلا عند **Refresh** (الدليل، القسم 5.1).
- صار `server_info` يعيد `tools.count` و`tools.list_version`، فيستطيع ChatGPT (أو أنت) أن يرى أن نسخته قديمة.
- الفحص الحي في ChatGPT يحتاج حساب المالك: [CHATGPT-CHECK.md](CHATGPT-CHECK.md).

## شاشتان بمقياسين مختلفين

لم يُختبر هنا، فهذا الحاسوب بشاشة واحدة (2560×1600 بمقياس 125%).
- الالتقاط يعمل بالبكسلات الحقيقية مع وعي DPI لكل شاشة، فالنافذة على شاشة بمقياس 150% تُلتقط ويُنقر عليها ببكسلاتها الحقيقية.
- تنقل الأداة `tools/monitor_check.py` نافذة اختبار إلى كل شاشة متصلة، وتنقر زرها عبر لقطة النافذة، وتتحقق أن لقطة الشاشة السابقة تُرفض بعد النقل.
- على هذا الحاسوب: شاشة واحدة، والنقر صحيح.

</div>

---

# 1.3.1 (previous release, kept for comparison)

<p><b>English</b> · <a href="#العربية">العربية (1.3.1)</a></p>

Measured on 2026-11-26 on one Windows 11 PC (125 % scaling, 2560×1600) with `tools/bench.py`: both builds in the
**same run**, each in a throw-away configuration, 30 samples per request. Times are from the client's request to the full
reply. "p95" = 95th percentile. Raw data: [bench/bench.json](bench/bench.json) and the earlier run
[bench/bench-run1.json](bench/bench-run1.json) (which measured 1.3.0 through the tunnel).

## 1. The search that lost its result (priority 1)

Field report: `search_files` for the shortcut on the Desktop answered in 2.5 s with `max_results=1` but timed out after
120 s with `max_results=8`, returning nothing.

**Cause.** The old search walked the whole tree until it found 8 matches. Its 20,000-file stop counted only files whose
**name matched**, so on a large Desktop it never triggered, and there was no time limit.

**Fix.**
- Breadth first: the folder itself first, then each deeper level.
- It answers about 2 s after the first result, and never later than `time_budget_sec` (default 8, at most 60).
- `has_more` + `cursor` continue the same walk: no result is lost or repeated.
- `recursive` and `max_depth` limit the scope.
- Access is re-checked for every folder (a revoke or an expiry narrows it at once).
- A client's `notifications/cancelled` or the emergency key stops the walk.
- Old calls still work unchanged (`path`, `name_pattern`, `max_results`, `truncated`, `files_scanned`).

| Same request: the shortcut on the real Desktop, `max_results=8` | 1.3.0 | 1.3.1 |
|---|---:|---:|
| Through the public tunnel, median / p95 (30 samples) | **25,375 / 45,956 ms** | **2,257 / 2,388 ms** |
| On the PC, warm disk cache (one run) | 12,829 ms | 2,016 ms (`quick_answer`, `has_more`) |
| Time to the first result | — (only at the end) | 0.0 s (`first_result_sec`) |

Also faster on a whole walk: the protected-name check now uses one compiled pattern and a cache (it was about 1.7 million
`fnmatch` calls for 5,000 entries); a complete walk of the 4,500-file test tree went from 1.5 s to 0.9 s.
One small cost: with `max_results=1` the search looks 50 ms further to tell "more exist" (`more_results_confirmed`) from
"that was all", so that request went from 34 to 81 ms.

## 2. Where the time of one request goes (priority 2)

Every reply now carries `_meta.pcc/timing` (request id, tool time, server time), and `logs\timing-<date>.jsonl` keeps one
line per request: queue, tool (screenshots: capture / convert / encode / base64), building the reply, sending, sizes. It has
no arguments, paths, tokens or results — sample: [bench/timing-sample.jsonl](bench/timing-sample.jsonl).

| Request (1.3.1) | on the PC (stdio) | local HTTP | public tunnel | ChatGPT (field report, 1.3.0) |
|---|---:|---:|---:|---:|
| `server_info` | 2 ms | 16 ms | 234 ms | 2,471 ms |
| `list_directory`, 46 entries | 13 ms | 30 ms | 249 ms | 2,662 ms |
| screenshot 800 px | 67 ms | 92 ms | 483 ms | 3,133 ms |

**Conclusion.** The PC and the tunnel together take about 0.25 s; the remaining ~2.2–2.5 s per request in the field test
happen inside ChatGPT, outside this tool. They cannot be made shorter here — only **fewer requests** help. So 1.3.1 adds
`input_sequence`: up to 20 clicks, typing, keys and waits in one request, each step checked like the single tools
(allowed apps, approvals, the target window again before every step), stopping at the first step that fails, when the
window changes, or when the owner revokes or presses the emergency key.

| Task "open Calculator and show 5" (local HTTP, 5 runs, all showed 5) | requests | median |
|---|---:|---:|
| 1.3.0: launch, wait, Esc, type 2, type +, type 3, Enter, read the display, … | 10–11 | 3,540 ms |
| 1.3.1: launch, wait, one `input_sequence`, read the display | 6 | 2,390 ms |

Through ChatGPT, at the ~2.5 s per request measured in the field report, that is roughly **11 × 2.5 ≈ 27 s versus 6 × 2.5
≈ 15 s** (an estimate from those numbers, not measured in ChatGPT).

## 3. Screenshots (priority 2)

Capture, convert and encode take 60–150 ms on the PC; most of the screenshot time is the transfer. `detail: "preview"`
(4,096 colours, up to 1024 px wide) is 94 KiB against 421 KiB for the default 1600 px screenshot (about 4.5 times
smaller) and readable for finding things; capture one window (`hwnd`) or a `region` to read small text. Every screenshot has a `shot_id`; a click can name
it, so its x,y are mapped with **that** screenshot (not another client's later one), and the click is cancelled if the
window under the point changed since.

**Local HTTP** (30 samples)

| Request | 1.3.0 median / p95 (ms) | 1.3.1 median / p95 (ms) | reply KiB |
|---|---:|---:|---:|
| server_info | 16 / 29 | 16 / 29 | 1.3 |
| list_directory (46 entries) | 30 / 39 | 30 / 39 | 10.0 |
| search_files known name, max 1 | 34 / 47 | 81 / 96 | 1.6 |
| search_files known name, max 8 | 1528 / 2061 | 964 / 1155 | 1.4 |
| run_powershell [int](2+3) | 372 / 397 | 350 / 405 | 0.5 |
| screenshot 800 | 99 / 116 | 92 / 106 | 188.4 |
| screenshot 1600 | 156 / 188 | 157 / 177 | 534.0 |
| screenshot preview | — | 95 / 108 | 84.1 |

**stdio** (30 samples)

| Request | 1.3.0 median / p95 (ms) | 1.3.1 median / p95 (ms) | reply KiB |
|---|---:|---:|---:|
| server_info | 2 / 3 | 2 / 3 | 1.3 |
| list_directory (46 entries) | 14 / 16 | 13 / 17 | 10.0 |
| search_files known name, max 1 | 21 / 24 | 78 / 84 | 1.6 |
| search_files known name, max 8 | 1604 / 1741 | 882 / 1283 | 1.4 |
| run_powershell [int](2+3) | 328 / 354 | 325 / 342 | 0.5 |
| screenshot 800 | 81 / 95 | 67 / 82 | 144.1 |
| screenshot 1600 | 137 / 164 | 118 / 125 | 421.3 |
| screenshot preview | — | 78 / 86 | 94.5 |

| Build | requests | median (ms) | shows |
|---|---:|---:|---|
| 1.3.0 | 11 | 3540 | 5, 5, 5, 5, 5 |
| 1.3.1 | 6 | 2390 | 5, 5, 5, 5, 5 |

**Public tunnel** (1.3.1, full)

| Request | median / p95 (ms) | reply KiB |
|---|---:|---:|
| server_info | 234 / 264 | 1.4 |
| list_directory (46 entries) | 249 / 271 | 11.4 |
| search_files known name, max 1 | 308 / 459 | 1.6 |
| search_files known name, max 8 | 2257 / 2388 | 1.6 |
| screenshot 800 | 483 / 567 | 144.1 |
| screenshot 1600 | 743 / 1120 | 421.3 |
| screenshot preview | 457 / 514 | 94.5 |

## 4. Clearer errors and partial results (priority 3)

- `press_keys "+"` failed with *empty key combination*. Now `+`, `plus`, `-`, `=`, `ctrl++`, `ctrl+plus`, `numpad+` work
  (a lone symbol is sent as that character, independent of the keyboard layout); errors say to use `type_text` for text.
- `read_file` with `max_lines=1` said `truncated=false` on a 73-line file. Now: `has_more`, `next_offset_line`,
  `total_lines`, `lines_returned`, and `line_numbering` ("offset_line is 0-based"); pages also go past the size limit.
- `search_files` counters: `entries_visited`, `folders_visited`, `files_name_matched`, `files_content_read`,
  `stopped_reason` (`complete`, `max_results`, `quick_answer`, `time_budget`, `max_entries`, `cancelled`) and
  `more_results_confirmed` ("limit reached" versus "more results really exist"). `files_scanned` keeps its old meaning.

## 5. Tool lists per client

| Client | Tools |
|---|---:|
| HTTP or stdio, any permission mode | 31 (tools are listed in every mode; actions are refused until the owner grants them) |
| stdio started with `--read-only` | 11 (read tools only) |
| ChatGPT in the field report | 15 — exactly the list of version 1.2 |

ChatGPT keeps the tool list from when the connector was created. After an update: refresh the connector, or delete it and
create it again (guide, section 5.1).

## 6. Not measured here

ChatGPT itself (needs the owner's account), several monitors with different scaling, a second PC. To compare on your PC:
`python tools\bench.py --build <old folder> --build . --samples 30 --calc 5 --out bench.json`.

---

<div dir="rtl">

## العربية

قيس الأداء في 26 نوفمبر 2026 على حاسوب Windows 11 واحد (مقياس 125%، ودقة 2560×1600) بالأداة `tools/bench.py`.
- قيس الإصداران في **التشغيل نفسه**، وكل منهما بإعدادات مؤقتة مستقلة، و30 عينة لكل طلب.
- الزمن من إرسال العميل للطلب حتى وصول الرد كاملًا، وp95 هو المئين 95.
- البيانات الخام: [bench/bench.json](bench/bench.json)، والتشغيل الأسبق [bench/bench-run1.json](bench/bench-run1.json) الذي قاس 1.3.0 عبر النفق.

## 1. البحث الذي كان يفقد نتيجته (الأولوية الأولى)

في التقرير الميداني: البحث عن الاختصار على سطح المكتب أجاب في 2.5 ثانية مع `max_results=1`، وانتهت مهلته بعد 120 ثانية مع `max_results=8` بلا أي نتيجة.

**السبب:** كان البحث القديم يجتاز الشجرة كلها حتى يجد 8 نتائج. وحدّ الـ20000 ملف كان يعدّ الملفات التي **يطابق اسمها** فقط، فلا يبلغه أبدًا في سطح مكتب كبير، ولم تكن هناك مهلة زمنية.

**الإصلاح:**
- بحث بالعرض: المجلد نفسه أولًا، ثم كل مستوى أعمق.
- يجيب بعد نحو ثانيتين من أول نتيجة، ولا يتأخر عن `time_budget_sec` (الافتراضي 8، والحد 60).
- `has_more` و`cursor` يستكملان الاجتياز نفسه، بلا فقد ولا تكرار.
- `recursive` و`max_depth` يحددان النطاق.
- تُفحص الصلاحية من جديد عند كل مجلد، فسحب الإذن أو انتهاؤه يضيّق البحث فورًا.
- طلب الإلغاء `notifications/cancelled` من العميل، أو مفتاح الطوارئ، يوقف الاجتياز.
- الاستدعاءات القديمة تعمل كما هي.

| الطلب نفسه: الاختصار على سطح المكتب الحقيقي، `max_results=8` | 1.3.0 | 1.3.1 |
|---|---:|---:|
| عبر النفق العام، الوسيط / p95 (30 عينة) | **25375 / 45956 ms** | **2257 / 2388 ms** |
| على الحاسوب، والقرص في الذاكرة المؤقتة (تشغيل واحد) | 12829 ms | 2016 ms (`quick_answer` مع `has_more`) |
| زمن أول نتيجة | لا يصل إلا في النهاية | 0.0 ثانية (`first_result_sec`) |

وأصبح الاجتياز الكامل أسرع أيضًا: فحص الأسماء المحمية صار نمطًا واحدًا مُجمّعًا مع ذاكرة مؤقتة، بدل نحو 1.7 مليون استدعاء `fnmatch` لكل 5000 مدخل. فانخفض الاجتياز الكامل لشجرة الاختبار (4500 ملف) من 1.5 إلى 0.9 ثانية.

كلفة صغيرة واحدة: مع `max_results=1` ينظر البحث 50 ميلي ثانية إضافية ليميّز «توجد نتائج أخرى» (`more_results_confirmed`) من «هذا كل شيء»، فصار ذلك الطلب 81 ms بدل 34.

## 2. أين يذهب زمن الطلب الواحد (الأولوية الثانية)

- كل رد يحمل الآن `_meta.pcc/timing`: معرّف الطلب، وزمن الأداة، وزمن الخادم.
- الملف `logs\timing-<date>.jsonl` يسجل سطرًا لكل طلب: الانتظار، والأداة (وللقطات: الالتقاط والتحويل والترميز وbase64)، وتجهيز الرد، والإرسال، والأحجام.
- لا يحوي وسائط ولا مسارات ولا رموزًا ولا نتائج. عينة: [bench/timing-sample.jsonl](bench/timing-sample.jsonl).

| الطلب (1.3.1) | على الحاسوب (stdio) | HTTP محلي | النفق العام | ChatGPT (التقرير الميداني، 1.3.0) |
|---|---:|---:|---:|---:|
| `server_info` | 2 ms | 16 ms | 234 ms | 2471 ms |
| `list_directory`، 46 مدخلًا | 13 ms | 30 ms | 249 ms | 2662 ms |
| لقطة 800 بكسل | 67 ms | 92 ms | 483 ms | 3133 ms |

**الخلاصة:** يستغرق الحاسوب والنفق معًا نحو 0.25 ثانية. أما الثواني الباقية (2.2 إلى 2.5) لكل طلب في الفحص الميداني فتحدث داخل ChatGPT، خارج هذه الأداة، ولا يمكن تقصيرها هنا. الذي ينفع هو **تقليل عدد الطلبات**.

لذلك أضاف 1.3.1 الأداة `input_sequence`:
- حتى 20 نقرة وكتابة ومفتاحًا وانتظارًا في طلب واحد.
- كل خطوة تُفحص كالأدوات المفردة: التطبيقات المسموحة، والموافقات، والنافذة المستهدفة من جديد قبل كل خطوة.
- تتوقف عند أول خطوة تفشل، أو إن تغيّرت النافذة، أو إن سحب المالك الإذن أو ضغط مفتاح الطوارئ.

| مهمة «افتح الحاسبة وأظهر 5» (HTTP محلي، 5 تشغيلات، كلها أظهرت 5) | الطلبات | الوسيط |
|---|---:|---:|
| 1.3.0: تشغيل، انتظار، Esc، كتابة 2، كتابة +، كتابة 3، Enter، قراءة الشاشة… | 10 إلى 11 | 3540 ms |
| 1.3.1: تشغيل، انتظار، `input_sequence` واحد، قراءة الشاشة | 6 | 2390 ms |

عبر ChatGPT، وبنحو 2.5 ثانية لكل طلب كما قيس في التقرير الميداني، يعني ذلك تقريبًا **11 × 2.5 ≈ 27 ثانية مقابل 6 × 2.5 ≈ 15 ثانية**. هذا تقدير من تلك الأرقام، ولم يُقس داخل ChatGPT.

## 3. لقطات الشاشة (الأولوية الثانية)

- الالتقاط والتحويل والترميز تستغرق 60 إلى 150 ms على الحاسوب، ومعظم زمن اللقطة هو النقل.
- الخيار `detail: "preview"` (4096 لونًا، وعرض حتى 1024 بكسل) حجمه 94 KiB مقابل 421 KiB للقطة الافتراضية بعرض 1600 بكسل، أي أصغر بنحو 4.5 مرات، ويكفي للبحث عن الأشياء.
- لقراءة النص الصغير التقط نافذة واحدة (`hwnd`) أو منطقة (`region`).
- لكل لقطة `shot_id`. يمكن للنقرة أن تسميه، فتُحسب إحداثياتها على **تلك** اللقطة لا على لقطة لاحقة لعميل آخر، وتُلغى إن تغيّرت النافذة تحت النقطة.

**HTTP محلي** (30 عينة)

| الطلب | 1.3.0 الوسيط / p95 (ms) | 1.3.1 الوسيط / p95 (ms) | الرد KiB |
|---|---:|---:|---:|
| server_info | 16 / 29 | 16 / 29 | 1.3 |
| list_directory (46 مدخلًا) | 30 / 39 | 30 / 39 | 10.0 |
| search_files باسم معلوم، حد 1 | 34 / 47 | 81 / 96 | 1.6 |
| search_files باسم معلوم، حد 8 | 1528 / 2061 | 964 / 1155 | 1.4 |
| run_powershell ‎[int](2+3)‎ | 372 / 397 | 350 / 405 | 0.5 |
| لقطة 800 | 99 / 116 | 92 / 106 | 188.4 |
| لقطة 1600 | 156 / 188 | 157 / 177 | 534.0 |
| لقطة preview | — | 95 / 108 | 84.1 |

**stdio** (30 عينة)

| الطلب | 1.3.0 الوسيط / p95 (ms) | 1.3.1 الوسيط / p95 (ms) | الرد KiB |
|---|---:|---:|---:|
| server_info | 2 / 3 | 2 / 3 | 1.3 |
| list_directory (46 مدخلًا) | 14 / 16 | 13 / 17 | 10.0 |
| search_files باسم معلوم، حد 1 | 21 / 24 | 78 / 84 | 1.6 |
| search_files باسم معلوم، حد 8 | 1604 / 1741 | 882 / 1283 | 1.4 |
| run_powershell ‎[int](2+3)‎ | 328 / 354 | 325 / 342 | 0.5 |
| لقطة 800 | 81 / 95 | 67 / 82 | 144.1 |
| لقطة 1600 | 137 / 164 | 118 / 125 | 421.3 |
| لقطة preview | — | 78 / 86 | 94.5 |

| البناء | الطلبات | الوسيط (ms) | النتيجة |
|---|---:|---:|---|
| 1.3.0 | 11 | 3540 | 5, 5, 5, 5, 5 |
| 1.3.1 | 6 | 2390 | 5, 5, 5, 5, 5 |

**النفق العام** (1.3.1, full)

| الطلب | الوسيط / p95 (ms) | الرد KiB |
|---|---:|---:|
| server_info | 234 / 264 | 1.4 |
| list_directory (46 مدخلًا) | 249 / 271 | 11.4 |
| search_files باسم معلوم، حد 1 | 308 / 459 | 1.6 |
| search_files باسم معلوم، حد 8 | 2257 / 2388 | 1.6 |
| لقطة 800 | 483 / 567 | 144.1 |
| لقطة 1600 | 743 / 1120 | 421.3 |
| لقطة preview | 457 / 514 | 94.5 |

## 4. أخطاء أوضح ونتائج جزئية (الأولوية الثالثة)

- كان `press_keys "+"` يفشل بالخطأ *empty key combination*. الآن تعمل `+` و`plus` و`-` و`=` و`ctrl++` و`ctrl+plus` و`numpad+`. الرمز المفرد يُرسل حرفًا مستقلًا عن تخطيط لوحة المفاتيح، والأخطاء تنصح بـ `type_text` للنص.
- كان `read_file` مع `max_lines=1` يقول `truncated=false` لملف من 73 سطرًا. الآن يعيد `has_more` و`next_offset_line` و`total_lines` و`lines_returned`، و`line_numbering` الذي يوضّح أن `offset_line` يبدأ من الصفر. والصفحات تتجاوز حد الحجم أيضًا.
- عدادات `search_files`: `entries_visited` و`folders_visited` و`files_name_matched` و`files_content_read`، و`stopped_reason`، و`more_results_confirmed` الذي يميّز «بلغ الحد» من «توجد نتائج إضافية فعلًا». ويبقى `files_scanned` بمعناه القديم.

## 5. قوائم الأدوات لكل عميل

| العميل | الأدوات |
|---|---:|
| HTTP أو stdio، في أي وضع صلاحية | 31، تظهر في كل وضع، وتُرفض الأفعال حتى يمنحها المالك |
| stdio بالخيار `--read-only` | 11، أدوات القراءة فقط |
| ChatGPT في التقرير الميداني | 15، وهي قائمة الإصدار 1.2 بالضبط |

يحتفظ ChatGPT بقائمة الأدوات منذ إنشاء الموصّل. بعد التحديث: حدّث الموصّل، أو احذفه وأنشئه من جديد (الدليل، القسم 5.1).

## 6. ما لم يُقس هنا

ChatGPT نفسه (يحتاج حساب المالك)، والشاشات المتعددة بمقاييس مختلفة، وحاسوب ثانٍ. للمقارنة على حاسوبك:
`python tools\bench.py --build <old folder> --build . --samples 30 --calc 5 --out bench.json`.

</div>

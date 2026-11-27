<div dir="rtl">

<p align="center">
  <img src="assets/icon.png" width="96" alt="أيقونة PC Control MCP">
</p>

<h1 align="center">PC Control MCP</h1>

<p align="center">
  <b>دع ChatGPT وClaude وGemini وأي عميل MCP يعمل على حاسوبك بويندوز: محليًا، وبأمان، وبموافقتك فقط.</b><br>
  خادم MCP تستضيفه بنفسك، مع تطبيق سطح مكتب بنقرة واحدة، وتسجيل دخول OAuth 2.1، وصلاحيات لكل تطبيق، وسجل تدقيق كامل.
</p>

<p align="center">تصميم وتطوير <b>Mustafa Al-Abbas</b> · <a href="https://mustafaalabbas.dev">mustafaalabbas.dev</a></p>

<p align="center">
  <img alt="Windows 10/11" src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4?logo=windows&logoColor=white">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white">
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-none-14B8A6">
  <img alt="MCP" src="https://img.shields.io/badge/MCP-HTTP%20%7C%20SSE%20%7C%20stdio-6366F1">
  <img alt="OAuth 2.1 + PKCE" src="https://img.shields.io/badge/auth-OAuth%202.1%20%2B%20PKCE-4F46E5">
  <img alt="Tests" src="https://img.shields.io/badge/tests-161%20unit%20%2B%2016%20real--app-22C55E">
  <img alt="MIT License" src="https://img.shields.io/badge/license-MIT-0EA5E9">
</p>

<p align="center"><a href="README.md">English</a> · <b>العربية</b> · <a href="docs/GUIDE-AR.md"><b>الدليل الكامل</b></a> · <a href="docs/GUIDE.md">Full user guide</a> · <a href="#البدء-السريع">البدء السريع</a> · <a href="#نموذج-الأمان">الأمان</a></p>

---

<p align="center">
  <img src="docs/screenshots/app-ar-dark.png" width="49%" alt="نافذة الحالة، الثيم الداكن">
  <img src="docs/screenshots/app-ar-light.png" width="49%" alt="نافذة الحالة، الثيم الفاتح">
</p>

## يعمل مع تطبيقات الذكاء الاصطناعي

| التطبيق | طريقة الربط | يحتاج نفقًا |
|---|---|:---:|
| **ChatGPT** (الويب وسطح المكتب والجوال) | موصّل MCP بعيد، مع OAuth 2.1 ورمز موافقتك | نعم |
| **Claude** (claude.ai وClaude Desktop والجوال) | موصّل مخصص، مع OAuth 2.1 ورمز موافقتك | نعم |
| **Claude Code** | الأمر `claude mcp add` عبر stdio محلي | لا |
| **Claude Desktop** (الإعداد المحلي) | الملف `claude_desktop_config.json` عبر stdio محلي | لا |
| **Gemini CLI** | الملف `‎~/.gemini/settings.json` عبر stdio محلي | لا |
| **Cursor** و**Windsurf** و**LM Studio** | الملف `mcp.json` عبر stdio محلي | لا |
| **VS Code** (وضع وكيل GitHub Copilot) | إعدادات MCP للمستخدم عبر stdio محلي | لا |
| **Codex CLI** | الملف `‎~/.codex/config.toml` عبر stdio محلي | لا |
| **أي عميل MCP آخر** | stdio، أو HTTP على `/mcp`، أو SSE القديم على `/sse`، برمز مسمّى | اختياري |

زر **ربط تطبيق** في النافذة يعطيك لكل تطبيق خطوات مرتبة وإعدادًا جاهزًا للصق، بالمسارات الصحيحة لحاسوبك.
ويمكن جعل كل تطبيق **للقراءة فقط** على حدة، ويوضح سجل النشاط المباشر أي تطبيق فعل ماذا.

<p align="center">
  <img src="docs/screenshots/connect-ar-light.png" width="80%" alt="ربط تطبيق">
</p>

## التحكم يبقى بيدك

> **اعرف الحدود قبل أن تمنح التحكم.** تطبيق الذكاء الاصطناعي الذي يملك *التحكم بالجهاز* يستطيع ما يستطيعه حساب ويندوز الخاص بك.
> - `run_powershell` يعمل بصلاحياتك، ومرشّحه يبذل جهده لكنه ليس بيئة معزولة.
> - الموافقات والمجلدات المحمية تقلل الأخطاء، لكنها لا تجعل تطبيقًا غير موثوق آمنًا.
> - اقرأ [SECURITY.md](SECURITY.md) و[الحدود](docs/LIMITS.md#العربية)، وفضّل *تطبيقات ومجلدات محددة*، ولا تشغّل الأداة كمسؤول.

| الوضع | ما تستطيعه تطبيقات الذكاء الاصطناعي | المدة |
|---|---|---|
| **قراءة فقط**: الافتراضي عند أول تشغيل، وبعد كل انتهاء مدة أو سحب إذن | الاطلاع، والسرد، والقراءة، والتقاط الشاشة | — |
| **تطبيقات ومجلدات محددة** | التغيير في المجلدات التي تختارها فقط، والفأرة ولوحة المفاتيح في البرامج التي تحددها فقط | من 15 دقيقة إلى 7 أيام، أو حتى تسحب الإذن |
| **التحكم بالجهاز** | الحاسوب كله مثل سطح المكتب البعيد | من 15 دقيقة إلى 7 أيام، أو حتى تسحب الإذن |

- **منح الإذن على هذا الحاسوب فقط:** يُمنح من النافذة، ولا يمنحه أي ذكاء اصطناعي.
  - يظهر عدّاد بالوقت المتبقي.
  - زر **اسحب الإذن الآن** يسترده فورًا من كل التطبيقات.
  - زر **حظر** يقطع تطبيقًا واحدًا.
  - ترى كل تطبيق متصل باسمه.
- **موافقة على هذا الحاسوب قبل الأفعال الحساسة:** الحذف النهائي، وإرسال أي شيء للخارج، وتثبيت البرامج، وإيقاف برنامج.
  - القاعدة نفسها سواء استخدم الذكاء الاصطناعي أداة ملفات، أو أمر PowerShell، أو نقرة على زر.
  - العمليات الجماعية تعرض **معاينة واحدة** فيها اسم كل ملف ووجهته.
  - وقراءة الحافظة إذن مستقل.
- **مفتاح الطوارئ** (Ctrl+Alt+Shift+F12، ويمكن تغييره):
  - يسحب التحكم، ويحرّر زر الفأرة، ويلغي الإدخال المنتظر.
  - قيس زمنه أثناء السحب بنحو 30 ميلي ثانية.
  - ويظهر **إطار أحمر** كلما استخدم الذكاء الاصطناعي الفأرة أو لوحة المفاتيح.

<p align="center"><img src="docs/screenshots/approve-ar-light.png" width="70%" alt="موافقة واحدة لعملية جماعية"></p>

▶ **[شاهد المسار في 30 ثانية](docs/e2e/e2e-permission-flow.mp4)**: منح الإذن، ثم مهمة بموافقة واحدة، ثم سحب الإذن، ثم رفض الطلب التالي.
سُجّل من حزمة الإصدار في مجلد جديد.

التفاصيل: [التوافق](docs/COMPATIBILITY.md#العربية) · [الحدود](docs/LIMITS.md#العربية) · [نتائج الاختبار](docs/TEST_RESULTS.md).

## ماذا تستطيع الأداة

| الأداة | ما يستطيع الذكاء الاصطناعي فعله | في وضع القراءة فقط |
|---|---|:---:|
| `run_powershell` | تشغيل أمر PowerShell بمهلة زمنية وسقف لحجم المخرجات | — |
| `read_file` و`list_directory` و`search_files` و`get_file_info` | قراءة الملفات وسردها والبحث فيها داخل المجلدات المسموحة | ✓ |
| `write_file` | إنشاء الملفات أو استبدالها أو الإلحاق بها داخل المجلدات المسموحة | — |
| `list_processes` و`kill_process` | رؤية البرامج العاملة وإيقافها، مع رفض عمليات النظام | العرض فقط |
| `take_screenshot` | التقاط الشاشة كاملة (كل الشاشات) بصيغة PNG | ✓ |
| `mouse_click` و`mouse_move` و`mouse_scroll` و`type_text` و`press_keys` | استخدام الفأرة ولوحة المفاتيح، والعربية مدعومة | — |
| `server_info` | عرض المجلدات المسموحة والوضع الحالي | ✓ |
| `list_windows` و`focus_window` و`window_action` | إيجاد أي نافذة، وإظهارها، ونقلها، وتغيير حجمها، وتصغيرها، وإغلاقها، بالمعرّف | السرد فقط |
| `ui_inspect` و`ui_action` و`what_is_at` | قراءة أزرار أي برنامج وحقوله وقوائمه بأسمائها وتشغيلها، مع بديل مرئي | الفحص فقط |
| `mouse_drag` | السحب والإفلات، ويتوقف فورًا إن حرّكت الفأرة أو ضغطت مفتاح الطوارئ | — |
| `input_sequence` | حتى 20 نقرة وكتابة ومفتاحًا في طلب واحد، وهو أسرع كثيرًا عبر ChatGPT، وكل خطوة تُفحص كالأدوات المفردة | — |
| `launch_app` و`open_url` | تشغيل أي برنامج أو مستند أو تطبيق، وفتح الصفحات في أي متصفح | — |
| `file_batch` و`delete_path` و`make_directory` | تغييرات كثيرة بموافقة واحدة، والحذف إلى سلة المحذوفات أو نهائيًا بموافقة مستقلة | — |
| `clipboard_get` و`clipboard_set` و`system_info` | الحافظة (قراءتها بإذن مستقل)، ومعلومات النظام | المعلومات فقط |

**أبرز المزايا**

- **تشغيل بنقرة واحدة.** اختصار سطح المكتب يفتح نافذة الحالة، ويشغّل الخادم ونفق HTTPS.
- **أنت توافق على كل ربط بعيد جديد**، برمز لمرة واحدة لا يظهر إلا في النافذة على حاسوبك.
- **التطبيقات المحلية لا تحتاج شبكة إطلاقًا.** تطبيقات سطح المكتب وسطر الأوامر تشغّل الخادم بنفسها عبر stdio.
- **صلاحيات لكل تطبيق.** امنح Claude Code وصولًا كاملًا، واجعل تطبيقًا آخر للقراءة فقط.
- **أسرارك بعيدة عن المتناول.** تُحجب افتراضيًا: `.ssh` و`.env` وملفات keystore، ومديرو كلمات المرور، وبيانات دخول المتصفحات،
  ومجلدات إعدادات أدوات الذكاء الاصطناعي (`.claude` و`.codex` و`.gemini` و`.cursor` وغيرها)، وإعدادات الأداة نفسها. ويبقى الحجب قائمًا حتى عبر الروابط والـ junctions.
- **كل شيء مسجّل** باسم التطبيق. وزر **إيقاف الخادم** أو اختصار STOP يوقف كل شيء دفعة واحدة.
- **بلا أي اعتماديات**: مكتبة Python القياسية فقط. **عربي وإنجليزي**، وثيم داكن وفاتح.

## كيف تعمل

```
 ChatGPT / Claude (web, mobile) ──HTTPS──▶ your tunnel ──▶ 127.0.0.1:8765  /mcp · /sse ─┐
                                                                                       ├─▶ tools on your PC
 Claude Code · Claude Desktop · Gemini CLI · Cursor · VS Code · Codex ── stdio ────────┘
                         OAuth 2.1 + PKCE + approval code · per-app modes · allow-list · audit log
```

<p align="center">
  <img src="docs/screenshots/approval-ar-dark.png" width="49%" alt="صفحة الموافقة، الثيم الداكن">
  <img src="docs/screenshots/approval-ar-light.png" width="49%" alt="صفحة الموافقة، الثيم الفاتح">
</p>

## البدء السريع

**المتطلبات:** ويندوز 10 أو 11، و[Python 3.10 أو أحدث](https://www.python.org/downloads/) مع تفعيل *Add to PATH*.
تطبيقات الويب والجوال (ChatGPT وClaude) تحتاج أيضًا نفقًا (انظر أدناه). أما التطبيقات المحلية فلا تحتاج شيئًا آخر.

1. **نزّل الكود**، أو حمّله ملف ZIP:
   ```powershell
   git clone https://github.com/actional79-del/pc-control-mcp.git
   cd pc-control-mcp
   ```
2. **أنشئ اختصارات سطح المكتب:**
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\install-shortcuts.ps1
   ```
3. **لتطبيقات الويب، اختر نفقًا.** تنشئ الحساب بنفسك:

   | النفق | الحساب | الرابط | التثبيت |
   |---|---|---|---|
   | ngrok (مُستحسن) | مجاني | نطاق ثابت مجاني | `winget install --id Ngrok.Ngrok` ثم `ngrok config add-authtoken <رمزك>` |
   | Cloudflare Quick | بلا حساب | **يتغير في كل تشغيل** | `winget install --id Cloudflare.cloudflared` |
   | Cloudflare Named | حساب ونطاق خاص بك | ثابت على نطاقك | راجع [الدليل](docs/GUIDE-AR.md#4-إعداد-النفق) |

   ```powershell
   python pcctl.py tunnel ngrok --domain your-name.ngrok-free.app
   ```
4. **انقر نقرًا مزدوجًا على _PC Control MCP_**، ثم اضغط **ربط تطبيق** واتبع خطوات تطبيقك.

عند أول تشغيل يُنشأ الملف `config/config.json` بأسرار عشوائية جديدة، وتُضبط المجلدات المسموحة على Documents وDesktop وDownloads الخاصة بك.
تعليمات كل تطبيق بالتفصيل تجدها في **[الدليل الكامل](docs/GUIDE-AR.md#5-ربط-تطبيقات-الذكاء-الاصطناعي)**.

## نموذج الأمان

| الطبقة | التفاصيل |
|---|---|
| الشبكة | يستمع على `127.0.0.1` فقط. الوصول البعيد يمر عبر نفقك وحده، والتطبيقات المحلية تستخدم stdio بلا شبكة إطلاقًا. ونافذة الحالة تعمل على منفذ محلي عشوائي خاص بها لا يمر عبر النفق أبدًا |
| تسجيل الدخول | OAuth 2.1 بتدفق authorization code، و**PKCE S256 إلزامي**، مع تسجيل تلقائي أو بيانات عميل ثابتة. وروابط العودة محصورة في ChatGPT وClaude والعناوين المحلية |
| موافقة بشرية | كل ربط بعيد جديد يحتاج رمزًا لمرة واحدة لا يظهر إلا في النافذة المحلية |
| صلاحيات لكل تطبيق | رموز محلية مسمّاة بالأمر `pcctl.py client add NAME [--read-only]`، وخيار `--read-only` لكل تطبيق محلي يعمل عبر stdio |
| الرموز | رموز وصول صالحة ساعة واحدة، ورموز تجديد تُستخدم مرة واحدة، ولا يُخزَّن منها إلا بصمات SHA-256. وزر "إلغاء الصلاحيات" يلغيها كلها |
| الملفات | كل مسار يُحلّ إلى هدفه الحقيقي قبل فحصه. وتُرفض مسارات UNC و`\\?\` والتدفقات البديلة والأسماء المختصرة 8.3 |
| المحجوب افتراضيًا | `.ssh` و`.env*` وملفات keystore و`*.pem` و`*.key` و`*.kdbx` و`id_rsa*`، وملفات الاعتماد، وقواعد بيانات دخول المتصفحات، وخزائن ويندوز، ومجلدات إعدادات أدوات الذكاء الاصطناعي والأنفاق، ومجلد الأداة نفسه |
| الأوامر | تُحذف متغيرات البيئة التي تبدو أسرارًا، وتُرفض الأوامر التي تذكر ملفات أو مجلدات محمية |
| التدقيق | الملف `logs/audit-YYYY-MM-DD.jsonl`، ويُكتب فيه كل طلب مع اسم التطبيق قبل إرجاع النتيجة |
| الإيقاف الفوري | زر "إيقاف الخادم"، أو اختصار STOP، أو الأمر `pcctl.py stop`. كلها توقف الخادم والنفق وكل جلسة stdio محلية |

**حد يجب أن تعرفه.** `run_powershell` يعمل بصلاحيات مستخدم ويندوز الخاص بك، ومرشّحه يبذل جهده لكنه ليس بيئة معزولة.
استخدم وضع القراءة فقط للتطبيقات التي لا تثق بها تمامًا، أو ضع `"enable_shell": false`. ولا تشغّل الأداة كمسؤول.

## سطر الأوامر

```text
python pcctl.py gui [--read-only] [--tk]        نافذة الحالة (ما يفتحه الاختصار)
python pcctl.py start [--read-only]             التشغيل نفسه في نافذة أوامر
python pcctl.py stop [--revoke]                 إيقاف الخادم والنفق والجلسات المحلية فورًا
python pcctl.py connect <app> [--read-only]     إعداد جاهز لـ chatgpt وclaude وclaude-code وclaude-desktop
                                                وgemini-cli وcursor وvscode وcodex وwindsurf وlmstudio وother
python pcctl.py stdio [--name N] [--read-only]  MCP عبر stdio (تشغّله التطبيقات المحلية بنفسها)
python pcctl.py client add <name> [--read-only] رمز مسمّى لعميل HTTP (يظهر مرة واحدة)
python pcctl.py client list | client remove <name>
python pcctl.py status | credentials | revoke | rotate-secret
python pcctl.py tunnel <none|cloudflare-quick|cloudflare-named|ngrok> [--domain D] [--name N] [--url U]
python pcctl.py read-only <on|off> | add-root <folder> | remove-root <folder>
```

## الاختبارات

```powershell
cd tests
python -m unittest test_pathpolicy test_auth test_tools test_runtime test_ui test_webui test_transports test_permissions test_perf test_long_grant
python -m unittest acceptance.test_real_apps acceptance.test_window_capture -v     # يحرّك الفأرة الحقيقية نحو 30 ثانية
```

161 اختبار وحدة و16 اختبار قبول على نوافذ حقيقية؛ النتائج في **[docs/TEST_RESULTS.md](docs/TEST_RESULTS.md)**، والسرعة في **[docs/PERFORMANCE.md](docs/PERFORMANCE.md)**. وهي تغطي:

- كل أداة.
- تدفق OAuth: PKCE، والأسرار الخاطئة، وقفل رمز الموافقة، وتجديد الرموز وإلغاؤها، وروابط العودة لـ Claude وChatGPT.
- نقلَي stdio وSSE، ووضع القراءة فقط لكل تطبيق.
- محاولات الالتفاف على المسارات، وسجل التدقيق.
- تشغيل النفق، وصفحة الموافقة، ونافذة الحالة وخادمها المحلي الخاص.

وللتحقق الشامل بعميل MCP الرسمي (TypeScript SDK):

```powershell
npm install @modelcontextprotocol/sdk
node tests\smoke_client.mjs           # Streamable HTTP
node tests\smoke_clients.mjs stdio    # stdio، كما يتصل Claude Desktop وCursor وGemini CLI
node tests\smoke_clients.mjs sse      # SSE القديم
```

## إخلاء مسؤولية

هذا مشروع مفتوح المصدر مستقل، **غير تابع لشركات OpenAI أو Anthropic أو Google أو Microsoft أو Cursor أو غيرها من الشركات المذكورة، ولا معتمد منها ولا ممول منها**.
وأسماء منتجاتها علامات تجارية لأصحابها.

إعطاء أي مساعد ذكاء اصطناعي تحكمًا في حاسوبك ينطوي على مخاطر:

- راجع ما تسمح به.
- أبقِ النافذة أمام عينيك.
- أوقف الخادم حين لا تستخدمه.

## الحقوق والترخيص

تصميم وتطوير **Mustafa Al-Abbas**، وموقعه [mustafaalabbas.dev](https://mustafaalabbas.dev).

منشور بـ [ترخيص MIT](LICENSE) © 2026 Mustafa Al-Abbas.

<p align="center"><img src="docs/screenshots/about-ar-light.png" width="60%" alt="نافذة حول"></p>

</div>

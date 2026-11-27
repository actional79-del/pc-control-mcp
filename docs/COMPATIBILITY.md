# What "works with any program" means — tested

<p><b>English</b> · <a href="#العربية">العربية</a></p>

PC Control MCP controls programs in two ways and picks the better one automatically:

1. **Controls (UI Automation)** — the AI reads a window's buttons, fields, menus and lists by name (`ui_inspect`) and operates them
   (`ui_action`): click, type, toggle, select. Fast, exact, unaffected by window position or screen scaling.
2. **Visual control** — screenshot + mouse and keyboard at a position (`take_screenshot`, `mouse_click`, `mouse_drag`, `type_text`).
   Used when a program exposes no controls (games, canvas apps, remote-desktop windows) or when a control refuses an action.
   A control that offers no automation for an action is operated visually at its own position (`ui_action` falls back by itself).

Results from `tests/acceptance/test_real_apps.py` (real windows on Windows 11, 125 % scaling, 2026-11-26):

| Scenario | Result | How it was done | Needs the user? |
|---|:---:|---|---|
| Classic desktop app (WinForms: text box, check box, buttons) | ✅ | Buttons and check box by name; the unnamed text field found by its id from `ui_inspect`, typed into visually | no |
| A **Send** button in that app | ✅ blocked | The click was classified as "send out" and waited for the owner's approval; denied → nothing sent | **yes — approval** |
| Browser (Microsoft Edge) — field and button | ✅ | Field filled and button pressed by name through UI Automation | no |
| Browser — click at a position on a page button | ✅ | Edge ignored synthetic mouse clicks inside pages on the test PC; the tool detected the Chromium browser and activated the element under that point through UI Automation instead | no |
| Graphic window with no controls (canvas) | ✅ | Only 3 automation nodes, nothing to press by name → screenshot of the window + mouse click on the drawn target | no |
| Two windows with the **same title** | ✅ | Choosing by title is refused and both handles are listed; choosing by `hwnd` focuses and clicks the right one; a click naming the wrong window is cancelled | no |
| The window changes between screenshot and click | ✅ | Another window moved over the point → click **cancelled**, nothing clicked, the AI is told to take a new screenshot | no |
| Emergency key pressed during a file drag | ✅ | Drag stopped in **35 ms**; the mouse button was released; waiting requests refused; the next request answered READ-ONLY | no |
| The user moves the mouse during a drag | ✅ | Drag cancelled at once, button released, control back to the user | no |
| Lock screen / sign-in screen | ⛔ by design | Windows blocks all synthetic input there. The tool detects it and answers "NEEDS USER: the PC is locked" instead of failing silently | **yes — unlock** |
| Administrator prompt (UAC, secure desktop) | ⛔ by design | Same: no program can click a UAC prompt. Detected and reported as "NEEDS USER" | **yes — answer the prompt** |
| Programs running as Administrator | ⚠️ | Windows (UIPI) blocks input from a normal-user program to an elevated one. Run the app normally; do not run PC Control MCP as Administrator | **yes** |
| Games using raw input / anti-cheat | ⚠️ not tested | May ignore synthetic input or block it on purpose | possibly |

Lock-screen and UAC behaviour is covered by unit tests with a simulated secure desktop; they were not triggered live
because locking the PC during a test would interrupt the user.

---

<div dir="rtl">

## العربية

تتحكم الأداة في البرامج بطريقتين، وتختار الأنسب تلقائيًا:

1. **عناصر الواجهة (UI Automation):**
   - يقرأ الذكاء الاصطناعي أزرار النافذة وحقولها وقوائمها بأسمائها عبر `ui_inspect`.
   - ثم يشغّلها عبر `ui_action`: نقر، وكتابة، وتبديل، واختيار.
   - هذه الطريقة سريعة ودقيقة، ولا تتأثر بموضع النافذة ولا بتكبير الشاشة.
2. **التحكم المرئي:**
   - لقطة شاشة، ثم الفأرة ولوحة المفاتيح عند موضع محدد (`take_screenshot` و`mouse_click` و`mouse_drag` و`type_text`).
   - تُستخدم حين لا يعرض البرنامج عناصر، مثل الألعاب وتطبيقات الرسم ونوافذ سطح المكتب البعيد، أو حين يرفض عنصرٌ فعلًا ما.
   - وإن كان العنصر لا يدعم الفعل المطلوب، تنتقل `ui_action` تلقائيًا إلى التحكم المرئي عند موضعه.

| السيناريو | النتيجة | كيف تم | يحتاج المستخدم؟ |
|---|:---:|---|---|
| تطبيق مكتبي تقليدي (WinForms) | ✅ | الأزرار ومربع الاختيار بأسمائها، والحقل غير المسمّى بمعرّفه من `ui_inspect` ثم الكتابة فيه مرئيًا | لا |
| زر **Send** في التطبيق نفسه | ✅ محجوب | صُنّفت النقرة "إرسال إلى الخارج" وانتظرت موافقة المالك، وعند الرفض لم يُرسل شيء | **نعم، موافقة** |
| المتصفح (Edge): حقل وزر | ✅ | ملء الحقل وضغط الزر بالاسم عبر UI Automation | لا |
| المتصفح: نقر عند موضع زر في الصفحة | ✅ | تجاهل Edge نقرات الفأرة المصطنعة داخل الصفحات على جهاز الاختبار، فاكتشفت الأداة متصفح Chromium وفعّلت العنصر تحت النقطة عبر UI Automation | لا |
| نافذة رسومية بلا عناصر | ✅ | ثلاث عُقد فقط ولا شيء يُضغط بالاسم، فاستُخدمت لقطة النافذة ثم نقرة فأرة على الهدف المرسوم | لا |
| نافذتان **بالعنوان نفسه** | ✅ | الاختيار بالعنوان مرفوض مع سرد المعرّفين. والاختيار بـ `hwnd` يصيب النافذة الصحيحة، والنقرة على نافذة خاطئة تُلغى | لا |
| تغيّر النافذة بين اللقطة والنقرة | ✅ | تحرّكت نافذة أخرى فوق النقطة، **فأُلغيت النقرة** ولم يُنقر شيء | لا |
| مفتاح الطوارئ أثناء سحب ملف | ✅ | توقف السحب خلال **35 ميلي ثانية**، وحُرّر زر الفأرة، ورُفضت الطلبات المنتظرة، وصار الطلب التالي "قراءة فقط" | لا |
| المستخدم يحرّك الفأرة أثناء السحب | ✅ | أُلغي السحب فورًا، وحُرّر الزر، وعاد التحكم للمستخدم | لا |
| شاشة القفل / تسجيل الدخول | ⛔ بالتصميم | ويندوز يمنع كل إدخال مصطنع هناك. تكتشف الأداة ذلك وتجيب "NEEDS USER: الحاسوب مقفل" | **نعم، فتح القفل** |
| مطالبة صلاحيات المسؤول (UAC) | ⛔ بالتصميم | لا يستطيع أي برنامج الضغط على مطالبة UAC. تُكتشف ويُبلَّغ عنها | **نعم، الرد على المطالبة** |
| برامج تعمل كمسؤول | ⚠️ | ويندوز يمنع الإدخال من برنامج عادي إلى برنامج مرفوع الصلاحيات | **نعم** |
| ألعاب بالإدخال الخام أو مضاد الغش | ⚠️ لم تُختبر | قد تتجاهل الإدخال المصطنع أو تمنعه عمدًا | ربما |

سلوك شاشة القفل ومطالبات UAC مغطى باختبارات وحدة تحاكي سطح المكتب الآمن. ولم يُشغَّل فعليًا، لأن قفل الحاسوب أثناء الاختبار يقاطع المستخدم.

</div>

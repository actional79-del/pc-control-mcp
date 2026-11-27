# Update and roll back

<p><b>English</b> · <a href="#العربية">العربية</a></p>

Your settings and sign-ins live in two folders inside the app folder: `config\` (settings, local token) and `state\`
(connected apps' sign-ins, the permission, the status window's browser profile). Keep them and every AI app stays
connected. Tested: a connection made with 1.3.0 or 1.3.1 keeps working after the update with the same sign-in, and a
connection made with 1.3.2 keeps working after going back to 1.3.1 (`tools/upgrade_check.py`).

## Update (for example 1.3.1 → 1.3.2)

1. In the window press **Revoke now**, then **Stop server** (or use the **STOP** shortcut).
2. Check the download: `python tools\verify_build.py pc-control-mcp-1.3.2.zip <SHA-256 from the release page>`
   (from any copy of the app) — it must say `"files_match": true` and `"expected_sha256_ok": true`.
3. Unzip it **next to** the old folder (do not overwrite the old folder).
4. Copy the folders `config` and `state` from the old app folder into the new `pc-control-mcp-1.3.2` folder.
5. In the new folder: `powershell -ExecutionPolicy Bypass -File .\install-shortcuts.ps1` (the shortcuts now open the
   new version). If **Start with Windows** was on, turn it off and on again in the window so it points to the new folder.
6. Start from the shortcut. In ChatGPT refresh the connector's tool list (guide, section 5.1) and open a **new chat**:
   a chat that was already open keeps the list it started with.
7. Keep the old folder until you are happy with the new version.

## Roll back

1. **Revoke now**, then **Stop server**.
2. In the OLD folder run `install-shortcuts.ps1` again (the shortcuts point back to it).
3. Copy `config` and `state` from the new folder back into the old one if you connected apps or changed settings
   after the update (the old version reads the newer files; it ignores what it does not know).
4. Start from the shortcut; in ChatGPT refresh the tool list again.

Press **Revoke now** before an update or a roll-back: a grant made "until I revoke" in 1.3.2 is a grant with no end in
1.3.1 too.

---

<div dir="rtl">

## العربية

# التحديث والرجوع

إعداداتك وتسجيلات الدخول محفوظة في مجلدين داخل مجلد الأداة:
- `config\`: الإعدادات والرمز المحلي.
- `state\`: تسجيلات دخول التطبيقات المتصلة، والصلاحية، وملف المتصفح الخاص بنافذة الحالة.

احتفظ بهما فيبقى كل تطبيق ذكاء اصطناعي متصلًا. اختُبر ذلك بالأداة `tools/upgrade_check.py`:
- اتصال أُنشئ مع 1.3.0 أو 1.3.1 يستمر بعد التحديث بتسجيل الدخول نفسه.
- اتصال أُنشئ مع 1.3.2 يستمر بعد الرجوع إلى 1.3.1.

## التحديث (مثلًا من 1.3.1 إلى 1.3.2)

1. في النافذة اضغط **اسحب الإذن الآن**، ثم **أوقف الخادم** (أو استخدم اختصار **STOP**).
2. تحقّق من التنزيل: `python tools\verify_build.py pc-control-mcp-1.3.2.zip <SHA-256 من صفحة الإصدار>`. يمكن تشغيله من أي نسخة من الأداة، ويجب أن يظهر `"files_match": true` و`"expected_sha256_ok": true`.
3. فكّ الضغط **بجانب** المجلد القديم، ولا تكتب فوقه.
4. انسخ المجلدين `config` و`state` من مجلد الأداة القديم إلى المجلد الجديد `pc-control-mcp-1.3.2`.
5. في المجلد الجديد نفّذ: `powershell -ExecutionPolicy Bypass -File .\install-shortcuts.ps1`، فتفتح الاختصارات الإصدار الجديد. وإن كان **التشغيل مع ويندوز** مفعّلًا فأطفئه وشغّله من النافذة ليشير إلى المجلد الجديد.
6. شغّل الأداة من الاختصار. في ChatGPT حدّث قائمة أدوات الموصّل (الدليل، القسم 5.1)، ثم افتح **محادثة جديدة**، لأن المحادثة المفتوحة من قبل تبقى على القائمة التي بدأت بها.
7. احتفظ بالمجلد القديم حتى تطمئن إلى الإصدار الجديد.

## الرجوع

1. اضغط **اسحب الإذن الآن**، ثم **أوقف الخادم**.
2. في المجلد القديم نفّذ `install-shortcuts.ps1` من جديد، فتعود الاختصارات إليه.
3. إن ربطت تطبيقات أو غيّرت إعدادات بعد التحديث، فانسخ `config` و`state` من المجلد الجديد إلى القديم. الإصدار القديم يقرأ الملفات الأحدث ويتجاهل ما لا يعرفه.
4. شغّل الأداة من الاختصار، وحدّث قائمة الأدوات في ChatGPT مرة أخرى.

**اضغط «اسحب الإذن الآن» قبل التحديث أو الرجوع:** الإذن الممنوح «حتى أسحب الإذن» في 1.3.2 يبقى إذنًا بلا نهاية في 1.3.1 أيضًا.

</div>

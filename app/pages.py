"""HTML pages shown in the browser: the approval (consent) page and error pages.

Same brand as the status window: indigo-to-teal mark, dark and light themes
(follows the browser), English and Arabic (right-to-left). No scripts, no
external resources, so the page works under a strict Content-Security-Policy.
"""

import html
import urllib.parse

from . import AUTHOR, AUTHOR_URL, VERSION

CSP = ("default-src 'none'; style-src 'unsafe-inline'; img-src data:; form-action 'self' https:; "
       "frame-ancestors 'none'; base-uri 'none'")

LOGO = """<svg class="logo" viewBox="0 0 64 64" aria-hidden="true"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="#6366F1"/><stop offset="1" stop-color="#14B8A6"/></linearGradient></defs>
<rect width="64" height="64" rx="15" fill="url(#g)"/><g fill="none" stroke="#fff" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round">
<rect x="12" y="14" width="40" height="28" rx="4"/><path d="M32 42v6M24 49h16M20.5 23.5l4.5 4.5-4.5 4.5"/><path d="M30 32.5h11"/></g>
<path fill="#fff" d="M45 17.5l1.3 3.2 3.2 1.3-3.2 1.3-1.3 3.2-1.3-3.2-3.2-1.3 3.2-1.3z"/></svg>"""

TEXT = {
    "en": {
        "title": "Allow access to this PC?",
        "lead": "An app is asking to control this computer through PC Control MCP.",
        "app": "App",
        "returns": "Returns to",
        "can": "If you approve, it can:",
        "p_shell": "Run PowerShell commands",
        "p_read": "Read and search files in your allowed folders",
        "p_write": "Create and edit files in your allowed folders",
        "p_proc": "See running programs and stop them",
        "p_screen": "Take screenshots of your screen",
        "p_input": "Use your mouse and keyboard",
        "p_ro": "Read-only mode is on: it can look, but not change anything",
        "warn_t": "Only approve if you started this yourself, just now, from your AI app.",
        "warn_b": "The approval code appears only in the PC Control MCP window on this PC. "
                  "Never type it on any other site and never share it.",
        "code": "Approval code",
        "approve": "Approve",
        "deny": "Deny",
        "wrong_code": "That code is not correct. Check the window on your PC and try again.",
        "safe": "Keys and password folders are always blocked · Every action is logged · Not affiliated with OpenAI, Anthropic or Google",
        "switch": "العربية",
        "credit": "Designed & developed by",
        "err_title": "Request not accepted",
        "err_back": "Start the connection again from your AI app.",
        "done_title": "Access denied",
    },
    "ar": {
        "title": "السماح بالوصول إلى هذا الحاسوب؟",
        "lead": "تطبيق يطلب التحكم في هذا الحاسوب عبر أداة PC Control MCP.",
        "app": "التطبيق",
        "returns": "يعود إلى",
        "can": "إن وافقت، سيستطيع:",
        "p_shell": "تشغيل أوامر PowerShell",
        "p_read": "قراءة الملفات والبحث فيها داخل المجلدات المسموحة",
        "p_write": "إنشاء الملفات وتعديلها داخل المجلدات المسموحة",
        "p_proc": "رؤية البرامج العاملة وإيقافها",
        "p_screen": "التقاط صور للشاشة",
        "p_input": "استخدام الفأرة ولوحة المفاتيح",
        "p_ro": "وضع القراءة فقط مفعّل: يستطيع الاطلاع دون تغيير أي شيء",
        "warn_t": "لا توافق إلا إذا بدأت هذا الطلب بنفسك الآن من تطبيق الذكاء الاصطناعي.",
        "warn_b": "رمز الموافقة يظهر فقط في نافذة الأداة على هذا الحاسوب. "
                  "لا تكتبه في أي موقع آخر ولا تشاركه مع أحد.",
        "code": "رمز الموافقة",
        "approve": "موافقة",
        "deny": "رفض",
        "wrong_code": "الرمز غير صحيح. راجع النافذة على حاسوبك وحاول مرة أخرى.",
        "safe": "مجلدات المفاتيح وكلمات المرور محجوبة دائمًا · كل عملية مسجّلة · غير تابع لشركات OpenAI أو Anthropic أو Google",
        "switch": "English",
        "credit": "تصميم وتطوير",
        "err_title": "لم يُقبل الطلب",
        "err_back": "ابدأ الربط من جديد من تطبيق الذكاء الاصطناعي.",
        "done_title": "تم رفض الوصول",
    },
}

CSS = """
:root{--bg:#F4F6FB;--card:#FFFFFF;--surface2:#F1F4FA;--border:#E1E6EF;--text:#0F172A;--muted:#5B6578;
--primary:#4F46E5;--primary-h:#4338CA;--ok:#16A34A;--warn-bg:#FFF7E6;--warn-bd:#F5C26B;--warn-t:#7A4B00;
--err:#DC2626;--err-bg:#FDECEC;--chip:#EEF0FF;--chip-t:#3730A3;--shadow:0 16px 44px rgba(15,23,42,.10);
--aur1:rgba(99,102,241,.16);--aur2:rgba(20,184,166,.13);--grad:linear-gradient(135deg,#6366F1 0%,#4F8CF0 50%,#14B8A6 100%)}
@media (prefers-color-scheme:dark){:root{--bg:#0B0F19;--card:#131A2A;--surface2:#1B2436;--border:#263247;
--text:#E7EBF3;--muted:#8C97AB;--primary:#6366F1;--primary-h:#7B7EF6;--ok:#22C55E;--warn-bg:#2A2414;
--warn-bd:#6B5420;--warn-t:#F5C76B;--err:#F05252;--err-bg:#2C1518;--chip:#1E2347;--chip-t:#C7CCFF;
--shadow:0 24px 60px rgba(0,0,0,.5);--aur1:rgba(99,102,241,.30);--aur2:rgba(20,184,166,.20)}}
*{box-sizing:border-box}html,body{margin:0}
body{background:radial-gradient(700px 420px at 10% -10%,var(--aur1),transparent 65%),
radial-gradient(640px 420px at 105% 0%,var(--aur2),transparent 65%),var(--bg);background-attachment:fixed;color:var(--text);font:15px/1.6 "Segoe UI Variable Text","Segoe UI",system-ui,-apple-system,
"Noto Sans Arabic",Tahoma,sans-serif;min-height:100vh;display:flex;align-items:flex-start;justify-content:center;padding:32px 16px}
.wrap{width:100%;max-width:520px}
.brand{display:flex;align-items:center;gap:12px;margin:0 4px 18px}
.logo{width:42px;height:42px;flex:none;filter:drop-shadow(0 6px 14px rgba(99,102,241,.4))}
.brand b{font-size:16px}.brand small{display:block;color:var(--muted);font-size:12px;margin-top:-2px}
.brand a{margin-inline-start:auto;color:var(--muted);font-size:13px;text-decoration:none;border:1px solid var(--border);
padding:4px 12px;border-radius:999px}.brand a:hover{color:var(--text)}
.card{background:var(--card);border:1px solid var(--border);border-radius:22px;box-shadow:var(--shadow);padding:30px}
h1{font-size:23px;line-height:1.3;margin:0 0 6px}
.lead{color:var(--muted);margin:0 0 18px}
.who{display:grid;grid-template-columns:auto 1fr;gap:6px 14px;background:var(--surface2);border-radius:12px;padding:12px 16px;margin-bottom:18px}
.who dt{color:var(--muted);font-size:13px}.who dd{margin:0;font-weight:600;overflow-wrap:anywhere}
.chip{display:inline-flex;align-items:center;gap:6px;background:var(--chip);color:var(--chip-t);border-radius:999px;
padding:1px 10px;font:600 13px ui-monospace,"Cascadia Mono",Consolas,monospace;direction:ltr}
h2{font-size:14px;margin:0 0 8px;color:var(--muted);font-weight:600}
ul{list-style:none;margin:0 0 18px;padding:0}
li{display:flex;gap:10px;align-items:flex-start;padding:5px 0}
li i{flex:none;width:20px;height:20px;border-radius:6px;background:var(--surface2);color:var(--ok);font:700 12px/20px sans-serif;text-align:center;font-style:normal;margin-top:2px}
li.ro i{color:var(--primary)}
.warn{background:var(--warn-bg);border:1px solid var(--warn-bd);color:var(--warn-t);border-radius:12px;padding:12px 14px;margin-bottom:20px;font-size:14px}
.warn b{display:block;margin-bottom:2px}
label{display:block;font-weight:600;font-size:14px;margin-bottom:6px}
input[name=approval_code]{width:100%;font:600 24px ui-monospace,"Cascadia Mono",Consolas,monospace;letter-spacing:4px;text-align:center;
direction:ltr;text-transform:uppercase;padding:12px;border-radius:12px;border:1.5px solid var(--border);background:var(--surface2);color:var(--text);outline:none}
input[name=approval_code]:focus{border-color:var(--primary);box-shadow:0 0 0 4px color-mix(in srgb,var(--primary) 22%,transparent)}
.err{background:var(--err-bg);color:var(--err);border-radius:10px;padding:9px 12px;margin:0 0 12px;font-size:14px;font-weight:600}
.btns{display:flex;gap:10px;margin-top:16px}
button{flex:1;font-weight:600;font-size:15px;font-family:inherit;border-radius:12px;padding:12px;cursor:pointer;border:1px solid var(--border);background:transparent;color:var(--text)}
button.primary{background:var(--grad);border:0;color:#fff;flex:2;box-shadow:0 10px 26px rgba(79,140,240,.35)}
button.primary:hover{filter:brightness(1.08)}button:hover{filter:brightness(1.05)}
.foot{color:var(--muted);font-size:12px;text-align:center;margin-top:16px}
.credit{color:var(--muted);font-size:12px;text-align:center;margin-top:6px}.credit b{color:var(--text)}
.credit a{color:var(--muted);text-decoration:none}.credit a:hover{color:var(--text)}
.ltr{direction:ltr;unicode-bidi:isolate}
"""


def pick_lang(explicit="", accept_language=""):
    if explicit in TEXT:
        return explicit
    return "ar" if (accept_language or "").strip().lower().startswith("ar") else "en"


def _shell(lang, title, body, switch_href=""):
    t = TEXT[lang]
    d = "rtl" if lang == "ar" else "ltr"
    switch = f'<a href="{html.escape(switch_href)}">{t["switch"]}</a>' if switch_href else ""
    return f"""<!doctype html><html lang="{lang}" dir="{d}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark">
<meta name="referrer" content="no-referrer"><title>{html.escape(title)} · PC Control MCP</title><style>{CSS}</style></head>
<body><main class="wrap"><div class="brand">{LOGO}<div><b class="ltr">PC Control MCP</b><small class="ltr">v{VERSION}</small></div>{switch}</div>
{body}<p class="foot">{t["safe"]}</p>
<p class="credit">{t["credit"]} <b class="ltr">{html.escape(AUTHOR)}</b> · <a class="ltr" href="{html.escape(AUTHOR_URL)}" target="_blank" rel="noopener noreferrer">{html.escape(AUTHOR_URL.split("//")[-1])}</a></p></main></body></html>"""


def consent(req_id, pending, cfg, lang="en", error_key=""):
    e = html.escape
    t = TEXT[lang]
    host = urllib.parse.urlsplit(pending["redirect_uri"]).netloc
    ro = cfg.read_only
    perms = []
    if ro:
        perms.append(("ro", "👁", t["p_ro"]))
        perms.append(("", "✓", t["p_read"]))
        if cfg.get("enable_screenshot", True):
            perms.append(("", "✓", t["p_screen"]))
    else:
        if cfg.get("enable_shell", True):
            perms.append(("", "✓", t["p_shell"]))
        perms += [("", "✓", t["p_read"]), ("", "✓", t["p_write"]), ("", "✓", t["p_proc"])]
        if cfg.get("enable_screenshot", True):
            perms.append(("", "✓", t["p_screen"]))
        if cfg.get("enable_input", True):
            perms.append(("", "✓", t["p_input"]))
    items = "".join(f'<li class="{c}"><i>{ic}</i><span>{e(txt)}</span></li>' for c, ic, txt in perms)
    err = f'<p class="err" role="alert" data-error="{e(error_key)}">{e(t[error_key])}</p>' if error_key else ""
    other = "en" if lang == "ar" else "ar"
    switch = "authorize?" + urllib.parse.urlencode({"req": req_id, "lang": other})
    body = f"""<section class="card">
<h1>{t["title"]}</h1><p class="lead">{e(t["lead"])}</p>
<dl class="who"><dt>{t["app"]}</dt><dd class="ltr">{e(pending["client_name"])}</dd>
<dt>{t["returns"]}</dt><dd><span class="chip">🔒 {e(host)}</span></dd></dl>
<h2>{t["can"]}</h2><ul>{items}</ul>
<div class="warn" role="note"><b>⚠ {e(t["warn_t"])}</b>{e(t["warn_b"])}</div>
<form method="post" action="authorize" autocomplete="off">
<input type="hidden" name="req_id" value="{e(req_id)}"><input type="hidden" name="lang" value="{lang}">
<label for="code">{t["code"]}</label>{err}
<input id="code" name="approval_code" placeholder="XXXX-XXXX-XXXX" required maxlength="20" autofocus
 autocomplete="one-time-code" spellcheck="false" autocapitalize="characters" inputmode="text">
<div class="btns"><button class="primary" type="submit" name="decision" value="approve">{t["approve"]}</button>
<button type="submit" name="decision" value="deny" formnovalidate>{t["deny"]}</button></div>
</form></section>"""
    return _shell(lang, t["title"], body, switch)


def error(lang, message, title_key="err_title"):
    t = TEXT[lang]
    body = f"""<section class="card"><h1>{t[title_key]}</h1>
<div class="err" role="alert">{html.escape(message)}</div><p class="lead">{t["err_back"]}</p></section>"""
    return _shell(lang, t[title_key], body)

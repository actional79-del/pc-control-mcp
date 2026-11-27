"""UI strings (English and Arabic), language and theme detection.

Rules for Arabic strings: no Latin letters, and no neutral punctuation at the
end (a final "." or "…" would be drawn on the wrong side). Tk does not reorder mixed
right-to-left text, so Latin values (URLs, codes, tool names) always live in
their own widgets. tests/test_ui.py enforces this.
"""

import ctypes
import os

STRINGS = {
    "en": {
        "subtitle": "Let your AI apps work on this PC — locally, with your approval",
        "status_connected": "Connected — ready",
        "status_starting": "Opening secure tunnel…",
        "status_off": "Running locally — no tunnel",
        "status_missing": "Tunnel app not installed",
        "status_error": "Tunnel stopped — see details",
        "status_stopped": "Stopped",
        "mode_full": "Full access",
        "mode_ro": "Read-only",
        "card_link": "MCP SERVER URL",
        "link_hint": "Paste this into ChatGPT, Claude or any MCP client as the connector URL.",
        "card_code": "APPROVAL CODE",
        "code_hint": "Type it on the approval page. It changes after every use.",
        "copy": "Copy",
        "copied": "Copied ✓",
        "card_activity": "ACTIVITY",
        "stat_requests": "Requests",
        "stat_blocked": "Blocked",
        "none_yet": "No activity yet",
        "card_tunnel": "TUNNEL",
        "apply": "Apply",
        "tunnel_hint_none": "Local only. Web AI apps cannot reach this PC.",
        "tunnel_hint_cloudflare-quick": "No account needed. The URL changes on every start.",
        "tunnel_hint_cloudflare-named": "Fixed URL on your own domain (Cloudflare account).",
        "tunnel_hint_ngrok": "Fixed free URL (ngrok account).",
        "btn_stop": "Stop server",
        "btn_details": "Connection details",
        "btn_revoke": "Revoke access",
        "btn_audit": "Audit log",
        "btn_guide": "Guide",
        "lang_toggle": "العربية",
        "theme_dark": "Dark",
        "theme_light": "Light",
        "revoke_title": "Revoke access",
        "revoke_body": "Every token your AI apps hold will stop working and they will ask for a new approval. Continue?",
        "details_title": "Connection details",
        "details_warn": "Paste these only into your AI app's connector settings. Never share them.",
        "details_auth": "Authentication: OAuth",
        "reveal": "Show",
        "hide": "Hide",
        "close": "Close",
        "already_running": "PC Control MCP is already running.",
        "footer": "Runs locally · Every action is logged · Not affiliated with any AI company",
    },
    "ar": {
        "subtitle": "اسمح للذكاء الاصطناعي بالعمل على حاسوبك، محليًا وبموافقتك",
        "status_connected": "متصل وجاهز",
        "status_starting": "جارٍ فتح النفق الآمن",
        "status_off": "يعمل محليًا فقط، بلا نفق",
        "status_missing": "برنامج النفق غير مثبت",
        "status_error": "توقف النفق، راجع التفاصيل",
        "status_stopped": "متوقف",
        "mode_full": "وصول كامل",
        "mode_ro": "قراءة فقط",
        "card_link": "رابط الخادم",
        "link_hint": "الصقه في إعدادات الموصّلات عند إنشاء موصّل جديد",
        "card_code": "رمز الموافقة",
        "code_hint": "اكتبه في صفحة الموافقة. يتغير بعد كل استخدام",
        "copy": "نسخ",
        "copied": "تم النسخ ✓",
        "card_activity": "النشاط",
        "stat_requests": "الطلبات",
        "stat_blocked": "المرفوض",
        "none_yet": "لا نشاط بعد",
        "card_tunnel": "النفق",
        "apply": "تطبيق",
        "tunnel_hint_none": "محلي فقط. لا يستطيع المساعد الوصول إلى الحاسوب",
        "tunnel_hint_cloudflare-quick": "بلا حساب، لكن الرابط يتغير في كل تشغيل",
        "tunnel_hint_cloudflare-named": "رابط ثابت على نطاقك الخاص، ويحتاج حسابًا",
        "tunnel_hint_ngrok": "رابط ثابت مجاني، ويحتاج حسابًا",
        "btn_stop": "إيقاف الخادم",
        "btn_details": "بيانات الربط",
        "btn_revoke": "إلغاء الصلاحيات",
        "btn_audit": "سجل التدقيق",
        "btn_guide": "الدليل",
        "lang_toggle": "English",
        "theme_dark": "داكن",
        "theme_light": "فاتح",
        "revoke_title": "إلغاء الصلاحيات",
        "revoke_body": "ستتوقف كل الرموز التي يملكها المساعد، وسيطلب موافقة جديدة. متابعة؟",
        "details_title": "بيانات الربط",
        "details_warn": "الصق هذه القيم في إعدادات الموصّل فقط، ولا تشاركها مع أحد",
        "details_auth": "طريقة المصادقة",
        "reveal": "إظهار",
        "hide": "إخفاء",
        "close": "إغلاق",
        "already_running": "الأداة تعمل مسبقًا",
        "footer": "يعمل محليًا · كل عملية مسجّلة · غير تابع لأي شركة ذكاء اصطناعي",
    },
}

# Keys whose Arabic value is allowed to contain Latin letters (each in its own widget).
LATIN_OK = {"lang_toggle"}


def system_language():
    """'ar' when the Windows display language is Arabic, else 'en'."""
    try:
        lang = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        return "ar" if (lang & 0x3FF) == 0x01 else "en"
    except (AttributeError, OSError):
        return "ar" if os.environ.get("LANG", "").lower().startswith("ar") else "en"


def system_theme():
    """'light' when Windows apps use the light theme, else 'dark'."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return "light" if winreg.QueryValueEx(k, "AppsUseLightTheme")[0] else "dark"
    except OSError:
        return "dark"


def resolve(lang="auto", theme="auto"):
    lang = lang if lang in STRINGS else system_language()
    theme = theme if theme in ("dark", "light") else system_theme()
    return lang, theme


def t(lang, key):
    return STRINGS.get(lang, STRINGS["en"]).get(key) or STRINGS["en"].get(key, key)

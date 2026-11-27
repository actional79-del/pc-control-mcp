// PC Control MCP — status app. Design & development: Mustafa Al-Abbas.
"use strict";

const T = {
  en: {
    language: "العربية", theme: "Theme", about: "About", only: "only", audit_on: "Audit log on",
    cap_url: "MCP server URL", hint_url: "For ChatGPT, Claude and other web apps. Desktop apps need no URL — press Connect an app.",
    cap_code: "Approval code", hint_code: "Type it on the approval page. It changes after every use.",
    copy: "Copy", copied: "Copied to clipboard", requests: "Requests", blocked: "Blocked", no_activity: "No activity yet",
    last_at: "Last call · ", cap_tunnel: "Tunnel", apply: "Apply", cap_session: "This session", cap_activity: "Live activity", live: "Live",
    empty_activity: "Waiting for your AI app… Calls appear here as they happen.",
    audit: "Audit log", guide: "Guide", revoke: "Revoke access", details: "Connection details", stop: "Stop server",
    connect: "Connect an app", connect_sub: "Pick your AI app. Web and mobile apps use the secure URL; desktop and command-line apps run the server locally with no tunnel.",
    no_url: "Start a tunnel first (green status) to get the URL for web apps.", ro_for_app: "Read-only for this app (it can look, not change)",
    credit: "Designed & developed by",
    full: "Full access", ro: "Read-only",
    s_connected: "Connected — ready for your AI apps", s_starting: "Opening a secure tunnel…", s_off: "Running locally",
    s_missing: "Tunnel app not installed", s_error: "Tunnel stopped", s_stopped: "Server stopped",
    d_connected: "Your PC is reachable through {t}. Every new connection needs your approval code.",
    d_starting: "Starting {t}. This usually takes a few seconds.",
    d_off: "No tunnel is selected, so ChatGPT cannot reach this PC yet. Choose a tunnel below.",
    d_missing: "Install it first: {d}", d_error: "{d}", d_stopped: "Nothing is listening any more.",
    t_none: "None — local only", "t_cloudflare-quick": "Cloudflare Quick Tunnel", "t_cloudflare-named": "Cloudflare Named Tunnel", t_ngrok: "ngrok",
    h_none: "Local only. ChatGPT cannot reach this PC.", "h_cloudflare-quick": "No account needed. The URL changes on every start.",
    "h_cloudflare-named": "Fixed URL on your own domain. Needs a Cloudflare account.", h_ngrok: "Fixed free URL. Needs a free ngrok account.",
    details_warn: "Paste these only into your AI app's connector settings. Never share them.",
    show: "Show", hide: "Hide", close: "Close", cancel: "Cancel",
    revoke_body: "Every token ChatGPT holds stops working at once, and it will ask for your approval again.",
    revoked: "All tokens revoked", tunnel_switch: "Switching tunnel…",
    about_tag: "A local MCP server that lets ChatGPT, Claude, Gemini and other AI apps work on your Windows PC — safely, and only with your approval.",
    f_local: "Listens on 127.0.0.1 only", f_auth: "OAuth 2.1 + PKCE + approval code", f_block: "Keys & passwords blocked", f_log: "Every action logged",
    license: "MIT License", not_affiliated: "Independent project · not affiliated with OpenAI, Anthropic or Google.",
    stopped_t: "Server stopped", stopped_b: "The server and the tunnel are off. You can close this window.",
    cap_perm: "Permission", revoke_control: "Revoke now",
    m_read: "Read only", m_read_d: "Look, list, read, screenshots. No changes, no mouse or keyboard.",
    m_scoped: "Selected apps & folders", m_scoped_d: "Changes only in the folders you choose; mouse and keyboard only in the apps you choose.",
    m_full: "Device control", m_full_d: "The whole PC, like remote desktop, for a time you set. Sensitive actions still ask you.",
    p_read: "Read only", p_scoped: "Selected apps & folders", p_full: "Device control",
    pd_read: "AI apps can look but not change anything. Choose a mode below to allow more.",
    pd_scoped: "Folders: {f} · Apps: {a}", pd_full: "Full control of this PC. Press Revoke now or {k} to take it back at once.",
    left: "left", scope_folders: "Folders (one per line)", scope_apps: "Apps", no_apps: "No open apps found",
    duration: "For", grant: "Allow", d_15m: "15 minutes", d_1h: "1 hour", d_4h: "4 hours", d_8h: "8 hours", d_24h: "24 hours", d_3d: "3 days", d_7d: "7 days",
    d_forever: "Until I revoke", ago_now: "just now", hide: "Close window, keep running",
    hide_tip: "Frees the window's memory. The server, the emergency key and approvals keep working; open the desktop shortcut to see the window again.", until_revoked: "until you revoke",
    forever_warn: "Device control with no end: any connected AI app can use this PC until you press Revoke now or the emergency key. Use it only for your own apps, and keep the PC locked. Continue?",
    autostart: "Start with Windows", autostart_on: "On", autostart_off: "Off",
    awake_note: "While control is on, the PC does not go to sleep by itself.",
    clip_label: "Clipboard reading:", clip_on: "allowed", clip_off: "off", clip_allow: "Allow 15 min", clip_stop: "Turn off",
    hotkey_label: "Emergency key", change: "Change", save: "Save",
    hotkey_help: "Pressing it anywhere stops the AI at once: control is revoked, held mouse buttons are released and waiting requests are refused.",
    hk_off: "not active",
    cap_clients: "Connected apps", no_clients: "No app has connected yet.", block: "Block", unblock: "Unblock",
    seen: "seen", ago_s: "s ago", ago_m: "min ago", blocked_tag: "blocked", ended: "ended",
    ap_wants: "asks for your approval", ap_timeout: "No answer = No in", allow: "Allow", deny: "Deny",
    ap_more: "… and {n} more",
    k_batch: "Apply these file changes?", k_delete_recycle: "Move to the Recycle Bin?",
    k_delete_permanent: "Delete permanently? This cannot be undone.", k_external_send: "Send something out of this PC?",
    k_install: "Install or uninstall software?", k_process_stop: "Stop a program?", k_clipboard_read: "Read your clipboard?",
    panic_t: "Emergency stop", panic_b: "Control was taken back: every AI app is read-only again, held mouse buttons were released and waiting requests were refused.",
    ok: "OK", granted: "Permission granted", revoked_ctl: "Control revoked — read only",
    version: "Version",
  },
  ar: {
    language: "English", theme: "المظهر", about: "حول", only: "فقط", audit_on: "سجل التدقيق مفعّل",
    cap_url: "رابط الخادم", hint_url: "لـ ChatGPT وClaude وتطبيقات الويب. تطبيقات سطح المكتب لا تحتاج رابطًا: اضغط ربط تطبيق.",
    cap_code: "رمز الموافقة", hint_code: "اكتبه في صفحة الموافقة. يتغير بعد كل استخدام.",
    copy: "نسخ", copied: "نُسخ إلى الحافظة", requests: "الطلبات", blocked: "المرفوض", no_activity: "لا نشاط بعد",
    last_at: "آخر طلب · ", cap_tunnel: "النفق", apply: "تطبيق", cap_session: "هذه الجلسة", cap_activity: "النشاط المباشر", live: "مباشر",
    empty_activity: "بانتظار تطبيقك… ستظهر الطلبات هنا لحظة وصولها.",
    audit: "سجل التدقيق", guide: "الدليل", revoke: "إلغاء الصلاحيات", details: "بيانات الربط", stop: "إيقاف الخادم",
    connect: "ربط تطبيق", connect_sub: "اختر تطبيق الذكاء الاصطناعي. تطبيقات الويب والجوال تستخدم الرابط الآمن، وتطبيقات سطح المكتب وسطر الأوامر تشغّل الخادم محليًا دون نفق.",
    no_url: "شغّل النفق أولًا (الحالة الخضراء) لتحصل على رابط تطبيقات الويب.", ro_for_app: "قراءة فقط لهذا التطبيق (يطّلع دون أن يغيّر)",
    credit: "تصميم وتطوير",
    full: "وصول كامل", ro: "قراءة فقط",
    s_connected: "متصل وجاهز لتطبيقات الذكاء الاصطناعي", s_starting: "جارٍ فتح نفق آمن…", s_off: "يعمل محليًا",
    s_missing: "برنامج النفق غير مثبت", s_error: "توقف النفق", s_stopped: "الخادم متوقف",
    d_connected: "حاسوبك متاح عبر {t}. كل ربط جديد يحتاج رمز موافقتك.",
    d_starting: "جارٍ تشغيل {t}. يستغرق ذلك عادةً بضع ثوانٍ.",
    d_off: "لم يُختر نفق، فلا يستطيع ChatGPT الوصول إلى الحاسوب بعد. اختر نفقًا من الأسفل.",
    d_missing: "ثبّته أولًا: {d}", d_error: "{d}", d_stopped: "لا شيء يستمع الآن.",
    t_none: "بدون نفق — محلي فقط", "t_cloudflare-quick": "Cloudflare Quick Tunnel", "t_cloudflare-named": "Cloudflare Named Tunnel", t_ngrok: "ngrok",
    h_none: "محلي فقط، ولا يستطيع ChatGPT الوصول إلى الحاسوب.", "h_cloudflare-quick": "بلا حساب، لكن الرابط يتغير في كل تشغيل.",
    "h_cloudflare-named": "رابط ثابت على نطاقك الخاص، ويحتاج حساب Cloudflare.", h_ngrok: "رابط ثابت مجاني، ويحتاج حساب ngrok مجانيًا.",
    details_warn: "الصق هذه القيم في إعدادات موصّل تطبيقك فقط، ولا تشاركها مع أحد.",
    show: "إظهار", hide: "إخفاء", close: "إغلاق", cancel: "إلغاء",
    revoke_body: "ستتوقف فورًا كل الرموز التي يملكها ChatGPT، وسيطلب موافقتك من جديد.",
    revoked: "أُلغيت كل الرموز", tunnel_switch: "جارٍ تبديل النفق…",
    about_tag: "خادم MCP محلي يتيح لـ ChatGPT وClaude وGemini وغيرها العمل على حاسوبك بويندوز، بأمان وبموافقتك فقط.",
    f_local: "يستمع على 127.0.0.1 فقط", f_auth: "OAuth 2.1 + PKCE + رمز موافقة", f_block: "المفاتيح وكلمات المرور محجوبة", f_log: "كل عملية مسجّلة",
    license: "ترخيص MIT", not_affiliated: "مشروع مستقل، غير تابع لشركات OpenAI أو Anthropic أو Google.",
    stopped_t: "توقف الخادم", stopped_b: "الخادم والنفق متوقفان. يمكنك إغلاق هذه النافذة.",
    cap_perm: "الصلاحية", revoke_control: "اسحب الإذن الآن",
    m_read: "قراءة فقط", m_read_d: "يطّلع ويسرد ويقرأ ويلتقط الشاشة، دون أي تغيير ودون فأرة أو لوحة مفاتيح.",
    m_scoped: "تطبيقات ومجلدات محددة", m_scoped_d: "يغيّر فقط في المجلدات التي تختارها، ويستخدم الفأرة ولوحة المفاتيح فقط في التطبيقات التي تختارها.",
    m_full: "التحكم بالجهاز", m_full_d: "الحاسوب كله مثل سطح المكتب البعيد، لمدة تحددها. والأفعال الحساسة تبقى بموافقتك.",
    p_read: "قراءة فقط", p_scoped: "تطبيقات ومجلدات محددة", p_full: "التحكم بالجهاز",
    pd_read: "تطبيقات الذكاء الاصطناعي تطّلع فقط ولا تغيّر شيئًا. اختر وضعًا أدناه لتسمح بالمزيد.",
    pd_scoped: "المجلدات: {f} · التطبيقات: {a}", pd_full: "تحكم كامل بهذا الحاسوب. اضغط «اسحب الإذن الآن» أو {k} لاسترداده فورًا.",
    left: "متبقٍ", scope_folders: "المجلدات (واحد في كل سطر)", scope_apps: "التطبيقات", no_apps: "لا توجد تطبيقات مفتوحة",
    duration: "المدة", grant: "اسمح", d_15m: "15 دقيقة", d_1h: "ساعة", d_4h: "4 ساعات", d_8h: "8 ساعات", d_24h: "24 ساعة", d_3d: "3 أيام", d_7d: "7 أيام",
    d_forever: "حتى أسحب الإذن", ago_now: "الآن", hide: "أغلق النافذة واستمر بالعمل",
    hide_tip: "يحرّر ذاكرة النافذة. يستمر الخادم ومفتاح الطوارئ والموافقات، وافتح اختصار سطح المكتب لترى النافذة مجددًا.", until_revoked: "حتى تسحب الإذن",
    forever_warn: "التحكم بالجهاز بلا نهاية: يستطيع أي تطبيق ذكاء اصطناعي متصل استخدام هذا الحاسوب حتى تضغط «اسحب الإذن الآن» أو مفتاح الطوارئ. استخدمه لتطبيقاتك أنت فقط، وأبقِ الحاسوب مقفلًا. هل تتابع؟",
    autostart: "التشغيل مع ويندوز", autostart_on: "مفعّل", autostart_off: "متوقف",
    awake_note: "أثناء منح التحكم لا يدخل الحاسوب في السكون من تلقاء نفسه.",
    clip_label: "قراءة الحافظة:", clip_on: "مسموحة", clip_off: "متوقفة", clip_allow: "اسمح 15 دقيقة", clip_stop: "أوقف",
    hotkey_label: "مفتاح الطوارئ", change: "تغيير", save: "حفظ",
    hotkey_help: "الضغط عليه من أي مكان يوقف الذكاء الاصطناعي فورًا: يُسحب الإذن، وتُحرَّر أزرار الفأرة، وتُرفض الطلبات المنتظرة.",
    hk_off: "غير مفعّل",
    cap_clients: "التطبيقات المتصلة", no_clients: "لم يتصل أي تطبيق بعد.", block: "حظر", unblock: "إلغاء الحظر",
    seen: "آخر ظهور", ago_s: "ث", ago_m: "د", blocked_tag: "محظور", ended: "انتهى",
    ap_wants: "يطلب موافقتك", ap_timeout: "عدم الرد يعني الرفض خلال", allow: "سماح", deny: "رفض",
    ap_more: "… و{n} أخرى",
    k_batch: "تطبيق هذه التغييرات على الملفات؟", k_delete_recycle: "النقل إلى سلة المحذوفات؟",
    k_delete_permanent: "حذف نهائي؟ لا يمكن التراجع عنه.", k_external_send: "إرسال شيء إلى خارج هذا الحاسوب؟",
    k_install: "تثبيت برنامج أو إزالته؟", k_process_stop: "إيقاف برنامج؟", k_clipboard_read: "قراءة الحافظة؟",
    panic_t: "إيقاف طارئ", panic_b: "استُرد التحكم: كل تطبيقات الذكاء الاصطناعي عادت للقراءة فقط، وحُرّرت أزرار الفأرة، ورُفضت الطلبات المنتظرة.",
    ok: "حسنًا", granted: "مُنح الإذن", revoked_ctl: "سُحب الإذن — قراءة فقط",
    version: "الإصدار",
  },
};

const $ = (id) => document.getElementById(id);
let S = null, lang = "en", theme = "dark", pref = { language: "auto", theme: "auto" };
let lastSeq = -1, revealed = false, secret = "", actOpen = true, polling = null;

const t = (k) => (T[lang] && T[lang][k]) ?? T.en[k] ?? k;
const fill = (s, m) => s.replace(/\{(\w)\}/g, (_, k) => m[k] ?? "");

async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, opt);
  if (!r.ok) throw new Error(path + " " + r.status);
  return r.json();
}

function toast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.add("on");
  clearTimeout(toast.h);
  toast.h = setTimeout(() => el.classList.remove("on"), 1600);
}

async function copy(text, btn) {
  if (!text || text === "—") return;
  try { await navigator.clipboard.writeText(text); }
  catch {
    const ta = Object.assign(document.createElement("textarea"), { value: text });
    document.body.append(ta); ta.select(); document.execCommand("copy"); ta.remove();
  }
  toast(t("copied"));
  if (btn) { btn.classList.add("done"); setTimeout(() => btn.classList.remove("done"), 1200); }
}

function applyLangTheme() {
  const h = document.documentElement;
  h.lang = lang; h.dir = lang === "ar" ? "rtl" : "ltr";
  const sys = matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
  h.dataset.theme = pref.theme === "auto" ? (S ? S.theme : sys) : pref.theme;
  theme = h.dataset.theme;
  $("themeColor").content = theme === "light" ? "#F2F4F9" : "#090C15";  // colours the app-window title bar
  document.querySelectorAll("[data-i18n]").forEach((el) => { el.textContent = t(el.dataset.i18n); });
  document.querySelectorAll("[data-i18n-title]").forEach((el) => {
    el.title = t(el.dataset.i18nTitle); el.setAttribute("aria-label", el.title);
  });
  $("langLabel").textContent = lang === "ar" ? "EN" : "ع";
  fillTunnels();
  if (S) render(S, true);
}

function fillTunnels() {
  const sel = $("tunnel"), cur = sel.value || (S && S.tunnel_kind) || "none";
  sel.innerHTML = "";
  (S ? S.tunnels : ["none", "cloudflare-quick", "cloudflare-named", "ngrok"]).forEach((k) => {
    sel.append(new Option(t("t_" + k), k, false, k === cur));
  });
  $("tunnelHint").textContent = t("h_" + sel.value);
}

function renderCode(code) {
  const el = $("code");
  if (el.dataset.v === code) return;
  el.dataset.v = code; el.innerHTML = "";
  if (!code) { el.textContent = "—"; return; }
  [...code].forEach((c, i) => {
    const n = document.createElement(c === "-" ? "i" : "span");
    if (c !== "-") { n.textContent = c; n.style.animationDelay = i * 25 + "ms"; }
    el.append(n);
  });
}

function renderKey(s) {
  // everything shown, except what changes every second by itself (countdowns): unchanged -> nothing is redrawn
  const now = Date.now() / 1000;
  const p = Object.assign({}, s.permission || {}, { remaining_sec: 0 });
  return JSON.stringify([s.state, s.tunnel_kind, s.detail, s.url, s.local_url, s.code, s.calls, s.blocked, s.read_only,
    s.activity.length ? s.activity[0].id : 0, p, s.hotkey, s.autostart, s.flash, s.version, s.copyright,
    (s.approvals || []).map((a) => a.id),
    (s.clients || []).map((c) => [c.name, c.calls, c.denied, c.ended, c.transport, Math.floor((now - c.last_seen) / 60)])]);
}

function tick(s) {
  // the only per-second changes: the permission countdown and an open approval's countdown
  const p = s.permission || { mode: "read" };
  const left = p.mode === "read" ? "" : p.until_revoked ? t("until_revoked")
    : p.remaining_sec ? fmtLeft(p.remaining_sec) + " " + t("left") : "";
  if ($("permLeft").textContent !== left) $("permLeft").textContent = left;
  const req = (s.approvals || [])[0];
  if (req) $("apLeft").textContent = Math.max(0, Math.round(req.created + req.timeout - Date.now() / 1000)) + "s";
}

function render(s, force) {
  const key = renderKey(s);
  if (!force && key === render.key) { tick(s); return; }
  render.key = key;
  const st = s.state;
  const tn = t("t_" + s.tunnel_kind);
  $("hero").dataset.state = st;
  $("stTitle").textContent = t("s_" + st);
  $("stSub").textContent = fill(t("d_" + st), { t: tn, d: s.detail || "" });
  const mode = $("chipMode");
  const pm = s.read_only ? "read" : ((s.permission || {}).mode || "read");
  mode.textContent = t("p_" + pm);
  mode.className = "chip " + (pm === "read" ? "good" : pm === "scoped" ? "warnc" : "badc");
  const url = s.url || (st === "off" ? s.local_url : "");
  $("url").textContent = url || "—";
  renderCode(s.code);
  $("nCalls").textContent = s.calls;
  const b = $("nBlocked"); b.textContent = s.blocked; b.className = s.blocked ? "bad" : "zero";
  const last = s.activity.find((a) => a.kind === "tool");
  $("lastTool").textContent = last ? last.name : "—";
  $("lastTime").textContent = last ? t("last_at") + last.t : t("no_activity");
  if (force || document.activeElement !== $("tunnel")) {
    if ($("tunnel").value !== s.tunnel_kind && !render.pending) { $("tunnel").value = s.tunnel_kind; $("tunnelHint").textContent = t("h_" + s.tunnel_kind); }
  }
  $("ver").textContent = "v" + s.version;
  $("aboutVer").textContent = t("version") + " " + s.version;
  $("aboutCopy").textContent = s.copyright;
  const topSeq = s.activity.length ? s.activity[0].id : 0;
  if (force || topSeq !== lastSeq) { renderActivity(s.activity); lastSeq = topSeq; }
  if (st === "stopped") $("stopped").hidden = false;
  renderPerm(s); renderClients(s); renderApproval(s); renderFlash(s);
}

function renderActivity(items) {
  const list = $("actList");
  if (!items.length) { list.innerHTML = ""; const p = document.createElement("p"); p.className = "empty"; p.textContent = t("empty_activity"); list.append(p); return; }
  list.innerHTML = "";
  items.slice(0, 60).forEach((a) => {
    const row = document.createElement("div"); row.className = "act";
    const cells = [["t", a.t], ["c", a.client || ""], ["n", a.name], ["d", a.detail || ""]];
    cells.forEach(([c, v]) => { const s = document.createElement("span"); s.className = c + " ltr"; s.textContent = v; s.title = v; row.append(s); });
    const badge = document.createElement("span");
    badge.className = "badge " + (a.status === "ok" ? "ok" : a.status === "denied" ? "denied" : "error");
    badge.textContent = a.status === "denied" ? t("blocked") : a.status;
    row.append(badge); list.append(row);
  });
}

async function poll() {
  try {
    const s = await api("/api/state");
    const first = !S;
    S = s;
    if (first) {
      pref = s.ui_pref;
      lang = pref.language === "auto" ? s.lang : pref.language;
      applyLangTheme();
    }
    render(s, first);
    if (first) document.title = "PC Control MCP";  // the final title marks a fully rendered window
    if (s.state === "stopped") clearInterval(polling);
  } catch { /* server gone: keep the last view */ }
}

function openModal(id) { $(id).hidden = false; const f = $(id).querySelector("[data-close]") || $(id).querySelector("button"); f && f.focus(); }
function closeModals() { document.querySelectorAll(".modal").forEach((m) => { if (m.id !== "mApprove") m.hidden = true; }); }

async function savePrefs() { try { await api("/api/prefs", pref); } catch {} }

let apps = [], curApp = "chatgpt", creds = null;

async function openConnect() {
  if (!creds) {
    try { const c = await api("/api/credentials"); creds = c; secret = c.client_secret; $("dId").textContent = c.client_id; } catch {}
  }
  revealed = false; $("dSecret").textContent = "•".repeat(22); $("reveal").textContent = t("show");
  await loadConnect(curApp);
  openModal("mConnect");
}

async function loadConnect(id) {
  const ro = $("cRo").checked ? 1 : 0;
  apps = (await api(`/api/connect?lang=${lang}&ro=${ro}`)).apps;
  const list = $("appList"); list.innerHTML = "";
  let group = "";
  apps.forEach((a) => {
    if (a.group !== group) { group = a.group; const h = document.createElement("div"); h.className = "group"; h.textContent = group; list.append(h); }
    const b = document.createElement("button");
    b.className = "app-item" + (a.id === id ? " on" : ""); b.dataset.id = a.id;
    const ic = document.createElement("span"); ic.className = "app-ic " + a.kind; ic.textContent = a.name.slice(0, 1);
    const nm = document.createElement("span"); nm.className = "ltr"; nm.textContent = a.name;
    b.append(ic, nm);
    b.onclick = () => { curApp = a.id; loadConnect(a.id); };
    list.append(b);
  });
  showApp(apps.find((a) => a.id === id) || apps[0]);
}

function showApp(a) {
  curApp = a.id;
  $("cName").textContent = a.name;
  const note = $("cNote"); note.textContent = a.note; note.className = "chip " + (a.kind === "remote" ? "warnc" : "good");
  const ol = $("cSteps"); ol.innerHTML = "";
  a.steps.forEach((st) => { const li = document.createElement("li"); li.textContent = st; ol.append(li); });
  const has = !!a.snippet;
  $("cCodeWrap").hidden = !has; $("cNoUrl").hidden = has;
  $("cCode").textContent = a.snippet; $("cLang").textContent = a.language;
  const remote = a.kind === "remote";
  $("cOauth").hidden = !remote; $("cWarn").hidden = !remote; $("cRoWrap").hidden = remote;
}


// ---------------------------------------------------------------- permission ----
let selMode = null, appsLoaded = false, apShown = null, lastFlash = 0;

function fmtLeft(sec) {
  const d = Math.floor(sec / 86400);
  if (d) return d + (document.documentElement.lang === "ar" ? " ي " : "d ") + fmtLeft(sec % 86400);
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), x = sec % 60;
  return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(x).padStart(2, "0");
}

function renderPerm(s) {
  const p = s.permission || { mode: "read" };
  const card = $("perm");
  card.dataset.mode = p.mode;
  $("permTitle").textContent = t("p_" + p.mode);
  $("permLeft").textContent = p.mode === "read" ? "" : p.until_revoked ? t("until_revoked")
    : p.remaining_sec ? fmtLeft(p.remaining_sec) + " " + t("left") : "";
  $("permLeft").classList.toggle("warn-t", !!p.until_revoked);
  $("autoState").textContent = s.autostart ? t("autostart_on") : t("autostart_off");
  $("btnAuto").setAttribute("aria-pressed", s.autostart ? "true" : "false");
  $("btnAuto").textContent = s.autostart ? t("autostart_off") : t("autostart_on");
  $("awakeNote").hidden = p.mode === "read";
  const sc = p.scope || { folders: [], apps: [] };
  $("permDesc").textContent = fill(t("pd_" + p.mode), { f: (sc.folders || []).join(", ") || "—", a: (sc.apps || []).join(", ") || "—",
                                                         k: (s.hotkey && s.hotkey.spec) || "" });
  $("btnRevokeControl").hidden = p.mode === "read";
  const m = selMode || p.mode;
  document.querySelectorAll(".mode").forEach((b) => b.setAttribute("aria-checked", b.dataset.mode === m));
  document.querySelectorAll(".mode").forEach((b) => b.classList.toggle("on", b.dataset.mode === m));
  $("permScope").hidden = m !== "scoped";
  $("permGrant").hidden = m === "read" || (selMode === null);
  $("clipState").textContent = p.clipboard ? t("clip_on") : t("clip_off");
  $("clipState").className = p.clipboard ? "warn-t" : "";
  $("btnClip").textContent = p.clipboard ? t("clip_stop") : t("clip_allow");
  const hk = s.hotkey || {};
  $("hkSpec").textContent = (hk.spec || "").toUpperCase() + (hk.active ? "" : " · " + t("hk_off"));
  const sel = $("permDuration");
  if (!sel.options.length) (s.durations || []).forEach((d) => sel.append(new Option(t("d_" + d), d, false, d === "1h")));
}

async function loadApps() {
  const box = $("scopeApps"); box.innerHTML = "";
  let apps = [];
  try { apps = (await api("/api/apps")).apps; } catch {}
  const chosen = new Set(((S && S.permission && S.permission.scope) || {}).apps || []);
  if (!apps.length) { box.textContent = t("no_apps"); return; }
  apps.forEach((a) => {
    const l = document.createElement("label"); l.className = "chip-check ltr";
    const c = document.createElement("input"); c.type = "checkbox"; c.value = a; c.checked = chosen.has(a);
    l.append(c, document.createTextNode(a)); box.append(l);
  });
  appsLoaded = true;
}

async function grant() {
  const body = { mode: selMode, duration: $("permDuration").value };
  if (body.duration === "forever") {
    if (!window.confirm(t("forever_warn"))) return;
    body.confirm = true;
  }
  if (selMode === "scoped") {
    body.folders = $("scopeFolders").value.split(/\n+/).map((x) => x.trim()).filter(Boolean);
    body.apps = [...document.querySelectorAll("#scopeApps input:checked")].map((c) => c.value);
  }
  try { await api("/api/permission", body); selMode = null; toast(t("granted")); poll(); }
  catch (e) { toast(String(e.message || e)); }
}

// ------------------------------------------------------------------ clients ----
function renderClients(s) {
  const box = $("clientList");
  const list = s.clients || [];
  const blocked = new Set(((s.permission || {}).blocked_clients) || []);
  if (!list.length) { box.innerHTML = ""; const p = document.createElement("p"); p.className = "empty small"; p.textContent = t("no_clients"); box.append(p); return; }
  box.innerHTML = "";
  const now = Date.now() / 1000;
  list.slice(0, 6).forEach((c) => {
    const row = document.createElement("div"); row.className = "client" + (blocked.has(c.name) ? " is-blocked" : "");
    const nm = document.createElement("b"); nm.className = "ltr"; nm.textContent = c.name;
    const meta = document.createElement("span"); meta.className = "meta";
    const ago = Math.max(0, Math.round(now - c.last_seen));
    meta.textContent = `${c.transport} · ${ago < 60 ? t("ago_now") : Math.floor(ago / 60) + " " + t("ago_m")} · ${c.calls}/${c.denied}` +
      (blocked.has(c.name) ? " · " + t("blocked_tag") : c.ended ? " · " + t("ended") : "");
    const b = document.createElement("button"); b.className = "btn sm " + (blocked.has(c.name) ? "soft" : "ghost");
    b.textContent = blocked.has(c.name) ? t("unblock") : t("block");
    b.onclick = async () => { await api("/api/block", { name: c.name, blocked: !blocked.has(c.name) }); poll(); };
    const txt = document.createElement("div"); txt.append(nm, meta);
    row.append(txt, b); box.append(row);
  });
}

// ---------------------------------------------------------------- approvals ----
function renderApproval(s) {
  const req = (s.approvals || [])[0];
  const m = $("mApprove");
  if (!req) { if (!m.hidden && apShown) m.hidden = true; apShown = null; return; }
  const left = Math.max(0, Math.round(req.created + req.timeout - Date.now() / 1000));
  $("apLeft").textContent = left + "s";
  if (apShown === req.id) return;
  apShown = req.id;
  $("apBadge").textContent = req.kind.replace("_", " ");
  $("apBadge").className = "ap-badge k-" + req.kind;
  $("apTitle").textContent = t("k_" + req.kind);
  $("apClient").textContent = req.client;
  const ol = $("apList"); ol.innerHTML = "";
  req.details.slice(0, 50).forEach((d) => { const li = document.createElement("li"); li.textContent = d; ol.append(li); });
  $("apMore").textContent = req.count > 50 ? fill(t("ap_more"), { n: req.count - 50 }) : "";
  m.hidden = false; $("apDeny").focus();
}

async function decide(allow) {
  if (!apShown) return;
  const id = apShown;
  try { await api("/api/approve", { id, allow }); } catch {}
  $("mApprove").hidden = true; apShown = null; poll();
}

function renderFlash(s) {
  if (s.flash && s.flash.kind === "panic" && s.flash.at > lastFlash) { lastFlash = s.flash.at; openModal("mPanic"); }
}

function wire() {
  $("btnLang").onclick = () => { lang = lang === "ar" ? "en" : "ar"; pref.language = lang; applyLangTheme(); savePrefs(); };
  $("btnTheme").onclick = () => { pref.theme = theme === "dark" ? "light" : "dark"; applyLangTheme(); savePrefs(); };
  $("btnAbout").onclick = () => openModal("mAbout");
  $("copyUrl").onclick = (e) => copy($("url").textContent, e.currentTarget);
  $("copyCode").onclick = (e) => copy(S && S.code, e.currentTarget);
  $("tunnel").onchange = () => { $("tunnelHint").textContent = t("h_" + $("tunnel").value); render.pending = true; };
  $("applyTunnel").onclick = async () => { render.pending = false; toast(t("tunnel_switch")); await api("/api/tunnel", { kind: $("tunnel").value }); poll(); };
  $("actToggle").onclick = () => { actOpen = !actOpen; $("activity").classList.toggle("closed", !actOpen); $("actToggle").setAttribute("aria-expanded", actOpen); };
  $("btnAudit").onclick = () => api("/api/open", { what: "audit" });
  $("btnGuide").onclick = () => api("/api/open", { what: lang === "ar" ? "guide_ar" : "guide" });
  $("creditLink").onclick = $("aboutSite").onclick = (e) => { e.preventDefault(); api("/api/open", { what: "website" }); };
  $("aboutLicense").onclick = (e) => { e.preventDefault(); api("/api/open", { what: "license" }); };
  $("btnRevoke").onclick = () => openModal("mRevoke");
  $("revokeYes").onclick = async () => { await api("/api/revoke", {}); closeModals(); toast(t("revoked")); };
  $("btnHide").onclick = async () => { try { await api("/api/background", {}); } catch {} };
  $("btnStop").onclick = async () => { $("stopped").hidden = false; try { await api("/api/stop", {}); } catch {} };
  $("btnConnect").onclick = () => openConnect();
  $("reveal").onclick = () => { revealed = !revealed; $("dSecret").textContent = revealed ? secret : "•".repeat(22); $("reveal").textContent = t(revealed ? "hide" : "show"); };
  $("cRo").onchange = () => loadConnect(curApp);
  document.querySelectorAll(".mode").forEach((b) => b.onclick = async () => {
    const m = b.dataset.mode;
    if (m === "read") { selMode = null; try { await api("/api/permission", { mode: "read" }); toast(t("revoked_ctl")); } catch {} poll(); return; }
    selMode = m; if (m === "scoped" && !appsLoaded) loadApps(); if (S) renderPerm(S);
  });
  $("btnGrant").onclick = grant;
  $("btnRevokeControl").onclick = async () => { await api("/api/revoke_control", {}); selMode = null; toast(t("revoked_ctl")); poll(); };
  $("btnClip").onclick = async () => { const on = S && S.permission && S.permission.clipboard; await api("/api/clipboard", { minutes: on ? 0 : 15 }); poll(); };
  $("btnHotkey").onclick = () => { $("hkInput").value = (S && S.hotkey && S.hotkey.spec) || ""; $("hkErr").textContent = ""; openModal("mHotkey"); $("hkInput").focus(); };
  $("hkSave").onclick = async () => {
    const r = await fetch("/api/hotkey", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ spec: $("hkInput").value.trim() }) });
    const j = await r.json(); if (j.ok) { closeModals(); poll(); } else $("hkErr").textContent = j.error || "";
  };
  $("apAllow").onclick = () => decide(true);
  $("apDeny").onclick = () => decide(false);
  $("cCopy").onclick = (e) => copy($("cCode").textContent, e.currentTarget);
  document.querySelectorAll("[data-copy]").forEach((b) => {
    b.onclick = () => copy(b.dataset.copy === "dSecret" ? secret : $(b.dataset.copy).textContent, b);
  });
  document.querySelectorAll("[data-close]").forEach((b) => (b.onclick = closeModals));
  document.querySelectorAll(".modal").forEach((m) => m.addEventListener("click", (e) => { if (e.target === m) closeModals(); }));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") { if (!$("mApprove").hidden) decide(false); else closeModals(); } });
  matchMedia("(prefers-color-scheme: light)").addEventListener("change", () => pref.theme === "auto" && applyLangTheme());
}

wire();
applyLangTheme();
if (location.hash === "#about") setTimeout(() => openModal("mAbout"), 400);
if (location.hash.startsWith("#connect")) setTimeout(() => { curApp = location.hash.split("=")[1] || "chatgpt"; openConnect(); }, 600);
poll();
polling = setInterval(poll, 1000);

document.addEventListener("DOMContentLoaded", () => {
  const b = document.getElementById("btnAuto");
  if (b) b.addEventListener("click", async () => {
    try { await api("/api/autostart", { on: !(S && S.autostart) }); poll(); }
    catch (e) { toast(String(e.message || e)); }
  });
});

<p align="center">
  <img src="assets/icon.png" width="96" alt="PC Control MCP icon">
</p>

<h1 align="center">PC Control MCP</h1>

<p align="center">
  <b>Let ChatGPT, Claude, Gemini and any MCP client work on your Windows PC — locally, safely, and only with your approval.</b><br>
  A self-hosted MCP server with a one-click desktop app, OAuth&nbsp;2.1 sign-in, per-app permissions and a full audit log.
</p>

<p align="center">Designed &amp; developed by <b>Mustafa Al-Abbas</b> · <a href="https://mustafaalabbas.dev">mustafaalabbas.dev</a></p>

<p align="center">
  <img alt="Windows 10/11" src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D4?logo=windows&logoColor=white">
  <img alt="Python 3.10+" src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white">
  <img alt="No dependencies" src="https://img.shields.io/badge/dependencies-none-14B8A6">
  <img alt="MCP" src="https://img.shields.io/badge/MCP-HTTP%20%7C%20SSE%20%7C%20stdio-6366F1">
  <img alt="OAuth 2.1 + PKCE" src="https://img.shields.io/badge/auth-OAuth%202.1%20%2B%20PKCE-4F46E5">
  <img alt="Tests" src="https://img.shields.io/badge/tests-161%20unit%20%2B%2016%20real--app-22C55E">
  <img alt="MIT License" src="https://img.shields.io/badge/license-MIT-0EA5E9">
</p>

<p align="center"><b>English</b> · <a href="README-AR.md">العربية</a> · <a href="docs/GUIDE.md"><b>Full user guide</b></a> · <a href="docs/GUIDE-AR.md">الدليل الكامل</a> · <a href="#quick-start">Quick start</a> · <a href="#security-model">Security</a></p>

---

<p align="center">
  <img src="docs/screenshots/app-en-dark.png" width="49%" alt="Status window, dark theme">
  <img src="docs/screenshots/app-en-light.png" width="49%" alt="Status window, light theme">
</p>

## Works with your AI apps

| App | How it connects | Tunnel needed |
|---|---|:---:|
| **ChatGPT** (web, desktop, mobile) | Remote MCP connector · OAuth 2.1 + your approval code | yes |
| **Claude** (claude.ai, Claude Desktop, mobile) | Custom connector · OAuth 2.1 + your approval code | yes |
| **Claude Code** | `claude mcp add` · local stdio | no |
| **Claude Desktop** (local config) | `claude_desktop_config.json` · local stdio | no |
| **Gemini CLI** | `~/.gemini/settings.json` · local stdio | no |
| **Cursor**, **Windsurf**, **LM Studio** | `mcp.json` · local stdio | no |
| **VS Code** (GitHub Copilot agent mode) | MCP user configuration · local stdio | no |
| **Codex CLI** | `~/.codex/config.toml` · local stdio | no |
| **Any other MCP client** | stdio, Streamable HTTP (`/mcp`) or legacy SSE (`/sse`) with a named token | optional |

The window's **Connect an app** button gives step-by-step instructions and a ready-to-paste config for each one —
with the right paths for your PC. Every app can get its **own read-only mode**, and the live activity feed shows which
app did what.

<p align="center">
  <img src="docs/screenshots/connect-en-dark.png" width="80%" alt="Connect an app">
</p>

## You stay in control

> **Know the limits before you grant control.** An AI app with *Device control* can do what your Windows account can do.
> `run_powershell` runs with your rights and its filter is best effort, not a sandbox; approvals and protected folders
> reduce mistakes but do not make an untrusted app safe. Read [SECURITY.md](SECURITY.md) and [the limits](docs/LIMITS.md),
> prefer *Selected apps & folders*, and never run the app as Administrator.

| Mode | What AI apps may do | How long |
|---|---|---|
| **Read only** — the default on first run and after every expiry or revoke | look, list, read, screenshots | — |
| **Selected apps & folders** | change files only in folders you pick; mouse and keyboard only in programs you tick | 15 min – 7 days, or until you revoke |
| **Device control** | the whole PC, like remote desktop | 15 min – 7 days, or until you revoke |

- Granted **only on this PC**, in the window — never by an AI. A countdown shows the time left; **Revoke now** takes it back at once
  for every app; **Block** cuts off one app; you see every connected app by name.
- **Approval on this PC** before deleting permanently, sending anything out, installing software or stopping a program —
  the same rule whether the AI uses a file tool, a PowerShell command or a click on a button. Batches show **one preview** with
  every file name and destination. Reading the clipboard is a separate permission.
- **Emergency key** (Ctrl+Alt+Shift+F12, configurable): revokes control, releases the mouse button and cancels pending input —
  measured at about 30 ms during a drag. A **red frame** shows whenever an AI is using your mouse or keyboard.

<p align="center"><img src="docs/screenshots/approve-en-dark.png" width="70%" alt="One approval for a batch of file changes"></p>

▶ **[Watch the 30-second flow](docs/e2e/e2e-permission-flow.mp4)**: grant → task with one approval → revoke → next request refused
(recorded from the release ZIP on a fresh folder). Details: [compatibility](docs/COMPATIBILITY.md) ·
[limits](docs/LIMITS.md) · [test results](docs/TEST_RESULTS.md).

## What it can do

| Tool | What the AI can do | Read-only |
|---|---|:---:|
| `run_powershell` | Run a PowerShell command, with a timeout and an output cap | — |
| `read_file` · `list_directory` · `search_files` · `get_file_info` | Read, list and search files in the folders you allow | ✓ |
| `write_file` | Create, overwrite or append to files in the folders you allow | — |
| `list_processes` · `kill_process` | See running programs and stop them (system processes are refused) | list only |
| `take_screenshot` | Capture the screen (all monitors) as PNG | ✓ |
| `mouse_click` · `mouse_move` · `mouse_scroll` · `type_text` · `press_keys` | Use the mouse and keyboard (Unicode typing, shortcuts like `ctrl+s`) | — |
| `server_info` | Show the allowed folders and the current mode | ✓ |
| `list_windows` · `focus_window` · `window_action` | Find, focus, move, resize, minimize or close any window (by handle — same titles never confused) | list only |
| `ui_inspect` · `ui_action` · `what_is_at` | Read and operate buttons, fields, menus and lists of any program by name (UI Automation), with a visual fallback | inspect only |
| `mouse_drag` | Drag and drop — stops at once if you move the mouse or press the emergency key | — |
| `input_sequence` | Up to 20 clicks, typing and keys in ONE request (much faster through ChatGPT), each step checked like the single tools | — |
| `launch_app` · `open_url` | Start any program, document or store app; open pages in any browser | — |
| `file_batch` · `delete_path` · `make_directory` | Many file changes in one approved step; Recycle Bin or permanent delete (separate approval) | — |
| `clipboard_get` · `clipboard_set` · `system_info` | Clipboard (reading needs its own permission); OS, CPU, memory, disks, screens | info only |

**Highlights**

- **One click to start.** A desktop shortcut opens the status window and starts the server and the HTTPS tunnel.
- **You approve every new remote connection** with a one-time code that only appears in the window on your PC.
- **Local apps need no network at all.** Desktop and CLI apps start the server themselves over stdio.
- **Per-app permissions.** Give Claude Code full access and keep another app read-only.
- **Your secrets stay out of reach.** `.ssh`, `.env`, keystores, password managers, browser logins, the config folders of AI tools
  (`.claude`, `.codex`, `.gemini`, `.cursor`, …) and the app's own config are blocked, even through symlinks and junctions.
- **Everything is logged**, per app, and the **Stop server** button or the *STOP* shortcut ends everything at once.
- **Zero dependencies** — pure Python standard library. **English and Arabic**, dark and light themes.

## How it works

```
 ChatGPT / Claude (web, mobile) ──HTTPS──▶ your tunnel ──▶ 127.0.0.1:8765  /mcp · /sse ─┐
                                                                                       ├─▶ tools on your PC
 Claude Code · Claude Desktop · Gemini CLI · Cursor · VS Code · Codex ── stdio ────────┘
                         OAuth 2.1 + PKCE + approval code · per-app modes · allow-list · audit log
```

<p align="center">
  <img src="docs/screenshots/approval-en-dark.png" width="49%" alt="Approval page, dark theme">
  <img src="docs/screenshots/approval-en-light.png" width="49%" alt="Approval page, light theme">
</p>

## Quick start

**Requirements:** Windows 10 or 11 and [Python 3.10+](https://www.python.org/downloads/) (tick *Add to PATH*).
For web and mobile apps (ChatGPT, Claude) you also need a tunnel (below). Local apps need nothing else.

1. **Get the code** (or download the ZIP):
   ```powershell
   git clone https://github.com/actional79-del/pc-control-mcp.git
   cd pc-control-mcp
   ```
2. **Create the desktop shortcuts:**
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\install-shortcuts.ps1
   ```
3. **For web apps, pick a tunnel** (you create the account yourself):

   | Tunnel | Account | URL | Install |
   |---|---|---|---|
   | ngrok (recommended) | free | fixed free domain | `winget install --id Ngrok.Ngrok` then `ngrok config add-authtoken <your token>` |
   | Cloudflare Quick Tunnel | none | **changes every start** | `winget install --id Cloudflare.cloudflared` |
   | Cloudflare Named Tunnel | yes + your domain | fixed, on your domain | see the [guide](docs/GUIDE.md#4-set-up-a-tunnel) |

   ```powershell
   python pcctl.py tunnel ngrok --domain your-name.ngrok-free.app
   ```
4. **Double-click _PC Control MCP_**, then press **Connect an app** and follow the steps for your app.

The first start creates `config/config.json` with fresh random secrets and your own Documents, Desktop and Downloads as
the allowed folders. Full instructions for every app: **[docs/GUIDE.md](docs/GUIDE.md#5-connect-your-ai-apps)**.

## Security model

| Layer | Details |
|---|---|
| Network | Binds to `127.0.0.1` only. Remote access only through your tunnel; local apps use stdio with no network at all. The status window runs on its own random local port that is never tunnelled. |
| Sign-in | OAuth 2.1 authorization code flow, **PKCE S256 required**, dynamic registration or static client credentials, redirect URIs limited to ChatGPT, Claude and loopback. |
| Human approval | Every new remote connection needs the one-time code shown only in the local window. |
| Per-app access | Named local tokens (`pcctl.py client add NAME [--read-only]`) and per-app `--read-only` for stdio apps. |
| Tokens | 1-hour access tokens, single-use refresh tokens, stored only as SHA-256 hashes. *Revoke access* cancels them all. |
| Files | Paths are resolved to their real target before checking; UNC, `\\?\`, alternate data streams and 8.3 names are refused. |
| Protected by default | `.ssh`, `.env*`, keystores, `*.pem`, `*.key`, `*.kdbx`, `id_rsa*`, credentials, browser login databases, Windows vaults, the config folders of AI tools and tunnels, and this app's own folder. |
| Commands | Secret-looking environment variables are removed; commands naming protected files or folders are refused. |
| Audit | `logs/audit-YYYY-MM-DD.jsonl`: every call, with the app's name, before the result is returned. |
| Kill switch | *Stop server*, the *STOP* shortcut or `pcctl.py stop` ends the server, the tunnel and every local stdio session. |

**Honest limit.** `run_powershell` runs as your Windows user; its filter is best effort, not a sandbox. Use read-only mode
for apps you do not fully trust, or set `"enable_shell": false`. Never run the app as Administrator.

## Command line

```text
python pcctl.py gui [--read-only] [--tk]        status window (what the shortcut opens)
python pcctl.py start [--read-only]             same, in a console
python pcctl.py stop [--revoke]                 stop server, tunnel and local sessions now
python pcctl.py connect <app> [--read-only]     print setup for chatgpt, claude, claude-code, claude-desktop,
                                                gemini-cli, cursor, vscode, codex, windsurf, lmstudio, other
python pcctl.py stdio [--name N] [--read-only]  MCP over stdio (local apps start this themselves)
python pcctl.py client add <name> [--read-only] named token for an HTTP MCP client (shown once)
python pcctl.py client list | client remove <name>
python pcctl.py status | credentials | revoke | rotate-secret
python pcctl.py tunnel <none|cloudflare-quick|cloudflare-named|ngrok> [--domain D] [--name N] [--url U]
python pcctl.py read-only <on|off> | add-root <folder> | remove-root <folder>
```

## Tests

161 unit tests and 16 acceptance tests on real windows (a WinForms desktop app, Edge, a canvas with no controls, two windows
with the same title, a window changing before a click, the emergency key during a real drag, user takeover), plus an
end-to-end run from the release ZIP. They cover every tool, the permission modes and approvals, the OAuth flow, stdio and
SSE, path escapes and the audit log. Results: **[docs/TEST_RESULTS.md](docs/TEST_RESULTS.md)** · speed: **[docs/PERFORMANCE.md](docs/PERFORMANCE.md)**.

```powershell
cd tests
python -m unittest test_pathpolicy test_auth test_tools test_runtime test_ui test_webui test_transports test_permissions test_perf test_long_grant
python -m unittest acceptance.test_real_apps acceptance.test_window_capture -v     # moves the real mouse for ~30 s
cd ..
python tools\build_release.py                       # dist\pc-control-mcp-<version>.zip
python tools\e2e_clean_run.py dist\pc-control-mcp-1.3.2.zip
```

Official MCP TypeScript SDK checks (`npm install @modelcontextprotocol/sdk`): `node tests\smoke_client.mjs` (Streamable HTTP),
`node tests\smoke_clients.mjs stdio`, `node tests\smoke_clients.mjs sse`.

## Project layout

```
pcctl.py                 command line
app/                     server (HTTP + SSE), stdio transport, OAuth, MCP tools, path policy, audit log, runtime,
                         approval page, per-app setup (connect.py)
app/ui/                  the status app (HTML/CSS/JS, served locally)
docs/                    GUIDE.md, GUIDE-AR.md, screenshots
assets/ · design/ · tests/ · tools/
install-shortcuts.ps1 · Start-PCControl.cmd · Stop-PCControl.cmd
```

## Disclaimer

This is an independent open-source project. It is **not affiliated with, endorsed by or sponsored by OpenAI,
Anthropic, Google, Microsoft, Cursor or any other company** named here; their product names are trademarks of their owners.
Giving any AI assistant control of your computer carries risk: review what you allow, keep the window in view, and stop the
server when you are not using it.

## Credits and license

Designed and developed by **Mustafa Al-Abbas** — [mustafaalabbas.dev](https://mustafaalabbas.dev).

Released under the [MIT License](LICENSE) © 2026 Mustafa Al-Abbas.

<p align="center"><img src="docs/screenshots/about-en-dark.png" width="60%" alt="About dialog"></p>

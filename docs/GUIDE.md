<p align="center"><img src="../assets/icon.png" width="72" alt=""></p>

<h1 align="center">PC Control MCP — User Guide</h1>

<p align="center"><b>English</b> · <a href="GUIDE-AR.md">العربية</a> · <a href="../README.md">Project page</a></p>
<p align="center">Designed &amp; developed by <b>Mustafa Al-Abbas</b> · <a href="https://mustafaalabbas.dev">mustafaalabbas.dev</a> · MIT License</p>

---

**Contents**

1. [What you need](#1-what-you-need)
2. [Install](#2-install)
3. [First start and the status window](#3-first-start-and-the-status-window)
4. [Set up a tunnel](#4-set-up-a-tunnel)
5. [Connect your AI apps](#5-connect-your-ai-apps)
6. [Permissions and approvals](#6-permissions-and-approvals)
7. [Everyday use](#7-everyday-use)
8. [Security](#8-security)
9. [Emergency stop and recovery](#9-emergency-stop-and-recovery)
10. [The audit log](#10-the-audit-log)
11. [Troubleshooting](#11-troubleshooting)
12. [Uninstall](#12-uninstall)
13. [FAQ](#13-faq)
14. [Credits and license](#14-credits-and-license)

---

## 1. What you need

- Windows 10 or Windows 11, signed in with your normal (non-administrator) account.
- [Python 3.10 or newer](https://www.python.org/downloads/). During setup tick **Add python.exe to PATH**.
  Check it in PowerShell with `python --version`. If that opens the Microsoft Store or says "Python was not found",
  Python is not installed yet (that message comes from a Windows shortcut, not from Python).
- Microsoft Edge (already part of Windows). It shows the status window. Without Edge, a simpler built-in window is used.
- An AI app: ChatGPT (with **Developer mode** for connectors), Claude, or a desktop/CLI app such as Claude Code,
  Claude Desktop, Gemini CLI, Cursor, VS Code or Codex.
- For web and mobile apps only: a tunnel program and, for a fixed URL, a free account with that provider (section 4). You create accounts yourself;
  the app never asks for your passwords.

## 2. Install

1. Download `pc-control-mcp-<version>.zip` from the **Releases** page on GitHub (or the green **Code → Download ZIP**)
   and unzip it to a folder you keep, for example `C:\Tools`. The ZIP contains one folder,
   `pc-control-mcp-<version>`: that is the app folder. Optional check of the download:
   `python tools\verify_build.py <zip> <SHA-256 from the release page>`. Or clone it:
   ```powershell
   git clone https://github.com/actional79-del/pc-control-mcp.git
   ```
2. Open PowerShell in that folder and create the desktop shortcuts:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\install-shortcuts.ps1
   ```
   You get three shortcuts:
   - **PC Control MCP**: starts everything and opens the status window.
   - **PC Control MCP (read-only)**: same, but every app can only look, never change anything.
   - **PC Control MCP - STOP**: the kill switch.

Nothing else is installed: no `pip install`, no services, no administrator rights. A Startup entry is added only if
you turn on **Start with Windows** in the window (off by default).

## 3. First start and the status window

Double-click **PC Control MCP**. On the very first start the app creates `config\config.json` with fresh random
secrets and sets your Documents, Desktop and Downloads as the allowed folders.

<p align="center"><img src="screenshots/app-en-dark.png" width="88%" alt="Status window"></p>

| Area | What it shows |
|---|---|
| Status (top) | Green **Connected — ready for your AI apps**, amber **Opening a secure tunnel…** / **Running locally**, red **Tunnel app not installed** / **Tunnel stopped**. The chips show the access mode, that the server only listens on 127.0.0.1, the sign-in method and that the audit log is on. |
| Permission | **Read only** at first. Grant *Selected apps & folders* or *Device control* for a set time, see the countdown, press **Revoke now** to take it back (section 6). Also the clipboard permission and the emergency key. |
| MCP server URL | The address you paste into ChatGPT or Claude, with **Copy**. Desktop apps do not need it. |
| Approval code | The one-time code you type on the approval page, with **Copy**. It changes after every use. |
| This session | Number of requests, how many were blocked by the protection rules, and the last tool used. |
| Tunnel | Choose the tunnel and press **Apply**; the server keeps running while the tunnel switches. |
| Connected apps | Every AI app that connected, by name, with its calls and refusals, and a **Block** button. |
| Live activity | Every call as it happens: time, app, tool, short detail and result. Click the header to fold it. |
| Buttons | **Audit log** (opens the log folder), **Guide**, **Revoke access**, **Connect an app** (setup for every AI app, Client ID / Secret), **Stop server**. |
| Top right | Language (English / العربية), light / dark theme, and **About** (version, developer, license). |

The window follows your Windows language and theme the first time; your choice is remembered.

## 4. Set up a tunnel

Web and mobile AI apps (ChatGPT, Claude) run in the cloud, so they need an HTTPS address that reaches your PC.
Desktop and command-line apps do not need a tunnel at all (section 5.3). The server itself only listens on
`127.0.0.1`; a tunnel forwards one public HTTPS address to it. Pick one:

| Tunnel | Account | Address | Best for |
|---|---|---|---|
| **ngrok** (recommended) | free | fixed free domain | most people |
| **Cloudflare Quick Tunnel** | none | changes on every start | a quick try |
| **Cloudflare Named Tunnel** | Cloudflare + your own domain | fixed, on your domain | people who already use Cloudflare |

### 4.1 ngrok

1. Install: `winget install --id Ngrok.Ngrok` (or download the ZIP from ngrok.com).
2. Create a free account on ngrok.com yourself and copy your **authtoken** from the dashboard.
3. Save the token on this PC (you type it, not the app):
   ```powershell
   ngrok config add-authtoken <your-token>
   ```
4. In the ngrok dashboard open **Domains** and claim your free static domain, e.g. `your-name.ngrok-free.app`.
5. Tell the app:
   ```powershell
   python pcctl.py tunnel ngrok --domain your-name.ngrok-free.app
   ```
   or choose **ngrok** in the window and press **Apply** (the domain is read from the config).

> If you also installed ngrok from the Microsoft Store, that copy cannot read your token. The app ignores it and looks
> for the winget/ZIP copy; you can also set the full path in `tunnel_options.ngrok_path`.

### 4.2 Cloudflare Quick Tunnel

```powershell
winget install --id Cloudflare.cloudflared
python pcctl.py tunnel cloudflare-quick
```

No account. The address (`https://<random>.trycloudflare.com`) changes on every start, so you must update the
connector in your web AI app each time.

### 4.3 Cloudflare Named Tunnel

```powershell
winget install --id Cloudflare.cloudflared
cloudflared tunnel login                         # opens your browser; you sign in yourself
cloudflared tunnel create pc-control
cloudflared tunnel route dns pc-control pc.example.com
```

Create `%USERPROFILE%\.cloudflared\config.yml`:

```yaml
tunnel: pc-control
credentials-file: C:\Users\<you>\.cloudflared\<TUNNEL-ID>.json
ingress:
  - hostname: pc.example.com
    service: http://127.0.0.1:8765
  - service: http_status:404
```

Then:

```powershell
python pcctl.py tunnel cloudflare-named --name pc-control --url https://pc.example.com
```

The `.cloudflared` folder and the ngrok settings hold your tunnel secrets. The app blocks every AI client from both.

## 5. Connect your AI apps

Press **Connect an app** in the window: it shows the steps and a ready-to-paste config for each app, with the correct
paths for your PC (or run `python pcctl.py connect <app>`). Two ways in:

- **Web and mobile apps** (ChatGPT, Claude) reach your PC through the tunnel, sign in with OAuth, and you approve with the
  code from the window.
- **Desktop and command-line apps** (Claude Code, Claude Desktop, Gemini CLI, Cursor, VS Code, Codex, Windsurf, LM Studio)
  start the server themselves over **stdio** — no tunnel, no token, no network.

<p align="center"><img src="screenshots/connect-en-dark.png" width="80%" alt="Connect an app"></p>

### 5.1 ChatGPT

1. Start the app and wait for green **Connected**.
2. ChatGPT → **Settings → Apps & Connectors → Advanced settings** → turn on **Developer mode**.
3. **Apps & Connectors → Create**: paste the **MCP Server URL** (ends with `/mcp`), choose **OAuth**, and optionally paste
   **Client ID** and **Client Secret** (shown in *Connect an app → ChatGPT*). Confirm and **Create**.
4. On the approval page (below) check that the request returns to `chatgpt.com`, type the **approval code** and press **Approve**.
5. In a chat: tools menu (**+**) → **Developer mode** → enable the connector.
6. **After every update of PC Control MCP, refresh the tool list in ChatGPT.** ChatGPT keeps a saved copy ("snapshot")
   of the tools from when the connector was created and does not ask the server again by itself. The server always
   sends the full new list (tested: a connection made with 1.3.0 sees every new tool after the update, with the same
   sign-in). Shortest way:
   - **Personal account:** **Settings → Apps & Connectors** → open **PC Control** → **Refresh**.
   - **Workspace (Business/Enterprise):** **Workspace settings → Apps** → **⋯** next to PC Control → **Action control**
     → **Refresh** (needs permission to manage the app).
   - If there is no Refresh button: delete the connector and create it again (step 3).
   - Check: ask ChatGPT to call `server_info`; `tools.count` must match the number of tools ChatGPT lists. If ChatGPT
     sees fewer, its copy is still old. (A field test of 1.3.0 saw 15 tools: the list of 1.2.)

<p align="center"><img src="screenshots/approval-en-light.png" width="60%" alt="Approval page"></p>

### 5.2 Claude (claude.ai, Claude Desktop, mobile)

1. Start the app and wait for green **Connected**.
2. Claude → **Settings → Connectors → Add custom connector**. Paste the same **MCP Server URL**.
3. Leave OAuth on automatic (Claude registers itself), or enter **Client ID / Secret** under *Advanced*.
4. Press **Connect**, check that the approval page returns to `claude.ai`, type the **approval code**, **Approve**.
5. The connector then works on claude.ai, in Claude Desktop and in the mobile apps.

### 5.3 Desktop and command-line apps (stdio)

Copy the config from *Connect an app*; it already contains your Python and app paths. Tick **Read-only for this app** to
limit that app to looking.

| App | Where it goes |
|---|---|
| Claude Code | run the shown `claude mcp add pc-control --scope user -- …` command once |
| Claude Desktop | *Settings → Developer → Edit Config* → `claude_desktop_config.json` (`mcpServers`) |
| Gemini CLI | `%USERPROFILE%\.gemini\settings.json` (`mcpServers`) |
| Cursor | *Settings → MCP*, or `%USERPROFILE%\.cursor\mcp.json` |
| VS Code (Copilot agent mode) | *MCP: Open User Configuration* (`servers`, `"type": "stdio"`) |
| Codex CLI | `%USERPROFILE%\.codex\config.toml` (`[mcp_servers.pc-control]`) |
| Windsurf | `mcp_config.json` (*Cascade → MCP servers*) |
| LM Studio | *Program → Install → Edit mcp.json* |

Example (Cursor, read-only):

```json
{
  "mcpServers": {
    "pc-control": {
      "command": "C:\\Python312\\python.exe",
      "args": ["C:\\Tools\\pc-control-mcp\\pcctl.py", "stdio", "--name", "Cursor", "--read-only"]
    }
  }
}
```

Each app appears under its own name in the live activity feed and the audit log. Local stdio sessions do not need the
status window to be open, and **Stop server** / the *STOP* shortcut ends them too.

### 5.4 Any other MCP client

- **stdio:** `python pcctl.py stdio --name "My app" [--read-only]`.
- **HTTP:** create a named token with `python pcctl.py client add "My app" [--read-only]` (shown once), then use
  `http://127.0.0.1:8765/mcp` with the header `Authorization: Bearer <token>`. Older clients can use legacy SSE at `/sse`.
  Remove access with `python pcctl.py client remove "My app"`.

**Reconnecting later.** Tokens renew automatically. Web apps only ask for your approval again after **Revoke access**,
`pcctl.py revoke`, or after 30 days without use.

## 6. Permissions and approvals

The first time PC Control MCP starts, every AI app is **Read only**. You decide in the window — never the AI — how much
more it may do, and for how long.

<p align="center"><img src="screenshots/app-en-dark.png" width="80%" alt="Permission card"></p>

| Mode | The AI can | Time limit |
|---|---|---|
| **Read only** (default) | look, list and read files in the allowed folders, take screenshots, list windows and controls | — |
| **Selected apps & folders** | change files only in the folders you list; use mouse and keyboard only in the programs you tick. No PowerShell. | 15 min – 7 days, or until you revoke |
| **Device control** | the whole PC, like remote desktop: every drive, every program, PowerShell | 15 min – 7 days, or until you revoke |

- Pick a mode, choose **For** (15 minutes, 1 hour, 4 hours, 8 hours, 24 hours, 3 days, 7 days, or **Until I revoke**)
  and press **Allow**. A countdown shows the time left; when it ends, everything goes back to Read only by itself.
  *Until I revoke* asks you to confirm first and shows "until you revoke" in orange instead of a countdown.
- A grant **survives a restart** of the app or of Windows (it is kept on this PC); only its end, **Revoke now**, the
  emergency key or `python pcctl.py revoke` take it back.
- **Revoke now** (red) takes the permission back at once for every app and every session, local and remote.
- **Connected apps** lists each app by name (ChatGPT, Claude, Claude Desktop, Cursor …), how it connects, when it was last
  seen and its calls/refusals. **Block** cuts one app off without touching the others.
- **Clipboard reading** is a separate permission (off by default) because the clipboard can hold a password or a sign-in
  code. *Allow 15 min* turns it on for a short time.

### Away from home for days

Permissions are given **on this PC only**, never by an AI app — this is what stops a leaked sign-in from taking over
the PC. So set everything **before you leave**:

1. Use a fixed tunnel address (ngrok with your free static domain, or a Cloudflare named tunnel). A Quick Tunnel
   address changes on every start, and the AI app would lose the PC after a restart.
2. Turn on **Start with Windows** in the permission card: after a restart the app starts by itself when you sign in,
   in the background (no window). Open the desktop shortcut to see the window.
3. Grant **Device control** (or *Selected apps & folders*) **For 3 days / 7 days**, or **Until I revoke**.
4. While control is on, the app keeps the PC from going to sleep by itself (the screen may still turn off).
   Windows settings the app does not change for you: plug the laptop in; *Settings → System → Power* → when plugged
   in, never sleep; *Control Panel → Power Options → Choose what closing the lid does* → **Do nothing** (if the lid
   will be closed); set **Active hours** in Windows Update so it does not restart while you are away. After a restart
   Windows waits at the sign-in screen: the app (and remote access) starts only once someone signs in.
5. Press **Close window, keep running** (next to Stop server). The status window uses about 350–600 MB of memory;
   without it the app needs about 20–25 MB, and the emergency key, the red frame and approvals (as a Windows dialog)
   keep working. The desktop shortcut brings the window back.
6. Lock the PC (**Win+L**) before you leave. AI apps keep working; nobody at the desk can use it.

Taking control back while you are away: today only on the PC (Revoke now, the emergency key) or by ending the time
limit you chose — so prefer **3 days** or **7 days** over *Until I revoke*.

### Approvals

Even with Device control, some actions wait for your **Allow** in the window (or a Windows dialog if the window is closed).
No answer within 90 seconds means **No**.

| Asks you before | Examples — the same decision whichever way the AI tries |
|---|---|
| **Deleting permanently** | `delete_path` with permanent, `Remove-Item`/`del`/`rd` in PowerShell, Shift+Delete, a "Delete permanently" button |
| **Sending something out** | `Send-MailMessage`, uploads/POSTs with `curl`/`Invoke-WebRequest`, `git push`, a **Send** button, Enter in a chat app |
| **Installing or uninstalling** | `winget install`, `msiexec`, running `setup.exe`, an **Install** button |
| **Stopping a program** | `kill_process`, `Stop-Process`/`taskkill`, **End task** in Task Manager |
| **Many file changes at once** | `file_batch`: ONE preview lists every file name and its destination; one Allow applies them all |
| **Moving to the Recycle Bin** | `delete_path` (recoverable) |

<p align="center"><img src="screenshots/approve-en-dark.png" width="70%" alt="One approval for a batch"></p>

### Emergency key

**Ctrl+Alt+Shift+F12** (change it next to *Emergency key*) works from anywhere, even when another program has the focus:
control is revoked, a held mouse button is released, waiting approvals are refused and the AI's next request is answered
"read only". A **red frame** around the screen shows whenever an AI is using your mouse or keyboard. Moving the mouse
yourself during an AI drag also stops it.

## 7. Everyday use

- **Start:** double-click the shortcut. **Stop:** the red **Stop server** button, or just close the window.
- **Read-only days:** use the *read-only* shortcut, or `python pcctl.py read-only on`. Every app can then read, search
  and take screenshots, but cannot run commands, write files, stop programs or use the mouse and keyboard.
- **More folders:** `python pcctl.py add-root "D:\Projects"` (and `remove-root`). Restart the app afterwards.
- **What the AI apps can do:**

  | Tool | Purpose |
  |---|---|
  | `run_powershell` | Run a PowerShell command (timeout up to 10 minutes, output capped) |
  | `read_file`, `list_directory`, `search_files`, `get_file_info` | Read (page by page with `offset_line` / `max_lines`), list and search files in the allowed folders. `search_files` looks in the folder itself first, answers about 2 s after it finds something (8 s at most) and continues with `cursor` |
  | `write_file` | Create, overwrite or append to a file in the allowed folders |
  | `list_processes`, `kill_process` | See and stop programs (system processes are refused) |
  | `take_screenshot` | The whole screen, **one window** (`hwnd`: only that window; when others cover it, its own picture), a **pane** of a program such as an editor's game view (find it with `list_windows` `children_of`), or a region (with `hwnd`: inside that window). `detail: "preview"` is about 4 times smaller than the default; `detail: "full"` keeps every pixel to read small text. Every picture has a `shot_id`; a click with it is refused if the window moved since (take a new screenshot) |
  | `mouse_click`, `mouse_move`, `mouse_scroll`, `type_text`, `press_keys` | Use the mouse and keyboard (`press_keys` takes one key or shortcut, also `+` or `plus`; text goes with `type_text`) |
  | `input_sequence` | Up to 20 clicks, typing, keys and waits in **one** request, each step checked like the single tools, the window and the permission checked again before every step. `screenshot_after` returns a picture of the window after the last step in the same reply (look, act and check in one request). If the window moves or closes, or you revoke, it stops and returns `last_completed_step`, so no click is done twice |
  | `server_info` | Show the allowed folders and the mode |
  | `list_windows`, `focus_window`, `window_action` | Find, bring forward, move, resize, minimize or close any window (by handle, so same-titled windows are never confused); `children_of` lists a window's panes |
  | `ui_inspect`, `ui_action`, `what_is_at` | Read and operate the buttons, fields, menus and lists of any program by name — the reliable way |
  | `mouse_drag` | Drag and drop (stops at once if you move the mouse or press the emergency key) |
  | `launch_app`, `open_url` | Start any program, document or store app; open a page in any browser (Edge, Chrome, Firefox, Brave …) |
  | `file_batch`, `delete_path`, `make_directory` | Many file changes in one approved step; delete to the Recycle Bin or permanently (separate approval) |
  | `clipboard_get`, `clipboard_set` | Read (separate permission) or set the clipboard |
  | `system_info` | OS, CPU, memory, disks, screens, battery |

- **Speed.** Through ChatGPT each request costs about 2.5 s of travel on top of the work (the PC side is usually under
  0.2 s, see [PERFORMANCE.md](PERFORMANCE.md)). Fewer requests make tasks faster: `input_sequence` for several inputs,
  `detail: "preview"` screenshots to find things, a window (`hwnd`) or `region` capture to read small text.
  `logs\timing-<date>.jsonl` holds the time of every request (no arguments, paths or tokens), so you can compare.
- **Good prompts:** "Search my Documents for files mentioning *invoice* from this year", "Take a screenshot and tell me
  what is open", "Create `notes\todo.md` with these items…", "How much disk space is free?".

## 8. Security

**How a request is checked.** Web app → your tunnel → `127.0.0.1:8765` → OAuth token check (or: desktop app → stdio) → tool → path rules → audit
log → result.

| Protection | Details |
|---|---|
| Local only | The server binds to `127.0.0.1`; any other address in the config is refused. The status window runs on a separate random local port that the tunnel never exposes. |
| Sign-in | OAuth 2.1 with PKCE (S256) is required; the client secret is 64 random characters; return addresses are limited to ChatGPT, Claude and loopback (for local apps). |
| Your approval | Every new connection needs the approval code that only the window on your PC shows. 5 wrong tries reset the code. |
| Tokens | 1-hour access tokens, single-use refresh tokens, stored only as SHA-256 hashes. |
| Folders | Paths are resolved to their real target (links, junctions, `..`) before checking. UNC paths, `\\?\` paths, alternate data streams and 8.3 short names are refused. |
| Protected by default | `.ssh`, `.codex`, `.claude`, `.gnupg`, `.aws`, `.azure`, `.kube`, `.docker`, `.cloudflared`, `.env*`, keystores (`*.keystore`, `*.jks`, `*.p12`, `*.pfx`), `*.pem`, `*.key`, `*.kdbx`, `id_rsa*`, `id_ed25519*`, `credentials*`, browser login databases, Windows credential vaults, and the app's own folder. They are also hidden from listings and searches. |
| Commands | Environment variables that look like secrets are removed before PowerShell starts; commands naming protected files or folders are refused. |
| Logging | Every call, sign-in and approval goes to the audit log before the result is returned. |

**Add your own protected folders** in `config\config.json` → `denied_paths` (folders) or `denied_names`
(name patterns such as `*.secret`). Restart the app.

**Turn tool groups off** with `"enable_shell": false`, `"enable_input": false` or `"enable_screenshot": false`.

**Honest limit.** `run_powershell` runs with your Windows account's rights. Its filter is best effort, not a sandbox.
If you want your keys to be untouchable, use read-only mode or set `"enable_shell": false`. Never run the app as
Administrator.

## 9. Emergency stop and recovery

| Situation | Do this |
|---|---|
| Take control back now | Press the **emergency key** (Ctrl+Alt+Shift+F12) or **Revoke now**: every app is read-only again, held mouse buttons are released |
| Stop everything now | **Stop server** in the window, close the window, double-click **PC Control MCP - STOP**, or run `python pcctl.py stop`. The server, the tunnel and any running command end immediately. |
| Stop and cut every app off | `python pcctl.py stop --revoke` |
| Keep running but force web apps to ask again | **Revoke access** in the window, or `python pcctl.py revoke` |
| You think the client secret leaked | `python pcctl.py rotate-secret`, restart the app, and paste the new secret into the connector in your AI app |
| Something unexpected happened | Stop, revoke, then open **Audit log** and read the last entries (section 10) |

## 10. The audit log

- Location: `logs\audit-YYYY-MM-DD.jsonl` inside the app folder (button **Audit log** opens it).
- One JSON object per line: time, event, tool, arguments, client, source address, result and duration.
- File contents written by `write_file` and anything that looks like a token are never stored; only lengths and
  fingerprints.
- Useful events: `tool.call` (with `status` ok / denied / error), `auth.approved`, `auth.approval_code_wrong`,
  `auth.rejected`, `auth.revoke_all`, `server.start`, `server.stop`.

## 11. Troubleshooting

| Problem | Fix |
|---|---|
| Red **Tunnel app not installed** | Install it (section 4) or set its full path in `tunnel_options`. |
| ngrok asks for an authtoken you already added | The Microsoft Store copy cannot read your token; point `tunnel_options.ngrok_path` at the winget/ZIP copy. |
| A web app says it cannot reach the server | The window must be open and green; the URL must end with `/mcp`; a Quick Tunnel URL changes on every start. |
| The AI says **READ-ONLY** | Grant *Selected apps & folders* or *Device control* in the window (section 6). |
| The AI says **NEEDS USER** | The PC is locked or an administrator prompt is open: only you can answer it. |
| The AI says **CANCELLED** | The window changed since its screenshot, you moved the mouse, or you pressed the emergency key. |
| An approval never appears | It shows in the status window; if the window is closed, a Windows dialog appears instead. No answer = No. |
| A desktop app shows no tools | Copy the config again from *Connect an app*; the command must be `python.exe` (not `pythonw.exe`) and the path to `pcctl.py` must exist. Restart the app. |
| The approval page says *redirect_uri not allowed* | Add the prefix your app uses to `oauth.allowed_redirect_uri_prefixes`. |
| *That code is not correct* | Copy the code from the window again; after 5 wrong tries a new code appears and you start again from your AI app. |
| A tool answers *DENIED* | The path is outside the allowed folders or protected. Add a folder with `add-root` if it is safe. |
| Black or empty screenshot | The screen is locked, or the app is not running in your Windows session (start it from the shortcut). |
| Clicks land in the wrong place | Take a new screenshot first; click positions refer to your latest screenshot (or the one named by `shot_id`). |
| ChatGPT shows fewer tools than the app has | ChatGPT keeps the tool list from when the connector was made: refresh it, or delete it and create it again (5.1). |
| A search stops with `has_more` | Normal: it answers quickly with what it found. Ask the AI to continue (it passes the `cursor`) or to search a smaller folder. |
| The window does not open | Run `python pcctl.py gui` in PowerShell to see the error, or `python pcctl.py gui --tk` for the simple window. |
| Port 8765 is busy | Change `port` in the config (and in your Cloudflare `config.yml`). |

## 12. Uninstall

1. Stop the app.
2. Remove the connector from each AI app (and the `pc-control` entry from desktop app configs).
3. Delete the three desktop shortcuts and the app folder (this also deletes the config, tokens and logs).
4. Optionally uninstall ngrok or cloudflared with `winget uninstall`.

## 13. FAQ

**Does my data go to a third party?** Only through the tunnel you choose and to the AI app you connect. The app has no
servers, analytics or telemetry.

**Can someone who finds my URL control my PC?** No. They also need a valid OAuth sign-in, which requires the client
secret or your approval with the code shown only on your screen.

**Can an AI app read my SSH keys or `.env` files?** Not through the file tools. Commands that name them are refused, but see
the honest limit in section 7.

**Does it work on macOS or Linux?** No, it is built for Windows.

## 14. Credits and license

PC Control MCP is designed and developed by **Mustafa Al-Abbas** — [mustafaalabbas.dev](https://mustafaalabbas.dev).
Released under the [MIT License](../LICENSE). Product names (ChatGPT, Claude, Gemini, …) are trademarks of their owners; this is an
independent project, not affiliated with any of them.

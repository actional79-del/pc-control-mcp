# Test results — PC Control MCP 1.3.2

Windows 11 Pro (build 26300), one screen 2560×1600 at 125 %, 20 cores, Python 3.12, Microsoft Edge. 2026-11-26.
The release ZIP is reproducible: `python tools/verify_build.py <zip> <sha256>` checks every file against
`BUILD-INFO.json` and its `source_id`.

| Suite | Result | What it proves |
|---|:---:|---|
| Unit tests (`tests/test_*.py`) | **161 / 161** | every tool; OAuth 2.1 + PKCE; approval code lockout; stdio and SSE; per-client modes; path escapes; audit log; status window server; permissions, approvals, window safety, emergency stop (see below for the newest groups) |
| — `test_perf.py` (speed, paging) | 26 | search answers in time and continues with `cursor` without loss or repeats; protected names, protected folders and junctions stay hidden; access re-checked while running; `read_file` pages; `press_keys` symbols; preview screenshots and `shot_id`; timing log without paths or tokens; `input_sequence` stops after a revoke or at expiry |
| — `test_long_grant.py` (long use) | 8 | 24 h / 3 / 7 days; more than 7 days refused; *until I revoke* survives a restart and ends on Revoke now or the emergency key; a hand-edited grant with no end is read-only; the window grants it only with a confirmation; server_info reports it; the PC is kept awake only while control is on; Start with Windows creates and removes its shortcut; **close window, keep running**: no stop without heartbeats, approvals switch to the Windows dialog, the shortcut reopens the window |
| Acceptance on real windows (`tests/acceptance/`) | **16 / 16** | 8 in `test_real_apps.py` (desktop app, browser, canvas, same titles, window change, emergency key during a drag 28–41 ms, user takeover, secure desktop) + 8 in `test_window_capture.py` (window picture while covered, child pane, region, click through the window screenshot, STALE SCREENSHOT after a move, `input_sequence` with the picture after the last step, stop when the window moves, an uncovered window captured from the screen without disturbing the program) |
| New user from the release ZIP (`tools/e2e_clean_run.py`) | **16 / 16** | below |
| Long-use lifecycle (`tools/longrun_check.py lifecycle`) | **pass** | a grant still on after the app restarts, read-only at its end, the next change refused, nothing created; keep-awake held while control is on and released 2 s after the end; Revoke now during `input_sequence`: stopped after step 1, the key step not sent, keep-awake released within 4 s |
| Long-use soak (`tools/longrun_check.py soak`) | **pass** | see [PERFORMANCE.md](PERFORMANCE.md): idle 0.14 % of the whole processor with the window open, 0.00 % without it; no memory growth |
| Upgrade and roll-back (`tools/upgrade_check.py`) | **3 / 3** | sign-ins made with 1.3.0 and 1.3.1 keep working on 1.3.2 and see 31 tools; a sign-in made with 1.3.2 keeps working on 1.3.1; `input_sequence` and the search `cursor` work each time |
| Official MCP TypeScript SDK | **3 / 3** | Streamable HTTP through the public tunnel, legacy SSE, stdio (read-only client) |
| Task benchmark, 1.3.1 vs 1.3.2 (`tools/bench_tasks.py --runs 30`) | **4 tasks × 30 runs × 2 builds, all correct** | see [PERFORMANCE.md](PERFORMANCE.md) |
| Benchmark, 1.3.0 vs 1.3.1 (`tools/bench.py`) | see [PERFORMANCE.md](PERFORMANCE.md) | the Desktop search through the tunnel went from 25.4 s (p95 46 s) to 2.3 s |

## New user from the release ZIP

The ZIP was extracted into a new folder with no configuration, and the guide was followed step by step.

| Step (guide section) | Result |
|---|:---:|
| `install-shortcuts.ps1` creates the 3 shortcuts (into a test folder, not the real desktop) | ✅ |
| The shortcut points to this copy | ✅ |
| Started from the shortcut; first start is **read only** | ✅ |
| *Connect an app* (Cursor) gives a config that uses this copy's paths; the stdio client starts from it | ✅ |
| A change before any permission is **refused** | ✅ |
| Owner grants *Selected apps & folders* for the test folder (1 h) | ✅ |
| `search_files` finds the two invoices | ✅ |
| `take_screenshot` of the status window by its hwnd (window picture) | ✅ |
| One approval preview for the 11 file operations; one Allow | ✅ |
| Report written; files in the right folders; `.tmp` in the Recycle Bin | ✅ |
| **Revoke now** → read only; the next request refused; nothing written | ✅ |

Video (window only, demo data): [e2e/e2e-permission-flow.mp4](e2e/e2e-permission-flow.mp4) · raw: [e2e/e2e-result.json](e2e/e2e-result.json).

## Open

- **A separate Windows account or a virtual machine.** Not available here: Windows Sandbox is not installed on this PC
  (enabling it is a Windows feature that needs administrator rights and a restart). The new-user run above used a new
  folder, a new configuration and the published guide on the developer's account. To repeat on a clean account:
  sign in as the new user, install Python 3.10+, unzip, run `python tools\e2e_clean_run.py <zip>`.
- **Two screens with different scaling (100 % + 150 %).** One screen here; `tools/monitor_check.py` is ready.
- **Live lock screen and UAC.** Simulated in unit tests.
- **ChatGPT itself.** One live sample by the owner (search 3.32 s, version 1.3.2, 31 tools announced). A chat that was
  open before the tool list was refreshed keeps its old list (15 tools): open a new chat after **Refresh**.
- Programs running as Administrator, games with anti-cheat.

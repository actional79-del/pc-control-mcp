# Design notes

## Status window — direction chosen (2026-11-25)

Three directions were explored as real HTML previews (`mockups/*.png`):

| | Direction | Idea |
|---|---|---|
| A | Aurora | One premium screen: glowing status hero, big URL and approval-code cards, compact stats |
| B | Control Center | Sidebar navigation and a dense live-activity table for power users |
| C | Guided pairing | Three numbered steps that walk a new user through connecting |

**Chosen by the author: A + the live activity feed from B.** A gives the strongest first impression for people
who download the project; B's feed answers "what is ChatGPT doing on my PC right now?" without leaving the screen.

**Technology.** The window is a local web page (`app/ui/`) shown in an Edge `--app` window instead of Tkinter:
real typography, Arabic shaping and right-to-left layout, blur, gradients and motion, and one visual language shared
with the approval page (`app/pages.py`). No dependency is added (Edge ships with Windows); Tkinter
(`app/gui.py`) remains the fallback.

**Shared tokens.** Background `#090C15` / `#F2F4F9`, brand gradient `#6366F1 → #4F8CF0 → #14B8A6`, success `#22C55E`,
warning `#F5A524`, danger `#F05252`, radius 20 px cards / 12 px controls, Segoe UI Variable + Cascadia Code.

Design and development: Mustafa Al-Abbas.

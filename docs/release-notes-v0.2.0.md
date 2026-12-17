# Skyclick v0.2.0 — Visible overlay, pointer-safe clicks, MCP for every harness

Repo: https://github.com/metahubaifeel/skyclick

Second public release. Skyclick is a Linux/X11 voice-and-accessibility computer-use agent that pairs **local Chinese/English Whisper STT**, the **Freefall planner**, and **Orca's accessibility executor** — now with an on-screen click-through highlight/HUD and a stdio MCP server usable from Claude Code, Codex, pi, Cursor or any MCP client.

## Highlights

- **Click-through cursor companion + HUD overlay (`src/skyclick/overlay.py`)**
  - Before each accessibility click, a 64 px orange (`#ff8b00`) / white highlight ring + centre dot + crosshair fades in on the target element's screen centre (~750 ms, fade-in 90 ms / fade-out 260 ms).
  - Bottom-left HUD capsule narrates the session: `🎤 听到了：用计算器算 12 乘 34` → `正在想…` → `点击 = 按钮` (real element label) → `完成 ✓`.
  - Never takes focus, input or clicks: RGBA visual transparent CSS, `set_accept_focus(False)`, `set_focus_on_map(False)`, `keep_above`, `skip_taskbar`, `Gdk.WindowTypeHint.NOTIFICATION`, `Gdk.Window.set_pass_through(True)` + empty X11 `ShapeInput` via python-xlib.
  - Runs as a child process, non-blocking, fail-open; if it fails to start or crashes, actions continue normally. `--no-overlay` disables it. Debug capture via `SKYCLICK_OVERLAY_CAPTURE` / `SKYCLICK_OVERLAY_CAPTURE_DIR`.
- **Never steals your mouse — explained and measured**
  - Actions remain `orca computer click/type-text --app APP --element-index N` (AT-SPI element actions, no pointer motion).
  - Full 161.6 s calculator run: before, after and **809 / 809 samples every 0.2 s** during the run were `(1500, 900)` — `proof/mouse-untouched.log`.
  - Real click-through check: `xdotool mousemove/click` under an active highlight + HUD did not change the active window.
- **`skyclick mcp` — stdio MCP server (`src/skyclick/mcp_server.py`)**
  - Standard library only, newline-delimited JSON-RPC 2.0 (also accepts Content-Length framing).
  - 4 tools: `skyclick_say` (default `wait=true`), `skyclick_observe` (task + Orca app state, optional JPEG screenshot), `skyclick_status`, `skyclick_stop`.
  - Copy-paste configs for Claude Code, Codex, pi, Cursor and generic JSON: [docs/mcp-harnesses.md](mcp-harnesses.md).
  - Verified: pi config switched to `skyclick mcp` (`pi mcp list` → `skyclick: connected, 4 tools`); a real MCP client drove `skyclick_say {"text":"用计算器算 12 乘 34","wait":true}` → `done`, exit 0, calculator **408**.
- **Verified v0.2.0 demo (408)**
  - MCP-driven run, 161.6 s wall, state `done`, exit 0, 7 element clicks (`#31 C, #20 1, #21 2, #25 ×, #24 3, #12 4, #35 =`).
  - Evidence: `proof/mcp-calculator-run.log`, `proof/mcp-tools-list.log`, `proof/skyclick-say-zh-v0.2.0.log`, `proof/calculator-408-tree-v0.2.0.txt` (`list item, Text: 12×34 = 408`), `proof/mouse-untouched.log`.
  - Media: `docs/demo.gif` (20.75 s edit showing all 7 rings + HUD + final 408), `docs/screenshot-overlay.png` (click moment: ring on `=` + HUD `点击 = 按钮`), `docs/screenshot-calculator-408.png`.
- **Upstream Freefall review since v0.1.0**
  - Upstream still has no v0.2.1 release; Linux AppImage SHA-256 unchanged. `origin/main` added 3 commits after the v0.2.0 release commit (`4fbea32`, `9f629e4`, `4ddb9ab`).
  - Linux `--mode drive` is **still not unlocked** (still needs app consent/stop monitor). Post-release Linux changes are fixes only: 5 s AT-SPI target registration wait, portal/stop-monitor error surfacing, AppRun cleanup/reaping, versioned client name, portal first-frame timeout/zero-size handling.
  - MCP surface unchanged (same 9 `freefall mcp` tools); protocol schema only added optional `frontmost_bundle` and clarified `computer.label.updated`.
  - Merged: `install.sh` and the local brain checkout now pin upstream `4ddb9ab5ba59b7576f63ae4d8a7423344bd25bee` (source; AppImage remains v0.2.0). Also fixed Skyclick's element-table eviction bug (kept only 8 tables and dropped `t1` while the planner still referenced it) — now retains up to 256.
- **Compatibility / install**
  - Still Ubuntu/Debian X11, no sudo, user-local install, AppImage not committed to git.
  - New dependency: none beyond GTK3 (already present on GNOME) for the overlay; MCP server uses Python stdlib.

## CLI additions

- `skyclick mcp` — run the stdio MCP server.
- `skyclick say|listen|demo --no-overlay` — disable the highlight ring + HUD.
- `skyclick say` / `demo` default overlay on.

## Known limitations in v0.2.0

- Linux X11 only; overlay expects X11 + GTK3 RGBA compositing (fail-open elsewhere; Wayland untested).
- Still requires Orca + AT-SPI; slow (~15–17 s/action) on a messy AT-SPI bus (environment quirk in our test machine).
- Planner requires an OpenAI-compatible LLM endpoint; local Whisper model must exist at `~/.cache/whisper/small.pt`.
- `skyclick_say` over MCP blocks by default (`wait=true`); use `wait=false` + `skyclick_status`.
- Limited action surface (click/press/type/scroll/set-value/hotkeys; no drag/gesture/app launch), terminal push-to-talk only, narrow test matrix (Ubuntu 26.04 / GNOME / X11 + `gnome-calculator`).

## Credits & license

MIT. Freefall (https://github.com/walidboulanouar/freefall) v0.2.0 + post-release commit `4ddb9ab` provides the planner brain, protocol and AppImage; Orca provides the Linux accessibility/computer-use CLI. Independent project, not affiliated with OpenAI.

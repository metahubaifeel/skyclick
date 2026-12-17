# Skyclick

**Open-source Skydive for Linux — speak (Chinese or English), it sees your screen, shows a click-through highlight ring + HUD, and clicks through Orca's accessibility tree. Use it from any MCP harness.**

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Platform: Linux X11](https://img.shields.io/badge/platform-Linux%20X11-2ea44f?logo=linux&logoColor=white)](#known-limitations)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![STT: local Whisper](https://img.shields.io/badge/STT-local%20Whisper%20(offline)-orange.svg)](#chinese-voice--local-whisper)
[![LLM: OpenAI-compatible](https://img.shields.io/badge/LLM-any%20OpenAI--compatible%20endpoint-6f42c1.svg)](#configuration)
[![MCP: stdio](https://img.shields.io/badge/MCP-stdio%20(Claude%20Code%20%2F%20Codex%20%2F%20pi%20%2F%20Cursor)-blueviolet.svg)](docs/mcp-harnesses.md)
[![GitHub stars](https://img.shields.io/github/stars/metahubaifeel/skyclick?style=social)](https://github.com/metahubaifeel/skyclick)

[中文说明](README.zh-CN.md)

![Skyclick v0.2.0 demo: Chinese command drives the calculator to 408 with the highlight ring and HUD overlay visible](docs/demo.gif)

> One Chinese sentence — `用计算器算 12 乘 34` — recorded locally or typed, transcribed offline by Whisper, planned by a Freefall brain, and executed as `orca computer click --element-index N` accessibility actions while a click-through overlay draws an orange/white ring on the element about to be clicked and a HUD capsule narrates the run. The calculator ends at **408**.

**Table of contents:** [Why Skyclick](#why-skyclick) · [30-second quick start](#30-second-quick-start) · [What a run looks like](#what-a-run-looks-like) · [Overlay](#on-screen-overlay-cursor-companion--hud) · [Mouse safety](#why-it-never-steals-your-mouse) · [MCP harnesses](#use-from-any-mcp-harness-claude-code--codex--pi--cursor) · [How it works](#how-it-works) · [Chinese voice](#chinese-voice--local-whisper) · [Configuration](#configuration) · [Comparison](#how-it-compares) · [Upstream since v0.1](#upstream-freefall-since-v010) · [Known limitations](#known-limitations) · [License](#license-and-credits)

---

## Why Skyclick?

OpenAI's Skydive showed how natural voice-driven computer use can feel. [Freefall](https://github.com/walidboulanouar/freefall) and [Opensky](https://github.com/saadkamal/opensky) opened up the idea, but Linux got the short end: Freefall's Python brain only ships capture/input backends for macOS and Windows, and its Linux AppImage client is a preview limited to dry-run/background (drive mode still needs the app's consent flow).

Skyclick is a small, working, MIT-licensed bridge that makes the whole loop real on **Ubuntu/Debian X11** today:

- **Visible on screen — click-through overlay** — before each accessibility click, an orange/white 64 px ring + centre dot + crosshair fades in on the target element (~750 ms), while a bottom-left HUD capsule shows `🎤 听到了：用计算器算 12 乘 34` → `正在想…` → `点击 × 按钮` → `完成 ✓`. The overlay never takes focus, input or clicks (RGBA visual, no-accept-focus, keep-above, skip-taskbar, empty X11 input shape / `set_pass_through`). It runs in a child process and is fail-open: if it crashes, actions continue.
- **Never steals your mouse** — every action is still executed through Orca's accessibility control (`orca computer click --element-index N`, AT-SPI actions), not raw XTest or pointer moves. The overlay is click-through too. During the full demo, 809 `xdotool getmouselocation` samples before/during/after all read `(1500, 900)` — see [proof/mouse-untouched.log](proof/mouse-untouched.log).
- **One MCP server for every harness** — `skyclick mcp` is a stdlib-only stdio MCP server exposing `skyclick_say`, `skyclick_observe`, `skyclick_status`, `skyclick_stop`. Copy-paste configs for Claude Code, Codex, pi, Cursor and generic JSON are in [docs/mcp-harnesses.md](docs/mcp-harnesses.md). The v0.2.0 demo itself was driven through `tools/call skyclick_say` (see [proof/mcp-calculator-run.log](proof/mcp-calculator-run.log)).
- **Local voice, including Chinese** — push-to-talk in the terminal, transcribed offline by the existing local `whisper` CLI. No cloud STT.
- **Freefall plans, Orca clicks** — the upstream Freefall planner receives a screenshot + an accessibility element table (`#N` IDs) and emits `press #N` / `type #N "..."`. Every command is executed through `orca computer ... --element-index N`, not blind coordinate clicks.
- **Any OpenAI-compatible model** — reuse the same Freefall brain with OpenAI, OpenRouter, a relay, or a local endpoint.
- **No sudo, no system modifications** — `./install.sh` installs into `~/.local/share/skyclick` and symlinks `~/.local/bin/skyclick`.

<p align="center">
  <img src="docs/screenshot-overlay.png" alt="Skyclick overlay at click time: orange ring on the calculator = button, HUD capsule at bottom-left reading 点击 = 按钮" width="820">
  <br><em>Click moment: the ring is centred on the <code>=</code> button and the HUD reads <code>点击 = 按钮</code> (docs/screenshot-overlay.png).</em>
</p>

<p align="center">
  <img src="docs/screenshot-calculator-408.png" alt="gnome-calculator showing 12×34 = 408 after a Skyclick run" width="460">
</p>

## 30-second quick start

Requirements: Ubuntu/Debian with X11, Python 3.11+, `python3-gi` + AT-SPI (`gir1.2-atspi-2.0`), Orca desktop with the `orca` CLI on `PATH`, `git`, `curl`, GTK3 (already present on GNOME) for the overlay, and (for voice) the `whisper` CLI + a local model in `~/.cache/whisper/`.

```bash
git clone https://github.com/metahubaifeel/skyclick.git
cd skyclick
./install.sh                    # uv + venv + Freefall + AppImage + config + symlink

# edit ~/.config/skyclick/config.toml -> [provider] base_url / model
export SKYCLICK_API_KEY="your-api-key-here"   # never stored in the repo or config by install.sh
skyclick doctor
```

Then, with `gnome-calculator` open on screen:

```bash
skyclick say "用计算器算 12 乘 34"     # text entry (Chinese or English), overlay on by default
skyclick say "..." --no-overlay        # disable the ring + HUD
skyclick listen                         # push-to-talk: SPACE/ENTER start, SPACE/ENTER stop
skyclick mcp                            # stdio MCP server for any harness
```

Connect a harness (Claude Code / Codex / pi / Cursor) with the snippets in [docs/mcp-harnesses.md](docs/mcp-harnesses.md):

```bash
claude mcp add skyclick -- ~/.local/bin/skyclick mcp     # Claude Code
pi mcp add skyclick -- ~/.local/bin/skyclick mcp          # pi
# Codex: ~/.codex/config.toml [mcp_servers.skyclick] command = "skyclick", args = ["mcp"]
# Cursor: .cursor/mcp.json {"mcpServers":{"skyclick":{"command":"skyclick","args":["mcp"]}}}
```

No `install.sh`? For a manual dev install, use Python 3.12 with `python3-gi`, `websockets`, `Pillow` and a Freefall checkout (`freefall/`); `./skyclick` falls back to `python3` and detects `freefall/.venv` automatically.

### What a run looks like

```text
$ skyclick say "用计算器算 12 乘 34"
skyclick v0.2.0 — Open-source Skydive for Linux
[skyclick] instruction: 用计算器算 12 乘 34
[skyclick] target app: gnome-calculator
[skyclick] overlay: on
[translate] zh -> en: In Calculator, click C to clear, then click 1, 2, ×, 3, 4, and = in order, and finish after seeing the result.
[skyclick] reusing brain on ws://127.0.0.1:8785/v1/session
[overlay] overlay started (pid 778574)
[  31.16] session s_2cc7d7dc... brain=freefall/0.2 provider=openai-compatible:gpt-6.2-sol decider=local
[  31.16] frame #1 360x491 elements=42 (table t1)
[  31.36] task 3 [active]: In Calculator, click C to clear, then click 1, 2, ×, 3, 4, and = in order, and finish after seeing the result.
[  31.36] label: Thinking
[  33.96] CMD c_000000000001 line='press #31' element={'table': 't1', 'n': 31}
[  50.60] OK  'press #31' -> orca computer {'verb': 'click', 'element_index': 31}
...
[ 154.88] OK  'press #35' -> orca computer {'verb': 'click', 'element_index': 35}
[ 157.27] task 3 [done]: In Calculator, click C to clear, then click 1, 2, ×, 3, 4, and = in order, and finish after seeing the result.
[ 157.28] finished: done
[skyclick] session finished (exit 0)
```

The v0.2.0 verification run was started through **MCP** (`skyclick_say`, `wait=true`): state `done`, exit 0, wall time 161.6 s, 7 element clicks (`#31 C, #20 1, #21 2, #25 ×, #24 3, #12 4, #35 =`), calculator shows **408**. Raw evidence: [proof/skyclick-say-zh-v0.2.0.log](proof/skyclick-say-zh-v0.2.0.log), [proof/mcp-calculator-run.log](proof/mcp-calculator-run.log), [proof/calculator-408-tree-v0.2.0.txt](proof/calculator-408-tree-v0.2.0.txt).

*The ~16 s per click is an environment quirk (one unresponsive app on the AT-SPI bus), explained under [Known limitations](#known-limitations).*

## On-screen overlay (cursor companion + HUD)

`skyclick say` / `listen` / `demo` start a separate overlay process by default (`--no-overlay` turns it off):

```bash
python3 -m skyclick.overlay        # GTK3/X11, spawned by the client
```

- **Highlight ring** — 64 px orange ring (`#ff8b00`) + white inner ring + centre dot + crosshair ticks, 16 px soft glow, fade-in 90 ms / hold / fade-out 260 ms (≈750 ms total). Shown at the element's on-screen centre **before** the `orca computer click --element-index N` call.
- **HUD capsule** — bottom-left rounded capsule with a status dot and the live narration: `🎤 听到了：<instruction>` → `正在想…` → `点击 <label> 按钮` (e.g. `点击 × 按钮`, `点击 = 按钮`) → `完成 ✓` / `已停止`.
- **Click-through by construction** — GTK `Gtk.Window` with RGBA visual + transparent CSS, `set_accept_focus(False)`, `set_focus_on_map(False)`, `set_keep_above(True)`, `set_skip_taskbar_hint(True)`, `set_skip_pager_hint(True)`, `Gdk.WindowTypeHint.NOTIFICATION`; the X11 input shape is cleared to an empty region via `Gdk.Window.set_pass_through(True)` and `XShapeCombineRectangles(ShapeInput, empty)` (python-xlib). Keyboard focus and pointer clicks pass straight to the window underneath.
- **Non-blocking & fail-open** — commands are JSON lines written to the overlay subprocess's stdin; any spawn/GTK failure disables the overlay and the session continues normally. The client never waits on the overlay; it closes it ~1.4 s after the task finishes so `完成 ✓` is visible.
- **Proof capture** — `SKYCLICK_OVERLAY_CAPTURE=<path>` (or `SKYCLICK_OVERLAY_CAPTURE_DIR=<dir>`) makes the overlay grab the root X11 screen 210 ms after a highlight, while the ring is fully faded in. `docs/screenshot-overlay.png` is click 7 of the verified run (`点击 = 按钮`, calculator showing `12×34`).

## Why it never steals your mouse

Two independent layers keep the real pointer untouched:

1. **Element-index clicks, not pointer clicks.** Freefall emits `press #N` / `type #N`; `src/skyclick/client.py` resolves `#N` against the accessibility table and calls `orca computer click --app APP --element-index N`. Orca activates the AT-SPI action on that element — no XTest motion, no synthetic pointer events, no coordinate clicking. Coordinate commands from the planner are hit-tested against the element table and converted to `--element-index` whenever a clickable element matches.
2. **Click-through overlay.** The overlay is an input-transparent X11 window: empty input shape (`XShape`/`set_pass_through`) means all pointer events go to the app beneath; `accept_focus=False` + `focus_on_map=False` mean it never takes keyboard focus; `keep_above` + `skip_taskbar` + `NOTIFICATION` hint keep it visible without entering the taskbar or stealing activation.

**Measured proof** ([proof/mouse-untouched.log](proof/mouse-untouched.log)):

| Check | Result |
|---|---|
| Before run (`xdotool getmouselocation --shell`) | `X=1500 Y=900` |
| Polling during the whole 161.6 s run (every 0.2 s) | **809 / 809 samples = `(1500, 900)`** |
| After run | `X=1500 Y=900` |
| Clicks executed | 7 × `orca computer click --element-index N` |

The overlay's click-through was also checked with a real `xdotool mousemove/click` while a highlight + HUD were on screen: the active window did not change and the click fell through to the desktop.

## Use from any MCP harness (Claude Code / Codex / pi / Cursor)

`skyclick mcp` is a **stdio MCP server** (newline-delimited JSON-RPC 2.0, also accepts Content-Length framing; standard library only, no extra install). Tools (4):

| Tool | Purpose |
|---|---|
| `skyclick_say` | Run a text instruction through the whole Skyclick pipeline (`text`, optional `app`, `seconds`, `wait`, `wait_seconds`, `dry_run`, `no_overlay`). Default `wait=true`; returns state, exit code and log tail. |
| `skyclick_observe` | Last task/log tail + target app window, element summary, optional JPEG screenshot via Orca (`app`, `include_screenshot`, `max_elements`). |
| `skyclick_status` | Version, brain port/state, current/last task, provider model/base URL (never the key), overlay status. |
| `skyclick_stop` | Stop the running task and the Skyclick-managed Freefall brain. |

Full copy-paste snippets (Claude Code CLI + `.mcp.json` / `~/.claude.json`, Codex `~/.codex/config.toml`, pi `pi mcp add` / `~/.pi/agent/mcp.json`, Cursor `.cursor/mcp.json`, generic JSON) live in **[docs/mcp-harnesses.md](docs/mcp-harnesses.md)**.

Verified in v0.2.0: the pi config was switched from the raw `freefall mcp` entry to `skyclick mcp` (`pi mcp list` → `skyclick: connected, 4 tools`), and an MCP client ran `initialize` → `tools/list` → `tools/call skyclick_say {"text":"用计算器算 12 乘 34","wait":true}` to completion (408). Logs: [proof/mcp-tools-list.log](proof/mcp-tools-list.log), [proof/mcp-calculator-run.log](proof/mcp-calculator-run.log).

## How it works

![Skyclick architecture diagram](docs/architecture.svg)

1. **Capture / voice** — `skyclick listen` records 16 kHz mono WAV with `arecord` while you hold push-to-talk; `skyclick say` takes text directly. Chinese is normalized to a concise English prompt by a one-shot call to the same OpenAI-compatible provider (fallback: raw Chinese).
2. **Local STT** — `whisper` transcribes with `~/.cache/whisper/small.pt` on CPU, offline. `--stt-cmd '... {wav}'` plugs in any other local STT.
3. **Freefall brain** — Skyclick starts `python -m freefall serve --decider local --provider openai-compatible:<model>` on demand, passing `FREEFALL_OPENAI_COMPATIBLE_BASE_URL` and `OPENAI_COMPATIBLE_API_KEY` via the environment only.
4. **Accessibility executor** — `src/skyclick/client.py` speaks Freefall's v1 WebSocket protocol, captures the target window via X11 (read-only) and aligns AT-SPI geometry to Orca's element indexes. Freefall's `press #N` / `type #N` commands become `orca computer click/type-text --app APP --element-index N`.
5. **Overlay** — before each click the client sends the screen coordinates + label to `src/skyclick/overlay.py`; the HUD tracks brain labels and task state.
6. **MCP facade** — `src/skyclick/mcp_server.py` exposes the same pipeline as 4 MCP tools; `skyclick_say` runs the CLI in a background process (logged to `~/.local/state/skyclick/mcp-last.log`) and optionally waits for it.
7. **Result** — the next frame shows the updated screen to the planner until `done` or the timeout.

## Chinese voice & local Whisper

Skyclick was built for Chinese speakers first:

- **STT is local and offline**: `whisper` CLI (CPU) + `~/.cache/whisper/small.pt`, language `zh` by default. No audio leaves the machine. English also works (`--language en`, or `--language auto`).
- **Tested transcription** of the fixture phrase `用计算器算 12 乘 34`:
  `[stt] heard: 用计算器算12x34。`
- **Planner prompt adapter**: Freefall's prompt is English. In our tests, sending a normalized English instruction through the configured LLM is the most reliable:

  ```text
  [translate] zh -> en: In Calculator, click C to clear, then click 1, 2, ×, 3, 4, and = in order, and finish after seeing the result.
  ```

  The adapter is deliberately explicit for calculator tasks (clear → click each digit/operator → `=`), which matches the accessibility button sequence the planner executes reliably. If the translation call fails, Skyclick sends your original Chinese instruction to the planner instead. Pass `--no-translate` to always send the raw Chinese (it also worked in our early tests, but the translated path was more consistent).
- **Push-to-talk**: `skyclick listen` → `SPACE`/`ENTER` starts recording, `SPACE`/`ENTER` stops → Whisper → planner. For an existing audio file (tests, voice notes): `skyclick listen --wav test.wav`.
- **Bring your own STT**: `skyclick listen --stt-cmd 'my-stt {wav}'` (the command must print the transcript to stdout).

<p align="center">
  <img src="docs/screenshot-calculator-408.png" alt="Clean screenshot of gnome-calculator showing 408" width="460">
</p>

## Configuration

`~/.config/skyclick/config.toml` is created by `install.sh` with placeholders only:

```toml
[provider]
base_url = "https://api.openai.com/v1"
model = "gpt-4o-mini"
# api_key = ""            # recommended: export SKYCLICK_API_KEY instead

[stt]
engine = "whisper"        # local, offline Whisper CLI (or "cmd" with cmd = "... {wav}")
model = "small"           # ~/.cache/whisper/small.pt
model_dir = "~/.cache/whisper"
language = "zh"           # "zh" | "en" | "auto"
# stt_cmd = "my-stt {wav}"

[brain]
host = "127.0.0.1"
port = 8785
max_turns = 10
max_seconds = 600

[planner]
translate_zh = true
default_app = "gnome-calculator"
seconds = 400
```

- **API key**: read from `SKYCLICK_API_KEY` / `OPENAI_COMPATIBLE_API_KEY` / `OPENAI_API_KEY`, or `[provider].api_key`. As a convenience, if `~/.pi/agent/models.json` has a provider with the same `base_url`, Skyclick reads that provider's key **at runtime** (never prints or writes it).
- **Environment overrides**: `SKYCLICK_CONFIG`, `SKYCLICK_BASE_URL`, `SKYCLICK_MODEL`, `SKYCLICK_API_KEY`, `SKYCLICK_PORT`, `SKYCLICK_BRAIN_PYTHON`, `SKYCLICK_FREEFALL_PATH`, `ORCA_CLI`. Overlay debug capture: `SKYCLICK_OVERLAY_CAPTURE`, `SKYCLICK_OVERLAY_CAPTURE_DIR`.
- **Freefall AppImage**: `install.sh` downloads `Freefall-linux-x86_64.AppImage` v0.2.0 to `~/.local/share/skyclick/` and verifies SHA-256 `30abdde7…22f0` (`proof/appimage-sha256.txt`). It is **not** committed to git; official download: <https://github.com/walidboulanouar/freefall/releases/download/v0.2.0/Freefall-linux-x86_64.AppImage>. Skip with `SKYCLICK_SKIP_APPIMAGE=1`. The source checkout is pinned to upstream commit `4ddb9ab` (v0.2.0 + post-release fixes; see below).

### CLI reference

| Command | What it does |
|---|---|
| `skyclick say "<text>"` | Translate (optional) → start/reuse brain → run one Freefall session on `--app` (inferred for calculator/file manager; override with `--app`). Overlay on by default. |
| `skyclick listen` | Push-to-talk (`SPACE`/`ENTER`) → local Whisper → same pipeline. `--wav file.wav` transcribes an existing file. `--stt-cmd '...'` uses a custom STT. |
| `skyclick listen --dry-run` | Plan commands without touching the screen (useful to check the planner / STT). |
| `skyclick demo` | Runs `用计算器算 12 乘 34` against `gnome-calculator`. |
| `skyclick mcp` | Runs the stdio MCP server (`skyclick_say`, `skyclick_observe`, `skyclick_status`, `skyclick_stop`). |
| `skyclick doctor` | Checks config, key presence, PyGObject/AT-SPI, websockets/Pillow, `orca`, `whisper`, model, `ffmpeg`, brain Python, port. |
| `skyclick stop` | Stops the Freefall brain started by Skyclick. |

Useful flags on `say` / `listen` / `demo`: `--app APP`, `--seconds N` (default 400), `--dry-run`, `--no-translate`, `--brain-url ws://…`, `--no-overlay`.

## How it compares

As of Skyclick v0.2.0 / Freefall v0.2.0 + post-release fixes (commit `4ddb9ab`); check upstream for changes.

| | **Skyclick** | **Freefall** | **Opensky** |
|---|---|---|---|
| License | MIT | MIT | MIT |
| Primary target | **Linux X11** | macOS / Windows (Python brain); Linux AppImage preview | macOS / Windows / Linux |
| Voice input | **Local Whisper CPU, offline; Chinese + English first-class** | On-device STT in the app (macOS/Windows); Linux AppImage preview | ChatGPT / Gemini Live (cloud) or offline Ollama + Whisper |
| Planner model | Any OpenAI-compatible endpoint via Freefall brain | Multiple providers, local models, MCP | ChatGPT / Gemini Live / Ollama |
| Linux desktop actions | **Orca accessibility tree: `orca computer click --element-index N`** | Linux AppImage client preview: dry-run / background; drive mode still refused without the app's consent/stop monitor | Built-in desktop driver |
| On-screen feedback | **Click-through X11 overlay: 64 px highlight ring + Chinese HUD capsule (fail-open)** | Mac/Windows companion overlay + PTT overlay | Not built in |
| Harness integration | **`skyclick mcp` stdio server (4 tools) with configs for Claude Code / Codex / pi / Cursor** | `freefall mcp` (9 brain-session tools) | Not built in |
| Chinese instruction handling | Local zh STT + tested zh → en prompt adapter (+ `--no-translate`) | Not a first-class tested path | Not a first-class tested path |
| Install | `install.sh`: no sudo, user-local, checksummed AppImage download, venv from pyproject | DMG / MSI / AppImage + installer | App installer |

Skyclick does not reimplement a planner or an input driver — it connects Freefall's working planner brain to Orca's Linux accessibility control, adds the local Chinese voice path, the visible click-through overlay, and a harness-agnostic MCP entry point.

## Upstream Freefall since v0.1.0

Upstream is still **v0.2.0** (no new release, same Linux AppImage SHA-256), but `origin/main` gained 3 commits after the release tag commit `2c67a77`: `4fbea32` (README sponsor, open-by-URL/full-stop handling, Windows PATH checks, clearer local-voice errors), `9f629e4` (safety: Return in chat/text asks first, confirmation pill cannot self-approve; Windows brain start; Windows/Linux client fixes), `4ddb9ab` (Mac mic/capture; Linux and Windows client fixes; planner stops on empty reply). What we checked for Linux/MCP:

- **Linux AppImage `--mode drive` — still not unlocked.** Drive still requires the app-granted consent + stop monitor; post-release Linux commits are fixes only: wait up to 5 s for a `--private` AT-SPI target to register, surface portal/stop-monitor errors instead of a bare refusal, AppRun signal cleanup/reaping, client name reports the package release, portal first-frame timeout/zero-size handling. No new drive path, no new release binary.
- **MCP protocol — unchanged.** `freefall mcp` keeps the same 9 tools; the v1 protocol schema only gained an optional `frontmost_bundle` field and clearer `computer.label.updated` wording. No breaking change for Skyclick's v1 client.
- **Merged in this release:** `install.sh` / local brain checkout now pin `4ddb9ab` (source-only; Linux AppImage remains the v0.2.0 release asset), and the longer v0.2.0 run exposed & fixed a Skyclick bug: the client kept only 8 element tables and evicted `t1` while the planner was still referencing it — now it keeps up to 256. Skyclick's own fix is in `src/skyclick/client.py`; see the successful 408 log above.

## Known limitations

Fair warning — this is a v0.2 Linux/X11 integration, not a polished consumer app:

- **Linux X11 only.** Wayland is not supported or tested. Screen capture for the planner uses X11 `PIL.ImageGrab` on the window rectangle reported by Orca; the window must stay visible and not be covered or moved during a run.
- **Overlay needs X11 + GTK3 RGBA compositing.** It is designed for Ubuntu/GNOME X11 (`Gdk` rgba visual + XShape). Without a compositor the alpha/ring may look opaque or be skipped; on Wayland it is untested. The overlay is fail-open: if it cannot start or crashes, the planner and actions still run (silently without visuals). Capture/debug hooks are opt-in via `SKYCLICK_OVERLAY_CAPTURE*`.
- **Requires Orca.** Actions go through the `orca computer` CLI and AT-SPI. Apps without an accessible AT-SPI tree (many Electron/games/custom-toolkit apps) will not work reliably. Coordinate commands are hit-tested against the element table and converted to element indexes; if nothing matches, Orca's background mode may reject them (`background_unavailable`).
- **Slow on messy AT-SPI desktops.** If an app on the AT-SPI bus hangs, every new `orca computer` CLI call can stall while Orca enumerates apps. On our test machine one unresponsive app made each action take ~15–17 s (a 7-click calculator run ≈ 2.5 minutes). The default `--seconds 400` accounts for that; on a clean desktop it is much faster.
- **Planner needs an LLM endpoint.** Planning is not offline — you need an OpenAI-compatible model (local endpoint is fine). Chinese adds one small translation request; if it fails Skyclick falls back to the raw Chinese prompt.
- **Local Whisper is CPU-bound.** Expect a few seconds for a short clip with `small.pt`; the model must already exist at `~/.cache/whisper/small.pt` (install.sh does not download models, per the no-heavy-downloads rule). Default STT language is `zh`; use `--language en` or `--language auto` for other speech.
- **MCP `skyclick_say` blocks by default** (`wait=true`) until the task finishes or `wait_seconds` elapses; use `wait=false` + `skyclick_status` for fire-and-forget. The stdio server is single-session per process and has no HTTP/OAuth transport.
- **Limited action surface.** Click/press/type/scroll/set-value/hotkeys are supported; drag, multi-touch gestures, app launching (`open` is reported off-target), and drawing are no-ops or rejected. `hold`/`release`/`move` are accepted as no-ops. Headless `confirm.request` prompts are denied by design.
- **No bring-your-own safety sandbox.** Test on harmless windows such as `gnome-calculator`. Password fields are skipped in the AT-SPI walk, and upstream's safety/confirmation checks apply, but review what you ask it to do on sensitive apps.
- **Push-to-talk only.** `listen` needs a terminal (no global hotkey/wake word). Microphone recording uses `arecord` (ALSA/PipeWire).
- **Narrow test matrix.** Developed and tested on Ubuntu 26.04 / GNOME / X11 (`DISPLAY=:1`) with `gnome-calculator`; other distros/desktops are untested. `install.sh` targets Ubuntu/Debian first.

## License and credits

MIT — see [LICENSE](LICENSE).

- [Freefall](https://github.com/walidboulanouar/freefall) (v0.2.0 + post-release commit `4ddb9ab`, MIT) — planner brain, v1 client/brain protocol, command parser, official Linux AppImage. Portions of the protocol client and Orca bridge in `src/skyclick/` are adapted from Freefall; its copyright notice is retained in `LICENSE`.
- Orca — Linux accessibility/computer-use CLI (`orca computer`) used as the action executor.
- OpenAI Skydive — inspiration only; this project is independent and not affiliated with or endorsed by OpenAI.

Repo layout: `skyclick` (launcher) · `src/skyclick/` (CLI, STT, zh→en adapter, brain manager, Freefall client, Orca bridge, `overlay.py`, `mcp_server.py`) · `install.sh` · `docs/` (screenshots, GIF, architecture, [MCP harness configs](docs/mcp-harnesses.md), [launch posts](docs/launch-post.md), release notes) · `proof/` (raw run logs, MCP transcript, mouse-untouched log, calculator tree, AppImage checksum evidence).

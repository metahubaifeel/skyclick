# Skyclick

**Open-source Skydive for Linux — speak (Chinese or English), it sees your screen, and it clicks through Orca's accessibility tree.**

[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Platform: Linux X11](https://img.shields.io/badge/platform-Linux%20X11-2ea44f?logo=linux&logoColor=white)](#known-limitations)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](pyproject.toml)
[![STT: local Whisper](https://img.shields.io/badge/STT-local%20Whisper%20(offline)-orange.svg)](#chinese-voice--local-whisper)
[![LLM: OpenAI-compatible](https://img.shields.io/badge/LLM-any%20OpenAI--compatible%20endpoint-6f42c1.svg)](#configuration)
[![GitHub stars](https://img.shields.io/github/stars/metahubaifeel/skyclick?style=social)](https://github.com/metahubaifeel/skyclick)

[中文说明](README.zh-CN.md)

![Skyclick demo: Chinese voice command drives the calculator to 12 × 34 = 408](docs/demo.gif)

> One Chinese sentence — `用计算器算 12 乘 34` — recorded locally, transcribed offline by Whisper, planned by a Freefall brain, and executed as `orca computer click --element-index N` accessibility actions. The calculator ends at **408**.

**Table of contents:** [Why Skyclick](#why-skyclick) · [30-second quick start](#30-second-quick-start) · [How it works](#how-it-works) · [Chinese voice](#chinese-voice--local-whisper) · [Configuration](#configuration) · [Comparison](#how-it-compares) · [Known limitations](#known-limitations) · [License](#license-and-credits)

---

## Why Skyclick?

OpenAI's Skydive showed how natural voice-driven computer use can feel. [Freefall](https://github.com/walidboulanouar/freefall) and [Opensky](https://github.com/saadkamal/opensky) opened up the idea, but Linux got the short end: Freefall's Python brain only ships capture/input backends for macOS and Windows, and its Linux AppImage client is a preview limited to dry-run/background.

Skyclick is a small, working, MIT-licensed bridge that makes the whole loop real on **Ubuntu/Debian X11** today:

- **Local voice, including Chinese** — push-to-talk in the terminal, transcribed offline by the existing local `whisper` CLI. No cloud STT.
- **Freefall plans, Orca clicks** — the upstream Freefall planner receives a screenshot + an accessibility element table (`#N` IDs) and emits `press #N` / `type #N "..."`. Every command is executed through Orca's accessibility control (`orca computer click --element-index N`), **not** raw XTest or blind coordinate clicks.
- **Any OpenAI-compatible model** — reuse the same Freefall brain with OpenAI, OpenRouter, a relay, or a local endpoint.
- **No sudo, no system modifications** — `./install.sh` installs into `~/.local/share/skyclick` and symlinks `~/.local/bin/skyclick`.

<p align="center">
  <img src="docs/screenshot-calculator-408.png" alt="gnome-calculator showing 12×34 = 408 after a Skyclick run" width="560">
</p>

## 30-second quick start

Requirements: Ubuntu/Debian with X11, Python 3.11+, `python3-gi` + AT-SPI (`gir1.2-atspi-2.0`), Orca desktop with the `orca` CLI on `PATH`, `git`, `curl`, and (for voice) the `whisper` CLI + a local model in `~/.cache/whisper/`.

```bash
git clone https://github.com/metahubaifeel/skyclick.git
cd skyclick
./install.sh                    # uv + venv + Freefall v0.2.0 + AppImage + config + symlink

# edit ~/.config/skyclick/config.toml -> [provider] base_url / model
export SKYCLICK_API_KEY="sk-..."   # never stored in the repo or config by install.sh
skyclick doctor
```

Then, with `gnome-calculator` open on screen:

```bash
skyclick say "用计算器算 12 乘 34"     # text entry (Chinese or English)
skyclick listen                         # push-to-talk: SPACE/ENTER start, SPACE/ENTER stop
```

No `install.sh`? For a manual dev install, use Python 3.12 with `python3-gi`, `websockets`, `Pillow` and a Freefall checkout (`freefall/`); `./skyclick` falls back to `python3` and detects `freefall/.venv` automatically.

### What a run looks like

```text
$ ./skyclick say "用计算器算 12 乘 34"
skyclick v0.1.0 — Open-source Skydive for Linux
[skyclick] instruction: 用计算器算 12 乘 34
[skyclick] target app: gnome-calculator
[translate] zh -> en: In Calculator, click C to clear, then click 1, 2, ×, 3, 4, and = in order, and finish once the result appears.
[  31.92] session s_54376a0a83fa4b22a2e18cdc5ea4c2a8 brain=freefall/0.2 provider=openai-compatible:gpt-6.2-sol decider=local
[  31.92] frame #1 336x491 elements=42 (table t1)
[  32.13] task 3 [active]: In Calculator, click C to clear, then click 1, 2, ×, 3, 4, and = in order, and finish once the result appears.
[  34.79] CMD c_000000000001 line='press #31' element={'table': 't1', 'n': 31}
[  51.81] OK  'press #31' -> orca computer {'verb': 'click', 'element_index': 31}
...
[ 161.15] OK  'press #35' -> orca computer {'verb': 'click', 'element_index': 35}
[ 165.38] CMD c_000000000008 line='done "12 × 34 = 408."' element=None
[ 166.89] task 3 [done]: ...
[skyclick] session finished (exit 0)
```

<details>
<summary><strong>Full verified run log (proof/skyclick-say-zh.log, 166.9 s, exit 0)</strong></summary>

```text
skyclick v0.1.0 — Open-source Skydive for Linux
[skyclick] instruction: 用计算器算 12 乘 34
[skyclick] target app: gnome-calculator
[translate] zh -> en: In Calculator, click C to clear, then click 1, 2, ×, 3, 4, and = in order, and finish once the result appears.
[skyclick] planner prompt: In Calculator, click C to clear, then click 1, 2, ×, 3, 4, and = in order, and finish once the result appears.
[skyclick] reusing brain on ws://127.0.0.1:8785/v1/session
[  31.92] session s_54376a0a83fa4b22a2e18cdc5ea4c2a8 brain=freefall/0.2 provider=openai-compatible:gpt-6.2-sol decider=local
[  31.92] frame #1 336x491 elements=42 (table t1)
[  32.12] task sent: 'In Calculator, click C to clear, then click 1, 2, ×, 3, 4, and = in order, and finish once the result appears.' (app=gnome-calculator, mode=background)
[  32.12] label: Listening
[  32.13] task 3 [active]: In Calculator, click C to clear, then click 1, 2, ×, 3, 4, and = in order, and finish once the result appears.
[  32.13] label: Thinking
[  34.79] label: Working
[  34.79] CMD c_000000000001 line='press #31' element={'table': 't1', 'n': 31}
[  51.81] OK  'press #31' -> orca computer {'verb': 'click', 'element_index': 31}
[  51.82] CMD c_000000000002 line='press #20' element={'table': 't1', 'n': 20}
[  67.92] frame #2 336x491 elements=42 (table t2)
[  69.50] OK  'press #20' -> orca computer {'verb': 'click', 'element_index': 20}
[  69.50] CMD c_000000000003 line='press #21' element={'table': 't1', 'n': 21}
[  69.80] frame #3 336x491 elements=42 (table t3)
[  86.52] frame #4 336x491 elements=42 (table t4)
[  87.35] OK  'press #21' -> orca computer {'verb': 'click', 'element_index': 21}
[  87.35] CMD c_000000000004 line='press #25' element={'table': 't1', 'n': 25}
[ 104.93] frame #5 336x491 elements=42 (table t5)
[ 105.09] OK  'press #25' -> orca computer {'verb': 'click', 'element_index': 25}
[ 105.09] CMD c_000000000005 line='press #24' element={'table': 't1', 'n': 24}
[ 122.06] frame #6 336x491 elements=42 (table t6)
[ 122.99] OK  'press #24' -> orca computer {'verb': 'click', 'element_index': 24}
[ 123.00] CMD c_000000000006 line='press #12' element={'table': 't1', 'n': 12}
[ 139.05] frame #7 336x491 elements=42 (table t7)
[ 140.23] OK  'press #12' -> orca computer {'verb': 'click', 'element_index': 12}
[ 140.53] frame #8 336x491 elements=42 (table t8)
[ 143.40] CMD c_000000000007 line='press #35' element={'table': 't8', 'n': 35}
[ 159.59] frame #9 336x491 elements=42 (table t9)
[ 161.15] OK  'press #35' -> orca computer {'verb': 'click', 'element_index': 35}
[ 165.38] CMD c_000000000008 line='done "12 × 34 = 408."' element=None
[ 166.89] task 3 [done]: In Calculator, click C to clear, then click 1, 2, ×, 3, 4, and = in order, and finish once the result appears.
[ 166.89] finished: done
[skyclick] session finished (exit 0)
```

</details>

*This log is the unedited output of the Chinese text command on Ubuntu 26.04 / GNOME X11 with `gnome-calculator`. The ~17 s per click is an environment quirk (one unresponsive app on the AT-SPI bus), explained under [Known limitations](#known-limitations).*

<p align="center">
  <img src="docs/screenshot-terminal-say.png" alt="Terminal running ./skyclick say in Chinese and showing the executor log" width="720">
</p>

## How it works

![Skyclick architecture diagram](docs/architecture.svg)

1. **Capture / voice** — `skyclick listen` records 16 kHz mono WAV with `arecord` while you hold push-to-talk; `skyclick say` takes text directly. Chinese is normalized to a concise English prompt by a one-shot call to the same OpenAI-compatible provider (fallback: raw Chinese).
2. **Local STT** — `whisper` transcribes with `~/.cache/whisper/small.pt` on CPU, offline. `--stt-cmd '... {wav}'` plugs in any other local STT.
3. **Freefall brain** — Skyclick starts `python -m freefall serve --decider local --provider openai-compatible:<model>` on demand, passing `FREEFALL_OPENAI_COMPATIBLE_BASE_URL` and `OPENAI_COMPATIBLE_API_KEY` via the environment only.
4. **Accessibility executor** — `src/skyclick/client.py` speaks Freefall's v1 WebSocket protocol, captures the target window via X11 (read-only) and aligns AT-SPI geometry to Orca's element indexes. Freefall's `press #N` / `type #N` commands become `orca computer click/type-text --app APP --element-index N`.
5. **Result** — Orca performs the accessibility action inside the app; the next frame shows the updated screen to the planner until `done` or the timeout.

## Chinese voice & local Whisper

Skyclick was built for Chinese speakers first:

- **STT is local and offline**: `whisper` CLI (CPU) + `~/.cache/whisper/small.pt`, language `zh` by default. No audio leaves the machine. English also works (`--language en`, or `--language auto`).
- **Tested transcription** of the fixture phrase `用计算器算 12 乘 34`:
  `[stt] heard: 用计算器算12x34。`
- **Planner prompt adapter**: Freefall's prompt is English. In our tests, sending a normalized English instruction through the configured LLM is the most reliable:

  ```text
  [translate] zh -> en: In Calculator, click C to clear, then click 1, 2, ×, 3, 4, and = in order, and finish once the result appears.
  ```

  The adapter is deliberately explicit for calculator tasks (clear → click each digit/operator → `=`), which matches the accessibility button sequence the planner executes reliably. If the translation call fails, Skyclick sends your original Chinese instruction to the planner instead. Pass `--no-translate` to always send the raw Chinese (it also worked in our early tests, but the translated path was more consistent).
- **Push-to-talk**: `skyclick listen` → `SPACE`/`ENTER` starts recording, `SPACE`/`ENTER` stops → Whisper → planner. For an existing audio file (tests, voice notes): `skyclick listen --wav test.wav`.
- **Bring your own STT**: `skyclick listen --stt-cmd 'my-stt {wav}'` (the command must print the transcript to stdout).

<p align="center">
  <img src="docs/screenshot-calculator-408.png" alt="Clean screenshot of gnome-calculator showing 408" width="520">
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
- **Environment overrides**: `SKYCLICK_CONFIG`, `SKYCLICK_BASE_URL`, `SKYCLICK_MODEL`, `SKYCLICK_API_KEY`, `SKYCLICK_PORT`, `SKYCLICK_BRAIN_PYTHON`, `SKYCLICK_FREEFALL_PATH`, `ORCA_CLI`.
- **Freefall AppImage**: `install.sh` downloads `Freefall-linux-x86_64.AppImage` v0.2.0 to `~/.local/share/skyclick/` and verifies SHA-256 `30abdde7…22f0` (`proof/appimage-sha256.txt`). It is **not** committed to git; official download: <https://github.com/walidboulanouar/freefall/releases/download/v0.2.0/Freefall-linux-x86_64.AppImage>. Skip with `SKYCLICK_SKIP_APPIMAGE=1`.

### CLI reference

| Command | What it does |
|---|---|
| `skyclick say "<text>"` | Translate (optional) → start/reuse brain → run one Freefall session on `--app` (inferred for calculator/file manager; override with `--app`). |
| `skyclick listen` | Push-to-talk (`SPACE`/`ENTER`) → local Whisper → same pipeline. `--wav file.wav` transcribes an existing file. `--stt-cmd '...'` uses a custom STT. |
| `skyclick listen --dry-run` | Plan commands without touching the screen (useful to check the planner / STT). |
| `skyclick demo` | Runs `用计算器算 12 乘 34` against `gnome-calculator`. |
| `skyclick doctor` | Checks config, key presence, PyGObject/AT-SPI, websockets/Pillow, `orca`, `whisper`, model, `ffmpeg`, brain Python, port. |
| `skyclick stop` | Stops the Freefall brain started by Skyclick. |

Useful flags on `say` / `listen` / `demo`: `--app APP`, `--seconds N` (default 400), `--dry-run`, `--no-translate`, `--brain-url ws://…`.

## How it compares

As of Freefall v0.2.0 / the state of these projects when Skyclick was published; check upstream for changes.

| | **Skyclick** | **Freefall** | **Opensky** |
|---|---|---|---|
| License | MIT | MIT | MIT |
| Primary target | **Linux X11** | macOS / Windows (Python brain); Linux AppImage preview | macOS / Windows / Linux |
| Voice input | **Local Whisper CPU, offline; Chinese + English first-class** | On-device STT in the app (macOS/Windows); Linux AppImage preview | ChatGPT / Gemini Live (cloud) or offline Ollama + Whisper |
| Planner model | Any OpenAI-compatible endpoint via Freefall brain | Multiple providers, local models, MCP | ChatGPT / Gemini Live / Ollama |
| Linux desktop actions | **Orca accessibility tree: `orca computer click --element-index N`** | Linux AppImage client preview: dry-run / background; `--mode drive` rejected (no drive consent flow) | Built-in desktop driver |
| Chinese instruction handling | Local zh STT + tested zh → en prompt adapter (+ `--no-translate`) | Not a first-class tested path | Not a first-class tested path |
| Install | `install.sh`: no sudo, user-local, checksummed AppImage download, venv from pyproject | DMG / MSI / AppImage + installer | App installer |

Skyclick does not reimplement a planner or an input driver — it connects Freefall's working planner brain to Orca's Linux accessibility control and adds the local Chinese voice path.

## Known limitations

Fair warning — this is a v0.1 Linux-focused integration, not a polished consumer app:

- **Linux X11 only.** Wayland is not supported or tested. Screen capture for the planner uses X11 `PIL.ImageGrab` on the window rectangle reported by Orca; the window must stay visible and not be covered or moved during a run.
- **Requires Orca.** Actions go through the `orca computer` CLI and AT-SPI. Apps without an accessible AT-SPI tree (many Electron/games/custom-toolkit apps) will not work reliably. Coordinate commands are hit-tested against the element table and converted to element indexes; if nothing matches, Orca's background mode may reject them (`background_unavailable`).
- **Slow on messy AT-SPI desktops.** If an app on the AT-SPI bus hangs, every new `orca computer` CLI call can stall while Orca enumerates apps. On our test machine one unresponsive app made each action take ~15–17 s (a 7-click calculator run ≈ 2–3 minutes). The default `--seconds 400` accounts for that; on a clean desktop it is much faster.
- **Planner needs an LLM endpoint.** Planning is not offline — you need an OpenAI-compatible model (local endpoint is fine). Chinese adds one small translation request; if it fails Skyclick falls back to the raw Chinese prompt.
- **Local Whisper is CPU-bound.** Expect a few seconds for a short clip with `small.pt`; the model must already exist at `~/.cache/whisper/small.pt` (install.sh does not download models, per the no-heavy-downloads rule). Default STT language is `zh`; use `--language en` or `--language auto` for other speech.
- **Limited action surface.** Click/press/type/scroll/set-value/hotkeys are supported; drag, multi-touch gestures, app launching (`open` is reported off-target), and drawing are no-ops or rejected. `hold`/`release`/`move` are accepted as no-ops. Headless `confirm.request` prompts are denied by design.
- **No bring-your-own safety sandbox.** Test on harmless windows such as `gnome-calculator`. Password fields are skipped in the AT-SPI walk, but review what you ask it to do on sensitive apps.
- **Push-to-talk only.** `listen` needs a terminal (no global hotkey/wake word). Microphone recording uses `arecord` (ALSA/PipeWire).
- **Narrow test matrix.** Developed and tested on Ubuntu 26.04 / GNOME / X11 (`DISPLAY=:1`) with `gnome-calculator`; other distros/desktops are untested. `install.sh` targets Ubuntu/Debian first.

## License and credits

MIT — see [LICENSE](LICENSE).

- [Freefall](https://github.com/walidboulanouar/freefall) (v0.2.0, MIT) — planner brain, v1 client/brain protocol, command parser, official Linux AppImage. Portions of the protocol client and Orca bridge in `src/skyclick/` are adapted from Freefall; its copyright notice is retained in `LICENSE`.
- Orca — Linux accessibility/computer-use CLI (`orca computer`) used as the action executor.
- OpenAI Skydive — inspiration only; this project is independent and not affiliated with or endorsed by OpenAI.

Repo layout: `skyclick` (launcher) · `src/skyclick/` (CLI, STT, zh→en adapter, brain manager, Freefall client, Orca bridge) · `install.sh` · `docs/` (screenshots, GIF, architecture, [launch posts](docs/launch-post.md)) · `proof/` (raw run logs and AppImage checksum evidence).

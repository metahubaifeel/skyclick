# Skyclick v0.1.0 — Open-source Skydive for Linux

First public release: a Linux/X11 voice-and-accessibility computer-use agent that pairs **local Chinese/English Whisper STT**, the **Freefall v0.2.0 planner**, and **Orca's accessibility executor**.

Repo: https://github.com/metahubaifeel/skyclick

## Highlights

- **Chinese voice, local and offline**: `skyclick listen` (push-to-talk: SPACE/ENTER) records with `arecord`, transcribes with the local `whisper` CLI + `~/.cache/whisper/small.pt`, then plans and acts. `skyclick say "用计算器算 12 乘 34"` provides a text entry point. `--stt-cmd` plugs in another local STT.
- **Tested Chinese → planner adapter**: Chinese instructions are normalized into a concise English prompt with the configured OpenAI-compatible model; if that call fails, the original Chinese is sent unchanged. `--no-translate` bypasses it.
- **Accessibility-first Linux actions**: every command from Freefall (`press #N`, `type #N "..."`, …) is executed as `orca computer click/type-text --app APP --element-index N` — no raw XTest, no blind coordinate clicks from Skyclick.
- **Verified demo**: `用计算器算 12 乘 34` → Freefall planner emits `press #31(C) #20(1) #21(2) #25(×) #24(3) #12(4) #35(=)` → `gnome-calculator` shows **408** (`proof/skyclick-say-zh.log`, exit 0). GIF: `docs/demo.gif`; screenshots: `docs/screenshot-calculator-408.png`, `docs/screenshot-terminal-say.png`; architecture: `docs/architecture.svg`.
- **One-command-ish, no-sudo installer**: `install.sh` detects Ubuntu/Debian, installs `uv` if needed, creates a venv (with system site-packages for PyGObject/AT-SPI), installs Freefall v0.2.0 from its pyproject, downloads and SHA-256-verifies the official Freefall Linux AppImage into `~/.local/share/skyclick/`, writes a placeholder-only `~/.config/skyclick/config.toml`, and links `~/.local/bin/skyclick`.
- **Any OpenAI-compatible model**: configure `[provider]` in `~/.config/skyclick/config.toml`; API key comes from `SKYCLICK_API_KEY` (or `OPENAI_COMPATIBLE_API_KEY`), never committed. If `~/.pi/agent/models.json` has a matching `base_url`, its key is read at runtime.
- **No AppImage in git**: the 74 MB upstream AppImage is downloaded by `install.sh`, or manually from Freefall's official release:
  <https://github.com/walidboulanouar/freefall/releases/download/v0.2.0/Freefall-linux-x86_64.AppImage> (SHA-256 `30abdde7684ad2dcf37246ee19b5af6e9bb0eaac45c811659ca765f7b67322f0`).

## Install & run

```bash
git clone https://github.com/metahubaifeel/skyclick.git
cd skyclick
./install.sh
export SKYCLICK_API_KEY="your-api-key-here"
# edit ~/.config/skyclick/config.toml [provider] base_url / model
skyclick doctor
skyclick say "用计算器算 12 乘 34"
skyclick listen
```

## Known limitations in v0.1.0

- Linux X11 only (Wayland untested); requires Orca and `orca computer` on PATH plus AT-SPI (`python3-gi`).
- Planner requires an OpenAI-compatible LLM endpoint (network unless you run a local endpoint). Local Whisper STT itself is offline.
- On AT-SPI buses with an unresponsive app, each `orca computer` call can take ~15–17 s (the demo's 7 clicks took ~167 s including startup). Use `--seconds` to raise the timeout.
- `listen` is terminal push-to-talk only; no global hotkey/wake word. No drag/gesture/app-launch support; coordinate actions fall back to element hit-testing and may be rejected in background mode.
- Tested on Ubuntu 26.04 / GNOME / X11 with `gnome-calculator`; a narrow matrix.

## Credits & license

MIT. Freefall (https://github.com/walidboulanouar/freefall) v0.2.0 provides the planner brain, protocol and AppImage; Orca provides the Linux accessibility/computer-use CLI. Independent project, not affiliated with OpenAI. See `LICENSE`.

#!/usr/bin/env bash
# Skyclick installer — no sudo, nothing outside the user's home directory.
#
# What it does:
#   1. Detects the Linux distribution (Ubuntu/Debian supported first-class).
#   2. Installs `uv` into ~/.local/bin if it is missing.
#   3. Clones upstream Freefall v0.2.0 into ~/.local/share/skyclick/freefall.
#   4. Creates a venv (with system site packages for PyGObject/AT-SPI) and
#      installs Freefall + Skyclick from their pyproject files.
#   5. Downloads the official Freefall Linux AppImage and verifies SHA-256.
#   6. Writes a default config (placeholders only, no API key).
#   7. Symlinks ~/.local/bin/skyclick -> this checkout's ./skyclick.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${SKYCLICK_INSTALL_DIR:-$HOME/.local/share/skyclick}"
CONFIG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/skyclick"
CONFIG="$CONFIG_DIR/config.toml"
BIN_DIR="${SKYCLICK_BIN_DIR:-$HOME/.local/bin}"
FREEFALL_DIR="$PREFIX/freefall"
VENV="$PREFIX/venv"
FREEFALL_COMMIT="4ddb9ab5ba59b7576f63ae4d8a7423344bd25bee"
FREEFALL_REPO="https://github.com/walidboulanouar/freefall.git"
APPIMAGE="$PREFIX/Freefall-linux-x86_64.AppImage"
APPIMAGE_URL="https://github.com/walidboulanouar/freefall/releases/download/v0.2.0/Freefall-linux-x86_64.AppImage"
APPIMAGE_SHA256="30abdde7684ad2dcf37246ee19b5af6e9bb0eaac45c811659ca765f7b67322f0"

say() { printf '\033[1;36m[skyclick]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[skyclick] warning:\033[0m %s\n' "$*"; }
die() { printf '\033[1;31m[skyclick] error:\033[0m %s\n' "$*" >&2; exit 1; }

say "installing Skyclick into $PREFIX (no sudo, user-local only)"

# 1. OS detection ------------------------------------------------------------
if [ -r /etc/os-release ]; then
  # shellcheck disable=SC1091
  . /etc/os-release
  OS_ID="${ID:-unknown}"
  OS_LIKE="${ID_LIKE:-}"
  OS_NAME="${PRETTY_NAME:-$OS_ID}"
  say "detected: $OS_NAME"
  case " $OS_ID $OS_LIKE " in
    *" ubuntu "*|*" debian "*) : ;;
    *) warn "Ubuntu/Debian is the tested target (X11 + AT-SPI). Other distros may work but are untested." ;;
  esac
else
  OS_NAME="unknown Linux"
  warn "cannot read /etc/os-release; continuing anyway"
fi

# 2. Basic dependency checks (never installs system packages) ----------------
command -v python3 >/dev/null 2>&1 || die "python3 is required (apt install python3)."
# Prefer the distro interpreter: its system site-packages has PyGObject/AT-SPI.
SYSTEM_PYTHON="${SKYCLICK_PYTHON:-}"
if [ -z "$SYSTEM_PYTHON" ]; then
  if [ -x /usr/bin/python3 ]; then SYSTEM_PYTHON=/usr/bin/python3; else SYSTEM_PYTHON="$(command -v python3)"; fi
fi
PYVER="$("$SYSTEM_PYTHON" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
"$SYSTEM_PYTHON" - <<'PY' || die "Python 3.11+ is required (found $PYVER)."
import sys
raise SystemExit(0 if sys.version_info >= (3, 11) else 1)
PY
say "python: $SYSTEM_PYTHON ($("$SYSTEM_PYTHON" --version 2>&1))"

missing_apt=()
command -v git >/dev/null 2>&1 || missing_apt+=(git)
command -v curl >/dev/null 2>&1 || missing_apt+=(curl)
command -v ffmpeg >/dev/null 2>&1 || warn "ffmpeg not found (optional: only needed to convert audio / record GIFs)."
command -v arecord >/dev/null 2>&1 || warn "arecord not found (install alsa-utils for microphone recording)."
if ! "$SYSTEM_PYTHON" -c 'import gi; gi.require_version("Atspi", "2.0"); from gi.repository import Atspi' >/dev/null 2>&1; then
  warn "PyGObject AT-SPI bindings are missing. On Ubuntu/Debian run: sudo apt install python3-gi gir1.2-atspi-2.0"
fi
if [ "${#missing_apt[@]}" -gt 0 ]; then
  die "missing required tools: ${missing_apt[*]} (install them with your package manager first)."
fi

if ! command -v whisper >/dev/null 2>&1; then
  warn "whisper CLI not found. Local voice STT needs it: pip install -U openai-whisper"
  warn "(Skyclick will still work for text: ./skyclick say \"...\")."
fi
if [ ! -f "$HOME/.cache/whisper/small.pt" ] && [ ! -f "$HOME/.cache/whisper/tiny.pt" ]; then
  warn "no Whisper model in ~/.cache/whisper (small.pt expected). Download once with: whisper --model small --model_dir ~/.cache/whisper --help >/dev/null"
fi
if ! command -v orca >/dev/null 2>&1 && [ -z "${ORCA_CLI:-}" ]; then
  warn "orca CLI not found on PATH. Skyclick executes actions through Orca's accessibility control; install Orca first."
fi

# 3. uv ----------------------------------------------------------------------
if ! command -v uv >/dev/null 2>&1; then
  say "installing uv to ~/.local/bin (without modifying shell rc files)"
  curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR="$HOME/.local/bin" UV_NO_MODIFY_PATH=1 sh
  export PATH="$HOME/.local/bin:$PATH"
fi
command -v uv >/dev/null 2>&1 || die "uv installation failed; see https://docs.astral.sh/uv/"
say "uv: $(uv --version)"

# 4. Freefall source + venv --------------------------------------------------
mkdir -p "$PREFIX"
if [ ! -d "$FREEFALL_DIR/.git" ]; then
  say "fetching upstream Freefall v0.2.0 + post-release Linux fixes (commit ${FREEFALL_COMMIT:0:8})"
  mkdir -p "$FREEFALL_DIR"
  git -C "$FREEFALL_DIR" init -q
  git -C "$FREEFALL_DIR" remote add origin "$FREEFALL_REPO" 2>/dev/null || true
  git -C "$FREEFALL_DIR" fetch --depth 1 origin "$FREEFALL_COMMIT"
  git -C "$FREEFALL_DIR" checkout -q FETCH_HEAD
else
  say "reusing Freefall checkout at $FREEFALL_DIR"
fi

if [ ! -x "$VENV/bin/python" ]; then
  say "creating virtual environment (system site packages for PyGObject/AT-SPI)"
  # --system-site-packages lets the venv see Ubuntu's python3-gi/AT-SPI bindings.
  uv venv --python "$SYSTEM_PYTHON" --system-site-packages "$VENV"
fi
say "installing Freefall + Skyclick dependencies from pyproject files"
uv pip install --python "$VENV/bin/python" -e "$FREEFALL_DIR" -e "$REPO"

# 5. Official Freefall Linux AppImage ----------------------------------------
if [ "${SKYCLICK_SKIP_APPIMAGE:-0}" = "1" ]; then
  warn "Skipping Freefall AppImage download (SKYCLICK_SKIP_APPIMAGE=1)."
elif [ -f "$APPIMAGE" ] && [ "$(sha256sum "$APPIMAGE" | awk '{print $1}')" = "$APPIMAGE_SHA256" ]; then
  say "Freefall AppImage already present and verified: $APPIMAGE"
else
  say "downloading Freefall v0.2.0 Linux AppImage (~74 MB) and verifying SHA-256"
  tmp_app="$APPIMAGE.part"
  if [ -n "${SKYCLICK_APPIMAGE_SOURCE:-}" ] && [ -f "${SKYCLICK_APPIMAGE_SOURCE}" ]; then
    cp "${SKYCLICK_APPIMAGE_SOURCE}" "$tmp_app"
  else
    curl -fL --retry 3 -o "$tmp_app" "$APPIMAGE_URL"
  fi
  got="$(sha256sum "$tmp_app" | awk '{print $1}')"
  if [ "$got" != "$APPIMAGE_SHA256" ]; then
    rm -f "$tmp_app"
    die "AppImage SHA-256 mismatch (got $got, expected $APPIMAGE_SHA256)"
  fi
  mv -f "$tmp_app" "$APPIMAGE"
  chmod +x "$APPIMAGE"
  say "AppImage verified: $APPIMAGE"
fi

# 6. Default config (placeholders only — never writes a key) -----------------
if [ -f "$CONFIG" ]; then
  say "keeping existing config: $CONFIG"
else
  mkdir -p "$CONFIG_DIR"
  cat > "$CONFIG" <<'TOML'
# Skyclick configuration. Do NOT put API keys in git or in this file if you
# share it — export SKYCLICK_API_KEY in your shell instead.
#
# If a provider entry in ~/.pi/agent/models.json has the same base_url,
# Skyclick can also read that key at runtime from there.

[provider]
# Any OpenAI-compatible endpoint works (OpenAI, OpenRouter, local vLLM/Ollama, ...)
base_url = "https://api.openai.com/v1"
model = "gpt-4o-mini"
# api_key = ""  # preferred: export SKYCLICK_API_KEY="..."

[stt]
engine = "whisper"          # local, offline Whisper CLI
model = "small"             # ~/.cache/whisper/small.pt
model_dir = "~/.cache/whisper"
language = "zh"             # "zh", "en", or "auto"
# cmd = "my-stt {wav}"      # optional: custom STT command, prints transcript to stdout
# whisper_bin = "whisper"
# audio_device = ""         # optional arecord -D device (e.g. "default")

[brain]
host = "127.0.0.1"
port = 8785
max_turns = 10
max_seconds = 600
# python = ""               # optional override for the interpreter running Freefall

[planner]
translate_zh = true         # normalize Chinese instructions to English before planning
default_app = "gnome-calculator"
seconds = 400

[paths]
state_dir = "~/.local/state/skyclick"
install_dir = "~/.local/share/skyclick"
TOML
  say "wrote default config: $CONFIG (placeholders only, no API key)"
fi

# 7. skyclick command symlink ------------------------------------------------
mkdir -p "$BIN_DIR"
chmod +x "$REPO/skyclick"
ln -sfn "$REPO/skyclick" "$BIN_DIR/skyclick"
say "linked $BIN_DIR/skyclick -> $REPO/skyclick"

cat <<EOF

Skyclick is installed.

Next steps:
  1. Edit $CONFIG and set [provider].base_url / model.
  2. export SKYCLICK_API_KEY="your-key"   (or reuse ~/.pi/agent/models.json)
  3. Make sure \`orca\` and \`whisper\` are on PATH, then check:
       skyclick doctor
  4. Try it:
       skyclick say "用计算器算 12 乘 34"
       skyclick listen

If ~/.local/bin is not on PATH:
  export PATH="\$HOME/.local/bin:\$PATH"
EOF

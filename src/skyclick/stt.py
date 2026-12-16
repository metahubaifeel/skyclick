"""Local speech-to-text for Skyclick.

Default engine: the `whisper` CLI (OpenAI Whisper, local CPU, offline). It uses
the local model cache (~/.cache/whisper/small.pt by default) and never calls a
remote STT API. A custom command can be plugged in with `--stt-cmd '... {wav}'`.
"""

from __future__ import annotations

import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from .config import Config, _expand


class SttError(RuntimeError):
    pass


def _find_whisper(cfg: Config) -> list[str]:
    override = cfg.stt.whisper_bin
    if os.path.sep in override or override.startswith("~"):
        path = _expand(override)
        if os.path.exists(path):
            return [path]
    found = shutil.which(override)
    if found:
        return [found]
    # Also allow `python -m whisper` in the active interpreter.
    return [sys.executable, "-m", "whisper"]


def model_spec(cfg: Config) -> tuple[list[str], str]:
    """Return extra CLI args and a human-readable model label."""
    model = cfg.stt.model
    candidate = Path(_expand(model))
    if candidate.exists():
        return ["--model", str(candidate)], str(candidate)
    joined = Path(cfg.stt.model_dir) / (model if model.endswith(".pt") else model + ".pt")
    if joined.exists():
        return ["--model", str(joined)], str(joined)
    return ["--model", model, "--model_dir", cfg.stt.model_dir], str(joined)


def transcribe(wav_path: str, cfg: Config) -> str:
    """Transcribe a WAV file to text using local Whisper or a custom command."""
    if not os.path.exists(wav_path):
        raise SttError(f"audio file not found: {wav_path}")
    if (cfg.stt.engine == "cmd" or cfg.stt.cmd) and cfg.stt.cmd:
        return _transcribe_cmd(wav_path, cfg)
    return _transcribe_whisper(wav_path, cfg)


def _transcribe_cmd(wav_path: str, cfg: Config) -> str:
    if "{wav}" in cfg.stt.cmd:
        argv = shlex.split(cfg.stt.cmd.replace("{wav}", shlex.quote(wav_path)))
    else:
        argv = shlex.split(cfg.stt.cmd) + [wav_path]
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=cfg.stt.timeout)
    except Exception as exc:
        raise SttError(f"custom STT command failed: {exc}") from exc
    if proc.returncode != 0:
        raise SttError(f"custom STT command exited {proc.returncode}: {proc.stderr.strip()[:300]}")
    text = proc.stdout.strip()
    if not text:
        raise SttError("custom STT command produced no text")
    return " ".join(text.split())


def _transcribe_whisper(wav_path: str, cfg: Config) -> str:
    model_args, label = model_spec(cfg)
    argv = _find_whisper(cfg) + [
        wav_path,
        *model_args,
        "--language", cfg.stt.language,
        "--task", "transcribe",
        "--output_format", "txt",
        "--output_dir", "<tmp>",
        "--fp16", "False",
        "--verbose", "False",
    ]
    with tempfile.TemporaryDirectory(prefix="skyclick-stt-") as tmp:
        argv[argv.index("<tmp>")] = tmp
        try:
            proc = subprocess.run(argv, capture_output=True, text=True, timeout=cfg.stt.timeout)
        except FileNotFoundError as exc:
            raise SttError(
                "whisper CLI not found. Install with `pip install -U openai-whisper`, "
                "or pass --stt-cmd to use another local STT."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise SttError(f"whisper timed out after {cfg.stt.timeout}s") from exc
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            if "No such file" in err and "model" in err.lower():
                raise SttError(
                    f"whisper model not found ({label}). Download it once with "
                    f"`whisper --model {cfg.stt.model} --model_dir {cfg.stt.model_dir}` or set [stt].model."
                )
            raise SttError(f"whisper failed ({proc.returncode}): {err[-400:]}")
        txt = Path(tmp) / (Path(wav_path).stem + ".txt")
        if not txt.exists():
            raise SttError("whisper produced no transcript file")
        text = " ".join(txt.read_text(encoding="utf-8", errors="replace").split())
    if not text:
        raise SttError("whisper returned an empty transcript (no speech detected)")
    return text


def _wait_key(prompt: str) -> None:
    print(prompt, end="", flush=True)
    if sys.stdin.isatty():
        import termios
        import tty

        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setcbreak(fd)
            while True:
                ch = os.read(fd, 1)
                if ch in (b" ", b"\r", b"\n", b"q", b"\x1b"):
                    break
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)
    else:
        sys.stdin.readline()
    print()


def record_push_to_talk(cfg: Config, out_wav: str) -> str:
    """Record from the default mic until the user presses space/enter again."""
    arecord = shutil.which("arecord")
    if not arecord:
        raise SttError(
            "`arecord` not found (install alsa-utils). Use `skyclick listen --wav file.wav` "
            "to transcribe an existing audio file instead."
        )
    _wait_key("[skyclick] Press SPACE or ENTER to start recording (Ctrl+C to cancel)... ")
    cmd = [arecord, "-f", "S16_LE", "-r", "16000", "-c", "1", "-q"]
    if cfg.stt.audio_device:
        cmd += ["-D", cfg.stt.audio_device]
    cmd += ["-t", "wav", "-d", "120", out_wav]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    # Give arecord a moment to open the device; fail loudly if it exited.
    time.sleep(0.25)
    if proc.poll() is not None:
        err = proc.stderr.read().decode("utf-8", "replace").strip() if proc.stderr else ""
        raise SttError(f"arecord failed to start: {err[-300:]}")
    try:
        _wait_key(f"[skyclick] Recording... press SPACE or ENTER to stop: ")
    finally:
        proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.terminate()
    if not os.path.exists(out_wav) or os.path.getsize(out_wav) < 1000:
        raise SttError("recording produced no audio (check microphone / PipeWire input)")
    return out_wav


def transcribe_file(wav_path: str, cfg: Config) -> str:
    return transcribe(wav_path, cfg)

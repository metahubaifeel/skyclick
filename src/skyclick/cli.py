"""Skyclick command line interface.

Commands:
  say <instruction>   text instruction -> Freefall planner -> Orca actions
  listen              push-to-talk (SPACE/ENTER) -> local Whisper -> planner
  demo                run the 12 × 34 calculator demo in Chinese
  doctor              check the local environment
  stop                stop the Freefall brain started by skyclick
  mcp                 stdio MCP server (skyclick_say / observe / status / stop)
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

from . import __version__
from .brain import ensure_brain, find_brain_python, is_port_open, stop_brain
from .config import Config, load_config
from .stt import record_push_to_talk, transcribe
from .translate import prepare_instruction


def infer_app(text: str, cfg: Config) -> str:
    lowered = text.lower()
    if any(k in text for k in ("计算器",)) or "calculator" in lowered:
        return "gnome-calculator"
    if any(k in text for k in ("文件管理", "文件管理器")) or "file manager" in lowered or "nautilus" in lowered:
        return "org.gnome.Nautilus"
    return cfg.planner.default_app


def _banner() -> None:
    print(f"skyclick v{__version__} — Open-source Skydive for Linux", flush=True)


def _run_instruction(cfg: Config, text: str, app: str | None, seconds: float | None,
                     dry_run: bool, translate: bool | None, brain_url: str | None = None,
                     overlay: bool = True) -> int:
    from .client import run_client

    target_app = app or infer_app(text, cfg)
    print(f"[skyclick] instruction: {text}", flush=True)
    print(f"[skyclick] target app: {target_app}", flush=True)
    print(f"[skyclick] overlay: {'on' if overlay else 'off'}", flush=True)
    prepared = prepare_instruction(text, cfg, translate=translate)
    if prepared != text:
        print(f"[skyclick] planner prompt: {prepared}", flush=True)
    try:
        started, msg = ensure_brain(cfg)
    except Exception as exc:
        print(f"[skyclick] error: {exc}", file=sys.stderr, flush=True)
        return 2
    print(f"[skyclick] {msg}", flush=True)
    code = run_client(cfg, target_app, prepared, brain_url=brain_url,
                      seconds=seconds, dry_run=dry_run, overlay=overlay,
                      display_text=text)
    print(f"[skyclick] session finished (exit {code})", flush=True)
    return code


def cmd_say(args, cfg: Config) -> int:
    _banner()
    return _run_instruction(cfg, args.text, args.app, args.seconds, args.dry_run,
                            False if args.no_translate else None, args.brain_url,
                            overlay=not getattr(args, "no_overlay", False))


def cmd_listen(args, cfg: Config) -> int:
    _banner()
    if args.stt_cmd:
        cfg.stt.engine = "cmd"
        cfg.stt.cmd = args.stt_cmd
    if args.model:
        cfg.stt.model = args.model
    if args.language:
        cfg.stt.language = args.language

    cleanup = None
    try:
        if args.wav:
            wav_path = args.wav
            print(f"[stt] using audio file: {wav_path}", flush=True)
        else:
            cfg.ensure_runtime_dirs()
            cleanup = tempfile.NamedTemporaryFile(prefix="skyclick-rec-", suffix=".wav", delete=False)
            cleanup.close()
            wav_path = cleanup.name
            record_push_to_talk(cfg, wav_path)
        engine = cfg.stt.cmd or "local whisper"
        print(f"[stt] transcribing with {engine} (language={cfg.stt.language})...", flush=True)
        text = transcribe(wav_path, cfg)
        print(f"[stt] heard: {text}", flush=True)
    except Exception as exc:
        print(f"[skyclick] STT error: {exc}", file=sys.stderr, flush=True)
        return 2
    finally:
        if cleanup is not None and not args.keep_audio:
            try:
                os.unlink(cleanup.name)
            except OSError:
                pass
    if not text.strip():
        print("[skyclick] empty transcript; nothing to do", file=sys.stderr)
        return 2
    return _run_instruction(cfg, text, args.app, args.seconds, args.dry_run,
                            False if args.no_translate else None, args.brain_url,
                            overlay=not getattr(args, "no_overlay", False))


def cmd_demo(args, cfg: Config) -> int:
    _banner()
    text = args.text or "用计算器算 12 乘 34"
    return _run_instruction(cfg, text, args.app or "gnome-calculator", args.seconds,
                            args.dry_run, False if args.no_translate else None, None,
                            overlay=not getattr(args, "no_overlay", False))


def cmd_doctor(args, cfg: Config) -> int:
    _banner()
    ok_all = True

    def check(name: str, ok: bool, detail: str) -> None:
        nonlocal ok_all
        ok_all = ok_all and ok
        print(f"  [{'ok' if ok else '!!'}] {name}: {detail}")

    print(f"config: {cfg.config_path} ({'found' if cfg.config_path.exists() else 'missing, using defaults'})")
    check("provider", bool(cfg.provider.base_url and cfg.provider.model),
          f"base_url={cfg.provider.base_url} model={cfg.provider.model}")
    check("api key", bool(cfg.provider.api_key),
          "present (runtime)" if cfg.provider.api_key else "missing — export SKYCLICK_API_KEY")
    try:
        import gi  # noqa: F401
        import websockets  # noqa: F401
        from PIL import Image  # noqa: F401
        check("python deps", True, "PyGObject (AT-SPI), websockets, Pillow")
    except Exception as exc:
        check("python deps", False, f"missing: {exc} (install python3-gi / run ./install.sh)")
    orca = os.environ.get("ORCA_CLI") or shutil.which("orca")
    check("orca CLI", bool(orca), orca or "not found on PATH")
    whisper_bin = shutil.which(cfg.stt.whisper_bin)
    check("whisper CLI", bool(whisper_bin or cfg.stt.cmd or cfg.stt.engine == "cmd"),
          cfg.stt.cmd or whisper_bin or "not found")
    model_path = Path(cfg.stt.model_dir) / (cfg.stt.model if cfg.stt.model.endswith(".pt") else cfg.stt.model + ".pt")
    if cfg.stt.model and Path(cfg.stt.model).exists():
        model_path = Path(cfg.stt.model)
    check("whisper model", model_path.exists(),
          str(model_path) if model_path.exists() else f"missing {model_path}")
    check("ffmpeg", bool(shutil.which("ffmpeg")), shutil.which("ffmpeg") or "not found (optional)")
    brain_py = find_brain_python(cfg)
    check("freefall brain python", bool(brain_py), brain_py or "not found — run ./install.sh")
    running = is_port_open(cfg.brain.host, cfg.brain.port)
    check("brain port", True, f"{cfg.brain.host}:{cfg.brain.port} " + ("listening" if running else "not running (will start on demand)"))
    print("result:", "ready" if ok_all else "some checks need attention")
    return 0 if ok_all else 1


def cmd_stop(args, cfg: Config) -> int:
    print("[skyclick]", stop_brain(cfg))
    return 0


def cmd_mcp(args, cfg: Config) -> int:
    from .mcp_server import serve

    return serve()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="skyclick",
        description="Open-source Skydive for Linux — speak (Chinese/English), it sees your screen, "
                    "and clicks through Orca's accessibility tree.",
    )
    p.add_argument("--version", action="version", version=f"skyclick {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    say = sub.add_parser("say", help="run a text instruction")
    say.add_argument("text", help="instruction, e.g. '用计算器算 12 乘 34'")
    say.add_argument("--app", help="target app name for Orca / AT-SPI (default: inferred, e.g. gnome-calculator)")
    say.add_argument("--seconds", type=float, default=None, help="session timeout (default 400)")
    say.add_argument("--dry-run", action="store_true", help="plan only; do not execute Orca actions")
    say.add_argument("--no-translate", action="store_true", help="send Chinese directly to the Freefall planner")
    say.add_argument("--brain-url", help="existing Freefall brain WebSocket URL")
    say.add_argument("--no-overlay", action="store_true", help="disable the screen HUD / cursor companion")
    say.set_defaults(func=cmd_say)

    listen = sub.add_parser("listen", help="push-to-talk voice instruction (local Whisper STT)")
    listen.add_argument("--wav", help="transcribe this WAV file instead of recording (for testing)")
    listen.add_argument("--stt-cmd", help="custom STT command; {wav} is replaced with the audio path")
    listen.add_argument("--model", help="Whisper model name or path (default: small)")
    listen.add_argument("--language", help="STT language code (default: zh; use auto for mixed speech)")
    listen.add_argument("--app", help="target app name")
    listen.add_argument("--seconds", type=float, default=None, help="session timeout (default 400)")
    listen.add_argument("--dry-run", action="store_true", help="plan only; do not execute Orca actions")
    listen.add_argument("--no-translate", action="store_true", help="send Chinese directly to the planner")
    listen.add_argument("--brain-url", help="existing Freefall brain WebSocket URL")
    listen.add_argument("--keep-audio", action="store_true", help="keep the recorded WAV in /tmp")
    listen.add_argument("--no-overlay", action="store_true", help="disable the screen HUD / cursor companion")
    listen.set_defaults(func=cmd_listen)

    demo = sub.add_parser("demo", help="run the Chinese calculator demo (12 × 34 = 408)")
    demo.add_argument("--text", help="override demo instruction")
    demo.add_argument("--app", default=None, help="target app (default gnome-calculator)")
    demo.add_argument("--seconds", type=float, default=None)
    demo.add_argument("--dry-run", action="store_true")
    demo.add_argument("--no-translate", action="store_true")
    demo.add_argument("--no-overlay", action="store_true", help="disable the screen HUD / cursor companion")
    demo.set_defaults(func=cmd_demo)

    doctor = sub.add_parser("doctor", help="check environment and configuration")
    doctor.set_defaults(func=cmd_doctor)

    stop = sub.add_parser("stop", help="stop the Freefall brain started by skyclick")
    stop.set_defaults(func=cmd_stop)

    mcp = sub.add_parser("mcp", help="run the Skyclick stdio MCP server for Claude Code / Codex / pi / Cursor")
    mcp.set_defaults(func=cmd_mcp)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = load_config()
    return int(args.func(args, cfg) or 0)


if __name__ == "__main__":
    raise SystemExit(main())

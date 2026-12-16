"""Manage the Freefall brain process and locate a Python that can run it."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

from .config import Config, _expand

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def is_port_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, int(port)), timeout=0.5):
            return True
    except OSError:
        return False


def _probe_python(python: str) -> bool:
    if not python or not os.path.exists(python):
        return False
    try:
        proc = subprocess.run(
            [
                python,
                "-c",
                "import importlib.util as u, sys;"
                "sys.exit(0 if all(u.find_spec(m) for m in ('freefall','uvicorn','starlette','mcp')) else 1)",
            ],
            capture_output=True,
            timeout=15,
        )
        return proc.returncode == 0
    except Exception:
        return False


def find_brain_python(cfg: Config) -> str | None:
    """Find an interpreter that can run `python -m freefall serve`."""
    candidates: list[str] = []
    if cfg.brain.python:
        candidates.append(_expand(cfg.brain.python))
    install_dir = Path(_expand(cfg.paths.install_dir))
    env_venv = os.environ.get("SKYCLICK_VENV")
    if env_venv:
        candidates.append(str(Path(env_venv) / "bin" / "python"))
    candidates += [
        str(Path.home() / ".local" / "share" / "skyclick" / "venv" / "bin" / "python"),
        str(install_dir / "venv" / "bin" / "python"),
        str(REPO_ROOT / "freefall" / ".venv" / "bin" / "python"),
    ]
    if cfg.brain.freefall_path:
        candidates.append(str(Path(cfg.brain.freefall_path) / ".venv" / "bin" / "python"))
    candidates.append(sys.executable)
    for cand in candidates:
        if _probe_python(cand):
            return cand
    return None


def _freefall_src_dirs(cfg: Config) -> list[str]:
    dirs: list[str] = []
    if cfg.brain.freefall_path:
        dirs.append(str(Path(cfg.brain.freefall_path) / "src"))
    dirs += [
        str(Path(_expand(cfg.paths.install_dir)) / "freefall" / "src"),
        str(REPO_ROOT / "freefall" / "src"),
    ]
    env_path = os.environ.get("SKYCLICK_FREEFALL_SRC")
    if env_path:
        dirs.insert(0, env_path)
    return [d for d in dirs if os.path.isdir(d)]


def ensure_freefall_importable(cfg: Config) -> None:
    for d in _freefall_src_dirs(cfg):
        if d not in sys.path:
            sys.path.append(d)


def pid_file(cfg: Config) -> Path:
    return Path(_expand(cfg.paths.state_dir)) / "brain.pid"


def log_file(cfg: Config) -> Path:
    return Path(_expand(cfg.paths.state_dir)) / "brain.log"


def ensure_brain(cfg: Config) -> tuple[bool, str]:
    """Start the Freefall brain if needed. Returns (started, message)."""
    host, port = cfg.brain.host, int(cfg.brain.port)
    if is_port_open(host, port):
        return False, f"reusing brain on ws://{host}:{port}/v1/session"
    python = find_brain_python(cfg)
    if not python:
        raise RuntimeError(
            "Cannot find a Python environment with Freefall installed. Run `./install.sh` "
            "or set [brain].python / SKYCLICK_BRAIN_PYTHON."
        )
    if not cfg.provider.api_key:
        raise RuntimeError(
            "No API key found. Export SKYCLICK_API_KEY (or OPENAI_COMPATIBLE_API_KEY), "
            "or set [provider].api_key in ~/.config/skyclick/config.toml."
        )
    cfg.ensure_runtime_dirs()
    log_path = log_file(cfg)
    env = os.environ.copy()
    env["OPENAI_COMPATIBLE_API_KEY"] = cfg.provider.api_key
    env["FREEFALL_OPENAI_COMPATIBLE_BASE_URL"] = cfg.provider.base_url.rstrip("/")
    env.setdefault("FREEFALL_MAX_TURNS", str(cfg.brain.max_turns))
    env.setdefault("FREEFALL_MAX_SECONDS", str(cfg.brain.max_seconds))
    argv = [
        python,
        "-m",
        "freefall",
        "serve",
        "--host",
        host,
        "--port",
        str(port),
        "--provider",
        f"openai-compatible:{cfg.provider.model}",
        "--decider",
        "local",
    ]
    with open(log_path, "ab") as log:
        proc = subprocess.Popen(
            argv,
            stdout=log,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
            env=env,
            cwd=str(Path(_expand(cfg.paths.state_dir))),
        )
    pid_file(cfg).write_text(str(proc.pid), encoding="utf-8")
    deadline = time.time() + 25
    while time.time() < deadline:
        if is_port_open(host, port):
            return True, f"started brain on ws://{host}:{port}/v1/session (pid {proc.pid})"
        if proc.poll() is not None:
            tail = ""
            try:
                tail = log_path.read_text(encoding="utf-8", errors="replace")[-800:]
            except Exception:
                pass
            raise RuntimeError(f"Freefall brain exited with code {proc.returncode}. Log:\n{tail}")
        time.sleep(0.25)
    raise RuntimeError(f"Freefall brain did not start within 25s; see {log_path}")


def stop_brain(cfg: Config) -> str:
    path = pid_file(cfg)
    if not path.exists():
        return "no brain pid file"
    try:
        pid = int(path.read_text().strip())
    except Exception:
        return "invalid brain pid file"
    try:
        os.kill(pid, 15)
        return f"stopped brain pid {pid}"
    except ProcessLookupError:
        return f"brain pid {pid} already stopped"
    except Exception as exc:
        return f"could not stop brain pid {pid}: {exc}"
    finally:
        try:
            path.unlink()
        except Exception:
            pass

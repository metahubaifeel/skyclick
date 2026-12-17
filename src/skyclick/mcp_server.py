"""Skyclick stdio MCP server.

Exposes the minimal tool surface any MCP-capable harness can use:

  skyclick_say      run a text instruction (background, or wait for it)
  skyclick_observe  look at the current screen/target app state + last run
  skyclick_status   version, brain/port, active task, overlay/config summary
  skyclick_stop     stop the running task and the Skyclick brain

Speaks newline-delimited JSON-RPC 2.0 over stdin/stdout (and also accepts
Content-Length framed requests for older clients). Standard library only, so
it works with the system Python and any harness: Claude Code, Codex, pi,
Cursor, or plain `skyclick mcp`.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import uuid
from io import BytesIO
from pathlib import Path

from . import __version__
from .brain import is_port_open, stop_brain
from .config import Config, _expand, load_config

PROTOCOL_DEFAULT = "2024-11-05"

TOOLS = [
    {
        "name": "skyclick_say",
        "description": (
            "Run one desktop instruction through Skyclick (local Chinese/English voice pipeline, "
            "Freefall planner, Orca accessibility clicks) with the on-screen highlight ring + HUD. "
            "By default waits for completion and returns the tail of the run log; pass wait=false "
            "to return immediately and poll skyclick_status."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Instruction, e.g. 用计算器算 12 乘 34"},
                "app": {"type": "string", "description": "Target app for Orca/AT-SPI (default: inferred)"},
                "seconds": {"type": "number", "description": "Session timeout in seconds (default 400)"},
                "wait": {"type": "boolean", "description": "Wait for the task to finish (default true)"},
                "wait_seconds": {"type": "number", "description": "Max seconds to wait when wait=true (default 420)"},
                "dry_run": {"type": "boolean", "description": "Plan only, execute no actions"},
                "no_overlay": {"type": "boolean", "description": "Disable the screen overlay"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "skyclick_observe",
        "description": (
            "Look at the current state: last task status/log tail and, optionally, the target app's "
            "accessibility tree summary and screenshot through Orca."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "app": {"type": "string", "description": "App to inspect (default: configured default app)"},
                "include_screenshot": {"type": "boolean", "description": "Return a JPEG screenshot as image content"},
                "max_elements": {"type": "integer", "description": "How many elements to include (default 25)"},
            },
        },
    },
    {
        "name": "skyclick_status",
        "description": "Return Skyclick version, brain port state, current/last task and config summary (no secrets).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "skyclick_stop",
        "description": "Stop the currently running Skyclick task and the Freefall brain started by Skyclick.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


class Server:
    def __init__(self, cfg: Config | None = None):
        self.cfg = cfg or load_config()
        self.state_dir = Path(_expand(self.cfg.paths.state_dir))
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.state_file = self.state_dir / "mcp-task.json"
        self.log_path = self.state_dir / "mcp-last.log"
        self.proc: subprocess.Popen | None = None
        self.task: dict = self._load_state()

    # ---- task bookkeeping ------------------------------------------------
    def _load_state(self) -> dict:
        try:
            return json.loads(self.state_file.read_text(encoding="utf-8"))
        except Exception:
            return {"state": "idle"}

    def _save_state(self, task: dict) -> None:
        self.task = task
        try:
            self.state_file.write_text(json.dumps(task, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _pid_alive(self, pid: int | None) -> bool:
        if not pid:
            return False
        try:
            os.kill(int(pid), 0)
            return True
        except Exception:
            return False

    def _refresh(self) -> dict:
        task = self.task
        pid = task.get("pid")
        if task.get("state") == "running" and pid and not self._pid_alive(pid):
            # The child existed but is now gone (not our direct child after restart).
            task["state"] = "unknown"
            self._save_state(task)
        return task

    def _launcher(self) -> tuple[list[str], dict]:
        env = os.environ.copy()
        src_dir = str(Path(__file__).resolve().parent.parent)
        parts = [p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p]
        if src_dir not in parts:
            parts.append(src_dir)
        env["PYTHONPATH"] = os.pathsep.join(parts)
        env["SKYCLICK_MCP"] = "1"
        repo_launcher = Path(__file__).resolve().parent.parent.parent / "skyclick"
        cand = os.environ.get("SKYCLICK_BIN")
        if cand and os.path.exists(cand):
            return [cand], env
        if repo_launcher.exists() and os.access(repo_launcher, os.X_OK):
            return [str(repo_launcher)], env
        found = shutil.which("skyclick")
        if found:
            return [found], env
        return [sys.executable, "-m", "skyclick.cli"], env

    def _log_tail(self, limit: int = 2500) -> str:
        try:
            data = self.log_path.read_text(encoding="utf-8", errors="replace")
            return data[-limit:]
        except Exception:
            return ""

    # ---- tools -----------------------------------------------------------
    def tool_say(self, args: dict) -> tuple[dict, list[dict] | None]:
        text = str(args.get("text") or "").strip()
        if not text:
            return {"error": "text is required"}, None
        running = self._refresh()
        if running.get("state") == "running" and self.proc is not None and self.proc.poll() is None:
            return {"error": "a skyclick task is already running", "task": running}, None
        cmd, env = self._launcher()
        argv = [*cmd, "say", text]
        if args.get("app"):
            argv += ["--app", str(args["app"])]
        if args.get("seconds"):
            argv += ["--seconds", str(args["seconds"])]
        if args.get("dry_run"):
            argv.append("--dry-run")
        if args.get("no_overlay"):
            argv.append("--no-overlay")
        try:
            log = open(self.log_path, "wb")
        except Exception:
            log = subprocess.DEVNULL  # type: ignore[assignment]
        started = time.time()
        self.proc = subprocess.Popen(
            argv, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
            env=env, start_new_session=True,
        )
        task = {
            "task_id": "sky_" + uuid.uuid4().hex[:10],
            "instruction": text,
            "app": args.get("app") or None,
            "state": "running",
            "pid": self.proc.pid,
            "started_at": started,
            "log_path": str(self.log_path),
        }
        self._save_state(task)
        wait = bool(args.get("wait", True))
        if not wait:
            return {"task_id": task["task_id"], "state": "running", "pid": self.proc.pid,
                    "log_path": str(self.log_path)}, None
        wait_s = float(args.get("wait_seconds") or 420)
        try:
            code = self.proc.wait(timeout=wait_s)
            state = "done" if code == 0 else ("stopped" if code == 1 else "failed")
            task.update(state=state, exit_code=code, finished_at=time.time(),
                        elapsed=round(time.time() - started, 1))
        except subprocess.TimeoutExpired:
            task.update(state="timeout_waiting", elapsed=round(time.time() - started, 1))
        self._save_state(task)
        out = dict(task)
        out["log_tail"] = self._log_tail()
        out["log_mentions_408"] = "408" in out["log_tail"]
        return out, None

    def tool_status(self, args: dict) -> dict:
        task = self._refresh()
        return {
            "version": __version__,
            "brain": {
                "host": self.cfg.brain.host,
                "port": self.cfg.brain.port,
                "running": is_port_open(self.cfg.brain.host, self.cfg.brain.port),
            },
            "task": task,
            "planner": {
                "base_url": self.cfg.provider.base_url,
                "model": self.cfg.provider.model,
                "api_key_present": bool(self.cfg.provider.api_key),
                "default_app": self.cfg.planner.default_app,
            },
            "overlay": "available (GTK3/X11 click-through, fail-open)",
            "mcp_tools": [t["name"] for t in TOOLS],
        }

    def tool_observe(self, args: dict) -> tuple[dict, list[dict] | None]:
        from . import bridge

        app = args.get("app") or self.cfg.planner.default_app
        include_shot = bool(args.get("include_screenshot"))
        max_el = int(args.get("max_elements") or 25)
        result: dict = {
            "task": self._refresh(),
            "log_tail": self._log_tail(1500),
            "app": app,
        }
        images: list[dict] | None = None
        try:
            st = bridge.read_state(app, want_screenshot=include_shot)
            if st.get("ok"):
                els = st.get("elements", [])
                result["window"] = st.get("window") or {}
                result["size"] = [st.get("width"), st.get("height")]
                result["element_count"] = len(els)
                result["elements"] = [
                    {k: e.get(k) for k in ("n", "role", "title", "x", "y", "w", "h")}
                    for e in els[:max_el]
                ]
                shot = st.get("screenshot_path")
                if include_shot and shot and os.path.exists(shot):
                    try:
                        from PIL import Image

                        with Image.open(shot) as im:
                            im = im.convert("RGB")
                            buf = BytesIO()
                            im.save(buf, "JPEG", quality=75)
                            images = [{
                                "type": "image",
                                "data": base64.b64encode(buf.getvalue()).decode("ascii"),
                                "mimeType": "image/jpeg",
                            }]
                        result["screenshot_path"] = shot
                    except Exception as exc:
                        result["screenshot_error"] = str(exc)
            else:
                result["error"] = st.get("error")
        except Exception as exc:
            result["error"] = str(exc)
        return result, images

    def tool_stop(self, args: dict) -> dict:
        msgs = []
        if self.proc is not None and self.proc.poll() is None:
            try:
                os.killpg(os.getpgid(self.proc.pid), signal.SIGTERM)
                self.proc.wait(timeout=5)
                msgs.append(f"stopped task pid {self.proc.pid}")
            except Exception as exc:
                msgs.append(f"could not stop task: {exc}")
        elif self.task.get("state") == "running" and self.task.get("pid"):
            try:
                os.killpg(int(self.task["pid"]), signal.SIGTERM)
                msgs.append(f"sent SIGTERM to task pid {self.task['pid']}")
            except Exception as exc:
                msgs.append(f"task pid not running ({exc})")
        else:
            msgs.append("no running skyclick task")
        msgs.append(stop_brain(self.cfg))
        task = dict(self.task or {})
        task["state"] = "stopped"
        self._save_state(task)
        return {"ok": True, "messages": msgs}

    # ---- JSON-RPC --------------------------------------------------------
    def handle(self, req: dict) -> dict | None:
        method = req.get("method")
        rid = req.get("id")
        params = req.get("params") or {}
        if rid is None:
            return None  # notification
        try:
            if method == "initialize":
                version = params.get("protocolVersion") or PROTOCOL_DEFAULT
                result = {
                    "protocolVersion": version,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "skyclick", "version": __version__},
                    "instructions": (
                        "Skyclick drives Linux X11 apps through Orca accessibility clicks with a "
                        "click-through highlight overlay. Use skyclick_say with a short instruction."
                    ),
                }
                return {"jsonrpc": "2.0", "id": rid, "result": result}
            if method == "ping":
                return {"jsonrpc": "2.0", "id": rid, "result": {}}
            if method == "tools/list":
                return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
            if method == "resources/list":
                return {"jsonrpc": "2.0", "id": rid, "result": {"resources": []}}
            if method == "prompts/list":
                return {"jsonrpc": "2.0", "id": rid, "result": {"prompts": []}}
            if method == "tools/call":
                name = params.get("name")
                args = params.get("arguments") or {}
                images = None
                if name == "skyclick_say":
                    out, images = self.tool_say(args)
                elif name == "skyclick_observe":
                    out, images = self.tool_observe(args)
                elif name == "skyclick_status":
                    out = self.tool_status(args)
                elif name == "skyclick_stop":
                    out = self.tool_stop(args)
                else:
                    return {"jsonrpc": "2.0", "id": rid,
                            "error": {"code": -32602, "message": f"unknown tool: {name}"}}
                content = [{"type": "text", "text": json.dumps(out, ensure_ascii=False, indent=2)}]
                if images:
                    content.extend(images)
                return {"jsonrpc": "2.0", "id": rid,
                        "result": {"content": content, "isError": bool(out.get("error") if isinstance(out, dict) else False)}}
            return {"jsonrpc": "2.0", "id": rid,
                    "error": {"code": -32601, "message": f"method not found: {method}"}}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": rid,
                    "error": {"code": -32603, "message": f"internal error: {exc}"}}


def _read_message(stream) -> tuple[dict | None, str]:
    """Read one JSON-RPC message: newline-delimited JSON, or Content-Length."""
    line = stream.readline()
    if not line:
        return None, "eof"
    text = line.decode("utf-8", errors="replace").strip()
    if not text:
        return None, "empty"
    if text.lower().startswith("content-length:"):
        try:
            length = int(text.split(":", 1)[1].strip())
        except Exception:
            return None, "empty"
        while True:
            h = stream.readline()
            if not h or h.strip() == b"":
                break
        body = stream.read(length)
        try:
            return json.loads(body.decode("utf-8")), "ok"
        except Exception:
            return None, "empty"
    try:
        return json.loads(text), "ok"
    except Exception:
        return None, "empty"


def serve(cfg: Config | None = None) -> int:
    server = Server(cfg)
    out = sys.stdout.buffer

    def send(obj: dict) -> None:
        out.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
        out.flush()

    while True:
        try:
            msg, status = _read_message(sys.stdin.buffer)
        except Exception:
            break
        if status == "eof":
            break
        if msg is None:
            continue
        if isinstance(msg, list):
            replies = [r for r in (server.handle(m) for m in msg if isinstance(m, dict)) if r]
            if replies:
                out.write((json.dumps(replies, ensure_ascii=False) + "\n").encode("utf-8"))
                out.flush()
            continue
        reply = server.handle(msg)
        if reply is not None:
            send(reply)
    return 0


if __name__ == "__main__":
    raise SystemExit(serve())

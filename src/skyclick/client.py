"""Skyclick Freefall client whose executor is Orca's `orca computer`.

Speaks Freefall's client-brain v1 WebSocket protocol (default brain
ws://127.0.0.1:8785/v1/session):

  * Private/app capture of one target window: screenshot from
    `orca computer get-app-state --app APP --json` (Orca's own capture).
  * `ax.elements` accessibility table: AT-SPI geometry aligned to Orca's
    element indexes, so the planner can write `press #N` / `type #N "text"`.
  * Every action is executed by `orca computer click / type-text /
    press-key / hotkey / scroll / set-value --app APP ...` (Orca's
    accessibility control, no raw X11 input from this adapter).

Requires PyGObject (system python3-gi, AT-SPI), websockets and Pillow.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import struct
import sys
import time
from io import BytesIO

from . import bridge  # noqa: E402
from .brain import ensure_freefall_importable  # noqa: E402
from .overlay import Overlay  # noqa: E402

import websockets  # noqa: E402
from PIL import Image  # noqa: E402

MEDIA_HEADER = struct.Struct(">BdI")
KIND_SCREEN_FRAME = 1
KEEPALIVE = 1.2

DRAW_VERBS = {
    "circle", "arrow", "highlight", "clear", "box", "ellipse", "line", "stroke", "step", "label",
    "card", "text", "pen", "marker", "erase", "answer",
}
EDITABLE_ROLES = {"text", "entry", "spin button", "combo box", "password text", "search field"}


class LocalTable:
    """The element table shape freefall.commands.parse_line expects."""

    def __init__(self, table_id: str, elements: list[dict]):
        self.table = table_id
        self._by_n = {int(e["n"]): e for e in elements}

    def get(self, n):
        return self._by_n.get(int(n))


def _to_jpeg(png_path: str, quality: int = 80) -> tuple[bytes, int, int]:
    with Image.open(png_path) as im:
        im = im.convert("RGB")
        w, h = im.size
        buf = BytesIO()
        im.save(buf, "JPEG", quality=quality)
        return buf.getvalue(), w, h


class SkyclickClient:
    def __init__(self, args):
        self.app = args.app
        self.brain_url = args.brain
        self.mode = args.mode
        self.text = args.text
        self.deadline = time.monotonic() + args.seconds
        self.dry_run_client = args.dry_run
        self.t0 = time.monotonic()
        self.ids = 0
        self.seq = 0
        self.session = None
        self.ws = None
        self.tables: dict[str, LocalTable] = {}
        self.table_serial = 0
        self.last_frame_jpeg: bytes | None = None
        self.state: dict | None = None
        self.window: dict = {}
        self.elements: list[dict] = []
        self.last_elements: list[dict] = []
        self.width = 0
        self.height = 0
        self.last_focus_element: int | None = None
        self.last_focus_role: str = ""
        self.terminal_seen = None
        self._pending_capture: asyncio.Task | None = None
        self.overlay = Overlay(enabled=getattr(args, "overlay", True))
        self.display_text = getattr(args, "display_text", None) or args.text

    # -- wire helpers -----------------------------------------------------
    def now(self) -> float:
        return time.monotonic() - self.t0

    def _next_id(self) -> str:
        self.ids += 1
        return f"evt_{self.ids:016x}"

    async def send(self, kind: str, data: dict) -> None:
        env = {"type": kind, "id": self._next_id(), "session": self.session, "ts": self.now(), "data": data}
        await self.ws.send(json.dumps(env, ensure_ascii=False))

    def log(self, msg: str) -> None:
        print(f"[{self.now():7.2f}] {msg}", flush=True)

    # -- capture ----------------------------------------------------------
    async def send_frame(self, jpeg: bytes, w: int, h: int, elements: list[dict], force: bool = False) -> bool:
        if not force and self.last_frame_jpeg is not None and jpeg == self.last_frame_jpeg:
            return False
        self.last_frame_jpeg = jpeg
        self.seq += 1
        seq = self.seq
        ts = self.now()
        await self.ws.send(MEDIA_HEADER.pack(KIND_SCREEN_FRAME, ts, seq) + jpeg)
        await self.send(
            "media.frame.meta",
            {
                "seq": seq,
                "width": w,
                "height": h,
                "display": 1,
                "scale": 1,
                "region": [0, 0, w, h],
                "captured": ts,
            },
        )
        self.table_serial += 1
        table_id = f"t{self.table_serial}"
        wire = []
        for el in elements:
            item = {
                "n": int(el["n"]),
                "role": el["role"],
                "x": int(el["x"]),
                "y": int(el["y"]),
                "w": int(el["w"]),
                "h": int(el["h"]),
            }
            if el.get("title"):
                item["title"] = el["title"][:200]
            if el.get("enabled") is False:
                item["enabled"] = False
            wire.append(item)
        self.tables[table_id] = LocalTable(table_id, wire)
        # Keep plenty of recent tables: the planner may still refer to an
        # older frame's element table while the screen has not changed.
        if len(self.tables) > 256:
            oldest = next(iter(self.tables))
            if oldest != table_id:
                self.tables.pop(oldest, None)
        await self.send(
            "ax.elements",
            {"table": table_id, "frame_seq": seq, "frame": [w, h], "elements": wire},
        )
        self.log(f"frame #{seq} {w}x{h} elements={len(wire)} (table {table_id})")
        return True

    async def _capture_loop(self):
        """Fast loop (no `orca computer` CLI call): AT-SPI walk in this
        process for frames + geometry, X11 grab for pixels. Orca's own
        get-app-state gave the window bounds and the element indexes once at
        start."""
        nodes = None
        while True:
            try:
                nodes, _ = await asyncio.to_thread(bridge._atspi_walk, self.app)
                elements = bridge.refresh_elements(self.elements, nodes)
                grabbed = await asyncio.to_thread(bridge.grab_window_jpeg, self.window)
                if grabbed is not None:
                    jpeg, w, h = grabbed
                    self.elements = elements
                    self.last_elements = elements
                    self.width, self.height = w, h
                    await self.send_frame(jpeg, w, h, elements, force=False)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self.log(f"fast capture error: {exc}")
            await asyncio.sleep(0.5)

    # -- command execution ------------------------------------------------
    def _element_from_cmd(self, cmd: dict, parsed) -> dict | None:
        a = parsed.args
        if isinstance(a.get("element"), dict):
            return a["element"]
        el = cmd.get("element")
        if isinstance(el, dict):
            table = self.tables.get(el.get("table"))
            if table:
                return table.get(el.get("n"))
        return None

    def _action_hud(self, label: str, el: dict | None = None) -> None:
        """Show the HUD state and, when we know the element rectangle, the
        highlight ring at its on-screen centre *before* the action runs."""
        self.overlay.hud("acting", label)
        if el:
            wx = int(self.window.get("x") or 0)
            wy = int(self.window.get("y") or 0)
            gx = wx + int(el.get("x") or 0) + int(el.get("w") or 0) // 2
            gy = wy + int(el.get("y") or 0) + int(el.get("h") or 0) // 2
            self.overlay.highlight(gx, gy, label)

    async def execute(self, cmd: dict) -> dict:
        cmd_id = cmd["cmd_id"]
        line = cmd.get("line", "")
        element = cmd.get("element")
        table = None
        if isinstance(element, dict):
            table = self.tables.get(element.get("table"))
        parsed = parse_line(line, width=self.width or 1280, height=self.height or 800, elements=table)
        if not hasattr(parsed, "verb"):
            reason = getattr(parsed, "reason", "not a command")
            self.log(f"REJECT line={line!r} reason={reason}")
            return {"cmd_id": cmd_id, "ok": False, "at": self.now(), "error": f"bad_command: {reason}"}

        verb = parsed.verb
        a = parsed.args
        at = self.now()
        if self.dry_run_client or self.mode == "dry-run":
            self.log(f"dry-run command: {line}")
            return {"cmd_id": cmd_id, "ok": True, "at": at, "observed": {"via": "dry-run", "planned": [line]}}
        if verb in ("say", "done", "note", "task", "point_at", "inspect") or verb in DRAW_VERBS:
            return {"cmd_id": cmd_id, "ok": True, "at": at, "observed": {"via": "noop"}}
        if verb == "wait":
            await asyncio.sleep(min(a.get("ms", 100), 10000) / 1000.0)
            return {"cmd_id": cmd_id, "ok": True, "at": at, "observed": {"via": "noop"}}
        if verb in ("hold", "release", "move"):
            return {"cmd_id": cmd_id, "ok": True, "at": at, "observed": {"via": "noop"}}

        if verb in ("el_press", "el_type", "el_focus"):
            sent = self._element_from_cmd(cmd, parsed) or {}
            idx = int(a["el"])
            title = (sent.get("title") or "").strip()
            role = (sent.get("role") or "").strip().lower()
            if verb == "el_type":
                label = f"输入到 {title or role or '元素'}"
            else:
                label = f"点击 {title} 按钮" if title else f"点击 {role or '元素'}"
            self._action_hud(label, sent)
            if verb == "el_press":
                res = await asyncio.to_thread(bridge.act, self.app, "click", {"element_index": idx})
            elif verb == "el_type":
                res = await asyncio.to_thread(
                    bridge.act, self.app, "type_element", {"element_index": idx, "text": a["text"]}
                )
            else:
                res = await asyncio.to_thread(bridge.act, self.app, "click", {"element_index": idx})
            if not res.get("ok"):
                code = (res.get("error") or {}).get("code", "")
                if code in ("element_not_found", "stale_target", "invalid_argument", "element_not_clickable"):
                    # Element indexes moved since the table was sent: re-read
                    # fresh Orca state and resolve the element again.
                    fresh = await asyncio.to_thread(bridge.read_state, self.app, False)
                    target = self._resolve_fresh(fresh, sent)
                    if target is not None and target["n"] != idx:
                        idx = int(target["n"])
                        if verb == "el_type":
                            res = await asyncio.to_thread(
                                bridge.act, self.app, "type_element", {"element_index": idx, "text": a["text"]}
                            )
                        else:
                            res = await asyncio.to_thread(bridge.act, self.app, "click", {"element_index": idx})
            if res.get("ok"):
                role = (sent.get("role") or "").lower()
                self.last_focus_element = idx
                self.last_focus_role = role
            return self._result(cmd_id, line, res, at)

        if verb in ("click", "double"):
            x, y = int(a["x"]), int(a["y"])
            if a.get("button", "left") == "left" and a.get("count", 1) == 1 and self.elements:
                hit = bridge.find_element_at({"elements": self.elements}, x, y)
                if hit is not None:
                    title = (hit.get("title") or "").strip()
                    label = f"点击 {title} 按钮" if title else "点击目标元素"
                    self._action_hud(label, hit)
                    res = await asyncio.to_thread(bridge.act, self.app, verb, {"element_index": hit["n"]})
                    if res.get("ok"):
                        role = (hit.get("role") or "").lower()
                        self.last_focus_element = int(hit["n"])
                        self.last_focus_role = role
                        return self._result(cmd_id, line, res, at)
            res = await asyncio.to_thread(bridge.act, self.app, verb, {"x": x, "y": y})
            return self._result(cmd_id, line, res, at)

        if verb == "type":
            focus = self.last_focus_element if self.last_focus_role in EDITABLE_ROLES else None
            res = await asyncio.to_thread(bridge.act, self.app, "type", {"text": a["text"]}, focus)
            return self._result(cmd_id, line, res, at)

        if verb == "press":
            keys = a.get("keys") or []
            key = "+".join(keys)
            combo = _orca_combo(keys)
            single = _ORCA_KEY.get(key.lower(), key)
            res = await asyncio.to_thread(bridge.act, self.app, "press", {"key": single, "combo": combo})
            return self._result(cmd_id, line, res, at)

        if verb == "scroll":
            dx, dy = a.get("dx", 0), a.get("dy", 0)
            direction = "down" if dy > 0 else "up"
            if abs(dx) > abs(dy):
                direction = "right" if dx > 0 else "left"
            res = await asyncio.to_thread(
                bridge.act, self.app, "scroll", {"x": int(a["x"]), "y": int(a["y"]), "direction": direction}
            )
            return self._result(cmd_id, line, res, at)

        if verb == "open":
            return {"cmd_id": cmd_id, "ok": False, "at": at, "error": "off_target_app"}

        return {"cmd_id": cmd_id, "ok": True, "at": at, "observed": {"via": "noop"}}

    def _resolve_fresh(self, st: dict, sent: dict) -> dict | None:
        if not st.get("ok"):
            return None
        role = (sent.get("role") or "").lower()
        title = sent.get("title") or ""
        sx, sy, sw, sh = (sent.get("x", 0), sent.get("y", 0), sent.get("w", 0), sent.get("h", 0))
        best = None
        for el in st.get("elements", []):
            if role and (el.get("role") or "").lower() != role:
                continue
            if (el.get("title") or "") != title:
                continue
            ox = max(0, min(sx + sw, el["x"] + el["w"]) - max(sx, el["x"]))
            oy = max(0, min(sy + sh, el["y"] + el["h"]) - max(sy, el["y"]))
            overlap = ox * oy
            score = (overlap, -abs(el["x"] - sx) - abs(el["y"] - sy))
            if best is None or score > best[0]:
                best = (score, el)
        return best[1] if best else None

    def _result(self, cmd_id: str, line: str, res: dict, at: float) -> dict:
        if res.get("ok"):
            out = {"cmd_id": cmd_id, "ok": True, "at": self.now(),
                   "observed": {"via": res.get("via", "orca-computer")}}
            if res.get("action"):
                out["observed"]["action"] = res["action"]
            self.log(f"OK  {line!r} -> orca computer {res.get('action')}")
            return out
        err = res.get("error") or {}
        code = err.get("code") or "error"
        msg = err.get("message") or str(err)
        self.log(f"ERR {line!r} -> {code}: {msg[:220]}")
        # Freefall's client error vocabulary: keep the first token simple.
        known = {"stale_target", "no_frame_mapping", "no_target_app", "off_target_window",
                 "off_target_element", "element_disabled", "background_focus", "bad_command"}
        err_code = next((k for k in known if k in msg), None)
        if err_code is None:
            err_code = "background_unavailable" if code == "background_unavailable" else code
        return {"cmd_id": cmd_id, "ok": False, "at": self.now(), "error": err_code,
                "observed": {"message": msg[:300]}}

    # -- main loop --------------------------------------------------------
    async def run(self) -> int:
        self.overlay.start()
        self.overlay.heard(self.display_text)
        try:
            return await self._run()
        finally:
            if self.terminal_seen == "done":
                self.overlay.done("完成 ✓")
            elif self.terminal_seen == "stopped":
                self.overlay.done("已停止")
            elif self.terminal_seen:
                self.overlay.done("结束")
            self.overlay.close(1.4 if self.terminal_seen else 0.2)

    async def _run(self) -> int:
        # One full Orca read at start: primes Orca's snapshot cache (for
        # `click --element-index N`) and aligns Orca's element indexes to
        # AT-SPI geometry.
        st = await asyncio.to_thread(bridge.read_state, self.app, True)
        if not st.get("ok"):
            print(f"error: cannot read state of app {self.app!r} through `orca computer get-app-state`: {st.get('error')}",
                  file=sys.stderr)
            return 2
        shot = st.get("screenshot_path")
        if not shot or not os.path.exists(shot):
            print("error: `orca computer get-app-state` returned no screenshot", file=sys.stderr)
            return 2
        jpeg, w, h = await asyncio.to_thread(_to_jpeg, shot)
        self.window = st.get("window") or {"x": 0, "y": 0, "width": w, "height": h}
        if not self.window.get("width"):
            self.window["width"], self.window["height"] = w, h
        self.elements = st.get("elements", [])
        self.last_elements = self.elements
        self.width, self.height = w, h

        async with websockets.connect(self.brain_url, max_size=16 << 20, ping_interval=20, ping_timeout=60) as ws:
            self.ws = ws
            await self.send(
                "session.create",
                {
                    "client": "skyclick/0.1",
                    "displays": [{"id": 1, "width_pt": w, "height_pt": h, "scale": 1, "origin": [0, 0]}],
                    "modes": ["dry-run", self.mode],
                    "mode": self.mode,
                    "input_backend": "orca-computer",
                    "target_app": self.app,
                    "capture": "app",
                    "capabilities": ["ax.elements"],
                    "platform": "linux",
                },
            )
            while True:
                raw = await asyncio.wait_for(ws.recv(), timeout=15)
                if isinstance(raw, bytes):
                    continue
                ev = json.loads(raw)
                if ev["type"] == "session.created":
                    self.session = ev["data"]["session"]
                    self.log(
                        f"session {self.session} brain={ev['data'].get('brain')} "
                        f"provider={ev['data'].get('provider')} decider={ev['data'].get('decider')}"
                    )
                    self.overlay.thinking()
                    break
                if ev["type"] == "error":
                    self.log(f"brain error: {ev['data']}")
                    return 2
            await self.send("client.state", {"held": [], "pointer": {"x": 0, "y": 0}, "frontmost_app": None})
            # Fast capture loop runs for the whole session: frames + tables
            # stay fresh without calling Orca's slow CLI per frame.
            self._pending_capture = asyncio.create_task(self._capture_loop())
            await self.send_frame(jpeg, w, h, self.elements, force=True)
            await asyncio.sleep(0.2)
            await self.send("input.text.append", {"text": self.text})
            self.log(f"task sent: {self.text!r} (app={self.app}, mode={self.mode})")

            task_id = None
            while time.monotonic() < self.deadline:
                timeout = max(0.05, min(0.5, self.deadline - time.monotonic()))
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
                except asyncio.TimeoutError:
                    continue
                if isinstance(raw, bytes):
                    continue
                ev = json.loads(raw)
                etype = ev.get("type")
                data = ev.get("data") or {}
                if etype == "computer.commands":
                    for _c in data.get("cmds", []):
                        self.log(f"CMD {_c.get('cmd_id')} line={_c.get('line')!r} element={_c.get('element')}")
                    results = []
                    for c in data.get("cmds", []):
                        try:
                            r = await self.execute(c)
                        except Exception as exc:
                            r = {"cmd_id": c.get("cmd_id"), "ok": False, "at": self.now(),
                                 "error": f"bad_command: {exc}"}
                        results.append(r)
                    await self.send("computer.command.results", {"results": results})
                elif etype == "say":
                    self.log(f"say: {data.get('text')}")
                elif etype == "computer.label.updated":
                    self.log(f"label: {data.get('label')}")
                    label = str(data.get("label") or "")
                    if label == "Thinking":
                        self.overlay.thinking()
                    elif label in ("Working", "Acting"):
                        self.overlay.hud("acting", "正在执行…")
                elif etype == "task.updated":
                    self.log(f"task {data.get('task_id')} [{data.get('state')}]: {data.get('title')}")
                    if data.get("state") == "active":
                        task_id = data.get("task_id")
                        self.overlay.thinking()
                    elif data.get("state") in ("done", "stopped"):
                        self.overlay.done("完成 ✓" if data.get("state") == "done" else "已停止")
                        if task_id is None or data.get("task_id") == task_id:
                            self.terminal_seen = data.get("state")
                            break
                elif etype == "confirm.request":
                    await self.send("confirm.reply", {"confirm_id": data.get("confirm_id"), "approved": False})
                    self.log(f"confirmation denied (headless client): {data.get('summary')}")
                elif etype == "ax.query":
                    await self.send("ax.result", {"query_id": data.get("query_id"), "app": self.app, "elements": []})
                elif etype == "error":
                    self.log(f"brain error {data.get('code')}: {data.get('message')}")
                elif etype in ("computer.safety.started", "computer.safety.finished", "clock.report", "ink.draw"):
                    pass
            task = getattr(self, "_pending_capture", None)
            if task is not None:
                task.cancel()
        self.log(f"finished: {self.terminal_seen or 'timeout'}")
        return 0 if self.terminal_seen == "done" else (1 if self.terminal_seen == "stopped" else 3)



def run_client(cfg, app: str, text: str, brain_url: str | None = None, mode: str = "background",
               seconds: float | None = None, dry_run: bool = False, overlay: bool = True,
               display_text: str | None = None) -> int:
    """Run one Freefall session against `app` and return an exit code."""
    import argparse
    import asyncio

    ensure_freefall_importable(cfg)
    global parse_line
    from freefall.commands import parse_line as _parse_line  # noqa: PLC0415

    parse_line = _parse_line
    brain_url = brain_url or f"ws://{cfg.brain.host}:{cfg.brain.port}/v1/session"
    seconds = float(seconds if seconds is not None else cfg.planner.seconds)
    args = argparse.Namespace(app=app, text=text, brain=brain_url, mode=mode,
                              seconds=seconds, dry_run=dry_run, overlay=overlay,
                              display_text=display_text or text)
    try:
        return asyncio.run(SkyclickClient(args).run())
    except KeyboardInterrupt:
        return 130


parse_line = None

_ORCA_KEY = {
    "return": "Return", "enter": "Return", "escape": "Escape", "esc": "Escape", "tab": "Tab",
    "space": "Space", "backspace": "Backspace", "delete": "Delete", "forwarddelete": "Delete",
    "up": "Up", "down": "Down", "left": "Left", "right": "Right", "home": "Home", "end": "End",
    "pageup": "PageUp", "pagedown": "PageDown",
}
_MOD_MAP = {"control": "Ctrl", "ctrl": "Ctrl", "shift": "Shift", "alt": "Alt", "option": "Alt",
            "cmd": "Super", "win": "Super", "meta": "Super"}


def _orca_combo(keys: list[str]) -> str:
    if not keys:
        return ""
    mods = [_MOD_MAP.get(k.lower(), k) for k in keys[:-1]]
    last = _ORCA_KEY.get(keys[-1].lower(), keys[-1])
    return "+".join([*mods, last])

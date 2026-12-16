"""Bridge between Freefall's client protocol and Orca's `orca computer` CLI.

This module only *reads* the target app through Orca's public CLI
(`orca computer get-app-state --app APP --json`) and reads AT-SPI
geometry (via PyGObject, the same accessibility bus Orca's provider
uses) so Freefall's planner can be given an element table (`#N` ids
that match Orca's own element indexes).

Every action is executed by calling the `orca computer ...` CLI, so
input goes through Orca's accessibility control, not raw X11 events.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, field

ORCA = (
    os.environ.get("ORCA_CLI")
    or shutil.which("orca")
    or os.path.expanduser("~/.config/orca/linux-orca-cli-shim/orca")
)


def _run_orca(args: list[str], timeout: float = 40.0) -> dict:
    cmd = [ORCA, "computer", *args, "--json"]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": {"code": "timeout", "message": f"orca computer timed out: {' '.join(args[:2])}"}}
    out = (proc.stdout or "").strip()
    try:
        data = json.loads(out)
    except Exception:
        data = {"ok": False, "error": {"code": "bad_output", "message": (out or proc.stderr or "")[:500]}}
    if isinstance(data, dict) and data.get("ok") is False:
        err = data.get("error")
        if isinstance(err, dict):
            return {"ok": False, "error": {"code": err.get("code", "error"), "message": err.get("message", str(err))}}
        return {"ok": False, "error": {"code": "error", "message": str(err)}}
    return data


def orca_available() -> bool:
    return bool(ORCA) and os.path.exists(ORCA)


def list_apps() -> list[dict]:
    data = _run_orca(["list-apps"])
    res = data.get("result") or {}
    return res.get("apps") or []


def get_app_state(app: str, screenshot: bool = True) -> dict:
    args = ["get-app-state", "--app", app]
    if not screenshot:
        args.append("--no-screenshot")
    return _run_orca(args)


# ------------------------------------------------------------------ AT-SPI ----


def _load_atspi():
    import gi

    gi.require_version("Atspi", "2.0")
    from gi.repository import Atspi

    return Atspi


def _text(fn, fallback=""):
    try:
        v = fn()
        return fallback if v is None else v
    except Exception:
        return fallback


def _children(node):
    try:
        count = int(node.get_child_count() or 0)
    except Exception:
        count = 0
    for i in range(count):
        try:
            ch = node.get_child_at_index(i)
        except Exception:
            ch = None
        if ch is not None:
            yield ch


@dataclass
class Node:
    role: str
    name: str
    value: str
    enabled: bool
    x: int
    y: int
    w: int
    h: int
    path: tuple = ()


@dataclass
class Aligned:
    """Elements from Orca's treeText, matched to AT-SPI frames."""

    elements: list[dict] = field(default_factory=list)  # {n, role, title, x, y, w, h, enabled}
    by_index: dict[int, Node] = field(default_factory=dict)


def _atspi_walk(app_name: str) -> tuple[list[Node], dict | None]:
    """DFS walk of the app's first/active window using AT-SPI window coords."""
    Atspi = _load_atspi()
    try:
        Atspi.init()
    except Exception:
        pass
    desktop = Atspi.get_desktop(0)
    target_app = None
    for app in _children(desktop):
        if _text(app.get_name) == app_name:
            target_app = app
            break
    if target_app is None:
        return [], None

    toolkit = str(_text(target_app.get_toolkit_name, "") or "").lower()
    version = str(_text(target_app.get_toolkit_version, "") or "")
    gtk_major = int(re.match(r"\d+", version).group()) if version[:1].isdigit() else 0
    use_window_coords = toolkit == "gtk" and gtk_major >= 4

    windows = []
    for w in _children(target_app):
        role = str(_text(w.get_role_name, "") or "").lower()
        comp = None
        try:
            comp = w.get_component_iface()
        except Exception:
            pass
        if role in {"frame", "window", "dialog", "alert"} or comp is not None:
            windows.append((w, role))
    if not windows:
        return [], None
    # Prefer an active/showing window, else the first.
    window = None
    for w, role in windows:
        try:
            active = w.get_state_set().contains(Atspi.StateType.ACTIVE)
        except Exception:
            active = False
        if active and role in {"frame", "window", "dialog", "alert"}:
            window = w
            break
    if window is None:
        window = windows[0][0]

    def extents(node, coord):
        try:
            comp = node.get_component_iface()
            r = Atspi.Component.get_extents(comp, coord)
        except Exception:
            return None
        if r is None or r.width <= 0 or r.height <= 0:
            return None
        return (float(r.x), float(r.y), float(r.width), float(r.height))

    if use_window_coords:
        coord = Atspi.CoordType.WINDOW
    else:
        coord = Atspi.CoordType.SCREEN
    base = extents(window, coord)
    if base is None:
        base = (0.0, 0.0, 0.0, 0.0)

    nodes: list[Node] = []

    def walk(node, depth: int, path: tuple):
        role = str(_text(node.get_role_name, "") or "")
        lrole = role.lower()
        # Never read anything under a password/secure field.
        if lrole in {"password text", "password"}:
            return
        try:
            ss = node.get_state_set()
            # GTK sets SENSITIVE rather than ENABLED on usable controls; a
            # node is disabled only when neither state is set.
            usable = [getattr(Atspi.StateType, n, None) for n in ("ENABLED", "SENSITIVE")]
            if None in usable or ss is None:
                enabled = True
            else:
                enabled = any(bool(ss.contains(st)) for st in usable)
        except Exception:
            enabled = True
        rect = extents(node, coord)
        if rect is None:
            x = y = w = h = 0
        else:
            x = int(round(rect[0] - base[0]))
            y = int(round(rect[1] - base[1]))
            w = int(round(rect[2]))
            h = int(round(rect[3]))
        name = str(_text(node.get_name, "") or "")
        nodes.append(Node(role=role, name=name, value="", enabled=enabled, x=x, y=y, w=w, h=h, path=path))
        if depth > 64:
            return
        for i, ch in enumerate(_children(node)):
            walk(ch, depth + 1, path + (i,))

    walk(window, 0, ())
    bounds = {"width": int(base[2]), "height": int(base[3])}
    return nodes, bounds


_TREE_LINE = re.compile(r"^(\t*)(\d+) (.+)$")


def _sanitize(s: str) -> str:
    return " ".join(str(s).split())


def _align(tree_text: str, nodes: list[Node]) -> list[dict]:
    """Match each Orca treeText line (which has the element index) to the
    next AT-SPI node with the same role and name, in DFS order."""
    out: list[dict] = []
    cursor = 0
    for raw_line in tree_text.splitlines():
        m = _TREE_LINE.match(raw_line)
        if not m:
            continue
        idx = int(m.group(2))
        rest = _sanitize(m.group(3))
        best = None
        for j in range(cursor, len(nodes)):
            n = nodes[j]
            role = _sanitize(n.role)
            if not role or not rest.startswith(role):
                continue
            tail = rest[len(role):]
            if tail and not (tail[0] in " ,(" and not tail[0].isalnum()):
                # role must be followed by a space, suffix or end
                if tail[0] not in " ,(":
                    continue
            t = tail.lstrip(" ")
            name = _sanitize(n.name)
            if name:
                if not (t.startswith(name) or t.startswith(", " + name)):
                    # name may be truncated/sanitized differently; accept if prefix matches
                    if not (t[: min(len(name), 24)] == name[: min(len(name), 24)] and len(t) > 0):
                        continue
            else:
                # empty-name element: tail must be empty or start with a suffix
                if t and not (t.startswith(",") or t.startswith("(") or t.startswith("Secondary")):
                    # allow value shown after role (e.g., "text 15")
                    pass
            best = j
            break
        if best is None:
            continue
        n = nodes[best]
        cursor = best + 1
        out.append(
            {
                "n": idx,
                "role": n.role,
                "title": _sanitize(n.name),
                "x": n.x,
                "y": n.y,
                "w": n.w,
                "h": n.h,
                "enabled": n.enabled,
                "path": list(n.path),
            }
        )
    return out


def read_state(app: str, want_screenshot: bool = True) -> dict:
    """One consistent read: Orca's tree (indexes, treeText, screenshot) plus
    AT-SPI geometry aligned to those indexes.

    Returns:
      {
        ok, error?, window {title,x,y,width,height},
        screenshot_path, screenshot_width, screenshot_height,
        elements: [{n, role, title, x, y, w, h, enabled}], table_text
      }
    """
    res = get_app_state(app, screenshot=want_screenshot)
    if not res.get("ok"):
        return {"ok": False, "error": res.get("error")}
    r = res["result"]
    snap = r.get("snapshot") or {}
    window = snap.get("window") or {}
    tree_text = snap.get("treeText") or ""
    shot = r.get("screenshot") or {}
    nodes, bounds = _atspi_walk(app)
    aligned = _align(tree_text, nodes)
    width = int(window.get("width") or (bounds or {}).get("width") or 0)
    height = int(window.get("height") or (bounds or {}).get("height") or 0)
    # Keep elements with a sane frame inside the window.
    clean = []
    for el in aligned:
        if el["n"] < 1:
            continue  # Freefall element ids start at 1 (0 is the frame)
        if el["w"] <= 0 or el["h"] <= 0:
            continue
        cx, cy = el["x"] + el["w"] // 2, el["y"] + el["h"] // 2
        if width and height and not (0 <= cx < width and 0 <= cy < height):
            continue
        clean.append(el)
    return {
        "ok": True,
        "window": window,
        "width": width,
        "height": height,
        "screenshot_path": shot.get("path"),
        "screenshot_scale": shot.get("scale", 1),
        "elements": clean,
        "tree_text": tree_text,
        "atspi_found": bool(nodes),
    }


# ----------------------------------------------------------------- actions ----


def act(app: str, verb: str, args: dict, last_focus: int | None = None) -> dict:
    """Run one action through `orca computer`. Returns {ok, via, detail} or {ok:False, error}."""
    base = ["--app", app]
    if verb in ("click", "press", "double"):
        idx = args.get("element_index")
        if idx is not None:
            extra = []
            if verb == "double":
                extra = ["--click-count", "2"]
            res = _run_orca(["click", *base, "--element-index", str(idx), *extra, "--no-screenshot"])
            if not res.get("ok"):
                return {"ok": False, "error": res["error"]}
            return {"ok": True, "via": "orca-computer", "action": {"verb": verb, "element_index": idx}}
        x, y = args.get("x"), args.get("y")
        if x is None or y is None:
            return {"ok": False, "error": {"code": "bad_command", "message": "click without coordinates or element"}}
        extra = ["--click-count", "2"] if verb == "double" else []
        res = _run_orca(["click", *base, "--x", str(x), "--y", str(y), *extra, "--no-screenshot"])
        if not res.get("ok"):
            return {"ok": False, "error": res["error"]}
        return {"ok": True, "via": "orca-computer", "action": {"verb": verb, "x": x, "y": y}}

    if verb == "type_element":
        res = _run_orca(
            ["type-text", *base, "--element-index", str(args["element_index"]), "--text", args["text"], "--no-screenshot"]
        )
        if not res.get("ok"):
            return {"ok": False, "error": res["error"]}
        return {"ok": True, "via": "orca-computer", "action": {"verb": "type-text", "element_index": args["element_index"]}}

    if verb == "type":
        cmd = ["type-text", *base, "--text", args["text"], "--no-screenshot"]
        if last_focus is not None:
            cmd = ["type-text", *base, "--element-index", str(last_focus), "--text", args["text"], "--no-screenshot"]
        res = _run_orca(cmd)
        if not res.get("ok"):
            return {"ok": False, "error": res["error"]}
        return {"ok": True, "via": "orca-computer", "action": {"verb": "type-text"}}

    if verb == "press":
        key = args["key"]
        if "+" in key:
            res = _run_orca(["hotkey", *base, "--key", args["combo"], "--no-screenshot"])
        else:
            res = _run_orca(["press-key", *base, "--key", key, "--no-screenshot"])
        if not res.get("ok"):
            return {"ok": False, "error": res["error"]}
        return {"ok": True, "via": "orca-computer", "action": {"verb": "press", "key": key}}

    if verb == "scroll":
        res = _run_orca(
            ["scroll", *base, "--x", str(args["x"]), "--y", str(args["y"]), "--direction", args["direction"], "--pages", "1", "--no-screenshot"]
        )
        if not res.get("ok"):
            return {"ok": False, "error": res["error"]}
        return {"ok": True, "via": "orca-computer", "action": {"verb": "scroll", "direction": args["direction"]}}

    if verb == "set_value":
        res = _run_orca(["set-value", *base, "--element-index", str(args["element_index"]), "--value", args["text"], "--no-screenshot"])
        if not res.get("ok"):
            return {"ok": False, "error": res["error"]}
        return {"ok": True, "via": "orca-computer", "action": {"verb": "set-value", "element_index": args["element_index"]}}

    return {"ok": False, "error": {"code": "bad_command", "message": f"unsupported verb {verb}"}}


def find_element_at(state: dict, x: int, y: int) -> dict | None:
    """Smallest element frame containing (x, y) that has a clickable role."""
    best = None
    for el in state.get("elements", []):
        if el["x"] <= x < el["x"] + el["w"] and el["y"] <= y < el["y"] + el["h"]:
            area = el["w"] * el["h"]
            role = (el.get("role") or "").lower()
            clickable = role in {
                "push button", "toggle button", "check box", "radio button", "menu item",
                "link", "list item", "tab", "text", "entry", "spin button", "combo box",
            }
            if clickable and (best is None or area < best[0]):
                best = (area, el)
    return best[1] if best else None


def refresh_elements(previous: list[dict], nodes: list[Node]) -> list[dict]:
    """Fast refresh: keep each element's Orca index (n) and re-read its
    frame/role/name from the fresh AT-SPI walk at the same runtime path."""
    by_path = {n.path: n for n in nodes}
    out = []
    for el in previous:
        p = tuple(el.get("path") or [])
        n = by_path.get(p)
        if n is None:
            out.append(dict(el))
            continue
        item = dict(el)
        item["role"] = n.role
        item["title"] = _sanitize(n.name)
        item["x"], item["y"], item["w"], item["h"] = n.x, n.y, n.w, n.h
        item["enabled"] = n.enabled
        out.append(item)
    return out


def grab_window_jpeg(window: dict, quality: int = 80):
    """Fast read-only capture of the same window rectangle Orca reports.
    Uses X11 screen grab (PIL.ImageGrab); the window bounds come from
    `orca computer get-app-state`."""
    from io import BytesIO

    from PIL import ImageGrab

    x = int(window.get("x") or 0)
    y = int(window.get("y") or 0)
    w = int(window.get("width") or 0)
    h = int(window.get("height") or 0)
    if w <= 0 or h <= 0:
        return None
    disp = os.environ.get("DISPLAY")
    im = ImageGrab.grab(bbox=(x, y, x + w, y + h), xdisplay=disp) if disp else ImageGrab.grab(bbox=(x, y, x + w, y + h))
    im = im.convert("RGB")
    buf = BytesIO()
    im.save(buf, "JPEG", quality=quality)
    return buf.getvalue(), im.width, im.height

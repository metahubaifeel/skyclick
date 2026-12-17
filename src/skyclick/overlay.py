"""Skyclick screen overlay: a click-through cursor companion + HUD capsule.

The GUI half runs in its own process (this file is also a script):

  python3 -m skyclick.overlay

It opens a transparent, always-on-top, non-focusable X11 window covering the
screen and draws:

  * a 64 px orange/white highlight ring + centre dot at the element about to
    be clicked (fade in/out ~700 ms), and
  * a small HUD capsule (bottom-left) that follows the session:
    heard -> thinking -> clicking <element> -> done.

It never takes input, focus or clicks: the window uses an RGBA visual,
accept-focus/focus-on-map are off, keep-above + skip-taskbar, and the X11
input shape is set to an empty region (GTK set_pass_through + XShape
ShapeInput empty). Commands arrive as JSON lines on stdin from the parent
client. If this process dies or GTK is unavailable, the parent keeps working
(fail-open): sending a command is a non-blocking best-effort write.
"""

from __future__ import annotations

import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time

# ---------------------------------------------------------------- parent API


class Overlay:
    """Non-blocking handle to the overlay process (fail-open)."""

    def __init__(self, enabled: bool = True, verbose: bool = True):
        self.enabled = enabled
        self.verbose = verbose
        self.proc: subprocess.Popen | None = None
        self.capture_path = os.environ.get("SKYCLICK_OVERLAY_CAPTURE") or ""

    def start(self) -> bool:
        if not self.enabled or self.proc is not None:
            return self.proc is not None
        if not os.environ.get("DISPLAY"):
            self._log("no DISPLAY; overlay disabled")
            self.enabled = False
            return False
        py = "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(
            p for p in env.get("PYTHONPATH", "").split(os.pathsep) if p
        ) + (os.pathsep if env.get("PYTHONPATH") else "") + os.pathsep.join(
            p for p in sys.path if p and os.path.isdir(p)
        )
        if self.capture_path:
            env["SKYCLICK_OVERLAY_CAPTURE"] = self.capture_path
        if os.environ.get("SKYCLICK_OVERLAY_CAPTURE_DIR"):
            env["SKYCLICK_OVERLAY_CAPTURE_DIR"] = os.environ["SKYCLICK_OVERLAY_CAPTURE_DIR"]
        try:
            self.proc = subprocess.Popen(
                [py, "-m", "skyclick.overlay"],
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                env=env,
                close_fds=True,
            )
            self._log(f"overlay started (pid {self.proc.pid})")
            return True
        except Exception as exc:  # fail-open
            self._log(f"overlay unavailable ({exc}); continuing without it")
            self.enabled = False
            self.proc = None
            return False

    def _log(self, msg: str) -> None:
        if self.verbose:
            print(f"[overlay] {msg}", flush=True)

    def send(self, payload: dict) -> None:
        if not self.enabled:
            return
        if self.proc is None:
            self.start()
        if self.proc is None or self.proc.stdin is None:
            return
        if self.proc.poll() is not None:
            # Overlay died mid-session: fail-open, never block the action.
            self.enabled = False
            return
        try:
            self.proc.stdin.write((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
            self.proc.stdin.flush()
        except Exception:
            self.enabled = False

    # convenience helpers -------------------------------------------------
    def hud(self, state: str, text: str, detail: str = "") -> None:
        self.send({"type": "hud", "state": state, "text": text, "detail": detail})

    def heard(self, text: str) -> None:
        self.hud("heard", f"听到了：{text}")

    def thinking(self) -> None:
        self.hud("thinking", "正在想…")

    def highlight(self, x: int, y: int, label: str = "") -> None:
        self.send({"type": "highlight", "x": int(x), "y": int(y), "label": label, "ms": 750})

    def done(self, text: str = "完成") -> None:
        self.hud("done", text)

    def close(self, linger: float = 1.4) -> None:
        if self.proc is None:
            return
        try:
            if linger:
                time.sleep(linger)
            self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.wait(timeout=1.5)
        except Exception:
            try:
                self.proc.terminate()
            except Exception:
                pass
        self.proc = None


# ------------------------------------------------------------------ GUI half


def _ring_pixbuf(size=160, scale=1.0):
    """Render the orange/white highlight ring + crosshair with PIL (no cairo
    bindings needed). Returns a GdkPixbuf."""
    import math
    from io import BytesIO

    from PIL import Image, ImageDraw

    ss = 4
    S = int(size * ss)
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im, "RGBA")
    c = S / 2
    u = ss  # one output pixel in supersampled units
    r = 32 * u * scale
    orange = (255, 139, 0)
    white = (255, 255, 255)

    # soft outer glow
    d.ellipse([c - r - 8 * u, c - r - 8 * u, c + r + 8 * u, c + r + 8 * u],
              outline=orange + (60,), width=int(16 * u * scale))
    # orange ring (64 px diameter at scale 1)
    d.ellipse([c - r, c - r, c + r, c + r], outline=orange + (242,), width=max(2, int(5 * u * scale)))
    # white inner ring
    r2 = 25 * u * scale
    d.ellipse([c - r2, c - r2, c + r2, c + r2], outline=white + (242,), width=max(1, int(2 * u * scale)))
    # crosshair ticks
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        d.line([c + dx * 39 * u * scale, c + dy * 39 * u * scale,
                c + dx * 52 * u * scale, c + dy * 52 * u * scale],
               fill=orange + (230,), width=max(2, int(2.5 * u * scale)))
    # centre dot
    r3 = 7.5 * u * scale
    d.ellipse([c - r3, c - r3, c + r3, c + r3], fill=orange + (242,))
    r4 = 4.2 * u * scale
    d.ellipse([c - r4, c - r4, c + r4, c + r4], fill=white + (255,))
    im = im.resize((size, size), Image.LANCZOS)
    buf = BytesIO()
    im.save(buf, "PNG")
    from gi.repository import GdkPixbuf

    loader = GdkPixbuf.PixbufLoader.new_with_type("png")
    loader.write(buf.getvalue())
    loader.close()
    return loader.get_pixbuf()


def _run_gui() -> int:
    import html
    import gi

    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk, GLib, Gtk

    capture_path = os.environ.get("SKYCLICK_OVERLAY_CAPTURE") or ""
    capture_dir = os.environ.get("SKYCLICK_OVERLAY_CAPTURE_DIR") or ""

    win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
    win.set_decorated(False)
    win.set_app_paintable(True)
    win.set_accept_focus(False)
    win.set_focus_on_map(False)
    win.set_keep_above(True)
    win.set_skip_taskbar_hint(True)
    win.set_skip_pager_hint(True)
    try:
        win.set_type_hint(Gdk.WindowTypeHint.NOTIFICATION)
    except Exception:
        pass
    screen = win.get_screen()
    visual = screen.get_rgba_visual()
    if visual is not None:
        win.set_visual(visual)
    display = Gdk.Display.get_default()
    mon = display.get_monitor(0)
    geo = mon.get_geometry()
    sw, sh = geo.width, geo.height
    win.move(0, 0)
    win.resize(sw, sh)
    win.set_default_size(sw, sh)
    win.stick()

    css = b"""
    window { background-color: transparent; }
    #hud {
      background-color: rgba(14, 16, 22, 0.80);
      border: 2px solid rgba(255, 139, 0, 0.92);
      border-radius: 27px;
      padding: 11px 22px 11px 16px;
    }
    #hud-title { color: #ffffff; font-weight: bold; font-size: 15px; }
    #hud-detail { color: rgba(255,255,255,0.72); font-size: 10px; }
    """
    provider = Gtk.CssProvider()
    provider.load_from_data(css)
    Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    fixed = Gtk.Fixed()
    win.add(fixed)

    ring_normal = _ring_pixbuf(160, 1.0)

    hud = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    hud.set_name("hud")
    dot = Gtk.Label()
    dot.set_markup('<span foreground="#ff8b00" font="18">●</span>')
    texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    title = Gtk.Label()
    title.set_name("hud-title")
    title.set_xalign(0)
    detail = Gtk.Label()
    detail.set_name("hud-detail")
    detail.set_xalign(0)
    texts.pack_start(title, False, False, 0)
    texts.pack_start(detail, False, False, 0)
    hud.pack_start(dot, False, False, 0)
    hud.pack_start(texts, False, False, 0)
    fixed.put(hud, 30, sh - 128)

    state = {"captured": 0}
    active = {}  # widget -> (t0, ms, remove_at)

    def fix_geometry():
        try:
            win.move(0, 0)
            win.resize(sw, sh)
        except Exception:
            pass
        make_click_through()
        return False

    def make_click_through():
        gdkwin = win.get_window()
        if gdkwin is None:
            return False
        try:
            gdkwin.set_pass_through(True)
        except Exception:
            pass
        try:
            from Xlib import X, display as xdisplay
            from Xlib.ext import shape

            d = xdisplay.Display()
            xw = d.create_resource_object("window", gdkwin.get_xid())
            # Empty input shape: every pointer event passes to the window below.
            xw.shape_rectangles(shape.SO.Set, shape.SK.Input, 0, 0, [], X.Unsorted)
            d.sync()
            d.close()
        except Exception:
            pass
        return False

    def tick():
        now = time.monotonic()
        for img, (t0, ms, _) in list(active.items()):
            elapsed = (now - t0) * 1000.0
            if elapsed >= ms:
                img.destroy()
                active.pop(img, None)
                continue
            # fade in 90 ms, hold, fade out last 260 ms
            if elapsed < 90:
                a = elapsed / 90.0
            elif elapsed > ms - 260:
                a = max(0.0, (ms - elapsed) / 260.0)
            else:
                a = 1.0
            img.set_opacity(a)
        return bool(active)

    def capture_async(path):
        def grab():
            try:
                from PIL import ImageGrab

                im = ImageGrab.grab(xdisplay=os.environ.get("DISPLAY"))
                im.save(path)
            except Exception:
                pass

        threading.Thread(target=grab, daemon=True).start()

    def handle(cmd: dict):
        typ = cmd.get("type")
        if typ == "hud":
            st = cmd.get("state") or "idle"
            text = cmd.get("text") or ""
            det = cmd.get("detail") or ""
            colors = {
                "heard": "#ff8b00",
                "thinking": "#9fb0ff",
                "acting": "#ff8b00",
                "done": "#5ee08a",
                "idle": "#999999",
            }
            dot.set_markup(f'<span foreground="{colors.get(st, "#ff8b00")}" font="18">●</span>')
            title.set_text(text)
            detail.set_markup(f'<span>{html.escape(det)}</span>' if det else "")
            hud.show_all()
            detail.set_visible(bool(det))
            hud.set_visible(bool(text))
            # keep capsule bottom-left
            fixed.move(hud, 30, sh - 128)
        elif typ == "highlight":
            x, y, ms = int(cmd.get("x", 0)), int(cmd.get("y", 0)), int(cmd.get("ms") or 750)
            try:
                ox, oy = win.get_window().get_origin()[-2:]
            except Exception:
                ox, oy = 0, 0
            lx, ly = x - int(ox), y - int(oy)
            img = Gtk.Image.new_from_pixbuf(ring_normal)
            img.set_halign(Gtk.Align.START)
            img.set_opacity(0.0)
            fixed.put(img, max(0, lx - 80), max(0, ly - 80))
            img.show()
            active[img] = (time.monotonic(), ms, 0)
            GLib.timeout_add(16, tick)
            state["captured"] += 1
            if capture_path:
                GLib.timeout_add(210, lambda p=capture_path: (capture_async(p), False)[1])
            if capture_dir:
                try:
                    os.makedirs(capture_dir, exist_ok=True)
                    n = state["captured"]
                    GLib.timeout_add(
                        210,
                        lambda p=os.path.join(capture_dir, f"click-{n:02d}.png"): (capture_async(p), False)[1],
                    )
                except Exception:
                    pass
        elif typ == "quit":
            Gtk.main_quit()
        return False

    def stdin_loop():
        for raw in sys.stdin:
            raw = raw.strip()
            if not raw:
                continue
            try:
                cmd = json.loads(raw)
            except Exception:
                continue
            GLib.idle_add(handle, cmd)
        GLib.idle_add(Gtk.main_quit)

    win.connect("realize", lambda *_: make_click_through())
    win.connect("map-event", lambda *_: (GLib.timeout_add(60, fix_geometry), False)[1])
    win.connect("destroy", lambda *_: Gtk.main_quit())
    win.show_all()
    hud.hide()
    GLib.timeout_add(100, fix_geometry)
    GLib.timeout_add(500, fix_geometry)

    t = threading.Thread(target=stdin_loop, daemon=True)
    t.start()
    Gtk.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(_run_gui())

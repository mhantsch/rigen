#!/usr/bin/env python3
"""Grid layout probe (rev 1.12): run the real RiviewWindow under a headless
GDK backend (GDK_BACKEND=broadway), present it, enter the grid, let GTK
allocate, and DUMP the measured widget tree so the layout can be verified
against the spec math instead of guessed at.

Run:  GDK_BACKEND=broadway python3 /tmp/grid_probe.py [n_tiles] [win_w] [win_h]
"""

import os
import sys
import time
import types

HERE = "/home/max/src/rigen"
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tests"))

import importlib.util, importlib.machinery
_loader = importlib.machinery.SourceFileLoader("riview_mod", os.path.join(HERE, "riview"))
_spec = importlib.util.spec_from_loader("riview_mod", _loader)
riview = importlib.util.module_from_spec(_spec)
_loader.exec_module(riview)  # noqa: E402  (extension-less file → explicit loader)
import test_riview as T  # noqa: E402  (the PNG generator)

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk, Gdk, GLib, Gio  # noqa: E402
# The broadway backend's first display-open attempt fails on this box
# (a cold-server race) and the second succeeds -- but the PyGObject
# overrides cache the FIRST result and would reject every window
# construction. Prime the display, then fix the cached flag:
_og = __import__("gi.overrides.Gtk", fromlist=["initialized"])
if not _og.initialized:
    _og.initialized = bool(Gtk.init_check())
assert _og.initialized, "the headless GTK display failed to open"


def build_dir(n):
    import tempfile
    d = tempfile.mkdtemp(prefix="riview-probe-")
    t0 = time.time() - 10000
    for i in range(n):
        p = os.path.join(d, f"g{i:03d}.png")
        with open(p, "wb") as f:
            f.write(T._png_bytes(64, 48))
        os.utime(p, (t0 + i, t0 + i))
    # A preview file (the rigen pipeline writes one per output):
    pv = os.path.join(d, "g119.preview.png")
    with open(pv, "wb") as f:
        f.write(T._png_bytes(64, 48))
    os.utime(pv, (t0 + n, t0 + n))
    return d


def dump(win, tag):
    print(f"--- {tag} ---")
    def sz(name, w):
        try:
            print(f"  {name}: {w.get_width()}x{w.get_height()}")
        except Exception as e:
            print(f"  {name}: err {e}")
    sz("window", win)
    sz("canvas(overlay)", win._canvas)
    sz("grid_fixed", win._grid_fixed)
    n = len(win._grid_children)
    cols, vis, tile = win._grid_geom or (0, 0, 0)
    print(f"  offset={win._grid_offset} pad={win._grid_pad} "
          f"geom=({cols} cols, {vis} vis rows, {tile} tile)  "
          f"children={n}  sel={win._grid_sel}")
    if n:
        cw, ch = win._grid_fixed.get_width(), win._grid_fixed.get_height()
        over_r = over_b = 0.0
        for i, c in enumerate(win._grid_children):
            _ok, rb = c.compute_bounds(win._grid_fixed)
            x, y, bw, bh = (rb.origin.x, rb.origin.y,
                            rb.size.width, rb.size.height)
            over_r = max(over_r, x + bw - cw)
            over_b = max(over_b, y + bh - ch)
        print(f"  realized: {n} widgets; OVERFLOW right={over_r:.1f} "
              f"bottom={over_b:.1f} (fixed {cw}x{ch})")
        mih, nah = win._grid_fixed.measure(Gtk.Orientation.HORIZONTAL, -1)[:2]
        miv, nav = win._grid_fixed.measure(Gtk.Orientation.VERTICAL, -1)[:2]
        print(f"  fixed measure: w {mih}/{nah}  h {miv}/{nav} "
              f"(must be <= canvas {win._canvas.get_width()}x"
              f"{win._canvas.get_height()})")
        sel = win._grid_sel
        if sel is not None and 0 <= sel - win._grid_offset * cols < n:
            sc = win._grid_children[sel - win._grid_offset * cols]
            _ok, sb = sc.compute_bounds(win._grid_fixed)
            sy, sh = sb.origin.y, sb.size.height
            print(f"  selection[{sel}] on-screen y={sy:.1f}..{sy + sh:.1f} "
                  f"(fixed {ch}) visible={0 <= sy and sy + sh <= ch}")
    print(f"  PiP frame visible: {win._pip_frame.get_visible()} "
          f"(must be False while the grid shows)", flush=True)
    sys.stdout.flush()


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 120
    win_w = int(sys.argv[2]) if len(sys.argv) > 2 else 1600
    win_h = int(sys.argv[3]) if len(sys.argv) > 3 else 1000
    d = build_dir(n)
    args = types.SimpleNamespace(
        mode="dir", target_abs=d, exts=set(riview.DEFAULT_EXTENSIONS.split(",")),
        stable_ms=riview.DEFAULT_STABLE_MS, max_dim=0, fit="ratio",
        fullscreen=False, cycle=False, cycle_time=riview.DEFAULT_CYCLE_S,
        poll=None, preview=True, grid=False)
    ok = Gtk.init_check()
    app = Adw.Application(application_id="com.lemonade.riview-probe",
                          flags=Gio.ApplicationFlags.NON_UNIQUE)
    win = riview._gui_classes()[2](app, args)
    win.set_default_size(win_w, win_h)
    win.present()
    win._grid_enter()
    loop = GLib.MainLoop()

    def step1():
        dump(win, "after entry (t=0.6s)")
        return False
    def step2():
        dump(win, "after settling (t=2.5s)")
        return False
    def early():
        print(f"t=0.05s: canvas={win._canvas.get_width()}x"
              f"{win._canvas.get_height()} offset={win._grid_offset} "
              f"geom={win._grid_geom} sel={win._grid_sel}", flush=True)
        return False
    GLib.timeout_add(50, early)
    GLib.timeout_add(150, early)
    GLib.timeout_add(300, early)
    GLib.timeout_add(600, step1)
    GLib.timeout_add(2500, step2)
    # The leave phase (the P6 restore check): the PiP reappears with the
    # slot's current frame.
    def do_leave():
        win._grid_leave()
        print(f"--- left: PiP frame visible={win._pip_frame.get_visible()} "
              f"(restored, P6)", flush=True)
        return False
    GLib.timeout_add(2700, do_leave)
    def dump_leave():
        dump(win, "after leave")
        done["flag"] = True
        return False
    GLib.timeout_add(2900, dump_leave)
    # A manual iteration loop: immune to the GApplication quitting out
    # from under a plain MainLoop.run() (the probe constructs the window
    # outside the normal app lifecycle).
    ctx = GLib.MainContext.default()
    done = {"flag": False}
    def finish():
        done["flag"] = True
        return False
    GLib.timeout_add(12000, finish)  # the watchdog
    deadline = time.monotonic() + 20.0
    while not done["flag"] and time.monotonic() < deadline:
        ctx.iteration(True)
    print("--- probe loop done ---", flush=True)
    print("--- main loop exited ---", flush=True)
    try:
        win._grid_teardown()
        win.destroy()
    except Exception:
        pass
    import shutil
    shutil.rmtree(d, ignore_errors=True)


main()

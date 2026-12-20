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
        cvw, cvh = win._canvas.get_width(), win._canvas.get_height()
        over_r = 0.0
        hidden = 0
        partial_t = partial_b = 0
        for i, c in enumerate(win._grid_children):
            _ok, rb = c.compute_bounds(win._grid_fixed)
            x, y, bw, bh = (rb.origin.x, rb.origin.y,
                            rb.size.width, rb.size.height)
            over_r = max(over_r, x + bw - cvw)
            if y + bh <= 0 or y >= cvh:
                hidden += 1              # a wholly hidden tile: a bug
            if y < 0:
                partial_t += 1           # clipped by the viewport top
            if y + bh > cvh:
                partial_b += 1           # … and by the bottom
        cvh = win._canvas.get_height()
        print(f"  realized: {n} widgets (fixed {cw:.0f}x{ch:.0f} — may "
              f"over-allocate, clipped; canvas {cvw:.0f}x{cvh:.0f}); "
              f"OVERFLOW right={over_r:.1f} "
              f"(must be <= 0 — the horizontal rule is exact)")
        pending = sum(1 for c in win._grid_children
                      if c.has_css_class("riview-grid-pending"))
        print(f"  pending-grey tiles: {pending} (rev 1.13/R41: the "
              f"undecoded placeholder — >0 right after entry is expected)")
        print(f"  wholly-hidden tiles: {hidden} (must be 0 — rev 1.12.1: "
              f"partial rows OK, hidden rows not realized)")
        print(f"  partial rows: top={partial_t} bottom={partial_b} "
              f"(the more-content affordance)")
        mih, nah = win._grid_fixed.measure(Gtk.Orientation.HORIZONTAL, -1)[:2]
        miv, nav = win._grid_fixed.measure(Gtk.Orientation.VERTICAL, -1)[:2]
        print(f"  fixed measure: w {mih}/{nah}  h {miv}/{nav} "
              f"(informational — the vertical minimum may exceed the "
              f"canvas when a partial bottom row is realized; it is "
              f"clipped, the canvas stays {cvw:.0f}x{cvh:.0f})")
        sel = win._grid_sel
        first = win._grid_first_row * cols
        if sel is not None and 0 <= sel - first < n:
            sc = win._grid_children[sel - first]
            _ok, sb = sc.compute_bounds(win._grid_fixed)
            sy, sh = sb.origin.y, sb.size.height
            print(f"  selection[{sel}] on-screen y={sy:.1f}..{sy + sh:.1f} "
                  f"(fixed {ch}) visible={0 <= sy and sy + sh <= ch}")
            ol = riview.GRID_OUTLINE_PX
            print(f"  selection outline fully visible: "
                  f"{sy >= ol and sy + sh <= ch - ol} "
                  f"(must be True whenever the KEYBOARD placed the view)",
                  flush=True)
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
    def step_w():
        # The rev-1.12.1 wheel: two notches UP from the entry view (the
        # newest tile's clamped-bottom view) — partial rows must appear
        # at the viewport edges. (The dump waits a tick: compute_bounds
        # reads zeroed bounds until the next allocation cycle.)
        # Rev 1.13/R41: the notch ANIMATES — the offset eases toward the
        # target over GRID_SCROLL_MS; the samples below watch it fly.
        win._grid_wheel(None, 0.0, -1.0)
        win._grid_wheel(None, 0.0, -1.0)
        print(f"  anim: target={win._grid_anim[0] if win._grid_anim else None} "
              f"offset={win._grid_offset} (start was "
              f"{win._grid_anim[1] if win._grid_anim else win._grid_offset})",
              flush=True)
        return False
    def step_anim1():
        print(f"  anim t+30ms: offset={win._grid_offset} "
              f"flying={win._grid_anim is not None}", flush=True)
        return False
    def step_anim2():
        print(f"  anim t+120ms: offset={win._grid_offset} "
              f"flying={win._grid_anim is not None}", flush=True)
        return False
    def step_anim3():
        print(f"  anim t+260ms: offset={win._grid_offset} "
              f"flying={win._grid_anim is not None} (must be settled — "
              f"GRID_SCROLL_MS elapsed)", flush=True)
        return False
    def step_w2():
        dump(win, "after 2 wheel notches up (t=0.8s, allocated)")
        return False
    def step_home():
        # The rev-1.12.1 outline rule: the keyboard-placed view keeps
        # the selection's outline unclipped — Home puts row 0's outline
        # (which paints OUTSIDE the cell) inside the canvas via the
        # outline overscroll band.
        win._grid_move_sel("home")
        return False
    def step_home2():
        dump(win, "after Home (t=0.9s, allocated)")
        # The owner's follow-up: navigating OFF the end row must NOT
        # scroll the 4 px band back — the overscroll persists.
        win._grid_move_sel("down")
        return False
    def step_down2():
        dump(win, "after Home+Down (t=1.0s — the band must persist)")
        return False
    def step2():
        dump(win, "after settling (t=2.5s)")
        return False
    def step_header():
        # R10 (rev 1.13): the grid-sourced header — the selection's name
        # and data plus the watched directory (the ladder measured for
        # real against the title widget's allocation).
        t = win.title_widget.get_title()
        s = win.title_widget.get_subtitle()
        print(f"  header: title={t!r} subtitle={s!r}", flush=True)
        win._grid_move_sel("home")   # the selection moves → the title follows
        return False
    def step_header2():
        t = win.title_widget.get_title()
        s = win.title_widget.get_subtitle()
        print(f"  header after Home: title={t!r} subtitle={s!r} "
              f"(the title must follow the selection)", flush=True)
        return False
    def step_zoom():
        # R43 (rev 1.13): Ctrl+wheel steps the tile ladder (clamped):
        before = win._grid_tile
        win._grid_ctrl_wheel(-1.0)   # wheel up = larger
        print(f"  ctrl-wheel: tile {before} -> {win._grid_tile} "
              f"geom={win._grid_geom} (must step, no wrap)", flush=True)
        win._grid_ctrl_wheel(1.0)    # back down
        print(f"  ctrl-wheel back: tile={win._grid_tile}", flush=True)
        return False
    def step_menu():
        # R42 (rev 1.13): the real popover under the headless display —
        # the grid menu opens at the pointer, rows exist, Esc-equivalent
        # closes it.
        items = riview.menu_items_grid(fullscreen=win.fullscreen_mode,
                                       preview_mode=win.preview_mode,
                                       pip_visible=win._grid_pip_visible)
        win._menu_open(items, 120, 120)
        pop = win._menu_popover
        visible = pop.get_visible() if pop is not None else False
        rows = 0
        if pop is not None:
            child = pop.get_child()
            rows = len([c for c in child]) if child is not None else 0
        print(f"  menu: popped={visible} rows={rows} "
              f"labels={[i[1] for i in items]}", flush=True)
        win._menu_close()
        return False
    def step_menu2():
        pop = win._menu_popover
        print(f"  menu closed: popover={pop is None}", flush=True)
        return False
    def step_hint():
        # R44 (rev 1.13): the startup hint — the R30 slot and lifetime.
        win._show_startup_hint()
        txt = win._feedback_label.get_text()
        vis = win._feedback_label.get_visible()
        print(f"  hint: text={txt!r} visible={vis} "
              f"(must be {riview.HINT_TEXT!r}/True)", flush=True)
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
    GLib.timeout_add(700, step_w)
    GLib.timeout_add(730, step_anim1)
    GLib.timeout_add(820, step_anim2)
    GLib.timeout_add(960, step_anim3)
    GLib.timeout_add(1000, step_w2)
    GLib.timeout_add(1100, step_home)
    GLib.timeout_add(1200, step_home2)
    GLib.timeout_add(1300, step_down2)
    GLib.timeout_add(2500, step2)
    GLib.timeout_add(2600, step_header)
    GLib.timeout_add(2700, step_header2)
    GLib.timeout_add(2800, step_zoom)
    GLib.timeout_add(3000, step_menu)
    GLib.timeout_add(3200, step_menu2)
    GLib.timeout_add(3400, step_hint)
    # The leave phase (the P6 restore check): the PiP reappears with the
    # slot's current frame.
    def do_leave():
        win._grid_leave()
        print(f"--- left: PiP frame visible={win._pip_frame.get_visible()} "
              f"(restored, P6)", flush=True)
        return False
    GLib.timeout_add(3600, do_leave)
    def dump_leave():
        dump(win, "after leave")
        done["flag"] = True
        return False
    GLib.timeout_add(3800, dump_leave)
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

#!/usr/bin/env python3
"""Lattice layout probe (rev 1.15): run the real RiviewWindow under a
headless GDK backend (GDK_BACKEND=broadway), index the matrix, enter the
GRID VIEW (§5.17), drive the navigation/stack/transpose/overlay keys, and
dump the measured state so the lattice can be verified against the spec
instead of guessed at.

Run:  GDK_BACKEND=broadway python3 tests/lattice_layout_probe.py
"""

import os
import sys
import time
import types

HERE = "/home/max/src/rigen"
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "tests"))

import importlib.util, importlib.machinery
_loader = importlib.machinery.SourceFileLoader(
    "riview_mod", os.path.join(HERE, "riview"))
_spec = importlib.util.spec_from_loader("riview_mod", _loader)
riview = importlib.util.module_from_spec(_spec)
_loader.exec_module(riview)
import test_riview as T

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk, Gdk, GLib, Gio
_og = __import__("gi.overrides.Gtk", fromlist=["initialized"])
if not _og.initialized:
    _og.initialized = bool(Gtk.init_check())
assert _og.initialized, "the headless GTK display failed to open"


def build_dir():
    """A 3-model × 2-prompt matrix with a HOLE at (cat, zimg) and a
    STACK of 2 at (fox, krea) — the krea_0 batch."""
    import tempfile
    d = tempfile.mkdtemp(prefix="riview-lattice-probe-")
    t0 = time.time() - 10000

    def png(name, prompt, model, mt):
        # A REAL decodable PNG with the metadata chunk (sig + IHDR +
        # tEXt + IDAT + IEND — _pc_png alone has no IDAT and pixbuf
        # refuses it).
        val = f"{prompt}\nSteps: 8, Model: {model}, Seed: 42"
        p = os.path.join(d, name)
        base = T._png_bytes(64, 48)
        ihdr_end = 8 + 25
        txt = T._pc_chunk(b"tEXt", b"parameters\x00" + val.encode())
        with open(p, "wb") as f:
            f.write(base[:ihdr_end] + txt + base[ihdr_end:])
        os.utime(p, (mt, mt))
        return p

    paths = {}
    paths["a"] = png("krea_0_0.png", "a fox", "krea.safetensors", t0)
    paths["b"] = png("krea_0_1.png", "a fox", "krea.safetensors", t0 + 1)
    paths["c"] = png("zomg_0_0.png", "a fox", "zomg.safetensors", t0 + 2)
    paths["e"] = png("krea_1_0.png", "a cat", "krea.safetensors", t0 + 3)
    # the hole: no (cat, zimg), no (cat, zomg)
    paths["g"] = png("zimg_0_0.png", "a fox", "zimg.safetensors", t0 + 4)
    return d, paths


def dump(win, tag):
    print(f"--- {tag} ---", flush=True)
    matrix = win._mstate.matrix
    print(f"  matrix: prompts={matrix[0]} models={matrix[1]} "
          f"cells={len(matrix[2])}", flush=True)
    print(f"  active={win._lattice_active} sel={win._lattice_sel} "
          f"geom={win._lattice_geom[:3]} off={win._lattice_off} "
          f"children={len(win._lattice_children)} "
          f"shown_map={ {k: os.path.basename(v) for k, v in win._lattice_shown.items()} }",
          flush=True)
    empties = sum(1 for c in win._lattice_children
                  if c.has_css_class("riview-lattice-empty"))
    print(f"  empty cells: {empties} (2 expected: (cat, zomg) and "
          f"(cat, zimg) — the probe's hole)", flush=True)
    sel_cell = riview.lattice_cell_at(matrix, win._lattice_transposed,
                                      *win._lattice_sel)
    t = win.title_widget.get_title()
    s = win.title_widget.get_subtitle()
    print(f"  header: title={t!r} subtitle={s!r} "
          f"(the selection's cell: {sel_cell})", flush=True)
    sys.stdout.flush()


def main():
    d, paths = build_dir()
    args = types.SimpleNamespace(
        mode="dir", target_abs=d,
        exts=set(riview.DEFAULT_EXTENSIONS.split(",")),
        stable_ms=riview.DEFAULT_STABLE_MS, max_dim=0, fit="ratio",
        fullscreen=False, cycle=False, cycle_time=riview.DEFAULT_CYCLE_S,
        poll=None, preview=True, grid=False)
    app = Adw.Application(application_id="com.lemonade.riview-lprobe",
                          flags=Gio.ApplicationFlags.NON_UNIQUE)
    win = riview._gui_classes()[2](app, args)
    win.set_default_size(1600, 1000)
    win.present()
    win.on_rescan()

    def gkey(kv, state=0):
        return win._on_key(None, kv, 0, state)

    def step_index():
        # Drive the idle slices until the matrix is ready:
        while win._mstate.pending:
            win._matrix_slice()
        print(f"indexed: ready={win._mstate.ready} "
              f"pending={len(win._mstate.pending)}", flush=True)
        return False

    def step_enter():
        gkey(Gdk.KEY_g)                    # g: enter the grid view
        print(f"g pressed: active={win._lattice_active} "
              f"sel={win._lattice_sel}", flush=True)
        return False

    def step_dump1():
        dump(win, "after entry (g)")
        return False

    def step_nav():
        gkey(Gdk.KEY_Right)                # → (fox, zomg)
        gkey(Gdk.KEY_Down)                 # → the (cat, zomg) HOLE
        print(f"nav: sel={win._lattice_sel} (the hole expected at "
              f"(col 1, row 1))", flush=True)
        gkey(Gdk.KEY_Right, int(Gdk.ModifierType.SHIFT_MASK))
        print(f"shift+right from the hole: sel={win._lattice_sel} "
              f"(no member right → the silent no-op)", flush=True)
        gkey(Gdk.KEY_Left)                 # → (cat, krea)
        print(f"left: sel={win._lattice_sel}", flush=True)
        return False

    def step_info():
        gkey(Gdk.KEY_i)                    # the position overlay
        print(f"i: overlay={win._lattice_info_visible} "
              f"text={win._lattice_info_label.get_text()!r}", flush=True)
        gkey(Gdk.KEY_i)
        return False

    def step_stack():
        gkey(Gdk.KEY_Home,
             int(Gdk.ModifierType.CONTROL_MASK))   # the top-left corner
        gkey(Gdk.KEY_b)                    # cycle the (fox, krea) stack
        cell = riview.lattice_cell_at(win._mstate.matrix,
                                      win._lattice_transposed,
                                      *win._lattice_sel)
        print(f"b: cell={cell} shown_map="
              f"{ {k: os.path.basename(v) for k, v in win._lattice_shown.items()} } "
              f"(the stack pinned to its 1st image)", flush=True)
        gkey(Gdk.KEY_n)                    # follow newest again
        print(f"n: shown_map empty={not win._lattice_shown} "
              f"(the follow re-armed)", flush=True)
        return False

    def step_transpose():
        gkey(Gdk.KEY_x)
        print(f"x: transposed={win._lattice_transposed} "
              f"sel={win._lattice_sel} (the cell kept)", flush=True)
        gkey(Gdk.KEY_x)
        print(f"x back: transposed={win._lattice_transposed}", flush=True)
        return False

    def step_enter_accept():
        gkey(Gdk.KEY_Return)               # accept: display the shown image
        print(f"Enter: active={win._lattice_active} "
              f"pinned={os.path.basename(win.pinned_path) if win.pinned_path else None} "
              f"(the lattice left, the shown image displayed)", flush=True)
        return False

    def step_reenter():
        gkey(Gdk.KEY_g)                    # re-enter
        cell = riview.lattice_cell_at(win._mstate.matrix,
                                      win._lattice_transposed,
                                      *win._lattice_sel)
        print(f"re-enter: sel={win._lattice_sel} cell={cell} "
              f"shown_map={ {k: os.path.basename(v) for k, v in win._lattice_shown.items()} } "
              f"(the entry cell pinned to the opened image)", flush=True)
        gkey(Gdk.KEY_Escape)               # revert
        snap = (os.path.basename(win.snapshot.path)
                if win.snapshot else "(none yet — the decode pending)")
        print(f"Esc: active={win._lattice_active} "
              f"displayed={snap}", flush=True)
        return False

    def step_menu():
        items = riview.menu_items_lattice(
            fullscreen=win.fullscreen_mode,
            info_visible=win._lattice_info_visible,
            has_cells=bool(win._mstate.matrix and win._mstate.matrix[2]),
            sel_has_image=win._lattice_sel_has_image())
        win._menu_open(items, 120, 120)
        pop = win._menu_popover
        rows = 0
        if pop is not None:
            child = pop.get_child()
            rows = len([c for c in child]) if child is not None else 0
        print(f"  menu: rows={rows} labels={[i[1] for i in items]}", flush=True)
        win._menu_close()
        return False

    def step_done():
        print("PROBE DONE — a full stderr scan follows at the shell",
              flush=True)
        GLib.idle_add(lambda: (_ for _ in ()).throw(SystemExit(0)))
        return False

    GLib.timeout_add(600, step_index)
    GLib.timeout_add(700, step_enter)
    GLib.timeout_add(900, step_dump1)
    GLib.timeout_add(1000, step_nav)
    GLib.timeout_add(1100, step_info)
    GLib.timeout_add(1200, step_stack)
    GLib.timeout_add(1300, step_transpose)
    GLib.timeout_add(1400, step_enter_accept)
    GLib.timeout_add(1500, step_reenter)
    GLib.timeout_add(1600, step_menu)
    GLib.timeout_add(1800, step_done)
    try:
        loop = GLib.MainLoop()
        loop.run()
    except SystemExit:
        pass
    print("probe main exited", flush=True)


if __name__ == "__main__":
    main()

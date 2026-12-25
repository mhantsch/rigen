#!/usr/bin/env python3
"""Lattice arrangement & hold probe (rev 1.17): run the real
RiviewWindow under a headless GDK backend (GDK_BACKEND=broadway), index
the matrix, enter the GRID VIEW, and drive the new R64/R64 keys —
`d`/`Shift+D` (the arrangement), `Ctrl+S`/`s`/`S` (the hold), their
interplay with `b`/`Enter`/`i`/the menu — dumping the measured state.

Run:  GDK_BACKEND=broadway python3 tests/lattice_arrangement_probe.py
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
    """3 models × 2 prompts; (fox, krea) has a 2-stack, (cat, zimg) is
    a hole."""
    import tempfile
    d = tempfile.mkdtemp(prefix="riview-arr-probe-")
    t0 = time.time() - 10000

    def png(name, prompt, model, mt):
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
    paths["f"] = png("krea_1_1.png", "a cat", "krea.safetensors", t0 + 4)
    paths["g"] = png("zimg_0_0.png", "a fox", "zimg.safetensors", t0 + 5)
    return d, paths


def shown_map(win):
    return {riview.lattice_cell_at(win._mstate.matrix,
                                   win._lattice_transposed, c, r,
                                   win._lattice_arr):
            (os.path.basename(win._lattice_open_path(
                riview.lattice_cell_at(win._mstate.matrix,
                                       win._lattice_transposed, c, r,
                                       win._lattice_arr),
                riview.lattice_members(win._mstate.matrix,
                                       riview.lattice_cell_at(
                                           win._mstate.matrix,
                                           win._lattice_transposed,
                                           c, r, win._lattice_arr),
                                       win._lattice_arr)))
             if riview.lattice_members(
                 win._mstate.matrix,
                 riview.lattice_cell_at(win._mstate.matrix,
                                        win._lattice_transposed,
                                        c, r, win._lattice_arr),
                 win._lattice_arr) else "HOLE")
            for c in range(win._lattice_geom[0])
            for r in range(win._lattice_geom[1])}


def dump(win, tag):
    print(f"--- {tag} ---", flush=True)
    matrix = win._mstate.matrix
    print(f"  arr={win._lattice_arr} transposed={win._lattice_transposed} "
          f"held={win._lattice_held} sel={win._lattice_sel} "
          f"geom={win._lattice_geom[:2]}", flush=True)
    cells_n = win._lattice_geom[0] * win._lattice_geom[1]
    if cells_n <= 30:
        sm = shown_map(win)
        print(f"  shown: {sm}", flush=True)
    else:
        # A big real-directory lattice: the selection's row only.
        cell = riview.lattice_cell_at(matrix, win._lattice_transposed,
                                      *win._lattice_sel, win._lattice_arr)
        lst = riview.lattice_members(matrix, cell, win._lattice_arr)
        shown = win._lattice_open_path(cell, lst) if lst else None
        print(f"  selection: cell={cell} "
              f"shown={os.path.basename(shown) if shown else 'HOLE'} "
              f"members={len(lst) if lst else 0}", flush=True)
    print(f"  header: {win.title_widget.get_title()!r}", flush=True)
    sys.stdout.flush()


def main():
    real_dir = len(sys.argv) > 1
    if real_dir:
        d = sys.argv[1]
        paths = None
        print(f"probe on the REAL directory: {d}", flush=True)
    else:
        d, paths = build_dir()
    args = types.SimpleNamespace(
        mode="dir", target_abs=d,
        exts=set(riview.DEFAULT_EXTENSIONS.split(",")),
        stable_ms=riview.DEFAULT_STABLE_MS, max_dim=0, fit="ratio",
        fullscreen=False, cycle=False, cycle_time=riview.DEFAULT_CYCLE_S,
        poll=None, preview=True, grid=False)
    app = Adw.Application(application_id="com.lemonade.riview-aprobe",
                          flags=Gio.ApplicationFlags.NON_UNIQUE)
    win = riview._gui_classes()[2](app, args)
    win.set_default_size(1400, 900)
    win.present()
    win.on_rescan()

    def gkey(kv, state=0):
        return win._on_key(None, kv, 0, state)

    def step_index():
        while win._mstate.pending:
            win._matrix_slice()
        print(f"indexed: ready={win._mstate.ready}", flush=True)
        return False

    def step_enter():
        if paths is not None:
            snap_path = paths["b"]
        else:
            # The real directory: the g-entry lands on the newest
            # member's cell — snap that image, then mirror the owner's
            # sequence (one `Left`, then `d`).
            newest = max(
                (lst[-1] for lst in win._mstate.matrix[2].values() if lst),
                key=lambda p: (os.path.getmtime(p), p))
            snap_path = newest
        win.snapshot = riview.Snapshot(snap_path,
                                       os.stat(snap_path).st_mtime_ns,
                                       os.path.getsize(snap_path), 64, 48)
        win._dims = (64, 48)
        gkey(Gdk.KEY_g)
        if paths is None:
            gkey(Gdk.KEY_Left)             # the owner's sequence
            cell = riview.lattice_cell_at(
                win._mstate.matrix, win._lattice_transposed,
                *win._lattice_sel, win._lattice_arr)
            lst = riview.lattice_members(win._mstate.matrix, cell,
                                         win._lattice_arr)
            print(f"g+Left: sel={win._lattice_sel} cell={cell} "
                  f"shown={os.path.basename(win._lattice_open_path(cell, lst))}",
                  flush=True)
            return False
        print(f"g: active={win._lattice_active} sel={win._lattice_sel} "
              f"(the (fox, krea) cell expected)", flush=True)
        return False

    def step_arrange():
        if paths is None:
            # The real-directory pass: `d` must keep the EXACT
            # combination on the selected cell (the owner's find).
            cell0 = riview.lattice_cell_at(
                win._mstate.matrix, win._lattice_transposed,
                *win._lattice_sel, win._lattice_arr)
            lst0 = riview.lattice_members(win._mstate.matrix, cell0,
                                          win._lattice_arr)
            shown0 = win._lattice_open_path(cell0, lst0)
            gkey(Gdk.KEY_d)
            cell1 = riview.lattice_cell_at(
                win._mstate.matrix, win._lattice_transposed,
                *win._lattice_sel, win._lattice_arr)
            lst1 = riview.lattice_members(win._mstate.matrix, cell1,
                                          win._lattice_arr)
            shown1 = win._lattice_open_path(cell1, lst1)
            print(f"d: pre-show={os.path.basename(shown0)} "
                  f"post-show={os.path.basename(shown1)} "
                  f"held-combination={shown0 == shown1} "
                  f"(True expected)", flush=True)
            gkey(Gdk.KEY_d)
            gkey(Gdk.KEY_d)
            cell3 = riview.lattice_cell_at(
                win._mstate.matrix, win._lattice_transposed,
                *win._lattice_sel, win._lattice_arr)
            lst3 = riview.lattice_members(win._mstate.matrix, cell3,
                                          win._lattice_arr)
            shown3 = win._lattice_open_path(cell3, lst3)
            print(f"d d d (wrapped): post-show={os.path.basename(shown3)} "
                  f"held-combination={shown0 == shown3} "
                  f"(True expected)", flush=True)
            # The hold carry (the owner's amendment): sync, then d —
            # the shown image must not change and the hold must carry
            # (re-anchored along the new stack dimension).
            gkey(Gdk.KEY_s, int(Gdk.ModifierType.CONTROL_MASK))
            held0 = win._lattice_held
            gkey(Gdk.KEY_d)
            cellh = riview.lattice_cell_at(
                win._mstate.matrix, win._lattice_transposed,
                *win._lattice_sel, win._lattice_arr)
            lsth = riview.lattice_members(win._mstate.matrix, cellh,
                                          win._lattice_arr)
            shownh = win._lattice_open_path(cellh, lsth)
            print(f"Ctrl+S + d: held {held0} -> {win._lattice_held} "
                  f"shown={os.path.basename(shownh) if shownh else 'HOLE'} "
                  f"(the same image expected)", flush=True)
            gkey(Gdk.KEY_N, int(Gdk.ModifierType.SHIFT_MASK))
            return False
        gkey(Gdk.KEY_d)                    # → stack = model
        dump(win, "after d (stack = model; rows = prompts, "
                  "cols = image index)")
        gkey(Gdk.KEY_d)                    # → stack = prompt
        dump(win, "after d (stack = prompt; rows = image index, "
                  "cols = models)")
        gkey(Gdk.KEY_d)                    # → wraps to image
        dump(win, "after d (wrapped to stack = image)")
        gkey(Gdk.KEY_D)                    # backwards → prompt
        gkey(Gdk.KEY_D)                    # backwards → model
        dump(win, "after D D (back at stack = model)")
        return False

    def step_selection_survives():
        # The selection survived the switches via the triple: it should
        # still be the (fox, k) cell holding b (k=1):
        cell = riview.lattice_cell_at(win._mstate.matrix,
                                      win._lattice_transposed,
                                      *win._lattice_sel, win._lattice_arr)
        print(f"  selection cell: {cell} (the shown member's triple "
              f"mapped through — after the resets it tracks what the "
              f"landed cell shows)", flush=True)
        return False

    def step_hold():
        win._lattice_slideshow = False     # keep the probe deterministic
        win._lattice_cycle.clear()
        gkey(Gdk.KEY_s, int(Gdk.ModifierType.CONTROL_MASK))   # Ctrl+S sync
        print(f"Ctrl+S: held={win._lattice_held} "
              f"slideshow={win._lattice_slideshow} "
              f"feedback={win._feedback_label.get_text()!r} (silent expected)",
              flush=True)
        dump(win, "after Ctrl+S (every cell at the held coordinate)")
        gkey(Gdk.KEY_S)                    # step newer (the models axis)
        print(f"S: held={win._lattice_held}", flush=True)
        gkey(Gdk.KEY_s)                    # step older
        gkey(Gdk.KEY_s)                    # clamped at 0
        print(f"s s: held={win._lattice_held} (0 expected)", flush=True)
        return False

    def step_hold_release():
        gkey(Gdk.KEY_b)                    # release + step from shown
        cell = riview.lattice_cell_at(win._mstate.matrix,
                                      win._lattice_transposed,
                                      *win._lattice_sel, win._lattice_arr)
        print(f"b: held={win._lattice_held} shown="
              f"{ {k: os.path.basename(v) for k, v in win._lattice_shown.items()} } "
              f"(the hold released, the cell pinned)", flush=True)
        gkey(Gdk.KEY_n)                    # follow newest again
        print(f"n: shown_map empty={not win._lattice_shown}", flush=True)
        return False

    def step_hold_enter():
        gkey(Gdk.KEY_s, int(Gdk.ModifierType.CONTROL_MASK))   # hold again
        gkey(Gdk.KEY_Return)               # Enter opens WHAT YOU SEE
        print(f"Enter under hold: active={win._lattice_active} "
              f"pinned={os.path.basename(win.pinned_path) if win.pinned_path else None} "
              f"(the held-coordinate image expected)", flush=True)
        return False

    def step_reenter_persisted():
        if paths is not None:
            snap_path = paths["a"]
        else:
            snap_path = max(
                (lst[-1] for lst in win._mstate.matrix[2].values() if lst),
                key=lambda p: (os.path.getmtime(p), p))
        win.snapshot = riview.Snapshot(snap_path,
                                       os.stat(snap_path).st_mtime_ns,
                                       os.path.getsize(snap_path), 64, 48)
        win._dims = (64, 48)
        gkey(Gdk.KEY_g)
        print(f"re-enter: arr={win._lattice_arr} (session-persistent)",
              flush=True)
        gkey(Gdk.KEY_D)
        print(f"D: arr={win._lattice_arr}", flush=True)
        return False

    def step_i_overlay():
        gkey(Gdk.KEY_i)
        print(f"i: {win._lattice_info_label.get_text()!r}", flush=True)
        gkey(Gdk.KEY_i)
        return False

    def step_sticky_delete():
        if paths is None:
            return False                   # never delete in a real dir
        os.unlink(paths["c"])              # the (fox, zomg) image
        win.on_rescan()
        while win._mstate.pending:
            win._matrix_slice()
        dump(win, "after deleting zomg's only image (the column lingers)")
        gkey(Gdk.KEY_Escape)
        win.snapshot = riview.Snapshot(paths["a"],
                                       os.stat(paths["a"]).st_mtime_ns,
                                       os.path.getsize(paths["a"]), 64, 48)
        win._dims = (64, 48)
        gkey(Gdk.KEY_g)
        dump(win, "after re-entry (the prune: zomg's column gone)")
        gkey(Gdk.KEY_Escape)
        return False

    def step_menu():
        items = riview.menu_items_lattice(
            fullscreen=win.fullscreen_mode,
            info_visible=win._lattice_info_visible,
            has_cells=bool(win._mstate.matrix and win._mstate.matrix[2]),
            sel_has_image=win._lattice_sel_has_image(),
            held=win._lattice_held is not None)
        print(f"  menu: {[i[1] for i in items]}", flush=True)
        return False

    def step_done():
        print("PROBE DONE — a full stderr scan follows at the shell",
              flush=True)
        GLib.idle_add(lambda: (_ for _ in ()).throw(SystemExit(0)))
        return False

    GLib.timeout_add(600, step_index)
    GLib.timeout_add(700, step_enter)
    GLib.timeout_add(900, step_arrange)
    GLib.timeout_add(1100, step_selection_survives)
    GLib.timeout_add(1200, step_hold)
    GLib.timeout_add(1500, step_hold_release)
    GLib.timeout_add(1700, step_hold_enter)
    GLib.timeout_add(1900, step_reenter_persisted)
    GLib.timeout_add(2100, step_i_overlay)
    GLib.timeout_add(2300, step_sticky_delete)
    GLib.timeout_add(2600, step_menu)
    GLib.timeout_add(2800, step_done)
    try:
        loop = GLib.MainLoop()
        loop.run()
    except SystemExit:
        pass
    print("probe main exited", flush=True)


if __name__ == "__main__":
    main()

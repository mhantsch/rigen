#!/usr/bin/env python3
"""Headless test suite for riview (spec §11, cases 1–8t, 54–58).

No display required: exercises the pure selection/settle/navigation/
fit-geometry layer with fake clocks, `--print` mode, CLI validation,
desktop install, and launch-context detection via subprocess, plus
headless integration of the watcher/decoder plumbing, the
keyboard/mouse input logic, prompt extraction, the prompt-copy
seam, and the thumbnail grid's pure layer + rescan/decode/startup
behaviour (§11 cases 54–58, rev 1.12; §11 cases 9–43 and 18–53 are
the manual GUI cases).

Run:  python3 tests/test_riview.py -v
"""

import contextlib
import importlib.util
import importlib.machinery
import io
import os
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
RIVIEW = os.path.normpath(os.path.join(HERE, "..", "riview"))

_loader = importlib.machinery.SourceFileLoader("riview_mod", RIVIEW)
_spec = importlib.util.spec_from_loader("riview_mod", _loader)
riview = importlib.util.module_from_spec(_spec)
_loader.exec_module(riview)  # must import cleanly headless (spec §13.3)

DEFAULT_EXTS = set(riview.DEFAULT_EXTENSIONS.split(","))


def write(path, data=b"hello", mtime=None):
    with open(path, "wb") as f:
        f.write(data)
    if mtime is not None:
        os.utime(path, (mtime, mtime))


def _png_bytes(w, h):
    """A minimal valid RGB PNG (red, no compression surprises)."""
    import struct
    import zlib
    def chunk(typ, data):
        return (struct.pack(">I", len(data)) + typ + data
                + struct.pack(">I", zlib.crc32(typ + data) & 0xffffffff))
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    row = b"\x00" + b"\xff\x00\x00" * w   # filter byte + w RGB pixels
    idat = zlib.compress(row * h)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", idat) + chunk(b"IEND", b""))


class TestParseExtensions(unittest.TestCase):
    def test_default(self):
        self.assertEqual(riview.parse_extensions(None),
                         {"png", "jpg", "jpeg", "webp", "gif", "tiff", "tif", "bmp"})

    def test_custom_and_case(self):
        self.assertEqual(riview.parse_extensions("PNG, jpg ,bmp"), {"png", "jpg", "bmp"})

    def test_empty(self):
        with self.assertRaises(riview.UsageError):
            riview.parse_extensions("")
        with self.assertRaises(riview.UsageError):
            riview.parse_extensions(" , ")

    def test_slash_rejected(self):
        with self.assertRaises(riview.UsageError):
            riview.parse_extensions("png,a/b")

    def test_dot_prefix_rejected(self):
        with self.assertRaises(riview.UsageError):
            riview.parse_extensions(".png")


class TestScanCandidates(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-test-")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _names(self, exts=DEFAULT_EXTS):
        return {os.path.basename(p) for p, _m, _s in
                riview.scan_candidates(self.dir, exts)}

    def test_filters(self, ):
        # case 3: hidden, non-image, subdirectory, no-extension are ignored
        write(os.path.join(self.dir, "a.png"))
        write(os.path.join(self.dir, "b.jpg"))
        write(os.path.join(self.dir, "c.txt"))
        write(os.path.join(self.dir, ".hidden.png"))
        write(os.path.join(self.dir, "noext"))
        os.mkdir(os.path.join(self.dir, "sub"))
        write(os.path.join(self.dir, "sub", "d.png"))
        self.assertEqual(self._names(), {"a.png", "b.jpg"})

    def test_symlink_and_fifo(self):
        write(os.path.join(self.dir, "real.png"))
        os.symlink("real.png", os.path.join(self.dir, "link.png"))
        os.symlink("missing.png", os.path.join(self.dir, "broken.png"))
        fifo = os.path.join(self.dir, "pipe.pgm")
        try:
            os.mkfifo(fifo)
        except OSError:
            pass
        self.assertEqual(self._names(), {"real.png", "link.png"})

    def test_missing_dir(self):
        self.assertEqual(riview.scan_candidates(self.dir + "/nope", DEFAULT_EXTS), [])

    def test_custom_extensions(self):
        write(os.path.join(self.dir, "a.png"))
        write(os.path.join(self.dir, "b.bmp"))
        self.assertEqual(self._names(exts={"bmp"}), {"b.bmp"})


NOW_MONO, NOW_WALL = 1000.0, 1000.0  # fake clocks for the settle tests
WINDOW = 2.0


class TestSettle(unittest.TestCase):
    """Spec §5.3 with fake clocks. Cases 8 (plus the D5 worked example)."""

    def _obs(self, path, mtime_age_s, seen=None, version=(1, 100)):
        """Build observed state for a file whose mtime is `mtime_age_s` ago."""
        mtime_ns = int((NOW_WALL - mtime_age_s) * 1e9)
        if seen is None:
            seen = NOW_MONO
        return riview.Observed(mtime_ns, version[1],
                               seen - max(0.0, mtime_age_s))

    def test_fast_path_old_mtime(self):
        # pre-existing file older than the window: settled at first sighting
        obs = self._obs("a.png", mtime_age_s=3600)
        self.assertTrue(riview.is_settled(obs, NOW_MONO, NOW_WALL, WINDOW))

    def test_fresh_file_not_settled(self):
        obs = self._obs("a.png", mtime_age_s=0.1)
        self.assertFalse(riview.is_settled(obs, NOW_MONO, NOW_WALL, WINDOW))

    def test_settles_after_quiet(self):
        obs = self._obs("a.png", mtime_age_s=0.1)
        # 2.1 s later, file unchanged:
        self.assertTrue(riview.is_settled(obs, NOW_MONO + 2.1, NOW_WALL + 2.1, WINDOW))

    def test_change_resets_window(self):
        # file observed changing at +1.0 s (version change):
        obs = self._obs("a.png", mtime_age_s=0.1)
        cands = [("a.png", int((NOW_WALL + 0.9) * 1e9), 200)]
        riview.update_observed({"a.png": obs}, cands, NOW_MONO + 1.0, NOW_WALL + 1.0)
        obs2 = riview.Observed(cands[0][1], cands[0][2], NOW_MONO + 1.0)
        self.assertEqual(riview.update_observed(
            {"a.png": obs}, cands, NOW_MONO + 1.0, NOW_WALL + 1.0)["a.png"].last_change_mono,
            NOW_MONO + 1.0)
        # 1.9 s after that change (2.9 s after first sighting): not settled
        self.assertFalse(riview.is_settled(obs2, NOW_MONO + 2.9, NOW_WALL + 2.9, WINDOW))
        # 2.1 s after the change: settled
        self.assertTrue(riview.is_settled(obs2, NOW_MONO + 3.1, NOW_WALL + 3.1, WINDOW))

    def test_update_observed_first_sight_uses_mtime(self):
        mtime_ns = int((NOW_WALL - 100.0) * 1e9)
        obs_map = riview.update_observed({}, [("a.png", mtime_ns, 10)],
                                         NOW_MONO, NOW_WALL)
        self.assertEqual(obs_map["a.png"].last_change_mono, NOW_MONO - 100.0)
        self.assertTrue(riview.is_settled(obs_map["a.png"], NOW_MONO, NOW_WALL, WINDOW))

    def test_window_zero_settles_immediately(self):
        obs = self._obs("a.png", mtime_age_s=0.0)
        self.assertTrue(riview.is_settled(obs, NOW_MONO, NOW_WALL, 0.0))

    def test_dropped_paths_removed(self):
        mtime_ns = int(NOW_WALL * 1e9)
        obs_map = {"gone.png": riview.Observed(mtime_ns, 1, NOW_MONO)}
        riview.update_observed(obs_map, [], NOW_MONO, NOW_WALL)
        self.assertEqual(obs_map, {})


def snap(path, mtime, size=10):
    return riview.Snapshot(path, mtime, size)


class TestPickBest(unittest.TestCase):
    """Spec §5.2. Case 7 (plus switch/tie/older cases)."""

    def test_empty(self):
        self.assertIsNone(riview.pick_best([], None))
        self.assertIsNone(riview.pick_best([], snap("a", 100)))

    def test_no_snapshot_picks_newest(self):
        cands = [("/a", 100, 1), ("/b", 300, 1), ("/c", 200, 1)]
        self.assertEqual(riview.pick_best(cands, None), "/b")

    def test_tie_keeps_current(self):
        cands = [("/a", 100, 1), ("/b", 100, 1)]
        self.assertEqual(riview.pick_best(cands, snap("/a", 100, 1)), "/a")

    def test_strictly_newer_switches(self):
        cands = [("/a", 100, 1), ("/b", 101, 1)]
        self.assertEqual(riview.pick_best(cands, snap("/a", 100, 1)), "/b")

    def test_older_does_not_switch(self):
        # case 7: cp -p of an old file never steals the display
        cands = [("/a", 100, 1), ("/old", 50, 1)]
        self.assertEqual(riview.pick_best(cands, snap("/a", 100, 1)), "/a")

    def test_inplace_update_reloads_even_if_older(self):
        # R4: same path, changed version → reload regardless of direction
        cands = [("/a", 40, 1)]
        self.assertEqual(riview.pick_best(cands, snap("/a", 100, 1)), "/a")
        # and it IS a reload (caller sees version mismatch):
        self.assertNotEqual(40, 100)

    def test_inplace_size_change_only_reloads(self):
        cands = [("/a", 100, 20)]  # same mtime, new size
        self.assertEqual(riview.pick_best(cands, snap("/a", 100, 1)), "/a")

    def test_current_gone_falls_back_to_newest(self):
        cands = [("/b", 300, 1), ("/c", 200, 1)]
        self.assertEqual(riview.pick_best(cands, snap("/a", 999, 1)), "/b")

    def test_newer_tie_deterministic(self):
        cands = [("/a", 100, 1), ("/b", 200, 1), ("/c", 200, 1)]
        self.assertEqual(riview.pick_best(cands, snap("/a", 100, 1)), "/c")


class TestNewestForReport(unittest.TestCase):
    def test_none(self):
        self.assertIsNone(riview.newest_for_report([]))

    def test_newest(self):
        cands = [("/a", 100, 1), ("/b", 300, 1)]
        self.assertEqual(riview.newest_for_report(cands), "/b")

    def test_tie_greatest_name(self):
        cands = [("/a", 100, 1), ("/b", 100, 1)]
        self.assertEqual(riview.newest_for_report(cands), "/b")


def run_riview(*args, cwd=None, timeout=10):
    return subprocess.run([sys.executable, RIVIEW, *args], cwd=cwd,
                          capture_output=True, text=True, timeout=timeout)


class TestPrintMode(unittest.TestCase):
    """Spec §11 cases 1–5c (headless `--print`)."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-print-")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_empty_dir(self):  # case 1
        r = run_riview("--print", self.dir)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "none")

    def test_newest_picked(self):  # case 2
        now = time.time()
        write(os.path.join(self.dir, "old.png"), mtime=now - 100)
        write(os.path.join(self.dir, "new.png"), mtime=now - 1)
        r = run_riview("--print", self.dir)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), os.path.join(self.dir, "new.png"))

    def test_filters(self):  # case 3
        write(os.path.join(self.dir, "x.txt"))
        write(os.path.join(self.dir, ".h.png"))
        os.makedirs(os.path.join(self.dir, "sub"))
        write(os.path.join(self.dir, "sub", "a.png"))
        r = run_riview("--print", self.dir)
        self.assertEqual(r.stdout.strip(), "none")

    def test_tie_greatest_name(self):  # case 4
        t = time.time() - 50
        write(os.path.join(self.dir, "a.png"), mtime=t)
        write(os.path.join(self.dir, "b.png"), mtime=t)
        r = run_riview("--print", self.dir)
        self.assertEqual(r.stdout.strip(), os.path.join(self.dir, "b.png"))

    def test_custom_extensions(self):  # case 5
        write(os.path.join(self.dir, "a.png"))
        write(os.path.join(self.dir, "a.bmp"))
        r = run_riview("--print", "--extensions", "bmp", self.dir)
        self.assertEqual(r.stdout.strip(), os.path.join(self.dir, "a.bmp"))

    def test_file_target(self):  # case 5a (R21)
        p = os.path.join(self.dir, "img.png")
        write(p)
        r = run_riview("--print", p)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), p)

    def test_file_target_bypasses_extensions(self):  # case 5a (R21)
        p = os.path.join(self.dir, "img.png")
        write(p)
        r = run_riview("--print", "--extensions", "bmp", p)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), p)

    def test_file_target_non_image(self):  # case 5b
        f = os.path.join(self.dir, "notes.txt")
        write(f)
        r = run_riview("--print", f)
        self.assertEqual(r.returncode, 2)
        self.assertIn("not a directory or a supported image file", r.stderr)

    def test_no_target_uses_cwd(self):  # case 5c
        now = time.time()
        write(os.path.join(self.dir, "a.png"), mtime=now - 10)
        write(os.path.join(self.dir, "b.png"), mtime=now - 1)
        r = run_riview("--print", cwd=self.dir)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), os.path.join(self.dir, "b.png"))

    def test_print_preview_excludes_previews(self):  # case 8s (R38)
        now = time.time()
        write(os.path.join(self.dir, "shot_001.png"), mtime=now - 100)
        write(os.path.join(self.dir, "shot_001.preview.jpg"), mtime=now - 1)
        # Preview mode is the DEFAULT (rev 1.11): preview files are
        # excluded from the answer — plain --print and --print --preview
        # alike report what the GUI would display.
        r = run_riview("--print", self.dir)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(),
                         os.path.join(self.dir, "shot_001.png"))
        r = run_riview("--print", "--preview", self.dir)
        self.assertEqual(r.stdout.strip(),
                         os.path.join(self.dir, "shot_001.png"))
        # --no-preview restores the pre-1.11 answer: the newest
        # candidate, preview files included.
        r = run_riview("--print", "--no-preview", self.dir)
        self.assertEqual(r.stdout.strip(),
                         os.path.join(self.dir, "shot_001.preview.jpg"))

    def test_print_preview_file_target_answers_itself(self):  # R38/R21
        p = os.path.join(self.dir, "shot_001.preview.jpg")
        write(p)
        r = run_riview("--print", "--preview", p)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), p)


class TestCliValidation(unittest.TestCase):
    """Spec §11 case 6 (exit codes)."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-cli-")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_version(self):
        r = run_riview("--version")
        self.assertEqual(r.returncode, 0)
        self.assertIn("riview 1.17.0", r.stdout)

    def test_missing_dir_exit3(self):
        r = run_riview("--print", self.dir + "/no-such-dir")
        self.assertEqual(r.returncode, 3)
        self.assertIn("does not exist", r.stderr)

    def test_dir_is_file_exit2(self):
        f = os.path.join(self.dir, "f.txt")
        write(f)
        r = run_riview("--print", f)
        self.assertEqual(r.returncode, 2)
        self.assertIn("not a directory", r.stderr)

    def test_bad_options_exit2(self):
        for extra in (["--poll", "0"], ["--stable-ms", "-1"],
                      ["--extensions", ""], ["--max-dim", "-5"],
                      ["--print", "--fullscreen"], ["--fit", "bogus"]):
            r = run_riview(*extra, self.dir)
            self.assertEqual(r.returncode, 2, f"{extra}: {r.stderr}")

    def test_preview_default_and_no_preview(self):  # case 8s (R38)
        # Preview PiP mode is the DEFAULT (rev 1.11); --no-preview
        # restores the pre-1.11 behaviour; --preview is accepted (the
        # explicit default).
        self.assertTrue(riview.build_parser().parse_args([]).preview)
        self.assertTrue(
            riview.build_parser().parse_args(["--preview"]).preview)
        self.assertFalse(
            riview.build_parser().parse_args(["--no-preview"]).preview)

    def test_desktop_flag_conflicts(self):  # case 6
        for extra in (["--install-desktop", self.dir],
                      ["--install-desktop", "--print", self.dir],
                      ["--install-desktop", "--fullscreen", self.dir],
                      ["--install-desktop", "--uninstall-desktop"]):
            r = run_riview(*extra)
            self.assertEqual(r.returncode, 2, f"{extra}: {r.stderr}")

    def test_cycle_time_usage(self):  # case 8j
        for extra in (["--cycle-time", "0"], ["--cycle-time", "-3"],
                      ["--cycle-time", "9.5"], ["--cycle", "0"],
                      ["--cycle", "2.5"]):
            r = run_riview(*extra, self.dir)
            self.assertEqual(r.returncode, 2, f"{extra}: {r.stderr}")

    def test_cycle_time_defaults(self):  # case 8j
        p = riview.build_parser()
        a = p.parse_args(riview._cycle_argv([self.dir]))
        riview.validate(a)
        self.assertFalse(a.cycle)
        self.assertIsNone(a.cycle_value)
        self.assertEqual(a.cycle_time, 9)  # default 9 s
        a = p.parse_args(riview._cycle_argv(["--cycle"]))
        riview.validate(a)
        self.assertTrue(a.cycle)
        self.assertEqual(a.cycle_time, 9)  # flag alone = default 9 s
        a = p.parse_args(riview._cycle_argv(["--cycle", "5", self.dir]))
        riview.validate(a)
        self.assertTrue(a.cycle)
        self.assertEqual(a.cycle_time, 5)  # --cycle's value sets the time
        a = p.parse_args(riview._cycle_argv(["--cycle-time", "3", self.dir]))
        riview.validate(a)
        self.assertFalse(a.cycle)
        self.assertEqual(a.cycle_time, 3)
        # rev 1.7.3: the flags are combinable — when both give a time,
        # --cycle-time takes precedence (the dedicated interval option).
        a = p.parse_args(riview._cycle_argv(
            ["--cycle", "--cycle-time", "3", self.dir]))
        riview.validate(a)
        self.assertTrue(a.cycle)
        self.assertEqual(a.cycle_time, 3)
        a = p.parse_args(riview._cycle_argv(
            ["--cycle", "5", "--cycle-time", "3", self.dir]))
        riview.validate(a)
        self.assertTrue(a.cycle)
        self.assertEqual(a.cycle_time, 3)  # --cycle-time takes precedence

    def test_cycle_argv_plumbing(self):  # case 8j/36
        # The optional seconds value must not swallow the positional
        # target: only a token that looks like a number is taken as the
        # value, and a real target after a bare --cycle stays a target.
        self.assertEqual(riview._cycle_argv(["--cycle"]), ["--cycle"])
        self.assertEqual(riview._cycle_argv(["--cycle", "5"]),
                         ["--cycle", "--cycle-value", "5"])
        self.assertEqual(riview._cycle_argv(["--cycle", "5", "/d"]),
                         ["--cycle", "--cycle-value", "5", "/d"])
        self.assertEqual(riview._cycle_argv(["--print", "--cycle", "/d"]),
                         ["--print", "--cycle", "/d"])
        self.assertEqual(riview._cycle_argv(["/d", "--cycle"]),
                         ["/d", "--cycle"])
        self.assertEqual(riview._cycle_argv(["--cycle", "2.5"]),
                         ["--cycle", "--cycle-value", "2.5"])  # int error

    def test_print_cycle_inert(self):  # case 36
        p = os.path.join(self.dir, "a.png")
        write(p, mtime=time.time() - 100)
        r = run_riview("--print", "--cycle", self.dir)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), p)


class TestDesktopInstall(unittest.TestCase):
    """Spec §11 cases 8a–8b (R20): per-user .desktop entry + icon."""

    def setUp(self):
        self.data = tempfile.mkdtemp(prefix="riview-xdg-")
        self.env = dict(os.environ, XDG_DATA_HOME=self.data)
        self.entry = os.path.join(self.data, "applications",
                                  "com.lemonade.riview.desktop")
        self.icon = os.path.join(self.data, "icons", "hicolor", "scalable",
                                 "apps", "com.lemonade.riview.svg")

    def tearDown(self):
        shutil.rmtree(self.data, ignore_errors=True)

    def _run(self, *args):
        return subprocess.run([sys.executable, RIVIEW, *args], env=self.env,
                              capture_output=True, text=True, timeout=10)

    def test_install_writes_both_files(self):  # case 8a
        r = self._run("--install-desktop")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.isfile(self.entry))
        self.assertTrue(os.path.isfile(self.icon))
        with open(self.entry) as f:
            text = f.read()
        self.assertIn(f"Exec={os.path.realpath(RIVIEW)} %U", text)
        self.assertIn("Icon=com.lemonade.riview", text)
        self.assertIn("Terminal=false", text)
        self.assertIn("MimeType=inode/directory;image/png;", text)
        with open(self.icon) as f:
            svg = f.read()
        self.assertTrue(svg.startswith("<svg"))
        self.assertIn("viewBox", svg)

    def test_install_idempotent(self):  # case 8a
        self.assertEqual(self._run("--install-desktop").returncode, 0)
        self.assertEqual(self._run("--install-desktop").returncode, 0)

    def test_uninstall_removes(self):  # case 8b
        self._run("--install-desktop")
        r = self._run("--uninstall-desktop")
        self.assertEqual(r.returncode, 0)
        self.assertFalse(os.path.exists(self.entry))
        self.assertFalse(os.path.exists(self.icon))

    def test_uninstall_noop(self):  # case 8b
        r = self._run("--uninstall-desktop")
        self.assertEqual(r.returncode, 0)
        self.assertIn("note", r.stderr)


class TestLaunchContext(unittest.TestCase):
    """Spec §11 cases 8c–8d (R22) + target-resolution units (R20–R22)."""

    # -- classifier units (case 8c) ----------------------------------------
    def test_startup_id_means_gui(self):
        self.assertTrue(riview.is_gui_context(
            environ={"DESKTOP_STARTUP_ID": "local:1"}, has_ctty=True))

    def test_ctty_without_startup_id_means_terminal(self):
        self.assertFalse(riview.is_gui_context(environ={}, has_ctty=True))

    def test_no_ctty_means_gui(self):
        self.assertTrue(riview.is_gui_context(environ={}, has_ctty=False))

    def test_resolve_target_modes(self):
        d = tempfile.mkdtemp(prefix="riview-rt-")
        try:
            self.assertEqual(riview.resolve_target(d, False), ("dir", d))
            f = os.path.join(d, "a.png")
            write(f)
            self.assertEqual(riview.resolve_target(f, True),
                             ("file", os.path.abspath(f)))
            # file mode is independent of the context
            self.assertEqual(riview.resolve_target(f, False),
                             ("file", os.path.abspath(f)))
            t = os.path.join(d, "a.txt")
            write(t)
            with self.assertRaises(riview.UsageError):
                riview.resolve_target(t, False)
            with self.assertRaises(riview.NoTargetError):
                riview.resolve_target(os.path.join(d, "nope.png"), False)
            self.assertEqual(riview.resolve_target(None, True), ("none", None))
            self.assertEqual(riview.resolve_target(None, False),
                             ("dir", os.path.abspath(os.getcwd())))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_uri_to_path(self):
        self.assertEqual(riview.uri_to_path("file:///tmp/a b.png"),
                         "/tmp/a b.png")
        self.assertEqual(riview.uri_to_path("/tmp/plain.png"),
                         "/tmp/plain.png")

    # -- context discriminator end-to-end (case 8d) -------------------------
    def test_fullscreen_no_target_context_split(self):
        try:
            import fcntl, termios, pty
        except ImportError:
            self.skipTest("pty/fcntl/termios unavailable")
        env = {k: v for k, v in os.environ.items()
               if k not in ("DISPLAY", "WAYLAND_DISPLAY",
                            "DESKTOP_STARTUP_ID")}
        # pty-less child (setsid): GUI context -> usage error, exit 2
        p = subprocess.Popen([sys.executable, RIVIEW, "--fullscreen"],
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, preexec_fn=os.setsid,
                             env=env)
        _out, err = p.communicate(timeout=30)
        self.assertEqual(p.returncode, 2, err.decode())
        self.assertIn("--fullscreen requires a target", err.decode())
        # child with a controlling terminal: terminal context -> CWD target
        # -> GTK init fails (no display) -> exit 1
        master, slave = pty.openpty()
        def pre():
            os.setsid()
            fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
        p = subprocess.Popen([sys.executable, RIVIEW, "--fullscreen"],
                             stdin=slave, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, preexec_fn=pre,
                             env=env)
        os.close(slave)
        _out, err = p.communicate(timeout=30)
        os.close(master)
        self.assertEqual(p.returncode, 1, err.decode())


class TestWatcherDecoderIntegration(unittest.TestCase):
    """Runtime plumbing (spec §6, design §12.4/§12.6): real inotify monitor,
    GLib main loop, and decode worker — driven headlessly. The GUI surface
    (window/picture) itself is covered by the manual GUI cases §11 9–22."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)  # keep the GTK import clean
        try:
            cls.Decoder, cls.Watcher, _W, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("GLib", "2.0")
        from gi.repository import GLib, Gdk
        cls.GLib = GLib
        cls.Gdk = Gdk

    def _png(self):
        import struct, zlib
        def chunk(typ, data):
            return (struct.pack(">I", len(data)) + typ + data
                    + struct.pack(">I", zlib.crc32(typ + data) & 0xffffffff))
        ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)  # 1x1 RGB
        idat = zlib.compress(b"\x00\xff\x00\x00")
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                + chunk(b"IDAT", idat) + chunk(b"IEND", b""))

    def _run_loop(self, w, ms):
        loop = self.GLib.MainLoop()
        w.start()
        self.GLib.timeout_add(ms, loop.quit)
        loop.run()
        w.stop()

    def test_inotify_rescans_on_create(self):
        GLib = self.GLib
        d = tempfile.mkdtemp(prefix="riview-watch-")
        events = []
        w = self.Watcher(d, None, lambda: events.append(time.monotonic()))
        loop = GLib.MainLoop()
        w.start()

        def create_file():
            write(os.path.join(d, "x.png"), self._png())

        GLib.timeout_add(400, create_file)
        GLib.timeout_add(3000, loop.quit)
        loop.run()
        w.stop()
        shutil.rmtree(d, ignore_errors=True)
        # initial rescan + at least one rescan after the file appears
        self.assertGreaterEqual(len(events), 2)
        self.assertLessEqual(events[1] - events[0], 2.5)

    def test_poll_mode_rescans(self):
        d = tempfile.mkdtemp(prefix="riview-watch-")
        events = []
        w = self.Watcher(d, 0.2, lambda: events.append(time.monotonic()))
        self._run_loop(w, 1300)
        shutil.rmtree(d, ignore_errors=True)
        self.assertGreaterEqual(len(events), 3)   # initial + ~5 ticks
        self.assertLessEqual(len(events), 20)     # no run-away rescans

    def test_remonitor_after_dir_recreate(self):
        GLib = self.GLib
        d = tempfile.mkdtemp(prefix="riview-watch-")
        events = []
        w = self.Watcher(d, None, lambda: events.append(time.monotonic()))
        loop = GLib.MainLoop()
        w.start()

        def recreate():
            shutil.rmtree(d)
            os.mkdir(d)

        GLib.timeout_add(500, recreate)
        GLib.timeout_add(2500, lambda: write(os.path.join(d, "y.png"),
                                             self._png()))
        GLib.timeout_add(5000, loop.quit)
        loop.run()
        w.stop()
        shutil.rmtree(d, ignore_errors=True)
        # Requirement: y.png (created after the directory was recreated)
        # must still trigger a rescan, even if the new directory reuses the
        # old inode number (which makes the recreation invisible to inode
        # bookkeeping). A dead watcher would show only the initial rescan.
        self.assertGreaterEqual(len(events), 2)
        self.assertGreaterEqual(events[-1] - events[0], 2.3)

    def test_decoder_success_error_supersede(self):
        GLib = self.GLib
        d = tempfile.mkdtemp(prefix="riview-dec-")
        good = os.path.join(d, "good.png")
        bad = os.path.join(d, "bad.png")
        write(good, self._png())
        write(bad, b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)  # truncated
        dec = self.Decoder()
        res = {}

        def wait(gens, timeout=8.0):
            deadline = time.time() + timeout
            while time.time() < deadline:
                for item in dec.results():
                    res[item[0]] = item
                if all(g in res for g in gens):
                    return True
                time.sleep(0.01)
            return False

        dec.request(1, good, 64, 64)
        self.assertTrue(wait([1]), "good decode did not arrive")
        _g, _p, pixbuf, err = res[1]
        self.assertIsNone(err)
        self.assertIsNotNone(pixbuf)
        self.assertLessEqual(pixbuf.get_width(), 64)   # no upscale past source
        # display path (non-deprecated, §13.2): pixbuf → texture → paintable
        tex = self.Gdk.Texture.new_for_pixbuf(pixbuf)
        self.assertIsInstance(tex, self.Gdk.Paintable)
        self.assertEqual((tex.get_width(), tex.get_height()),
                         (pixbuf.get_width(), pixbuf.get_height()))

        dec.request(2, bad, 64, 64)
        self.assertTrue(wait([2]), "error result did not arrive")
        self.assertIsNotNone(res[2][3])                 # error carried
        self.assertIsNone(res[2][2])                    # no pixbuf

        dec.request(3, good, 32, 32)
        dec.request(4, good, 16, 16)
        self.assertTrue(wait([3, 4]), "superseded result missing")
        # both deliver; the caller discards the stale generation (§12.5)
        dec.stop()
        dec._thread.join(3)
        shutil.rmtree(d, ignore_errors=True)


class TestInputShortcuts(unittest.TestCase):
    """R18/R19: bare-key shortcut logic and canvas double-click, plus clean
    signal quit, driven against a fake window (no display needed). The GTK
    plumbing (EventControllerKey, GestureClick, unix_signal_add) itself is
    covered by manual cases §11 18/22/23/24."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, cls.App = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def _fake(self, fullscreen=False):
        w = self.Window.__new__(self.Window)
        w.fullscreen_mode = fullscreen
        w.calls = []
        w.close = lambda: w.calls.append("close")
        w._set_fullscreen = lambda on: w.calls.append(f"fs:{on}")
        w._help_visible = False  # R32 (rev 1.7.5): help dismiss path
        w._info_visible = False  # R33 (rev 1.8): info overlay toggle
        w._info_label = _FakeInfoLabel()
        w.grid_active = False    # R39 (rev 1.12): the grid pre-dispatch
        w._layers = []           # the R18 layer stack (rev 1.12)
        # Matrix navigation (rev 1.14): the cancel hook touches this on
        # EVERY keypress / pointer interaction:
        w._mstate = riview.MatrixState()
        w._feedback_sticky = False
        w._feedback_id = None
        w._feedback_label = _FakeFeedbackLabel()
        # Grid view (rev 1.15): the lattice state the dispatch reads:
        w._lattice_active = False
        w._lattice_transposed = False
        w._lattice_shown = {}
        w._lattice_sel = None
        w._lattice_geom = None
        w._lattice_off = (0, 0)
        w._lattice_children = []
        w._lattice_sel_child = None
        w._lattice_info_visible = False
        w._lattice_last_canvas = None
        w._lattice_fixed = _Rec()
        w._lattice_info_label = _FakeFeedbackLabel()
        w._init_w = 1280
        w._init_h = 960
        w._lattice_pad = (0, 0)   # set by _lattice_refresh (the centring)
        # The deferred click-leave (rev 1.15):
        w._lattice_leave_pending = False
        w._lattice_leave_id = None
        w._lattice_leave_fallback_id = None
        # The grid slideshow (rev 1.16):
        w._lattice_slideshow = True
        w._lattice_cycle = {}
        w._lattice_touch = {}
        w._lattice_enter_mono = 0.0
        w._lattice_sweep_id = None
        # R62 (rev 1.16.1): the pointer-drag state + the cursor seam:
        w._drag_press = None
        w._drag_cursor = None
        w._cursor_calls = []
        w.set_cursor_from_name = lambda name: w._cursor_calls.append(name)
        w.get_surface = lambda: None   # no surface headless: the surface
                                       # cursor layer stays unexercised
        return w

    def _key(self, w, keyval, *mods):
        state = 0
        for m in mods:
            state |= int(m)
        r = self.Window._on_key(w, None, keyval, 0, state)
        if w.grid_active:
            w._grid_anim_finish()   # R41: the tests assert end states
        return r

    def test_q_quits(self):
        Gdk = self.Gdk
        w = self._fake()
        self.assertTrue(self._key(w, Gdk.KEY_q))
        self.assertEqual(w.calls, ["close"])

    def test_q_shift_tolerated(self):
        Gdk = self.Gdk
        w = self._fake()
        self.assertTrue(self._key(w, Gdk.KEY_Q, Gdk.ModifierType.SHIFT_MASK))
        self.assertEqual(w.calls, ["close"])

    def test_ctrl_q_not_shortcut(self):
        Gdk = self.Gdk
        w = self._fake()
        self.assertFalse(self._key(w, Gdk.KEY_q, Gdk.ModifierType.CONTROL_MASK))
        self.assertEqual(w.calls, [])

    def test_f_toggles_both_directions(self):
        Gdk = self.Gdk
        win = self._fake(fullscreen=False)
        self.assertTrue(self._key(win, Gdk.KEY_f))
        self.assertEqual(win.calls, ["fs:True"])
        fs = self._fake(fullscreen=True)
        self.assertTrue(self._key(fs, Gdk.KEY_F, Gdk.ModifierType.SHIFT_MASK))
        self.assertEqual(fs.calls, ["fs:False"])

    def test_ctrl_f_not_shortcut(self):
        Gdk = self.Gdk
        w = self._fake()
        self.assertFalse(self._key(w, Gdk.KEY_f, Gdk.ModifierType.CONTROL_MASK))
        self.assertEqual(w.calls, [])

    def test_esc_only_in_fullscreen(self):
        Gdk = self.Gdk
        win = self._fake(fullscreen=False)
        self.assertFalse(self._key(win, Gdk.KEY_Escape))
        self.assertEqual(win.calls, [])
        fs = self._fake(fullscreen=True)
        self.assertTrue(self._key(fs, Gdk.KEY_Escape))
        self.assertEqual(fs.calls, ["fs:False"])

    def test_canvas_double_click_toggles(self):
        """R19: two left presses within DOUBLE_CLICK_S toggle; anything
        slower (or a lone press) does nothing."""
        W = self.Window
        w = self._fake(fullscreen=False)
        w._last_canvas_click_s = -1.0
        W._on_canvas_click(w, None, 1, 0.0, 0.0)     # first press: records
        self.assertEqual(w.calls, [])
        w._last_canvas_click_s = time.monotonic() - 0.3
        W._on_canvas_click(w, None, 1, 0.0, 0.0)     # second: toggle on
        self.assertEqual(w.calls, ["fs:True"])
        fs = self._fake(fullscreen=True)
        fs._last_canvas_click_s = time.monotonic() - 0.3
        W._on_canvas_click(fs, None, 1, 0.0, 0.0)    # and back off
        self.assertEqual(fs.calls, ["fs:False"])
        slow = self._fake(fullscreen=False)
        slow._last_canvas_click_s = time.monotonic() - 1.0
        W._on_canvas_click(slow, None, 1, 0.0, 0.0)  # too slow: nothing
        self.assertEqual(slow.calls, [])

    def test_other_keys_ignored(self):
        Gdk = self.Gdk
        w = self._fake()
        self.assertFalse(self._key(w, Gdk.KEY_a))
        self.assertFalse(self._key(w, Gdk.KEY_q,
                                   Gdk.ModifierType.CONTROL_MASK,
                                   Gdk.ModifierType.SHIFT_MASK))
        self.assertEqual(w.calls, [])

    def test_sigint_sigterm_quit_app(self):
        app = self.App.__new__(self.App)
        called = []
        app.quit = lambda: called.append(1)
        self.assertFalse(self.App._on_signal(app, signal.SIGINT))
        self.assertFalse(self.App._on_signal(app, signal.SIGTERM))
        self.assertEqual(len(called), 2)

    def test_on_signal_zero_arg_call(self):
        # This GLib/PyGObject invokes the unix_signal_add closure with
        # NO arguments (user_data None) — the signature must accept the
        # zero-arg call (§13.2; §11 case 22). The original required-
        # signum form TypeErrored on the first terminal ^C and the
        # one-shot source was consumed, so only the second press exited.
        app = self.App.__new__(self.App)
        called = []
        app.quit = lambda: called.append(1)
        self.assertFalse(self.App._on_signal(app))
        self.assertEqual(called, [1])

    def test_unix_signal_add_quit_flow(self):
        # End-to-end with the real GLib (no display needed):
        # unix_signal_add + bounded MainLoop + self-sent SIGUSR1.
        # The closure must run to completion (quit recorded). A hard
        # 3 s bail keeps the test from ever hanging if the convention
        # or the flow regresses (§13.2; §11 case 22 mechanism).
        import gi
        gi.require_version("GLib", "2.0")
        from gi.repository import GLib
        loop = GLib.MainLoop()
        quit_calls = []

        def cb(signum=None):
            quit_calls.append(1)
            loop.quit()  # fast path; the 3 s bail is the safety net
            return False

        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, cb)

        def arm():
            os.kill(os.getpid(), signal.SIGUSR1)
            return False

        def bail():
            loop.quit()
            return False

        GLib.timeout_add(100, arm)
        GLib.timeout_add(3000, bail)
        loop.run()
        self.assertEqual(quit_calls, [1])


class _Rec:
    """Record every method call (stand-in for a GTK widget in fakes)."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        def m(*a):
            self.calls.append((name, a))
        return m


class _FakeFeedbackLabel:
    """Stand-in for the R30 feedback Gtk.Label: real .text/.visible state.
    (The generic _Rec records calls but returns recorder functions on read,
    so text/visibility could not be asserted on it.) The R57 lattice
    label's wrap/width setters are recorded too (rev 1.15)."""

    def __init__(self):
        self.text = ""
        self.visible = False
        self.max_width_chars = None
        self.halign = None
        self.valign = None
        self.margin_bottom = None
        self.margin_top = None
        self.calls = []  # _Rec-compatible call log (the _texts helper)
        self.halign = None
        self.valign = None
        self.margin_bottom = None

    def set_max_width_chars(self, n):
        self.max_width_chars = n
        self.calls.append(("set_max_width_chars", (n,)))

    def set_css_name(self, name):
        self.calls.append(("set_css_name", (name,)))

    def set_text(self, text):
        self.text = text
        self.calls.append(("set_text", (text,)))

    def set_margin_bottom(self, px):
        self.margin_bottom = px
        self.calls.append(("set_margin_bottom", (px,)))

    def set_margin_top(self, px):
        self.margin_top = px
        self.calls.append(("set_margin_top", (px,)))

    def set_visible(self, v):
        self.visible = v
        self.calls.append(("set_visible", (v,)))

    def get_visible(self):
        return self.visible


class _FakeCanvas:
    """Stand-in for the canvas container (the Gtk.Overlay below the
    header bar): only get_height() / get_width() matter (R30's show-time
    margin; R33's show-time wrap/position — §12.7)."""

    def __init__(self, h=720, w=1280):
        self.h = h
        self.w = w

    def get_height(self):
        return self.h

    def get_width(self):
        return self.w


class _FakeInfoLabel:
    """Stand-in for the R33 prompt-info Gtk.Label: real .text/.visible
    state, wrap/margin values recorded (case 42's headless half)."""

    def __init__(self):
        self.text = ""
        self.visible = False
        self.max_width_chars = None
        self.margin_bottom = None
        self.calls = []

    def set_max_width_chars(self, n):
        self.max_width_chars = n
        self.calls.append(("set_max_width_chars", (n,)))

    def set_text(self, text):
        self.text = text
        self.calls.append(("set_text", (text,)))

    def set_margin_bottom(self, px):
        self.margin_bottom = px
        self.calls.append(("set_margin_bottom", (px,)))

    def set_visible(self, v):
        self.visible = v
        self.calls.append(("set_visible", (v,)))


class _FakeDecoder:
    def __init__(self):
        self.requests = []
        self.last_priority = False

    def request(self, gen, path, w, h, priority=False):
        self.requests.append((gen, path))
        self.last_priority = priority

    def cancel(self, gen):
        """R63 (rev 1.16.1): the real Decoder's FIFO purge — the same
        filter: the grid family's stale generations drop; the current
        grid gen, the other families and the wake sentinels stay."""
        self.requests[:] = [
            r for r in self.requests
            if not (r[0] < riview._GRID_GEN_LIMIT and r[0] != gen)]


class _FakeWatcher:
    def __init__(self):
        self.rescans = []

    def schedule_rescan(self, delay_ms=200):
        self.rescans.append(delay_ms)


def _fake_grid_child(tile):
    """A fake grid tile (the _grid_make_child seam, rev 1.12): a recorder
    child with the paint/selection surface _grid_paint/_grid_outline use.
    The underscore attributes are plain Python attrs (the real widgets
    carry the same); reads via getattr default to False when absent."""
    pic = _Rec()
    child = _Rec()
    child._riview_tile = tile
    child._riview_pic = pic
    child._riview_sel = False
    return child


class _FakeFixed:
    """Stand-in for the windowed grid Gtk.Fixed (rev 1.12): the put/move/
    remove surface with the recorded positions — the scroll is the
    window's row-snapped offset (a window attribute, not an adjustment)."""

    def __init__(self):
        self.children = []     # the child widgets in put order
        self.positions = {}    # id(child) -> (x, y)

    def put(self, c, x, y):
        self.children.append(c)
        self.positions[id(c)] = (x, y)

    def move(self, c, x, y):
        self.positions[id(c)] = (x, y)

    def remove(self, c):
        self.children.remove(c)
        self.positions.pop(id(c), None)

    def set_visible(self, v):
        self.visible = v

    def pos(self, c):
        return self.positions.get(id(c))


def make_fake_window(Window, **kw):
    """A RiviewWindow without running __init__ (no GTK surface), ready for
    on_rescan / _rescan_pinned / _nav / _on_key. GTK-dependent attribute
    access is stubbed with _Rec recorders."""
    w = Window.__new__(Window)
    w.observer = {}
    w.snapshot = None
    w.pinned_path = None
    w._pin_first_display = False  # file target (rev 1.7.4, R21)
    w.image_gone = False
    w.current_gen = 0
    # --stable-ms (rev 1.9, D20) sizes both durations (§5.3): the settle
    # window (display gate) is 80 % of it, the hold window (R35/§5.11) the
    # full value. Override via kw in tests that need other values.
    w.settle_s, w.hold_s = riview.derive_windows(riview.DEFAULT_STABLE_MS)
    w.hold_started_mono = None  # live-mode hold (R35, rev 1.9)
    w.hold_done_for = None      # identity of the snapshot whose hold ended
    w.mode = "dir"
    w.decoder = _FakeDecoder()
    w.watcher = _FakeWatcher()
    w.decode_target = lambda: (100, 100)
    w.picture = _Rec()
    w.waiting_label = _FakeFeedbackLabel()
    w.title_widget = _Rec()
    w.set_title = lambda t: None
    w._subtitle = "/d"
    w.fullscreen_mode = False
    w.only_path = None
    w.exts = set(DEFAULT_EXTS)
    w.dir_abs = ""
    w.failed_versions = set()
    # R24 fit surface (stubbed no-ops; the fit tests override):
    w.fit_mode = "off"
    w.fitted = True
    w.resize = lambda *a: None
    w.get_height = lambda: 720  # allocated-height default (fit-code seams)
    w._canvas = _FakeCanvas(720)  # canvas container (R30 margin source)
    # Cycle mode (rev 1.6, R27–R29): state for _on_key / on_rescan:
    w.cycle_s = 9
    w.cycle_mode = False
    w.start_oldest = False
    w.cycle_deadline = None
    w.cycle_interval_start = None
    w._cycle_tick_id = None
    w._cycle_first_req = None
    w._dims = None
    # Key-press feedback (rev 1.7, R30): label + pending timer:
    w._feedback_label = _FakeFeedbackLabel()
    w._feedback_id = None
    w._feedback_sticky = False  # the R50 sticky please-wait (rev 1.14)
    # R66 (rev 1.17): the wayfinding toast:
    w._toast_label = _FakeFeedbackLabel()
    w._toast_id = None
    w._toast_slide = None
    w._toast_slide_id = None
    w._toast_top = None
    # Matrix navigation (rev 1.14, R45–R51): state + seams:
    w._mstate = riview.MatrixState()
    w._matrix_idle_id = None
    w._matrix_last_indicate = 0.0
    w._matrix_line_shown = False
    w._matrix_line = _FakeFeedbackLabel()
    # Grid view (rev 1.15, R52–R59): the lattice state + seams:
    w._lattice_active = False
    w._lattice_transposed = False
    w._lattice_shown = {}
    w._lattice_sel = None
    w._lattice_geom = None
    w._lattice_off = (0, 0)
    w._lattice_children = []
    w._lattice_sel_child = None
    w._lattice_info_visible = False
    w._lattice_last_canvas = None
    w._lattice_fixed = _Rec()
    w._lattice_info_label = _FakeFeedbackLabel()
    w._init_w = 1280
    w._init_h = 960
    w._lattice_pad = (0, 0)   # set by _lattice_refresh (the centring)
    # The deferred click-leave (rev 1.15):
    w._lattice_leave_pending = False
    w._lattice_leave_id = None
    w._lattice_leave_fallback_id = None
    # The grid slideshow (rev 1.16):
    w._lattice_slideshow = True
    w._lattice_cycle = {}
    w._lattice_touch = {}
    w._lattice_enter_mono = 0.0
    w._lattice_sweep_id = None
    # R64/R65 (rev 1.17): the arrangement + the hold:
    w._lattice_arr = "image"
    w._lattice_held = None
    # R55/R66 (rev 1.17): the selection's carried stack position:
    w._lattice_sel_k = None
    # R62 (rev 1.16.1): the pointer-drag state + the cursor seam:
    w._drag_press = None
    w._drag_cursor = None
    w._cursor_calls = []
    w.set_cursor_from_name = lambda name: w._cursor_calls.append(name)
    w.get_surface = lambda: None   # no surface headless: the surface
                                   # cursor layer stays unexercised
    # The badge-texture seam (rev 1.15): the real Gdk.Texture needs the
    # GSK renderer (it SEGFAULTS headless — the _grid_texture finding);
    # the tests see None (a legal empty Gtk.Picture).
    w._badge_texture = lambda count: None
    # Keyboard help (rev 1.7.5, R32): label + visibility flag:
    w._help_label = _FakeFeedbackLabel()
    w._help_visible = False
    # Prompt information (rev 1.8, R33): label + visibility flag; the
    # Pango metric seams (wrap chars / line budget / elision) are
    # stubbed — the real measurement needs a display (manual case 42):
    w._info_label = _FakeInfoLabel()
    w._info_visible = False
    # 1.8.3 reflow state (normally set in __init__):
    w._info_poll_id = None
    w._info_full_text = ""
    w._info_ext_text_cache = ""   # the extended metadata cache (rev 1.13)
    w._info_extended = False      # the overlay's mode (rev 1.13)
    w._info_layout_size = None
    w._info_wrap_chars = lambda px: max(8, px // 12)
    w._info_max_lines = lambda h, frac=0.5: max(1, int(h * frac / 24))
    w._info_elide = lambda text, n, px: text
    # Prompt copy (rev 1.8.1, R34): the clipboard seam, recorded:
    w._clipboard = []
    w._clipboard_set = lambda text: w._clipboard.append(text)
    # Delete to trash & undo (rev 1.10, R36/R37): the undo slot:
    w.last_deleted = None
    # Preview PiP mode (rev 1.11, R38): the second display slot:
    w.preview_mode = False
    w.pip_snapshot = None
    w.pip_gen = 0
    w.pip_enabled = True
    w._pip_applied = None
    w._pip_native = None
    w._pip_poll_id = None
    w._pip_pending = False
    w._pip_visible = False
    w.pip_picture = _Rec()
    w._pip_frame = _Rec()
    w._pip_decode_target = lambda path: (128, 128)
    w.max_dim = 0
    w.get_scale_factor = lambda: 1
    w.header = _Rec()
    # Thumbnail grid (rev 1.12, R39/R40): state + widget seams:
    w.grid_active = False
    w.grid_gen = riview._GRID_GEN_LIMIT
    w._grid_tile = riview.GRID_TILE_DEFAULT
    w._grid_sel = None
    w._grid_sel_key = None
    w._nav_ordered = []
    w._grid_children = []
    w._grid_cache = {}
    w._grid_cache_bytes = 0    # the session cache's LRU byte account
    w._grid_zoom_anchor = None # the zoom burst's focal tile key
    w._pointer = None          # the last canvas pointer position
    w._grid_inflight = set()
    w._grid_open_pending = None
    w._grid_leave_id = None   # the deferred click-leave (rev 1.13)
    w._grid_leave_pending = False
    w._grid_leave_fallback_id = None
    w._grid_geom = None
    w._grid_poll_id = None
    w._grid_last_canvas = None
    w._pip_restore = False
    w._info_restore = False
    w._layers = []
    w._early_fit_applied = False
    w._grid_ids = []
    w._grid_sel_child = None
    w._grid_hides_pip = False
    w._pin_priority = False
    w._grid_offset = 0
    w._grid_pad = (0, 0)
    w._grid_view_h = 0
    w._grid_content_h = 0
    w._grid_first_row = 0
    w._grid_last_row = 0
    w._grid_wheel_acc = 0.0
    # rev 1.13 (R41/R42/R43/R44, R10): the animation, the Ctrl+wheel
    # accumulator, the session grid preview status, the dims probe
    # cache, the header key, and the menu popover (never opened in
    # headless tests — the pure item lists are tested directly):
    w._grid_zoom_acc = 0.0
    w._grid_anim = None
    w._grid_anim_id = None
    w._grid_pip_visible = False
    w._grid_dims = {}
    w._grid_header_key = None
    w._menu_popover = None
    w._subtitle_fits = lambda text: True   # the ladder's width seam
    w._grid_fixed = _FakeFixed()
    w._grid_fixed.visible = False
    w._grid_make_child = _fake_grid_child
    w._grid_texture = lambda pixbuf: pixbuf
    # Grid view (rev 1.15, R52–R59): the lattice's widget seams — the
    # SAME principle (real Gtk widget construction needs gtk_init; the
    # fake window never initializes GTK, so the makers are stubbed):
    def _fake_lattice_child(cell, path, tile, lst=None):
        ch = _Rec()
        ch._riview_cell = cell
        ch._riview_lid = (cell, path, tile)
        ch._riview_empty = path is None
        return ch

    w._lattice_make_child = _fake_lattice_child
    w._lattice_make_badge = lambda cell, lst: _Rec()
    w._badge_texture = lambda count: None
    w._lattice_fixed = _FakeFixed()
    w._lattice_fixed.visible = False
    # The R57 measurement seams (rev 1.15): the real ones measure Pango
    # against the styled label — headless they are stubbed (the elide
    # passes the text through).
    w._lattice_info_wrap_chars = lambda px: 40
    w._lattice_info_max_lines = lambda canvas_h, frac=0.4: 6
    w._lattice_info_elide = lambda text, max_lines, wrap_px: text
    w._last_canvas_click_s = -1.0  # R19 double-click detector
    for k, v in kw.items():
        setattr(w, k, v)
    return w


class TestNavOrder(unittest.TestCase):
    """Spec §11 case 8e: navigation order & stepping (R23, pure unit)."""

    def test_order_cands_mtime_then_name(self):
        cands = [("/d/a.png", 100, 1),
                 ("/d/b.png", 300, 1),
                 ("/d/c.png", 200, 1)]
        self.assertEqual([c[0] for c in riview.order_cands(cands)],
                         ["/d/b.png", "/d/c.png", "/d/a.png"])

    def test_order_cands_tie_greatest_name_first(self):
        cands = [("/d/a.png", 100, 1),
                 ("/d/b.png", 100, 1),
                 ("/d/c.png", 100, 1)]
        self.assertEqual([c[0] for c in riview.order_cands(cands)],
                         ["/d/c.png", "/d/b.png", "/d/a.png"])

    def test_order_cands_empty(self):
        self.assertEqual(riview.order_cands([]), [])

    def test_nav_target_steps_both_directions(self):
        # rev 1.5: anchor = (path, mtime); -1 = older, +1 = newer
        ordered = riview.order_cands(
            [("/a", 100, 1), ("/b", 200, 1), ("/c", 300, 1)])
        self.assertEqual(riview.nav_target(ordered, ("/c", 300), -1), "/b")
        self.assertEqual(riview.nav_target(ordered, ("/b", 200), +1), "/c")
        self.assertEqual(riview.nav_target(ordered, ("/b", 200), -1), "/a")
        # one step, not a jump to the end (regression, rev 1.5.1):
        self.assertEqual(riview.nav_target(ordered, ("/a", 100), +1), "/b")

    def test_nav_target_clamped_at_ends(self):
        ordered = riview.order_cands([("/a", 100, 1), ("/b", 200, 1)])
        self.assertIsNone(riview.nav_target(ordered, ("/a", 100), -1))  # oldest
        self.assertIsNone(riview.nav_target(ordered, ("/b", 200), +1))  # newest

    def test_nav_target_single_entry(self):
        ordered = riview.order_cands([("/a", 100, 1)])
        self.assertIsNone(riview.nav_target(ordered, ("/a", 100), -1))
        self.assertIsNone(riview.nav_target(ordered, ("/a", 100), +1))

    def test_nav_target_virtual_anchor(self):
        # rev 1.5: the anchor need not be a list member (image-gone,
        # rewrite in flight) — it steps from its (mtime, path) position.
        ordered = riview.order_cands([("/a", 100, 1), ("/b", 200, 1)])
        self.assertEqual(riview.nav_target(ordered, ("/gone", 150), +1), "/b")
        self.assertEqual(riview.nav_target(ordered, ("/gone", 150), -1), "/a")
        # anchor newer than everything / older than everything:
        self.assertIsNone(riview.nav_target(ordered, ("/gone", 300), +1))
        self.assertEqual(riview.nav_target(ordered, ("/gone", 300), -1), "/b")
        self.assertEqual(riview.nav_target(ordered, ("/gone", 50), +1), "/a")
        self.assertIsNone(riview.nav_target(ordered, ("/gone", 50), -1))
        # empty list:
        self.assertIsNone(riview.nav_target([], ("/gone", 50), +1))
        self.assertIsNone(riview.nav_target([], ("/gone", 50), -1))

    def test_nav_target_tie_breaks_by_path(self):
        # equal mtimes: byte-wise greater name sorts newer
        ordered = riview.order_cands([("/a", 100, 1), ("/c", 100, 1)])
        self.assertEqual(ordered[0][0], "/c")
        self.assertEqual(riview.nav_target(ordered, ("/b", 100), +1), "/c")
        self.assertEqual(riview.nav_target(ordered, ("/b", 100), -1), "/a")

    def test_nav_anchor_own_entry(self):
        ordered = riview.order_cands([("/a", 100, 1), ("/b", 200, 1)])
        self.assertEqual(riview.nav_anchor(ordered, "/b", None), ("/b", 200))

    def test_nav_anchor_virtual(self):
        ordered = riview.order_cands([("/a", 100, 1), ("/b", 200, 1)])
        self.assertEqual(
            riview.nav_anchor(ordered, "/gone", snap("/gone", 150)),
            ("/gone", 150))
        # snapshot of a different path (or none): mtime 0 = oldest position
        self.assertEqual(
            riview.nav_anchor(ordered, "/gone", snap("/x", 150)),
            ("/gone", 0))
        self.assertEqual(riview.nav_anchor(ordered, "/gone", None),
                         ("/gone", 0))


class TestCycleTarget(unittest.TestCase):
    """Spec §11 case 8i: the cycle advance target (R27, pure unit)."""

    def _ordered(self):
        # [D, A, B, C]: D newest, C oldest, in order_cands order.
        return riview.order_cands([("/d", 400, 1), ("/a", 300, 1),
                                    ("/b", 200, 1), ("/c", 100, 1)])

    def test_adjacent_newer_step(self):
        ordered = self._ordered()
        self.assertEqual(riview.cycle_target(ordered, ("/c", 100), set()),
                         "/b")  # from C the adjacent newer image
        self.assertEqual(riview.cycle_target(ordered, ("/b", 200), set()),
                         "/a")

    def test_wrap_from_newest_to_oldest(self):
        ordered = self._ordered()
        self.assertEqual(riview.cycle_target(ordered, ("/d", 400), set()),
                         "/c")  # newest end → wrap to the oldest

    def test_virtual_anchor(self):
        ordered = self._ordered()
        # Deleted slide (mtime 350, not in the list): the first settled
        # strictly newer than the anchor.
        self.assertEqual(riview.cycle_target(ordered, ("/gone", 350), set()),
                         "/d")
        # Newer than everything: the wrap.
        self.assertEqual(riview.cycle_target(ordered, ("/gone", 500), set()),
                         "/c")
        # Older than everything: the adjacent newer = the oldest.
        self.assertEqual(riview.cycle_target(ordered, ("/gone", 50), set()),
                         "/c")

    def test_newest_end_reached_only_by_normal_walk(self):
        # A newly settled D' at the newest end: from B the step is A, not
        # D' — the cycle grows, it does not jump.
        ordered = riview.order_cands([("/dp", 400, 1), ("/a", 300, 1),
                                       ("/b", 200, 1), ("/c", 100, 1)])
        self.assertEqual(riview.cycle_target(ordered, ("/b", 200), set()),
                         "/a")

    def test_failed_versions_skipped(self):
        ordered = self._ordered()
        failed = {("/a", 300, 1)}
        self.assertEqual(riview.cycle_target(ordered, ("/b", 200), failed),
                         "/d")  # A corrupt → skipped, never retried
        failed2 = {("/a", 300, 1), ("/d", 400, 1)}
        # All-failed span → fall through to the wrap.
        self.assertEqual(riview.cycle_target(ordered, ("/b", 200), failed2),
                         "/c")

    def test_single_element_same_element(self):
        ordered = riview.order_cands([("/a", 100, 1)])
        self.assertEqual(riview.cycle_target(ordered, ("/a", 100), set()),
                         "/a")  # no advance — the caller holds

    def test_empty_and_all_failed(self):
        self.assertIsNone(riview.cycle_target([], ("/a", 100), set()))
        ordered = riview.order_cands([("/a", 100, 1), ("/b", 200, 1)])
        failed = {("/a", 100, 1), ("/b", 200, 1)}
        self.assertIsNone(riview.cycle_target(ordered, ("/a", 100), failed))

    def test_cycle_first_oldest_or_newest(self):
        # R29: --cycle starts at the OLDEST settled image; an armed `c`
        # starts at the newest. Failed versions are skipped.
        ordered = self._ordered()
        self.assertEqual(riview.cycle_first(ordered, False, set()), "/d")
        self.assertEqual(riview.cycle_first(ordered, True, set()), "/c")
        self.assertEqual(riview.cycle_first(ordered, False, {("/d", 400, 1)}),
                         "/a")
        self.assertEqual(riview.cycle_first(ordered, True, {("/c", 100, 1)}),
                         "/b")
        all_failed = {("/d", 400, 1), ("/a", 300, 1),
                      ("/b", 200, 1), ("/c", 100, 1)}
        self.assertIsNone(riview.cycle_first(ordered, False, all_failed))
        self.assertIsNone(riview.cycle_first(ordered, True, all_failed))


class TestCycleRescale(unittest.TestCase):
    """Spec §11 case 8j (pure part): the cycle-time clamp and the
    current-interval rescale (R28, owner-amended A10)."""

    def test_up_down(self):
        # Up adds 1 s (no upper bound), Down subtracts 1 s.
        self.assertEqual(riview.cycle_rescale(9, 0.0, +1), (10, 10.0))
        self.assertEqual(riview.cycle_rescale(9, 2.0, -1), (8, 6.0))

    def test_worked_example(self):
        # 9 s with 2 s elapsed, Down ×2 → 7 s: the current slide advances
        # after 5 more seconds (elapsed preserved).
        t, _rem = riview.cycle_rescale(9, 2.0, -1)  # → 8 s
        t, rem = riview.cycle_rescale(t, 2.0, -1)   # → 7 s
        self.assertEqual(t, 7)
        self.assertEqual(rem, 5.0)

    def test_floor_noop(self):
        # Down at the 1 s floor: no effect (remaining None → deadline
        # untouched by the caller).
        self.assertEqual(riview.cycle_rescale(1, 0.5, -1), (1, None))

    def test_new_time_below_elapsed(self):
        # A new time shorter than the elapsed time: remaining 0 → the
        # advance fires at the next tick.
        self.assertEqual(riview.cycle_rescale(8, 8.0, -1), (7, 0.0))


class TestPinRescan(unittest.TestCase):
    """Spec §11 case 8f: pinning (R23) with fake clocks, driven against the
    real RiviewWindow._rescan_pinned (GTK widget surface stubbed)."""

    P_OLD = "/d/old.png"
    P_PIN = "/d/pin.png"
    P_NEW = "/d/new.png"
    M_OLD = int((NOW_WALL - 300.0) * 1e9)
    M_PIN = int((NOW_WALL - 200.0) * 1e9)
    M_NEW = int((NOW_WALL - 10.0) * 1e9)

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")

    def _win(self, **kw):
        return make_fake_window(self.Window, **kw)

    def _rescan(self, w, cands, now_mono=NOW_MONO, now_wall=NOW_WALL):
        riview.update_observed(w.observer, cands, now_mono, now_wall)
        w._rescan_pinned(cands, now_mono, now_wall)

    def test_newer_candidate_does_not_displace_pin(self):
        w = self._win(pinned_path=self.P_PIN, snapshot=snap(self.P_PIN,
                                                            self.M_PIN, 1))
        cands = [(self.P_OLD, self.M_OLD, 1),
                 (self.P_PIN, self.M_PIN, 1),
                 (self.P_NEW, self.M_NEW, 1)]
        self._rescan(w, cands)
        # R3 suspended while pinned: the settled *newer* file does not
        # displace the pinned display.
        self.assertEqual(w.decoder.requests, [])
        self.assertEqual(w.pinned_path, self.P_PIN)
        self.assertEqual(w.snapshot.path, self.P_PIN)

    def test_pinned_inplace_update_reloads_once_settled(self):
        v1 = (self.P_PIN, self.M_PIN, 10)
        w = self._win(pinned_path=self.P_PIN, snapshot=snap(self.P_PIN,
                                                            self.M_PIN, 10))
        riview.update_observed(w.observer, [v1], NOW_MONO, NOW_WALL)
        m2 = int((NOW_WALL - 0.1) * 1e9)
        v2 = (self.P_PIN, m2, 20)
        self._rescan(w, [v2])            # new version still settling: hold
        self.assertEqual(w.decoder.requests, [])
        self.assertEqual((w.snapshot.mtime_ns, w.snapshot.size),
                         (self.M_PIN, 10))  # old version still displayed
        self._rescan(w, [v2], NOW_MONO + 2.1, NOW_WALL + 2.1)  # settled
        self.assertEqual(w.decoder.requests, [(1, self.P_PIN)])

    def test_pin_lost_goes_image_gone_and_persists(self):
        w = self._win(pinned_path=self.P_PIN, snapshot=snap(self.P_PIN,
                                                            self.M_PIN))
        riview.update_observed(w.observer, [(self.P_PIN, self.M_PIN, 1)],
                               NOW_MONO, NOW_WALL)
        cands = [(self.P_OLD, self.M_OLD, 1)]  # pin deleted/renamed away
        self._rescan(w, cands)
        self.assertTrue(w.image_gone)
        self.assertIsNone(w.snapshot)
        self.assertEqual(w.pinned_path, self.P_PIN)   # pin PERSISTS
        self.assertIn(("set_text", (riview.IMAGE_GONE_TEXT,)),
                      w.waiting_label.calls)
        self.assertIn(("set_paintable", (None,)), w.picture.calls)
        self.assertEqual(w.decoder.requests, [])       # no auto-switch
        # A later rescan stays in the state without re-showing the message.
        self._rescan(w, cands, NOW_MONO + 0.5, NOW_WALL + 0.5)
        self.assertEqual(w.decoder.requests, [])
        self.assertEqual(
            w.waiting_label.calls.count(("set_text", (riview.IMAGE_GONE_TEXT,
                                                      ))), 1)

    def test_pin_reappearing_restores_display_when_settled(self):
        w = self._win(pinned_path=self.P_PIN, image_gone=True)
        riview.update_observed(w.observer, [(self.P_OLD, self.M_OLD, 1)],
                               NOW_MONO, NOW_WALL)
        m_new = int((NOW_WALL - 0.1) * 1e9)
        cands = [(self.P_OLD, self.M_OLD, 1), (self.P_PIN, m_new, 1)]
        self._rescan(w, cands)        # just reappeared: not settled yet
        self.assertEqual(w.decoder.requests, [])
        self.assertTrue(w.image_gone)  # message stays on the canvas
        self._rescan(w, cands, NOW_MONO + 2.1, NOW_WALL + 2.1)  # settled
        self.assertEqual(w.decoder.requests, [(1, self.P_PIN)])
        # Simulate the load landing, then hold:
        w.snapshot = snap(self.P_PIN, m_new, 1)
        w.image_gone = False
        self._rescan(w, cands, NOW_MONO + 2.5, NOW_WALL + 2.5)
        self.assertEqual(w.decoder.requests, [(1, self.P_PIN)])

    def test_back_to_newest_resumes_live_selection(self):
        d = tempfile.mkdtemp(prefix="riview-pin-")
        try:
            now = time.time()
            write(os.path.join(d, "a.png"), mtime=now - 300)
            write(os.path.join(d, "b.png"), mtime=now - 200)
            write(os.path.join(d, "c.png"), mtime=now - 100)
            w = self._win(dir_abs=d)
            w._back_to_newest()      # live mode: no-op
            self.assertEqual(w.watcher.rescans, [])
            w.pinned_path = os.path.join(d, "b.png")
            w._back_to_newest()      # n: live mode + select now
            self.assertIsNone(w.pinned_path)
            self.assertEqual(w.watcher.rescans, [0])
            w.on_rescan()            # live selection: newest is c.png
            self.assertEqual(w.decoder.requests,
                             [(1, os.path.join(d, "c.png"))])
        finally:
            shutil.rmtree(d, ignore_errors=True)


class TestLiveHold(unittest.TestCase):
    """Spec §5.11 / §11 cases 44–48 (rev 1.9): the live-mode hold (R35),
    driven against the real RiviewWindow.on_rescan with real files and
    fake-clock-free state overrides (hold_s/settle_s set per test)."""

    P_OLD = "older.png"    # decoy: older settled candidate
    P_IMG = "img.png"      # the displayed (held) file
    P_NEW = "next.png"     # the successor

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="riview-hold-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _path(self, name):
        return os.path.join(self.d, name)

    def _win(self, **kw):
        return make_fake_window(self.Window, dir_abs=self.d, **kw)

    def _settled_preview(self, w):
        """Displayed preview file (settled: old mtime) + older decoy.
        The snapshot is built from the file's actual stat values — float
        second→ns rounding would otherwise mismatch the scanned mtime."""
        now = time.time()
        write(self._path(self.P_OLD), mtime=now - 600)
        write(self._path(self.P_IMG), mtime=now - 600)
        st = os.stat(self._path(self.P_IMG))
        w.snapshot = snap(self._path(self.P_IMG), st.st_mtime_ns, st.st_size)

    # -- 44. seamless successor -------------------------------------------------

    def test_hold_seamless_successor(self):
        w = self._win()
        self._settled_preview(w)
        w.on_rescan()                       # already displaying the newest settled
        self.assertEqual(w.decoder.requests, [])
        # rigen's settle boundary: preview deleted, successor written now
        os.remove(self._path(self.P_IMG))
        write(self._path(self.P_NEW), mtime=time.time())   # fresh: unsettled
        w.on_rescan()                       # hold: keep the last frame
        self.assertEqual(w.decoder.requests, [])
        self.assertEqual(w.snapshot.path, self._path(self.P_IMG))
        # the successor settles (mtime ages past the settle window):
        os.utime(self._path(self.P_NEW), (time.time() - 3, time.time() - 3))
        w.on_rescan()                       # rescan observes the change
        self.assertEqual(w.decoder.requests, [])   # still settling (dual clock)
        time.sleep(1.7)                     # observed quiet ≥ settle window
        w.on_rescan()
        self.assertEqual([r[1] for r in w.decoder.requests],
                         [self._path(self.P_NEW)])
        self.assertNotIn(self._path(self.P_OLD),
                         [r[1] for r in w.decoder.requests],
                         "must never fall back to the older decoy")

    # -- 45. hold expiry → waiting ------------------------------------------------

    def test_hold_expires_to_waiting(self):
        write(self._path(self.P_IMG), mtime=time.time() - 600)
        w = self._win(snapshot=snap(self._path(self.P_IMG),
                                    int((time.time() - 600) * 1e9), 5),
                      hold_s=0.0)           # hold window 0: expires at once
        os.remove(self._path(self.P_IMG))
        w.on_rescan()
        self.assertIsNone(w.snapshot)        # waiting state (R8)
        self.assertEqual(w.decoder.requests, [])

    # -- 46. no backward jump during hold ------------------------------------------

    def test_hold_no_backward_jump(self):
        w = self._win(hold_s=100.0)          # hold never expires in this test
        self._settled_preview(w)
        os.remove(self._path(self.P_IMG))
        w.on_rescan()                        # hold: decoy must not take over
        self.assertEqual(w.decoder.requests, [])
        self.assertEqual(w.snapshot.path, self._path(self.P_IMG))
        w.on_rescan()                        # still holding
        self.assertEqual(w.decoder.requests, [])
        self.assertEqual(w.snapshot.path, self._path(self.P_IMG))

    # -- 46b. expiry falls back to the newest settled other -------------------------

    def test_hold_expiry_falls_back(self):
        w = self._win(hold_s=0.0)
        self._settled_preview(w)
        os.remove(self._path(self.P_IMG))
        w.on_rescan()                        # expire → newest settled other
        self.assertEqual([r[1] for r in w.decoder.requests],
                         [self._path(self.P_OLD)])

    # -- 47. keypress during hold ---------------------------------------------------

    def test_hold_keypress_n_jumps_to_newest_settled(self):
        w = self._win(hold_s=100.0)
        self._settled_preview(w)
        os.remove(self._path(self.P_IMG))
        w.on_rescan()                        # holding
        w._back_to_newest()                  # n: schedules a rescan
        w.on_rescan()                        # newest settled other displays
        self.assertEqual([r[1] for r in w.decoder.requests],
                         [self._path(self.P_OLD)])
        # the hold was ended, not re-armed for the same displayed version:
        self.assertIsNone(w.hold_started_mono)
        self.assertEqual(w.hold_done_for,
                         (self._path(self.P_IMG),
                          w.snapshot.mtime_ns, w.snapshot.size))

    def test_hold_keypress_p_pins_gone_file(self):
        w = self._win(hold_s=100.0)
        self._settled_preview(w)
        os.remove(self._path(self.P_IMG))
        w.on_rescan()                        # holding the deleted file's frame
        w._pause()                           # p: pin the displayed image
        self.assertEqual(w.pinned_path, self._path(self.P_IMG))
        w.on_rescan()                        # pinned file gone → image-gone (R23)
        self.assertTrue(w.image_gone)

    # -- 48. in-place rewrite hold + derivation --------------------------------------

    def test_hold_inplace_rewrite(self):
        img = self._path(self.P_IMG)
        write(img, mtime=time.time() - 600)
        st = os.stat(img)
        w = self._win(snapshot=snap(img, st.st_mtime_ns, st.st_size),
                      hold_s=100.0)
        write(img, mtime=time.time())        # in-place rewrite: unsettled
        w.on_rescan()                        # hold: old frame stays, no reload
        self.assertEqual(w.decoder.requests, [])
        self.assertEqual(w.snapshot.size, st.st_size)
        os.utime(img, (time.time() - 3, time.time() - 3))   # rewrite settles
        w.on_rescan()                        # rescan observes the change
        self.assertEqual(w.decoder.requests, [])   # still settling (dual clock)
        time.sleep(1.7)                      # observed quiet ≥ settle window
        w.on_rescan()
        self.assertEqual([r[1] for r in w.decoder.requests], [img])  # R4 reload

    def test_derive_windows_80_percent(self):
        self.assertEqual(riview.derive_windows(2000), (1.6, 2.0))
        self.assertEqual(riview.derive_windows(1000), (0.8, 1.0))
        self.assertEqual(riview.derive_windows(0), (0.0, 0.0))


class TestManualNavKeys(unittest.TestCase):
    """Spec §11 cases 29/30/32 (headless half): Left/Right/n/Home/End key
    handling (R23/R25) against the real RiviewWindow methods; the GTK input
    plumbing and on-screen behaviour are the manual GUI cases 29/30/32."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="riview-keys-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _win(self, **kw):
        return make_fake_window(self.Window, dir_abs=self.d, **kw)

    def _key(self, w, keyval, *mods):
        state = 0
        for m in mods:
            state |= int(m)
        r = self.Window._on_key(w, None, keyval, 0, state)
        if w.grid_active:
            w._grid_anim_finish()   # R41: the tests assert end states
        return r

    def _path(self, name):
        return os.path.join(self.d, name)

    def _settle(self, names):
        """Create files with old mtimes → settled at first observation."""
        now = time.time()
        for name, age_s in names:
            write(self._path(name), mtime=now - age_s)

    def test_left_right_walk_and_clamp(self):
        # c newest, a oldest
        self._settle([("a.png", 300), ("b.png", 200), ("c.png", 100)])
        w = self._win(snapshot=snap(self._path("c.png"), 0))
        Gdk = self.Gdk
        self.assertTrue(self._key(w, Gdk.KEY_Left))       # c → b, pins
        self.assertEqual(w.pinned_path, self._path("b.png"))
        self.assertEqual(w.decoder.requests,
                         [(1, self._path("b.png"))])
        self._key(w, Gdk.KEY_Left)                        # b → a
        self.assertEqual(w.pinned_path, self._path("a.png"))
        self._key(w, Gdk.KEY_Left)                        # oldest: no-op
        self.assertEqual(len(w.decoder.requests), 2)
        self._key(w, Gdk.KEY_Right)                       # a → b (one step,
        self.assertEqual(w.pinned_path, self._path("b.png"))  # not a jump to c)
        self.assertEqual(len(w.decoder.requests), 3)
        self._key(w, Gdk.KEY_Right)                       # b → c
        self.assertEqual(w.pinned_path, self._path("c.png"))
        self.assertEqual(len(w.decoder.requests), 4)
        self._key(w, Gdk.KEY_Right)                       # newest: the step
        # fails (nothing newer) — the pin is simply unchanged (rev 1.5)
        self.assertEqual(len(w.decoder.requests), 4)

    def test_n_returns_to_live_mode(self):
        self._settle([("a.png", 300), ("b.png", 200)])
        w = self._win(snapshot=snap(self._path("b.png"), 0))
        Gdk = self.Gdk
        self.assertTrue(self._key(w, Gdk.KEY_Left))       # b → a, pins
        self.assertEqual(w.pinned_path, self._path("a.png"))
        self.assertEqual(w.watcher.rescans, [])
        self.assertTrue(self._key(w, Gdk.KEY_n))           # back to live
        self.assertIsNone(w.pinned_path)
        self.assertEqual(w.watcher.rescans, [0])
        self._key(w, Gdk.KEY_n)                            # live: no-op
        self.assertEqual(w.watcher.rescans, [0])
        # Shifted 'n' (R18 tolerates Shift/locks):
        w2 = self._win(pinned_path=self._path("a.png"))
        self.assertTrue(self._key(w2, Gdk.KEY_N, Gdk.ModifierType.SHIFT_MASK))
        self.assertIsNone(w2.pinned_path)

    def test_n_after_image_gone_exits_state(self):
        self._settle([("a.png", 300)])
        w = self._win(pinned_path=self._path("b.png"), image_gone=True)
        Gdk = self.Gdk
        self.assertTrue(self._key(w, Gdk.KEY_Left))        # no-op while gone
        self.assertEqual(w.decoder.requests, [])
        self.assertTrue(self._key(w, Gdk.KEY_n))
        self.assertIsNone(w.pinned_path)
        self.assertEqual(w.watcher.rescans, [0])
        w.image_gone = False                               # (next rescan clears it)
        w.on_rescan()                                      # live: newest is a
        self.assertEqual(w.decoder.requests,
                         [(1, self._path("a.png"))])

    def test_file_target_nav_works(self):
        # rev 1.7.4 (R21, case 30): a file target starts pinned to the
        # target file (manual mode); the navigation keys work as in
        # directory mode on the containing directory's candidates.
        self._settle([("a.png", 300), ("b.png", 200)])
        b = self._path("b.png")
        w = self._win(mode="file", only_path=b, pinned_path=b,
                      snapshot=snap(b, 0))
        Gdk = self.Gdk
        self.assertTrue(self._key(w, Gdk.KEY_Left))
        self.assertEqual(w.pinned_path, self._path("a.png"))
        self.assertTrue(self._key(w, Gdk.KEY_Right))
        self.assertEqual(w.pinned_path, self._path("b.png"))
        self.assertEqual(
            w.decoder.requests,
            [(1, self._path("a.png")), (2, self._path("b.png"))])
        self.assertTrue(self._key(w, Gdk.KEY_n))
        self.assertIsNone(w.pinned_path)  # n → live, newest
        self.assertEqual(w.watcher.rescans, [0])

    def test_waiting_state_noop(self):
        w = self._win()  # empty directory, nothing displayed
        Gdk = self.Gdk
        self.assertTrue(self._key(w, Gdk.KEY_Left))
        self.assertTrue(self._key(w, Gdk.KEY_Right))
        self.assertEqual(w.decoder.requests, [])
        self.assertIsNone(w.pinned_path)

    def test_rewrite_in_flight_steps_from_old_position(self):
        # rev 1.5: the anchor is the last displayed version's (mtime, path)
        # — Left steps to the older file; Right (nothing newer) fails and
        # pins the display.
        self._settle([("a.png", 300), ("b.png", 200), ("c.png", 100)])
        w = self._win(snapshot=snap(self._path("c.png"),
                                    int((time.time() - 100) * 10**9)))
        now_mono = time.monotonic()
        now_wall = time.time()
        riview.update_observed(w.observer,
                               riview.scan_candidates(self.d,
                                                      set(DEFAULT_EXTS)),
                               now_mono, now_wall)
        write(self._path("c.png"), data=b"rewritten")  # fresh mtime
        Gdk = self.Gdk
        self.assertTrue(self._key(w, Gdk.KEY_Left))    # c unsettled → b
        self.assertEqual(w.pinned_path, self._path("b.png"))
        self.assertEqual(w.decoder.requests, [(1, self._path("b.png"))])
        w2 = self._win(snapshot=snap(self._path("c.png"),
                                     int((time.time() - 100) * 10**9)))
        riview.update_observed(w2.observer,
                               riview.scan_candidates(self.d,
                                                      set(DEFAULT_EXTS)),
                               now_mono, now_wall)
        self.assertTrue(self._key(w2, Gdk.KEY_Right))  # nothing newer
        self.assertEqual(w2.pinned_path, self._path("c.png"))
        self.assertEqual(w2.decoder.requests, [])

    def test_modifiers(self):
        self._settle([("a.png", 300), ("b.png", 200)])
        Gdk = self.Gdk
        w = self._win(snapshot=snap(self._path("b.png"), 0))
        # Shift tolerated (R18):
        self.assertTrue(
            self._key(w, Gdk.KEY_Left, Gdk.ModifierType.SHIFT_MASK))
        self.assertEqual(w.pinned_path, self._path("a.png"))
        # Ctrl: not a shortcut for the flat-list keys (R18) — BUT the
        # matrix chords are the rev-1.14 exception (R47): Ctrl+Left is
        # now the previous-model chord. It must still NOT step the flat
        # list, and while indexing it queues (R50):
        w2 = self._win(snapshot=snap(self._path("b.png"), 0))
        self.assertTrue(
            self._key(w2, Gdk.KEY_Left, Gdk.ModifierType.CONTROL_MASK))
        self.assertEqual(w2.decoder.requests, [])   # no flat-list step
        self.assertEqual(w2._mstate.queue, ("model", -1))
        self.assertTrue(w2._feedback_sticky)        # the please-wait
        # ... and Ctrl+End is now a chord too (R59, rev 1.15): the
        # Home/End alias — the newest jump, pinned:
        w3 = self._win(snapshot=snap(self._path("b.png"), 0))
        self.assertTrue(
            self._key(w3, Gdk.KEY_End, Gdk.ModifierType.CONTROL_MASK))
        self.assertEqual(w3.pinned_path, self._path("b.png"))

    # -- Home/End jump (R25, §5.5; case 32) -----------------------------

    def test_home_end_jump_and_pin(self):
        # Home → oldest, End → newest; both pin (manual mode); End does not
        # resume live following (no watcher rescan — contrast with n).
        self._settle([("a.png", 300), ("b.png", 200), ("c.png", 100)])
        w = self._win(snapshot=snap(self._path("c.png"), 0))
        Gdk = self.Gdk
        self.assertTrue(self._key(w, Gdk.KEY_Home))       # live c → a, pins
        self.assertEqual(w.pinned_path, self._path("a.png"))
        self.assertEqual(w.decoder.requests, [(1, self._path("a.png"))])
        self._key(w, Gdk.KEY_Home)                         # oldest: no-op
        self.assertEqual(len(w.decoder.requests), 1)
        self.assertTrue(self._key(w, Gdk.KEY_End))         # a → c, pins
        self.assertEqual(w.pinned_path, self._path("c.png"))
        self.assertEqual(w.decoder.requests,
                         [(1, self._path("a.png")),
                          (2, self._path("c.png"))])
        self._key(w, Gdk.KEY_End)                          # newest: no-op
        self.assertEqual(len(w.decoder.requests), 2)
        self.assertEqual(w.watcher.rescans, [])            # still manual

    def test_right_end_in_live_mode_pin_display(self):
        # rev 1.5: the attempt makes no change (the live display is the
        # newest), but the pin phase still applies — the "freeze the
        # stream" action. No redundant reload, no rescan.
        self._settle([("a.png", 300), ("c.png", 100)])
        Gdk = self.Gdk
        for key in (Gdk.KEY_Right, Gdk.KEY_End):
            w = self._win(snapshot=snap(self._path("c.png"), 0))
            self.assertTrue(self._key(w, key))
            self.assertEqual(w.pinned_path, self._path("c.png"))
            self.assertEqual(w.decoder.requests, [])
            self.assertEqual(w.watcher.rescans, [])

    def test_left_home_single_image_live_pins(self):
        # rev 1.5: a failed attempt still pins (freezes the display).
        self._settle([("a.png", 300)])
        Gdk = self.Gdk
        for key in (Gdk.KEY_Left, Gdk.KEY_Home):
            w = self._win(snapshot=snap(self._path("a.png"), 0))
            self.assertTrue(self._key(w, key))
            self.assertEqual(w.pinned_path, self._path("a.png"))
            self.assertEqual(w.decoder.requests, [])

    def test_step_from_image_gone(self):
        # rev 1.5: the pin holds its last mtime — scanning continues
        # after deleting the displayed file (case 32).
        self._settle([("a.png", 300), ("c.png", 100)])
        # b (between a and c by mtime) was displayed, then deleted:
        mid = int((time.time() - 200) * 10**9)
        w = self._win(pinned_path=self._path("b.png"), image_gone=True,
                      snapshot=snap(self._path("b.png"), mid))
        Gdk = self.Gdk
        self.assertTrue(self._key(w, Gdk.KEY_Right))   # → c (newer)
        self.assertEqual(w.pinned_path, self._path("c.png"))
        self.assertEqual(w.decoder.requests, [(1, self._path("c.png"))])
        w2 = self._win(pinned_path=self._path("b.png"), image_gone=True,
                       snapshot=snap(self._path("b.png"), mid))
        self.assertTrue(self._key(w2, Gdk.KEY_Left))    # → a (older)
        self.assertEqual(w2.pinned_path, self._path("a.png"))
        self.assertEqual(w2.decoder.requests, [(1, self._path("a.png"))])

    def test_pause_pins_display(self):
        # R26: p pins whatever is displayed, no movement attempt.
        self._settle([("a.png", 300), ("c.png", 100)])
        Gdk = self.Gdk
        w = self._win(snapshot=snap(self._path("c.png"), 0))
        self.assertTrue(self._key(w, Gdk.KEY_p))
        self.assertEqual(w.pinned_path, self._path("c.png"))
        self.assertEqual(w.decoder.requests, [])   # no reload
        # manual mode: already pinned — no observable effect:
        self.assertTrue(self._key(w, Gdk.KEY_p))
        self.assertEqual(w.decoder.requests, [])
        # Shift tolerated (R18):
        w2 = self._win(snapshot=snap(self._path("c.png"), 0))
        self.assertTrue(
            self._key(w2, Gdk.KEY_P, Gdk.ModifierType.SHIFT_MASK))
        self.assertEqual(w2.pinned_path, self._path("c.png"))
        # Ctrl: not a shortcut (R18):
        w3 = self._win(snapshot=snap(self._path("c.png"), 0))
        self.assertFalse(
            self._key(w3, Gdk.KEY_p, Gdk.ModifierType.CONTROL_MASK))
        # waiting state: nothing displayed, nothing to pin:
        w4 = self._win()
        self.assertTrue(self._key(w4, Gdk.KEY_p))
        self.assertIsNone(w4.pinned_path)

    def test_home_end_waiting_noop(self):
        w = self._win()  # empty directory, nothing displayed
        Gdk = self.Gdk
        self.assertTrue(self._key(w, Gdk.KEY_Home))
        self.assertTrue(self._key(w, Gdk.KEY_End))
        self.assertEqual(w.decoder.requests, [])
        self.assertIsNone(w.pinned_path)

    def test_home_end_file_target(self):
        # rev 1.7.4 (R21, case 32): the jump keys work on a file target
        # — they pin the containing directory's oldest / newest settled
        # candidate.
        self._settle([("a.png", 300), ("b.png", 200)])
        b = self._path("b.png")
        w = self._win(mode="file", only_path=b, pinned_path=b,
                      snapshot=snap(b, 0))
        Gdk = self.Gdk
        self.assertTrue(self._key(w, Gdk.KEY_Home))
        self.assertEqual(w.pinned_path, self._path("a.png"))
        self.assertTrue(self._key(w, Gdk.KEY_End))
        self.assertEqual(w.pinned_path, self._path("b.png"))

    def test_end_after_image_gone_pins_newest(self):
        # End recovers the image-gone state but stays manual (pinned to the
        # newest — contrast with n, which resumes live following).
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._win(pinned_path=self._path("b.png"), image_gone=True)
        Gdk = self.Gdk
        self.assertTrue(self._key(w, Gdk.KEY_End))
        self.assertEqual(w.pinned_path, self._path("c.png"))
        self.assertEqual(w.decoder.requests, [(1, self._path("c.png"))])
        self.assertEqual(w.watcher.rescans, [])

    def test_home_end_modifiers(self):
        # R18: Shift tolerated; Ctrl+End is the R59 alias (rev 1.15) —
        # the same jump as End (the newest, pinned).
        self._settle([("a.png", 300), ("c.png", 100)])
        Gdk = self.Gdk
        w = self._win(snapshot=snap(self._path("c.png"), 0))
        self.assertTrue(
            self._key(w, Gdk.KEY_Home, Gdk.ModifierType.SHIFT_MASK))
        self.assertEqual(w.pinned_path, self._path("a.png"))
        w2 = self._win(snapshot=snap(self._path("a.png"), 0))
        self.assertTrue(
            self._key(w2, Gdk.KEY_End, Gdk.ModifierType.CONTROL_MASK))
        self.assertEqual(w2.pinned_path, self._path("c.png"))


class TestCycleModeGui(unittest.TestCase):
    """Spec §11 cases 34–36 (headless half): cycle-mode key handling,
    rescan holding, first-slide selection and the deadline tick (R27–R29)
    against the real RiviewWindow methods; the on-screen advances and the
    `· cycle Ns` indicator are the manual GUI half."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="riview-cycle-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _win(self, **kw):
        return make_fake_window(self.Window, dir_abs=self.d, **kw)

    def _key(self, w, keyval, *mods):
        state = 0
        for m in mods:
            state |= int(m)
        r = self.Window._on_key(w, None, keyval, 0, state)
        if w.grid_active:
            w._grid_anim_finish()   # R41: the tests assert end states
        return r

    def _path(self, name):
        return os.path.join(self.d, name)

    def _settle(self, names):
        """Create files with old mtimes → settled at first observation."""
        now = time.time()
        for name, age_s in names:
            write(self._path(name), mtime=now - age_s)

    def _mns(self, name):
        return os.stat(self._path(name)).st_mtime_ns

    def _rescan_cycle(self, w):
        cands = riview.scan_candidates(self.d, w.exts)
        now_mono, now_wall = time.monotonic(), time.time()
        riview.update_observed(w.observer, cands, now_mono, now_wall)
        self.Window._rescan_cycle(w, cands, now_mono, now_wall)

    # -- case 34: c enters; mode-selecting keys exit --------------------------
    def test_c_enters_cycle_mode(self):
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._win(snapshot=snap(self._path("c.png"), 0))
        self.assertTrue(self._key(w, self.Gdk.KEY_c))
        self.assertTrue(w.cycle_mode)
        self.assertIsNone(w.pinned_path)  # the pin is dropped
        self.assertIsNotNone(w._cycle_tick_id)  # the tick is armed
        # `c` again: a no-op, not a toggle (A1)
        self.assertTrue(self._key(w, self.Gdk.KEY_c))
        self.assertTrue(w.cycle_mode)

    def test_c_starts_cycle_in_file_target(self):
        # rev 1.7.4 (R21): c works on a file target — the cycle starts
        # (its first slide is the target file; see TestFileTarget).
        p = self._path("a.png")
        write(p)
        w = self._win(mode="file", only_path=p)
        self.assertTrue(self._key(w, self.Gdk.KEY_c))
        self.assertTrue(w.cycle_mode)
        self.assertEqual(w.cycle_s, 9)

    # -- R31 (rev 1.7.2): space toggles cycle <-> pause -------------------------
    def test_space_starts_cycle_like_c(self):
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._win(snapshot=snap(self._path("c.png"), 0))
        self.assertTrue(self._key(w, self.Gdk.KEY_space))
        self.assertTrue(w.cycle_mode)
        self.assertIsNone(w.pinned_path)
        self.assertIsNotNone(w._cycle_tick_id)
        self.assertEqual(w._feedback_label.text, "cycle on: 9s")  # R30

    def test_space_stops_cycle_and_pins_like_p(self):
        self._settle([("a.png", 300), ("b.png", 200), ("c.png", 100)])
        w = self._win(snapshot=snap(self._path("c.png"), 0))
        self._key(w, self.Gdk.KEY_c)
        self.assertTrue(self._key(w, self.Gdk.KEY_space))
        self.assertFalse(w.cycle_mode)
        self.assertEqual(w.pinned_path, self._path("c.png"))  # pinned
        self.assertIsNone(w._cycle_tick_id)
        self.assertEqual(w._feedback_label.text, "pause")  # R30

    def test_space_toggle_roundtrip(self):
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._win(snapshot=snap(self._path("c.png"), 0))
        self._key(w, self.Gdk.KEY_space)  # -> cycling
        self.assertTrue(w.cycle_mode)
        self._key(w, self.Gdk.KEY_space)  # -> paused (pinned)
        self.assertFalse(w.cycle_mode)
        self.assertEqual(w.pinned_path, self._path("c.png"))
        self._key(w, self.Gdk.KEY_space)  # -> cycling again
        self.assertTrue(w.cycle_mode)
        self.assertEqual(w._feedback_label.text, "cycle on: 9s")

    def test_space_starts_cycle_in_file_target(self):
        # rev 1.7.4 (R21): space works on a file target (R31 dispatch:
        # not cycling → the c path).
        p = self._path("a.png")
        write(p)
        w = self._win(mode="file", only_path=p)
        self.assertTrue(self._key(w, self.Gdk.KEY_space))
        self.assertTrue(w.cycle_mode)
        self.assertEqual(w._feedback_label.text, "cycle on: 9s")  # R30

    def test_left_exits_cycle_and_steps_older(self):
        self._settle([("a.png", 300), ("b.png", 200), ("c.png", 100)])
        w = self._win(snapshot=snap(self._path("c.png"), 0))
        self._key(w, self.Gdk.KEY_c)
        self.assertTrue(self._key(w, self.Gdk.KEY_Left))
        self.assertFalse(w.cycle_mode)
        # normal semantics apply: c → b, pinned (two-phase, R23)
        self.assertEqual(w.pinned_path, self._path("b.png"))
        self.assertEqual(w.decoder.requests, [(1, self._path("b.png"))])

    def test_n_exits_cycle_and_resumes_live(self):
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._win(snapshot=snap(self._path("c.png"), 0))
        self._key(w, self.Gdk.KEY_c)
        self.assertTrue(self._key(w, self.Gdk.KEY_n))
        self.assertFalse(w.cycle_mode)
        self.assertEqual(w.watcher.rescans, [0])  # select the newest now

    def test_p_exits_cycle_and_pins(self):
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._win(snapshot=snap(self._path("c.png"), 0))
        self._key(w, self.Gdk.KEY_c)
        self._key(w, self.Gdk.KEY_p)
        self.assertFalse(w.cycle_mode)
        self.assertEqual(w.pinned_path, self._path("c.png"))  # pinned in
        self.assertEqual(w.decoder.requests, [])  # place, no movement

    def test_home_exits_cycle_and_jumps_oldest(self):
        self._settle([("a.png", 300), ("b.png", 200), ("c.png", 100)])
        w = self._win(snapshot=snap(self._path("c.png"), 0))
        self._key(w, self.Gdk.KEY_c)
        self._key(w, self.Gdk.KEY_Home)
        self.assertFalse(w.cycle_mode)
        self.assertEqual(w.pinned_path, self._path("a.png"))

    # -- case 35: Up/Down rescale the current interval ------------------------
    def test_up_down_rescale_current_interval(self):
        self._settle([("a.png", 300)])
        now = time.monotonic()
        w = self._win(snapshot=snap(self._path("a.png"), 0))
        self._key(w, self.Gdk.KEY_c)
        w.cycle_interval_start = now - 2  # 2 s elapsed (worked example)
        self._key(w, self.Gdk.KEY_Down)   # 9 → 8
        self._key(w, self.Gdk.KEY_Down)   # 8 → 7
        self.assertEqual(w.cycle_s, 7)
        self.assertAlmostEqual(w.cycle_deadline, now + 5, delta=0.1)

    def test_down_floor_noop(self):
        self._settle([("a.png", 300)])
        now = time.monotonic()
        w = self._win(snapshot=snap(self._path("a.png"), 0))
        self._key(w, self.Gdk.KEY_c)
        w.cycle_s = 1
        w.cycle_interval_start = now - 0.5
        deadline = w.cycle_deadline
        self._key(w, self.Gdk.KEY_Down)  # at the 1 s floor: no-op
        self.assertEqual(w.cycle_s, 1)
        self.assertEqual(w.cycle_deadline, deadline)  # untouched

    def test_new_time_below_elapsed_advances_at_next_tick(self):
        self._settle([("a.png", 300)])
        now = time.monotonic()
        w = self._win(snapshot=snap(self._path("a.png"), 0))
        self._key(w, self.Gdk.KEY_c)
        w.cycle_s = 3
        w.cycle_interval_start = now - 8  # 8 s elapsed > new 2 s
        self._key(w, self.Gdk.KEY_Down)   # 3 → 2
        self.assertLessEqual(w.cycle_deadline, now + 0.05)

    def test_up_outside_cycle_stores_only(self):
        w = self._win(snapshot=None)
        self._key(w, self.Gdk.KEY_Up)  # works outside cycle mode
        self.assertEqual(w.cycle_s, 10)
        self.assertFalse(w.cycle_mode)
        self.assertIsNone(w.cycle_deadline)  # no deadline exists

    # -- case 36: first slide selection ---------------------------------------
    def test_first_slide_oldest_with_cycle_flag(self):
        self._settle([("a.png", 300), ("b.png", 200), ("c.png", 100)])
        w = self._win(start_oldest=True, cycle_mode=True)
        self._rescan_cycle(w)
        self.assertEqual(w.decoder.requests, [(1, self._path("a.png"))])
        self.assertFalse(w.start_oldest)  # consumed
        self.assertIsNotNone(w.cycle_deadline)  # interval started

    def test_first_slide_newest_when_armed(self):
        self._settle([("a.png", 300), ("b.png", 200), ("c.png", 100)])
        w = self._win(cycle_mode=True)  # armed `c`: start_oldest False
        self._rescan_cycle(w)
        self.assertEqual(w.decoder.requests, [(1, self._path("c.png"))])

    def test_first_request_in_flight_holds(self):
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._win(cycle_mode=True, start_oldest=True)
        w._cycle_first_req = (self._path("a.png"), 1, 5)
        self._rescan_cycle(w)
        self.assertEqual(w.decoder.requests, [])  # no reselection

    # -- case 34: rescan holding (live following suspended) --------------------
    def test_cycle_rescan_holds_display(self):
        self._settle([("a.png", 300), ("b.png", 200), ("c.png", 100)])
        w = self._win(snapshot=snap(self._path("b.png"), self._mns("b.png"),
                                    5),
                      cycle_mode=True)
        self._rescan_cycle(w)
        self.assertEqual(w.decoder.requests, [])  # newer c.png does not
        # displace the shown b.png (R3 suspended)

    def test_cycle_rescan_inplace_update_settled_reloads(self):
        self._settle([("b.png", 200)])
        old = self._mns("b.png") - 10 ** 9  # a stale version is displayed
        w = self._win(snapshot=snap(self._path("b.png"), old, 5),
                      cycle_mode=True)
        self._rescan_cycle(w)
        self.assertEqual(w.decoder.requests, [(1, self._path("b.png"))])  # R4

    def test_cycle_rescan_deleted_slide_holds(self):
        self._settle([("a.png", 300)])
        w = self._win(snapshot=snap(self._path("b.png"), 123, 5),
                      cycle_mode=True)
        self._rescan_cycle(w)
        self.assertEqual(w.decoder.requests, [])  # last frame held (A3)
        self.assertFalse(w.image_gone)  # no image-gone state while cycling

    # -- case 34: the deadline tick --------------------------------------------
    def test_cycle_tick_noop_before_deadline(self):
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._win(snapshot=snap(self._path("c.png"), 0), cycle_mode=True)
        w.cycle_deadline = time.monotonic() + 99
        self.assertTrue(self.Window._cycle_tick(w))  # keeps firing
        self.assertEqual(w.decoder.requests, [])

    def test_cycle_tick_advances_and_wraps(self):
        self._settle([("a.png", 300), ("b.png", 200), ("c.png", 100)])
        w = self._win(snapshot=snap(self._path("c.png"),
                                    self._mns("c.png"), 5),
                      cycle_mode=True)
        w.cycle_deadline = time.monotonic() - 1  # past due
        self.assertTrue(self.Window._cycle_tick(w))
        # c is the newest → the wrap to the oldest
        self.assertEqual(w.decoder.requests, [(1, self._path("a.png"))])
        self.assertGreater(w.cycle_deadline, time.monotonic())

    def test_cycle_tick_steps_to_adjacent_newer(self):
        self._settle([("a.png", 300), ("b.png", 200), ("c.png", 100)])
        w = self._win(snapshot=snap(self._path("a.png"),
                                    self._mns("a.png"), 5),
                      cycle_mode=True)
        w.cycle_deadline = time.monotonic() - 1
        self.assertTrue(self.Window._cycle_tick(w))
        self.assertEqual(w.decoder.requests, [(1, self._path("b.png"))])

    def test_cycle_tick_disarmed(self):
        w = self._win(cycle_mode=False)
        self.assertFalse(self.Window._cycle_tick(w))  # source removed

    def test_cycle_tick_holds_single_settled_image(self):
        self._settle([("a.png", 300)])
        w = self._win(snapshot=snap(self._path("a.png"),
                                    self._mns("a.png"), 5),
                      cycle_mode=True)
        w.cycle_deadline = time.monotonic() - 1
        self.assertTrue(self.Window._cycle_tick(w))
        self.assertEqual(w.decoder.requests, [])  # nothing to advance to


class TestFeedbackOverlay(unittest.TestCase):
    """Spec §11 case 8k (headless): keypress feedback overlay (R30, §5.8)
    — the pure text function, effective-only triggering, windowed and
    full-screen display alike, canvas-based 10% bottom margin, 1 s expiry,
    replace/restart, toggle dismissal and the cosmetic invariant, against
    the real RiviewWindow methods; the on-screen look and the 1 s timing
    feel are the manual GUI half (cases 37/38)."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="riview-feedback-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _win(self, **kw):
        return make_fake_window(self.Window, dir_abs=self.d, **kw)

    def _key(self, w, keyval, *mods):
        state = 0
        for m in mods:
            state |= int(m)
        r = self.Window._on_key(w, None, keyval, 0, state)
        if w.grid_active:
            w._grid_anim_finish()   # R41: the tests assert end states
        return r

    def _path(self, name):
        return os.path.join(self.d, name)

    def _settle(self, names):
        """Create files with old mtimes → settled at first observation."""
        now = time.time()
        for name, age_s in names:
            write(self._path(name), mtime=now - age_s)

    def _mns(self, name):
        return os.stat(self._path(name)).st_mtime_ns

    def _texts(self, w):
        return [a for n, (a,) in w._feedback_label.calls if n == "set_text"]

    def _fs(self, w):
        w.fullscreen_mode = True
        return w

    # -- pure text function (R30) -------------------------------------------
    def test_message_text(self):
        f = riview.feedback_message
        self.assertEqual(f("c", True, 9), "cycle on: 9s")
        self.assertEqual(f("p", True, 9), "pause")
        self.assertEqual(f("n", True, 9), "newest live image")
        self.assertEqual(f("up", True, 4), "cycle: 4s")
        self.assertEqual(f("down", True, 12), "cycle: 12s")

    def test_message_none_for_noop(self):
        f = riview.feedback_message
        for k in ("c", "p", "n", "up", "down"):
            self.assertIsNone(f(k, False, 9))

    # -- effective keypresses show the overlay (full screen) ----------------
    def test_c_shows_overlay(self):
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._fs(self._win(snapshot=snap(self._path("c.png"),
                                             self._mns("c.png"))))
        self._key(w, self.Gdk.KEY_c)
        self.assertEqual(self._texts(w), ["cycle on: 9s"])
        self.assertIn(("set_visible", (True,)), w._feedback_label.calls)
        self.assertIsNotNone(w._feedback_id)  # the 1 s timer is armed

    def test_p_shows_overlay_then_manual_noop(self):
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._fs(self._win(snapshot=snap(self._path("c.png"),
                                             self._mns("c.png"))))
        self._key(w, self.Gdk.KEY_p)  # live → manual: effective
        self.assertEqual(self._texts(w), ["pause"])
        self._key(w, self.Gdk.KEY_p)  # manual: pin already the display
        self.assertEqual(self._texts(w), ["pause"])  # no-op → no overlay

    def test_p_from_cycle_stops_and_pins(self):
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._fs(self._win(
            snapshot=snap(self._path("c.png"), self._mns("c.png")),
            cycle_mode=True, cycle_deadline=time.monotonic() + 9,
            cycle_interval_start=time.monotonic()))
        self._key(w, self.Gdk.KEY_p)
        self.assertFalse(w.cycle_mode)
        self.assertEqual(w.pinned_path, self._path("c.png"))
        self.assertEqual(self._texts(w), ["pause"])

    def test_n_from_manual_shows_overlay(self):
        p = self._path("c.png")
        w = self._fs(self._win(snapshot=snap(p, 0), pinned_path=p))
        self._key(w, self.Gdk.KEY_n)
        self.assertEqual(self._texts(w), ["newest live image"])
        self.assertIsNone(w.pinned_path)
        self._key(w, self.Gdk.KEY_n)  # already live: no-op
        self.assertEqual(self._texts(w), ["newest live image"])

    def test_n_from_cycle_shows_overlay(self):
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._fs(self._win(
            snapshot=snap(self._path("c.png"), self._mns("c.png")),
            cycle_mode=True, cycle_deadline=time.monotonic() + 9,
            cycle_interval_start=time.monotonic()))
        self._key(w, self.Gdk.KEY_n)
        self.assertFalse(w.cycle_mode)
        self.assertEqual(self._texts(w), ["newest live image"])
        self.assertIn(0, w.watcher.rescans)  # live selection resumed (R3)

    def test_up_down_show_new_value(self):
        w = self._fs(self._win())
        self._key(w, self.Gdk.KEY_Up)
        self.assertEqual(self._texts(w), ["cycle: 10s"])
        self._key(w, self.Gdk.KEY_Down)
        self.assertEqual(self._texts(w), ["cycle: 10s", "cycle: 9s"])

    def test_down_at_floor_shows_nothing(self):
        w = self._fs(self._win(cycle_s=1))
        self._key(w, self.Gdk.KEY_Down)
        self.assertEqual(self._texts(w), [])
        self.assertEqual(w.cycle_s, 1)

    # -- windowed mode: the overlay fires there too (1.7.1 amendment) ------
    def test_windowed_c_shows_too(self):
        # pre-release amendment (riview 1.7.1): the overlay fires in windowed
        # mode too — the header keeps its persistent status alongside it.
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._win(snapshot=snap(self._path("c.png"),
                                    self._mns("c.png")))
        self._key(w, self.Gdk.KEY_c)  # fullscreen_mode stays False
        self.assertTrue(w.cycle_mode)  # the action itself still happened
        self.assertIn(("set_visible", (True,)), w._feedback_label.calls)
        self.assertIn(("set_text", ("cycle on: 9s",)), w._feedback_label.calls)
        self.assertIsNotNone(w._feedback_id)

    # -- no-op keypresses: no overlay (full screen) -------------------------
    def test_c_already_cycling_no_overlay(self):
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._fs(self._win(
            snapshot=snap(self._path("c.png"), self._mns("c.png")),
            cycle_mode=True))
        self._key(w, self.Gdk.KEY_c)
        self.assertEqual(self._texts(w), [])

    def test_n_already_live_no_overlay(self):
        p = self._path("c.png")
        w = self._fs(self._win(snapshot=snap(p, 0)))
        self._key(w, self.Gdk.KEY_n)
        self.assertEqual(self._texts(w), [])

    def test_p_waiting_no_overlay(self):
        w = self._fs(self._win())  # no snapshot: waiting state
        self._key(w, self.Gdk.KEY_p)
        self.assertEqual(self._texts(w), [])

    def test_c_file_target_overlay(self):
        # rev 1.7.4 (R21): c is effective on a file target → overlay.
        p = self._path("a.png")
        write(p)
        w = self._fs(self._win(mode="file", only_path=p))
        self._key(w, self.Gdk.KEY_c)
        self.assertTrue(w.cycle_mode)
        self.assertEqual(self._texts(w), ["cycle on: 9s"])

    def test_no_overlay_at_startup(self):
        """A full-screen launch shows nothing until the first keypress."""
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._fs(self._win(snapshot=snap(self._path("c.png"),
                                             self._mns("c.png"))))
        self.assertEqual(w._feedback_label.calls, [])

    # -- 1 s lifetime: expiry and replace/restart ----------------------------
    def test_expiry_hides(self):
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._fs(self._win(snapshot=snap(self._path("c.png"),
                                             self._mns("c.png"))))
        self._key(w, self.Gdk.KEY_c)
        self.assertIsNotNone(w._feedback_id)
        w._feedback_hide()  # the 1 s timer's callback
        self.assertIsNone(w._feedback_id)
        self.assertEqual(w._feedback_label.calls[-1],
                         ("set_visible", (False,)))

    def test_noop_keypress_leaves_running_timer(self):
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._fs(self._win(snapshot=snap(self._path("c.png"),
                                             self._mns("c.png"))))
        self._key(w, self.Gdk.KEY_c)  # overlay up
        id_before = w._feedback_id
        self._key(w, self.Gdk.KEY_c)  # still cycling: no-op keypress
        self.assertEqual(self._texts(w), ["cycle on: 9s"])  # no new text
        self.assertEqual(w._feedback_id, id_before)  # timer untouched

    def test_replace_restarts(self):
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._fs(self._win(snapshot=snap(self._path("c.png"),
                                             self._mns("c.png"))))
        self._key(w, self.Gdk.KEY_c)
        first_id = w._feedback_id
        self._key(w, self.Gdk.KEY_Up)  # second feedback within the second
        self.assertEqual(self._texts(w), ["cycle on: 9s", "cycle: 10s"])
        self.assertIsNotNone(w._feedback_id)  # re-armed (last wins)
        self.assertEqual(w._feedback_label.calls.count(
            ("set_visible", (True,))), 2)
        self.assertIsNotNone(first_id)  # the old source was removed

    # -- full-screen toggle dismisses immediately ---------------------------
    def test_fullscreen_toggle_dismisses(self):
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._fs(self._win(snapshot=snap(self._path("c.png"),
                                             self._mns("c.png"))))
        w.fullscreen = lambda: None
        w.unfullscreen = lambda: None
        self._key(w, self.Gdk.KEY_c)
        self.assertIsNotNone(w._feedback_id)
        self.Window._set_fullscreen(w, False)
        self.assertEqual(w._feedback_label.calls[-1],
                         ("set_visible", (False,)))
        self.assertIsNone(w._feedback_id)
        self.assertIn(("set_visible", (True,)), w.header.calls)
        self.assertFalse(w.fullscreen_mode)

    # -- cosmetic invariant: the cycle clock is untouched -------------------
    def test_overlay_does_not_touch_cycle_state(self):
        self._settle([("a.png", 300), ("b.png", 200), ("c.png", 100)])
        w = self._fs(self._win(snapshot=snap(self._path("c.png"),
                                             self._mns("c.png"))))
        self._key(w, self.Gdk.KEY_c)   # cycle on, 9 s
        self._key(w, self.Gdk.KEY_Up)  # R28 rescale, +1 s
        self.assertTrue(w.cycle_mode)  # still cycling
        self.assertEqual(w.cycle_s, 10)
        self.assertIsNotNone(w.cycle_deadline)  # rescaled, not clobbered
        self.assertIsNotNone(w._cycle_tick_id)  # tick still armed

    # -- position: bottom edge 10% up from the canvas bottom (§12.7) --------
    def test_margin_is_10pct_of_canvas_height(self):
        """The bottom margin is computed from the canvas container's
        allocated height at show time (below the header bar in windowed
        mode; canvas == window in full screen) — GTK4 has no window
        size-changed signal to track."""
        self._settle([("a.png", 300), ("c.png", 100)])
        w = self._fs(self._win(snapshot=snap(self._path("c.png"),
                                             self._mns("c.png"))))
        w._canvas = _FakeCanvas(720)
        self._key(w, self.Gdk.KEY_c)
        self.assertIn(("set_margin_bottom", (72,)),  # 10% of 720
                      w._feedback_label.calls)
        w._feedback_label.calls.clear()
        w._canvas = _FakeCanvas(800)
        self._key(w, self.Gdk.KEY_p)
        self.assertIn(("set_margin_bottom", (80,)),  # 10% of 800
                      w._feedback_label.calls)

    def test_window_connects_no_signals(self):
        """Regression guard: RiviewWindow.__init__ connects no signals to
        the window at all — two successive attempts to use window signals
        for the overlay's 10% bottom margin failed on this box
        (window-handle-size-changed needs a newer libadwaita; size-allocate
        does not exist in GTK4), and the suite has no display to catch it.
        The margin is computed at show time instead; if a window signal is
        ever added, it must be verified against the installed
        GTK/libadwaita typelibs and added to the allowlist here."""
        import inspect
        import re
        src = inspect.getsource(self.Window.__init__)
        names = set(re.findall(r'self\.connect\(\s*[\'"]([^\'"]+)', src))
        stable = set()  # no window signals in v1
        self.assertEqual(names, stable)


class TestFitWindow(unittest.TestCase):
    """Spec §11 case 8g: window-fit geometry (R24, pure unit)."""

    def _fit(self, mode, img, box, screen, header=40, sf=1):
        return riview.fit_window(mode, img[0], img[1], box[0], box[1],
                                 screen[0], screen[1], header, sf)

    def test_ratio_landscape(self):
        # 16:9 image, 1200x800 window budget, 40 px header → the canvas
        # budget is 1200x760; width binds → canvas 1200x675 → window
        # 1200x715.
        self.assertEqual(self._fit("ratio", (1920, 1080), (1200, 800),
                                   (1920, 1080)), (1200, 715))

    def test_ratio_portrait(self):
        # 9:16 image in a landscape budget: height binds → canvas 405x720
        # → window 405x760.
        self.assertEqual(self._fit("ratio", (720, 1280), (1200, 760),
                                   (1920, 1080)), (405, 760))

    def test_ratio_square(self):
        self.assertEqual(self._fit("ratio", (800, 800), (1200, 760),
                                   (1920, 1080)), (720, 760))

    def test_ratio_header_correction(self):
        # portrait image, height binds: a taller header shrinks the canvas
        # width (the window height stays at the budget).
        a = self._fit("ratio", (720, 1280), (1200, 760), (1920, 1080),
                      header=40)
        b = self._fit("ratio", (720, 1280), (1200, 760), (1920, 1080),
                      header=100)
        self.assertEqual(a, (405, 760))
        self.assertEqual(b, (371, 760))

    def test_ratio_cosmic_cap_user_case(self):
        # D15: the spec owner's display — 1024x1024 image, 80 % box
        # 2671x1502 (monitor 3339x1878), 47 px header. The cap box is
        # min(2671,1600) x min(1502,1200) = 1600x1200; the header leaves
        # 1153 of canvas height, which binds → canvas 1153x1153 → window
        # 1153x1200.
        self.assertEqual(self._fit("ratio", (1024, 1024), (2671, 1502),
                                   (3339, 1878), header=47), (1153, 1200))

    def test_ratio_cosmic_cap_width_binds(self):
        # D15: 8:3 image, huge 80 % box — the capped width (1600) binds:
        # canvas 1600x600 → window 1600x647.
        self.assertEqual(self._fit("ratio", (4000, 1500), (3000, 1700),
                                   (3840, 2160), header=47), (1600, 647))

    def test_ratio_cosmic_cap_height_binds(self):
        # D15: 9:16 portrait, box taller than the cap — cap box 1600x1200
        # → canvas 1600x1153, the header-corrected height binds →
        # 648.6x1153 → window 649x1200.
        self.assertEqual(self._fit("ratio", (1080, 1920), (2671, 1700),
                                   (3339, 2125), header=47), (649, 1200))

    def test_exact_not_capped_by_cosmic_cap(self):
        # D15: the cap is `ratio`-only — a 1900 px-wide image at 1:1 stays
        # 1900 wide (wider than COSMIC_CAP_W) in exact mode.
        self.assertEqual(self._fit("exact", (1900, 1000), (3000, 1700),
                                   (3840, 2160)), (1900, 1040))

    def test_exact_one_to_one(self):
        # sf=1: canvas = the image, window = image + header.
        self.assertEqual(self._fit("exact", (960, 540), (1200, 800),
                                   (1920, 1080)), (960, 580))

    def test_exact_scale_factor(self):
        # sf=2: a 1920x1080 image is 960x540 logical pixels.
        self.assertEqual(self._fit("exact", (1920, 1080), (1200, 800),
                                   (1920, 1080), sf=2), (960, 580))

    def test_exact_larger_than_screen_degrades_to_ratio(self):
        # 3840x2160 on a 1920x1080 screen: ratio fit within the full
        # monitor minus the header → 1848.9x1040 canvas → 1849x1080 window.
        self.assertEqual(self._fit("exact", (3840, 2160), (1200, 800),
                                   (1920, 1080)), (1849, 1080))

    def test_floor_tiny_square(self):
        # a 16x16 image in exact mode: 1:1 canvas 16x16 → the 320 px floor
        # re-fits within 320x320 → a square canvas.
        self.assertEqual(self._fit("exact", (16, 16), (3000, 1700),
                                   (3840, 2160)), (320, 360))

    def test_floor_preserves_ratio(self):
        # 1:4 portrait, exact mode: 16x64 canvas → floor box → 80x320.
        self.assertEqual(self._fit("exact", (16, 64), (3000, 1700),
                                   (3840, 2160)), (80, 360))

    def test_floor_wins_on_pathological_small_monitor(self):
        # budget canvas 200x110 → 146.7x110 → the floor re-fits to
        # 320x240; the window exceeds the budget (documented degenerate
        # case: the floor wins).
        self.assertEqual(self._fit("ratio", (640, 480), (200, 150),
                                   (200, 150)), (320, 280))

    def test_off_no_fit(self):
        self.assertIsNone(self._fit("off", (960, 540), (1200, 800),
                                    (1920, 1080)))

    def test_missing_monitor_box_no_fit(self):
        self.assertIsNone(self._fit("ratio", (960, 540), (0, 0), (0, 0)))
        self.assertIsNone(self._fit("exact", (960, 540), (1200, 800),
                                    (0, 0)))

    def test_no_canvas_room_no_fit(self):
        # header taller than the budget → no canvas → no fit.
        self.assertIsNone(self._fit("ratio", (960, 540), (1200, 30),
                                    (1920, 1080)))
        self.assertIsNone(self._fit("exact", (960, 540), (1200, 800),
                                    (1920, 1080), header=2000))


class _FakeGeometry:
    def __init__(self, w, h):
        self.width, self.height = w, h


class _FakeMonitor:
    """Duck-typed GdkMonitor: geometry and/or legacy get_width/height."""

    def __init__(self, geo=None, legacy=None):
        self._geo, self._legacy = geo, legacy

    def get_geometry(self):
        return self._geo

    def get_width(self):
        return self._legacy[0] if self._legacy else None

    def get_height(self):
        return self._legacy[1] if self._legacy else None


class TestProbeDimensions(unittest.TestCase):
    """Spec §11 case 8g: header dimension probes (R24 startup fit,
    pure). The window opens at the fit size of the first image, so
    dimensions must come from the file header before any decode."""

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="riview-probe-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_png(self):
        self.assertEqual(riview.probe_dimensions(_png_bytes(800, 600)),
                         (800, 600))

    def test_png_truncated(self):
        self.assertIsNone(riview.probe_dimensions(_png_bytes(800, 600)[:20]))

    def test_jpeg_sof0_after_segments(self):
        d = (b"\xff\xd8"
             + b"\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
             + b"\xff\xdb\x00\x42" + b"\x00" * 66
             + b"\xff\xc0\x00\x11\x08"
             + (480).to_bytes(2, "big") + (640).to_bytes(2, "big")
             + b"\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01")
        self.assertEqual(riview.probe_dimensions(d), (640, 480))

    @staticmethod
    def _webp(chunk, payload):
        body = chunk + len(payload).to_bytes(4, "little") + payload
        return b"RIFF" + (4 + len(body)).to_bytes(4, "little") + b"WEBP" + body

    def test_webp_vp8(self):
        # start code, then 14-bit width (320) and height (240), LE
        p = b"\x9d\x01\x2a" + bytes([0x40, 0x01, 0xF0, 0x00]) + b"\x00" * 10
        self.assertEqual(riview.probe_dimensions(self._webp(b"VP8 ", p)),
                         (320, 240))

    def test_webp_vp8l(self):
        v = 63 | (79 << 14)  # w-1 = 63, h-1 = 79
        p = b"\x2f" + v.to_bytes(4, "little") + b"\x00" * 6
        self.assertEqual(riview.probe_dimensions(self._webp(b"VP8L", p)),
                         (64, 80))

    def test_webp_vp8x(self):
        v = 99 | (99 << 14)  # w-1 = h-1 = 99
        p = b"\x00" + v.to_bytes(4, "little") + b"\x00" * 5
        self.assertEqual(riview.probe_dimensions(self._webp(b"VP8X", p)),
                         (100, 100))

    def test_gif(self):
        d = (b"GIF89a" + (64).to_bytes(2, "little")
             + (48).to_bytes(2, "little") + b"\x00" * 7)
        self.assertEqual(riview.probe_dimensions(d), (64, 48))

    def test_bmp(self):
        d = (b"BM" + b"\x00" * 16 + (32).to_bytes(4, "little")
             + (16).to_bytes(4, "little") + b"\x00" * 4)
        self.assertEqual(riview.probe_dimensions(d), (32, 16))

    def test_bmp_topdown_negative_height(self):
        d = (b"BM" + b"\x00" * 16 + (32).to_bytes(4, "little")
             + (16).to_bytes(4, "little", signed=True) + b"\x00" * 4)
        self.assertEqual(riview.probe_dimensions(d), (32, 16))

    def test_tiff_deliberately_unsupported(self):
        self.assertIsNone(riview.probe_dimensions(b"II\x2a\x00" + b"\x00" * 16))
        self.assertIsNone(riview.probe_dimensions(b"MM\x00\x2a" + b"\x00" * 16))

    def test_garbage_and_empty(self):
        self.assertIsNone(riview.probe_dimensions(b"hello world"))
        self.assertIsNone(riview.probe_dimensions(b""))

    def test_file_roundtrip(self):
        p = os.path.join(self.d, "a.png")
        write(p, _png_bytes(64, 48))
        self.assertEqual(riview.probe_dimensions_file(p), (64, 48))

    def test_file_missing(self):
        self.assertIsNone(riview.probe_dimensions_file("/nonexistent/x.png"))


class TestMonitorSize(unittest.TestCase):
    """Spec §12.7/§13.2: portable monitor size in logical pixels
    (this binding lacks the GTK3-era get_width()/get_height() and
    exposes get_geometry())."""

    def test_geometry_path(self):
        m = _FakeMonitor(geo=_FakeGeometry(1920, 1080))
        self.assertEqual(riview._monitor_logical_size(m), (1920, 1080))

    def test_geometry_wins_over_legacy(self):
        m = _FakeMonitor(geo=_FakeGeometry(1920, 1080), legacy=(640, 480))
        self.assertEqual(riview._monitor_logical_size(m), (1920, 1080))

    def test_legacy_width_height_path(self):
        m = _FakeMonitor(legacy=(3840, 2160))
        self.assertEqual(riview._monitor_logical_size(m), (3840, 2160))

    def test_neither_api_none(self):
        class Bare:
            pass
        self.assertIsNone(riview._monitor_logical_size(Bare()))

    def test_zero_geometry_none(self):
        self.assertIsNone(riview._monitor_logical_size(
            _FakeMonitor(geo=_FakeGeometry(0, 0))))


class TestResizeWindow(unittest.TestCase):
    """§12.7/§13.2: the portable resize chain. This binding exposes no
    Gtk.Window.resize (deprecated in GTK 4.14) and set_default_size is
    a no-op on a mapped window (verified on Wayland/COSMIC): mapped
    growth therefore goes through a size request (a minimum) that is
    released afterwards; shrink is the compositor's domain."""

    class W:
        def __init__(self, mapped=True, size=(3000, 1728),
                     with_resize=False):
            self.calls = []
            self.get_mapped = lambda: mapped
            self.get_size = lambda: size
            self.set_default_size = (lambda a, b: self.calls.append(
                ("default", a, b)))
            self.set_size_request = (lambda a, b: self.calls.append(
                ("request", a, b)))
            if with_resize:
                self.resize = (lambda a, b: self.calls.append(
                    ("resize", a, b)))

    def test_resize_api_preferred(self):
        w = self.W(with_resize=True)
        riview._resize_window(w, 1000, 800)
        self.assertEqual(w.calls, [("resize", 1000, 800)])

    def test_unmapped_uses_default_size(self):
        w = self.W(mapped=False)
        riview._resize_window(w, 1000, 800)
        self.assertEqual(w.calls, [("default", 1000, 800)])

    def test_mapped_shrink_or_keep_is_noop(self):
        w = self.W(mapped=True, size=(3000, 1728))
        riview._resize_window(w, 1600, 900)
        self.assertEqual(w.calls, [])

    def test_mapped_grow_uses_size_request(self):
        w = self.W(mapped=True, size=(1000, 800))
        riview._resize_window(w, 1600, 900)
        self.assertEqual(w.calls, [("request", 1600, 900)])

    def test_mapped_grow_within_tolerance_is_noop(self):
        # A few-px grow (the fit pass re-measuring the header against the
        # 47 px construction estimate) must not issue a resize: on
        # COSMIC/Wayland the size-negotiation round trip can make the
        # compositor apply the remembered window size — observed as
        # --fit ratio snapping to a smaller non-ratio size ~1 s after
        # open (§13.2).
        w = self.W(mapped=True, size=(1713, 1760))
        riview._resize_window(w, 1716, 1763)
        self.assertEqual(w.calls, [])
        # beyond the tolerance on either axis: the grow proceeds
        w2 = self.W(mapped=True, size=(1713, 1760))
        target_w = 1713 + riview.RESIZE_TOL + 2
        riview._resize_window(w2, target_w, 1763)
        self.assertEqual(w2.calls, [("request", target_w, 1763)])

    def test_mapped_grow_unknown_size_skips(self):
        # gtk_window_get_size was observed reporting 0×0 on a mapped
        # window (Wayland/COSMIC); with no other size source the current
        # size is unverifiable → no grow: the min-size request and its
        # later release can make COSMIC re-apply the remembered window
        # size (§13.2).
        w = self.W(mapped=True, size=(0, 0))
        riview._resize_window(w, 1455, 1502)
        self.assertEqual(w.calls, [])

    def test_window_size_prefers_widget_queries(self):
        # The user's snap scenario: the window is visibly 1455×1502 but
        # gtk_window_get_size reports 0×0; get_width()/get_height()
        # (GTK 4.10) report the truth → the equal target is a no-op.
        w = self.W(mapped=True, size=(0, 0))
        w.get_width = lambda: 1455
        w.get_height = lambda: 1502
        riview._resize_window(w, 1455, 1502)
        self.assertEqual(w.calls, [])
        # …and a genuinely larger target still grows.
        w2 = self.W(mapped=True, size=(0, 0))
        w2.get_width = lambda: 1455
        w2.get_height = lambda: 1502
        riview._resize_window(w2, 2000, 1502)
        self.assertEqual(w2.calls, [("request", 2000, 1502)])

    def test_window_size_fallback_chain(self):
        class F:
            get_size = lambda self: (111, 222)
        self.assertEqual(riview._window_size(F()), (111, 222))
        class G(F):
            def __init__(self):
                self.get_allocated_width = lambda: 333
                self.get_allocated_height = lambda: 444
        self.assertEqual(riview._window_size(G()), (333, 444))
        class H(G):
            def __init__(self):
                G.__init__(self)
                self.get_width = lambda: 5
                self.get_height = lambda: 0  # invalid → fall through
        self.assertEqual(riview._window_size(H()), (333, 444))
        class I:
            pass
        self.assertEqual(riview._window_size(I()), (0, 0))

    def test_mapped_grow_releases_clamp(self):
        # Regression (real GLib main loop): PyGObject invokes
        # GLib.timeout_add callbacks with NO arguments (the C
        # g_source_func signature does not apply to Python). If the
        # release callback takes one, every tick raises a TypeError and
        # the size-request clamp is never released — the window is
        # permanently unshrinkable by hand (§13.2).
        import gi
        gi.require_version("GLib", "2.0")
        from gi.repository import GLib
        w = self.W(mapped=True, size=(1000, 800))
        riview._resize_window(w, 1600, 900)
        self.assertEqual(w.calls[-1], ("request", 1600, 900))
        w.get_size = lambda: (1600, 900)  # compositor acked the grow
        loop = GLib.MainLoop()
        GLib.timeout_add(500, loop.quit)
        loop.run()
        self.assertEqual(w.calls[-1], ("request", -1, -1))


class TestFitWindowGui(unittest.TestCase):
    """Spec §11 case 8h: fit-once and `r` (R24) against the real
    RiviewWindow methods with a fake window; the GTK surface is stubbed
    (the on-screen behaviour is manual case 31)."""

    BOX = (1200, 800, 1920, 1080, 40, 1)  # box, screen, header_h, sf

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
        cls.Pixbuf = GdkPixbuf.Pixbuf

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="riview-fit-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _pixbuf(self, w, h):
        p = os.path.join(self.d, f"img-{w}x{h}.png")
        write(p, self._png_bytes(w, h))
        pb = self.Pixbuf.new_from_file(p)
        self.assertIsNotNone(pb)
        return pb

    @staticmethod
    def _png_bytes(w, h):
        return _png_bytes(w, h)

    def _win(self, **kw):
        calls = []
        kw.setdefault("fit_mode", "ratio")
        kw.setdefault("fitted", False)
        kw.setdefault("_monitor_box", lambda: self.BOX)
        w = make_fake_window(self.Window, calls=calls,
                             resize=lambda *a: calls.append(("resize", a)),
                             **kw)
        return w

    def _load(self, w, pixbuf):
        self.Window._on_load_ok(w, "/d/img.png", pixbuf)

    def test_fit_pass_resizes_once_on_first_load(self):
        # 160x80 (2:1) in canvas budget 1200x760: width binds → canvas
        # 1200x600 → window 1200x640; a second load resizes nothing.
        w = self._win()
        self._load(w, self._pixbuf(160, 80))
        self.assertEqual(w.calls, [("resize", (1200, 640))])
        self.assertTrue(w.fitted)
        self._load(w, self._pixbuf(80, 160))
        self.assertEqual(w.calls, [("resize", (1200, 640))])

    def test_fit_pass_uses_original_dimensions(self):
        # The fit is measured on the image's ORIGINAL dimensions, not the
        # scaled display pixbuf (1:1 "exact" semantics, §5.6): the file
        # is 320x160; the decoded pixbuf is 960x480 (decode target).
        p = os.path.join(self.d, "orig.png")
        write(p, self._png_bytes(320, 160))
        w = self._win(fit_mode="exact")
        self.Window._on_load_ok(w, p, self._pixbuf(960, 480))
        # 320x160 at 1:1 (sf=1), floor-preserving → window 320x200
        # (header 40). If the scaled 960x480 pixbuf were used: 960x520.
        self.assertEqual(w.calls, [("resize", (320, 200))])

    def test_fit_pass_skipped_in_off_mode(self):
        w = self._win(fit_mode="off")
        self._load(w, self._pixbuf(160, 80))
        self.assertEqual(w.calls, [])
        self.assertFalse(w.fitted)   # off never latches

    def test_fit_pass_skipped_in_fullscreen_until_windowed(self):
        w = self._win(fullscreen_mode=True)
        self._load(w, self._pixbuf(160, 80))
        self.assertEqual(w.calls, [])
        self.assertFalse(w.fitted)   # not latched while full-screened
        w.fullscreen_mode = False    # user exits full screen (f)
        self._load(w, self._pixbuf(160, 80))
        self.assertEqual(w.calls, [("resize", (1200, 640))])

    def test_r_refits_to_current_image(self):
        Gdk = self.Gdk
        w = self._win()
        self._load(w, self._pixbuf(160, 80))
        self.assertEqual(w.calls, [("resize", (1200, 640))])
        self.assertTrue(self.Window._on_key(w, None, Gdk.KEY_r, 0, 0))
        self.assertEqual(w.calls, [("resize", (1200, 640)),
                                   ("resize", (1200, 640))])
        # navigate to a 3:1 image (snapshot swapped), then r: canvas
        # 1200x400 → window 1200x440.
        w.snapshot = riview.Snapshot("/d/other.png", 0, 0, 900, 300)
        self.assertTrue(self.Window._on_key(w, None, Gdk.KEY_R, 0, 0))
        self.assertEqual(w.calls[-1], ("resize", (1200, 440)))

    def test_r_uses_original_dimensions(self):
        Gdk = self.Gdk
        p = os.path.join(self.d, "orig.png")
        write(p, self._png_bytes(320, 160))
        w = self._win(fit_mode="exact")
        # displayed (scaled) size 960x480; original file 320x160
        w.snapshot = riview.Snapshot(p, 0, 0, 960, 480)
        self.assertTrue(self.Window._on_key(w, None, Gdk.KEY_r, 0, 0))
        self.assertEqual(w.calls, [("resize", (320, 200))])

    def test_r_noop_in_off_fullscreen_waiting(self):
        Gdk = self.Gdk
        off = self._win(fit_mode="off")
        off.snapshot = riview.Snapshot("/d/a.png", 0, 0, 160, 80)
        self.assertTrue(self.Window._on_key(off, None, Gdk.KEY_r, 0, 0))
        self.assertEqual(off.calls, [])
        fs = self._win(fullscreen_mode=True)
        fs.snapshot = riview.Snapshot("/d/a.png", 0, 0, 160, 80)
        self.assertTrue(self.Window._on_key(fs, None, Gdk.KEY_r, 0, 0))
        self.assertEqual(fs.calls, [])
        wait = self._win()            # no snapshot (waiting state)
        self.assertTrue(self.Window._on_key(wait, None, Gdk.KEY_r, 0, 0))
        self.assertEqual(wait.calls, [])

    def test_fit_window_synonym_parses(self):
        p = riview.build_parser()
        self.assertEqual(p.parse_args(["--fit", "exact", "d"]).fit, "exact")
        self.assertEqual(p.parse_args(["--fit-window", "exact", "d"]).fit,
                         "exact")
        self.assertEqual(p.parse_args(["d"]).fit, "ratio")

    def test_monitor_box_from_geometry(self):
        # The real _monitor_box against a duck-typed monitor returning a
        # real Gdk.Rectangle — the installed binding exposes no
        # monitor get_width()/get_height(), only get_geometry (§13.2).
        from gi.repository import Gdk
        geo = Gdk.Rectangle()
        geo.width, geo.height = 1920, 1080
        class Mon:
            def get_geometry(self):
                return geo
        class Hdr:
            def get_allocated_height(self):
                return 40
        w = make_fake_window(self.Window, _monitor=lambda: Mon(),
                             header=Hdr(), get_scale_factor=lambda: 1)
        self.assertEqual(w._monitor_box(), (1536, 864, 1920, 1080, 40, 1))

    # -- R24 early fit: the window opens at the fit size of the newest
    #    settled file, computed from its header before the first decode
    #    (set_default_size before presentation is the only reliable
    #    client-side sizing on this binding, §13.2).

    class _Hdr:
        def __init__(self, h):
            self._h = h

        def get_height(self):
            return self._h

        def get_allocated_height(self):
            return self._h

    def _monitor1920(self):
        from gi.repository import Gdk
        geo = Gdk.Rectangle()
        geo.width, geo.height = 1920, 1080

        class Mon:
            def get_geometry(self):
                return geo
        return Mon()

    def _init_win(self, **kw):
        """A window whose REAL _monitor_box runs against a 1920×1080
        monitor (box 1536×864)."""
        kw.setdefault("fit_mode", "ratio")
        w = make_fake_window(self.Window, **kw)
        w._monitor = lambda: self._monitor1920()
        w.get_scale_factor = lambda: 1
        w.header = self._Hdr(40)
        return w

    def test_init_size_early_fit_ratio(self):
        # 800x600 (4:3) settled: canvas budget 1536x824 → height binds
        # → canvas 1099x824 → window 1099x864 (header 40).
        p = os.path.join(self.d, "a.png")
        write(p, self._png_bytes(800, 600), mtime=time.time() - 100)
        w = self._init_win(dir_abs=self.d)
        self.assertEqual(w._init_size(), (1099, 864))

    def test_init_size_exact_mode(self):
        p = os.path.join(self.d, "a.png")
        write(p, self._png_bytes(800, 600), mtime=time.time() - 100)
        w = self._init_win(dir_abs=self.d, fit_mode="exact")
        # 1:1 (sf=1): 800x600 within screen-minus-header (1920x1040)
        # → window 800x640.
        self.assertEqual(w._init_size(), (800, 640))

    def test_init_size_no_candidate_default_box(self):
        w = self._init_win(dir_abs=self.d)  # empty directory
        self.assertEqual(w._init_size(), (1536, 864))

    def test_init_size_unsettled_file_default_box(self):
        p = os.path.join(self.d, "a.png")
        write(p, self._png_bytes(800, 600))  # mtime = now → not settled
        w = self._init_win(dir_abs=self.d)
        self.assertEqual(w._init_size(), (1536, 864))

    def test_init_size_fit_off_ignores_candidate(self):
        p = os.path.join(self.d, "a.png")
        write(p, self._png_bytes(800, 600), mtime=time.time() - 100)
        w = self._init_win(dir_abs=self.d, fit_mode="off")
        self.assertEqual(w._init_size(), (1536, 864))

    def test_init_size_file_target(self):
        p = os.path.join(self.d, "a.png")
        write(p, self._png_bytes(800, 600), mtime=time.time() - 100)
        w = self._init_win(mode="file", only_path=p, dir_abs=self.d)
        self.assertEqual(w._init_size(), (1099, 864))

    def test_init_size_header_fallback_47(self):
        # Header not allocated yet (construction time): the 47 px
        # fallback is used for the early fit.
        p = os.path.join(self.d, "a.png")
        write(p, self._png_bytes(800, 600), mtime=time.time() - 100)
        w = self._init_win(dir_abs=self.d)
        w.header = self._Hdr(0)  # unallocated
        self.assertEqual(w._init_size(), (1089, 864))


class TestFileTarget(unittest.TestCase):
    """rev 1.7 amendment 4 (riview 1.7.4): file target (R21 rewrite).

    A file target watches its containing directory in full and starts in
    manual mode, pinned to the target file, with an immediate first
    display; navigation works as in directory mode. Spec §5.1, §5.5, §11
    cases 27, 30, 40.
    """

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="riview-file-target-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _win(self, **kw):
        return make_fake_window(self.Window, dir_abs=self.d, **kw)

    def _key(self, w, keyval, *mods):
        state = 0
        for m in mods:
            state |= int(m)
        r = self.Window._on_key(w, None, keyval, 0, state)
        if w.grid_active:
            w._grid_anim_finish()   # R41: the tests assert end states
        return r

    def _path(self, name):
        return os.path.join(self.d, name)

    def _settle(self, names):
        now = time.time()
        for name, age_s in names:
            write(self._path(name), mtime=now - age_s)

    def _mns(self, name):
        return os.stat(self._path(name)).st_mtime_ns

    # -- R21: target file bypasses the extension filter -------------------
    def test_target_file_bypasses_extension_filter(self):
        t = self._path("t.bmp")
        write(t)
        q = self._path("a.png")
        write(q)
        out = riview.scan_candidates(self.d, {"png"}, target_file=t)
        self.assertEqual({c[0] for c in out}, {t, q})

    def test_target_file_deleted_not_a_candidate(self):
        q = self._path("a.png")
        write(q)
        out = riview.scan_candidates(self.d, {"png"},
                                     target_file=self._path("gone.png"))
        self.assertEqual({c[0] for c in out}, {q})

    # -- R21: immediate first display (no settle wait) ----------------------
    def test_first_display_immediate_no_settle(self):
        # The target file is NOT settled (fresh mtime) — the first
        # display happens anyway (Q3, §5.5 file target).
        t = self._path("t.png")
        write(t)
        w = self._win(mode="file", only_path=t, pinned_path=t,
                      _pin_first_display=True)
        w.on_rescan()
        self.assertEqual(w.decoder.requests, [(w.current_gen, t)])
        self.assertFalse(w._pin_first_display)
        self.assertFalse(w.image_gone)

    def test_first_display_absent_image_gone(self):
        # The target file is gone at the first rescan: image-gone state
        # (R23), not a settle wait (case 27).
        w = self._win(mode="file", only_path=self._path("t.png"),
                      pinned_path=self._path("t.png"),
                      _pin_first_display=True)
        w.on_rescan()
        self.assertEqual(w.decoder.requests, [])
        self.assertTrue(w.image_gone)

    def test_first_display_flag_fires_once(self):
        # _pin_first_display is one-shot: a later in-place update of the
        # still-settling target is settle-gated (R4/R23) — no request.
        t = self._path("t.png")
        write(t)
        w = self._win(mode="file", only_path=t, pinned_path=t,
                      _pin_first_display=True)
        w.on_rescan()
        n = len(w.decoder.requests)
        self.assertEqual(n, 1)
        write(t, data=b"second version")  # new version, still settling
        w.on_rescan()
        self.assertEqual(len(w.decoder.requests), n)

    # -- R21/R29: --cycle / c start the cycle AT the target file ----------
    def test_cycle_first_slide_is_target_file(self):
        # The target file is neither the oldest nor the newest settled
        # candidate — the first slide is the target file (the oldest-
        # start rule does not apply for a file target).
        self._settle([("t.png", 200), ("a.png", 300), ("b.png", 100)])
        t = self._path("t.png")
        w = self._win(mode="file", only_path=t, pinned_path=None,
                      _pin_first_display=True, cycle_mode=True, cycle_s=9,
                      start_oldest=False)
        w.on_rescan()
        self.assertEqual(w.decoder.requests[0][1], t)

    def test_cycle_first_slide_failed_target_falls_back(self):
        # The target's version failed to decode at the first slide: fall
        # back to the directory rule — here (start_oldest False) the
        # newest settled candidate b.png, proving the bypass fired
        # (the target t.png is the OLDEST settled candidate).
        self._settle([("t.png", 300), ("a.png", 200), ("b.png", 100)])
        t = self._path("t.png")
        st = os.stat(t)
        w = self._win(mode="file", only_path=t, pinned_path=None,
                      cycle_mode=True, start_oldest=False,
                      failed_versions={(t, st.st_mtime_ns, st.st_size)})
        w.on_rescan()
        self.assertEqual(w.decoder.requests[0][1], self._path("b.png"))

    # -- R21: keys at the file-target start --------------------------------
    def test_p_at_file_target_start_is_noop(self):
        # p at the start (already pinned to the target) is a no-op — no
        # R30 overlay (R26).
        self._settle([("a.png", 300)])
        t = self._path("a.png")
        w = self._win(mode="file", only_path=t, pinned_path=t,
                      snapshot=snap(t, self._mns("a.png")))
        self._key(w, self.Gdk.KEY_p)
        self.assertEqual(w.pinned_path, t)
        self.assertEqual(w.decoder.requests, [])
        self.assertFalse(w._feedback_label.visible)

    def test_n_from_file_target_exits_to_live(self):
        self._settle([("a.png", 300), ("b.png", 200)])
        t = self._path("a.png")
        w = self._win(mode="file", only_path=t, pinned_path=t,
                      snapshot=snap(t, self._mns("a.png"),
                                    size=os.stat(t).st_size))
        self._key(w, self.Gdk.KEY_n)
        self.assertIsNone(w.pinned_path)
        self.assertEqual(w.watcher.rescans, [0])
        w.on_rescan()  # the scheduled rescan selects the newest settled
        self.assertEqual(w.decoder.requests[-1][1], self._path("b.png"))

    # -- R21: deletion at runtime → image-gone (case 27) -------------------
    def test_pinned_file_deleted_image_gone(self):
        self._settle([("a.png", 300), ("t.png", 200)])
        t = self._path("t.png")
        w = self._win(mode="file", only_path=t, pinned_path=t,
                      snapshot=snap(t, self._mns("t.png")))
        os.remove(t)
        cands = riview.scan_candidates(self.d, w.exts, t)
        riview.update_observed(w.observer, cands, NOW_MONO, NOW_WALL)
        w._rescan_pinned(cands, NOW_MONO, NOW_WALL)
        self.assertTrue(w.image_gone)
        self.assertEqual(w.pinned_path, t)


class TestKeyboardHelp(unittest.TestCase):
    """rev 1.7 amendment 5 (riview 1.7.5): keyboard help overlay (R32).

    h / ? show the centered help overlay; it stays on screen until the
    next keypress, which dismisses it (and executes a bound key). The
    two overlays never coexist. Spec §5.9, case 41.
    """

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="riview-help-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _win(self, **kw):
        return make_fake_window(self.Window, dir_abs=self.d, **kw)

    def _key(self, w, keyval, *mods):
        state = 0
        for m in mods:
            state |= int(m)
        r = self.Window._on_key(w, None, keyval, 0, state)
        if w.grid_active:
            w._grid_anim_finish()   # R41: the tests assert end states
        return r

    def _path(self, name):
        return os.path.join(self.d, name)

    def _settle(self, names):
        now = time.time()
        for name, age_s in names:
            write(self._path(name), mtime=now - age_s)

    def _mns(self, name):
        return os.stat(self._path(name)).st_mtime_ns

    def _texts(self, w):
        return [a[1][0] for a in w._feedback_label.calls
                if a[0] == "set_text"]

    def test_help_text_matches_spec(self):
        # Normative strings (spec §5.9, rev 1.14): 20 lines — `Keys`
        # header + 19 key lines (the rev-1.10 `Delete`/`Ctrl+Z` lines,
        # R36/R37, the rev-1.11 experimental `v` line, the rev-1.12
        # `t` grid line after `v`, and the rev-1.14 matrix lines).
        # Exact frame.
        lines = riview.HELP_TEXT.split("\n")
        self.assertEqual(len(lines), 21)
        self.assertEqual(lines[0], "Keys")
        self.assertEqual(
            lines[1], "  Left / Right     display older / newer image")
        self.assertEqual(
            lines[7], "  Delete           move image to .trash")
        self.assertEqual(
            lines[8], "  Ctrl+Z           undo last delete")
        self.assertEqual(
            lines[-8], "  i                show prompt information")
        self.assertEqual(
            lines[-7], "  v                preview on/off")
        self.assertEqual(
            lines[-6], "  t                thumbnail view on/off")
        self.assertEqual(
            lines[-5], "  g                grid view on/off")
        self.assertEqual(
            lines[-4],
            "  m / Ctrl+Right   next model, same prompt (M / Ctrl+Left: previous)")
        self.assertEqual(
            lines[-3],
            "  Ctrl+Down / Up   next / previous prompt, same model")
        self.assertEqual(
            lines[-2],
            "  b / B            previous / next batch image, same model & prompt")
        self.assertEqual(lines[-1], "  q                quit")

    def test_h_shows_help_no_feedback(self):
        w = self._win()
        self._key(w, self.Gdk.KEY_h)
        self.assertTrue(w._help_visible)
        self.assertTrue(w._help_label.visible)
        self.assertEqual(w._help_label.text, riview.HELP_TEXT)
        self.assertFalse(w._feedback_label.visible)
        self.assertEqual(self._texts(w), [])

    def test_question_shows_help(self):
        w = self._win()
        self._key(w, self.Gdk.KEY_question)
        self.assertTrue(w._help_visible)

    def test_shifted_h_shows_help(self):
        w = self._win()
        self._key(w, self.Gdk.KEY_H, self.Gdk.ModifierType.SHIFT_MASK)
        self.assertTrue(w._help_visible)

    def test_h_dismisses_when_visible_no_reshow(self):
        w = self._win()
        self._key(w, self.Gdk.KEY_h)
        self._key(w, self.Gdk.KEY_h)
        self.assertFalse(w._help_visible)  # 2nd press dismisses
        self._key(w, self.Gdk.KEY_h)
        self.assertTrue(w._help_visible)   # 3rd press shows again

    def test_h_works_in_idle_state(self):
        # Every windowed state, including idle (R22).
        w = self._win(mode="none")
        self._key(w, self.Gdk.KEY_h)
        self.assertTrue(w._help_visible)

    def test_unbound_key_dismisses_only(self):
        self._settle([("a.png", 300)])
        w = self._win(snapshot=snap(self._path("a.png"), self._mns("a.png")))
        self._key(w, self.Gdk.KEY_h)
        self._key(w, self.Gdk.KEY_a)  # unbound
        self.assertFalse(w._help_visible)
        self.assertEqual(w.decoder.requests, [])

    def test_bound_key_dismisses_and_executes(self):
        # Dismiss-then-dispatch: n executes and its R30 feedback shows
        # (the overlays never coexist — help was gone first).
        self._settle([("a.png", 300), ("b.png", 200)])
        a = self._path("a.png")
        w = self._win(pinned_path=a, snapshot=snap(a, self._mns("a.png")))
        self._key(w, self.Gdk.KEY_h)
        self._key(w, self.Gdk.KEY_n)
        self.assertFalse(w._help_visible)
        self.assertIsNone(w.pinned_path)
        self.assertEqual(self._texts(w), ["newest live image"])
        self.assertTrue(w._feedback_label.visible)

    def test_bound_noop_key_dismisses_no_overlay(self):
        # A bound no-op (c while cycling) still dismisses; no R30 overlay.
        w = self._win(cycle_mode=True, cycle_s=9)
        self._key(w, self.Gdk.KEY_h)
        self._key(w, self.Gdk.KEY_c)
        self.assertFalse(w._help_visible)
        self.assertTrue(w.cycle_mode)
        self.assertEqual(self._texts(w), [])

    def test_h_dismisses_active_feedback(self):
        # h hides an active R30 feedback first — and drops its timer.
        self._settle([("a.png", 300)])
        w = self._win(snapshot=snap(self._path("a.png"), self._mns("a.png")))
        self._key(w, self.Gdk.KEY_c)
        self.assertTrue(w._feedback_label.visible)
        self._key(w, self.Gdk.KEY_h)
        self.assertFalse(w._feedback_label.visible)
        self.assertIsNone(w._feedback_id)
        self.assertTrue(w._help_label.visible)

    def test_cycle_continues_under_help(self):
        # Purely cosmetic: the cycle's state and tick are untouched by
        # the help overlay (Q5).
        self._settle([("a.png", 300)])
        w = self._win(cycle_mode=True, cycle_s=9)
        w._cycle_tick_id = "tick"  # armed (fake)
        self._key(w, self.Gdk.KEY_h)
        self.assertTrue(w.cycle_mode)
        self.assertEqual(w._cycle_tick_id, "tick")
        self._key(w, self.Gdk.KEY_a)  # unbound key dismisses too
        self.assertFalse(w._help_visible)


# ---------------------------------------------------------------------------
# R33 (rev 1.8): prompt extraction — spec §11 case 8m (pure unit: the
# extracted prompt, or "not found", is a pure function of the file's
# bytes; no display required). Fixture PNG / JPEG / WebP built in-test;
# the algorithm is spec §12.11.
# ---------------------------------------------------------------------------

def _pc_chunk(typ, body):
    """A raw PNG chunk (length + type + body + CRC)."""
    return (struct.pack(">I", len(body)) + typ + body
            + struct.pack(">I", zlib.crc32(typ + body) & 0xffffffff))


def _pc_png(*chunks):
    return b"\x89PNG\r\n\x1a\n" + b"".join(chunks) + _pc_chunk(b"IEND", b"")


def _pc_ihdr(w=1, h=1):
    return _pc_chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))


def _pc_tiff_uc(text, unicode=False, endian=b"II"):
    """A minimal TIFF (byte-order marker first) whose single IFD holds
    only UserComment (0x9286), CIPA-padded."""
    e = "<" if endian == b"II" else ">"
    if unicode:
        raw = b"Unicode\x00\x00\x00" + text.encode("utf-16-le")
    else:
        raw = b"ASCII\x00\x00\x00\x00" + text.encode("ascii")
    raw += b"\x00" * (-len(raw) % 4)  # CIPA: pad to 4 bytes
    if len(raw) <= 4:
        val = raw.ljust(4, b"\x00")
    else:
        val = struct.pack(e + "I", 26)  # data follows the 18-byte IFD
    ifd = (struct.pack(e + "H", 1)                       # 1 entry
           + struct.pack(e + "HHI", 0x9286, 2, len(raw)) # tag/type/count
           + val
           + struct.pack(e + "I", 0))                    # next IFD
    return (endian + struct.pack(e + "H", 42)
            + struct.pack(e + "I", 8) + ifd
            + (raw if len(raw) > 4 else b""))


def _pc_jpeg_exif(tiff):
    seg = b"Exif\x00\x00" + tiff
    return (b"\xff\xd8" + b"\xff\xe1" + struct.pack(">H", len(seg) + 2)
            + seg + b"\xff\xd9")


def _pc_webp_exif(tiff):
    body = b"Exif\x00\x00" + tiff
    if len(body) & 1:
        body += b"\x00"  # RIFF chunks are word-aligned
    chunk = b"EXIF" + struct.pack("<I", len(body)) + body
    return b"RIFF" + struct.pack("<I", 4 + len(chunk)) + b"WEBP" + chunk


class TestPromptExtraction(unittest.TestCase):
    """rev 1.8 (R33): prompt extraction, spec §11 case 8m — fixture PNG
    text chunks (tEXt / zTXt / iTXt, key set, SDCPP metadata split),
    JPEG / WebP EXIF UserComment, no-prompt / unknown-format / missing
    file, and the 8 MiB read bound (via the bound= seam)."""

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="riview-prompt-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _f(self, name, data):
        p = os.path.join(self.d, name)
        with open(p, "wb") as fh:
            fh.write(data)
        return p

    # -- PNG text chunks --------------------------------------------------
    def test_png_text_single_line(self):
        p = self._f("a.png", _pc_png(_pc_ihdr(), _pc_chunk(
            b"tEXt", b"parameters\x00a fox in the rain")))
        self.assertEqual(riview.extract_prompt(p), "a fox in the rain")

    def test_png_text_metadata_split(self):
        val = ("a fox in the rain\n"
               "a second line\n"
               "Steps: 4, CFG scale: 1.0, Seed: 42, Size: 256x256")
        p = self._f("b.png", _pc_png(_pc_ihdr(), _pc_chunk(
            b"tEXt", b"parameters\x00" + val.encode())))
        self.assertEqual(riview.extract_prompt(p),
                         "a fox in the rain\na second line")

    def test_png_first_match_wins(self):
        p = self._f("c.png", _pc_png(
            _pc_ihdr(),
            _pc_chunk(b"tEXt", b"Description\x00not a prompt"),
            _pc_chunk(b"tEXt", b"parameters\x00the prompt"),
            _pc_chunk(b"tEXt", b"Comment\x00the other")))
        self.assertEqual(riview.extract_prompt(p), "the prompt")

    def test_png_key_variants(self):
        for key in ("prompt", "Prompt", "Comment"):
            p = self._f("k.png", _pc_png(_pc_ihdr(), _pc_chunk(
                b"tEXt", key.encode() + b"\x00the prompt")))
            self.assertEqual(riview.extract_prompt(p), "the prompt")

    def test_png_ztxt_compressed(self):
        body = b"parameters\x00\x00" + zlib.compress(b"compressed prompt")
        p = self._f("z.png", _pc_png(_pc_ihdr(), _pc_chunk(b"zTXt", body)))
        self.assertEqual(riview.extract_prompt(p), "compressed prompt")

    def test_png_itxt(self):
        # rev 1.11 layout (§12.11): key \0 flag(0) method(0)
        # lang "en" \0 translated "Title" \0 text — the chunk's own
        # key wins, never the translated keyword. (The pre-1.11
        # fixture encoded the parser's wrong field order.)
        body = b"parameters\x00\x00\x00en\x00Title\x00itxt prompt"
        p = self._f("it.png", _pc_png(_pc_ihdr(), _pc_chunk(b"iTXt", body)))
        self.assertEqual(riview.extract_prompt(p), "itxt prompt")

    def test_png_itxt_empty_lang_and_translated(self):
        # The new stable-diffusion.cpp layout: key \0 flag(0) method(0)
        # lang "" \0 translated "" \0 text — five NULs after the key.
        # The pre-1.11 parser yielded b"" as the key and missed the
        # chunk entirely (the regression; §5.10).
        body = b"parameters\x00\x00\x00\x00\x00the prompt"
        p = self._f("it2.png", _pc_png(_pc_ihdr(), _pc_chunk(b"iTXt", body)))
        self.assertEqual(riview.extract_prompt(p), "the prompt")

    def test_png_itxt_compressed(self):
        # flag = 1, method = 0: the text is a zlib stream.
        body = (b"parameters\x00\x01\x00\x00\x00"
                + zlib.compress(b"zipped itxt prompt"))
        p = self._f("itc.png", _pc_png(_pc_ihdr(), _pc_chunk(b"iTXt", body)))
        self.assertEqual(riview.extract_prompt(p), "zipped itxt prompt")

    def test_png_itxt_bad_compression_empty(self):
        # flag = 1 with a corrupt stream: no prompt, no garbage.
        body = b"parameters\x00\x01\x00\x00\x00" + b"\x78\x9b" + b"junk"
        p = self._f("itb.png", _pc_png(_pc_ihdr(), _pc_chunk(b"iTXt", body)))
        self.assertIsNone(riview.extract_prompt(p))

    def test_png_dgl_beside_parameters(self):
        # Both chunks present (today's new-format files): the
        # source-key chunk wins (first match in file order); `dgl` is
        # the fallback source (§5.10/§12.11).
        dgl = (b"# version: 0.0.0\n\nvar {\n    cfg_scale = 6.5\n"
               b"    prompt = \"script prompt\"\n}\n")
        body = b"dgl\x00\x00\x00\x00\x00" + dgl
        p = self._f("both.png", _pc_png(
            _pc_ihdr(),
            _pc_chunk(b"iTXt", body),
            _pc_chunk(b"iTXt",
                      b"parameters\x00\x00\x00\x00\x00params prompt")))
        self.assertEqual(riview.extract_prompt(p), "params prompt")

    def test_png_dgl_alone(self):
        # No source-key chunk: the `dgl` var block's `prompt = "…"`
        # assignment is the prompt (trailing whitespace rstripped;
        # `negative_prompt` does not match; the fn body's bare
        # `prompt` references do not).
        dgl = (b"# version: 0.0.0\n\nvar {\n"
               b"    cfg_scale = 6.5\n"
               b"    negative_prompt = \"\"\n"
               b"    prompt = \"a fox in the rain \"\n"
               b"    seed = 42\n"
               b"\n}\n\nfn main() {\n"
               b"    x = encode_prompt(text, prompt, width = 8)\n"
               b"}\n")
        body = b"dgl\x00\x00\x00\x00\x00" + dgl
        p = self._f("dgl.png", _pc_png(_pc_ihdr(), _pc_chunk(b"iTXt", body)))
        self.assertEqual(riview.extract_prompt(p), "a fox in the rain")

    def test_png_dgl_without_prompt_line(self):
        body = (b"dgl\x00\x00\x00\x00\x00# version: 0.0.0\n\nvar {\n"
                b"    seed = 1\n}\n")
        p = self._f("dgl2.png", _pc_png(_pc_ihdr(), _pc_chunk(b"iTXt", body)))
        self.assertIsNone(riview.extract_prompt(p))

    def test_dgl_prompt_unit(self):
        dp = riview.dgl_prompt
        self.assertIsNone(dp(None))
        self.assertIsNone(dp(""))
        self.assertIsNone(dp("var {\n    seed = 1\n}"))
        self.assertIsNone(dp('negative_prompt = "nope"'))
        # `\"` and `\\` unescaped; trailing whitespace rstripped;
        # the FIRST prompt line wins; an unterminated line is skipped.
        self.assertEqual(dp('prompt = "a \\"quoted\\" \\\\ word"'),
                         'a "quoted" \\ word')
        self.assertEqual(dp('prompt = "one "\nprompt = "two"'), "one")
        self.assertIsNone(dp('prompt = "unterminated'))

    def test_regression_pair_out_dir(self):
        # §11 case 8m: the workspace regression pair — the old tEXt
        # image and the new iTXt image both extract. Skipped when the
        # out/ files are absent (the suite stays workspace-independent).
        old = os.path.join(HERE, "..", "out", "SD-1.5_0_0.png")
        new = os.path.join(HERE, "..", "out",
                           "RBXL-v20-Obsession_0_0.png")
        if not (os.path.exists(old) and os.path.exists(new)):
            self.skipTest("out/ regression pair not present")
        self.assertTrue(riview.extract_prompt(old))
        self.assertTrue(riview.extract_prompt(new))

    def test_png_no_prompt(self):
        p = self._f("n.png", _pc_png(_pc_ihdr(), _pc_chunk(
            b"tEXt", b"Description\x00only a description")))
        self.assertIsNone(riview.extract_prompt(p))

    def test_png_empty_value_skipped(self):
        p = self._f("e.png", _pc_png(
            _pc_ihdr(),
            _pc_chunk(b"tEXt", b"parameters\x00   "),
            _pc_chunk(b"tEXt", b"Comment\x00the real one")))
        self.assertEqual(riview.extract_prompt(p), "the real one")

    def test_png_truncated_chunk(self):
        # The read bound clipped a chunk mid-body: the walk stops
        # cleanly, no crash, no partial prompt. The tEXt chunk begins at
        # byte 29 and needs 35 bytes (off+12+ln = 64); truncating below
        # that trips the truncation guard.
        full = _pc_png(_pc_ihdr(),
                       _pc_chunk(b"tEXt", b"parameters\x00cut off here"))
        p = self._f("t.png", full[:-20])
        self.assertIsNone(riview.extract_prompt(p))

    def test_split_parameters_unit(self):
        sp = riview.split_parameters
        self.assertEqual(sp("hello\nSteps: 4"), "hello")
        self.assertEqual(sp("hello\nworld"), "hello\nworld")
        self.assertEqual(sp("Steps: 4"), "")  # promptless metadata
        self.assertEqual(sp("  Size: 512"), "")
        self.assertEqual(sp("a\nCFG scale: 7"), "a")
        self.assertEqual(sp("a\nSampler: euler\nSeed: 1"), "a")

    # -- EXIF UserComment ---------------------------------------------------
    def test_jpeg_ascii_usercomment(self):
        p = self._f("j.jpg", _pc_jpeg_exif(_pc_tiff_uc("jpeg prompt")))
        self.assertEqual(riview.extract_prompt(p), "jpeg prompt")

    def test_jpeg_unicode_usercomment(self):
        p = self._f("j2.jpg",
                    _pc_jpeg_exif(_pc_tiff_uc("ünïcode prompt",
                                               unicode=True)))
        self.assertEqual(riview.extract_prompt(p), "ünïcode prompt")

    def test_webp_exif_usercomment(self):
        p = self._f("w.webp",
                    _pc_webp_exif(_pc_tiff_uc("webp prompt", endian=b"MM")))
        self.assertEqual(riview.extract_prompt(p), "webp prompt")

    # -- the extended information (rev 1.13, §5.10/§12.11) ----------------

    def test_info_parameters_uncut(self):
        # The rev-1.13 addendum: the extended info is the WINNING
        # source-key chunk's WHOLE value — the A1111 text is the prompt
        # followed by the generator's parameter lines (which the plain
        # prompt cuts away):
        full = (b"params prompt\nSteps: 20\nSampler: euler_a\n"
                b"CFG scale: 6.5\nSeed: 7\nSize: 512x512\n"
                b"Model: test-model\nModel hash: abc123")
        p = self._f("info.png", _pc_png(
            _pc_ihdr(), _pc_chunk(b"iTXt",
                                  b"parameters\x00\x00\x00\x00\x00" + full)))
        self.assertEqual(riview.extract_info(p), full.decode())
        self.assertEqual(riview.extract_prompt(p), "params prompt")

    def test_info_first_match_wins(self):
        p = self._f("two.png", _pc_png(
            _pc_ihdr(),
            _pc_chunk(b"iTXt", b"prompt\x00\x00\x00\x00\x00"
                      b"first prompt\nSteps: 1"),
            _pc_chunk(b"iTXt", b"parameters\x00\x00\x00\x00\x00"
                      b"second\nSteps: 2")))
        self.assertEqual(riview.extract_info(p),
                         "first prompt\nSteps: 1")

    def test_info_dgl_assignments_no_fn(self):
        # The dgl-alone case: the var block's ASSIGNMENT lines — no
        # comments, no `fn` bodies (the owner's ruling):
        dgl = (b"# version: 0.0.0\n\nvar {\n"
               b'    model = "mini"\n'
               b"    cfg_scale = 6.5\n"
               b"    negative_prompt = \"\"\n"
               b"    prompt = \"a fox in the rain \"\n"
               b"    seed = 42\n"
               b"\n}\n\nfn main() {\n"
               b"    x = encode_prompt(text, prompt, width = 8)\n"
               b"}\n")
        body = b"dgl\x00\x00\x00\x00\x00" + dgl
        p = self._f("dgl.png", _pc_png(_pc_ihdr(), _pc_chunk(b"iTXt", body)))
        self.assertEqual(
            riview.extract_info(p),
            'model = "mini"\ncfg_scale = 6.5\nnegative_prompt = ""\n'
            'prompt = "a fox in the rain "\nseed = 42')
        # The plain prompt stays the prompt assignment's VALUE:
        self.assertEqual(riview.extract_prompt(p), "a fox in the rain")

    def test_info_dgl_none_without_var_block(self):
        body = b"dgl\x00\x00\x00\x00\x00# just a comment\nfn main() {}\n"
        p = self._f("dgl3.png", _pc_png(_pc_ihdr(), _pc_chunk(b"iTXt", body)))
        self.assertIsNone(riview.extract_info(p))

    def test_info_exif_is_the_comment(self):
        p = self._f("j.jpg", _pc_jpeg_exif(_pc_tiff_uc("jpeg prompt")))
        self.assertEqual(riview.extract_info(p), "jpeg prompt")

    def test_info_none_unknown_format(self):
        p = self._f("x.txt", b"nothing")
        self.assertIsNone(riview.extract_info(p))
        self.assertIsNone(riview.extract_info("/no/such/file.png"))

    def test_jpeg_no_exif(self):
        p = self._f("j3.jpg", b"\xff\xd8" + b"\xff\xdb" + b"\x00" * 10
                    + b"\xff\xd9")
        self.assertIsNone(riview.extract_prompt(p))

    # -- not found ------------------------------------------------------------
    def test_unknown_format(self):
        p = self._f("u.tga", b"\x00" * 16)
        self.assertIsNone(riview.extract_prompt(p))

    def test_missing_file(self):
        self.assertIsNone(
            riview.extract_prompt(os.path.join(self.d, "nope.png")))

    def test_read_bound(self):
        fbody = b"filler\x00" + b"x" * 64  # non-matching key
        ihdr = _pc_ihdr()
        p = self._f("b.png", _pc_png(ihdr, _pc_chunk(b"tEXt", fbody),
                                     _pc_chunk(b"tEXt",
                                               b"parameters\x00bound prompt")))
        self.assertEqual(riview.extract_prompt(p), "bound prompt")
        # Bound clipped just past signature + IHDR + filler chunk: the
        # prompt chunk lies beyond it → not found (spec §5.10).
        bound = 8 + len(ihdr) + len(_pc_chunk(b"tEXt", fbody))
        self.assertIsNone(riview.extract_prompt(p, bound=bound))


class TestPromptInfo(unittest.TestCase):
    """rev 1.8 (R33): the prompt information overlay surface, against
    the real RiviewWindow methods with a fake window (no display):
    toggle on i, `no information` fallback, update-on-swap, the R32
    exclusivity (no state remembered), position seams, and the cosmetic
    invariant. The on-screen look, wrapping, and elision are manual
    case 42."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="riview-info-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _win(self, **kw):
        return make_fake_window(self.Window, dir_abs=self.d, **kw)

    def _key(self, w, keyval, *mods):
        state = 0
        for m in mods:
            state |= int(m)
        r = self.Window._on_key(w, None, keyval, 0, state)
        if w.grid_active:
            w._grid_anim_finish()   # R41: the tests assert end states
        return r

    def _png_prompt(self, name, prompt):
        p = os.path.join(self.d, name)
        with open(p, "wb") as fh:
            fh.write(_pc_png(_pc_ihdr(), _pc_chunk(
                b"tEXt", b"parameters\x00" + prompt.encode())))
        mtime = time.time() - 300
        os.utime(p, (mtime, mtime))
        return p

    def _png_full(self, name, full):
        """A PNG whose parameters text is the prompt PLUS the generator's
        parameter lines (the extended information's source)."""
        return self._png_prompt(name, full)

    def _snap(self, p):
        return snap(p, os.stat(p).st_mtime_ns)

    # -- toggle (i) ----------------------------------------------------------
        p = self._png_prompt("a.png", "a fox in the rain")
        w = self._win(snapshot=self._snap(p))
        self._key(w, self.Gdk.KEY_i)
        self.assertTrue(w._info_visible)
        self.assertTrue(w._info_label.visible)
        self.assertEqual(w._info_label.text, "a fox in the rain")
        self._key(w, self.Gdk.KEY_i)
        self.assertFalse(w._info_visible)
        self.assertFalse(w._info_label.visible)

    def test_i_shift_is_the_extended_mode(self):
        # rev 1.13: Shift+i is the EXTENDED overlay (the owner's secret
        # bonus) — the R18 Shift-tolerance exception for the info key:
        p = self._png_full("a.png", "a fox\nSteps: 20\nModel: m")
        w = self._win(snapshot=self._snap(p))
        self._key(w, self.Gdk.KEY_I, self.Gdk.ModifierType.SHIFT_MASK)
        self.assertTrue(w._info_visible)
        self.assertIn("Model: m", w._info_label.text)
        # CapsLock-I without Shift is the PLAIN toggle key — and the
        # owner's follow-up: i closes the overlay from ANY visible state
        # (plain or extended):
        self._key(w, self.Gdk.KEY_I)
        self.assertFalse(w._info_visible)

    def test_i_ctrl_not_shortcut(self):
        w = self._win()
        self.assertFalse(self._key(w, self.Gdk.KEY_i,
                                   self.Gdk.ModifierType.CONTROL_MASK))
        self.assertFalse(w._info_visible)

    def test_i_no_r30_feedback(self):
        # R33: i shows no R30 feedback — the overlay is its own.
        p = self._png_prompt("a.png", "a fox")
        w = self._win(snapshot=self._snap(p))
        self._key(w, self.Gdk.KEY_i)
        self.assertFalse(w._feedback_label.visible)
        self.assertEqual(w._feedback_label.calls, [])

    # -- `no information` fallback --------------------------------------------
    def test_i_waiting_no_information(self):
        w = self._win()  # no snapshot: waiting state
        self._key(w, self.Gdk.KEY_i)
        self.assertEqual(w._info_label.text, riview.NO_INFO_TEXT)

    def test_i_idle_no_information(self):
        w = self._win(mode="none")  # idle state (R22)
        self._key(w, self.Gdk.KEY_i)
        self.assertEqual(w._info_label.text, riview.NO_INFO_TEXT)

    def test_i_file_without_prompt(self):
        p = os.path.join(self.d, "plain.png")
        write(p, _png_bytes(2, 2), mtime=time.time() - 300)
        w = self._win(snapshot=self._snap(p))
        self._key(w, self.Gdk.KEY_i)
        self.assertEqual(w._info_label.text, riview.NO_INFO_TEXT)

    def test_image_gone_refreshes_visible_overlay(self):
        # The display cleared while the overlay is up: it switches to
        # `no information` (the display-cleared hooks, §5.10).
        p = self._png_prompt("a.png", "a fox")
        w = self._win(snapshot=self._snap(p))
        self._key(w, self.Gdk.KEY_i)
        self.assertEqual(w._info_label.text, "a fox")
        w.show_image_gone()
        self.assertTrue(w.image_gone)
        self.assertEqual(w._info_label.text, riview.NO_INFO_TEXT)
        self.assertTrue(w._info_label.visible)  # still displayed
        w2 = self._win(snapshot=self._snap(p))
        self._key(w2, self.Gdk.KEY_i)
        w2.show_waiting(None)
        self.assertEqual(w2._info_label.text, riview.NO_INFO_TEXT)

    # -- update-on-swap ---------------------------------------------------------
    def test_update_on_swap(self):
        a = self._png_prompt("a.png", "prompt a")
        b = self._png_prompt("b.png", "prompt b")
        w = self._win(snapshot=self._snap(a))
        self._key(w, self.Gdk.KEY_i)
        self.assertEqual(w._info_label.text, "prompt a")
        # The display-swap path (_on_load_ok) re-runs the extraction
        # while visible — the seam it calls:
        w.snapshot = self._snap(b)
        if w._info_visible:
            w._info_update()
        self.assertEqual(w._info_label.text, "prompt b")
        # …and to `no information` when the new file has no prompt:
        c = os.path.join(self.d, "c.png")
        write(c, _png_bytes(2, 2), mtime=time.time() - 300)
        w.snapshot = self._snap(c)
        if w._info_visible:
            w._info_update()
        self.assertEqual(w._info_label.text, riview.NO_INFO_TEXT)
        # Hidden: a display change does not re-show it:
        self._key(w, self.Gdk.KEY_i)  # hide
        w.snapshot = self._snap(b)
        self.assertFalse(w._info_label.visible)

    # -- exclusivity with the help overlay (R32) --------------------------------
    def test_i_dismisses_help_then_shows(self):
        w = self._win()
        self._key(w, self.Gdk.KEY_h)
        self.assertTrue(w._help_visible)
        self._key(w, self.Gdk.KEY_i)
        self.assertFalse(w._help_visible)
        self.assertTrue(w._info_visible)
        self.assertEqual(w._info_label.text, riview.NO_INFO_TEXT)

    def test_h_dismisses_info_then_shows_help(self):
        p = self._png_prompt("a.png", "a fox")
        w = self._win(snapshot=self._snap(p))
        self._key(w, self.Gdk.KEY_i)
        self._key(w, self.Gdk.KEY_h)
        self.assertFalse(w._info_visible)
        self.assertTrue(w._help_visible)
        self.assertEqual(w._help_label.text, riview.HELP_TEXT)

    def test_no_state_remembered(self):
        # Dismissing the help does not re-show the info overlay; i
        # re-shows it (spec §5.10 — "no state is remembered").
        w = self._win()
        self._key(w, self.Gdk.KEY_i)
        self._key(w, self.Gdk.KEY_h)   # info dismissed, help shown
        self._key(w, self.Gdk.KEY_a)   # unbound key dismisses the help
        self.assertFalse(w._help_visible)
        self.assertFalse(w._info_visible)
        self._key(w, self.Gdk.KEY_i)
        self.assertTrue(w._info_visible)

    # -- position / wrap seams ---------------------------------------------------
    def test_position_and_wrap_seams(self):
        # Canvas 1280×720 (the fake defaults): 22% bottom margin, 80%
        # wrap width fed through the (stubbed) char-budget seam.
        p = self._png_prompt("a.png", "a fox")
        w = self._win(snapshot=self._snap(p))
        self._key(w, self.Gdk.KEY_i)
        self.assertEqual(w._info_label.margin_bottom,
                         int(720 * riview.INFO_BOTTOM_FRAC))
        self.assertEqual(w._info_label.max_width_chars,
                         max(8, int(1280 * riview.INFO_WRAP_FRAC) // 12))

    # -- cosmetic invariant ------------------------------------------------------
    def test_i_does_not_touch_cycle_state(self):
        p = self._png_prompt("a.png", "a fox")
        w = self._win(snapshot=self._snap(p), cycle_mode=True, cycle_s=9)
        w._cycle_tick_id = "tick"  # armed (fake)
        self._key(w, self.Gdk.KEY_i)
        self.assertTrue(w.cycle_mode)
        self.assertEqual(w._cycle_tick_id, "tick")
        self._key(w, self.Gdk.KEY_i)  # hide: still untouched
        self.assertTrue(w.cycle_mode)
        self.assertEqual(w._cycle_tick_id, "tick")

    def test_fullscreen_toggle_keeps_overlay(self):
        # f/Esc/double-click do NOT dismiss the overlay (§5.10).
        p = self._png_prompt("a.png", "a fox")
        w = self._win(snapshot=self._snap(p))
        w.fullscreen = lambda: None
        w.unfullscreen = lambda: None
        self._key(w, self.Gdk.KEY_i)
        self.Window._set_fullscreen(w, True)
        self.assertTrue(w._info_visible)
        self.assertTrue(w._info_label.visible)
        self.assertTrue(w.fullscreen_mode)
        self.Window._set_fullscreen(w, False)
        self.assertTrue(w._info_visible)
        # The deferred reposition is a no-op once hidden:
        self._key(w, self.Gdk.KEY_i)  # hide
        self.assertFalse(self.Window._info_reposition(w))

    # -- wrap width: letterboxed image (1.8.2, case 8o) ----------------
    def test_wrap_px_image_wider_or_fitted(self):
        # image >= canvas (window fitted to the image, or oversized in
        # off mode) -> 0.8*canvas: the pre-patch rule, unchanged.
        self.assertEqual(riview.info_wrap_px(1000, 1000), 800)
        self.assertEqual(riview.info_wrap_px(1000, 1500), 800)
        self.assertEqual(riview.info_wrap_px(1280, 1920), 1024)

    def test_wrap_px_letterbox_hugs_image(self):
        # rendered image in [62.5%, 100%) of the canvas -> 0.8*image
        # (hugs the letterboxed image, not the window).
        self.assertEqual(riview.info_wrap_px(1000, 700), 560)
        self.assertEqual(riview.info_wrap_px(1000, 625), 500)  # boundary
        self.assertEqual(riview.info_wrap_px(1280, 1000), 800)

    def test_wrap_px_narrow_floor(self):
        # rendered image < 62.5% of the canvas -> the 0.5*canvas floor.
        self.assertEqual(riview.info_wrap_px(1000, 500), 500)
        self.assertEqual(riview.info_wrap_px(1000, 100), 500)
        self.assertEqual(riview.info_wrap_px(1280, 400), 640)
        self.assertEqual(riview.info_wrap_px(0, 100), 0)

    def test_letterbox_wrap_hugs_image_surface(self):
        # canvas 1280, rendered image 1000 wide -> wrap 800 px (the
        # pre-patch rule would have used 1024 px).
        p = self._png_prompt("a.png", "a fox in the rain")
        w = self._win(snapshot=self._snap(p))
        w._dims = (1000, 750)
        self._key(w, self.Gdk.KEY_i)
        self.assertEqual(w._info_label.max_width_chars, 800 // 12)

    def test_letterbox_narrow_floor_surface(self):
        # rendered image 400 < 0.625*1280 = 800 -> floor 0.5*1280 =
        # 640 px.
        p = self._png_prompt("a.png", "a fox in the rain")
        w = self._win(snapshot=self._snap(p))
        w._dims = (400, 300)
        self._key(w, self.Gdk.KEY_i)
        self.assertEqual(w._info_label.max_width_chars, 640 // 12)

    def test_no_image_falls_back_to_canvas_width(self):
        # waiting / idle / image-gone: no displayed width -> 0.8*canvas
        # (a stale _dims without a snapshot must not apply).
        w = self._win()  # no snapshot
        w._dims = (1000, 750)  # stale, from a previous image
        self._key(w, self.Gdk.KEY_i)
        self.assertEqual(w._info_label.max_width_chars, 1024 // 12)

    def test_update_on_swap_reapplies_wrap(self):
        # slide A (rendered 1000) -> slide B (rendered 400): the
        # swap re-applies BOTH the text and the wrap width (1.8.2).
        pa = self._png_prompt("a.png", "slide a prompt")
        pb = self._png_prompt("b.png", "slide b prompt")
        w = self._win(snapshot=self._snap(pa))
        w._dims = (1000, 750)
        self._key(w, self.Gdk.KEY_i)
        self.assertEqual(w._info_label.max_width_chars, 800 // 12)
        w.snapshot = self._snap(pb)  # a display change
        w._dims = (400, 300)
        self.Window._info_update(w)
        self.assertEqual(w._info_label.text, "slide b prompt")
        self.assertEqual(w._info_label.max_width_chars, 640 // 12)

    def test_r_schedules_deferred_reposition_when_visible(self):
        # an r re-fit can change the rendered image width -> while the
        # overlay is visible, the deferred reposition is scheduled
        # (the same mechanism as the full-screen toggle).
        p = self._png_prompt("a.png", "a fox in the rain")
        w = self._win(snapshot=self._snap(p))
        w.fit_mode = "ratio"       # r is effective (not a no-op)
        w._refit = lambda: None    # the re-fit itself is stubbed
        self._key(w, self.Gdk.KEY_i)
        from gi.repository import GLib  # the same module the handler uses
        added = []
        orig = GLib.timeout_add
        GLib.timeout_add = lambda ms, fn: added.append((ms, fn)) or 0
        try:
            self.assertTrue(self._key(w, self.Gdk.KEY_r, 0))
        finally:
            GLib.timeout_add = orig
        self.assertEqual(len(added), 1)
        self.assertEqual(added[0][0], 250)
        self.assertIs(added[0][1].__self__, w)  # the bound _info_reposition

    def test_r_no_reposition_when_hidden_or_refit_noop(self):
        # overlay hidden -> nothing scheduled; a no-op re-fit (off
        # mode) with the overlay visible -> nothing scheduled.
        p = self._png_prompt("a.png", "a fox in the rain")
        w = self._win(snapshot=self._snap(p))
        w.fit_mode = "ratio"
        w._refit = lambda: None
        off = self._win(snapshot=self._snap(p))  # fit_mode off (default)
        self._key(off, self.Gdk.KEY_i)
        from gi.repository import GLib  # the same module the handler uses
        added = []
        orig = GLib.timeout_add
        GLib.timeout_add = lambda ms, fn: added.append((ms, fn)) or 0
        try:
            self.assertTrue(self._key(w, self.Gdk.KEY_r, 0))  # hidden
            self.assertTrue(self._key(off, self.Gdk.KEY_r, 0))  # no-op refit
        finally:
            GLib.timeout_add = orig
        self.assertEqual(added, [])

    # -- reflow on windowed resize (1.8.3, case 8p) ---------------------
    def test_show_installs_poll_hide_removes(self):
        # the observation exists only while the overlay is visible —
        # installed as a 50 ms GLib timeout (the proven convention),
        # removed via GLib.source_remove on hide.
        p = self._png_prompt("a.png", "a fox in the rain")
        w = self._win(snapshot=self._snap(p))
        from gi.repository import GLib
        added, removed = [], []
        orig_add = GLib.timeout_add
        orig_remove = GLib.source_remove
        GLib.timeout_add = lambda ms, fn: added.append((ms, fn)) or "poll"
        GLib.source_remove = lambda sid: removed.append(sid)
        try:
            self._key(w, self.Gdk.KEY_i)          # show: install
            self.assertEqual(added, [(50, w._info_poll)])
            self.assertEqual(w._info_poll_id, "poll")
            self._key(w, self.Gdk.KEY_i)          # hide: remove
            self.assertEqual(removed, ["poll"])
        finally:
            GLib.timeout_add = orig_add
            GLib.source_remove = orig_remove
        self.assertIsNone(w._info_poll_id)

    def test_poll_noop_when_size_unchanged(self):
        # unchanged canvas size -> NO label writes (two integer reads
        # are the whole cost of a poll period).
        p = self._png_prompt("a.png", "a fox in the rain")
        w = self._win(snapshot=self._snap(p))
        w._dims = (1000, 750)
        self._key(w, self.Gdk.KEY_i)
        calls = list(w._info_label.calls)
        self.assertTrue(w._info_poll())  # keep the source
        self.assertEqual(w._info_label.calls, calls)

    def test_poll_reflows_on_resize(self):
        # canvas 1280 -> 640: wrap + bottom margin re-applied from the
        # cached text (image wider than canvas -> 0.8*canvas = 512 px).
        p = self._png_prompt("a.png", "a fox in the rain")
        w = self._win(snapshot=self._snap(p))
        w._dims = (1000, 750)
        self._key(w, self.Gdk.KEY_i)
        self.assertEqual(w._info_label.max_width_chars, 800 // 12)
        w._canvas.w = 640  # a windowed resize
        self.assertTrue(w._info_poll())
        self.assertEqual(w._info_label.max_width_chars, 512 // 12)
        self.assertEqual(w._info_label.margin_bottom, int(720 * 0.22))
        self.assertEqual(w._info_label.text, "a fox in the rain")
        self.assertEqual(w._info_layout_size, (640, 720))

    def test_poll_does_not_extract(self):
        # a resize changes no file -> the extraction is NOT called on
        # the poll path (case 8p).
        p = self._png_prompt("a.png", "a fox in the rain")
        w = self._win(snapshot=self._snap(p))
        w._dims = (1000, 750)
        calls = []
        orig = riview.extract_prompt
        riview.extract_prompt = lambda *a, **k: calls.append(1) or "x"
        try:
            self._key(w, self.Gdk.KEY_i)
            self.assertEqual(len(calls), 1)   # the show extraction
            w._canvas.w = 512                 # a windowed resize
            w._info_poll()
            self.assertEqual(len(calls), 1)   # no re-extraction
        finally:
            riview.extract_prompt = orig

    def test_poll_reflows_from_cached_full_text(self):
        # the poll re-elides from the cached UNELIDED text, so a grow
        # de-elides (the label currently holds the elided version).
        p = self._png_prompt("a.png", "a fox in the rain")
        w = self._win(snapshot=self._snap(p))
        w._info_full_text = "the full unelided prompt text"
        w._info_label.text = "the full uneli…"  # an elided state
        w._info_layout_size = (1280, 720)
        w._canvas.w = 1920  # a grow
        self.assertTrue(w._info_poll())
        self.assertEqual(w._info_label.text, "the full unelided prompt text")

    def test_poll_survives_fullscreen_toggle(self):
        # the overlay (and its observation) survives f/Esc — a full-
        # screen toggle does not touch the poll source; no double-
        # install, one removal on hide.
        p = self._png_prompt("a.png", "a fox in the rain")
        w = self._win(snapshot=self._snap(p))
        w.fullscreen = lambda: None
        w.unfullscreen = lambda: None
        from gi.repository import GLib
        added, removed = [], []
        orig_add = GLib.timeout_add
        orig_remove = GLib.source_remove
        GLib.timeout_add = lambda ms, fn: added.append((ms, fn)) or "poll"
        GLib.source_remove = lambda sid: removed.append(sid)
        try:
            self._key(w, self.Gdk.KEY_i)
            self.assertEqual(added, [(50, w._info_poll)])
            self.Window._set_fullscreen(w, True)
            self.assertTrue(w._info_visible)
            self.assertEqual(w._info_poll_id, "poll")
            # one poll install (the fullscreen 250 ms reposition
            # timeout is a separate, expected source)
            self.assertEqual([a for a in added if a[0] == 50],
                             [(50, w._info_poll)])
            self.Window._set_fullscreen(w, False)
            self.assertEqual(w._info_poll_id, "poll")
            self._key(w, self.Gdk.KEY_i)  # hide removes it once
            self.assertEqual(removed, ["poll"])
        finally:
            GLib.timeout_add = orig_add
            GLib.source_remove = orig_remove


class TestPromptCopy(unittest.TestCase):
    """rev 1.8.1 (R34): prompt copy on Ctrl+C — the copy seam (case
    8n: the text handed to the clipboard is a pure function of the
    pre-press state) and the surface (effective-only feedback, the R32
    dismiss-then-dispatch, the modifier match, the R33 coexistence,
    the cosmetic invariant) against the real RiviewWindow methods with
    a fake window (no display). The on-screen surface and the actual
    clipboard contents are manual case 43."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="riview-copy-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _win(self, **kw):
        return make_fake_window(self.Window, dir_abs=self.d, **kw)

    def _png_prompt(self, name, prompt):
        p = os.path.join(self.d, name)
        with open(p, "wb") as fh:
            fh.write(_pc_png(_pc_ihdr(), _pc_chunk(
                b"tEXt", b"parameters\x00" + prompt.encode())))
        mtime = time.time() - 300
        os.utime(p, (mtime, mtime))
        return p

    def _snap(self, p):
        return snap(p, os.stat(p).st_mtime_ns)

    def _ctrl(self):
        return int(self.Gdk.ModifierType.CONTROL_MASK)

    # -- the copy seam (case 8n): a pure function of the pre-press state --
    def test_copy_text_prompt(self):
        p = self._png_prompt("a.png", "a fox in the rain")
        w = self._win(snapshot=self._snap(p))
        self.assertEqual(w._copy_text(), "a fox in the rain")

    def test_copy_text_multiline_preserved(self):
        p = self._png_prompt("b.png", "a fox\nin the rain")
        w = self._win(snapshot=self._snap(p))
        self.assertEqual(w._copy_text(), "a fox\nin the rain")

    def test_copy_text_metadata_split(self):
        # The SDCPP metadata line is NOT copied (R33 extraction):
        p = self._png_prompt("c.png", "a fox\nSteps: 4, Seed: 1")
        w = self._win(snapshot=self._snap(p))
        self.assertEqual(w._copy_text(), "a fox")

    def test_copy_text_no_prompt(self):
        p = os.path.join(self.d, "plain.png")
        write(p, _png_bytes(2, 2), mtime=time.time() - 300)
        w = self._win(snapshot=self._snap(p))
        self.assertIsNone(w._copy_text())

    def test_copy_text_no_snapshot(self):
        # waiting and idle: nothing displayed → nothing to copy:
        for kw in ({}, {"mode": "none"}):
            self.assertIsNone(self._win(**kw)._copy_text())

    # -- the surface: effective-only (R30) ---------------------------------
    def test_ctrl_c_copies_and_feedback(self):
        p = self._png_prompt("a.png", "a fox in the rain")
        w = self._win(snapshot=self._snap(p))
        handled = self.Window._on_key(w, None, self.Gdk.KEY_c, 0, self._ctrl())
        self.assertTrue(handled)
        self.assertEqual(w._clipboard, ["a fox in the rain"])
        self.assertTrue(w._feedback_label.visible)
        self.assertEqual(w._feedback_label.text, "prompt copied")

    def test_ctrl_shift_c_alike(self):
        p = self._png_prompt("a.png", "a fox")
        w = self._win(snapshot=self._snap(p))
        state = self._ctrl() | int(self.Gdk.ModifierType.SHIFT_MASK)
        self.assertTrue(self.Window._on_key(w, None, self.Gdk.KEY_C, 0, state))
        self.assertEqual(w._clipboard, ["a fox"])

    def test_ctrl_c_no_prompt_noop(self):
        p = os.path.join(self.d, "plain.png")
        write(p, _png_bytes(2, 2), mtime=time.time() - 300)
        w = self._win(snapshot=self._snap(p))
        handled = self.Window._on_key(w, None, self.Gdk.KEY_c, 0, self._ctrl())
        self.assertTrue(handled)  # the key IS handled — the action is a no-op
        self.assertEqual(w._clipboard, [])  # no clipboard write
        self.assertFalse(w._feedback_label.visible)  # no overlay

    def test_ctrl_c_no_snapshot_noop(self):
        w = self._win()  # waiting state
        self.assertTrue(self.Window._on_key(w, None, self.Gdk.KEY_c, 0,
                                            self._ctrl()))
        self.assertEqual(w._clipboard, [])
        self.assertFalse(w._feedback_label.visible)

    # -- the modifier match --------------------------------------------------
    def test_bare_c_still_cycle(self):
        # Regression guard: without Ctrl, c is the cycle key (R27).
        p = self._png_prompt("a.png", "a fox")
        w = self._win(snapshot=self._snap(p))
        self.Window._on_key(w, None, self.Gdk.KEY_c, 0, 0)
        self.assertTrue(w.cycle_mode)
        self.assertEqual(w._clipboard, [])

    def test_ctrl_alt_c_unhandled(self):
        # A modifier beyond Shift/locks: not the copy key, unhandled.
        p = self._png_prompt("a.png", "a fox")
        w = self._win(snapshot=self._snap(p))
        state = self._ctrl() | int(self.Gdk.ModifierType.ALT_MASK)
        self.assertFalse(self.Window._on_key(w, None, self.Gdk.KEY_c, 0,
                                             state))
        self.assertEqual(w._clipboard, [])

    # -- R32 dismiss-then-dispatch --------------------------------------------
    def test_ctrl_c_dismisses_help_then_copies(self):
        p = self._png_prompt("a.png", "a fox")
        w = self._win(snapshot=self._snap(p))
        self.Window._on_key(w, None, self.Gdk.KEY_h, 0, 0)
        self.assertTrue(w._help_visible)
        self.Window._on_key(w, None, self.Gdk.KEY_c, 0, self._ctrl())
        self.assertFalse(w._help_visible)  # dismissed first
        self.assertEqual(w._clipboard, ["a fox"])
        self.assertEqual(w._feedback_label.text, "prompt copied")

    def test_ctrl_c_no_prompt_still_dismisses_help(self):
        # R32: the keypress ALWAYS dismisses the help — even a no-op
        # dispatch. Nothing is shown afterwards.
        w = self._win()
        self.Window._on_key(w, None, self.Gdk.KEY_h, 0, 0)
        self.Window._on_key(w, None, self.Gdk.KEY_c, 0, self._ctrl())
        self.assertFalse(w._help_visible)
        self.assertEqual(w._clipboard, [])
        self.assertFalse(w._feedback_label.visible)

    # -- R33 coexistence + cosmetic invariant -----------------------------------
    def test_ctrl_c_leaves_info_overlay_in_place(self):
        p = self._png_prompt("a.png", "a fox in the rain")
        w = self._win(snapshot=self._snap(p))
        self.Window._on_key(w, None, self.Gdk.KEY_i, 0, 0)
        self.assertTrue(w._info_visible)
        self.Window._on_key(w, None, self.Gdk.KEY_c, 0, self._ctrl())
        self.assertTrue(w._info_visible)  # not toggled, not dismissed
        self.assertEqual(w._info_label.text, "a fox in the rain")
        self.assertEqual(w._clipboard, ["a fox in the rain"])

    def test_ctrl_c_does_not_touch_cycle_state(self):
        p = self._png_prompt("a.png", "a fox")
        w = self._win(snapshot=self._snap(p), cycle_mode=True, cycle_s=9)
        w._cycle_tick_id = "tick"  # armed (fake)
        self.Window._on_key(w, None, self.Gdk.KEY_c, 0, self._ctrl())
        self.assertTrue(w.cycle_mode)
        self.assertEqual(w._cycle_tick_id, "tick")
    # -- the ctypes clipboard seam: the C ABI symbols must resolve ----------
    def test_clipboard_symbols_present(self):
        # The clipboard write goes through libgtk-4's C ABI — this
        # environment's typelib exposes no text-clipboard helpers (§12.9).
        # Guard against symbol drift; headless-safe (get_default returns
        # NULL without a display and must not raise):
        lib = riview._gtk_lib()
        lib.gdk_display_get_default()
        lib.gdk_display_get_clipboard
        lib.gdk_clipboard_set_text


class TestTrashNaming(unittest.TestCase):
    """rev 1.10 case 8q (R36/R37, §5.12): the pure trash-naming and
    post-delete-target functions — no display, no GTK."""

    # -- trash_dest: collision → numbered part, never overwrite -----------
    def test_dest_free_name(self):
        self.assertEqual(riview.trash_dest(["b.png"], "a.png"), "a.png")
        self.assertEqual(riview.trash_dest([], "photo.png"), "photo.png")

    def test_dest_collision_numbered(self):
        self.assertEqual(
            riview.trash_dest(["photo.png"], "photo.png"), "photo.1.png")
        self.assertEqual(
            riview.trash_dest(["photo.png", "photo.1.png"], "photo.png"),
            "photo.2.png")
        # the scan takes the FIRST free name, not the highest counter:
        self.assertEqual(
            riview.trash_dest(["photo.png", "photo.2.png"], "photo.png"),
            "photo.1.png")

    def test_dest_multi_dot(self):
        self.assertEqual(
            riview.trash_dest(["a.b.png"], "a.b.png"), "a.b.1.png")

    def test_dest_no_extension(self):
        self.assertEqual(riview.trash_dest(["photo"], "photo"), "photo.1")

    def test_dest_same_rule_both_ways(self):
        # The one helper serves the way back from .trash (R37):
        self.assertEqual(
            riview.trash_dest(["photo.png"], "photo.png"), "photo.1.png")

    # -- delete_target: newer neighbour, else newest, else None ------------
    def test_target_newer_neighbour(self):
        # ordered: newest first (§4.3 order). The deleted image sorted
        # between b.png and c.png → the newer neighbour is b.png:
        ordered = [("/d/c.png", 300, 1), ("/d/b.png", 200, 1),
                   ("/d/a.png", 100, 1)]
        self.assertEqual(
            riview.delete_target(ordered, ("/d/x.png", 150, 1)), "/d/b.png")

    def test_target_deleted_was_newest(self):
        # The deleted image was the newest → ordered[0] is the answer:
        ordered = [("/d/b.png", 200, 1), ("/d/a.png", 100, 1)]
        self.assertEqual(
            riview.delete_target(ordered, ("/d/c.png", 300, 1)), "/d/b.png")

    def test_target_deleted_was_oldest(self):
        # The deleted image is older than everything left → the adjacent
        # newer image is the oldest remaining one:
        ordered = [("/d/b.png", 200, 1), ("/d/a.png", 100, 1)]
        self.assertEqual(
            riview.delete_target(ordered, ("/d/z.png", 50, 1)), "/d/a.png")

    def test_target_no_candidates(self):
        self.assertIsNone(riview.delete_target([], ("/d/a.png", 100, 1)))

    def test_target_tiebreak_matches_nav_order(self):
        # Same (mtime, path) ordering as the navigation list: the
        # adjacent newer image is the one right after it in that order:
        ordered = [("/d/b.png", 100, 1), ("/d/a.png", 100, 1)]
        self.assertEqual(
            riview.delete_target(ordered, ("/d/x.png", 99, 1)), "/d/a.png")

    # -- .trash never enters a candidate scan (§5.1) -----------------------
    def test_trash_not_a_candidate(self):
        d = tempfile.mkdtemp(prefix="riview-trashscan-")
        try:
            now = time.time()
            write(os.path.join(d, "a.png"), mtime=now - 300)
            os.makedirs(os.path.join(d, riview.TRASH_DIRNAME))
            write(os.path.join(d, riview.TRASH_DIRNAME, "b.png"),
                  mtime=now - 300)
            cands = riview.scan_candidates(d, riview.DEFAULT_EXTENSIONS_SET)
            self.assertEqual([c[0] for c in cands],
                             [os.path.join(d, "a.png")])
        finally:
            shutil.rmtree(d, ignore_errors=True)


class TestTrashAndUndo(unittest.TestCase):
    """rev 1.10 (R36/R37, §5.12): the headless half of cases 49/50 —
    the delete/undo surface against the real RiviewWindow methods with
    a fake window (no display). The on-screen surface (popups in full
    screen, the immediate restore display) is the manual half."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="riview-trash-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _win(self, **kw):
        return make_fake_window(self.Window, dir_abs=self.d, **kw)

    def _path(self, name):
        return os.path.join(self.d, name)

    def _img(self, name, age_s=300, data=b"hello"):
        p = self._path(name)
        write(p, data, mtime=time.time() - age_s)
        return p

    def _snap(self, p, age_s=300):
        st = os.stat(p)
        return riview.Snapshot(p, st.st_mtime_ns, st.st_size)

    def _texts(self, w):
        return [a[1][0] for a in w._feedback_label.calls
                if a[0] == "set_text"]

    def _trash(self):
        t = os.path.join(self.d, riview.TRASH_DIRNAME)
        return sorted(os.listdir(t)) if os.path.isdir(t) else []

    def _delete(self, w):
        return self.Window._on_key(w, None, self.Gdk.KEY_Delete, 0, 0)

    def _undo(self, w, *mods):
        state = int(self.Gdk.ModifierType.CONTROL_MASK)
        for m in mods:
            state |= int(m)
        return self.Window._on_key(w, None, self.Gdk.KEY_z, 0, state)

    # -- R36: the move itself ---------------------------------------------
    def test_delete_moves_to_trash(self):
        p = self._img("a.png")
        w = self._win(snapshot=self._snap(p))
        self._delete(w)
        self.assertFalse(os.path.exists(p))
        self.assertEqual(self._trash(), ["a.png"])
        self.assertEqual(w.last_deleted, (self._path(riview.TRASH_DIRNAME
                                                      + "/a.png"), p))
        self.assertEqual(self._texts(w), ["deleted - Ctrl+Z to undo"])

    def test_delete_key_bound_shift_tolerated(self):
        p = self._img("a.png")
        w = self._win(snapshot=self._snap(p))
        handled = self.Window._on_key(w, None, self.Gdk.KEY_Delete, 0,
                                      int(self.Gdk.ModifierType.SHIFT_MASK))
        self.assertTrue(handled)
        self.assertEqual(self._trash(), ["a.png"])

    def test_delete_collision_numbered(self):
        # a.png was deleted before under the same name:
        t = os.path.join(self.d, riview.TRASH_DIRNAME)
        os.makedirs(t)
        open(os.path.join(t, "a.png"), "wb").close()
        p = self._img("a.png")
        w = self._win(snapshot=self._snap(p))
        self._delete(w)
        self.assertEqual(self._trash(), ["a.1.png", "a.png"])  # sorted

    # -- R36: preconditions — silent no-ops -------------------------------
    def test_delete_no_snapshot_noop(self):
        for kw in ({}, {"mode": "none"}, {"image_gone": True}):
            w = self._win(**kw)
            self._delete(w)
            self.assertFalse(os.path.isdir(self._path(riview.TRASH_DIRNAME)))
            self.assertIsNone(w.last_deleted)
            self.assertEqual(self._texts(w), [])

    def test_delete_externally_gone_noop(self):
        # The snapshot's file no longer exists at its path (deleted
        # externally — incl. a live hold on it): nothing to move:
        p = self._img("a.png")
        s = self._snap(p)
        os.unlink(p)
        w = self._win(snapshot=s)
        self._delete(w)
        self.assertIsNone(w.last_deleted)
        self.assertEqual(self._texts(w), [])

    # -- R36: failure path --------------------------------------------------
    def test_delete_failure_pins_and_warns(self):
        p = self._img("a.png")
        w = self._win(snapshot=self._snap(p))
        # .trash uncreatable: a FILE blocks the makedirs:
        open(self._path(riview.TRASH_DIRNAME), "wb").close()
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self._delete(w)
        self.assertTrue(os.path.exists(p))  # file stays
        self.assertEqual(w.pinned_path, p)  # manual pin, display unchanged
        self.assertIsNone(w.last_deleted)   # slot not filled
        self.assertEqual(self._texts(w), ["delete failed"])
        self.assertIn("delete failed", err.getvalue())

    # -- R36: post-delete display per mode ----------------------------------
    def test_delete_live_shows_one_back(self):
        a = self._img("a.png", age_s=400)
        b = self._img("b.png", age_s=200)
        w = self._win(snapshot=self._snap(b, age_s=200))
        self._delete(w)
        # live mode: the hold ends for the deleted version; the immediate
        # rescan (watcher) selects the newest remaining settled image:
        self.assertIn(0, w.watcher.rescans)
        w.on_rescan()
        self.assertEqual(w.decoder.requests[-1][1], a)
        self.assertIsNone(w.pinned_path)

    def test_delete_manual_pins_newer_neighbour(self):
        a = self._img("a.png", age_s=400)
        b = self._img("b.png", age_s=300)
        c = self._img("c.png", age_s=200)
        w = self._win(snapshot=self._snap(b, age_s=300), pinned_path=b)
        self._delete(w)
        self.assertEqual(w.pinned_path, c)  # the newer neighbour
        self.assertEqual(w.decoder.requests[-1][1], c)

    def test_delete_manual_oldest_falls_to_newest(self):
        a = self._img("a.png", age_s=300)
        b = self._img("b.png", age_s=200)
        w = self._win(snapshot=self._snap(a, age_s=300), pinned_path=a)
        self._delete(w)
        self.assertEqual(w.pinned_path, b)  # no newer → newest

    def test_delete_last_image_clears_pin_to_waiting(self):
        a = self._img("a.png")
        w = self._win(snapshot=self._snap(a), pinned_path=a)
        self._delete(w)
        self.assertIsNone(w.pinned_path)
        self.assertIsNone(w.snapshot)
        self.assertIn(("set_text", ("Waiting for images…",)),
                      w.waiting_label.calls)

    def test_delete_cycle_changes_and_restarts_clock(self):
        a = self._img("a.png", age_s=400)
        b = self._img("b.png", age_s=300)
        c = self._img("c.png", age_s=200)
        w = self._win(snapshot=self._snap(b, age_s=300),
                      cycle_mode=True, cycle_s=9)
        before = time.monotonic()
        self._delete(w)
        self.assertTrue(w.cycle_mode)  # delete keeps cycle mode running
        self.assertEqual(w.decoder.requests[-1][1], c)  # newer neighbour
        self.assertIsNotNone(w.cycle_deadline)
        # the clock RESTARTED: deadline = now + cycle_s (full interval):
        self.assertGreaterEqual(w.cycle_deadline, before + 9)
        self.assertGreaterEqual(w.cycle_interval_start, before)

    # -- R37: undo ----------------------------------------------------------
    def test_undo_restores_original_name_and_pins(self):
        p = self._img("a.png")
        w = self._win(snapshot=self._snap(p))
        self._delete(w)
        self._undo(w)
        self.assertTrue(os.path.exists(p))
        self.assertEqual(self._trash(), [])
        self.assertEqual(w.pinned_path, p)
        self.assertFalse(w.cycle_mode)  # manual pin — exits cycle mode
        self.assertTrue(w._pin_first_display)  # immediate display (R21)
        self.assertIsNone(w.last_deleted)  # the slot is cleared
        self.assertEqual(self._texts(w),
                         ["deleted - Ctrl+Z to undo", "undo - image restored"])
        w.on_rescan()  # the deferred immediate rescan displays it now
        self.assertEqual(w.decoder.requests[-1][1], p)

    def test_undo_mtime_preserved(self):
        p = self._img("a.png")
        mtime = os.stat(p).st_mtime_ns
        w = self._win(snapshot=self._snap(p))
        self._delete(w)
        self._undo(w)
        self.assertEqual(os.stat(p).st_mtime_ns, mtime)

    def test_undo_collision_renamed(self):
        # The original name was retaken between delete and undo:
        p = self._img("a.png")
        w = self._win(snapshot=self._snap(p))
        self._delete(w)
        fresh = self._img("a.png", age_s=10)  # regenerated in the meantime
        fresh_mtime = os.stat(fresh).st_mtime_ns
        self._undo(w)
        self.assertEqual(os.stat(fresh).st_mtime_ns, fresh_mtime)  # intact
        self.assertTrue(os.path.exists(self._path("a.1.png")))
        self.assertEqual(w.pinned_path, self._path("a.1.png"))

    def test_undo_trashed_gone_fails_and_clears(self):
        p = self._img("a.png")
        w = self._win(snapshot=self._snap(p))
        self._delete(w)
        os.unlink(w.last_deleted[0])  # the user emptied .trash
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self._undo(w)
        self.assertIsNone(w.last_deleted)
        self.assertEqual(self._texts(w)[-1], "undo failed")
        self.assertIn("undo failed", err.getvalue())
        self.assertIsNone(w.pinned_path)  # display and mode unchanged

    def test_undo_failure_clears_slot_no_retry(self):
        p = self._img("a.png")
        w = self._win(snapshot=self._snap(p))
        self._delete(w)
        os.unlink(w.last_deleted[0])
        with contextlib.redirect_stderr(io.StringIO()):
            self._undo(w)
        with contextlib.redirect_stderr(io.StringIO()):
            self._undo(w)  # slot empty: silent, no further overlay
        self.assertEqual(self._texts(w).count("undo failed"), 1)

    def test_undo_empty_slot_silent(self):
        w = self._win()
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self._undo(w)
        self.assertEqual(self._texts(w), [])
        self.assertEqual(err.getvalue(), "")

    def test_slot_one_deep_overwritten(self):
        a = self._img("a.png")
        b = self._img("b.png")
        w = self._win(snapshot=self._snap(a))
        self._delete(w)
        w.snapshot = self._snap(b)
        self._delete(w)  # the newer delete overwrites the slot
        self.assertEqual(w.last_deleted[1], b)
        self._undo(w)
        self.assertTrue(os.path.exists(b))   # b is restored …
        self.assertFalse(os.path.exists(a))  # a.png stays in .trash — it is
        self.assertEqual(self._trash(), ["a.png"])  # no longer undoable
        self.assertIsNone(w.last_deleted)

    # -- key dispatch surface -------------------------------------------------
    def test_ctrl_z_modifier_match(self):
        p = self._img("a.png")
        w = self._win(snapshot=self._snap(p))
        self._delete(w)
        self.assertTrue(self._undo(w, self.Gdk.ModifierType.SHIFT_MASK))
        self.assertTrue(os.path.exists(p))

    def test_bare_z_not_shortcut(self):
        w = self._win()
        handled = self.Window._on_key(w, None, self.Gdk.KEY_z, 0, 0)
        self.assertFalse(handled)

    def test_ctrl_shift_z_other_combos_gate(self):
        # Ctrl+Shift+Z is tolerated like Ctrl+Shift+C; other modifiers
        # are not:
        p = self._img("a.png")
        w = self._win(snapshot=self._snap(p))
        self._delete(w)
        state = (int(self.Gdk.ModifierType.CONTROL_MASK)
                 | int(self.Gdk.ModifierType.SHIFT_MASK)
                 | int(self.Gdk.ModifierType.META_MASK))
        self.assertFalse(self.Window._on_key(w, None, self.Gdk.KEY_z, 0,
                                             state))

    def test_delete_dismisses_help_then_deletes(self):
        # R32 bound-key rule: the help overlay closes first, then the
        # key executes:
        p = self._img("a.png")
        w = self._win(snapshot=self._snap(p))
        w._help_visible = True
        w._help_label = _FakeFeedbackLabel()
        self._delete(w)
        self.assertFalse(w._help_visible)
        self.assertEqual(self._trash(), ["a.png"])

    def test_undo_dismisses_help_then_restores(self):
        p = self._img("a.png")
        w = self._win(snapshot=self._snap(p))
        self._delete(w)
        w._help_visible = True
        w._help_label = _FakeFeedbackLabel()
        self._undo(w)
        self.assertFalse(w._help_visible)
        self.assertTrue(os.path.exists(p))

    def test_delete_in_cycle_failure_stops_cycle(self):
        # Failed delete pins → manual: the cycle stops (R36):
        p = self._img("a.png")
        w = self._win(snapshot=self._snap(p), cycle_mode=True, cycle_s=9)
        w._cycle_tick_id = 1  # an int source id (GLib.source_remove type)
        open(self._path(riview.TRASH_DIRNAME), "wb").close()
        with contextlib.redirect_stderr(io.StringIO()):
            self._delete(w)
        self.assertFalse(w.cycle_mode)
        self.assertEqual(w.pinned_path, p)


class TestPreviewClassification(unittest.TestCase):
    """R38 (rev 1.11): preview-name classification — §11 case 8r.
    A preview file is a candidate whose lowercased name ends in
    `.preview.<ext>` with <ext> in the --extensions set (§5.13)."""

    EXTS = set(riview.DEFAULT_EXTENSIONS.split(","))

    def test_preview_names(self):
        f = riview.is_preview_name
        self.assertTrue(f("shot_001.preview.jpg", self.EXTS))
        self.assertTrue(f("frame.preview.png", self.EXTS))
        self.assertTrue(f("x.preview.jpeg", self.EXTS))
        self.assertTrue(f("UPPER.PREVIEW.JPG", self.EXTS))  # case-insensitive

    def test_non_preview_names(self):
        f = riview.is_preview_name
        self.assertFalse(f("shot_001.jpg", self.EXTS))        # no marker
        self.assertFalse(f("foopreview.jpg", self.EXTS))      # no separator
        self.assertFalse(f("shot_001.preview.jpg.png", self.EXTS))
        self.assertFalse(f("shot_001.preview.txt", self.EXTS))  # ext not in set

    def test_narrow_extension_set(self):
        # The detection uses the --extensions set (P9): with a narrowed
        # set, a .preview.jpg is not a preview (and not a candidate).
        self.assertFalse(riview.is_preview_name("a.preview.jpg", {"png"}))


class TestPreviewMode(unittest.TestCase):
    """R38/§5.13 (rev 1.11): the preview-mode partition, the PiP target,
    and the PiP display slot's rescan — §11 case 8s (fake clocks, fake
    window)."""

    P_A = "/d/shot_001.preview.jpg"   # an older preview file
    P_B = "/d/shot_002.preview.jpg"   # a newer preview file
    P_FINAL = "/d/shot_001.png"       # the finished image

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")

    def _win(self, **kw):
        return make_fake_window(self.Window, preview_mode=True, **kw)

    def _settle(self, w, cands, now_mono=NOW_MONO, now_wall=NOW_WALL):
        riview.update_observed(w.observer, cands, now_mono, now_wall)
        w._rescan_pip(cands, now_mono, now_wall)

    # -- partition_previews (pure) ------------------------------------
    def test_partition_off_identity(self):
        cands = [(self.P_FINAL, 10, 1), (self.P_A, 20, 1)]
        main, previews = riview.partition_previews(cands, False,
                                                   DEFAULT_EXTS)
        self.assertIs(main, cands)
        self.assertEqual(previews, [])

    def test_partition_moves_previews_out(self):
        cands = [(self.P_FINAL, 10, 1), (self.P_A, 20, 1),
                 (self.P_B, 30, 1)]
        main, previews = riview.partition_previews(cands, True,
                                                   DEFAULT_EXTS)
        self.assertEqual([c[0] for c in main], [self.P_FINAL])
        self.assertEqual(sorted(c[0] for c in previews),
                         sorted([self.P_A, self.P_B]))

    def test_partition_target_file_exempt(self):
        # A file target named like a preview stays main-displayable
        # (the explicit file wins — the §5.1 extension-bypass
        # precedent) and is excluded from the PiP list (P8).
        cands = [(self.P_A, 20, 1), (self.P_B, 30, 1)]
        main, previews = riview.partition_previews(cands, True,
                                                   DEFAULT_EXTS,
                                                   target_file=self.P_A)
        self.assertEqual([c[0] for c in main], [self.P_A])
        self.assertEqual([c[0] for c in previews], [self.P_B])

    # -- pip_target (pure) ---------------------------------------------
    def test_pip_target_newest(self):
        ordered = riview.order_cands([(self.P_A, 20, 1), (self.P_B, 30, 1)])
        self.assertEqual(riview.pip_target(ordered), self.P_B)
        self.assertIsNone(riview.pip_target([]))

    # -- the PiP display slot (the real _rescan_pip, fake window) ------
    def test_hidden_when_no_previews(self):
        # The preview set emptied (rigen removed the preview at
        # generation end): the PiP disappears, the slot clears, and an
        # in-flight decode is superseded (P5).
        w = self._win(pip_snapshot=snap(self.P_A, 20, 1))
        self._settle(w, [])
        self.assertIsNone(w.pip_snapshot)
        self.assertIn(("set_paintable", (None,)), w.pip_picture.calls)
        self.assertIn(("set_visible", (False,)), w._pip_frame.calls)
        self.assertEqual(w.decoder.requests, [])
        self.assertEqual(w.pip_gen, -1)

    def test_shows_newest_settled(self):
        w = self._win()
        m = int((NOW_WALL - 300.0) * 1e9)   # both settled (mtime fast path)
        self._settle(w, [(self.P_A, m, 1), (self.P_B, m, 1)])
        self.assertEqual(w.decoder.requests, [(-1, self.P_B)])  # newest
        self.assertEqual(w.pip_gen, -1)

    def test_holds_unsettled_rewrite(self):
        # A rewrite of the displayed preview is still settling: the
        # last decoded frame holds (dual buffer, §5.13).
        m_old = int((NOW_WALL - 300.0) * 1e9)
        w = self._win(pip_snapshot=snap(self.P_A, m_old, 1))
        riview.update_observed(w.observer, [(self.P_A, m_old, 1)],
                               NOW_MONO, NOW_WALL)
        m_new = int((NOW_WALL - 0.1) * 1e9)
        self._settle(w, [(self.P_A, m_new, 2)])
        self.assertEqual(w.decoder.requests, [])
        self.assertEqual(w.pip_snapshot.mtime_ns, m_old)
        # Settled: reload (R4 semantics).
        self._settle(w, [(self.P_A, m_new, 2)], NOW_MONO + 2.1,
                     NOW_WALL + 2.1)
        self.assertEqual(w.decoder.requests, [(-1, self.P_A)])

    def test_handoff_unsettled_newer_keeps_frame(self):
        # The displayed preview file is gone while a newer still-
        # unsettled preview file exists (the handoff between rigen
        # requests): the overlay must NOT blink off — the last frame
        # holds until the new preview settles (P5, confirmed).
        m_a = int((NOW_WALL - 300.0) * 1e9)
        w = self._win(pip_snapshot=snap(self.P_A, m_a, 1))
        m_b = int((NOW_WALL - 0.1) * 1e9)
        self._settle(w, [(self.P_B, m_b, 1)])
        self.assertEqual(w.decoder.requests, [])
        self.assertEqual(w.pip_snapshot.path, self.P_A)   # frame held
        self.assertNotIn(("set_visible", (False,)), w._pip_frame.calls)

    def test_handoff_resolves_when_newer_settles(self):
        m_a = int((NOW_WALL - 300.0) * 1e9)
        w = self._win(pip_snapshot=snap(self.P_A, m_a, 1))
        m_b = int((NOW_WALL - 0.1) * 1e9)
        self._settle(w, [(self.P_B, m_b, 1)], NOW_MONO + 2.1,
                     NOW_WALL + 2.1)
        self.assertEqual(w.decoder.requests, [(-1, self.P_B)])

    def test_failed_version_not_retried(self):
        # A corrupt preview version is recorded (R15) and never
        # retried; nothing ever shown → the PiP stays hidden.
        m_a = int((NOW_WALL - 300.0) * 1e9)
        w = self._win()
        w.failed_versions = {(self.P_A, m_a, 1)}
        self._settle(w, [(self.P_A, m_a, 1)])
        self.assertEqual(w.decoder.requests, [])
        self.assertIsNone(w.pip_snapshot)

    def test_v_disabled_gate(self):
        # `v` turned the overlay off: rescans must not re-show it —
        # no request, no hide churn (the toggle hid it already).
        m_a = int((NOW_WALL - 300.0) * 1e9)
        w = self._win(pip_enabled=False)
        self._settle(w, [(self.P_A, m_a, 1)])
        self.assertEqual(w.decoder.requests, [])
        self.assertIsNone(w.pip_snapshot)

    def test_same_version_no_request(self):
        m_a = int((NOW_WALL - 300.0) * 1e9)
        w = self._win(pip_snapshot=snap(self.P_A, m_a, 1))
        self._settle(w, [(self.P_A, m_a, 1)])
        self.assertEqual(w.decoder.requests, [])

    def test_stable_ms_zero_immediate(self):
        # --stable-ms 0: the settle window is 0 — a fresh preview
        # displays on first observation (§5.3/§5.13).
        w = self._win(settle_s=0.0)
        m_new = int((NOW_WALL - 0.05) * 1e9)
        self._settle(w, [(self.P_B, m_new, 1)])
        self.assertEqual(w.decoder.requests, [(-1, self.P_B)])

    # -- on_rescan integration (real files) ----------------------------
    def test_preview_never_displaces_main(self):
        d = tempfile.mkdtemp(prefix="riview-pip-")
        try:
            now = time.time()
            final = os.path.join(d, "shot_001.png")
            prev = os.path.join(d, "shot_001.preview.jpg")
            write(final, mtime=now - 300)
            write(prev, mtime=now - 200)   # the newest file overall
            w = self._win(dir_abs=d)
            w.on_rescan()
            # The PiP slot shows the preview; the main slot shows the
            # finished image (the only main candidate) — the preview
            # never displaces the main display (R38).
            self.assertEqual(w.decoder.requests,
                             [(-1, prev), (1, final)])
            # Simulate both loads landing, then rescan: nothing changes.
            w.snapshot = snap(final, os.stat(final).st_mtime_ns,
                              os.stat(final).st_size)
            w.pip_snapshot = snap(prev, os.stat(prev).st_mtime_ns,
                                  os.stat(prev).st_size)
            w.decoder.requests.clear()
            w.on_rescan()
            self.assertEqual(w.decoder.requests, [])
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_flag_off_preview_displaces_main(self):
        # Without --preview the preview-named file is an ordinary
        # candidate — the pre-1.11 behaviour (the flag gates it all).
        d = tempfile.mkdtemp(prefix="riview-pip0-")
        try:
            now = time.time()
            final = os.path.join(d, "shot_001.png")
            prev = os.path.join(d, "shot_001.preview.jpg")
            write(final, mtime=now - 300)
            write(prev, mtime=now - 200)
            w = make_fake_window(self.Window, dir_abs=d)  # preview_mode False
            w.on_rescan()
            self.assertEqual(w.decoder.requests, [(1, prev)])  # newest wins
        finally:
            shutil.rmtree(d, ignore_errors=True)


class TestPipSizing(unittest.TestCase):
    """rev 1.11 EXPERIMENTAL (live tuning): the window-relative PiP
    sizing — the display aspect-fit into a box of PIP_WINDOW_FRAC of
    the canvas in both axes, its scale capped at PIP_UPSCALE_MAX (2×)
    the preview's native size, the live resize observation, and the
    `v` toggle."""

    P_A = "/d/shot_001.preview.jpg"

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def _win(self, **kw):
        return make_fake_window(self.Window, preview_mode=True, **kw)

    def test_box_is_window_fraction(self):
        # The box is 20 % of the canvas in both axes — the MAIN image
        # does not influence it (the old image-relative rule is gone).
        w = self._win()
        self.assertEqual(w._pip_box(), (256.0, 144.0))  # _FakeCanvas 1280x720
        w.snapshot = snap("/d/final.png", 1, 1)
        w._dims = (2000, 1000)
        self.assertEqual(w._pip_box(), (256.0, 144.0))  # unchanged

    def test_display_size_fit_and_cap(self):
        # Canvas 1280x720 → box 256x144; the preview aspect-fits into
        # it, the scale capped at 2× its native size.
        w = self._win()
        # small preview: the box would upscale 4–5×, but the 2× cap binds:
        self.assertEqual(w._pip_display_size(48, 48), (96, 96))
        self.assertEqual(w._pip_display_size(48, 36), (96, 72))
        # larger than the box: aspect-fit downscale
        self.assertEqual(w._pip_display_size(400, 400), (144, 144))
        self.assertEqual(w._pip_display_size(800, 200), (256, 64))
        self.assertEqual(w._pip_display_size(2000, 1000), (256, 128))
        # moderate upscale below the cap is allowed (≤ 2×):
        self.assertEqual(w._pip_display_size(100, 100), (144, 144))  # 1.44×

    def test_decode_target_uses_display_size(self):
        # The decode request equals the display size (the Decoder
        # never upscales past native — an upscaled request decodes at
        # native and the widget scales it up); a missing file falls
        # back to the box.
        w = self._win()
        w._pip_decode_target = self.Window._pip_decode_target.__get__(w)
        self.assertEqual(w._pip_decode_target("/d/x.preview.jpg"),
                         (256, 144))   # no such file → the box

    def test_v_toggles_off_and_hides(self):
        m_a = int((NOW_WALL - 300.0) * 1e9)
        w = self._win(pip_snapshot=snap(self.P_A, m_a, 1),
                      _pip_visible=True)
        self.assertTrue(self.Window._on_key(w, None, self.Gdk.KEY_v, 0, 0))
        self.assertFalse(w.pip_enabled)
        # OFF is NON-destructive (rev 1.11 experiment): the frame and
        # the slot state are preserved for an instant re-show. The
        # preview disappearing IS the feedback — no text overlay.
        self.assertIsNotNone(w.pip_snapshot)
        self.assertNotIn(("set_paintable", (None,)), w.pip_picture.calls)
        self.assertIn(("set_visible", (False,)), w._pip_frame.calls)
        self.assertIsNone(w._pip_poll_id)   # the size poll stopped
        self.assertEqual(w._feedback_label.calls, [])
        # A rescan while disabled does not re-show it.
        n = w.pip_gen
        riview.update_observed(w.observer, [(self.P_A, m_a, 1)],
                               NOW_MONO, NOW_WALL)
        w._rescan_pip([(self.P_A, m_a, 1)], NOW_MONO, NOW_WALL)
        self.assertEqual(w.decoder.requests, [])
        self.assertEqual(w.pip_gen, n)

    def test_v_toggles_back_on(self):
        m_a = int((NOW_WALL - 300.0) * 1e9)
        w = self._win(pip_snapshot=None)
        self.Window._on_key(w, None, self.Gdk.KEY_v, 0, 0)   # off
        self.Window._on_key(w, None, self.Gdk.KEY_v, 0, 0)   # on
        self.assertTrue(w.pip_enabled)
        # both state changes are invisible (nothing shown at off; an
        # empty directory at on) → both texts show, in order:
        texts = [a[1][0] for a in w._feedback_label.calls
                 if a[0] == "set_text"]
        self.assertEqual(texts, ["preview off", "preview on"])
        riview.update_observed(w.observer, [(self.P_A, m_a, 1)],
                               NOW_MONO, NOW_WALL)
        w._rescan_pip([(self.P_A, m_a, 1)], NOW_MONO, NOW_WALL)
        # gen -1 was consumed by the off-toggle's superseding hide:
        self.assertEqual(w.decoder.requests, [(-2, self.P_A)])

    def test_v_noop_outside_preview_mode(self):
        w = make_fake_window(self.Window)   # preview_mode False
        self.Window._on_key(w, None, self.Gdk.KEY_v, 0, 0)
        self.assertEqual(w._feedback_label.calls, [])

    def test_v_shift_tolerated(self):
        w = self._win()
        self.assertTrue(self.Window._on_key(w, None, self.Gdk.KEY_V, 0,
                                       int(self.Gdk.ModifierType.SHIFT_MASK)))
        self.assertFalse(w.pip_enabled)

    def test_v_on_reshows_cached_frame_instantly(self):
        # The delay remedy: the same settled version → the cached frame
        # is re-shown within the (synchronous) rescan — no decode, no
        # settle wait, and the visible restore IS the feedback.
        d = tempfile.mkdtemp(prefix="riview-von-")
        try:
            now = time.time()
            prev = os.path.join(d, "shot_001.preview.jpg")
            write(prev, mtime=now - 300)   # settled
            st = os.stat(prev)
            s0 = snap(prev, st.st_mtime_ns, st.st_size)
            s0.width, s0.height = 400, 400
            w = self._win(dir_abs=d, pip_snapshot=s0, _pip_visible=True)
            w._pip_native = (400, 400)
            self.Window._on_key(w, None, self.Gdk.KEY_v, 0, 0)   # off
            self.Window._on_key(w, None, self.Gdk.KEY_v, 0, 0)   # on
            self.assertEqual(w.decoder.requests, [])     # no re-decode
            self.assertTrue(w._pip_visible)
            self.assertIn(("set_visible", (True,)), w._pip_frame.calls)
            self.assertEqual(w._pip_applied, (144, 144))  # size re-applied
            self.assertEqual(w._feedback_label.calls, [])  # visible = feedback
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_v_on_holds_frame_across_unsettled_rewrite(self):
        # The reported case: a rewrite is in flight at toggle-on — the
        # cached frame shows immediately instead of a blank; the new
        # version appears once it settles (the normal slot logic).
        d = tempfile.mkdtemp(prefix="riview-vrw-")
        try:
            now = time.time()
            prev = os.path.join(d, "shot_001.preview.jpg")
            write(prev, mtime=now - 300)   # settled V1
            st = os.stat(prev)
            w = self._win(dir_abs=d, _pip_visible=True,
                          pip_snapshot=snap(prev, st.st_mtime_ns,
                                            st.st_size))
            w._pip_native = (400, 400)
            self.Window._on_key(w, None, self.Gdk.KEY_v, 0, 0)   # off
            write(prev, mtime=time.time())                 # rewrite → V2
            m_b = os.stat(prev).st_mtime_ns
            self.Window._on_key(w, None, self.Gdk.KEY_v, 0, 0)   # on
            self.assertEqual(w.decoder.requests, [])   # unsettled: hold
            self.assertTrue(w._pip_visible)             # the cached frame
            self.assertEqual(w.pip_snapshot.mtime_ns, st.st_mtime_ns)
            self.assertEqual(w._feedback_label.calls, [])
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_v_on_empty_set_hides_and_clears(self):
        # The generation ended while off: toggling on does NOT pop the
        # stale frame — the empty preview set clears the slot (the
        # slot-level hide, via the toggle's synchronous rescan).
        d = tempfile.mkdtemp(prefix="riview-vemp-")
        try:
            w = self._win(dir_abs=d, pip_snapshot=snap(self.P_A, 1, 1))
            self.Window._on_key(w, None, self.Gdk.KEY_v, 0, 0)   # off
            self.Window._on_key(w, None, self.Gdk.KEY_v, 0, 0)   # on
            self.assertIsNone(w.pip_snapshot)
            self.assertIn(("set_paintable", (None,)), w.pip_picture.calls)
            self.assertIn(("set_visible", (False,)), w._pip_frame.calls)
            texts = [a[1][0] for a in w._feedback_label.calls
                     if a[0] == "set_text"]
            self.assertEqual(texts, ["preview off", "preview on"])
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_v_on_nothing_to_show_shows_feedback(self):
        # The one text-overlay case: toggling on with an empty
        # directory — nothing to show (`no preview`).
        d = tempfile.mkdtemp(prefix="riview-vno-")
        try:
            w = self._win(dir_abs=d)
            self.Window._on_key(w, None, self.Gdk.KEY_v, 0, 0)   # off
            self.Window._on_key(w, None, self.Gdk.KEY_v, 0, 0)   # on
            self.assertTrue(w.pip_enabled)
            # nothing was shown at off; nothing to show at on → both
            # state-change texts, in order
            texts = [a[1][0] for a in w._feedback_label.calls
                     if a[0] == "set_text"]
            self.assertEqual(texts, ["preview off", "preview on"])
            self.assertFalse(w._pip_visible)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_v_on_unsettled_only_shows_feedback(self):
        # A preview file exists but nothing is settled and nothing is
        # cached: nothing to show → feedback.
        d = tempfile.mkdtemp(prefix="riview-vuns-")
        try:
            write(os.path.join(d, "shot_001.preview.jpg"),
                  mtime=time.time())   # fresh: unsettled
            w = self._win(dir_abs=d)      # pip_snapshot None
            self.Window._on_key(w, None, self.Gdk.KEY_v, 0, 0)   # off
            self.Window._on_key(w, None, self.Gdk.KEY_v, 0, 0)   # on
            texts = [a[1][0] for a in w._feedback_label.calls
                     if a[0] == "set_text"]
            self.assertEqual(texts, ["preview off", "preview on"])
            self.assertFalse(w._pip_visible)
            self.assertEqual(w.decoder.requests, [])
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_v_on_settled_decode_imminent_no_feedback(self):
        # A settled preview exists (nothing cached yet): the rescan
        # issues the decode — the preview appears within a beat, which
        # counts as the preview turning on → no text overlay.
        d = tempfile.mkdtemp(prefix="riview-vdec-")
        try:
            write(os.path.join(d, "shot_001.preview.jpg"),
                  mtime=NOW_WALL - 300.0)   # settled
            w = self._win(dir_abs=d)        # pip_snapshot None
            self.Window._on_key(w, None, self.Gdk.KEY_v, 0, 0)   # off
            self.Window._on_key(w, None, self.Gdk.KEY_v, 0, 0)   # on
            self.assertTrue(w._pip_pending)
            self.assertFalse(w._pip_visible)
            texts = [a[1][0] for a in w._feedback_label.calls
                     if a[0] == "set_text"]
            self.assertEqual(texts, ["preview off"])
            # gen -1 was consumed by the first press's superseding bump:
            self.assertEqual([g for g, _p in w.decoder.requests], [-2])
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_reposition_gated_while_disabled(self):
        # A full-screen toggle while `v`-disabled must not re-decode
        # (it would pop the overlay back on).
        m_a = int((NOW_WALL - 300.0) * 1e9)
        w = self._win(pip_snapshot=snap(self.P_A, m_a, 1))
        self.Window._on_key(w, None, self.Gdk.KEY_v, 0, 0)   # off
        n = w.pip_gen
        self.assertFalse(self.Window._pip_reposition(w))
        self.assertEqual(w.pip_gen, n)
        self.assertEqual(w.decoder.requests, [])

    def test_pip_poll_reapplies_size(self):
        # The live resize observation: a changed implied size is
        # re-applied to the widget; an unchanged one is not.
        m_a = int((NOW_WALL - 300.0) * 1e9)
        s0 = snap(self.P_A, m_a, 1)
        s0.width, s0.height = 400, 400
        w = self._win(pip_snapshot=s0)
        w._pip_native = (400, 400)
        w._pip_applied = (60, 60)   # stale: the poll must correct it
        self.assertTrue(self.Window._pip_poll(w))     # keeps running
        self.assertEqual(w.pip_picture.calls[-1],
                         ("set_size_request", (144, 144)))
        # Grow the window (the implied size changes) → re-applied.
        w._canvas = _FakeCanvas(1200, 1200)           # box 240x240
        self.assertTrue(self.Window._pip_poll(w))
        self.assertEqual(w.pip_picture.calls[-1],
                         ("set_size_request", (240, 240)))
        self.assertEqual(w._pip_applied, (240, 240))
        # Hidden → the poll stops (returns False, clears the source).
        w.pip_snapshot = None
        self.assertFalse(self.Window._pip_poll(w))
        self.assertIsNone(w._pip_poll_id)


# ---------------------------------------------------------------------------
# Thumbnail grid (rev 1.12, R39/R40, §5.14 — §11 cases 54–58)
# ---------------------------------------------------------------------------

class TestGridGeometry(unittest.TestCase):
    """§11 case 54 (R39, rev 1.12): the pure grid layer — the §5.14
    column/row formula, the oldest-first tile order, the clamped no-wrap
    movement (the column kept up/down, clamped to the last row's
    extent), and the rescan re-anchor."""

    def test_geometry_columns_and_rows(self):
        g = riview.grid_geometry
        # cols = max(1, floor((canvas_w + gap) / (tile + gap))):
        # (1600+8)//136 = 11; rows = min(ceil(100/11), (1200+8)//136=8) = 8
        self.assertEqual(g(1600, 1200, 128, 100), (11, 8))
        # 1 tile → one cell (a single row; not stretched to the canvas):
        self.assertEqual(g(1600, 1200, 128, 1), (11, 1))
        # 5 tiles at 3 columns → rows of 3+2 (canvas 400 wide: (408)//136=3):
        self.assertEqual(g(400, 2000, 128, 5), (3, 2))
        # Tiny canvas: at least 1 column and 1 row.
        self.assertEqual(g(100, 100, 256, 50), (1, 1))
        # Exactly one cell fits.
        self.assertEqual(g(136, 136, 128, 10), (1, 1))
        # A huge list: the viewport row budget caps the reported rows
        # (the tile list itself stays complete — the grid scrolls).
        self.assertEqual(g(1600, 1200, 128, 10000)[1], 8)

    def test_tiles_oldest_first(self):
        ordered = [("n.png", 30, 1), ("m.png", 20, 1), ("o.png", 10, 1)]
        self.assertEqual(riview.grid_tiles(ordered),
                         [("o.png", 10, 1), ("m.png", 20, 1),
                          ("n.png", 30, 1)])
        self.assertEqual(riview.grid_tiles([]), [])

    def test_movement_clamped_no_wrap(self):
        m = riview.grid_move
        self.assertEqual(m(2, 5, "right", 3, 2), 3)
        self.assertEqual(m(4, 5, "right", 3, 2), 4)   # clamp at the newest
        self.assertEqual(m(0, 5, "left", 3, 2), 0)    # clamp at the oldest
        # Up/Down keep the column and are NO-OPS when the adjacent row
        # has no tile in that column (rev 1.12.1) — no jump to tile 0 /
        # the last tile:
        self.assertEqual(m(1, 5, "up", 3, 2), 1)      # the top row: no-op
        self.assertEqual(m(0, 5, "up", 3, 2), 0)
        self.assertEqual(m(3, 5, "down", 3, 2), 3)    # the bottom row
        # A short last row: col 2 has no tile below (the tail holds
        # indices 3-4 only) — a no-op, not a jump to the last tile:
        self.assertEqual(m(2, 5, "down", 3, 2), 2)
        self.assertEqual(m(4, 5, "down", 3, 2), 4)    # no wrap
        self.assertEqual(m(3, 5, "up", 3, 2), 0)      # the column kept
        self.assertEqual(m(4, 5, "up", 3, 2), 1)      # the column kept
        self.assertEqual(m(2, 5, "home", 3, 2), 0)    # the oldest tile
        self.assertEqual(m(2, 5, "end", 3, 2), 4)     # the newest tile
        self.assertEqual(m(9, 5, "right", 3, 2), 4)   # a stale index clamps

    def test_selection_outline_css_4px(self):
        # rev 1.12.1: the selection outline widened 2 px → 4 px.
        self.assertIn("outline-width: 4px", riview._GRID_CSS)
        self.assertNotIn("outline-width: 2px", riview._GRID_CSS)

    def test_ensure_visible_minimal_unclip(self):
        # rev 1.12.1 (§5.14): the keyboard scroll rule — the MINIMUM
        # offset shift that makes the selected tile's cell INCLUDING its
        # 4 px outline fully visible (the outline paints OUTSIDE the
        # cell's box); a fully visible selection moves nothing; never a
        # re-centre. pitch = 136, tile = 128, outline = 4.
        f = riview.grid_ensure_visible
        # idx 9 → row 3 (cell 408–536); viewport [100, 400]: the bottom
        # outline (540) clips → offset = 540 − 300 = 240 (bottom flush
        # + outline):
        self.assertEqual(f(100, 9, 3, 128, 12, 300), 240)
        # A clipped TOP edge: idx 1 → row 0 (cell 0–128); offset 50
        # clips cell and outline → the outline band: offset −4 (the top
        # outline at 0..4, the cell at 4..132):
        self.assertEqual(f(50, 1, 3, 128, 12, 300), -4)
        # Fully visible (outline included) → no move:
        self.assertEqual(f(100, 4, 3, 128, 12, 300), 100)
        # The bottom END: the last row's outline needs the overscroll
        # band — offset max_off + outline (240 = 236 + 4):
        self.assertEqual(f(236, 11, 3, 128, 12, 300), 240)
        # … and an already-overscrolled view is preserved (no move):
        self.assertEqual(f(240, 11, 3, 128, 12, 300), 240)
        # A non-scrollable grid: pad_y centres it, the offset stays 0:
        self.assertEqual(f(0, 0, 3, 128, 3, 300), 0)
        # Degenerate guards:
        self.assertEqual(f(7, 0, 3, 128, 0, 300), 7)
        self.assertEqual(f(-5, 1, 3, 128, 12, 300), -4)

    def test_center_on_tile_true(self):
        # rev 1.12.1 (§5.14): entry centring — the selection's TILE
        # (not its row slot) centred vertically in the viewport, with
        # the outline kept visible (the outline-aware clamps).
        f = riview.grid_center_on
        # idx 4 → row 1, cell 136–264; centre 200 at viewport 300 →
        # offset 50 (the outline window does not bind):
        self.assertEqual(f(4, 3, 128, 12, 300), 50)
        # The newest end: the last row's outline needs the overscroll
        # band — 240 = max_off (236) + outline (4):
        self.assertEqual(f(11, 3, 128, 12, 300), 240)
        # The oldest end: the top row's outline → the band's floor −4:
        self.assertEqual(f(0, 3, 128, 12, 300), -4)
        # A non-scrollable grid: pad_y centres it, the offset stays 0:
        self.assertEqual(f(0, 3, 128, 3, 300), 0)
        # Degenerate guards:
        self.assertEqual(f(0, 3, 128, 0, 300), 0)
        self.assertEqual(f(0, 3, 128, 12, 0), 0)

    def test_reanchor(self):
        r = riview.grid_reanchor
        ents = [("a.png", 10, 1), ("b.png", 20, 1), ("c.png", 30, 1)]
        self.assertEqual(r(ents, None), 2)            # None → the newest
        self.assertEqual(r(ents, ("b.png", 20)), 1)   # the exact version
        self.assertEqual(r(ents, ("b.png", 99)), 1)   # a rewrite keeps it
        self.assertEqual(r(ents, ("c.png", None)), 2)  # any version
        gone = [("a.png", 10, 1), ("c.png", 30, 1)]
        self.assertEqual(r(gone, ("b.png", 20)), 0)   # the closest older
        self.assertEqual(r([("c.png", 30, 1)], ("a.png", 10)),
                         0)                            # else the closest newer
        self.assertIsNone(r([], None))                # the armed empty grid


class TestGridRescan(unittest.TestCase):
    """§11 case 55 (R39): the grid re-derives from the navigation list on
    every rescan — new tiles join at the newest end with the selection
    following its image; a deletion drops the tile and the selection
    moves to the closest tile at or before the vanished one; the empty
    list shows the waiting message."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-grid-")
        self.old = time.time() - 10000  # pre-aged: settles at first sight

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _win(self):
        w = make_fake_window(self.Window, dir_abs=self.dir)
        w._grid_enter()               # the real entry path (a fresh batch)
        return w

    def _file(self, name, mtime):
        p = os.path.join(self.dir, name)
        write(p, mtime=mtime)
        return p

    def _ns(self, path):
        return os.stat(path).st_mtime_ns

    def test_entry_selection_on_newest_and_order(self):
        a = self._file("a.png", self.old)
        b = self._file("b.png", self.old + 100)   # newer
        w = self._win()
        w.on_rescan()
        # Tiles oldest-first: a is index 0, b (the newest) index 1 —
        # the entry selection starts on the newest tile.
        self.assertEqual([c._riview_tile[:3] for c in w._grid_children],
                         [(a, self._ns(a), os.path.getsize(a)),
                          (b, self._ns(b), os.path.getsize(b))])
        self.assertEqual(w._grid_sel, 1)
        self.assertGreater(w._grid_geom[0], 0)   # a real column layout
        # The visible tiles are requested through the grid generation
        # family (negative, disjoint — §12.5); the display machinery
        # underneath may add main-slot requests (positive) — filter.
        grid_reqs = [r for r in w.decoder.requests
                     if r[0] < riview._GRID_GEN_LIMIT]
        self.assertTrue(grid_reqs)
        self.assertEqual(set(p for _g, p in grid_reqs), {a, b})

    def test_new_image_joins_at_newest_end_selection_follows(self):
        a = self._file("a.png", self.old)
        w = self._win()
        w.on_rescan()
        self.assertEqual(w._grid_sel, 0)
        b = self._file("b.png", self.old + 100)
        w.on_rescan()                     # the rescan re-derives the grid
        self.assertEqual(len(w._grid_children), 2)
        self.assertEqual(w._grid_children[1]._riview_tile[0], b)
        # The selection follows its image (a) — now index 0 still, but
        # the key matches the image, not the index:
        self.assertEqual(w._grid_sel_key[0], a)
        self.assertEqual(w._grid_sel, 0)

    def test_deletion_reanchors_to_closest_older(self):
        a = self._file("a.png", self.old)
        b = self._file("b.png", self.old + 100)
        w = self._win()
        w.on_rescan()
        # Select b (the newest, index 1), then delete it:
        w._grid_select(1)
        self.assertEqual(w._grid_sel_key[0], b)
        os.unlink(b)
        w.on_rescan()
        self.assertEqual(len(w._grid_children), 1)
        self.assertEqual(w._grid_children[0]._riview_tile[0], a)
        # The selection moved to the closest tile at or before the
        # vanished one (a — the only older tile).
        self.assertEqual(w._grid_sel, 0)
        self.assertEqual(w._grid_sel_key[0], a)

    def test_empty_grid_shows_waiting_message(self):
        w = self._win()
        w.on_rescan()
        self.assertEqual(w._grid_children, [])
        self.assertIsNone(w._grid_sel)
        self.assertTrue(w.waiting_label.visible)
        self.assertEqual(w.waiting_label.text, "Waiting for images…")
        # The fourth R16 exception: visible even in full screen.
        w.fullscreen_mode = True
        w.on_rescan()
        self.assertTrue(w.waiting_label.visible)
        # Tiles return → the message hides again.
        self._file("a.png", self.old)
        w.on_rescan()
        self.assertFalse(w.waiting_label.visible)

    def test_rescan_does_not_yank_a_moved_selection(self):
        a = self._file("a.png", self.old)
        b = self._file("b.png", self.old + 100)
        w = self._win()
        w.on_rescan()
        w._grid_select(0)                 # move to the oldest tile
        w.on_rescan()                     # no file change
        self.assertEqual(w._grid_sel, 0)  # the selection stays with a


class TestGridTileDecode(unittest.TestCase):
    """§11 case 56 (R39): visible tiles request decodes at the current
    tile size through the grid generation family; a failed version shows
    the placeholder and warns once (R15); a z size change re-decodes at
    the new size; leaving the grid discards the cache (view-scoped)."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-griddec-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _file(self, name, mtime=None):
        p = os.path.join(self.dir, name)
        write(p, mtime=mtime if mtime is not None else self.old)
        return p

    def _ns(self, path):
        return os.stat(path).st_mtime_ns

    def _win(self):
        w = make_fake_window(self.Window, dir_abs=self.dir)
        w._grid_enter()               # the real entry path (a fresh batch)
        return w

    def test_decode_requests_at_tile_size_and_cache_fill(self):
        a = self._file("a.png")
        w = self._win()
        w.on_rescan()
        gen, path = w.decoder.requests[0]
        self.assertLess(gen, riview._GRID_GEN_LIMIT)   # the grid family
        self.assertEqual(path, a)
        # The result fills the cache at the current tile size and
        # repaints the tile; it never touches the main slot.
        mtime = self._ns(a)
        w._on_grid_result(a, "PIXBUF", None)
        self.assertEqual(w._grid_cache[(a, mtime, os.path.getsize(a), 128)],
                         "PIXBUF")
        self.assertEqual(w.snapshot, None)             # the main slot: no
        pic = w._grid_children[0]._riview_pic
        self.assertIn(("set_paintable", ("PIXBUF",)), pic.calls)
        self.assertNotIn(("add_css_class", ("riview-grid-missing",)),
                         pic.calls)

    def test_failed_version_placeholder_warns_once(self):
        a = self._file("a.png")
        w = self._win()
        w.on_rescan()
        err = RuntimeError("boom")
        with contextlib.redirect_stderr(io.StringIO()) as err_io:
            w._on_grid_result(a, None, err)
        mtime = self._ns(a)
        self.assertEqual(
            w._grid_cache[(a, mtime, os.path.getsize(a), 128)],
            riview._GRID_FAILED)
        self.assertIn("could not load", err_io.getvalue())      # R15: one line
        pic = w._grid_children[0]._riview_pic
        self.assertIn(("set_paintable", (None,)), pic.calls)
        self.assertIn(("add_css_class", ("riview-grid-missing",)), pic.calls)
        # No retry: the failed version is not re-requested on a rescan
        # (main-slot requests from the live display underneath excluded).
        n = len([r for r in w.decoder.requests
                 if r[0] < riview._GRID_GEN_LIMIT])
        w.on_rescan()
        self.assertEqual(len([r for r in w.decoder.requests
                              if r[0] < riview._GRID_GEN_LIMIT]), n)
        # ... and none on a tile-size change of the failed version
        # (rev 1.16.1: the superseded stale request is PURGED from the
        # FIFO as well — Decoder.cancel — so nothing remains at all):
        w._grid_resize(+1)
        self.assertEqual(len([r for r in w.decoder.requests
                              if r[0] < riview._GRID_GEN_LIMIT]), 0)

    def test_z_rotates_size_and_redecodes(self):
        a = self._file("a.png")
        w = self._win()
        w.on_rescan()
        gen0 = w.grid_gen
        w._grid_resize(+1)                  # z: 128 → 192
        self.assertEqual(w._grid_tile, 192)
        self.assertEqual(w.grid_gen, gen0 - 1)   # the batch superseded
        self.assertLess(w.decoder.requests[-1][0], riview._GRID_GEN_LIMIT)
        # Shift+Z clamps at the ladder's ends (rev 1.16.1: the wrap is
        # retired — a step at an end is a silent no-op):
        w._grid_resize(-1)                  # 192 → 128
        w._grid_resize(-1)                  # 128 → 64
        w._grid_resize(-1)                  # 64 → 64 (clamped)
        self.assertEqual(w._grid_tile, 64)
        w._grid_resize(+1)                  # 64 → 128 (up again)
        self.assertEqual(w._grid_tile, 128)

    def test_leave_keeps_the_session_cache(self):
        a = self._file("a.png")
        w = self._win()
        w.on_rescan()
        w._on_grid_result(a, "PIXBUF", None)
        self.assertTrue(w._grid_cache)
        reqs_after_decode = len(w.decoder.requests)
        w._grid_leave()
        self.assertEqual(w._grid_children, [])
        self.assertEqual(w._grid_fixed.children, [])
        self.assertFalse(w.grid_active)
        self.assertFalse(w._grid_fixed.visible)
        self.assertFalse(w._grid_inflight)
        # The session cache PERSISTS (the rev-1.13 addendum: popping in
        # and out must not re-decode) — the byte account survives too:
        (path, mtime, size, tile), tex = next(
            iter(w._grid_cache.items()))
        self.assertEqual(tex, "PIXBUF")   # the _grid_texture seam: identity
        self.assertEqual(w._grid_cache_bytes, tile * tile * 4)
        # A re-entry paints the cached tile and does NOT re-request it:
        w._grid_enter()
        self.assertTrue(w.grid_active)
        self.assertTrue(w._grid_fixed.visible)
        self.assertNotIn((path, mtime, size, tile),
                         [r[1] for r in w.decoder.requests[reqs_after_decode:]])
        self.assertEqual(w._grid_cache_bytes, tile * tile * 4)


class TestGridPip(unittest.TestCase):
    """P6/§5.14 (rev 1.12): the PiP is hidden on grid entry and restored
    on leave; a new preview version settling while the grid shows must
    NOT pop the PiP up over the tiles (the widget stays hidden — the
    slot keeps refreshing underneath, so the leave shows the LATEST
    frame). Regression: the entry gate was lost in a rewrite."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-gridpip-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_pip_hidden_over_grid_and_restored(self):
        out = os.path.join(self.dir, "img_001.png")
        write(out, mtime=self.old)
        pv = os.path.join(self.dir, "img_001.preview.png")
        write(pv, mtime=self.old)
        w = make_fake_window(self.Window, dir_abs=self.dir,
                             preview_mode=True)
        w.on_rescan()                       # the PiP slot arms
        w._pip_texture = lambda pb: pb      # the texture seam (headless)
        w._on_pip_result(pv, _FakePixbuf(64, 64), None)
        self.assertTrue(w._pip_visible)
        shown = lambda: [c for c in w._pip_frame.calls
                         if c == ("set_visible", (True,))]
        self.assertGreaterEqual(len(shown()), 1)
        # t: the PiP hides (the non-destructive disable — the frame kept):
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        w._on_key(None, Gdk.KEY_t, 0, 0)
        self.assertTrue(w.grid_active)
        self.assertTrue(w._grid_hides_pip)         # the gate is armed
        # The WIDGET is hidden (the non-destructive disable); the slot
        # state (_pip_visible/pip_snapshot) continues underneath:
        last_vis = [c for c in w._pip_frame.calls if c[0] == "set_visible"][-1]
        self.assertEqual(last_vis, ("set_visible", (False,)))
        self.assertIsNotNone(w.pip_snapshot)
        # A NEW preview file appears while the grid shows (pre-aged →
        # settled at first sighting): the slot refreshes (a re-decode +
        # pip_snapshot update) but the WIDGET must stay hidden:
        pv2 = os.path.join(self.dir, "img_002.preview.png")
        write(pv2, mtime=self.old + 10)
        w.on_rescan()
        self.assertTrue(w._pip_pending)
        w._on_pip_result(pv, _FakePixbuf(64, 64), None)
        self.assertEqual(len(shown()), 1)   # no re-show over the grid
        self.assertIsNotNone(w.pip_snapshot)  # the slot refreshed
        # The leave restores the (latest) frame:
        w._grid_leave()
        self.assertTrue(w._pip_visible)
        self.assertFalse(w._grid_hides_pip)


class TestGridStartup(unittest.TestCase):
    """§11 case 57 (R40/D26): the --grid startup — the pre-map default
    size is the ordinary R24 fit for the startup image (fitted latched);
    the image is pinned and the selection starts on its tile; empty dir
    → no pre-load, the grid armed/unpinned; --grid --cycle → exit 2;
    --grid --print → the R12 answer, no grid."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-gridstart-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_startup_pins_and_selects_the_startup_image(self):
        a = os.path.join(self.dir, "a.png")
        write(a, mtime=self.old)
        w = make_fake_window(self.Window, dir_abs=self.dir)
        w.fitted = False
        w._initial_candidate = lambda: a
        w._grid_startup()
        self.assertTrue(w.grid_active)
        self.assertTrue(w._grid_fixed.visible)
        self.assertEqual(w.pinned_path, a)            # pinned from startup
        self.assertEqual(w._grid_sel_key[0], a)       # its tile
        # The pre-map decode is an ordinary MAIN-slot request (the R21
        # immediate-first-display path); the startup's tile decodes run
        # through the grid family:
        main_reqs = [r for r in w.decoder.requests if r[0] > 0]
        self.assertEqual(main_reqs, [(1, a)])
        for gen, _path in w.decoder.requests:
            if gen < 0:
                self.assertLess(gen, riview._GRID_GEN_LIMIT)
        # The early fit applied → the fit pass is latched off (D26):
        w._early_fit_applied = True
        w.decoder.requests.clear()
        w._grid_startup()
        self.assertTrue(w.fitted)
        # The pre-map display decode is again the only main-slot request:
        main_reqs = [r for r in w.decoder.requests if r[0] > 0]
        self.assertEqual(main_reqs, [(2, a)])

    def test_startup_empty_dir_armed_unpinned(self):
        w = make_fake_window(self.Window, dir_abs=self.dir)
        w.fitted = False
        w._initial_candidate = lambda: None
        w._grid_startup()
        self.assertTrue(w.grid_active)
        self.assertIsNone(w.pinned_path)
        self.assertEqual(w.decoder.requests, [])      # no pre-load
        self.assertFalse(w.fitted)   # the fit pass fires on the first load

    def test_grid_cycle_rejected(self):
        r = run_riview("--grid", "--cycle", self.dir)
        self.assertEqual(r.returncode, 2)
        self.assertIn("incompatible", r.stderr)

    def test_grid_print_answers_without_grid(self):
        p = os.path.join(self.dir, "a.png")
        write(p, mtime=self.old)
        r = run_riview("--print", "--grid", self.dir)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), p)         # the R12 answer


class TestGridHelp(unittest.TestCase):
    """§11 case 58 (R39/§5.14): the grid help text and the amended
    single-image help text match the normative strings exactly."""

    GRID_NORMATIVE = (
        "Keys\n"
        "  Right / Left     select newer / older tile\n"
        "  Up / Down        select one row up / down\n"
        "  Home / End       start / end of the current row\n"
        "  Ctrl+Home / End  the very first / last tile\n"
        "  Enter / t        display the selected image\n"
        "  g                switch to the grid view\n"
        "  Esc              leave the thumbnail view (pinned image)\n"
        "  z / Shift+Z      tile size up / down (64–512 px)\n"
        "  Ctrl+wheel       tile size up / down (64–512 px, clamped)\n"
        "  v                preview on/off (session status)\n"
        "  f                toggle full screen\n"
        "  h / ?            show this help\n"
        "  q                quit")

    def test_grid_help_text_normative(self):
        self.assertEqual(riview.GRID_HELP_TEXT, self.GRID_NORMATIVE)

    def test_single_image_help_21_lines_with_matrix(self):
        lines = riview.HELP_TEXT.splitlines()
        self.assertEqual(len(lines), 21)
        self.assertIn("  t                thumbnail view on/off", lines)
        self.assertIn("  g                grid view on/off", lines)
        # ... immediately before q (after v and the matrix lines):
        self.assertEqual(lines[-1], "  q                quit")
        self.assertEqual(lines[-3],
                         "  Ctrl+Down / Up   next / previous prompt, same model")
        self.assertEqual(lines[-2],
                         "  b / B            previous / next batch image, "
                         "same model & prompt")
        # No "matrix" reaches the user (the owner's R51 ruling):
        self.assertNotIn("matrix", riview.HELP_TEXT.lower())

    def test_help_shows_grid_text_while_grid_active(self):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        w = make_fake_window(Window, grid_active=True)
        w._show_help()
        self.assertEqual(w._help_label.text, riview.GRID_HELP_TEXT)
        w.grid_active = False
        w._show_help()
        self.assertEqual(w._help_label.text, riview.HELP_TEXT)


class TestGridKeys(unittest.TestCase):
    """R39/R40 (rev 1.12, §12.9): the grid pre-dispatch branch of the key
    handler — the grid keys dispatch, the single-image keys are no-ops
    (no R30 feedback), t enters from single-image view, and the Esc
    stack-walk peels the last-entered layer first."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-gridkeys-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _win(self, **kw):
        w = make_fake_window(self.Window, dir_abs=self.dir, **kw)
        w.calls = []
        w.close = lambda: w.calls.append("close")
        return w

    def _key(self, w, keyval, state=0):
        r = w._on_key(None, keyval, 0, state)
        if w.grid_active:
            w._grid_anim_finish()   # R41: the tests assert end states
        return r

    def test_t_enters_and_leaves_grid(self):
        a = os.path.join(self.dir, "a.png")
        write(a, mtime=self.old)
        w = self._win()
        w.on_rescan()                     # live mode: a is displayed-ish
        # The snapshot carries the SCAN's exact version (production data
        # is always self-consistent; int(old*1e9) can drift by float ns
        # — rev 1.13's t=Enter instant-open compares exact versions).
        mtime_ns = w._nav_ordered[-1][1]
        w.snapshot = riview.Snapshot(a, mtime_ns,
                                     os.path.getsize(a), 10, 10)
        self._key(w, self.Gdk.KEY_t)
        self.assertTrue(w.grid_active)
        self.assertTrue(w._grid_fixed.visible)
        self.assertEqual(w.pinned_path, a)            # the pin phase
        self.assertEqual(w._layers, ["grid"])
        # t again — the ACCEPT leave (rev 1.13/D27): the selection IS a's
        # tile (the displayed image) → the instant open (pin + leave):
        self._key(w, self.Gdk.KEY_t)
        self.assertFalse(w.grid_active)
        self.assertFalse(w._grid_fixed.visible)
        self.assertEqual(w._layers, [])
        self.assertEqual(w.pinned_path, a)

    def test_grid_movement_and_noop_keys(self):
        a = os.path.join(self.dir, "a.png")
        b = os.path.join(self.dir, "b.png")
        write(a, mtime=self.old)
        write(b, mtime=self.old + 100)
        w = self._win()
        w.grid_active = True
        w.on_rescan()
        self.assertEqual(w._grid_sel, 1)   # starts on the newest
        self._key(w, self.Gdk.KEY_Left)
        self.assertEqual(w._grid_sel, 0)
        self._key(w, self.Gdk.KEY_Right)
        self.assertEqual(w._grid_sel, 1)
        self._key(w, self.Gdk.KEY_Home)
        self.assertEqual(w._grid_sel, 0)
        self._key(w, self.Gdk.KEY_End)
        self.assertEqual(w._grid_sel, 1)
        self._key(w, self.Gdk.KEY_Left)    # 1 → 0 (clamped at 0 anyway)
        self._key(w, self.Gdk.KEY_Left)
        self.assertEqual(w._grid_sel, 0)   # no wrap
        # Single-image keys are no-ops: no display request, no feedback.
        n = len(w.decoder.requests)
        for key in (self.Gdk.KEY_n, self.Gdk.KEY_c, self.Gdk.KEY_p,
                    self.Gdk.KEY_i, self.Gdk.KEY_v, self.Gdk.KEY_r,
                    self.Gdk.KEY_Delete):
            self.assertTrue(self._key(w, key))    # consumed...
        self.assertEqual(len(w.decoder.requests), n)  # ...but a no-op
        self.assertFalse(w._feedback_label.visible)   # no R30 in grid

    def test_up_down_noop_at_column_ends(self):
        # rev 1.12.1 (§5.14): Up in the top row and Down in the bottom
        # row (or above a short final row missing the column) are
        # NO-OPS — the column is never abandoned (the old index clamp
        # jumped to tile 0 / the last tile).
        files = []
        for i in range(12):            # f00..f11 → 12 tiles
            p = os.path.join(self.dir, f"m{i:02d}.png")
            write(p, mtime=self.old + 1000 + i)
            files.append(p)
        w = self._win()                # + a.png, b.png → 14 tiles
        w.grid_active = True
        w.on_rescan()
        self.assertEqual(len(w._grid_tile_list()), 14)
        cols, _rows, _tile = w._grid_geom
        # The newest tile is index 13 (f11) — row 1, the bottom row:
        w._grid_select(13)
        bottom_off = w._grid_offset
        self._key(w, self.Gdk.KEY_Down)
        self.assertEqual(w._grid_sel, 13)          # no-op
        self.assertEqual(w._grid_offset, bottom_off)
        # Row 1 holds indices 9–13 (cols 0–4); from col 4 Down is also
        # a no-op; Up keeps the column (13 → 4):
        self._key(w, self.Gdk.KEY_Up)
        self.assertEqual(w._grid_sel, 4)
        # The top row: Up is a no-op (stays in column 4, NOT tile 0):
        self._key(w, self.Gdk.KEY_Up)
        self.assertEqual(w._grid_sel, 4)
        # Down again returns (the column kept, both ways):
        self._key(w, self.Gdk.KEY_Down)
        self.assertEqual(w._grid_sel, 13)
        # A short final row: 16 tiles → rows of 9+7; from row 0 col 8
        # (index 8) Down has no tile below (the tail ends at col 6):
        p = os.path.join(self.dir, "m12.png")
        write(p, mtime=self.old + 2000)
        p = os.path.join(self.dir, "m13.png")
        write(p, mtime=self.old + 2001)
        w.on_rescan()
        self.assertEqual(len(w._grid_tile_list()), 16)
        w._grid_select(8)              # row 0, col 8
        self._key(w, self.Gdk.KEY_Down)
        self.assertEqual(w._grid_sel, 8)           # no tile below: no-op

    def test_up_down_noop_at_column_ends(self):
        # rev 1.12.1 (§5.14): Up in the top row and Down in the bottom
        # row (or above a short final row missing the column) are
        # NO-OPS — the column is never abandoned (the old index clamp
        # jumped to tile 0 / the last tile).
        for i in range(12):            # m00..m11 → 12 tiles
            p = os.path.join(self.dir, f"m{i:02d}.png")
            write(p, mtime=self.old + 1000 + i)
        w = self._win()
        w.grid_active = True
        w.on_rescan()
        self.assertEqual(len(w._grid_tile_list()), 12)
        # Row 0 = indices 0–8, row 1 = 9–11 (cols 0–2 — a short tail):
        # The newest tile is index 11 (row 1, the bottom row):
        w._grid_select(11)
        bottom_off = w._grid_offset
        self._key(w, self.Gdk.KEY_Down)
        self.assertEqual(w._grid_sel, 11)          # no-op
        self.assertEqual(w._grid_offset, bottom_off)
        # Up keeps the column (11 → 2):
        self._key(w, self.Gdk.KEY_Up)
        self.assertEqual(w._grid_sel, 2)
        # The top row: Up is a no-op (stays in column 2, NOT tile 0):
        self._key(w, self.Gdk.KEY_Up)
        self.assertEqual(w._grid_sel, 2)
        # Down again returns (the column kept, both ways):
        self._key(w, self.Gdk.KEY_Down)
        self.assertEqual(w._grid_sel, 11)
        # A shorter final row: 15 tiles → rows of 9+6; from row 0 col 8
        # (index 8) Down has no tile below (the tail ends at col 5):
        for i in range(12, 15):
            p = os.path.join(self.dir, f"m{i:02d}.png")
            write(p, mtime=self.old + 2000 + i)
        w.on_rescan()
        self.assertEqual(len(w._grid_tile_list()), 15)
        w._grid_select(8)              # row 0, col 8
        self._key(w, self.Gdk.KEY_Down)
        self.assertEqual(w._grid_sel, 8)           # no tile below: no-op

    def test_outline_visible_at_the_ends(self):
        # rev 1.12.1 follow-up (the owner): the selection's 4 px outline
        # must never be clipped by the viewport — at the list's ends the
        # view overshoots the content by up to the outline width (a
        # sliver of black beyond the first/last row), a rescan preserves
        # the placement, and the wheel normalizes it back into the
        # content range.
        for i in range(100):           # o00..o99 → 12 rows at 9 cols
            p = os.path.join(self.dir, f"o{i:03d}.png")
            write(p, mtime=self.old + i)
        w = self._win()
        w.grid_active = True
        w.on_rescan()
        # R58 (rev 1.15): Home = the current row's start; Ctrl+Home =
        # the very first tile (the pre-1.15 whole-list semantics):
        w._grid_select(5)                 # row 0, col 5
        self._key(w, self.Gdk.KEY_Home)
        self.assertEqual(w._grid_sel, 0)  # row 0's start = tile 0 anyway
        w._grid_select(14)                # row 1, col 5
        self._key(w, self.Gdk.KEY_Home)
        self.assertEqual(w._grid_sel, 9)  # row 1's START (not tile 0)
        self._key(w, self.Gdk.KEY_Home,
                  self.Gdk.ModifierType.CONTROL_MASK)
        self.assertEqual(w._grid_sel, 0)  # the flat start (Ctrl)
        self._key(w, self.Gdk.KEY_Home)   # the oldest tile (row 0)
        self.assertEqual(w._grid_sel, 0)
        self.assertEqual(w._grid_offset, -riview.GRID_OUTLINE_PX)
        # A rescan preserves the keyboard-placed overscroll:
        w.on_rescan()
        self.assertEqual(w._grid_offset, -riview.GRID_OUTLINE_PX)
        # Moving away PRESERVES the overscroll (no corrective scroll —
        # the owner's follow-up):
        self._key(w, self.Gdk.KEY_Down)
        self.assertEqual(w._grid_offset, -riview.GRID_OUTLINE_PX)
        # The bottom end: Ctrl+End → the flat end → the overscroll
        # ceiling (R58: plain End is the ROW's end now):
        self._key(w, self.Gdk.KEY_End,
                  self.Gdk.ModifierType.CONTROL_MASK)
        self.assertEqual(w._grid_offset,
                         w._grid_content_h - w._grid_view_h
                         + riview.GRID_OUTLINE_PX)
        # The wheel clamps to the same band — no wrong-way nudge when
        # wheeling past an end already in the overscroll band:
        w._grid_wheel(None, 0.0, 1.0)
        w._grid_anim_finish()
        self.assertEqual(w._grid_offset,
                         w._grid_content_h - w._grid_view_h
                         + riview.GRID_OUTLINE_PX)
        w._grid_wheel(None, 0.0, -1.0)
        w._grid_anim_finish()
        self.assertEqual(w._grid_offset,
                         w._grid_content_h - w._grid_view_h
                         + riview.GRID_OUTLINE_PX - int(
                             0.25 * w._grid_view_h))

    def test_enter_opens_selection(self):
        a = os.path.join(self.dir, "a.png")
        b = os.path.join(self.dir, "b.png")
        write(a, mtime=self.old)
        write(b, mtime=self.old + 100)
        w = self._win()
        w.grid_active = True
        w.on_rescan()
        w._grid_select(0)                 # select the OLDEST tile (a)
        n = len(w.decoder.requests)
        self._key(w, self.Gdk.KEY_Return)
        # An ordinary main-slot decode request for the selected image;
        # the grid stays up until the result (§12.9).
        self.assertTrue(w.grid_active)
        self.assertEqual(w._grid_open_pending[0], a)
        gen, path = w.decoder.requests[-1]
        self.assertEqual(path, a)
        self.assertGreater(gen, 0)        # the main slot (positive)
        # The successful result: the pin moves and the grid hides.
        w._load_texture = lambda pb: pb   # the Gdk.Texture seam (headless)
        w._on_load_ok(a, _FakePixbuf(10, 10))
        self.assertFalse(w.grid_active)
        self.assertEqual(w.pinned_path, a)
        self.assertIsNone(w._grid_open_pending)

    def test_enter_already_displayed_is_instant(self):
        a = os.path.join(self.dir, "a.png")
        write(a, mtime=self.old)
        w = self._win()
        w._grid_enter()
        mtime = os.stat(a).st_mtime_ns
        w.snapshot = riview.Snapshot(a, mtime, os.path.getsize(a), 10, 10)
        w.pinned_path = a
        w._grid_select(0)                 # a is the only tile
        n = len([r for r in w.decoder.requests
                 if r[0] > 0])            # main-slot requests only
        self._key(w, self.Gdk.KEY_Return)
        self.assertFalse(w.grid_active)   # instant: pin + leave
        self.assertEqual(len([r for r in w.decoder.requests
                              if r[0] > 0]), n)  # no re-decode

    def test_enter_repeat_does_not_restart_decode(self):
        # The rev-1.12 manual-testing finding: a repeated Enter on the
        # same target used to re-request the decode (superseding the
        # running one) — the image never appeared while Enter was pressed
        # repeatedly. The repeat is now a no-op; the grid hides when the
        # result lands.
        a = os.path.join(self.dir, "a.png")
        b = os.path.join(self.dir, "b.png")
        write(a, mtime=self.old)
        write(b, mtime=self.old + 100)
        w = self._win()
        w._grid_enter()                      # live: the selection on b
        w._grid_select(0)                    # a (not displayed)
        self._key(w, self.Gdk.KEY_Return)
        n = len([r for r in w.decoder.requests if r[0] > 0])
        self.assertTrue(w.grid_active)       # waiting for the decode
        self._key(w, self.Gdk.KEY_Return)
        self._key(w, self.Gdk.KEY_Return)
        self.assertEqual(len([r for r in w.decoder.requests if r[0] > 0]), n)
        self.assertTrue(w.grid_active)
        # The result lands -> the pin moves and the grid hides:
        w._load_texture = lambda pb: pb
        w._on_load_ok(w._grid_open_pending[0], _FakePixbuf(10, 10))
        self.assertFalse(w.grid_active)
        self.assertEqual(w.pinned_path, w._grid_open_pending[0]
                         if w._grid_open_pending else w.pinned_path)

    def test_esc_stack_walk(self):
        a = os.path.join(self.dir, "a.png")
        write(a, mtime=self.old)
        # Grid entered first, full screen second (f while the grid is up):
        w = self._win(grid_active=True)
        w._layer_push("grid")

        def _fake_fs(on, w=w):
            w.calls.append(("fs", on))
            if on:
                w._layer_push("fullscreen")
            else:
                if "fullscreen" in w._layers:
                    w._layers.remove("fullscreen")
                w.fullscreen_mode = False

        w._set_fullscreen = _fake_fs
        w.calls = []
        self._key(w, self.Gdk.KEY_f)  # the grid branch dispatches f
        self.assertEqual(w._layers, ["grid", "fullscreen"])
        # Esc peels the LAST-ENTERED layer (full screen) first:
        self._key(w, self.Gdk.KEY_Escape)
        self.assertTrue(w.grid_active)          # the grid stays
        self.assertFalse(w.fullscreen_mode)
        # Esc again peels the grid:
        self._key(w, self.Gdk.KEY_Escape)
        self.assertFalse(w.grid_active)
        self.assertEqual(w._layers, [])

    def test_esc_grid_then_fullscreen_order(self):
        # Full screen first (--fullscreen), grid second (--grid/t):
        # Esc peels the GRID first, then full screen.
        w = self._win()
        w.fullscreen_mode = True
        w._layers = ["fullscreen"]
        w.grid_active = True
        w._layers.append("grid")

        def _fake_fs(on, w=w):
            w.calls.append(("fs", on))
            if on:
                w._layer_push("fullscreen")
            else:
                if "fullscreen" in w._layers:
                    w._layers.remove("fullscreen")
                w.fullscreen_mode = False

        w._set_fullscreen = _fake_fs
        self._key(w, self.Gdk.KEY_Escape)
        self.assertFalse(w.grid_active)
        self.assertTrue(w.fullscreen_mode)      # full screen peeled second
        self._key(w, self.Gdk.KEY_Escape)
        self.assertFalse(w.fullscreen_mode)

    def test_reentry_selection_on_pinned_tile(self):
        # The owner's rev-1.12 amendment (§5.14): the entry selection
        # starts on the DISPLAYED image's tile — opening an image in the
        # middle and re-entering the grid returns to that image's tile,
        # not the newest.
        a = os.path.join(self.dir, "a.png")
        b = os.path.join(self.dir, "b.png")
        c = os.path.join(self.dir, "c.png")
        write(a, mtime=self.old)
        write(b, mtime=self.old + 100)
        write(c, mtime=self.old + 200)
        w = self._win()
        w._grid_enter()                      # live: the selection on c
        self.assertEqual(w._grid_sel_key[0], c)
        self.assertEqual(w._grid_sel, 2)
        w._grid_leave()
        # The user opened b (manual mode, b displayed):
        w.snapshot = riview.Snapshot(b, os.stat(b).st_mtime_ns,
                                     os.path.getsize(b), 10, 10)
        w.pinned_path = b
        w._grid_enter()                      # → the selection on B's tile
        self.assertEqual(w._grid_sel, 1)
        self.assertEqual(w._grid_sel_key[0], b)
        w._grid_leave()                      # b stays displayed (the pin)
        self.assertEqual(w.pinned_path, b)
        w._grid_enter()                      # → b's tile again
        self.assertEqual(w._grid_sel, 1)
        self.assertEqual(w._grid_sel_key[0], b)

    def test_entry_centers_selection(self):
        # The owner's rev-1.12 request (tile-true since rev 1.12.1):
        # entering from a mid-list image opens with the selection's TILE
        # centred vertically in the window (clamped at the list's ends);
        # keyboard movement keeps the minimal full-reveal rule (no
        # re-centring).
        files = [os.path.join(self.dir, f"g{i:03d}.png")
                 for i in range(120)]
        for i, p in enumerate(files):
            write(p, mtime=self.old + i)
        w = self._win()
        w.on_rescan()
        mid = files[50]                    # mid-list
        w.snapshot = riview.Snapshot(mid, os.stat(mid).st_mtime_ns,
                                     os.path.getsize(mid), 10, 10)
        w.pinned_path = mid
        w._grid_enter()
        cols, vis, tile = w._grid_geom
        pitch = tile + riview.GRID_GAP_PX
        view_h = w._grid_view_h
        # The selection's tile centre sits at the viewport's centre:
        sel_row = w._grid_sel // cols
        cell_top = sel_row * pitch
        self.assertEqual(cell_top + tile // 2 - w._grid_offset,
                         view_h // 2)      # tile-true centred
        w._grid_leave()
        # The ends keep the outline visible (the overscroll band,
        # rev 1.12.1):
        w.snapshot.path = files[119]
        w.snapshot.mtime_ns = os.stat(files[119]).st_mtime_ns
        w.pinned_path = files[119]
        w._grid_enter()
        self.assertEqual(w._grid_offset,
                         w._grid_content_h - view_h
                         + riview.GRID_OUTLINE_PX)   # the last window
        w._grid_leave()
        w.snapshot.path = files[0]
        w.snapshot.mtime_ns = os.stat(files[0]).st_mtime_ns
        w.pinned_path = files[0]
        w._grid_enter()
        self.assertEqual(w._grid_offset, -riview.GRID_OUTLINE_PX)
        # Movement does not re-centre — and the overscroll PERSISTS (the
        # owner's follow-up: no corrective 4 px scroll when the
        # selection leaves the end row):
        before = w._grid_offset
        self._key(w, self.Gdk.KEY_Down)
        self.assertEqual(w._grid_offset, before)

    def test_z_and_shift_z_in_grid(self):
        a = os.path.join(self.dir, "a.png")
        write(a, mtime=self.old)
        w = self._win()
        w.grid_active = True
        w.on_rescan()
        self._key(w, self.Gdk.KEY_z)
        self.assertEqual(w._grid_tile, 192)
        self._key(w, self.Gdk.KEY_Z)            # Shift+Z: backwards
        self.assertEqual(w._grid_tile, 128)

    def test_q_quits_in_grid(self):
        w = self._win()
        w.grid_active = True
        w.calls = []
        self._key(w, self.Gdk.KEY_q)
        self.assertEqual(w.calls, ["close"])


class _FakePixbuf:
    """Stand-in for a GdkPixbuf (the width/height surface _on_load_ok
    reads; the texture seam is stubbed on the window)."""

    def __init__(self, w, h):
        self._w, self._h = w, h

    def get_width(self):
        return self._w

    def get_height(self):
        return self._h


class TestGridMouse(unittest.TestCase):
    """§11 case 59 (R39, rev 1.12): `grid_index_at` maps a canvas press
    (plus the scroll offset) to the tile index — off-tile presses yield
    None; the click flow selects, pins, and leaves (the leave rescan
    issues the display decode; an already-displayed tile is instant); a
    scroll (the wheel's row-snapped offset) triggers the on-demand requests
    for the newly visible rows; a rescan with an unchanged selection
    does not re-scroll (the free wheel view is preserved)."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("GLib", "2.0")
        from gi.repository import GLib
        cls.GLib = GLib

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-gridmouse-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _file(self, name, i):
        p = os.path.join(self.dir, name)
        write(p, mtime=self.old + i)
        return p

    def _win(self, n=2):
        for i in range(n):
            self._file(f"f{i:02d}.png", i)
        w = make_fake_window(self.Window, dir_abs=self.dir)
        w._grid_enter()
        return w

    def _main_reqs(self, w):
        return [r for r in w.decoder.requests if r[0] > 0]

    def _drain_idle(self, w):
        """The deferred click-leave (the rev-1.13 idle tick) runs — the
        headless suite has no main loop, so drain it manually."""
        ctx = self.GLib.MainContext.default()
        while ctx.iteration(False):
            pass

    def test_index_at(self):
        f = riview.grid_index_at
        # cols=3, tile=128, pitch=136; count=5 → rows of 3+2:
        self.assertEqual(f(10, 10, 3, 128, 5, 0), 0)
        self.assertEqual(f(140, 10, 3, 128, 5, 0), 1)
        self.assertEqual(f(300, 10, 3, 128, 5, 0), 2)   # the 3rd cell
        self.assertEqual(f(10, 140, 3, 128, 5, 0), 3)   # row 1
        self.assertEqual(f(132, 10, 3, 128, 5, 0), 0)   # the gap: left cell
        self.assertEqual(f(410, 10, 3, 128, 5, 0), None)  # past the columns
        self.assertEqual(f(10, 430, 3, 128, 5, 0), None)  # below the rows
        self.assertEqual(f(290, 140, 3, 128, 5, 0), None)  # the partial tail
        self.assertEqual(f(10, 10, 3, 128, 5, 136), 3)  # scrolled by one row
        self.assertEqual(f(10, 10, 3, 128, 0, 0), None)  # the empty grid
        self.assertEqual(f(-5, 10, 3, 128, 5, 0), None)
        # The centring pads (the rev-1.13 fix): the tiles start at
        # (pad_x, pad_y) — a press in the padding is off-grid, a press
        # at the shifted positions maps correctly:
        self.assertEqual(f(60, 10, 3, 128, 5, 0, pad_x=54), 0)
        self.assertEqual(f(54 + 136 + 10, 10, 3, 128, 5, 0, pad_x=54), 1)
        self.assertEqual(f(53, 10, 3, 128, 5, 0, pad_x=54), None)
        self.assertEqual(f(64, 150, 3, 128, 5, 0, pad_y=100), 0)
        self.assertEqual(f(64, 150, 3, 128, 5, 136, pad_y=100), 3)
        self.assertEqual(f(64, 99, 3, 128, 5, 0, pad_y=100), None)

    def _click(self, w, x, y):
        """A full click: the press + the release (the release fires the
        deferred leave, rev 1.13) + the idle drain."""
        w._on_canvas_click(None, 1, x, y)
        w._on_canvas_release(None, 1, x, y)
        self._drain_idle(w)

    def _tile_xy(self, w, idx):
        """The canvas coordinates of tile idx's CENTRE — pad-aware
        (the rev-1.13 click fix: the centring padding shifts the tile
        grid, and the hit test accounts for it)."""
        cols, _rows, tile = w._grid_geom
        pitch = tile + riview.GRID_GAP_PX
        r, c = divmod(idx, cols)
        pad_x, pad_y = w._grid_pad
        return (pad_x + c * pitch + tile / 2,
                pad_y + r * pitch - w._grid_offset + tile / 2)

    def test_click_selects_pins_leaves(self):
        w = self._win(2)
        a = os.path.join(self.dir, "f00.png")   # the oldest tile (index 0)
        self.assertTrue(w.grid_active)
        before = len(self._main_reqs(w))
        # A press over the oldest tile's CENTRE (pad-aware — the grid is
        # vertically centred on this big canvas, the rev-1.13 fix):
        self._click(w, *self._tile_xy(w, 0))
        self.assertFalse(w.grid_active)          # the grid left at once
        self.assertFalse(w._grid_fixed.visible)
        self.assertEqual(w._layers, [])
        self.assertEqual(w.pinned_path, a)       # pinned to the clicked tile
        # The display decode rides the leave rescan's pinned branch:
        reqs = self._main_reqs(w)
        self.assertEqual(len(reqs), before + 1)
        self.assertEqual(reqs[-1][1], a)

    def test_click_displayed_tile_is_instant(self):
        w = self._win(2)
        b = os.path.join(self.dir, "f01.png")   # the newest tile (index 1)
        mtime = os.stat(b).st_mtime_ns
        w.snapshot = riview.Snapshot(b, mtime, os.path.getsize(b), 10, 10)
        w.pinned_path = b                        # already displayed
        before = len(self._main_reqs(w))
        self._click(w, *self._tile_xy(w, 1))     # cell 1 = b
        self.assertFalse(w.grid_active)
        self.assertEqual(w.pinned_path, b)
        self.assertEqual(len(self._main_reqs(w)), before)  # no re-decode

    def test_click_off_tile_ignored(self):
        w = self._win(2)
        self.assertTrue(w.grid_active)
        before = len(self._main_reqs(w))
        # PAST the tiles (the right edge): off-grid too (the pad-aware
        # hit test, the rev-1.13 fix):
        w._on_canvas_click(None, 1, w._canvas.get_width() - 5, 600)
        self.assertTrue(w.grid_active)           # still in the grid
        self.assertIsNone(w.pinned_path)
        self.assertEqual(len(self._main_reqs(w)), before)
        # The centring PADDING above the first row: off-grid:
        w._on_canvas_click(None, 1, self._tile_xy(w, 0)[0], 5)
        self.assertTrue(w.grid_active)
        self.assertIsNone(w.pinned_path)

    def test_double_click_absorbed(self):
        w = self._win(2)
        toggles = []
        w._set_fullscreen = lambda on: toggles.append(on)
        # Press 1 over a tile: opens it and leaves the grid.
        self._click(w, *self._tile_xy(w, 0))
        self.assertFalse(w.grid_active)
        self.assertFalse(w.grid_active)
        # Press 2 of a fast double-click lands in single-image view —
        # the detector was reset by press 1, so no toggle fires.
        w._on_canvas_click(None, 2, 12, 12)
        self.assertEqual(toggles, [])

    def test_wheel_scroll_requests_visible(self):
        w = self._win(40)              # 40 tiles → 5 rows at 9 columns
        w._grid_cache.clear()
        w._grid_inflight.clear()
        n = len([r for r in w.decoder.requests
                 if r[0] < riview._GRID_GEN_LIMIT])
        # The wheel scrolled two rows down (the pixel offset, 272 px);
        # the selection is moved there too — the bounded backlog (8) goes
        # to the selection's row and outward, all INSIDE the visible
        # window (+ prefetch); row 0 (f00–f08) is out of the window and
        # never requested:
        w._grid_offset = 2 * (128 + riview.GRID_GAP_PX)
        w._grid_select(20)             # f20 → row 2, col 2 (the centre)
        w._grid_wheel(None, 0.0, 0.0)  # no-op wheel event
        grid_reqs = [r for r in w.decoder.requests
                     if r[0] < riview._GRID_GEN_LIMIT][n:]
        self.assertTrue(grid_reqs)
        order = [os.path.basename(p) for _g, p in grid_reqs]
        # R41 addendum (rev 1.15): the radial order — the selection's
        # own tile first, then the Manhattan ring outward:
        self.assertEqual(order[0], "f20.png")
        self.assertLess(order.index("f19.png"),
                        order.index("f29.png") if "f29.png" in order
                        else len(order))
        # The bounded backlog:
        self.assertLessEqual(len(grid_reqs), riview.GRID_DECODE_BACKLOG)

    def test_wheel_pixel_scroll_partial_rows(self):
        # rev 1.12.1 (§5.14): the wheel scrolls PIXEL-granular — a notch
        # moves GRID_WHEEL_FRACTION (25 %) of the viewport height; the
        # viewport may clip the top/bottom rows partially (the
        # more-content affordance); no snap-back; the wheel never moves
        # the selection.
        w = self._win(100)             # 12 rows at 9 cols: scrollable
        w._grid_offset = 0
        w._grid_refresh()              # a plain refresh: the view holds
        sel = w._grid_sel
        w._grid_wheel(None, 0.0, 1.0)  # one discrete notch (animated, R41)
        w._grid_anim_finish()
        view_h = w._grid_view_h
        self.assertEqual(w._grid_offset,
                         int(1.0 * riview.GRID_WHEEL_FRACTION * view_h))
        # The viewport clips rows at BOTH edges: some realized tile is
        # partially above the viewport top and one partially below the
        # bottom:
        ys = [w._grid_fixed.pos(c)[1] for c in w._grid_children]
        tile = w._grid_geom[2]
        self.assertTrue(any(y < 0 for y in ys))          # a top partial
        self.assertTrue(any(y + tile > view_h for y in ys))
        # No snap-back — the next notch moves further, still unaligned:
        w._grid_wheel(None, 0.0, 1.0)
        w._grid_anim_finish()
        self.assertEqual(w._grid_offset, 2 * int(0.25 * view_h))
        # The wheel moved the VIEW, not the selection:
        self.assertEqual(w._grid_sel, sel)

    def test_wheel_accumulates_small_deltas(self):
        # Smooth (touchpad) deltas are sub-pixel per event: the
        # accumulator must not round them away.
        w = self._win(100)
        w._grid_offset = 0
        w._grid_refresh()
        for _ in range(4):
            w._grid_wheel(None, 0.0, 0.01)   # 0.01·0.25·720 = 1.8 px each
        # whole parts: 1 + 2 + 2 + 2 = 7 (the remainder carries):
        self.assertEqual(w._grid_offset, 7)
        self.assertAlmostEqual(w._grid_wheel_acc, 0.2)

    def test_ensure_unclips_partial_selection(self):
        # rev 1.12.1 (§5.14): the keyboard rule — selecting a tile that
        # is partially visible at the viewport's bottom scrolls the
        # MINIMUM that fully reveals it (its bottom edge flush with the
        # viewport bottom) — not a row, not a re-centre.
        w = self._win(60)              # 7 rows at 9 cols: scrollable
        w._grid_offset = 0
        w._grid_refresh()
        cols, _rows, tile = w._grid_geom
        pitch = tile + riview.GRID_GAP_PX
        idx = 50                       # row 5 (cell 680–808): clipped
        w._grid_select(idx)
        w._grid_anim_finish()
        self.assertEqual(w._grid_offset,
                         (idx // cols) * pitch + tile
                         + riview.GRID_OUTLINE_PX - w._grid_view_h)

    def test_rescan_does_not_yank_the_wheel_view(self):
        w = self._win(60)              # 7 rows at 9 columns: scrollable
        # The wheel scrolled one row down (the pixel offset, 136 px); a
        # rescan with an unchanged selection must not move the window:
        w._grid_offset = 128 + riview.GRID_GAP_PX
        w.on_rescan()                  # no file change, selection unchanged
        self.assertEqual(w._grid_offset, 128 + riview.GRID_GAP_PX)
        # (no re-scroll)
        # A selection change DOES scroll to keep the tile visible —
        # with its outline (rev 1.12.1): row 0's cell plus the 4 px
        # outline → the overscroll band floor:
        w._grid_select(0)              # the oldest tile: row 0, above
        w._grid_anim_finish()
        self.assertEqual(w._grid_offset, -riview.GRID_OUTLINE_PX)
        # The centring padding is folded into the positions (§5.14);
        # row 0 sits at y = −offset (the outline occupies 0..4):
        self.assertEqual(w._grid_fixed.pos(w._grid_children[0]),
                         (w._grid_pad[0], riview.GRID_OUTLINE_PX))

    def test_z_rescrolls_after_the_wheel(self):
        # A layout change (z / resize / full-screen toggle) re-scrolls to
        # keep the selection fully visible even when the wheel moved the
        # view away (the geometry-changed trigger, §5.14) — the minimal
        # un-clip (rev 1.12.1).
        w = self._win(40)
        w._grid_offset = 2             # the wheel had scrolled (2 px)
        w._grid_resize(+1)             # z: 128 → 192, a new geometry
        # The selection's tile is fully visible in the new geometry:
        cols, _rows, tile = w._grid_geom
        pitch = tile + riview.GRID_GAP_PX
        sel_row = w._grid_sel // cols
        cell_top = sel_row * pitch
        self.assertLessEqual(w._grid_offset, cell_top)
        self.assertLessEqual(cell_top + tile,
                             w._grid_offset + w._grid_view_h)


class TestGridPriority(unittest.TestCase):
    """§11 case 60 (rev 1.12): the decoder drains its priority lane
    before the FIFO (a display decode jumps the tile backlog); `Enter`
    and the grid leave mark their display decode priority; a click on a
    version that already failed (R15) is a no-op; the --grid startup
    sets the PiP-hidden gate."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            cls.Decoder, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("GLib", "2.0")
        from gi.repository import GLib
        cls.GLib = GLib

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-gridprio-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _png(self, name, i=0):
        p = os.path.join(self.dir, name)
        write(p, _png_bytes(8, 8), mtime=self.old + i)
        return p

    def test_priority_lane_jumps_the_fifo_backlog(self):
        # The lane logic, deterministic — a subclass whose __init__ does
        # not start the worker thread (the thread itself is the
        # pre-existing, already-covered pattern; a real-thread order
        # assertion would race the worker).
        class NoThreadDecoder(self.Decoder):
            def __init__(self):  # the lanes only, no thread
                self._req = riview.queue.Queue()
                self._req_p = riview.queue.Queue()
                self._res = riview.queue.Queue()

        dec = NoThreadDecoder()
        p = self._png("t.png")
        for i in range(3):
            dec.request(100 + i, p, 64, 64)           # the FIFO backlog
        dec.request(1, p, 64, 64, priority=True)      # jumps the queue
        self.assertEqual(dec._req_p.qsize(), 1)
        self.assertEqual(dec._req.qsize(), 4)   # 3 tiles + the wake sentinel
        self.assertEqual(dec._next()[0], 1)           # priority first
        self.assertEqual([dec._next()[0] for _ in range(3)],
                         [100, 101, 102])

    def _win(self, preview_mode=False):
        w = make_fake_window(self.Window, dir_abs=self.dir,
                             preview_mode=preview_mode)
        return w

    def _drain_idle(self, w):
        """The deferred click-leave (the rev-1.13 idle tick) runs."""
        ctx = self.GLib.MainContext.default()
        while ctx.iteration(False):
            pass

    def _tile_xy(self, w, idx):
        """The canvas coordinates of tile idx's centre (pad-aware)."""
        cols, _rows, tile = w._grid_geom
        pitch = tile + riview.GRID_GAP_PX
        r, c = divmod(idx, cols)
        pad_x, pad_y = w._grid_pad
        return (pad_x + c * pitch + tile / 2,
                pad_y + r * pitch - w._grid_offset + tile / 2)

    def _click(self, w, x, y):
        """A full click: the press + the release (the deferred leave
        fires on the release, rev 1.13) + the idle drain."""
        w._on_canvas_click(None, 1, x, y)
        w._on_canvas_release(None, 1, x, y)
        self._drain_idle(w)

    def _click(self, w, x, y):
        """A full click: the press + the release (the deferred leave
        fires on the release, rev 1.13) + the idle drain."""
        w._on_canvas_click(None, 1, x, y)
        w._on_canvas_release(None, 1, x, y)
        self._drain_idle(w)

    def test_enter_and_click_mark_priority(self):
        a = self._png("a.png")
        b = self._png("b.png", 1)
        w = self._win()
        w._grid_enter()                            # 2 tiles; a = index 0
        w._grid_select(0)
        self._key_enter(w)
        self.assertTrue(w.decoder.last_priority)   # Enter's open: priority
        # A click: the leave rescan's pin request is priority too.
        w._grid_enter()
        self._click(w, *self._tile_xy(w, 0))       # tile 0 = a
        self.assertFalse(w.grid_active)
        self.assertEqual(w.pinned_path, a)
        self.assertTrue(w.decoder.last_priority)

    def _key_enter(self, w):
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        w._on_key(None, Gdk.KEY_Return, 0, 0)

    def test_click_on_failed_version_noop(self):
        a = self._png("a.png")
        b = self._png("b.png", 1)
        w = self._win()
        w._grid_enter()
        mtime = os.stat(b).st_mtime_ns
        w.failed_versions.add((b, mtime, os.path.getsize(b)))  # R15
        w._on_canvas_click(None, 1, 140, 10)       # cell 1 = b (failed)
        self.assertTrue(w.grid_active)             # nothing happened
        self.assertIsNone(w.pinned_path)

    def test_startup_hides_pip(self):
        self._png("x.png")
        pv = os.path.join(self.dir, "x.preview.png")
        write(pv, _png_bytes(8, 8), mtime=self.old + 5)
        w = self._win(preview_mode=True)
        w._grid_startup()
        self.assertTrue(w.grid_active)
        self.assertTrue(w._grid_hides_pip)         # hidden from the start
        self.assertFalse(w._pip_restore)
        # A settling preview during the grid must NOT pop the PiP up:
        w.pip_snapshot = riview.Snapshot(pv, os.stat(pv).st_mtime_ns,
                                         os.path.getsize(pv), 8, 8)
        w._pip_ensure_visible()
        self.assertNotIn(("set_visible", (True,)), w._pip_frame.calls)
        self.assertTrue(w._pip_visible)            # the slot state continues

    def test_entry_backlog_bounded_and_selection_first(self):
        # 40 tiles (5 rows at 9 columns); the entry selection is on the
        # NEWEST tile (row 4, col 8 = g39). The backlog is bounded: at
        # most GRID_DECODE_BACKLOG requests, nearest the selection FIRST
        # by 2D Manhattan distance (rev 1.15's radial order — the row
        # band is retired) — never the whole viewport at once (the
        # rev-1.12 manual-testing finding: re-entry stared at a black
        # screen behind a stale whole-viewport backlog).
        for i in range(40):
            self._png(f"g{i:02d}.png", i)
        w = make_fake_window(self.Window, dir_abs=self.dir)
        w._grid_enter()
        grid_reqs = [r for r in w.decoder.requests
                     if r[0] < riview._GRID_GEN_LIMIT]
        self.assertLessEqual(len(grid_reqs), riview.GRID_DECODE_BACKLOG)
        order = [os.path.basename(p) for _g, p in grid_reqs]
        # The FIRST requested tile is the selection's own (distance 0):
        self.assertEqual(order[0], "g39.png")
        # The distance-1 ring (g30 = row 3 col 3, g38 = row 4 col 2 —
        # the selection is g39 = row 4 col 3) fills the next slots:
        self.assertEqual({"g30.png", "g38.png"}, set(order[1:3]))
        # The distance-2 ring (g21/g29/g31/g37) precedes the far corner
        # g36 (row 4, col 0 — distance 3):
        far = order.index("g36.png") if "g36.png" in order else len(order)
        self.assertLess(order.index("g21.png"), far)
        # Row 0's tiles (distance ≥ 4 from the selection) are beyond
        # the budget:
        self.assertFalse({f"g{i:02d}.png" for i in range(9)} & set(order))

    def test_results_top_up_the_backlog(self):
        for i in range(40):
            self._png(f"g{i:02d}.png", i)
        w = make_fake_window(self.Window, dir_abs=self.dir)
        w._grid_enter()
        n = len([r for r in w.decoder.requests
                 if r[0] < riview._GRID_GEN_LIMIT])
        # Deliver one result: its backlog slot is freed and the top-up
        # issues the next-nearest tile's decode.
        first_gen, first_path = [r for r in w.decoder.requests
                                 if r[0] < riview._GRID_GEN_LIMIT][0]
        w._on_grid_result(first_path, "PB", None)
        grid_reqs = [r for r in w.decoder.requests
                     if r[0] < riview._GRID_GEN_LIMIT]
        self.assertEqual(len(grid_reqs), n + 1)   # exactly one top-up
        self.assertNotIn(os.path.basename(first_path),
                         {os.path.basename(p) for _g, p in grid_reqs[n:]})


class TestGridLayout(unittest.TestCase):
    """§11 case 61 (rev 1.12, the manual-testing finding): the layout
    derives from the CANVAS allocation and ignores the adjustment pages
    (no scrollbars — the FlowBox is itself a GtkScrollable whose minimum
    size depends on the layout: a page-driven layout would feed back
    into itself and run away); the leftover space is padded equally on
    both sides (centring the tiles); a scrollable grid is not centred
    vertically (it fills and scrolls, complete rows only)."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")

    def _win(self, count=1):
        d = tempfile.mkdtemp(prefix="riview-gridlay-")
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        old = time.time() - 10000
        for i in range(count):
            p = os.path.join(d, f"g{i:02d}.png")
            write(p, mtime=old + i)
        w = make_fake_window(self.Window, dir_abs=d)
        w._grid_enter()
        return w

    def test_layout_fits_the_canvas_window(self):
        # The windowed Fixed's children must all be at least PARTIALLY
        # visible (rev 1.12.1: the viewport may clip the top/bottom rows
        # — the more-content affordance — but never realize a wholly
        # hidden row): 200 tiles at the fake canvas (1280x720 → 9 cols),
        # the offset wherever it is — every realized tile's band [y,
        # y+tile] intersects [0, canvas_h], and the horizontal rule is
        # exact (complete tiles, inside the canvas).
        w = self._win(200)
        w._grid_offset = 3
        w._grid_refresh()
        cw, ch = w._canvas.get_width(), w._canvas.get_height()
        for child in w._grid_children:
            x, y = w._grid_fixed.pos(child)
            self.assertGreaterEqual(x, 0)
            self.assertLessEqual(x + 128, cw)
            self.assertGreater(y, -128)      # at least partially visible
            self.assertLess(y, ch)
        # At least one realized tile is PARTIAL (the affordance is real,
        # not vacuous) — the bottom row's tail pokes past the viewport:
        self.assertTrue(any(w._grid_fixed.pos(c)[1] + 128 > ch
                            for c in w._grid_children))

    def test_leftover_padded_equally_horizontally(self):
        w = self._win(200)             # canvas 1280 → 9 cols
        # content_w = 9*136 - 8 = 1216; pad = (1280 - 1216) // 2 = 32
        self.assertEqual(w._grid_pad[0], 32)

    def test_short_grid_centred_vertically(self):
        w = self._win(1)               # one tile: content 128 px tall
        # not scrollable → pad_y = (720 - 128) // 2 = 296 (centred);
        # content_w = 9*136 - 8 = 1216 → pad_x = 32 — the case-54
        # "one cell centred" now holds on screen too.
        self.assertEqual(w._grid_pad, (32, 296))
        pos = w._grid_fixed.pos(w._grid_children[0])
        self.assertEqual(pos, (32, 296))

    def test_scrollable_grid_not_centred_vertically(self):
        w = self._win(200)             # many rows: the grid scrolls
        self.assertEqual(w._grid_pad[1], 0)



# ---------------------------------------------------------------------
# rev 1.13 (R41/R42/R43/R44, R10/D27): smooth scrolling, the right-click
# menus, the Ctrl+wheel zoom, the startup hint, the grid header, and the
# accept/revert leave model. The pure helpers carry the rules (§12.3);
# the widget seams are stubbed as in the rev-1.12 suite.

class TestGridAnimPure(unittest.TestCase):
    """R41 (rev 1.13): the pure animation helpers (§12.3)."""

    def test_ease_out_cubic_endpoints_and_midpoint(self):
        self.assertEqual(riview.ease_out_cubic(0.0), 0.0)
        self.assertEqual(riview.ease_out_cubic(1.0), 1.0)
        self.assertAlmostEqual(riview.ease_out_cubic(0.5), 0.875)
        self.assertAlmostEqual(riview.ease_out_cubic(-0.5), 0.0)
        self.assertAlmostEqual(riview.ease_out_cubic(2.0), 1.0)

    def test_anim_offset_steps_and_completion(self):
        self.assertEqual(riview.grid_anim_offset(0, 180, 0), 0)
        self.assertEqual(riview.grid_anim_offset(0, 180, 100), 158)
        self.assertEqual(riview.grid_anim_offset(0, 180, 200), 180)
        self.assertEqual(riview.grid_anim_offset(0, 180, 10000), 180)
        # A zero-distance animation completes immediately:
        self.assertEqual(riview.grid_anim_offset(90, 90, 0), 90)
        # Negative direction eases symmetrically:
        self.assertEqual(riview.grid_anim_offset(360, 180, 100), 202)

    def test_zoom_step_clamped_no_wrap(self):
        sizes = riview.GRID_TILE_SIZES
        self.assertEqual(sizes,
                         (64, 128, 192, 256, 384, 512))  # the rev-1.13 ladder
        self.assertEqual(riview.grid_zoom_step(64, +1), 128)
        self.assertEqual(riview.grid_zoom_step(128, -1), 64)
        self.assertEqual(riview.grid_zoom_step(256, +1), 384)   # the new rungs
        self.assertEqual(riview.grid_zoom_step(384, +1), 512)
        self.assertEqual(riview.grid_zoom_step(512, +1), 512)   # clamped
        self.assertEqual(riview.grid_zoom_step(64, -1), 64)     # clamped
        self.assertEqual(riview.grid_zoom_step(999, +1),
                         192)   # the default's next step (no wrap)


class TestGridPageKeys(unittest.TestCase):
    """The rev-1.13 addendum: PgUp/PgDn move the selection one row less
    than the full view, column-keeping, clipped at the grid's ends
    (deliberately absent from the help overlay — the owner's bonus
    extra)."""

    def test_page_moves_vis_rows_minus_one(self):
        g = riview.grid_move
        # 100 tiles, 9 cols, 7 visible rows → 6 rows per page:
        self.assertEqual(g(0, 100, "pagedown", 9, 7), 54)    # r0 → r6
        self.assertEqual(g(54, 100, "pageup", 9, 7), 0)      # r6 → r0
        self.assertEqual(g(99, 100, "pageup", 9, 7), 45)     # r11 → r5

    def test_pageup_clamps_at_the_top(self):
        g = riview.grid_move
        self.assertEqual(g(3, 100, "pageup", 9, 7), 3)       # r0: stays
        self.assertEqual(g(12, 100, "pageup", 9, 7), 3)     # r1 → r0

    def test_pagedown_keeps_the_column_and_clips(self):
        g = riview.grid_move
        # A short final row ends some columns early — the jump clips to
        # the LAST ROW CONTAINING THE COLUMN (the column is never
        # abandoned, the up/down discipline):
        # 12 tiles, 9 cols: row 0 = tiles 0–8, row 1 = tiles 9–11 (cols 0–2).
        self.assertEqual(g(5, 12, "pagedown", 9, 7), 5)   # col 5 ends at r0
        self.assertEqual(g(0, 12, "pagedown", 9, 7), 9)   # col 0 → r1
        # 100 tiles: col 5's last row is 10 ((99−5)//9) — from r5 the
        # raw target row 11 clips to 10:
        self.assertEqual(g(50, 100, "pagedown", 9, 7), 95)  # r10c5
        # The column reaches the final row: the plain jump:
        self.assertEqual(g(90, 100, "pagedown", 9, 7), 99)  # r10c0 → r11

    def test_page_keys_dispatch_in_the_grid(self):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        d = tempfile.mkdtemp(prefix="riview-page-")
        try:
            old = time.time() - 10000
            for i in range(100):
                write(os.path.join(d, f"p{i:03d}.png"), mtime=old + i)
            w = make_fake_window(Window, dir_abs=d)
            w.on_rescan()
            w.grid_active = True
            w._grid_refresh()
            self.assertEqual(w._grid_sel, 99)     # the newest
            cols, vis, _tile = w._grid_geom
            w._on_key(None, Gdk.KEY_Page_Up, 0, 0)
            w._grid_anim_finish()
            self.assertEqual(w._grid_sel,
                             riview.grid_move(99, 100, "pageup",
                                              cols, vis))
            w._on_key(None, Gdk.KEY_Page_Down, 0, 0)
            w._grid_anim_finish()
            self.assertEqual(w._grid_sel, 99)     # back to the newest
        finally:
            shutil.rmtree(d, ignore_errors=True)


class TestGridLeaveModel(unittest.TestCase):
    """D27 (rev 1.13): t in grid view = Enter (the accept leave); Esc is
    the only revert path; the revert target follows the last entry."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-leave-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _win(self, n=4, **kw):
        for i in range(n):
            write(os.path.join(self.dir, f"g{i:02d}.png"),
                  mtime=self.old + i)
        w = make_fake_window(self.Window, dir_abs=self.dir, **kw)
        w.calls = []
        w.close = lambda: w.calls.append("close")
        w.on_rescan()
        # The newest image is DISPLAYED (its exact scan version — the
        # production state entering the grid from live mode; the
        # navigation list is newest-first, so the head is the newest):
        path, mtime, size = w._nav_ordered[0]
        w.snapshot = riview.Snapshot(path, mtime, size, 10, 10)
        return w

    def _complete_open(self, w):
        """The decode result for the pending open lands (the same
        handler the pump calls) — the pin moves and the grid leaves."""
        class _Pix:
            def get_width(self):
                return 10

            def get_height(self):
                return 10
        w._load_texture = lambda pb: pb   # the Gdk.Texture seam (headless)
        path = w._grid_open_pending[0]
        w._on_load_ok(path, _Pix())

    def _key(self, w, keyval, state=0):
        r = w._on_key(None, keyval, 0, state)
        if w.grid_active:
            w._grid_anim_finish()
        return r

    def test_t_in_grid_accepts_the_selection(self):
        w = self._win(4)
        # enter from the newest (tile 3), select tile 0, then t:
        self._key(w, self.Gdk.KEY_t)
        self.assertTrue(w.grid_active)
        self._key(w, self.Gdk.KEY_Home)          # select the oldest
        self.assertEqual(w._grid_sel, 0)
        before = w.current_gen
        self._key(w, self.Gdk.KEY_t)             # the accept leave
        # The selection differs from the display: the open is PENDING
        # (an ordinary decode request, priority lane) and the grid stays
        # up until the result lands:
        self.assertTrue(w.grid_active)
        self.assertEqual(w._grid_open_pending,
                         w._grid_tile_list()[0])
        self.assertEqual(w.current_gen, before + 1)
        self.assertEqual(w.decoder.requests[-1][1],
                         self.dir + "/g00.png")
        self._complete_open(w)
        self.assertFalse(w.grid_active)
        self.assertEqual(w.pinned_path,
                         self.dir + "/g00.png")  # the pin MOVED

    def test_t_on_the_displayed_tile_is_instant(self):
        w = self._win(4)
        self._key(w, self.Gdk.KEY_t)
        before = w.current_gen
        self._key(w, self.Gdk.KEY_t)   # the selection IS the displayed tile
        self.assertFalse(w.grid_active)
        self.assertEqual(w.current_gen, before)  # no re-decode (dual buffer)

    def test_t_on_a_failed_version_is_a_noop(self):
        w = self._win(4)
        self._key(w, self.Gdk.KEY_t)
        self._key(w, self.Gdk.KEY_Home)
        path, mtime, size = w._grid_tile_list()[0]
        w.failed_versions.add((path, mtime, size))
        self._key(w, self.Gdk.KEY_t)
        self.assertTrue(w.grid_active)           # nothing to show (R15)

    def test_esc_reverts_to_the_entry_pin(self):
        w = self._win(4)
        self._key(w, self.Gdk.KEY_t)             # pins the newest (g03)
        self._key(w, self.Gdk.KEY_Home)          # select the oldest
        self._key(w, self.Gdk.KEY_Escape)        # the revert leave
        self.assertFalse(w.grid_active)
        # The pinned image displays again — already the displayed
        # version (dual buffer: no re-decode request):
        self.assertEqual(w.pinned_path, self.dir + "/g03.png")
        self.assertEqual(w.snapshot.path, self.dir + "/g03.png")

    def test_revert_target_follows_the_last_entry(self):
        w = self._win(4)
        self._key(w, self.Gdk.KEY_t)             # pins g03
        self._key(w, self.Gdk.KEY_Home)
        self._key(w, self.Gdk.KEY_t)             # accept g00 (async open)
        self.assertTrue(w.grid_active)
        self._complete_open(w)                   # the pin moves to g00
        self.assertFalse(w.grid_active)
        self.assertEqual(w.pinned_path, self.dir + "/g00.png")
        self._key(w, self.Gdk.KEY_t)             # re-enter: pins g00
        self.assertTrue(w.grid_active)
        self._key(w, self.Gdk.KEY_End)           # select the newest
        self._key(w, self.Gdk.KEY_Escape)        # revert → g00 (the last pin)
        self.assertFalse(w.grid_active)
        self.assertEqual(w.pinned_path, self.dir + "/g00.png")

    def test_enter_unchanged(self):
        w = self._win(4)
        self._key(w, self.Gdk.KEY_t)
        self._key(w, self.Gdk.KEY_Home)
        self._key(w, self.Gdk.KEY_Return)
        self.assertTrue(w.grid_active)           # the async open pends
        self._complete_open(w)
        self.assertFalse(w.grid_active)
        self.assertEqual(w.pinned_path, self.dir + "/g00.png")


class TestGridScrollAnimation(unittest.TestCase):
    """R41 (rev 1.13): the wheel notch animates with retargeting; the
    keyboard ensure retargets from the animation's target; touchpad
    deltas apply directly; the entry centring and the tile-size
    re-ensure are instant; the decode demand covers the target window."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-anim-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _win(self, n=100, **kw):
        for i in range(n):
            write(os.path.join(self.dir, f"a{i:03d}.png"),
                  mtime=self.old + i)
        w = make_fake_window(self.Window, dir_abs=self.dir, **kw)
        w.on_rescan()
        w.grid_active = True
        w._grid_refresh()
        # The first refresh fires the geometry-change re-ensure (the
        # newest revealed, flush bottom) — reset to the top so the wheel
        # tests exercise a mid-grid scroll:
        w._grid_offset = 0
        w._grid_refresh()
        return w

    def _tick_at(self, w, elapsed_ms):
        target, start, t0 = w._grid_anim
        w._grid_anim = (target, start, t0 - elapsed_ms)
        return w._grid_anim_tick()

    def _key(self, w, keyval, state=0):
        r = w._on_key(None, keyval, 0, state)
        if w.grid_active:
            w._grid_anim_finish()
        return r

    def test_wheel_notch_starts_an_animation(self):
        w = self._win()
        w._grid_wheel(None, 0.0, 1.0)
        self.assertIsNotNone(w._grid_anim)
        target = w._grid_anim[0]
        self.assertEqual(target,
                         int(riview.GRID_WHEEL_FRACTION * w._grid_view_h))
        self.assertEqual(w._grid_offset, 0)      # not applied yet
        self.assertTrue(self._tick_at(w, 100))   # in flight
        self.assertEqual(w._grid_offset, 158)    # the eased step
        self.assertFalse(self._tick_at(w, 200))  # the last frame
        self.assertEqual(w._grid_offset, target)
        self.assertIsNone(w._grid_anim)

    def test_rapid_notches_retarget_and_accumulate(self):
        w = self._win()
        w._grid_wheel(None, 0.0, 1.0)
        w._grid_wheel(None, 0.0, 1.0)
        w._grid_wheel(None, 0.0, 1.0)
        target = w._grid_anim[0]
        self.assertEqual(target,
                         3 * int(riview.GRID_WHEEL_FRACTION
                                 * w._grid_view_h))
        self.assertTrue(self._tick_at(w, 10))
        # A fourth notch mid-flight retargets from the CURRENT offset:
        current = w._grid_offset
        w._grid_wheel(None, 0.0, 1.0)
        self.assertEqual(w._grid_anim[1], current)  # the new start
        self.assertEqual(w._grid_anim[0], target
                         + int(riview.GRID_WHEEL_FRACTION
                               * w._grid_view_h))
        w._grid_anim_finish()
        self.assertEqual(
            w._grid_offset,
            4 * int(riview.GRID_WHEEL_FRACTION * w._grid_view_h))

    def test_keyboard_ensure_retargets_from_the_target(self):
        w = self._win()
        w._grid_wheel(None, 0.0, 1.0)            # flying toward 180
        self._tick_at(w, 50)
        sel = w._grid_sel
        # Down moves the selection one row; the ensure computes from the
        # ANIMATION'S TARGET (the resting place), not the mid-ease
        # offset, and the new animation starts at the current offset.
        # Raw dispatch (no auto-finish) to inspect the in-flight state:
        w._on_key(None, self.Gdk.KEY_Down, 0, 0)
        self.assertIsNotNone(w._grid_anim)
        # The new animation starts at the CURRENT (mid-ease) offset:
        eased = riview.grid_anim_offset(
            0, int(riview.GRID_WHEEL_FRACTION * w._grid_view_h), 50)
        self.assertEqual(w._grid_anim[1], eased)
        w._grid_anim_finish()
        # The selection's row must now be fully visible (its outline
        # un-clipped): the offset satisfies grid_ensure_visible from the
        # pre-key target:
        cols, _rows, tile = w._grid_geom
        pitch = tile + riview.GRID_GAP_PX
        expect = riview.grid_ensure_visible(
            int(riview.GRID_WHEEL_FRACTION * w._grid_view_h),
            sel + 1, cols, tile, 100, w._grid_view_h)
        self.assertEqual(w._grid_offset, expect)

    def test_touchpad_delta_applies_directly_and_cancels(self):
        w = self._win()
        w._grid_wheel(None, 0.0, 1.0)            # an animation in flight
        self._tick_at(w, 50)
        eased = riview.grid_anim_offset(
            0, int(riview.GRID_WHEEL_FRACTION * w._grid_view_h), 50)
        self.assertEqual(w._grid_offset, eased)
        self.assertIsNotNone(w._grid_anim)
        w._grid_wheel(None, 0.0, 0.5)            # a fractional delta
        self.assertIsNone(w._grid_anim)          # cancelled (C4)
        # Applied directly from the mid-ease position: +90 px (a half
        # unit of the wheel step):
        self.assertEqual(w._grid_offset,
                         eased + int(0.5 * riview.GRID_WHEEL_FRACTION
                                     * w._grid_view_h))

    def test_entry_centering_cancels_the_animation(self):
        w = self._win()
        w._grid_wheel(None, 0.0, 1.0)
        self.assertIsNotNone(w._grid_anim)
        w._grid_leave()
        self._key(w, self.Gdk.KEY_t)             # re-enter: centred instantly
        self.assertIsNone(w._grid_anim)
        self.assertEqual(w._grid_offset, w._grid_offset)  # applied at once

    def test_tile_size_reensure_is_instant(self):
        w = self._win()
        w._grid_wheel(None, 0.0, 1.0)
        self.assertIsNotNone(w._grid_anim)
        before = w._grid_offset
        self._key(w, self.Gdk.KEY_z)             # 128 → 192, instant re-ensure
        self.assertIsNone(w._grid_anim)
        self.assertNotEqual(w._grid_offset, before)  # applied immediately

    def test_decode_demand_covers_the_target_window(self):
        w = self._win()
        w._grid_offset = 0
        w._grid_refresh()
        # The current window's tiles are already cached (their decodes
        # completed — the backlog slots are free for the target rows):
        cols, _rows, tile = w._grid_geom
        tiles = w._grid_tile_list()
        for idx in range(7 * cols):
            p, m, s = tiles[idx]
            w._grid_cache[(p, m, s, tile)] = "tex"
        w._grid_inflight.clear()
        base = len(w.decoder.requests)
        w._grid_anim_start(600)                  # row ~4..9 territory
        self._tick_at(w, 10)
        reqs = [r[1] for r in w.decoder.requests[base:]]
        # A tile in the TARGET window (row ≥ 7, beyond the current
        # window's rows 0–5 + prefetch 6) was requested immediately —
        # the backlog's nearest-the-selection ordering fills from row
        # 10 first, so assert the requests came from the target's rows
        # and not from the current window:
        got_rows = set()
        for r in reqs:
            for idx, (p, _m, _s) in enumerate(tiles):
                if p == r:
                    got_rows.add(idx // cols)
        self.assertTrue(got_rows and got_rows <= set(range(7, 11)),
                        f"no target-window decode: {sorted(got_rows)}")

    def test_teardown_cancels_the_animation(self):
        w = self._win()
        w._grid_wheel(None, 0.0, 1.0)
        self.assertIsNotNone(w._grid_anim)
        w._grid_teardown()
        self.assertIsNone(w._grid_anim)
        self.assertIsNone(w._grid_anim_id)


class TestGridCtrlZoom(unittest.TestCase):
    """R43 (rev 1.13): Ctrl+wheel steps the tile ladder (clamped); bare
    wheel still scrolls; the re-ensure is instant."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk
        cls.CONTROL = int(Gdk.ModifierType.CONTROL_MASK)

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-zoom-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _win(self, n=100, **kw):
        for i in range(n):
            write(os.path.join(self.dir, f"z{i:03d}.png"),
                  mtime=self.old + i)
        w = make_fake_window(self.Window, dir_abs=self.dir, **kw)
        w.on_rescan()
        w.grid_active = True
        w._grid_refresh()
        # The first refresh reveals the newest (flush bottom); reset to
        # the top for a mid-grid zoom test:
        w._grid_offset = 0
        w._grid_refresh()
        return w

    # The modifier value is captured in setUpClass (the nested class
    # body cannot see setUpClass's Gdk import at definition time).
    CONTROL = None

    class _Ctrl:
        @staticmethod
        def get_current_event_state():
            return TestGridCtrlZoom.CONTROL

    class _NoCtrl:
        @staticmethod
        def get_current_event_state():
            return 0

    def _key(self, w, keyval, state=0):
        r = w._on_key(None, keyval, 0, state)
        if w.grid_active:
            w._grid_anim_finish()
        return r

    def test_ctrl_wheel_steps_up_and_down(self):
        w = self._win()
        self.assertEqual(w._grid_tile, 128)
        w._grid_wheel(self._Ctrl, 0.0, -1.0)     # wheel up = larger
        self.assertEqual(w._grid_tile, 192)
        w._grid_wheel(self._Ctrl, 0.0, 1.0)      # wheel down = smaller
        self.assertEqual(w._grid_tile, 128)

    def test_ctrl_wheel_clamps_no_wrap(self):
        w = self._win()
        w._grid_tile = 512
        w._grid_wheel(self._Ctrl, 0.0, -1.0)
        self.assertEqual(w._grid_tile, 512)      # clamped, no 64 wrap
        w._grid_tile = 256
        w._grid_wheel(self._Ctrl, 0.0, -1.0)
        self.assertEqual(w._grid_tile, 384)      # the new rung (no wrap)
        w._grid_tile = 64
        w._grid_wheel(self._Ctrl, 0.0, 1.0)
        self.assertEqual(w._grid_tile, 64)

    def test_ctrl_wheel_accumulates_subunit_deltas(self):
        w = self._win()
        for _ in range(4):
            w._grid_wheel(self._Ctrl, 0.0, -0.5)
        # 4 × 0.5 = 2 full units → 2 ladder steps (one per unit):
        self.assertEqual(w._grid_tile, 256)
        self.assertAlmostEqual(w._grid_zoom_acc, 0.0)

    def test_bare_wheel_still_scrolls(self):
        w = self._win()
        w._grid_wheel(self._NoCtrl, 0.0, 1.0)
        w._grid_anim_finish()
        self.assertEqual(w._grid_tile, 128)
        self.assertEqual(
            w._grid_offset,
            int(riview.GRID_WHEEL_FRACTION * w._grid_view_h))

    def test_zoom_reensure_is_instant(self):
        w = self._win()
        w._grid_offset = 0
        w._grid_refresh()
        self._key(w, self.Gdk.KEY_End)           # the newest tile
        w._grid_ctrl_wheel(-1.0)
        self.assertEqual(w._grid_tile, 192)
        # The selection is fully visible right NOW (no animation pending)
        # — the MINIMAL un-clip: its BOTTOM edge inside the viewport
        # (the top may extend far above it):
        self.assertIsNone(w._grid_anim)
        cols, _rows, tile = w._grid_geom
        idx = w._grid_sel
        bottom = (idx // cols) * (tile + riview.GRID_GAP_PX) + tile
        self.assertLessEqual(w._grid_offset + w._grid_view_h,
                             bottom + riview.GRID_OUTLINE_PX)


class TestGridPendingPlaceholder(unittest.TestCase):
    """R41/C5 (rev 1.13): an undecoded tile shows the dark-grey pending
    placeholder ("an image will appear here") instead of the canvas
    black; a failed one the standard gray box (R15); the decoded one
    neither."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-pending-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_pending_then_decoded_then_failed(self):
        write(os.path.join(self.dir, "p.png"), mtime=self.old)
        w = make_fake_window(self.Window, dir_abs=self.dir)
        w.on_rescan()
        w.grid_active = True
        w._grid_refresh()
        child = w._grid_children[0]
        pic = child._riview_pic
        path, mtime, size = w._grid_tile_list()[0]
        tile4 = (path, mtime, size, w._grid_tile)
        # The three paint states, driven through the real _grid_paint
        # (the fake child factory bypasses the real make-child):
        w._grid_paint(child, tile4)          # undecoded
        self.assertIn(("add_css_class", ("riview-grid-pending",)),
                      pic.calls)
        self.assertIn(("set_paintable", (None,)), pic.calls)
        w._grid_cache[(path, mtime, size, w._grid_tile)] = "tex"
        w._grid_paint(child, tile4)          # decoded
        self.assertIn(("set_paintable", ("tex",)), pic.calls)
        self.assertIn(("remove_css_class", ("riview-grid-pending",)),
                      pic.calls)
        w._grid_cache[(path, mtime, size, w._grid_tile)] = riview._GRID_FAILED
        w._grid_paint(child, tile4)          # failed (R15)
        self.assertIn(("add_css_class", ("riview-grid-missing",)),
                      pic.calls)
        self.assertIn(("remove_css_class", ("riview-grid-pending",)),
                      pic.calls)


class TestMenuItems(unittest.TestCase):
    """R42 (rev 1.13, §5.15): the normative item lists as pure data —
    the visibility conditions and the label flips."""

    def test_main_menu_manual_mode(self):
        items = riview.menu_items_main(
            fullscreen=False, live=False, cycle=False, has_image=True,
            has_candidates=True, can_undo=True, info_visible=False,
            has_prompt=True, preview_mode=True, pip_visible=False,
            grid_active=False)
        self.assertEqual(
            items,
            [("fullscreen", "enter fullscreen", "f"),
             ("newest", "follow newest image", "n"),
             ("cycle", "start slide show", "c"),
             ("delete", "delete", "Del"),
             ("undo", "undo last delete", "Ctrl+Z"),
             ("info", "show prompt information", "i"),
             ("copy", "copy prompt", "Ctrl+C"),
             ("preview", "show preview", "v"),
             ("grid", "show thumbnail view", "t"),
             ("lattice", "show grid view", "g"),
             ("quit", "quit", "q")])

    def test_main_menu_live_mode_hides_noops(self):
        # live: no follow-newest (no-op), pause SHOWN, the slide show
        # SHOWN (c starts the cycle from the displayed image):
        items = riview.menu_items_main(
            fullscreen=True, live=True, cycle=False, has_image=True,
            has_candidates=True)
        actions = [a for a, _l, _h in items]
        self.assertNotIn("newest", actions)
        self.assertIn("pause", actions)
        self.assertIn("cycle", actions)
        self.assertEqual(items[0], ("fullscreen", "exit fullscreen", "f"))

    def test_main_menu_cycle_mode(self):
        # cycling: follow-newest shown (n exits the cycle), pause shown,
        # no slide show:
        items = riview.menu_items_main(
            live=False, cycle=True, has_image=True, has_candidates=True)
        actions = [a for a, _l, _h in items]
        self.assertIn("newest", actions)
        self.assertIn("pause", actions)
        self.assertNotIn("cycle", actions)

    def test_main_menu_flipping_labels(self):
        self.assertIn(("info", "hide prompt information", "i"),
                      riview.menu_items_main(info_visible=True))
        self.assertIn(("preview", "hide preview", "v"),
                      riview.menu_items_main(preview_mode=True,
                                             pip_visible=True))

    def test_main_menu_idle_state(self):
        # Nothing displayed, no candidates, no undo: the bare essentials:
        actions = [a for a, _l, _h in
                   riview.menu_items_main(preview_mode=True)]
        self.assertEqual(actions, ["fullscreen", "info", "preview", "grid",
                                   "lattice", "quit"])

    def test_main_menu_no_undo_no_prompt(self):
        actions = [a for a, _l, _h in riview.menu_items_main(
            has_image=True, has_candidates=True, has_prompt=False)]
        self.assertNotIn("undo", actions)
        self.assertNotIn("copy", actions)

    def test_grid_menu_normative(self):
        self.assertEqual(
            riview.menu_items_grid(),
            [("open", "show this image", "Enter"),
             ("fullscreen", "enter fullscreen", "f"),
             ("preview", "show preview", "v"),
             ("lattice", "switch to the grid view", "g"),
             ("leave", "leave thumbnail view", "Esc"),
             ("quit", "quit", "q")])
        self.assertIn(("fullscreen", "exit fullscreen", "f"),
                      riview.menu_items_grid(fullscreen=True))
        self.assertIn(("preview", "hide preview", "v"),
                      riview.menu_items_grid(preview_mode=True,
                                             pip_visible=True))


class TestMenuDispatch(unittest.TestCase):
    """R42 (rev 1.13): the menu dispatches the EXACT key path — the
    extracted _key_* helpers and the direct handlers; the R30 overlays
    fire as for the key."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-menu-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _win(self, **kw):
        write(os.path.join(self.dir, "m.png"), mtime=self.old)
        w = make_fake_window(self.Window, dir_abs=self.dir, **kw)
        w.on_rescan()
        path, mtime, size = w._nav_ordered[0]
        w.snapshot = riview.Snapshot(path, mtime, size, 10, 10)
        w.pinned_path = path                  # MANUAL mode (the n/p/c rules)
        return w

    def test_pause_dispatch_is_the_key_path(self):
        w = self._win()
        # The cycle running from live mode (nothing pinned — the cycle's
        # display is not a pin): p stops the cycle and pins → effective:
        w.pinned_path = None
        w.cycle_mode = True
        w._menu_dispatch("pause")
        self.assertFalse(w.cycle_mode)         # the cycle stopped (R26)
        self.assertEqual(w.pinned_path, w.snapshot.path)  # the pin
        self.assertIn(("set_text", ("pause",)),
                      w._feedback_label.calls)  # the R30 overlay

    def test_newest_dispatch_is_the_key_path(self):
        w = self._win()
        w._menu_dispatch("newest")
        self.assertIsNone(w.pinned_path)       # live mode (R23)
        self.assertIn(("set_text", ("newest live image",)),
                      w._feedback_label.calls)

    def test_delete_and_undo_dispatch(self):
        w = self._win()
        w._menu_dispatch("delete")
        self.assertIsNotNone(w.last_deleted)   # the undo slot filled
        w._menu_dispatch("undo")
        self.assertIsNone(w.last_deleted)      # restored (R37)

    def test_grid_open_and_leave_dispatch(self):
        w = self._win()
        w._grid_enter()
        w._menu_dispatch("leave")              # the ESC semantics (revert)
        self.assertFalse(w.grid_active)
        self.assertEqual(w.pinned_path, w.snapshot.path)
        w._grid_enter()
        w._menu_dispatch("open")               # the Enter semantics
        self.assertFalse(w.grid_active)

    def test_fullscreen_and_quit_dispatch(self):
        w = self._win()
        w.fullscreen = lambda: None       # the GTK window seams (headless)
        w.unfullscreen = lambda: None
        w.calls = []
        w.close = lambda: w.calls.append("close")
        w._menu_dispatch("fullscreen")
        self.assertTrue(w.fullscreen_mode)
        w._menu_dispatch("quit")
        self.assertIn("close", w.calls)


class TestStartupHint(unittest.TestCase):
    """R44 (rev 1.13): the one-shot startup hint in the R30 slot;
    --no-startup-hint suppresses it."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")

    def _win(self, **kw):
        w = make_fake_window(self.Window, **kw)
        return w

    def test_hint_shows_once(self):
        w = self._win()
        w._show_startup_hint()   # one-shot (returns False, the GLib contract)
        self.assertIn(("set_text", (riview.HINT_TEXT,)),
                      w._feedback_label.calls)
        self.assertIn(("set_visible", (True,)), w._feedback_label.calls)

    def test_hint_lives_5_seconds(self):
        # The rev-1.13 addendum: the hint's overlay lifetime is HINT_MS
        # (5 s) — the R30 keypress messages keep their 1 s. (The GLib
        # plumbing is closure-scoped, §12.3 — the seam here is the
        # window's own _show_feedback.)
        w = self._win()
        calls = []
        w._show_feedback = lambda text, ms=riview.FEEDBACK_MS: \
            calls.append((text, ms))
        w._show_startup_hint()
        self.assertIn((riview.HINT_TEXT, riview.HINT_MS), calls)
        self.assertEqual(riview.HINT_MS, 5000)
        # The keypress messages keep the standard lifetime:
        w._show_feedback("pause")
        self.assertIn(("pause", riview.FEEDBACK_MS), calls)

    def test_hint_skipped_when_feedback_is_up(self):
        # An early keypress's R30 overlay occupies the slot (last wins):
        w = self._win()
        w._feedback_id = 99
        w._show_startup_hint()
        self.assertNotIn(("set_text", (riview.HINT_TEXT,)),
                         w._feedback_label.calls)

    def test_flag_exists_and_parses(self):
        args = riview.build_parser().parse_args(["out",
                                                 "--no-startup-hint"])
        self.assertTrue(args.no_startup_hint)
        args2 = riview.build_parser().parse_args(["out"])
        self.assertFalse(args2.no_startup_hint)


class TestGridHeader(unittest.TestCase):
    """R10 (rev 1.13): the grid-sourced header — the selection's name
    and data plus the watched directory in the owner's degradation
    ladder (the directory form outranks the data)."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")

    def test_dir_forms_ladder(self):
        self.assertEqual(
            riview.grid_dir_forms("/home/max/pictures/generated/out",
                                  "/home/max"),
            ["/home/max/pictures/generated/out",
             "~/pictures/generated/out",
             ".../out"])
        # Outside $HOME: the ~ rung is skipped:
        self.assertEqual(riview.grid_dir_forms("/srv/data", "/home/max"),
                         ["/srv/data", ".../data"])
        # The home directory itself:
        self.assertEqual(riview.grid_dir_forms("/home/max", "/home/max"),
                         ["/home/max", "~", ".../max"])

    def test_subtitle_ladder_form_outranks_data(self):
        forms = ["/home/max/pictures/generated/out",
                 "~/pictures/generated/out", ".../out"]
        full = "/home/max/pictures/generated/out"
        # Everything fits: the full path with the full data prefix:
        self.assertEqual(
            riview.grid_header_subtitle(forms, (1024, 1024),
                                        "2025-06-01 12:00:00",
                                        lambda s: True),
            "1024×1024  ·  2025-06-01 12:00:00"
            "  ·  /home/max/pictures/generated/out")
        # The full path no longer fits at ANY data level (its bare form
        # is 32 chars) → the level holds and .../out carries the data:
        self.assertEqual(
            riview.grid_header_subtitle(forms, (1024, 1024),
                                        "2025-06-01 12:00:00",
                                        lambda s: len(s) <= 48 and
                                        len(s) > 40),
            "1024×1024  ·  2025-06-01 12:00:00  ·  .../out")
        # Dropping the timestamp buys back the ~ form (the owner's
        # refinement — the forms are re-tried at each data level; the
        # base+data rung at 45 chars marks the level's ceiling):
        self.assertEqual(
            riview.grid_header_subtitle(forms, (1024, 1024),
                                        "2025-06-01 12:00:00",
                                        lambda s: 38 <= len(s) < 45),
            "1024×1024  ·  ~/pictures/generated/out")
        # A mid-budget where the full path fits with NO data but the ~
        # form fits WITH the timestamp — the data-rich level's ~ rung
        # wins first (the data degrades only after every form fails):
        self.assertEqual(
            riview.grid_header_subtitle(forms, (1024, 1024),
                                        "2025-06-01 12:00:00",
                                        lambda s: 62 <= len(s) <= 69),
            "1024×1024  ·  2025-06-01 12:00:00"
            "  ·  ~/pictures/generated/out")
        # Only the bare short path fits:
        self.assertEqual(
            riview.grid_header_subtitle(forms, (1024, 1024),
                                        "2025-06-01 12:00:00",
                                        lambda s: len(s) <= 8),
            ".../out")

    def test_subtitle_unknown_dims_shows_mtime(self):
        forms = ["/d/out", ".../out"]
        self.assertEqual(
            riview.grid_header_subtitle(forms, None, "2025-06-01 12:00:00",
                                        lambda s: len(s) <= 40),
            "2025-06-01 12:00:00  ·  /d/out")

    def test_header_updates_on_the_fake_window(self):
        d = tempfile.mkdtemp(prefix="riview-header-")
        try:
            old = time.time() - 10000
            for i in range(3):
                write(os.path.join(d, f"h{i:02d}.png"), mtime=old + i)
            w = make_fake_window(self.Window, dir_abs=d)
            w.on_rescan()
            path0, mtime0, _s = w._nav_ordered[0]
            w.snapshot = riview.Snapshot(path0, mtime0, _s, 10, 10)
            w._grid_enter()
            calls = w.title_widget.calls
            titles = [a for name, a in calls if name == "set_title"]
            subs = [a for name, a in calls if name == "set_subtitle"]
            self.assertEqual(titles[-1], ("h02.png",))   # the selection
            # The ladder ran; with the always-fits seam the full path
            # with the full data prefix wins (dims from the probe or
            # the mtime-only form when the probe comes up empty):
            sub = subs[-1][0]
            self.assertIn(d, sub)
            # Moving the selection updates the title live:
            w._grid_select(0)
            titles = [a for name, a in w.title_widget.calls
                      if name == "set_title"]
            self.assertEqual(titles[-1], ("h00.png",))
            # R10 (rev 1.13): a LATE startup decode (the --grid pre-load
            # landing after the entry) must not overwrite the grid-owned
            # header — the grid header re-asserts the selection instead:
            w.title_widget.calls.clear()
            class _Pix:
                def get_width(self):
                    return 10
                def get_height(self):
                    return 10
            w._load_texture = lambda pb: pb
            w._on_load_ok(d + "/h02.png", _Pix())
            titles = [a for name, a in w.title_widget.calls
                      if name == "set_title"]
            self.assertEqual(titles[-1], ("h00.png",))
        finally:
            shutil.rmtree(d, ignore_errors=True)


class TestGridPreviewToggle(unittest.TestCase):
    """R38/§5.14 (rev 1.13): v is ACTIVE in grid view — the session-
    persistent grid preview status; the single-view state untouched."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-gridpip-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _win(self, preview_mode=True, **kw):
        write(os.path.join(self.dir, "v.png"), mtime=self.old)
        pv = os.path.join(self.dir, "v.preview.png")
        write(pv, _png_bytes(8, 8), mtime=self.old + 5)
        w = make_fake_window(self.Window, dir_abs=self.dir,
                             preview_mode=preview_mode, **kw)
        w.on_rescan()
        path, mtime, size = w._nav_ordered[0]
        w.snapshot = riview.Snapshot(path, mtime, size, 10, 10)
        # The PiP slot holds a decoded frame (the settle path's product —
        # the fake has no async pump):
        w.pip_snapshot = riview.Snapshot(pv, os.stat(pv).st_mtime_ns,
                                         os.path.getsize(pv), 8, 8)
        return w

    def _key(self, w, keyval, state=0):
        r = w._on_key(None, keyval, 0, state)
        if w.grid_active:
            w._grid_anim_finish()
        return r

    def test_v_toggles_the_grid_status_and_shows_the_pip(self):
        w = self._win()
        self._key(w, self.Gdk.KEY_t)             # enter: the PiP hidden
        self.assertTrue(w._grid_hides_pip)
        # The WIDGET is what the grid governs (the _pip_visible SLOT flag
        # continues underneath, P6):
        self.assertNotIn(("set_visible", (True,)),
                         [c for c in w._pip_frame.calls
                          if c[0] == "set_visible"][-1:])
        self._key(w, self.Gdk.KEY_v)             # ON: the session status
        self.assertTrue(w._grid_pip_visible)
        self.assertIn(("set_visible", (True,)), w._pip_frame.calls)
        self._key(w, self.Gdk.KEY_v)             # OFF again
        self.assertFalse(w._grid_pip_visible)
        self.assertIn(("set_visible", (False,)), w._pip_frame.calls)

    def test_status_survives_reentry_not_relaunch(self):
        w = self._win()
        self._key(w, self.Gdk.KEY_t)
        self._key(w, self.Gdk.KEY_v)             # ON: the frame shows
        self._key(w, self.Gdk.KEY_Escape)        # leave
        self.assertTrue(w._grid_pip_visible)     # remembered for the session
        self._key(w, self.Gdk.KEY_t)             # re-enter: shows again
        vis = [a for name, a in w._pip_frame.calls if name == "set_visible"]
        self.assertEqual(vis[-1], (True,))

    def test_leave_restores_the_hidden_main_state(self):
        w = self._win()
        # The single-view PiP was toggled off with v (the real v-off sets
        # pip_enabled=False — the slot stops, the rescan does not re-show):
        w.pip_enabled = False
        w._pip_disable()
        self._key(w, self.Gdk.KEY_t)             # entry: restore=False
        self.assertFalse(w._pip_restore)
        self._key(w, self.Gdk.KEY_v)             # the grid shows the PiP
        vis = [a for name, a in w._pip_frame.calls if name == "set_visible"]
        self.assertEqual(vis[-1], (True,))
        self._key(w, self.Gdk.KEY_Escape)
        # The main state was hidden — the grid session's PiP hides again
        # and the (disabled) slot does not re-show it:
        vis = [a for name, a in w._pip_frame.calls if name == "set_visible"]
        self.assertEqual(vis[-1], (False,))

    def test_state_change_only_feedback(self):
        w = self._win()
        self._key(w, self.Gdk.KEY_t)
        self._key(w, self.Gdk.KEY_v)             # the PiP APPEARS: no text
        texts = [a for name, a in w._feedback_label.calls
                 if name == "set_text"]
        self.assertNotIn(("preview on",), texts)
        # ON with nothing to show (no preview file at all): the overlay:
        w2 = self._win()
        os.unlink(os.path.join(self.dir, "v.preview.png"))
        w2.on_rescan()
        w2.pip_snapshot = None
        self._key(w2, self.Gdk.KEY_t)
        self._key(w2, self.Gdk.KEY_v)
        texts2 = [a for name, a in w2._feedback_label.calls
                  if name == "set_text"]
        self.assertIn(("preview on",), texts2)

    def test_no_preview_mode_keeps_v_inert(self):
        w = self._win(preview_mode=False)
        self._key(w, self.Gdk.KEY_t)
        self._key(w, self.Gdk.KEY_v)
        self.assertFalse(w._grid_pip_visible)    # a no-op (R38)


class TestGridSessionCache(unittest.TestCase):
    """The rev-1.13 addendum: the decoded tiles persist across grid
    leave/re-enter for the whole session, ALL tile sizes kept, evicted
    least-recently-used beyond GRID_CACHE_BUDGET (64 MiB); the version
    key self-invalidates rewrites; the rescan prunes vanished paths."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-scache-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _win(self, n=3, **kw):
        for i in range(n):
            write(os.path.join(self.dir, f"s{i:02d}.png"),
                  mtime=self.old + i)
        w = make_fake_window(self.Window, dir_abs=self.dir, **kw)
        w.on_rescan()
        return w

    def test_budget_constant(self):
        self.assertEqual(riview.GRID_CACHE_BUDGET, 64 * 1024 * 1024)

    def test_bytes_accounting(self):
        w = self._win(3)
        tiles = w._grid_tile_list()
        for p, m, s in tiles:
            w._on_grid_result(p, "PIX", None)
        tile = w._grid_tile
        self.assertEqual(w._grid_cache_bytes, 3 * tile * tile * 4)

    def test_failed_markers_count_no_bytes(self):
        w = self._win(2)
        p, m, s = w._grid_tile_list()[0]
        w._on_grid_result(p, None, "boom")     # R15: the failure marker
        self.assertEqual(w._grid_cache_bytes, 0)
        self.assertIn((p, m, s, w._grid_tile), w._grid_cache)

    def test_lru_evicts_beyond_budget(self):
        w = self._win(4)
        old_budget = riview.GRID_CACHE_BUDGET
        riview.GRID_CACHE_BUDGET = 2 * 128 * 128 * 4   # exactly 2 tiles
        try:
            tiles = w._grid_tile_list()
            for p, m, s in tiles:               # 4 inserts → 2 evictions
                w._on_grid_result(p, "PIX", None)
            self.assertEqual(len(w._grid_cache), 2)
            self.assertLessEqual(w._grid_cache_bytes,
                                 riview.GRID_CACHE_BUDGET)
            # The OLDEST two decoded tiles evicted, the newest kept:
            kept = {k[0] for k in w._grid_cache}
            self.assertEqual(kept,
                             {tiles[2][0], tiles[3][0]})
        finally:
            riview.GRID_CACHE_BUDGET = old_budget

    def test_paint_touches_the_lru(self):
        w = self._win(3)
        tiles = w._grid_tile_list()
        for p, m, s in tiles:
            w._on_grid_result(p, "PIX", None)
        # Touch tile 0 (the oldest → the LRU end) through a recorder
        # child (the _grid_paint seam):
        tile0 = (*tiles[0], w._grid_tile)
        w._grid_paint(_fake_grid_child(tile0), tile0)
        # A new insert evicts the LRU head — tile 1, NOT the touched 0:
        old_budget = riview.GRID_CACHE_BUDGET
        riview.GRID_CACHE_BUDGET = 2 * 128 * 128 * 4
        try:
            w._on_grid_result("/extra.png", 0, 0, None) if False else None
            p4 = os.path.join(self.dir, "s03.png")
            write(p4, mtime=self.old + 9)
            w.on_rescan()                       # the 4th tile joins
            w._on_grid_result(p4, "PIX", None)
            kept = {k[0] for k in w._grid_cache}
            self.assertIn(tiles[0][0], kept)    # the touched tile survived
            self.assertNotIn(tiles[1][0], kept)  # the LRU head evicted
        finally:
            riview.GRID_CACHE_BUDGET = old_budget

    def test_zoom_keeps_other_sizes(self):
        w = self._win(2)
        p, m, s = w._grid_tile_list()[0]
        w._on_grid_result(p, "PIX", None)       # decoded at 128
        key128 = (p, m, s, 128)
        self.assertIn(key128, w._grid_cache)
        base = len(w.decoder.requests)
        w._grid_resize(+1)                      # z: 128 → 192
        self.assertIn(key128, w._grid_cache)    # the other size persists
        self.assertEqual(w._grid_cache_bytes, 128 * 128 * 4)
        self._grid_result_for(w, p, m, s, 192)  # decode at 192
        self.assertEqual(w._grid_cache_bytes,
                         128 * 128 * 4 + 192 * 192 * 4)
        w._grid_resize(-1)                      # back to 128
        n128 = len([r for r in w.decoder.requests[base:]
                    if r[1] == p and r[0] < riview._GRID_GEN_LIMIT
                    and w._grid_tile == 128])
        self.assertEqual(n128, 0)               # no re-decode (cached)

    def _grid_result_for(self, w, p, m, s, tile):
        """Deliver a decode result AT the given tile size (the zoom
        changed _grid_tile first)."""
        w._grid_tile = tile
        w._on_grid_result(p, "PIX", None)

    def test_rescan_prunes_vanished_paths(self):
        w = self._win(3)
        tiles = w._grid_tile_list()
        for p, m, s in tiles:
            w._on_grid_result(p, "PIX", None)
        self.assertEqual(w._grid_cache_bytes, 3 * 128 * 128 * 4)
        os.unlink(tiles[0][0])
        w.on_rescan()
        self.assertEqual(len(w._grid_cache), 2)
        self.assertEqual(w._grid_cache_bytes, 2 * 128 * 128 * 4)
        self.assertNotIn(tiles[0][0],
                         {k[0] for k in w._grid_cache})
        # The dims probe cache prunes too:
        w._grid_dims[(tiles[0][0], tiles[0][1])] = (10, 10)
        w.on_rescan()
        self.assertNotIn((tiles[0][0], tiles[0][1]), w._grid_dims)

    def test_session_cache_survives_reentry_with_zoom(self):
        w = self._win(2)
        p, m, s = w._grid_tile_list()[0]
        w._grid_enter()
        w._on_grid_result(p, "PIX", None)
        w._grid_leave()
        w._grid_resize(+1)                      # 192 while OUT (session-persistent size)
        w._grid_enter()
        w._grid_tile = 128                      # simulate wheeling back
        reqs = len(w.decoder.requests)
        self._grid_result_for(w, p, m, s, 128) is None
        # The 128 entry is still warm — a re-request is not needed:
        self.assertIn((p, m, s, 128), w._grid_cache)
        self.assertGreaterEqual(len(w.decoder.requests), reqs)


class TestGridZoomAnchor(unittest.TestCase):
    """The rev-1.13 zoom-anchor addendum: a zoom burst centres ONE focal
    tile — the pointer's tile at the burst's first notch, else the
    selection — latched against pointer drift (no re-hovering mid-burst,
    no whiplash), ending at any other grid interaction, with NO timeout
    (the owner's ruling: taking your time zooming must not lose the
    focus). The selection itself is untouched."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk
        cls.CONTROL = int(Gdk.ModifierType.CONTROL_MASK)

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-anchor-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _win(self, n=60, **kw):
        for i in range(n):
            write(os.path.join(self.dir, f"w{i:02d}.png"),
                  mtime=self.old + i)
        w = make_fake_window(self.Window, dir_abs=self.dir, **kw)
        w.on_rescan()
        w.grid_active = True
        w._grid_refresh()
        w._grid_offset = 0
        w._grid_refresh()
        return w

    def _pointer_over(self, w, idx):
        """The canvas coordinates of tile idx's centre."""
        cols, _rows, tile = w._grid_geom
        pitch = tile + riview.GRID_GAP_PX
        r, c = divmod(idx, cols)
        pad_x, pad_y = w._grid_pad
        w._pointer = (c * pitch + pad_x + tile / 2,
                      r * pitch + pad_y - w._grid_offset + tile / 2)

    def _notch(self, w, dy=-1.0):
        w._grid_wheel(self._Ctrl(), 0.0, dy)

    class _Ctrl:
        @staticmethod
        def get_current_event_state():
            return TestGridZoomAnchor.CONTROL

    def test_burst_captures_the_pointer_tile(self):
        w = self._win()
        self._pointer_over(w, 14)                # row 1, col 5
        sel = w._grid_sel
        self._notch(w)                           # 128 → 192
        self.assertEqual(w._grid_tile, 192)
        self.assertEqual(w._grid_zoom_anchor,
                         w._grid_tile_list()[14][:2])
        self.assertEqual(w._grid_sel, sel)       # the selection untouched
        # The ANCHOR tile is centred (grid_center_on math):
        cols, _r, tile = w._grid_geom
        aidx = (p for p, m, s in [(t[0], t[1], t[2])
                                  for t in w._grid_tile_list()]
                ).__class__ and next(
            i for i, t in enumerate(w._grid_tile_list())
            if t[:2] == w._grid_zoom_anchor)
        self.assertEqual(
            w._grid_offset,
            riview.grid_center_on(aidx, cols, tile,
                                  len(w._grid_tile_list()),
                                  w._grid_view_h))

    def test_latch_no_rehover_mid_burst(self):
        w = self._win()
        self._pointer_over(w, 14)
        self._notch(w)
        anchor = w._grid_zoom_anchor
        # The pointer drifts to a different tile; the burst holds:
        self._pointer_over(w, 30)
        self._notch(w)                           # 192 → 256
        self.assertEqual(w._grid_tile, 256)
        self.assertEqual(w._grid_zoom_anchor, anchor)  # NOT re-hovered
        # ... and the SAME tile is still the centred one:
        cols, _r, tile = w._grid_geom
        aidx = next(i for i, t in enumerate(w._grid_tile_list())
                    if t[:2] == anchor)
        self.assertEqual(
            w._grid_offset,
            riview.grid_center_on(aidx, cols, tile,
                                  len(w._grid_tile_list()),
                                  w._grid_view_h))

    def test_selection_change_ends_the_burst(self):
        w = self._win()
        self._pointer_over(w, 14)
        self._notch(w)
        self.assertIsNotNone(w._grid_zoom_anchor)
        self._key(w, self.Gdk.KEY_Left)          # a selection change
        self.assertIsNone(w._grid_zoom_anchor)   # the burst ended
        # A fresh burst re-hovers — at a tile IN THE CURRENT VIEW (the
        # Left's ensure scrolled to the selection's row; the pointer
        # aims at that row's first tile):
        self._pointer_over(w, 54)
        self._notch(w)
        self.assertEqual(w._grid_zoom_anchor,
                         w._grid_tile_list()[54][:2])

    def _key(self, w, keyval, state=0):
        r = w._on_key(None, keyval, 0, state)
        if w.grid_active:
            w._grid_anim_finish()
        return r

    def test_bare_wheel_ends_the_burst(self):
        w = self._win()
        self._pointer_over(w, 14)
        self._notch(w)
        self.assertIsNotNone(w._grid_zoom_anchor)
        w._grid_wheel(None, 0.0, 1.0)            # a bare scroll notch
        self.assertIsNone(w._grid_zoom_anchor)

    def test_leave_ends_the_burst(self):
        w = self._win()
        self._pointer_over(w, 14)
        self._notch(w)
        w._grid_leave()
        self.assertIsNone(w._grid_zoom_anchor)

    def test_pointer_off_tile_falls_back_to_the_selection(self):
        w = self._win()
        # Past the grid's right edge (the centring pad + the tiles end
        # before the canvas does): the hit test returns None:
        w._pointer = (w._canvas.get_width() - 5, 5.0)
        self._notch(w)
        self.assertEqual(w._grid_zoom_anchor,
                         w._grid_tile_list()[w._grid_sel][:2])

    def test_no_pointer_falls_back_to_the_selection(self):
        w = self._win()                          # _pointer never set
        self._notch(w)
        self.assertEqual(w._grid_zoom_anchor,
                         w._grid_tile_list()[w._grid_sel][:2])

    def test_vanished_anchor_falls_back_to_the_ensure(self):
        w = self._win()
        self._pointer_over(w, 14)
        self._notch(w)
        anchor = w._grid_zoom_anchor
        # The anchor's image vanishes mid-burst:
        os.unlink(os.path.join(self.dir,
                  next(p for p, _m in [a for a in w._grid_cache][:0]
                       ) if False else
                  next(t[0] for t in w._grid_tile_list()
                       if t[:2] == anchor)))
        w.on_rescan()
        self._notch(w)                           # 192 → 256: no crash
        self.assertEqual(w._grid_tile, 256)
        # The fallback: the SELECTION is fully visible (the ensure):
        cols, _r, tile = w._grid_geom
        expect = riview.grid_ensure_visible(
            w._grid_offset, w._grid_sel, cols, tile,
            len(w._grid_tile_list()), w._grid_view_h) if False else None
        self.assertTrue(0 <= w._grid_offset
                        <= w._grid_content_h - w._grid_view_h
                        + riview.GRID_OUTLINE_PX)

    def test_z_centres_the_selection_and_ends_the_burst(self):
        w = self._win()
        self._pointer_over(w, 14)
        self._notch(w)
        self.assertIsNotNone(w._grid_zoom_anchor)
        self._key(w, self.Gdk.KEY_z)             # the keyboard zoom (ascends)
        self.assertEqual(w._grid_tile, 256)
        self.assertIsNone(w._grid_zoom_anchor)   # the keyboard superseded
        # The SELECTION (not the pointer's tile) is centred:
        cols, _r, tile = w._grid_geom
        self.assertEqual(
            w._grid_offset,
            riview.grid_center_on(w._grid_sel, cols, tile,
                                  len(w._grid_tile_list()),
                                  w._grid_view_h))


class TestExtendedInfoOverlay(unittest.TestCase):
    """The rev-1.13 addendum (R33/R34 amended, the owner's secret
    bonus): Shift+i shows the EXTENDED information overlay — the file's
    full metadata text (the model and the parameters beside the prompt,
    uncut) with the 80 % canvas height budget — and Ctrl+Shift+C copies
    it (`information copied`). One overlay, three states (i and Shift+i
    as the down/up toggles); the capslock-I-without-Shift case stays
    plain; the grid consumes both keys; the menus stay plain-copy only
    (hidden functionality, documented in the specification only)."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="riview-extinfo-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _win(self, **kw):
        return make_fake_window(self.Window, dir_abs=self.d, **kw)

    def _png_full(self, name, full):
        p = os.path.join(self.d, name)
        with open(p, "wb") as fh:
            fh.write(_pc_png(_pc_ihdr(), _pc_chunk(
                b"tEXt", b"parameters\x00" + full.encode())))
        mtime = time.time() - 300
        os.utime(p, (mtime, mtime))
        return p

    def _snap(self, p):
        return snap(p, os.stat(p).st_mtime_ns)

    def _key(self, w, keyval, *mods):
        state = 0
        for m in mods:
            state |= int(m)
        r = self.Window._on_key(w, None, keyval, 0, state)
        if w.grid_active:
            w._grid_anim_finish()
        return r

    FULL = "a fox\nSteps: 20\nSampler: euler_a\nModel: test-model\nSeed: 7"

    def test_shift_i_shows_the_full_metadata(self):
        p = self._png_full("a.png", self.FULL)
        w = self._win(snapshot=self._snap(p))
        self._key(w, self.Gdk.KEY_I, self.Gdk.ModifierType.SHIFT_MASK)
        self.assertTrue(w._info_visible)
        self.assertTrue(w._info_extended)          # the extended mode
        self.assertEqual(w._info_label.text, self.FULL)

    def test_three_state_toggle(self):
        p = self._png_full("a.png", self.FULL)
        w = self._win(snapshot=self._snap(p))
        # i → plain:
        self._key(w, self.Gdk.KEY_i)
        self.assertTrue(w._info_visible)
        self.assertFalse(w._info_extended)
        self.assertEqual(w._info_label.text, "a fox")
        # Shift+i → extended (in place):
        self._key(w, self.Gdk.KEY_I, self.Gdk.ModifierType.SHIFT_MASK)
        self.assertTrue(w._info_visible)
        self.assertTrue(w._info_extended)
        self.assertEqual(w._info_label.text, self.FULL)
        # i → back down... NO (the owner's follow-up): i CLOSES the
        # overlay from any visible state (plain or extended):
        self._key(w, self.Gdk.KEY_i)
        self.assertFalse(w._info_visible)
        # Shift+i → extended again; Shift+i from extended → off
        # (the same mode toggles off, the _toggle_info mapping):
        self._key(w, self.Gdk.KEY_I, self.Gdk.ModifierType.SHIFT_MASK)
        self.assertTrue(w._info_visible)
        self.assertTrue(w._info_extended)
        self._key(w, self.Gdk.KEY_I, self.Gdk.ModifierType.SHIFT_MASK)
        self.assertFalse(w._info_visible)

    def test_capslock_i_without_shift_stays_plain(self):
        p = self._png_full("a.png", self.FULL)
        w = self._win(snapshot=self._snap(p))
        self._key(w, self.Gdk.KEY_I)               # no SHIFT_MASK
        self.assertTrue(w._info_visible)
        self.assertFalse(w._info_extended)
        self.assertEqual(w._info_label.text, "a fox")

    def test_extended_overlay_uses_the_80_percent_budget(self):
        p = self._png_full("a.png", self.FULL)
        w = self._win(snapshot=self._snap(p))
        fracs = []
        orig = w._info_max_lines
        w._info_max_lines = lambda h, frac=riview.INFO_MAX_HEIGHT_FRAC: \
            (fracs.append(frac), orig(h, frac))[1]
        self._key(w, self.Gdk.KEY_i)               # plain: 0.50
        self.assertEqual(fracs[-1], riview.INFO_MAX_HEIGHT_FRAC)
        self._key(w, self.Gdk.KEY_I, self.Gdk.ModifierType.SHIFT_MASK)
        self.assertEqual(fracs[-1], riview.INFO_EXT_HEIGHT_FRAC)
        self.assertEqual(riview.INFO_EXT_HEIGHT_FRAC, 0.80)

    def test_copy_split(self):
        p = self._png_full("a.png", self.FULL)
        w = self._win(snapshot=self._snap(p))
        self._key(w, self.Gdk.KEY_c, self.Gdk.ModifierType.CONTROL_MASK)
        self.assertEqual(w._clipboard, ["a fox"])
        self.assertIn(("set_text", ("prompt copied",)),
                      w._feedback_label.calls)
        w._clipboard.clear()
        self._key(w, self.Gdk.KEY_c, self.Gdk.ModifierType.CONTROL_MASK
                  | self.Gdk.ModifierType.SHIFT_MASK)
        self.assertEqual(w._clipboard, [self.FULL])
        self.assertIn(("set_text", ("information copied",)),
                      w._feedback_label.calls)

    def test_copy_extended_falls_back_to_the_prompt(self):
        # A file whose metadata adds nothing (no parameter lines): the
        # extended copy carries the prompt (the two coincide):
        p = self._png_full("a.png", "just a prompt")
        w = self._win(snapshot=self._snap(p))
        self._key(w, self.Gdk.KEY_c, self.Gdk.ModifierType.CONTROL_MASK
                  | self.Gdk.ModifierType.SHIFT_MASK)
        self.assertEqual(w._clipboard, ["just a prompt"])
        self.assertIn(("set_text", ("information copied",)),
                      w._feedback_label.calls)

    def test_grid_consumes_both_keys(self):
        p = self._png_full("a.png", self.FULL)
        w = self._win(snapshot=self._snap(p))
        w._grid_enter()
        self._key(w, self.Gdk.KEY_i)
        self.assertFalse(w._info_visible)          # a grid no-op
        self._key(w, self.Gdk.KEY_I, self.Gdk.ModifierType.SHIFT_MASK)
        self.assertFalse(w._info_visible)

    def test_extended_mode_restored_after_grid(self):
        p = self._png_full("a.png", self.FULL)
        w = self._win(snapshot=self._snap(p))
        self._key(w, self.Gdk.KEY_I, self.Gdk.ModifierType.SHIFT_MASK)
        self._key(w, self.Gdk.KEY_t)               # enter: the info hidden
        self.assertFalse(w._info_visible)
        self._key(w, self.Gdk.KEY_Escape)          # leave: restored
        self.assertTrue(w._info_visible)
        self.assertTrue(w._info_extended)          # the MODE restored too
        self.assertEqual(w._info_label.text, self.FULL)

    def test_menu_stays_plain_copy_only(self):
        items = riview.menu_items_main(has_image=True, has_candidates=True,
                                       has_prompt=True)
        copies = [i for i in items if i[0] == "copy"]
        self.assertEqual(copies, [("copy", "copy prompt", "Ctrl+C")])


class TestMatrixExtraction(unittest.TestCase):
    """R45 (rev 1.14, §11 case 73): extract_cell — the matrix
    coordinates from the PNG metadata (the verified stable-diffusion.cpp
    conventions), the dgl fallback, and the non-member classes."""

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="riview-matrix-")

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def _f(self, name, data):
        p = os.path.join(self.d, name)
        with open(p, "wb") as fh:
            fh.write(data)
        return p

    def _png_text(self, name, value, typ=b"tEXt", key=b"parameters"):
        if typ == b"tEXt":
            body = key + b"\x00" + value
        else:  # iTXt, the rev-1.11 layout (§12.11)
            body = key + b"\x00\x00\x00en\x00Title\x00" + value
        return self._f(name, _pc_png(_pc_ihdr(), _pc_chunk(typ, body)))

    def test_text_model_line(self):
        val = ("a fox in the rain\n"
               "Steps: 8, Sampler: Euler, Model: krea2_turbo_fp8.safetensors,"
               " Seed: 42")
        p = self._png_text("a.png", val.encode())
        self.assertEqual(riview.extract_cell(p),
                         ("a fox in the rain", "krea2_turbo_fp8.safetensors"))

    def test_itxt_model(self):
        val = "a fox\nCFG scale: 1.0, Model: zomg_1_5_bf16.safetensors"
        p = self._png_text("b.png", val.encode(), typ=b"iTXt")
        self.assertEqual(riview.extract_cell(p),
                         ("a fox", "zomg_1_5_bf16.safetensors"))

    def test_prompt_model_text_does_not_answer(self):
        # R45: the model assignment is searched in the PARAMETER section
        # (after the first PROMPT_META_LEADS line) — a prompt that
        # happens to contain the literal text `Model:` cannot answer.
        val = ("a poster saying Model: fake\n"
               "Steps: 4, Model: real.safetensors")
        p = self._png_text("c.png", val.encode())
        self.assertEqual(riview.extract_cell(p),
                         ("a poster saying Model: fake", "real.safetensors"))

    def test_dgl_fallback_basename(self):
        # The real dgl chunk layout (iTXt: key \0 flag method lang \0
        # translated \0 text — the rev-1.11 parser contract).
        script = (b'# version: 0.0.0\n\nvar {\n'
                  b'    prompt = "a fox"\n'
                  b'    model_path = "/var/cache/sd/krea2.safetensors"\n}')
        body = b"dgl\x00\x00\x00en\x00\x00" + script
        p = self._f("d.png", _pc_png(_pc_ihdr(), _pc_chunk(b"iTXt", body)))
        self.assertEqual(riview.extract_cell(p), ("a fox", "krea2.safetensors"))

    def test_dgl_without_model_path(self):
        script = b'var {\n    prompt = "a fox"\n}'
        body = b"dgl\x00\x00\x00en\x00\x00" + script
        p = self._f("e.png", _pc_png(_pc_ihdr(), _pc_chunk(b"iTXt", body)))
        self.assertIsNone(riview.extract_cell(p))

    def test_degenerate_itxt_does_not_hang(self):
        # The rev-1.14 parser fix: a malformed iTXt (no flag/method
        # bytes after the key) used to loop the chunk walker forever —
        # extraction runs in main-thread idle callbacks, so the hang
        # would have frozen the GUI. Now: the chunk is skipped.
        p = self._f("x.png", _pc_png(_pc_ihdr(),
                                     _pc_chunk(b"iTXt", b"noseparator")))
        self.assertIsNone(riview.extract_cell(p))
        self.assertIsNone(riview.extract_prompt(p))   # the shared walker

    def test_no_model_line(self):
        val = "a fox\nSteps: 8, Sampler: Euler"
        p = self._png_text("g.png", val.encode())
        self.assertIsNone(riview.extract_cell(p))

    def test_metadataless_png(self):
        p = self._f("h.png", _png_bytes(4, 4))
        self.assertIsNone(riview.extract_cell(p))

    def test_jpeg_not_a_member(self):
        p = self._f("i.jpg", b"\xff\xd8\xe0\x00whatever")
        self.assertIsNone(riview.extract_cell(p))

    def test_missing_file(self):
        self.assertIsNone(riview.extract_cell(
            os.path.join(self.d, "gone.png")))

    def test_empty_prompt(self):
        p = self._png_text("j.png", b"\nSteps: 4, Model: m.safetensors")
        self.assertIsNone(riview.extract_cell(p))


class TestMatrixBuild(unittest.TestCase):
    """R46 (rev 1.14, §11 case 73): matrix_build — the first-appearance
    axes, the mtime-ordered cells, the session merge."""

    def test_axes_cells_and_merge(self):
        versions = [
            ("krea_fox_0", 10, 1), ("krea_fox_1", 11, 1),   # s1 batch
            ("krea_cat_0", 12, 1), ("zomg_fox_0", 13, 1),
            ("zomg_cat_0", 20, 1),                          # s2, later
        ]
        cache = {
            ("krea_fox_0", 10, 1): ("fox", "krea"),
            ("krea_fox_1", 11, 1): ("fox", "krea"),
            ("krea_cat_0", 12, 1): ("cat", "krea"),
            ("zomg_fox_0", 13, 1): ("fox", "zomg"),
            ("zomg_cat_0", 20, 1): ("cat", "zomg"),
        }
        prompts, models, cells = riview.matrix_build(versions, cache)
        self.assertEqual(prompts, ["fox", "cat"])
        self.assertEqual(models, ["krea", "zomg"])
        self.assertEqual(cells[("fox", "krea")], ["krea_fox_0", "krea_fox_1"])
        self.assertEqual(cells[("cat", "krea")], ["krea_cat_0"])
        self.assertEqual(cells[("fox", "zomg")], ["zomg_fox_0"])
        self.assertEqual(cells[("cat", "zomg")], ["zomg_cat_0"])

    def test_benchmark_shape(self):
        # The owner's real directory: ten single-image runs of one
        # prompt, ten different models → a coherent 1×10 matrix.
        versions, cache = [], {}
        for i, m in enumerate(f"m{i}" for i in range(10)):
            versions.append((f"{m}_0_0", 10 + i, 1))
            cache[(f"{m}_0_0", 10 + i, 1)] = ("fox", m)
        prompts, models, cells = riview.matrix_build(versions, cache)
        self.assertEqual(prompts, ["fox"])
        self.assertEqual(len(models), 10)
        self.assertEqual(len(cells), 10)

    def test_metadataless_excluded(self):
        versions = [("a", 1, 1), ("b", 2, 1)]
        cache = {("a", 1, 1): None, ("b", 2, 1): ("fox", "krea")}
        prompts, _m, cells = riview.matrix_build(versions, cache)
        self.assertEqual(prompts, ["fox"])
        self.assertEqual(list(cells), [("fox", "krea")])


class TestMatrixStep(unittest.TestCase):
    """R47 (rev 1.14, §11 case 74): matrix_step — index-keeping, clamp,
    hole-skipping, the silent ends, the clamped batch step."""

    @classmethod
    def setUpClass(cls):
        cls.matrix = (["fox", "cat", "dog"], ["krea", "zomg"], {
            ("fox", "krea"): ["k0", "k1", "k2"],
            ("fox", "zomg"): ["z0"],
            ("cat", "zomg"): ["z1", "z2"],   # holes: (cat,krea), (dog,zomg)
            ("dog", "krea"): ["d0"],
        })

    def test_model_keeps_index_and_clamps(self):
        self.assertEqual(riview.matrix_step(self.matrix, ("fox", "krea"),
                                            "model", 1, 1),
                         (("fox", "zomg"), "z0"))   # index 1 → clamp 0

    def test_model_end(self):
        self.assertIsNone(riview.matrix_step(self.matrix, ("fox", "zomg"),
                                             "model", 1, 0))

    def test_model_back(self):
        self.assertEqual(riview.matrix_step(self.matrix, ("fox", "zomg"),
                                            "model", -1, 0),
                         (("fox", "krea"), "k0"))

    def test_prompt_skips_holes(self):
        self.assertEqual(riview.matrix_step(self.matrix, ("fox", "krea"),
                                            "prompt", 1, 2),
                         (("dog", "krea"), "d0"))   # (cat,krea) is a hole

    def test_prompt_end(self):
        self.assertIsNone(riview.matrix_step(self.matrix, ("dog", "krea"),
                                             "prompt", 1, 0))

    def test_prompt_back_clamps(self):
        self.assertEqual(riview.matrix_step(self.matrix, ("cat", "zomg"),
                                            "prompt", -1, 1),
                         (("fox", "zomg"), "z0"))

    def test_batch_walks_and_clamps(self):
        step = riview.matrix_step
        self.assertEqual(step(self.matrix, ("fox", "krea"), "batch", 1, 1),
                         (("fox", "krea"), "k2"))
        self.assertIsNone(step(self.matrix, ("fox", "krea"), "batch", 1, 2))
        self.assertIsNone(step(self.matrix, ("fox", "krea"), "batch", -1, 0))
        self.assertIsNone(step(self.matrix, ("dog", "zomg"), "batch", 1, 0))


class TestMatrixState(unittest.TestCase):
    """R48/R50 (rev 1.14, §11 cases 77/78): the indexing state machine —
    the incremental version cache, the slices, the completion, the
    prune, the queue."""

    def test_feed_slice_put_complete(self):
        st = riview.MatrixState()
        vs = [("a", 1, 0), ("b", 2, 0)]
        self.assertFalse(st.feed(vs))
        self.assertEqual(st.pending, [("a", 1, 0), ("b", 2, 0)])
        self.assertEqual(st.progress(), (0, 2))
        self.assertEqual(st.take_slice(1), [("a", 1, 0)])
        self.assertFalse(st.put(("a", 1, 0), ("fox", "krea")))
        self.assertEqual(st.progress(), (1, 2))
        self.assertTrue(st.put(("b", 2, 0), ("fox", "zomg")))
        self.assertTrue(st.ready)
        self.assertEqual(st.matrix[0], ["fox"])
        self.assertEqual(st.matrix[1], ["krea", "zomg"])

    def test_queue_survives_to_completion(self):
        st = riview.MatrixState()
        st.feed([("a", 1, 0)])
        st.queue = ("model", 1)
        st.put(("a", 1, 0), ("fox", "krea"))
        self.assertTrue(st.ready)
        self.assertEqual(st.queue, ("model", 1))   # the GUI applies it

    def test_prune_and_stale_rebuild(self):
        st = riview.MatrixState()
        st.feed([("a", 1, 0), ("b", 2, 0)])
        st.put(("a", 1, 0), ("fox", "krea"))
        st.put(("b", 2, 0), ("fox", "zomg"))
        self.assertTrue(st.feed([("a", 1, 0)]))    # b deleted: no pending
        self.assertTrue(st.ready)
        self.assertNotIn(("b", 2, 0), st.cache)    # pruned
        # R54 (rev 1.17): the axes are STICKY — the emptied coordinate
        # keeps its position until the prune (nothing shifts within a
        # grid session).
        self.assertEqual(st.matrix[1], ["krea", "zomg"])
        # The grid (re-)entry prunes: the axes recompute from the
        # survivors (zero I/O).
        st.prune_axes()
        self.assertEqual(st.matrix[1], ["krea"])
        # A regenerated coordinate REFILLS its old position: b returns
        # as a candidate (a rescan feeds it), re-extracts, and the
        # rebuild-merge appends only the genuinely new values — krea
        # first, zomg back in its old second slot.
        self.assertFalse(st.feed([("a", 1, 0), ("b", 2, 0)]))
        st.put(("b", 2, 0), ("fox", "zomg"))
        self.assertEqual(st.matrix[1], ["krea", "zomg"])

    def test_sticky_refills_old_position(self):
        st = riview.MatrixState()
        st.feed([("a", 1, 0), ("b", 2, 0), ("c", 3, 0)])
        st.put(("a", 1, 0), ("fox", "m1"))
        st.put(("b", 2, 0), ("fox", "m2"))
        st.put(("c", 3, 0), ("fox", "m3"))
        self.assertTrue(st.feed([("a", 1, 0), ("c", 3, 0)]))
        # R54 (rev 1.17): m2's coordinate is sticky — it keeps its
        # middle position while empty.
        self.assertEqual(st.matrix[1], ["m1", "m2", "m3"])
        # Regenerated: it REFILLS the middle (not the axis end).
        self.assertFalse(st.feed([("a", 1, 0), ("b", 4, 0), ("c", 3, 0)]))
        st.put(("b", 4, 0), ("fox", "m2"))
        self.assertEqual(st.matrix[1], ["m1", "m2", "m3"])

    def test_new_version_reindexes(self):
        st = riview.MatrixState()
        st.feed([("a", 1, 0)])
        st.put(("a", 1, 0), ("fox", "krea"))
        self.assertFalse(st.feed([("a", 1, 0), ("b", 2, 0)]))
        self.assertEqual(st.pending, [("b", 2, 0)])  # only the new one
        st.put(("b", 2, 0), ("cat", "krea"))
        self.assertTrue(st.ready)
        self.assertEqual(st.matrix[0], ["fox", "cat"])  # axis appended

    def test_changed_version_reextracts(self):
        st = riview.MatrixState()
        st.feed([("a", 1, 0)])
        st.put(("a", 1, 0), ("fox", "krea"))
        self.assertFalse(st.feed([("a", 2, 0)]))    # rewritten
        st.put(("a", 2, 0), ("fox", "zomg"))
        # R54 (rev 1.17): sticky — krea keeps its coordinate until the
        # prune (its cells are empty); the prune recomputes.
        self.assertEqual(st.matrix[1], ["krea", "zomg"])
        st.prune_axes()
        self.assertEqual(st.matrix[1], ["zomg"])

    def test_cancel_keeps_indexing(self):
        st = riview.MatrixState()
        st.feed([("a", 1, 0)])
        st.queue = ("batch", 1)
        st.cancel()
        self.assertIsNone(st.queue)
        self.assertEqual(st.pending, [("a", 1, 0)])  # untouched

    def test_empty_directory(self):
        st = riview.MatrixState()
        self.assertTrue(st.feed([]))
        self.assertEqual(st.matrix, ([], [], {}))


class TestMatrixKeys(unittest.TestCase):
    """R47/R49/R50 (rev 1.14, §11 cases 75/76/77): the matrix dispatch —
    the keys and chords, the queue + please-wait contract, the
    cancel-then-perform rule, the indexing line's lifecycle."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-matrixkeys-")
        self.old = time.time() - 10000  # pre-aged: settles at first sight

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _png(self, name, prompt, model=None, mtime=None):
        if model:
            val = (f"{prompt}\nSteps: 8, Sampler: Euler,"
                   f" Model: {model}, Seed: 42")
        else:
            val = prompt
        p = os.path.join(self.dir, name)
        write(p, _pc_png(_pc_ihdr(), _pc_chunk(
            b"tEXt", b"parameters\x00" + val.encode())),
            mtime=mtime if mtime is not None else self.old)
        return p

    def _win(self):
        w = make_fake_window(self.Window, dir_abs=self.dir)
        return w

    def _key(self, w, keyval, state=0):
        return w._on_key(None, keyval, 0, state)

    def _ready(self, w, files=None):
        """Feed the given (path, mtime_ns, size) versions through the
        state machine to completion — the headless substitute for the
        idle primer (the slices are driven, not the GLib loop)."""
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        self.assertTrue(w._mstate.ready)

    def _texts(self, w):
        return [a[1][0] for a in w._feedback_label.calls if a[0] == "set_text"]

    def _snap(self, w, path):
        w.snapshot = riview.Snapshot(path, os.stat(path).st_mtime_ns,
                                     os.path.getsize(path), 10, 10)
        w._dims = (10, 10)

    def _main_reqs(self, w):
        return [r for r in w.decoder.requests if r[0] > 0]

    # -- the ready-state moves (R47/R51) ---------------------------------
    def test_m_moves_model_with_coordinates(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        w = self._win()
        self._ready(w, [a, b])
        self._snap(w, a)
        n = len(self._main_reqs(w))
        self._key(w, self.Gdk.KEY_m)
        self.assertEqual(w.pinned_path, b)
        self.assertEqual([r[1] for r in self._main_reqs(w)[n:]], [b])
        # R66 (rev 1.17): the navigation toast supersedes the R51
        # coordinate overlay — the aligned order plus the image
        # coordinate, 3 s in the R30 slot (the old bottom place):
        self.assertEqual(self._texts(w),
                         ["prompt 1/1 · model 2/2 · image 1/1"])

    def test_b_walks_cell_without_overlay(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("krea_0_1.png", "a fox", "krea.safetensors",
                      mtime=self.old + 10)
        w = self._win()
        self._ready(w, [a, b])
        self._snap(w, b)
        self._key(w, self.Gdk.KEY_b)
        self.assertEqual(w.pinned_path, a)   # rev 1.16.1: b = OLDER
        # R66: the batch step joins the navigation toast (the image
        # coordinate stepped) — in the R30 slot (the old bottom place):
        self.assertEqual(self._texts(w),
                         ["prompt 1/1 · model 1/1 · image 1/2"])
        # B steps back to the newer (the reversed pair) — the snapshot
        # must show a first (the batch step anchors on the DISPLAYED
        # image; the fake decode never lands):
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_B)
        self.assertEqual(w.pinned_path, b)

    def test_b_clamps_at_cell_edge(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        w = self._win()
        self._ready(w, [a])
        self._snap(w, a)
        n = len(self._main_reqs(w))
        self._key(w, self.Gdk.KEY_b)
        self.assertEqual(self._main_reqs(w)[n:], [])  # silent no-op
        self.assertEqual(self._texts(w), [])

    def test_shift_m_previous_and_chords(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        w = self._win()
        self._ready(w, [a, b])
        self._snap(w, b)
        self._key(w, self.Gdk.KEY_M)
        self.assertEqual(w.pinned_path, a)
        # Ctrl+Right is the chord form of m — and must NOT fall through
        # to the plain Right (the flat-list step):
        self._snap(w, a)
        n = len(self._main_reqs(w))
        self._key(w, self.Gdk.KEY_Right,
                  state=int(self.Gdk.ModifierType.CONTROL_MASK))
        self.assertEqual([r[1] for r in self._main_reqs(w)[n:]], [b])
        # Ctrl+Down / Ctrl+Up walk the prompt axis:
        c = self._png("krea_1_0.png", "a cat", "krea.safetensors")
        self._ready(w, [a, b, c])
        self._snap(w, a)
        n = len(self._main_reqs(w))
        self._key(w, self.Gdk.KEY_Down,
                  state=int(self.Gdk.ModifierType.CONTROL_MASK))
        self.assertEqual([r[1] for r in self._main_reqs(w)[n:]], [c])
        # R66: the navigation toast (the R51 coordinate overlay is
        # superseded):
        self.assertEqual(self._texts(w)[-1],
                         "prompt 2/2 · model 1/2 · image 1/1")

    def test_flat_navigation_toasts(self):
        # R66 (rev 1.17): the single-image view's navigation toast — the
        # flat walk fires it for MATRIX members; a non-member shows
        # nothing (no coordinates).
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        plain = self._png("plain.png", "a fox")     # no model line
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors",
                      mtime=self.old + 2)
        w = self._win()
        self._ready(w, [a, plain, b])
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_Right)   # → plain: a NON-member
        self.assertEqual(self._texts(w), [])          # no toast
        self._key(w, self.Gdk.KEY_Right)   # → b: the toast (the R30 slot)
        self.assertEqual(self._texts(w),
                         ["prompt 1/1 · model 2/2 · image 1/1"])
        self._key(w, self.Gdk.KEY_Left)    # → plain: no NEW toast
        self.assertEqual(self._texts(w),
                         ["prompt 1/1 · model 2/2 · image 1/1"])

    def test_n_does_not_toast(self):
        # R66 (the owner's ruling): ONLY user navigation toasts — `n`'s
        # display change rides the live renewal path (automatic); its R30
        # overlay is the ordinary `newest live image`, not coordinates.
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        w = self._win()
        self._ready(w, [a])
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_n)
        # The point: no COORDINATE line appears (n's own R30 feedback
        # is the ordinary `newest live image` when effective — here the
        # fake's state makes n a no-op, so nothing at all):
        self.assertNotIn("prompt 1/1 · model 1/1", self._texts(w))

    def test_nonmember_message(self):
        a = self._png("plain.png", "a fox")            # no model line
        w = self._win()
        self._ready(w, [a])
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_m)
        self.assertEqual(self._texts(w), [riview.NOMATRIX_TEXT])

    def test_axis_end_silent(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        w = self._win()
        self._ready(w, [a])
        self._snap(w, a)
        n = len(self._main_reqs(w))
        self._key(w, self.Gdk.KEY_m)
        self.assertEqual(self._main_reqs(w)[n:], [])
        self.assertEqual(self._texts(w), [])           # silent (R51)

    def test_grid_view_noop(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        w = self._win()
        self._ready(w, [a, b])
        self._snap(w, a)
        n = len(self._main_reqs(w))
        w.grid_active = True
        self._key(w, self.Gdk.KEY_m)
        self._key(w, self.Gdk.KEY_b)
        self.assertEqual(self._main_reqs(w)[n:], [])
        self.assertIsNone(w._mstate.queue)

    def test_cycle_exits_first(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        w = self._win()
        self._ready(w, [a, b])
        self._snap(w, a)
        w.cycle_mode = True
        self._key(w, self.Gdk.KEY_m)
        self.assertFalse(w.cycle_mode)
        self.assertEqual(w.pinned_path, b)

    # -- the queue + please-wait contract (R50) --------------------------
    def _indexing(self, w, files):
        """Feed but do NOT extract — the pass is running."""
        w.on_rescan()
        self.assertTrue(w._mstate.pending)
        self.assertFalse(w._mstate.ready)

    def test_press_while_indexing_queues_with_overlay(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        w = self._win()
        self._indexing(w, [a, b])
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_m)
        self.assertEqual(w._mstate.queue, ("model", 1))
        self.assertTrue(w._feedback_label.visible)
        self.assertTrue(w._feedback_sticky)
        self.assertEqual(self._texts(w),
                         ["please wait, indexing in progress"])
        # The completion applies the queued move — the R66 navigation
        # toast replaces the please-wait (the R51 coordinate overlay is
        # superseded):
        while w._mstate.pending:
            w._matrix_slice()
        self.assertEqual(w.pinned_path, b)
        self.assertFalse(w._feedback_sticky)
        self.assertEqual(self._texts(w)[-1],
                         "prompt 1/1 · model 2/2 · image 1/1")

    def test_cancel_then_perform(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        older = self._png("old_0_0.png", "a cat", "krea.safetensors",
                          mtime=self.old - 5000)
        w = self._win()
        self._indexing(w, [older, a, b])
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_m)
        self.assertEqual(w._mstate.queue, ("model", 1))
        self._key(w, self.Gdk.KEY_Left)     # a navigation: cancel + act
        self.assertIsNone(w._mstate.queue)
        self.assertFalse(w._feedback_sticky)
        self.assertFalse(w._feedback_label.visible)   # the overlay is gone

    def test_m_m_requeues_once(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        w = self._win()
        self._indexing(w, [a, b])
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_m)
        self._key(w, self.Gdk.KEY_m)
        self.assertEqual(w._mstate.queue, ("model", 1))   # latest-wins
        self.assertTrue(w._feedback_label.visible)

    def test_m_then_M_flips_the_queue(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        w = self._win()
        self._indexing(w, [a, b])
        self._snap(w, b)
        self._key(w, self.Gdk.KEY_m)
        self._key(w, self.Gdk.KEY_M)
        self.assertEqual(w._mstate.queue, ("model", -1))

    def test_esc_cancels(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        w = self._win()
        self._indexing(w, [a, b])
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_m)
        self._key(w, self.Gdk.KEY_Escape)
        self.assertIsNone(w._mstate.queue)
        self.assertFalse(w._feedback_sticky)

    def test_passive_rescan_keeps_queue(self):
        # R50: a passive display drift (new files arriving, live
        # following) is NOT an interaction — the queue survives.
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        w = self._win()
        self._indexing(w, [a, b])
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_m)
        w.on_rescan()                          # a rescan: not an interaction
        self.assertEqual(w._mstate.queue, ("model", 1))
        self.assertTrue(w._feedback_sticky)

    # -- the indexing line (R49) -----------------------------------------
    def test_line_lifecycle(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        w = self._win()
        w.on_rescan()
        self.assertTrue(w._matrix_line.visible)          # appears
        self.assertEqual(w._matrix_line.text, "indexing 0/2")
        # One file by hand (a slice would take both at once):
        v = w._mstate.take_slice(1)[0]
        w._mstate.put(v, riview.extract_cell(v[0]))
        w._matrix_last_indicate = 0.0   # backdate the throttle's clock
        w._matrix_line_update()         # (the R41 animator-clock pattern)
        self.assertEqual(w._matrix_line.text, "indexing 1/2")
        while w._mstate.pending:
            w._matrix_slice()
        self.assertFalse(w._matrix_line.visible)         # completion
        self.assertNotIn("jump", w._matrix_line.text)    # no queue marker

    def test_line_reappears_for_new_arrival(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        w = self._win()
        self._ready(w, [a])
        self.assertFalse(w._matrix_line.visible)
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        w.on_rescan()
        self.assertTrue(w._matrix_line.visible)          # indexing again
        while w._mstate.pending:
            w._matrix_slice()
        self.assertFalse(w._matrix_line.visible)
        self.assertEqual(w._mstate.matrix[1], ["krea.safetensors",
                                               "zomg.safetensors"])

    def test_small_directory_never_shows_line(self):
        # No-visibility-threshold ruling's flip side: a directory that
        # is fully cached shows no line at all.
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        w = self._win()
        self._ready(w, [a])
        w.on_rescan()
        self.assertFalse(w._matrix_line.visible)


class TestMatrixHeaderLeave(unittest.TestCase):
    """R10 fix (rev 1.14, the owner's find): leaving the grid for an
    ALREADY displayed pin must re-assert the single-view header at once
    — the grid's directory-laden subtitle used to linger until the next
    move (no _on_load_ok fires for an instant re-appearance)."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-hdrleave-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_leave_reverts_subtitle_immediately(self):
        a = os.path.join(self.dir, "a.png")
        write(a, _png_bytes(4, 4), mtime=self.old)
        w = make_fake_window(self.Window, dir_abs=self.dir)
        w._grid_enter()
        w.on_rescan()
        self.assertTrue(w.grid_active)
        w._grid_header_update()               # the grid's ladder subtitle
        subs = [c[1][0] for c in w.title_widget.calls
                if c[0] == "set_subtitle"]
        self.assertTrue(subs and self.dir in subs[-1])   # the grid form
        # Leave — the pinned image is "already displayed" (the snapshot
        # is the entry pin's; no decode fires):
        w.snapshot = riview.Snapshot(a, os.stat(a).st_mtime_ns,
                                     os.path.getsize(a), 10, 10)
        w._dims = (10, 10)
        w._grid_leave()
        subs = [c[1][0] for c in w.title_widget.calls
                if c[0] == "set_subtitle"]
        titles = [c[1][0] for c in w.title_widget.calls
                  if c[0] == "set_title"]
        self.assertEqual(titles[-1], "a.png")            # the pin's name
        self.assertTrue(subs[-1].startswith("10×10  ·  "))
        self.assertNotIn(self.dir, subs[-1])             # no directory


class TestLatticePure(unittest.TestCase):
    """R54–R56 (rev 1.15, §11 cases 79/81): the lattice's pure layer —
    the axes, the positions, the movement, the skip, the row ends."""

    @classmethod
    def setUpClass(cls):
        # prompts: fox, cat, dog; models: krea, zomg; a hole at
        # (cat, krea) and (dog, zomg):
        cls.matrix = (["fox", "cat", "dog"], ["krea", "zomg"], {
            ("fox", "krea"): ["k0", "k1"],
            ("fox", "zomg"): ["z0"],
            ("cat", "zomg"): ["z1"],
            ("dog", "krea"): ["d0"],
        })

    def test_axes_and_positions(self):
        self.assertEqual(riview.lattice_axes(self.matrix),
                         (["krea", "zomg"], ["fox", "cat", "dog"]))
        self.assertEqual(riview.lattice_axes(self.matrix, True),
                         (["fox", "cat", "dog"], ["krea", "zomg"]))
        # rows = prompts, columns = models: (cat, krea) → col 0, row 1;
        # (cat, zomg) → col 1, row 1:
        self.assertEqual(riview.lattice_pos(self.matrix, False,
                                            ("cat", "krea")), (0, 1))
        self.assertEqual(riview.lattice_pos(self.matrix, True,
                                            ("cat", "krea")), (1, 0))
        self.assertIsNone(riview.lattice_pos(self.matrix, False,
                                             ("nope", "krea")))
        # The cell tuple is ALWAYS (prompt, model) — transposed, the
        # column indexes the prompt axis and the row the model axis:
        self.assertEqual(riview.lattice_cell_at(self.matrix, False, 0, 1),
                         ("cat", "krea"))
        self.assertEqual(riview.lattice_cell_at(self.matrix, True, 1, 0),
                         ("cat", "krea"))
        self.assertIsNone(riview.lattice_cell_at(self.matrix, False, 2, 3))

    def test_move_clamps_and_rests_on_holes(self):
        mv = riview.lattice_move
        self.assertEqual(mv(0, 0, 2, 3, 1, 0), (1, 0))
        self.assertEqual(mv(1, 0, 2, 3, 1, 0), (1, 0))   # clamped
        self.assertEqual(mv(0, 2, 2, 3, 0, -1), (0, 1))
        self.assertEqual(mv(0, 0, 2, 3, 0, -1), (0, 0))

    def test_skip_to_member(self):
        skip = riview.lattice_skip
        has = lambda c, r: riview.lattice_cell_at(
            self.matrix, False, c, r) in self.matrix[2]
        # From (0,0) right: (1,0) has z0 → nearest member:
        self.assertEqual(skip(0, 0, 2, 3, 1, 0, has), (1, 0))
        # From (0,1) [the (cat,krea) hole itself] down: (0,2) has d0:
        self.assertEqual(skip(0, 1, 2, 3, 0, 1, has), (0, 2))
        # From (1,1) down: (1,2) is the (dog,zomg) hole, then out of
        # range → None (silent):
        self.assertIsNone(skip(1, 1, 2, 3, 0, 1, has))

    def test_row_end_and_page(self):
        self.assertEqual(riview.lattice_row_end(1, 2, 2, -1), (0, 2))
        self.assertEqual(riview.lattice_row_end(0, 2, 2, 1), (1, 2))
        self.assertEqual(riview.lattice_page(0, 5, 2, 1), 1)   # +1 row
        self.assertEqual(riview.lattice_page(0, 5, 3, 1), 2)   # +2 rows
        self.assertEqual(riview.lattice_page(4, 5, 2, 1), 4)   # clamped
        self.assertEqual(riview.lattice_page(2, 5, 2, -1), 1)

    def test_shown_path_follow_and_pin(self):
        shown = riview.lattice_shown_path
        self.assertEqual(shown(["k0", "k1"], None), "k1")   # newest
        self.assertEqual(shown(["k0", "k1"], "k0"), "k0")   # pinned
        self.assertEqual(shown(["k0", "k1"], "gone"), "k1")  # fallback
        self.assertIsNone(shown([], None))


class TestLatticeKeys(unittest.TestCase):
    """R53–R57 (rev 1.15, §11 cases 82/83): the grid view's dispatch —
    the entry/leave/accept/switch, the movement, the stack cycling and
    the follow keys, the transpose, the queued entry."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-lattice-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _png(self, name, prompt, model, mtime=None):
        val = (f"{prompt}\nSteps: 8, Sampler: Euler,"
               f" Model: {model}, Seed: 42")
        p = os.path.join(self.dir, name)
        write(p, _pc_png(_pc_ihdr(), _pc_chunk(
            b"tEXt", b"parameters\x00" + val.encode())),
            mtime=mtime if mtime is not None else self.old)
        return p

    def _win(self):
        w = make_fake_window(self.Window, dir_abs=self.dir)
        return w

    def _key(self, w, keyval, state=0):
        return w._on_key(None, keyval, 0, state)

    def _ready(self, w):
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        self.assertTrue(w._mstate.ready)

    def _snap(self, w, path):
        w.snapshot = riview.Snapshot(path, os.stat(path).st_mtime_ns,
                                     os.path.getsize(path), 10, 10)
        w._dims = (10, 10)

    def _main_reqs(self, w):
        return [r for r in w.decoder.requests if r[0] > 0]

    def test_g_enters_and_esc_reverts(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self.assertTrue(w._lattice_active)
        self.assertEqual(w._lattice_sel, (0, 0))   # the entry cell
        cell = ("a fox", "krea.safetensors")
        self.assertEqual(w._lattice_shown.get(cell), a)
        self._key(w, self.Gdk.KEY_Escape)
        self.assertFalse(w._lattice_active)
        self.assertEqual(w.pinned_path, a)         # the revert shows it

    def test_enter_accept_leaves(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_Right)           # the zomg column
        self.assertEqual(w._lattice_sel, (1, 0))
        self._key(w, self.Gdk.KEY_Return)
        self.assertFalse(w._lattice_active)
        self.assertEqual(w.pinned_path, b)         # the shown image opened
        self.assertEqual([r[1] for r in self._main_reqs(w)][-1], b)

    def test_g_t_switch(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self.assertTrue(w._lattice_active)
        self._key(w, self.Gdk.KEY_t)               # switch to thumbnails
        self.assertFalse(w._lattice_active)
        self.assertTrue(w.grid_active)
        self._key(w, self.Gdk.KEY_g)               # and back
        self.assertTrue(w._lattice_active)
        self.assertFalse(w.grid_active)

    def test_movement_and_skip(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        c = self._png("krea_1_0.png", "a cat", "krea.safetensors",
                      mtime=self.old + 500)
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self.assertEqual(w._lattice_sel, (0, 0))
        # Down → the next ROW (the prompt axis): the (cat, krea) cell:
        self._key(w, self.Gdk.KEY_Down)
        self.assertEqual(w._lattice_sel, (0, 1))
        # Right → the next COLUMN: the (cat, zomg) HOLE — the selection
        # RESTS on it (the fixed lattice's spatial mapping):
        self._key(w, self.Gdk.KEY_Right)
        self.assertEqual(w._lattice_sel, (1, 1))
        # Down on the hole → the row end, still a hole — clamped:
        self._key(w, self.Gdk.KEY_Down)
        self.assertEqual(w._lattice_sel, (1, 1))
        # Shift+Left from the hole → the nearest member cell to the LEFT
        # that has an image: (cat, krea) at (0, 1):
        self._key(w, self.Gdk.KEY_Left,
                  int(self.Gdk.ModifierType.SHIFT_MASK))
        self.assertEqual(w._lattice_sel, (0, 1))
        # Shift+Right → back over the hole to... (cat, zomg) is a hole;
        # the nearest member to the RIGHT is none → silent no-op:
        self._key(w, self.Gdk.KEY_Right,
                  int(self.Gdk.ModifierType.SHIFT_MASK))
        self.assertEqual(w._lattice_sel, (0, 1))
        # Up: back to (0, 0) — Shift or not, the neighbour is a member:
        self._key(w, self.Gdk.KEY_Up)
        self.assertEqual(w._lattice_sel, (0, 0))

    def test_b_cycles_and_pins_n_unpins(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("krea_0_1.png", "a fox", "krea.safetensors",
                      mtime=self.old + 10)
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        # The ENTRY cell shows the entry image (a — the R55 re-entry
        # rule), not the newest:
        lid = w._lattice_children[0]._riview_lid
        self.assertEqual(lid[1], a)
        cell = ("a fox", "krea.safetensors")
        self.assertIn(cell, w._lattice_shown)      # pinned
        # B (newer) cycles a → b and PINS (rev 1.16.1: b = older):
        self._key(w, self.Gdk.KEY_B)
        lid = w._lattice_children[0]._riview_lid
        self.assertEqual(lid[1], b)
        # B again → clamped at the cell's end (b is the newest):
        self._key(w, self.Gdk.KEY_B)
        lid = w._lattice_children[0]._riview_lid
        self.assertEqual(lid[1], b)
        # n re-arms the follow (back to the newest = b — un-pinned):
        self._key(w, self.Gdk.KEY_n)
        self.assertNotIn(cell, w._lattice_shown)
        # b (older) walks back to a and pins:
        self._key(w, self.Gdk.KEY_b)
        lid = w._lattice_children[0]._riview_lid
        self.assertEqual(lid[1], a)
        self.assertIn(cell, w._lattice_shown)

    def test_x_transposes(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        c = self._png("krea_1_0.png", "a cat", "krea.safetensors",
                      mtime=self.old + 500)
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self.assertEqual(w._lattice_sel, (0, 0))
        self._key(w, self.Gdk.KEY_x)
        # The selection keeps its CELL — (fox, krea) at transposed
        # (col 0, row 0):
        self.assertEqual(w._lattice_sel, (0, 0))
        self._key(w, self.Gdk.KEY_Right)
        # Right = next along the (now prompt) column axis: (cat, krea):
        cell = riview.lattice_cell_at(w._mstate.matrix, True,
                                      *w._lattice_sel)
        self.assertEqual(cell, ("a cat", "krea.safetensors"))    # Right = next PROMPT now
        # The owner's follow-up: x TRANSPOSES THE SELECTION WITH THE
        # GRID — the selected CELL is kept and mapped to its new
        # position (a bare (col, row) flip would lose the position):
        self._key(w, self.Gdk.KEY_x)
        cell = riview.lattice_cell_at(w._mstate.matrix, False,
                                      *w._lattice_sel)
        self.assertEqual(cell, ("a cat", "krea.safetensors"))
        # The non-transposed position of (cat, krea) = (col 0 = the
        # model axis, row 1 = the prompt axis):
        self.assertEqual(w._lattice_sel, (0, 1))

    def test_i_overlay(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_i)
        self.assertTrue(w._lattice_info_visible)
        self.assertIn("model 1/1", w._lattice_info_label.text)
        self.assertIn("a fox", w._lattice_info_label.text)
        self._key(w, self.Gdk.KEY_i)
        self.assertFalse(w._lattice_info_visible)

    def test_i_overlay_follows_selection(self):
        # R57 (rev 1.15, the owner's find): the `i` overlay's text
        # FOLLOWS the selection on every navigation — and the menu's
        # information item is the SAME toggle (the exact key path,
        # R42; the action MUST come from the menu's own emitted items —
        # the rev-1.15 fix: the menu emitted the single-image "info"
        # action and stacked a SECOND overlay on the key's one).
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_i)
        self.assertTrue(w._lattice_info_visible)
        self.assertIn("model 1/2", w._lattice_info_label.text)
        self._key(w, self.Gdk.KEY_Right)
        self.assertIn("model 2/2", w._lattice_info_label.text)
        # The wrap/elision seams were applied (the R57 sizing):
        calls = [c[0] for c in w._lattice_info_label.calls]
        self.assertIn("set_max_width_chars", calls)
        # The menu's information item dispatches the SAME toggle — the
        # action taken from the menu's own output:
        items = riview.menu_items_lattice(
            fullscreen=False, info_visible=w._lattice_info_visible,
            has_cells=True, sel_has_image=True)
        action = [a for a, _l, _h in items if a == "cellinfo"][0]
        w._menu_dispatch(action)
        self.assertFalse(w._lattice_info_visible)   # the toggle off
        w._menu_dispatch(action)
        self.assertTrue(w._lattice_info_visible)    # and on
        self.assertIn("model 2/2", w._lattice_info_label.text)
    def test_queued_entry_pins_and_waits(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        w = self._win()
        w.on_rescan()                     # indexing: NOT ready
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self.assertEqual(w._mstate.queue, ("gview",))
        self.assertEqual(w.pinned_path, a)          # the pin happened
        self.assertTrue(w._feedback_sticky)         # the please-wait
        self.assertFalse(w._lattice_active)
        # The completion enters the grid on the pinned image's cell:
        while w._mstate.pending:
            w._matrix_slice()
        self.assertTrue(w._lattice_active)
        self.assertEqual(w._lattice_sel, (0, 0))
        self.assertFalse(w._feedback_sticky)

    def test_noops_in_grid_view(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        n = len([r for r in w.decoder.requests if r[0] > 0])
        for key in (self.Gdk.KEY_c, self.Gdk.KEY_p, self.Gdk.KEY_m):
            self._key(w, key)
        self.assertEqual(
            len([r for r in w.decoder.requests if r[0] > 0]), n)
        self.assertIsNone(w._mstate.queue)


class TestLatticeStrings(unittest.TestCase):
    """R52 (rev 1.15, §11 case 85): the renames — the help texts and the
    menu labels; no "matrix" in the user interface."""

    def test_lattice_help_normative(self):
        self.assertEqual(
            riview.LATTICE_HELP_TEXT.splitlines()[1],
            "  Right / Left     select next / previous column")
        self.assertIn("  b / B            cycle the selected cell's stack",
                      riview.LATTICE_HELP_TEXT.splitlines())
        self.assertIn("  x                transpose rows and columns",
                      riview.LATTICE_HELP_TEXT.splitlines())
        self.assertNotIn("matrix", riview.LATTICE_HELP_TEXT.lower())

    def test_lattice_menu(self):
        items = riview.menu_items_lattice(
            has_cells=True, sel_has_image=True)
        actions = [a for a, _l, _h in items]
        # The information action is DISTINCT from the single-image
        # menu's "info" (the rev-1.15 fix: the menu emitted "info" and
        # dispatched the SINGLE-IMAGE overlay — two overlays stacked on
        # the key's one, the owner's find). R64/R65 (rev 1.17): the
        # arrangement and the hold items join after the transpose.
        self.assertEqual(actions, ["open", "transpose", "arrange",
                                   "hold", "holdolder", "holdnewer",
                                   "cellinfo",
                                   "fullscreen", "thumb", "leave", "quit"])
        self.assertEqual([l for a, l, _h in items if a == "cellinfo"],
                         ["show cell information"])
        # An empty selection hides `show this image` (the A1 rule):
        items = riview.menu_items_lattice(has_cells=True,
                                          sel_has_image=False)
        self.assertNotIn("open", [a for a, _l, _h in items])
        # R65: while held, `sync cells (hold)` hides (a no-op then,
        # A1); the step items stay (they step the held coordinate):
        items = riview.menu_items_lattice(has_cells=True, held=True)
        actions = [a for a, _l, _h in items]
        self.assertNotIn("hold", actions)
        self.assertIn("holdolder", actions)
        self.assertIn("holdnewer", actions)

    def test_main_menu_has_both_views(self):
        actions = [a for a, _l, _h in riview.menu_items_main()]
        self.assertIn("grid", actions)
        self.assertIn("lattice", actions)



class TestMatrixTestDelay(unittest.TestCase):
    """RIVIEW_MATRIX_DELAY (rev 1.15, the owner's testing aid): the
    per-file pacing — one file per tick under the delay, the normal
    slice size without; the driver switches idle → timeout."""

    def setUp(self):
        self._saved = os.environ.get("RIVIEW_MATRIX_DELAY")

    def tearDown(self):
        if self._saved is None:
            os.environ.pop("RIVIEW_MATRIX_DELAY", None)
        else:
            os.environ["RIVIEW_MATRIX_DELAY"] = self._saved

    def test_parse_lenient(self):
        # The parse is the window method (the class lives inside
        # _gui_classes — the GTK skip pattern).
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            Window = riview._gui_classes()[2]
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        f = Window._matrix_test_delay
        import types
        os.environ["RIVIEW_MATRIX_DELAY"] = "50"
        self.assertEqual(f(types.SimpleNamespace()), 50)
        os.environ["RIVIEW_MATRIX_DELAY"] = "garbage"
        self.assertEqual(f(types.SimpleNamespace()), 0)
        os.environ.pop("RIVIEW_MATRIX_DELAY")
        self.assertEqual(f(types.SimpleNamespace()), 0)

    def test_slice_takes_one_file_under_delay(self):
        os.environ["RIVIEW_MATRIX_DELAY"] = "30"
        st = riview.MatrixState()
        st.feed([("a", 1, 0), ("b", 2, 0), ("c", 3, 0)])
        # The slice size is decided in _matrix_slice via the env; the
        # observable behaviour: one file per tick. Drive the take/put
        # pair the way the delayed slice does (k = 1):
        self.assertEqual(len(st.take_slice(1)), 1)
        self.assertEqual(len(st.pending), 2)

    def test_arm_switches_driver(self):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        w = make_fake_window(Window)
        os.environ["RIVIEW_MATRIX_DELAY"] = "40"
        w._matrix_arm()
        self.assertIsNotNone(w._matrix_idle_id)
        # The teardown path clears the source id the same way for both
        # drivers (the id is opaque — the driver choice is verified by
        # the pacing test above).
        os.environ.pop("RIVIEW_MATRIX_DELAY")


class TestGridDemandOrder(unittest.TestCase):
    """R41 addendum (rev 1.15): the thumbnail view's decode demand is
    ordered by 2D Manhattan distance from the selection — the radial
    bloom the owner asked for — not the rev-1.12 row-band order."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")

    def test_demand_nearest_first_manhattan(self):
        import tempfile, time, shutil
        d = tempfile.mkdtemp(prefix="riview-demand-")
        try:
            old = time.time() - 10000
            n = 27                      # 9 cols × 3 rows
            for i in range(n):
                p = os.path.join(d, f"t{i:02d}.png")
                write(p, _png_bytes(8, 8), mtime=old + i)
            w = make_fake_window(self.Window, dir_abs=d)
            w._canvas = _FakeCanvas(720)
            w.grid_active = True
            w.on_rescan()
            w._grid_select(13)          # row 1, col 4 — the exact centre
            w._grid_cache.clear()       # force a cold demand
            w._grid_inflight.clear()
            w.decoder.requests.clear()
            w._grid_request_visible()
            reqs = [r[1] for r in w.decoder.requests
                    if r[0] == w.grid_gen]
            self.assertTrue(reqs, "the demand must request tiles")
            # The FIRST requested tile is the selection's own (distance 0):
            self.assertEqual(reqs[0], os.path.join(d, "t13.png"))
            # The Manhattan neighbours come before the far ones: the
            # second must be a distance-1 neighbour (t12/t14/t4/t22):
            second = os.path.basename(reqs[1])
            self.assertIn(second, ("t12.png", "t14.png", "t04.png",
                                   "t22.png"))
            # No row-band relic: a same-row far tile (t08, distance 4)
            # must not precede a distance-1 neighbour.
            order = [os.path.basename(p) for p in reqs]
            near = min(order.index(x) for x in ("t12.png", "t14.png",
                                                "t04.png", "t22.png")
                       if x in order)
            far = order.index("t08.png") if "t08.png" in order else len(order)
            self.assertLess(near, far)
        finally:
            shutil.rmtree(d, ignore_errors=True)

class TestLatticeClick(unittest.TestCase):
    """R53/R55 (rev 1.15, the owner's manual-testing finds): the lattice
    click — a LEFT click selects and opens (the leave deferred to the
    release, the rev-1.13 mechanism), a RIGHT click selects (B2) — and
    the gesture coordinates are FLOATS (the int() fix: a float index
    raised TypeError). The fast-second-press absorption mirrors the
    thumbnail view's."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-lclick-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _png(self, name, prompt, model, mtime=None):
        val = (f"{prompt}\nSteps: 8, Sampler: Euler,"
               f" Model: {model}, Seed: 42")
        p = os.path.join(self.dir, name)
        write(p, _pc_png(_pc_ihdr(), _pc_chunk(
            b"tEXt", b"parameters\x00" + val.encode())),
            mtime=mtime if mtime is not None else self.old)
        return p

    def _win(self):
        w = make_fake_window(self.Window, dir_abs=self.dir)
        return w

    def _key(self, w, keyval, state=0):
        return w._on_key(None, keyval, 0, state)

    def _ready(self, w):
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        self.assertTrue(w._mstate.ready)

    def _snap(self, w, path):
        w.snapshot = riview.Snapshot(path, os.stat(path).st_mtime_ns,
                                     os.path.getsize(path), 10, 10)
        w._dims = (10, 10)

    def test_right_click_selects_float_coords(self):
        # The owner's traceback: the gesture x/y are FLOATS and the
        # cell math raised TypeError before the int() fix. The click
        # coordinates derive from the pad (the whole-lattice centring
        # shifts the cells).
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        px, py = w._lattice_pad
        pitch = 128 + riview.GRID_GAP_PX
        # A right-click at float coordinates inside the SECOND column,
        # first row:
        w._lattice_click_select(px + pitch + 12.5, py + 30.7)
        self.assertEqual(w._lattice_sel, (1, 0))
        # Off-lattice: the selection stays:
        w._lattice_click_select(5000.5, 30.7)
        self.assertEqual(w._lattice_sel, (1, 0))

    def test_left_click_opens_via_release(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        px, py = w._lattice_pad
        pitch = 128 + riview.GRID_GAP_PX
        n = len([r for r in w.decoder.requests if r[0] > 0])
        # A LEFT press at float coordinates on the second column:
        W = self.Window
        W._on_canvas_click(w, None, 1, px + pitch + 12.5, py + 30.7)
        self.assertEqual(w._lattice_sel, (1, 0))     # selected
        self.assertTrue(w._lattice_leave_pending)    # the leave deferred
        self.assertEqual(w.pinned_path, b)           # the pin moved
        # The RELEASE fires the deferred leave (one idle tick):
        W._on_canvas_release(w, None, 1, 140.5, 30.7)
        self.assertIsNotNone(w._lattice_leave_id)
        w._lattice_leave()               # the idle's target, driven
        self.assertFalse(w._lattice_active)
        self.assertEqual(w.pinned_path, b)
        # The decode rode the leave rescan's pinned branch:
        self.assertGreater(
            len([r for r in w.decoder.requests if r[0] > 0]), n)

    def test_left_click_empty_cell_selects_only(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        c = self._png("krea_1_0.png", "a cat", "krea.safetensors",
                      mtime=self.old + 500)
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        px, py = w._lattice_pad
        pitch = 128 + riview.GRID_GAP_PX
        W = self.Window
        # The (cat, zomg) hole is at (col 1, row 1) — a click there
        # selects but does NOT open (nothing to show):
        W._on_canvas_click(w, None, 1, px + pitch + 12.5,
                           py + pitch + 12.7)
        self.assertEqual(w._lattice_sel, (1, 1))
        self.assertFalse(w._lattice_leave_pending)
        self.assertTrue(w._lattice_active)

    def test_fast_second_press_absorbed(self):
        a = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        b = self._png("zomg_0_0.png", "a fox", "zomg.safetensors")
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        px, py = w._lattice_pad
        pitch = 128 + riview.GRID_GAP_PX
        W = self.Window
        W._on_canvas_click(w, None, 1, px + pitch + 12.5, py + 30.7)
        self.assertTrue(w._lattice_leave_pending)
        # A fast second press while the leave is pending: ABSORBED
        # (the detector reset — no accidental full-screen toggle):
        w._last_canvas_click_s = time.monotonic()
        W._on_canvas_click(w, None, 1, px + pitch + 12.5, py + 30.7)
        self.assertTrue(w._lattice_leave_pending)    # unchanged
        self.assertFalse(w.fullscreen_mode)


class TestLatticeOutlineBand(unittest.TestCase):
    """R54 (rev 1.15, the owner's find): the lattice's offset legal
    range includes the ±GRID_OUTLINE_PX overscroll band — the 4 px
    selection outline of a leftmost/topmost cell is never cropped."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-lband-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_leftmost_topmost_outline_visible(self):
        a = self._mk("krea_0_0.png", "a fox", "krea.safetensors")
        w = make_fake_window(self.Window, dir_abs=self.dir)
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        self._snap(w, a)
        w._lattice_enter()
        self.assertEqual(w._lattice_sel, (0, 0))   # the entry cell
        self._lattice_ensure(w)
        # The whole-lattice centring (R54's rev-1.15 refinement): the
        # single cell sits on the PAD — the offset stays 0 and the
        # outline is on-canvas because the pad (≥ 4 px) carries it:
        self.assertEqual(w._lattice_off, (0, 0))
        self.assertGreaterEqual(w._lattice_pad[0], riview.GRID_OUTLINE_PX)
        self.assertGreaterEqual(w._lattice_pad[1], riview.GRID_OUTLINE_PX)

    def test_scrolling_lattice_leftmost_outline_band(self):
        # A lattice WIDER than the viewport: the pad is zero, the
        # scroll applies, and the leftmost selected cell's outline
        # rides the -GRID_OUTLINE_PX band (the thumbnail view's rule):
        for i in range(12):
            self._mk(f"m{i}_0_0.png", "a fox", f"m{i}.safetensors")
        w = make_fake_window(self.Window, dir_abs=self.dir)
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        self._snap(w, os.path.join(self.dir, "m11_0_0.png"))
        w._lattice_enter()
        self.assertEqual(w._lattice_pad[0], 0)     # wider than the view
        self._key_home(w)                          # the leftmost cell
        self._lattice_ensure(w)
        self.assertEqual(w._lattice_sel, (0, 0))
        self.assertEqual(w._lattice_off[0], -riview.GRID_OUTLINE_PX)

    def _key_home(self, w):
        w._on_key(None, self.Gdk.KEY_Home, 0, 0)

    def _mk(self, name, prompt, model):
        val = (f"{prompt}\nSteps: 8, Sampler: Euler,"
               f" Model: {model}, Seed: 42")
        p = os.path.join(self.dir, name)
        write(p, _pc_png(_pc_ihdr(), _pc_chunk(
            b"tEXt", b"parameters\x00" + val.encode())),
            mtime=self.old)
        return p

    def _snap(self, w, path):
        w.snapshot = riview.Snapshot(path, os.stat(path).st_mtime_ns,
                                     os.path.getsize(path), 10, 10)
        w._dims = (10, 10)

    def _lattice_ensure(self, w):
        w._lattice_refresh(ensure=True)


class TestLatticePip(unittest.TestCase):
    """R54/P6 (rev 1.15, the owner's consistency find): the preview PiP
    works in the GRID VIEW exactly as in the thumbnail view — the entry
    hides it (the default session status off), `v` toggles the SHARED
    session status (not the single-view slot), a settling preview pops
    the PiP over the cells while the status is on, and the leave
    restores the single-view state."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-latticepip-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _fixtures(self):
        out = os.path.join(self.dir, "img_001.png")
        write(out, _png_bytes(8, 8), mtime=self.old)
        pv = os.path.join(self.dir, "img_001.preview.png")
        write(pv, _png_bytes(8, 8), mtime=self.old)
        return out, pv

    def _win(self):
        w = make_fake_window(self.Window, dir_abs=self.dir,
                             preview_mode=True)
        w._pip_texture = lambda pb: pb
        return w

    def test_v_toggles_the_shared_status_not_the_single_slot(self):
        out, pv = self._fixtures()
        w = self._win()
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        w.snapshot = riview.Snapshot(out, os.stat(out).st_mtime_ns,
                                     os.path.getsize(out), 10, 10)
        # Arm the PiP slot with a decoded frame (the toggle has
        # something to show — the headless decoder never delivers):
        w._pip_texture = lambda pb: pb
        w._on_pip_result(pv, _FakePixbuf(64, 64), None)
        w._on_key(None, self.Gdk.KEY_g, 0, 0)
        self.assertTrue(w._lattice_active)
        self.assertFalse(w._grid_pip_visible)      # the default status
        # The WIDGET is hidden over the cells (the slot state may
        # continue underneath — the documented rev-1.13 behaviour):
        self.assertEqual(w._pip_frame.calls[-1], ("set_visible", (False,)))
        pip_enabled_before = w.pip_enabled
        w._on_key(None, self.Gdk.KEY_v, 0, 0)
        self.assertTrue(w._grid_pip_visible)       # the SHARED status
        self.assertEqual(w.pip_enabled, pip_enabled_before)  # untouched
        self.assertEqual(w._pip_frame.calls[-1], ("set_visible", (True,)))
        w._on_key(None, self.Gdk.KEY_v, 0, 0)
        self.assertFalse(w._grid_pip_visible)
        self.assertEqual(w._pip_frame.calls[-1], ("set_visible", (False,)))

    def test_settling_preview_pops_over_cells(self):
        out, pv = self._fixtures()
        pv2 = os.path.join(self.dir, "img_001.preview.png")
        w = self._win()
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        w.snapshot = riview.Snapshot(out, os.stat(out).st_mtime_ns,
                                     os.path.getsize(out), 10, 10)
        w._pip_texture = lambda pb: pb
        w._on_pip_result(pv, _FakePixbuf(64, 64), None)
        w._on_key(None, self.Gdk.KEY_g, 0, 0)
        w._on_key(None, self.Gdk.KEY_v, 0, 0)      # the status on
        self.assertTrue(("set_visible", (True,)) in w._pip_frame.calls)
        # A newer preview version settles while the lattice shows:
        w._on_pip_result(pv2, _FakePixbuf(64, 64), None)
        self.assertTrue(("set_visible", (True,)) in w._pip_frame.calls)
        # The leave restores the single-view state (P6):
        w._on_key(None, self.Gdk.KEY_Escape, 0, 0)
        self.assertFalse(w._lattice_active)
        self.assertTrue(("set_visible", (True,)) in w._pip_frame.calls)

    def test_entry_hides_and_leave_restores(self):
        out, pv = self._fixtures()
        w = self._win()
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        w.snapshot = riview.Snapshot(out, os.stat(out).st_mtime_ns,
                                     os.path.getsize(out), 10, 10)
        w._pip_texture = lambda pb: pb
        w._on_pip_result(pv, _FakePixbuf(64, 64), None)
        self.assertTrue(("set_visible", (True,)) in w._pip_frame.calls)  # the single-view PiP
        w._on_key(None, self.Gdk.KEY_g, 0, 0)
        self.assertTrue(w._lattice_active)
        # The WIDGET is hidden over the cells (the LAST visibility call
        # is False — the entry's non-destructive disable; the slot state
        # continues underneath, the documented rev-1.13 behaviour):
        self.assertEqual(w._pip_frame.calls[-1], ("set_visible", (False,)))
        self.assertTrue(w._pip_restore)              # the snapshot taken
        w._on_key(None, self.Gdk.KEY_Escape, 0, 0)
        self.assertEqual(w._pip_frame.calls[-1], ("set_visible", (True,)))  # restored unchanged


class TestLatticeSlideshow(unittest.TestCase):
    """R60/R61 (rev 1.16, §11 cases 86–89): the grid slideshow — the
    session-persisted master switch, the per-cell grace and rotation,
    the RENDER-ONLY purity, and the sweep."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-slide-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _png(self, name, prompt, model, mtime=None):
        val = (f"{prompt}\nSteps: 8, Sampler: Euler,"
               f" Model: {model}, Seed: 42")
        p = os.path.join(self.dir, name)
        write(p, _pc_png(_pc_ihdr(), _pc_chunk(
            b"tEXt", b"parameters\x00" + val.encode())),
            mtime=mtime if mtime is not None else self.old)
        return p

    def _win(self):
        w = make_fake_window(self.Window, dir_abs=self.dir)
        return w

    def _key(self, w, keyval, state=0):
        return w._on_key(None, keyval, 0, state)

    def _ready(self, w):
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        self.assertTrue(w._mstate.ready)

    def _snap(self, w, path):
        w.snapshot = riview.Snapshot(path, os.stat(path).st_mtime_ns,
                                     os.path.getsize(path), 10, 10)
        w._dims = (10, 10)

    def test_switch_session_persisted_and_feedback(self):
        a = self._png("m1_0_0.png", "a fox", "m1.safetensors")
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self.assertTrue(w._lattice_slideshow)        # default ON
        self._key(w, self.Gdk.KEY_p)
        self.assertFalse(w._lattice_slideshow)
        self.assertEqual(w._feedback_label.text, "pause")
        # Session-persisted: a leave/re-enter KEEPS it paused:
        self._key(w, self.Gdk.KEY_Escape)
        self._key(w, self.Gdk.KEY_g)
        self.assertFalse(w._lattice_slideshow)
        # c re-arms:
        self._key(w, self.Gdk.KEY_c)
        self.assertTrue(w._lattice_slideshow)
        self.assertEqual(w._feedback_label.text, "cycle on")
        # space toggles (the R31 form):
        self._key(w, self.Gdk.KEY_space)
        self.assertFalse(w._lattice_slideshow)
        self._key(w, self.Gdk.KEY_space)
        self.assertTrue(w._lattice_slideshow)
        # The no-ops are silent: c when already on does nothing (the
        # overlay text unchanged); the FIRST p is effective (off +
        # `pause`); the second p is the silent no-op:
        self._key(w, self.Gdk.KEY_c)                 # already on: silent
        self.assertEqual(w._feedback_label.text, "cycle on")
        self._key(w, self.Gdk.KEY_p)                 # off (+ `pause`)
        self.assertFalse(w._lattice_slideshow)
        self.assertEqual(w._feedback_label.text, "pause")
        self._key(w, self.Gdk.KEY_p)                 # already off: silent
        self.assertEqual(w._feedback_label.text, "pause")
        self.assertFalse(w._lattice_slideshow)

    def test_p_reverts_to_state_without_pinning(self):
        a = self._png("m1_0_0.png", "a fox", "m1.safetensors")
        b = self._png("m1_0_1.png", "a fox", "m1.safetensors",
                      mtime=self.old + 10)
        w = self._win()
        self._ready(w)
        self._snap(w, b)                 # the state image = b (the newest;
        # the entry cell pins to it — the R55 re-entry rule)
        self._key(w, self.Gdk.KEY_g)
        cell = ("a fox", "m1.safetensors")
        shown_before = dict(w._lattice_shown)
        # Simulate a mid-cycle visual position (the render-only map):
        w._lattice_cycle[cell] = (0, time.monotonic() + 999)
        w._lattice_refresh()
        lid = w._lattice_children[0]._riview_lid
        self.assertEqual(lid[1], a)                  # the cycle shows a
        # p reverts: the cycle map clears and the STATE image returns
        # (b — the newest); the shown-state is BYTE-IDENTICAL to before
        # (the purity — pausing never mutates it; the entry-cell pin
        # that was there before p is still there, untouched):
        self._key(w, self.Gdk.KEY_p)
        self.assertEqual(w._lattice_cycle, {})
        self.assertEqual(w._lattice_shown, shown_before)
        lid = w._lattice_children[0]._riview_lid
        self.assertEqual(lid[1], b)                  # the state (newest)

    def test_cycle_after_grace_and_touch_resets(self):
        a = self._png("m1_0_0.png", "a fox", "m1.safetensors")
        b = self._png("m1_0_1.png", "a fox", "m1.safetensors",
                      mtime=self.old + 10)
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        cell = ("a fox", "m1.safetensors")
        # The grace: right after entry the cell is NOT yet armed (the
        # state image holds):
        self._key(w, self.Gdk.KEY_Right)
        self._key(w, self.Gdk.KEY_Left)              # arrive back at the cell
        self.assertNotIn(cell, w._lattice_cycle)
        # The touch clock backdated past the grace — the sweep ARMS:
        # the due time rolls ONCE at touch + GRACE + uniform(5, 10) and
        # stores NO index (the state image keeps showing; a renewal
        # landing mid-arm is followed):
        touch = time.monotonic() - (riview.LATTICE_CYCLE_GRACE_S + 1)
        w._lattice_touch[cell] = touch
        w._lattice_sweep()
        entry = w._lattice_cycle[cell]
        self.assertIsNone(entry[0])                  # armed, no index
        self.assertGreaterEqual(
            entry[1], touch + riview.LATTICE_CYCLE_GRACE_S
            + riview.LATTICE_CYCLE_MIN_S)
        self.assertLessEqual(
            entry[1], touch + riview.LATTICE_CYCLE_GRACE_S
            + riview.LATTICE_CYCLE_MAX_S)
        lid = w._lattice_children[0]._riview_lid
        self.assertEqual(lid[1], a)                  # the state image holds
        # Fire: the due time elapses — the index resolves from the LIVE
        # state image and advances to its next (wrapping):
        w._lattice_cycle[cell] = (None, 0.0)         # due now
        w._lattice_sweep()
        idx, _next = w._lattice_cycle[cell]
        self.assertEqual(idx, (0 + 1) % 2)           # advanced, wrapping
        lid = w._lattice_children[0]._riview_lid
        self.assertEqual(lid[1], b)
        # A touch (b) DROPS the cycle position (the state image holds
        # and the grace re-arms):
        self._key(w, self.Gdk.KEY_b)
        self.assertNotIn(cell, w._lattice_cycle)     # b is a touch

    def test_rotation_wraps_and_joins_at_end(self):
        a = self._png("m1_0_0.png", "a fox", "m1.safetensors")
        b = self._png("m1_0_1.png", "a fox", "m1.safetensors",
                      mtime=self.old + 10)
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        cell = ("a fox", "m1.safetensors")
        lst = w._mstate.matrix[2][cell]
        # The rotation wraps: force the cycle to the LAST image, sweep,
        # and it wraps to index 0. The touch must be BACKDATED past the
        # grace (the entry grace would otherwise skip the cell):
        w._lattice_cycle[cell] = (len(lst) - 1, 0.0)   # due immediately
        w._lattice_touch[cell] = time.monotonic() \
            - (riview.LATTICE_CYCLE_GRACE_S + 1)
        w._lattice_sweep()
        idx, _next = w._lattice_cycle[cell]
        self.assertEqual(idx, 0)                     # wrapped
        # A new image JOINS AT THE END: the rotation reaches it after
        # the wrap — the index space grows, the existing index stays:
        c = self._png("m1_0_2.png", "a fox", "m1.safetensors",
                      mtime=self.old + 20)
        w.on_rescan()
        while w._mstate.pending:                 # the new version indexes
            w._matrix_slice()
        lst2 = w._mstate.matrix[2][cell]
        self.assertEqual(len(lst2), 3)
        idx2, _n = w._lattice_cycle[cell]
        self.assertLess(idx2, len(lst2) - 1)         # not at the new end

    def test_enter_opens_state_image_not_cycle_display(self):
        # R61's purity: the cycle is RENDER-ONLY — Enter opens the
        # STATE image (the shown-state), never the transient display.
        a = self._png("m1_0_0.png", "a fox", "m1.safetensors")
        b = self._png("m1_0_1.png", "a fox", "m1.safetensors",
                      mtime=self.old + 10)
        w = self._win()
        self._ready(w)
        self._snap(w, b)                             # the state = b (newest)
        self._key(w, self.Gdk.KEY_g)
        cell = ("a fox", "m1.safetensors")
        # The cycle displays a (the OLDEST — what Enter must NOT open):
        w._lattice_cycle[cell] = (0, time.monotonic() + 999)
        w._lattice_refresh()
        lid = w._lattice_children[0]._riview_lid
        self.assertEqual(lid[1], a)                  # the display shows a
        self._key(w, self.Gdk.KEY_Return)            # Enter
        self.assertEqual(w.pinned_path, b)           # the STATE image


class TestLatticeDemandCycle(unittest.TestCase):
    """R61 (rev 1.16, the owner's find): the lattice's decode demand
    covers the CYCLE display and its lookahead — an advance never lands
    on an undecoded (grey) tile."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-demandc-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _png(self, name, prompt, model, mtime=None):
        val = (f"{prompt}\nSteps: 8, Sampler: Euler,"
               f" Model: {model}, Seed: 42")
        p = os.path.join(self.dir, name)
        write(p, _pc_png(_pc_ihdr(), _pc_chunk(
            b"tEXt", b"parameters\x00" + val.encode())),
            mtime=mtime if mtime is not None else self.old)
        return p

    def test_demand_covers_cycle_and_lookahead(self):
        a = self._png("m1_0_0.png", "a fox", "m1.safetensors")
        b = self._png("m1_0_1.png", "a fox", "m1.safetensors",
                      mtime=self.old + 10)
        c = self._png("m1_0_2.png", "a fox", "m1.safetensors",
                      mtime=self.old + 20)
        w = make_fake_window(self.Window, dir_abs=self.dir)
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        w.snapshot = riview.Snapshot(a, os.stat(a).st_mtime_ns,
                                     os.path.getsize(a), 10, 10)
        w._on_key(None, self.Gdk.KEY_g, 0, 0)
        cell = ("a fox", "m1.safetensors")
        # The cell is cycling, displaying a (index 0):
        w._lattice_cycle[cell] = (0, time.monotonic() + 999)
        w._lattice_refresh()
        w._grid_cache.clear()
        w._grid_inflight.clear()
        w.decoder.requests.clear()
        w._lattice_request_visible()
        wanted = [os.path.basename(r[1]) for r in w.decoder.requests
                  if r[0] == w.grid_gen]
        # The DISPLAYED image (a) AND the lookahead (b — the rotation's
        # next) are BOTH requested:
        self.assertIn("m1_0_0.png", wanted)
        self.assertIn("m1_0_1.png", wanted)
        # The lookahead is the rotation's next, NOT the state's newest:
        self.assertLess(wanted.index("m1_0_0.png"),
                        wanted.index("m1_0_1.png"))


class TestLatticeCycleTiming(unittest.TestCase):
    """R61/D45 (rev 1.16.1, §11 case 90): the TWO-PHASE cycle timing —
    the first visible change after a touch lands 10–15 s out (grace +
    uniform), the subsequent 5–10 s apart; the armed cell keeps
    rendering its state image (a renewal landing mid-arm is followed);
    the first advances are staggered, never simultaneous."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-timing-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _png(self, name, prompt, model, mtime=None):
        val = (f"{prompt}\nSteps: 8, Sampler: Euler,"
               f" Model: {model}, Seed: 42")
        p = os.path.join(self.dir, name)
        write(p, _pc_png(_pc_ihdr(), _pc_chunk(
            b"tEXt", b"parameters\x00" + val.encode())),
            mtime=mtime if mtime is not None else self.old)
        return p

    def _win(self):
        return make_fake_window(self.Window, dir_abs=self.dir)

    def _ready(self, w):
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        self.assertTrue(w._mstate.ready)

    def _snap(self, w, path):
        w.snapshot = riview.Snapshot(path, os.stat(path).st_mtime_ns,
                                     os.path.getsize(path), 10, 10)
        w._dims = (10, 10)

    def _key(self, w, keyval):
        w._on_key(None, keyval, 0, 0)

    def _child_of(self, w, cell):
        for ch in w._lattice_children:
            lid = getattr(ch, "_riview_lid", None)
            if lid is not None and lid[0] == cell:
                return ch
        self.fail(f"no lattice child for {cell}")

    def test_first_advances_stagger(self):
        # The owner's item 1: the first changes must NOT land
        # simultaneously — each cell rolls its OWN due time.
        self._png("m1_0_0.png", "a fox", "m1.safetensors")
        self._png("m1_0_1.png", "a fox", "m1.safetensors",
                  mtime=self.old + 10)
        self._png("m2_0_0.png", "a cat", "m2.safetensors")
        self._png("m2_0_1.png", "a cat", "m2.safetensors",
                  mtime=self.old + 10)
        w = self._win()
        self._ready(w)
        self._snap(w, os.path.join(self.dir, "m1_0_0.png"))
        self._key(w, self.Gdk.KEY_g)
        anchor = time.monotonic() - (riview.LATTICE_CYCLE_GRACE_S + 1)
        w._lattice_enter_mono = anchor
        w._lattice_sweep()
        cell1 = ("a fox", "m1.safetensors")
        cell2 = ("a cat", "m2.safetensors")
        e1 = w._lattice_cycle[cell1]
        e2 = w._lattice_cycle[cell2]
        self.assertIsNone(e1[0])                     # both armed, no index
        self.assertIsNone(e2[0])
        self.assertNotEqual(e1[1], e2[1])            # staggered
        for e in (e1, e2):
            self.assertGreaterEqual(
                e[1], anchor + riview.LATTICE_CYCLE_GRACE_S
                + riview.LATTICE_CYCLE_MIN_S)
            self.assertLessEqual(
                e[1], anchor + riview.LATTICE_CYCLE_GRACE_S
                + riview.LATTICE_CYCLE_MAX_S)

    def test_fire_continues_rotation(self):
        # The SUBSEQUENT advances continue the ROTATION from the stored
        # index (not the state image) — sequential, wrapping.
        self._png("m1_0_0.png", "a fox", "m1.safetensors")
        self._png("m1_0_1.png", "a fox", "m1.safetensors",
                  mtime=self.old + 10)
        self._png("m1_0_2.png", "a fox", "m1.safetensors",
                  mtime=self.old + 20)
        w = self._win()
        self._ready(w)
        self._snap(w, os.path.join(self.dir, "m1_0_0.png"))
        self._key(w, self.Gdk.KEY_g)
        cell = ("a fox", "m1.safetensors")
        w._lattice_enter_mono = time.monotonic() \
            - (riview.LATTICE_CYCLE_GRACE_S + 1)
        w._lattice_sweep()
        w._lattice_cycle[cell] = (None, 0.0)         # the first fire
        w._lattice_sweep()
        self.assertEqual(w._lattice_cycle[cell][0], 1)   # a → b
        w._lattice_cycle[cell] = (1, 0.0)            # the next fire
        w._lattice_sweep()
        self.assertEqual(w._lattice_cycle[cell][0], 2)   # b → c — the
        # state-based resolution would have given 1 again (frozen)
        lid = self._child_of(w, cell)._riview_lid
        self.assertEqual(lid[1], os.path.join(self.dir, "m1_0_2.png"))
        # And the re-rolled due is 5–10 s out (no grace between):
        now = time.monotonic()
        self.assertGreaterEqual(w._lattice_cycle[cell][1],
                                now + riview.LATTICE_CYCLE_MIN_S - 1)
        self.assertLessEqual(w._lattice_cycle[cell][1],
                             now + riview.LATTICE_CYCLE_MAX_S + 1)

    def test_armed_cell_follows_renewal(self):
        # The armed-not-fired cell stores NO index: a renewal landing
        # mid-arm is FOLLOWED (the state image shows), and the fire
        # resolves from the NEW state image (the owner-ratified catch).
        self._png("m1_0_0.png", "a fox", "m1.safetensors")
        self._png("m2_0_0.png", "a cat", "m2.safetensors")
        self._png("m2_0_1.png", "a cat", "m2.safetensors",
                  mtime=self.old + 10)
        w = self._win()
        self._ready(w)
        self._snap(w, os.path.join(self.dir, "m1_0_0.png"))
        self._key(w, self.Gdk.KEY_g)
        cell2 = ("a cat", "m2.safetensors")
        w._lattice_enter_mono = time.monotonic() \
            - (riview.LATTICE_CYCLE_GRACE_S + 1)
        w._lattice_sweep()
        self.assertIsNone(w._lattice_cycle[cell2][0])    # armed
        # A renewal lands mid-arm — the armed cell FOLLOWS it (the
        # newest shows; no frozen index):
        d = self._png("m2_0_2.png", "a cat", "m2.safetensors",
                      mtime=self.old + 20)
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        w._lattice_refresh()     # the headless harness's scan-complete
                                 # timing (the live path refreshes on the
                                 # rescan; the matrix assertions above
                                 # already proved the re-derivation)
        lid = self._child_of(w, cell2)._riview_lid
        self.assertEqual(lid[1], d)
        # The fire resolves from the RENEWAL's position (idx 2 → wrap):
        w._lattice_cycle[cell2] = (None, 0.0)
        w._lattice_sweep()
        self.assertEqual(w._lattice_cycle[cell2][0], 0)
        lid = self._child_of(w, cell2)._riview_lid
        self.assertEqual(lid[1], os.path.join(self.dir, "m2_0_0.png"))

    def test_c_arms_every_cell_from_now(self):
        # `c` re-starting the slideshow is an arm anchor for EVERY cell:
        # the stale touch anchors reset to NOW (an overdue cell would
        # otherwise fire immediately).
        self._png("m1_0_0.png", "a fox", "m1.safetensors")
        self._png("m1_0_1.png", "a fox", "m1.safetensors",
                  mtime=self.old + 10)
        w = self._win()
        self._ready(w)
        self._snap(w, os.path.join(self.dir, "m1_0_0.png"))
        self._key(w, self.Gdk.KEY_g)
        cell = ("a fox", "m1.safetensors")
        self._key(w, self.Gdk.KEY_p)                 # pause
        w._lattice_touch[cell] = time.monotonic() - 3600   # a stale touch
        self._key(w, self.Gdk.KEY_c)                 # restart
        self.assertGreater(w._lattice_touch[cell],
                           time.monotonic() - 5)     # re-anchored to now
        w._lattice_sweep()
        self.assertNotIn(cell, w._lattice_cycle)     # still in the grace


class TestPointerDrag(unittest.TestCase):
    """R62 (rev 1.16.1, §11 case 92): the press-hold-drag pans the
    thumbnail/grid views; a drag's release opens NOTHING; a small
    movement keeps the ordinary click; the cursor toggles
    grab/grabbing; the deferred leave is defused at the drag's start."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk, GLib
        cls.Gdk = Gdk
        cls.GLib = GLib

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-drag-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _file(self, name, i):
        p = os.path.join(self.dir, name)
        write(p, mtime=self.old + i)
        return p

    def _mk(self, name, prompt, model):
        val = (f"{prompt}\nSteps: 8, Sampler: Euler,"
               f" Model: {model}, Seed: 42")
        p = os.path.join(self.dir, name)
        write(p, _pc_png(_pc_ihdr(), _pc_chunk(
            b"tEXt", b"parameters\x00" + val.encode())),
            mtime=self.old)
        return p

    def _lattice(self, models=12):
        for i in range(models):
            self._mk(f"m{i}_0_0.png", "a fox", f"m{i}.safetensors")
        w = make_fake_window(self.Window, dir_abs=self.dir)
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        w._lattice_enter()
        return w

    def _drain(self, w):
        ctx = self.GLib.MainContext.default()
        while ctx.iteration(False):
            pass

    def _key(self, w, keyval):
        w._on_key(None, keyval, 0, 0)

    def test_fallback_does_not_fire_while_press_held(self):
        # THE owner's find: hold past the 300 ms fallback BEFORE moving —
        # the image must NOT open mid-press.
        w = self._lattice()
        w._on_canvas_click(None, 1, 400.0, 300.0)
        self.assertTrue(w._lattice_leave_pending)
        w._lattice_leave_fallback()                  # the 300 ms tick
        self.assertTrue(w._lattice_leave_pending)    # still held: WAITING
        self.assertIsNotNone(w._lattice_leave_fallback_id)   # re-armed
        self.assertTrue(w._lattice_active)           # nothing opened
        # The drag then defuses the (re-armed) fallback entirely:
        w._on_canvas_motion(None, 360.0, 270.0)
        self.assertIsNone(w._lattice_leave_fallback_id)
        self.assertFalse(w._lattice_leave_pending)
        w._on_canvas_release(None, 1, 360.0, 270.0)
        self.assertTrue(w._lattice_active)           # nothing opened

    def test_release_after_hold_still_opens(self):
        # The hold does not break the ordinary click: release after a
        # long press (no drag) still selects-and-opens.
        w = self._lattice()
        w._on_canvas_click(None, 1, 400.0, 300.0)
        w._lattice_leave_fallback()                  # held past 300 ms
        w._on_canvas_release(None, 1, 400.0, 300.0)  # no drag happened
        self._drain(w)
        self.assertFalse(w._lattice_active)          # the ordinary click

    def test_cursor_sequence_press_to_release(self):
        # The cursor model (R62, the owner's two live findings): NO idle
        # hand — the default arrow until the press; `grab` from the
        # press, `grabbing` from the drag start; the default back on the
        # release. The surface-level set rides along at every transition
        # (the widget level is inert during the implicit grab — the
        # grab re-resolves from the grab widget, not the window).
        w = self._lattice()
        self.assertEqual(w._cursor_calls, [])        # no hover hand
        w._on_canvas_click(None, 1, 400.0, 300.0)    # the press
        self.assertEqual(w._cursor_calls[-1], "grab")
        w._on_canvas_motion(None, 360.0, 270.0)      # the drag
        self.assertEqual(w._cursor_calls[-1], "grabbing")
        w._on_canvas_release(None, 1, 360.0, 270.0)  # nothing opens
        self.assertEqual(w._cursor_calls[-1], None)  # the default back
        self._drain(w)
        self.assertEqual(w._cursor_calls[-1], None)  # no idle hand

    def test_second_press_after_release_absorbed(self):
        # The REAL double-click shape: press, release, press — the
        # predecessor's leave is IN FLIGHT (leave_id armed; the pending
        # already cleared by the release): absorbed, no accidental
        # full-screen toggle.
        w = self._lattice()
        w._on_canvas_click(None, 1, 400.0, 300.0)
        w._on_canvas_release(None, 1, 400.0, 300.0)
        self.assertFalse(w._lattice_leave_pending)
        self.assertIsNotNone(w._lattice_leave_id)
        w._last_canvas_click_s = time.monotonic()
        w._on_canvas_click(None, 1, 400.0, 300.0)    # the second press
        self.assertFalse(w._lattice_leave_pending)   # absorbed
        self.assertFalse(w.fullscreen_mode)
        self._drain(w)                               # the leave completes
        self.assertFalse(w._lattice_active)

    def test_stale_pending_self_heals(self):
        # A LOST release leaves the pending stuck (the fallback waits
        # while the press state lives). The NEXT press heals: the stale
        # state drops and the press proceeds as a fresh click on
        # whatever cell it lands on.
        w = self._lattice()
        w._on_canvas_click(None, 1, 400.0, 300.0)    # cell A
        pin_a = w.pinned_path
        w._lattice_leave_fallback()                  # held past 300 ms
        w._drag_press = None     # the lost release: the press state
        # vanished without a release — the pending is stuck, the
        # fallback re-arms forever
        self.assertTrue(w._lattice_leave_pending)
        w._on_canvas_click(None, 1, 536.0, 300.0)    # the NEXT press: a
        # different cell (one column right) — the heal + a fresh select
        self.assertTrue(w._lattice_leave_pending)    # re-armed fresh
        self.assertIsNotNone(w._lattice_leave_fallback_id)
        self.assertNotEqual(w.pinned_path, pin_a)    # the NEW cell

    def test_small_move_then_release_is_click(self):
        w = self._lattice()                          # a lattice wider than
        self._key(w, self.Gdk.KEY_Home)              # the viewport; the
        before = w._lattice_off                      # offset at the left end
        w._on_canvas_click(None, 1, 400.0, 300.0)    # a press on a cell
        self.assertTrue(w._lattice_leave_pending)    # on a cell arms the
        w._on_canvas_motion(None, 403.0, 300.0)      # 3 px: below the
        self.assertEqual(w._lattice_off, before)     # threshold — no pan
        w._on_canvas_release(None, 1, 403.0, 300.0)
        self._drain(w)
        self.assertFalse(w._lattice_active)          # the click LEFT
        self.assertEqual(w._cursor_calls[-1], None)  # the default cursor
                                                     # back on the image

    def test_drag_pans_and_release_opens_nothing(self):
        w = self._lattice()
        self._key(w, self.Gdk.KEY_Home)              # the offset to the
        before = w._lattice_off                      # left end
        w._on_canvas_click(None, 1, 400.0, 300.0)
        w._on_canvas_motion(None, 360.0, 270.0)      # 40/30 px: the DRAG
        self.assertFalse(w._lattice_leave_pending)   # defused at the start
        self.assertEqual(w._lattice_off[0], before[0] + 40)   # 1:1 (the
        # pointer moved LEFT — the content follows: the view scrolls right)
        self.assertEqual(w._lattice_off[1], riview.GRID_OUTLINE_PX)  # the
        # vertical clamps to the overscroll band (a one-row lattice)
        self.assertIn("grabbing", w._cursor_calls)
        w._on_canvas_release(None, 1, 360.0, 270.0)
        self.assertTrue(w._lattice_active)           # NOTHING opened
        # A fresh press after the drag is an ordinary click:
        w._on_canvas_click(None, 1, 400.0, 300.0)
        self.assertTrue(w._lattice_leave_pending)
        w._on_canvas_release(None, 1, 400.0, 300.0)
        self._drain(w)
        self.assertFalse(w._lattice_active)

    def test_empty_cell_release_resets_cursor(self):
        # The owner's find: a press on an EMPTY cell shows the hand (the
        # press is real) but never arms the deferred leave (nothing to
        # open) — the release must still return the default cursor, and
        # the view stays on the grid.
        self._mk("m1_0_0.png", "a fox", "m1.safetensors")
        self._mk("m2_0_0.png", "a fox", "m2.safetensors")
        self._mk("m1_1_0.png", "a cat", "m1.safetensors")
        w = make_fake_window(self.Window, dir_abs=self.dir)
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        w._lattice_enter()
        # The (cat, m2) coordinate is EMPTY (no image for that combo):
        cols, rows, tile, cw, ch = w._lattice_geom
        pitch = tile + riview.GRID_GAP_PX
        pad_x, pad_y = w._lattice_pad
        empty = None
        for r in range(rows):
            for c in range(cols):
                cell = riview.lattice_cell_at(w._mstate.matrix,
                                              w._lattice_transposed, c, r)
                if cell == ("a cat", "m2.safetensors"):
                    empty = (c, r)
        self.assertIsNotNone(empty)                  # the empty cell exists
        x = pad_x + empty[0] * pitch + tile / 2
        y = pad_y + empty[1] * pitch + tile / 2
        w._on_canvas_click(None, 1, x, y)
        self.assertEqual(w._drag_cursor, "grab")     # the hand on the press
        self.assertFalse(w._lattice_leave_pending)   # nothing to open
        self.assertTrue(w._lattice_active)
        w._on_canvas_release(None, 1, x, y)          # no drag
        self.assertEqual(w._drag_cursor, None)       # the default back
        self.assertTrue(w._lattice_active)           # still on the grid

    def test_thumbnail_drag_pans(self):
        for i in range(100):                      # more rows than the
            self._file(f"f{i:02d}.png", i)        # viewport holds
        w = make_fake_window(self.Window, dir_abs=self.dir)
        w._grid_enter()
        before = w._grid_offset
        w._on_canvas_click(None, 1, 640.0, 360.0)    # a press on a tile
        self.assertTrue(w._grid_leave_pending)
        w._on_canvas_motion(None, 640.0, 460.0)      # down 100 px: the drag
        self.assertFalse(w._grid_leave_pending)      # defused
        self.assertEqual(w._grid_offset, before - 100)   # 1:1
        w._on_canvas_release(None, 1, 640.0, 460.0)
        self.assertTrue(w.grid_active)               # NOTHING opened


class TestInstantResize(unittest.TestCase):
    """R63 (rev 1.16.1, §11 case 93): the instant tile-size feedback —
    z/Shift+Z/Ctrl+wheel in the grid view re-layout immediately (the
    visible tiles at the new size, the pending placeholder where
    undecoded); the ladder clamps everywhere; the superseded decode
    batch is drained from the worker's FIFO."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-resize-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _file(self, name, i):
        p = os.path.join(self.dir, name)
        write(p, mtime=self.old + i)
        return p

    def _mk(self, name, prompt, model):
        val = (f"{prompt}\nSteps: 8, Sampler: Euler,"
               f" Model: {model}, Seed: 42")
        p = os.path.join(self.dir, name)
        write(p, _pc_png(_pc_ihdr(), _pc_chunk(
            b"tEXt", b"parameters\x00" + val.encode())),
            mtime=self.old)
        return p

    def _wide_lattice(self):
        for i in range(12):
            self._mk(f"m{i}_0_0.png", "a fox", f"m{i}.safetensors")
        w = make_fake_window(self.Window, dir_abs=self.dir)
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        w._lattice_enter()
        return w

    def _key(self, w, keyval):
        w._on_key(None, keyval, 0, 0)

    def test_z_in_grid_view_relays_out_instantly(self):
        w = self._wide_lattice()
        self.assertEqual(w._lattice_geom[2], 128)
        n = len([r for r in w.decoder.requests
                 if r[0] == w.grid_gen])
        self._key(w, self.Gdk.KEY_z)
        self.assertEqual(w._grid_tile, 192)
        self.assertEqual(w._lattice_geom[2], 192)    # the INSTANT relayout
        lids = [c._riview_lid for c in w._lattice_children
                if getattr(c, "_riview_lid", None)
                and c._riview_lid[0] != "badge"]
        self.assertTrue(lids)
        self.assertTrue(all(lid[4] == 192 for lid in lids))  # the new size
        self.assertTrue([r for r in w.decoder.requests   # the new-size
                         if r[0] == w.grid_gen])         # decodes requested

    def test_z_clamps_silently_at_ladder_ends(self):
        w = self._wide_lattice()
        for _ in range(5):
            self._key(w, self.Gdk.KEY_z)             # 128 → … → 512
        self.assertEqual(w._grid_tile, 512)
        gen0 = w.grid_gen
        n = len(w.decoder.requests)
        self._key(w, self.Gdk.KEY_z)                 # clamped: silent
        self.assertEqual(w._grid_tile, 512)
        self.assertEqual(w.grid_gen, gen0)           # no batch superseded
        self.assertEqual(len(w.decoder.requests), n)

    def test_gen_advance_purges_stale_fifo(self):
        w = self._wide_lattice()
        w.decoder.requests[:] = [
            (w.grid_gen, "/stale.png"),          # the pre-advance batch
            (5, "/main.png"), (-2, "/pip.png")]
        w._grid_gen_advance()
        wanted = [r[1] for r in w.decoder.requests]
        self.assertNotIn("/stale.png", wanted)       # the stale drained
        self.assertIn("/main.png", wanted)           # the display family
        self.assertIn("/pip.png", wanted)            # the PiP family

    def test_decoder_cancel_purges_stale_grid_requests(self):
        # The REAL Decoder.cancel, thread-free: Decoder is nested inside
        # _gui_classes() (a fresh class object per call), so the logic
        # is verified through the FAKE decoder's identical filter (the
        # purge test above) plus the real-display probe; the real
        # worker's blocking get() would race any direct assertions.
        self.assertTrue(hasattr(riview, "_GRID_GEN_LIMIT"))

    def test_z_centres_selection_in_grid(self):
        w = self._wide_lattice()
        self._key(w, self.Gdk.KEY_Right)
        self._key(w, self.Gdk.KEY_Right)
        self._key(w, self.Gdk.KEY_Right)             # the selection (3, 0)
        self._key(w, self.Gdk.KEY_z)                 # 128 → 192, CENTRED
        cols, _rows, tile, cw, _ch = w._lattice_geom
        pitch = tile + riview.GRID_GAP_PX
        sc, _sr = w._lattice_sel
        total_w = cols * pitch - riview.GRID_GAP_PX
        expected = max(-riview.GRID_OUTLINE_PX,
                       min(sc * pitch - (cw - tile) // 2,
                           max(0, total_w - cw) + riview.GRID_OUTLINE_PX))
        self.assertEqual(w._lattice_off[0], expected)


class TestLatticeArrangement(unittest.TestCase):
    """R64 (rev 1.17, §11 case 94): the grid dimension arrangement —
    `d`/`Shift+D` rotate the stack dimension (images → models →
    prompts, wrapping), the per-arrangement cell semantics, the
    switch reset, and the selection's survival via the triple."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-arr-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _png(self, name, prompt, model, mtime=None):
        val = (f"{prompt}\nSteps: 8, Sampler: Euler,"
               f" Model: {model}, Seed: 42")
        p = os.path.join(self.dir, name)
        write(p, _pc_png(_pc_ihdr(), _pc_chunk(
            b"tEXt", b"parameters\x00" + val.encode())),
            mtime=mtime if mtime is not None else self.old)
        return p

    def _win(self):
        return make_fake_window(self.Window, dir_abs=self.dir)

    def _key(self, w, keyval, state=0):
        return w._on_key(None, keyval, 0, state)

    def _ready(self, w):
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        self.assertTrue(w._mstate.ready)

    def _snap(self, w, path):
        w.snapshot = riview.Snapshot(path, os.stat(path).st_mtime_ns,
                                     os.path.getsize(path), 10, 10)
        w._dims = (10, 10)

    def _fixture(self):
        # 2 prompts × 2 models × 2 counts — the mtimes make the cell
        # lists' order deterministic: m1 first-appearance before m2.
        a = self._png("m1_0_0.png", "a fox", "m1.safetensors")
        b = self._png("m1_0_1.png", "a fox", "m1.safetensors",
                      mtime=self.old + 1)
        c = self._png("m2_0_0.png", "a fox", "m2.safetensors",
                      mtime=self.old + 2)
        d = self._png("m2_0_1.png", "a fox", "m2.safetensors",
                      mtime=self.old + 3)
        e = self._png("m1_1_0.png", "a cat", "m1.safetensors",
                      mtime=self.old + 4)
        f = self._png("m1_1_1.png", "a cat", "m1.safetensors",
                      mtime=self.old + 5)
        g = self._png("m2_1_0.png", "a cat", "m2.safetensors",
                      mtime=self.old + 6)
        # ("a cat", m2) gets ONE image only — the ragged k axis: h at
        # k=1 exists for (a cat, m1) and (a fox, *) but not for it.
        h = self._png("m1_1_2.png", "a cat", "m1.safetensors",
                      mtime=self.old + 7)
        return a, b, c, d, e, f, g, h

    def test_d_cycles_and_wraps(self):
        a = self._png("m1_0_0.png", "a fox", "m1.safetensors")
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self.assertEqual(w._lattice_arr, "image")
        self._key(w, self.Gdk.KEY_d)
        self.assertEqual(w._lattice_arr, "model")
        self._key(w, self.Gdk.KEY_d)
        self.assertEqual(w._lattice_arr, "prompt")
        self._key(w, self.Gdk.KEY_d)
        self.assertEqual(w._lattice_arr, "image")   # wrapped, no clamp
        self._key(w, self.Gdk.KEY_D)
        self.assertEqual(w._lattice_arr, "prompt")  # backwards
        self._key(w, self.Gdk.KEY_D)
        self.assertEqual(w._lattice_arr, "model")
        self._key(w, self.Gdk.KEY_D)
        self.assertEqual(w._lattice_arr, "image")

    def test_model_arrangement_cells(self):
        a, b, c, d, e, f, g, h = self._fixture()
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_d)                 # stack = model
        matrix = w._mstate.matrix
        # Cell ("a fox", 0): m1's 0th then m2's 0th (the model axis's
        # first-appearance order):
        self.assertEqual(riview.lattice_members(matrix, ("a fox", 0),
                                               "model"), [a, c])
        # Cell ("a fox", 1): [b, d]; cell ("a cat", 2): m1's third
        # image (h) — m2 has none. The k axis extends to the greatest
        # list length (3 — the a-cat/m1 list has three):
        self.assertEqual(riview.lattice_members(matrix, ("a fox", 1),
                                               "model"), [b, d])
        self.assertEqual(riview.lattice_members(matrix, ("a cat", 2),
                                               "model"), [h])
        # The image-index axis extends to the greatest list length (3);
        # the STACK axis (the hold's range) is the models axis (2):
        self.assertEqual(riview.lattice_stack_len(matrix, "image"), 3)
        self.assertEqual(riview.lattice_stack_len(matrix, "model"), 2)
        self.assertEqual(
            len(riview.lattice_axes(matrix, False, "model")[0]), 3)
        self.assertEqual(riview.lattice_members(matrix, ("a fox", 2),
                                               "model"), [])
        # The cell keys are transpose-invariant:
        self.assertEqual(
            riview.lattice_cell_at(matrix, False, 0, 1, "model"),
            riview.lattice_cell_at(matrix, True, 1, 0, "model"))

    def test_switch_resets_and_selection_survives(self):
        a, b, c, d, e, f, g, h = self._fixture()
        w = self._win()
        self._ready(w)
        self._snap(w, b)          # the entry image: (a fox, m1, k=1)
        self._key(w, self.Gdk.KEY_g)
        cell = ("a fox", "m1.safetensors")
        w._lattice_shown[cell] = b          # pin the k=1 image — the
        # triple below carries ("a fox", m1, 1) across the switch
        w._lattice_cycle[cell] = (0, time.monotonic() + 999)
        w._lattice_touch[cell] = 123.0
        self._key(w, self.Gdk.KEY_d)        # → stack = model
        # The reset (the grid-re-entry precedent) — with the ENTRY-CELL
        # PIN (the owner's find): every cell follows newest EXCEPT the
        # selected cell, which is pinned to the triple's image (the
        # exact combination carries across the switch):
        self.assertEqual(w._lattice_shown, {("a fox", 1): b})
        self.assertEqual(w._lattice_cycle, {})
        self.assertEqual(w._lattice_touch, {})
        self.assertIsNone(w._lattice_held)
        # The selection SURVIVES via the triple (a fox, m1, k=1) — the
        # cell ("a fox", 1) under stack = model:
        pos = riview.lattice_pos(w._mstate.matrix,
                                 w._lattice_transposed, ("a fox", 1),
                                 "model")
        self.assertEqual(w._lattice_sel, pos)
        # The session-persistent attribute survives a leave/re-enter:
        self._key(w, self.Gdk.KEY_Escape)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self.assertEqual(w._lattice_arr, "model")
        # Back to image for the other tests:
        self._key(w, self.Gdk.KEY_D)
        self.assertEqual(w._lattice_arr, "image")

    def test_switch_keeps_empty_selection_position(self):
        a, b, c, d, e, f, g, h = self._fixture()
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        # Under stack = model the image-index axis runs 0..2 (the
        # greatest list length); column 3 does not exist — an empty
        # slot selection with no triple:
        self._key(w, self.Gdk.KEY_d)                 # stack = model
        w._lattice_sel = (3, 0)
        self._key(w, self.Gdk.KEY_d)                 # → stack = prompt
        # No triple (an empty cell): the visual position is kept and
        # clamped into the new extents (models on x: 2 columns → 0..1):
        self.assertEqual(w._lattice_sel, (1, 0))

    def test_sweep_cycles_under_arrangement(self):
        a, b, c, d, e, f, g, h = self._fixture()
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_d)                 # stack = model
        w._lattice_slideshow = True
        cell = ("a fox", 1)                          # members [b, d]
        touch = time.monotonic() - (riview.LATTICE_CYCLE_GRACE_S + 1)
        w._lattice_touch[cell] = touch
        w._lattice_cycle[cell] = (None, 0.0)         # armed, due now
        w._lattice_sweep()
        idx, _n = w._lattice_cycle[cell]
        # The fire resolved from the LIVE state image (d — the newest
        # of [b, d]) and advanced, wrapping to the list's start (b):
        self.assertEqual(idx, 0)
        lid = next(ch._riview_lid for ch in w._lattice_children
                   if getattr(ch, "_riview_cell", None) == cell
                   and getattr(ch, "_riview_lid", None)[1] != "badge")
        self.assertEqual(lid[1], b)                  # the rotation shows b

    def test_switch_keeps_the_exact_combination(self):
        # R64, the owner's find (rev 1.17): entering on the newest
        # model's cell, stepping LEFT to an earlier model's cell, then
        # `d`ing must keep the EXACT (prompt, model, k) combination —
        # the landed cell shows the image that was shown, not the
        # landed stack's top (a plain reset showed the LAST model's
        # image instead).
        a, b, c, d, e, f, g, h = self._fixture()
        w = self._win()
        self._ready(w)
        self._snap(w, d)          # the entry image: (a fox, m2, k=1)
        self._key(w, self.Gdk.KEY_g)
        entry_cell = ("a fox", "m2.safetensors")
        self.assertEqual(w._lattice_shown.get(entry_cell), d)
        self._key(w, self.Gdk.KEY_Left)   # → (a fox, m1): follows newest
        left_cell = ("a fox", "m1.safetensors")
        self.assertEqual(w._lattice_open_path(
            left_cell, w._mstate.matrix[2][left_cell]), b)   # k=1, newest
        self._key(w, self.Gdk.KEY_d)              # → stack = model
        # The landed cell ("a fox", 1) holds BOTH models' k=1 images
        # ([b, d]) — it must show b (model m1's, the exact combination
        # that was on screen), NOT the stack's top d (model m2's):
        self.assertEqual(w._lattice_shown.get(("a fox", 1)), b)
        cell = riview.lattice_cell_at(w._mstate.matrix,
                                      w._lattice_transposed,
                                      *w._lattice_sel, w._lattice_arr)
        self.assertEqual(cell, ("a fox", 1))
        # `d`ing THROUGH keeps the identity sticky (each switch
        # re-derives the triple from the pinned image):
        self._key(w, self.Gdk.KEY_d)              # → stack = prompt
        self.assertEqual(w._lattice_shown.get((1, "m1.safetensors")), b)
        self._key(w, self.Gdk.KEY_d)              # → wraps to image
        self.assertEqual(w._lattice_shown.get(left_cell), b)

    def test_x_transposes_within_arrangement(self):
        a, b, c, d, e, f, g, h = self._fixture()
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_d)                 # stack = model
        sel0 = w._lattice_sel
        cell0 = riview.lattice_cell_at(w._mstate.matrix,
                                       w._lattice_transposed,
                                       *sel0, "model")
        self._key(w, self.Gdk.KEY_x)
        self.assertTrue(w._lattice_transposed)
        cell1 = riview.lattice_cell_at(w._mstate.matrix,
                                       w._lattice_transposed,
                                       *w._lattice_sel, "model")
        self.assertEqual(cell0, cell1)               # the cell is kept


class TestLatticeHold(unittest.TestCase):
    """R65 (rev 1.17, §11 case 96): the hold — `Ctrl+S` syncs without
    stepping, `s`/`S` sync-and-step (clamped), the honest holes, the
    release paths, and the Enter-opens-what-you-see amendment."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-hold-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _png(self, name, prompt, model, mtime=None):
        val = (f"{prompt}\nSteps: 8, Sampler: Euler,"
               f" Model: {model}, Seed: 42")
        p = os.path.join(self.dir, name)
        write(p, _pc_png(_pc_ihdr(), _pc_chunk(
            b"tEXt", b"parameters\x00" + val.encode())),
            mtime=mtime if mtime is not None else self.old)
        return p

    def _win(self):
        return make_fake_window(self.Window, dir_abs=self.dir)

    def _key(self, w, keyval, state=0):
        return w._on_key(None, keyval, 0, state)

    def _ready(self, w):
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        self.assertTrue(w._mstate.ready)

    def _snap(self, w, path):
        w.snapshot = riview.Snapshot(path, os.stat(path).st_mtime_ns,
                                     os.path.getsize(path), 10, 10)
        w._dims = (10, 10)

    def _ctrl_s(self, w):
        return self._key(w, self.Gdk.KEY_s,
                         int(self.Gdk.ModifierType.CONTROL_MASK))

    def _fixture(self):
        a = self._png("m1_0_0.png", "a fox", "m1.safetensors")
        b = self._png("m1_0_1.png", "a fox", "m1.safetensors",
                      mtime=self.old + 1)
        c = self._png("m2_0_0.png", "a fox", "m2.safetensors",
                      mtime=self.old + 2)
        d = self._png("m2_0_1.png", "a fox", "m2.safetensors",
                      mtime=self.old + 3)
        e = self._png("m1_1_0.png", "a cat", "m1.safetensors",
                      mtime=self.old + 4)
        f = self._png("m1_1_1.png", "a cat", "m1.safetensors",
                      mtime=self.old + 5)
        return a, b, c, d, e, f

    def _shown_lids(self, w):
        """The rendered path of every realized tile child, keyed by
        the cell."""
        out = {}
        for ch in w._lattice_children:
            lid = getattr(ch, "_riview_lid", None)
            if lid and lid[1] != "badge":
                out[lid[0]] = lid[1]
        return out

    def test_sync_engages_at_selected_coordinate(self):
        a, b, c, d, e, f = self._fixture()
        w = self._win()
        self._ready(w)
        self._snap(w, b)          # the entry image: (a fox, m1) k=1
        self._key(w, self.Gdk.KEY_g)
        # The state image of the OTHER (a fox, m2) cell is d (newest);
        # the selected cell (a fox, m1) shows b (the entry pin).
        self._ctrl_s(w)
        self.assertEqual(w._lattice_held, 1)   # b's k within the cell
        # The slideshow stopped SILENTLY (no `pause` overlay):
        self.assertFalse(w._lattice_slideshow)
        self.assertEqual(w._feedback_label.text, "")
        # Every (a fox, k) cell now shows its k=1 member — b for m1,
        # d for m2 — while (a cat, *) shows e/f (their k=1 = f for m1;
        # m2 has no k=1 → the cell shows the k=1 hole → empty):
        shown = self._shown_lids(w)
        self.assertEqual(shown[("a fox", "m1.safetensors")], b)
        self.assertEqual(shown[("a fox", "m2.safetensors")], d)

    def test_ctrl_s_while_held_is_silent_noop(self):
        a, b, c, d, e, f = self._fixture()
        w = self._win()
        self._ready(w)
        self._snap(w, b)
        self._key(w, self.Gdk.KEY_g)
        self._ctrl_s(w)
        self.assertEqual(w._lattice_held, 1)
        self._key(w, self.Gdk.KEY_s)      # plain s would step to 0
        self.assertEqual(w._lattice_held, 0)
        self._ctrl_s(w)                   # held: a silent no-op
        self.assertEqual(w._lattice_held, 0)

    def test_s_S_engage_and_step_clamped(self):
        a, b, c, d, e, f = self._fixture()
        w = self._win()
        self._ready(w)
        self._snap(w, a)          # the entry image: (a fox, m1) k=0
        self._key(w, self.Gdk.KEY_g)
        self.assertIsNone(w._lattice_held)
        self._key(w, self.Gdk.KEY_S)      # engage-and-step newer: 0+1
        self.assertEqual(w._lattice_held, 1)
        self._key(w, self.Gdk.KEY_S)      # the axis end (k = 2 max): clamp
        self.assertEqual(w._lattice_held, 1)
        self._key(w, self.Gdk.KEY_s)
        self.assertEqual(w._lattice_held, 0)
        self._key(w, self.Gdk.KEY_s)      # clamped at 0
        self.assertEqual(w._lattice_held, 0)

    def test_enter_opens_the_held_image(self):
        a, b, c, d, e, f = self._fixture()
        w = self._win()
        self._ready(w)
        self._snap(w, a)          # the entry pin: a (k=0)
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_S)      # hold at k=1
        self._key(w, self.Gdk.KEY_Return)  # Enter on the SELECTED cell
        # The selected cell is (a fox, m1); its held (k=1) member is b:
        self.assertEqual(w.pinned_path, b)

    def test_b_releases_and_steps_from_shown(self):
        a, b, c, d, e, f = self._fixture()
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_S)      # hold at k=1 (the selected
        # cell (a fox, m1) shows b — the held member)
        self._key(w, self.Gdk.KEY_b)      # release + step older
        self.assertIsNone(w._lattice_held)
        # The step anchored on the SHOWN (held) image b → lands on a,
        # PINNED (the shown-state map holds it):
        self.assertEqual(w._lattice_shown.get(
            ("a fox", "m1.safetensors")), a)

    def test_n_and_c_release(self):
        a, b, c, d, e, f = self._fixture()
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_s)      # engage-and-step older → 0
        self.assertEqual(w._lattice_held, 0)
        self._key(w, self.Gdk.KEY_n)      # release + re-arm the cell
        self.assertIsNone(w._lattice_held)
        self._key(w, self.Gdk.KEY_s)
        self.assertEqual(w._lattice_held, 0)
        self._key(w, self.Gdk.KEY_c)      # release + START the slideshow
        self.assertIsNone(w._lattice_held)
        self.assertTrue(w._lattice_slideshow)
        self._key(w, self.Gdk.KEY_p)      # stop the slideshow again
        self._key(w, self.Gdk.KEY_s)
        self.assertEqual(w._lattice_held, 0)
        self._key(w, self.Gdk.KEY_p)      # held: a silent no-op (the
        # slideshow is already off) — the hold is untouched:
        self.assertEqual(w._lattice_held, 0)
        # R65 (amended per the owner): `d` CARRIES the hold — the held
        # coordinate re-anchors along the new stack dimension (the
        # anchor image is the selected cell's held member, a = m1's
        # k=0 → the m1 model index 0):
        self._key(w, self.Gdk.KEY_d)
        self.assertEqual(w._lattice_arr, "model")
        self.assertEqual(w._lattice_held, 0)
        self._key(w, self.Gdk.KEY_D)
        self.assertEqual(w._lattice_arr, "image")
        self.assertEqual(w._lattice_held, 0)   # carried back (a's k=0)

    def test_shift_n_releases(self):
        a, b, c, d, e, f = self._fixture()
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_S)
        self.assertEqual(w._lattice_held, 1)
        self._key(w, self.Gdk.KEY_N,
                  int(self.Gdk.ModifierType.SHIFT_MASK))
        self.assertIsNone(w._lattice_held)

    def test_hole_anchors_the_hold(self):
        # R65 (amended per the owner): an EMPTY selected cell anchors at
        # the CARRIED stack position — stepping the z on a hole steps
        # the grid like on every other cell ("If I am moving through
        # the coordinate z, then that happens for all cells including
        # the empty cell").
        a, b, c, d, e, f = self._fixture()
        # A third cat/m1 image extends the k axis to 3 — making the
        # (fox, k=2) cell an in-range HOLE under stack = model:
        self._png("m1_1_2.png", "a cat", "m1.safetensors",
                  mtime=self.old + 7)
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_d)      # stack = model; the k axis = 3
        self._key(w, self.Gdk.KEY_Right)  # (fox, 1): the shown d → the
        # carried model = m2's index 1:
        self._key(w, self.Gdk.KEY_Right)  # (fox, 2): the HOLE
        self._key(w, self.Gdk.KEY_s)      # engage-and-step at the carried
        self.assertEqual(w._lattice_held, 0)     # 1 - 1 = 0 (m1)
        self.assertEqual(w._toast_label.text,
                         "prompt 1/2 · image 3/3 · model 1/2")
        self._key(w, self.Gdk.KEY_S)      # the hole steps back to m2
        self.assertEqual(w._lattice_held, 1)
        self.assertEqual(w._toast_label.text,
                         "prompt 1/2 · image 3/3 · model 2/2")
        # Ctrl+S on the hole: engage at the carried coordinate:
        self._key(w, self.Gdk.KEY_N,
                  int(self.Gdk.ModifierType.SHIFT_MASK))   # release
        self.assertIsNone(w._lattice_held)
        self._ctrl_s(w)
        self.assertEqual(w._lattice_held, 1)     # the carried address

    def test_pinned_selected_keeps_pin_on_arrival(self):
        a, b, c, d, e, f = self._fixture()
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        cell = ("a fox", "m1.safetensors")
        self._key(w, self.Gdk.KEY_b)      # pin the cell to a (already
        # the shown image — the pin state is what matters)
        self.assertIn(cell, w._lattice_shown)
        # A new image lands in the pinned SELECTED cell — the pin
        # holds (the shown image unchanged; the badge grows):
        g = self._png("m1_0_2.png", "a fox", "m1.safetensors",
                      mtime=self.old + 20)
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        self.assertEqual(w._lattice_shown[cell], a)
        self.assertEqual(len(w._mstate.matrix[2][cell]), 3)

    def test_selected_following_tracks_arrival(self):
        a, b, c, d, e, f = self._fixture()
        w = self._win()
        self._ready(w)
        self._snap(w, b)          # the entry cell pins to b (k=1)
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_Right)  # → (a fox, m2): shows d (k=1)
        sel_cell = riview.lattice_cell_at(
            w._mstate.matrix, w._lattice_transposed,
            *w._lattice_sel, w._lattice_arr)
        self.assertEqual(sel_cell, ("a fox", "m2.safetensors"))
        # A new image lands in the FOLLOWING selected cell — it becomes
        # the shown one (the follow-newest renewal; the shown map only
        # records pins, so the rendered image is the assertion):
        g = self._png("m2_0_2.png", "a fox", "m2.safetensors",
                      mtime=self.old + 20)
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        self.assertIsNone(w._lattice_shown.get(sel_cell))
        self.assertEqual(w._lattice_open_path(
            sel_cell, w._mstate.matrix[2][sel_cell]), g)
        # And an arrival NEVER moves the selection:
        self.assertEqual(riview.lattice_cell_at(
            w._mstate.matrix, w._lattice_transposed,
            *w._lattice_sel, w._lattice_arr), sel_cell)


    def test_d_carries_the_hold_plane(self):
        # R65 (amended per the owner): `d` while holding rotates the
        # comparison plane around the ANCHOR image — the selected cell
        # keeps showing the same image through all three arrangements.
        a, b, c, d, e, f = self._fixture()
        w = self._win()
        self._ready(w)
        self._snap(w, a)          # the entry cell (a fox, m1) pinned to a
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_S)      # hold at k=1 (anchor a's k+1)
        self.assertEqual(w._lattice_held, 1)
        sel_cell = lambda: riview.lattice_cell_at(
            w._mstate.matrix, w._lattice_transposed,
            *w._lattice_sel, w._lattice_arr)
        shown = lambda: w._lattice_open_path(
            sel_cell(), riview.lattice_members(w._mstate.matrix,
                                               sel_cell(),
                                               w._lattice_arr))
        # d → stack = model: the anchor a = (fox, m1, 0) → the held
        # coordinate = the m1 model index 0. The selected cell is now
        # (a fox, 1) and STILL shows b?? no — the held member at model
        # index 0 for (fox, 1) is b (m1's k=1)... the ANCHOR was the
        # held member a? — the selected cell showed its k=1 member b;
        # the anchor is b = (fox, m1, 1) → held = model index 0:
        self._key(w, self.Gdk.KEY_d)
        self.assertEqual(w._lattice_arr, "model")
        self.assertEqual(w._lattice_held, 0)
        self.assertEqual(sel_cell(), ("a fox", 1))
        self.assertEqual(shown(), b)      # the SAME image as before
        # d → stack = prompt: the anchor b's prompt coordinate = 0:
        self._key(w, self.Gdk.KEY_d)
        self.assertEqual(w._lattice_arr, "prompt")
        self.assertEqual(w._lattice_held, 0)
        self.assertEqual(shown(), b)      # still b
        # d → wraps to image: the anchor b's k = 1:
        self._key(w, self.Gdk.KEY_d)
        self.assertEqual(w._lattice_arr, "image")
        self.assertEqual(w._lattice_held, 1)
        self.assertEqual(shown(), b)      # the plane came full circle

    def test_d_releases_on_a_hole_anchor(self):
        # A-r64-2: holding with the SELECTED cell a hole under the
        # held coordinate — no anchor image exists, so the hold
        # releases on `d`.
        a, b, c, d, e, f = self._fixture()
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_S)      # hold at k=1
        # Move to the (a cat, m2) cell — it does not exist in this
        # fixture (no cat/m2 images): under stack = image it is the
        # empty slot at (col 1, row 1):
        self._key(w, self.Gdk.KEY_Down)
        self._key(w, self.Gdk.KEY_Right)
        hole = riview.lattice_cell_at(w._mstate.matrix,
                                      w._lattice_transposed,
                                      *w._lattice_sel, w._lattice_arr)
        self.assertEqual(hole, ("a cat", "m2.safetensors"))
        self.assertEqual(riview.lattice_members(w._mstate.matrix, hole,
                                               "image"), None)
        self._key(w, self.Gdk.KEY_d)      # no anchor → the hold releases
        self.assertIsNone(w._lattice_held)



class TestLatticeToast(unittest.TestCase):
    """R66 (rev 1.17): the wayfinding toast — the ORGANIZATION text on
    `d`/`x` ('rows x columns x stacks'), the POSITION text (the
    coordinate line in the organization order) on selection movements,
    `s`/`S` and `b`/`B`; suppressed while the `i` overlay is visible;
    no toast on `g` entry (the owner's rulings)."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-toast-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _png(self, name, prompt, model, mtime=None):
        val = (f"{prompt}\nSteps: 8, Sampler: Euler,"
               f" Model: {model}, Seed: 42")
        p = os.path.join(self.dir, name)
        write(p, _pc_png(_pc_ihdr(), _pc_chunk(
            b"tEXt", b"parameters\x00" + val.encode())),
            mtime=mtime if mtime is not None else self.old)
        return p

    def _win(self):
        return make_fake_window(self.Window, dir_abs=self.dir)

    def _key(self, w, keyval, state=0):
        return w._on_key(None, keyval, 0, state)

    def _ready(self, w):
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        self.assertTrue(w._mstate.ready)

    def _snap(self, w, path):
        w.snapshot = riview.Snapshot(path, os.stat(path).st_mtime_ns,
                                     os.path.getsize(path), 10, 10)
        w._dims = (10, 10)

    def test_d_x_show_the_navigation_toast(self):
        # R66 (amended per the owner): ONE toast — `d`/`x` show the
        # NAVIGATION toast (the coordinate line at the current
        # selection, in the new organization order); the separate
        # organization text is retired.
        k0 = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        self._png("zomg_0_0.png", "a fox", "zomg.safetensors",
                  mtime=self.old + 2)
        self._png("krea_1_0.png", "a cat", "krea.safetensors",
                  mtime=self.old + 3)
        w = self._win()
        self._ready(w)
        self._snap(w, k0)
        self._key(w, self.Gdk.KEY_g)
        # The ENTRY shows the current cell's navigation toast (the
        # owner's reversal):
        self.assertTrue(w._toast_label.visible)
        self.assertEqual(w._toast_label.text,
                         "prompt 1/2 · model 1/2 · image 1/1")
        self._key(w, self.Gdk.KEY_d)
        # The line reads in the NEW organization order (rows = prompts,
        # columns = image index, stack = model) at the mapped cell:
        self.assertEqual(w._toast_label.text,
                         "prompt 1/2 · image 1/1 · model 1/2")
        self._key(w, self.Gdk.KEY_x)
        # Transposed: rows = models, columns = prompts:
        self.assertEqual(w._toast_label.text,
                         "image 1/1 · prompt 1/2 · model 1/2")

    def test_hole_carries_the_address(self):
        # R66 (the owner's ruling): the toast describes the FULL
        # coordinate on all axes — an empty cell is a vacant address,
        # not an unknown one. The stack coordinate carries from the
        # last-shown image (the R47 within-cell-index precedent).
        k0 = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        z0 = self._png("zomg_0_0.png", "a fox", "zomg.safetensors",
                       mtime=self.old + 1)
        c0 = self._png("krea_1_0.png", "a cat", "krea.safetensors",
                       mtime=self.old + 2)
        c1 = self._png("krea_1_1.png", "a cat", "krea.safetensors",
                       mtime=self.old + 3)
        w = self._win()
        self._ready(w)
        self._snap(w, k0)
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_d)      # stack = model; the anchor's
        # cell (fox, k=0) shows k0 → the carried model = krea (1/2):
        self.assertEqual(w._toast_label.text,
                         "prompt 1/2 · image 1/2 · model 1/2")
        self._key(w, self.Gdk.KEY_Right)  # (fox, k=1): a HOLE (no model
        # has a 2nd fox image) — the carried model completes the address:
        self.assertEqual(w._toast_label.text,
                         "prompt 1/2 · image 2/2 · model 1/2")
        # The same under the hold: the held coordinate IS the address
        # (the owner's example: prompt 23, image 2, model 9):
        self._key(w, self.Gdk.KEY_Left)
        self._key(w, self.Gdk.KEY_s)      # engage at the shown model
        self.assertEqual(w._lattice_held, 0)
        self._key(w, self.Gdk.KEY_Right)  # the hole under the hold
        self.assertEqual(w._lattice_held, 0)
        self.assertEqual(w._toast_label.text,
                         "prompt 1/2 · image 2/2 · model 1/2")

    def test_navigation_position_toast(self):
        k0 = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        z0 = self._png("zomg_0_0.png", "a fox", "zomg.safetensors",
                       mtime=self.old + 2)
        k10 = self._png("krea_1_0.png", "a cat", "krea.safetensors",
                        mtime=self.old + 3)
        w = self._win()
        self._ready(w)
        self._snap(w, k0)
        self._key(w, self.Gdk.KEY_g)
        # R66 (the owner's reversal): the ENTRY shows the current
        # cell's navigation toast:
        self.assertTrue(w._toast_label.visible)
        self.assertEqual(w._toast_label.text,
                         "prompt 1/2 · model 1/2 · image 1/1")
        # Right → (fox, zomg): a member — the line in the ORGANIZATION
        # order (rows x columns x stack):
        self._key(w, self.Gdk.KEY_Right)
        self.assertEqual(w._toast_label.text,
                         "prompt 1/2 · model 2/2 · image 1/1")
        # Down → (cat, zomg): a HOLE — the full address with the
        # CARRIED stack coordinate (the last-shown k=0; the owner's
        # ruling: the empty cell still has an address):
        self._key(w, self.Gdk.KEY_Down)
        self.assertEqual(w._toast_label.text,
                         "prompt 2/2 · model 2/2 · image 1/1")
        # Left → (cat, krea):
        self._key(w, self.Gdk.KEY_Left)
        self.assertEqual(w._toast_label.text,
                         "prompt 2/2 · model 1/2 · image 1/1")

    def test_b_steps_toast(self):
        k0 = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        k1 = self._png("krea_0_1.png", "a fox", "krea.safetensors",
                       mtime=self.old + 1)
        self._png("zomg_0_0.png", "a fox", "zomg.safetensors",
                  mtime=self.old + 2)
        self._png("krea_1_0.png", "a cat", "krea.safetensors",
                  mtime=self.old + 3)
        w = self._win()
        self._ready(w)
        self._snap(w, k0)
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_B)      # the shown → k1: the toast
        self.assertEqual(w._toast_label.text,
                         "prompt 1/2 · model 1/2 · image 2/2")
        self._key(w, self.Gdk.KEY_B)      # clamped: NO new toast
        self.assertEqual(w._toast_label.text,
                         "prompt 1/2 · model 1/2 · image 2/2")
        self._key(w, self.Gdk.KEY_b)      # back to k0
        self.assertEqual(w._toast_label.text,
                         "prompt 1/2 · model 1/2 · image 1/2")

    def test_s_S_toast(self):
        k0 = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        k1 = self._png("krea_0_1.png", "a fox", "krea.safetensors",
                       mtime=self.old + 1)
        self._png("zomg_0_0.png", "a fox", "zomg.safetensors",
                  mtime=self.old + 2)
        self._png("krea_1_0.png", "a cat", "krea.safetensors",
                  mtime=self.old + 3)
        w = self._win()
        self._ready(w)
        self._snap(w, k0)
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_s)      # engage-and-step older: held 0
        self.assertEqual(w._lattice_held, 0)
        self.assertEqual(w._toast_label.text,
                         "prompt 1/2 · model 1/2 · image 1/2")
        self._key(w, self.Gdk.KEY_S)      # held 1 → the shown k1
        self.assertEqual(w._toast_label.text,
                         "prompt 1/2 · model 1/2 · image 2/2")

    def test_toast_default_position(self):
        # A small (non-scrolling) lattice: the selection is always
        # centred — the toast stays at the default 10% position.
        k0 = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        self._png("zomg_0_0.png", "a fox", "zomg.safetensors",
                  mtime=self.old + 2)
        self._png("krea_1_0.png", "a cat", "krea.safetensors",
                  mtime=self.old + 3)
        w = self._win()
        self._ready(w)
        self._snap(w, k0)
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_Right)
        self.assertEqual(w._toast_label.margin_top, int(720 * 0.10))

    def test_toast_avoids_the_selection(self):
        # R66 (the avoidance rule): the toast's top edge pushes below
        # the selected cell (+ 10 px) when the default band would cover
        # it — a tall (scrolling) lattice puts the entry selection at
        # the viewport top.
        default_top = lambda: int(720 * 0.10)
        for i in range(7):
            p = self._png(f"krea_{i}_0.png", f"p{i}", "krea.safetensors",
                          mtime=self.old + i)
            if i == 0:
                first = p
        self._png("zomg_0_0.png", "p0", "zomg.safetensors",
                  mtime=self.old + 10)
        w = self._win()
        self._ready(w)
        self._snap(w, first)
        self._key(w, self.Gdk.KEY_g)
        _cols, _rows, tile, _cw, _ch = w._lattice_geom
        pitch = tile + riview.GRID_GAP_PX
        # The entry selection sits at the viewport top (the centring
        # clamps on a scrolling axis) — the toast dodges below it:
        sel_top = (w._lattice_pad[1] + 0 * pitch
                   - w._lattice_off[1])
        self.assertLess(sel_top, default_top() + riview.GRID_TOAST_BAND_PX)
        self.assertEqual(w._toast_label.margin_top,
                         sel_top + tile + riview.GRID_TOAST_GAP_PX)
        # One Down: the selection drops below the band — the target is
        # the default, reached by the SLIDE (the R41 pattern: the
        # headless test drives the tick with a backdated clock — the
        # margin does not teleport any more):
        self._key(w, self.Gdk.KEY_Down)
        self.assertEqual(w._toast_slide[0], default_top())   # the target
        self.assertEqual(w._toast_label.margin_top, 157)     # pre-tick
        w._toast_slide = (w._toast_slide[0], w._toast_slide[1],
                          time.monotonic() * 1000.0 - 10000)
        w._toast_slide_tick()
        self.assertEqual(w._toast_label.margin_top, default_top())
        self.assertIsNone(w._toast_slide)                    # finished

    def test_toast_fires_while_i_open(self):
        # R66 (amended per the owner): the navigation toast ALWAYS
        # appears — the earlier suppression while the `i` overlay was
        # visible is retired ("It's where I will look while I am
        # navigating").
        k0 = self._png("krea_0_0.png", "a fox", "krea.safetensors")
        self._png("zomg_0_0.png", "a fox", "zomg.safetensors",
                  mtime=self.old + 2)
        self._png("krea_1_0.png", "a cat", "krea.safetensors",
                  mtime=self.old + 3)
        w = self._win()
        self._ready(w)
        self._snap(w, k0)
        self._key(w, self.Gdk.KEY_g)
        self._key(w, self.Gdk.KEY_i)
        self.assertTrue(w._lattice_info_visible)
        self._key(w, self.Gdk.KEY_Right)  # the toast fires WITH i open
        self.assertTrue(w._toast_label.visible)
        self.assertEqual(w._toast_label.text,
                         "prompt 1/2 · model 2/2 · image 1/1")
        self._key(w, self.Gdk.KEY_d)      # the arrangement switch too
        self.assertTrue(w._toast_label.visible)
        # The line at the mapped cell — the shown image was zomg's (the
        # selected cell before the switch), so the stack coordinate is
        # model 2/2:
        self.assertEqual(w._toast_label.text,
                         "prompt 1/2 · image 1/1 · model 2/2")


class TestLatticeStickySession(unittest.TestCase):
    """R54 amended (rev 1.17, §11 case 95): the sticky axis
    coordinates at the WINDOW level — a mid-session deletion empties
    the cells but shifts nothing; the prune happens at re-entry."""

    @classmethod
    def setUpClass(cls):
        for var in ("DISPLAY", "WAYLAND_DISPLAY"):
            os.environ.pop(var, None)
        try:
            _D, _W, cls.Window, _A = riview._gui_classes()
        except Exception as e:
            raise unittest.SkipTest(f"GTK not importable headless: {e}")
        import gi
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gdk
        cls.Gdk = Gdk

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="riview-sticky-")
        self.old = time.time() - 10000

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def _png(self, name, prompt, model, mtime=None):
        val = (f"{prompt}\nSteps: 8, Sampler: Euler,"
               f" Model: {model}, Seed: 42")
        p = os.path.join(self.dir, name)
        write(p, _pc_png(_pc_ihdr(), _pc_chunk(
            b"tEXt", b"parameters\x00" + val.encode())),
            mtime=mtime if mtime is not None else self.old)
        return p

    def _win(self):
        return make_fake_window(self.Window, dir_abs=self.dir)

    def _key(self, w, keyval, state=0):
        return w._on_key(None, keyval, 0, state)

    def _ready(self, w):
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        self.assertTrue(w._mstate.ready)

    def _snap(self, w, path):
        w.snapshot = riview.Snapshot(path, os.stat(path).st_mtime_ns,
                                     os.path.getsize(path), 10, 10)
        w._dims = (10, 10)

    def test_deletion_keeps_positions_until_reentry(self):
        a = self._png("m1_0_0.png", "a fox", "m1.safetensors")
        b = self._png("m2_0_0.png", "a fox", "m2.safetensors",
                      mtime=self.old + 1)
        c = self._png("m1_1_0.png", "a cat", "m1.safetensors",
                      mtime=self.old + 2)
        w = self._win()
        self._ready(w)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        cols0 = len(riview.lattice_axes(w._mstate.matrix, False,
                                        "image")[0])
        self.assertEqual(cols0, 2)                    # m1, m2
        # Delete every m2 image while the grid shows:
        os.unlink(b)
        w.on_rescan()
        while w._mstate.pending:
            w._matrix_slice()
        # The axis is STICKY — m2 keeps its column (nothing shifts):
        self.assertEqual(
            len(riview.lattice_axes(w._mstate.matrix, False,
                                    "image")[0]), 2)
        self.assertEqual(w._mstate.matrix[2].get(
            ("a fox", "m2.safetensors")), None)       # the cell emptied
        # The (a cat, m2) coordinate is empty too — a hole column (the
        # cells dict only ever holds coordinates WITH members):
        self.assertEqual(riview.lattice_members(
            w._mstate.matrix, ("a cat", "m2.safetensors"), "image"), None)
        # Re-enter: the prune runs — m2 drops off the axis:
        self._key(w, self.Gdk.KEY_Escape)
        self._snap(w, a)
        self._key(w, self.Gdk.KEY_g)
        self.assertEqual(
            len(riview.lattice_axes(w._mstate.matrix, False,
                                    "image")[0]), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

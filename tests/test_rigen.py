#!/usr/bin/env python3
"""rigen test suite — mirrors RIGEN-SW-SPECIFICATION.md §11.

Run:  python3 tests/test_rigen.py [-v]
"""

import base64
import glob
import json
import os
import re
import shutil
import signal
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RIGEN = ROOT / "rigen"
MOCK = Path(__file__).resolve().parent / "mock_lemond.py"
FAKE_SD = Path(__file__).resolve().parent / "fake_sd_server.py"

PNG_SIG = b"\x89PNG\r\n\x1a\n"
AMAZING_RENDER = "AmazingRender\u2011XL\u2011v14"  # display name with U+2011

# ---------------------------------------------------------------------------
# The GPU-busy gate (the owner's request after the 2026-12-24 incident: the
# suite was run while a live generation was in flight, failed one test, and
# the run gave no hint why): while GPU-side work is live, the suite's runs
# are meaningless — and their subprocess load perturbs the live work in
# return. The gate detects foreign GPU-side tasks ONCE at suite start and
# SKIPS every test with a loud banner, so the deterministic script itself
# reports "not run" instead of a false verdict.
#
# Detection (three signals):
#   (a) any rigen GENERATION process — at gate time none of this suite's
#       own exist yet, so any hit is foreign; the pattern cannot match the
#       runner ("test_rigen" has no '/', space or string-start before
#       "rigen");
#   (b) any _sd-poll progress poller (a live run's companion);
#   (c) by NAME: the non-sd-cpp backends (llama-server, thenoise) — the
#       2026-12-24 live experiment (the owner's llama-server, VULKAN
#       build, Gemma loaded beside the sd-server generation) proved a
#       vulkan process NEVER registers in the KFD table;
#   (d) any GPU compute process OTHER than the resident sd-server backend
#       (rocm-smi's KFD table) — "other tasks on the GPU". A generation in
#       flight runs INSIDE sd-server and is invisible there (rigen is only
#       its client) — hence (a)/(b); a vulkan backend is invisible here
#       too — hence (c).
# `sd-server` is deliberately NOT name-matched: the resident HIP backend
# would false-gate every run (the KFD exemption handles it; a rigen-
# driven vulkan-flavored sd-server is caught by the rigen pattern).
# The scan runs once; a generation started mid-run is not re-checked (the
# gate is advisory — check before long runs).

_GPU_TASK_PATTERNS = (
    (re.compile(r"(^|[ /])rigen( |$)"), "rigen"),
    (re.compile(r"(^|[ /])_sd-poll( |$)"), "poller"),
    (re.compile(r"(^|[ /])llama-server( |$)"), "llamacpp"),
    (re.compile(r"(^|[ /])thenoise( |$)"), "thenoise"),
)
_GPU_BACKEND_EXEMPT = {"sd-server"}   # the resident backend (always on the
                                       # GPU; the suite must not gate on it)

# The MEMORY signal (the owner's rule): busy when MORE than
# GPU_MEM_BUSY_PCT percent of the available GPU memory is in use.
# Read per card from /sys/class/drm/cardN/device/mem_info_{vram,gtt}_
# {used,total} and summed vram + gtt: on THIS box (a gfx1150 Strix Halo
# iGPU) the dedicated VRAM carve is only 512 MiB and its own accounting
# reads ~102% used while idle — the models live in GTT (the live
# measurement with the sd-server model + a 12B Gemma llama-server read
# 36.2/48.5 GiB = 75%); on a dGPU the models sit in VRAM. The SUM covers
# both topologies with one percentage. 20% of the 48.5-GiB pool is
# ~9.7 GiB — desktop-only states sit at a few percent, any loaded model
# crosses the line. Retune only if the idle baseline creeps toward it:
# cat /sys/class/drm/card*/device/mem_info_{vram,gtt}_used when the GPU
# is free.
GPU_MEM_BUSY_PCT = 20


def _rocm_foreign_tasks(text):
    """The GPU compute processes in a `rocm-smi --showpids` KFD table,
    minus the exempt resident backend. Unknown/garbage lines ignored."""
    out = []
    in_kfd = False
    for line in text.splitlines():
        if "KFD process information:" in line:
            in_kfd = True
            continue
        if in_kfd:
            if "End of ROCm" in line:
                break
            parts = line.split()
            if len(parts) >= 2 and parts[0].isdigit():
                pid, name = int(parts[0]), parts[1]
                if name not in _GPU_BACKEND_EXEMPT:
                    out.append(("gpu", pid,
                                f"{name} (pid {pid}, on the GPU)"))
    return out


def _pgrep_tasks(regex, kind):
    try:
        r = subprocess.run(["pgrep", "-af", regex.pattern],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return []
    out = []
    for line in (r.stdout or "").splitlines():
        if "test_rigen" in line:
            continue          # belt and suspenders: never the runner
        parts = line.split(None, 1)
        if len(parts) == 2 and parts[0].isdigit():
            out.append((kind, int(parts[0]), parts[1][:100]))
    return out


def _read_int(path):
    try:
        with open(path) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return None


def _vram_readings(root="/sys/class/drm"):
    """[(card name, used, total), ...] — vram + gtt summed per card, in
    bytes; a card exposing neither memory type is skipped."""
    out = []
    for card in sorted(glob.glob(os.path.join(root, "card[0-9]"))):
        used = total = 0
        seen = False
        for kind in ("vram", "gtt"):
            u = _read_int(os.path.join(card, "device",
                                       f"mem_info_{kind}_used"))
            t = _read_int(os.path.join(card, "device",
                                       f"mem_info_{kind}_total"))
            if u is not None or t is not None:
                seen = True
                used += u or 0
                total += t or 0
        if seen and total > 0:
            out.append((os.path.basename(card), used, total))
    return out


def _mem_busy(readings):
    """The busiest card over the GPU_MEM_BUSY_PCT line, as a human detail
    string — None when every card is quiet."""
    best = None
    for name, used, total in readings:
        if total <= 0:
            continue
        pct = used * 100.0 / total
        if pct > GPU_MEM_BUSY_PCT and (best is None or pct > best[1]):
            best = (name, pct, used, total)
    if best is None:
        return None
    name, pct, used, total = best
    return (f"{name} {used / (1 << 30):.1f}/{total / (1 << 30):.1f} GiB "
            f"in use ({pct:.0f}% > {GPU_MEM_BUSY_PCT}%)")


def _gpu_task_scan():
    """The foreign GPU-side tasks, as [(kind, pid, detail), ...]."""
    tasks = []
    for regex, kind in _GPU_TASK_PATTERNS:
        tasks += _pgrep_tasks(regex, kind)
    mem = _mem_busy(_vram_readings())
    if mem is not None:
        tasks.append(("vram", 0, mem))
    if not tasks:
        # The expensive signal only when the cheap ones came up empty:
        try:
            r = subprocess.run(["rocm-smi", "--showpids"],
                               capture_output=True, text=True, timeout=15)
            tasks += _rocm_foreign_tasks(r.stdout or "")
        except (OSError, subprocess.TimeoutExpired):
            pass          # no rocm-smi / it failed: signals (a)/(b) remain
    return tasks


_GPU_TASKS = _gpu_task_scan()
_GPU_BUSY = bool(_GPU_TASKS)
_GPU_SKIP_REASON = ("GPU busy: " + "; ".join(
    f"{k} {d}" if k == "vram" else f"{k} pid {p}"
    for k, p, d in _GPU_TASKS) if _GPU_BUSY else "GPU busy")
if _GPU_BUSY:
    print("=" * 70, file=sys.stderr)
    print("rigen test suite: NOT RUN - the GPU is busy (tests skipped, "
          "no verdict)", file=sys.stderr)
    for kind, pid, detail in _GPU_TASKS:
        if kind == "vram":
            print(f"  {kind:6}       {detail}", file=sys.stderr)
        else:
            print(f"  {kind:6} pid {pid}: {detail}", file=sys.stderr)
    print("Re-run when the GPU work has finished for a real result.",
          file=sys.stderr)
    print("=" * 70, file=sys.stderr)


def pixel_of(png: bytes) -> tuple:
    """Decode the pixel of the mock's 1x1 RGB PNGs."""
    idx = png.find(b"IDAT")
    assert idx > 0, "not a mock PNG"
    length = struct.unpack(">I", png[idx - 4:idx])[0]
    raw = zlib.decompress(png[idx + 4:idx + 4 + length])
    return tuple(raw[1:4])


def png_decode(png: bytes):
    """Decode an 8-bit non-interlaced PNG (color type 0/2/3/4/6).

    Returns (width, height, color_type, rows) where rows is a list of bytes,
    one per scanline, each of length width * bpp.
    """
    assert png.startswith(PNG_SIG), "not a PNG"
    pos, n = 8, len(png)
    info, idat = None, bytearray()
    while pos + 8 <= n:
        (length,) = struct.unpack(">I", png[pos:pos + 4])
        tag = png[pos + 4:pos + 8]
        payload = png[pos + 8:pos + 8 + length]
        if tag == b"IHDR":
            info = struct.unpack(">IIBBBBB", payload)
        elif tag == b"IDAT":
            idat += payload
        elif tag == b"IEND":
            break
        pos += 12 + length
    width, height, bit_depth, color_type, _c, _f, interlace = info
    assert bit_depth == 8 and interlace == 0
    bpp = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color_type]
    stride = width * bpp
    data = zlib.decompress(bytes(idat))
    rows, prev = [], bytearray(stride)
    for y in range(height):
        off = y * (stride + 1)
        f, cur = data[off], bytearray(data[off + 1:off + 1 + stride])
        if f == 1:  # Sub
            for x in range(bpp, stride):
                cur[x] = (cur[x] + cur[x - bpp]) & 0xFF
        elif f == 2:  # Up
            for x in range(stride):
                cur[x] = (cur[x] + prev[x]) & 0xFF
        elif f == 3:  # Average
            for x in range(stride):
                a = cur[x - bpp] if x >= bpp else 0
                cur[x] = (cur[x] + ((a + prev[x]) >> 1)) & 0xFF
        elif f == 4:  # Paeth
            for x in range(stride):
                a = cur[x - bpp] if x >= bpp else 0
                b, c = prev[x], prev[x - bpp] if x >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                if pa <= pb and pa <= pc:
                    pr = a
                elif pb <= pc:
                    pr = b
                else:
                    pr = c
                cur[x] = (cur[x] + pr) & 0xFF
        elif f != 0:  # None
            raise ValueError(f"unknown filter {f}")
        rows.append(bytes(cur))
        prev = cur
    return width, height, color_type, rows


def png_encode_rgb(w: int, h: int, pixel, level=6, texts=None):
    """Encode a WxH 8-bit RGB PNG, filter 0 on every scanline.

    texts: optional list of (key, value) pairs emitted as tEXt chunks after IHDR.
    """
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            raw.extend(pixel(x, y))
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    out = PNG_SIG + chunk(b"IHDR", ihdr)
    for key, value in (texts or []):
        out += chunk(b"tEXt", (key + "\x00" + value).encode("latin-1"))
    return out + chunk(b"IDAT", zlib.compress(bytes(raw), level)) + chunk(b"IEND", b"")


def png_texts(png: bytes):
    """Map tEXt chunk keys -> values for a PNG; stops at IEND."""
    texts = {}
    pos, n = 8, len(png)
    while pos + 8 <= n:
        (length,) = struct.unpack(">I", png[pos:pos + 4])
        tag = png[pos + 4:pos + 8]
        if tag == b"tEXt":
            key, _, value = png[pos + 8:pos + 8 + length].partition(b"\x00")
            texts[key.decode("latin-1")] = value.decode("latin-1")
        elif tag == b"IEND":
            break
        pos += 12 + length
    return texts


def dead_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@unittest.skipIf(_GPU_BUSY, _GPU_SKIP_REASON)
class RigTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rigen-test-"))
        self.outdir = self.tmp / "out"
        self.logfile = self.tmp / "requests.log"
        self.control = self.tmp / "mock-control"
        self.metadata = self.tmp / "metadata.json"
        self.options = self.tmp / "options.json"
        self.sysinfo = self.tmp / "sysinfo.json"
        self.checkpoint = self.tmp / "checkpoints" / "dummy.safetensors"
        self.checkpoint.parent.mkdir(parents=True, exist_ok=True)
        self.checkpoint.write_bytes(b"fake-weights")
        self._write_default_metadata()
        self.srv = subprocess.Popen(
            [sys.executable, str(MOCK), "0", str(self.logfile), str(self.control),
             str(self.metadata), str(self.options), str(self.sysinfo)],
            stdout=subprocess.PIPE, text=True)
        self.port = int(self.srv.stdout.readline().strip())
        self.base = f"http://127.0.0.1:{self.port}"

    def _write_default_metadata(self):
        """Default /api/v1/models catalog: mirrors the real API's record shape
        (builtin models carry an `org/repo:file` checkpoint spec, user models an
        absolute path)."""
        abs_cp = str(self.checkpoint)
        catalog = [
            {"id": "SD-1.5", "recipe": "sd-cpp", "checkpoint": abs_cp,
             "downloaded": True, "components": [],
             "recipe_options": {"steps": 20, "cfg_scale": 7.5,
                                 "width": 512, "height": 512}},
            {"id": "SD-Turbo", "recipe": "sd-cpp",
             "checkpoint": "stabilityai/sd-turbo:sd_turbo.safetensors",
             "downloaded": True, "components": []},
            {"id": AMAZING_RENDER, "recipe": "sd-cpp", "checkpoint": abs_cp,
             "downloaded": True, "components": []},
            {"id": "Qwen-Image-2.1-Turbo", "recipe": "thenoise", "checkpoint": abs_cp,
             "downloaded": True, "components": []},
            {"id": "bad/name", "recipe": "sd-cpp", "checkpoint": abs_cp,
             "downloaded": True, "components": []},
        ]
        self.metadata.write_text(json.dumps(catalog), encoding="utf-8")

    def tearDown(self):
        self.srv.terminate()
        try:
            self.srv.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.srv.kill()
        if self.srv.stdout:
            self.srv.stdout.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_rigen(self, *args, stdin=None, env=None, expect_exit=0):
        full_env = dict(os.environ)
        if env:
            full_env.update(env)
        p = subprocess.run([sys.executable, str(RIGEN), *args], input=stdin,
                           capture_output=True, text=True, cwd=self.tmp,
                           env=full_env, timeout=60)
        if expect_exit is not None:
            self.assertEqual(p.returncode, expect_exit,
                             f"exit={p.returncode}\nstdout: {p.stdout}\nstderr: {p.stderr}")
        return p

    def files_in(self, d=None):
        d = d or self.outdir
        return sorted(x.name for x in d.iterdir() if x.is_file())

    def _spawn_rigen(self, *args, stdin=None):
        p = subprocess.Popen(
            [sys.executable, str(RIGEN), *args],
            stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            cwd=self.tmp)
        if stdin is not None:
            p.stdin.write(stdin)
            p.stdin.close()
        return p

    def _wait_for_log_lines(self, n=1, timeout=10):
        """Wait until the mock request log holds at least n lines."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.logfile.exists():
                lines = self.logfile.read_text(encoding="utf-8").strip()
                if len(lines.splitlines()) >= n:
                    return lines.splitlines()
            time.sleep(0.01)
        raise AssertionError(f"mock log never reached {n} request(s)")

    # -- 1. happy path ------------------------------------------------------

    def test_happy_path(self):
        self.run_rigen("-p", "A cyberpunk city", "-m", "SD-1.5", "-n", "2",
                       "-o", "out", "--base-url", self.base)
        self.assertEqual(self.files_in(), ["SD-1.5_0_0.png", "SD-1.5_0_1.png"])
        p0 = (self.outdir / "SD-1.5_0_0.png").read_bytes()
        p1 = (self.outdir / "SD-1.5_0_1.png").read_bytes()
        self.assertTrue(p0.startswith(PNG_SIG))
        self.assertTrue(p1.startswith(PNG_SIG))
        self.assertNotEqual(pixel_of(p0), pixel_of(p1), "images must be distinct")

    # -- 2. multi-model ------------------------------------------------------

    def test_multi_model(self):
        self.run_rigen("-p", "A", "-m", "SD-1.5", "-m", AMAZING_RENDER,
                       "-o", "out", "--base-url", self.base)
        self.assertEqual(self.files_in(),
                         ["AmazingRender-XL-v14_0_0.png", "SD-1.5_0_0.png"])

    # -- 3. batch -------------------------------------------------------------

    def test_batch_count(self):
        self.run_rigen("-p", "A", "-m", "SD-1.5", "-n", "3",
                       "-o", "out", "--base-url", self.base)
        names = self.files_in()
        self.assertEqual(len(names), 3)
        pixels = {pixel_of((self.outdir / n).read_bytes()) for n in names}
        self.assertEqual(len(pixels), 3, "no duplicates/gaps in a batch")

    # -- 4. backend errors -----------------------------------------------------

    def test_unknown_model_total_failure(self):
        p = self.run_rigen("-p", "A", "-m", "No-Such-Model",
                           "-o", "out", "--base-url", self.base, expect_exit=4)
        self.assertIn("unknown model", p.stderr)
        self.assertEqual(self.files_in(), [])

    def test_unknown_model_partial_failure(self):
        p = self.run_rigen("-p", "A", "-m", "SD-1.5", "-m", "No-Such-Model",
                           "-o", "out", "--base-url", self.base, expect_exit=4)
        self.assertEqual(self.files_in(), ["SD-1.5_0_0.png"])
        self.assertIn("FAILED", p.stderr)
        self.assertIn("unknown model", p.stderr)

    def test_backend_500(self):
        self.control.write_text("FAIL")
        p = self.run_rigen("-p", "A", "-m", "SD-1.5", "-o", "out",
                           "--base-url", self.base, expect_exit=4)
        self.assertIn("mock backend failure", p.stderr)

    # -- 5. connectivity --------------------------------------------------------

    def test_connectivity_unreachable(self):
        p = self.run_rigen("-p", "A", "-m", "SD-1.5", "-o", "out",
                           "--base-url", f"http://127.0.0.1:{dead_port()}",
                           expect_exit=5)
        self.assertIn("cannot reach Lemonade backend", p.stderr)
        self.assertEqual(self.files_in([]) if self.outdir.exists() else [], [])

    # -- 6. --list ---------------------------------------------------------------

    def test_list_text(self):
        p = self.run_rigen("--list", "--base-url", self.base)
        self.assertIn("SD-1.5  (sd-cpp)", p.stdout)
        self.assertIn(f"{AMAZING_RENDER}  (sd-cpp)", p.stdout)  # verbatim name
        self.assertNotIn("thenoise", p.stdout)  # default filter: sd-cpp only

    def test_list_all_recipes(self):
        p = self.run_rigen("--list", "--base-url", self.base, "--recipe", "all")
        self.assertIn("SD-1.5  (sd-cpp)", p.stdout)
        self.assertIn("Qwen-Image-2.1-Turbo  (thenoise)", p.stdout)

    def test_list_recipe_filter(self):
        p = self.run_rigen("--list", "--base-url", self.base, "--recipe", "sd-cpp")
        self.assertIn("SD-1.5  (sd-cpp)", p.stdout)
        self.assertNotIn("thenoise", p.stdout)

    def test_list_json(self):
        p = self.run_rigen("--list", "--base-url", self.base,
                           "--json", "--recipe", "sd-cpp")
        doc = json.loads(p.stdout)
        names = {m["name"] for m in doc["models"]}
        self.assertEqual(names, {"SD-1.5", "SD-Turbo", AMAZING_RENDER, "bad/name"})
        self.assertTrue(all(set(m) == {"name", "recipe"} for m in doc["models"]))

    def test_list_unreachable(self):
        p = self.run_rigen("--list", "--base-url", f"http://127.0.0.1:{dead_port()}",
                           expect_exit=5)
        self.assertIn("cannot reach Lemonade backend", p.stderr)

    # -- 7. --dry-run --------------------------------------------------------------

    def test_dry_run(self):
        p = self.run_rigen("-p", "hello world", "-m", "SD-1.5", "-n", "2",
                           "--dry-run", "--base-url", self.base)
        self.assertIn("1 request(s), 2 image(s) planned", p.stdout)
        self.assertIn(f"POST {self.base}/api/v1/images/generations", p.stdout)
        self.assertIn('"model": "SD-1.5"', p.stdout)
        self.assertFalse(self.outdir.exists(), "dry-run must not create out dir")
        self.assertFalse(self.logfile.exists(), "dry-run must not hit the backend")

    # -- 8. --json ---------------------------------------------------------------------

    def test_json_stream(self):
        p = self.run_rigen("-p", "A", "-m", "SD-1.5", "-n", "2", "-o", "out",
                           "--base-url", self.base, "--json")
        lines = [json.loads(line) for line in p.stdout.strip().splitlines()]
        self.assertEqual(len(lines), 3)
        imgs, summary = lines[:2], lines[2]
        for rec in imgs:
            self.assertEqual(rec["type"], "image")
            self.assertEqual(rec["status"], "ok")
            self.assertTrue(Path(rec["file"]).is_file())
            self.assertIn("generation_info", rec)
        self.assertEqual([r["image_idx"] for r in imgs], [0, 1])
        self.assertEqual([r["batch_idx"] for r in imgs], [0, 1])
        self.assertEqual(summary, {"type": "summary", "planned": 2, "succeeded": 2,
                                   "failed": 0, "start": 0,
                                   "out_dir": str(self.outdir.resolve()),
                                   "exit_code": 0})

    # -- 9. filename safety --------------------------------------------------------------

    def test_filename_safety_unicode_dash(self):
        self.run_rigen("-p", "A", "-m", AMAZING_RENDER, "-o", "out", "--base-url", self.base)
        names = self.files_in()
        self.assertEqual(len(names), 1)
        self.assertTrue(names[0].startswith("AmazingRender-XL-v14_"), names)
        self.assertNotIn("\u2011", names[0])

    def test_filename_safety_slash(self):
        self.run_rigen("-p", "A", "-m", "bad/name", "-o", "out", "--base-url", self.base)
        self.assertEqual(self.files_in(), ["bad_name_0_0.png"])
        self.assertTrue((self.outdir / "bad_name_0_0.png").is_file())

    # -- 10. stdin mode ---------------------------------------------------------------------

    def test_stdin_three_prompts(self):
        self.run_rigen("-m", "SD-1.5", "-n", "1", "-o", "out",
                       "--base-url", self.base, stdin="A\nB\nC\n")
        self.assertEqual(self.files_in(),
                         ["SD-1.5_0_0.png", "SD-1.5_1_0.png", "SD-1.5_2_0.png"])

    def test_stdin_blank_lines_and_trailing_newline(self):
        self.run_rigen("-m", "SD-1.5", "-n", "1", "-o", "out",
                       "--base-url", self.base, stdin="\nA\n\n\nB\n\n")
        self.assertEqual(self.files_in(), ["SD-1.5_0_0.png", "SD-1.5_1_0.png"])

    def test_stdin_crlf(self):
        self.run_rigen("-m", "SD-1.5", "-n", "1", "-o", "out",
                       "--base-url", self.base, stdin="A\r\nB\r\n")
        self.assertEqual(self.files_in(), ["SD-1.5_0_0.png", "SD-1.5_1_0.png"])

    def test_stdin_empty(self):
        p = self.run_rigen("-m", "SD-1.5", "-o", "out", "--base-url", self.base,
                           stdin="", expect_exit=3)
        self.assertIn("no prompts", p.stderr)

    def test_stdin_interactive(self):
        import pty
        master, slave = pty.openpty()
        try:
            p = subprocess.run([sys.executable, str(RIGEN), "-m", "SD-1.5"],
                               stdin=slave, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, timeout=30)
        finally:
            os.close(master)
            os.close(slave)
        self.assertEqual(p.returncode, 2)
        self.assertIn("No --prompt supplied and stdin is interactive; "
                      "pipe prompts via stdin or pass --prompt.", p.stderr)

    # -- 11. filename pattern ------------------------------------------------------------------

    def test_fmt_reset_scope_indices(self):
        self.run_rigen("--fmt", "{model_idx}{prompt_idx}{batch_idx}{image_idx}",
                       "-m", "SD-1.5", "-m", "SD-Turbo", "-n", "2", "-o", "out",
                       "--base-url", self.base, stdin="A\nB\n")
        self.assertEqual(self.files_in(), sorted([
            "0000.png", "0011.png", "1002.png", "1013.png",
            "0104.png", "0115.png", "1106.png", "1117.png",
        ]))

    def test_fmt_zero_pad(self):
        self.run_rigen("--fmt", "{image_idx:04d}", "-m", "SD-1.5", "-n", "1",
                       "-o", "out", "--base-url", self.base, stdin="A\n")
        self.assertEqual(self.files_in(), ["0000.png"])

    def test_fmt_ext_autosuffix_disabled(self):
        self.run_rigen("--fmt", "{model}", "--ext", "", "-m", "SD-1.5",
                       "-o", "out", "--base-url", self.base, stdin="A\n")
        self.assertEqual(self.files_in(), ["SD-1.5"])

    def test_fmt_ext_placeholder_no_double_suffix(self):
        self.run_rigen("--fmt", "x.{ext}", "-m", "SD-1.5", "-n", "1",
                       "-o", "out", "--base-url", self.base, stdin="A\n")
        self.assertEqual(self.files_in(), ["x.png"])

    def test_fmt_custom_ext_autosuffix(self):
        self.run_rigen("--fmt", "{model}", "--ext", "jpg", "-m", "SD-1.5",
                       "-o", "out", "--base-url", self.base, stdin="A\n")
        self.assertEqual(self.files_in(), ["SD-1.5.jpg"])

    def test_fmt_timestamp(self):
        import re as _re
        self.run_rigen("--fmt", "{timestamp:%Y%m%d}", "-m", "SD-1.5",
                       "-o", "out", "--base-url", self.base, stdin="A\n")
        names = self.files_in()
        self.assertEqual(len(names), 1)
        self.assertTrue(_re.fullmatch(r"\d{8}\.png", names[0]), names)

    def test_fmt_unknown_placeholder(self):
        p = self.run_rigen("--fmt", "{foo}", "-p", "A", "-m", "SD-1.5",
                           "--base-url", self.base, expect_exit=2)
        self.assertIn("unknown placeholder", p.stderr)

    def test_fmt_slash_rejected(self):
        p = self.run_rigen("--fmt", "a/b", "-p", "A", "-m", "SD-1.5",
                           "--base-url", self.base, expect_exit=2)
        self.assertIn("'/'", p.stderr)

    def test_fmt_unbalanced_braces(self):
        p = self.run_rigen("--fmt", "{model", "-p", "A", "-m", "SD-1.5",
                           "--base-url", self.base, expect_exit=2)
        self.assertIn("unbalanced", p.stderr)

    # -- 12. validation ---------------------------------------------------------------------

    def test_validation_errors(self):
        for args, needle in [
            (["-p", "A", "-m", "SD-1.5", "--count", "0"], "--count"),
            (["-p", "A", "-m", "SD-1.5", "--size", "1024x0"], "--size"),
            (["-p", "A", "-m", "SD-1.5", "--size", "1024"], "--size"),
            (["-p", "A", "--size", "1024x1024"], "--model"),
            (["-p", "", "-m", "SD-1.5"], "--prompt"),
            (["-p", "   ", "-m", "SD-1.5"], "--prompt"),
        ]:
            p = self.run_rigen(*args, "--base-url", self.base, expect_exit=2)
            self.assertIn(needle, p.stderr, args)
        self.assertFalse(self.logfile.exists(), "validation must not hit the backend")

    # -- extras: request body, short batch, version ---------------------------------------------

    def test_request_body_fields(self):
        self.run_rigen("-p", "A fox", "-m", "SD-1.5", "-n", "2", "-o", "out",
                       "--base-url", self.base, "--size", "512x512", "--steps", "4",
                       "--cfg", "3.5", "--seed", "7")
        with open(self.logfile, encoding="utf-8") as f:
            body = json.loads(f.readline())
        self.assertEqual(body, {"model": "SD-1.5", "prompt": "A fox", "size": "512x512",
                                "n": 2, "response_format": "b64_json", "steps": 4,
                                "cfg_scale": 3.5, "seed": 7})

    def test_negative_seed_passthrough(self):
        self.run_rigen("-p", "A", "-m", "SD-1.5", "-o", "out", "--base-url", self.base,
                       "--seed", "-1")
        body = json.loads(self.logfile.read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(body["seed"], -1)

    def test_omitted_seed_random(self):
        # R13: --seed omitted ⇒ body carries a random non-negative seed, fresh per run.
        self.run_rigen("-p", "A", "-m", "SD-1.5", "-o", "out", "--base-url", self.base)
        self.run_rigen("-p", "B", "-m", "SD-1.5", "-o", "out2", "--base-url", self.base)
        bodies = [json.loads(l) for l in
                  self.logfile.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(bodies), 2)
        s0, s1 = bodies[0]["seed"], bodies[1]["seed"]
        self.assertIsInstance(s0, int)
        self.assertIsInstance(s1, int)
        self.assertGreaterEqual(s0, 0)
        self.assertGreaterEqual(s1, 0)
        self.assertNotEqual(s0, s1, "omitted seed must differ across runs")

    # -- 17/18. interrupt handling (R14) ---------------------------------------

    def test_interrupt_graceful_mid_request(self):
        # R14: SIGINT while the (delayed) request is in flight → it completes,
        # its image is saved, no further requests, exit 130, stop line, no abort msg.
        self.control.write_text("DELAY 3000", encoding="utf-8")
        p = self._spawn_rigen("-p", "A", "-m", "SD-1.5", "-o", "out",
                              "--base-url", self.base)
        self._wait_for_log_lines(1)  # request received; mock now sleeping 3 s
        p.send_signal(signal.SIGINT)
        t0 = time.monotonic()
        out, err = p.communicate(timeout=10)
        elapsed = time.monotonic() - t0
        self.assertEqual(p.returncode, 130)
        self.assertGreaterEqual(elapsed, 2.5,
                                "graceful stop must wait for the in-flight response")
        self.assertEqual(self.files_in(), ["SD-1.5_0_0.png"],
                         "in-flight image must be saved")
        self.assertEqual(len(self.logfile.read_text(encoding="utf-8").splitlines()), 1)
        self.assertIn("interrupt requested - exiting after current generation", err)
        self.assertIn("stopping after interrupt: 1 of 1 planned images written", err)
        self.assertNotIn("aborting immediately", err)

    def test_interrupt_abort_mid_request(self):
        # R14: second SIGINT → immediate exit 130, response discarded, no file,
        # abort message, no --json summary.
        self.control.write_text("DELAY 3000", encoding="utf-8")
        p = self._spawn_rigen("-p", "A", "-m", "SD-1.5", "-o", "out", "--json",
                              "--base-url", self.base)
        self._wait_for_log_lines(1)
        p.send_signal(signal.SIGINT)
        time.sleep(0.35)
        p.send_signal(signal.SIGINT)
        t0 = time.monotonic()
        out, err = p.communicate(timeout=10)
        elapsed = time.monotonic() - t0
        self.assertEqual(p.returncode, 130)
        self.assertLess(elapsed, 2.0, "second SIGINT must abort before the response")
        self.assertEqual(self.files_in(), [])
        self.assertIn("aborting immediately, discarding current generation", err)
        self.assertNotIn("\"type\": \"summary\"", out)

    def test_interrupt_between_requests(self):
        # R14: SIGINT after request 1 completed (none in flight) → no further
        # requests beyond the one possibly in flight, exit 130, stop line.
        self.control.write_text("DELAY 2000", encoding="utf-8")
        p = self._spawn_rigen("-m", "SD-1.5", "-o", "out", "--base-url", self.base,
                              stdin="P0\nP1\nP2\n")
        target = self.tmp / "out" / "SD-1.5_0_0.png"
        deadline = time.monotonic() + 10
        while not target.exists() and time.monotonic() < deadline:
            time.sleep(0.005)
        self.assertTrue(target.exists(), "first image never written")
        p.send_signal(signal.SIGINT)
        # stdin was closed by the helper, so read the pipes explicitly
        err = p.stderr.read()
        out = p.stdout.read()
        p.wait(timeout=15)
        self.assertEqual(p.returncode, 130)
        lines = self.logfile.read_text(encoding="utf-8").splitlines()
        # request 1 is certain; request 2 only if it had already started racing us
        self.assertLessEqual(len(lines), 2, "no further requests after the interrupt")
        self.assertEqual(len(self.files_in()), len(lines),
                         "every request that ran was fully saved")
        self.assertIn("interrupt requested - exiting after current generation", err)
        self.assertIn("stopping after interrupt:", err)
        self.assertNotIn("aborting immediately", err)

    def test_short_batch(self):
        self.control.write_text("SHORT")
        p = self.run_rigen("-p", "A", "-m", "SD-1.5", "-n", "3", "-o", "out",
                           "--base-url", self.base, "--json")
        self.assertEqual(len(self.files_in()), 1)
        summary = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual((summary["planned"], summary["succeeded"],
                          summary["failed"], summary["exit_code"]), (3, 1, 0, 0))

    def test_version(self):
        p = self.run_rigen("--version")
        self.assertIn("rigen 1.7.0", p.stdout)

    def test_quiet(self):
        p = self.run_rigen("-p", "A", "-m", "SD-1.5", "-o", "out",
                           "--base-url", self.base, "--quiet")
        self.assertEqual(p.stderr.strip(), "")

    # -- 13. --start (resume) ----------------------------------------------------------------

    def test_start_resumes_with_full_list_names(self):
        self.run_rigen("-m", "SD-1.5", "-o", "out", "--base-url", self.base,
                       "--start", "2", stdin="A\nB\nC\nD\n")
        self.assertEqual(self.files_in(), ["SD-1.5_2_0.png", "SD-1.5_3_0.png"])
        with open(self.logfile, encoding="utf-8") as f:
            sent = [json.loads(line)["prompt"] for line in f]
        self.assertEqual(sent, ["C", "D"], "skipped prompts must not be requested")

    def test_start_multi_model_image_idx(self):
        # full-list image_idx with 2 models: prompt1 -> 2,3 ; prompt2 -> 4,5
        self.run_rigen("--fmt", "{model_idx}{prompt_idx}{image_idx}",
                       "-m", "SD-1.5", "-m", "SD-Turbo", "-o", "out",
                       "--base-url", self.base, "--start", "1", stdin="A\nB\nC\n")
        self.assertEqual(self.files_in(), sorted(["012.png", "113.png",
                                                  "024.png", "125.png"]))

    def test_start_out_of_range(self):
        for s in ("4", "5"):
            p = self.run_rigen("-m", "SD-1.5", "-o", "out", "--base-url", self.base,
                               "--start", s, stdin="A\nB\nC\nD\n", expect_exit=3)
            self.assertIn("no prompts at or after index", p.stderr, s)
            self.assertFalse(self.outdir.exists())
        self.assertFalse(self.logfile.exists(), "no-work check must not hit the backend")

    def test_start_negative(self):
        p = self.run_rigen("-p", "A", "-m", "SD-1.5", "-o", "out",
                           "--base-url", self.base, "--start", "-1", expect_exit=2)
        self.assertIn("--start", p.stderr)
        self.assertFalse(self.logfile.exists(), "validation must not hit the backend")

    def test_start_with_single_prompt(self):
        p = self.run_rigen("-p", "A", "-m", "SD-1.5", "-o", "out",
                           "--base-url", self.base, "--start", "1", expect_exit=3)
        self.assertIn("no prompts at or after index 1", p.stderr)
        self.run_rigen("-p", "A", "-m", "SD-1.5", "-o", "out",
                       "--base-url", self.base, "--start", "0")
        self.assertEqual(self.files_in(), ["SD-1.5_0_0.png"])

    def test_start_dry_run(self):
        p = self.run_rigen("-m", "SD-1.5", "-n", "2", "--dry-run",
                           "--base-url", self.base, "--start", "2", stdin="A\nB\nC\nD\n")
        self.assertIn("2 request(s), 4 image(s) planned", p.stdout)
        self.assertIn(f"(base {self.base}, start 2 of 4 prompts)", p.stdout)
        self.assertEqual(p.stdout.count("POST "), 2)
        self.assertIn('"prompt": "C"', p.stdout)
        self.assertIn('"prompt": "D"', p.stdout)
        self.assertNotIn('"prompt": "A"', p.stdout)
        self.assertFalse(self.outdir.exists())
        self.assertFalse(self.logfile.exists(), "dry-run must not hit the backend")

    def test_start_json_global_indices(self):
        p = self.run_rigen("-m", "SD-1.5", "-o", "out", "--base-url", self.base,
                           "--start", "2", "--json", stdin="A\nB\nC\nD\n")
        lines = [json.loads(line) for line in p.stdout.strip().splitlines()]
        imgs, summary = lines[:2], lines[2]
        self.assertEqual([r["prompt_idx"] for r in imgs], [2, 3])
        self.assertEqual([r["image_idx"] for r in imgs], [2, 3])
        self.assertEqual(summary, {"type": "summary", "planned": 2, "succeeded": 2,
                                   "failed": 0, "start": 2,
                                   "out_dir": str(self.outdir.resolve()),
                                   "exit_code": 0})

    # -- 14. --verbose -----------------------------------------------------------------------

    def test_verbose_prints_wrapped_prompt(self):
        prompt = "A" * 130  # longer than the 120-column wrap width
        p = self.run_rigen("-p", prompt, "-m", "SD-1.5", "-o", "out",
                           "--base-url", self.base, "--verbose")
        self.assertGreaterEqual(p.stderr.count(" > "), 2, "long prompt wraps")
        self.assertIn("requesting 1 image(s)", p.stderr)

    def test_verbose_off_by_default(self):
        p = self.run_rigen("-p", "a distinctive prompt phrase", "-m", "SD-1.5",
                           "-o", "out", "--base-url", self.base)
        self.assertNotIn("a distinctive prompt phrase", p.stderr)
        self.assertIn("requesting 1 image(s)", p.stderr)

    def test_quiet_verbose_shows_only_prompts(self):
        p = self.run_rigen("-p", "a distinctive prompt phrase", "-m", "SD-1.5",
                           "-o", "out", "--base-url", self.base,
                           "--quiet", "--verbose")
        self.assertIn(" > a distinctive prompt phrase", p.stderr)
        self.assertNotIn("requesting 1 image(s)", p.stderr)
        self.assertNotIn("wrote ", p.stderr)

    # -- 15. progress percentage + ETA -------------------------------------------------------

    def _progress_tokens(self, stderr):
        import re as _re
        return [m.groups() for m in _re.finditer(
            r"\[(\d+/\d+ \(\d+%\))(?: (\d{2}:\d{2}:\d{2}) remaining)?\]", stderr)]

    def test_progress_percentage_eta(self):
        p = self.run_rigen("-m", "SD-1.5", "-o", "out", "--base-url", self.base,
                           stdin="A\nB\nC\n")  # 3 images
        toks = self._progress_tokens(p.stderr)
        self.assertEqual([t[0] for t in toks],
                         ["1/3 (33%)", "1/3 (33%)", "2/3 (66%)", "2/3 (66%)",
                          "3/3 (100%)", "3/3 (100%)"])
        self.assertIsNone(toks[0][1], "no ETA before the first generated image")
        for base, eta in toks[1:]:
            self.assertIsNotNone(eta, base)
            h, m, s = (int(x) for x in eta.split(":"))
            self.assertEqual(h, 0)
            self.assertLess(m, 5)  # mock backend is fast

    def test_progress_percentage_eta_with_start(self):
        p = self.run_rigen("-m", "SD-1.5", "-o", "out", "--base-url", self.base,
                           "--start", "2", stdin="A\nB\nC\nD\n")  # 2 remaining
        toks = self._progress_tokens(p.stderr)
        self.assertEqual([t[0] for t in toks],
                         ["1/2 (50%)", "1/2 (50%)", "2/2 (100%)", "2/2 (100%)"])
        self.assertIsNone(toks[0][1])
        self.assertTrue(all(t[1] is not None for t in toks[1:]))

    # -- 19. exact size (R15) -----------------------------------------------------------

    def _mock_pixel(self, x, y, i=0, model="SD-1.5", prompt="A"):
        return ((10 + 37 * (i + 1) + x * 7 + y * 13 + sum(ord(c) for c in model)) % 256,
                (20 + 53 * (i + 1) + x * 11 + y * 5 + sum(ord(c) for c in prompt)) % 256,
                (30 + 71 * (i + 1) + x * 3 + y * 17) % 256)

    def test_exact_crop_center(self):
        self.control.write_text("SIZE 8x6")
        p = self.run_rigen("-p", "A", "-m", "SD-1.5", "--size", "6x4", "--exact",
                           "-o", "out", "--base-url", self.base, "--json")
        w, h, ct, rows = png_decode((self.outdir / "SD-1.5_0_0.png").read_bytes())
        self.assertEqual((w, h, ct), (6, 4, 2))
        for y in range(4):
            for x in range(6):
                self.assertEqual(tuple(rows[y][x * 3:x * 3 + 3]),
                                 self._mock_pixel(x + 1, y + 1),
                                 "pixel must come from source (x+1, y+1) — center crop")
        body = json.loads(self.logfile.read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(body["size"], "6x4", "size sent verbatim, no client rounding")
        self.assertIn("(6x4, cropped from 8x6)", p.stderr)
        texts = png_texts((self.outdir / "SD-1.5_0_0.png").read_bytes())
        self.assertEqual(texts.get("parameters"), "mock 8x6",
                         "parameters tEXt chunk must survive the crop verbatim")
        rec = json.loads(p.stdout.strip().splitlines()[0])
        self.assertTrue(rec["cropped"])

    def test_exact_passthrough_same_size(self):
        self.control.write_text("SIZE 6x4")
        p = self.run_rigen("-p", "A", "-m", "SD-1.5", "--size", "6x4", "--exact",
                           "-o", "out", "--base-url", self.base, "--json")
        expected = png_encode_rgb(6, 4, lambda x, y: self._mock_pixel(x, y),
                                  texts=[("parameters", "mock 6x4")])
        self.assertEqual((self.outdir / "SD-1.5_0_0.png").read_bytes(), expected,
                         "exact-size match must pass through byte-identical")
        self.assertNotIn("cropped from", p.stderr)
        rec = json.loads(p.stdout.strip().splitlines()[0])
        self.assertFalse(rec["cropped"])

    def test_exact_too_small_warns_and_saves(self):
        self.control.write_text("SIZE 8x6")
        p = self.run_rigen("-p", "A", "-m", "SD-1.5", "--size", "12x12", "--exact",
                           "-o", "out", "--base-url", self.base)
        self.assertEqual(p.returncode, 0, "too-small is not a failure")
        w, h, _, _ = png_decode((self.outdir / "SD-1.5_0_0.png").read_bytes())
        self.assertEqual((w, h), (8, 6), "saved as-is")
        self.assertIn("backend returned 8x6, smaller than exact 12x12", p.stderr)
        self.assertIn("saved as-is", p.stderr)

    def test_exact_uncroppable_warns_and_saves(self):
        self.control.write_text("SIZE 8x6\nPALETTE")
        p = self.run_rigen("-p", "A", "-m", "SD-1.5", "--size", "6x4", "--exact",
                           "-o", "out", "--base-url", self.base, "--json")
        self.assertEqual(p.returncode, 0, "uncroppable flavor is not a failure")
        w, h, ct, _ = png_decode((self.outdir / "SD-1.5_0_0.png").read_bytes())
        self.assertEqual((w, h, ct), (8, 6, 3), "palette PNG saved as-is")
        self.assertIn("unsupported PNG for --exact", p.stderr)
        self.assertIn("saved as-is", p.stderr)
        rec = json.loads(p.stdout.strip().splitlines()[0])
        self.assertFalse(rec["cropped"])

    def test_exact_requires_size(self):
        p = self.run_rigen("-p", "A", "-m", "SD-1.5", "--exact",
                           "-o", "out", "--base-url", self.base, expect_exit=2)
        self.assertIn("--exact requires --size", p.stderr)
        self.assertFalse(self.logfile.exists(), "usage error must not hit the backend")



@unittest.skipIf(_GPU_BUSY, _GPU_SKIP_REASON)
class DirectModeTestCase(RigTestCase):
    """--direct-sd (spec §6.6–6.10, §11 cases 21–27)."""

    def setUp(self):
        super().setUp()
        self.sdlog = self.tmp / "sd-lifecycle.log"
        self.sd_control = self.tmp / "sd-control"

    def run_rigen(self, *args, env=None, **kw):
        env = dict(env or {})
        env.setdefault("RIGEN_FAKE_SD_LOG", str(self.sdlog))
        env.setdefault("RIGEN_FAKE_SD_CONTROL", str(self.sd_control))
        return super().run_rigen(*args, env=env, **kw)

    def _spawn_rigen(self, *args, stdin=None):
        env = dict(os.environ)
        env["RIGEN_FAKE_SD_LOG"] = str(self.sdlog)
        env["RIGEN_FAKE_SD_CONTROL"] = str(self.sd_control)
        p = subprocess.Popen(
            [sys.executable, str(RIGEN), *args],
            stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            cwd=self.tmp, env=env, start_new_session=True)
        # start_new_session: rigen becomes a session/group leader, so a test can
        # emulate a terminal Ctrl+C — os.killpg(p.pid, SIGINT) hits rigen and its
        # in-group children (an unshielded poller) but not the test runner, the
        # fake sd-server (own session, D20/§12.3) or the mock lemond.
        if stdin is not None:
            p.stdin.write(stdin)
            p.stdin.close()
        return p

    # -- helpers ---------------------------------------------------------------

    def sd_requests(self):
        """txt2img request bodies from the fake server's log (JSON lines)."""
        if not self.sdlog.exists():
            return []
        out = []
        for line in self.sdlog.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("{"):
                out.append(json.loads(line))
        return out

    def sd_lifecycle(self):
        if not self.sdlog.exists():
            return []
        return [l for l in self.sdlog.read_text(encoding="utf-8").splitlines()
                if not l.startswith("{")]

    def wait_for_sd_requests(self, n=1, timeout=10):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if len(self.sd_requests()) >= n:
                return self.sd_requests()
            time.sleep(0.01)
        raise AssertionError(f"fake sd-server log never reached {n} request(s)")

    def assert_no_orphans(self):
        """No fake sd-server of THIS test may outlive the test (§12.3).

        Scoped to this test's temp dir: every fake server this suite spawns
        takes its model paths from the tmp catalog, so its argv carries the
        tmp path — while unrelated rigen sessions on this machine (the
        user's own live generations and their pollers) never do. A bare
        `pgrep -f fake_sd_server.py` cannot make that distinction and fails
        spuriously whenever anything rigen-ish runs concurrently."""
        r = subprocess.run(
            ["pgrep", "-f",
             f"fake_sd_server\\.py.*{re.escape(str(self.tmp))}"],
            capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0,
                            f"orphan fake sd-server process(es): {r.stdout}")

    def assert_no_poller(self):
        """No progress poller of THIS test's rigen may outlive it (§6.10).

        Scoped to this test's temp dir: rigen passes the poller the
        RESOLVED preview path (out_dir is .resolve()d before the spawn), so
        every poller of this run carries the tmp path in its argv, while
        the user's own concurrent pollers carry their own output paths.
        (A poller without --preview has pv='-' and no path to scope on —
        the check is only invoked from preview tests; extend there if that
        ever changes.)"""
        r = subprocess.run(
            ["pgrep", "-f", f"_sd-poll .*{re.escape(str(self.tmp))}"],
            capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0,
                            f"orphan poller process(es): {r.stdout}")

    def write_hf_fixture(self, root: Path, with_refs=True):
        """A minimal HuggingFace cache: models--stabilityai--sd-turbo."""
        repo = root / "hub" / "models--stabilityai--sd-turbo"
        (repo / "snapshots" / "rev1").mkdir(parents=True, exist_ok=True)
        (repo / "snapshots" / "rev1" / "sd_turbo.safetensors").write_bytes(b"hf")
        if with_refs:
            (repo / "refs").mkdir(parents=True, exist_ok=True)
            (repo / "refs" / "main").write_text("rev1\n", encoding="utf-8")
        return repo / "snapshots" / "rev1" / "sd_turbo.safetensors"

    # -- 21. happy path & request mapping --------------------------------------

    def test_direct_happy_path(self):
        p = self.run_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                           "-p", "A", "-m", "SD-1.5", "-o", "out",
                           "--count", "2", "--steps", "30", "--cfg", "5.5",
                           "--size", "640x480", "--seed", "7",
                           "--json", "--base-url", self.base)
        self.assertEqual(self.files_in(), ["SD-1.5_0_0.png", "SD-1.5_0_1.png"])
        reqs = self.sd_requests()
        self.assertEqual(len(reqs), 1)
        body = reqs[0]["body"]
        self.assertEqual(body["prompt"], "A")
        self.assertEqual(body["batch_size"], 2)
        self.assertEqual(body["steps"], 30)
        self.assertEqual(body["cfg_scale"], 5.5)
        self.assertEqual(body["width"], 640)
        self.assertEqual(body["height"], 480)
        self.assertEqual(body["seed"], 7)
        # NDJSON records: identical shape to lemond mode, generation_info = parameters
        records = [json.loads(l) for l in p.stdout.splitlines()]
        self.assertEqual(records[-1]["type"], "summary")
        self.assertEqual(records[-1]["exit_code"], 0)
        imgs = [r for r in records if r["type"] == "image"]
        self.assertEqual(len(imgs), 2)
        self.assertTrue(all(r["status"] == "ok" for r in imgs))
        self.assertEqual(imgs[0]["generation_info"]["steps"], 30)
        self.assertEqual(imgs[0]["generation_info"]["seed"], 7)

    def test_direct_registry_defaults(self):
        # no --steps/--cfg/--size: the model record's recipe_options fill the body
        p = self.run_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                           "-p", "A", "-m", "SD-1.5", "-o", "out",
                           "--base-url", self.base)
        body = self.sd_requests()[0]["body"]
        self.assertEqual(body["steps"], 20)
        self.assertEqual(body["cfg_scale"], 7.5)
        self.assertEqual(body["width"], 512)
        self.assertEqual(body["height"], 512)

    # -- 22. model resolution ----------------------------------------------------

    def test_direct_builtin_hf_resolution(self):
        fixture = self.write_hf_fixture(self.tmp / "hf", with_refs=True)
        p = self.run_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                           "-p", "A", "-m", "SD-Turbo", "-o", "out",
                           "--base-url", self.base,
                           env={"HF_HOME": str(self.tmp / "hf")})
        self.assertIn("wrote SD-Turbo_0_0.png", p.stderr)
        starts = [l for l in self.sd_lifecycle() if l.startswith("START")]
        self.assertEqual(len(starts), 1)
        self.assertIn(f"-m {fixture}", starts[0])

    def test_direct_hf_resolution_refsless_fallback(self):
        fixture = self.write_hf_fixture(self.tmp / "hf", with_refs=False)
        p = self.run_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                           "-p", "A", "-m", "SD-Turbo", "-o", "out",
                           "--base-url", self.base,
                           env={"HF_HOME": str(self.tmp / "hf")})
        self.assertIn("wrote SD-Turbo_0_0.png", p.stderr)
        self.assertIn(f"-m {fixture}", self.sd_lifecycle()[0])

    def test_direct_user_prefix_stripped(self):
        p = self.run_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                           "-p", "A", "-m", "user.SD-1.5", "-o", "out",
                           "--base-url", self.base)
        # resolution strips the `user.` prefix; the typed name stays the display
        # name for filenames (as in lemond mode)
        self.assertEqual(self.files_in(), ["user.SD-1.5_0_0.png"])
        self.assertIn("-m " + str(self.checkpoint), self.sd_lifecycle()[0])

    def test_direct_multicomponent_model(self):
        # spec §11 case 29: a `checkpoints` role record starts sd-server the way
        # lemond itself does (D21): --diffusion-model + per-role flags, no -m.
        main_cp = self.tmp / "checkpoints" / "zimage.safetensors"
        te_cp = self.tmp / "checkpoints" / "qwen_3_4b.safetensors"
        vae_cp = self.tmp / "checkpoints" / "ae.safetensors"
        for f in (main_cp, te_cp, vae_cp):
            f.write_bytes(b"fake-weights")
        catalog = json.loads(self.metadata.read_text())
        catalog.append({"id": "ZImageTest", "recipe": "sd-cpp", "downloaded": True,
                        "components": [],
                        "checkpoints": {"main": str(main_cp),
                                        "text_encoder": str(te_cp),
                                        "vae": str(vae_cp)},
                        "recipe_options": {"steps": 9, "cfg_scale": 1}})
        self.metadata.write_text(json.dumps(catalog))
        p = self.run_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                           "-p", "A", "-m", "ZImageTest", "-o", "out",
                           "--base-url", self.base)
        self.assertEqual(self.files_in(), ["ZImageTest_0_0.png"])
        start = self.sd_lifecycle()[0]
        self.assertIn(f"--diffusion-model {main_cp}", start)
        self.assertIn(f"--llm {te_cp}", start)
        self.assertIn(f"--vae {vae_cp}", start)
        self.assertNotIn(" -m ", start)
        # the record's recipe_options feed the request body (no CLI steps/cfg)
        body = self.sd_requests()[0]["body"]
        self.assertEqual((body.get("steps"), body.get("cfg_scale")), (9, 1))
        self.assert_no_orphans()

    def test_direct_multicomponent_main_only_and_failures(self):
        # a `checkpoints` mapping with only `main` behaves like the single-file
        # form (-m); an unknown role or an unresolvable component fails that
        # model in pre-flight (exit-4 semantics, §6.7/§7.3)
        main_cp = self.tmp / "checkpoints" / "mainonly.safetensors"
        main_cp.write_bytes(b"fake-weights")
        catalog = json.loads(self.metadata.read_text())
        catalog += [
            {"id": "MainOnly", "recipe": "sd-cpp", "downloaded": True,
             "components": [], "checkpoints": {"main": str(main_cp)}},
            {"id": "BadRole", "recipe": "sd-cpp", "downloaded": True,
             "components": [],
             "checkpoints": {"main": str(main_cp), "clip_vision": str(main_cp)}},
            {"id": "MissingTE", "recipe": "sd-cpp", "downloaded": True,
             "components": [],
             "checkpoints": {"main": str(main_cp),
                             "text_encoder": str(self.tmp / "nope.safetensors")}},
        ]
        self.metadata.write_text(json.dumps(catalog))
        p = self.run_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                           "-p", "A", "-m", "BadRole", "-m", "MissingTE",
                           "-m", "MainOnly", "-o", "out",
                           "--base-url", self.base, expect_exit=4)
        self.assertIn("[BadRole] FAILED: unknown checkpoint role 'clip_vision'", p.stderr)
        self.assertIn("[MissingTE] FAILED: role text_encoder: checkpoint file not found",
                      p.stderr)
        self.assertIn("wrote MainOnly_0_0.png", p.stderr)
        self.assertIn("-m " + str(main_cp), self.sd_lifecycle()[0])
        self.assert_no_orphans()

    def test_direct_resolution_failures(self):
        # extend the catalog with failure cases, then run good+bad mixed
        catalog = json.loads(self.metadata.read_text())
        abs_cp = str(self.checkpoint)
        catalog += [
            {"id": "NotSD", "recipe": "llamacpp", "checkpoint": abs_cp,
             "downloaded": True},
            {"id": "NotDownloaded", "recipe": "sd-cpp", "checkpoint": abs_cp,
             "downloaded": False},
            {"id": "MultiComp", "recipe": "sd-cpp", "checkpoint": abs_cp,
             "downloaded": True, "components": ["a", "b"]},
            {"id": "MissingFile", "recipe": "sd-cpp",
             "checkpoint": str(self.tmp / "nope.safetensors"),
             "downloaded": True},
        ]
        self.metadata.write_text(json.dumps(catalog))
        p = self.run_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                           "-p", "A", "-m", "NotSD", "-m", "NotDownloaded",
                           "-m", "MultiComp", "-m", "MissingFile",
                           "-m", "Ghost", "-m", "SD-1.5", "-o", "out",
                           "--base-url", self.base, expect_exit=4)
        self.assertIn("[NotSD] FAILED: not an sd-cpp model", p.stderr)
        self.assertIn("[NotDownloaded] FAILED: model not downloaded", p.stderr)
        self.assertIn("[MultiComp] FAILED: multi-component recipe", p.stderr)
        self.assertIn("[MissingFile] FAILED: checkpoint file not found", p.stderr)
        self.assertIn("[Ghost] FAILED: not found in lemond's model records", p.stderr)
        self.assertIn("wrote SD-1.5_0_0.png", p.stderr)
        self.assertIn("done: 1/6 images written to", p.stderr)
        self.assert_no_orphans()

    def test_direct_unreachable_metadata(self):
        p = self.run_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                           "-p", "A", "-m", "SD-1.5", "-o", "out",
                           "--base-url", f"http://127.0.0.1:{dead_port()}",
                           expect_exit=5)
        self.assertIn("direct mode pre-flight failed", p.stderr)

    # -- 23. server lifecycle ------------------------------------------------------

    def test_direct_lifecycle_one_instance_per_model(self):
        p = self.run_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                           "-m", "SD-1.5", "-m", AMAZING_RENDER,
                           "-o", "out", "--base-url", self.base, stdin="P0\nP1\n")
        life = self.sd_lifecycle()
        starts = [l for l in life if l.startswith("START")]
        stops = [l for l in life if l.startswith("STOP")]
        self.assertEqual(len(starts), 2)
        self.assertEqual(len(stops), 2)
        self.assertIn("-m " + str(self.checkpoint), starts[0])
        self.assertIn("--listen-port", starts[0])
        # model-major: both SD-1.5 requests precede both AmazingRender requests
        reqs = self.sd_requests()
        self.assertEqual(len(reqs), 4)
        models_order = [r["body"]["prompt"] for r in reqs]
        self.assertEqual(models_order, ["P0", "P1", "P0", "P1"])
        self.assert_no_orphans()

    def test_direct_missing_binary(self):
        p = self.run_rigen("--direct-sd", "--sd-server", "/nonexistent/sd-server",
                           "-p", "A", "-m", "SD-1.5", "-o", "out",
                           "--base-url", self.base, expect_exit=5)
        self.assertIn("--sd-server binary not found", p.stderr)
        self.assertEqual(len(self.sd_requests()), 0, "no request may be sent")

    # -- 24. sampling progress ---------------------------------------------------

    def test_direct_sampling_progress_pipe_cadence(self):
        self.sd_control.write_text("DELAY 3000 STEPS 30", encoding="utf-8")
        p = self.run_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                           "-p", "A", "-m", "SD-1.5", "-o", "out",
                           "--base-url", self.base)
        sampling = [l for l in p.stderr.splitlines() if "sampling " in l]
        self.assertTrue(any("sampling " in l and "SD-1.5" in l for l in sampling))
        self.assertLessEqual(len(sampling), 12,
                             "on a pipe, lines must be limited to 10%-point crossings")
        self.assertIn("wrote SD-1.5_0_0.png", p.stderr)

    def test_direct_sampling_progress_quiet(self):
        self.sd_control.write_text("DELAY 1500 STEPS 30", encoding="utf-8")
        p = self.run_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                           "-p", "A", "-m", "SD-1.5", "-o", "out", "--quiet",
                           "--base-url", self.base)
        self.assertNotIn("sampling ", p.stderr)
        self.assertTrue((self.outdir / "SD-1.5_0_0.png").exists())

    # -- 25. preview ---------------------------------------------------------------

    def test_direct_preview_lifecycle(self):
        self.sd_control.write_text("DELAY 2500 PREVIEW 1", encoding="utf-8")
        p = self._spawn_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                              "-p", "A", "-m", "SD-1.5", "-o", "out", "--preview",
                              "--base-url", self.base)
        deadline = time.monotonic() + 8
        seen = set()
        while time.monotonic() < deadline and len(seen) < 1:
            for f in self.outdir.glob("SD-1.5_0_0.preview.jpg"):
                seen.add(f.name)
            time.sleep(0.02)
        self.assertTrue(seen, "the preview file must exist while the request is in flight")
        out, err = p.communicate(timeout=30)
        self.assertEqual(p.returncode, 0)
        self.assertEqual(self.files_in(), ["SD-1.5_0_0.png"],
                         "the preview file must be removed when the request settles")
        self.assertFalse(list(self.outdir.glob("*.preview.jpg")))

    def test_direct_preview_removed_on_failure(self):
        self.sd_control.write_text("FAIL", encoding="utf-8")
        p = self.run_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                           "-p", "A", "-m", "SD-1.5", "-o", "out", "--preview",
                           "--base-url", self.base, expect_exit=4)
        self.assertEqual(self.files_in(), [])
        self.assertIn("FAILED:", p.stderr)

    def test_direct_preview_dedup(self):
        # patch 1.4.1: identical frames are skipped — the preview file is only
        # rewritten when the frame actually changed (spec §6.10).
        self.sd_control.write_text("DELAY 6000 PREVIEW 1 STATICPREVIEW 1",
                                   encoding="utf-8")
        p = self._spawn_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                              "-p", "A", "-m", "SD-1.5", "-o", "out", "--preview",
                              "--base-url", self.base)
        path = self.outdir / "SD-1.5_0_0.preview.jpg"
        versions = set()
        deadline = time.monotonic() + 20
        while p.poll() is None and time.monotonic() < deadline:
            try:
                versions.add(os.stat(path).st_mtime_ns)
            except FileNotFoundError:
                pass
            time.sleep(0.1)
        p.communicate(timeout=10)
        self.assertEqual(p.returncode, 0)
        # the frame never changed: exactly one write (unthrottled/undeduped
        # would be ~11 at the 0.5 s poll cadence)
        self.assertEqual(len(versions), 1,
                         f"identical frames must not be rewritten ({len(versions)})")
        self.assertEqual(p.returncode, 0)

    def test_direct_preview_throttled(self):
        # riview settles a file after its settle window (80 % of --stable-ms,
        # 1.6 s by default; riview rev 1.9 holds the frame while a rewrite
        # settles); the poller must therefore write the preview at most once per
        # 3 s (spec §6.10), else the preview is never displayed.
        self.sd_control.write_text("DELAY 7000 PREVIEW 1", encoding="utf-8")
        p = self._spawn_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                              "-p", "A", "-m", "SD-1.5", "-o", "out", "--preview",
                              "--base-url", self.base)
        path = self.outdir / "SD-1.5_0_0.preview.jpg"
        versions = set()   # mtime_ns: one entry per distinct write
        settled_writes = 0  # samples where the newest write is ≥ 2 s old (riview-settleable)
        newest = None
        deadline = time.monotonic() + 20
        while p.poll() is None and time.monotonic() < deadline:
            try:
                st = os.stat(path)
            except FileNotFoundError:
                st = None
            if st is not None:
                versions.add(st.st_mtime_ns)
            if versions:
                newest = max(versions)
            if newest is not None:
                age = time.time() - newest / 1e9
                if age >= 2.0:
                    settled_writes += 1
            time.sleep(0.1)
        p.communicate(timeout=10)
        self.assertEqual(p.returncode, 0)
        self.assertFalse(path.exists())
        # ~7 s of sampling: first frame immediate, then one per ≥ 3 s ⇒ ≤ 4
        # writes total (unthrottled: ~13)
        self.assertLessEqual(len(versions), 4,
                             f"preview rewritten too often ({len(versions)} writes)")
        self.assertGreaterEqual(len(versions), 2, "expected throttled writes")
        # riview-visibility guarantee: repeatedly, the newest write is ≥ 2 s old
        # while the file still exists — i.e. riview always has a settleable preview
        self.assertGreater(settled_writes, 0,
                           "no settleable window observed")

    def test_direct_preview_requires_direct(self):
        p = self.run_rigen("--preview", "-p", "A", "-m", "SD-1.5",
                           "--base-url", self.base, expect_exit=2)
        self.assertIn("--preview, --sd-server and --sd-args require --direct-sd",
                      p.stderr)

    # -- ETA suffix (§6.10, D19) -------------------------------------------------

    ETA_LINE = re.compile(
        r"sampling \d+/\d+ \((\d+)%\)(?: (\d+)(?::(\d\d))?(?::(\d\d))? left)?")

    @staticmethod
    def _eta_seconds(m):
        h, mn, s = m.group(2), m.group(3), m.group(4)
        if h is None:
            return None
        if s is None:            # M:SS
            return int(h) * 60 + int(mn or 0)
        return int(h) * 3600 + int(mn) * 60 + int(s)

    def test_direct_eta_single(self):
        # The fake ramp is step-quantized but aligned: progress = done/steps and
        # step k completes at exactly k/STEPS of the delay, so the extrapolated
        # ETA must track the true remaining time closely.
        self.sd_control.write_text("DELAY 9000 STEPS 25", encoding="utf-8")
        p = self._spawn_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                              "-p", "A", "-m", "SD-1.5", "-o", "out",
                              "--base-url", self.base)
        out, err = p.communicate(timeout=40)
        self.assertEqual(p.returncode, 0)
        rows = []
        for ln in err.splitlines():
            m = self.ETA_LINE.search(ln)
            if m:
                rows.append((int(m.group(1)), self._eta_seconds(m)))
        self.assertGreaterEqual(len(rows), 5, f"too few progress lines: {rows}")
        # gate: below the 2 s / 5 % warm-up there is no suffix (the 10 % line
        # fires at ~0.9 s of a 9 s ramp)
        early = [r for r in rows if r[0] <= 10]
        self.assertTrue(early and early[0][1] is None,
                        f"ETA must be hidden during warm-up: {rows}")
        # from 30 % on (≈ 2.7 s) the suffix is present and tracks the truth
        checked = 0
        for pct, eta in rows:
            if pct < 30:
                continue
            self.assertIsNotNone(eta, f"missing ETA at {pct}%: {rows}")
            true_remaining = 9.0 * (1 - pct / 100.0)
            self.assertAlmostEqual(eta, true_remaining, delta=2.5,
                                   msg=f"ETA off at {pct}%: {rows}")
            checked += 1
        self.assertGreaterEqual(checked, 5, f"too few ETA lines: {rows}")

    def test_direct_eta_batch(self):
        # --count 2: two sequential jobs; the ETA must cover the WHOLE request
        # (staying ~continuous across the job switch), not restart per job.
        self.sd_control.write_text("DELAY 8000 STEPS 25", encoding="utf-8")
        p = self._spawn_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                              "-p", "A", "-m", "SD-1.5", "-o", "out", "-n", "2",
                              "--base-url", self.base)
        out, err = p.communicate(timeout=40)
        self.assertEqual(p.returncode, 0)
        etas = []
        for ln in err.splitlines():
            m = self.ETA_LINE.search(ln)
            if m and self._eta_seconds(m) is not None:
                etas.append(self._eta_seconds(m))
        self.assertGreaterEqual(len(etas), 4, f"too few ETA lines: {etas}")
        # whole-request ETA: max ≈ 6 s (first line at elapsed ≈ 2 s of 8 s), and
        # monotone decreasing within jitter — a per-job restart would jump to ~80 s
        self.assertLessEqual(max(etas), 8, f"ETA must cover the request, not a job: {etas}")
        for a, b in zip(etas, etas[1:]):
            self.assertLessEqual(b, a + 1, f"ETA must not jump at a job switch: {etas}")
        self.assertLessEqual(etas[-1], 3, f"final ETA should approach 0: {etas}")

    def test_direct_eta_step_anchored(self):
        # D19: the ETA base is re-derived only when the sampling step advances;
        # between advances it counts down wall-clock. With the step-quantized
        # fake (1.2 s per step) the displayed countdown must therefore never
        # rise — the pre-D19 per-poll recomputation made it climb between steps
        # (elapsed grows while frac is frozen) and sawtooth.
        self.sd_control.write_text("DELAY 12000 STEPS 10", encoding="utf-8")
        p = self._spawn_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                              "-p", "A", "-m", "SD-1.5", "-o", "out",
                              "--base-url", self.base)
        out, err = p.communicate(timeout=40)
        self.assertEqual(p.returncode, 0)
        etas = []
        for ln in err.splitlines():
            m = self.ETA_LINE.search(ln)
            if m and self._eta_seconds(m) is not None:
                etas.append((int(m.group(1)), self._eta_seconds(m)))
        # steps are 1.2 s apart and every step crosses a 10 % bucket: the gated
        # events (≥ 2 s, ≥ 5 %) start at step 2 of 10 → buckets 20..90
        self.assertGreaterEqual(len(etas), 5, f"too few ETA lines: {etas}")
        # monotone countdown (small slack for the flip-midpoint estimate and
        # M:SS rounding); the sawtooth regression climbs by ≈ 4 s per step here
        for (p1, e1), (p2, e2) in zip(etas, etas[1:]):
            self.assertLessEqual(e2, e1 + 1, f"ETA must not rise between steps: {etas}")
        # the base tracks the true remaining time at each step flip (the fake's
        # quantization is aligned, so ETA ≈ DELAY × (1 − pct/100))
        for pct, eta in etas:
            self.assertAlmostEqual(eta, 12.0 * (1 - pct / 100.0), delta=2.0,
                                   msg=f"ETA off at {pct}%: {etas}")

    def test_direct_eta_glide(self):
        # D19 variant 1: the countdown is re-timed at each step, never jumped.
        # The fake runs 5 fast steps (1 s) then 5 slow steps (3 s); when the
        # slowdown becomes observable the display must GLIDE upward (user-
        # approved) instead of snapping to the re-derived base — no displayed
        # value may jump by more than 2 s between consecutive updates (the
        # snapping implementation would jump by ≈ 3-4 s at the first slow step).
        # A pseudo-terminal is used because the TTY path renders every ETA
        # change (write-on-change); pipe-mode bucket lines are too sparse during
        # slow steps to show the glide.
        import pty
        import select
        self.sd_control.write_text(
            "DELAY 20000 STEPS 10 SLOWAT 5 SLOWX 3", encoding="utf-8")
        master, slave = pty.openpty()
        env = dict(os.environ,
                   RIGEN_FAKE_SD_LOG=str(self.sdlog),
                   RIGEN_FAKE_SD_CONTROL=str(self.sd_control))
        p = subprocess.Popen(
            [sys.executable, str(RIGEN), "--direct-sd", "--sd-server", str(FAKE_SD),
             "-p", "A", "-m", "SD-1.5", "-o", "out", "--base-url", self.base],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=slave,
            cwd=self.tmp, env=env)
        os.close(slave)
        chunks = []
        deadline = time.monotonic() + 60
        while p.poll() is None and time.monotonic() < deadline:
            r, _, _ = select.select([master], [], [], 0.2)
            if r:
                try:
                    data = os.read(master, 65536)
                except OSError:
                    break
                if data:
                    chunks.append(data.decode("utf-8", "replace"))
        p.wait(timeout=10)
        try:
            while True:
                r, _, _ = select.select([master], [], [], 0.1)
                if not r:
                    break
                data = os.read(master, 65536)
                if not data:
                    break
                chunks.append(data.decode("utf-8", "replace"))
        except OSError:
            pass
        os.close(master)
        self.assertEqual(p.returncode, 0)
        text = "".join(chunks).replace("\r\n", "\r")
        etas = []
        for frame in text.split("\r"):
            if "sampling" not in frame:
                continue
            m = self.ETA_LINE.search(frame)
            if m and self._eta_seconds(m) is not None:
                etas.append(self._eta_seconds(m))
        self.assertGreaterEqual(len(etas), 6, f"too few ETA frames: {etas}")
        for a, b in zip(etas, etas[1:]):
            self.assertLessEqual(b, a + 2,
                                 f"ETA must glide, not jump: {etas}")
        self.assertTrue(any(b > a for a, b in zip(etas, etas[1:])),
                        f"the slowdown must show as a rising countdown: {etas}")

    # -- 26. interrupts ------------------------------------------------------------

    def test_direct_interrupt_graceful(self):
        # spec §11 case 26 (rev 1.6): SIGINT mid-request → the interrupt
        # message is printed, but the poller — in its own session (D20) —
        # keeps polling: sampling lines and preview rewrites continue until
        # the response arrives; then the usual settle sequence.
        self.sd_control.write_text("DELAY 7000 PREVIEW 1", encoding="utf-8")
        p = self._spawn_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                              "-p", "A", "-m", "SD-1.5", "-o", "out",
                              "--preview", "--base-url", self.base)
        self.wait_for_sd_requests(1)
        time.sleep(0.8)  # first poll (~0.5 s) → first preview write exists
        path = self.outdir / "SD-1.5_0_0.preview.jpg"
        self.assertTrue(path.exists(), "preview must exist before the interrupt")
        pre_versions = {os.stat(path).st_mtime_ns}
        os.killpg(p.pid, signal.SIGINT)  # a terminal Ctrl+C: the whole group
        versions = set(pre_versions)
        deadline = time.monotonic() + 20
        while p.poll() is None and time.monotonic() < deadline:
            try:
                versions.add(os.stat(path).st_mtime_ns)
            except FileNotFoundError:
                if not path.exists():
                    break  # settle removed the preview — nothing more to see
            time.sleep(0.05)
        out, err = p.communicate(timeout=20)
        self.assertEqual(p.returncode, 130)
        self.assertEqual(self.files_in(), ["SD-1.5_0_0.png"],
                         "graceful stop must save the in-flight image")
        self.assertFalse(list(self.outdir.glob("*.preview.jpg")),
                         "the preview file must be removed when the request settles")
        err_lines = err.splitlines()
        idx = next(i for i, l in enumerate(err_lines)
                   if "interrupt requested - exiting after current generation" in l)
        self.assertIn("stopping after interrupt: 1 of 1 planned", err)
        self.assertIn("STOP", "\n".join(self.sd_lifecycle()))
        # the poller survived the SIGINT: sampling lines continue after the
        # interrupt message (pre-rev-1.6 the poller died with the group and
        # the remainder of the request was silent)
        post = [l for l in err_lines[idx + 1:] if re.search(r"sampling \d+/\d+", l)]
        self.assertTrue(post,
                        "sampling lines must continue after the interrupt message")
        # ... and the preview file keeps being rewritten (frames differ per step)
        self.assertGreaterEqual(len(versions), 2,
                                f"preview must be rewritten after the interrupt ({len(versions)})")
        self.assert_no_orphans()
        self.assert_no_poller()

    def test_direct_interrupt_abort(self):
        self.sd_control.write_text("DELAY 6000 PREVIEW 1", encoding="utf-8")
        p = self._spawn_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                              "-p", "A", "-m", "SD-1.5", "-o", "out", "--json",
                              "--preview", "--base-url", self.base)
        self.wait_for_sd_requests(1)
        os.killpg(p.pid, signal.SIGINT)  # a terminal Ctrl+C: the whole group
        time.sleep(0.4)
        os.killpg(p.pid, signal.SIGINT)
        t0 = time.monotonic()
        out, err = p.communicate(timeout=15)
        elapsed = time.monotonic() - t0
        self.assertEqual(p.returncode, 130)
        self.assertLess(elapsed, 3.0, "second SIGINT must abort promptly")
        self.assertEqual(self.files_in(), [])
        self.assertIn("aborting immediately, discarding current generation", err)
        self.assertNotIn('"type": "summary"', out)
        self.assert_no_orphans()
        time.sleep(0.3)  # let any stray poller exit before checking
        self.assert_no_poller()
        self.assertFalse(list(self.outdir.glob("*.preview.jpg")),
                         "the abort must remove the preview file")

    # -- 27. model-major ordering / filenames ---------------------------------------

    def test_direct_filenames_full_list_positions(self):
        p = self.run_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                           "-m", AMAZING_RENDER, "-o", "out",
                           "--start", "1", "--base-url", self.base,
                           stdin="P0\nP1\nP2\n", expect_exit=0)
        self.assertEqual(self.files_in(), [f"{AMAZING_RENDER.replace(chr(0x2011), '-')}_1_0.png",
                                           f"{AMAZING_RENDER.replace(chr(0x2011), '-')}_2_0.png"])
        reqs = self.sd_requests()
        self.assertEqual([r["body"]["prompt"] for r in reqs], ["P1", "P2"])

    # -- direct dry-run --------------------------------------------------------------

    def test_direct_dry_run(self):
        p = self.run_rigen("--direct-sd", "--sd-server", str(FAKE_SD),
                           "-p", "hello", "-m", "SD-1.5", "-n", "2",
                           "--dry-run", "--base-url", self.base)
        self.assertIn("# dry-run: 1 request(s), 2 image(s) planned (direct mode", p.stdout)
        self.assertIn("## sd-server:", p.stdout)
        self.assertIn(f"-m {self.checkpoint}", p.stdout)
        self.assertIn("POST http://127.0.0.1:<auto>/sdapi/v1/txt2img", p.stdout)
        self.assertIn('"batch_size": 2', p.stdout)
        self.assertIn('"steps": 20', p.stdout)
        self.assertFalse(self.sdlog.exists(), "dry-run must not start a server")
        self.assertFalse(self.logfile.exists(), "dry-run must not touch the generation API")

    # -- per-model backend flavor + --sd-args (rev 1.7, spec §11 cases 30–33) ----

    def _make_flavor_fixtures(self, default_backend="rocm", options=None):
        """Fixture sd-server install tree (flat vulkan + rocm-stable build/bin,
        both the fake server), a system-info document and per-model options —
        wired in via the RIGEN_LEMONADE_BIN_DIR hook (D22). Returns the resolved
        (bin_dir, vulkan_bin, rocm_bin) paths."""
        bin_dir = self.tmp / "lemonade-bin"
        vulkan_bin = bin_dir / "sd-cpp" / "vulkan" / "sd-server"
        rocm_bin = bin_dir / "sd-cpp" / "rocm-stable" / "build" / "bin" / "sd-server"
        vulkan_bin.parent.mkdir(parents=True)
        rocm_bin.parent.mkdir(parents=True)
        shutil.copy2(FAKE_SD, vulkan_bin)
        shutil.copy2(FAKE_SD, rocm_bin)
        self.sysinfo.write_text(json.dumps(
            {"recipes": {"sd-cpp": {"default_backend": default_backend}}}))
        self.options.write_text(json.dumps(options or {}))
        return bin_dir, vulkan_bin.resolve(), rocm_bin.resolve()

    @staticmethod
    def _flavor_env(bin_dir):
        return {"RIGEN_LEMONADE_BIN_DIR": str(bin_dir)}

    def test_direct_flavor_from_options(self):
        """Case 30: the model's effective sd-cpp_backend picks the flavor and
        the install layout; the global fallback (system-info) covers the rest."""
        bin_dir, vulkan_bin, rocm_bin = self._make_flavor_fixtures(
            options={AMAZING_RENDER: {"sd-cpp_backend": "vulkan"}})
        p = self.run_rigen("--direct-sd", "-p", "A", "-m", AMAZING_RENDER,
                           "-m", "SD-1.5", "-o", "out", "--base-url", self.base,
                           env=self._flavor_env(bin_dir))
        self.assertEqual(p.returncode, 0)
        self.assertIn(f"[{AMAZING_RENDER}] backend vulkan: {vulkan_bin}", p.stderr)
        self.assertIn("(extra flags: --diffusion-fa --vae-tiling)", p.stderr)
        self.assertIn(f"[SD-1.5] backend rocm-stable: {rocm_bin}", p.stderr)
        starts = [l for l in self.sd_lifecycle() if l.startswith("START")]
        self.assertTrue(any(str(vulkan_bin) in l for l in starts), starts)
        self.assertTrue(any(str(rocm_bin) in l for l in starts), starts)
        self.assertEqual(len(starts), 2)  # one server per model
        self.assertEqual(len(self.sd_requests()), 2)
        self.assert_no_orphans()

    def test_direct_flavor_fallback_note(self):
        """Case 30: an option naming an uninstalled flavor (cuda) falls back to
        the global flavor with a stderr note."""
        bin_dir, vulkan_bin, rocm_bin = self._make_flavor_fixtures(
            options={AMAZING_RENDER: {"sd-cpp_backend": "cuda"}})
        p = self.run_rigen("--direct-sd", "-p", "A", "-m", AMAZING_RENDER,
                           "-o", "out", "--base-url", self.base,
                           env=self._flavor_env(bin_dir))
        self.assertEqual(p.returncode, 0)
        self.assertIn("backend 'cuda' not installed — using rocm-stable", p.stderr)
        self.assertIn(f"backend rocm-stable: {rocm_bin}", p.stderr)
        self.assert_no_orphans()

    def test_direct_flavor_missing_binary_fails_run(self):
        """Case 31: no binary for any probe order → every model fails in
        pre-flight (exit 4), each message listing the tried paths."""
        bin_dir, vulkan_bin, _ = self._make_flavor_fixtures()
        vulkan_bin.unlink()
        rocm_bin = (bin_dir / "sd-cpp" / "rocm-stable" / "build" / "bin"
                    / "sd-server").resolve()
        rocm_bin.unlink()
        p = self.run_rigen("--direct-sd", "-p", "A", "-m", "SD-1.5",
                           "-m", AMAZING_RENDER, "-o", "out",
                           "--base-url", self.base, env=self._flavor_env(bin_dir),
                           expect_exit=4)
        self.assertIn("sd-server binary not found (tried:", p.stderr)
        self.assertIn("[SD-1.5] FAILED", p.stderr)
        self.assertIn(f"[{AMAZING_RENDER}] FAILED", p.stderr)
        self.assertEqual(self.sd_lifecycle(), [])

    def test_direct_options_404_uses_global(self):
        """Case 31: an options 404 (no entries) is not an error — the global
        fallback flavor (system-info) applies."""
        bin_dir, vulkan_bin, rocm_bin = self._make_flavor_fixtures(
            default_backend="vulkan")
        p = self.run_rigen("--direct-sd", "-p", "A", "-m", "SD-1.5", "-o", "out",
                           "--base-url", self.base, env=self._flavor_env(bin_dir))
        self.assertEqual(p.returncode, 0)
        self.assertIn(f"[SD-1.5] backend vulkan: {vulkan_bin}", p.stderr)
        self.assert_no_orphans()

    def test_direct_sd_args_defaults_and_override(self):
        """Case 33: the flavor default (--diffusion-fa --vae-tiling on vulkan,
        none on rocm) lands after the checkpoint flags; an explicit --sd-args
        replaces it (both flavors); '' disables even the vulkan default."""
        bin_dir, vulkan_bin, rocm_bin = self._make_flavor_fixtures(
            options={AMAZING_RENDER: {"sd-cpp_backend": "vulkan"}})

        def starts_for(extra_args_args):
            p = self.run_rigen("--direct-sd", "-p", "A", "-m", AMAZING_RENDER,
                               "-m", "SD-1.5", "-o", "out", "--base-url", self.base,
                               *extra_args_args, env=self._flavor_env(bin_dir))
            self.assertEqual(p.returncode, 0)
            starts = [l for l in self.sd_lifecycle() if l.startswith("START")]
            self.assertEqual(len(starts), 2)
            v = next(l for l in starts if str(vulkan_bin) in l)
            r = next(l for l in starts if str(rocm_bin) in l)
            self.sdlog.unlink()  # reset for the next sub-run
            return v, r

        v, r = starts_for([])
        self.assertIn("--diffusion-fa --vae-tiling", v)
        self.assertLess(v.index("-m "), v.index(" --diffusion-fa"))  # flags last
        self.assertNotIn("--diffusion-fa", r)
        # an explicit value replaces the flavor default on BOTH flavors; values
        # beginning with '-' need the attached form (--sd-args=VALUE), since
        # argparse consumes unattached option-like tokens as options (D23)
        v, r = starts_for(["--sd-args=--foo --bar"])
        self.assertIn("--foo --bar", v)
        self.assertNotIn("--vae-tiling", v)
        self.assertIn("--foo --bar", r)
        v, r = starts_for(["--sd-args="])
        self.assertNotIn("--diffusion-fa", v)  # '' disables even the default
        self.assertNotIn("--foo", v)
        self.assert_no_orphans()

    def test_direct_sd_args_requires_direct(self):
        p = self.run_rigen("-p", "A", "-m", "SD-1.5", "--sd-args=--foo",
                           "--base-url", self.base, expect_exit=2)
        self.assertIn("--preview, --sd-server and --sd-args require --direct-sd",
                      p.stderr)

    def test_direct_dry_run_flavor_and_args(self):
        """Case 32/33: dry-run prints each model's own binary and effective
        extra flags, without starting anything."""
        bin_dir, vulkan_bin, rocm_bin = self._make_flavor_fixtures(
            options={AMAZING_RENDER: {"sd-cpp_backend": "vulkan"}})
        p = self.run_rigen("--direct-sd", "--dry-run", "-p", "A",
                           "-m", AMAZING_RENDER, "-m", "SD-1.5",
                           "--base-url", self.base, env=self._flavor_env(bin_dir))
        self.assertEqual(p.returncode, 0)
        self.assertIn(f"## sd-server: {vulkan_bin} --listen-port <auto> "
                      f"-m {self.checkpoint} --diffusion-fa --vae-tiling", p.stdout)
        self.assertIn(f"## sd-server: {rocm_bin} --listen-port <auto> "
                      f"-m {self.checkpoint}\n", p.stdout)
        self.assertFalse(self.sdlog.exists())
        self.assertFalse(self.logfile.exists())


class TestGpuGate(unittest.TestCase):
    """The GPU-busy gate itself — NEVER gated (it must run exactly when
    everything else cannot): the detection is precise (the runner never
    self-matches; the resident sd-server backend is exempt) and a decoy
    foreign generation is seen and, once gone, forgotten."""

    def test_patterns_do_not_match_the_runner(self):
        cmd = "python3 tests/test_rigen.py"
        for regex, _kind in _GPU_TASK_PATTERNS:
            self.assertIsNone(regex.search(cmd))
        # The real shapes DO match (the owner's live invocations):
        self.assertTrue(_GPU_TASK_PATTERNS[0][0].search(
            "python3 /home/max/.local/bin/rigen --count 2 --verbose"))
        self.assertTrue(_GPU_TASK_PATTERNS[0][0].search("./rigen --direct-sd"))
        self.assertTrue(_GPU_TASK_PATTERNS[1][0].search(
            "_sd-poll /home/pi/lemonade/images"))
        # The non-sd-cpp backends are matched by NAME — a VULKAN backend
        # never registers in the KFD table (the 2026-12-24 live
        # experiment: the owner's Gemma llama-server, vulkan build, was
        # invisible to rocm-smi while holding the GPU):
        self.assertTrue(_GPU_TASK_PATTERNS[2][0].search(
            "/var/cache/lemonade/bin/llamacpp/vulkan/llama-server -m gemma.gguf"
            " --port 8002"))
        self.assertTrue(_GPU_TASK_PATTERNS[3][0].search(
            "/var/cache/lemonade/bin/thenoise/rocm/bin/thenoise --port 8010"))
        # And the resident sd-server must NOT be name-matched (it would
        # false-gate every run; the KFD exemption handles it):
        sdserver = ("/var/cache/lemonade/bin/sd-cpp/rocm-stable/build/bin/"
                    "sd-server --listen-port 8002")
        for regex, _kind in _GPU_TASK_PATTERNS:
            self.assertIsNone(regex.search(sdserver))

    def test_mem_busy_threshold(self):
        # The memory signal: vram + gtt summed per card, percentage of
        # the card's own total; the busiest card over the line decides.
        self.assertIsNone(_mem_busy([]))
        self.assertIsNone(_mem_busy([("card0", 1, 100)]))      # 1%: quiet
        self.assertIsNone(_mem_busy([("card0", 20, 100)]))     # exactly at
                                                             # the line
        detail = _mem_busy([("card1", 25, 100)])               # 25%: busy
        self.assertIn("card1", detail)
        self.assertIn("25% > 20%", detail)
        detail = _mem_busy([("card0", 5, 100), ("card1", 60, 100)])
        self.assertIn("card1", detail)                         # the busiest
        self.assertIsNone(_mem_busy([("card0", 999, 0)]))      # no total

    def test_vram_readings_shape(self):
        # The sysfs scan: real cards report with a positive total;
        # connector dirs (card1-DP-x) produce no entries.
        readings = _vram_readings()
        self.assertTrue(all(total > 0 and used >= 0
                            for _n, used, total in readings))
        self.assertTrue(all("-" not in n for n, _u, _t in readings))

    def test_rocm_parse_exempts_the_resident_backend(self):
        table = """\n\n=== KFD Processes ===\nget_compute_process_info_by_pid, Not supported\nKFD process information:\nPID    PROCESS NAME  GPU(s)  VRAM USED\n111  sd-server     1       UNKNOWN\n222  python3       1       8192 MiB\n=== End of ROCm SMI Log ==="""
        tasks = _rocm_foreign_tasks(table)
        self.assertEqual([(t[1], t[2]) for t in tasks],
                         [(222, "python3 (pid 222, on the GPU)")])

    def test_decoy_generation_is_detected_and_released(self):
        tmp = Path(tempfile.mkdtemp(prefix="rigen-gate-decoy-"))
        try:
            p = subprocess.Popen(
                [str(tmp / "rigen"), "-c", "import time; time.sleep(30)"],
                executable=sys.executable,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(0.3)              # let it appear
            hits = [t for t in _gpu_task_scan() if t[1] == p.pid]
            self.assertTrue(hits, f"the decoy was not detected: {_GPU_TASKS}")
            self.assertEqual(hits[0][0], "rigen")
        finally:
            p.terminate()
            p.wait(timeout=5)
            shutil.rmtree(tmp, ignore_errors=True)
        self.assertFalse([t for t in _gpu_task_scan() if t[1] == p.pid])


if __name__ == "__main__":
    unittest.main(verbosity=2)

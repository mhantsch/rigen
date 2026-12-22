#!/usr/bin/env python3
"""Fake sd-server for rigen --direct-sd tests (design §12 / spec §11 cases 21–27).

Usage: fake_sd_server.py <port> <lifecycle_log> [control_file]

Accepts (and logs) the launch argv rigen sends: --listen-port P plus either
-m CHECKPOINT (single-file checkpoint) or --diffusion-model MAIN [--llm TE]
[--t5xxl T5] [--vae VAE] (role-mapped multi-component record, spec §6.8/D21).
On startup appends "START <argv>" to the lifecycle log;
on SIGTERM/SIGINT appends "STOP CHECKPOINT" and exits (so tests can assert the
one-instance-per-model lifecycle and the absence of orphans).

Endpoints:
  GET  /            -> 200 (readiness)
  GET  /sdapi/v1/progress -> live progress while a generation is delayed:
       {"progress": <0..1>, "state": {"sampling_step": k, "sampling_steps": N,
        "job_no": j, "job_count": batch_size}, "current_image": <jpeg b64 | null>}
       The ramp is derived from elapsed time of the in-flight request and is
       STEP-QUANTIZED like the real server: `progress` = completed_steps/steps
       (frozen between steps), `sampling_step` = the step being worked on.
       STEPS N sets N (default 25). With batch_size B the delay is split into B
       sequential jobs (job_no advances, per-job progress restarts). PREVIEW 1
       serves a tiny deterministic JPEG whose content changes with the step;
       STATICPREVIEW 1 serves the SAME frame every time (tests the poller's
       identical-frame skip).
  POST /sdapi/v1/txt2img -> validates the body (prompt required; steps/cfg_scale/
       width/height/seed/batch_size echoed into "parameters"), then:
       control FAIL -> 500 {"error": ...}; DELAY <ms> -> sleep before responding;
       responds 200 {"images": [<b64 PNG> * batch_size], "parameters": <echo>}
       with 1x1 PNGs distinct per (checkpoint, prompt, index) like mock_lemond.

Control file flags (re-read per request): DELAY <ms>, STEPS <N>, SLOWAT <k> SLOWX <m>
(steps after the k-th take m times longer; the job still spans DELAY), PREVIEW 1, FAIL.
"""

import base64
import json
import os
import re
import signal
import struct
import sys
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ZLIB_LEVEL = 6


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def png1x1(r: int, g: int, b: int) -> bytes:
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    raw = b"\x00" + bytes((r, g, b))
    return (b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr)
            + _png_chunk(b"IDAT", zlib.compress(raw)) + _png_chunk(b"IEND", b""))


# A tiny valid JPEG-ish payload: the real sd-server sends JPEG bytes here; the
# poller only base64-decodes and writes them, so any deterministic bytes work.
def preview_jpeg(step: int) -> bytes:
    body = b"\xff\xd8\xff\xe0" + b"fake-preview-" + bytes((step % 251,)) + b"\xff\xd9"
    return body


def _control_flags(control_path):
    if not control_path:
        return ""
    try:
        with open(control_path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


class GenerationState:
    """Tracks the single in-flight generation for the progress endpoint."""

    def __init__(self):
        self.lock = threading.Lock()
        self.started_at = None
        self.delay_s = 0.0
        self.steps = 25
        self.batch = 1
        self.slowat = 0
        self.slowx = 1.0

    def begin(self, delay_s, steps, batch, slowat=0, slowx=1.0):
        with self.lock:
            self.started_at = time.monotonic()
            self.delay_s = max(delay_s, 0.001)
            self.steps = max(int(steps or 25), 1)
            self.batch = max(int(batch or 1), 1)
            self.slowat = max(int(slowat or 0), 0)
            self.slowx = max(float(slowx or 1.0), 1.0)

    def end(self):
        with self.lock:
            self.started_at = None

    def snapshot(self):
        with self.lock:
            if self.started_at is None:
                return 0.0, 0, 0, 1, 0
            elapsed = time.monotonic() - self.started_at
            batch = self.batch
            # Model batch_size sequential jobs, each delay_s / batch long: the
            # per-job progress restarts at 0 and job_no advances (like the real
            # sd-server), so rigen's whole-request ETA math is exercised.
            job_len = self.delay_s / batch
            job_no = min(batch - 1, int(elapsed / job_len))
            within = elapsed - job_no * job_len
            steps = self.steps
            # Step-quantized like the real server: `progress` reports COMPLETED
            # steps only (step k first appears k*job_len/steps into the job), so
            # between steps the progress is frozen — that is what makes rigen's
            # step-anchored ETA re-derivation observable (D19).
            if self.slowat and 0 < self.slowat < steps and self.slowx > 1.0:
                # SLOWAT/SLOWX: the first slowat steps take d each, the rest
                # d*slowx each (d sized so the whole job still spans delay_s)
                d = job_len / (self.slowat + (steps - self.slowat) * self.slowx)
                if within <= self.slowat * d:
                    done = min(self.slowat, int(within / d))
                else:
                    done = min(steps, self.slowat + int(
                        (within - self.slowat * d) / (d * self.slowx)))
            else:
                done = min(steps, int(within / job_len * steps))
            frac = done / steps
            step = min(steps, done + 1)   # the step being worked on (1-based)
            return frac, step, steps, batch, job_no


STATE = GenerationState()
CHECKPOINT = "?"


class Handler(BaseHTTPRequestHandler):
    control_path = None
    log_path = None

    def log_message(self, fmt, *args):
        pass

    def _log(self, line: str) -> None:
        if Handler.log_path:
            with open(Handler.log_path, "a", encoding="utf-8") as f:
                f.write(line + "\n")

    def _send(self, code: int, obj) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/health"):
            self._send(200, {"status": "ok"})
        elif self.path.startswith("/sdapi/v1/progress"):
            skip = "skip_current_image=true" in self.path
            frac, step, steps, batch, job_no = STATE.snapshot()
            current = None
            if not skip and frac > 0:
                flags = _control_flags(Handler.control_path)
                if "PREVIEW" in flags:
                    frame_step = 0 if "STATICPREVIEW" in flags else step
                    current = base64.b64encode(preview_jpeg(frame_step)).decode("ascii")
            doc = {"progress": frac,
                   "state": {"sampling_step": step, "sampling_steps": steps,
                             "job_no": job_no, "job_count": batch,
                             "job": "", "job_timestamp": "0",
                             "interrupted": False, "skipped": False},
                   "current_image": current,
                   "eta_relative": 0.0}
            self._send(200, doc)
        else:
            self._send(404, {"error": {"message": "not found"}})

    def do_POST(self):
        if not self.path.startswith("/sdapi/v1/txt2img"):
            self._send(404, {"error": {"message": "not found"}})
            return
        length = int(self.headers.get("Content-Length", 0))
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            self._send(400, {"error": {"message": "invalid JSON body"}})
            return
        self._log(json.dumps({"kind": "txt2img", "body": body}, ensure_ascii=False))
        prompt = body.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            self._send(400, {"error": {"message": "prompt must be non-empty"}})
            return
        flags = _control_flags(Handler.control_path)
        if "FAIL" in flags:
            self._send(500, {"error": {"message": "fake sd-server failure"}})
            return
        delay_ms = 0
        m = re.search(r"DELAY\s+(\d+)", flags)
        if m:
            delay_ms = int(m.group(1))
        steps = 25
        m = re.search(r"STEPS\s+(\d+)", flags)
        if m:
            steps = int(m.group(1))
        batch = max(1, int(body.get("batch_size", 1) or 1))
        slowat, slowx = 0, 1.0
        m = re.search(r"SLOWAT\s+(\d+)", flags)
        if m:
            slowat = int(m.group(1))
        m = re.search(r"SLOWX\s+([\d.]+)", flags)
        if m:
            slowx = float(m.group(1))
        if delay_ms:
            STATE.begin(delay_ms / 1000.0, steps, batch, slowat, slowx)
            try:
                time.sleep(delay_ms / 1000.0)
            finally:
                STATE.end()
        seed = body.get("seed")
        cp_sum = sum(ord(c) for c in CHECKPOINT)
        prompt_sum = sum(ord(c) for c in str(prompt))
        images = []
        for i in range(batch):
            r = (10 + 37 * (i + 1) + cp_sum) % 256
            g = (20 + 53 * (i + 1) + prompt_sum) % 256
            b = (30 + 71 * (i + 1)) % 256
            images.append(base64.b64encode(png1x1(r, g, b)).decode("ascii"))
        parameters = {k: body.get(k) for k in
                      ("prompt", "steps", "cfg_scale", "width", "height",
                       "seed", "batch_size") if k in body}
        self._send(200, {"images": images, "parameters": parameters, "info": ""})


def main():
    # Parse the launch argv exactly like the real sd-server receives it from
    # rigen: --listen-port P -m CHECKPOINT. Log/control paths come from the
    # environment (inherited by rigen's children from the test process):
    #   RIGEN_FAKE_SD_LOG     lifecycle + request log
    #   RIGEN_FAKE_SD_CONTROL control flags (DELAY/STEPS/PREVIEW/FAIL)
    args = sys.argv[1:]
    port = 0
    for i, a in enumerate(args):
        if a == "--listen-port" and i + 1 < len(args):
            port = int(args[i + 1])
    log_path = os.environ.get("RIGEN_FAKE_SD_LOG")
    control_path = os.environ.get("RIGEN_FAKE_SD_CONTROL")
    Handler.control_path = control_path
    Handler.log_path = log_path

    # Record the launch argv (checkpoint resolution + port assignment, case 23)
    # and the effective LD_LIBRARY_PATH (env replication), then log a STOP line
    # on SIGTERM/SIGINT so tests can assert the lifecycle.
    argv_str = " ".join(sys.argv)
    # (includes argv[0] — the executed binary — so tests can assert which flavor
    # binary actually ran, spec §6.8 / §11 case 30)
    ld_path = os.environ.get("LD_LIBRARY_PATH", "")
    if log_path:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"START {argv_str} | LD_LIBRARY_PATH={ld_path}\n")
    m = re.search(r"(?:-m|--diffusion-model)\s+(\S+)", argv_str)
    global CHECKPOINT
    CHECKPOINT = m.group(1) if m else "?"

    def _stop(signum, frame):
        if log_path:
            try:
                with open(log_path, "a", encoding="utf-8") as f:
                    f.write(f"STOP {CHECKPOINT}\n")
            except OSError:
                pass
        os._exit(0)

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    srv.serve_forever()


if __name__ == "__main__":
    main()

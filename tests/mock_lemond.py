#!/usr/bin/env python3
"""Mock lemond for rigen tests.

Usage: mock_lemond.py [port] [request_log_file] [control_file] [metadata_file]
  port 0 => bind an ephemeral port and print it on stdout (first line).

  Optional args (after the four below): options file (per-model effective options,
  keyed by model id) and system-info file (served verbatim by /api/v1/system-info).

Behavior:
  GET  /v1/models -> 200 (reachable signal)
  GET  /api/v1/models -> 200 {"object": "list", "data": <metadata_file contents>}
       (used by rigen --list and --direct-sd pre-flight; empty list when the file
       is absent)
  POST /api/v1/images/generations ->
     unknown model          -> 400 {"error": {"message": "unknown model: ...", ...}}
     empty prompt           -> 400
     control file contains FAIL  -> 500
     control file contains SHORT -> return only 1 image even if n > 1
     control file contains DELAY <ms> -> sleep that many ms before responding
     control file contains SIZE WxH   -> each b64_json is a real W x H PNG with a
                               deterministic per-pixel color (test --exact crop)
     control file contains PALETTE    -> with SIZE: palette PNG (color type 3,
                               uncroppable, test the saved-as-is warning path)
     otherwise              -> 200 with n entries; each b64_json is a real 1x1 PNG
                               whose pixel is a deterministic function of
                               (model, prompt, index) so tests can detect duplicates.
Every request body is appended to the log file (one JSON per line).
Control file: optional third argument; re-read on every request, so tests can
flip behavior mid-run.
"""

import base64
import json
import os
import re
import struct
import sys
import time
import urllib.parse
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KNOWN_MODELS = [
    "SD-1.5",
    "SD-Turbo",
    "AmazingRender\u2011XL\u2011v14",  # U+2011, as produced by `lemonade list`
    "Qwen-Image-2.1-Turbo",
    "bad/name",  # exotic name: exercises filename sanitization
]


def _control_flags(control_path):
    if not control_path:
        return ""
    try:
        with open(control_path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def _delay_ms(control_path):
    m = re.search(r"DELAY\s+(\d+)", _control_flags(control_path))
    return int(m.group(1)) if m else 0


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def png1x1(r: int, g: int, b: int) -> bytes:
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    raw = b"\x00" + bytes((r, g, b))
    return (b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr)
            + _png_chunk(b"IDAT", zlib.compress(raw)) + _png_chunk(b"IEND", b""))


def png_rgb(w: int, h: int, pixel) -> bytes:
    """w x h 8-bit RGB PNG (filter 0 on every scanline); pixel(x, y) -> (r, g, b).

    Carries a `parameters` tEXt chunk (value 'mock WxH') so tests can assert
    that text metadata survives ragen's --exact crop.
    """
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            raw.extend(pixel(x, y))
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    text = ("parameters\x00mock %dx%d" % (w, h)).encode("latin-1")
    return (b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr)
            + _png_chunk(b"tEXt", text)
            + _png_chunk(b"IDAT", zlib.compress(bytes(raw))) + _png_chunk(b"IEND", b""))


def png_palette(w: int, h: int, index, n_colors=16, color=None) -> bytes:
    """w x h 8-bit palette PNG (color type 3, uncroppable by rigen --exact).

    index(x, y) gives the palette index (mod n_colors); color(i) the RGB entry.
    """
    if color is None:
        color = lambda i: ((i * 11) % 256, (i * 55) % 256, (i * 171) % 256)
    plte = bytearray()
    for i in range(n_colors):
        plte.extend(color(i))
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            raw.append(index(x, y) % n_colors)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 3, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr)
            + _png_chunk(b"PLTE", bytes(plte))
            + _png_chunk(b"IDAT", zlib.compress(bytes(raw)))
            + _png_chunk(b"IEND", b""))


class Handler(BaseHTTPRequestHandler):
    log_path = None
    control_path = None
    metadata_path = None
    options_path = None
    sysinfo_path = None

    def log_message(self, fmt, *args):  # silence request logging
        pass

    def _send(self, code: int, obj) -> None:
        data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _load_json(self, path):
        if not path:
            return None
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def do_GET(self):
        # Per-model recipe options (rev 1.7): /v1/models/<id>/options — must be
        # matched BEFORE the generic /v1/models reachability endpoint below.
        if self.path.startswith("/v1/models/") and self.path.endswith("/options"):
            model_id = urllib.parse.unquote(
                self.path[len("/v1/models/"):-len("/options")])
            opts = self._load_json(Handler.options_path)
            entry = opts.get(model_id) if isinstance(opts, dict) else None
            if isinstance(entry, dict) and entry:
                self._send(200, {"model_name": model_id,
                                 "effective": entry})
            else:
                self._send(404, {"error": {"message": f"no options for {model_id!r}",
                                           "type": "invalid_request_error",
                                           "code": "404"}})
            return
        if self.path.startswith("/api/v1/system-info"):
            doc = self._load_json(Handler.sysinfo_path)
            self._send(200, doc if isinstance(doc, dict) else {"recipes": {}})
            return
        if self.path.startswith("/v1/models"):
            self._send(200, {"object": "list",
                             "data": [{"id": "mock", "object": "model"}]})
        elif self.path.startswith("/api/v1/models"):
            data = []
            if Handler.metadata_path:
                try:
                    with open(Handler.metadata_path, encoding="utf-8") as f:
                        doc = json.load(f)
                    if isinstance(doc, list):
                        data = doc
                    elif isinstance(doc, dict) and isinstance(doc.get("data"), list):
                        data = doc["data"]
                except (OSError, ValueError):
                    data = []
            self._send(200, {"object": "list", "data": data})
        else:
            self._send(404, {"error": {"message": "not found",
                                       "type": "invalid_request_error", "code": "404"}})

    def do_POST(self):
        if not self.path.startswith("/api/v1/images/generations"):
            self._send(404, {"error": {"message": "not found",
                                       "type": "invalid_request_error", "code": "404"}})
            return
        length = int(self.headers.get("Content-Length", 0))
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            self._send(400, {"error": {"message": "invalid JSON body",
                                       "type": "invalid_request_error", "code": "bad_json"}})
            return
        if self.log_path:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(body, ensure_ascii=False) + "\n")

        model = body.get("model")
        prompt = body.get("prompt")
        if model not in KNOWN_MODELS:
            self._send(400, {"error": {"message": f"unknown model: {model!r}",
                                       "type": "invalid_request_error",
                                       "code": "model_not_found"}})
            return
        if not isinstance(prompt, str) or not prompt.strip():
            self._send(400, {"error": {"message": "prompt must be non-empty",
                                       "type": "invalid_request_error",
                                       "code": "empty_prompt"}})
            return
        if os.environ.get("RIGEN_MOCK_FAIL") == "1" or "FAIL" in _control_flags(Handler.control_path):
            self._send(500, {"error": {"message": "mock backend failure",
                                       "type": "server_error", "code": "mock_fail"}})
            return

        delay_ms = _delay_ms(Handler.control_path)
        if delay_ms:
            time.sleep(delay_ms / 1000.0)

        n = max(1, int(body.get("n", 1)))
        if "SHORT" in _control_flags(Handler.control_path):
            n = 1
        flags = _control_flags(Handler.control_path)
        size_m = re.search(r"SIZE\s+(\d+)x(\d+)", flags)
        model_sum = sum(ord(c) for c in str(model))
        prompt_sum = sum(ord(c) for c in str(prompt))
        data = []
        for i in range(n):
            if size_m:
                sw, sh = int(size_m.group(1)), int(size_m.group(2))
                if "PALETTE" in flags:
                    img = png_palette(sw, sh,
                                      lambda x, y, i=i: x * 7 + y * 13 + i * 37)
                else:
                    img = png_rgb(sw, sh, lambda x, y, i=i: (
                        (10 + 37 * (i + 1) + x * 7 + y * 13 + model_sum) % 256,
                        (20 + 53 * (i + 1) + x * 11 + y * 5 + prompt_sum) % 256,
                        (30 + 71 * (i + 1) + x * 3 + y * 17) % 256))
            else:
                r = (10 + 37 * (i + 1) + model_sum) % 256
                g = (20 + 53 * (i + 1) + prompt_sum) % 256
                b = (30 + 71 * (i + 1)) % 256
                img = png1x1(r, g, b)
            data.append({
                "index": i,
                "b64_json": base64.b64encode(img).decode("ascii"),
                "generation_info": {
                    "model": model, "prompt": prompt, "n": n,
                    "seed": body.get("seed"), "steps": body.get("steps"),
                    "cfg_scale": body.get("cfg_scale"), "size": body.get("size"),
                },
            })
        self._send(200, {"object": "list", "data": data})


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    if len(sys.argv) > 2:
        Handler.log_path = sys.argv[2]
    if len(sys.argv) > 3:
        Handler.control_path = sys.argv[3]
    if len(sys.argv) > 4:
        Handler.metadata_path = sys.argv[4]
    if len(sys.argv) > 5:
        Handler.options_path = sys.argv[5]
    if len(sys.argv) > 6:
        Handler.sysinfo_path = sys.argv[6]
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(srv.server_address[1], flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

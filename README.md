# rigen — Rapid/Repeated Image GENeration

`rigen` is a small, scriptable CLI that generates raster images through the local
[Lemonade](https://lemonade-server.ai) backend (`lemond`). It is a thin, dependency-free
Python 3.10+ client: pass prompts + model names + a count, get deterministic files.

See `RIGEN-SW-SPECIFICATION.md` (requirements) and `RIGEN-SW-DESIGN.md` (design).

## Usage

```bash
# One image with one model in the current directory.
./rigen --prompt "A cyberpunk city at night, rain, neon" --model SD-1.5

# 3 images each with two models, into ./out, fixed size/seed.
./rigen -p "A fox reading a book by candlelight" \
        -m "AmazingRender‑XL‑v14" -m "SDXL-Base-1.0" \
        --count 3 --out ./out --size 1024x1024 --seed 42

# Stdin mode: one prompt per line (prompt files work too: cat prompts.txt | rigen …).
printf 'A\nB\nC\n' | ./rigen -m SD-1.5 --count 2 --out ./out

# Timestamped filenames, one group per model.
./rigen --fmt '{timestamp:%Y%m%d}-{model}-{batch_idx}' -m SD-1.5 < prompts.txt

# Machine-readable NDJSON on stdout (progress stays on stderr).
./rigen -m SD-1.5 --count 3 < prompts.txt --json > run.json

# Discover models (via the lemond models API).
./rigen --list
./rigen --list --recipe sd-cpp --json

# Preview the requests without touching the backend.
./rigen -p "hello world" -m SD-1.5 --count 2 --dry-run
```

### Direct mode (`--direct-sd`) — stop-gap with progress & previews

The default lemond mode returns no per-image progress (a lemond limitation). The
opt-in `--direct-sd` mode bypasses `lemond` for generation: `rigen` starts the
**installed** `sd-server` itself (same binaries, models and launch environment lemond
uses — no extra configuration), generates via the sd-cpp SDAPI, and shows per-image
sampling progress on stderr:

```bash
# Per-image sampling progress (sampling k/N (pct%), with a per-request ETA
# suffix like "3:21 left" once estimable) on stderr.
./rigen --direct-sd -p "A fox reading a book" -m "Intrepid‑XL‑v8" -o shots

# With --preview: a live <first-image>.preview.jpg lands in --out while the
# request runs (riview picks it up automatically) and is removed on settle.
./rigen --direct-sd --preview -m SD-1.5 --count 3 < prompts.txt -o shots
```

Notes: `lemond` must be running for the read-only model lookup (its generation API is
not used); execution is model-major (one server instance per model); a first Ctrl+C
still saves the in-flight image, a second aborts immediately and kills the server;
the invoking user needs the `render` group (GPU device access — lemond mode has no such
requirement; since rev 1.7 no other lemonade access is needed — all metadata comes
from the HTTP APIs); the preview file (`<image>.preview.jpg`) is rewritten in place about every
3 s — riview displays it once it has been quiet for its settle window (80 % of
`--stable-ms`, 1.6 s by default), and its live-mode hold keeps the last frame on canvas
while each rewrite settles (riview rev 1.9 or newer). Since riview 1.11 the
in-flight thumbnail shows as a picture-in-picture overlay in the viewer's
top-right corner by default (preview mode — `v` toggles the overlay) and the
main image only changes when the finished image is written;
`riview --no-preview` restores the old behaviour of preview files appearing
in the main window (see the riview section below). Everything else
(`--start`, `--json`, `--exact`, seeds, `--fmt`) behaves as usual.

**Per-model backend (rev 1.7).** Each model runs on the `sd-server` flavor lemond
selected for it — the model's effective `sd-cpp_backend` recipe option (as set in the
lemonade UI / `lemonade config`), read-only from lemond's options API; e.g. a model
saved with `vulkan` runs on the vulkan build while the global default stays `rocm`.
Unknown flavors and models without an entry fall back to the global preference
(system-info). The chosen flavor and binary are printed per model on stderr:
`[<model>] backend vulkan: /var/cache/lemonade/bin/sd-cpp/vulkan/sd-server`.

**Extra sd-server flags (`--sd-args`, rev 1.7).** The launch argv ends with the
`--sd-args` tokens, defaulting per flavor to lemond's own launch policy: empty for
`rocm`/`cpu`, `--diffusion-fa --vae-tiling` for `vulkan` (lemond's Vulkan workaround
pair). An explicit `--sd-args` value — including `''`, which disables even the vulkan
default — replaces it for all models. Values beginning with `-` need the attached form:
`--sd-args='--diffusion-fa'`.

### Filename patterns (`--fmt`)

Default: `{model}_{prompt}_{batch_idx}.{ext}`.

| Placeholder | Meaning |
|---|---|
| `{model}` | sanitized model display name |
| `{prompt}` | 0-based ordinal of the prompt in the run |
| `{model_idx}` | model position within the current prompt (resets per prompt) |
| `{prompt_idx}` | prompt position within the current model (resets per model) |
| `{batch_idx}` | image position within its batch (0 … count−1) |
| `{image_idx}` | global position in the whole run (never resets) |
| `{timestamp[:STRFTIME]}` | run-start UTC time (default `%Y%m%dT%H%M%SZ`) |
| `{ext}` | the `--ext` value |

Numeric indices accept zero-padding: `{image_idx:04d}` → `0007`. If your pattern
contains no `{ext}` and `--ext` is not empty, `.{ext}` is appended automatically
(`--ext ''` disables this).

## vary — prompt variation

`vary` expands `{a|b|c}` groups in a prompt spec into multiple prompts (one per
line); multiple groups produce the cartesian product, `-r` picks random options
(`-n N` repeats it N times). Groups may be **nested** — an option may itself
contain groups, which expand inside their own branch only:

```bash
./vary "a {tall|short|slender} man"          # 3 prompts
./vary -r -n 5 "pick {one|two|three}"        # 5 random prompts
./vary "a {red|blue} coloured {box with {round|sharp} corners|ball}"
                                             # 6 prompts — ball has no inner groups
printf 'a {red|blue} sky\n' | ./vary | ./rigen -m SD-1.5 --count 2 --out ./out
```

A backslash always escapes the next character (`\{`, `\}`, `\|` for literal
braces and bars; a literal backslash needs `\\`). Unmatched braces degrade to
literal text — never an error — and emit one warning line per occurrence on
stderr (`vary: unmatched '{' at position N`). Full specification:
`VARY-SW-SPEC-AND-DESIGN.md`.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | all images generated |
| 2 | usage / validation error |
| 3 | no work planned (e.g. empty stdin) |
| 4 | backend error for one or more models (partial or total failure) |
| 5 | backend unreachable |
| 1 | unexpected internal error |

## riview — Reloading Image Viewer

`riview` is a small GTK 4 / libadwaita viewer that watches a directory (or a
single image file — in which case it watches the file's directory and starts
pinned to that file in manual mode) and displays the newest image in it, reloading the display
as files change. It is meant to sit open while `rigen` (or anything else)
writes into the watched directory. In directory mode you can step back through
the settled images with `Left`/`Right`, jump to either end with `Home`/`End`, and
return to live following with `n` (see the keyboard section below). With `c`
(or `--cycle` at startup) the directory can also run as a **slide show**: the
settled images advance toward the newer end every *cycle time*, wrapping from
the newest to the oldest image (rev 1.6). Like
`rigen`, it is a single-file, dependency-free Python 3.10+ client — the GUI is
provided by the system PyGObject (GTK 4 + libadwaita), no pip packages.

See `RIVIEW-SW-SPEC-AND-DESIGN.md` (specification §1–§11 and design §12–§13).

```bash
# Watch a directory, showing the newest image.
./riview out

# No argument: watches the current working directory (terminal launch).
# Launched from the app menu with no target, it shows a short explanation
# on the black canvas (idle state) instead of guessing a directory.
cd out && ./riview

# File target: watch the containing directory, starting pinned to one image
# file (manual mode) — it reloads as it is overwritten (a newer *other* file in
# the same directory never takes over); Left/Right navigate the directory, n
# goes live, c cycles starting at this file (rev 1.7.4).
./riview out/frame_012.png

# Watch a specific directory, full screen (image only, no header bar).
./riview out --fullscreen

# Slower settle window (busy writes), custom extensions.
./riview out --stable-ms 5000 --extensions png,jpg,webp

# Force polling every 2 s (e.g. NFS / 9p shares without inotify).
./riview out --poll 2

# Slide show (cycle mode): the settled images advance toward the newer end
# every cycle time (default 9 s), wrapping from the newest to the oldest;
# `--cycle` starts at the OLDEST image. `--cycle N` sets the cycle time to
# N s; `--cycle-time N` only sets it (start the cycle with `c`). The two
# flags are combinable; when both give a time, `--cycle-time` takes
# precedence (1.7.3).
./riview out --cycle
./riview out --cycle 5
./riview out --cycle --cycle-time 3

# Window fit: size the window to the first displayed image (ratio is the
# default); exact = 1:1 logical pixels, capped at the screen; off = never
# resize (the 80% default window stays). `--fit-window` is a synonym.
# (ratio fits within the smaller of the 80% budget and a 1600x1200 cap —
# a workaround for an upstream COSMIC window-clamping bug; see the spec D15.)
./riview out --fit exact
./riview out --fit off

# Preview PiP mode is the DEFAULT (rev 1.11), matching
# `rigen --direct-sd --preview`: the in-flight preview thumbnail shows
# as a picture-in-picture overlay in the top-right corner; the main
# image only changes when the finished image is written. `v` toggles
# the overlay; --no-preview restores the pre-1.11 behaviour (preview
# files are ordinary candidates, shown in the main window).
./riview out
./riview out --no-preview

# Thumbnail grid (rev 1.12/1.13): `t` toggles a grid of the directory's
# settled images (one tile per image, oldest at the top left). The cursor
# keys move the selection, Enter/t (or a click on a tile) display that
# image and close the grid; Esc leaves too — back to the image that was
# pinned when the grid was entered.
# z/Shift+Z (or Ctrl+wheel) change the tile size (64–512 px; the scroll
# position and the decoded tiles persist for the session, so popping in
# and out of the grid and wheeling back a zoom re-decodes nothing).
# --grid starts directly in the grid: the window opens at the size the
# newest image produces and that image counts as pinned from startup.
# (Mutually exclusive with --cycle.)
./riview out --grid

# Suppress the one-shot "press h for help" overlay at startup (rev 1.13).
./riview out --no-startup-hint

# Headless: print the path of the image riview would display (or "none"),
# no GUI, no settle wait — for scripts. By default preview files are
# excluded from the answer; --no-preview includes them.
./riview --print out
./riview --print out/frame_012.png

# Install the app into the desktop (per user, idempotent): app menu entry +
# icon + "Open with riview" on folders and images in the file manager.
./riview --install-desktop
./riview --uninstall-desktop   # removes the entry and icon again
```

Images are shown fit-to-window on a black background (no zoom/pan in v1).
The window opens at the size of the newest already-settled image
(`--fit ratio`, the default: the image's aspect ratio within the smaller of
an 80% monitor budget and a 1600×1200 px cap (width × height) — a temporary workaround for an
upstream COSMIC window-clamping bug, spec D15; `exact`: 1:1 logical pixels,
capped at the screen minus the header bar; `off`: the 80% window) — read
from the file header, no decode — and
`r` re-fits it to the currently displayed image on demand (post-startup
resizes can only grow the window: on Wayland, shrinking is the
compositor's job). After the fit the window is yours. A file only becomes
*the newest* after it has been quiet for the settle window (default 2 s,
`--stable-ms`); the visible image is only replaced once the new one has
decoded (dual buffer, so a corrupt/in-progress file is never shown).
GIFs show their first frame. To watch something else, quit and relaunch (no
in-app re-targeting, no drag-and-drop in v1).

Since rev 1.11 the viewer runs in **preview PiP mode by default**,
complementing `rigen --direct-sd --preview`: files named `*.preview.<ext>`
are never shown as the main image — the newest settled preview file appears
as a thumbnail in the canvas's top-right corner, updating in place as new
preview frames settle, and it disappears
as soon as no preview file exists any more. A newer still-settling preview
file keeps the overlay alive when the displayed one is removed — no flicker
between consecutive generation requests (a brief gap remains when the next
request's preview has not been written yet). The main display only changes
when a non-preview image — the finished one — settles. The overlay is not
interactive: no key selects, moves, or deletes it; `v` toggles it on and
off (a pure visibility switch — off caches the frame, on restores it
instantly, no settle wait). `--no-preview` restores the pre-1.11
behaviour: preview files are ordinary candidates, shown in the main window.

Since rev 1.12, `t` toggles a **thumbnail grid view** over the directory's
settled images: one tile per image, **oldest at the top left, newest last**
(so `Right` keeps its newer-is-right meaning), as many complete tiles as
fit the window — leftover space is split evenly on both sides, centring the
tiles. The selected tile carries a pale-yellow outline. Entering pins the
currently displayed image and starts the selection on **that image's tile**,
with the view centred on it (re-entering the grid from a mid-list image
returns to the same position). The cursor keys move the selection (clamped,
no wrap; `Up`/`Down` one row keeping the column), `Home`/`End` jump to the
oldest/newest tile, and **`Enter` — or `t`, or a single click on a tile —
display that image and close the grid** (rev 1.13: `t` accepts the
selection); `Esc` leaves too, showing the image that was pinned when the
grid was entered (the revert). `z`/`Shift+Z` rotate the tile size
(64 → 128 → 192 → 256 → 384 → 512 px and back, default 128 px;
session-persistent — the 384/512 rungs are the rev-1.13 addendum for
HiDPI displays, where a 512-px texture maps 1:1 to the physical pixels of
a 256-logical cell at scale factor 2), and **Ctrl+wheel** steps the same
ladder without wrapping (rev 1.13) — and the view **centres the tile
you're zooming into**: the pointer's tile when you start a zoom burst
(the focus holds across the burst's notches and ends when you interact
with the grid another way — no timeout), the selected tile for the
keyboard `z`.
The mouse wheel scrolls the grid **smoothly** (rev 1.13): a notch glides a
quarter of the window height with a short ease-out instead of jumping,
rapid notches accumulate, and keyboard movements glide too — partial tiles
may show at the top and bottom edges, indicating more content in that
direction (side edges always show complete tiles); not-yet-decoded tiles
show a dark-grey placeholder ("an image will appear here"); keyboard
navigation always scrolls the selection back into view. Decoded tiles
**persist for the session** (rev 1.13): popping in and out of the grid —
and wheeling back a zoom — re-decodes nothing; the cache is LRU-capped at
64 MiB (roughly a thousand 128-px thumbnails). While the grid is
up the single-image keys are no-ops (except `q`/`f`/`h`/`?`/`v` — `v`
toggles the preview over the tiles, remembered for the session) and the
keyboard help shows the grid keys while the grid is up. The window title
follows the **selection**: the selected image's name and size/time, plus
the watched directory (full path when it fits, then `~/…`, then `…/name`).

Since rev 1.13, a **right-click** opens a menu of the available actions,
each with its keyboard shortcut — fullscreen, follow newest, pause, slide
show, delete, undo, prompt information, copy prompt, preview, grid, quit
(the grid offers show-this-image / fullscreen / preview / leave / quit).
Menu items that would do nothing right now are simply not shown. Every
start also flashes a **five-second** `press h for help` hint
(`--no-startup-hint` suppresses it). In very large grids, `PgUp`/`PgDn`
page the selection almost a full view at a time (a bonus extra — not in
the help overlay).

`--grid` opens the viewer directly in the grid: the image a normal start
would display is decoded before the window maps and sizes the window (the
ordinary fit — the window opens already the right size, no second sizing
step), the grid lays out for that window, and that image counts as **pinned
from startup** — every way out of the grid (`t`/`Esc`/`Enter`) shows a real
image. An empty directory opens the grid armed, with the waiting message.
`--grid` and `--cycle` are mutually exclusive.

Keyboard (window focused): `q` or `Ctrl+C` quit; `f` — or a left double-click
anywhere on the canvas (image or black letterbox) — toggles full screen both
ways; `Esc` leaves full screen. In directory mode, `Left`/`Right` step
backward/forward through the settled images (one step per press) and
`Home`/`End` jump to the oldest/newest — **every movement key ends by pinning
the display**, so files settling in the background don't replace it; in live
mode `Right`/`End` (and `Left`/`Home` with a single image) pin the current
display in place, freezing the stream; `p` pauses — pins the display without
moving. `n` is the only key that jumps back to the newest and resumes live
following. `c` starts **cycle mode** (the slide show, rev 1.6): the settled
images advance one at a time toward the newer end, wrapping from the newest
to the oldest, every *cycle time* (default 9 s; `--cycle-time N` or
`--cycle N`); while cycling the header shows `· cycle Ns`, and `Up`/`Down`
shorten/lengthen the cycle time by 1 s (floor 1 s) — while cycling the
in-progress interval is rescaled (its elapsed time is preserved), so every
following interval is the new full time. `space` toggles between cycle and
pause — as `c` when not cycling, as `p` (stop and pin) while cycling (1.7.2).
`Delete` moves the currently displayed image into the target directory's
hidden **`.trash`** subfolder (created on first use; a name collision in
`.trash` gets a numbered part — `photo.png` → `photo.1.png` — never an
overwrite; no confirmation prompt) with a 1 s overlay `deleted -
Ctrl+Z to undo`, and `Ctrl+Z` **undoes** the last delete (a single
in-memory slot, lost on quit): the image is restored under its original
name, pinned in manual mode, and displayed immediately (rev 1.10). Any
mode-selecting key
(`Left`/`Right`/`Home`/`End`/`p`/`n`/`space`) stops the cycle first, then
behaves as usual; `f`/`Esc`/`r`/double-click leave it running; `Delete`
keeps cycling on success (the slide changes immediately and the cycle
clock restarts — a full interval for the new image) while `Ctrl+Z` exits
cycle mode via its manual pin (1.10). In windowed or
full-screen mode, an effective `c`/`p`/`n`/`Up`/`Down`/`space` keypress also
shows a brief 1 s
on-canvas overlay — pale-yellow text on a semi-transparent gray shade,
bottom center, its bottom edge about 10% up from the canvas bottom; in
windowed mode the header keeps its status alongside it (rev 1.7, window
mode added in 1.7.1). `h` (or `?`) shows a short keyboard help overlay,
centered on the canvas at a normal font size; it stays on screen until the
next keypress, which dismisses it and — if the key is bound — executes it
as usual, so the help overlay and the feedback overlay never appear at the
same time (1.7.5). `i` shows a **prompt information overlay**: the
generation prompt embedded in the currently displayed image (PNG text
chunks — including the new stable-diffusion.cpp `dgl` script chunk —
JPEG/WebP EXIF `UserComment`) as pale-yellow text, centered,
word-wrapped to 80% of the image's rendered width on the canvas (an
image wider than the window: 80% of the canvas; a letterboxed image
narrower than 62.5% of the canvas: a 50%-of-canvas floor — 1.8.2), its
bottom edge about 22% up from the canvas bottom; it is shown at 1.5× the
default font size, and persists
until `i` is pressed again, and refreshes on every display change (a file
without a prompt shows `no information`); a very long prompt is elided once
it exceeds 50% of the canvas height; `f`/`Esc`/double-click and `r` (re-fit)
reposition it on the new canvas without dismissing it; a windowed window
resize (drag) reflows it live while it is shown (1.8.3); like the help
overlay, each
dismisses the other (they never appear together), and `i` shows no 1 s
feedback overlay of its own (1.8.0). `Ctrl+C` (a hidden feature — not in
the help overlay) copies the currently displayed image's prompt — the
same text `i` shows — to the clipboard, with the 1 s `prompt copied`
overlay on an effective copy; with nothing to copy (no prompt, no
displayed image) it does nothing; `Ctrl+C` in the terminal still quits
(1.8.1). `t` toggles the **thumbnail grid view** (rev 1.12 — see the grid
section above): in the grid the navigation keys move the selection, and
`Enter` (or a single click on a tile) opens the selected image. If the
pinned file is deleted or renamed away the canvas goes black with a message;
`Left`/`Right` keep scanning from where the image was (the pin remembers its
mtime), and the display restores itself if the file reappears. `r` re-fits the
window to the currently displayed image (any mode except `--fit off`). A
file target starts pinned to that file (manual mode) — the movement keys
navigate the containing directory's images from there (1.7.4).

### Exit codes

| Code | Meaning |
|---|---|
| 0 | normal exit (window closed, `--print` completed, desktop install/uninstall) |
| 1 | internal error (display unavailable, fatal failure) |
| 2 | usage / validation error |
| 3 | target (directory or file) does not exist |

## Tests

```bash
python3 tests/test_rigen.py -v      # rigen (138 tests)
python3 tests/test_vary.py -v       # vary (22 tests)
python3 tests/test_riview.py -v     # riview (selection/settle logic + headless watcher/decode integration)
```

The suites run against `tests/mock_lemond.py` (a fake `lemond`), `tests/fake_lemonade`
(a fake `lemonade` CLI), and (for riview) a real GLib main loop in headless mode;
no GPU is required. The riview GUI surface itself is covered by the manual cases in
`RIVIEW-SW-SPEC-AND-DESIGN.md` §11 (9–53).

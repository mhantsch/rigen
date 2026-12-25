# riview — Reloading Image Viewer — Software Specification & Design

**Status:** rev 1.17 — **implemented** as `riview` 1.17.0 (665 headless
tests + a real-display Xvfb probe of the arrangement, the hold, the
navigation toast and the slide):
the grid dimension arrangement & the hold — new R64/R65; R54/R55/R57/R61
amended; D46. The previous status: rev 1.16.1 — **implemented** as `riview` 1.16.1 (628 headless
tests + a real-display Xvfb probe — `z` re-laying out in 2 ms, the drag
panning 1:1 with no open, the small-move click intact): the four grid-view
refinements — new R62/R63; R47/R55/R61/R54/R43 amended; D25/D44 amended,
D45. The previous status: rev 1.16 —
**implemented** as `riview` 1.16.0 (615 headless
tests + a real-display Xvfb probe of the slideshow): **the grid auto-cycle** —
new R60/R61; the rulings recorded in D44. The previous status: rev 1.15 —
**implemented** as `riview` 1.15.0 (596 headless
tests + a real-display Xvfb probe of the lattice): **the grid view** —
new R52–R59, new §5.17 and §12.13; the rulings recorded in D39–D43. The
previous status: rev 1.14 — **implemented** as `riview` 1.14.0 (579 headless
tests + a real-GUI Xvfb smoke): **matrix navigation** — new R45–R51, new
§5.16 and §12.12; the rulings recorded in D33–D38. The previous
status: rev 1.13 — **implemented** as `riview` 1.13.0 (497 headless
tests + the real-widget layout probe): on top of the **thumbnail grid view**
(`t` toggles a thumbnail grid over the directory's images, oldest → newest;
cursor keys + `Home`/`End` move the selection, `Enter`/`t` display the
selected image, `Esc` leaves back to the pinned image, `z`/`Shift+Z` and
Ctrl+wheel rotate the tile size 64→128→192→256 px,
`--grid` starts in grid view; the window opens at the size the first image
would have produced, and that image counts as pinned — the grid view and
its refinements **implemented** as `riview` 1.12.0/1.12.1), four new
features — **smooth grid scrolling** (R41: the wheel and the keyboard
scrolls animate, ~200 ms ease-out with retargeting; tile decode follows the
animation's target immediately; a grey placeholder marks each undecoded
tile), **right-click menus** (R42, new §5.15: every function as a menu
entry with its key hint — discoverability without the keyboard; the grid
menu acts on the right-clicked tile), **Ctrl+wheel tile zoom** (R43), and
the **startup hint** (R44: a 5 s `press h for help` overlay at startup,
`--no-startup-hint` suppresses it) — plus the **grid leave-model change**: in grid
view `t` acts as `Enter` (shows the selection), only `Esc` reverts.

**Workspace:** `/home/max/src/rigen/`
**Target system:** Pop!_OS 24.04 LTS with COSMIC desktop (this machine — verified facts in §13)
**Convention:** follows the structure of `RIGEN-SW-SPECIFICATION.md` / `RIGEN-SW-DESIGN.md`; this
document combines specification (§1–§11) and design (§12–§13) in one file.

## Revision history

**Version agreement (from rev 1.0):** the spec and the software share a version scale —
spec rev 1.0 ↔ `riview` 1.0.0, and from here on 1.1 ↔ 1.1.0, 2.0 ↔ 2.0.0. Every behavior
change bumps both together; the major numbers always agree. Prose-only document edits do
not force a rev bump — they append to the current rev's history entry. `riview --version`
prints the `VERSION` constant (§12.3). The **Status** line tracks only the latest
revision and its lifecycle stage (drafted / reviewed / implemented) — the
Revision history table is the complete record.

| Rev | Change |
|-----|--------|
| 0.1 | Initial draft. Spec (§1–§11) + design (§12–§13). Decisions D1–D11 confirmed by spec owner (D1–D5 answer open questions Q1–Q5; D6–D11 are design defaults). |
| 0.2 | Implementation corrections found by headless integration testing: `GInotifyFileMonitor` has no `cancelled` signal and a deleted+recreated directory can reuse its inode number, so R14 recovery now uses a 1 s recheck timer that re-creates the monitor unconditionally (§6.1, §12.6, §13.2). GUI-layer classes moved into `_gui_classes()` (lazy GTK import; test seam, §12.3). |
| 0.3 | Display: black letterbox background (new R17); `--fullscreen` is image-only — header bar and waiting text hidden (R16 amended). Touches §3, §4.1, §5.4, §7.1, §11 (cases 9/10/18), §12.5, §12.7. |
| 0.4 | Keyboard shortcuts (new R18 + §4.4 + §12.9): `q`/`Ctrl+C` quit, `f` toggles full screen both ways, `Esc` leaves it; clean SIGINT/SIGTERM handling (`GLib.unix_signal_add`). §11 case 23; §13.2 notes the missing `is_fullscreened`/`IS_*` masks. |
| 0.5 | Non-deprecated display path: `set_pixbuf`/`set_keep_aspect_ratio` (deprecated in GTK ≥ 4.10, warned at runtime) replaced by `set_paintable(Gdk.Texture.new_for_pixbuf(…))` + `content-fit=CONTAIN` (§7.1, §12.5, §12.7, §13.2). |
| 0.6 | Canvas double-click toggles full screen (new R19 + §4.5 + §12.9 + §11 case 24): a left double-click anywhere on the canvas (image or letterbox) takes the same path as `f`. Manual detection via `Gtk.GestureClick` — the installed typelib lacks `Gtk.GestureMultiPress`/`GtkEventControllerPointer` (§13.2). Also fixed an orphaned sentence left in §4.3 by the rev 0.4 edit. |
| 0.7 | Header timestamp now includes the date: mtime formatted as local `YYYY-MM-DD HH:MM:SS` instead of `HH:MM:SS` (R10, §12.7). |
| 0.8 | Desktop integration & targets (new R20–R22): the target may be a directory *or* an image file (single-file watch mode, R21); `--install-desktop`/`--uninstall-desktop` write/remove a per-user `.desktop` entry + embedded SVG icon (`Exec %U`, `MimeType` for folders and images, R20); no target → CWD when launched from a terminal, else the **idle state** (message + `no file` subtitle) based on the launch-context heuristic (`DESKTOP_STARTUP_ID` / controlling tty, R22, new §4.6–§4.7); `--newest` renamed `--print` and extended to file targets (R12, §4.3, D10 reworked, D2 replaced, new D12); no in-session re-targeting and no drag-and-drop (non-goals, §10 — the binding lacks `Gtk.GestureDrop`, §13.2). Header note added stating the spec-revision vs. software-version distinction. |
| 1.0 | **First release.** Spec ratified at 1.0 with software version `riview` 1.0.0; the version-agreement policy above adopted. No behaviour changes in this rev. |
| 1.1 | **Manual navigation (new R23 + §5.5 + §4.4 + §12.5 + §12.9):** in directory mode, `Left`/`Right` walk one image at a time through the *settled* candidates toward the older/newer end (order as §4.3), clamped at both ends (further keypresses ignored); `n` returns to the newest image and resumes live following. A manual selection **pins** the display — newer files settling while the user browses do not displace it (R3 suspended for a pinned display); an in-place update of the pinned file still reloads once settled (R4); the pinned file disappearing shows the **image-gone** state (black canvas + message; the pin persists — the file reappearing restores the display; `n` exits). All three keys are no-ops in single-file mode (R21). The "no navigation between files" non-goal (§10) is retired. `--print` unaffected. |
| 1.2 | **Window fit (new R24 + §5.6 + `--fit`/`--fit-window` in §4.1 + `r` in §4.4 + §3.1 + §7.1 + §10 + §11 + §12.3/§12.5/§12.7/§12.9):** the window opens at the D11 default (now the *pre-image* size) and resizes **once** on the first successful decode so that the *canvas* (window minus header bar) matches the displayed image — `ratio` (default): the largest rectangle of the image's aspect ratio within the 80 % budget box, header-corrected (the first image has no letterbox); `exact`: image size in logical pixels (÷ scale factor), capped at the full monitor minus the header; 320 px-per-side floor. No automatic resize on later loads (after the fit pass the window belongs to the user); `r` re-fits on demand to the currently displayed image (no-op in `off` mode, waiting/idle/image-gone states, `--fullscreen`). Fit and `r` are measured on the window's current monitor (drag to another screen + `r` re-fits to that screen); the pre-image default uses the primary/first monitor (window not placed yet). D11 amended; D14 added. Implementation fixes against the installed binding (GTK 4.14.5, PyGObject 3.48.2): monitor size via `get_geometry()` (the GTK3-era `Gdk.Monitor.get_width` was never in the GTK 4 gir — pre-1.2 `_init_size` silently fell back to 1280×960 on every GTK 4 machine); header height via `get_height()` (`get_allocated_height` is deprecated and warns); window resize via `resize()` → pre-presentation `set_default_size()` → post-map size-request grow (verified: `resize` is hidden — deprecated in 4.14 — and `set_default_size` is a no-op on a mapped window here; shrink is compositor-mediated on Wayland). Because post-map resize cannot shrink, the window now opens at the fit size of an already-settled newest file (early fit, `probe_dimensions` header probe — §5.6/§12.3); the post-map fit pass remains the safety net. Post-release fix: the clamp-release timer callback must be **no-argument** (PyGObject's timeout contract — a `TypeError` there left the size-request minimum in place, making the window permanently unshrinkable by hand; regression-tested with a real `GLib.MainLoop` spin), and the deprecated `get_allocated_height` fallback is only called when `get_height` is absent (calling it at construction emitted a `DeprecationWarning`); the fit pass and `r` now measure the **original** file dimensions (header probe; displayed-dimension fallback) as R24/§5.6 requires (they had used the scaled display pixbuf — wrong for `exact`'s 1:1 semantics); and a post-map grow within the 8 px `RESIZE_TOL` is skipped, because on COSMIC the size-negotiation round trip triggered the compositor's window-size memory — `--fit ratio` snapped to a smaller non-ratio size ≈1 s after open (§5.6/§13.2). `RIVIEW_DEBUG=1` now traces all fit/resize decisions. Post-release fix 3: the post-map grow now requires a **verified** current size (`get_width`/`get_height` → `get_allocated_*` → `get_size`; the last was observed reporting 0×0 on a mapped Wayland window, which caused a blind `set_size_request` even when the window was already at the fitted size — and it was the later clamp **release** that made COSMIC re-apply the remembered window size: the snap coincided with the `clamp released` trace line); an unverifiable (0×0) size skips the grow (§13.2). Post-release fix 4: the size watch and a late check after a reached grow identified the remaining ratio-mode snap as an **upstream COSMIC compositor bug** that reconfigures mapped windows larger than a certain size — the spec owner's research found matching bug reports, and the behavior was confirmed **not** to be related to the window's position on screen (the earlier work-area/placement theory was wrong; corrected in rev 1.3, where D15 caps the `ratio` fit box); riview logs the re-clamp and does not fight it (§13.2). §12.3/§12.7/§13.2. |
| 1.3 | **`--fit ratio` COSMIC cap (new D15):** the spec owner's research found upstream bug reports: the COSMIC compositor reconfigures mapped windows larger than a certain size (the rev 1.2 diagnostic instrumentation — `SIZE` size watch + late check after a reached grow — established the behavior is **not** related to the window's position on screen; the earlier work-area/placement theory was wrong). Decision (spec owner): for now, cap the `ratio` fit box at **1600×1200 logical pixels (width × height)** — the image is ratio-fitted inside the smaller of the 80 % budget box and this fixed cap (`COSMIC_CAP_W`/`COSMIC_CAP_H`, §5.6/§12.3); `exact` and `off` are unchanged; the 320 px floor still applies to the capped fit. Revisit (raise or delete the cap) after a COSMIC update fixes the clamping. The debug note now cites the COSMIC bug instead of a placement limit. Behavior change: rev 1.3 ↔ `riview` 1.3.0 (4 new unit tests — cap width-bind, height-bind, the spec owner's 1024² case, and `exact`-not-capped). §5.6/§12.3/§13.2. |
| 1.4 | **Home/End jump (new R25 + §4.4 + §5.5 + §12.9):** in directory mode, `Home` jumps the display to the **oldest** settled image and `End` to the **newest** — both **pin** the display (manual mode, R23 pinning semantics); `End` deliberately does **not** resume live following (that remains `n`). No-ops: single-file mode (R21), the idle state (R22), the waiting state (no settled candidates), and when the target is already the displayed/pinned file — so `End` in live mode is a no-op (the live display is the newest) and repeated presses at an end are no-ops. Unlike `Left`/`Right`, both work **from the image-gone state** (the jump target does not depend on the pin): the display recovers and stays manual. Key conventions as R18 (bare key, Shift tolerated; windowed and full-screen alike). Jumps never resize the window (R24); `--print` unaffected. Decision D16 (spec owner). §11 case 32; 6 new headless tests. |
| 1.5 | **Movement keys always pin; `p` pause; position-preserving image-gone (R23/R25 revised, new R26, D17):** every movement key (`Left`/`Right`/`Home`/`End`) is **two-phase** — *attempt a movement* over the settled candidate list (loading the target only when it differs from the display), then **pin whatever is displayed**; a failed attempt still pins. Consequences: in live mode every movement key **exits live mode** — `Right`/`End` (and `Left`/`Home` with a single settled image) pin the current display in place, the "freeze the stream" action; manual movement is otherwise unchanged (step/jump, load on change). The `Left`/`Right` anchor is the position where the displayed version sorts in the list by `(mtime, path)` — its own entry when settled, else the virtual position of its last known `(mtime, path)` — so **`Left`/`Right` work from the image-gone state** (the pin holds its last mtime; scanning continues after deleting the displayed file) and from a rewrite in flight. New key **`p`** (R26): pins the displayed image with no movement attempt. `n` remains the only key that resumes live mode. The image-gone message now also offers scanning. The "no-op / clamped-ignored" wording for movement keys is replaced throughout by the two-phase rule (R23/R25, §4.4, §5.5, §11, §12.9). Decision D17 (spec owner); D16 is superseded. Behavior change: rev 1.5 ↔ `riview` 1.5.1 (anchor-based `nav_target`, new `nav_anchor`; new freeze/pause/gone-stepping tests). *Patch 1.5.1:* implementation bug fix, no behavior change — the "newer" branch of `nav_target` iterated the list newest-first, so `Right` jumped to the **newest** candidate instead of stepping to the adjacent newer one (the "older" branch was correct); the walk test's missing intermediate assertions let it through. |
| 1.6 | **Cycle mode / slide show (new R27–R29, new §5.7, §4.4, §12.9, D18/D19):** `c` enters **cycle mode**: starting at the currently displayed image, the display advances one *settled* image at a time toward the **newer** end of the navigation list (§5.5) every **cycle time**, wrapping from the newest to the **oldest** image and continuing. Live following (R3) is suspended while cycling: newly settled images do **not** interrupt the display — they join the list at the newest end and are shown when the cycle reaches them (the cycle grows as images are added; deleted files drop out). Any mode-selecting keypress exits cycle mode first, then applies its normal semantics (`Left`/`Right`/`Home`/`End`/`p` two-phase → manual, R23/R25/R26; `n` → live). Cycle time: `--cycle-time` (integer seconds, min 1, default **9**), dynamically adjustable with `Up`/`Down` (±1 s, floor 1 s), during *or* outside cycle mode — an adjustment rescales the current interval (elapsed time preserved, see the amendment below). Cycle position is re-derived from an anchor each tick (the §5.5 `nav_anchor` philosophy, so the list may grow/shrink underneath the cycle); failed decodes (R15) are skipped, never retried. Behaviour change: rev 1.6 ↔ `riview` 1.6.0. **Detail assumptions, confirmed by the spec owner (rev-1.6 review):** [A1] `c` while already cycling is a no-op (not a toggle); [A2] `p` is treated as a navigation key — it stops cycling and pins (manual); [A3] a deleted currently-shown slide is held on the canvas (no image-gone state) until the next advance, which continues from where the image was; [A4] cycling survives the list going empty (waiting state, R8) and resumes on the first settled candidate; [A5] `c` in the waiting state enters cycle mode armed — the first settled candidate becomes the first slide at the next advance; [A6] `--cycle-time` is integer seconds ≥ 1 — no fractions (0/negative → exit 2); [A7] the first advance is a full cycle time after `c`; the clock is not reset by new-image arrivals; a decode failure holds the previous slide and the next advance skips the failed file; [A8] `f`/`Esc`/`r`/canvas double-click leave cycle mode running; [A9] the header subtitle shows `· cycle Ns` while cycling (visible `Up`/`Down` feedback; hidden in `--fullscreen` per R16); [A10] *amended* — `Up`/`Down` rescale the **current** interval: the elapsed time of the in-progress slide is preserved (remaining = new time − elapsed; if the new time is shorter than the elapsed time the advance fires at the next tick), and every following interval uses the new full cycle time — worked example: cycle time 9 s with 2 s elapsed, `Down`×2 → 7 s, so this slide advances after 5 s and the next image gets a full 7 s; outside cycle mode the keys adjust the stored value only. Also confirmed (rev-1.6 review): a new time **shorter** than the elapsed time advances the slide pretty much immediately (next tick); an in-place rewrite of the currently shown slide reloads (R4) with the cycle clock **kept advancing** (defined edge case, confirmed). **Final amendment (spec owner):** a `--cycle` flag automatically enters cycle mode at startup; the first slide is the **oldest** settled image (R29, D19 — the spec owner's stated preference; starting at the newest and wrapping on the first advance was the acceptable fallback). Amended again by the spec owner: `--cycle` takes an **optional value in seconds** — the initial cycle time (flag alone = the 9 s default); originally also made **mutually exclusive** with `--cycle-time` (exit 2) — **retracted by the spec owner as a confirmation mistake (riview 1.7.3 fix)**: `--cycle` carries no interval of its own, so the combination is unambiguous — the flags are **combinable**: `--cycle --cycle-time 3` starts the cycle at 3 s, and when both give a time `--cycle-time` takes precedence. |
| 1.7 | **Full-screen keypress feedback (new R30 + §5.8, §4.4, §12.7/§12.9):** in `--fullscreen` mode (R16) the header — the feedback channel for cycle mode and keypresses in windowed mode (R10/R28) — is hidden, so the spec owner asked for short, on-canvas feedback of mode-changing keypresses. The **effective** keypresses `c`, `p`, `n`, `Up`/`Down` now show an overlay — pale-yellow text (2.5× the normal size) on a semi-transparent gray shade, centered horizontally with its bottom edge about 10% up from the bottom of the canvas — for **1 second**: `c` → `cycle on: {N}s`, `p` → `pause`, `n` → `newest live image`, `Up`/`Down` → `cycle: {N}s` (N = the current cycle time). No-op keypresses show nothing — the overlay fires only when the keypress effects its named change, mirroring the §4.4/§5.5/§5.7 no-op rules (e.g. `c` while cycling / idle / single-file, `n` in live mode, `p` in manual / image-gone / waiting, `Down` at the 1 s floor). The overlay is shown in **windowed and full-screen modes alike** (pre-release amendment — originally full-screen-only, the windowed header keeps its persistent status instead of acting as the sole feedback channel); a further feedback keypress within the 1 s replaces the text and restarts the timer (last wins); a full-screen toggle (`f`/`Esc`/double-click) dismisses an active overlay immediately; nothing is shown at startup (e.g. `--cycle --fullscreen` opens without one). Purely cosmetic: the cycle clock (R28), selection (R3), decode (R7), and window size (R24) are unaffected; `f`/`Esc`/`r`/double-click/`q` show no overlay; `--print` unaffected (no window). R16 amended with the transient exception. Behaviour change: rev 1.7 ↔ `riview` 1.7.0. §11 cases 8k + 37. **Pre-release amendment (spec owner, before any 1.7 release):** the overlay is **not** full-screen-only — it shows in **windowed mode too** (the header keeps its persistent status, R10 — the overlay is the transient confirmation in both modes; the no-doubling rationale is retired), and its bottom edge is 10% up from the **canvas** bottom (the image area below the header bar — full-screen appearance is unchanged, there canvas == window), measured from the canvas container's allocated height at show time. Tracked as `riview` 1.7.1. §11 case 38. **Pre-release amendment 2 (spec owner, `riview` 1.7.2):** `space` **toggles between cycle and pause** — while not cycling it acts exactly as `c` (starts the cycle, overlay `cycle on: {N}s`), while cycling it acts exactly as `p` (stops the cycle and pins the current slide, overlay `pause`); no new mode, state, or message — an alias chosen by the current mode, inheriting all `c`/`p` no-op rules (R31, §4.4, §5.7, §11 cases 8l + 39). **Pre-release amendment 3 (spec owner, `riview` 1.7.4):** the **file target** (R21) is no longer a single-file watch mode — `riview IMG` now watches the **containing directory in full** and **starts in manual mode, pinned to that file**: the file displays **immediately** at process start (no initial settle wait), in-place updates reload once settled (R4), and every directory-mode key works from there (`Left`/`Right`/`Home`/`End`/`p`/`n`/`c`/`space` — all former "no observable effect in single-file mode" clauses are retired); the target file stays in the navigation list even when its extension is not in the `--extensions` set (the target file's own extension bypasses the filter; the default-set gate, exit 2, is unchanged); `--cycle` and `c` start the cycle **at the file** (R29's oldest-start rule does not apply — the explicit file is the start anchor); deleting the file at runtime lands in the **image-gone** state (R23; pin persists, reappearing restores). The term "single-file mode" is retired (now "file target"). §11 cases 27/30 rewritten, case 40 new. **Pre-release amendment 4 (spec owner, `riview` 1.7.5):** **keyboard help overlay** — `h` or `?` shows a list of all function keys with a short description for each (normative text, §5.9), in **all windowed states** (live, manual, cycle, waiting, idle, image-gone) and in both windowed and full-screen modes, **centered** on the canvas (same visual family as R30, normal font size). It **stays on screen until the next keypress**: that keypress **always** dismisses the overlay — if it is a bound function key it is **executed as usual** (a no-op dispatch also dismisses; the dismissing keypress's R30 feedback shows as usual, so the two overlays never coexist), any other key simply dismisses and keeps the current image or message screen; `h`/`?` themselves only dismiss (no re-show). Purely cosmetic (R28 clock / R3 selection / R7 decode / R24 sizing unaffected — cycle slides continue under the overlay). Nothing shown at startup; `--print` unaffected. New R32 + §5.9 + §4.4 row; §11 case 41. |
| 1.8 | **Prompt information overlay (new R33 + §5.10, §4.4, §5.9, §12.7/§12.9/§12.11):** the spec owner asked for the generation prompt embedded in `rigen` images to be visible while viewing. `i` (R18 conventions) **toggles** a **persistent** on-canvas overlay showing the prompt extracted from the **currently displayed** image file — or **`no information`** when none is found, which includes every state with no displayed image (waiting (R8), idle (R22), image-gone (R23)). Display: word-wrapped at **80 % of the canvas width**, pale-yellow text at **1.5×** on the R30 gray shade, bottom-center column with its bottom edge **22 %** up from the canvas bottom — **above** the R30 feedback zone (bottom edge 10 %), so a 1 s R30 feedback can appear below it without overlap and expire as usual; content beyond **50 % of the canvas height** is elided (`…` on the last visible line). **Persistence:** no timer — stays until `i` again; every **display change** (movement keys, `p`, `n`, cycle advances, live arrivals, in-place updates) re-extracts the prompt from the newly displayed file and **updates the text in place**. **Exclusivity (spec owner):** the info overlay and the keyboard help (R32) **never coexist** — `i` dismisses the help (the R32 dismiss-then-dispatch rule) and shows the info overlay; `h`/`?` dismiss the info overlay and show the help; **no state is remembered** (dismissing one does not re-show the other). `i` shows **no** R30 feedback (the overlay is its own feedback); `f`/`Esc`/double-click do **not** dismiss the info overlay — a full-screen toggle keeps it, repositioned from the new canvas dimensions. **Sources (initial set — revisitable):** PNG `tEXt`/`zTXt`/`iTXt` chunks with keys `parameters`/`prompt`/`Prompt`/`Comment` — the prompt is the text before the first `Steps:`/`CFG scale:`/`Sampler:`/`Seed:`/`Size:` line (the stable-diffusion.cpp convention); JPEG/WebP EXIF `UserComment`; the read is bounded to the **first 8 MiB** (nothing within the bound → `no information`). The §5.9 help list gains the line `i   show prompt information` (13 lines). R16 amended (the info overlay is the second full-screen exception). Purely cosmetic: R28 clock, R3 selection, R7 decode, R24 sizing unaffected — in cycle mode the timer ticks under the overlay and slide changes update its text. Nothing shown at startup; `--print` unaffected. Behaviour change: rev 1.8 ↔ `riview` 1.8.0. §11 case 42 + 8m; case 41 extended. **Pre-release amendment 5 (spec owner, `riview` 1.8.1):** **prompt copy** — with the window focused, `Ctrl+C` (Shift tolerated) **copies the generation prompt of the currently displayed image to the system clipboard** — the **same text the R33 overlay shows** (the §5.10/§12.11 extraction). An **effective** copy shows the R30 overlay `prompt copied` (1 s); when nothing can be copied — no displayed image (waiting (R8), idle (R22), image-gone (R23)) or a file without a prompt — the keypress is a no-op: **no clipboard write and no overlay** (R30 effective-only). It is a **hidden feature**: the §5.9 help list is unchanged (13 lines). With the help (R32) displayed it **dismisses it first** (the R32 dismiss-then-dispatch rule — a bound key), and the `prompt copied` overlay then appears (R30 and R32 never coexist); with the info overlay (R33) displayed it **leaves it in place** and copies the same text it shows. The **terminal** `Ctrl+C` (SIGINT) and `SIGTERM` still quit (R18 clarified — the window-focused *keypress* is the copy, not a quit). Purely cosmetic beyond the clipboard write: R28 clock, R3 selection, R7 decode, R24 sizing unaffected — cycle mode keeps ticking. `--print` unaffected (no window). New R34 + §4.4 row + §5.10 bullet; §11 case 43 + 8n; case 23 clarified. Spec stays rev 1.8; tracked as `riview` 1.8.1. **Pre-release fix (latent R18 defect, found while verifying case 43):** this GLib/PyGObject invokes the `unix_signal_add` closure with **no arguments** — the old `signum`-required signature raised a `TypeError` on the first terminal `Ctrl+C` (and, the source being one-shot, consumed the handler, so the second press had to reach Python's default path); the closure signature now accepts both calling conventions (§13.2). **Pre-release patch (spec owner, `riview` 1.8.2):** **letterboxed prompt overlay** — the R33 wrap width now follows the **rendered** image width (80 % of it, the letterbox extent under the current R24 layout), **capped at 80 % of the canvas width** (an image wider than the window: unchanged) and **floored at 50 % of the canvas width** (a letterboxed image narrower than 62.5 % of the canvas keeps a usable column); update-on-swap now re-applies the wrap width (it can change between slides) and `r` repositions the overlay while visible (a re-fit can change the rendered image width). Everything else about the overlay is unchanged. §5.10/§12.7; §11 case 8o new, case 42 extended. Spec stays rev 1.8; tracked as `riview` 1.8.2. **Pre-release patch (spec owner, `riview` 1.8.3):** **reflow on window resize** — a windowed-mode window resize (drag) now reflows the R33 overlay live: while visible, a **50 ms GLib timeout** (no resize signal, the R30 constraint) reads the canvas's allocated size and, on change, re-applies wrap / elision / bottom margin from the **cached full extracted text** (no re-extraction — a resize changes no file; unelided so a grow de-elides); installed on show, removed on hide/shutdown (zero cost when hidden). R30's 1 s feedback and the R32 help remain show-time-only (transient text). During verification the original frame-clock tick mechanism was replaced by this timeout: this PyGObject invokes tick callbacks with a non-standard argument count (a TypeError on the first frame — the §13.2 convention family); the zero-argument timeout convention is the one proven throughout the program. §5.10/§12.7; §11 case 8p new, case 42 extended. Spec stays rev 1.8; tracked as `riview` 1.8.3. |
| 1.9 | **Live-mode hold (new R35 + new §5.11; §5.2, §5.3, §4.1, glossary amended):** in live mode, when the displayed version ceases to be a settled candidate — the file deleted/renamed away, or an in-place rewrite still settling — the display **holds the last decoded frame** instead of jumping to the newest settled other candidate or blanking into the waiting state. The hold ends, **replacement-first on every rescan**: the same path settles again (restoration, R4/R6) → display it; a **strictly newer** candidate settles → display it; otherwise, after a full **hold window** of quiet with no newer settled candidate → the previous live behavior (newest settled other, else waiting). `--stable-ms` (name unchanged — deliberately: it sizes how long the image is held "stable" and how stable a rival file must be) now sizes the **hold window**, and the **settle window is 80 % of it** (default: hold 2000 ms → settle 1600 ms) — a successor published at the moment of removal therefore settles ~20 % before expiry, and the replacement-first ordering makes even the equality case safe. Keypresses act immediately per §4.4 and end the hold (mode changes discard it); manual (image-gone, R23) and cycle (R27) modes unchanged. Motivation: rigen `--direct-sd --preview` deletes its preview buffers the instant the final image is written (rigen spec §6.10). §11 cases 44–48. Decision D20. **Implemented as `riview` 1.9.0.** |
| 1.10 | **Delete to trash + undo (new R36/R37 + new §5.12; §1, §3.1, §4.4, §5.8, §5.9, §10 amended; D21/D22):** the spec owner asked for in-viewer deletion. `Delete`/`Del` (R18 conventions) **moves the currently displayed image** into the target directory's **trash folder** — the subfolder `.trash`, created on first use — with **no confirmation prompt**; a name collision in `.trash` never overwrites: a numbered part is appended before the extension (`photo.png` → `photo.1.png`, `photo.2.png`, …). A successful delete fills the **single undo slot** (in-memory only, one image deep) and shows the R30 overlay `deleted - Ctrl+Z to undo` (1 s); the display then follows the **current mode** — **live** stays live and displays the newest settled candidate ("one back"; waiting state R8 if none), **manual** stays manual and pins the **newer neighbour** of the deleted image if there is one, else the newest candidate (no candidates left → pin cleared, waiting state — the image-gone state is for files that disappear on their own), **cycle** stays in cycle mode but the slide **changes immediately** (newer neighbour, else newest) and the **cycle clock restarts** — the new slide is shown for a full cycle interval (spec owner: a deliberate exception to R28's not-reset rule). A **failed** move leaves the file in place, shows the R30 overlay `delete failed` (1 s) + one stderr line, and enters manual mode pinned to the unchanged display. **Undo — `Ctrl+Z` (R37):** renames the last deleted image back from `.trash` to its **original name** (numbered-part rule if the name was retaken in the meantime — never overwrite), switches to **manual mode pinned to the restored file** (exits cycle mode), displays it **immediately — no settle wait** (file-target semantics, R21), shows `undo - image restored` (1 s), and clears the slot; when the trashed file is gone (user emptied `.trash` or moved it out) or the move back fails: `undo failed` (1 s), slot cleared, one stderr line, display and mode unchanged; an empty slot is a silent no-op. `Delete` is a no-op when no image is displayed (waiting / idle / image-gone, or a live hold on an externally deleted file, §5.11). `.trash` is hidden and a subdirectory → never a candidate, never scanned (R5/§5.1) — invisible to selection and `--print`. The §5.9 help list gains the lines `Delete` and `Ctrl+Z` (15 lines); prompt copy (R34) stays hidden. Design-goal amendment: riview is no longer strictly read-only — the delete/undo renames of the displayed image are the sole writes (§3.1). No confirmation, no trash management, no multi-level or persistent undo (§10). §11 cases 8q + 49/50. Behaviour change: rev 1.10 ↔ `riview` 1.10.0. **Implemented as `riview` 1.10.0.** |
| 1.11 | **Preview PiP mode (new R38 + new §5.13; §1, §2, §3.1, §4.1, §4.3, §5.1, §6.2, §9, §10, §11, §12.1/§12.2/§12.3/§12.5/§12.7/§12.10 amended; D23 — *implemented as `riview` 1.11.0*):** the spec owner asked for the `rigen --direct-sd --preview` workflow (rigen spec §6.10) to stop hijacking the main display: preview mode is ON **by default** (`--no-preview` restores the pre-1.11 behaviour; `--preview` remains accepted as the explicit default; the option name deliberately matches `rigen --preview` — rigen writes the preview file, riview re-stages it) — makes every candidate whose lowercased name matches **`*.preview.<ext>`** (any `--extensions` image extension, case-insensitive; e.g. `shot_001.preview.jpg`) a **preview file**, excluded from the main selection entirely: never the main image (R1/R3/R4), never in the navigation list (R23), never a cycle slide (R27), never the object of `Delete` (R36), and excluded from `--print --preview` (R12) [P1]. Instead the **newest settled preview file** (§4.3 order; several concurrent preview files → only the newest [P4]) is shown in a **picture-in-picture (PiP) overlay** — a thumbnail-sized floating image anchored in the canvas's **top-right** corner (24 logical px margin [P2]), its DISPLAY size **window-relative**: aspect-fit into a box of **20 % of the canvas in both axes**, the scale **capped at 2× the preview's native resolution** — it grows and shrinks with the window and never exceeds twice its native size (upscaling allowed to the cap) [P3]. The PiP updates in place whenever a new preview version **settles** (§5.3 unchanged — rigen's ≤ 3.0 s write cadence vs the 1.6 s default settle window; a `--stable-ms` above 3.75 s delays PiP updates as it has always delayed preview display, rigen spec §6.10; `--stable-ms 0` updates on first observation), keeps its last decoded frame while a rewrite is unsettled and on a failed decode (dual buffer R7, one stderr line per version R15) and while the displayed preview file is gone with a newer still-unsettled preview file present (the no-blink handoff bridge). While shown, the display **re-applies its size live during window drags** (a 50 ms poll — no re-decode; the next preview reload re-decodes at the new size) and a full-screen toggle re-decodes at the new box; and it **disappears only when no preview file exists any more** — on the first observation of the emptied preview set [P5, confirmed]. The main display follows the **non-preview** candidates exactly per R1–R8 (R35 unchanged): during a generation it stays on the previous finished image and switches only when the finished image settles — "the main image is only replaced when the generation finishes". The PiP is independent of the display state and mode: it shows over live, manual, cycle, and the waiting state (a generation started into an empty directory previews over the placeholder [P6]; the idle state has no directory), in windowed and `--fullscreen` alike (R16 amended: the third canvas element); the R30/R32/R33 text overlays keep their positions, the PiP sits below them in the overlay stack. The new key **`v`** toggles the overlay on/off — a pure **visibility switch** (OFF preserves the decoded frame and slot state, ON restores it instantly within a synchronous rescan — no settle wait; the state-change-only feedback rule: the `preview on`/`preview off` R30 overlays appear only when nothing is visibly shown or hidden — the §5.9 help list grows to 16 lines). **Not interactive** [P7]: no key selects, navigates, pins, or deletes the PiP (the `v` visibility toggle excepted); it never resizes the window (R24). A **file target naming a preview file** keeps its R21 semantics (the explicit file wins — main display, pinned; the §5.1 extension-bypass precedent) and is excluded from the PiP [P8]. Preview detection uses the `--extensions` set (the single candidacy knob, §5.1) [P9]. `--no-preview` turns the whole requirement off: behaviour is exactly as before rev 1.11. **Prompt extraction repair + `dgl` source (rev-1.11 addition, spec owner: "it should definitely parse both formats"):** the latest stable-diffusion.cpp (via lemond or `--direct-sd`) changed its PNG metadata: the classic `parameters` text now arrives as an **iTXt** chunk (older builds: `tEXt`), beside a new **`dgl`** iTXt chunk — a generation-script block (`var { … }` with `prompt = "…"`, `negative_prompt = "…"`, sampler parameters, `fn` definitions). Riview ≤ 1.10's iTXt parser read the payload fields in the wrong order and yielded the **translated keyword** as the chunk key — empty in the new files — so the `parameters` chunk never matched the source-key set and `i` showed `no information` on every new-format image, while older `tEXt` images kept working (the asymmetry that masked the defect; root cause verified against `out/RBXL-v20-Obsession_0_0.png` → not found vs `out/SD-1.5_0_0.png` → extracted). The repair: (1) the iTXt payload is parsed **per the PNG spec** — key \0, compression flag (1 B), compression method (1 B), language tag \0, translated keyword \0, text (zlib when flag = 1 and method = 0) — restoring the prompt on new-format images (verified against both `out/` generations); (2) **`dgl` becomes an additional source** — when no chunk with a source key exists, the var block's `prompt = "…"` assignment is the prompt (the text between the first and last `"` of that line, `\"`/`\\` unescaped, trailing whitespace rstrip'd; no `split_parameters` — the var block has no metadata line); the `negative_prompt` assignment is deliberately **not** extracted (R33 shows the positive prompt); the source-key chunks keep the unchanged first-match-wins rule, `dgl` is the **fallback** (the A1111-style `parameters` path is the proven, interoperable one; `dgl` covers a future sd-cpp that drops `parameters` — when both are present, as in today's new-format files, they carry the same prompt and `parameters` answers). **Implemented as `riview` 1.11.0** (392 headless tests — cases 8r/8s/8t and the 8m extension): implementation notes — (1) the PiP's decode generations are **negative and disjoint** from the main slot's positive counter, so the result pump routes by sign (§12.5); (2) the original custom-`Gdk.Paintable` PiP (decoupling the §7.1-oversampled decode from the display size) **rendered nothing on screen** — the one mechanism the program had not proven — and was replaced by the proven plain-texture path decoded at the display size with an explicit size request (§12.7); (3) Gtk.Picture draws no CSS border, so the 2 px outline lives on a thin **wrapper box** (`riview-pip`); (4) the `dgl` fallback fires when no source-key chunk **yields a prompt** — an empty or metadata-only `parameters` chunk does not block it; (5) the retired prototype left no trace (§12.11). §5.10/§12.11 amended; case 8m extended. Behaviour change: rev 1.11 ↔ `riview` 1.11.0. **Detail assumptions P1–P9 confirmed by the spec owner at the rev-1.11 review (listed in §5.13).** |
| 1.12 | **Thumbnail grid view (new R39/R40 + new §5.14; §1, §2, §3.1, §4.1, §4.2, §4.3, §4.4, §5.5, §5.6, §5.9, §9, §10, §11, §12.3, §12.5, §12.7, §12.9, §13.2 amended; R16, R18, R24, R28, R30, R32, R33, R38 amended; D24/D25/D26 — *implemented as `riview` 1.12.0*):** `t` toggles a **thumbnail grid** over the directory's settled images (the navigation list, §5.5) — one tile per image, ordered **oldest → newest** (so `Right` keeps its single-image meaning: newer), row-major, as many tiles as fit; the cursor keys move a **selection** (clamped, no wrap), `Home`/`End` jump to the oldest/newest tile, `Enter` displays the selected image (manual mode, pinned), and `t`/`Esc` leave the grid — displaying the image that was pinned when the grid was entered (the **pin** model: `t` pins the displayed image, R23/R26 semantics; from cycle mode `t` exits cycle first, R27 pattern; re-entering the grid starts the selection on the displayed image's tile — the position the user left, not always the newest (the owner's amendment). Entering hides the PiP (R38) and the prompt info overlay (R33) — both restored unchanged on leave; live grid re-derived from the navigation list on every rescan (new images join at the newest end, deletions drop out, the selection follows its image). `z` rotates the tile size **64→128→192→256** px (default 128), `Shift+Z` backwards — session-persistent, reset on relaunch. `h`/`?` show the grid key list (§5.14); `q`/`f` work as usual; `n`/`c`/`space`/`p`/`i`/`v`/`r`/`Delete`/`Ctrl+C`/`Ctrl+Z` are no-ops in grid view; mouse in grid view (owner-confirmed during implementation): a **single click on a tile selects and opens it** (the instant-`Enter` semantics — the pin moves and the grid leaves at once), the **wheel scrolls the view freely** (tiles that scroll into view decode on demand; the keyboard re-syncs the view to the selection), and the R19 double-click toggle is **suspended** in grid view. The new flag **`--grid`** opens directly in grid view: the image a start without `--grid` would display (file target → itself, R21; else the newest settled candidate) is **pre-loaded before the window maps**, the ordinary R24 fit computation sizes the **pre-map default window**, the grid is laid out for that canvas, and that image **is pinned from startup** — every leave (`t`/`Esc`/`Enter`) displays a real image; empty dir → grid armed with the waiting message (the fourth R16 exception), unpinned. **Mutually exclusive with `--cycle`** (exit 2, §4.2). **No** new display state, no window-resize behaviour, no re-decode storm: tiles decode at the tile size on demand (as they become visible), cached while the grid shows, discarded on leave; a third decode-generation family routes the results (§12.5). The grid is an **opaque black surface** (R17 — it fully covers the canvas; the rev-1.12 manual-testing fix), and the decoder has a **priority lane** a display decode (Enter/click/leave) jumps the tile backlog with (§12.4), while the tile backlog itself is **bounded** (`GRID_DECODE_BACKLOG`) and **ordered nearest the selection's row first** — topped up as results arrive (§12.5; the manual-testing findings: a whole-viewport enqueue starved the display decode and made re-entry stare at a black screen). The grid content is a **windowed Gtk.Fixed** (only the visible rows realized; the original FlowBox/ScrolledWindow design overflowed the canvas — GTK propagates the full content size as the container minimum — and the layout churned; the probe-measured rev-1.12 findings), the layout derives from the canvas allocation only, and the scroll is a **row-snapped offset** (wheel + selection-keeping; a geometry change re-ensures the selection's window), so **only complete tiles are visible at rest** and the leftover space is **padded equally on both sides — the tiles are centred** (§5.14). **Selection indication (added after the initial draft, owner-confirmed):** the selected tile's cell is marked with a **2 px `#ffffb5` outline** — the R30/R32/R33 accent, drawn by explicit `riview-grid` CSS, not the theme's selection/focus ring; no pinned-image tile marker in v1 (§5.14/§12.7/D24). §11 cases 54–58; decisions D24 (grid mode & key set), D25 (tile sizes), D26 (`--grid` startup model). Behaviour change: rev 1.12 ↔ `riview` 1.12.0. |
| 1.12.1 | **Grid scroll & selection refinements (§5.14, R39, D24, §12.3/§12.5/§12.7/§12.9 amended; §11 cases 54/61 amended, case 62 added — *implemented as `riview` 1.12.1*):** the rev-1.12 "only complete tiles are ever visible" rule is narrowed to the **horizontal** axis — a row of complete tiles is still centred horizontally exactly as before, but **partial tiles may now show at the viewport's top and bottom edges**: the standard "more content this way" affordance (the owner's rev-1.12.1 request — the vertical rule was over-broad collateral of the horizontal off-grid fix). The **wheel** therefore scrolls **pixel-granular** — a discrete notch scrolls **25 % of the viewport height** (the owner's rev-1.12.1 decision, replacing the implementer's tile-relative half-pitch proposal: a viewport-relative step scales with the grid's density, where a tile-relative step crawls on small thumbnails; the fraction is a single named constant — `GRID_WHEEL_FRACTION` 0.25, owner-confirmed by feel at the rev-1.12.1 testing; smooth deltas accumulate the same way), with **no snap-back**; the offset clamps at the content's ends (the first/last rows sit flush there — nothing beyond them to show). The **keyboard** rule becomes: a cursor key (and `Home`/`End`) scrolls the **minimum distance that makes the selected tile fully visible — including its selection outline** (the rev-1.12.1 follow-up: the outline paints OUTSIDE the cell's box, so a flush-placed cell clipped its outline line; the ensure and the entry centring now keep the outline-inflated cell inside the viewport, which at the list's ends overshoots the content by up to the outline width — a ≤4 px sliver of black beyond the first/last row, `GRID_OUTLINE_PX`) — a partially clipped selection is un-clipped, never re-centred (entry keeps its centring rule; the wheel may still leave the selection clipped — the next keyboard key un-clips it). **The outline overscroll band is the offset's PERMANENT legal range** (the owner's rev-1.12.1 follow-up: no corrective scroll when the selection leaves the end row — the sliver persists until the selection's visibility window, the wheel, or entry moves the view; the wheel clamps to the same band, so wheeling past an end already in the band never nudges the view the wrong way). **`Up`/`Down` refinement:** a **no-op when the column has no tile in the adjacent row** — the top row for `Up`; the bottom row, or a final row too short to contain the column, for `Down` — instead of the old index clamp that jumped to tile 0 / the very last tile, abandoning the column (the owner's rev-1.12.1 request; the short-final-row case found in the implementer's sweep). **Selection outline widened 2 px → 4 px** (the owner's rev-1.12.1 wish; §5.14/§12.7). **Implemented as `riview` 1.12.1** (449 headless tests + the real-widget layout probe): implementation notes — (1) the scroll offset became a PIXEL offset (`_grid_offset`, clamped to `[0, content height − viewport height]`), with two new pure helpers, `grid_ensure_visible` (the minimal un-clip) and `grid_center_on` (the tile-true entry centring), and the wheel accumulates `delta_y × GRID_WHEEL_FRACTION × viewport height` through a sub-pixel accumulator (tiny smooth deltas are not rounded away); (2) the free wheel offset can realize a PARTIAL bottom row whose extent pokes past the canvas — the Gtk.Fixed's own minimum tracks its children's extent (the rev-1.12 probe-measured behaviour), so the Fixed now over-allocates as an overlay child; it is **clipped to the canvas** (`set_clip_overlay`) — the canvas stays authoritative, the overlay children do not disturb the main child's layout, and the canvas edge cuts the partial row (the intended look; the probe verified the canvas stays 1590×944 with an 88-widget window over a 200-tile grid). Behaviour change: rev 1.12.1 ↔ `riview` 1.12.1. |
| 1.13 | **Smooth scrolling, right-click menus, Ctrl+wheel zoom, startup hint; grid leave-model change (new R41–R44 + new §5.15; §1, §2, §4.1, §4.4, §4.5, §5.9, §5.14, §9, §10, §11, §12.1/§12.3/§12.5/§12.7/§12.9 amended; R30/R34/R39 amended; D27–D31 — *implemented as `riview` 1.13.0*):** **Grid leave model (the owner's 1.13 wish):** in grid view `t` acts exactly as `Enter` — it displays the **selected** image (ordinary load, manual pin) and leaves the grid; `Esc` is the only **revert** path (it displays the image pinned when the grid was entered). The entry pin stays (it is the revert target); a `t`/`Enter` leave overwrites it, so the revert target follows the **last** grid entry. `Enter`, the left-click open, and the single-image `t` (enter the grid) are unchanged. **Smooth grid scrolling (R41, the owner's C1–C5 answers):** the wheel's discrete notches and every selection-movement scroll (the cursor keys, `Home`/`End`, the right-click tile retarget) **animate** the pixel offset — an ease-out over **`GRID_SCROLL_MS` = 200 ms**, one duration, distance-independent (Home/End cover more ground in the same time); rapid input **retargets** (the animation continues toward the accumulated target; durations do not stack); touchpad continuous deltas keep applying **directly** (revisit after the first implementation — C4); the **entry centring** and the tile-size re-ensure stay **instant**; all geometry rules (the minimal un-clip, the centring, the outline band) hold at the animation's endpoints — only the trajectory changes. **Decode at the target (C3):** while an animation is in flight the tile-decode demand covers the animation's **target** window and is **re-aimed immediately** on every retarget (not the transient viewport — §12.5); a not-yet-decoded tile shows a **dark-grey placeholder** (`GRID_PENDING_COLOR`) — "an image will appear here" — instead of the canvas black (C5; a failed decode keeps the standard gray box, R15). **Right-click menus (R42, new §5.15):** right-click on the canvas (windowed and `--fullscreen` alike; the header excluded) opens a **command menu** for discoverability — every item is an existing key function shown with its key hint and dispatched through the **exact key path** (the same semantics, the same R30 overlays, the same mode rules); items whose action would currently be a no-op are **hidden** (A1); **no navigation items**. Main-view list (normative, in order): `enter fullscreen`/`exit fullscreen` (`f`), `follow newest image` (`n` — manual/cycle mode with candidates; hidden in live, where it would be a no-op), `pause` (`p` — live or cycle mode; hint `p` in both, A2), `start slide show` (`c`), `delete` (`Del`), `undo last delete` (`Ctrl+Z` — the slot non-empty), `show prompt information`/`hide prompt information` (`i` — the label flips with the overlay's state, A3), `copy prompt` (`Ctrl+C` — the displayed file carries a prompt; **the menu de-hides R34** — the §5.9 help list stays curated, A4), `show preview`/`hide preview` (`v` — flips like `i`), `show thumbnail view` (`t`), `show grid view` (`g` — rev 1.15), `quit` (`q`). **No keyboard-shortcuts item** (A5) — discoverability at startup comes from the **startup hint** instead. Grid menu (normative, in order): `show this image` (`Enter` — acts on the selection), `enter fullscreen`/`exit fullscreen` (`f`), `leave thumbnail grid` (`Esc` — the revert leave; the hint is `Esc` because `t` now means accept — the owner), `quit` (`q`). No tile-size entry (Ctrl+wheel replaces it — the owner); **no grid delete/undo** (B1 — the §10 non-goal stays). In grid view a right-click **on a tile first selects that tile** (B2 — the outline moves; off any tile — the edges, past the last tile — the selection stays where it is). **Ctrl+wheel tile zoom (R43):** Ctrl+wheel in grid view steps the tile size up/down the D25 ladder (wheel up = larger), **clamped** at 64/512 (no wrap — unlike `z`/`Shift+Z`, which keep their wrapping rotation); the re-layout **CENTRES THE ZOOM ANCHOR** (the rev-1.13 addendum — see §5.14). **Startup hint (R44):** every GUI start (the idle state included) shows a **1 s overlay `press h for help`** in the R30 position after the window maps — the one startup exception to R30's nothing-at-startup rule; **`--no-startup-hint`** (§4.1) suppresses it; `--print` never shows it. **Grid header (the owner's addendum, R10 amended):** while the grid shows, the header sources from the **selection** — the title is the selected tile's basename (live on every selection change: keys, right-click retarget, rescan re-anchor), the subtitle degrades by the **owner's ladder** — the directory (the only grid-unique information) is protected longest: the data suffixes richest → poorest (`W×H · mtime`; `W×H`; nothing) form the outer walk and, at each level, the directory forms full path → `~/`-abbreviated (when under `$HOME`) → `.../basename` — the first combination that fits wins: the data degrades only after every form has failed at the current level, so a dropped timestamp can buy back a better path form (the owner's refinement; the fit is measured — the probe findings: the title widget's allocation is stable and content-independent at a given window size, and the internal labels END-ellipsize non-configurably, so an overflowing path would lose its informative tail); the `W×H` fill in when the selected tile's decode reports them; empty grid → `no images · «dir form»`) — fixing the stale entry-pin title the owner found in testing. §11 cases 63–71 new. Decisions D27 (leave model), D28 (smooth scrolling + placeholder), D29 (menus), D30 (Ctrl+wheel zoom), D31 (startup hint). Behaviour change: rev 1.13 ↔ `riview` 1.13.0. **Implemented as `riview` 1.13.0** (497 headless tests + the real-widget layout probe): implementation notes — (1) the animation frames are driven by the proven **16 ms GLib timeout** (`PUMP_MS`), NOT `add_tick_callback` (the rev-1.8.3 finding: this binding raises a TypeError on the first frame, §13.2); the headless tests drive the animator via a `_grid_anim_finish` determinism hook and by backdating the animation's clock; (2) the discrete-notch vs continuous-delta split is a **value heuristic** (`|delta| == 1.0` = a notch — this wheel controller delivers smooth events, so a mouse wheel's notch arrives as exactly ±1.0, probed; fractional deltas = a touchpad → direct, C4), to be revisited with the owner's real touchpad (C4's open question); (3) the grid header's budget needed an explicit **width request of half the header bar** — the header's center Bin otherwise allocates the `Adw.WindowTitle` only its ~170 px minimum (content-independent, probed), which would have forced nearly every path to degrade; the fit uses `get_width()` (the deprecated `get_allocated_width` warns, §13.2); (4) `_on_load_ok` no longer writes the header while the grid shows (a late `--grid` startup decode overwrote the selection-sourced header — the grid header re-asserts instead); (5) the ladder walk is data-major (each data level re-tries every path form — the owner's refinement), and the rung lengths make some middle combinations unreachable (e.g. the bare full path is always shadowed by `.../name` with the data) — a natural consequence of the order, not a defect. **Rev-1.13 addenda (the owner, post-implementation, same version):** the startup hint's lifetime is **5 s** (`HINT_MS`, replacing the original 1 s — the R30 keypress messages keep their 1 s and a keypress replacing the hint restarts at the standard 1 s); **`PgUp`/`PgDn` are grid navigation keys** — the selection moves one row less than the full view, column-keeping, clipped at the grid's ends (PgDn clips to the last row containing the column — a short final row ends the column early — and is a no-op when the column has nothing below), deliberately absent from the help overlay (the owner: a bonus extra for faster keyboard navigation in very large grids; the grid is usable without them); the **session tile cache** (D25 amended): the decoded tiles persist across grid leave/re-enter for the whole session, **all tile sizes kept** (wheeling back a zoom reuses them — the owner's ruling), LRU-evicted beyond `GRID_CACHE_BUDGET` = 64 MiB (touch-on-paint, oldest-first eviction; the R15 failure markers count no bytes), version-keyed self-invalidation, a rescan prunes vanished paths — a quick pop-in/pop-out re-decodes nothing; and the **tile ladder grew 384/512 rungs** (D25 amended: the owner's HiDPI display — a 512-px texture maps 1:1 to the physical pixels of a 256-logical cell at scale factor 2; everything downstream derives from the tuple, so the extension is one constant plus prose); and the **zoom anchor** (R43 amended): a tile-size change centres ONE focal tile — the pointer's tile at the zoom burst's first notch, else the selection — latched across the burst's notches (no re-hovering: the re-flow would otherwise whiplash the view, the owner's catch), ending at any other grid interaction, with **no timeout** (the owner's ruling: "so the user can take their time zooming in and out, even if several seconds pass"; the escape hatch is any interaction, most naturally a bare-wheel notch); the keyboard `z` centres the selection and ends the burst; the selection itself is untouched by the zoom; and the **click-leave defers to the release** (a rev-1.13 fix, the owner's long-session find): a tile click's leave fires on the click gesture's release (one idle tick after it) instead of mid-press, because tearing the tile tree down during the press breaks GTK's active-state accounting (the `Broken accounting of active state for widget GtkPicture` terminal warnings); a fast second press with the leave still pending is absorbed. Reproduced and verified gone with a real-input stress harness (XTEST-driven click/wheel/zoom/toggle cycles under Xvfb: 10/10 warnings from clicks alone before the fix, 0 after, across 37 cycles). **More rev-1.13 addenda (the owner):** the **EXTENDED information** (R33/R34 amended, D32): `Shift+i` shows the file's full metadata text (the model and the parameters beside the prompt — the winning source's value uncut; the dgl assignment lines without the `fn` bodies; the EXIF comment as-is) with an 80 % canvas height budget, and `Ctrl+Shift+C` copies it (`information copied`; the plain `Ctrl+C` stays the prompt-only copy) — hidden functionality, documented in the specification only; and the **pad-aware tile hit test** (a rev-1.13 fix, the owner's find with a few images in a fullscreen window): `grid_index_at` now subtracts the centring padding — a centred grid's clicks used to be computed from the canvas origin and landed on the wrong tiles or on nothing. Also fixed en route: the release handler's arity (`released` carries `gesture, n_presses, x, y` — the TypeError the owner caught in the terminal; it had silently disabled the release-driven leave, the 300 ms fallback covering every click). The real-input stress harness (XTEST under Xvfb) now exercises Shift+i too: a full stderr scan is clean. 533 headless tests. |
| 1.14 | **Matrix navigation (new R45–R51 + new §5.16; §1, §2, §4.4, §5.9, §6.2, §9, §10, §11, §12.2/§12.3 amended; new §12.12; D33–D37 — *draft, not yet implemented*):** the spec owner's request: a `rigen` run over several models with a `vary`-expanded prompt list fills one flat directory with a **prompt × model grid** of images; the flat `Left`/`Right` walk loses that structure — riview should navigate "same prompt but next model" and "same model but next prompt" across the images of the rigen session(s). **The matrix** is derived entirely from the images' own embedded metadata — the prompt per the R33 sources (§5.10), the model from the same chunk family (the `Model:` assignment of the A1111-style parameter line, else the `dgl` `model_path` basename — verified against the owner's real images: all ten benchmark images yielded both keys; the lemonade backend is the same sd-server forwarding images, owner-confirmed) — **no rigen change, no `--fmt` requirement, nothing parsed from filenames, nothing written**. **Membership** = the whole directory's settled candidates with both coordinates extractable (the owner: "I think we would do directory, although one directory may hold images from several `rigen` sessions"); sessions are NOT identified — identical `(prompt, model)` pairs **merge into one cell** (mtime-ordered, so a session's batch stays contiguous); uneven cells (partially overlapping prompts/models, differing `--count`s, failed generations, deletions) are covered by the two structural rules: index-preserving movement with clamping, and hole-skipping. **Axes** are first-appearance order — the fed prompt order and the `--model` list order, independent of which backend loops prompts-first (direct sd-server) or models-first (lemond). **Keys**: `Ctrl+←/→` and `m`/`M` = previous/next **model** (same prompt), `Ctrl+↓/↑` = next/previous **prompt** (same model), `b`/`B` = next/previous **batch image** (the clamped within-cell step — the owner's addition) — clamped at the edges like `Left`/`Right` (the owner: "clamp at end, like `right`/`left` now do already"), **holes skipped**, **no wrap**. **Movement keeps the within-cell index** (clamped to the target cell's size) — "keep batch position" means the index into the cell's mtime list; no batch or session identification is needed (the implementer's answer to the owner's "how do you know which images belong to the same batch? Or session?"); within a cell, the owner added a dedicated key after the implementer's "no new key" answer: `b`/`B` walks the cell's images (clamped, never leaving the cell) while the plain `Left`/`Right` walk keeps crossing cell boundaries. **Background indexing**: the extraction runs on **idle-priority slices** (25 files each) after the first image is displayed — never blocking startup, never blocking a keypress (the owner's question: "When would `riview` scan all the files? At startup? At first press of `m`? In the background while the user already sees the first image?"); results are cached per file version `(path, mtime_ns, size)` — rescans only ever extract new or changed versions, so the matrix stays current during a live generation; ~1 MiB retained for 5,000 files, no LRU (the owner: "memory is not an issue, but I/O time"); extraction is bounded to the first 64 KiB (both backends write the text chunks at the file head, before the pixel data — verified offsets 33/2787 in a 1.87 MB image). **The indexing line** `indexing n/N` (bottom-right corner) shows while the pass runs — its purpose is that the user can decide whether to press `m` knowing the state (the owner) — and disappears only when the matrix completes; it never carries queue state (the owner rejected the `— jump queued` marker: "very technical, but not what the user needs to know or do"). **The queued jump**: a matrix keypress while indexing queues the move and shows a **persistent `please wait, indexing in progress` overlay** in the standard R30 position (the owner's wording and ruling — it stays until the jump fires or the queue is cancelled; a cancellation removes ONLY the overlay, the indexing line stays because background indexing continues) (the owner: "I would make the press always jump. If you press while indexing is happening, the jump just waits until indexing is complete, then jumps. You don't have to press the key again."); **every keypress or pointer interaction is cancel-then-perform** (the owner: "any keypress or mouse interaction with a pending jump cancels the jump. Clearly the user is not waiting and they want to do something else. I think that's the simplest way to keep this clear and defined."; refined: "Yes 'any keypress' means *cancel-the-pending-jump-then-perform-the-new-action*... mashing `m` multiple times just jumps once when the cache has been built"; mouse clicks count as interaction, pointer motion does not; bare `Esc` — otherwise inert in the plain single-image view — is the explicit cancel); passive display drift (new files arriving, live mode following the newest) keeps the queue. Feedback: the coordinate overlay `model 3/10 · prompt 2/21`; axis-end no-ops are SILENT — "We do not need `no further`.. messages, because we also do not display anything when navigating with `left`/`right` and reach the start of end of the list. It's just a no-op." (the owner) — and a non-member display answers `no other models/prompts` (the owner is "trying to avoid introducing the term 'matrix' to the user"). Grid view: the matrix keys are no-ops; the R42 menus gain nothing (the standing no-navigation-items rule); the §5.9 help list gains the two matrix lines (19 lines). §11 cases 73–78 new. Decisions D33 (concept & keys), D34 (index-preserving movement, clamp, no wrap), D35 (directory membership, sessions merge), D36 (background indexing, the line, the queue), D37 (extraction bound, cache, no LRU), D38 (the user-facing wording). Behaviour change: rev 1.14 ↔ `riview` 1.14.0. **Implemented as `riview` 1.14.0** (579 headless tests + a real-GUI Xvfb smoke — launch, decode, SIGTERM exit 0, full stderr scan clean): implementation notes — (1) the indexing state machine is a PURE class (`MatrixState`, §12.12 — cache/pending/ready/queue, no GTK), wired to one plain `GLib.idle_add(self._matrix_slice)` source: the binding's default idle priority IS `PRIORITY_DEFAULT_IDLE`, and the (priority, function) two-arg form RAISES on this PyGObject (the §13.2 convention family); the headless tests drive the slices directly (the fake-window harness gained the `_mstate`/`_matrix_line` seams and `_feedback_sticky`); (2) the within-cell index is STATELESS — derived from the displayed image's position in its cell at move time, so `b`/`B` and the axis keys can never desync; (3) `extract_cell` shares §12.11's parsers (one code path, two read bounds) and searches the `Model:` assignment ONLY in the parameter section (after the first PROMPT_META_LEADS line) so a prompt containing the literal text `Model:` cannot answer (the case-73 test); extraction is silent on every failure (a foreign file is a normal case — no stderr, contrast R15); (4) the FEED is the settled MAIN candidates (`on_rescan`'s `settled_main`, §6.2) — previews excluded (R38), a rescan prunes + enqueues, and the steady-state live tick enqueues nothing; (5) the please-wait overlay is the R30 label in a new STICKY mode (`_show_feedback(..., sticky=True)` — no hide timer; the cancel-then-perform rule guarantees the slot is free before any contending feedback shows); (6) the matrix keys match before the plain-arrow handlers (a Ctrl+Left must not step the flat list — the pre-gate chord pattern of Ctrl+C/Ctrl+Z, the `_CHORD_MODS` set) and the R50 cancel hook sits at the very TOP of `_on_key` plus the pointer press/scroll handlers (motion untouched); (7) **two fixes en route**: the owner's grid-leave header bug (a leave whose pinned image is already on canvas fires no `_on_load_ok` — the grid header's selection-sourced title and directory-laden subtitle lingered until the next move; `_grid_leave` now re-asserts the displayed image's single-view header, case TestMatrixHeaderLeave), and a LATENT `_png_text_chunks` infinite loop the matrix tests exposed: the degenerate-iTXt `continue` skipped the chunk-walker's offset advance, so any malformed iTXt chunk (no flag/method bytes after the key) looped the parser forever — and extraction runs in main-thread idle callbacks, so the hang would have frozen the GUI; the walker now advances before skipping (§12.11), regression-tested with `extract_prompt` too. |
| 1.15 | **The grid view — the prompt × model lattice (new R52–R59 + new §5.17; §1, §2, §4.4, §4.5, §5.9, §5.14, §5.15, §9, §10, §11, §12.2/§12.3 amended; new §12.13; R39 amended; D39–D43 — *draft, not yet implemented*):** the spec owner's request after the rev-1.14 matrix navigation: "a thumbnail-style grid that is ordered by prompts and models... It needs to allow for multiple images in a cell (show a stack?) and cells without anything... And it cannot float, columns and rows have to be in a fixed grid. So we need to ensure we can scroll this if the window is too small." **Terminology (R52):** the linear view becomes the **thumbnail view**, the lattice the **grid view** (the owner: "For now, let's call them 'thumbnail view' and 'grid view'. (Yes, I know, both are a visual grid, but thumbnails really are just a linear list of thumbnails, whereas the matrix forms a grid based on the arrangement of the data itself.") — every user-facing string renames, keeping "matrix" out of the UI (R51). **Entry/leave/switch (R53):** `g` with the D27 leave model verbatim ("Yes, `g` uses the same enter/leave model as `t`"); `g`/`t` switch views directly ("`g`/`t` switch views directly, yes"); the entry selection on the displayed image's cell (non-member → the newest member's cell); entering while indexing PINS the displayed image and QUEUES the entry (the owner's correction of the implementer's resolve-at-completion reading: "I think the grid needs to open with the image that was shown at the time `g` was pressed. So pressing `g` pins the current image and live following stops, then the rest follows automatically."); a cancellation keeps the pin. **The lattice (R54):** fixed rows/columns, nothing floats or centres, two-axis free scroll (wheel vertical, `Shift+wheel` horizontal, touchpad direct, no snapping), rows = prompts × columns = models with `x` the session-persistent transpose ("I suggest `x` for that ('exchange' or symbolising 'cross'-switching sides), and a corresponding menu entry"), no axis labels ("Let's go without axis labels, the names are too long" — `i` identifies the position), empty cells darker/fainter with the implementer's dashed outline ("faint dashed outline: good suggestion, let's do that") and no icon. **Stacks (R55):** top image = the NEWEST with a count badge ("on top right corner, small number in a circular overlay" — the warm-amber `GRID_BADGE_COLOR`, the implementer's default judged on screen; ≥ 2 images only); the per-cell shown-state follow-newest | pinned: `b`/`B` (selection on the cell) cycles and pins ("Once user cycles away from the newest (`b`/`B`), refresh to the newest stops for that cell"), cycling to the newest does NOT un-pin ("still keep it pinned. `n` would begin auto-refreshing to newest again. (`n` is unused in the grid, we can re-use.)"), `Shift+N` resets every cell ("I like your suggestion of `Shift+N`, let's add that"), and a (re-)entry resets all cells to follow-newest except the ENTRY cell (pinned to the entry image — the owner's a)/b) combination: "grid shows the latest image on each stack" + "the image from the stack that the user last saw"). `Enter`/the click open the SHOWN image (a click cannot cycle). **Navigation (R56):** cell-by-cell along the VISUAL geometry, transposed with `x` ("The navigation keys follow the visual geometry (otherwise it gets very confusing)"); the selection may rest on empty cells; `Shift+cursor` = the nearest cell with an image ("so users can jump over long stretches of missing images"); `Home`/`End` = the visual row's ends, `Ctrl+Home`/`Ctrl+End` = the lattice's corners, PgUp/PgDn page rows. **The thumbnail view's amendments (R58):** `Home`/`End` move to the current ROW's start/end and `Ctrl+Home`/`Ctrl+End` adopt the whole-list semantics (the owner's word-processor convention: "Usually (e.g. word processor) they move to the start/end of a *line*, and `Ctrl+Home`/`Ctrl+End` move to the very beginning/end. In grid view, we should make them move to the start/end of the current **row** (both thumbnail and grid views), and `Ctrl+key` adopting the previous semantics"), and in the SINGLE-image views the chords are identical to `Home`/`End` (R59: "`Ctrl-Home`/`Ctrl-End` are identical to `Home`/`End` in single image view; they also navigate to the start/end of the list"). **The `i` position overlay (R57):** the coordinate line + the model name + the row's prompt text at a smaller presentation ("I would make the font smaller here as the prompt text can be quite large and will overlay a lot of tiles"). §11 cases 79–85 new. Decisions D39 (the two views), D40 (the stack model), D41 (the lattice), D42 (navigation), D43 (the `i` overlay + the queued entry). Behaviour change: rev 1.15 ↔ `riview` 1.15.0. **Implemented as `riview` 1.15.0** (596 headless tests + a real-display Xvfb probe — the lattice driven through entry/navigation/stack/transpose/overlay/accept/re-enter/Esc, a full stderr scan clean): implementation notes — (1) the lattice is a SECOND windowed Gtk.Fixed (`_lattice_fixed`, the thumbnail view's proven container — clipped overlay, bounded minimum) as a MUTUALLY EXCLUSIVE display face sharing the tile size, the session tile cache, the decode generation family and the canvas poll (one poll source serves both faces); the widget-maker seams follow the thumbnail view's pattern (`_lattice_make_child`/`_lattice_make_badge`/`_badge_texture` are all stubbed in the fake-window harness — real GTK widget construction needs gtk_init and SEGFAULTS headless: the rev-1.15 finding is that ONLY the proven Box/Picture family is safe, a `Gtk.Label` and a `Gtk.DrawingArea` both segfault without a display, and the count badge is therefore a `Gdk.Texture` rendered with PangoCairo ONCE per count (a display-independent cairo image surface — verified working headless UP TO the texture creation, which needs the GSK renderer — hence the `_badge_texture` seam, the `_grid_texture` precedent) shown in a Gtk.Picture; (2) the badge is a SEPARATE child widget at the cell's top-right corner (in the reconcile pool, identity `(cell, "badge", tile)`) — a second Gtk.Picture INSIDE the same Box segfaulted headless; (3) the shown-state map is `{cell: pinned_path}` with ABSENCE = follow-newest; the re-entry rule resets it and pins the ENTRY cell (matched by path); a pinned path that leaves its cell falls back to follow-newest; (4) the scroll is a direct two-axis pixel offset (no animation in v1 — the spec promises none; the wheel notch fraction is GRID_WHEEL_FRACTION, the touchpad deltas direct); (5) `lattice_cell_at` returns the (prompt, model) pair in BOTH orientations (the transposed branch was reversed in the first draft — caught by case 79's axes test); (6) `g`'s queued entry reuses the R50 queue state (`("gview",)`) and the same cancel-then-perform hook; the pin STAYS on cancellation (the `g` already happened); (7) the thumbnail view gained the R58 row-Home/End (`_grid_row_end`) and the Ctrl flat ends; the single-image views gained the R59 Ctrl aliases; the R52 renames touched HELP_TEXT (21 lines), GRID_HELP_TEXT (the row Home/End lines + the g switch) and the NEW LATTICE_HELP_TEXT; the menus renamed (`show thumbnail view`, `show grid view`, `leave thumbnail view`) and the grid view's menu joined (§5.15); (8) the real-display probe (tests/lattice_layout_probe.py) drives the full interaction under Xvfb (the broadway backend segfaults at window construction on this box NOW — the old grid probe crashes there too, an environment change since rev 1.13; the Xvfb route is the working one) — the stderr scan is clean except the probe harness's own known `New application windows must be added after startup` critical (the pre-app window construction, the pre-existing probe pattern). **Post-implementation fixes (the owner's manual-testing finds, same version):** (a) **the badge vanished when `b` cycled a stack** — a rebuilt tile child is `put` after an earlier badge child and GTK4's Fixed stacks by insertion order, so the new tile covered the badge; the badges are now reconciled in a SECOND pass with remove+re-put (always stacked on top); (b) **fresh-`g` tiles never loaded** (`g` right after startup left the visible cells in the pending-grey placeholder forever): the decode result's lattice branch called `_lattice_refresh`, whose reconcile REUSED the child (its lid had not moved) without repainting — the decoded texture never reached the widget; the branch now repaints the matched child explicitly (and the reconcile lid is VERSION-KEYED, so a rewritten file re-decodes instead of keeping a stale thumbnail — the same property the thumbnail view's tile4 lid has). Verified with a real-display probe of the owner's exact scenario (`g` immediately after start: every visible tile loaded, grey=0). **Post-implementation fixes, round 2 (the owner's manual-testing finds, same version):** (c) **a left click on a lattice tile did nothing** — the click dispatch branched only on the thumbnail view's flag, so the press fell through to the R19 double-click detector; `_on_canvas_click` now branches on the lattice FIRST, and the click mirrors the rev-1.13 mechanism EXACTLY (select + the pin moves to the shown image + the leave DEFERRED to the release — one idle tick after it, the 300 ms fallback covering a lost release, the fast-second-press absorption), because tearing the widget tree down during the press breaks GTK's active-state accounting the same way it did in the thumbnail view; (d) **a right click on a tile raised `TypeError: list indices must be integers, not float`** — the gesture coordinates are FLOATS and the lattice's cell math floor-divided them un-int()ed (`_lattice_click`/`_lattice_click_select` fixed; the keyboard paths were always integer); (e) **the selection outline was cropped on the leftmost/topmost cells** — the lattice's offset clamped at [0, max] with no allowance for the outline that paints OUTSIDE the cell; the offset's legal range is now the thumbnail view's ±`GRID_OUTLINE_PX` overscroll band on all four sides (the clamp, the keyboard ensure and the centring alike, and the wheel clamps to the same band). **Post-implementation fixes, round 3 (the owner's finds, same version):** (f) **the `i` overlay did not follow the selection** — the text was built once at the toggle; `_lattice_refresh` now re-applies it on every refresh while visible (the R33 update-on-swap pattern); (g) **the font was too small** — the first draft rendered ~0.8 em; the overlay has its OWN complete styling at **1.6 em** (the owner: "maybe start with twice of what you have now"), no longer stacked on `.riview-info`; (h) **no wrap/width** — the wrap and the elision budgets of the spec were never wired: the label now word-wraps and NARROWS TO ITS CONTENT via `set_max_width_chars` at 60 % of the canvas (the owner: "the i overlay should narrow to something that fits (and word-wrap the prompt)"), the height budget elides at 40 % (the R33 binary search measured against the LATTICE label's own 1.6 em styling — the R33 pattern), and the position moved to the R33's 22 %-up bottom edge; (i) **`x` lost the selection** — the transpose kept the (col, row) TUPLE while the axes flipped, landing the selection on a different cell; the selected CELL is now mapped to its transposed position (the owner: "`x` should not only transpose the grid, but also transpose the current selection, otherwise I loose my position"); (j) **the menu/key information equivalence verified on the real display** — both dispatch the same `_lattice_info_toggle`, the same text, both follow the selection (the probe: the menu-shown overlay updates on navigation and the key dismisses it — R42's exact-key-path rule holds). **Post-implementation addendum (the owner's observation, same version):** the THUMBNAIL view's decode demand is upgraded from the rev-1.12 row-band heuristic (`|row − selection_row|`) to the grid view's radial order — the 2D Manhattan distance from the selection's cell — so both views paint OUTWARDS from the selection alike ("it is beautiful how the grid starts painting the thumbnails around the selected position and moves outwards from there. Why isn't the thumbnails view also painting in that order?"); the row band is retired (the §12.5/§12.3 phrasing updated; the rev-1.12 history row keeps its original wording). **Post-implementation refinement (the owner, same version):** the whole-lattice CENTRING — "If the window is larger than what is required for the grid, wouldn't it be nicer to centre the grid? Imagine a fullscreen window and 4 model columns are stuck to the very left of the display" — the leftover viewport space pads equally per axis (R54's `self._lattice_pad`; a scrolling axis pads zero automatically); the internal column/row positions are untouched (the original fixed-grid requirement stands — only the BLOCK's placement is padded); the row band is retired (the §12.5/§12.3 phrasing updated; the rev-1.12 history row keeps its original wording). **Post-implementation refinement (the owner, same version):** the whole-lattice CENTRING — "If the window is larger than what is required for the grid, wouldn't it be nicer to centre the grid? Imagine a fullscreen window and 4 model columns are stuck to the very left of the display" — the leftover viewport space pads equally per axis (R54's `self._lattice_pad`; a scrolling axis pads zero automatically); the internal column/row positions are untouched (the original fixed-grid requirement stands — only the BLOCK's placement is padded); the click/cell math subtracts the pad. **The auto-cycle real-display probe verified** (the sweep advancing a 6-image stack — the displayed tile moving to the next mtime image and wrapping; `p` reverting to the state image (the newest) with the cycle map emptied and the `pause` overlay; `c` re-arming with `cycle on`). **Post-implementation fixes, round 4 (the owner's finds, same version):** (k) **the grid view's menu emitted the single-image menu's `info` action** — `_menu_dispatch("info")` toggles the R33 SINGLE-IMAGE overlay, so the menu's `show cell information` showed a DIFFERENT overlay than the key `i` (doing both stacked TWO overlays — the owner's report); the emitted action is now `cellinfo`, dispatched to the same `_lattice_info_toggle` the key uses (the R42 exact-key-path rule), and the test now takes the action from the menu's own emitted items (the hand-typed action had masked the bug); (l) **`x` now CENTRES the selected cell** after the orientation flip (the owner: the flip is disorienting — the selected cell re-anchors the eye; verified on the real display: the cell kept, the position mapped, the offset re-anchored). **Post-implementation fix (the owner's consistency find, same version): the preview PiP now works in the GRID VIEW** — "the preview PiP does not show on the grid. But it exists in thumbnail view. I think it should be everywhere for consistency." THREE defects, in order of discovery: (a) `_toggle_preview` branched on the THUMBNAIL flag only, so `v` inside the grid view toggled the SINGLE-VIEW slot instead of the shared session status; (b) the grid view's menu lacked the preview item entirely; and (c) — the VISUAL root cause, found only with a real-display screenshot probe (the headless fake has no overlay stacking and cannot see it): the lattice container was added to the Gtk.Overlay AFTER the PiP frame, and the lattice is an OPAQUE black surface — it rendered ON TOP and hid the PiP completely. The lattice is now added BEFORE the PiP frame (the thumbnail container's own layer position), `v` toggles the shared session status in BOTH display faces (the lattice menu gains `show preview`/`hide preview`), and the verification is PIXEL-level: a red preview fixture screenshot-checked in the PiP region over the black lattice (450 red samples — the PiP visible over the cells; the owner confirmed on their live pipeline: "the grid now shows the preview. I just had to `v` to turn it on"). **Rev-1.15 total: 610 headless tests + the real-display probes.** |
| 1.16 | **The grid auto-cycle (new R60/R61; §1, §2, §4.4, §5.9, §5.17, §10, §11, §12.3 amended; §12.13 extended; D44 — *draft, not yet implemented*):** the spec owner's playful request: "I am wondering if stacks of images should cycle automatically (on a timer)... should cells start to cycle when the user isn't navigating, but as soon as the user navigates to a cell, it shows whatever the image would be if there was no autocycling. That is, the actual internal state of the grid does not change, it's just a visual cycling that starts if that cell has not been selected for a while." **The grid slideshow** is the grid view's AMBIENT behaviour: every stack cycles through its images on a per-cell random schedule, purely as a RENDER-TIME overlay — the shown-state (follow-newest | pinned, R55) is never touched by it, and what `Enter` opens is always the state image, never the slideshow's transient display (the owner's ratified consequence). **The master switch (R60):** `c`/`space` START the slideshow for the whole grid, `p` STOPS it — session-PERSISTENT (the owner: "let's make the switch session-persisted. Maybe some users don't like the cycling and `p` it once and expect it to remain paused"), default ON at launch; `p` REVERTS every cell to its state image (the mid-cycle visuals discarded — the owner's "reverts the whole grid to current behaviour"; pausing never mutates state — NOT pause-and-pin); the effective toggles show the R30 overlay `cycle on` / `pause` (no time information — the owner's wording); the no-ops are silent (`p` when off, `c`/`space` when on). **The per-cell cycling (R61):** a cell CYCLES when it is a stack (≥ 2 images), the slideshow is ON, and ≥ `LATTICE_CYCLE_GRACE_S` (5 s — the owner: "maybe we should make it 10s in that case, but I am sure that will be one single constant") have passed since the last TOUCH on that cell — the selected cell cycles TOO (the owner explicitly rejected the selected-cells-never-cycle rule: "You need to keep acting via keys `b`, `i`, or right mouse click for the timer to reset"). TOUCHES: the selection ARRIVING (any navigation to the cell), `b`/`B`, `i`, a right-click select, and `n`/`Shift+N` (the implementer's addition — they act on cells); NOT touches: scrolling ("scrolling does not stop the slideshow" — confirmed) and passive renewals. A touch clears the cell's visual cycle position (the state image shows for the grace) and re-rolls the schedule; the advances then run at **uniform(`LATTICE_CYCLE_MIN_S`, `LATTICE_CYCLE_MAX_S`) = uniform(5, 10) s** each (the owner: "the cells will cycle at random intervals between 5-10 seconds"), sequentially through the cell's mtime list, WRAPPING; a new image **joins the rotation at the end** ("very similar to cycle mode in single image mode"). The cycle is RENDER-ONLY: a visual position map disjoint from the shown-state; the badge stays; `i` shows the cell's identity (unaffected). §11 cases 86–89 new. Decision D44. Behaviour change: rev 1.16 ↔ `riview` 1.16.0. **Implemented as `riview` 1.16.0** (615 headless tests + a real-display Xvfb probe — the sweep advancing a 6-image stack and wrapping, `p` reverting to the state image with the `pause` overlay, `c` re-arming with `cycle on`): implementation notes — (1) the slideshow state is THREE session-lifetime pieces (the switch `_lattice_slideshow` default ON; the RENDER-ONLY cycle map `{cell: (index, next_at)}`; the per-cell touch times, defaulting to the ENTRY time — "the whole grid's grace clock starts here") — all reset per grid entry EXCEPT the switch (the session persistence, D44); (2) the sweep is one shared `CYCLE_CHECK_MS` timer armed at entry and self-terminating on leave, guarding on the switch and advancing due cells (≥ grace since the touch) at uniform(MIN, MAX) re-rolls — the headless tests drive `_lattice_sweep()` directly with backdated touch/cycle clocks (the R41 animator-clock pattern); (3) the render override is ONE branch in the lattice refresh's display-path computation (`_lattice_cycle.get(cell)` wins over `lattice_shown_path`) — the shown-state and `Enter`'s target are untouched (the purity, case 88); (4) the touch set is wired through `_lattice_touch_cell` at every interaction point (the moves' departure+arrival, home/page, b/B, n/Shift+N — `Shift+N` touching every cell, i, right-click select, the transpose); (5) the method `_lattice_cycle` was RENAMED `_lattice_cycle_step` — the new cycle-position DICT took the old name (the AttributeError the first test run caught); (6) the R60 keys joined the lattice dispatch (`c`/`space` start, `p` stops, space the R31 toggle form, the no-ops silent) and LATTICE_HELP_TEXT gained the two slideshow lines. **Post-implementation fix (the owner's find, same version): the cycled-in images showed as the grey pending placeholder** — "after 5s the grid becomes blank and the images randomly cycle and sometimes cycle back to blank"; the root cause was NOT z-order (the screenshot probe cleared it) but the decode demand: `_lattice_request_visible` decoded each visible cell's STATE image only, so a rotation advance landed on an undecoded tile (grey), which loaded, then the next advance hit another undecoded one. The demand now covers the DISPLAYED image (the cycle override included) PLUS the rotation's next image (a one-image lookahead), so an advance always lands on an already-decoded tile — verified with a real-display probe driving six consecutive advances: every displayed tile painted (`painted=True`), the session cache filling to the cell's full image count. **Post-implementation fixes, round 4 (the owner's finds, same version):** (k) **the grid view's menu emitted the single-image menu's `info` action** — `_menu_dispatch("info")` toggles the R33 SINGLE-IMAGE overlay, so the menu's `show cell information` showed a DIFFERENT overlay than the key `i` (doing both stacked TWO overlays — the owner's report); the emitted action is now `cellinfo`, dispatched to the same `_lattice_info_toggle` the key uses (the R42 exact-key-path rule), and the test now takes the action from the menu's own emitted items (the hand-typed action had masked the bug); (l) **`x` now CENTRES the selected cell** after the orientation flip (the owner: the flip is disorienting — the selected cell re-anchors the eye; verified on the real display: the cell kept, the position mapped, the offset re-anchored). |
| 1.16.1 | **Grid-view refinements from the owner's first live session with the slideshow (R47/R55/R61/R54/R43 amended; new R62/R63; D25/D44 amended; D45 — *draft, not yet implemented*):** the owner's test setup: a full `vary | rigen` run — many 2-image cells cycling (`echo "an excited {boy|girl} jumps over a {ball|creek}" | vary | rigen --count 2 …`). **(1) The two-phase cycle timing (R61 amended):** the owner's find: "After opening the grid initially I see the latest image in each cell, then when the cycling starts all images jump at the same time (I guess to the oldest image of each cell). I would rather have the cycling start 'slowly' (random intervals before the first switch on each cell)." — the rev-1.16 sweep fired every cell's FIRST advance exactly at the grace expiry (one shared anchor: the grid-entry time), simultaneously grid-wide, each jumping to the oldest (the state's index + 1 wraps to 0 from the newest). The new timing keeps `LATTICE_CYCLE_GRACE_S` with a SHARPENED meaning — the minimum pause of visible cycling after a user action, independent of the rotation rhythm — and phases it: the FIRST visible change after a touch (or grid entry, or `c` turning the slideshow on) = touch + GRACE + uniform(MIN, MAX) → **10–15 s**; the SUBSEQUENT changes = previous + uniform(MIN, MAX) → **5–10 s apart** (the owner: "after user action it takes longer before visible cycling than between image changes once cycling is active. So, first start of a visible image change after user action no earlier than 10s, but subsequent image changes could happen as early as 5s"). The grace re-arms on EVERY touch. Implementation catch ratified by the owner: an armed-but-not-yet-fired cell stores **NO index** — only its due time — and keeps rendering its state image (the live follow-newest renewal preserved); the index resolves from the state image at the moment of firing (storing an index at arm time would freeze the display on a stale image when a new one lands mid-arm — breaking the R55 renewal for up to 15 s after every touch). **(2) The `b`/`B` reversal (R47/R55 amended, both views):** the owner: "Since we normally start at the newest image, it is awkward to have to press `Shift+B` to show other images in a cell. I think I want to reverse `b` and `B`, making `b` move to older images and `B` to newer ones." — everywhere the keys step within an image list (the single-image views' batch step AND the grid view's stack step), `b` = older, `B` = newer; the single-view help line flips ("previous / next batch image"); the identical-actions rule. **(3) Pointer-drag panning (new R62, both views):** the owner: "How easy would it be to allow dragging the whole lattice with the mouse? At the moment you can scroll up/down and shift-scroll left/right but instinctively I also tried click-dragging the canvas." A left press-hold-drag (movement ≥ `GRID_DRAG_THRESHOLD_PX` = 6 px — the owner: "let's try 6px, I'll test once it's implemented") pans the view 1:1 with the pointer (the lattice on both axes, the thumbnail view vertically), clamped to the same overscroll band as the wheel; the press keeps its select semantics; the release after a drag does NOTHING (no open, no leave — the owner confirmed); a release without significant movement keeps today's click semantics; the cursor shows `grab` on the canvas / `grabbing` while dragging (the owner: "yes, add cursor feedback"); a fast second press after a drag is a fresh ordinary click; no inertia in this release; the sweep keeps cycling throughout (render-only). **(4) The instant tile-size feedback (new R63, D25 amended):** the owner: "when pressing `z`/`Z` or using `Ctrl+wheel` in the grid, it takes up to a second or two before anything visibly changes. I don't know whether decoding takes a long time, or what's happening in the background, but we need to show a visible change (feedback) more instantly… Maybe use gray placeholder tiles in the new size." Diagnosis (code-level, two defects): (a) the grid view's `z` dispatched the THUMBNAIL view's `_grid_resize`, whose `_grid_refresh` early-returns in the grid view — no relayout, no decode requests; the visible change waited for the next unrelated refresh (with the slideshow running, the next sweep advance — hence "a second or two"); (b) even on the instant path (Ctrl+wheel) the single decode worker first ground through up to `GRID_DECODE_BACKLOG` stale-generation FIFO requests (fully decoded, then discarded at the pump) before starting the new-size batch. Fixes: ONE resize entry point dispatching per active view (`z`/`Shift+Z`/Ctrl+wheel in the grid view re-layout INSTANTLY — the visible tiles render at the new size immediately, the pending-grey placeholder where undecoded, exactly the owner's suggestion); `Decoder.cancel(gen)` drains the superseded requests from the FIFO at every generation advance (resizes AND leaves); the ladder CLAMPS at both ends in every view (the owner: "Q4a) clamp everywhere" — the wrap is retired from `z`/`Shift+Z`, D25 amended); `z` in the grid view CENTRES the selection (matching the thumbnail view's `z`); Ctrl+wheel untouched (ensure-visible, no centring — the owner: "Q4b) Let's leave the `Ctrl+wheel` implementation as it is today (no centering). I am confident it can be added later easily. I need to test the behaviour."). §11 cases 90–93 new. Decision D45. Behaviour change: rev 1.16.1 ↔ `riview` 1.16.1. **Implemented as `riview` 1.16.1** (633 headless tests + real-display Xvfb probes — `z` re-laying out in 2 ms, the drag panning 1:1 with no open on the release, the 450 ms hold not opening mid-press, the small-move click intact, the stderr scan clean): implementation notes — (1) the sweep's ARM/FIRE split: the `entry is None` branch arms (`(None, touched + GRACE + uniform)` — no index, the state image keeps showing), the due branch fires (an armed entry resolves the index from the LIVE state image; a fired one continues the ROTATION from its stored index — the implementer's first draft resolved both from the state, which froze the rotation; caught by the rotation-continues test); (2) `c` re-starting the slideshow touches EVERY cell (the arm anchor = now — a stale touch anchor would fire overdue cells immediately); (3) ANY `b`/`B` press on a cell is a touch — even a clamped one at the cell's edge (the touch moved BEFORE the clamp return); (4) the drag state is ONE tuple (`_drag_press` = press point, last motion point, dragged) shared by both views, riding the existing GestureClick + EventControllerMotion pair; the drag start DEFUSES the press's deferred click-leave (both views, the 300 ms fallbacks included — they would otherwise fire the leave MID-DRAG); the pan is the offset opposite the pointer, clamped by the refreshes to the overscroll band; the cursor is a tracked transition helper (`_drag_cursor_set` — only real changes hit the widget) reset by both leave paths; (5) the resize unification: `_grid_resize` clamps via `grid_zoom_step` (a step at an end is a silent no-op) and branches per active view (the lattice: `_lattice_refresh(center=True)`); `Decoder.cancel(gen)` drains the FIFO of the grid family's superseded requests inside `_grid_gen_advance` (resizes AND leaves; the request tuples carry the generation; the WAKE sentinels and the other families are preserved) — Decoder is nested inside `_gui_classes()` (unreachable for a direct headless test), so the logic is verified through the fake decoder's identical filter plus the probe; (6) the earlier rev-1.16 decode-demand test (TestLatticeDemandCycle) had been appended AFTER the `unittest.main()` guard by mistake and never ran — moved into place during this revision (the process slip flagged to the owner); its fixture also lacked the metadata chunk (an empty matrix) — rebuilt with the proper `_png` helper. **Post-implementation fixes (the owner's live-testing finds, same version):** (a) the second drag attempt OPENED THE IMAGE MID-PRESS — the click-leave's 300 ms lost-release fallback fired during a slow drag start; the fallback now waits while the press state lives (a hold is not a lost release), a lost release is recovered by the stale-pending self-heal (a press with the leave pending but not in flight = the lost-release signature → the stale state drops, a fresh click proceeds) and by the motion handler's button-state check (the drag phase); (b) the pointer was an arrow DURING the drag and only turned into the hand after the release — GTK keeps the press-time cursor during an implicit grab, so the cursor is now a HOVER-model affordance (`grab` from the view's entry — the hand is present before the press; `grabbing` still attempted at the drag start; the default restored on leave) — the persistent hand while the view is active is the intended pannable-canvas affordance. Verified with a 450 ms-hold probe: no open mid-press, the drag works, the click still opens. **Post-implementation fix, round 2 (the owner's live-testing find, same version): the cursor sequence was BACKWARDS** — the entry-time hand rendered but the drag showed the arrow (the implicit grab re-resolves the cursor from the grab widget's own setting; the window's is not consulted — the hover hand vanished the moment the button went down). The cursor now acts ONLY around the interaction and applies on TWO layers at every transition — the widget level plus DIRECTLY on the GdkSurface (`Gdk.Surface.set_cursor`, what GDK renders, landing after the grab's reset): the default arrow until the press, `grab` from the press, `grabbing` from the drag start, the default back on the release — no idle hand. **Post-implementation fix, round 3 (the owner's live-testing find, same version): the cursor stuck as the hand after releasing on an EMPTY cell** — an empty-cell press correctly arms nothing (nothing to open), so the release's cursor reset (which lived on the drag path and inside the leave) never ran; every non-drag release now returns the default cursor unconditionally. 634 headless tests. |
| 1.17 | **The grid dimension arrangement & the hold (new R64/R65; §1, §2, §4.4, §5.15, §5.17, §9, §11, §12.13 amended; D46 — *draft, not yet implemented*):** the spec owner's proposal: "I would like to add the ability of choosing different assignment to the axes... Basically I should be able to choose which of the three parameters should be the 'fixed' one, and for a held 'fixed' value, the grid spans for the other two parameters." **The arrangement (R64):** every member image has THREE coordinates — the prompt, the model, its within-cell index — and the grid view assigns them the roles two axes + stack dimension; `d`/`Shift+D` rotate the stack dimension images → models → prompts (`Shift+D` backwards, WRAPPING — the owner's rationale: "The dimension axis does not have a beginning or end; it's just three dimensions. The stepping has a beginning and an end on that axis, just like zoom has (there's a smallest zoom level and a largest zoom level) -- that's why they clamp"), `x` still swaps the two spanned axes — six orientations. Under stack = model the lattice is prompt × image-index (a cell `(P, k)` holds each model's k-th image for P, first-appearance order, honest holes); stack = prompt symmetrically; all the stack machinery (`b`/`B`, the badge, `n`/`Shift+N`, the R61 slideshow, follow-newest) is dimension-agnostic. "Older/newer" = the first-appearance axis order everywhere (never alphabetical — alphabetical order mutates as values arrive and would shift existing cells, violating R54's append rule). On a switch: per-cell shown-states, touches, cycle positions and the hold RESET; the selection SURVIVES via the `(prompt, model, k)` triple (an empty-cell selection has no triple and keeps its visual position); the selected cell re-centres; session-persistent. **The sticky axis coordinates (R54 amended):** the owner's implementation proposal — "what if deletions never remove an axis coordinate, but would just set the cells to empty. The coordinate would still exist, so keeping an index would be enough. Additions go to the end, that creates just new index values but does not reshuffle. The empty index only gets removed on a fresh grid rebuild, so it has to be left and re-entered" — ratified with both consequences (deletions never shift the grid within a session — the never-reflow guarantee extends to deletions; a deleted-then-regenerated coordinate refills its old position) and the accepted ghost inflation in the single view's coordinate counts; the image axis stays positional (the recorded asymmetry). **The hold (R65):** `Ctrl+S` syncs every cell to the selected cell's shown coordinate without stepping (the owner's first idea `h` is the help key — "Ah yes, `h` is taken!"); `s`/`S` **sync cells to older / newer** — step the held coordinate along the held axis (clamped, the `Left`/`Right` convention) and ENGAGE the hold from an unheld grid; holes are honest empty slots; an arrival at the held coordinate pops in live; `Enter` opens WHAT YOU SEE (the R61 amendment); the slideshow stops silently on engage, `c`/`space` restart-and-release, `p` a silent no-op while held; release also via `Shift+N`/`b`/`B` (release-and-step from the shown image, landing pinned — continuity)/`n`/`d`/grid re-entry; the hold NEVER auto-releases (the owner: "The held coordinate would still exist, but the grid would show as completely empty (for that coordinate)") and is transient — the ratified asymmetry with the session-persistent arrangement. **Follow-newest clarified (R55 amended):** the owner: "there is no 'follow' (it would move the selection). That is, there is only one interpretation of 'follow newest' that holds on a grid: if the selected cell gets a new member onto its stack, then that new stack member becomes the selected one and is shown. Otherwise new images are just added onto the grid to wherever they fall" — the selection never moves by an arrival; the selected FOLLOWING cell tracks its stack's new member; a PINNED selected cell keeps its pin. The `i` overlay shows all three coordinates per the arrangement (R57 amended). Wording (D38-safe): `arrange by images / models / prompts`, `sync cells (hold)`, `sync cells to older / newer`. §11 cases 94–97 new. Decision D46. Behaviour change: rev 1.17 ↔ `riview` 1.17.0. **Implemented as `riview` 1.17.0** (665 headless tests + a real-display Xvfb probe — `tests/lattice_arrangement_probe.py`: the triple mapping through the orientations, the grid-wide sync, the clamped steps, the sticky deletion column, the prune at re-entry, the navigation toast and the slide): implementation notes — (1) the lattice mapping generalizes around ONE arrangement scalar beside the transpose boolean (`LATTICE_ARRANGEMENTS` = image/model/prompt); the CELL KEY is the value pair (y-axis value, x-axis value) of the NON-transposed layout — (prompt, model) / (prompt, k) / (k, model) — transpose-invariant, so `lattice_cell_at`'s formula is unchanged and every map keyed by cells (shown, touch, cycle) keeps working; `lattice_axes`/`lattice_pos`/`lattice_cell_at` take `arr` (the defaults keep every pre-1.17 caller); the new pure helpers: `lattice_members` (the per-arrangement member derivation), `lattice_stacks` (the non-empty stacks — the sweep's and the entry fallback's iteration source), `lattice_triple_of`/`lattice_cell_for_triple`/`lattice_pos_for_triple` (the selection survival), `lattice_held_member`/`lattice_coord_of` (the hold's absolute-coordinate render and engagement anchor), and `lattice_stack_len` (the hold's stepping range); (2) the first draft CONFLATED the hold's stepping range with the image-index axis extent — under stack = model the k axis is the greatest within-cell list length while the hold steps the MODELS axis — the unit tests caught it (the axis extents split into `lattice_stack_len(matrix, "image")` for the k axis vs `lattice_stack_len(matrix, arr)` for the hold); (3) the render path is ONE helper `_lattice_display_path` (hold > slideshow cycle > state) and the OPEN path another `_lattice_open_path` (hold > state — never the slideshow's transient, the R61 purity; the first draft routed Enter through the display path and the purity test caught it); (4) the hold is ONE scalar (`_lattice_held`, the axis index, transient): engagement anchors on the SELECTED cell's rendered member's stack coordinate (so syncing to a mid-cycle transient is coherent — the engagement then stops the slideshow, the selected cell keeps showing that image); the release paths wired into `b`/`B` (release + step-from-shown — a clamped release still repaints), `n`/`Shift+N`, `c`/`space` (restart+release), `d` (the switch reset), entry/teardown; `p` under the hold falls out as a silent no-op (the slideshow is already off); (5) the sticky axes: `MatrixState._rebuild` merges the extend-only axis memory (a coordinate whose images vanish keeps its position; a regenerated one refills it), `prune_axes()` at the grid (re-)entry; the single view's matrix moves untouched (the hole-skipping already covers emptied coordinates); (6) the `i` overlay and the header derive the coordinate line from the CELL per arrangement — the rev-1.15 header used the raw (col, row) and SWAPPED model/prompt under the transpose (a latent defect the rewrite fixed); (7) the menu: `arrange`/`hold`/`holdolder`/`holdnewer` dispatched through the exact key paths; `hold` hidden while held (A1); the ratified single-row `sync cells to older / newer` menu entry is SPLIT into the two dispatchable directions (a menu item dispatches ONE key — the combined label was ambiguous to dispatch; the vocabulary is preserved). **Post-implementation fix (the owner's find, same version):** `d`-ing with a mid-grid cell selected showed the LANDED STACK'S TOP instead of the image the user was looking at (their sequence: `g`, `Left` to model 9 of 10, `d` — the landed cell (prompt, k=0) holds all ten models' k=0 images and the plain reset showed the LAST model's — "it's showing the top of the stack which is the image for model 10. I would have expected the image for model 9 to show"). Root cause: the switch reset was implemented as a PLAIN reset, but the cited grid-re-entry precedent INCLUDES the entry-cell pin. The fix: the switch pins the SELECTED cell to the triple's image ("when `d`ing, I would assume that the exact combination holds, so it should either show the correct image, or if that one does not exist, it should at least show an empty cell") — every other cell still resets to follow-newest; the pinned image is always a member of the landed cell (the triple came from it), so the correct image always shows (the empty-cell fallback cannot arise for a member cell — an EMPTY selection has no triple and keeps its visual position, the ratified rule). The identity is STICKY through consecutive `d` presses (each switch re-derives the triple from the pinned image). **The anchor decision (detail assumption A-r64-1, owner to ratify):** the triple derives from the STATE image (the open path), NOT the rendered one — a mid-cycle slideshow transient is decorative (R61) and dies with the switch's cycle-map reset; anchoring on the rendered image would promote a random rotation image into a pin (the purity the owner rejected for `p`). `d` under a cycling cell thus behaves like a touch: the cell snaps to its state image and THAT combination carries. Verified on the owner's real directory (`SD6-20261222`: g → Left to model 9 → `d` shows model 9's image; `d`³ through the wrap holds it) with the real-display probe. **Amended (the owner's ruling, same version):** `d` no longer blanket-resets — the shown map REMAPS (the pins follow their images' triples; the selected cell's pin applied last) and an ENGAGED hold CARRIES (the held coordinate re-anchors along the new stack dimension — the owner: "on `d` it should not automatically reset to follow-newest... ensure all cells stay at the pinned stack location if it's already in `Ctrl-S` state (every cell pinned)"); `d`³ while holding rotates the comparison plane around one image; `d` is thereby REMOVED from the R65 release paths; a hole anchor releases the hold (A-r64-2). Implementation note: the anchor is the RENDERED image under the hold (the held member) and the STATE image otherwise (A-r64-1). **The wayfinding toast (R66, the owner's request):** a TOP-center transient — the ORGANIZATION text ('rows x columns x stacks', the owner's notation; the third slot's word `image`) after `d`/`x`, the POSITION text (the coordinate line in the ORGANIZATION order — the owner's alignment ruling, applied to the toast, the `i` overlay AND the header's empty-cell line via one shared builder) on selection changes, `s`/`S` and `b`/`B`; 3 s auto-dismissal, last-wins, suppressed while `i` is open except the organization toast, NO toast on `g` entry (the owner's rulings); §11 cases 98–99, decision D47. **Amended (the owner's rulings):** ONE toast — the organization text RETIRED; `d`/`x` show the coordinate line at the mapped selection (the order conveys the axes, the line primes the position); the toast fires on HOLES and on grid entry (the no-entry ruling reversed). |

---

# Part I — Specification

## 1. Purpose

`riview` is a small GUI utility that **watches a directory** and **always displays the newest
image file in it**. When a newer image file appears — or the currently displayed file is updated
in place — the display **updates automatically**, with no user interaction.

Primary use case: live preview of a running generation pipeline. While `lemond`/`rigen` writes
images into an output directory, `riview` shows each finished image as soon as the file is
complete:

```
cd rigen-generation && riview out
```

Since rev 0.8 the target can also be a **single image file** (file target,
R21: the containing directory is watched in full and the view starts in
manual mode pinned to that file), and `riview --install-desktop` adds a per-user desktop entry and
icon so the app can be launched from the app menu or via the file manager's
"Open with" on a folder or an image (R20).

Since rev 1.1 the user can also **walk through the directory's images**: `Left`/`Right`
step one image toward the older/newer end and `n` jumps back to the newest (manual
navigation, R23); the default display remains the newest settled image.

Since rev 1.2 the initial window **fits the image**: on the first displayed
load the window is resized once so the canvas matches the image's aspect ratio
(`--fit ratio`, the default) or exact size (`--fit exact`), and `r` re-fits on
demand (R24, §5.6).

Since rev 1.6 `riview` can also run as a **slide show**: `c` starts **cycle
mode**, which presents the directory's settled images one after another toward
the newer end every *cycle time* (default 9 s, `--cycle-time`; `Up`/`Down`
adjust it live), wrapping around at the newest image (R27/R28). `--cycle`
starts in cycle mode at launch, beginning at the **oldest** image (R29).

Since rev 1.7, the mode-changing keypresses give brief on-canvas feedback —
a 1 s pale-yellow overlay on a semi-transparent gray shade, centered
horizontally about 10% up from the bottom of the canvas (`cycle on: {N}s` /
`pause` / `newest live image` / `cycle: {N}s`) — in windowed and full-screen
modes alike: in full screen the header is hidden (R16), and in windowed mode
the header keeps its persistent status while the overlay is the transient
confirmation (`space` shows the text of its dispatched action, R31; R30,
§5.8).

Since rev 1.10 the `Delete` key also **manages images**: it moves the displayed image
into a hidden `.trash` subfolder of the watched directory (R36), and `Ctrl+Z`
**restores the last deleted image** — pinned in manual mode (R37).

Since rev 1.11 riview runs in **preview mode by default**, complementing the
`rigen --direct-sd --preview` workflow: preview files (`*.preview.<ext>`) are **not**
shown as the main image any more — the newest settled one appears as a
**picture-in-picture thumbnail** overlaying the currently displayed image (growing
and shrinking with the window; `v` toggles it), and the main display switches to the
finished image only once the generation has finished and the new image has settled
(R38/§5.13). `--no-preview` restores the pre-1.11 behaviour: preview files are
ordinary candidates, shown in the main window.

Since rev 1.12 the user can also **browse the directory as a thumbnail grid**:
`t` toggles a grid of thumbnails (one per settled image, oldest at the top
left, newest at the end) over the black canvas; the cursor keys move a
selection, `Enter` displays the selected image (pinned, manual mode), and
`t`/`Esc` leave the grid again — showing whichever image was pinned before
entering (R39, §5.14). `--grid` starts directly in grid view (R40); `z`/
`Shift+Z` rotate the thumbnail size (D25).

Since rev 1.13 the grid also **scrolls smoothly** and the functions become
**discoverable without the keyboard**: a right-click opens a menu of the
available actions, each with its key hint (R42, §5.15); the grid's wheel and
keyboard scrolls animate (R41); `Ctrl+wheel` steps the thumbnail size (R43);
and every start shows a five-second `press h for help` hint unless `--no-startup-hint`
suppresses it (R44). In grid view `t` now shows the **selected** image (like
`Enter`) and only `Esc` reverts to the image shown before entering.

**Rev 1.14 (draft) adds matrix navigation** (R45–R51, §5.16): a `rigen` run over
several models with a `vary`-expanded prompt list fills one flat directory with
a **prompt × model grid** of images; riview derives that grid from the images'
own embedded metadata (prompt + model per file — nothing else is needed) and
navigates it: `Ctrl+Right`/`m` to the next model of the same prompt,
`Ctrl+Down` to the next prompt of the same model, with the reverse directions —
built quietly in the background and usable while a generation is still running.

**Rev 1.15 (draft) adds the grid view** (R52–R59, §5.17): a thumbnail lattice laid
out by the matrix's own structure — one fixed cell per `(prompt, model)` pair,
rows = prompts, columns = models, every coordinate visible (empty cells get a
darker, dashed-outlined slot), stacks of several images per cell shown as the
top image with a count badge, freely scrollable on both axes. `g` enters (the
same leave model as the linear view), `x` transposes rows and columns, `b`/`B`
cycle a selected stack in place, `n`/`Shift+N` re-arm the live auto-renew, and
`i` shows the selected cell's prompt and model. The linear view is renamed
**thumbnail view** in every user-facing string (the matrix is simply the
"grid view" — the term "matrix" never reaches the UI, R51).

**Rev 1.16 (draft) adds the grid auto-cycle** (R60/R61): the grid view's
stacks quietly cycle through their images on per-cell random schedules
(5–10 s), desynchronizing into a living wall; the cycling is RENDER-ONLY
(the shown-state is never touched — what `Enter` opens is always the
state image), stops the moment a cell is touched, resumes 5 s after the
last touch, and is master-switched for the whole grid with the
cycle vocabulary: `c`/`space` start it, `p` pauses it — session-persisted.

**Rev 1.17 (draft) adds the grid dimension arrangement and the hold** (R64/R65,
§5.17): the grid's three coordinates — prompt, model, within-cell image index —
become ROLES: two lattice axes (swapped by `x`) and the stack dimension, and
`d`/`Shift+D` rotate which of the three is the stack (images → models →
prompts, wrapping) — six ways to see the same data, e.g. one model's outputs
as prompt × image-number. Deletions stop reshuffling the grid: axis
coordinates are sticky within a grid session (emptied rows/columns linger
until re-entry; a regenerated coordinate refills its old position).
`Ctrl+S` **holds** the grid — every cell shows the step you are looking at;
`s`/`S` walk the whole grid through that dimension one step at a time (empty
slots where a cell has no such image); `b`/`B`, `n`/`Shift+N`, `c` or `d`
release the hold.

Design goals, in order:

1. **Reactive** — the newest settled image is shown within one settle window of the file
   becoming complete.
2. **Safe** — never display a half-written file; never blank or corrupt the visible image on a
   failed load (dual buffer).
3. **Simple** — a single executable file; no pip packages; no config files; no persistent state.

Until rev 1.11, `riview` never modified the watched directory: a read-only observer and
renderer. The sole exception since rev 1.10 is the delete feature (R36/R37): the
**displayed image** is moved into — and back out of — the target directory's hidden
`.trash` subfolder; nothing else is ever written, renamed, or deleted.

---

## 2. Glossary

| Term | Definition |
|------|------------|
| **target** | The `TARGET` argument: a directory (directory mode) or an image file (file target, R21). May arrive as a `file://` URI from the desktop entry's `%U` (R20). |
| **target directory** | The directory being watched — the target itself in directory mode, or the containing directory for a file target (R21). With no target and a terminal launch, the current working directory (R22). |
| **file target** | Target is one image file: the containing directory is watched in full and the view starts in manual mode, pinned to the file (R21). |
| **idle state** | No target resolved in a GUI context: black canvas + explanatory message, header subtitle `no file` (R22). |
| **launch context** | Terminal vs. GUI context classification used for the no-target fallback (R22, §4.6). |
| **candidate** | A regular, non-hidden file in the target directory whose extension is in the supported set (§5.1). |
| **hidden file** | A file whose name begins with `.`. |
| **settled** | A candidate that has been quiet long enough to be safe to display (§5.3). |
| **settle window** | The quiet period required before display; **80 % of `--stable-ms`** (default **1600** ms with the 2000 ms default) (§5.3). |
| **hold window** | How long a live-mode display holds its last frame after the displayed version ceases to be a settled candidate; `--stable-ms`, default **2000** ms (§5.11). |
| **hold** | Live-mode state (R35): the last decoded frame stays on canvas while the displayed version is unsettled or gone, until the same path settles, a strictly newer candidate settles, or the hold window expires (§5.11). |
| **snapshot** | The identity of the currently displayed image: `(path, mtime_ns, size)`. |
| **newer-only rule** | The display never switches to a *different* file whose mtime is not strictly newer than the current snapshot's (§5.2). Governs live mode only; suspended for a pinned display (R23). |
| **live mode** | The default display mode: the display follows the newest settled candidate (R1/R3/R4). |
| **manual mode** | The display is pinned to a user-selected candidate (`Left`/`Right`, R23); live following is suspended until `n` (pin loss leads to the image-gone state, §5.5). |
| **image-gone state** | The manual-mode display state when the pinned file ceases to be a candidate: black canvas + message; the pin persists, `n` exits (R23, §5.5). |
| **navigation list** | The target directory's settled candidates in navigation order — greatest `st_mtime_ns`, ties → byte-wise greatest name (the §4.3 order) — index 0 = newest (R23, §5.5). |
| **cycle mode** | The slide-show display mode: the display advances automatically through the settled images toward the newer end, wrapping from the newest to the oldest (R27, §5.7). Live following is suspended while cycling. |
| **cycle time** | The interval between cycle advances; `--cycle-time`, integer seconds, minimum 1, default **9**; dynamically adjustable with `Up`/`Down` (R28). |
| **cycle advance** | One step of the cycle: the display moves to the next settled image toward the newer end, or wraps to the oldest (R27, §5.7). |
| **trash folder** | The hidden subdirectory `.trash` of the target directory: the destination of deleted images (R36, §5.12). Created on first use; hidden and a subdirectory → never a candidate, never scanned; never managed by riview beyond the delete/undo renames. |
| **undo slot** | The single in-memory record of the last successful delete — the trashed path plus the original path — that `Ctrl+Z` restores (R37, §5.12). Overwritten by a newer delete, cleared by an undo (success or failure), lost on exit. |
| **canvas** | The part of the window covered by the picture widget — the window minus the header bar; the black letterbox (R17) is inside it. |
| **fit mode** | The `--fit`/`--fit-window` value: `ratio` (default), `exact`, or `off` (R24, §5.6). |
| **fit pass** | The one-time window resize on the first displayed load that matches the canvas to the image's geometry (R24); re-runnable on demand via `r`. |
| **rescan** | One full enumeration of the target directory plus candidate selection (§6). |
| **generation** | A monotonically increasing id attached to each decode request; used to discard stale results (§12.5). |
| **dual buffer** | The visible image is replaced only *after* the replacement has been fully and successfully decoded (§5.4). |
| **file version** | The triple `(path, mtime_ns, size)` — identifies one specific content of a file. |
| **preview file** | A candidate whose lowercased name matches `*.preview.<ext>` — `<base>.preview.` plus an extension in the `--extensions` set (e.g. `shot_001.preview.jpg`); the file `rigen --direct-sd --preview` writes and removes per in-flight request (rigen spec §6.10). An ordinary candidate — and main display — unless preview mode is active (R38, §5.13). |
| **preview mode** | The default display mode since rev 1.11 (R38, §5.13; `--no-preview` turns it off): preview files are excluded from the main selection (display, navigation, cycle, `--print`) and drive the PiP overlay instead. |
| **PiP overlay** | Picture-in-picture: the thumbnail-sized floating image on the canvas showing the newest settled preview file in preview mode; non-interactive (`v` toggles its visibility; in grid view `v` toggles the session-persistent grid preview status, rev 1.13); disappears when no preview file exists (§5.13). |
| **thumbnail view** | The linear thumbnail display mode (R39, §5.14; called "grid view" before rev 1.15 — renamed because the new **grid view** is the data-arranged lattice): `t`/`--grid` enters; the leaves split (rev 1.13) — `t`/`Enter` **accept** the selection (display it, manual pin) and leave, `Esc` **reverts** to the image pinned when the view was entered. Entering **pins** the displayed image (R23/R26) — the revert target; every leave displays a real image (the pin, or the selection). One tile per image, row-major, oldest first. |
| **grid view** | The matrix-arranged thumbnail lattice (R52–R59, §5.17, rev 1.15): `g` enters (the same pin/accept/revert leave model), `x` transposes rows and columns. One FIXED cell per `(prompt, model)` pair of the matrix (§5.16) — rows = prompts, columns = models, every coordinate present (an **empty cell** shows the darker dashed-outlined slot for a coordinate with no image), cells scroll freely on both axes, nothing floats or reflows (the first-appearance axes append, so live generation never shifts existing cells). A cell with several images shows its top image with a **count badge**. Rev 1.17: the axes/stack assignment is the selectable **arrangement** (`d`/`Shift+D`, R64), and the axis coordinates are sticky within a grid session (R54 amended). |
| **right-click menu** | The canvas context menu (R42, §5.15): right-click opens a menu of the available functions, each entry with its key hint, dispatched through the exact key path; items whose action would be a no-op are hidden. A command menu — items act on the current state/selection; in grid view a right-click on a tile first selects that tile. |
| **tile** | One thumbnail cell of the grid view: the image decoded at the current tile size (64/128/192/256/384/512 logical px on the longer side — the rev-1.13 addendum added the 384/512 rungs for HiDPI displays, where a 512-px texture maps 1:1 to the physical pixels of a 256-logical cell at scale factor 2; `z`/`Shift+Z`/Ctrl+wheel rotate; default 128), aspect-preserved inside the cell (cell = tile + 8 px gap). The tiles are the settled candidates in navigation order — oldest at the top left, newest at the end (§5.14). |
| **grid selection** | The tile the cursor keys point at in grid view: one per grid (not a multi-select), clamped at both ends, re-anchored on rescan (new tiles join at the newest end, deletions drop out, the selection follows its image). `t`/`Enter` display it — the way a leave shows a different image than the entry pin (§5.14, rev 1.13); the grid menu's `show this image` acts on it (§5.15). Indicated by a 4 px pale-yellow (`#ffffb5`) outline on the selected cell (§5.14). |
| **stack** | A cell of the grid view holding several images (§5.17): shown as its TOP image (the newest, while the cell **follows the newest**) with a **count badge** — a small number in a circular top-right overlay (`GRID_BADGE_COLOR`), shown only for ≥ 2 images. `b`/`B` (with the selection on the cell) cycle the shown image within the cell and PIN it — renewing stops for that cell until `n` (this cell) or `Shift+N` (every cell) re-arms following, or the next grid (re-)entry resets it. Rev 1.17: the dimension the stack walks is the arrangement's stack dimension (R64) — the images (as here), the models, or the prompts. |
| **matrix** | The prompt × model grid (R45, §5.16) riview derives for the target directory: every settled candidate whose embedded metadata yields BOTH a prompt and a model becomes a member; members group into **cells** `(prompt, model)`; the prompt axis and the model axis are each ordered by first appearance (chronological). Derived in the background (R48), held for the directory context's lifetime (§12.12). |
| **cell (matrix)** | One `(prompt, model)` pair of the matrix (§5.16): all of the directory's member images with that prompt and that model — one session's `--count` batch, the union of several sessions' images, or nothing (a **hole** — a coordinate position with no image: a failed generation, a deleted image, a session combination that never produced the pair). A cell's images are ordered by mtime; a matrix move keeps the within-cell index, clamped. |
| **batch** | The images of one cell (§5.16) — the within-cell list that matrix moves preserve a position into and that `b`/`B` walks (clamped, never leaving the cell): one session's `--count` run in the pure case, several sessions' merged images in a mixed cell. |
| **grid slideshow** | The grid view's ambient auto-cycle (R60/R61, rev 1.16): every stack renders its images in sequence on a per-cell random schedule (uniform 5–10 s), purely as a RENDER-TIME overlay — the shown-state is never touched. Master-switched for the whole grid by `c`/`space` (on) and `p` (off; every cell reverts to its state image), session-persisted, default on. A cell cycles when ≥ 5 s have passed since the last touch on it (arrival, `b`/`B`, `i`, right-click, `n`); scrolling and passive renewals are not touches. |
| **arrangement** | The grid view's dimension role assignment (R64, rev 1.17): of the three member coordinates — the prompt, the model, the within-cell index — two are the lattice's axes (swappable by `x`) and one is the **stack dimension** (what the cells' stacks cycle). `d`/`Shift+D` rotate the stack dimension images → models → prompts (`Shift+D` backwards), wrapping; six orientations total; session-persistent. A switch resets the touches and cycle positions; the shown-state pins remap (following their images' triples), the selected cell pins to its shown image, an engaged hold carries (re-anchored), and the selection survives via its `(prompt, model, k)` triple. |
| **hold (grid)** | The grid view's synced state (R65, rev 1.17): every cell shows its image at ONE common coordinate along the stack dimension — the **held coordinate** — or an honest empty slot where that coordinate has no image. `Ctrl+S` engages at the selected cell's shown coordinate (no stepping), `s`/`S` engage-and-step / step older/newer along the held axis (clamped). A render-layer value like the slideshow's — the per-cell shown-states are untouched underneath — but user-driven: `Enter` opens what you see; the slideshow stops while held. Released by `Shift+N`, `b`/`B`, `n`, `c`/`space`, or grid re-entry (`d`/`Shift+D` carry it — re-anchored along the new stack dimension); never auto-releases (a fully emptied coordinate holds an empty plane); transient, not session-persisted. |
| **wayfinding toast** | The grid view's (and single image view's) top-center transient (R66, rev 1.17, amended): ONE content — the coordinate line at the current selection in the organization order; fired on `d`/`x`, grid entry, selection changes (holes included — the full address with the carried stack coordinate), `s`/`S` and `b`/`B`; 3 s auto-dismissal, last-wins, always shown. In the single view it fires on user navigation for matrix members (superseding the R51 coordinate overlay) and dodges nothing; in the grid it pushes below the selected cell when the default band would cover it. |
| **indexing line** | The persistent overlay line (R49) reporting background matrix extraction: `indexing 412/5000`, bottom-right corner, throttled to ~4 Hz; purely about the indexing — it never carries queue state and disappears only when the matrix completes (a queue cancellation leaves it running). |
| **queued jump** | A matrix move registered while the matrix is still indexing (R50): applied automatically when the matrix completes, resolved against the image displayed at that moment; cancelled by any keypress or pointer interaction (cancel-then-perform — the interaction still happens); pointer motion does not cancel. Signalled by the persistent `please wait, indexing in progress` overlay (R30 position), which a cancellation removes — the indexing line is unaffected. |

---

## 3. Functional requirements

| ID | Requirement |
|----|-------------|
| R1 | At startup, `riview` displays the newest **settled** candidate of the target directory. If none exists, it shows a *waiting* state and continues watching. |
| R2 | The target directory is watched continuously. Created, modified, deleted, or renamed files are picked up without polling delays greater than the coalesce interval (§6.1). Inotify is the default mechanism; polling is an option and an automatic fallback. |
| R3 | When a candidate appears whose mtime is **strictly newer** than the current snapshot's, the display switches to it automatically, once it is settled (newer-only rule, §5.2). |
| R4 | When the **currently displayed file is updated in place** (its mtime or size changes), the display reloads it automatically, once settled — regardless of mtime direction for the same path. |
| R5 | Only **candidates** (§5.1) are ever considered. Hidden files, non-regular files, files with other extensions, and subdirectories are always ignored. |
| R6 | A candidate is displayable only once **settled** (§5.3): quiet for the settle window both by observed-change age and by mtime age. |
| R7 | **Dual buffer:** the visible image is replaced only after the replacement image has been fully decoded. A decode failure never blanks the display; the previous image stays. |
| R8 | When there is no settled candidate (empty directory, all files removed), the view shows a *waiting* placeholder. The placeholder returns automatically if the displayed file is deleted or candidates disappear. |
| R9 | The image always **fits the window** with preserved aspect ratio and no cropping. No zoom, pan, or scroll in v1. |
| R10 | The window header shows: the displayed file's base name, the decoded pixel dimensions, and the file's mtime formatted as local `YYYY-MM-DD HH:MM:SS`. Not shown in `--fullscreen` mode (R16). **Grid mode (rev 1.13):** while the grid shows, the header sources from the **grid selection** instead of the displayed image (which stays pinned and unchanged underneath) — the title is the selected tile's file's base name, live on every selection change; the subtitle **degrades by the owner's ladder (rev 1.13)** — the watched directory is the only information the single-image view does not show, so it is protected longest: the ladder walks the **data suffixes richest → poorest** (`W×H · YYYY-MM-DD HH:MM:SS`; `W×H` alone; nothing) and, **at each level, the directory forms best → worst** (the full path; the `~/`-abbreviated form when the path lies under `$HOME`; `.../` + the base name) — **the first (data level, form) combination that fits the title area wins**: the data degrades only after every form has failed at the current level, so a dropped timestamp or a dropped dimension can buy back a better path form (the owner's refinement: "if dropping the timestamp fits a longer path then do that"; the fit is measured, §12.9); beyond every combination GTK's end-ellipsis applies (extreme narrowness). The `W×H` appears once the selected tile's decode has reported the image's dimensions (before that the subtitle starts at the mtime); with no tiles the subtitle reads `no images · «directory form»` (the same ladder for the directory part). The cycle suffix never appears in grid mode. On leave the header reverts to the displayed image per the ordinary rule. |
| R11 | All behaviour is controlled by the command line (§4). No config files, no state, no environment variables. |
| R12 | `--print` runs headless (no GTK import, no display): prints the path of the image `riview` would display — the newest candidate in a directory, or the file itself when a file is given — as one **absolute path** to stdout (`none` when a directory has no candidates) and exits. The settle window is not applied: it is a point-in-time answer, not a delayed one. |
| R13 | Exit codes per §8. All diagnostics go to **stderr**; stdout is reserved for `--print` output and nothing else. One target per process. |
| R14 | **Watcher resilience:** if inotify monitoring cannot be established, `riview` falls back to polling and warns on stderr. If the target directory is deleted and recreated (new inode), monitoring is re-established on the new directory. |
| R15 | A **decode failure** of a settled file (corrupt/truncated content) is reported once per file version on stderr; the viewer keeps the previous image (or the waiting state) and retries only if the file's version changes. No retry storms. |
| R16 | `--fullscreen` starts the window in full-screen mode, **image only**: no header bar and no waiting-state text — just the black canvas and the image; the single transient exception is the 1 s keypress-feedback overlay (R30); the second exception is the prompt information overlay (R33 — persistent until `i`, positioned above the R30 zone, §5.10); the third is the preview PiP overlay (R38 — the floating preview thumbnail, shown whenever a settled preview file exists, §5.13). In grid view (R39, §5.14) the grid replaces the image on the same black canvas — full-screen grid = the grid on the black canvas, image only, with the same four overlay exceptions (R30 feedback, R33 info, R38 PiP — hidden in grid view —, and the grid-empty waiting message). |
| R17 | The area of the window not covered by the image (letterbox) is **black**, in windowed and full-screen modes alike; the waiting-state text is white on it. |
| R18 | **Keyboard shortcuts** (window focused; work in windowed *and* full-screen mode alike; bare keys — Shift tolerated, any other modifier leaves the key unhandled, **with one exception: `Ctrl+C` is the prompt-copy key (R34)**): `q` quits (exit 0); `f` toggles full screen ↔ windowed, both directions (header bar reappears on exit); `Esc` leaves full screen (no-op in windowed mode without grid view). Full screen (R16) and grid view (R39) are **two independent layers** forming a stack in entry order, and `Esc` **peels the last-entered layer**: full-screen image, then `t` → the first `Esc` leaves grid view (back to the full-screen pinned image), the second leaves full screen; grid view, then `f`/double-click → the first `Esc` leaves full screen (back to the windowed grid), the second leaves grid view. For `--grid --fullscreen` (both at startup) the window goes full screen first and the grid activates on top of it (§7.1 order): the first `Esc` shows the full-screen pinned image, the second returns to the window. `Ctrl+C` **in the terminal** (SIGINT) and `SIGTERM` quit cleanly (exit 0, no traceback) — a `Ctrl+C` **keypress with the window focused** copies the prompt instead (R34); it does not quit. |
| R19 | A **left double-click** (two presses within 400 ms) **anywhere on the canvas** — on the image or on the black letterbox; the header bar is excluded — toggles full screen ↔ windowed, both directions, with the same effect as `f` (R18). |
| R20 | **Desktop integration:** `--install-desktop` writes, per user (no root), a `.desktop` entry to `$XDG_DATA_HOME/applications/com.lemonade.riview.desktop` (default `$XDG_DATA_HOME` = `~/.local/share`) and the app's SVG icon to `$XDG_DATA_HOME/icons/hicolor/scalable/apps/com.lemonade.riview.svg`; the icon is **embedded in the script** (single-file property preserved). Both operations are idempotent. The entry uses `Exec=<absolute path to the riview script> %U` and registers `MimeType=inode/directory;` plus the default image MIME types, so the file manager's "Open with" can launch `riview` on a folder or an image; `%U`-supplied targets arrive as `file://` URIs and are accepted. `--uninstall-desktop` removes both files (a note on stderr, exit 0, if neither is present). |
| R21 | **File target:** the target may be an image file instead of a directory. Then the file's **containing directory is watched in full** (a normal directory-mode scan, §5.1) and the view **starts in manual mode, pinned to the target file** (R23/R26 pin semantics): the file displays **immediately at process start** (no initial settle wait), and an in-place update of it reloads once settled (R4) — with no keypresses the view behaves exactly like a pinned manual selection: the file refreshes on change, while newer *other* files never displace it. Every directory-mode behaviour applies from there: `Left`/`Right`/`Home`/`End` navigate the containing directory's settled candidates (R23/R25), `p` is a no-op (already pinned, R26), `n` returns to the newest and resumes live following (R23), and `c`/`space` start the cycle **from the file** (R27/R31; `--cycle` likewise, R29). The target file is a member of the navigation list **even when its extension is not in the `--extensions` set** (the target file's own extension bypasses the filter, §5.1); its extension must be in the *default* extension set, else usage error (exit 2, §4.2). If the file ceases to be a candidate at runtime (deleted, renamed away), the display enters the **image-gone state** (R23): the pin persists with its last mtime, the file reappearing and settling restores the display, and `n` exits to the newest. `--print` (R12) still prints the file itself. *(Pre-release amendment, riview 1.7.4: the original "single-file watch mode" — only that file is ever displayed, keys inert — is retired; the term "single-file mode" no longer exists.)* |
| R22 | **Launch context & idle state:** with no target argument: launched from a **terminal** → watches the current working directory; launched in a **GUI context** (⇔ `DESKTOP_STARTUP_ID` is set, or the process has no controlling terminal — a documented convenience heuristic, §4.6) → **idle state**: the black canvas with the wrapped, centered, white message *"No target given. Right-click a folder or an image and choose \"Open with riview\", or pass a directory or file on the command line."* and header subtitle `no file`; `q`/`f`/`Esc` remain active. `--fullscreen` with no resolved target → usage error, exit 2. `--print` does not use context detection (always CWD). |
| R23 | **Manual navigation (directory mode):** with the window focused, every **movement key** is **two-phase (rev 1.5)**: *attempt a movement* over the navigation list (settled candidates, §5.5) — the display loads the target only when the attempt resolves to a candidate different from the current display — and then **pin whatever is displayed**. `Left`/`Right` attempt a step one image toward the older / newer end, from the position where the displayed version sorts in the list by `(mtime, path)` (§4.3 order); when the displayed file is not a settled candidate — the **image-gone** state (the pin holds the file's last mtime) or a **rewrite in flight** (the last displayed version's mtime) — the position is that last known `(mtime, path)`, so scanning continues from where the image was. A failed attempt (nothing on that side, no settled candidates) leaves the display unchanged; the pin phase still applies. In **live mode** every movement key therefore **exits live mode** (pins the display, or the stepped-to image); in manual mode the pin phase is unobservable (already pinned). `n` returns to the **newest** image and resumes **live mode** (R1/R3) — the only key that does. While a manual selection is active the display is **pinned** to the chosen file: files that settle *newer* while the user is browsing do **not** displace it (the newer-only rule, R3, is suspended for the pinned display), and an in-place update of the pinned file reloads once settled (R4) — pinning never blocks an in-place update of the pinned file itself. If the pinned file ceases to be a *candidate* (deleted, renamed away), the display enters the **image-gone state**: the canvas goes black with the white message *"Current image gone — 'n' jumps to the newest, ←/→ keep scanning."* (hidden in `--fullscreen` like all waiting texts, R16); the pin **persists with its last mtime** — `Left`/`Right` step from that position, the file reappearing and settling restores the display, and `n` exits the state by jumping to the newest and resuming live mode. In the idle state (R22) there is no directory. A file target (R21) starts in manual mode pinned to the target file — the movement keys work over the containing directory's candidates from there. Key conventions as R18: bare keys (Shift tolerated), windowed and full-screen mode alike. |
| R24 | **Window fit:** the window opens at the D11 **pre-image default** (80 % of the primary monitor, min 900×675 — the waiting size; the window is not placed yet, so its own monitor is not addressable) and, on the **first successful decode that reaches the display**, is resized **once** so that the *canvas* (window minus the header bar) matches the displayed image per the **fit mode** (`--fit`, synonym `--fit-window`): `ratio` (default) — the largest rectangle of the image's aspect ratio that fits the 80 % budget box — itself capped at the fixed D15 COSMIC box (1600×1200 logical px, width × height) until the upstream COSMIC clamping bug is fixed — with the header height subtracted from the available height, so the first displayed image has **no letterbox**; `exact` — the image's dimensions in logical pixels (physical ÷ window scale factor), capped at the **full monitor minus the header** (degrading to a ratio fit within that cap when the image is larger than the screen; the window then fills the screen but keeps its header bar — deliberately not `--fullscreen`); `off` — no resize (pre-image size only). A fit result below **320 logical pixels** on either side is recomputed as the largest ratio-preserving rectangle within a 320×320 box. After the fit pass the window is **never auto-resized again**: new loads, in-place updates, and manual navigation (R23) all leave it alone (letterbox as usual, R9/R17). The fit budget and the `exact` cap are measured on the **monitor the window is currently on** (queried at fit time; the primary monitor — or the first monitor — when undetermined, e.g. before window-manager placement), so dragging the window to another screen and pressing `r` re-fits to *that* screen. `r` (R18 key conventions) re-fits on demand to the *currently displayed* image using the same computation — in directory mode and for a file target (R21) alike; a no-op in `off` mode, the waiting/idle/image-gone states, and `--fullscreen`. The option is inert in `--print` and `--fullscreen`. |
| R25 | **Home/End jump (directory mode):** `Home`/`End` are two-phase movement keys (R23, rev 1.5): the attempt jumps to the **oldest** / **newest** settled candidate — absolute list ends, no position anchor needed; the display loads it when it differs from the current display; then whatever is displayed is pinned. In live mode they therefore always exit live mode — at the matching end (or with a single settled image) the attempt makes no change and the current display is **pinned in place** (freeze). In the image-gone state they recover the display on the oldest/newest settled candidate (staying manual). In the waiting state (nothing displayed) there is nothing to pin; for a file target (R21) they behave as in ordinary directory mode (the view simply starts pinned to the target file). Key conventions as R18 (bare key, Shift tolerated; windowed and full-screen alike). A jump never resizes the window (R24). |
| R26 | **Pause key (directory mode):** `p` pins whatever image is currently displayed, with **no movement attempt** — the pure "stay on this image" key: in live mode it freezes the stream (newer files no longer displace the display; an in-place update of the pinned file still reloads once settled, R4). In manual mode, the image-gone state, and the waiting state it has no observable effect (the pin already is the display / nothing is displayed). It is the only key that pins without moving — in the brief rewrite-in-flight window, where `Home`/`End` jump to a settled end, `p` keeps the displayed image. `n` resumes live mode (R23). `space` while cycling dispatches here (R31). Key conventions as R18 (bare key, Shift tolerated; windowed and full-screen alike). No window resize (R24); `--print` unaffected. |
| R27 | **Cycle mode — slide show (directory mode):** with the window focused, `c` (or `space` when not cycling, R31 — R18 key conventions) enters **cycle mode**: starting at the currently displayed image, the display **advances** one settled image at a time toward the **newer** end of the navigation list (§5.5) every **cycle time** (R28); when the newest settled image is reached, the cycle **wraps to the oldest** settled image and continues. Only **settled** candidates are ever shown — a file still inside its settle window is never a slide (§5.5 rationale). While cycling, live following is **suspended** (R3): newly settled images do **not** interrupt the display; they join the cycle list at the newest end and are shown when the cycle reaches them — the cycle **grows** as new images settle, and files deleted from the directory drop out of the list. Each advance is a normal decode request (dual-buffered, R7); a slide whose version fails to decode (R15) is skipped by subsequent advances, never retried. The cycle position is **re-derived from an anchor on every advance** (the displayed version's entry in the list, or its virtual `(mtime, path)` position when the displayed file is not a settled candidate — §5.5 anchor rules), never stored as an index, so the list may grow and shrink underneath the cycle. Any keypress that selects a display mode **exits cycle mode first**, then applies its normal semantics: `Left`/`Right`/`Home`/`End`/`p` are two-phase as usual (R23/R25/R26) — the attempt resolves against the currently displayed image and then pins it (→ manual mode); `n` exits to **live** mode (newest, R3 resumed). Keys that do not select a display mode — `f`, `Esc`, `r`, the canvas double-click — leave cycle mode running. `c` while already in cycle mode is a no-op. If the currently shown slide ceases to be a candidate (deleted, renamed away), the canvas **holds the last decoded slide** (no image-gone state while cycling); the next advance continues from where that image was (virtual anchor). If no settled candidate exists (nothing on the list), the display shows the waiting state (R8) and cycle mode **stays active** — the first settling candidate becomes a slide at the next advance. `c` in the waiting state enters cycle mode immediately (armed): no advance occurs until the first candidate settles. An in-place update of the displayed slide reloads once settled (R4), as with pinning; the next advance anchors on the new version. In the idle state (R22) there is no directory. For a file target (R21) the cycle starts from the target file, which is a member of the navigation list (§5.1). Advances never resize the window (R24); `--print` unaffected. |
| R28 | **Cycle time:** the cycle time is set by `--cycle-time` — **integer seconds, minimum 1, default 9** (`0` or negative → usage error, exit 2). `Up`/`Down` (R18 key conventions) **increase / decrease the cycle time by 1 second** at any time — during *or* outside cycle mode — without changing the mode or the display; `Down` at the minimum (1 s) has no effect. An adjustment **rescales the current interval immediately**: the elapsed time of the in-progress slide is preserved — its deadline becomes `now + (new time − elapsed)`; if the new time is **shorter** than the elapsed time (the slide has already outlived its new allotment) the advance fires at the next tick; every following interval is the new full cycle time (worked example: 9 s with 2 s elapsed, `Down`×2 → 7 s → this slide advances after 5 s, the next image gets a full 7 s). The first advance occurs a full cycle time after `c` (the starting image is shown for one full interval), and the cycle clock is not reset by new-image arrivals or by decode failures. While cycling, the header subtitle shows the current value — the R10 subtitle plus ` · cycle {N}s` — so `Up`/`Down` adjustments are visible; the header is hidden in `--fullscreen` (R16), where the R30 overlay (`cycle: {N}s`, `cycle on: {N}s`) is the visible feedback instead. In grid view (R39) `Up`/`Down` are grid-movement keys (§5.14) — the cycle-time adjustment is unavailable while the grid shows. |
| R29 | **Cycle mode at startup (`--cycle`):** with the flag `--cycle`, `riview` enters **cycle mode automatically at process start** — before any display — instead of starting in live mode: the **first displayed image is the oldest settled candidate** (the last entry of the cycle list, §5.7), not the newest that R3 would show at startup; from there the cycle advances toward the newer end every cycle time and wraps from the newest to the oldest exactly as usual (R27). If no candidate is settled at startup, the waiting state (R8) is shown with cycle mode armed (as for `c` in the waiting state, R27) and the first displayed image is the **oldest** candidate of the first non-empty settled list. No live-mode window ever opens: the first display already belongs to the cycle. All other `--cycle`/cycle-mode semantics are R27/R28 (keys, rescale, wrap, failed-skip, image-gone hold). `--cycle` takes an **optional value — the initial cycle time in seconds** (the flag alone = the R28 default of 9 s; a value must be an integer ≥ 1, §4.2) and is **combinable with `--cycle-time`** — when both give a time, **`--cycle-time` takes precedence** (the dedicated interval option; the flag's value is then ignored — rev 1.7.3 fix). For a **file target** (R21) the first slide is **the target file** — the oldest-start rule does not apply, the explicit file is the start anchor (rev 1.7.4); in `--print` mode (R12) the flag is inert (no window, no cycle state). |
| R30 | **Keypress feedback (overlay):** an **effective** keypress of `c`, `p`, `n`, `Up`, `Down`, `space`, `Ctrl+C` (R34), `Delete` (R36), `Ctrl+Z` (R37), or `v` (R38) shows a **brief text overlay** on the canvas for **1 second**, in **windowed and `--fullscreen` (R16) modes alike**, then it disappears: `c` → `cycle on: {N}s`, `p` → `pause`, `n` → `newest live image`, `Up`/`Down` → `cycle: {N}s`, `space` → the text of the action it dispatches (R31), `Ctrl+C` → `prompt copied` (R34), `Delete` → `deleted - Ctrl+Z to undo` (a move performed) or `delete failed` (a move failed) (R36), `Ctrl+Z` → `undo - image restored` or `undo failed` (R37), `v` → `preview on` or `preview off` (R38 — state-change-only: shown only when the toggle's visible change does not happen by itself, §5.13) (N = the current cycle time). An overlay appears **only when the keypress effects its named change** — no-op keypresses show nothing (`c` while already cycling / in the idle state; `p` in manual mode, the image-gone state, or the waiting state (R26); `n` when already in live mode (R23); `Down` at the 1 s floor (R28); `space` when its dispatch is a no-op (R31); `Ctrl+C` when nothing can be copied (R34); `Delete` when no image is displayed (R36); `Ctrl+Z` when the undo slot is empty (R37); `v` when the toggle's change is visibly applied — the preview appearing or disappearing is the feedback (R38/§5.13)). In grid view (R39) the single-image keys are no-ops (R39) — no feedback; `v` is the exception (rev 1.13 — its state-change-only feedback applies to the grid preview status); the grid keys themselves (`t`, movement, `Enter`, `z`/`Shift+Z`) show none — the visible change is the feedback. The overlay appears **in both modes** (pre-release amendment, tracked as `riview` 1.7.1): in windowed mode the header (R10 subtitle, `· cycle {N}s` indicator, R28) keeps its **persistent** status — the overlay is the **transient** confirmation (the original no-doubling rationale is retired). Position: bottom center of the canvas, its bottom edge **10% up from the canvas bottom** (below the header bar in windowed mode; canvas == window in full screen), computed from the canvas container's allocated height at show time. A further feedback keypress within the 1 s **replaces the text and restarts the 1 s timer** (last wins). A full-screen toggle (`f`/`Esc`/canvas double-click) **dismisses an active overlay immediately**. The overlay is purely cosmetic: it does not affect the cycle clock or deadlines (R28), selection (R3/R5), decode (R7), or window size (R24); nothing is shown at startup **except the R44 startup hint** (a one-shot `press h for help` overlay shown once at process start; `--no-startup-hint` suppresses it — e.g. `--cycle --fullscreen` opens with only that hint, or nothing with the flag); `f`/`Esc`/`r`/`h`/`?`/`i`/double-click/`q` show no overlay (`h`/`?` have their own overlay, R32; `i` likewise, R33); `--print` mode is unaffected (no window, R12). |
| R31 | **`space` — the cycle/pause toggle (directory mode, rev 1.7.2):** `space` toggles between **cycle mode** (R27) and **pause** (R26), the action being chosen by the current mode: while **not** cycling it acts *exactly* as `c` — it starts cycle mode from the currently displayed image (all R27 semantics, including the no-op in the idle state); while **cycling** it acts *exactly* as `p` — it stops the cycle and pins the current slide (manual mode, the R26 stop-and-pin). Pressing it again reverses: from the pause it restarts the cycle at the currently displayed image (as `c`). It shows the R30 overlay of the action it dispatches (`cycle on: {N}s` / `pause`) exactly when that action is effective; a no-op dispatch shows nothing. No new mode, state, or message — `space` is an alias, and every existing `c`/`p` rule applies to it unchanged. |
| R32 | **Keyboard help overlay:** with the window focused, `h` or `?` (R18 key conventions — bare key, Shift tolerated) shows a **keyboard help overlay** on the canvas, in **all windowed states** (live, manual, cycle, waiting (R8), idle (R22), image-gone (R23)) and in **windowed and `--fullscreen` (R16) modes alike**: the list of all function keys with a short description for each (normative text in §5.9), **centered** on the canvas (both axes), the same visual family as R30 (pale-yellow text on a semi-transparent gray shade) but at **normal** font size (not 2.5× — the list must be readable at the default window size, 900×675, R24). The overlay **stays on screen until the next keypress**: that keypress **always** dismisses the overlay; if the key is a **bound function key** (the §4.4 table) it is then **executed as usual** (a no-op dispatch also dismisses — the overlay disappears either way); any other key simply dismisses it and the current image or message screen keeps showing. While the help is displayed, `h`/`?` themselves **only dismiss** (no re-show — the overlay can always be closed with `h`). The **dismissing keypress's R30 feedback shows as usual** (e.g. `n` with the help displayed → the help closes and then the `newest live image` overlay appears for 1 s) — the two overlays **never coexist** (the keypress closes the help first); `h`/`?` themselves show no R30 overlay (joining `f`/`Esc`/`r`/`q` on the no-overlay list). **Nothing is shown at startup**; `--print` (R12) unaffected (no window). **Purely cosmetic:** the help overlay does not affect the cycle clock (R28), selection (R3), decode (R7), or window size (R24) — in cycle mode the timer **keeps ticking under the overlay** and slides may change while it is displayed; a later keypress acts on the *current* slide. **Exclusivity with the prompt information overlay (R33, rev 1.8):** showing the help dismisses an active info overlay, and `i` (a bound key — the dismiss-then-dispatch rule above) dismisses the help and then shows the info overlay — the two **never coexist**, and **no state is remembered** (dismissing the help later does not re-show the info overlay). *(Rev 1.7, pre-release amendment 4 — riview 1.7.5.)* **Grid variant (rev 1.12):** in grid view (R39) `h`/`?` show the same overlay with the **grid key list** (§5.14) instead of the single-image list — same visual family, dismissal, and exclusivity rules; the R30/R33 overlays are hidden in grid view anyway (R39). |
| R33 | **Prompt information overlay:** with the window focused, `i` (R18 key conventions — bare key; **rev 1.13: `Shift+i` is the EXTENDED overlay** — the owner's secret bonus, the R18 Shift-tolerance exception for this key; a CapsLock-I without Shift stays the plain toggle) **toggles** a **prompt information overlay** on the canvas, in **all windowed states** (live, manual, cycle, waiting (R8), idle (R22), image-gone (R23)) and in **windowed and `--fullscreen` (R16) modes alike**: the **generation prompt** extracted from the **currently displayed** image file (sources and the 8 MiB read bound in §5.10) — or **`no information`** when no prompt is found, which includes every state with no displayed image. Display: word-wrapped at **80 % of the rendered image width** — the width the image actually occupies on the canvas under the current R24 layout — **capped at 80 % of the canvas width** (an image wider than the window: unchanged) and **floored at 50 % of the canvas width** (a letterboxed image narrower than 62.5 % of the canvas keeps a usable column) (1.8.2 patch), pale-yellow text at **1.5×** the normal font size on a semi-transparent gray shade (the R30 visual family), in the bottom-center column with its bottom edge **22 % up from the canvas bottom** — above the R30 feedback zone (bottom edge 10 %), so a 1 s R30 feedback can appear below it without overlap and expire as usual while the overlay stays; content taller than **50 % of the canvas height** is elided, the last visible line ending in `…` (**the extended view's budget is 80 %** — the rev-1.13 addendum: the full metadata text is longer; the elision still applies beyond). **The EXTENDED mode (rev 1.13, the owner's secret bonus — hidden functionality, documented in the specification only):** `Shift+i` shows the file's FULL metadata text — the winning source's value UNCUT (the A1111 `parameters` text is the prompt followed by the generator's parameter lines — `Steps:`, `Sampler:`, `CFG scale:`, `Seed:`, `Size:`, `Model`, … — which the plain view cuts), or the `dgl` var block's assignment lines (no `fn` bodies, no comments), or the EXIF `UserComment` as-is (the two views coincide when the format carries nothing beyond the prompt); the wrap/elision/margin geometry is identical, the height budget is 80 %, and `i` closes the overlay from any visible state (the owner's follow-up: extended → `i` → gone; `Shift+i` switches plain → extended in place and toggles off from the extended view). **Persistence:** the overlay has **no timer** — it stays on screen until the same key is pressed again; every **display change** (movement keys, `p`, `n`, cycle advances (R27), live arrivals (R1/R3), in-place updates (R4) — any new displayed image version, §5.4) re-extracts the prompt from the newly displayed file and **updates the text in place** (to another prompt, or to `no information`), re-caching BOTH texts (the plain AND the extended, rev 1.13). **Exclusivity with the help overlay (R32):** the two **never coexist**, and **no state is remembered** — `i` with the help displayed dismisses the help (the R32 dismiss-then-dispatch rule) and then shows the info overlay; `h`/`?` with the info overlay displayed dismiss the info overlay and then show the help; dismissing the help later does not re-show the info overlay (`i` again does). **No R30 feedback for `i`** (the overlay is its own feedback — `i` joins `f`/`Esc`/`r`/`h`/`?`/`q` on the no-overlay list); a concurrent R30 feedback (e.g. `c` while the overlay is displayed) appears **below** it as usual and expires after 1 s. `f`/`Esc`/canvas double-click **do not dismiss** the overlay — a full-screen toggle keeps it, **repositioned** from the new canvas dimensions; `r` re-fits and **repositions** the overlay while visible (a re-fit can change the rendered image width — 1.8.2); a **windowed-mode window resize (drag) reflows the overlay live** — while visible, a **50 ms size poll** (a GLib timeout; GTK4 has no resize signal — the R30 constraint) reads the canvas's allocated size and, when it changes, re-applies the wrap, elision, and bottom margin from the **cached extracted text** (no re-extraction — the text did not change) — the reflow follows the drag within one poll period; the poll is installed on show and removed on hide/shutdown (zero cost when hidden) (1.8.3). **Purely cosmetic:** the overlay does not affect the cycle clock or deadlines (R28), selection (R3/R5), decode (R7), or window size (R24) — in cycle mode the timer **keeps ticking under the overlay** and each advance updates its text. Nothing is shown at startup; `--print` (R12) unaffected (no window). **In grid view (R39) the overlay is hidden on entry and restored unchanged on leave** — while the grid shows there is no displayed image to re-extract from; on leave the text re-applies to the restored pin. *(Rev 1.8 — `riview` 1.8.0.)* |
| R34 | **Prompt copy (hidden feature, rev 1.8 amendment 5; the rev-1.13 split):** with the window focused, `Ctrl+C` **copies the generation prompt of the currently displayed image to the system clipboard** — and **`Ctrl+Shift+C` copies the EXTENDED information** (the owner's secret bonus: the file's full metadata text — the model and the parameters beside the prompt, `extract_info`; the two coincide when the format carries nothing more; the R30 feedback for the extended copy is **`information copied`**; NOT in the menus — hidden functionality documented in the specification only) — the **same text the prompt information overlay (R33) displays**: the §5.10/§12.11 extraction (PNG text chunks / JPEG–WebP EXIF `UserComment`, 8 MiB read bound) — in **all windowed states** (live, manual, cycle, waiting (R8), idle (R22), image-gone (R23)) and in **windowed and `--fullscreen` (R16) modes alike**. **Effective-only (R30):** a copy actually performed shows the R30 overlay `prompt copied` for 1 s; when there is **nothing to copy** — no displayed image (waiting / idle / image-gone) or the displayed file carries no prompt — the keypress is a **no-op: no clipboard write and no overlay**. **Exclusivity:** with the keyboard help (R32) displayed, `Ctrl+C` **dismisses it first** (the R32 dismiss-then-dispatch rule — it is a bound key) and, when a copy is performed, the `prompt copied` overlay then appears (R30 and R32 never coexist); with the prompt information overlay (R33) displayed it **leaves it in place** (no toggle, no dismissal) and the copied text is the same as the text it shows. **Hidden feature:** it is **not** in the §5.9 help list — documented here, in the README, and in §11 only. (The help list gained only the rev-1.10 `Delete`/`Ctrl+Z` lines; prompt copy stays hidden.) **Rev 1.13 amendment (the owner's A4):** the right-click menu (R42, §5.15) **does** list the plain copy, as `copy prompt` (visible when the displayed file carries a prompt) — the menu is the exhaustive surface for the PLAIN copy; the help overlay stays curated; the hidden property now means hidden from the help list, not from the UI. **The EXTENDED copy (rev 1.13) is hidden all the way:** not in the help overlay and not in the menus — the owner's ruling ("It's hidden functionality only documented in the specification"). **Purely cosmetic beyond the clipboard write:** no effect on the cycle clock or deadlines (R28), selection (R3/R5), decode (R7), or window size (R24) — in cycle mode the timer keeps ticking under it and the copy takes the *current* slide's prompt. `--print` (R12) unaffected (no window); `Ctrl+C` **in the terminal** (SIGINT) and `SIGTERM` still quit cleanly (R18). *(Rev 1.8, pre-release amendment 5 — `riview` 1.8.1.)* |
| R35 | **Live-mode hold (rev 1.9):** in live mode, when the currently displayed version ceases to be a settled candidate — the file deleted or renamed away, or an in-place rewrite still settling — the display **holds the last decoded frame**: unchanged, no waiting message, and **never switching to an older settled candidate**. The hold ends, checked **replacement-first on every rescan**: (a) the same path is a candidate again **and settled** → display it (restoration, R4/R6); (b) a candidate with `mtime_ns` **strictly greater** than the held snapshot's has settled → display it; (c) otherwise, after the **hold window** (`--stable-ms`) has elapsed since the hold began with neither (a) nor (b) → the hold expires and the previous live behavior applies (newest settled candidate per §5.2, else the waiting state, R8). The **settle window is 80 % of `--stable-ms`** (§5.3), so a successor published at the removal instant settles before expiry. Any keypress acts immediately per §4.4 and ends the hold (mode changes discard it). Manual (image-gone, R23) and cycle (R27) modes unchanged. (§5.11) |
| R36 | **Delete to trash (`Delete` key, rev 1.10):** with the window focused, `Delete`/`Del` (R18 key conventions) **moves the currently displayed image file** into the target directory's **trash folder** — the subfolder `.trash`, created on first use — with **no confirmation prompt** (§5.12). A **name collision** in `.trash` never overwrites: the destination gets a **numbered part before the extension** — the first free name `name.1.ext`, `name.2.ext`, … The move is a same-directory **rename** (atomic; mtime preserved). **No-op when no image is displayed** — the waiting (R8), idle (R22), and image-gone (R23) states, and a live hold (R35/§5.11) whose file was deleted or renamed away externally: nothing to move, no overlay, no undo-slot change. After a **successful** move: the **undo slot** is filled (R37), the R30 overlay `deleted - Ctrl+Z to undo` shows for 1 s, and the display follows the **current mode** (delete is not a mode-selecting key) — **live:** stays live and displays the newest settled candidate ("one back"; the waiting state R8 if none; the hold ends — any keypress does, §5.11); **manual:** stays manual and the pin moves to the **newer neighbour** of the deleted image in the navigation list (§5.5 order) if there is one, else to the **newest** candidate — no candidates left → the pin is cleared and the waiting state (R8) shows (the image-gone state is for files that disappear on their own, not for a deliberate delete); **cycle:** stays in cycle mode, the slide **changes immediately** — newer neighbour, else newest — and the **cycle clock restarts**: the next deadline is `now + cycle time`, so the new slide is shown for a **full interval** (a deliberate exception to R28's not-reset rule). A **file target** (R21) follows ordinary directory-mode rules — including deleting the target file itself (the manual rule applies to the pin). On a **failed move** (rename error — permissions, a race): the file stays in place, the display is unchanged, the viewer enters **manual mode pinned to the displayed image**, the R30 overlay `delete failed` shows for 1 s, and one line goes to stderr (R13); the undo slot is **not** filled. The trash folder is **invisible to riview**: hidden and a subdirectory — never a candidate, never scanned (R5/§5.1). `--print` (R12) unaffected. (§5.12) |
| R37 | **Undo — `Ctrl+Z` (rev 1.10):** with the window focused, `Ctrl+Z` (Shift tolerated) **restores the last deleted image** — the **single undo slot**: the most recent successful delete's record (trashed path + original path), in-memory only, **one image deep**, overwritten by a newer delete, cleared by an undo (success or failure), lost on exit (§5.12). The file is renamed **back from `.trash` into the target directory under its original name**; if that name is occupied in the meantime (the file reappeared — e.g. regenerated by the pipeline), the **numbered-part rule** applies (`photo.png` → `photo.1.png`) — never overwrite. On success: the viewer switches to **manual mode pinned to the restored file** (exits cycle mode), the restored image displays **immediately — no settle wait** (file-target semantics, R21: the rename preserves mtime, so the file would otherwise wait out the settle window), the R30 overlay `undo - image restored` shows for 1 s, and the slot is cleared. When the trashed file is **gone** (the user emptied `.trash` or moved it out) or the move back **fails**: the R30 overlay `undo failed` shows for 1 s, the slot is cleared, one line goes to stderr (R13), and **display and mode are unchanged**. An **empty slot** is a silent no-op — no overlay, no stderr. As a bound key (R32) it dismisses an open keyboard help first, then executes; after a successful undo the display change updates an open prompt information overlay in place (R33). `--print` (R12) unaffected. (§5.12) |
| R38 | **Preview PiP mode (the DEFAULT since rev 1.11; `--no-preview` opts out):** a candidate whose lowercased name matches **`*.preview.<ext>`** (`<ext>` in the `--extensions` set, §5.1) is a **preview file**, and preview mode applies: (a) preview files are **never the main display** — excluded from selection (R1/R3/R4), the navigation list (R23/§5.5), the cycle list (R27/§5.7), and `Delete`'s reach (R36 acts on the displayed image, which is never a preview file); `--print` (R12) excludes them from the answer — what the GUI would display — unless `--no-preview` is given [P1]; (b) the **PiP (picture-in-picture) overlay** — a thumbnail-sized floating image over the canvas, anchored top-right (24 px margin [P2]); its DISPLAY size is **window-relative**: the preview aspect-fits into a box of **20 % of the canvas in both axes**, the scale **capped at 2× the preview's native resolution** — it grows and shrinks with the window and never exceeds twice its native size (upscaling allowed to the cap) [P3] — and shows the **newest settled preview file** (§4.3 order; several concurrent preview files → only the newest [P4]); it updates in place whenever a newer preview version settles (§5.3 unchanged — the settle machinery applies to previews too), keeps its last decoded frame while a rewrite is unsettled, on a failed decode (R7/R15), and while the displayed preview file is gone with a newer still-unsettled preview file present (the no-blink handoff bridge). While shown, the display **re-applies its size live during window drags** (a 50 ms poll — no re-decode; the next preview reload re-decodes at the new size) and a full-screen toggle re-decodes at the new box; and it **disappears only when no preview file exists any more** — on the first observation of the emptied preview set [P5, confirmed]; (c) the **main display** follows the non-preview candidates exactly per R1–R8 — it stays on the previous finished image during a generation and switches only when the finished image settles; the live-mode hold (R35) applies unchanged; (d) the PiP is independent of the display state and mode — it shows over live, manual, cycle, and the waiting state (R8) [P6, **amended rev 1.12**: *not* over grid view — the grid (R39) hides the PiP on entry and restores it unchanged on leave; **amended rev 1.13**: the grid hide is the DEFAULT — **`v` is active in grid view** and toggles a **session-persistent grid preview status** (default hidden, reset on relaunch — the D25 model): while the grid shows, the PiP follows that status (shown over the tiles when on — a newly settling preview pops it up; hidden when off), and the single-view state is untouched, restored on leave], in windowed and `--fullscreen` (R16 — the third canvas element) alike; the key **`v`** toggles it — a pure **visibility switch** (OFF preserves the decoded frame and slot state, ON restores it instantly within a synchronous rescan — no settle wait; the state-change-only feedback: the `preview on`/`preview off` R30 overlays appear only when nothing is visibly shown or hidden, §4.4/§5.13 — in grid view the same rule applies to the grid status, rev 1.13); it is otherwise **not interactive** [P7] — no key selects, navigates, pins, or deletes it, and it never resizes the window (R24); (e) a **file target naming a preview file** (R21) keeps its file-target semantics — displayed as the main image (pinned) and excluded from the PiP [P8]; preview detection uses the `--extensions` set [P9]. `--no-preview` turns every behaviour of this requirement off: preview files are ordinary candidates exactly as before rev 1.11 (`--preview` remains accepted as the explicit default). (§5.13) |
| R39 | **Thumbnail grid view (`t`, rev 1.12):** with the window focused, `t` (R18 conventions — bare key, Shift tolerated) **toggles the thumbnail grid** over the directory's settled images. **Entering** — from live mode, manual mode, the waiting state, or out of cycle mode (which exits first, the R27 pattern) — **pins the currently displayed image** (R23/R26 semantics; the waiting state has nothing to pin) and replaces the canvas content with the **grid**: one **tile** per settled candidate of the navigation list (§5.5), ordered **oldest → newest** — the top-left tile is the oldest image and the last tile the newest, so `Right` keeps its single-image meaning (newer) and `Left` older — laid out **row-major**, as many tiles as fit the current canvas (the window is never resized by the grid, R24; a full-screen toggle re-flows it). Entering **hides the PiP overlay** (R38 — unless the session grid preview status is on, rev 1.13) and the **prompt information overlay** (R33) — both are restored on leave (R38 [P6] amended — the OVERLAY treatment is what is restored unchanged; the PiP's slot kept settling underneath, so the restored frame is the latest one, §5.14); the keyboard help (R32) keeps its dismiss-then-dispatch rule. **Selection:** exactly one tile is selected (`grid selection`, §2); `Right`/`Left` move one tile newer/older, `Up`/`Down` one row — keeping the column; a **no-op when the column has no tile in the adjacent row** (the top row for `Up`; the bottom row, or a final row too short to contain the column, for `Down` — the column is never abandoned, rev 1.12.1) —, `Home`/`End` jump to the oldest/newest tile; **`PgUp`/`PgDn` page the selection one row less than the full view, column-keeping, clipped at the grid's ends** (the rev-1.13 addendum, the owner's bonus extra for very large grids: PgDn clips to the LAST ROW CONTAINING THE COLUMN — a short final row ends the column early — and is a no-op when the column has nothing below; deliberately absent from the help overlay); all clamped, **no wrap**; the **keyboard** scrolls the minimum that keeps the selected tile **fully visible** (a partially clipped selection is un-clipped, rev 1.12.1). The **selection indication** is a **4 px pale-yellow (`#ffffb5`) outline** around the selected tile's cell (widened from 2 px, rev 1.12.1) — the R30/R32/R33 accent, drawn explicitly via CSS, not the theme's selection/focus ring (§5.14; no pin-tile marker in v1). **Enter — and, rev 1.13, `t` — display the selected image** (an ordinary load — dual-buffered; the pin moves to it, manual mode) and **leave the grid**. Leaving with `Esc` **displays the pinned image** — the one from entry, restored without a re-decode when it is still the displayed version (dual buffer); `Esc` is the only revert path, and a `t`/`Enter` leave overwrites the pin (the revert target follows the last grid entry, rev 1.13/D27). In the waiting state (no candidates) the grid is **empty** — the canvas keeps the waiting message (the fourth R16 exception; entering pins nothing, the first leave re-displays whatever R1/R8 show). **Live:** the grid is re-derived from the navigation list on every rescan — newly settled images join at the newest end, deletions drop out, and the selection **follows its image**; when the selected image vanishes the selection moves to the closest tile at or before the old position (the §5.5 anchor philosophy). **No-ops in grid view:** `n`, `c`, `space`, `p`, `i`, `r`, `Delete`, `Ctrl+Z` — the single-image keys do not act on tiles (R30 feedback never fires for them here); **`v` is the exception (rev 1.13): it toggles the session-persistent grid preview status** — the PiP over the tiles when on (a newly settling preview pops it up), hidden when off; the state-change-only feedback rule applies (`preview on`/`preview off` only when the change is not visible by itself); the status is remembered for the session, reset on relaunch (the D25 model), and the single-view PiP state is untouched (restored on leave); `Ctrl+C` is a no-op when nothing can be copied — in grid view the pinned image is not displayed, so nothing can (R34); `q` quits; `f`/`Esc` keep their full-screen semantics (the R19 double-click toggle is **suspended** while the grid shows, §4.5); `h`/`?` show the **grid key list** (§5.14); `z`/`Shift+Z` rotate the tile size (R39/D25); **Ctrl+wheel steps the same ladder** (R43, rev 1.13 — clamped, no wrap). **Mouse (owner-confirmed during implementation):** a **single left click on a tile selects and opens it** — the exact semantics of `Enter` on an already-selected image: the pin moves to it and the grid leaves at once (the decode rides the leave rescan; a press off any tile is ignored) — and the **wheel scrolls the view freely** — pixel-granular: partial tiles may show at the viewport's top and bottom edges (rev 1.12.1) — (the viewport moves, not the selection; tiles that scroll into view decode on demand; the next keyboard movement un-clips the selection); the scrolls **animate** (R41, rev 1.13). A **right-click** opens the menu (R42, §5.15) — on a tile it first selects that tile. `--print` (R12) unaffected. (§5.14) |
| R40 | **`--grid` at startup (rev 1.12):** the flag `--grid` opens the window directly in **grid view**. The image a start **without** `--grid` would display — the **file target** itself (R21) or the **newest settled candidate** (R1) — is **decoded before the window maps** (the ordinary first-display decode box, §7.1), the ordinary R24 fit computation sizes the **pre-map default window** (`set_default_size`, the early-fit path — the fit pass is thereby satisfied, `fitted = True`, and never fires again), and the grid is laid out for that canvas. That image **is pinned from startup** — its decoded snapshot is kept, so `t`/`Esc` leave displays it **instantly** (no re-decode) and `Enter` on its tile is the same image; the selection starts on its tile (the newest tile — the same visible outcome). **Empty directory** (no image to pre-load): the window opens at the D11 pre-image default, the grid is **armed and unpinned** (the waiting message shows; all three leaves display the selection once candidates exist — there the ordinary **R24 fit pass fires** on that first displayed load, the pre-existing rule); a **failed startup decode** (R15) behaves the same (default size, pin kept, fit pass on the first success). `--fullscreen` combines — the window goes full screen first, the grid activates on top (the §7.1 order; the empty-grid waiting message is the fourth R16 exception); `--fit off` skips only the sizing. **Mutually exclusive with `--cycle`** (§4.2 — exit 2; both want the startup display). Inert in `--print` (R12) and with the desktop install flags (§4.2). |
| R41 | **Smooth grid scrolling (rev 1.13):** the grid's scroll movements **animate** (§5.14): the wheel's discrete notches and every **selection-movement** scroll — the cursor keys, `Home`/`End`, the right-click tile retarget (R42) — ease the pixel offset toward its target with an **ease-out** over **`GRID_SCROLL_MS` = 200 ms** (one duration, distance-independent); **rapid input retargets** — a new target during flight replaces the old one and the animation continues toward it (durations do not stack); **touchpad continuous deltas keep applying directly** (they are already smooth; revisit after the first implementation — the owner's C4); the **entry centring** and the **tile-size re-ensure** remain **instant**. All geometry rules (the minimal un-clip, the centring, the outline band, §5.14) hold at the animation's endpoints — only the trajectory changes. While an animation is in flight the tile-decode demand covers the animation's **target** window and is **re-aimed immediately** on every retarget (§12.5); a not-yet-decoded tile shows a **dark-grey placeholder** (`GRID_PENDING_COLOR`) instead of the canvas black (a failed decode keeps the standard gray box, R15). (§5.14, §12.7) |
| R42 | **Right-click menus (rev 1.13):** a **right-click** (single press, button 3) on the canvas — the image/letterbox in the single-image view, anywhere on the grid surface in grid view; the header bar excluded; windowed and `--fullscreen` (R16) alike; every windowed state — opens a **command menu** of the available functions (§5.15): every entry is an existing §4.4 function shown with its **key hint** and dispatched through the **exact key path** (the same semantics, the same R30 overlays, the same mode rules); items whose action would currently be a **no-op are hidden**; **no navigation items**. In grid view a right-click **on a tile first selects that tile** (the outline moves — the same selection-change path as the keys); a right-click **off any tile leaves the selection** where it is. (§5.15) |
| R43 | **Ctrl+wheel tile zoom (rev 1.13):** with Ctrl held, the wheel in **grid view** steps the tile size **up/down the D25 ladder** (64/128/192/256/384/512 px; wheel up = larger tiles), **clamped** at the ladder's ends (no wrap); `z`/`Shift+Z` clamp too (rev 1.16.1 — the wrap retired, D25 amended; in the grid view every ladder step re-lays out INSTANTLY, R63). The re-layout re-derives the geometry and **re-ensures the selection's window instantly** (the existing geometry-change rule — no animation). Bare wheel scrolling is unaffected. Grid-only: no effect in the single-image view. (§5.14) |
| R44 | **Startup hint (rev 1.13):** on every GUI start — the idle state (R22) included — after the window maps, a **5 s overlay `press h for help`** shows in the R30 position (the R30 visual family, the startup exception R30 now names; the **5 s lifetime is the rev-1.13 addendum** — `HINT_MS`, replacing the original 1 s: the hint is discoverability, not a keypress confirmation, and deserves the longer dwell; the R30 keypress messages keep their 1 s, and a keypress replacing the hint restarts at the standard 1 s); it is purely cosmetic and disappears after 5 s (an early keypress's R30 overlay replaces it in the slot, the last-wins rule). The flag **`--no-startup-hint`** suppresses it. `--print` (R12) never shows it (no window). |
| R45 | **Matrix membership & coordinates (rev 1.14):** the target directory's **matrix** (§5.16) covers every settled MAIN candidate whose embedded metadata yields BOTH a **prompt** and a **model** (the preview files excluded, R38 — a transient in-flight buffer must not pollute the cells; the matrix feeds the settled main candidates, §6.2) — the prompt per the R33 sources (§5.10: the `parameters`/`prompt`/`Prompt`/`Comment` chunk's prompt part, else the `dgl` `prompt = "…"` assignment), the model from the SAME chunk family: the `Model:` assignment of the A1111-style parameter line (the verified stable-diffusion.cpp convention — `Model: <model file name>` after the prompt line), else the `dgl` var block's `model_path = "…"` (its basename), else the image is **not a member** — the same class as a file with no prompt: foreign images, screenshots, thumbnails simply stay outside the matrix (no error, no guesswork). Extraction reads at most the first **64 KiB** of the file (`MATRIX_READ_BOUND`) — both backends (the direct sd-server and the lemond-forwarded one, the owner-confirmed identity: "it literally just runs sd-server and forwards the produced images") write the text chunks at the file head, before the pixel data (verified: offsets 33/2787 in a 1.87 MB image) — a candidate whose metadata lies beyond the bound is treated as metadata-less (in practice unreachable; the info overlay keeps its own 8 MiB bound, §5.10). Filenames are NOT parsed (`--fmt` shapes are irrelevant); nothing is written. The model string is the model FILE name, not rigen's friendly model id — irrelevant for grouping (consistent per model within a run) and never displayed (the coordinate overlay shows positions, R51). |
| R46 | **Matrix structure & order (rev 1.14):** a **cell** is the set of member images sharing one `(prompt, model)` pair — one session's `--count` batch, or the union of several sessions' images (the owner: one directory may hold several rigen sessions; identical pairs merge — **no session identity is tracked**, §10). Within a cell the images are ordered by **mtime** (the scan's `mtime_ns`, §5.1) — within one session that IS the batch order. The **prompt axis** and the **model axis** are each ordered by **first appearance** in the directory's chronology: the order the prompts were fed and the order the models were listed — independent of which backend loops prompts-first (direct sd-server) or models-first (lemond); a later session's new prompt or model appends to its axis. A cell with no member (a failed generation, a deleted image, a session combination that never produced that pair) is a **hole**: a coordinate position that exists in the system but has nothing to show. Uneven cells (differing `--count`s, partially overlapping model/prompt lists across sessions) are the normal case and are fully covered by the movement rules (R47). |
| R47 | **Matrix keys & movement (rev 1.14):** in the single-image views (live / manual / cycle — NOT grid view, where they are no-ops, §4.4), the matrix keys are: `Ctrl+Right` and `m` = **next model, same prompt**; `Ctrl+Left` and `M` = **previous model, same prompt**; `Ctrl+Down` = **next prompt, same model**; `Ctrl+Up` = **previous prompt, same model**; `b`/`B` = **previous/next batch image** (rev 1.16.1: the directions REVERSED — `b` = the previous/older entry, `B` = the next/newer; the owner: "Since we normally start at the newest image, it is awkward to have to press `Shift+B` to show other images in a cell. I think I want to reverse `b` and `B`, making `b` move to older images and `B` to newer ones"; flipped in BOTH views — the identical-actions rule) — the within-cell step (the next/previous entry of the SAME cell, the within-cell index ±1, clamped at the cell's edges: a silent no-op there — the `Left`/`Right` convention — and no overlay: the visible change is the feedback, the grid-keys/v pattern; the owner's addition: "`b`/`B` as in movement between *batches* (similar to `m`/`M`)"; the within-cell index is derived from the displayed image's position at move time — stateless). (Shift tolerated on all of them — the R18 convention.) From the displayed image's cell the move lands on the **neighbouring EXISTING cell** in that direction — **holes are skipped** (any number of empty coordinate positions) — **keeping the within-cell index** (the position in the cell's mtime list), **clamped** to the target cell's size — the same clamp discipline as `Left`/`Right` (the owner: "clamp at end, like `right`/`left` now do already"); an index beyond the target cell's last image shows that last image. At the axis end (no further existing cell that way) the key is a **silent no-op** — nothing is displayed, the `Left`/`Right` convention (R51) — and **no wrap-around**. A move is an ordinary display change: the target displays through the ordinary dual-buffer load (§5.4) and manual mode pins it; from cycle mode the key **exits cycle mode first** (the R27 pattern); from the waiting / idle / image-gone states (no displayed cell) it is a no-op. **The three movements are complementary**: the matrix axis keys move BETWEEN cells (holes skipped, index kept), `b`/`B` moves WITHIN the cell (clamped, never leaving it), and the plain `Left`/`Right` walk moves THROUGH the cells — it crosses their boundaries freely (a cell's images are contiguous runs of the flat navigation list, one run per contributing session). (The implementer's first within-cell answer was "no new key — `Left`/`Right` serves it"; the owner countered with `b`/`B` — D38.) |
| R48 | **Background indexing (rev 1.14):** the matrix is derived **in the background while the user already sees the first image** (the owner's ruling — not at startup-blocking, not at first press): an **idle-priority pass** (GLib idle, below paint/input, §12.12) starts when the directory context opens and processes **`MATRIX_IDLE_SLICE` = 25 files per idle slice**, extracting each candidate's coordinates under the R45 bound; freshly written files are page-cache-warm and cost ~nothing. The pass is **incremental and self-healing**: results are cached per **file version** `(path, mtime_ns, size)` (the §2 triple), so a rescan only ever extracts genuinely new or changed versions (the live poll tick costs ~nothing, and images arriving mid-generation join the matrix as they land), vanished files drop out, a changed mtime re-extracts. Budget: ~320 MB of bounded head reads for 5,000 files cold (NVMe < 1 s; warm < 100 ms) and **~1 MiB retained** — interned text references and small integers, orders below the grid's decoded-tile cache: **no LRU, no eviction** (D37). |
| R49 | **The indexing line (rev 1.14):** while a background indexing pass runs, a **persistent overlay line** in the R30 visual family shows in the **bottom-right corner** (its own spot — the PiP is top-right; transient 1 s R30 feedback cannot collide with it, since under the R50 rule any key that would raise one has already cancelled the queue and removed the `please wait` overlay): **`indexing 412/5000`** — files extracted so far over the current candidate count (new arrivals grow the denominator honestly). Updates are throttled to ~4 Hz (`MATRIX_INDICATE_MS` = 250 ms). The line is **purely about the indexing**: it appears when the pass starts, persists through pre-queue browsing AND through queue cancellations (the owner: "Cancel only removes the `please wait` message, the index line stays (because background indexing still continues)"), and disappears **only when the matrix completes**. It never carries queue state (the owner rejected the `— jump queued` marker as too technical — D38). No visibility threshold: a small or warm directory completes within the first slice or two and the line never becomes visible. |
| R50 | **The queued jump (rev 1.14):** a matrix keypress while the matrix is still indexing **queues** the move and pops up a **persistent overlay in the standard R30 position** — **`please wait, indexing in progress`** (the owner's wording; NOT a 1 s message — it stays on screen) — instead of acting. The overlay remains until either the **jump happens** (the pass completes → the queued move is applied automatically, resolved against the image displayed at that moment, and the overlay is replaced by the ordinary R51 coordinate feedback) or the queue is **cancelled** — whereupon ONLY the `please wait` overlay is removed; the indexing line stays (background indexing continues, R49). **Cancellation — the owner's uniform rule: every keypress or pointer interaction is CANCEL-THEN-PERFORM.** With a queued jump, ANY keypress or pointer interaction first cancels the queue (the `please wait` overlay disappears — the whole of the cancel feedback) and then performs its own action as usual (including its own R30 feedback, if any — the slot is free again); a matrix keypress therefore re-queues (the overlay re-appears unchanged — latest-wins: `m` then `M` queues previous-model; mashing `m` yields exactly one jump at completion), and every other key — `Left`/`Right`/`Home`/`End`/`n`/`p`/`c`/`space`/`Delete`/`Ctrl+Z`/`i`/`v`/`t`/`f`/`h`/`q`/`Up`/`Down`/`Esc` — cancels and acts. Pointer **clicks and scroll events** cancel; **pointer motion does not** (hovering is not interacting). Bare `Esc` in the plain single-image view — otherwise inert there (§4.4, code-verified) — is thus the explicit cancel key. **Passive events do NOT cancel**: new files arriving and the display following the newest in live mode, the R28 clock, rescan-driven updates — the live-watching flow (queue "next model", keep watching previews land, the jump fires from wherever the display has drifted) depends on this. The queued move is a **relative step** (axis + direction), never a target — targets do not exist before the matrix does; if at completion the current image has no cell or the axis has no neighbour that way, the queued move resolves to a **silent** no-op (R51) — the overlay simply disappears. GTK serializes key events and idle callbacks: cancel-vs-completion has no race — either order terminates cleanly (jump-then-`Esc`: the jump fired, the overlay showed the coordinates, `Esc` is inert; `Esc`-then-completion: nothing queued, the completion just dismisses the line). |
| R51 | **Matrix feedback & discoverability (rev 1.14):** every effective **axis** move — and every landed queued jump — shows the ordinary 1 s R30-family overlay with the **matrix coordinates**: **`model 3/10 · prompt 2/21`** (the cell's 1-based position on both axes, display order) — doubling as the "where am I" readout. The **`b`/`B` within-cell steps show NO overlay** — the visible change (the image swapping) is the feedback, the grid-keys/`v` pattern; the coordinates would be unchanged anyway. **Axis-end no-ops are SILENT** — nothing is displayed, exactly as `Left`/`Right` show nothing at the navigation list's ends (the owner's ruling); a `b`/`B` at a cell's edge is silent the same way. When the displayed image is **not a member** (or the directory offers no matrix at all), the move answers with the 1 s overlay **`no other models/prompts`** — the owner's wording, deliberately avoiding the term "matrix" in the user interface (the coordinate overlay, the `please wait` overlay, the indexing line and the help lines never use it either). The §5.9 help list carries the three matrix lines (20 lines total); the keys are **deliberately absent from the right-click menus** (R42's standing no-navigation-items rule) and are NOT hidden functionality (unlike R34/R32-addenda): navigation belongs in the help. |
| R52 | **Terminology (rev 1.15):** the linear thumbnail display (R39, §5.14) is renamed **thumbnail view** and the new matrix-arranged lattice (R53–R57, §5.17) is the **grid view** — the owner's naming ("For now, let's call them 'thumbnail view' and 'grid view'... thumbnails really are just a linear list of thumbnails, whereas the matrix forms a grid based on the arrangement of the data itself"), which also keeps "matrix" out of the user interface (R51). Every user-facing string updates: the help lines (`t  thumbnail view on/off`, the new `g  grid view on/off`), the §5.15 menu items (`show thumbnail view`, the new `show grid view`, `leave thumbnail view`), and the help-text constants. The SPEC section titles keep their numbers with the terminology noted (§5.14 remains the thumbnail view's home). |
| R53 | **The grid view: entry, leave, switching (rev 1.15):** `g` enters the grid view — the D27 leave model verbatim: entering **pins** the displayed image (the revert target; from live mode this exits live — the freeze; from cycle mode `g` exits cycle first, R27), `g` and `Enter` **accept-and-leave** (displaying the selected cell's shown image, ordinary dual-buffer load, manual pin), `Esc` **reverts** to the entry pin. `g` in the thumbnail view and `t` in the grid view **switch views directly** (the owner's ruling) — the same pin/accept/revert semantics, the entry pin unchanged by a switch. The **entry selection** starts on the displayed image's **cell** (the rev-1.12 re-entry pattern), falling back to the newest member's cell when the displayed image is a non-member or nothing is displayed. Entering hides the PiP and the info overlays, restored unchanged on leave (P6). **Entering while indexing queues**: `g` while the background indexing runs PINS the displayed image (live following stops — the owner: "pressing `g` pins the current image and live following stops, then the rest follows automatically"), raises the R50 sticky `please wait, indexing in progress` overlay, and queues the entry — at completion the grid enters with the selection on the pinned image's cell (a non-member pin falls back to the newest member's cell); any other keypress/pointer interaction cancels the queue (R50) while the PIN STAYS (the `g` already happened). While the grid view shows, `g` accepts-and-leaves (the `t` accept semantics). `--grid` (R40) opens the THUMBNAIL view (unchanged); the grid view has no startup flag in v1. |
| R54 | **The lattice (rev 1.15):** the grid view lays the matrix out as a FIXED lattice — one cell per `(prompt, model)` coordinate, **rows = prompts, columns = models** (the transpose, below, exchanges them), every coordinate PRESENT: a cell with members shows its top image; a coordinate with no image is an **empty cell** — a darker, fainter slot ("this is a space on the grid that currently does not have an image... maybe it will never be filled" — the owner) with a faint **dashed** outline (the shape distinction from the solid-outlined still-loading placeholder, `GRID_PENDING_COLOR`, colour-blind-safe); nothing is written inside it (no icon — with many holes an icon per cell becomes noise, the owner's call to try). **No axis labels** (the model names are too long — the owner); `i` identifies the position instead (R57). Columns and rows are at FIXED positions **relative to the lattice** — the columns never reflow (the original requirement: "it cannot float, columns and rows have to be in a fixed grid"); **the lattice AS A WHOLE is centred** in the viewport when it does not fill it — the leftover space pads equally per axis (the owner's refinement: "If the window is larger than what is required for the grid, wouldn't it be nicer to centre the grid? Imagine a fullscreen window and 4 model columns are stuck to the very left of the display") — a scrolling axis pads zero automatically. The content scrolls **freely on both axes** (pixel offsets, clamped to the padded bounds plus the outline overscroll band; the wheel scrolls vertically, `Shift+wheel` horizontally, touchpad deltas pan both axes directly — the C4 lesson; no snapping — the lattice is regular; rev 1.16.1: a press-hold-drag pans both axes too, R62). The tile size, ladder, `z`/`Shift+Z`/Ctrl+wheel zoom and the session tile cache are the thumbnail view's, shared (D25). `x` **transposes** rows and columns ("exchange"/the ×-switch — the owner) — session-persistent like the tile size, with a §5.15 menu entry; the selection TRANSPOSES with the grid (the selected cell is kept and mapped) and the selected cell is CENTRED after the re-layout (the owner's follow-ups). **Rev 1.17:** the axes are STICKY within a grid session — a deletion empties the affected cells but NEVER removes an axis coordinate or shifts any position (additions append as before); the emptied coordinates are pruned only at grid (re-)entry, and a deleted-then-regenerated prompt/model REFILLS its old position instead of re-appearing at the axis end — the never-reflow guarantee extends from additions to DELETIONS (nothing moves within a session; the owner ratified both consequences: "yes, I completely agree. Both are actually good, stable, comprehensible benefits"). The single view's coordinate counts may include emptied coordinates (accepted inflation). The within-cell image axis stays positional — deleting a mid-list image shifts the later indices (the recorded asymmetry: prompt/model coordinates are sticky, image coordinates are truth). |
| R55 | **Cells & stacks (rev 1.15):** a cell with several images is a **stack** — the tile shows the TOP image and the **count badge** (a small number in a circular overlay in the cell's top-right corner, `GRID_BADGE_COLOR` — a warm amber accent chosen to combine with the pale-yellow family, the implementer's default judged on screen; shown only for ≥ 2 images). Each cell's shown image follows one of two session-persistent states: **follow-newest** (the default — a newly landed image in a visible cell renews the tile live) or **pinned** to a version. Transitions: `b`/`B` with the selection on the cell cycles the shown image within the cell's mtime list (the single-view batch semantics, clamped at the cell's edges — silent no-ops there; rev 1.16.1: `b` steps to the OLDER neighbour, `B` to the NEWER — reversed with the single view, R47) and **pins** the cell (renewing stops for that cell only; cycling back to the newest does NOT un-pin); `n` re-arms **follow-newest for the selected cell**, `Shift+N` for **every cell** (the owner's addition); a grid (re-)entry resets every cell to follow-newest EXCEPT the entry cell, which is pinned to the entry image when that is a member (the owner's combination: "grid shows the latest image on each stack" + "the image from the stack that the user last saw"). `Enter` (and the click) opens the SHOWN image — whatever it is — with the ordinary pin; the within-cell index carries into the single view (the `b`/`B` walk continues from there). Non-member images are absent from the grid view (the thumbnail view remains their home). No delete/undo in the grid view (the §10 non-goal parity). **Rev 1.17:** the stack dimension is the arrangement's (R64); the SELECTION carries a within-stack position beside the cell; arrivals NEVER move the selection or scroll — a new image lands wherever it falls; the one live-tracking rule: the SELECTED cell, when FOLLOWING, makes a newly landed stack member the shown one and the selection's stack position moves to it (the owner: "if the selected cell gets a new member onto its stack, then that new stack member becomes the selected one and is shown"); a PINNED selected cell keeps its pin — the new member joins the stack and the badge grows, the shown image unchanged. |
| R56 | **Grid navigation (rev 1.15):** the selection is one cell (not a multi-select), indicated by the thumbnail view's 4 px `#ffffb5` outline — and it can rest on EMPTY cells (the fixed lattice's spatial mapping requires it): cursor keys move cell-by-cell along the VISUAL geometry — `Right`/`Left` = next/previous column, `Up`/`Down` = next/previous row, clamped at the lattice's edges, no wrap, transposed with `x` (visual geometry after a transpose — the owner: "otherwise it gets very confusing"). `Shift+cursor` moves to the **nearest cell in that direction that actually has an image** (skipping long stretches of holes — the owner; a silent no-op when none exists that way). `Home`/`End` = the start/end of the current VISUAL row; `Ctrl+Home`/`Ctrl+End` = the very first/last cell (top-left/bottom-right, the lattice's flat ends — the previous `Home`/`End` semantics, adopted). `PgUp`/`PgDn` page visual rows (the rev-1.13 column-keeping, clipping rule). `Enter`/`g` accept-and-leave (R53); the right-click selects a cell (B2) and opens it (the click opens — it cannot cycle, the owner). `n`/`Shift+N`/`b`/`B`/`x`/`i` are grid-view keys; `r`/`Delete`/`Ctrl+Z`/`Ctrl+C` are no-ops in the grid view; `c`/`space`/`p` are the grid SLIDESHOW switch (R60, rev 1.16). |
| R57 | **`i` in the grid view (rev 1.15):** with the selection on a cell — empty or not — `i` shows the position overlay: the coordinate line (`model 3/10 · prompt 2/21`), the cell's model file name, and the row's prompt text (both identities are known even for an empty cell); word-wrapped, persistent until `i` again (the R33 pattern), restored/hidden per the entry snapshot (P6). The grid view's overlay is rendered at **1.6 em** (the owner: "maybe start with twice of what you have now" — twice the first draft's 0.8 em), word-wrapped and NARROWED TO ITS CONTENT via `set_max_width_chars` at ~60 % of the canvas width (the owner: "the i overlay should narrow to something that fits (and word-wrap the prompt)"), elided beyond ~40 % of the height (the R33 binary search), and it FOLLOWS the selection on every navigation (the R33 update-on-swap pattern; the owner's find). In the thumbnail view `i` stays a no-op (unchanged). **Rev 1.17:** the coordinate line shows ALL THREE coordinates per the arrangement — with the shown member's model file name and the row's prompt text as applicable; under the hold (R65) it shows the held coordinate, which is what is shown. **Rev 1.17 (amended, the owner's alignment ruling):** the coordinate line reads in the ORGANIZATION order — (visual rows × visual columns × stack) — recomputed after every `d`/`x` (the default orientation reads `prompt 2/21 · model 3/10 · image 2/5`; transposed, `model … · prompt …`), amending the rev-1.15 `model · prompt` order; the line is the SHARED builder with the R66 position toast and the R10 header's empty-cell line (one builder — they cannot drift); the identity lines keep their stable order (the shown member's model name, then the prompt text). |
| R58 | **Thumbnail view amendments (rev 1.15):** `Home`/`End` in the thumbnail view now move to the **start/end of the current row** (the word-processor convention — the owner), NOT the oldest/newest tile; `Ctrl+Home`/`Ctrl+End` adopt the previous semantics (the very oldest/newest tile — the flat ends). On a short final row, `End` stops at that row's last existing tile (the PgDn clipping precedent). The no-op list grows by the single-view matrix keys (`m`/`M`/`b`/`B`/`Ctrl+←`/`→`/`↑`/`↓`); `n` stays a no-op in the thumbnail view (the re-use is the grid view's). The user-facing strings rename (R52): the help line, the menu items, the `GRID_HELP_TEXT` constant's header lines. |
| R59 | **Single-image view chords (rev 1.15):** `Ctrl+Home`/`Ctrl+End` in the single-image views are IDENTICAL to `Home`/`End` there — the jump to the oldest/newest settled image, pinned (R25) — the owner's symmetry ruling ("`Ctrl-Home`/`Ctrl-End` are identical to `Home`/`End` in single image view"). A new chord family matched before the bare-keys gate (the copy/matrix-chord pattern). |
| R60 | **The grid slideshow — the master switch (rev 1.16):** in the grid view, `c`/`space` **start the grid slideshow** and `p` **stops it** — for the WHOLE grid, every eligible cell at once. The switch is **session-persisted** (the owner: "let's make the switch session-persisted. Maybe some users don't like the cycling and `p` it once and expect it to remain paused") — default **ON** at launch, reset on relaunch; every grid entry begins with the slideshow armed (per the owner: "it would always start with cycling (after the initial 5s)"). `p` REVERTS every cell to its state image — the mid-cycle visuals are discarded and nothing is pinned (the owner's "reverts the whole grid to current behaviour — no grid slideshow"; the implementer's ruling ratified: pausing never mutates the shown-state — a mass-pin would be a viewing action leaving fingerprints on the data model). The effective toggles show the ordinary R30 overlay: **`cycle on`** (no time information — the owner's wording, distinguishing it from the single-view's `cycle on: {N}s`) and **`pause`**; the no-ops are SILENT (`p` when already off, `c`/`space` when already on — the single-view mirror). Scrolling and passive renewals are not switches. `--print` never shows it (no window). |
| R61 | **The per-cell auto-cycle (rev 1.16):** a cell CYCLES when it is a **stack** (≥ 2 images) and the slideshow is ON — its schedule arms at the last **TOUCH on that cell** (rev 1.16.1: the FIRST visible change after a touch = touch + `LATTICE_CYCLE_GRACE_S` + uniform(`LATTICE_CYCLE_MIN_S`, `LATTICE_CYCLE_MAX_S`) → **10–15 s**; the SUBSEQUENT changes = the previous change + uniform(MIN, MAX) → **5–10 s apart** — the owner: "after user action it takes longer before visible cycling than between image changes once cycling is active. So, first start of a visible image change after user action no earlier than 10s, but subsequent image changes could happen as early as 5s"; the grace re-arms on every touch). The SELECTED cell cycles TOO (the owner explicitly rejected the selected-cells-never-cycle rule: "No, it only stops cycling for 5s when you navigate **to** the cell, not while you are on. You need to keep acting via keys `b`, `i`, or right mouse click for the timer to reset"). TOUCHES: the selection **arriving** (any navigation to the cell), `b`/`B`, `i`, a right-click select, and `n`/`Shift+N` (the implementer's addition — they act on cells; `Shift+N` touches every cell); **NOT touches**: scrolling ("scrolling does not stop the slideshow" — confirmed) and passive renewals (new images landing). A touch clears the cell's visual cycle position — the tile renders its **state image** — and re-arms the schedule (the first change again at touch + GRACE + uniform); the advances then run at **uniform(`LATTICE_CYCLE_MIN_S`, `LATTICE_CYCLE_MAX_S`) = uniform(5, 10) s**, re-rolled per advance, **sequentially through the cell's mtime list, wrapping**; a new image **joins the rotation at the end** ("very similar to cycle mode in single image mode" — the owner). **The purity (the owner's core requirement: "the actual internal state of the grid does not change, it's just a visual cycling"):** the cycle positions live in a RENDER-ONLY map (`cell → visual index`), disjoint from the shown-state (R55); a selection or any touch snaps the tile back to the **state image** — the live follow-newest/pinned evaluation, never a frozen snapshot (a new image landing mid-cycle becomes the snap target for a follow cell); **`Enter`/the click open the state image, NEVER the slideshow's transient display** (the ratified consequence — the cycle is decorative; `b`/`B` re-syncs the user into the state model deterministically, the rotation order being the mtime list). The badge stays; `i` shows the cell's identity (unaffected by the cycle). The decode of each cycled-in image rides the on-demand pipeline (one decode per image, then the session cache holds it). **Rev 1.16.1 — the armed state:** a cell whose first change is still pending stores NO index — only its due time (`(None, next_at)` in the cycle map) — and keeps rendering its state image (the live follow-newest renewal preserved); the index resolves from the state image at the moment of firing (storing an index at arm time would freeze the display on a stale image when a new one lands mid-arm — the owner-ratified catch). The arm rolls ONCE at arm time (stored), never per tick. **Rev 1.17:** the hold (R65) interplay — engaging the hold stops the slideshow SILENTLY (the sweep is gated off while held); `c`/`space` restart it and release the hold; the `Enter`-opens-the-state rule is AMENDED for the hold layer only — under the hold `Enter`/`g`/the click open the HELD image, what you see; the slideshow's own decorative purity (the touch snaps to the state image) is unchanged. |
| R62 | **Pointer-drag panning (rev 1.16.1):** in the thumbnail view and the grid view, a left **press-hold-drag** on the canvas pans the view with the pointer. The press keeps its current semantics (the tile/cell under it is selected; the deferred-leave machinery arms as today); once the pointer moves ≥ `GRID_DRAG_THRESHOLD_PX` (6 px — the owner: "let's try 6px, I'll test once it's implemented") from the press point, the gesture becomes a DRAG: the offset follows the pointer 1:1 (the grid view on both axes, the thumbnail view vertically), clamped to the same overscroll band the wheel uses, re-laid-out per motion event (the wheel's cost). The release after a drag does NOTHING — no open, no leave (the pending leave and its 300 ms fallback are cancelled; a drag is navigation, not a click — the owner confirmed). A release without significant movement keeps today's click semantics exactly (the select-and-open on release, the deferred-leave mechanism). The cursor shows `grab` over the canvas and `grabbing` while dragging (the owner: "yes, add cursor feedback"). A fast second press after a drag is a fresh ordinary click. No inertia in this release (the wheel has none). The touchpad's existing direct panning is unaffected; the R19 double-click toggle stays suspended in both views; the slideshow keeps cycling during a drag (render-only, R61). The press state rides the EXISTING `Gtk.GestureClick` + `EventControllerMotion` pair (no new controllers — the §13.2 minimal-controller philosophy; the press holds an implicit grab, so motion keeps arriving outside the canvas and the release is routed back). **Post-implementation fixes (the owner's live-testing finds, same version):** (a) **the image opened MID-PRESS on a second drag attempt** — the deferred click-leave's 300 ms lost-release fallback fired while the user held the button starting a slow drag (the press re-armed the pending; the fallback had assumed a click's press→release cadence); the fallback now KEEPS WAITING while the press state lives — a hold is not a lost release. A genuinely lost release leaves the press state set forever; recovery is the stale-pending SELF-HEAL: a normal release always clears the pending before arming the leave, so a press arriving with the leave merely PENDING (no leave in flight) is the lost-release signature — the stale state drops and the press proceeds as a fresh click (the in-flight-leave absorption is untouched; the button-1-only gesture makes the two shapes unambiguous); (b) **the pointer stayed an arrow during the drag and only showed the hand after the release** — GTK keeps the press-time cursor during an implicit grab: mid-press `set_cursor` changes do not render on this stack (the release-time change did). The cursor is therefore a HOVER-model affordance: `grab` from the view's entry (the hand is present BEFORE the press, so the drag happens with the hand already showing), `grabbing` still attempted at the drag start, the default restored on leave — the hand's persistence while the view is active is the intended pannable-canvas affordance — SUPERSEDED by the follow-up below (the hover model was backwards on the real display); (c) a lost release during a DRAG (after the defuse) is caught by the motion handler's button-state check (the event's modifier mask carries the button state — with the button up the stale press drops instead of panning without a button; assume-held when the state is unavailable, the headless tests' controller=None); (d) a press on an EMPTY cell showed the hand but the release left it stuck — the cursor reset lived only on the drag path and inside the leave (an empty-cell press arms neither), so every non-drag release now returns the default unconditionally. **Follow-up (the owner's second live pass, same version):** the hover model proved BACKWARDS on the real display — the entry-time hand rendered (the hover resolution reaches the window) but the moment the button went down the implicit grab RE-RESOLVED the cursor from the grab widget's own setting (the window's is not consulted) and it fell back to the default arrow for the whole drag. The cursor therefore acts ONLY around the interaction and is applied on TWO layers at every transition: the widget level (the hover behavior) and DIRECTLY on the GdkSurface (`Gdk.Surface.set_cursor`) — what GDK actually renders — landing after the grab's own reset; NO idle hand (the default arrow until the press; `grab` from the press, `grabbing` from the drag start, the default back on the release — the owner's mental model exactly). |
| R63 | **Instant tile-size feedback (rev 1.16.1):** `z`/`Shift+Z`/Ctrl+wheel in the grid view re-layout INSTANTLY — every visible tile renders at the new size immediately (the pending-grey placeholder where the new size is not yet decoded — the owner's own suggestion: "Maybe use gray placeholder tiles in the new size"), and the decode demand follows at once. The rev-1.16 defects this fixes: (a) the grid view's `z` dispatched the thumbnail view's `_grid_resize`, whose refresh early-returns in the grid view — no relayout, no decode requests; the visible change waited for the next unrelated refresh (with the slideshow running, the next sweep advance — "it takes up to a second or two before anything visibly changes"); (b) a superseded decode batch's FIFO requests were still DECODED by the single worker before the new-size batch started (up to `GRID_DECODE_BACKLOG` wasted decodes). The fixes: ONE resize entry point dispatching per active view; `Decoder.cancel(gen)` drains the superseded requests from the FIFO at every generation advance (resizes and leaves alike — the first new-size tile then lands after at most the one decode already running); the ladder CLAMPS at both ends in every view (D25 amended — the owner: "clamp everywhere"; the wrap is retired); `z` in the grid view CENTRES the selection (matching the thumbnail view's `z`); Ctrl+wheel is untouched (ensure-visible, no centring — the owner: "Let's leave the `Ctrl+wheel` implementation as it is today (no centering). I am confident it can be added later easily. I need to test the behaviour."). The session tile cache keeps ALL sizes (D25) — stepping back reuses the old-size textures. |
| R64 | **The arrangement — the three dimensions, `d`/`Shift+D` (rev 1.17):** every member image has THREE coordinates — the **prompt**, the **model**, and its **within-cell index** `k` (the mtime position in its `(prompt, model)` cell's list). The grid view assigns them three roles — two **axes** (the lattice's columns and rows, swappable by `x`) and the **stack dimension** (what a cell's stack cycles: `b`/`B`, the badge count, the slideshow, follow-newest). `d`/`Shift+D` **cycle the stack dimension** images → models → prompts → images (`Shift+D` backwards; NO clamping — the dimension axis is a closed 3-cycle of roles with no ends, unlike every stepped axis, which is bounded like the zoom ladder — the owner's rationale, D46), `x` unchanged — all SIX orientations reachable (3 stack choices × 2 transposes). Under stack = model, the axes are prompt × image-index and a cell `(prompt P, index k)` holds ONE image per model — the k-th image of each model's list for P, ordered by the model axis's first-appearance order (an **empty slot** where a model has no k-th image); under stack = prompt, symmetrically model × image-index with the prompts' k-th images. All the stack machinery is DIMENSION-AGNOSTIC — the shown-state, `b`/`B`, `n`/`Shift+N`, the badge (the member count), the R61 slideshow and the touch rules apply to whatever the stack dimension is. "Older/newer" always means the axis order — first appearance (chronological, §5.16) for the prompt/model axes, mtime for the image axis — never alphabetical (alphabetical order mutates as values arrive and would shift existing cells, violating R54's append rule). **On a switch** (`d`/`Shift+D`): every per-cell shown-state, touch time, cycle position AND the hold (R65) RESET (the grid-re-entry precedent); the SELECTION SURVIVES via the full `(prompt, model, k)` triple mapped into the new arrangement — a selection resting on an EMPTY cell has no triple and keeps its VISUAL position (the coordinate under the outline may change); the selected cell is CENTRED after the re-layout (the `x` precedent). The arrangement is **session-persistent** like the transpose, reset on relaunch; a §5.15 menu entry. **Rev 1.17 post-implementation fix (the owner's find):** the reset carries the grid-re-entry precedent's ENTRY-CELL PIN — the selected cell is PINNED to the triple's image, so the EXACT (prompt, model, index) combination the user was looking at carries across the switch (a plain reset showed the landed stack's top — a DIFFERENT model's image: "it's showing the top of the stack which is the image for model 10. I would have expected the image for model 9 to show"); the identity is STICKY through consecutive `d` presses (each switch re-derives the triple from the pinned image); the triple derives from the STATE image (A-r64-1: a mid-cycle slideshow transient is decorative and dies with the switch's cycle-map reset — `d` behaves like a touch, snapping to the state image first, then carrying THAT identity). **Amended (the owner's ruling, still rev 1.17):** `d` NO LONGER blanket-resets the shown-states — the shown map REMAPS (every pin follows its image's triple into the new arrangement; on a collision the later-processed pin wins and the SELECTED cell's pin is applied last — it always wins), and an ENGAGED hold CARRIES: the held coordinate re-anchors to the anchor image's coordinate along the NEW stack dimension (the anchor = the selected cell's shown image — its held member while holding), so the selected cell keeps its image and the grid re-slices to the new plane through it (`d`³ while holding rotates the comparison plane through all three dimensions around one image — the owner's workflow). The touch and cycle maps still reset (the grace re-anchors). If the selected cell is a HOLE under the hold there is no anchor and the hold releases (A-r64-2, owner to ratify). `d`/`Shift+D` are grid-view keys — unbound elsewhere. |
| R66 | **The wayfinding toast (rev 1.17, amended per the owner):** a TOP-center transient overlay — the R30 visual family, the TOP edge 10 % down from the canvas top (the R30 mirror, `GRID_TOAST_TOP_FRAC`), 3 s auto-dismissal (`GRID_TOAST_MS`), a new toast replacing the text and restarting the timer (last wins — holding an arrow key follows the selection and lingers 3 s after the stop), no early dismissal on unrelated keys, purely cosmetic (the R30 rule). **The avoidance rule (the owner's visualization amendment):** the toast's top edge pushes BELOW the selected cell (+ `GRID_TOAST_GAP_PX` = 25 px — the owner: "make 25px instead of 10px") when the default band would cover it — the toast must not cover the cells the user is looking at; the trigger is an INTERSECTION test against the selected cell's viewport rectangle (vertical bands, full width — predictable: navigate near the window's top and the toast drops below the row; window, not grid row — scroll and centering accounted), evaluated at show time and fixed for the toast's lifetime (the R30 margin precedent; the next toast re-evaluates); the grid view only — the single view has no cell to avoid. **The SLIDE (the owner's beautification):** when the toast is already on screen and the new position differs, the box EASES to it over `GRID_SCROLL_MS` (200 ms — the R41 scroll speed), retargetable mid-flight (a new navigation redirects the running slide from its current position — durations never stack); a fresh appearance shows at the final position; the text swaps instantly; the hide cancels an in-flight slide. **The single-image view (the owner's extension, position amended):** the toast fires there too — the same coordinate line in the FIXED default order (`prompt · model · image`; the single view has no arrangement) on USER NAVIGATION (the flat walk, the matrix keys, the batch steps) when the image is a matrix member — and it SUPERSEDES the R51 coordinate overlay on the axis moves (the aligned order plus the image coordinate, no R30 coordinate text any more); non-members toast nothing (no coordinates). **Its position is the OLD BOTTOM PLACE** (the owner: "in single image mode, it needs to stay at the old bottom place" — the top would cover faces and headlines): the R30 feedback SLOT (the rev-1.14 coordinate overlay's home), with the R66 3 s lifetime — one slot, last-wins, no overlap with the keypress feedback. **Automatic display changes never toast** (the owner: "only user activity (navigation) can pop up the navigation toast, nothing automatic") — no slideshow cycle advances, no live arrivals, no `n`'s renewal-path display change. **ONE content — the NAVIGATION toast**: the **coordinate line at the current selection** in the ORGANIZATION order (R57 amended: rows × columns × stack — the part order conveys the axes; the owner: "replace the organisation toast just with the navigation toast. It shows the order of the axes, and it also primes the user to the position they are in now. We can use only the navigation toast" — the separate 'rows x columns x stacks' organization text is RETIRED). Fired on: `d`/`Shift+D` and `x` (the line at the mapped selection — the new organization + the position in one), **the grid ENTRY** (the owner's reversal: "it should show the current cell's navigation toast"), every selection CHANGE — **holes included, with the FULL address** (the owner's ruling: an empty cell is a vacant address, not an unknown one — "It's still on coordinate prompt 23, image 2, model 9"; the stack coordinate CARRIES from the last-shown image — the R47 within-cell-index precedent — so the line reads e.g. `prompt 23/23 · image 2/2 · model 9/10` on a hole; the carried value is the last-SHOWN stack coordinate, tracked on every refresh, so the toast never describes a vacant slot while pixels are on screen; the hole's stack denominator is the stack dimension's extent, the cell's own list being empty), `b`/`B` when the shown image moved, and `s`/`S` when engaged or stepped. **Suppressed while the `i` overlay is visible** (the coordinates are already on screen, larger, and follow the selection) — the arrangement switch still EXECUTES under `i`, only the toast is suppressed. **Amended (the owner's reversal):** the suppression is RETIRED — "The navigation toast should **always** appear. It's where I will look while I am navigating" — the toast is the glanceable now-position at the TOP while `i` is the persistent detail at the bottom; the arrangement switch still updates the `i` text in place. None in the thumbnail/single views, none in `--print`, none with an empty matrix (no members). Effective-only: clamped no-ops and non-moves show nothing. **Amended (the owner's find):** `s`/`S`/`Ctrl+S` anchor on a HOLE at the CARRIED stack position — stepping the z on a hole steps the grid like on every cell (the old anchors-nothing rule retired); while holding, the carried stack position IS the held coordinate (the invariant). |
| R65 | **The hold — `Ctrl+S` sync, `s`/`S` step (rev 1.17):** the grid-wide HELD COORDINATE on the current stack dimension — every cell shows its image AT ONE COMMON COORDINATE, or the honest **empty slot** where that coordinate has no image (absolute coordinates, no per-cell hole-skipping). **`Ctrl+S` (Shift tolerated) syncs without stepping**: every cell shows the coordinate of the SELECTED cell's shown member ("take what I'm looking at, apply it everywhere"); the selected cell's display does not move. **`s`/`S` — sync cells to older / newer**: step the held coordinate one along the held axis — and ENGAGE the hold from an unheld grid (the anchor being the selected cell's shown member's coordinate ± 1 — or, on an EMPTY cell, the carried stack position (the hole's address)); `s` = older, `S` = newer (the `b`/`B` pattern); clamped at the axis's ends, silent no-ops there (the `Left`/`Right` convention). **The held value is a plain AXIS INDEX** — meaningful because the R54 axes are sticky (a deletion empties cells without removing coordinates) — so the held coordinate ALWAYS EXISTS: the hold NEVER auto-releases; a fully emptied coordinate shows a completely empty plane, stepped out of with `s`/`S` (the owner's ruling). **While held**: an image landing exactly at the held coordinate POPS INTO its cell (the plane fills in live); everything else just extends stacks and badges underneath — the hold is a RENDER-LAYER value like the slideshow's, but user-driven and coherent; the badge keeps counting members; `i` shows the held coordinate naturally (it is what is shown); the header sources from the shown image. **`Enter`/`g`/the click open WHAT YOU SEE** — the held image, not the underlying state image (amending R61's state-image rule for the hold layer; the slideshow's decorative purity stands). **The slideshow stops silently on engage** (no `pause` overlay — R30's effective-only rule; the grid flipping is the feedback); `c`/`space` RESTART the slideshow and RELEASE the hold; `p` while held is a silent no-op (the slideshow is already off). **Release paths**: `Shift+N` (re-arm every cell + clear), a per-cell `b`/`B` (release + step the SELECTED cell from the currently SHOWN image — continuity, no teleport — landing PINNED per R55), `n` (release + re-arm the selected cell), `c`/`space`, and grid (re-)entry — the hold is TRANSIENT (not session-persisted; the deliberate asymmetry with the session-persistent arrangement, ratified). **Amended (the owner's ruling):** `d`/`Shift+D` NO LONGER release an engaged hold — the hold CARRIES across the switch, the held coordinate re-anchored to the anchor image's coordinate along the new stack dimension (the selected cell keeps its image; the grid re-slices to the new plane through it — R64). The hold survives `x`, navigation, scrolling, `z`/`v`/`i`. An EMPTY selected cell anchors at the CARRIED stack position — the hole's address's z (the owner's ruling: "If I am moving through the coordinate z, then that happens for all cells including the empty cell"; the old anchors-nothing rule predated the carried address and is retired); the CARRIED stack position (`_lattice_sel_k`) TRACKS the held coordinate — the invariant: while holding, they are one (the first draft's independent tracking produced a stale toast beside a flipped grid — the owner's find). `Ctrl+S` while held is a silent no-op (the selected cell already shows the held coordinate). Grid-view keys — unbound elsewhere; no R30 overlay (the visible change is the feedback). |

### 3.1 Non-functional

- **Language:** Python 3.10+, single executable file `./riview`, `argparse` + PyGObject only.
  **No pip packages** — GTK 4, libadwaita, and GdkPixbuf come from system packages
  (all present on the target system; §13.1).
- **Responsiveness:** directory scans and the UI run on the GTK main thread; image decoding
  runs on a dedicated worker thread so the window never freezes on large files (§12.5).
- **Read-only except delete (rev 1.10):** `riview` never writes, renames, or deletes anything
  in the target directory **except the delete feature**: the `Delete` key renames the
  displayed image into the hidden `.trash` subfolder and `Ctrl+Z` renames it back
  (R36/R37, §5.12) — the sole writes, both renames of the displayed image, nothing else.
  (`--install-desktop` writes per-user files under `XDG_DATA_HOME` — that is installation,
  not state; `--uninstall-desktop` removes them. The app itself keeps no state, rev 0.8.)
- **Deterministic selection:** §5.2/§5.3 are pure functions of (file stat data, wall/monotonic
  time) — unit-testable without a display (see `tests/test_riview.py`, §12.2). The
  window-fit geometry (§5.6) is likewise a pure function of (fit mode, image
  dimensions, monitor box, header height, scale factor), and the cycle target
  (§5.7) a pure function of (settled list, anchor, failed versions); the preview
  classification/partition and the PiP target (§5.13) are pure functions of (names,
  extension set) and (settled preview list); the grid geometry (§5.14) — columns,
  rows, and the scroll-to-selection mapping — is a pure function of (canvas size,
  tile size, list length, selection).

---

## 4. Command-line interface

```
riview [TARGET] [options]
```

`TARGET` is a directory (directory mode) or an image file (file target, R21);
it may be a `file://` URI (the desktop entry's `%U`, R20).

### 4.1 Arguments

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `TARGET` (positional) | path | none (see R22) | Directory to watch, or an image file (file target: the containing directory is watched and the view starts in manual mode pinned to the file, R21). No target: CWD when launched from a terminal, idle state in a GUI context (R22). |
| `--extensions` | comma list | `png,jpg,jpeg,webp,gif,tiff,tif,bmp` | Candidate extensions, lowercase, without dots. Case-insensitive on input. The empty list is a usage error. (`avif` and `svg` loaders exist on the target system and may be added here; they are not in the default set by design decision D4.) Filters selection *inside directories*; the target file of a file target stays a candidate even when its extension is not in the set (R21, §5.1). |
| `--stable-ms` | int ≥ 0 | `2000` | **Hold window** in milliseconds (§5.11); the **settle window** used by the display gate is 80 % of this value (§5.3, rev 1.9). `0` disables both (files display as soon as first observed, and the hold never triggers — for testing). |
| `--cycle-time` | int seconds ≥ 1 | `9` | Cycle time for cycle mode (R27/R28, §5.7): seconds between cycle advances. Minimum 1 (`0` or negative → exit 2). `Up`/`Down` adjust the value at runtime (±1 s, floor 1 s), during or outside cycle mode — while cycling an adjustment rescales the current interval (R28). Combinable with `--cycle`; when both give a time, `--cycle-time` takes precedence (rev 1.7.3 fix). |
| `--cycle [SECONDS]` | optional int seconds ≥ 1 (flag = default 9) | off | Enter cycle mode automatically at startup; the first slide is the **oldest** settled image (R29, §5.7). The optional value sets the **initial cycle time** (R28); **combinable with `--cycle-time`** — when both give a time, `--cycle-time` takes precedence (rev 1.7.3 fix). For a file target (R21) the first slide is the target file (the oldest-start rule does not apply, rev 1.7.4); inert in `--print` mode (R12). |
| `--poll` | float seconds, > 0 | off | Force polling mode with the given interval (R2). Also serves as the fallback interval when inotify is unavailable and this flag was given. |
| `--max-dim` | int px ≥ 0 | `0` | Absolute cap on the **longer side** of the decoded image, in pixels. `0` (default) means no cap beyond the decode-target scaling (§7.1). |
| `--fit` (synonym `--fit-window`) | `ratio` / `exact` / `off` | `ratio` | Window fit mode (R24, §5.6): how the window is sized to the first displayed image — `ratio`: the image's aspect ratio within the 80 % budget box (itself capped at the D15 COSMIC box, 1600×1200 logical px, until the upstream COSMIC clamping bug is fixed); `exact`: 1:1 logical pixels, capped at the screen minus the header; `off`: the D11 pre-image size only. Inert in `--print`/`--fullscreen`. |
| `--fullscreen` | flag | off | Start full-screen, image only: no header bar, no waiting-state text (R16) — the 1 s keypress-feedback overlay may still appear (R30), and the prompt information overlay may be shown (R33). Usage error (exit 2) when no target resolves (R22). |
| `--preview` / `--no-preview` | flag pair | `--preview` (on) | **Preview PiP mode (R38, §5.13) — the default**: files matching `*.preview.<ext>` (any `--extensions` extension, case-insensitive) are never the main display; the newest settled preview file shows as a picture-in-picture thumbnail in the canvas's top-right corner (sized to 20 % of the canvas, capped at 2× its native size; `v` toggles it), updating as new preview versions settle and disappearing when no preview file exists; the main display changes only when a non-preview image — the finished one — settles. `--no-preview` restores the pre-1.11 behaviour: preview files are ordinary candidates, shown in the main window. The option name deliberately matches `rigen --preview`, which writes these files (rigen spec §4.1/§6.10). Combinable with `--fullscreen`, `--cycle`, `--fit`, `--stable-ms`, …; `--print` follows the mode (preview files excluded unless `--no-preview`, §4.3); inert with `--install-desktop`/`--uninstall-desktop`. |
| `--grid` | flag | off | **Start in grid view** (R40, §5.14): the image a start without `--grid` would display (file target → itself, R21; else the newest settled candidate, R1) is decoded **before the window maps** and sizes the **pre-map default window** (the ordinary R24 fit — the early-fit path; the fit pass is thereby satisfied); the grid is laid out for that canvas and the image **is pinned from startup** — every leave (`t`/`Esc`/`Enter`) displays a real image; the selection starts on its tile. Empty dir → grid armed, waiting message, unpinned (the fit pass fires on the first displayed load). **Mutually exclusive with `--cycle`** (§4.2, exit 2). Inert in `--print` (R12) and with the desktop install flags (§4.2); combinable with `--fullscreen`, `--fit`, `--stable-ms`, `--extensions`, … Tile size starts at the default 128 px (D25 — not persisted across relaunches). |
| `--print` | flag | off | Headless query mode (R12): print the absolute path of the image `riview` would display (`none` if a directory has no candidates) and exit. No GUI, no settle wait. |
| `--install-desktop` | flag | off | Install the per-user `.desktop` entry + icon (R20), then exit 0. Headless. |
| `--uninstall-desktop` | flag | off | Remove the per-user `.desktop` entry + icon (R20), then exit 0. Headless. |
| `--version` | flag | off | Print version and exit. |
| `--help` | flag | off | Usage help. |

### 4.2 Validation (before any window or watcher is created)

- `--stable-ms` must be an integer ≥ 0; `--poll` a number > 0; `--max-dim` an
  integer ≥ 0; `--cycle-time` an integer ≥ 1 (R28); `--cycle` (with a value)
  an integer ≥ 1 (either → exit 2); when **both** `--cycle [SECONDS]` and
  `--cycle-time` give a time, `--cycle-time` takes precedence — no error (rev 1.7.3
  fix); `--fit` one of
  `ratio`/`exact`/`off` (any other value → exit 2).
- `--extensions` must parse to a non-empty set of non-empty tokens; tokens containing `/` or
  starting with `.` are rejected.
- If `TARGET` exists but is **neither a directory nor an image file** (extension not in the
  default set, R21) → exit **2**.
- If `TARGET` **does not exist** → exit **3** (fail fast; `riview` does not wait for a
  target to appear).
- `--print` is incompatible with `--fullscreen` (exit 2); **`--grid` and `--cycle` are mutually exclusive** (exit 2 — both select the startup display: a live/cycle start (R1/R29) vs a grid start (R40)).
- `--install-desktop` / `--uninstall-desktop` are mutually exclusive, and each is
  incompatible with `TARGET`, `--print`, or `--fullscreen` (exit 2).
- `--fullscreen` with no resolved target (no argument in a GUI context, R22) → exit **2**.
- All validation failures exit **2** with a one-line message on stderr, before any GUI work.

### 4.3 `--print` mode (R12)

- Prints exactly one line to stdout: the **absolute path** of the image `riview` would
  display — the newest candidate of a directory target, or the file itself for a file
  target — or `none` (directory target, no candidates).
- Applies the candidate rules of §5.1 (extensions, hidden, regular file) but **not** the
  settle window: a point-in-time answer. Scripts must not expect any deliberate delay,
  and a file that is still being written is reported as-is.
- Newest = greatest `st_mtime_ns`; ties broken by **byte-wise lexicographically greatest**
  file name (deterministic, locale-independent).
- Exit code `0` in all cases (an empty directory is not an error here; a missing target is
  exit 3, a non-image file target is exit 2).
- No target: the current working directory — **always**, regardless of launch context
  (CLI semantics; R22's context detection applies to the GUI only).
- `--print` is incompatible with `--fullscreen` (usage error, exit 2); other display options
  are simply ignored by it. It imports no GTK and needs no display (§13.3).
- Manual navigation (R23) does not affect `--print`: there is no viewer state in a separate
  process — it always answers the newest (point-in-time).
- `--print` follows the display mode (R38): preview files (`*.preview.<ext>`,
  §5.13) are excluded from the answer by default — it reports what the GUI would
  display: the newest **non-preview** candidate (a file target still answers
  itself, R21). `--print --no-preview` restores the pre-1.11 answer:
  preview-named files are ordinary candidates there.

### 4.4 Keyboard shortcuts (R18)

With the window focused, in windowed and full-screen mode alike (bare keys; Shift is
tolerated, so `Q`/`F` work too; any other modifier leaves the key unhandled — the
chord families `Ctrl+C`/`Ctrl+Z` (R34/R37), the matrix chords
`Ctrl+←`/`→`/`↑`/`↓` (R47, rev 1.14; Shift additionally tolerated on those),
and the hold chord `Ctrl+S` (R65, rev 1.17; Shift tolerated)
excepted; a
file target (R21) starts in manual mode pinned to the target file — this full
table applies from there):

In **thumbnail view** (R39, entered with `t` or `--grid`; called "grid view"
before rev 1.15 — renamed, R52), the **thumbnail-view keys** are
active — `t`/`Enter` display the selected image and leave (accept),
`g` switches to the grid view (R53),
`Esc` leaves and reverts to the pinned image, the cursor keys move the
selection, `Home`/`End` move to the start/end of the current ROW and
`Ctrl+Home`/`Ctrl+End` to the very first/last tile (rev 1.15, R58),
`PgUp`/`PgDn` page it (rev 1.13
addendum), `z`/`Shift+Z` rotate the tile size
(Ctrl+wheel steps it too, R43) — and the single-image
keys act as follows: `q`/`f`/`h`/`?`/`v` work as usual (`v` toggles the
session preview status, rev 1.13 — shared with the grid view, R54);
`Left`/`Right`/`Up`/`Down`/`Enter` are re-purposed by the view (§5.14);
`Home`/`End`/`Ctrl+Home`/`Ctrl+End` move the selection (R58); `n`/`c`/`space`/
`p`/`i`/`r`/`Delete`/`Ctrl+Z` are **no-ops** (the single-image keys do not
act on tiles); the matrix keys `m`/`M`/`b`/`B`/`Ctrl+←`/`→`/`↑`/`↓` are **no-ops**
too (the single-view matrix movement does not act on tiles, R47); `Ctrl+C` has nothing to copy (the pinned image is not
displayed) — a silent no-op (R34). Mouse: a single click on a tile selects and
opens it, the wheel scrolls the view freely (§5.14); the R19 double-click
toggle is suspended while the view shows (§4.5). The
normative key list is §5.14.

In **grid view** (R52–R59, rev 1.15, entered with `g`), the **grid-view keys**
are active — the cursor keys move the selection cell-by-cell along the visual
geometry, `Shift+cursor` jumps to the nearest cell with an image, `Home`/`End`
move to the row's ends, `Ctrl+Home`/`Ctrl+End` to the lattice's ends,
`PgUp`/`PgDn` page rows, `b`/`B` cycle the selected cell's stack, `n`/`Shift+N`
re-arm the auto-renew, `d`/`Shift+D` arrange by images / models / prompts
(R64, rev 1.17), `Ctrl+S`/`s`/`S` are the hold (sync) keys (R65, rev 1.17),
`x` transposes, `i` shows the cell's information
(R57), `Enter`/`g` display the shown image and leave (accept), `Esc` reverts
to the pinned image, `t` switches to the thumbnail view (R53), `z`/`Shift+Z`/
Ctrl+wheel rotate the tile size, `q`/`f`/`h`/`?`/`v` work as usual; `c`/`space`/
`p` are the grid SLIDESHOW switch (R60, rev 1.16) — and
`r`/`Delete`/`Ctrl+Z`/`Ctrl+C`/`m`/`M`/`Ctrl+←`/`→`/`↑`/`↓` are
**no-ops**. Mouse: a single click on a cell selects and opens it (it cannot
cycle a stack, R55), the wheel and touchpad scroll both axes freely (R54);
the R19 double-click toggle is suspended while the view shows. The normative
key list is §5.17.

In **cycle mode** (R27), every mode-selecting key — `Left`/`Right`/`Home`/`End`/`p`/`n`/`space` —
**exits cycle mode first**, then applies the semantics below; `f`/`Esc`/`r`/
double-click do not affect it; `Up`/`Down` adjust the cycle time (R28).
`Delete` is the exception on the success path — it keeps cycle mode running (the slide
changes immediately and the cycle clock restarts, R36); only a **failed** delete pins
(→ manual, R36). `Ctrl+Z` exits cycle mode via its manual pin (R37).

| Key | Action |
|-----|--------|
| `q` | Quit (exit 0). |
| `h` or `?` | **R32:** show the keyboard help overlay (§5.9) — all windowed states, windowed and full-screen alike. Stays until the next keypress; that keypress always dismisses it and, if it is a bound function key, executes it as usual (any other key simply dismisses). `h`/`?` only dismiss (no re-show). Dismisses an active prompt information overlay (R33 — the two never coexist). |
| `i` | **R33:** toggle the **prompt information overlay** (§5.10) — the generation prompt of the currently displayed image, or `no information`, all windowed states, windowed and full-screen alike. **Stays until `i` again**; every display change updates its text. No R30 feedback (the overlay is its feedback). Dismisses an active keyboard help overlay (R32 — the two never coexist). |
| `v` | **R38:** toggle the **preview PiP overlay** on/off (§5.13) — preview mode only, a no-op with `--no-preview`. A display key: cycle mode keeps running. The visible change is the feedback; the `preview on`/`preview off` overlays appear only when the state change is not visible by itself (nothing shown to hide / nothing to show). **In grid view (rev 1.13) `v` is active**: it toggles the session-persistent grid preview status (the PiP over the tiles; the single-view state untouched — §5.14). |
| `Ctrl+C` (window focused) | **R34 (hidden — not in the §5.9 help):** copy the **currently displayed image's prompt** — the same text the R33 overlay shows — to the **system clipboard** (Shift tolerated: `Ctrl+Shift+C` alike). R30 overlay `prompt copied` when a copy is actually performed; nothing to copy (no prompt / no displayed image) → no-op, no overlay, clipboard unchanged. Dismisses an active keyboard help overlay (R32) first. |
| `Ctrl+C` (terminal) / `SIGTERM` | Quit cleanly (exit 0, no traceback — the signal path; §11 case 22). |
| `f` | Toggle full screen ↔ windowed, both directions. |
| `Esc` | Leave full screen. No-op in windowed mode without grid view. In grid view the **stack walk** (R18): the last-entered layer is peeled first — full-screen grid → `Esc` returns to the windowed grid → `Esc` leaves grid view; windowed grid → `Esc` leaves grid view (the pinned image displays). |
| `Left` | Step one image **older**, then **pin the result** (R23, §5.5). In live mode this exits live mode — a step that can't resolve (single image, or nothing older) still pins the display. Works from the image-gone state: it steps from where the image was (the pin remembers its mtime). In grid view: **selection one tile older** (clamped, no wrap; §5.14). |
| `Right` | Step one image **newer**, then pin (R23, §5.5). In live mode the step never changes the display (you are at the newest end) — the key **pins the current display**: the "freeze the stream" action. As `Left` from the image-gone state and mid-rewrite. In grid view: **selection one tile newer** (§5.14). |
| `Home` | Jump to the **oldest** image, then pin the result (R25, §5.5) — absolute, no position needed. Exits live mode even when the oldest is already displayed (pins in place). Recovers the image-gone state on the oldest (stays manual). In grid view: **select the oldest tile** (§5.14). |
| `End` | Jump to the **newest** image, then pin (R25, §5.5) — unlike `n`, does **not** resume live following. In live mode it pins the current display (freeze). Recovers the image-gone state on the newest. In grid view: **select the newest tile** (§5.14). |
| `p` | **Pause:** pin whatever image is displayed, no movement attempt (R26, §5.5) — the pure freeze; the only key that pins without moving. No observable effect in manual mode, the image-gone state, or the waiting state. |
| `n` | Return to the **newest** image and resume live following (R23, §5.5) — including out of the image-gone state. No-op when already in live mode. The **only** key that leaves manual mode. Exits cycle mode (R27). |
| `c` | **Start cycle mode** — the slide show (R27, §5.7): from the currently displayed image, advance to the next newer settled image every cycle time, wrapping from the newest to the oldest. No-op in the idle state and while already cycling. |
| `space` | **Toggle cycle ↔ pause** (R31, §5.7): while not cycling it acts as `c` (start the slide show — overlay `cycle on: {N}s`); while cycling it acts as `p` (stop the cycle and pin the current slide — overlay `pause`). No-op in the idle state (its dispatch is a no-op — no overlay). |
| `Delete` | **Delete to trash (R36, §5.12):** move the currently displayed image into the target directory's `.trash` folder (created on first use; a collision gets a numbered part — never overwrite). No confirmation. Overlay `deleted - Ctrl+Z to undo` (1 s) on success; a failed move → overlay `delete failed` (1 s) + one stderr line + **manual pin** at the unchanged display. Mode-transparent on success: live stays live (the newest settled displays — "one back"), manual steps to the **newer neighbour** (else newest) and pins, cycle changes the slide immediately and **restarts the cycle clock**. No-op when no image is displayed (waiting / idle / image-gone / a hold on an externally deleted file). Does not exit cycle mode. |
| `Ctrl+Z` | **Undo the last delete (R37, §5.12):** move the last deleted image back from `.trash` to its original name (numbered part if the name was retaken), switch to **manual mode pinned to it**, display it **immediately** (no settle wait), overlay `undo - image restored` (1 s). Trashed file gone / move failed → overlay `undo failed` (1 s), slot cleared, display unchanged. Empty undo slot → silent no-op. Single slot, in-memory only. Exits cycle mode (manual pin). |
| `Up` | **Increase the cycle time by 1 s** (R28, §5.7) — during or outside cycle mode; while cycling it **rescales the current interval** (elapsed time preserved, R28); no other effect. In grid view: **selection one row up** (§5.14) — the cycle-time adjustment is unavailable while the grid shows. |
| `Down` | **Decrease the cycle time by 1 s** (R28), minimum 1 s (no effect at the minimum); while cycling it rescales the current interval (R28). In grid view: **selection one row down** (§5.14). |
| `r` | Re-fit the window to the **currently displayed** image per the `--fit` mode (R24, §5.6). No-op in `off` mode, in the waiting/idle/image-gone states, and in `--fullscreen`. **No-op in grid view** (R39): the grid never resizes the window (D24). |
| `t` | **Toggle the thumbnail grid view** (R39, §5.14): entering pins the displayed image (from cycle mode it exits cycle mode first, R27) and shows the grid over the canvas; leaving with `t`/`Esc` restores the pinned image. `--grid` starts there (R40). The §5.14 grid key set governs while it shows; the single-image keys are no-ops (the grid-view note above). |
| `Enter` | In **thumbnail view**: display the **selected** image (ordinary load, manual pin) and leave the view (R39, §5.14). In **grid view** (rev 1.15): display the selected cell's SHOWN image (ordinary load, manual pin) and leave (R53/R55); a no-op on an empty cell. Elsewhere: unbound (no effect). |
| `g` | **Grid view (R53, rev 1.15):** in the single-image views, enter the grid view — pin the displayed image, the selection starts on its cell; while the background indexing runs, pin + queue the entry (the R50 please-wait overlay; at completion the grid enters on the pinned image's cell). In the thumbnail view: switch directly to the grid view (the entry pin unchanged). In the grid view: accept-and-leave — display the selected cell's shown image (the `t` accept semantics; a no-op on an empty cell). |
| `x` | **Grid view (R54, rev 1.15):** transpose rows and columns ("exchange" — the owner) — session-persistent; after the re-layout the selection's cell is made visible (the minimal-un-clip scroll). Menu entry too (§5.15). Elsewhere: unbound (no effect). |
| `d` / `Shift+D` | **Grid view (R64, rev 1.17):** cycle the **arrangement** — the stack dimension rotates images → models → prompts (`Shift+D` backwards), WRAPPING (no clamping — the dimension axis is a closed 3-cycle of roles with no ends, unlike the bounded stepped axes, D46); `x` still swaps the two spanned axes (six orientations). On every switch the touch and cycle positions reset; the shown-state PINS REMAP (they follow their images' triples), the selected cell is pinned to its shown image, and an ENGAGED hold CARRIES (re-anchored along the new stack dimension — the comparison plane rotates around the selected image, R64/R65). The selection survives via the `(prompt, model, k)` triple (an empty-cell selection keeps its visual position) and is re-centred. Session-persistent, reset on relaunch. Menu entry too (§5.15). Elsewhere: unbound (no effect). |
| `Ctrl+S` | **Grid view (R65, rev 1.17):** the hold — **sync cells (hold)**: every cell shows its image at the SELECTED cell's shown member's coordinate (no stepping). A chord family matched before the bare-keys gate (Shift tolerated). While held: a silent no-op. Releases via `Shift+N`/`b`/`B`/`n`/`c`/`space`/grid re-entry; `d`/`Shift+D` CARRY it (re-anchored along the new stack dimension, R64/R65). No R30 overlay (the visible change is the feedback). Elsewhere: unbound (no effect). |
| `s` / `S` | **Grid view (R65, rev 1.17):** **sync cells to older / newer** — step the held coordinate one along the stack dimension's axis (clamped, silent at the ends), ENGAGING the hold from an unheld grid (anchored at the selected cell's shown member's coordinate). `s` = older, `S` = newer (the `b`/`B` pattern; the axis order = first appearance / mtime, R64). Engage-and-step, so never a no-op action. No R30 overlay (the visible change is the feedback). Elsewhere: unbound (no effect). |
| `Ctrl+Home` / `Ctrl+End` | **Thumbnail and grid views (R56/R58, rev 1.15):** the very first/last tile (thumbnail view — the pre-1.15 `Home`/`End` semantics) and the very first/last cell (grid view — top-left/bottom-right). **Single-image views (R59, rev 1.15):** identical to `Home`/`End` — the oldest/newest settled image, pinned. A chord family matched before the bare-keys gate. |
| `z` / `Shift+Z` | In **thumbnail view**: rotate the tile size — `z` ascending 64 → 128 → 192 → 256 → 384 → 512 px (the 384/512 rungs are the rev-1.13 addendum, D25), `Shift+Z` descending (wrapping); default 128, session-persistent, reset on relaunch (R39/D25, §5.14). In the **grid view**: the same ladder, shared (R54). Elsewhere: unbound (no effect). |
| `m` / `M` | **Matrix (R47, rev 1.14):** next / previous **model**, same prompt — the letter form of `Ctrl+Right`/`Ctrl+Left`. An ordinary display change (dual-buffer load, manual pin); from cycle mode it exits cycle mode first (R27). No-op in grid view, in the waiting/idle/image-gone states, when the displayed image is not a matrix member (`no other models/prompts`, 1 s), and at the model axis's end (a **silent** no-op — the `Left`/`Right` convention, R51). While the matrix is indexing the `please wait, indexing in progress` overlay appears and the move is queued (R50). |
| `b` / `B` | **Matrix (R47, rev 1.14; rev 1.16.1 reversed):** previous / next **batch image** — `b` = the older entry, `B` = the newer (flipped in both views); the next/previous entry of the SAME cell (same model & prompt), the within-cell index ±1, clamped at the cell's edges (a silent no-op there — the `Left`/`Right` convention); no overlay (the visible change is the feedback). The within-cell walk the axis keys don't do. Same grid-view/state no-ops, cycle-exit and queue rules as the other matrix keys. |
| `Ctrl+Right` / `Ctrl+Left` | **Matrix (R47, rev 1.14):** next / previous **model**, same prompt — the chord form of `m`/`M` (Shift additionally tolerated). Same movement, clamping, no-op and queue rules. |
| `Ctrl+Down` / `Ctrl+Up` | **Matrix (R47, rev 1.14):** next / previous **prompt**, same model (Shift additionally tolerated). Same movement, clamping, no-op and queue rules; the axis end is a silent no-op (R51). |

The **effective** keypresses `c`/`p`/`n`/`Up`/`Down`/`space` show a brief (1 s)
on-canvas overlay message — `cycle on: {N}s` / `pause` / `newest live image` /
`cycle: {N}s` — in windowed and full-screen modes alike (in full screen the
header is hidden, R16; in windowed mode the header keeps its persistent
status alongside the transient overlay, R30, §5.8). `Delete`/`Ctrl+Z` (R36/R37) show
their overlay on success **and** failure — `deleted - Ctrl+Z to undo` / `delete failed` /
`undo - image restored` / `undo failed`; their no-ops show nothing.

**Grid-view keys (rev 1.12)** — `t`, the cursor keys + `Home`/`End`, `Enter`,
`z`/`Shift+Z`, and the rev-1.17 keys `d`/`Shift+D`/`Ctrl+S`/`s`/`S` — show
**no R30 overlay**: the visible change (the grid
appearing/disappearing, the selection moving, the tile size changing) is the
feedback, the R38 `v` pattern.

With the window focused in **grid view**, the §5.14 normative text governs the
exact behaviour; the table above describes the single-image modes.

### 4.5 Mouse (R19)

| Gesture | Area | Action |
|---------|------|--------|
| Left double-click (two presses within 400 ms) | The canvas — the image and/or the black letterbox (the header bar is excluded) | Toggle full screen ↔ windowed, both directions (same as `f`). **Suspended while the grid shows** (R39): in grid view a **single left click on a tile selects and opens it** — the exact semantics of `Enter` on an already-selected image (the pin moves, the grid leaves **on the click's release** — the rev-1.13 fix: the leave defers to the click gesture's release, one idle tick after it, because tearing the tile tree down during the press breaks GTK's active-state accounting (the 'Broken accounting of active state' warning, the owner's long-session find); a fast second press whose predecessor's leave is still pending is **absorbed**; the decode rides the leave rescan; an off-tile press is ignored), and the fast second press of a double-click is **absorbed** (the detector is reset — no accidental full-screen toggle; `f` remains the full-screen key in grid view). The **mouse wheel** scrolls the grid view freely (§5.14) — it moves the viewport, not the selection. |
| Left press-hold-drag (movement ≥ `GRID_DRAG_THRESHOLD_PX` = 6 px between press and release) | The canvas in the thumbnail and grid views (R62, rev 1.16.1) | **Pan the view** 1:1 with the pointer (the grid view on both axes, the thumbnail view vertically), clamped to the wheel's overscroll band; the press selects the tile/cell under it as today; the release after a drag does NOTHING (no open, no leave); a release without significant movement keeps the ordinary click semantics (the select-and-open on release); the cursor is `grab` on the canvas, `grabbing` while dragging. A fast second press after a drag is a fresh ordinary click. No inertia. The touchpad pans as before; the double-click toggle stays suspended in both views. |

### 4.6 Launch context & idle state (R22)

With no `TARGET` argument the GUI falls back on the **launch context**:

| Context | Behaviour |
|---------|-----------|
| Terminal | Watch the current working directory (the historical default, D2 rev 1). |
| GUI (app menu, panel, …) | **Idle state**: black canvas, wrapped centered white message (R22 text), header subtitle `no file`. No watcher, no decoder. `q`/`f`/`Esc` remain active. |

- **GUI context ⇔ `DESKTOP_STARTUP_ID` is set, or the process has no controlling terminal**
  (opening `/dev/tty` fails). Presence of `DESKTOP_STARTUP_ID` is a *sufficient* condition
  (startup-notification launchers set it per launch); a missing controlling terminal is the
  general case for session-spawned processes. This is a documented **convenience heuristic**,
  not a contract, with two known misclassifications: a terminal launch under a pty-less
  sandbox sees the idle message (it says how to pass a directory), and a pty-allocating
  launcher watches its own CWD — usually `$HOME`, where the non-recursive scan typically
  finds no images, so the failure is soft.
- `--print` never consults the context (§4.3); `--install-desktop`/`--uninstall-desktop`
  never consult the context either.
- `--fullscreen` with no resolved target is a usage error (exit 2): a full-screen idle state
  would be a pure black screen, since R16 hides the waiting text.

### 4.7 Desktop entry (R20)

- `--install-desktop` (headless, exit 0) writes, per user, no root:
  - `$XDG_DATA_HOME/applications/com.lemonade.riview.desktop` (default `$XDG_DATA_HOME` is
    `~/.local/share`), and
  - `$XDG_DATA_HOME/icons/hicolor/scalable/apps/com.lemonade.riview.svg` — the icon is
    embedded in the script as a string constant and written out here (single-file property
    preserved, D6).
  Both are idempotent overwrites. No `update-desktop-database` call is needed: file
  managers and the app grid watch these directories.
- The entry: `Type=Application`, `Name=riview`, `Comment=Reloading image viewer`,
  `Exec=<absolute path of the riview script> %U`, `Icon=com.lemonade.riview`,
  `Terminal=false`, `Categories=Utility;Viewer;Graphics;`,
  `MimeType=inode/directory;image/png;image/jpeg;image/webp;image/gif;image/tiff;image/bmp;`.
- `%U` delivers `file://` URIs; `riview` accepts URIs as `TARGET` (directory → directory
  mode, image file → file target, R21). If several URIs are ever passed, the first
  wins (file managers pass one in practice).
- `--uninstall-desktop` removes both files; if neither exists, a note goes to stderr and the
  exit code is still 0 (idempotent).
- The window's own icon is `com.lemonade.riview` when the icon is installed (so the
  decoration matches the menu), falling back to `image-x-generic` otherwise.

---

## 5. Selection & display semantics

### 5.1 Candidates (R5)

A path in the target directory is a candidate iff all hold:

1. `stat(path)` (following symlinks) is a **regular file** (symlinks to regular files count;
   broken symlinks are skipped and may become candidates later — rescans self-heal).
2. The file name is **not hidden** (does not start with `.`).
3. The file's extension (text after the final `.`, lowercased) is in the `--extensions` set.
   Files without an extension are not candidates.
4. The path is in the target directory itself — **no recursion** into subdirectories.

For a **file target** (R21) the scan is over the *containing* directory and covers
**all** of its candidate entries, with the target file included as a candidate **even
when its extension is not in the `--extensions` set** (the target file's own extension
bypasses the filter; its extension must be in the *default* set — §4.2).

In **preview mode** (R38, `--preview`) the candidate set is **partitioned**: candidates
whose lowercased name matches `*.preview.<ext>` (`<ext>` in the set) are **preview
files** — they remain candidates (the §5.1 rules and the settle machinery, §5.3, apply
to them unchanged) but are excluded from the main selection and drive the PiP overlay
instead (§5.13). A file target whose own name matches the pattern is exempt (the
explicit file wins, as with the extension bypass above).

### 5.2 Ordering, the newer-only rule, and in-place updates (R3, R4)

- **Newest** = greatest `st_mtime_ns` (nanosecond resolution).
- **Switching files:** the display switches to a *different* path only if its `mtime_ns` is
  **strictly greater** than the current snapshot's. Equal mtimes (ties) **keep the current**
  image. The display therefore never moves backward in time — an old file copied in with
  `cp -p` never steals the display.
- **Same path:** if the displayed path's `(mtime_ns, size)` differs from the snapshot (an
  in-place update), it reloads — regardless of whether the new mtime is older or newer
  (R4). A rewrite that changes neither mtime nor size is undetectable and not required to
  update (out of scope).
- **Current path gone** (deleted or renamed away), **or the current version still settling**
  (in-place rewrite): live mode **holds** the last decoded frame (R35, §5.11) — no immediate
  jump to another candidate, no waiting state. The hold ends per §5.11: restoration of the
  same path, a strictly newer settled candidate, or hold-window expiry → the previous live
  behavior (newest settled candidate, else the waiting state).
- The tie-break rule of §4.3 (greatest name) is used **only** by `--print`, which has no
  "current" to keep.
- **Manual navigation (R23, §5.5):** the newer-only rule governs *live* following only.
  For a display pinned by the user it is suspended — a newer file settling does not
  displace the pinned image until `n` (or until the pinned file ceases to be a candidate).

### 5.3 Settled (R6)

Two durations are derived from the single `--stable-ms` option (rev 1.9 — the name is kept
deliberately: it sizes how long an image is held "stable" and how stable a rival file must
be):

- **settle window = 80 % × `--stable-ms`** (default 1600 ms) — the display gate below;
- **hold window = `--stable-ms`** (default 2000 ms) — how long live mode holds a displayed
  frame whose version has ceased to be a settled candidate (R35, §5.11).

The 20 % gap guarantees that a successor published at the same instant its predecessor
ceases to be settled (rigen's preview lifecycle) becomes displayable *before* the hold
expires; the §5.11 replacement-first ordering makes the equality case safe regardless of
rescan-tick jitter.

Per-path observed state is kept in memory: `(mtime_ns, size, last_change_mono)`, where
`last_change_mono` is the monotonic timestamp at which this viewer last observed a change of
`(mtime_ns, size)` for that path (including first sighting).

On each rescan, for every candidate:

- if its `(mtime_ns, size)` differs from the observed state → update the observed state and set
  `last_change_mono = now` (monotonic clock);
- otherwise → keep `last_change_mono`.

A candidate is **settled** iff **both** hold (with **settle window = 80 % × `--stable-ms`**):

```
(now_mono  − last_change_mono) ≥ settle window      (observed quiet)
(now_wall  − mtime_wall)     ≥ settle window        (self-reported quiet)
```

- The **observed quiet** condition guards against writers that emit inotify events in bursts
  during a multi-part write (the file keeps changing across rescans, so it never settles early).
- The **mtime age** condition gives a fast path at startup (a file whose mtime is already older
  than the window is settled immediately on first sighting) and guards against a writer that
  updates content without mtime movement being observable between two rescans.
- `--stable-ms 0` makes both conditions vacuously true (settle window 0): display on first
  observation; the hold window is likewise 0 and the hold (§5.11) never triggers.
- The two conditions use **different clocks on purpose**: wall time compares against the file's
  own mtime; monotonic time measures *our* observation. Neither is trusted alone.

**Worked example (defaults: hold window 2000 ms, settle window 1600 ms):** a 2 MB PNG is written over ~300 ms in a burst of
inotify events. First sighting at t=0 (mtime ≈ t=0.3 s). Rescans at t≈0.2, 0.4, … observe the
size growing → `last_change_mono` keeps resetting. Write finishes; from t≈0.5 s the file is
static. At the first rescan with `now_mono − last_change_mono ≥ 1.6 s` **and**
`now_wall − mtime ≥ 1.6 s` (t ≈ 2.1 s) it settles and is displayed. Total latency after the
writer's last byte: ≈ 1.6 s + one coalesce interval (200 ms) + decode time.

### 5.4 Load & swap — the dual buffer (R7, R15)

- If the best settled candidate's file version differs from the current snapshot → a decode
  request is issued (§12.5).
- **Success:** the picture, header info (windowed mode only, R16), and snapshot are
  swapped in one main-thread step.
- **Failure:** the visible image is **untouched**. The failed file version
  `(path, mtime_ns, size)` is recorded; stderr receives one line naming the file and the error.
  That version is never retried; if the file changes again (new version) it is eligible again.
  If no image was on display yet, the waiting state's text becomes
  `Could not load <name> — see stderr` (the text is not shown in `--fullscreen`
  mode, R16).
- Only **one** decode request is in flight at a time; a newer request supersedes a pending one
  (its result is discarded via the generation counter, §12.5).

### 5.5 Manual navigation (R23, R25, R26)

The **navigation list** is the target directory's **settled** candidates (§5.3) in
navigation order (the §4.3 order: greatest `st_mtime_ns`, ties → byte-wise greatest
name), index 0 = newest. **Settled-only, by design:** an image still inside its settle
window can never be landed on, so navigation can never put a half-written file on the
display (design goal 2, §1). In practice this is rarely felt: files still being written
are the *newest* ones, i.e. the end you walk *toward*, not from.

**Two-phase keys (rev 1.5):** every movement keypress (*`Left`*, *`Right`*,
*`Home`*, *`End`*) **attempts a movement** over the navigation list — the display
loads the target only when the attempt resolves to a candidate **different** from
the current display — and then **pins whatever is displayed**. A failed attempt
(nothing on the relevant side of the anchor, or no settled candidates) leaves the
display unchanged, and the pin phase still applies. Consequences:

- **Live mode:** every movement key **exits live mode**. `Right`/`End` can never
  change the display there (the live display is the newest) — they are the
  **"freeze the stream"** action; `Left`/`Home` step/jump and pin the landed
  image (with a single settled image they pin the display in place).
- **Manual mode:** the pin phase is unobservable (the display already is the
  pin); the keys step or jump as below.
- **`p` (pause, R26):** pins whatever is displayed with **no movement attempt** —
  the only key that pins without moving. It matters in the rewrite-in-flight
  window, where `Home`/`End` jump to a settled end.
- **`n`:** the **only** key that leaves manual mode — return to **live mode**: the
  display is the newest settled candidate (or the waiting state if there is none,
  R8) and R1/R3 following resumes; it also exits the image-gone state. No-op when
  already in live mode.

**The anchor.** `Left`/`Right` step from the position where the *displayed
version* sorts in the current navigation list by `(mtime, path)` (§4.3 order) —
`Right` to the first candidate strictly **newer** than the anchor, `Left` to the
first strictly **older**, none → the attempt fails. When the displayed file is a
settled candidate the anchor is its own entry (plain index stepping). When it is
not — the **image-gone** state (the pin holds the file's last mtime) or a
**rewrite in flight** (the anchor is the last displayed version's mtime) — the
anchor is the **virtual position** of that last known `(mtime, path)`, so
`Left`/`Right` continue scanning from where the image was. `Home`/`End` are
absolute (list endpoints) and need no anchor.

- **Pinning:** every keypress ends in manual mode with the display pinned to the
  shown file. While pinned, rescan selection bypasses §5.2 (no automatic
  switching): newer files settling in the background leave the display untouched;
  an in-place update of the pinned file reloads once settled (R4/R6) with the
  previous version kept on the canvas until the decode succeeds (dual buffer,
  R7) — pinning never blocks an in-place update of the pinned file itself; a
  decode failure of the pinned version is handled as R15.
- **Image-gone state:** the pinned file ceases to be a *candidate* (deleted,
  renamed away, extension changed) → the canvas goes **black** with the white,
  wrapped, centered message *"Current image gone — 'n' jumps to the newest, ←/→
  keep scanning."* (hidden in `--fullscreen` like all waiting texts, R16; header
  as in the waiting state). The **pin persists with the file's last mtime** (the
  anchor, above): `Left`/`Right` step to the neighbors on each side — scanning
  continues after deleting the displayed file. On a later rescan the file
  reappearing (and settling) restores the display — the same delete/recreate
  semantics as the manual pin (R23), without a keypress. `n` exits the state: jump to the newest
  (or the waiting state if none, R8) and resume live mode.
- **Rewrite in flight:** while the displayed file has a *new, still-unsettled*
  version the display holds the previous version; `Left`/`Right` anchor on that
  version's `(mtime, path)` (they may step away), `p` pins the display (stays
  put), `Home`/`End` jump to a settled end; once the rewrite settles, the
  pinned/live display reloads it (R4/R7). `n` still works.
- **Moving list:** the anchor is re-derived from the displayed path (and its
  last known mtime) on each keypress, so files settling or leaving in the
  background never shift the display by a step — the display changes only
  through the user's keypresses, the image-gone event (pin ceases to be a
  candidate), and its restoration (pin reappears and settles).
- **No observable effect:** the idle state (R22 — no directory) and the waiting
  state (nothing displayed to pin). A file target (R21) is ordinary directory
  mode from startup (the view starts pinned to the target file), so no movement
  key is inert there.
- Each successful move is a **normal decode request** through the existing
  pipeline (§12.5): dual-buffered, superseded by the next move if keys are
  pressed quickly.
- **Window:** movement and pinning never resize the window (R24) — the window is
  fit only on the first displayed load and by `r`.
- **Grid view (R39, §5.14):** `t` pins the displayed image (the pin phase
  above) and shows the grid; the pin and the anchor rules are untouched by
  grid traffic — a no-`Enter` grid visit is display-neutral, `Enter` moves
  the pin to the selected image (manual mode), and every leave displays a
  real image (the pin, or the selection).

### 5.6 Window fit (R24)

The window opens at the **early-fit size** — or the **pre-image default**
when no early fit applies (D11: 80 % of the primary monitor, min 900×675
logical pixels) — so the waiting state has a sensible size and the window
appears immediately (the window is not placed at construction, so only the
primary monitor is addressable before the first frame). **Early fit
(startup):** if the fit mode is not `off` and a candidate is *already
settled* at construction (the common case — a directory the pipeline has
filled), the window is sized to that file's dimensions *before
presentation* — read from the file header alone, no decode (§12.3
`probe_dimensions`) — so the window simply **opens** at the fit size. The
header height is the 47 px fallback (the header is not allocated yet). On
the **first successful decode that reaches the display**, if the fit mode is
`ratio` or `exact`, the **fit pass** runs once — the safety net for files
still settling at construction and for the 47 px header estimate — sizing
the *canvas* — the window minus the header bar — to the image's geometry:

- **`ratio` (default):** canvas = the largest rectangle of the image's aspect
  ratio that fits the 80 % budget box — itself capped at the fixed **D15
  COSMIC box, 1600×1200 logical pixels (width × height)** (`COSMIC_CAP_W`/`COSMIC_CAP_H`;
  the upstream COSMIC clamping bug reconfigures larger windows — revisit
  after a COSMIC update fixes it), with the header height subtracted from
  the available height. The first displayed image has **no letterbox**.
  On the spec owner's display (3339×1878 @ 2×, 80 % box 2671×1502) a
  1024×1024 image now opens at 1153×1200 (the header-corrected cap
  height, 1153, binds).
- **`exact`:** canvas = the image's dimensions in logical pixels (physical
  pixels ÷ the window's scale factor) — 1:1 with the screen at scale factor 1.
  If the image is larger than the screen, the canvas is instead the largest
  ratio-preserving rectangle within the **full monitor minus the header**: the
  window then occupies the whole screen but keeps its header bar
  (deliberately *not* `--fullscreen`, which also hides the header).
- A fit result below **320 logical pixels** on either side is recomputed as
  the largest ratio-preserving rectangle within a 320×320 box (degenerate-case
  guard; on real displays the budgets bind first, and the floor may exceed the
  budget only on pathologically small monitors).
- **Which monitor:** the fit budget and the `exact` cap are measured on the
  **monitor the window is currently on**, queried at fit time; the primary
  monitor (or the first monitor) when undetermined — e.g. before the window
  manager has placed the window. The scale factor used for `exact` is the
  window's own (`get_scale_factor()`), so mixed-DPI setups are handled. Dragging
  the window to another screen and pressing `r` therefore re-fits to *that*
  screen.

After the fit pass the window is **stable**: no new load, in-place update,
manual navigation (R23), or pinning resizes it — an image whose ratio differs
from the canvas is letterboxed (R9/R17) as usual. The fit — early fit, fit
pass, and `r` alike — is measured on the image's **original** pixel
dimensions (the file header, `probe_dimensions` — §12.3); where the probe
cannot resolve (e.g. TIFF, unrecognized), the displayed (scaled) dimensions
are used. `r` re-runs the same
computation against the *currently displayed* image, on demand (directory mode
and file targets (R21) alike). The fit pass is skipped — and `r` is a no-op — in the
waiting/idle/image-gone states (no image to fit to), in `--fullscreen`, and in
`off` mode. `--print` is unaffected. With `--grid` (R40, §5.14) the ordinary
first-display fit result is applied **pre-map** — the fitted size becomes the
window's default size before presentation (the early-fit mechanism, above) —
so the fit pass is satisfied at startup and never fires again; in the
empty-directory armed start (nothing to fit to) the fit pass remains pending
and fires on the first displayed load, as usual.

**Resize mechanics / Wayland caveat (§13.2):** GTK 4.14 deprecated the
client-side window resize (`gtk_window_resize`). On this binding the post-map
resize is therefore a *size request* — a minimum — so the fit pass and `r`
**grow** the window to the fit size but cannot shrink it below the size the
user or window manager already set; shrinking is compositor-mediated on
Wayland. The early fit exists precisely because it sizes the window *before*
presentation, where both grow and shrink work.

**Sharpness:** the fit pass never makes the canvas larger than the first
decode's target box (2× oversample × the pre-image window, §7.1), so the
existing texture is always at least 1.6× the canvas: the fit resizes the
*window*, never the decode (non-goal: adaptive re-decode, §10).

### 5.7 Cycle mode (R27, R28)

The **cycle list** is the navigation list (§5.5) — the settled candidates in
`order_cands` order (newest first). Cycle direction is *toward the newer end*,
i.e. decreasing index; an advance moves to the adjacent newer settled image,
and from index 0 (newest) it **wraps** to the last entry (oldest).

**The toggle (R31, rev 1.7.2).** `space` toggles between cycle and pause:
while not cycling it enters cycle mode exactly as `c` (from the currently
displayed image); while cycling it stops the cycle and pins the current
slide exactly as `p` (manual mode). Pressing it again reverses — the cycle
restarts at the currently displayed image. No new state: `space` is an alias
for `c` or `p` chosen by the current mode, and it shows the R30 overlay of
the dispatched action.

**The anchor.** On every advance the target is computed from the **current**
list and the **current** displayed version — the same re-derivation as
`Right` in manual mode (§5.5): the anchor is the displayed version's own
entry when it is a settled candidate, else its virtual `(mtime, path)`
position (a rewrite in flight, or a deleted slide). Because position is
never stored, the list may grow or shrink between advances without desyncing
the cycle:

- a newly settled image joins at the newest end (index 0) and is shown when
  the cycle reaches the newest end and continues into it — i.e. on the next
  loop around (it does **not** interrupt the current slide); files removed
  from the directory simply drop out of the list;
- a deleted currently-shown slide: the canvas holds the last decoded
  slide (no image-gone state while cycling); the next advance uses the
  virtual anchor and moves to the first settled image newer than where the
  image was, or wraps to the oldest if there is none.

**The advance (tick).** Every cycle time, on the main thread:

- list empty → the display is the waiting state (R8); cycle mode stays
  active; the timer keeps running;
- no display (snapshot `None` — e.g. resuming after the list was empty, or
  an armed `c` pressed in the waiting state) → the target is the **newest**
  settled candidate (index 0) — or the **oldest** (last entry) on the **first
  display when started with `--cycle`** (R29);
- otherwise → the target is the first settled candidate **strictly newer**
  than the anchor (scanning the list from the newest end, so the adjacent
  newer image), **skipping candidates whose version is in the R15
  failed-version set** (a corrupt file is never retried — the advance moves
  past it); if no such candidate exists (the anchor is at the newest end, or
  only failed versions lie between it and the newest), the target is the
  **oldest** non-failed settled candidate (the wrap).

The target's version differing from the displayed version → one ordinary
decode request (§5.4/§12.5): dual-buffered (R7), a failed decode keeps the
previous slide and records the version (R15). Target equal to the displayed
version → no request (e.g. the single-settled-image case: the cycle holds on
the same image).

**The clock.** The first advance is a full cycle time after entering cycle
mode; each advance schedules the next at `now + cycle time` (a fixed-period
deadline on the monotonic clock; no catch-up after stalls). Arrivals of new
images and decode failures do not reset or shift the clock. An `Up`/`Down`
adjustment (R28) **rescales the current interval immediately**: the deadline
of the in-progress slide becomes `now + (new time − elapsed)` (elapsed = time
since the last advance or the entry into cycle mode), so a shorter new time
pulls the advance forward — if the new time is already below the elapsed
time the advance fires at the next tick — and a longer new time pushes it
back; every following interval is the new full cycle time. The indicator
shows the current value.

**Display-holding between advances.** While cycling, rescan selection holds
the display like a pin on the displayed path (§12.5): no live switching (R3
suspended), an in-place update of the displayed slide reloads once settled
(R4, dual-buffered), a decode failure of the slide is handled as R15. This is
why a new image never jumps the display mid-slide.

**Entering / leaving.**

- **Enter (`c`):** from live or manual mode — the currently displayed image
  is the first slide; any active pin is dropped (`pinned_path = None`; the
cycle is not a pin — it advances). From the waiting state: enters
  armed; the first settling candidate becomes the first slide at the next
  advance. No-op in the idle state (no directory) and while already cycling.
  For a file target (R21) the cycle starts from the target file.
- **Start (`--cycle`, R29):** from process start, before any display, cycle
  mode is armed — `cycle_mode = True`, `start_oldest = True`,
  `pinned_path = None`. At the first display the target is the **oldest**
  settled candidate (last entry of the list) instead of the newest; `start_oldest`
  is cleared and every subsequent tick is exactly as above (first advance a
  full cycle time after the display). For a **file target** (R21) the first
  slide is the **target file** — the oldest-start rule does not apply (the
  explicit file is the start anchor, rev 1.7.4); `--print` ignores it.
- **Leave:** `Left`/`Right`/`Home`/`End`/`p` — the cycle stops, then the key's
  two-phase semantics apply against the currently displayed slide (attempt,
  then pin → manual mode; the `Left`/`Right` anchor is the slide's own entry
  since it is a settled candidate). `n` — the cycle stops and live mode
  resumes (newest, R3). `q`/`Ctrl+C`/`SIGTERM` quit (R18). Display keys —
  `f`, `Esc`, `r`, canvas double-click — do not leave cycle mode.

**Window:** advances never resize the window (R24 — the fit pass, early fit,
and `r` are unaffected); `--print` is unaffected (it has no cycle state).

**Headless-testable core:** the advance target is a pure function
`cycle_target(ordered, anchor_key, failed_versions) -> path|None` (§12.3):
`None` when the list is empty or every candidate is a failed version.

### 5.8 Keypress feedback overlay (R30)

The feedback keypresses show a brief message on the canvas, visible for
**1 second**, in **windowed and full-screen modes alike**: pale-yellow text at
about 2.5× the normal font size, centered horizontally with its bottom edge
about **10% up from the bottom of the canvas** (below the header bar in
windowed mode; in full screen the canvas is the whole window), on a
**semi-transparent gray shade**
that locally tones down the image brightness behind and around the text so
the message stays readable over any image (appearance per §12.7):

| Effective keypress | Overlay text |
|--------------------|--------------|
| `c` (cycle mode starts) | `cycle on: {N}s` |
| `p` (the pin engages) | `pause` |
| `n` (back to live following on the newest) | `newest live image` |
| `Up` / `Down` (the cycle time changes) | `cycle: {N}s` |
| `Ctrl+C` (R34 — a copy actually performed) | `prompt copied` |
| `Delete` (R36 — a move performed / failed) | `deleted - Ctrl+Z to undo` / `delete failed` |
| `Ctrl+Z` (R37 — an undo performed / failed) | `undo - image restored` / `undo failed` |
| `v` (R38 — state-change-only) | `preview on` / `preview off` |

("{N}" is the current cycle time in seconds.) `space` (R31) shows the text
of the action it dispatches — `cycle on: {N}s` (as `c`) or `pause` (as `p`);
a no-op dispatch shows nothing. `Ctrl+C` (R34) shows `prompt copied` when a
copy is actually performed; a no-op copy (nothing to copy — R34) shows
nothing. `Delete` (R36) shows `deleted - Ctrl+Z to undo` when a move was performed and
`delete failed` when the move failed; `Ctrl+Z` (R37) shows `undo - image restored` /
`undo failed` likewise; a no-op `Delete` (no image displayed) or `Ctrl+Z` (empty undo
slot) shows nothing.

- **Effective** = the keypress effects the named change; the no-op rules of
  §4.4/§5.5/§5.7 decide — `c` while already cycling, in the idle state;
  `p` in manual mode, the image-gone state, or the waiting
  state; `n` when already in live mode; `Down` at the 1 s floor; `Ctrl+C`
  with nothing to copy (R34); `Delete` with no displayed image (R36); `Ctrl+Z`
  with an empty undo slot (R37) — show
  **nothing** (a feedback message for a no-op would be false feedback).
- **Both modes (pre-release amendment; `riview` 1.7.1):** in windowed mode
  the header (R10 subtitle, the `· cycle {N}s` indicator of R28) keeps its
  **persistent** status — the overlay is the **transient** confirmation, shown
  in windowed and full-screen modes alike (the original no-doubling rationale
  is retired by the spec owner).
- **Timer:** one-shot, exactly 1 s (a named constant, main thread). A further
  feedback keypress within the 1 s replaces the text and restarts the timer
  (last wins); the previous timer is cancelled.
- **Mode switch:** `f`/`Esc`/double-click dismiss an active overlay
  immediately — the feedback channel switches with the mode.
- **Cosmetic invariant:** the overlay does not touch the cycle clock or
  deadlines (R28 — an overlay neither delays nor advances a slide), selection
  (R3), the decode pipeline (R7), or the window size (R24); nothing is shown
  at startup (the overlay is keypress feedback, not a state indicator —
  `--cycle --fullscreen` opens without one); `f`/`Esc`/`r`/`i`/double-click/
  `q` show no overlay (`i` has its own overlay, R33). `--print` mode has no
  window and is unaffected (R12).
- Headless-testable: which text (or none) a keypress shows is a pure
  function of the keypress and the pre-press state (case 8k); the on-screen
  surface (show, 1 s expiry, replace, dismiss-on-toggle) is manual cases 37
  (full screen) and 38 (windowed).

---

### 5.9 Keyboard help overlay (R32; rev 1.7 amendment 4)

- **Trigger:** `h` or `?` (R18 conventions: bare key, Shift tolerated — `?` already requires Shift), window focused, in **every** windowed state (live / manual / cycle / waiting / idle (R22) / image-gone (R23)), windowed and `--fullscreen` alike.
- **Display:** the list below, **centered** on the canvas (both axes), pale-yellow text on a semi-transparent gray shade (the R30 visual family), at **normal** font size (≈1×, not R30's 2.5×) — readable at the default window size (900×675, R24). Column alignment and padding are presentation details; the **strings** are normative.
- **Persistence & dismissal:** the overlay stays on screen until the **next keypress**. That keypress **always** dismisses it; if the key is a bound function key (§4.4) it is then **executed as usual** (a no-op dispatch also dismisses); any other key simply dismisses it and the current image or message screen keeps showing. While the help is displayed, `h`/`?` only dismiss (no re-show). Showing the help immediately hides an active R30 feedback overlay (the two never coexist); the R30 feedback of the **dismissing** keypress is shown as usual after the dismissal (the normal dispatch path). The same exclusivity applies to the prompt information overlay (R33): showing the help dismisses an active info overlay, and `i` (a bound key) dismisses the help and then shows the info overlay — the two **never coexist**, and **no state is remembered** (dismissing the help later does not re-show the info overlay; `i` again re-shows it).
- **Cosmetic invariant:** no effect on the R28 clock/deadline, R3 selection, R7 decode, or R24 sizing — in cycle mode the timer ticks under the overlay, slides may change while it is displayed, and a later keypress acts on the *current* slide. Nothing is shown at startup; `--print` unaffected.

**Help text (normative — shown with the `Keys` header line):**

```
Keys
  Left / Right     display older / newer image
  Home / End       display oldest / newest image
  n                display newest image and follow live
  c                cycle (slide show)
  p                pause cycling
  space            toggle cycle / pause
  Delete           move image to .trash
  Ctrl+Z           undo last delete
  Up / Down        adjust cycle time ±1s (min 1s)
  r                re-fit window to image
  f / Esc          toggle full screen
  h / ?            show this help
  i                show prompt information
  v                preview on/off
  t                thumbnail view on/off
  g                grid view on/off
  m / Ctrl+Right   next model, same prompt (M / Ctrl+Left: previous)
  Ctrl+Down / Up   next / previous prompt, same model
  b / B            previous / next batch image, same model & prompt
  q                quit
```

The list has 21 lines; in **thumbnail view** (R39) the thumbnail-view key
list (§5.14) is shown instead, and in **grid view** (§5.17, rev 1.15/1.16)
the grid-view key list — the R32 dismissal and exclusivity rules are
identical.

### 5.10 Prompt information overlay (R33; rev 1.8)

- **Trigger:** `i` (R18 conventions: bare key, Shift tolerated), window
  focused, in **every** windowed state (live / manual / cycle / waiting (R8) /
  idle (R22) / image-gone (R23)), windowed and `--fullscreen` (R16) alike.
  `i` **toggles**: it shows the overlay when hidden and hides it when shown.
  It is always effective (show or hide) and shows **no R30 feedback** — the
  overlay is its own feedback.
- **Content:** the **generation prompt** of the **currently displayed**
  image file, extracted from the file's embedded metadata. **Sources (initial
  set — revisitable as generation tools evolve):**

  | Format | Where | The prompt is |
  |--------|-------|---------------|
  | PNG | `tEXt` / `zTXt` / `iTXt` chunks, key `parameters`, `prompt`, `Prompt`, or `Comment` (first match wins) | the text **before the first line that begins** (after leading whitespace) with `Steps:` / `CFG scale:` / `Sampler:` / `Seed:` / `Size:` — the stable-diffusion.cpp metadata convention (that line and everything after it is generator metadata, not displayed); with no such line, the whole value |
  | JPEG / WebP | EXIF `UserComment` (CIPA ASCII or Unicode) | the comment text |

  **PNG text chunks — encodings and the new stable-diffusion.cpp output
  (rev-1.11 repair + addition):** the three text-chunk encodings are
  `tEXt` (`key\0value`), `zTXt` (`key\0` + compression-method byte + zlib
  stream) and `iTXt` (`key\0` + compression flag (1 B) + compression
  method (1 B) + language tag `\0` + translated keyword `\0` + text;
  zlib-compressed when flag = 1 and method = 0) — the payload layout is
  parsed **per the PNG spec**, and the chunk **key** is the key, never the
  translated keyword (riview ≤ 1.10 read the translated keyword as the
  key — empty in the new files — which is the rev-1.11 defect, §12.11).
  The latest stable-diffusion.cpp (via lemond or `--direct-sd`) writes its
  `parameters` text as **iTXt** (older builds: `tEXt`) and adds a second
  iTXt chunk keyed **`dgl`** — a generation-script block (`var { … }`
  carrying `prompt = "…"`, `negative_prompt = "…"`, sampler parameters and
  `fn` definitions). **`dgl` is an additional source** (spec owner: parse
  both formats): when no chunk with a source key exists, the var block's
  `prompt = "…"` assignment is the prompt — the text between the first and
  last `"` of that line, `\"`/`\\` unescaped, trailing whitespace
  rstrip'd, **no** `split_parameters` (the var block has no metadata
  line); the `negative_prompt` assignment is deliberately **not**
  extracted (R33 shows the positive prompt — displaying the negative
  prompt would be a separate feature). Source-key chunks keep the
  unchanged first-match-wins rule in file order; `dgl` is the fallback —
  consulted when no source-key chunk **yields a prompt** (an empty or
  metadata-only `parameters` chunk does not block it) (§12.11).

  The read is **bounded to the first 8 MiB** of the file (embedded metadata
  sits at the file head; the bound keeps large files from stalling the main
  thread). A prompt not found within the bound counts as **not found**.
- **`no information`:** shown instead of a prompt whenever none is found —
  the displayed file carries no embedded prompt, the file cannot be read, or
  **no image is displayed at all** (waiting (R8), idle (R22), image-gone
  (R23)).
- **Display:** word-wrapped at **80 % of the rendered on-canvas image width** — the width the image actually occupies under the current R24 layout (the letterbox extent), **not the file's natural size** — **capped at 80 % of the canvas width** (an image wider than the window, or oversized in `off` mode, reduces to exactly the pre-patch rule) and **floored at 50 % of the canvas width** (a letterboxed image narrower than **62.5 % of the canvas width** keeps a usable column instead of one that hugs it; spec owner, 1.8.2). The wrap width is `min(0.8·canvas_w, max(0.8·image_w, 0.5·canvas_w))` — in the no-letterbox case (window fitted to the image) and whenever the rendered image is at least 62.5 % of the canvas width, the column hugs the image at 80 % of its rendered width. Pale-yellow text at **1.5×** the normal font size on
  the R30 gray shade (`#ffffb5` on `rgba(70,70,70,.65)`), in the
  **bottom-center column** with its bottom edge **22 % up from the canvas
  bottom** — above the R30 feedback zone (bottom edge 10 %), so a 1 s R30
  feedback can appear below the info overlay without overlap and expire as
  usual while the info overlay stays. The prompt's own line breaks are
  preserved. Content taller than **50 % of the canvas height** is **elided**:
  the text is truncated to the lines that fit, the last visible line ending
  in `…`.
- **Persistence & updates:** the overlay has **no timer** — it stays on
  screen until `i` is pressed again. Every **display change** — a movement
  key, `p`, `n`, a cycle advance (R27), a live arrival (R1/R3), an in-place
  update (R4): any new displayed image version (§5.4) — **re-extracts** the
  prompt from the newly displayed file and **updates the text in place**
  (to another prompt, or to `no information`). Position, margins, and wrap
  are computed at **show time**, at each **full-screen toggle** (new canvas
  dimensions), at each **display change** (the rendered image width can
  change between slides — 1.8.2), and at each **`r` re-fit while visible**
  (1.8.2), and **live during a windowed-mode window resize** (1.8.3 — GTK4
  has no resize signal, the R30 constraint, so the observation is a
  **50 ms GLib timeout** — the zero-argument timeout convention proven
  throughout this program; the frame-clock tick was the original
  mechanism, but this PyGObject invokes tick callbacks with a
  non-standard argument count, a TypeError on the first frame (§13.2):
  installed while the overlay is visible, removed on hide/shutdown via
  `GLib.source_remove`, a cheap size comparison each poll and the Pango
  re-wrap/re-elide only when the size actually changes — the reflow
  follows the drag within one poll period (imperceptible); the
  extraction is **not** re-run on a resize — the reflow uses the cached
  extracted text, kept unelided so a grow de-elides).
- **Exclusivity with the help overlay (R32):** the two **never coexist**, and
  **no state is remembered**: `i` with the help displayed dismisses the help
  (the R32 dismiss-then-dispatch rule — `i` is a bound key) and then shows
  the info overlay; `h`/`?` with the info overlay displayed dismiss the info
  overlay and then show the help; dismissing the help later does **not**
  re-show the info overlay (`i` again does).
- **Cosmetic invariant:** no effect on the cycle clock or deadlines (R28),
  selection (R3/R5), decode (R7), or window size (R24) — in cycle mode the
  timer **keeps ticking under the overlay** and each advance updates its
  text. `f`/`Esc`/canvas double-click **do not dismiss** the overlay — a
  full-screen toggle keeps it, repositioned from the new canvas dimensions;
  `q`/shutdown hides it. Nothing is shown at startup; `--print` (R12)
  unaffected (no window).
- **Prompt copy (`Ctrl+C`, R34, rev 1.8 amendment 5):** with the window
  focused, `Ctrl+C` (Shift tolerated: `Ctrl+Shift+C` alike) copies **the
  same text this overlay would display** — the displayed file's prompt, or
  nothing — to the **system clipboard**: an effective copy shows the R30
  overlay `prompt copied` (1 s); when there is nothing to copy (no displayed
  image, or the file carries no prompt) there is **no clipboard write and no
  overlay**. The overlay itself is **left in place** (the copy neither
  toggles nor dismisses it); with the keyboard help (R32) displayed, the
  help is dismissed first (the R32 dismiss-then-dispatch rule). It is a
  **hidden feature** — not in the §5.9 help list. Purely cosmetic beyond the
  clipboard write (the cosmetic invariant above). The terminal `Ctrl+C`
  (SIGINT) and `SIGTERM` still quit (R18).
- Headless-testable: the extracted prompt (or `no information`) for a file is
  a **pure function of the file's bytes** — the extraction algorithm
  (§12.11) is unit-testable with fixture images, no display required (case
  8m); the copy seam (R34) — which text `Ctrl+C` hands to the clipboard,
  or none — is likewise a pure function of the pre-press state (case 8n);
  the overlay surface (toggle, update-on-swap, exclusivity, position) is
  manual case 42, and the copy's on-screen surface (the `prompt copied`
  overlay, the clipboard contents) is manual case 43.

### 5.11 Live-mode hold (R35; rev 1.9)

In live mode, the moment the displayed version ceases to be a settled candidate the display
would otherwise jump to the newest settled *other* candidate or blank into the waiting state
(§5.2). Instead it **holds**:

- **Trigger.** On any rescan, the display is "in hold" iff the displayed snapshot's path is not
  in the candidate set (deleted/renamed away) **or** the candidate's current `(mtime_ns, size)`
  differs from the held snapshot's (an in-place rewrite still settling).
- **Behavior during the hold.** The last decoded frame stays on canvas exactly as-is — no
  reload, no waiting message, no subtitle change. The display never switches to an older
  settled candidate during the hold.
- **Hold end (checked on every rescan, replacement-first):**
  1. the held path is a candidate again **and settled** → display it (restoration, R4/R6);
  2. a candidate with `mtime_ns` strictly greater than the held snapshot's has settled →
     display it (the successor case);
  3. neither, and `now_mono − hold_started_mono ≥ hold window` → the hold expires: the
     previous live behavior applies — the newest settled candidate becomes the display (§5.2),
     or the waiting state (R8) if none.
  Checks 1–2 run **before** check 3: a successor that settles exactly at expiry is still taken.
- **Why the ratio.** The settle window is 80 % of the hold window (§5.3), so a successor
  published at the moment of disappearance settles at 80 % of the hold window — 20 % before
  expiry. Producers that publish a replacement at the same instant they remove the
  predecessor (rigen's `--direct-sd --preview` lifecycle, rigen spec §6.10) are therefore
  seamless.
- **Keypresses.** Every keypress acts normally per §4.4 and ends the hold implicitly: `n`
  displays the newest settled candidate (even an older one) and resumes live following;
  movement keys / `p` pin per §5.5 (a pin on the deleted file's anchor lands in the
  image-gone state, R23, with restoration on reappear); `c`/`space` enter cycle mode.
  Any mode change discards the held state.
- **Scope.** Live mode only. Manual mode keeps image-gone (R23/§5.5); cycle mode keeps its
  own hold-the-slide rule (R27/§5.7). `--stable-ms 0`: hold window 0 — the hold never
  triggers; selection applies immediately on every rescan.
- **Motivation.** rigen `--direct-sd --preview` deletes its double-buffer preview files the
  moment the final image is written (rigen spec §6.10) — the successor exists from that same
  instant but needs a settle window; the hold covers exactly that interval, and (with the
  unsettled trigger) would make rigen's double buffer unnecessary — kept for compatibility
  with riview builds older than this rev.

### 5.12 Delete to trash & undo (R36, R37; rev 1.10)

- **Triggers.** `Delete`/`Del` deletes; `Ctrl+Z` undoes (R18 key conventions: bare keys,
  Shift tolerated; `Ctrl+Z` requires Ctrl — matched before the modifier gate like
  `Ctrl+C`, R34; window focused; windowed and `--fullscreen` alike). `Delete` acts on the
  **currently displayed image file** only — no multi-select, no delete of images that are
  not on screen (§10).
- **The move.** `Delete` **renames** the displayed file into the target directory's
  **trash folder** — the subfolder `.trash`, created on first use. Same-directory rename:
  atomic, no copy, no cross-device concern, mtime preserved. A **collision never
  overwrites**: the destination gets a **numbered part before the extension** — the first
  free name `name.1.ext`, `name.2.ext`, … (the same rule applies on the way back, R37).
- **Invisible trash.** `.trash` is hidden and a subdirectory: never a candidate (R5/§5.1),
  never scanned (§10 non-recursion), invisible to selection, navigation, and `--print`.
  riview never lists, empties, or otherwise manages it (§10).
- **Preconditions & no-op.** `Delete` requires a displayed image whose file still exists
  **at the snapshot's path**: the waiting (R8), idle (R22), and image-gone (R23) states
  are no-ops — no overlay, no undo-slot change — and so is a **live hold** (R35/§5.11)
  whose file was deleted or renamed away externally: nothing to move. (A hold caused by
  an in-place rewrite still deletes: the file is at the path, and the in-flight rewrite
  goes with it.)
- **After a successful delete (R36).** The **undo slot** is filled (R37) and the R30
  overlay `deleted - Ctrl+Z to undo` shows for 1 s. The display follows the **current
  mode** — delete is not a mode-selecting key:
  - **Live** stays **live**: the display becomes the newest settled candidate — normally
    the image just older than the deleted one ("one back"); the waiting state (R8) if
    none. The hold state ends (any keypress does — §5.11).
  - **Manual** stays **manual**: the pin moves to the **newer neighbour** of the deleted
    image in the navigation list (§5.5 order) if there is one, else to the **newest**
    candidate. No candidates left → the pin is **cleared** and the **waiting state** (R8)
    shows — the image-gone state (R23) is for files that disappear on their own; a
    deliberate delete does not enter it.
  - **Cycle** stays in **cycle mode**: the slide **changes immediately** — newer
    neighbour, else newest (the manual rule) — and the **cycle clock restarts**: the next
    deadline is `now + cycle time`, so the new slide is shown for a **full interval**
    (spec owner: a deliberate exception to R28's "the clock is not reset" rule). The
    deleted file drops out of the navigation list; the R27/A3 hold-the-slide rule does
    not come into play because the change is immediate.
  - A **file target** (R21) follows ordinary directory-mode rules — including deleting
    the target file itself: the manual rule applies to the pin.
- **Failed delete.** A rename error (permissions, a race — the file vanished in the
  meantime) leaves the file in place and the display unchanged; the viewer enters
  **manual mode pinned to the displayed image** (so a repeated `Delete` in live/cycle
  mode cannot fire again blindly), shows the R30 overlay `delete failed` (1 s), and logs
  one line to stderr (R13). The undo slot is **not** filled.
- **Undo (R37).** `Ctrl+Z` acts on the **single undo slot** — the most recent successful
  delete's record (the trashed path + the original path): in-memory only, **one image
  deep** (a newer delete overwrites the slot; an undo clears it; quit loses it — no
  persistent or multi-level undo, §10). The file is renamed **back from `.trash` into the
  target directory under its original name**; if that name is occupied in the meantime
  (the file reappeared — e.g. regenerated by the pipeline), the numbered-part rule applies
  on the way back — never overwrite. On success the viewer switches to **manual mode
  pinned to the restored file** (exits cycle mode), the restored image **displays
  immediately — no settle wait** (file-target semantics, R21: the rename preserves mtime,
  so the file would otherwise wait out the settle window), the R30 overlay
  `undo - image restored` shows for 1 s, and the slot is cleared. When the trashed file
  is **gone** (the user emptied `.trash` or moved the file out) or the move back
  **fails**: the R30 overlay `undo failed` (1 s), the slot is cleared, one stderr line,
  and **display and mode are unchanged**. An **empty slot** is a silent no-op — no
  overlay, no stderr.
- **Overlays & mode interactions.** `Delete`/`Ctrl+Z` are bound keys: with the keyboard
  help (R32) displayed it is dismissed first, then the key executes (the R32
  dismiss-then-dispatch rule). A successful undo is a display change: an open prompt
  information overlay (R33) updates its text in place (to the restored file's prompt, or
  `no information`). `Ctrl+Z` exits cycle mode (manual pin); a successful `Delete` does
  not. Both end a live hold implicitly (R35 — every keypress does).
- **No confirmation, no management.** No "are you sure?" prompt (spec owner: recovery is
  via `.trash`); no undo beyond the single slot; riview never lists, empties, or
  restores anything on its own — bulk recovery is a file-manager operation on the hidden
  `.trash` folder (§10).
- **Headless-testable:** the destination naming (collision → numbered part) is a pure
  function of (directory listing, base name); the post-delete display target (newer
  neighbour / newest / clear-pin) and the undo target are pure functions of (navigation
  list, deleted entry, mode) — unit case 8q; the on-screen surface (popups, mode
  switches, the immediate restore display) is manual cases 49/50.

### 5.13 Preview PiP mode (R38; rev 1.11)

- **Default.** Preview mode is ON by default since rev 1.11 — no flag needed.
  `--no-preview` (§4.1) turns it off for the whole process: preview-named files
  are ordinary candidates — displayed as the main image, navigable, deletable —
  exactly as before rev 1.11. `--preview` remains accepted as the explicit
  default. (The option name deliberately matches `rigen --preview`, which
  *writes* the files this mode *re-stages*, rigen spec §4.1/§6.10.)
- **Preview files.** A candidate (§5.1) whose **lowercased** name matches
  **`*.preview.<ext>`** — the name ends in `.preview.` plus an extension in the
  `--extensions` set; the match is case-insensitive — is a **preview file**
  (`shot_001.preview.jpg`, `frame.preview.png`; `shot_001.jpg` (no marker),
  `foopreview.jpg` (no `.preview.` separator) and `shot_001.preview.jpg.png` (the
  final suffix is `.png`, not `.preview.png`) are not). In preview mode the candidate
  set is partitioned (§5.1): preview files never reach the main display — not via
  selection (R1/R3/R4), the navigation list (§5.5), cycle mode (§5.7), or `Delete`
  (R36 acts on the displayed image, which is never a preview file). They remain
  candidates for the settle machinery (§5.3) and drive the PiP overlay. `--print`
  (R12): with `--preview` the answer excludes preview files; without it, unchanged
  [P1].
- **The PiP overlay.** The viewer maintains a second display slot — the **PiP
  (picture-in-picture) overlay**: a thumbnail-sized floating image over the canvas,
  anchored in the **top-right** corner with a 24 logical px margin [P2]. Its
  DISPLAY size is **window-relative**: the preview is
  **aspect-fit into a box of 20 % of the canvas in both axes** (`PIP_WINDOW_FRAC`;
  the canvas is the window below the header bar — the whole window in
  `--fullscreen`) — it grows and shrinks with the window — with its **scale
  capped at 2× the preview's native resolution** (`PIP_UPSCALE_MAX`): a preview
  smaller than the box is upscaled, but never beyond twice its native size [P3].
  Its content is the
  **newest settled preview version** — newest by the §4.3 order (greatest
  `mtime_ns`, ties → greatest name); with several preview files (e.g. concurrent
  rigen runs) only the newest is shown [P4]. Behaviour over time:
  - **live resize (rev 1.11):** while the overlay is shown, a **50 ms
    observation** (`PIP_POLL_MS`; the R33 1.8.3 pattern) re-applies the widget
    size whenever the implied size changes — a window drag-resize or a
    main-image change re-sizes the PiP live, with no re-decode (the texture
    scales; the next preview reload re-decodes at the new size, so it is sharp
    again). A full-screen toggle additionally re-decodes the current version at
    the new box (one-shot deferred; gated on the toggle being enabled). The
    poll is installed on show and removed on hide/shutdown;
  - a new preview version (in-place rewrite) or a newer preview file is shown once it
    **settles** (§5.3 — the same gate as the main display; rigen's ≤ 3.0 s write
    cadence against the 1.6 s default settle window means every write becomes
    displayable, and a `--stable-ms` above 3.75 s delays PiP updates exactly as it has
    always delayed preview display, rigen spec §6.10; `--stable-ms 0` updates on
    first observation);
  - while a rewrite is still settling, after a **failed decode**, and while the
    displayed preview file is gone with a **newer, still unsettled preview file
    present**, the PiP keeps its last decoded frame (dual buffer, R7; one stderr
    line per failed version, R15);
  - **visibility (P5, confirmed):** the PiP is visible iff **at least one preview
    file exists** in the target directory — settled or not — and it **disappears
    only when none exists any more**, on the first observation of the emptied
    preview set (≤ one coalesce interval + rescan; rigen removes the preview the
    instant the request settles, rigen spec §6.10). A newer *unsettled* preview
    file present at that moment (the handoff between consecutive rigen requests —
    each request writes its own `<first-image>.preview.jpg`) keeps the overlay
    alive: the last decoded frame is held until the new preview file settles, so
    the overlay never blinks off and on again. After a disappearance the slot is
    cleared — a later generation re-appears only when its first preview version
    settles. (The finished image still needs its own settle window after the
    preview set empties: for ≈ one settle window the main keeps the previous
    finished image with no PiP — inherent to the §5.3 gate.)
- **The `v` toggle (rev 1.11).** With the window focused, `v` (R18 conventions —
  bare key, Shift tolerated) toggles the PiP overlay on and off — a pure
  **visibility switch** over the display slot, in preview mode only (a no-op
  with `--no-preview`). It is a display key: cycle mode keeps running, the
  window is never resized, and it dismisses an open keyboard help first (the
  R32 bound-key rule).
  - **OFF** hides the overlay but **preserves** the decoded frame and the slot
    state (the non-destructive `_pip_disable` — in contrast to the slot's
    `_pip_hide`, which destroys the frame on an emptied preview set / at
    shutdown): in-flight PiP decodes are superseded and no new requests are
    issued while off, but the displayed version, its native size, and the
    paintable stay cached.
  - **ON** restores the cached frame **instantly** — the toggle runs its rescan
    synchronously and the slot's hold / same-version paths re-show the frame
    within it (no settle wait, no re-decode) — and the normal slot logic then
    applies: a newer settled version decodes and swaps in; a still-unsettled
    rewrite holds the cached frame until it settles. The settle gate is
    untouched. (If the preview set emptied while off — the generation ended —
    the rescan clears the slot instead: no stale frame pops up.)
  - **Feedback — state-change-only (rev 1.11):** the preview visibly turning on
    or off IS the feedback; the R30-style text overlays appear only when the
    state change is **not visible by itself**: turning ON with nothing to show
    (no preview file, or only still-unsettled ones and no cached frame) →
    `preview on`; turning OFF while nothing was shown → `preview off`. Both are
    1 s overlays in the R30 family. (A decode issued at toggle-ON — the preview
    appearing within a beat — counts as turning on, no overlay.)
- **Main display.** The main display follows the **non-preview** candidates exactly
  per R1–R8: during a generation it stays on the previous finished image; the finished
  image — written after the last preview, its mtime strictly newer — replaces the
  display once it settles: *the main image is only replaced when the generation
  finishes*. The newer-only rule (§5.2) and the live-mode hold (R35) apply unchanged;
  in preview mode the hold no longer interacts with the preview lifecycle (previews
  are out of the main candidate set) — it still covers ordinary in-place rewrites and
  deletions of non-preview files.
- **States & modes.** The PiP is independent of the main display state and mode: it
  shows over live, manual, and cycle mode, and over the **waiting state** — a
  generation started into an empty directory shows its preview PiP over the
  placeholder [P6]; the idle state (R22) has no directory, hence no previews and no
  PiP. It shows in windowed and `--fullscreen` (R16 — amended: the PiP is the third
  canvas element) alike. The text overlays (R30 feedback, R32 help, R33 info) keep
  their bottom-center positions; the PiP sits **below them in the overlay stack**
  (where they ever coincide, the text stays readable).
- **Not interactive.** The PiP is never selectable: movement keys, `p`, `n`,
  `c`/`space`, `Delete`, and `Ctrl+Z` act on the main display only; no key shows,
  moves, or resizes the PiP [P7] — the one key-level exception is the `v`
  visibility toggle (above); it never resizes the window (R24).
- **File target.** A file target (R21) whose name matches the preview pattern keeps
  its file-target semantics — the explicit file is the main display (pinned; the
  explicit file wins, as with the §5.1 extension bypass) and is excluded from the
  PiP (no duplicate); the directory's *other* preview files still drive the PiP [P8].
- **Detection set.** Preview detection uses the `--extensions` set — the same
  candidacy knob as §5.1 rule 3, so `--extensions png` also hides a
  `foo.preview.jpg` from the PiP [P9; alternative considered: detecting against the
  full §7.2 loader set regardless of `--extensions` — rejected as a second, divergent
  knob].
- **Cosmetic invariants.** The PiP touches no main-selection state (R3/R5), the cycle
  clock (R28), or the window size (R24); `--max-dim` caps its decode as usual
  (§7.1); the decode target is the DISPLAY size in pixels — the widget's natural
  allocation is the texture's intrinsic size, so the decode must be exactly the
  on-canvas size (the §7.1 2× oversample is deliberately not applied to the PiP;
  see the §12.7 implementation note).
- **Headless-testable:** the preview-name classification, the partition, and the PiP
  target (newest settled preview) are pure functions (§12.3); §11 cases 8r/8s/8t;
  the on-screen surface (corner placement, update cadence, disappearance timing,
  the live resize, the `v` toggle and its feedback) is manual cases 51–53.
- **Rev-1.11 review (spec owner).** P1–P9 confirmed at the review;
  P5 was restated as the no-blink rule above: the overlay disappears **only**
  when the preview set is empty; a newer *unsettled* preview file present at the
  displayed file's removal keeps the overlay alive (last frame) until it
  settles. (2) **non-overlapping handoff** —
  consecutive rigen requests write *different* preview file names (the filename
  template carries the prompt/image counters, rigen spec §6.10), and rigen removes
  one request's preview before the next request's poller writes its first frame, so
  between two requests the preview set is briefly empty: the overlay disappears and
  re-appears once the new request's first preview version settles (the settle gate
  applies) — accepted for rev 1.11.

### 5.14 Thumbnail grid view (R39, R40; rev 1.12) — the **thumbnail view**

The grid is a **display face** of the single window, not a new display state: the
main display pipeline (§12.5) keeps its live/manual/cycle modes underneath; while
the grid shows, the canvas content is the grid, and every leave restores a real
image. (Rev 1.15 renames this view **thumbnail view** in every user-facing
string — R52 — because the new **grid view** (§5.17) is the data-arranged
lattice; the section title keeps its number.)

- **Enter (`t`; R39):** pins the currently displayed image (R23/R26 semantics —
  in live mode this is the newest; from cycle mode `t` exits cycle first, the R27
  pattern; the waiting state pins nothing) and shows the grid. The pin is the
  **revert target** — only the `Esc` leave consumes it (the Leave bullet below;
  rev 1.13). The PiP (R38) is hidden on entry UNLESS the session grid preview
  status is on (rev 1.13 — then it shows over the tiles and follows settling
  previews); the prompt info overlay (R33) is always hidden on entry; both
  restore per the leave rules below. The PiP (R38) and
  the prompt info overlay (R33) are hidden on entry and restored **unchanged** on
  leave; an active keyboard help (R32) keeps its dismiss-then-dispatch rule (a
  bound key's dispatch in grid view = the grid semantics).
- **Order & geometry (D24/D25):** the tiles are the navigation list (§5.5 — the
  settled candidates, greatest `st_mtime_ns` first, ties → byte-wise greatest name)
  **reversed for display: oldest at the top left, newest at the end**, laid out
  **row-major**, as many columns × rows as fit the current viewport — column
  count = `max(1, floor((viewport_w + gap) / (tile + gap)))`, row count likewise;
  the viewport is the **canvas area** below the header — the grid container
  fills it and shows **no scrollbars** (the layout derives from the canvas
  allocation only; a scrollbar would steal viewport width and the container
  minimum would track its content, overflowing the canvas — the rev-1.12
  probe-measured findings) — the **horizontal** rule is absolute: a row consists of **complete tiles,
  centred** (no partial tile may ever show at the left or right edge — the
  rev-1.12 off-grid fix, kept); **vertically the viewport may clip rows** at
  its top and bottom edges — a partial tile there is the affordance that more
  content lies in that direction (the rev-1.12.1 owner amendment: the vertical
  rule was over-broad collateral of the horizontal fix); at the content's ends
  the first/last rows sit flush (nothing beyond them to show); when the whole
  grid fits without scrolling it is centred vertically as before; the cell is
  the tile size plus an **8 px gap**; the horizontal leftover space (a
  fraction of a cell wide) is **padded equally on both sides — the tiles are
  centred**; a full-screen toggle re-flows
  the grid on the new canvas (the window itself is never resized by the grid,
  R24). The **tile size** is the decoded/displayed square bounding box per tile
  (the image aspect-preserved inside it, centred): `z` rotates **64 → 128 →
  192 → 256 → 384 → 512** px (the rev-1.13 addendum added the 384/512
  rungs — the owner's HiDPI display, D25), `Shift+Z` backwards
  (512 → … → 64, wrapping); the default is **128**
  px; the size is session-persistent (kept across grid leave/re-enter, unchanged
  by single-image browsing) and **resets to the default on relaunch** (D25 — no
  config, R11).
- **Selection (D24):** exactly one tile is selected. `Right`/`Left` move one tile
  newer/older, `Up`/`Down` one row keeping the column — a **no-op when the
  column has no tile in the adjacent row**: the top row for `Up`; the bottom
  row, or a final row too short to contain the column, for `Down` (the column
  is never abandoned — the rev-1.12.1 owner amendment; the old index clamp
  jumped to tile 0 / the last tile); **`Home`/`End` move to the start/end of
  the current ROW, `Ctrl+Home`/`Ctrl+End` to the very oldest/newest tile**
  (rev 1.15, R58 — the word-processor convention, the owner; the pre-1.15
  `Home`/`End` whole-list semantics moved to the Ctrl chords; on a short
  final row `End` stops at that row's last existing tile — the PgDn
  clipping precedent); **`PgUp`/`PgDn` page the selection one row less than the full
  view** (the rev-1.13 addendum, the owner's bonus extra for very large
  grids — column-keeping, clipped at the grid's ends: PgDn clips to the
  LAST ROW CONTAINING THE COLUMN and is a no-op when the column has
  nothing below; deliberately absent from the help overlay — the grid is
  usable without them) — **no wrap**; the **keyboard** scrolls the **minimum distance that
  makes the selected tile fully visible — including its 4 px selection
  outline** (rev 1.12.1: the outline paints OUTSIDE the cell's box, so a
  flush-placed cell clipped its outline line at the viewport edge — the
  owner's follow-up): the window's pixel scroll offset (§12.7) moves just
  enough that the outline-inflated cell lies inside the viewport — at the
  list's ends the view overshoots the content by up to the outline width
  (a sliver of black beyond the first/last row; the overscroll band is the
  offset's PERMANENT legal range — the owner's follow-up: no corrective
  scroll when the selection leaves the end row, the sliver persists until
  the selection's visibility window, the wheel, or entry moves the view);
  a partially clipped selection is un-clipped;
  never a re-centre (entry keeps the centring rule); the scroll
  **animates smoothly** (rev 1.13/R41: the offset eases to the ensure
  position over `GRID_SCROLL_MS`, retargeting on rapid input — the geometry
  rules above are unchanged, only the trajectory eases); the wheel is
  pixel-granular view scrolling (the Mouse bullet
  below). The selection starts on the **displayed image's
  tile** — the tile of the image the entry pins (in live mode that is the
  newest, matching R1's startup display; in manual mode the pinned image, so
  re-entering the grid returns the user to the position of the image they
  were looking at — the owner's rev-1.12 amendment); the window opens with
  the selection's row as close to the vertical CENTRE as the list's bounds
  allow (clamped flush at both ends — the owner's rev-1.12 request); with
  nothing displayed (the waiting state) it starts on the newest tile; for
  `--grid` on the pre-pinned image's tile (the same rule).
- **Selection indication (D24):** the selected tile's cell carries a **4 px
  pale-yellow (`#ffffb5`) outline** (widened from 2 px by the owner's
  rev-1.12.1 wish) — the R30/R32/R33 accent. The outline is
  drawn **explicitly via CSS** on the selected cell (the `riview-grid`
  provider, §12.7) — not the GTK theme's selection or focus ring, which vary
  across desktops and would not appear at all here (the keys are handled at
  the window level, §12.9, so the grid never holds real GTK focus). The
  outline wraps the **cell** (the tile-size bounding box), not the
  aspect-fit image inside it, and lives at the cell edge over the black
  canvas and its 8 px gap — visible against every thumbnail. The scroll
  rule keeps it unclipped: the keyboard ensure and the entry centring
  operate on the outline-inflated cell (§5.14, the rev-1.12.1 follow-up). Unselected
  tiles have no outline (the gap already separates cells); there is no
  hover state (the grid is keyboard-first — the wheel and a single click
  aside, §5.14) and no animation — the outline moves when the
  selection moves; the same indication applies in full screen and to a
  selected **placeholder** tile. No marker for the pinned image's tile in
  v1 (owner-confirmed — the two coincide in the live-mode and `--grid`
  cases).
- **`Enter`/`t` — open (R39; the rev-1.13 leave model):** an ordinary decode
  request for the selected image at
  the ordinary display box (§7.1); on success the image displays (dual buffer),
  the pin moves to it (**manual mode**), and the grid closes — **`t` in grid
  view is exactly this** (rev 1.13: the accept leave); a repeated `Enter` (or
  `t`) on the same
  target while its decode is in flight is a no-op (§12.9).
- **Mouse (owner-confirmed during implementation):** the **wheel scrolls the
  view** — **pixel-granular** (rev 1.12.1: a discrete notch scrolls **25 % of
  the viewport height** — viewport-relative, so the step scales with the
  grid's density; the fraction is a named constant, owner-confirmed by
  feel; smooth
  deltas accumulate; no
  snap-back — the offset stays where the wheel left it), so partial tiles may
  show at the viewport's top and bottom edges. **A discrete notch's scroll
  animates** (rev 1.13/R41): the notch adds to a scroll **target** and the
  offset eases toward it (`GRID_SCROLL_MS`, ease-out); a further notch during
  flight **retargets** (the accumulated target, no duration stacking);
  touchpad continuous deltas keep applying **directly** — no animation on
  top (revisit after the first implementation, the owner's C4). It
  moves the window, not the selection; the selection may end up clipped or
  outside the window and the next keyboard movement un-clips/reveals it (the
  scroll-to-fully-reveal rule is the KEYBOARD's), and the newly visible rows'
  tiles decode on demand (§5.14) — during an animation the demand follows the
  animation's **target** window, re-aimed immediately on a retarget (R41). A **single left
  click on a tile selects it and leaves the grid with the image pinned** — the
  exact semantics of `Enter` on an already-selected image (an instant leave;
  the decode rides the leave rescan's pinned branch, so an already-displayed
  image shows instantly and a fresh one swaps in when decoded; a clicked
  version that fails to decode takes the ordinary R15 path); a press off any
  tile (the empty grid, the area past the tiles) is ignored — a press on a
  tile whose version already failed to decode (R15) is a no-op, like `Enter`
  (its tile is the placeholder). A **right-click on a tile first selects
  that tile** (the outline moves — the same selection-change path as the
  keys, with its animated ensure); a right-click **off any tile** (the
  edges, past the last tile) opens the menu with the selection unchanged;
  the menu itself is §5.15 (R42). The grid is an **opaque black surface** (R17):
  it fully covers the canvas — the picture underneath is not visible through
  it (the rev-1.12 manual-testing fix; the tiles fill in over black). The R19
  double-click full-screen toggle is **suspended** while the grid shows
  (§4.5 — the fast second press of a double-click is absorbed; `f` remains the
  full-screen key in grid view).
- **Ctrl+wheel tile zoom (R43, rev 1.13; the zoom-anchor addendum):** with
  Ctrl held, the wheel steps
  the tile size up/down the D25 ladder — wheel up = larger tiles — **clamped**
  at the ladder's ends (no wrap; `z`/`Shift+Z` keep their wrapping rotation).
  The step re-derives the geometry (columns, rows, content height) and
  **CENTRES THE ZOOM ANCHOR** — the rev-1.13 addendum (the owner: "when I
  change zoom level, the grid shifts in a way that I lose track of where I
  was looking"): a zoom **burst** (the notches between two other grid
  interactions) centres ONE focal tile, chosen at the burst's FIRST notch —
  the tile under the pointer (the pointer's last canvas position, tracked
  by a motion controller), else the current selection. The latch is what
  makes the burst stable: the tiles re-flow at every step (the columns
  shift horizontally — unavoidable, the horizontal rule is absolute), and
  re-hovering per notch would whiplash the view between neighbours (the
  owner caught that flaw in the implementer's first proposal). No timeout:
  the burst ends at any other grid interaction — a selection change (the
  cursor keys, a click, a right-click), a bare-wheel scroll, or a leave —
  and a fresh burst re-hovers (the owner's ruling: taking your time
  zooming must not lose the focus; the escape hatch is any interaction,
  most naturally a bare-wheel notch). The selection itself is untouched by
  the zoom. The centring is tile-true, clamped at the ends, and instant
  (the entry-centring machinery, `grid_center_on`); a vanished anchor
  falls back to the selection's ordinary ensure. The keyboard zoom `z`
  has no pointer: it centres the SELECTION and ends any pending burst.
  The visible tiles re-decode at the
  new size (the session cache is keyed by tile size). Bare wheel scrolling
  is unaffected; in the single-image view
  Ctrl+wheel has no effect.
- **`v` in grid view (R38, rev 1.13):** the single-image no-op list's one
  exception — `v` toggles the **session-persistent grid preview status**
  (default hidden — the P6 default is unchanged; remembered across grid
  leave/re-enter within the session, reset on relaunch, the D25 model).
  ON: the PiP shows over the tiles (from the slot's cached frame or the
  settle path — a newly settling preview pops it up while on); OFF: hidden
  (the slot state is untouched). The single-view PiP state is NOT touched:
  the entry snapshot restores it on leave (when the main state was hidden,
  a grid session that showed the PiP hides it again on leave). The
  state-change-only feedback rule applies as in the single view.
- **Leave — `Esc` reverts, `t`/`Enter` accept (R39; the rev-1.13 leave
  model):** the `Esc` leave displays the **pinned image** — the one from entry
  — restoring its cached frame instantly when it is still the displayed version
  (the dual buffer was never replaced by grid traffic); a failed/missing pin
  (deleted while browsing, or the waiting state) falls back to the current mode's
  ordinary display rule (R1/R8) on the leave rescan. The `t`/`Enter` leave
  instead **accepts the selection** (the open bullet above) — the pin moves to
  the selected image, so a subsequent grid entry's revert target is that image
  (the revert target follows the last grid entry). A grid visit ended by
  neither key (a rescan cannot close the grid) leaves the display state
  untouched, as before.
- **Header (R10; rev 1.13):** while the grid shows, the header sources from
  the **grid selection** instead of the displayed image (which stays pinned
  and unchanged underneath): the title is the selected tile's file's base
  name — updated live on every selection change (the cursor keys, the
  right-click retarget, a rescan re-anchor) — and the subtitle is the
  selected image's data in the R10 format plus the watched directory:
  the watched directory in one of the ladder's combinations (R10 — the
  owner's ladder, rev 1.13: the **data suffixes richest → poorest**
  (`W×H · mtime`; `W×H` alone; nothing) form the outer walk and, at each
  level, the directory forms **full path** → **`~/`-abbreviated** (when
  under `$HOME`) → **`.../basename`** — the first combination that fits
  wins: the data degrades only after every form has failed at the current
  level, so a dropped timestamp can buy back a better path form (the
  owner's refinement); the fit is measured, §12.9). The
  `W×H` is the image's decoded pixel dimensions — filled in when the
  selected tile's decode reports them (a not-yet-decoded selection shows the
  subtitle from the mtime onward). With no tiles (the waiting grid) the
  subtitle reads `no images · «directory form»` (the same ladder). The cycle suffix never appears
  in grid view (no cycle while the grid shows). On leave the header reverts
  to the displayed image per the ordinary R10 rule (the accept/revert
  result). Purely cosmetic — no decode, no selection, no state change.
- **Live (D24):** every rescan re-derives the grid from the navigation list —
  newly settled images appear as tiles at the **newest** end (the selection
  follows its image; a newly selected tile is revealed per the keyboard
  ensure rule — fully visible, minimally, rev 1.12.1), deleted images drop out, and the selection moves to the closest
  tile at or before the vanished one when its image disappears (the §5.5 anchor
  philosophy — the *content* selection stays, the index re-anchors).
- **Tile decode (D25):** tiles are decoded **at the current tile size, on demand,
  as they become visible** (a bounded number of ahead-of-view rows; the exact
  prefetch window is an implementation detail) — through a **bounded backlog**
  (`GRID_DECODE_BACKLOG`, §12.3; the rev-1.12 manual-testing finding): at most
  that many tile decodes are queued or running at any time, **ordered nearest the
  selection's row first** (a huge viewport must not enqueue a hundred decodes at
  once — that starves the display decode and makes a re-entry stare at a black
  screen), and the backlog is **topped up as results arrive** (and on scrolling);
  decoded on the same worker
  thread (§12.4) through the **grid generation family** (§12.5 — a third,
  disjoint generation counter, so a grid result can never be mistaken for a main
  or PiP result), and **cached while the grid shows** (a failed decode shows a
  **placeholder tile** — the standard gray box — plus the ordinary one-line R15
  stderr warning, once per file version; no retry until the version changes, and
  no retry on tile-size change of a failed version). A tile whose decode has
  **not arrived yet** (in flight, or queued behind the backlog) shows a
  **dark-grey placeholder rectangle** in the cell — `GRID_PENDING_COLOR`
  (§12.7), the "an image will appear here" affordance (rev 1.13/R41) — so the
  undecoded cell reads as pending, not as an empty hole; the black gap
  between tiles stays black. The decoded textures live in the **session
  tile cache** (the rev-1.13 addendum, D25): they **persist across grid
  leave/re-enter for the whole session, ALL tile sizes kept** (wheeling
  back a zoom reuses them — the owner's ruling), keyed by (path,
  version, tile size) so a rewrite self-invalidates; a rescan prunes
  entries whose path vanished; the cache is evicted **least-recently-used
  beyond `GRID_CACHE_BUDGET` = 64 MiB** (a paint hit touches the entry's
  recency). A `z`
  rotation (or a Ctrl+wheel step, R43)
  re-decodes the visible tiles at the new size (the in-flight batch is
  superseded — a stale-size result must not fill the current size's
  cache key — while the OTHER sizes' completed entries persist); the
  cache also records each entry's image's ORIGINAL pixel
  dimensions captured pre-scale — the grid header's `W×H` source, R10/rev
  1.13).
- **Keyboard (normative, R39):** in grid view the single-image keys are no-ops
  (`n`/`c`/`space`/`p`/`i`/`r`/`Delete`/`Ctrl+Z`; `Ctrl+C` has nothing to
  copy — the pinned image is not displayed, R34; `v` is the exception —
  the grid preview status, rev 1.13) and the grid keys are:

**Grid help text (normative — shown with the `Keys` header line while the grid
is displayed; R32 grid variant):**

```
Keys
  Right / Left     select newer / older tile
  Up / Down        select one row up / down
  Home / End       select oldest / newest tile
  Enter / t        display the selected image
  Esc              leave the grid (back to the pinned image)
  z / Shift+Z      tile size up / down (64–256 px)
  Ctrl+wheel       tile size up / down (64–256 px, clamped)
  v                preview on/off (session grid status)
  f                toggle full screen
  h / ?            show this help
  q                quit
```

The single-image help list (§5.9) gains one line, after `v`:

```
  t                thumbnail grid on/off
```

- **`--grid` startup (R40/D26):** the startup display image (file target →
  itself, R21; else the newest settled candidate, R1) is decoded **before the
  window maps** (the ordinary §7.1 decode box) and the ordinary R24 `fit_window`
  result on its probed dimensions (§12.3) is applied as the window's
  **pre-map default size** — the window opens already fitted, the grid laid out
  for that canvas, `fitted = True` (the fit pass never fires again); the image
  **is pinned** (its snapshot kept — the `Esc` revert target) and the
  selection starts on its tile; the
  entry semantics apply from the start — the PiP (R38) is hidden from the
  start (a preview version settling during the grid does not pop it up; P6).
  Empty
  directory → the D11 default window, the grid armed and unpinned (the waiting
  message); a failed startup decode → the same, pin kept (R15). `--fullscreen`
  combines (the window goes full screen first, the grid on top — the §7.1
  order); the empty-grid waiting message is the **fourth R16 exception**.
  **Mutually exclusive with `--cycle`** (§4.2, exit 2 — both want the startup
  display).

### 5.15 Right-click menus (R42; rev 1.13)

The menus make the existing functions **discoverable without the keyboard**:
every entry is a §4.4 function shown with its key hint, dispatched through
the **exact key path** — the same semantics, the same R30 overlays, the same
mode rules (a menu `pause` in cycle mode exits the cycle and pins exactly as
the `p` key does). They are **command menus**, not context menus: every item
acts on the current state/selection; in the single-image view the pointer
position has no effect, and in grid view the only pointer effect is the
tile-retarget rule below. **No navigation items** (no
`up`/`down`/`left`/`right`/`home`/`end` — the owner's rule).

- **Trigger:** a right-click (single press, button 3) on the **canvas** — the
  image/letterbox in the single-image view, anywhere on the grid surface in
  grid view; the **header bar is excluded**. Works in windowed and
  `--fullscreen` mode alike and in every windowed state (live, manual, cycle,
  waiting, idle, image-gone) — the menu lists whatever applies to the current
  state.
- **Tile retarget (grid view, the owner's B2):** a right-click **on a tile**
  first runs the selection change to that tile (the outline moves — the same
  selection-change path as the cursor keys, including the animated ensure,
  R41) and then opens the menu; a right-click **off any tile** (the window
  edges, the area past the last tile) opens the menu with the selection
  **unchanged**.
- **Mechanics:** the menu opens at the pointer (a GTK popover); `Esc` or a
  click elsewhere dismisses it (`Esc` closes the menu before the app sees it
  — it does not un-fullscreen or leave the grid); opening it pauses nothing —
  the watcher, the cycle clock, and the decodes continue underneath. The menu
  **snapshots at open**: a rescan behind an open menu does not rewrite it
  (the items re-evaluate on the next open).
- **Visibility rule (the owner's A1):** an item whose action would currently
  be a **no-op is hidden** — not shown greyed out.

**Main-view menu (normative — the item list, in order; the label strings are
normative):**

| Menu item | Hint | Visible when |
|---|---|---|
| `enter fullscreen` / `exit fullscreen` | `f` | always (the label follows the mode) |
| `follow newest image` | `n` | manual or cycle mode with at least one settled candidate (hidden in live mode — it would be a no-op — and in the idle/waiting states) |
| `pause` | `p` | live or cycle mode |
| `start slide show` | `c` | an image is displayed and riview is not already cycling |
| `delete` | `Del` | an image is displayed (not the waiting/idle/image-gone states) |
| `undo last delete` | `Ctrl+Z` | the undo slot is non-empty |
| `show prompt information` / `hide prompt information` | `i` | always (the label flips with the overlay's state — the owner's consistency rule) |
| `copy prompt` | `Ctrl+C` | the displayed image carries a prompt (the R34 effective condition) |
| `show preview` / `hide preview` | `v` | preview mode (`--no-preview` hides the item; the label flips with the PiP's visibility) |
| `show thumbnail grid` | `t` | not already in grid view |
| `quit` | `q` | always |

**Grid menu (normative — the item list, in order):**

| Menu item | Hint | Visible when |
|---|---|---|
| `show this image` | `Enter` | always — acts on the selection (which a right-click on a tile has just set); the `Enter`/`t` accept-leave semantics |
| `enter fullscreen` / `exit fullscreen` | `f` | always (the label follows the mode) |
| `show preview` / `hide preview` | `v` | preview mode — toggles the session grid preview status (rev 1.13; the label flips with it) |
| `leave thumbnail view` | `Esc` | always — the revert leave (displays the pinned image); the hint is `Esc` because `t` now means accept (the owner's B answer) |
| `quit` | `q` | always |

Deliberately **absent from the grid menu**: the single-image functions that
are no-ops in grid view (`follow newest`, `pause`, `start slide show`,
`prompt information`, `delete`, `undo` — "leave the grid, then
act" wrappers would blur the grid's model and are not added; `preview` is
NOT absent any more — `v` works in grid view, rev 1.13) and the
**tile-size entry** (Ctrl+wheel, R43, replaces it — the owner's B answer;
the grid help list, §5.14, carries the discoverability). **No grid
delete/undo** (B1 — the §10 non-goal stands). **No keyboard-shortcuts item**
in either menu (A5) — discoverability at startup comes from the R44 hint
instead.

**The grid view's menu** (R52–R59, rev 1.15; normative, in order — the same
A1 hide-the-no-op rule, dispatched through the exact key paths):

| Item | Key | Condition |
|---|---|---|
| `show this image` | `Enter` | the selection holds an image (hidden on an empty cell) |
| `transpose rows and columns` | `x` | always (hidden with no cells at all) |
| `arrange by images / models / prompts` | `d` | always (hidden with no cells at all) |
| `sync cells (hold)` | `Ctrl+S` | always — hidden while the hold is engaged (a no-op then) |
| `sync cells to older / newer` | `s` / `S` | always — engages the hold from an unheld grid |
| `show cell information` / `hide cell information` | `i` | always — the label flips with the overlay's state |
| `show preview` / `hide preview` | `v` | preview mode — the SHARED session status (the label flips; rev 1.15's PiP-consistency fix) |
| `enter fullscreen` / `exit fullscreen` | `f` | always (the label follows the mode) |
| `switch to the thumbnail view` | `t` | always |
| `leave grid view` | `Esc` | always — the revert leave (the hint is `Esc` because `g` now means accept, mirroring the thumbnail view's rule) |
| `quit` | `q` | always |

Deliberately absent: the stack cycling (`b`/`B` — navigation, the standing
no-navigation-items rule) and the follow-newest keys (`n`/`Shift+N` — likewise);
no grid delete/undo (the §10 non-goal); no tile-size entry (Ctrl+wheel).

### 5.16 Matrix navigation (R45–R51; rev 1.14 — draft)

A `rigen` run over several models with a `vary`-expanded prompt list fills one flat
directory with a **prompt × model grid** of images (the direct sd-server loops
prompts-first, lemond models-first — the flat `Left`/`Right` walk loses the
two-dimensional structure either way). Riview **derives the grid from the images'
own embedded metadata** and navigates it with axis steps. No rigen change, no
`--fmt` requirement, nothing parsed from filenames, nothing written.

- **Membership & coordinates (R45):** a settled candidate is a **member** iff its
  metadata yields both a prompt and a model:

  | Source (first match wins, the §5.10 chunk order) | The prompt is | The model is |
  |---|---|---|
  | PNG `parameters` / `prompt` / `Prompt` / `Comment` chunk | the §5.10 prompt part (before the first `Steps:`-family line) | the `Model:` assignment of the parameter line (`Model: <model file name>` — the verified stable-diffusion.cpp convention) |
  | else the `dgl` var block | the `prompt = "…"` assignment (§5.11 rule) | the basename of the `model_path = "…"` assignment |
  | else (JPEG/WebP EXIF `UserComment` carries a prompt only, or nothing at all) | — | — → **not a member** |

  The read is bounded to the first **64 KiB** (`MATRIX_READ_BOUND`): both backends write
  the text chunks at the file head, before the pixel data (verified: offsets 33/2787 in a
  1.87 MB image). The model string is the model FILE name, not rigen's friendly id —
  consistent per model within a run, which is all grouping needs; it is never displayed
  (the coordinate overlay shows positions, R51).
- **Cells, axes, holes (R46):** a **cell** = one `(prompt, model)` pair; its images are
  ordered by mtime (within one session that IS the batch order). The **prompt axis** and
  the **model axis** are ordered by first appearance in the directory's chronology —
  the fed prompt order and the `--model` list order, backend-loop independent. Sessions
  are not identified: identical pairs merge into one cell. A cell with no members is a
  **hole** (failed generation, deleted image, a pair some session never produced).
- **Keys & movement (R47):** `Ctrl+←`/`→` and `m`/`M` = previous/next **model** (same
  prompt); `Ctrl+↓`/`↑` = next/previous **prompt** (same model); `b`/`B` = next/previous
  **batch image** — the within-cell step, clamped at the cell's edges, no overlay (the
  visible change is the feedback). The axis moves land on the
  neighbouring EXISTING cell (holes skipped), **keeps the within-cell index** (clamped to
  the target cell's size — an overshooting index shows the target's last image), no wrap;
  at an axis end: a SILENT no-op (the `Left`/`Right` convention). Ordinary
  display change (dual-buffer, manual pin); cycle mode exits first (R27); grid view and
  the waiting/idle/image-gone states: no-ops. The three movements are complementary:
  axis keys BETWEEN cells, `b`/`B` WITHIN the cell (never leaving it), the plain
  `Left`/`Right` walk THROUGH the cells (crossing their boundaries freely).
- **Background indexing (R48):** an idle-priority pass extracts coordinates after the
  first image is displayed (25 files per slice); cached per file version
  `(path, mtime_ns, size)` — rescans only ever extract new/changed versions; the matrix
  is current during a live generation. ~320 MB of bounded head reads for 5,000 files
  cold; ~1 MiB retained; no LRU (§12.12).
- **The indexing line (R49):** while the pass runs, a persistent **bottom-right-corner**
  line `indexing 412/5000` (throttled to ~4 Hz; new arrivals grow the denominator
  honestly); purely about the indexing — it never carries queue state and disappears
  only when the matrix completes (a queue cancellation leaves it running). A small/warm
  directory never shows it.
- **The queued jump (R50):** a matrix keypress while indexing queues the move and shows
  the **persistent `please wait, indexing in progress` overlay** in the standard R30
  position; at completion it applies automatically (the overlay becomes the coordinate
  feedback), resolved against the image displayed at that moment. **Every keypress or
  pointer interaction is cancel-then-perform**: the queue dies first — only the
  `please wait` overlay is removed, the indexing line stays — then the action performs;
  a matrix keypress re-queues (latest-wins — mashing `m` yields exactly one jump);
  pointer clicks and scroll events cancel, pointer motion does not; bare `Esc` is the
  explicit cancel (it is otherwise inert in the plain single-image view); passive
  display drift (new files arriving, live following) keeps the queue. A queued step that
  resolves to nothing at completion is a silent no-op (the overlay just disappears). No
  cancel-vs-completion race exists (GTK serializes key events and idles).
- **Feedback (R51):** every effective move (and landed queue) shows the coordinate
  overlay **`model 3/10 · prompt 2/21`** (1-based, display order); axis-end no-ops are
  SILENT (the `Left`/`Right` convention); a non-member display answers
  **`no other models/prompts`** — the user interface never says "matrix"; the §5.9 help
  list carries the two matrix lines; the R42 menus gain nothing (no navigation items).

**Worked examples** (the directory `m/`, default `--fmt` `{model}_{prompt}_{batch_idx}`):

1. **One session, `--model krea zomg --count 3`, two prompts:** twelve images;
   cell (fox, krea) = `[krea_0_0, krea_0_1, krea_0_2]`. On `krea_0_1` (index 1),
   next model → `zomg_0_1` (index 1). The index IS the batch position.
2. **Re-run into the same directory** (`--count 2`, a week later): cell (fox, krea) =
   5 images, mtime-ordered `[s1#1, s1#2, s1#3, s2#1, s2#2]`; the index rule is
   unchanged and deterministic — from index 4 a model step clamps to the other cell's
   last image. "Batch position" degrades honestly to "position in the cell's
   chronological list".
3. **The benchmark directory** (ten single-prompt single-image runs, ten models):
   a 1×10 matrix, one image per cell; `Ctrl+Down` is a silent no-op (the axis
   end — the `Left`/`Right` convention).
4. **Different prompts across sessions** (fox × {krea, zomg}, then cat × {krea, zomg}):
   the axes union — a 2×2 matrix; disjoint-prompt sessions simply extend the prompt axis.

**Movement pseudocode (indicative):**

```python
def matrix_build(cands, cache):
    members = []
    for path, mtime_ns, size in cands:            # the §5.1 scan list
        key = (path, mtime_ns, size)
        if key not in cache:
            cache[key] = extract_cell(path)        # (prompt, model) | None — R45
        if cache[key] is not None:
            members.append((mtime_ns, path, *cache[key]))
    members.sort()                                 # chronological
    prompts, models, cells = [], [], {}
    for mtime_ns, path, prompt, model in members:
        if prompt not in prompts: prompts.append(prompt)   # first appearance
        if model  not in models:  models.append(model)
        cells.setdefault((prompt, model), []).append(path)
    return prompts, models, cells

def matrix_step(matrix, cell, axis, step, index):
    prompts, models, cells = matrix
    pi, mi = prompts.index(cell[0]), models.index(cell[1])
    coords = range(pi + step, -1 if step < 0 else len(prompts), step) if axis == "prompt" \
             else range(mi + step, -1 if step < 0 else len(models), step)
    for i in coords:
        target = (prompts[i], models[mi]) if axis == "prompt" else (prompts[pi], models[i])
        if target in cells:                        # holes skipped
            lst = cells[target]
            return target, lst[min(index, len(lst) - 1)]   # keep index, clamp
    return None                                    # axis end -> honest no-op
```

### 5.17 Grid view — the prompt × model lattice (R52–R59; rev 1.15 — draft)

The **grid view** is the thumbnail lattice arranged by the matrix's own
structure (§5.16): rows = prompts, columns = models (`x` transposes), one FIXED
cell per `(prompt, model)` coordinate — present, empty, or a stack — freely
scrollable on both axes. Rev 1.17 (R64): this is the DEFAULT of six
**arrangements** — the three member coordinates (prompt, model, within-cell
index) take the roles two axes + stack dimension, rotated by `d`/`Shift+D`
(below). It is a **display face** like the thumbnail view (the
main pipeline keeps its live/manual/cycle modes underneath; every leave
restores a real image).

- **Entry & leave (R53):** `g` pins the displayed image (in live mode this
  exits live — the freeze; from cycle mode `g` exits cycle first) and shows
  the grid view; the selection starts on the displayed image's **cell** (the
  newest member's cell when the displayed image is a non-member or nothing is
  displayed). `g`/`Enter` **accept-and-leave** — display the selected cell's
  shown image (ordinary dual-buffer load, manual pin; a no-op on an empty
  cell); `Esc` **reverts** to the entry pin. `g` in the thumbnail view and
  `t` in the grid view switch views directly (the entry pin unchanged). The
  PiP and info overlays hide on entry and restore unchanged on leave (P6);
  the session preview status is shared with the thumbnail view.
- **Entering while indexing (R53):** `g` while the background indexing runs
  PINS the displayed image (live following stops), raises the R50 sticky
  `please wait, indexing in progress` overlay, and QUEUES the entry; at
  completion the grid enters on the pinned image's cell (a non-member pin
  falls back to the newest member's cell). Any other keypress/pointer
  interaction cancels the queue (R50) while the PIN STAYS.
- **The lattice (R54):** one cell per `(prompt, model)` coordinate, **rows = prompts, columns = models** (the transpose, below, exchanges them), every coordinate PRESENT: a cell with members shows its top image; a coordinate with no image is an **empty cell** — a darker, fainter slot ("this is a space on the grid that currently does not have an image... maybe it will never be filled" — the owner) with a faint **dashed** outline (the shape distinction from the solid-outlined still-loading placeholder, `GRID_PENDING_COLOR`, colour-blind-safe); nothing is written inside it (no icon — with many holes an icon per cell becomes noise, the owner's call to try). **No axis labels** (the model names are too long — the owner); `i` identifies the position instead (R57). Columns and rows are at FIXED positions **relative to the lattice** — the columns never reflow (the original requirement: "it cannot float, columns and rows have to be in a fixed grid"); **the lattice AS A WHOLE is centred** in the viewport when it does not fill it — the leftover space pads equally per axis (the owner's refinement: "If the window is larger than what is required for the grid, wouldn't it be nicer to centre the grid? Imagine a fullscreen window and 4 model columns are stuck to the very left of the display") — a scrolling axis pads zero automatically. The content scrolls **freely on both axes** (pixel offsets, clamped to the padded bounds plus the outline overscroll band; the wheel scrolls vertically, `Shift+wheel` horizontally, touchpad deltas pan both axes directly — the C4 lesson; no snapping — the lattice is regular; rev 1.16.1: a press-hold-drag pans both axes too, R62). The tile size, ladder, `z`/`Shift+Z`/Ctrl+wheel zoom and the session tile cache are the thumbnail view's, shared (D25). `x` **transposes** rows and columns ("exchange"/the ×-switch — the owner) — session-persistent like the tile size, with a §5.15 menu entry; after a transpose the selection's cell is made visible with the minimal-un-clip scroll (implementer default). Rev 1.17 (R54 amended): the axes are **sticky** within a grid session — a deletion empties the affected cells but never removes an axis coordinate or shifts any position (additions append as before); the emptied coordinates are pruned only at grid (re-)entry, and a deleted-then-regenerated prompt/model refills its OLD position — the never-reflow guarantee extends to deletions: nothing moves within a session. The within-cell image axis stays positional (a mid-list deletion shifts the later indices — the recorded asymmetry).
- **Empty cells (R54):** a coordinate with no image shows a darker, fainter
  slot (`GRID_EMPTY_COLOR`) with a faint **dashed** outline (`GRID_EMPTY_OUTLINE`)
  — the shape distinction from the solid-outlined still-loading placeholder
  (`GRID_PENDING_COLOR`); no icon inside (the owner: an icon per hole becomes
  noise).
- **Stacks (R55):** a cell with ≥ 2 images shows its TOP image plus the count
  badge (a small number in a circular top-right overlay, `GRID_BADGE_COLOR` —
  a warm amber accent combining with the pale-yellow family; hidden for
  single-image cells). The shown image follows the per-cell session state:
  **follow-newest** (default — a visible cell renews live as newer images
  land) or **pinned** to a version. `b`/`B` with the selection on the cell
  cycles within the cell's mtime list (clamped, silent no-ops at the edges)
  and pins the cell (renewing stops for it; cycling back to the newest does
  NOT un-pin); `n` re-arms follow-newest for the selected cell, `Shift+N` for
  every cell; a grid (re-)entry resets every cell to follow-newest except the
  ENTRY cell, which is pinned to the entry image when that is a member.
  `Enter`/`g`/the click open the shown image — whatever it is — and the
  within-cell index carries into the single view. Rev 1.17 (R55 amended):
  the stack dimension is the arrangement's (R64); the SELECTION carries a
  within-stack position beside the cell; arrivals NEVER move the selection
  or scroll — a new image lands wherever it falls; the one live-tracking
  rule: the SELECTED cell, when following, makes a newly landed stack
  member the shown one and the selection's stack position moves to it; a
  PINNED selected cell keeps its pin (the new member joins the stack, the
  badge grows, the shown image unchanged).
- **Navigation (R56):** the selection is one cell (the 4 px `#ffffb5`
  outline), and it can rest on empty cells: the cursor keys move cell-by-cell
  along the VISUAL geometry (`Right`/`Left` = next/previous column,
  `Up`/`Down` = next/previous row; clamped, no wrap; transposed with `x`),
  `Shift+cursor` jumps to the nearest cell with an image in that direction
  (silent no-op when none exists that way), `Home`/`End` = the visual row's
  ends, `Ctrl+Home`/`Ctrl+End` = the lattice's ends (top-left/bottom-right),
  `PgUp`/`PgDn` page visual rows (the column-keeping clipping rule). The
  keyboard scrolls the minimal distance that makes the selected cell fully
  visible (the outline-inflated rule of the thumbnail view). The header
  sources from the selection like the thumbnail view's (R10): the title is
  the shown image's basename; on an EMPTY cell the title shows the coordinate
  line (`model 3/10 · prompt 2/21` — real information, the overlay
  vocabulary, no "matrix" term; an implementer default for the owner's
  review) and the subtitle degrades as usual; an all-empty lattice shows
  `no images · «dir form»`).
- **`i` — the position overlay (R57):** with the selection on any cell
  (empty or not), `i` shows the coordinate line (`model 3/10 · prompt 2/21`),
  the cell's model file name, and the row's prompt text — word-wrapped,
  persistent until `i` again, rendered at **1.6 em** (twice the first draft's
  0.8 em — the owner), narrowed to its content via `set_max_width_chars` at
  ~60 % of the canvas width (the owner: "the i overlay should narrow to
  something that fits (and word-wrap the prompt)"), elided beyond ~40 % of the
  height (the R33 binary search), and FOLLOWING the selection on every
  navigation (the R33 update-on-swap pattern; the owner's find). Rev 1.17
  (R57 amended): the coordinate line shows ALL THREE coordinates per the
  arrangement — e.g. under stack = model `prompt 2/21 · image 3/7 · model
  4/10` — with the shown member's model file name and the row's prompt text
  as applicable; under the hold it shows the held coordinate (what is
  shown).
- **The transpose (`x`; R54):** rows and columns exchange; the navigation
  follows the visual geometry after the transpose (the owner: fixed axis
  bindings "get very confusing"); session-persistent; the selection's cell is
  made visible after the re-layout (the minimal-un-clip scroll).
- **No delete/undo, no axis labels, non-members absent** (R55/R54; the
  §10 non-goals).
- **The arrangement (`d`/`Shift+D`; R64, rev 1.17):** `d` rotates the stack
  dimension images → models → prompts, `Shift+D` backwards — WRAPPING, no
  clamping (the dimension axis is a closed 3-cycle of roles with no ends;
  the owner: "The dimension axis does not have a beginning or end; it's just
  three dimensions. The stepping has a beginning and an end on that axis,
  just like zoom has — that's why they clamp"); `x` still swaps the two
  spanned axes — six orientations. Under stack = model the lattice is
  prompt × image-index (a cell `(P, k)` holds each model's k-th image for
  P, in the model axis's first-appearance order, honest empty slots where a
  model has no k-th image); under stack = prompt, symmetrically
  model × image-index. All the stack machinery — `b`/`B`, the badge,
  `n`/`Shift+N`, the slideshow (R60/R61), follow-newest — applies to
  whatever the stack dimension is; "older/newer" everywhere means the axis
  order (first appearance; mtime for the image axis). On a switch: the
  per-cell shown-states, touch times, cycle positions and the hold RESET
  (the grid-re-entry precedent); the selection SURVIVES via the
  `(prompt, model, k)` triple mapped into the new arrangement — a selection
  resting on an empty cell has no triple and keeps its VISUAL position (the
  coordinate under the outline may change); the selected cell is centred
  after the re-layout (the `x` precedent). Session-persistent like the
  transpose, reset on relaunch; a §5.15 menu entry. Rev 1.17 post-fix
  (the owner's find): the switch keeps the EXACT combination on the
  selected cell — the reset carries the grid-re-entry precedent's
  ENTRY-CELL PIN (the selected cell pins to the triple's image; a
  plain reset showed the landed stack's top — a different model's
  image); the triple anchors on the STATE image (A-r64-1: a mid-cycle
  transient is decorative, R61 — `d` snaps to the state image like
  every touch, then carries that identity).
- **The hold (`Ctrl+S`/`s`/`S`; R65, rev 1.17):** the grid-wide HELD
  COORDINATE on the stack dimension — every cell shows its image at ONE
  common coordinate, or the honest empty slot where that coordinate has no
  image (absolute; no per-cell hole-skipping). `Ctrl+S` (Shift tolerated)
  **syncs without stepping** — the selected cell's shown member's
  coordinate everywhere ("take what I'm looking at, apply it everywhere");
  `s`/`S` **sync-and-step** — engage the hold AND move one along the held
  axis (older/newer = the axis order), clamped, silent no-ops at the ends;
  `Ctrl+S` again is a silent no-op. The held value is a plain AXIS INDEX —
  stable because the axes are sticky (R54) — so the held coordinate always
  exists: the hold NEVER auto-releases; a fully emptied coordinate holds a
  completely empty plane until stepped out of. An image landing exactly at
  the held coordinate pops into its cell live (the plane fills in); the
  badge keeps counting members; the header sources from the shown image.
  `Enter`/`g`/the click open WHAT YOU SEE (the held image — the R61
  amendment). The slideshow stops SILENTLY on engage (no `pause` overlay —
  the grid flipping is the feedback); `c`/`space` restart the slideshow and
  release the hold; `p` while held is a silent no-op. Release paths:
  `Shift+N` (re-arm every cell), a per-cell `b`/`B` (release + step the
  SELECTED cell from the currently shown image — continuity, landing
  pinned), `n` (release + re-arm the selected cell), `c`/`space`,
  grid (re-)entry. Amended (the owner's ruling): `d`/`Shift+D` NO
  LONGER release an engaged hold — the hold CARRIES, the held
  coordinate re-anchored along the new stack dimension (the selected
  cell keeps its image; the grid re-slices through it). The hold is
  TRANSIENT (the deliberate
  asymmetry with the session-persistent arrangement); it survives `x`,
  navigation, scrolling, `z`/`v`/`i`. An EMPTY selected cell anchors
  at the CARRIED stack position — the hole's address's z (the owner's
  ruling; the carried position tracks the held coordinate). No R30
  overlay (the visible change is the feedback).
- **The wayfinding toast (R66, rev 1.17, amended):** the top-center
  transient — ONE content: the coordinate line at the current
  selection in the organization order (the part order conveys the
  axes AND the line primes the position — the separate organization
  text retired, the owner's ruling). Fired after `d`/`x`, on grid
  entry, on every selection change (holes included — the FULL address
  with the carried stack coordinate), `b`/`B` and
  `s`/`S`; 3 s auto-dismissal, last-wins; always shown (the owner
  retired the suppression while `i` is open). The AVOIDANCE rule: the
  toast pushes below the selected cell (+ 10 px) when the default band
  would cover it (an intersection test in viewport coordinates,
  evaluated at show time).
- **The grid slideshow (R60/R61, rev 1.16):** the grid view's AMBIENT auto-cycle
  — every stack renders its images in sequence on a per-cell random schedule
  (uniform 5–10 s, wrapping through the mtime list; new images join at the end),
  purely as a RENDER-TIME overlay: the shown-state (follow-newest | pinned) is
  never touched, and `Enter`/the click always open the STATE image — never the
  slideshow's transient display. **The master switch**: `c`/`space` start it,
  `p` stops it (every cell reverts to its state image) — for the whole grid,
  session-persisted, default ON; the effective toggles show `cycle on` / `pause`
  (no time information), the no-ops silent. **Per-cell eligibility**: a stack
  cycling when ≥ `LATTICE_CYCLE_GRACE_S` (5 s) have passed since the last TOUCH
  on it — the selection arriving, `b`/`B`, `i`, a right-click select,
  `n`/`Shift+N`; scrolling and passive renewals are not touches. **The selected
  cell cycles too** after its grace (the owner's explicit refinement) — the
  honest consequence being that `Enter` opens the state image, not the on-screen
  transient (`b`/`B` re-syncs deterministically). The advance decodes ride the
  on-demand pipeline; the badge stays; `i` is unaffected. Rev 1.17 (R61
  amended): the hold (R65) interplay — engaging the hold stops the slideshow
  silently (the sweep is gated off while held); `c`/`space` restart it and
  release the hold; the `Enter`-opens-the-state rule is AMENDED for the hold
  layer only — under the hold `Enter` opens the held image, what you see;
  the slideshow's own decorative purity (the touch snaps to the state
  image) is unchanged.

**The grid-view key list (normative — shown with the `Keys` header line):**

```
Keys
  Right / Left     select next / previous column
  Up / Down        select next / previous row
  Shift+cursor     nearest cell with an image
  Home / End       start / end of the current row
  Ctrl+Home / End  the very first / last cell
  b / B            cycle the selected cell's stack
  c / space        start the grid slideshow
  p                pause the grid slideshow
  n                this cell follows the newest image
  Shift+N          every cell follows the newest image
  d / Shift+D      arrange by images / models / prompts
  Ctrl+S           sync cells (hold)
  s / S            sync cells to older / newer
  x                transpose rows and columns
  i                show this cell's prompt and model
  Enter / g        display the shown image
  t                switch to the thumbnail view
  Esc              leave the grid view (pinned image)
  z / Shift+Z      tile size up / down (64–512 px)
  Ctrl+wheel       tile size up / down (64–512 px, clamped)
  v                preview on/off (session status)
  f                toggle full screen
  h / ?            show this help
  q                quit
```

## 6. Directory watching

### 6.1 Mechanisms (R2)

- **inotify (default):** a `Gio.File` monitor on the target directory. *Any* event (created,
  changed, changed-attributes, deleted, moved in/out, owner change) marks the directory dirty.
  Events are **coalesced**: at most one rescan is scheduled per 200 ms (internal constant),
  each rescan being a full enumeration anyway.
- **Polling:** `riview --poll S` replaces the monitor with a timer that rescans every S
  seconds. Used for filesystems without inotify support and as the automatic fallback.
- **Fallback (R14):** if monitor creation fails (GError, e.g. unsupported filesystem),
  `riview` prints a warning to stderr and switches to polling at 1.0 s (or the `--poll`
  value, if given).
- **Re-monitoring (R14):** inotify watches are per directory *instance*: if the directory
  is deleted and recreated — even under a reused inode number — the old monitor is
  silently dead and no further events ever arrive. `riview` therefore keeps a 1 s
  recheck timer in inotify mode that stats the path and recreates the monitor. A
  missing path clears the display to the waiting state (once); a path that exists as
  a directory gets a fresh monitor, and a rescan is issued whenever the recheck
  detects a gap, an inode-number change, or every 5th tick as a safety net (so state
  always converges to disk truth within a few seconds, whatever happened).

### 6.2 Rescan

A rescan (always on the main thread) is: enumerate the directory (`os.scandir`) → stat each
entry → update observed state (§5.3) → pick the best settled candidate (§5.2) → issue a decode
request if the display should change (§5.4). In preview mode (R38) the rescan additionally
partitions out the preview files (§5.1) and issues a PiP decode request when the newest
settled preview version changes (§5.13). Since rev 1.14 the rescan also **feeds the
matrix**: new or changed candidate versions are (re-)queued for background coordinate
extraction and vanished versions are dropped from the cache (R48, §12.12) — the
extraction itself runs on idle slices, never inside the rescan. For the expected workload (a few thousand files at
most) this is a sub-millisecond operation and costs nothing on the main thread.

The first rescan happens at startup, so pre-existing files are displayed without waiting for an
event (subject to the settle window, §5.3).

---

## 7. Rendering

### 7.1 Decode & scaling (R9)

- Images are decoded with `GdkPixbuf.Pixbuf.new_from_file_at_scale(path, W, H,
  preserve_aspect_ratio=True)` on the worker thread, where the target box is
  `W = 2 × scale_factor × window_width`, `H = 2 × scale_factor × window_height` (the 2×
  oversample keeps the image sharp through moderate window resizes and HiDPI), further capped
  by `--max-dim` on the longer side when given, and never enlarged beyond the source's native
  dimensions.
- The pixbuf is handed to a `Gtk.Picture` via `Gdk.Texture.new_for_pixbuf` +
  `set_paintable` (the non-deprecated display API, §13.2), configured
  `content-fit=CONTAIN`: the image always fits the window, is never cropped, and is
  letterboxed with a black background (R17) when aspect ratios differ. (CONTAIN
  preserves the aspect ratio; the deprecated `keep-aspect-ratio` property is not used.)
- Window resize in v1 does **not** re-decode; the 2× oversample absorbs reasonable resizes
  (non-goal: adaptive re-decode).
- Initial window size (the **pre-image default**): 80 % of the primary
  monitor, minimum 900×675 logical pixels; on the first displayed load the
  window is fit to the image per R24/§5.6 (`--fit`, default `ratio`);
  `--fullscreen` overrides to full screen after showing, with the chrome
  hidden (R16).

### 7.2 Formats (R5)

- Decoding capability = the system's GdkPixbuf loaders; on the target system: png, jpeg,
  webp, gif, tiff, bmp (all in the default set), plus avif, svg, ico, pnm, tga, xbm, xpm
  (opt-in via `--extensions`).
- **Animated GIF: first frame only** (GdkPixbuf's loader decodes the first frame; animation is
  a non-goal, §10).
- EXIF orientation is **not** applied (GdkPixbuf default behaviour). Generation pipelines do
  not emit EXIF; this is documented behaviour, not a bug.
- A file whose bytes do not decode to a supported image is a decode failure (§5.4), never a
  crash.

---

## 8. Exit codes

| Code | Meaning |
|------|---------|
| `0` | Normal: window closed, `--print` completed (including printing `none`), or a desktop install/uninstall completed. |
| `2` | Usage / argument validation error (§4.2), or incompatible flags. |
| `3` | Target (directory or file) does not exist at startup. |
| `1` | Any other unexpected internal error (e.g. display unavailable while creating the window). |

`--help` / `--version` exit `0`.

---

## 9. Examples

```bash
# Watch the pipeline output directory (typical use), from the workspace root.
cd /home/max/src/rigen && riview out

# Watch the current working directory (terminal context, R22).
cd out && riview

# Watch the containing directory, starting pinned to one image file (file target, R21).
riview out/frame_012.png

# Full-screen preview while a long batch runs.
riview out --fullscreen

# Companion to `rigen --direct-sd --preview` (rigen spec §6.10): the in-flight
# preview thumbnail overlays the current image picture-in-picture (top-right);
# the main image switches only when the finished image is written (R38).
riview out --preview

# Network filesystem or inotify-quota problems: poll every half second.
riview /mnt/renders --poll 0.5

# Fast pipeline, small files: shorter settle window.
riview out --stable-ms 500

# Low-power machine, huge images: cap the decode at 1024 px on the longer side.
riview out --max-dim 1024

# Window fit (R24): the default fits the window to the image's aspect ratio;
# `exact` sizes the canvas 1:1 to the image (capped at the screen); `off` keeps
# the classic 80 % window. `r` re-fits on demand in any of the three.
riview out                 # --fit ratio (default)
riview out --fit exact     # --fit-window exact is the same (synonym)
riview out --fit off       # pre-image 80 % window, no resize on load

# Thumbnail grid (rev 1.12): browse the settled images as tiles; cursor keys
# move the selection, Enter/t show the selected image, Esc reverts to the
# image from before the grid (R39/§5.14, rev 1.13).
riview out            # then press t

# Suppress the startup hint (R44).
#   riview --no-startup-hint

# Matrix navigation (rev 1.14): a rigen run over several models with a varied
# prompt list (e.g. `rigen --direct-sd --model A B C -p "$(vary 'a {red|blue} fox')"`)
# fills one directory with a prompt × model grid. In the viewer, Ctrl+Right/m
# walk to the next model of the same prompt and Ctrl+Down to the next prompt of
# the same model — the grid is derived from the images' own metadata and is
# ready while the run is still going (the indexing line shows the progress).
#
# Grid view (rev 1.15): `g` shows the same data as a prompt × model LATTICE of
# thumbnails — rows = prompts, columns = models, empty slots visible, stacks
# of a cell's images under a count badge, `x` transposes, `b`/`B` cycle a
# selected stack, `i` shows where you are. `t` stays the linear thumbnail view.
riview out --no-startup-hint

# Grid arrangements & the hold (rev 1.17): `d`/`Shift+D` re-arrange the grid —
# the cells stack images, models, or prompts (`x` swaps the two axes);
# `Ctrl+S` syncs every cell to the step you are looking at, `s`/`S` walks the
# whole grid through that dimension (empty slots where a cell has no such
# image); `b`/`B`, `n`/`Shift+N`, `c` or `d` release the hold.

# Start directly in grid view: the window opens at the size the newest image
# would have produced, with that image pinned for Esc (R40/D26; t/Enter show
# the selection, rev 1.13).
riview out --grid

# Headless: which file would riview show right now? (scripts, tests)
riview --print out
riview --print out/frame_012.png

# Accept AVIF too.
riview out --extensions png,jpg,webp,avif

# Install the app into the desktop: app menu entry + icon + "Open with" on
# folders and images (per user, idempotent; --uninstall-desktop removes it).
riview --install-desktop
```

---

## 10. Non-goals (v1)

- No zoom, pan, rotate, crop, or full-size inspection (fit-to-window only, R9).
- No manual navigation beyond `Left`/`Right`/`Home`/`End`/`p`/`n` (R23/R25/R26) and
  the automatic slide show (R27): no jump to an arbitrary position, no reverse
  (older-end) cycling, no cycle-speed presets beyond ±1 s (R28), no mouse-based
  navigation — riview is a reload viewer with a step-back and a slide show,
  not a browser. *(Amended rev 1.12 — the grid adds tile navigation (R39) — and
  rev 1.14 — the matrix adds the structured movement families (R47): the two axis
  steps and the within-cell batch step): both are structured
  movement families, not arbitrary jumps; still no mouse navigation in the
  single-image view.)*
- **No session identification in the matrix** (R46, rev 1.14): rigen runs are not
  distinguished — identical `(prompt, model)` pairs merge into one cell, mtime-ordered;
  no run-id metadata, no filename parsing (the `{timestamp}`-in-fmt session refinement
  is parked, §5.16). The user avoids concurrent runs as a matter of practice ("I
  actually avoid simultaneous runs as the GPU load doesn't really like that"), so the
  concurrent same-cell interleaving wrinkle is a documented limitation, not engineered
  around.
- **No matrix in grid view** (R47): the matrix keys are no-ops there; the grid's own
  cursor model is unchanged.
- **No visual matrix map** (no overview overlay showing the grid's cells) and **no
  wrap-around** on the matrix axes (R47) — the edges clamp like `Left`/`Right`.
- **Grid view (rev 1.15) scope**: no delete/undo (the B1 non-goal parity with the
  thumbnail view), no axis labels (R54 — the model names are too long; `i`
  identifies the position), non-member images absent (R55 — the thumbnail view is
  their home), no snapping/centring of the lattice (R54 — fixed positions only), no
  startup flag for the grid view (R53 — `--grid` keeps opening the thumbnail view).
- **Stack cycling stays in-view** (R55): a click cannot cycle a stack (it opens);
  cycling is the selected cell's `b`/`B` in the grid view or `b`/`B` in the single
  image view after opening.
- No delete beyond the single displayed image (R36): no multi-select, no delete of images
  that are not on screen.
- No undo beyond the single in-memory slot (R37): one image, lost on quit — no persistent
  or multi-level undo history.
- No trash management: riview never lists, empties, or bulk-restores `.trash` — recovery
  of more than the last deleted image is a file-manager operation on the hidden folder
  (R36).
- No animation of multi-frame images (GIF first frame only).
- No config files, no persistent state, no "remember last directory".
- No recursive watching; subdirectories are never scanned.
- No multi-directory watching in one process (run two `riview` processes if needed).
- No adaptive re-decode on window resize (§7.1).
- No automatic window resize on new loads: the window is sized once on the
  first displayed load (R24 fit pass) and then belongs to the user; re-fitting
  is on demand via `r` only.
- No EXIF orientation handling, no colour-management, no ICC profiles.
- No drag-and-drop of folders or images onto the window — the installed `Gtk` typelib lacks
  `Gtk.GestureDrop` (§13.2). The launch paths are the `.desktop` entry's `Exec %U` (R20)
  and the command line.
- No re-targeting in a running session — no in-app folder picker, no key for it: to watch
  something else, quit and relaunch (rev 0.8 design decision; the `.desktop` entry makes
  relaunches cheap).
- No notifications, tray icon, or D-Bus interface.
- No Windows/macOS port (Linux; inotify with a polling fallback).
- No PiP interaction (R38): the preview overlay is not selectable, navigable,
  deletable, or movable, and no key controls it; a single PiP only — with several
  concurrent preview files only the newest is shown, no tiling; no preview management
  beyond the overlay itself (no listing, opening, or deleting of preview files as such).
- **Grid-view mouse interaction** (R39, amended during implementation,
  owner-confirmed; rev 1.13 adds the third and fourth gestures): a **single
  left click on a tile** selects and
  opens it (the instant-`Enter` semantics — the pin moves and the grid leaves at
  once, §5.14), the **mouse wheel** scrolls the view freely (tiles that scroll
  into view decode on demand; the keyboard selection re-syncs the view),
  **Ctrl+wheel** steps the tile size (R43), and a **right-click** opens the
  command menu (R42, §5.15 — on a tile it first selects it). Everything
  else stays out: no drag, no hover states, no multi-select, no
  grid-side delete/undo (`Delete`/`Ctrl+Z` are no-ops in grid view — the
  rev-1.13 menu adds no tile delete/undo either, B1), no renaming or
  moving from the grid, no tile labels, file names, or hover zoom; no
  PageUp/PageDown ~~or jump-by-tiles-beyond-Home/End~~ — *amended rev 1.13:
  `PgUp`/`PgDn` ARE grid keys now (the owner's bonus-extra addendum — one
  row less than the full view, column-keeping, clipped; deliberately
  absent from the help overlay); no jump-by-tiles-beyond-Home/End*; no cross-directory grid (the
  grid shows the target directory's settled images only); no continuous tile
  zoom (the D25 ladder only, R43); no menu customization (the item lists are
  fixed, §5.15).
- **No persistent grid settings** (D25): the tile size is session-persistent and
  resets to the 128 px default on relaunch (no config files, R11); the grid tile
  cache is a MEMORY-BOUNDED session cache (the rev-1.13 addendum: it
  persists across leave/re-enter, LRU-capped at `GRID_CACHE_BUDGET` 64 MiB
  — no disk cache).

---

## 11. Verification plan

Headless cases (runnable in a plain shell, no display needed — `tests/test_riview.py`):

1. **`--print`, empty dir** → prints `none`, exit 0.
2. **`--print`, two PNGs, staggered mtimes** (`touch -d`) → prints the newer one (absolute
   path), exit 0.
3. **`--print` filtering** → a `.txt`, a hidden `x.png`, and a subdirectory `sub/a.png` are
   all ignored.
4. **`--print` tie** → equal mtimes → byte-wise greatest name is printed.
5. **`--print` custom extensions** → `--extensions bmp` ignores a PNG, picks a BMP.
5a. **`--print` file target** → `--print DIR/img.png` prints that file's absolute path;
   `--extensions bmp` does not change the result (R21).
5b. **`--print` non-image file target** → exit 2, message on stderr.
5c. **`--print` no target** → the CWD is used regardless of launch context (§4.3).
6. **Startup errors** → non-existent dir → exit 3 + stderr message; dir that is a regular
   file → exit 2; non-image file target → exit 2; `--poll 0` / `--stable-ms -1` /
   `--extensions ''` → exit 2; `--print --fullscreen` → exit 2; `--install-desktop DIR` /
   `--install-desktop --print` / `--install-desktop --uninstall-desktop` → exit 2.
7. **Selection logic (unit)** → newer-only: old `cp -p` copy-in does not displace current;
   tie keeps current; in-place mtime change reloads; deleted current falls back to newest.
8. **Settle logic (unit, fake clocks)** → a file observed changing across two scans does not
   settle; a file static for the window settles; mtime-older-than-window fast path settles at
   first sighting; `--stable-ms 0` settles immediately.
8a. **Desktop install (R20)** → `--install-desktop` with `XDG_DATA_HOME` pointed at an empty
   tree → `applications/com.lemonade.riview.desktop` and
   `icons/hicolor/scalable/apps/com.lemonade.riview.svg` are written; the entry contains
   `Exec=<abs path of the riview script> %U`, `Icon=com.lemonade.riview`,
   `MimeType=inode/directory;…`, `Terminal=false`; a repeat run stays green (idempotent).
8b. **Desktop uninstall (R20)** → `--uninstall-desktop` removes both files; with nothing
   installed → note on stderr, exit 0.
8c. **Launch-context classifier (R22, unit)** → `DESKTOP_STARTUP_ID` set → GUI; controlling
   tty present, no env var → terminal; no controlling tty → GUI.
8d. **`--fullscreen` no target, no display** → a child with a controlling terminal (pty)
   classifies as terminal → CWD → GTK init fails → exit 1; a pty-less child (`setsid`) classifies
   as GUI → usage error → exit 2.
8e. **Navigation order & stepping (R23, unit)** → the navigation list orders settled
   candidates by (mtime_ns desc, name desc); `Left`/`Right` move one index from the
   current position and clamp at both ends (no-op); `n` → index 0 (live mode).
8f. **Pinning (R23, unit, fake clocks)** → with a pinned path: a *newer* candidate
   settling does not displace the pinned path (R3 suspended); an in-place update of the
   pinned file reloads only once settled (display holds the old version meanwhile); the
   pinned file removed from the candidates → image-gone state (display cleared, pin
   kept, no auto-switch); the file reappearing and settling → display restored to it;
   `n` → live mode (newest settled, or `None`).
8g. **Fit geometry & header probe (R24, unit)** → the pure `fit_window`
   computation: `ratio` fits the image's aspect ratio inside the budget box
   (landscape, portrait, square) with canvas + header = window (header
   correction); `exact` is image ÷ scale factor at 1:1; `exact` larger than
   the screen → ratio fit within the full-monitor-minus-header cap; a tiny
   image → 320 px floor with the ratio preserved; `off` → no fit. The pure
   `probe_dimensions` header probe: PNG / JPEG / WebP (VP8, VP8L, VP8X) /
   GIF / BMP → (w, h); TIFF, unrecognized, and truncated input → None.
8h. **Fit-once, `r` & startup size (R24, unit, fake window)** → the fit pass
   resizes the window exactly once, on the first displayed load, and never
   again (a second load or a navigation request resizes nothing); `r`
   re-fits to the currently displayed image; `r` is a no-op in `off` mode, in
   `--fullscreen`, and with no image on display; the `--fit-window` synonym
   parses to the same mode; the window opens at the fit size of an already-
   settled newest file (early fit; header 47 px fallback; `exact` and file
   targets (R21) alike) and at the 80 % default box when there is no
   settled candidate or the fit mode is `off`; the portable resize chain
   (`resize` → pre-presentation `set_default_size` → post-map size-request
   grow; shrink is a no-op); the post-map clamp release is regression-tested
   with a **real `GLib.MainLoop` spin** proving the no-argument timeout
   callback fires and releases the `set_size_request` minimum (§13.2).
8i. **Cycle target (R27, unit)** → the pure `cycle_target(ordered,
   anchor, failed)`: adjacent newer step (list `[D,A,B,C]`, anchor `C` → `B`);
   at the newest end → wrap to the oldest (anchor `D` → `C`); a deleted slide
   (virtual anchor not in the list) → first settled strictly newer than the
   anchor, else the wrap; a newly settled image at the newest end is only
   reached by the normal walk (anchor `B` → `A`, not `D'`); a failed version
   between the anchor and the newest is skipped, and an all-failed span falls
   through to the wrap; single-element list → the same element (no advance);
   empty list → `None`; every candidate failed → `None`.
8j. **Cycle time (R28)** → `--cycle-time 0` / `--cycle-time -3` → exit 2;
   `--cycle-time 9.5` → exit 2 (integer-only); default is 9 s; `--cycle
   --cycle-time 3` → starts in cycle mode at 3 s (combinable — rev 1.7.3
   fix); `--cycle 5 --cycle-time 3` → 3 s (`--cycle-time` takes precedence); `--cycle 0`
   / `--cycle 2.5` → exit 2; the clamp
   logic: `Up` adds 1 s (no upper bound), `Down` subtracts 1 s, floor 1 s
   (no effect at the floor); the rescale logic: 9 s with 2 s elapsed, `Down`
   ×2 → 7 s → the current slide's deadline moves to now+5 s (elapsed
   preserved) and the following interval is 7 s; a new time shorter than the
   elapsed time (e.g. 8 s elapsed, `Down` to 2 s) moves the deadline to the
   past → advance at the next tick; outside cycle mode the keys change the
   stored value only (no deadline exists).
8k. **Keypress feedback overlay (R30, unit + fake window)** → the effective
   keypresses map to the overlay text with the current cycle time (`c` →
   `cycle on: {N}s`, `p` → `pause`, `n` → `newest live image`, `Up`/`Down` →
   `cycle: {N}s`); no-op keypresses show nothing (`c` while cycling, `n` in
   live mode, `p` in manual mode, `Down` at the 1 s floor); windowed mode shows
   the same overlays (pre-release amendment — the 10% margin is canvas-based
   in both modes); the overlay is armed for 1 s and then
   hidden (fake timers); a second feedback keypress within the 1 s replaces
   the text and restarts the timer; a full-screen toggle dismisses an active
   overlay; the overlay does not touch the cycle deadline (the R28 clock
   invariant) and is not shown at startup.

8l. **`space` cycle/pause toggle (R31, unit + fake window)** → `space` while
   not cycling starts the cycle exactly as `c` (overlay `cycle on: {N}s`);
   `space` while cycling stops the cycle and pins exactly as `p` (overlay
   `pause`); a no-op dispatch (idle state) shows nothing;
   the overlay text is the dispatched action's (R30).
8m. **Prompt extraction (R33, rev 1.8, unit — no display)** → `extract_prompt`
   is a pure function of the file's bytes: fixture PNGs with a `parameters`
   chunk (single-line prompt; multi-line prompt with the `Steps:` metadata
   line split off; `zTXt` compressed variant; key not in the set → ignored),
   a JPEG / WebP EXIF `UserComment`, a file with no prompt text, an unknown
   format, and a prompt beyond the 8 MiB read bound (→ not found) — each
   asserts the extracted text or "not found" (the waiting / idle /
   image-gone states likewise yield `no information` — no displayed file).
   **Rev-1.11 iTXt/`dgl` fixtures:** an iTXt `parameters` chunk with empty
   language tag and empty translated keyword (the new sd-cpp layout — the
   pre-1.11 parser yielded `b''` as the key and missed it); an iTXt with
   non-empty language tag / translated keyword (the chunk's own key still
   wins); a zlib-compressed iTXt (flag = 1, method = 0); a `dgl` chunk
   beside a `parameters` chunk (the parameters path wins — first match);
   a lone `dgl` chunk (the var-block `prompt = "…"` is extracted,
   `negative_prompt` is not); a `dgl` chunk without a prompt line (→ not
   found); and the regression pair from `out/` (the old `tEXt` image and
   the new iTXt image both extract).
8n. **Prompt copy seam (R34, rev 1.8 amendment 5, unit — no display)** → the
   text `Ctrl+C` hands to the clipboard is a pure function of the pre-press
   state: a displayed image with an embedded prompt → **exactly that prompt**
   (the R33/§12.11 extraction — the same string the overlay shows, multi-line
   prompts included); a displayed image without a prompt → **nothing** (no
   clipboard write); no displayed image (waiting / idle / image-gone) →
   nothing. The R30 feedback decision follows the effective-only rule: an
   effective copy → `prompt copied`; a no-op copy → no overlay.
8o. **Prompt overlay wrap width (R33, rev 1.8 patch, unit — no display)** →
   the wrap width is a pure function of the canvas width and the rendered
   image width: `min(0.8·canvas_w, max(0.8·image_w, 0.5·canvas_w))` —
   image wider than the canvas (or oversized in `off` mode) → 0.8·canvas_w
   (the pre-patch rule, unchanged); rendered image ≥ 62.5 % of the canvas →
   0.8·image_w (the column hugs the letterboxed image); rendered image
   < 62.5 % of the canvas → 0.5·canvas_w (the floor). Recomputed at show
   time, at every display change (update-on-swap re-applies it), at a
   full-screen toggle, and at an `r` re-fit while visible; windowed and
   `--fullscreen` alike.
8p. **Info overlay reflow seam (R33, rev 1.8.3, unit — no display)** →
   the **50 ms poll** (a zero-argument GLib timeout; a `True` return
   keeps the source; removed via `GLib.source_remove`) is a pure
   function of the canvas size and the cached full extracted text: size unchanged → **no label writes** (the
   two integer reads are the whole cost); size changed → wrap / elision /
   margin re-applied **from the cache** — the extraction is **not**
   called (a resize changes no file), and a grow de-elides (the cache is
   the unelided text). The callback is installed on show and removed on
   hide / `h`-dismiss / shutdown — nothing runs while the overlay is
   hidden. (Manual side: case 42's drag-resize check.)
8q. **Trash naming & post-delete targets (R36/R37, rev 1.10, unit — no display)** →
   the trash destination name is a pure function of (target-directory listing, base
   name): a free name → unchanged; an occupied name → the first free `name.1.ext`,
   `name.2.ext`, … (never overwrite; the same rule serves the way back from `.trash`).
   The post-delete display target is a pure function of (navigation list, deleted entry,
   mode): manual/cycle → the newer neighbour, else the newest, else "clear the pin →
   waiting"; the cycle target additionally resets the deadline to `now + cycle time`;
   live → newest settled, else waiting. The undo target is the slot's original path with
   the same collision rule; an empty slot → no-op. `.trash` itself never appears in a
   candidate scan (hidden, §5.1).
8r. **Preview-name classification (R38, rev 1.11, unit)** → `is_preview_name` is a pure
   function of (name, exts): `shot_001.preview.jpg`, `frame.preview.png`,
   `x.preview.jpeg`, `UPPER.PREVIEW.JPG` (case-insensitive) → preview;
   `shot_001.jpg`, `foopreview.jpg` (no `.preview.` separator),
   `shot_001.preview.jpg.png` (the final suffix is `.png`, not `.preview.png`) →
   not; an extension outside `--extensions` (e.g. `.preview.txt`) → not a candidate
   at all (§5.1). With `--preview` off, a preview-named file classifies as an
   ordinary candidate.
8s. **Preview-mode selection & PiP target (R38, rev 1.11, unit, fake clocks)** →
   with the flag on: `partition_previews` keeps preview files out of `main` — a
   newest preview file does not displace the display (`pick_best` over `main`
   never returns one), the navigation list and `cycle_target` never contain one,
   and `--print --preview` excludes them while `--print` alone does not; the PiP
   target (`pip_target` over the settled previews) is the newest by §4.3 order —
   two preview files → the newer; an unsettled rewrite of the newest → the
   previously decoded frame holds (dual buffer); the preview set emptied → the PiP
   hides (slot cleared); the displayed preview file removed while a newer unsettled
   preview file exists → the last frame holds until that file settles (no blink,
   fake clock); a new preview settling → the PiP shows it; the settle gate applies
   to previews identically (§5.3 — `--stable-ms 0` → immediate). With the flag off
   the same directory behaves exactly as before rev 1.11.
8t. **PiP sizing, live resize, `v` toggle & feedback (R38, rev 1.11, unit, fake
   window/clocks)** → the PiP box is **20 % of the canvas in BOTH axes** and does
   NOT depend on the main image (`_pip_box`); the display aspect-fits into it with
   the scale capped at **2× the preview's native size** — a small preview
   upscales to the cap, a large one downscales into the box, a moderate one is
   untouched; the decode target equals the display size (an unprobeable file →
   the box); the **50 ms poll** re-applies a changed implied size (a window drag,
   a main-image change) and stops when the PiP hides; the parser default is
   preview mode on, `--no-preview` off, `--preview` the explicit default (§4.1);
   **`v`** flips `pip_enabled` — OFF is non-destructive (the frame and slot state
   are preserved, the poll stops, an in-flight decode is superseded) and shows
   `preview off` only when nothing was shown; ON runs the rescan synchronously —
   the cached frame re-shows with no re-decode (same version), a settled preview
   decodes (imminent — no text), nothing-to-show → `preview on`; a reposition
   while disabled is gated.

GUI cases (require a graphical session — run inside COSMIC; this workspace's shell has no X
authority, so these are manual/semi-automated):

9. **Waiting state** → `riview` on an empty dir shows the placeholder (white text on a
   black canvas); no crash.
10. **First image** → copy a finished PNG in → it is displayed within ≈ settle window + decode;
    header shows base name, dimensions, mtime; the letterbox around the image is black (R17).
11. **Newer file switches** → copy a second PNG with a newer mtime → display switches
    automatically.
12. **In-place update** → overwrite the displayed PNG (different content, new mtime) → display
    reloads automatically.
13. **Half-written file** → write 10 % of a large PNG's bytes, wait > settle window, then
    finish the write → the viewer must **never** show the partial image; it shows the final one.
    (With `--stable-ms 0` the partial may be attempted; a failed decode must then keep the
    previous image intact — R7.)
14. **No backward switch** → `cp -p` an older-mtime file in → display unchanged (newer-only).
15. **Deletion** → remove all images → waiting state returns; add one → displayed.
16. **Corrupt file** → write settled invalid bytes as `z.png` (guaranteed-newest mtime) → one
    stderr warning, previous image retained, no repeated warnings while the file is unchanged.
17. **Polling mode** → `--poll 0.5` repeats cases 10–12 with equivalent behaviour.
18. **Fullscreen** → `--fullscreen` starts full-screen, image only (no header bar, no
    waiting text — just the black canvas and the image); window close exits 0.
    (Keypress feedback: cases 37/38, R30.)
19. **`--max-dim`** → a 4096 px source with `--max-dim 512` shows a ≤512 px decode (header
    dimensions confirm).
20. **Directory delete + recreate** (inotify mode) → `rm -r out && mkdir out` and drop a new
    PNG → monitoring re-establishes and the new image appears (R14).
21. **GIF** → a multi-frame GIF shows its first frame, stably.
22. **SIGINT/SIGTERM** → clean exit, code 0, no traceback.
23. **Keyboard shortcuts (R18)** → with the window focused: `q` quits (rc 0); a `Ctrl+C`
    **keypress with the window focused** copies the prompt (R34 — it is *not* a quit;
    cases 8n/43); a `Ctrl+C` **in the terminal** (SIGINT) quits cleanly (rc 0, no
    traceback); `f` toggles full screen both ways (header bar
    hidden in full screen, back on exit); `Esc` leaves full screen and does nothing in
    windowed mode; `Ctrl+q` / `Ctrl+f` are **not** shortcuts (leave the keys unhandled).
24. **Canvas double-click (R19)** → a left double-click on the image *and* on the black
    letterbox both toggle full screen ↔ windowed (header bar hidden in full screen, back on
    exit); a double-click on the header bar does nothing; single clicks do nothing.
25. **Idle state (R22)** → launched from the app menu / panel (no target, GUI context) →
    black canvas with the wrapped message, header subtitle `no file`, `q` quits cleanly.
26. **Desktop entry (R20)** → after `--install-desktop`: the entry and icon appear in the
    app grid and in Files; right-click a folder → "Open with riview" → directory mode;
    right-click a PNG → file target (starts pinned to it, R21); `--uninstall-desktop` removes the entry and icon.
27. **File target (R21, rev 1.7.4)** → `riview out/x.png` with `out/` holding ≥3
    settled images: the window opens showing **x.png immediately** (no waiting
    state; header shows its name/dimensions/mtime; mode is manual, pinned);
    overwriting x.png in place reloads it once settled (R4); a newer *other*
    image in `out/` does **not** displace it (the pin, R23); `Left`/`Right`
    step through `out/`'s settled candidates from x.png's position, `Home`/`End`
    jump to the oldest/newest; `n` → newest + live following; `c` → the cycle
    starts **at x.png**; deleting x.png → the **image-gone** state (black canvas
    + message, pin persists); recreating it (after it settles) restores the
    display without a keypress.
28. **Terminal CWD (R22)** → `cd out && riview` (no argument) watches the CWD — no idle
    message appears.
29. **Manual navigation (R23, rev 1.5)** → `riview out` with ≥3 settled images:
   `Left` steps one image older per press, `Right` back toward the newer end;
   every keypress pins the display after the step, so while browsing manually a
   newly settled image does **not** displace it. In live mode `Right`/`End` (and
   `Left`/`Home` with a single image) leave the display unchanged but **pin it**
   — the stream is frozen; `n` resumes live following (a newly settled image
   then displaces the display, R3). Delete the pinned image → black canvas with
   the image-gone message; `Left`/`Right` **keep scanning from where the image
   was** (the pin remembers its mtime); `n` → newest + live following; recreating
   the file (after it settles) restores the display without a keypress. The keys
   behave identically in full screen (`f`); there the image-gone state is a bare
   black canvas (R16).
30. **Movement keys from a file target (R23/R25/R26/R21, rev 1.7.4)** → `riview
    out/x.png` with ≥3 settled images: `Left`/`Right` step one image older/newer
    through `out/`'s settled candidates (starting from x.png's position) and pin
    the result; `Home`/`End` jump to the oldest/newest and pin; `p` is a no-op
    (already pinned — no overlay); `n` → the newest image + live following
    (overlay `newest live image`); in a directory holding **only** x.png the
    movement keys have no observable effect (single-candidate clamping, R23).
31. **Window fit (R24)** → default (`ratio`): a square image opens in a near-square
   window with no visible letterbox after the first load; a portrait image in a
   portrait window (header-corrected). `--fit exact` at scale factor 1: canvas =
   image pixels (± window-manager constraints); an image larger than the screen →
   window = full screen minus the header bar. `--fit off` → the classic 80 % window,
   no resize on load. A new load of a different size → the window does **not**
   resize (letterbox as needed); `Left` to another image → no resize; `r` → the
   window re-fits to the currently displayed image. In `--fullscreen`: no fit pass,
   `r` has no effect. Multi-monitor: drag the window to a second (differently
   sized) monitor → `r` re-fits to *that* monitor (ratio budget / exact cap).
32. **Home/End jump (R25, rev 1.5)** → `riview out` with ≥3 settled images: `Home`
   jumps to the oldest image and pins it (a newly settled image does **not**
   displace it); `End` jumps to the newest and pins it — a newly settled image
   still does **not** displace it (`n` is needed to resume live following). `End`
   in live mode → display unchanged, **now pinned** (frozen); `Home` with a single
   settled image → pinned in place; at an end the matching key pins in place.
   Delete the pinned image → image-gone state: `End` → the newest, **still
   manual**; `n` → the newest, live. Single-file mode: no observable effect. A
   jump never resizes the window (R24).
33. **Pause (R26)** → in live mode: `p` freezes the display — a newly settled
   image does **not** displace it; `n` resumes following. In the
   rewrite-in-flight window `p` keeps the displayed image (whereas `End` jumps
   to the newest settled). Manual mode, image-gone, waiting: no observable
   effect.
34. **Cycle mode (R27, rev 1.6)** → `riview out` with ≥3 settled images:
   `c` → the header indicator appears; after ≈ one cycle time the display
   advances to the next newer image, again after the next interval, and after
   the newest image it **wraps to the oldest** and keeps cycling. A newly
   settled image during the cycle does **not** interrupt the current slide; it
   appears once the cycle reaches the newest end and continues into it. `Left`/
   `Right`/`Home`/`End`/`p` mid-cycle **stop the cycle** and pin per the R23
   two-phase rule (display now manual — a newly settled image does not
   displace it); `n` mid-cycle stops the cycle and resumes live following (a
   newly settled image then displaces the display, R3). `f`/`r`/double-click
   mid-cycle: the cycle continues. Delete the currently shown slide → the
   canvas holds the image (no image-gone text) until the next advance, which
   continues from where the image was. Delete **all** images → waiting
   state, cycle still active; add an image → it becomes a slide at the next
   advance. `c` in the waiting state → armed cycle; first settling image
   becomes the first slide. A corrupt newest image (guaranteed-newest
   mtime, settled, invalid bytes) → one stderr warning, the advance skips it
   to the next image (or wraps), no retry storm (R15). File target (R21): `c`
   starts the cycle at the target file. Advances never resize the window (R24).
35. **Cycle time (R28)** → `riview out --cycle-time 3` → advances every ≈ 3 s.
   `Up` during the cycle → the *current* slide's remaining time grows by 1 s
   (elapsed preserved) and every following interval is 1 s longer; `Down`
   shrinks the current remaining time accordingly — an image already shown
   for longer than its new cycle time advances at once. `Down` to 1 s → the
   floor; further `Down` has no effect. `Up`/`Down` **outside** cycle mode
   change the stored time only (visible in the indicator once `c` is
   pressed). `--cycle-time 0` → exit 2. In-place rewrite of the currently
   shown slide (new version of the displayed file) → reloads once settled
   (R4) with the cycle clock **not** reset — the next advance is on schedule
   (confirmed edge case).
36. **Cycle at startup (R29, rev 1.6)** → `riview out --cycle` with ≥3 settled
   images: the window opens showing the **oldest** image (not the newest — the
   R3 startup display is bypassed), indicator shown; advances toward the newer
   end every cycle time; wrap newest→oldest as usual. `--cycle 5` → the cycle
   starts at 5 s (every ≈ 5 s). Empty directory at
   startup → waiting state; the first settling image becomes the first slide;
   a second image settling afterwards is the next advance (strictly newer
   than the anchor). `Left`/`n` exit the cycle as usual. File target (R21):
   `riview out/x.png --cycle` starts the cycle **at x.png** (the oldest-start
   rule does not apply — rev 1.7.4); `--print --cycle` prints per R12 and exits
   (inert).
37. **Full-screen keypress feedback (R30, rev 1.7)** → `riview out
   --fullscreen --cycle-time 3` with ≥3 settled images: `c` → a pale-yellow
   `cycle on: 3s` on a semi-transparent gray shade, centered horizontally about
   10% up from the bottom of the canvas, gone within ≈ 1 s; `Up`
   → `cycle: 4s`; `Down` → `cycle: 3s`; `Down`×2 → `cycle: 1s`, then `Down` →
   **no** overlay (the 1 s floor, R28); `p` → `pause`; `n` → `newest live
   image`; `n` again (now live) → no overlay. `c` followed by `Up` within the
   1 s → the text is replaced and the visible lifetime restarts at ≈ 1 s
   (last wins). The cycle keeps advancing on schedule throughout — the
   overlay neither resets nor shifts the clock (R28). `f` → windowed: an
   active overlay is dismissed immediately, and the overlays continue on the
   canvas below the header (case 38). `--cycle --fullscreen` at startup
   → no overlay at open. Single-file mode: `c`/`n`/`p` are no-ops → no
   overlay; `Up`/`Down` still show `cycle: {N}s` (the stored value changes,
   R28).

38. **Windowed keypress feedback (R30, rev 1.7 pre-release amendment)** →
   `riview out --cycle-time 3` (windowed) with ≥3 settled images: the same
   four overlays (`c` → `cycle on: 3s`, `p` → `pause`, `n` → `newest live
   image`, `Up`/`Down` → `cycle: {N}s`) on the canvas **below the header bar**
   — pale-yellow on a semi-transparent gray shade, bottom center, its bottom
   edge about 10% up from the canvas bottom — gone within ≈ 1 s; the header
   keeps its persistent status (`· cycle Ns` marker, R10/R28) alongside the
   transient overlay; same no-op rules (no overlay for no-ops); same
   replace/restart within the 1 s; `f` (to full screen) dismisses an active
   overlay immediately and the overlays continue on the now header-less
   canvas. Nothing at startup (`--cycle` windowed opens without one).

39. **`space` cycle/pause toggle (R31, rev 1.7.2)** → `riview out
   --cycle-time 3` (windowed) with ≥3 settled images: `space` → `cycle on:
   3s`, the slides advance every ≈ 3 s; `space` again → `pause`, the cycle
   stops and the current slide is pinned (manual mode — `Left`/`Right` step
   from it); `space` again → `cycle on: 3s`, the cycle restarts at the
   currently shown image; `space` in the idle state does nothing (no
   overlay); for a file target (R21) it starts the cycle at the target file (as `c`).

40. **File target — extension bypass and cycle start (R21/R29, rev 1.7.4)** →
   `riview out/x.bmp --extensions png` (x.bmp settled, plus settled PNGs in
   `out/`): x.bmp displays **immediately** at process start, pinned (manual
   mode); `Left`/`Right` navigate **through** x.bmp (the target file bypasses
   `--extensions`, §5.1); `--cycle` / `c` start the cycle **at x.bmp**
   (advancing toward the newer end and wrapping as usual — x.bmp included among
   the slides); `riview out/x.tga` (extension not in the default set) → exit 2
   (the default-set gate, §4.2 — `--extensions` does not lift it).
41. **Keyboard help (R32, rev 1.7 amendment 4)** → live directory with 3 settled
   images: `h` → the centered 13-line list (`Keys` header + 12 key lines, the exact
   §5.9 text) appears on the canvas over the current image; header/status unchanged.
   `h` again → closes (no re-show). An unbound key (`a`) → closes, display
   unchanged. `n` with the help displayed → closes **and** switches to the newest
   image, then the R30 `newest live image` overlay shows for 1 s (the two never
   coexist). Cycle mode: the timer keeps ticking under the overlay — the slide may
   change while the help is displayed — and `space` with the help displayed →
   closes and stops the cycle, pinning the *current* slide (R30 `pause` overlay).
   In the idle state (R22) `?` shows the same list. With the prompt
   information overlay (R33) displayed, `h` → the info overlay is dismissed
   and the list appears; dismissing the help does **not** re-show the info
   overlay (no state remembered); `i` again re-shows it. Nothing is shown at
   startup (including with `--cycle`); `--print` unaffected.
42. **Prompt information overlay (R33, rev 1.8)** → a directory with settled
   `rigen` images (embedded `parameters` chunk) and one image without
   metadata: `i` → the displayed image's prompt appears bottom-center, above
   the R30 feedback zone, word-wrapped at 80 % of the rendered image width
   (window fitted to the image: 80 % of the canvas, as before), and stays
   on screen (no timer); `i` again → it disappears. Step to the
   metadata-free image (`Left`/`Right`) → the overlay's text switches to
   `no information` (still displayed); step back → its prompt returns.
   Cycle mode with the overlay displayed: every advance updates the text to
   the new slide's prompt (the timer ticks underneath); `c` itself shows the
   R30 `cycle on: {N}s` **below** the overlay, expiring after 1 s while the
   overlay stays. Waiting state (empty directory), idle (R22), and
   image-gone: `i` → `no information`. **Letterboxed window (1.8.2):** with
   the window wider than the image (`--fit off` with a small image, or
   full-screen on a small image) the prompt column hugs the **image** —
   word-wrapped at 80 % of the image's rendered width, not the window's, so
   the text no longer runs across the letterbox; a very narrow image (less
   than 62.5 % of the canvas width) keeps the column at least 50 % of the
   canvas width. `r` with the overlay displayed re-fits and repositions it
   (the wrap follows the new rendered width). **Drag-resize (1.8.3):**
   with the overlay displayed, drag the window smaller → the text
   re-wraps and, once the height budget is exceeded, re-elides **live
   during the drag** (no `i` toggle needed); drag it back larger → the
   elision lifts from the cached full text; the bottom edge tracks 22 %
   of the new canvas height. Hidden: a drag resizes nothing else (the
   observation is not installed). `h` with the overlay displayed → the
   overlay is dismissed and the help list appears; dismissing the help does
   **not** re-show it; `i` again re-shows it (and vice versa). `f` keeps the
   overlay through the full-screen toggle, repositioned. `i` shows no R30
   feedback. Nothing is shown at startup; `--print` unaffected.
43. **Prompt copy (R34, rev 1.8 amendment 5)** → a directory with settled
   `rigen` images (embedded `parameters` chunks) and one image without
   metadata: `Ctrl+C` on a prompted image → the R30 overlay `prompt copied`
   shows for 1 s and the prompt pastes into another app (verified with
   `wl-paste` / `xclip -o`) **character-for-character** identical to what the
   `i` overlay displays (multi-line prompts preserved). `Ctrl+Shift+C` →
   identical. On the metadata-free image — and in the waiting / idle /
   image-gone states — nothing happens: no overlay, the clipboard
   **unchanged** (a sentinel paste before the press still reads the
   sentinel). With the prompt information overlay (R33) displayed: it stays
   in place and the copied text equals its text. With the keyboard help
   (R32) displayed: the help is dismissed and, when a copy is performed,
   `prompt copied` shows (the two never coexist). Cycle mode: the timer
   keeps ticking; the copy takes the *current* slide's prompt. Windowed and
   `--fullscreen` alike. `Ctrl+C` in the **terminal** (SIGINT) still quits
   (case 22). `--print` unaffected.

44. **Seamless successor (R35, rev 1.9)** → rigen's settle boundary: the displayed
   preview buffer is deleted while a replacement file (the final image) is written at the
   same instant. Headless (fake clock driving rescans): the held frame is kept while the
   replacement is unsettled, and the replacement is displayed on the first rescan at/after
   its settle (settle window = 80 % of `--stable-ms`) — no backward jump to older
   candidates, no waiting flash at any point.
45. **Hold expiry → waiting (R35)** → the displayed file is deleted and nothing replaces
   it: the held frame persists for the hold window (`--stable-ms`, measured from the
   disappearance), then the waiting state appears. Headless.
46. **No backward jump during hold (R35)** → older settled candidates exist (previous
   images); the displayed file is deleted: during the entire hold the display does **not**
   switch to them; only after expiry does the newest settled other candidate display.
   Headless.
47. **Keypress during hold (R35)** → with the hold active: `n` displays the newest settled
   candidate immediately (even if older than the held frame) and resumes live following;
   `Left` pins per §5.5 — the anchor is the deleted file's last known position, so the
   display enters the image-gone state (R23) and restores automatically if the file
   reappears and settles; `c`/`space` enter cycle mode normally. Manual/headless.
48. **In-place rewrite hold + 80 % derivation (R35, §5.3)** → a single displayed file is
   rewritten in place (no other candidates): the held frame persists during the settle
   window (no waiting flash, no jump) and reloads when the new version settles. With
   `--stable-ms 1000` the settle window is 800 ms — assert display within the 800–1000 ms
   band after the rewrite (headless, fake clock).
49. **Delete to trash (R36, rev 1.10)** → `riview out` with ≥3 settled images: `Delete`
   moves the displayed image into `out/.trash` (the folder is created on first use), the
   overlay `deleted - Ctrl+Z to undo` shows for 1 s, and the display follows the mode:
   live → the next-newest settled image displays and following continues; manual → the
   newer neighbour (else the newest) displays, pinned; cycle → the slide changes
   immediately and is shown for a **full** cycle interval (clock restarted). Delete the
   last image in manual mode → waiting state, pin cleared. A second delete whose base
   name collides in `.trash` lands as `name.1.ext` (never overwrite). `.trash` never
   appears as a candidate. `Delete` in the waiting / idle / image-gone states: no-op, no
   overlay. The keys behave the same in full screen; the popups show there too (R30).
50. **Undo & failure paths (R36/R37, rev 1.10)** → after a delete, `Ctrl+Z` moves the
   file back to its original name, switches to manual pinned to it, displays it
   **immediately** (no settle wait), overlay `undo - image restored`; a second `Ctrl+Z`
   (slot empty) is a silent no-op. Delete → remove the trashed file from `.trash` in the
   meantime → `Ctrl+Z`: overlay `undo failed` (1 s), display unchanged, slot cleared.
   Make the move fail (e.g. `.trash` not writable): overlay `delete failed` (1 s) + one
   stderr line, the file stays in place, the viewer is now manual-pinned to it. With the
   help overlay (R32) open, `Delete` dismisses it first and then deletes (the bound-key
   rule).
51. **Preview PiP (R38, rev 1.11)** → run `rigen --direct-sd --preview … -o out`
    (rigen spec §6.10) against `riview out --preview`: during the request the PiP
    thumbnail (top-right) shows the in-flight preview over the previously finished
    image, updating in place as new preview versions settle (≈ every 3 s with the
    defaults); the main display does **not** switch to the preview; when the request
    settles, rigen removes the preview file → with no other preview file present
    the PiP disappears (≈ 200 ms later, observed), and ≈ one settle window later
    the main display switches to the finished image. The PiP **grows and shrinks
    with the window** — live during a drag — and never exceeds twice the preview's
    native size. Preview mode is the default; `riview out --no-preview` shows
    the previews as the main image (the pre-1.11 behaviour). In `--fullscreen` the
    PiP shows headerless; in cycle mode the slides change under the PiP; `i`/`h`/
    R30 overlays keep their bottom-center positions; `Left`/`Right`/`p`/`n`/
    `Delete`/`Ctrl+Z` never act on the PiP; the window never resizes because of it.
52. **PiP edge cases (R38)** → a generation started into an empty directory: the PiP
    shows over the waiting placeholder (P6), and the main display enters waiting →
    finished image as usual; a generation that **fails** (rigen removes the preview,
    no final written) → the PiP disappears (no preview file left), the main display
    unchanged; two concurrent rigen runs (two preview files) → only the newest
    shows (P4); the **handoff between two consecutive requests of one run**
    (different preview file names, non-overlapping — §5.13 review note) → the
    overlay re-appears when the new request's first preview version settles; an
    **overlapping handoff** (a newer unsettled preview file present when the
    displayed one is removed) → no blink: the last frame holds until the new
    preview settles; a corrupt preview
    version → one stderr line, the PiP keeps the previous frame (R15/R7);
    `--stable-ms 0` → the PiP tracks every write; a file target naming a preview
    file (P8) → it displays as the main image (pinned) and the PiP shows the
    directory's *other* previews.
53. **`v` toggle & feedback (R38, rev 1.11)** → preview mode is the default
    (`riview out` shows the PiP); `v` → off: the overlay disappears with no text
    (the visible change is the feedback), the frame is cached — `v` → on
    restores it **instantly** (no settle wait, even mid-rewrite: the new
    version appears when it settles); `v` → on with nothing to show (empty
    directory, or only still-settling previews and no cached frame) → the 1 s
    `preview on` overlay; `v` → off while nothing was shown → the 1 s
    `preview off` overlay; `--no-preview`: preview files are ordinary
    candidates in the main window and `v` is a no-op; `v` works in full screen
    and while cycling (the cycle keeps running).
54. **Grid view keys (R39, rev 1.12, unit)** → `grid_geometry(canvas_w, canvas_h,
    tile, count)` yields the §5.14 column/row counts and the row-major
    oldest→newest placement (1 tile → one cell centred; 5 tiles at 3 columns →
    rows of 3+2); the selection never wraps; `Up`/`Down`
    keep the column and are **no-ops when the adjacent row has no tile in that
    column** (the top row for `Up`; the bottom row or a short final row for
    `Down` — no jump to tile 0/the last tile, rev 1.12.1); `Home`/`End` select
    the oldest/newest tile; **`PgUp`/`PgDn` page the selection one row less
    than the full view** (the rev-1.13 addendum: column-keeping, clipped —
    PgDn clips to the last row containing the column and is a no-op when
    the column has nothing below; not in the help overlay, the owner's
    bonus extra); the entry selection starts on the displayed image's
    tile (the pin's tile in manual mode — re-entry returns to the position the
    user left; the newest in live mode and the waiting state), with the
    window centred on that row (clamped flush at the ends; movement keeps
    the minimal full-reveal rule, rev 1.12.1).
55. **Grid rescan (R39, unit)** → new settled images join at the newest end with
    the selection following its image; a deletion drops the tile and the
    selection moves to the closest tile at or before the vanished one (the §5.5
    anchor rule); the empty list shows the waiting message.
56. **Grid tile decode & cache (R39, unit)** → visible tiles request decodes at
    the current tile size through the grid generation family (§12.5 — a grid
    result never reaches the main or PiP slots); a failed version shows the
    placeholder tile and warns once (R15); a `z` size change re-decodes at the
    new size; a wheel scroll (the pixel offset, rev 1.12.1) triggers the on-demand
    requests for the newly visible rows (§5.14); leaving the grid discards the
    cache (view-scoped, §10).
57. **`--grid` startup (R40/D26, unit)** → the pre-map default size equals the
    ordinary R24 `fit_window` result for the startup image (the same pure
    function); the image is pinned and the selection starts on its tile; empty
    dir → no pre-load, D11 default size, grid armed/unpinned; `--grid --cycle`
    → exit 2 (§4.2); `--grid --print` → the R12 answer, no grid.
58. **Grid help (R39/§5.14, unit)** → the grid help text and the amended
    single-image help text match the normative strings exactly (17 lines
    single-image; the grid list in grid view).
59. **Grid mouse (R39, rev 1.12, unit)** → `grid_index_at` maps a canvas press
    (plus the scroll offset) to the tile index — off-tile presses yield `None`
    (the empty grid, past the columns/rows, the empty tail of a partial last
    row); the click flow selects, pins, and leaves (the leave rescan issues
    the display decode; an already-displayed tile is instant); a rescan with
    an unchanged selection does not re-scroll (the free wheel view is
    preserved), a selection change does.
60. **Decode priority & entry fixes (rev 1.12, unit)** → the decoder drains its
    priority lane before the FIFO (a priority request jumps the tile backlog);
    `Enter` and the grid leave mark their display decode priority; a click on
    a version that already failed (R15) is a no-op; the `--grid` startup sets
    the PiP-hidden gate (a settling preview never pops the PiP over the
    grid); the tile backlog is bounded (`GRID_DECODE_BACKLOG`) and ordered
    nearest the selection first — by 2D Manhattan distance since rev 1.15
    (the grid view's radial bloom adopted for the thumbnail view; the
    rev-1.12 row-band heuristic is retired), topped up as results arrive — a
    hundred-tile viewport does not enqueue a hundred decodes at once; a
    repeated `Enter` on the same target does not restart its in-flight
    decode.
61. **Grid layout viewport & centring (rev 1.12, unit)** → the windowed
    Gtk.Fixed realizes ONLY the visible rows' tiles (every realized position
    inside the canvas — zero overflow, at any offset and geometry); the
    leftover space is folded into the positions equally on both sides (the
    tiles centred; a short grid centred vertically too, a scrollable one
    not); the scroll is a pixel offset (rev 1.12.1): the viewport may clip the
    top/bottom rows partially (never the left/right columns — the horizontal
    centring holds), the realized window covers every row intersecting the
    viewport, and the keyboard ensure scrolls the minimum that fully reveals
    the selection (a rescan with a stable geometry never re-scrolls; a
    geometry change re-ensures the selection's window).
62. **Grid partial-row viewport & column-end no-ops (rev 1.12.1, unit)** →
    the scroll offset is pixel-granular: a wheel notch scrolls a quarter of
    the viewport height, so a step from a flush position generically lands
    mid-row — a partial row shows at the leading edge (and vice versa; the
    exact geometry follows the viewport/pitch ratio), the offset clamps at
    the content's ends (the
    first/last rows flush there), and there is no snap-back; the realized
    window covers every row intersecting the viewport (a partially visible
    row's tiles decode too); the keyboard ensure scrolls the MINIMUM that
    fully reveals the selection's cell INCLUDING its 4 px outline (the
    owner's follow-up: the outline paints outside the cell — a flush-
    placed cell clipped its outline line; at the list's ends the view
    overshoots the content by up to the outline width, a sliver of black
    beyond the first/last row; the overscroll band is the offset's
    PERMANENT legal range — no corrective scroll when the selection
    leaves the end row, and the wheel clamps to the same band) — a `Down`
    onto a half-visible tile
    below un-clips it, an
    `Up` onto a half-visible tile above likewise — and never re-centres;
    `Up` in the top row and `Down` in the bottom row (or above a short final
    row whose extent excludes the column) change nothing (the selection and
    the scroll stay); `Home`/`End` still jump and fully reveal; a partial
    bottom row over-allocates the Fixed (its minimum tracks the children's
    extent) and the Fixed is CLIPPED to the canvas — the canvas allocation
    stays authoritative (probe-verified: an 88-widget window over a
    200-tile grid leaves the canvas 1590×944).
63. **Grid leave model (rev 1.13, unit)** → in grid view `t` displays the
    SELECTED image (ordinary load, manual pin — the exact `Enter` semantics,
    including the repeated-press no-op on an in-flight decode) and leaves the
    grid; `Esc` displays the image pinned at entry; a `t`/`Enter` leave
    overwrites the pin, so a re-entry's `Esc` reverts to the LAST entered
    grid's displayed image; the left-click open is unchanged.
64. **Right-click menu, main view (rev 1.13, unit)** → the item list follows
    the state (§5.15): in manual mode `pause` is hidden and `follow newest
    image` shown; in live mode the reverse; `undo last delete` only with a
    non-empty slot; `copy prompt` only when the displayed file carries a
    prompt; the `i`/`v` labels flip with their overlay/PiP state; every
    dispatch takes the exact key path (the R30 overlay appears — e.g. the
    menu `pause` in cycle mode exits the cycle and pins, overlay `pause`).
65. **Right-click menu, grid view + tile retarget (rev 1.13, unit)** → a
    right-click on tile k first moves the selection to k (the outline moves,
    the animated ensure runs) and opens the grid menu (`show this image` /
    `enter·exit fullscreen` / `leave thumbnail grid` / `quit`); a right-click
    off any tile keeps the selection; `show this image` = the `Enter`
    semantics (the pin moves, the grid leaves); `leave thumbnail grid` = the
    `Esc` semantics (the pinned image returns).
66. **Menu mechanics (rev 1.13, unit)** → the menu snapshots at open (a
    rescan behind an open menu does not rewrite it); the items re-evaluate on
    the next open; Esc/click-elsewhere dismisses; the trigger excludes the
    header bar; the menu works in `--fullscreen` and in every windowed state
    (the idle state shows only `enter fullscreen` / `quit` plus the
    applicable items).
67. **Smooth scroll animation (rev 1.13, unit)** → a wheel notch sets a
    target 25 % of the viewport away and the offset eases toward it
    (`GRID_SCROLL_MS`, ease-out); rapid notches retarget (the accumulated
    target, no duration stacking); a keyboard ensure during flight retargets
    to its ensure position; the entry centring and the tile-size re-ensure
    are instant; the geometry rules (minimal un-clip, centring, the outline
    band) hold at the animation's endpoints.
68. **Decode at the animation target (rev 1.13, unit)** → while an animation
    is in flight the tile-decode demand covers the TARGET window (not the
    transient viewport) and a retarget re-aims immediately; a not-yet-decoded
    tile shows the dark-grey placeholder (`GRID_PENDING_COLOR`), a failed one
    the standard gray box (R15).
69. **Ctrl+wheel tile zoom (rev 1.13, unit)** → Ctrl+wheel-up steps the tile
    ladder up, wheel-down down, clamped at 512/64 (no wrap — unlike
    `z`/`Shift+Z`); the geometry re-derives and the ZOOM ANCHOR is centred
    instantly (the rev-1.13 addendum: the pointer's tile at the burst's
    first notch, else the selection — the latch holds across the burst's
    notches against pointer drift, ends at any other grid interaction, no
    timeout; the selection untouched); a vanished anchor falls back to the
    selection's ensure; bare wheel still scrolls (and ends the burst); no
    effect outside grid view.
70. **Startup hint (rev 1.13, unit)** → a GUI start shows the **5 s** overlay
    `press h for help` in the R30 position after the window maps (the
    rev-1.13 addendum: HINT_MS = 5000 — the keypress messages keep their
    1 s, and one replacing the hint restarts at the standard 1 s);
    `--no-startup-hint` suppresses it; `--print` never shows it; an early keypress's
    R30 overlay replaces it (last wins); purely cosmetic.
71. **Grid header (rev 1.13, unit)** → while the grid shows, the title is
    the selected tile's basename; the subtitle follows the owner's ladder
    (`grid_header_subtitle`, §12.3 — the data levels form the outer walk,
    the forms the inner one): with room, `W×H · mtime · /home/…/out`;
    tighter, `W×H · mtime · .../out` (the level's best fitting form);
    tighter still, the timestamp drops and the forms are re-tried —
    `W×H · ~/pictures/generated/out` can beat `W×H · .../out` — then the
    dimensions drop and the forms are re-tried again; `grid_dir_forms`
    skips the `~/` rung outside `$HOME`; with no tiles the subtitle reads
    `no images · «directory form»`; the `W×H` appear when the selected
    tile's decode reports the dimensions; every selection change updates
    the header immediately; on leave the header reverts to the displayed
    image.
72. **`v` in grid view (rev 1.13, unit)** → `v` toggles the session grid
    preview status (default hidden): on, the PiP shows over the tiles (and
    a newly settling preview pops it up); off, hidden; the status survives
    a grid leave/re-enter within the session and resets on relaunch; the
    single-view state is untouched (restored per the entry snapshot — a
    grid session that showed the PiP hides it again on leave when the main
    state was hidden); the state-change-only feedback applies (`preview on`
    only when nothing appears; `preview off` only when nothing was shown);
    the grid menu carries `show preview`/`hide preview`; `--no-preview`
    keeps `v` a no-op.
73. **Matrix build (rev 1.14, unit)** → synthetic PNGs with `parameters` tEXt and
    iTXt chunks (prompt + a `Model:` line) and `dgl`-only variants: members extract
    both coordinates; a metadata-less file is not a member (and stays cached as
    `None` — never re-read); the axes follow first appearance; within-cell order is
    mtime; identical `(prompt, model)` from two "sessions" merge into one cell of
    three images; a 1×N benchmark-shape directory yields N cells.
74. **Matrix movement (unit)** → index-preserving step (cells of 3/3: index 1 →
    index 1), clamp (cells of 3/1: index 2 → index 0), hole-skipping (a missing
    pair between two existing cells is passed over), the axis ends return `None`
    (SILENT — the `Left`/`Right` convention), and a non-member display answers
    `no other models/prompts`; the `b`/`B` batch step walks the cell's own list
    (index ±1, clamped — never leaves the cell, no overlay) and is a silent no-op
    at a one-image cell's edge.
75. **Matrix keys (unit)** → `m`/`M`/`b`/`B`/`Ctrl+Left`/`Right`/`Up`/`Down` dispatch
    with Shift tolerated; no-ops in grid view and in the waiting/idle/image-gone
    states; from cycle mode the key exits cycle first (the R27 pattern); an effective
    axis move shows `model 3/10 · prompt 2/21`, a `b`/`B` step shows no overlay.
76. **Queued jump (unit, driven slices)** → a matrix keypress while indexing queues
    and shows the persistent `please wait, indexing in progress` overlay; completion
    applies the move and shows the coordinates (the overlay is replaced); `Left`, a
    click and a scroll event cancel-then-perform (only the overlay is removed — the
    indexing line stays); a second matrix key re-queues (latest-wins — `m` then `M`
    queues previous-model; mashing `m` yields one jump); `Esc` cancels (inert
    otherwise); pointer motion does not cancel; a passive new-file arrival keeps the
    queue; a degenerate resolution is a silent no-op (the overlay disappears).
77. **The indexing line (unit)** → appears when the pass starts, counts up
    (`indexing n/N`, throttled), never carries queue state, disappears on completion
    ONLY (a queue cancellation leaves it running); a directory whose pass completes
    within the first slice never shows it.
78. **Incremental extraction cache (unit)** → a rescan with new files extracts only
    the new versions (cached `(path, mtime_ns, size)` hits are not re-read); a
    vanished file is pruned; an mtime bump re-extracts; the axes and cells update
    (a new model appends to the model axis).
79. **Lattice geometry (rev 1.15, unit)** → the grid view's layout: column *k* at a
    fixed x, row *j* at a fixed y (no centring — the thumbnail view's rule explicitly
    does not apply); rows = prompts, columns = models; the axes append (a new
    prompt/model adds an end row/column without moving existing cells); `x`
    transposes the mapping (and the navigation follows the visual geometry); the
    content bounds cover every cell for the clamped two-axis scroll.
80. **Shown-state machine (rev 1.15, unit)** → per cell: follow-newest (default) vs
    pinned; a `b`/`B` cycle pins, cycling to the newest does NOT un-pin, `n` re-arms
    the selected cell, `Shift+N` every cell; a re-entry resets all cells to
    follow-newest except the entry cell (pinned to the entry image when a member;
    non-member/deleted → the fallback).
81. **Grid navigation (rev 1.15, unit)** → the cursor keys move cell-by-cell INCLUDING
    empty cells (clamped, no wrap); `Shift+cursor` lands on the nearest cell with an
    image in that direction (silent no-op when none); `Home`/`End` = the visual row's
    ends, `Ctrl+Home`/`Ctrl+End` = the lattice's corners; PgUp/PgDn page visual rows.
82. **Grid-view keys (rev 1.15, unit)** → `g` entry (pin + selection on the entry
    cell; non-member fallback), `g`/`Enter` accept-leave (the shown image; a no-op on
    an empty cell), `Esc` revert, the `g`/`t` view switch both ways, `i` overlay
    (coordinate line + model name + prompt text; works on holes), and the no-ops
    (`r`/`Delete`/`Ctrl+Z`/`Ctrl+C`/`m`/`M`/the matrix chords).
83. **Queued entry (rev 1.15, unit)** → `g` while indexing pins the display (live
    stops), queues, shows the please-wait; completion enters the grid on the pinned
    image's cell; a cancelling keypress keeps the pin and drops the queue.
84. **Thumbnail-view amendments (rev 1.15, unit)** → `Home`/`End` move to the current
    row's start/end (a short final row: the last existing tile); `Ctrl+Home`/`Ctrl+End`
    = the very first/last tile; and in the SINGLE-image views the chords are
    identical to `Home`/`End` (R59).
85. **Renames (rev 1.15, unit)** → `HELP_TEXT` (21 lines, `t  thumbnail view on/off`
    + the `g` line), the thumbnail-view key list (the row Home/End lines + the `g`
    switch), the new grid-view key list, and the menu labels (`show thumbnail view`,
    `show grid view`, `leave thumbnail view`); no "matrix" in any user-facing string.
86. **The slideshow switch (rev 1.16, unit)** → `c`/`space` in the grid view set the
    session-persisted switch ON (`cycle on`), `p` OFF (`pause`; every cell reverts
    to its state image — the cycle positions discarded); the no-ops silent (`p`
    when off, `c`/`space` when on); the switch survives a grid leave/re-enter and
    resets on relaunch; the single-image views' `c`/`p`/`space` are unaffected.
87. **The per-cell auto-cycle (rev 1.16, unit)** → a stack cycles when the slideshow
    is on and ≥ `GRACE_S` have passed since the last touch (the selection arriving,
    `b`/`B`, `i`, right-click, `n`/`Shift+N` reset the timer); the SELECTED cell
    cycles too; the rotation is sequential mtime-ordered with wrap; new images join
    at the end; a touch snaps the tile back to the state image.
88. **The purity (rev 1.16, unit)** → the cycle positions never touch the
    shown-state: `Enter` during a cell's cycle opens the STATE image (the pinned
    one / the current newest for follow); `p` reverts every cell to its state image
    without pinning anything; the shown-state map is byte-identical before and
    after any slideshow activity.
89. **The slideshow sweep (rev 1.16, unit)** → the shared tick advances due cells
    (≥ grace) at uniform(5, 10) intervals, re-rolled per advance; scrolling and
    passive renewals do not reset timers; a renewal appends to the rotation's end.
90. **The two-phase cycle timing (rev 1.16.1, unit)** → the first visible change
    after a touch (or grid entry, or `c`) lands in [touch + GRACE, touch + GRACE
    + MAX] (10–15 s); the subsequent changes in [previous + MIN, previous + MAX]
    (5–10 s); the grace re-arms on every touch; the armed-not-fired cell renders
    its state image and follows a renewal landing mid-arm (no frozen index); the
    first advances across cells are staggered, never simultaneous.
91. **The `b`/`B` reversal (rev 1.16.1, unit)** → in the grid view `b` steps to
    the OLDER neighbour and `B` to the NEWER (clamped, pinning as before, the
    state image snaps back on the touch); in the single-image views the batch
    step flips identically; the help lines read previous / next.
92. **The pointer drag (rev 1.16.1, unit + probe)** → press + a small movement +
    release = the ordinary click (the open fires); press + ≥ 6 px movement pans
    the offset 1:1 (clamped to the overscroll band) and the release opens
    NOTHING (the pending leave and its fallback cancelled); a second press after
    a drag is a fresh click; the cursor toggles grab/grabbing; both views; the
    sweep keeps cycling during a drag.
93. **The instant tile-size feedback (rev 1.16.1, unit + probe)** → `z`/`Shift+Z`/
    Ctrl+wheel in the grid view re-layout immediately (the children at the new
    tile size, the pending placeholder where undecoded); the ladder clamps at
    64/512 in every view; the superseded FIFO batch is drained (the new-size
    decodes start after at most one in-flight decode); `z` centres the selection
    in both views; Ctrl+wheel keeps the selection visible in the grid view.
94. **The arrangement cycle (rev 1.17, unit)** → `d` rotates the stack
    dimension images → models → prompts → images and `Shift+D` backwards
    (wrapping, no clamping); `x` transposes within every arrangement (the six
    orientations reachable); on a switch the per-cell shown-states, touches,
    cycle positions and the hold reset while the selection survives via the
    `(prompt, model, k)` triple (an empty-cell selection keeps its visual
    position); the selected cell is centred after the re-layout; the
    arrangement is session-persistent.
95. **Sticky axis coordinates (rev 1.17, unit)** → deleting every image of a
    prompt/model empties its cells but keeps the axis entry and every
    position (nothing shifts within a grid session); regenerating the
    coordinate refills its OLD position; the prune (axes recomputed from the
    survivors) runs at grid (re-)entry; the single view's coordinate counts
    may include emptied coordinates (accepted); the image axis stays
    positional (a mid-list deletion shifts the later `k` indices).
96. **The hold (rev 1.17, unit)** → `Ctrl+S` engages without stepping (every
    cell at the selected cell's shown member's coordinate); `s`/`S` engage-
    and-step / step the held coordinate (clamped, silent at the axis ends);
    `Ctrl+S` while held is a silent no-op; holes render as the standard
    empty slots; an arrival at the held coordinate pops into its cell;
    `Enter`/`g`/the click open the HELD image; the slideshow stops silently
    on engage, `c`/`space` restart-and-release, `p` a silent no-op while
    held; `b`/`B` release-and-step the selected cell FROM the shown image
    (landing pinned), `n`/`Shift+N` release, `d` and grid re-entry release;
    an empty selected cell anchors at the CARRIED stack position (the
    hole's address; the carried tracks the held coordinate).
97. **Arrival semantics (rev 1.17, unit)** → an arrival never moves the
    selection or scrolls; the SELECTED following cell makes a newly landed
    stack member the shown one and moves its stack position to it; a PINNED
    selected cell keeps its pin (the member joins the stack, the badge
    grows); other cells keep their ordinary R55 renewal.
98. **The navigation toast (rev 1.17, amended, unit)** → ONE toast: the
    coordinate line at the current selection in the ORGANIZATION order;
    `d`/`x` show it at the mapped selection (the new order + the
    position); the ENTRY shows it (the owner's reversal); the 3 s timer
    arms, a new toast replaces the text (last wins), `_toast_hide`
    dismisses; none with an empty matrix.
99. **The toast triggers & suppression (rev 1.17, unit)** → selection
    changes (HOLES included — the FULL address: the stack coordinate
    carries from the last-shown image, the hole's denominator being the
    stack extent), `b`/`B`
    (when the shown image moved) and `s`/`S` (engaged or stepped) fire
    it; clamped no-ops and non-moves show nothing; ALWAYS shown — the
    owner retired the suppression while the `i` overlay is visible
    ("It's where I will look while I am navigating").
100. **The single-image view's navigation toast (rev 1.17, unit)** → the
    flat walk, the matrix keys and the batch steps fire the coordinate
    line (the FIXED default order) for MATRIX members, in the R30 slot
    (the old bottom place, the R66 3 s lifetime) — superseding the R51
    coordinate overlay on the axis moves; non-members toast nothing;
    `n`'s renewal-path change does not toast (the automatic exclusion —
    the owner: "only user activity (navigation) can pop up the
    navigation toast, nothing automatic").
101. **The toast avoidance & slide (rev 1.17, unit)** → a tall lattice
    puts the entry selection at the viewport top — the toast dodges
    below the cell (+ 25 px); one Down drops the selection below the
    band — the toast targets the default position and SLIDES to it (the
    R41 ease-out over 200 ms; the headless test drives the tick with a
    backdated clock — the margin does not teleport); a fresh appearance
    shows in place; a same-position show settles without arming.

---

# Part II — Design

## 12. Design

### 12.1 Confirmed decisions

D1–D5 answer the open questions (Q1–Q5) raised before drafting; D6–D18 are design
defaults and owner-confirmed additions (D13–D17 confirmed by the spec owner; D18
per the spec owner's rev-1.6 request, its detail assumptions confirmed by the
spec owner — A10 amended: current-interval rescale; D19 per the spec owner's
final rev-1.6 amendment); D24–D26 are the rev-1.12 grid decisions (D24/D25/D26
confirmed by the spec owner in the rev-1.12 review, including the Esc stack-walk
order, the `z` ascending / `Shift+Z` descending rotation with session-only size
persistence, and the `Ctrl+C` no-op in grid view).

| # | Decision | Rationale |
|---|----------|-----------|
| D1 | **Newest = `st_mtime_ns`; newer-only switching** (strictly greater mtime to switch files; ties keep current; same-path changes always reload). §5.2, R3/R4. | Confirmed (Q1). mtime is the only order that is both general and update-sensitive; strict-newer prevents flapping when old files are copied in; same-path reload gives "file updated → display updates". |
| D2 | **Target resolution & launch context (rev 0.8):** an explicit target may be a directory or an image file (file target, R21). No target: watch the CWD when launched from a terminal, else the idle state (R22) — GUI context ⇔ `DESKTOP_STARTUP_ID` set or no controlling tty (§4.6, a documented heuristic). | Replaces rev-1 "default target = CWD". A menu-launched app must not silently watch `$HOME`; a terminal launch keeps the historical zero-surprise CWD default. |
| D3 | **Fit-to-window only; `--fullscreen` flag; no zoom/pan.** | Confirmed (Q3). Keeps the tool a *reload* viewer; sharp through resize via 2× oversample (§7.1). |
| D4 | **Default extensions `png,jpg,jpeg,webp,gif,tiff,tif,bmp`; GIF = first frame; `avif`/`svg` opt-in via `--extensions`.** | Confirmed (Q4). Covers all lemond output formats plus common extras; SVG excluded from defaults because vector files are misleading as "generated image" previews. |
| D5 | **Settle window default 2000 ms (`--stable-ms`), dual conditions (§5.3); dual buffer — display swap only after successful decode (§5.4).** | Confirmed (Q5). 2 s of quiet is safe for bursty 1–10 MB writes; the mtime-age condition gives a startup fast path; the dual buffer makes decode failures invisible to the user except on stderr. |
| D6 | **Single-file Python 3 + PyGObject (GTK 4 + libadwaita); no pip packages.** | Matches the workspace convention (`rigen`, `vary`) and the target system's installed stack (§13.1). GTK 4 + libadwaita is the first-class toolkit for the COSMIC desktop. |
| D7 | **Inotify via `Gio.File` monitor, 200 ms event coalescing; `--poll S` forces polling; inotify failure auto-falls back to 1.0 s polling with a warning.** | Full-rescan-on-event is simplest and correct (a rescan re-derives everything from disk truth); coalescing bounds event storms from bursty writers. |
| D8 | **Decode on a single worker thread; `threading` + `queue` bridge to the main loop; one decode in flight; generation counter supersedes stale results.** | Verified on this system that PyGObject 3.48.2 exposes neither `GLib.spawn_threaded` nor `MainContext.invoke` (§13.2), so the plain, guaranteed-correct bridge is a worker thread + `queue.Queue` drained by a 16 ms `GLib.timeout_add` pump. |
| D9 | **`Gio.ApplicationFlags.NON_UNIQUE`** — every `riview` process is independent; two windows can watch two directories. | An app-ID singleton would make a second (different-directory) instance steal the first window; independence is the useful behaviour for a utility. |
| D10 | **`--print` headless query mode** (replaces `--newest`; no settle window; point-in-time; file target prints itself; no target → CWD always; tie → byte-wise greatest name). | Mirrors `rigen --list`/`--dry-run`: a small, scriptable, headlessly-testable surface for the selection logic (§11 cases 1–5c). The rename reflects that it now answers "what would riview display", not just "what is newest". |
| D11 | **Initial window = 80 % of primary monitor work area (min 900×675); decode target = min(source, 2×scale_factor×window, `--max-dim` on longer side).** (Rev 1.2: the 80 % box is the *pre-image* default and the `ratio` fit budget; the post-image window is set by R24/D14. Large-screen note, spec owner's call: **no maximum cap** — the 80 % rule is tried as-is on UHD/4K, where it produces a large but usable window; the percentage is a single constant, adjustable later if needed.) | A window sized to the image would make 4K sources produce unusable windows; 2× oversample covers HiDPI and moderate resizes without re-decode. |
| D12 | **Desktop integration via `--install-desktop`/`--uninstall-desktop` (R20):** per-user `.desktop` + embedded SVG icon under `XDG_DATA_HOME`; `Exec %U`; `MimeType` for `inode/directory` + default image types; idempotent; uninstall is a no-op-OK. The icon lives in the script as a string constant (D6 preserved). | The file manager and the app grid watch these directories (no `update-desktop-database` needed); `Exec %U` is the standard, dependency-free way to get "right-click → Open with riview"; per-user scope avoids root and package management. |
| D13 | **Manual navigation (rev 1.1, R23):** `Left`/`Right` step through the *settled* candidates in §4.3 order, clamped at both ends; a selection **pins** the display (live following suspended) until `n`; the pinned file disappearing shows the image-gone state (black canvas + message; the pin persists, the file reappearing restores the display); `n` = newest + live mode. | Confirmed by the spec owner (rev 1.1 request). The use case is scrubbing back through pipeline output *while the pipeline keeps writing*: pinning (not auto-jump) keeps the view stable; settled-only navigation preserves "never display a half-written file"; clamping keeps the key surface minimal; a disappeared image gets an explicit, self-explaining escape (the image-gone message) rather than a silent mid-browse switch, and recreation restores it without a keypress (R23 pin semantics); `n` is the one-keystroke return to the tool's primary (live) behaviour. |
| D14 | **Window fit (rev 1.2, R24):** `--fit {ratio,exact,off}` (synonym `--fit-window`), default `ratio`. The window opens at the D11 pre-image default; the first displayed load resizes the window once so the *canvas* (window minus header) matches the image — `ratio`: the largest image-ratio rectangle within the 80 % budget box (header-corrected); `exact`: 1:1 logical pixels, capped at the full monitor minus the header (ratio-fit fallback); 320 px-per-side floor. **No automatic resize on later loads** — after the fit pass the window belongs to the user; `r` re-fits on demand to the currently displayed image. Fit and `r` are measured on the **monitor the window is currently on** (drag to another screen + `r` re-fits to that screen); the pre-image default uses the primary/first monitor (the window is not placed yet). | Confirmed by the spec owner (rev 1.2 request, five answers): default `ratio`; `ratio` keeps the 80 % budget; `exact` capped at the maximum screen size minus the header ("still a window, not `--fullscreen`"); the `r` re-fit key; `--fit`/`--fit-window` synonyms. The image-driven sizing stays bounded (D11 compatibility — no unusable windows from 4K sources); skipping per-load resizes keeps the window stable in the primary use case (a pipeline keeps writing frames of varying sizes) and through R23 navigation (each step would otherwise resize the window). |
| D15 | **`--fit ratio` COSMIC cap (rev 1.3):** the `ratio` fit box is the smaller of the D11 80 % budget box and a fixed **1600×1200 logical-pixel (width × height)** box (`COSMIC_CAP_W`/`COSMIC_CAP_H`, §12.3); the image is ratio-fitted inside it (header-corrected as usual; the 320 px floor still applies). `exact` and `off` are unchanged. **Temporary**: the COSMIC compositor has an upstream bug that reconfigures mapped windows larger than a certain size (not position-related — the spec owner's research found matching bug reports); the cap keeps fitted windows below the clamping threshold. **Revisit after a COSMIC update fixes the bug: raise or delete the cap.** | Confirmed by the spec owner (rev 1.3): "for now we just scale to a maximum … and fit the image inside this box (ratio-scaled) for the `--fit ratio` option" — "maximum size would be 1200 height and 1600 width"; "maybe re-address it after a future update of COSMIC." Chosen over fighting the compositor from the client (no Wayland API to prevent or correct the reconfigure) and over detecting-then-adapting (the client cannot know the threshold). |
| D16 | **Home/End jump (rev 1.4, R25):** `Home` → the oldest settled image, `End` → the newest settled image, both **pinning** the display (manual mode); `End` does **not** resume live following (`n` remains the live key); no-op when the target is already the displayed/pinned file (hence `End` in live mode is a no-op), in the waiting state, and in the idle state; both work from the image-gone state (recover the display, stay manual). | Confirmed by the spec owner (rev 1.4 request): "the additional keys `home` and `end` should move to the oldest and to the newest image (when in directory mode). `end` does not start the automatic mode, it just pins to the currently newest image." The already-displayed no-op — and hence the `End`-in-live-mode no-op — is the implementer's reading of "just pins to the currently newest image", chosen for consistency with R23's clamped-end no-op philosophy (no invisible live→manual mode change). **Superseded by D17 (rev 1.5):** the "already-displayed no-op" reading was replaced by the two-phase rule — a movement keypress always pins, including when the attempt makes no change. |
| D17 | **Movement keys always pin; position-preserving image-gone; `p` pause (rev 1.5, R23/R25/R26):** every movement key is two-phase — attempt a movement over the settled list, then pin whatever is displayed (a failed attempt still pins; in live mode every movement key therefore exits live mode). The `Left`/`Right` anchor is where the displayed version sorts by `(mtime, path)` — virtual (last known mtime) in the image-gone state and mid-rewrite, so scanning continues after deleting the displayed file. `p` pins the display without moving. `n` is the only key that resumes live mode. | Confirmed by the spec owner: "movement key = try the movement (maybe it changes the image, or maybe it doesn't), and then pin whatever is displayed"; "if an image hasn't settled, it's not yet a candidate to be displayed, so the movement keys can't select it; no special clauses for this"; "we can also add a 'p' key (pause), that will simply pin whatever image is being displayed"; "with Image-gone, we still hold that path pinned together with its previous mtime … I can still right or left to the next image and keep scanning." Supersedes D16's "already-displayed no-op" reading. |
| D18 | **Cycle mode / slide show (rev 1.6, R27/R28):** `c` enters a third display mode — the slide show: every **cycle time** (`--cycle-time`, integer seconds, min 1, default 9; `Up`/`Down` ±1 s at runtime, floor 1 s, rescaling the current interval — elapsed preserved) the display advances one *settled* image toward the newer end of the navigation list, wrapping newest→oldest. Live following (R3) is suspended while cycling; newly settled images join the list at the newest end and are picked up when the cycle reaches them (the cycle grows), deleted files drop out. The advance target is re-derived from the §5.5 anchor each tick (no stored index), so the list may grow/shrink underneath the cycle; failed decodes (R15) are skipped, never retried. Every mode-selecting key exits cycling first, then applies its normal semantics (two-phase → manual; `n` → live); display keys (`f`/`Esc`/`r`/double-click) do not affect it. | Per the spec owner's rev-1.6 request (slide show over the settled images, `c` to start, any navigation key to stop and fall into manual/live, `--cycle-time` default 9 s with `Up`/`Down` ±1 s down to 1 s). The re-derived-anchor choice follows the rev-1.5 philosophy (D17: "the anchor is re-derived … so files settling or leaving in the background never shift the display"). Detail assumptions A1–A9 confirmed as drafted in the rev-1.6 review; A10 **amended by the spec owner**: an `Up`/`Down` adjustment rescales the **current** interval — elapsed time preserved (remaining = new time − elapsed; a new time below the elapsed time advances at the next tick) — and every following interval uses the new full cycle time (worked example: 9 s with 2 s elapsed, `Down`×2 → remaining 5 s, next image a full 7 s). |
| D19 | **`--cycle` at startup (rev 1.6, R29):** the flag `--cycle` arms cycle mode from process start (before any display) and selects the **oldest** settled candidate for the first display instead of the newest R3 would show; from there the cycle runs exactly as R27 (advance toward the newer end, wrap newest→oldest). `--cycle` takes an optional value — the initial cycle time in seconds — and is combinable with `--cycle-time` (when both give a time, `--cycle-time` takes precedence — rev 1.7.3 fix). | Per the spec owner's final rev-1.6 amendment ("a `--cycle` option that will automatically start cycle mode when the software starts. Preferably, it would start at the oldest image"), amended by the spec owner: "--cycle and --cycle-time should be mutually exclusive… --cycle should have an option value, in seconds, for the initial cycle time" — the mutual-exclusion amendment **retracted by the spec owner** (a confirmation mistake, rev 1.7.3): `--cycle` carries no interval of its own, so the combination is unambiguous; the rule is now that `--cycle-time` takes precedence when both give a time. Oldest-start is specified (the acceptable fallback — newest start, wrap on the first advance — was not needed: with the re-derived anchor the oldest is just a different first target). For a file target (R21) the cycle starts at the target file (rev 1.7.4 — the explicit file is the start anchor); inert in `--print` (R12). |
| D20 | The live-mode hold (R35) keeps the last decoded frame, and the **settle window is 80 % of `--stable-ms`**, which now sizes the **hold window**. | Spec owner decision. One knob sizes both durations, and the 20 % gap guarantees that a successor published at the same instant as the predecessor's removal settles before the hold expires; the replacement-first rescan ordering makes the equality case safe. The name `--stable-ms` is kept deliberately — it sizes how long an image is held "stable" and how stable a rival file must be. Implementation is confined to the live rescan path (§12.3): held-snapshot + `hold_started_mono` state; no decoder changes (§5.4 dual buffer untouched — holding a frame means simply not replacing it). Motivation: rigen `--direct-sd --preview` (rigen spec §6.10). |
| D21 | **Delete to trash (rev 1.10, R36):** `Delete` renames the displayed image into the target directory's hidden `.trash` subfolder (created on first use; a collision gets a numbered part before the extension — never overwrite); no confirmation; mode-transparent display rule — live → newest settled ("one back"), manual → newer neighbour else newest (pinned; pin cleared → waiting if no candidates remain), cycle → immediate change + **cycle clock restart** (full interval for the new slide); failure → `delete failed` overlay + manual pin at the unchanged display. | Spec owner's rev-1.10 request: "the current image shall then be moved to a subfolder `.trash`"; "no confirmation prompt; if the user inadvertently deletes something, they can get it back from the .trash folder"; manual → "move to the next **newer** image (if there is one, else to the newest)"; cycle → "change the image immediately like in manual mode, then continue to cycle from there" plus "the cycle clock would restart after delete" (a deliberate exception to R28's not-reset rule); failure → "pop up 1s message `delete failed` and enter manual mode (pin) at that image". `.trash` is hidden + a subdirectory → automatically never a candidate and never scanned (§5.1) — no selection-layer change; the move is a same-directory rename (atomic, main thread — microseconds, no worker needed); mtime is preserved, which the undo's immediate display (D22) relies on. |
| D22 | **Undo — single in-memory slot (rev 1.10, R37):** `Ctrl+Z` renames the last deleted image back from `.trash` to its original name (numbered-part collision rule on the way back — never overwrite), pins it in **manual mode** (exits cycle mode), displays it **immediately — no settle wait** (file-target semantics, R21), overlay `undo - image restored`; trashed-file-gone / move-failed → `undo failed` + slot cleared + one stderr line, display and mode unchanged; empty slot → silent no-op. One slot: overwritten by a newer delete, cleared by an undo (success or failure), lost on quit. | Spec owner's rev-1.10 addition: "on delete, I want a 1s pop-up that says `deleted - Ctrl+Z to undo`. When user types `Ctrl+Z`, the last [deleted] image is restored and re-displayed. In this case the mode switches to manual and the restored image is pinned and shown with a 1s pop-up `undo - image restored`"; the single slot, the numbered rename on a restore collision, the `undo failed` overlay, and the immediate display were each confirmed by the spec owner. The immediate display follows the file-target precedent (R21: an explicitly selected file displays without a settle wait); the settle machinery itself stays untouched (§12.5) — the undo pins the file, and pinning never blocks a later in-place reload (R4). |
| D23 | **Preview PiP mode (rev 1.11, R38) — the default; `--no-preview` opts out:** the candidate set is partitioned — `*.preview.<ext>` files never reach the main selection, navigation, cycle, or `--print` (what the GUI would display) — and a second display slot shows the newest settled preview file as a thumbnail PiP overlay in the canvas's top-right corner, **sized window-relative**: aspect-fit into a box of 20 % of the canvas in both axes, the scale capped at 2× the preview's native size (upscaling allowed to the cap); the slot dual-buffers like the main one (settled updates only; the last frame held across unsettled rewrites, failed decodes, and a removed displayed preview with a newer unsettled preview file present — no blink) and disappears only when no preview file exists any more; the main display follows the non-preview candidates per the unchanged R1–R8/R35 rules; the `v` key toggles the overlay (a pure visibility switch — OFF preserves the decoded frame and slot state, ON restores it instantly within a synchronous rescan) with the state-change-only feedback rule. | Spec owner's rev-1.11 request: "When riview is called with the --preview option, the preview images … will overlay the currently displayed image like a picture-in-picture. The main image will only be replaced when the generation finishes (after the last preview for this image). When there currently is no preview image, the preview PiP overlay will disappear." The option name deliberately matches `rigen --preview`. Provisional detail assumptions P1–P9 (§5.13) were confirmed by the owner at the rev-1.11 review. The final sizing — **20 % of the window capped at 2× the preview's native resolution, re-applied live during window resizes** — the `v` toggle (default-on preview mode, `--no-preview` escape) and its state-change-only feedback are the owner's design. |
| D24 | **Thumbnail grid view (rev 1.12, R39):** `t` toggles the grid as a **display face** — no new display state: entering pins the displayed image (R23/R26), leaving restores it; the tiles are the navigation list **reversed** (oldest top-left, newest last) so `Right` keeps its single-image meaning (newer); one selection, cursor keys + `Home`/`End` (no wrap; `Up`/`Down` keep the column and are no-ops when the adjacent row lacks the column — rev 1.12.1); `Enter` opens the selection (ordinary load, manual pin); the grid is re-derived from the navigation list on every rescan (new tiles at the newest end, the selection follows its image — closest-tile re-anchor on a vanished image); the single-image keys are no-ops in grid view (`n`/`c`/`space`/`p`/`i`/`v`/`r`/`Delete`/`Ctrl+Z`; `Ctrl+C` a silent no-op — nothing is displayed to copy from); the PiP (R38) and the prompt info overlay (R33) are hidden in grid view and restored unchanged on leave; the keyboard help shows the grid key list (§5.14). The selection is indicated by a **4 px pale-yellow (`#ffffb5`) outline** on the selected cell (widened from 2 px, rev 1.12.1) — the R30/R32/R33 accent, explicit CSS, not the theme's ring; no pin-tile marker in v1 (owner-confirmed post-draft). Full screen (R16) and grid view are independent layers; `Esc` peels the last-entered layer (the R18 stack-walk rule). **Mouse (amended during implementation, owner-confirmed):** a single left click on a tile selects and opens it (the instant-`Enter` semantics — the pin moves and the grid leaves at once); the wheel scrolls the view freely — pixel-granular, partial rows at the viewport's edges (rev 1.12.1); the viewport moves, not the selection; scrolled-into-view tiles decode on demand; the R19 double-click toggle is suspended while the grid shows (a fast second press is absorbed). The scroll offset is pixel-granular (rev 1.12.1): the keyboard ensure fully reveals the selection minimally (never re-centring — entry keeps the centring); partial tiles may show at the viewport's top/bottom edges, never at the left/right ones. | Spec owner's rev-1.12 request ("a grid view — `t` toggles a grid of thumbnails, arrow keys scroll, `Enter` opens the selected image, `Esc`/`t` leave showing the image that was shown before entering") with the ordering decision overturning the implementer's newest-first proposal: **oldest → newest**, so the arrow keys keep their meaning (the owner's call). Two-phase navigation (D17) is deliberately not carried into the grid — the selection is a cursor, not a pin; it STARTS on the displayed image's tile (the owner's rev-1.12 amendment: in manual mode re-entering the grid returns to the position of the image the user was looking at — in live mode that is still the newest, matching R1's startup display; the waiting state starts on the newest), then moves freely; every leave still displays a real image (the pin, or `Enter`'s selection), so the "never a blank leave" invariant holds. The Esc stack-walk order (fullscreen-first vs grid-first entry), the `Ctrl+C` no-op, and the no-op key set were confirmed explicitly at the rev-1.12 review. Rev 1.12.1 (owner): the complete-tiles rule was over-broad vertically — a partial row at the viewport's top/bottom edge is the standard more-content affordance, and the keyboard ensure (full visibility of the selection, minimal scroll) guarantees nothing the keyboard places is ever half-shown; the `Up`/`Down` index clamp that abandoned the column was a defect — a no-op is the only column-keeping reading (the short-final-row case surfaced in the implementer's sweep). |
| D25 | **Tile sizes (rev 1.12, R39/§5.14):** the tile size — the decoded/displayed square bounding box per tile — is one of **64/128/192/256/384/512 logical px** (the rev-1.13 addendum added 384/512: the owner's HiDPI display — a 512-px texture maps 1:1 to the physical pixels of a 256-logical cell at scale factor 2, and 384 covers the 192-logical slot likewise); the default is **128**; `z` rotates **ascending**, `Shift+Z` **descending** — rev 1.16.1: ALL steps **clamp** at the ladder's ends (the owner: "clamp everywhere"; the wrap is retired), Ctrl+wheel as before (R43). The size persists across grid leave/re-enter within the session (single-image browsing does not touch it) and **resets to the default on relaunch** — no config file (R11). Tiles decode at the current tile size on demand (visible-first, bounded prefetch); the **session tile cache** (the rev-1.13 addendum) keeps the decoded textures **across grid leave/re-enter for the whole session, ALL tile sizes kept** (wheeling back a zoom reuses them), keyed by (path, version, tile size) — a rewrite self-invalidates via the version key — and is evicted **least-recently-used beyond `GRID_CACHE_BUDGET` = 64 MiB** (the owner's budget; ~1000 tiles at 128 px, ~64 at 512 px); a rescan prunes entries whose path vanished; failed versions show a placeholder tile + the R15 stderr line (the markers count no cache bytes). | Spec owner's rev-1.12 decisions: the size ladder with `z` as the rotate key; **`Shift+Z` added as the descending direction** (the owner's amendment — one key pair instead of wrap-only rotation); **session-only persistence** ("persists for the session but not across relaunch" — no config, R11). On-demand visible-first decode keeps the worker thread light on directories with thousands of images. **Rev-1.13 amendments (the owner):** the 384/512 rungs ("I have a hidpi display and these may be reasonable in some circumstances") — everything downstream derives from the tuple, so the extension is one constant plus prose; and the **session cache with the 64 MiB LRU budget** ("we need to limit the cache size... Let's cache all zoom levels; don't invalidate other zoom level cache entries just because I Ctrl+wheeled away, I might just wheel back a second later. Budget: 64 MiB sounds reasonable for a start") — the original view-scoped, discarded-on-leave cache made every quick pop-in/pop-out re-decode everything. |
| D26 | **`--grid` at startup (rev 1.12, R40):** `--grid` opens directly in grid view. The startup display image — the **file target** (R21) or the **newest settled candidate** (R1) — is decoded **before the window maps** (the ordinary §7.1 box) and the ordinary R24 fit result sizes the **pre-map default window** (the early-fit path; `fitted = True` — the fit pass never fires); the grid is laid out for that canvas, the image **is pinned from startup** (snapshot kept — every leave displays it or `Enter`'s selection instantly), and the selection starts on its tile. **Amendment by the spec owner (final):** "the window fit on start should be already the size that a start without `--grid` would achieve — pre-calculate the size based on the latest image, open a window for that size, then show the grid calculated for that window. That image then also immediately counts as the pinned image for `Esc`/`t`." Empty directory: no pre-calculation possible → the D11 default window, grid armed, unpinned (the fit pass fires on the first displayed load — the pre-existing rule); a failed startup decode (R15) the same, pin kept. `--fullscreen` combines (full screen first, grid on top — the §7.1 order); **mutually exclusive with `--cycle`** (exit 2 — both select the startup display); inert in `--print` and with the desktop install flags. | Spec owner's rev-1.12 request: "a `--grid` flag that starts directly in grid mode"; the pre-calculated fit and the startup pin are the owner's final amendment (quoted above) — they make `--grid`'s window identical to an ordinary start's (no second sizing step) and give every leave a real image. The `--cycle` mutual exclusion follows the §4.2 precedent (`--print --fullscreen`): both flags claim the startup display, and the combination has no sensible resolution (a cycle inside a grid contradicts the grid's manual-leave model). |
| D27 | **Grid leave model (rev 1.13, R39):** in grid view `t` acts exactly as `Enter` — displays the selected image (ordinary load, manual pin) and leaves; `Esc` is the only revert path (displays the image pinned at entry); the entry pin stays as the revert target and a `t`/`Enter` leave overwrites it (the revert target follows the last grid entry). | Spec owner's 1.13 wish: "I want `t` in grid view to work the same as `enter`: it will show the currently selected image in single image mode. Only `Esc` will exit grid mode and revert to the previously selected image." The model is simpler than the old two-identical-exits toggle: accept vs cancel. |
| D28 | **Smooth grid scrolling (rev 1.13, R41):** the wheel's discrete notches and every selection-movement scroll (cursor keys, `Home`/`End`, the right-click tile retarget) ease the pixel offset to its target — ease-out, `GRID_SCROLL_MS` = 200 ms, one duration, distance-independent; rapid input retargets (the accumulated target; durations do not stack); touchpad continuous deltas apply directly (revisit after the first implementation — C4); the entry centring and the tile-size re-ensure stay instant; the geometry rules hold at the endpoints. The tile-decode demand follows the animation's TARGET window, re-aimed immediately on a retarget; undecoded tiles show a dark-grey placeholder (`GRID_PENDING_COLOR`) instead of black. | Spec owner's C1–C5 answers: wheel + keyboard animate (entry instant — C1), the implementer's ~200 ms ease-out proposal accepted (C2), retargeting confirmed (C3) with the decode-demand retarget made explicit ("start decoding around the new target immediately, even if the scroll has not reached the new target yet"), touchpad handling deferred (C4), and the grey pending placeholder requested (C5: "the grey rectangle is an indication for 'this is where an image will appear later'"). The pixel-offset model (rev 1.12.1) is what makes this cheap — only the trajectory is new. |
| D29 | **Right-click menus (rev 1.13, R42, §5.15):** command menus for discoverability — every item = an existing key function with its key hint, dispatched through the exact key path; no-op items are hidden (not greyed); no navigation items; the main-view and grid item lists are normative (§5.15); `copy prompt` joins the menu (de-hidden from the UI, the §5.9 help stays curated); the `i`/`v` labels flip with state; in grid view a right-click on a tile first selects it (off-tile: the selection stays); no grid delete/undo; no keyboard-shortcuts item (the R44 startup hint covers first-run discoverability). | Spec owner's A1–A6/B answers. The menu is the exhaustive surface (A4 put `copy prompt` in it); the startup hint (A5) is the keyboard-discoverability substitute; the grid menu keeps the closed grid key set (B1) with the right-click tile retarget (B2) making it contextual where it matters. |
| D30 | **Ctrl+wheel tile zoom (rev 1.13, R43):** Ctrl+wheel in grid view steps the D25 tile ladder (wheel up = larger), clamped at 64/512 (no wrap); `z`/`Shift+Z` keep their wrapping rotation; the re-layout **centres the zoom anchor** (the rev-1.13 addendum: the pointer's tile at the burst's first notch, else the selection — latched across the burst, no timeout, ending at any other grid interaction; the selection untouched; `z` centres the selection). | Spec owner's B answer: "it would be better to make Ctrl+wheel zoom up/down the tile size, then we don't need that menu entry at all" — the wheel idiom beats a menu item for a repeated adjustment; clamping (not wrapping) because a wheel zoom bouncing 256→64 reads as a defect. **Rev-1.13 addendum (the owner):** "when I change zoom level, the grid shifts in a way that I lose track of where I was looking" — the owner proposed centring the selection, caught the whiplash flaw in the implementer's per-notch hover-select variant ("the pointer may be pointing to a different tile... a completely different image gets centered"), and approved the latched-burst anchor with the no-timeout ruling ("the user can take their time zooming in and out, even if several seconds pass"). |
| D31 | **Startup hint (rev 1.13, R44):** every GUI start shows a `press h for help` overlay in the R30 position after the window maps (the one startup exception to R30's nothing-at-startup rule); `--no-startup-hint` suppresses it; `--print` never shows it. **Rev-1.13 addendum (the owner, post-implementation): the lifetime is 5 s** (`HINT_MS`) — "have the initial message stay for 5 seconds instead of 1s. Other messages stay at 1s timeout." | Spec owner's A5 answer: no keyboard-shortcuts menu item — "if the user uses the mouse, the discoverability is via menus. But what we can do is: on initial startup of riview, show a 1s overlay `press h for help`. Add a commandline option to suppress this message." |
| D32 | **The extended information (rev 1.13 addendum, R33/R34 amended):** `Shift+i` shows the file's FULL metadata text in the info overlay — the winning source's value UNCUT (the A1111 `parameters` prompt + its parameter lines; the `dgl` var block's assignment lines without the `fn` bodies; the EXIF `UserComment` as-is) — with an **80 % canvas height** budget (the plain view keeps 50 %; the elision still applies), and `Ctrl+Shift+C` copies exactly that text (the R30 feedback `information copied`; the plain `Ctrl+C` stays the prompt-only copy). One overlay: `i` shows the plain view, and typing `i` while ANY state is visible CLOSES it (the owner's follow-up: extended → `i` → gone, not a step back down to plain); `Shift+i` shows the extended view, switches plain → extended in place, and toggles off from the extended view. Hidden functionality: not in the help overlay, not in the menus — "documented in the specification" only (the owner). The grid restores the overlay's MODE unchanged on leave. | The owner's request: "if the user presses `Shift+i` (so, uppercase `I` instead of just `i`), then the information overlay will not only show prompt but also model and parameters, and `Ctrl+Shift+C` will copy all that information." The harmonized format is the owner-approved "file's own metadata text, uncut" (the implementer's proposal — lossless, no invented schema; the data was already being read and cut away for the plain prompt). The dgl extended content excludes the `fn` bodies (the owner: "Yes, no `fn` block"); the feedback string `information copied` (the owner: "Good"); the secrets stay out of the menus (the owner: "Correct. It's hidden functionality only documented in the specification"); the extended overlay's 80 % height budget is the owner's add-on ("can we make the overlay larger, e.g. up to 80% canvas height? Elision still applies"). |
| D33 | **The matrix concept & keys (rev 1.14, R45–R47):** the matrix is derived purely from the images' own metadata — prompt per the R33 sources, model from the `Model:` parameter line or the `dgl` `model_path` — because both backends embed it and the owner confirmed the lemonade identity ("it literally just runs sd-server and forwards the produced images. No need to test this; I've seen lemonade-generated images with prompt/model information"); the whole feature needs **no rigen change and no `--fmt` requirement** (the owner's `--fmt` habits vary: "I often run `rigen` with `--fmt '{timestamp:%Y%m%d%H%M%S}-{prompt_idx:04d}-{model_idx}-{image_idx}-{model}.{ext}'`, exactly to avoid overwriting files from previous runs"). The keys combine the implementer's spatial chord proposal with the owner's letter fallback: "I like the Ctrl+arrows suggestion, with one addition: make `m`/`M` also switch to next/prev model." The help-list inclusion (two §5.9 lines) is the implementer's default — navigation is not hidden functionality (R34's secrecy ruling was about the prompt-copy bonus) — flagged for the owner's review; the R42 menus stay navigation-free. | The owner's request: "in `riview` cycle through the images in prompt or in model order, or at least have one key to go to 'same prompt but next model' and another key to go to 'same model but next prompt' (both calculated across all the images from the same `rigen` session)." |
| D34 | **Index-preserving movement, clamp, no wrap (rev 1.14, R46/R47):** a cell's images are an mtime-ordered list and "keep batch position" means keep the INDEX — the implementer's answer to the owner's "how do you know which images belong to the same batch? Or session?" is that **neither ever needs to be identified**: Q3 (within-cell behaviour) and Q4 (membership) have separate scopes, and the index rule is the only one that is session-free, deterministic, exactly right in the uniform case, and gracefully degraded in mixed cells (the owner: "I think your proposed rules work for pretty much all (or at least most) of the cases"). Clamp at the edges (the owner: "clamp at end, like `right`/`left` now do already") — no wrap; holes are skipped along the movement direction (the owner's own test case: "partially overlapping prompts, or partially overlapping models"). | The owner's Q3/Q4 confusion was resolved by example (the one-session batch; the re-run merged cell; the ten-run benchmark directory; the disjoint-prompt union) — the worked examples are normative in §5.16. |
| D35 | **Directory membership, sessions merge (rev 1.14, R45/R46):** the matrix covers the whole directory (the owner: "I think we would do directory, although one directory may hold images from several `rigen` sessions, so that's also where cells with multiple images may result from") — no session clustering, no run-id metadata; identical `(prompt, model)` pairs merge mtime-ordered. The proven real-data case: the owner's benchmark directory held ten separate single-image runs of one prompt — ten different models — and formed a coherent 1×10 matrix, showing that even mixed-session directories aggregate usefully. | The owner's fmt keeps `{timestamp}` first precisely to avoid overwrites, so same-cell multi-session piles really do arise in their workflow; the timestamp-in-filename session refinement is parked (§10). The concurrent-run wrinkle is a documented limitation (the owner: "I actually avoid simultaneous runs as the GPU load doesn't really like that. It may have happened inadvertently, but not by plan. So not a normal use case."). |
| D36 | **Background indexing, the indexing line, the queued jump (rev 1.14, R48–R50):** the owner asked "When would `riview` scan all the files? At startup? At first press of `m`? In the background while the user already sees the first image?" — the answer is **idle-priority priming after the first image** (never blocking startup, never blocking a keypress), because the owner values I/O time over memory ("memory is not an issue, but I/O time") and the pass must be visible: "I would like the user to understand that the background cache priming is happening, so they can choose whether they press that `m` key, knowing they may induce a short wait" — hence the indexing line. The press contract started as press-while-indexing-blocks-on-budget, became honest-wait, and landed on the owner's **always-jump**: "I would make the press always jump. If you press while indexing is happening, the jump just waits until indexing is complete, then jumps. You don't have to press the key again." The cancellation is the owner's uniform rule: "any keypress or mouse interaction with a pending jump cancels the jump. Clearly the user is not waiting and they want to do something else. I think that's the simplest way to keep this clear and defined." — refined to cancel-then-PERFORM ("Yes 'any keypress' means *cancel-the-pending-jump-then-perform-the-new-action*. So: `m` `m` ... The net result is that mashing `m` multiple times just jumps once when the cache has been built."), with clicks as interaction ("Mouse clicks are an interaction.") and the cancel feedback being the line's disappearance ("The feedback for cancel is that the `indexing... 412/5000` toast message will disappear."). The Esc cancel ("Same if they press `Esc` with a pending jump. The jump is cancelled. `Esc` doesn't do anything else in single image view anyway, so no adverse side-effects if just before they hit `Esc` the jump actually completes.") rests on the code-verified inertness of bare Esc in the plain single-image view (§4.4). **Amended pre-implementation (D38)**: the queue is signalled by the persistent `please wait, indexing in progress` overlay — the line never carries queue state; axis-end no-ops are silent; non-members answer `no other models/prompts`. | The passive-drift carve-out (new files arriving keep the queue) is the implementer's reading of "the user navigated anywhere else" — arriving files are not navigation — and is what makes the live-generation flow work; flagged for the owner's review. |
| D37 | **Extraction bound, version cache, no LRU (rev 1.14, R45/R48):** the matrix extraction reads at most 64 KiB per file (`MATRIX_READ_BOUND`) — the text chunks sit at the file head by construction of both backends (verified offsets 33/2787 in a 1.87 MB image); the info overlay keeps its own 8 MiB bound (§5.10) — the theoretical divergence (metadata beyond 64 KiB → not a member) is stated in R45 and judged unreachable; flagged as an implementer default. Results are cached per file version `(path, mtime_ns, size)` — the §2 triple the scan already produces — so rescans extract only new/changed versions and the live poll tick is free. No LRU: ~1 MiB retained for 5,000 files (interned texts + small ints) against the grid's 64 MiB decoded-tile budget — the owner's framing ("memory is not an issue, but I/O time") settled the cache policy. The idle-slice size (25) and the ~4 Hz indicator throttle are implementer defaults, tunable constants (§12.3). | The owner's final check: "What do we expect for the cell data? Assume a few thousand files in a directory." — answered with the ~1 MiB estimate and the no-eviction ruling. |
| D38 | **The user-facing wording (rev 1.14 pre-implementation addendum, R49/R50/R51 amended):** the owner reviewed the draft and stripped the technical vocabulary from the user interface. (1) The queue's signal is NOT a line-marker: "I don't like the 'jump queued' part. That's very technical, but not what the user needs to know or do. Let's say we have the indexing line down in the bottom right corner, and it is indexing. User presses `m` (or any other matrix navigation key). We should pop-up a new overlay (same position as all our 1s overlays) with text `please wait, indexing in progress`. This will stay on screen until either the jump happens (because indexing is complete) or another action cancels the pending jump. Cancel only removes the `please wait` message, the index line stays (because background indexing still continues)." — the line and the overlay now have separate jobs (progress vs pending move), which also removes the earlier asymmetry where a cancellation hid the still-running indexing. (2) The no-op feedback: "We do not need `no further`.. messages, because we also do not display anything when navigating with `left`/`right` and reach the start of end of the list. It's just a no-op. Instead of `no matrix here` the message should be `no other models/prompts`." — axis ends silent (the `Left`/`Right` convention), non-members answered. (3) The term itself stays out of the user interface: "(I'm trying to avoid introducing the term 'matrix' to the user.)" — the user-visible strings are `indexing n/N`, `please wait, indexing in progress`, `model 3/10 · prompt 2/21`, `no other models/prompts`; "matrix" appears only in this specification. | The owner's within-cell question ("within the matrix I can now move along models and along prompts. How do I move along all the entries within a cell (eg. along batches)?") got the implementer's first answer ("no new key — the plain `Left`/`Right` walk moves THROUGH the cells, since a cell's images are contiguous runs of the flat navigation list") and then the owner's counter-proposal, adopted: "I am exactly wondering whether a clamped-within-cell movement could be useful. `b`/`B` as in movement between *batches* (similar to `m`/`M`)." — R47 gains the third movement family: `b`/`B` walks the cell's own list, clamped, never leaving the cell, no overlay (the coordinates would be unchanged); `Left`/`Right` keep crossing cell boundaries; the three movements (BETWEEN / WITHIN / THROUGH) are complementary. |
| D39 | **The two views, their names and keys (rev 1.15, R52/R53):** the linear view becomes the **thumbnail view**, the new lattice the **grid view** — the owner's naming ("For now, let's call them 'thumbnail view' and 'grid view'... thumbnails really are just a linear list of thumbnails, whereas the matrix forms a grid based on the arrangement of the data itself"), which also keeps "matrix" out of the UI (the R51 ruling's natural extension). `g` enters ("let's go with `g` for now. I was also considering `v` (for **visual** matrix)" — `v` is taken by the PiP toggle), `x` transposes ("I suggest `x` for that ('exchange' or symbolising 'cross'-switching sides), and a corresponding menu entry"), the leave model is D27 verbatim ("Yes, `g` uses the same enter/leave model as `t`"), and the views switch directly ("`g`/`t` switch views directly, yes"). | The entry selection starts on the displayed image's cell (the owner: "Yes" to the rev-1.12 re-entry pattern + the non-member fallback), and the thumbnail view's no-op list stays ("n stays a no-op in the thumbnail view" — confirmed). |
| D40 | **Stacks: the shown-state model (rev 1.15, R55):** the owner chose the cheap-honest stack ("Let's go with top image + count badge") with in-grid cycling ("If that stack is *selected*... then b/B cycles the top image while staying in the matrix grid view. (Click can't cycle, click opens to single-image view!)"). The TOP image is the NEWEST ("this would update the grid with newer images as they are being generated. Once user cycles away from the newest (`b`/`B`), refresh to the newest stops for that cell. (Refresh will resume if the grid is exited and reentered)"), and the owner's a)/b) combination ("grid shows the latest image on each stack" vs "the image from the stack that the user last saw") resolved into the follow-newest/pinned per-cell state with the re-entry rule ("Session-persist for the current image, reset to newest on all others?"). The un-pin is `n`, not cycling ("When `b`/`B` cycles to the newest, still keep it pinned. `n` would begin auto-refreshing to newest again. (`n` is unused in the grid, we can re-use.)"), with `Shift+N` the owner's addition ("I like your suggestion of `Shift+N`, let's add that"). The badge: "on top right corner, small number in a circular overlay"; the colour: "try a different accent colour that visually combines well with the pale-yellow (i.e. a matching colour scheme)" — the implementer's amber default, judged on screen. | |
| D41 | **The fixed lattice, the empty cells, no labels (rev 1.15, R54):** the owner's core requirement: "it cannot float, columns and rows have to be in a fixed grid. So we need to ensure we can scroll this if the window is too small." The empty cells carry a distinct, fainter presence ("there should be a distinction between 'this image exists and its thumbnail is still loading' and 'this is a space on the grid that currently does not have an image'... The 'no image exists here' needs to be darker, fainter"), with the implementer's dashed-outline addition accepted ("faint dashed outline: good suggestion, let's do that"); the icon question resolved to nothing (the owner took the no-icon lean). No axis labels ("Let's go without axis labels, the names are too long") — `i` identifies the position instead. Orientation: rows = prompts, columns = models ("OK with your suggestion including a transpose key"). | |
| D42 | **Navigation: visual geometry, the hole rests, the Home/End redefinition (rev 1.15, R56/R58/R59):** the selection may rest on empty cells (forced by the fixed lattice; the owner confirmed) and `Shift+cursor` skips to the nearest member ("`Shift+cursor` moves to the nearest cell in that direction that actually has an image; so users can jump over long stretches of missing images"). The keys follow the VISUAL geometry after a transpose ("The navigation keys follow the visual geometry (otherwise it gets very confusing)"). The Home/End redefinition is the owner's word-processor convention: "Currently they go to the very beginning and very end of the whole list. Usually (e.g. word processor) they move to the start/end of a *line*, and `Ctrl+Home`/`Ctrl+End` move to the very beginning/end. In grid view, we should make them move to the start/end of the current **row** (both thumbnail and grid views), and `Ctrl+key` adopting the previous semantics." — extended to the single-image views by the owner's symmetry ruling ("`Ctrl-Home`/`Ctrl-End` are identical to `Home`/`End` in single image view; they also navigate to the start/end of the list"). | |
| D43 | **The grid `i` overlay and the queued entry (rev 1.15, R57/R53):** the owner accepted the position overlay ("Maybe allow the `i` button to show an info overlay with prompt and model name, so user can see where they currently are?") with the smaller presentation ("I would make the font smaller here as the prompt text can be quite large and will overlay a lot of tiles" — the 0.8×/60 %-wrap/40 %-height budgets are implementer defaults, to be judged on screen). The queued entry is the owner's correction of the implementer's resolve-at-completion reading: "I think the grid needs to open with the image that was shown at the time `g` was pressed. So pressing `g` pins the current image and live following stops, then the rest follows automatically." — the pin-then-queue contract of R53. | The viewport-smaller-than-a-cell corner (the owner: "I think that's a really obscure corner case. Just should not crash ;)") needs no special rule — the free scroll handles it. |
| D44 | **The grid auto-cycle (rev 1.16, R60/R61):** the owner's playful proposal, ratified in discussion: "Feeling playful, I am wondering if stacks of images should cycle automatically (on a timer). But it's unclear how the user could then select one of them to open. Or... should cells start to cycle when the user isn't navigating, but as soon as the user navigates to a cell, it shows whatever the image would be if there was no autocycling. That is, the actual internal state of the grid does not change, it's just a visual cycling that starts if that cell has not been selected for a while." The purity principle is the design's core: the cycle positions are RENDER-ONLY, disjoint from the shown-state — "Enter opens the state image, never the slideshow's transient display" ratified as the honest consequence of the selected cell cycling too. The switch: `p`/`c`/`space` (the owner: "use the `p`/`c`/`space` keys to pause and start the cycling -- not only for the current cell but it would apply to the whole grid. Basically, pressing `p` reverts the whole grid to current behaviour"), SESSION-PERSISTED (the owner: "let's make the switch session-persisted. Maybe some users don't like the cycling and `p` it once and expect it to remain paused"); `p` reverts rather than pins (the implementer's recommendation, ratified: pausing never mutates the shown-state — a mass-pin would be a viewing action leaving fingerprints on the data model). The per-cell timing: the grace since the last TOUCH (the owner: "it only stops cycling for 5s when you navigate **to** the cell, not while you are on. You need to keep acting via keys `b`, `i`, or right mouse click for the timer to reset. Maybe we should make it 10s in that case, but I am sure that will be one single constant"), the advances at uniform(5, 10) (the owner: "the cells will cycle at random intervals between 5-10 seconds"), sequential with wrap, new images joining at the end ("very similar to cycle mode in single image mode"). Pinned cells cycle TOO (the owner: "I would cycle pinned cells too. As long as the user `b`s through the cell, and does not take longer than 5s to decide... If it cycles away, the user just needs to `b`/`B` to the one they wanted"). Scrolling is not a touch ("scrolling does not stop the slideshow" — confirmed); passive renewals are not touches and join at the end. The feedback strings `cycle on`/`pause` (the owner: "The overlay will show `cycle on` (without any time information) or `pause`"); the no-ops silent ("Yes, no-ops"). **Rev 1.16.1 — the timing amended (D45):** the owner's live-session find — all first-advances fired simultaneously at the grace expiry (one shared anchor) — replaced the single-phase timing with the two-phase one: the FIRST visible change after a touch/entry = touch + GRACE + uniform(MIN, MAX) (10–15 s), the SUBSEQUENT = previous + uniform (5–10 s); the grace re-arms on every touch; the armed-not-fired cell stores no index (the live-renewal catch, ratified). | The snap target on selection is the LIVE state (the implementer's clarification, ratified: "Looks good on all your positions" — a new image landing mid-cycle becomes a follow cell's snap target). |
| D45 | **The 1.16.1 refinements (rev 1.16.1, R61/R62/R63):** the owner's four live-session findings, each ratified in discussion. (1) **The two-phase cycle timing** — after the implementer's A/B/C timeline table the owner first restated the model ("There is no grace period. The cycle just uses the random 5-10s interval, and an action on the cell just resets the timer. That's why you get '5s of grace' because the minimum time before cycling **is** 5s") and leaned to option A, then chose to KEEP the grace as a distinct constant: "I want to keep the `LATTICE_CYCLE_GRACE_S`. It's there for a reason. When the user actions on a cell, they get a minimum of 5s where cycling is paused for that cell, and that's independent from the `LATTICE_CYCLE_MIN_S/..._MAX_S` values. The idea is that after user action it takes longer before visible cycling than between image changes once cycling is active. So, first start of a visible image change after user action no earlier than 10s, but subsequent image changes could happen as early as 5s." (The implementer's option C; the owner's earlier "absorb half of the grace period" was retracted after the timeline clarification.) (2) **The `b`/`B` reversal in BOTH views** — "Q2) both; we want actions to behave as identical as possible in all views." (3) **The drag** — "Q3) a) confirm. b) yes, same in thumbnail view. c) let's try 6px, I'll test once it's implemented. d) yes, add cursor feedback." (4) **The instant resize feedback** — the grey-placeholder suggestion is the owner's; "Q4a) clamp everywhere"; "Q4b) Let's leave the `Ctrl+wheel` implementation as it is today (no centering). I am confident it can be added later easily. I need to test the behaviour." (the implementer's reading, uncontradicted: `z` centres the selection in both views, Ctrl+wheel keeps it visible). | The owner ratified the armed-state catch ("OK, I'm good with the implementation catch that you've noted") and asked for the spec draft before any code ("Go ahead and draft the spec update"). |
| D46 | **The arrangement & the hold (rev 1.17, R64/R65):** the owner's proposal: "I would like to add the ability of choosing different assignment to the axes... Basically I should be able to choose which of the three parameters should be the 'fixed' one, and for a held 'fixed' value, the grid spans for the other two parameters." Ratified across the discussion: Reading A — the stack swap (the third dimension becomes the per-cell stack; ALL existing stack machinery dimension-agnostic) with the hold as the coherent grid-wide layer on top (the owner: "I want A + mass-step, and some 'hold' mechanism where it would stay at the current step"); the keys `d`/`Shift+D` (dimension — the owner's `d` for dimension), `Ctrl+S` (sync-without-step; the owner's first idea `h` is the help key — "Ah yes, `h` is taken!"), `s`/`S` (sync-and-step); clamping vs wrapping BY DESIGN — the owner: "The dimension axis does not have a beginning or end; it's just three dimensions. The stepping has a beginning and an end on that axis, just like zoom has (there's a smallest zoom level and a largest zoom level) -- that's why they clamp."; "older/newer" = the first-appearance axis order (never alphabetical — it would mutate and shift existing cells, violating R54's append rule); the STICKY axis coordinates are the owner's implementation proposal ("what if deletions never remove an axis coordinate, but would just set the cells to empty. The coordinate would still exist, so keeping an index would be enough. Additions go to the end, that creates just new index values but does not reshuffle. The empty index only gets removed on a fresh grid rebuild, so it has to be left and re-entered") — ratified with both consequences (deletions stop shifting the grid; a regenerated coordinate refills its old position — the owner: "yes, I completely agree. Both are actually good, stable, comprehensible benefits") and the accepted ghost inflation in the coordinate counts; consequently the hold NEVER auto-releases ("The held coordinate would still exist, but the grid would show as completely empty (for that coordinate)"); the follow-newest clarification: "there is no 'follow' (it would move the selection). That is, there is only one interpretation of 'follow newest' that holds on a grid: if the selected cell gets a new member onto its stack, then that new stack member becomes the selected one and is shown. Otherwise new images are just added onto the grid to wherever they fall" — encoded with the pinned-selected exception (a pinned selected cell keeps its pin) and the other cells' ordinary renewal kept; `Enter` opens what you see under the hold (the R61 amendment); the slideshow stops silently on engage; the wording ratified: "arrange by images / models / prompts", "sync cells (hold)", "sync cells to older / newer" (the owner's compression covering both the engage and the step readings). **Post-implementation fix (the owner's find):** the switch's plain reset showed the landed stack's TOP instead of the exact combination ("when `d`ing, I would assume that the exact combination holds, so it should either show the correct image, or if that one does not exist, it should at least show an empty cell") — fixed with the ENTRY-CELL PIN (the grid-re-entry precedent's other half, under-implemented in the first draft); the triple anchors on the STATE image (A-r64-1, owner to ratify: a mid-cycle transient is decorative — `d` snaps to the state image like every touch, then carries that identity; the rendered-image anchor would promote a random rotation image into a pin). **Amended (the owner's ruling):** `d` while holding CARRIES the hold ("ensure all cells stay at the pinned stack location if it's already in Ctrl-S state") — the held coordinate re-anchors along the new stack dimension from the anchor image's triple; the shown-map pins remap instead of resetting; `d` leaves the R65 release paths; the hole-anchor case releases (A-r64-2). |
| D47 | **The wayfinding toast (rev 1.17, R66):** the owner: "While navigating the `d` option it is hard to remember what the axes now are. I think we need a toast to remind the user on `d` and on `x` how the grid is now organised. I am imagining a new toast overlay near the top of the window (maybe 10% from top) that shows `prompt x model x index` or `index x model x prompt`, visible for 3 seconds." — ratified with the rows × columns × stacks reading order (the owner's two examples ARE the default and the prompt arrangement under it); the position toast on selection movements/`s`/`S`, plus `b`/`B` (the owner: "trigger on `b`/`B`: yes"); "Toast on `g` entry: no"; "Suppression while `i`: yes"; the coordinate line's ORDER aligned with the organization everywhere — the owner: "after `d` or `x` the navigation toast should follow that new order of coordinates. (Also, same for `i` information.)" — the shared builder covers the toast, the `i` overlay and the header's empty-cell line (the rev-1.15 `model · prompt` i-line order amended); the third slot's word is `image` (the i-line vocabulary; the owner's draft said `index` — the owner approved `image`: "Your naming `image` rather than `index` is good; I approve."). **Amended (the owner's rulings):** the organization text is RETIRED — ONE toast, the navigation toast ("replace the organisation toast just with the navigation toast. It shows the order of the axes, and it also primes the user to the position they are in now. We can use only the navigation toast"); the toast fires on hole navigation ("I want the toast also when navigating into holes") and on grid ENTRY (the reversal: "I've also changed my mind about the grid entry: it should show the current cell's navigation toast"). **Amended again (the owner's ruling):** the hole toast shows the FULL address — "To me, it makes no sense that `model 9/10` is missing from the message when the cell is empty. With the same argument `image 2/2` could be missing. It's the whole coordinate on all axes that does not have an image... It's still on coordinate prompt 23, image 2, model 9." — the stack coordinate CARRIES from the last-shown image (the R47 precedent), tracked in the refresh. **Amended again (the owner's find):** the hold anchors on a HOLE at the CARRIED stack position — "if I am over a hole, and I change `s`/`S`, it should still change the z-coordinate... If I am moving through the coordinate z, then that happens for all cells including the empty cell" — the old anchors-nothing rule retired (it predated the carried address); the invariant: while holding, the carried stack position IS the held coordinate (the first draft's independent tracking left a stale toast beside a flipped grid). **Amended again (the owner's reversal):** the navigation toast ALWAYS appears — the suppression while the `i` overlay is visible is retired ("The navigation toast should always appear. It's where I will look while I am navigating"). the hole-anchor case releases (A-r64-2); the toast fires on hole navigation and on grid entry; the suppression while `i` RETIRED; the SINGLE IMAGE VIEW joins (user navigation, members only, superseding the R51 coordinate overlay; the automatic exclusion — "only user activity (navigation) can pop up the navigation toast, nothing automatic"); the AVOIDANCE rule (the grid toast dodges below the selected cell + 25 px); the single view's toast at the OLD BOTTOM PLACE (the R30 slot — the top would cover faces and headlines); the toast SLIDES between positions (the owner's beautification: "can the dodge toast animate?... Can it slide over there?" — 200 ms, the R41 scroll speed, ease-out, retargetable mid-flight — durations never stack; a fresh appearance shows in place; the text swaps instantly; the hide cancels an in-flight slide). | Per the spec owner's rev-1.17 discussion — the feature was designed entirely in dialogue; every quoted ruling above is the owner's. |

### 12.2 Deliverables

```
rigen/
├── riview                    # the viewer (single file, executable, Python 3.10+)
├── RIVIEW-SW-SPEC-AND-DESIGN.md   # this document
└── tests/
    ├── test_riview.py         # headless suite: selection + settle + navigation +
    │                          # fit geometry (fake clocks), trash naming, preview
    │                          # partition + PiP target, grid geometry/movement/
    │                          # re-anchor/click hit test (R39), --print mode,
    │                          # CLI validation, desktop install, launch context,
    │                          # matrix build/move/queue/indexing line (R45–R51),
    │                          # grid-view lattice/shown-state/navigation (R52–R59)
    │                          # (no display required)
    ├── fake_sd_server.py       # the direct-sd test server (rigen's suite, §12.4)
    ├── mock_lemond.py          # the lemond API mock (rigen's suite)
    ├── grid_layout_probe.py    # the real-display layout probe (Xvfb, rev 1.12+)
    └── lattice_layout_probe.py # the grid view's real-display probe (rev 1.15)
```

No `.desktop` file is *shipped* in the repository: the entry is generated at runtime by
`--install-desktop` (R20, D12) into the user's own `XDG_DATA_HOME`.

### 12.3 Program structure

Single file `./riview`, top to bottom: (the GUI-layer classes are defined inside
`_gui_classes()` so that `--print` and the desktop flags never import GTK, and so the
headless test suite can drive `Watcher`/`Decoder` without a display — `run_gui` calls it
and runs the app).

1. **Constants** — `VERSION = "1.13.0"`; exit codes (`OK=0, USAGE=2, NO_TARGET=3, INTERNAL=1`);
   defaults (`DEFAULT_EXTENSIONS`, `DEFAULT_STABLE_MS=2000`,
   `COALESCE_MS=200`, `FALLBACK_POLL_S=1.0`, `RECHECK_MS=1000`, `PUMP_MS=16`,
   `OVERSAMPLE=2`, `DOUBLE_CLICK_S=0.4`, `FIT_FLOOR=320`,
   `DEFAULT_CYCLE_S=9`, `MIN_CYCLE_S=1`, `TRASH_DIRNAME=".trash"` (§5.12),
   `CYCLE_CHECK_MS=250` (the short
   main-thread timeout that fires cycle advances when the deadline is due,
   §5.7/§12.9), `PREVIEW_MARKER=".preview."` (§5.13), `PIP_MARGIN_PX=24` (the
   corner margin), `PIP_WINDOW_FRAC=0.20` / `PIP_UPSCALE_MAX=2.0` (the
   window-relative PiP box and the native-size scale cap) and `PIP_POLL_MS=50`
   (the live resize observation, the R33 1.8.3 pattern; §5.13),
   `GRID_TILE_SIZES=(64, 128, 192, 256)` / `GRID_TILE_DEFAULT=128` /
   `GRID_GAP_PX=8` / `GRID_PREFETCH_ROWS=1` / `GRID_DECODE_BACKLOG=8` (the D25
   tile ladder, its default, the grid cell gap, the on-demand decode look-ahead,
   and the bounded tile-decode backlog — at most this many tile decodes queued
   or running, ordered nearest the selection first (2D Manhattan distance
   since rev 1.15 — the grid view's radial order, R41's row band retired),
   topped up as results arrive; §5.14), `GRID_CACHE_BUDGET = 64 MiB` (the rev-1.13 addendum: the
   session tile cache's LRU memory budget — the decoded textures persist
   across leave/re-enter, all tile sizes kept, D25),
   `GRID_SCROLL_MS=200` (the R41 ease-out duration) /
   `GRID_PENDING_COLOR` (the R41 dark-grey undecoded-tile placeholder) /
   `HINT_TEXT="press h for help"` / `HINT_MS=5000` (the R44 startup hint —
   shown once per GUI start for **5 s** (the rev-1.13 addendum; the R30
   keypress messages keep `FEEDBACK_MS` = 1 s), `--no-startup-hint`
   suppresses), `MATRIX_READ_BOUND = 64 * 1024` (the R45 matrix extraction
   bound — both backends write the text chunks at the file head, before the
   pixel data; verified offsets 33/2787 in a 1.87 MB image) /
   `MATRIX_IDLE_SLICE = 25` (files per idle slice, R48) /
   `MATRIX_INDICATE_MS = 250` (the indexing line's update throttle, R49);
   grid-view constants (R52–R59): `GRID_EMPTY_COLOR` / `GRID_EMPTY_OUTLINE`
   (the empty cell's darker slot and its dashed outline — distinct from the
   still-loading `GRID_PENDING_COLOR`) and `GRID_BADGE_COLOR` (the stack
   count badge's warm amber accent, combining with the pale-yellow family —
   the implementer's default, judged on screen); the grid slideshow's
   constants (R60/R61, rev 1.16): `LATTICE_CYCLE_GRACE_S = 5` (the
   post-touch hold — the owner: "maybe we should make it 10s in that case,
   but I am sure that will be one single constant"),
   `LATTICE_CYCLE_MIN_S = 5` / `LATTICE_CYCLE_MAX_S = 10` (the per-advance
   interval's uniform range) and the sweep tick at `CYCLE_CHECK_MS` (the
   250 ms precedent);
   desktop strings
   (`APP_ID`, `ICON_SVG`, `DESKTOP_MIMETYPES`, `IDLE_TEXT`, `WAITING_TEXT`,
   `IMAGE_GONE_TEXT`).
2. **Data** — `Observed` (per-path: `mtime_ns, size, last_change_mono`); `Snapshot`
   (displayed: `path, mtime_ns, size, width, height, label`).
3. **Selection layer (pure, unit-tested)** —
   `scan_candidates(dir, exts) -> [(path, mtime_ns, size)]` (applies §5.1, follows symlinks,
   skips broken links);
   `update_observed(obs_map, cands, now_mono) -> obs_map`;
   `is_settled(obs, now_mono, now_wall, window) -> bool` (§5.3);
   `pick_best(settled_cands, snapshot) -> path|None` (§5.2 switch/tie/reload rules;
   live mode);
   `order_cands(cands) -> [(path, mtime_ns, size)]` (navigation list, §5.5:
   (mtime_ns, name) descending);
   `nav_target(list, cur, direction) -> path|None` (§5.5 one step older/newer, clamped;
   `None` = keypress is a no-op);
   `cycle_target(ordered, anchor_key, failed_versions) -> path|None` (§5.7 cycle
   advance: first settled candidate strictly newer than the anchor `(mtime_ns,
   path)` not in `failed_versions`, scanning newest-first; else the oldest
   non-failed candidate (wrap); `None` when the list is empty or every
   candidate is a failed version);
   `trash_dest(existing_names, name) -> str` (§5.12 the collision-free destination name
   inside `.trash` — `name` when free, else the first free `name.1.ext`, `name.2.ext`, …;
   the same helper serves the way back from `.trash`);
   `extract_cell(path) -> (prompt, model) | None` (§5.16 R45: the matrix coordinates —
   the prompt per §5.10, the model from the `Model:` parameter line or the `dgl`
   `model_path` basename; bounded to `MATRIX_READ_BOUND`; `None` = not a member);
   `matrix_build(cands, cache) -> (prompts, models, cells)` (§5.16 R46: the first-
   appearance axes and the mtime-ordered cells from the cached extractions);
   `matrix_step(matrix, cell, axis, step, index) -> (cell, path) | None` (§5.16 R47:
   the neighbouring existing cell in the direction, holes skipped, the within-cell
   index kept and clamped; `axis` ∈ `model`/`prompt`/`batch` — `batch` stays within
   the cell and only steps the index, clamped at the cell's edges; `None` = axis or
   cell edge);
   `delete_target(ordered, deleted_entry) -> path|None` (§5.12 the post-delete display
   target: the first candidate strictly newer than the deleted entry, else the first
   (newest) entry; `None` = clear the pin → waiting state);
   `is_preview_name(name, exts) -> bool` (§5.13: the lowercased name ends in
   `.preview.<ext>` with `<ext>` ∈ exts);
   `partition_previews(cands) -> (main, previews)` (§5.13: splits the candidate list
   in preview mode — previews stay candidates for the settle machinery but never reach
   the main selection, navigation, or cycle lists; a file target whose name matches is
   exempt, P8);
   `pip_target(previews_ordered) -> path|None` (§5.13: the newest settled preview in
   §4.3 order — the frame to display; `None` = hold the current state; visibility
   itself is *any preview file exists*, P5);
   `fit_window(mode, img_w, img_h, box_w, box_h, screen_w, screen_h, header_h, sf)
   -> (win_w, win_h)|None` (§5.6/R24 window-fit geometry; `None` = no fit — `off`
   mode or missing monitor box);
   `probe_dimensions(data) -> (w, h)|None` (§5.6 R24 early fit: intrinsic pixel
   dimensions from an image header — PNG, JPEG, WebP VP8/VP8L/VP8X, GIF, BMP;
   TIFF, unrecognized, or truncated input → `None`);
   `newest_for_report(cands) -> path|None` (§4.3 tie-break; unaffected by R23);
   `grid_geometry(canvas_w, canvas_h, tile, count, gap=GRID_GAP_PX) ->
   (cols, rows)` (§5.14: cell = tile + gap, `max(1, floor((canvas + gap) /
   cell))` per axis);
   `grid_tiles(ordered, cols, rows) -> [entry]` (§5.14: the navigation list
   reversed — oldest first, row-major; the list is COMPLETE — the
   windowed Gtk.Fixed realizes the visible rows and tiles decode on
   demand as they become visible (§5.14; **rev-1.12 implementation
   errata:** the draft's "truncated to cols·rows" was wrong —
   truncation would wall off the older images, contradict the
   scroll/scroll-to-keep-visible and decode-on-demand clauses, and the
   owner's "arrow keys scroll");
   `grid_move(index, count, key, cols, rows) -> int` (§5.14: clamped selection
   movement — ±1 tile, the column-keeping row step — a no-op when the
   adjacent row has no tile in the column, rev 1.12.1 —, `Home`/`End`,
   and the rev-1.13 addendum's `pageup`/`pagedown`: `rows − 1` rows per
   page, column-keeping, clipped at the grid's ends — PgDn clips to the
   LAST ROW CONTAINING THE COLUMN (a short final row ends the column
   early) and is a no-op when the column has nothing below);
   `grid_reanchor(entries, sel_key) -> int|None` (§5.14: the selection follows
   its image — its `(mtime_ns, path)`; the image gone → the closest older tile,
   else the closest newer; empty → `None` = the armed empty grid);
   `grid_index_at(x, y, cols, tile, count, scroll_y, gap=GRID_GAP_PX) ->
   int|None` (§5.14: the click hit test — the pure geometry inverse of the
   row-major layout at the cell pitch, `scroll_y` the pixel scroll offset
   (rev 1.12.1); the
   tile under the press, or `None` off any tile — the empty grid, the area
   past the tiles, the empty tail of a partial last row);
   `grid_ensure_visible(offset, idx, cols, tile, count, view_h,
   gap=GRID_GAP_PX) -> int` (§5.14, rev 1.12.1: the KEYBOARD scroll rule —
   the minimum pixel offset that makes the selected tile's whole cell
   fully visible; a clipped edge lands flush; a fully visible selection
   moves nothing; clamped to the content's ends);
   `grid_dir_forms(path, home=None) -> [str]` (rev 1.13/R10: the grid
   header's candidate directory strings in ladder order — the full path;
   the `~/`-abbreviated form when the path lies under `home` (`~` +
   the remainder, expanduser semantics; skipped otherwise); `.../` + the
   base name);
   `grid_header_subtitle(forms, dims, ts, fit) -> str` (rev 1.13/R10: the
   ladder walk — the data suffixes richest → poorest (`W×H · ts`; `W×H`;
   nothing) form the OUTER walk, the directory forms best → worst the
   inner one; the first combination `fit()` accepts wins — the data
   degrades only after every form has failed at the current level, so a
   dropped timestamp or dimension can buy back a better path form (the
   owner's refinement); `fit(s)` is the injected width test);
   `ease_out_cubic(t) -> float` (rev 1.13/R41: the animation's easing curve —
   `1 − (1 − t)³`, t ∈ [0, 1]);
   `grid_anim_offset(start, target, elapsed_ms) -> int` (rev 1.13/R41: the
   pure animation step — the eased position between `start` and `target`
   after `elapsed_ms` of `GRID_SCROLL_MS`; ≥ the duration → the target);
   `grid_zoom_step(tile, direction) -> int` (rev 1.13/R43: the D25 ladder
   stepped one way, CLAMPED at 64/256 — no wrap; `None`/unchanged at an end);
   `menu_items_main(state) -> [(label, hint, action)]` and
   `menu_items_grid(state) -> [(label, hint, action)]` (rev 1.13/R42: the
   normative §5.15 item lists as pure data — the label strings, the key
   hints, and the visibility conditions from the state — so the lists are
   unit-testable headlessly; the widget assembly sits behind the GUI seam);
   `grid_center_on(idx, cols, tile, count, view_h, gap=GRID_GAP_PX) ->
   int` (§5.14, rev 1.12.1: the ENTRY centring — the selection's TILE
   centred vertically in the viewport, clamped flush at the ends).
4. **Launch context & target resolution (rev 0.8, pure, unit-tested)** —
   `has_controlling_tty()`, `is_gui_context(environ, has_ctty)` (§4.6),
   `uri_to_path(target)` (`file://` URIs from `%U`),
   `resolve_target(raw, gui_ctx) -> ("dir"|"file"|"none", abs_path|None)` (raises
   `UsageError` / `NoTargetError`).
5. **Watcher** — `class Watcher`: owns inotify monitor *or* poll timer (R14 recovery via
   periodic re-monitoring)
   logic, §6); exposes `start(on_rescan)` / `stop()`; stats the target on each rescan for the
   `(dev, ino)` check.
6. **Decoder** — worker thread + `queue.Queue`; `request_load(generation, path, W, H)`;
   results delivered as `(generation, path, pixbuf|Error)` (§12.5).
7. **UI** — `RiviewApp(Adw.Application)` (`NON_UNIQUE`, app id `com.lemonade.riview`) and
   `RiviewWindow(Adw.ApplicationWindow)`: header bar, picture, status label, rescan pump,
   load orchestration (§5.4 swap), initial-size/fullscreen policy (§7.1, D11), idle state
   (R22), file target (R21), manual navigation `pinned_path` + `Left`/`Right`/`n`
   (R23, §12.9), delete-to-trash + undo — the `last_deleted` slot + `Delete`/`Ctrl+Z`
   handlers (R36/R37, §12.9), window fit `fit_mode`/`fitted` + `r` + `_monitor_box()` (R24, §5.6/§12.7), window icon (R20), the preview PiP slot + overlay (R38, §12.5/§12.7), and the **grid view** — the windowed tile canvas (the pixel scroll offset, rev 1.12.1) + selection + tile cache + the `t`/`Enter`/`z`/`Shift+Z` handlers + the `--grid` startup (pre-map fit + startup pin) (R39/R40, §5.14/§12.7/§12.9), plus the rev-1.13 additions — the scroll animator (R41), the right-click menu controller + the pure item lists (R42), the Ctrl+wheel zoom (R43), the startup hint (R44), and the grid-sourced header (R10).
   **The GTK/GdkPixbuf `gi` imports happen only in this section and are imported lazily**
   (inside the GUI code path), so `--print` never imports them (§13.3).
8. **CLI** — `build_parser()`, `validate(args)` (raises `UsageError`; maps to exit 2;
   missing target → exit 3); `run_print(mode, path, args)`; `run_desktop_install(args)`
   (`_desktop_paths()`, `DESKTOP_ENTRY` template).
9. **`main()`** — dispatch (`--version`; desktop flags → `run_desktop_install`; validate →
   `resolve_target` → `--print` headless path; else GUI).

### 12.4 Threading model

```
┌────────────────────────────── main thread ──────────────────────────────┐
│ GTK main loop (Adw.Application.run)                                     │
│  • Watcher callbacks (inotify "changed", poll timer, recheck timer)      │
│  • coalesce timer (200 ms) → rescan (scandir + stat + selection)        │
│  • pump timer (16 ms) → drain result queue → swap display + snapshot    │
└──────────────▲───────────────────────────────────────────┬──────────────┘
               │ result (generation, path, pixbuf|Error)   │ request (generation, path, W, H)
               │            queue.Queue (thread-safe)      │   [+ priority flag, rev 1.12]
┌──────────────┴───────────────────────────────────────────▼──────────────┐
│ decoder worker thread (single, persistent)                              │
│  drains the PRIORITY lane first, then the FIFO queue                    │
│  GdkPixbuf.Pixbuf.new_from_file_at_scale(path, W, H, True)              │
└─────────────────────────────────────────────────────────────────────────┘
```

- The scan is deliberately small (stat-based, sub-ms) — it stays on the main thread; only
  decoding (10 ms–500 ms) leaves it.
- **Priority lane (rev 1.12, the manual-testing finding):** the grid's tile decodes
  enqueue up to a full viewport of requests at once, and a single FIFO worker would make
  a clicked image wait behind all of them (seconds). The decoder therefore keeps a
  second, **priority** queue drained before the FIFO: a display decode requested from
  the grid (`Enter`'s `grid_open`, and the pin request of a grid leave — the click/open
  path) jumps ahead of the tile backlog; it waits only for the one tile decode already
  running. Ordinary traffic (live selection, PiP, tile decodes) is unaffected FIFO.
- **Stale-batch purge (rev 1.16.1, the owner's find):** a generation advance
  (`_grid_gen_advance` — a tile-size step or a leave) previously left the
  superseded requests SITTING in the FIFO: the single worker fully decoded up to
  `GRID_DECODE_BACKLOG` stale images (each discarded at the pump by generation)
  before reaching the new batch — the owner's "up to a second or two before
  anything visibly changes" on every `z`/Ctrl+wheel step in the grid view.
  `Decoder.cancel(gen)` now drains the superseded requests from the FIFO at the
  advance itself (the request tuples carry the generation; the in-flight set was
  already cleared) — the worker finishes at most the ONE decode already running,
  then serves the new batch.
- **Verified API note (D8):** this system's PyGObject 3.48.2 does **not** expose
  `GLib.spawn_threaded` or `MainContext.invoke` (checked: §13.2), so the bridge is
  `threading.Thread` + `queue.Queue` + a 16 ms `GLib.timeout_add` pump. This pattern is
  trivially correct and has no binding-surface risk.
- `new_from_file_at_scale` touches no GTK main-context state and is safe to call from the
  worker thread.

### 12.5 Decode pipeline

```
on_rescan():
    cands   = scan_candidates(dir, exts, target_file)
        # §5.1 — file target (R21, rev 1.7.4): the directory's candidates plus
        # the target file itself (its extension bypasses exts, §5.1/§4.2)
    main, previews = partition_previews(cands)        # §5.13 — preview mode only
        # (no --preview → main = cands, previews = []; the file-target exemption
        # P8 keeps a preview-named target in main; the pinned/cycle existence
        # checks below keep using the full cands — only the live selection and
        # the navigation/cycle lists are built from main)
    obs     = update_observed(obs_map, cands, mono_now)   # previews settle-tracked too
    # PiP display slot (R38/§5.13) — independent of the mode branches below;
    # gated on the `v` toggle (pip_enabled):
    if not pip_enabled:                               # `v`-off: the slot state
        if not previews and pip_snapshot is not None: #   is preserved; only the
            hide_pip()                                #   emptied set clears it
        return
    if not previews:                                  # no preview file anywhere (P5):
        hide_pip()                                    #   the PiP disappears, slot
                                                      #   cleared (a later generation
                                                      #   re-appears on its first
                                                      #   settled preview version)
        return
    settled_prev = [c for c in previews
                    if is_settled(obs[c.path], mono_now, wall_now, window)]
    best_prev = pip_target(order_cands(settled_prev))  # newest settled preview
    if best_prev is None:                              # rewrite in flight / failed:
        ensure_pip_visible()                           #   hold — the cached frame
        return                                         #   stays (re-shown after `v`)
    if version(best_prev) == pip_snapshot.version:
        ensure_pip_visible()                           # already showing (re-shown
        return                                         #   after `v` back on)
    pip_gen -= 1; pip_pending = True
    request PiP decode (display size; small decode target, §5.13)
    # dual buffer: the last frame is kept while a rewrite is unsettled, on
    # a failed decode, and while the displayed preview file is gone with a
    # newer still-unsettled preview file present (no-blink handoff, P5)
    settled = [c for c in main if is_settled(obs[c.path], mono_now, wall_now, window)]
    # file target (R21, rev 1.7.4): its FIRST display is an immediate load at
    # process start (as a manual selection); this settle-gated branch re-displays
    # the pin only after it has settled (reappearance restoration, R23).
    if pinned_path is not None:                       # manual mode (R23, §5.5)
        if pinned_path not in cands:
            show_image_gone()                         # black canvas + message (R16);
            return                                    # pin PERSISTS — restore on reappear
        if snapshot is None or snapshot.path != pinned_path:
            if is_settled(obs[pinned_path], mono_now, wall_now, window):
                request_load(pinned_path)             # (re)display the pin (dual buffer)
            return                                    # unsettled → stay on the message
        if version(pinned_path) == snapshot.version:
            return                                    # hold (displayed version unchanged)
        if is_settled(obs[pinned_path], mono_now, wall_now, window):
            request_load(pinned_path)                 # R4 in-place reload (§12.5 machinery)
            return
        return                                        # rewrite in flight — hold display;
                                                      # Left/Right are no-ops (§5.5)
    elif cycle_mode:                                  # cycle mode (R27, §5.7)
        # display-holding = the pinned branch with pin = the displayed path:
        # no live switching (R3 suspended); an in-place update of the shown
        # slide reloads once settled (R4); a deleted shown slide does NOT
        # enter image-gone — the last decoded slide holds until the next
        # advance (the canvas holds the last decoded slide).
        ...
    best    = pick_best(settled, snapshot)            # §5.2 (live mode) → path | None
    if best is None:
        show_waiting()                                # R8 (text hidden in --fullscreen,
                                                      #   R16)
    elif best != snapshot.path or version(best) != snapshot.version:
        gen = next_generation()
        W, H = decode_target()                        # §7.1 (window × scale_factor × 2, capped)
        decoder.request_load(gen, best, W, H)
        # NOTE: display is NOT touched here — the swap happens only in on_result on success.

on_result(gen, path, pixbuf|error):                   # main thread, via pump
    if gen != current_generation: discard             # superseded (slot-scoped — the
                                                      #   main and PiP generation
                                                      #   counters are independent)
    if error:
        failed_versions.add(version(path))            # R15: no retry of same version
        warn(stderr, path, error)
        if no image on display: show_waiting(error_note)
        # else: keep current image (dual buffer, R7)
    else:
        # R24 fit pass — once, on the first displayed load, before the swap:
        if not fitted and fit_mode != "off" and not fullscreen:
            size = fit_window(fit_mode, pixbuf.width, pixbuf.height,
                              box_w, box_h, screen_w, screen_h, header_h, sf)
            #    (box/screen = the window's *current* monitor, §12.7)
            if size: window.resize(*size)          # canvas + header (§12.7)
            fitted = True
        picture.set_paintable(Gdk.Texture.new_for_pixbuf(pixbuf))   # §13.2 (non-deprecated)
        snapshot = Snapshot(path, mtime_ns, size, pixbuf.width, pixbuf.height)
        if not fullscreen:                            # R16: image only, no header
            header.update(basename, f"{w}×{h}", mtime_local)
        hide_waiting()

on_cycle_tick():                                      # main thread, CYCLE_CHECK_MS
    if not cycle_mode: return                        # timer disarmed on exit anyway
    if now_mono < next_advance_mono: return          # fixed deadline (R28)
    next_advance_mono = now_mono + cycle_s           # next interval = full cycle time
    interval_start_mono = next_advance_mono
    ordered = current scan's settled list (order_cands)   # §5.5
    if ordered is empty:                             # R8 — mode stays active
        show_waiting()
        return
    if snapshot is None:                             # no display yet / resumed after empty
        target = ordered[-1] if start_oldest else ordered[0]  # --cycle: oldest first (R29)
        start_oldest = False
    else:
        anchor = nav_anchor(ordered, snapshot.path, snapshot)   # §5.5 (virtual ok)
        target = cycle_target(ordered, anchor, failed_versions)
    if target and target's version != snapshot.version:
        request_load(target)                         # ordinary decode (R7/R15)

on_cycle_adjust(delta):                              # Up = +1, Down = -1 (R28)
    cycle_s = max(MIN_CYCLE_S, cycle_s + delta)      # floor 1 s (Down at 1 s: no-op)
    if cycle_mode:                                   # rescale the current interval:
        elapsed = now_mono - interval_start_mono     #   elapsed time is preserved
        next_advance_mono = now_mono + max(0.0, cycle_s - elapsed)
        # cycle_s < elapsed → deadline in the past → advance at the next tick
    update the `· cycle {cycle_s}s` indicator
```

`pick_best` returns the same path+version as the snapshot → nothing happens (no decode).

**PiP results (R38, §5.13):** decode results carry their **slot** — main or PiP — and are
matched against that slot's own generation counter (`current_generation` vs
`pip_generation`); the two slots supersede independently and share the one worker queue
(§12.4 — a PiP decode is small and simply queues behind any pending main decode). A
**main-slot** result runs the fit pass and swaps the big picture as above; a **PiP-slot**
result only swaps the PiP widget's texture and updates `pip_snapshot` — it never triggers
the fit pass, never touches the header, the waiting state, or the main snapshot. A failed
PiP version is recorded in the same failed-version set (R15 — one stderr line, the last
PiP frame stays).

**Grid results (R39, §5.14):** tile decodes carry a **third generation family** —
`grid_gen` (negative, disjoint from both the main positive and the PiP negative
counters) — and fill the **tile cache** at the request's tile size: a current-
generation result stores the tile texture (keyed by (path, version, tile size))
and renders it; a stale one is dropped. A failed tile version records the failure
(R15 — one stderr line, once per version) and the tile renders as the **placeholder**.
Grid results **never** touch the main snapshot, the fit pass, the header, or the
PiP; the main and PiP slots keep running underneath the grid unchanged (the
settling machinery continues — the grid content is re-derived from the navigation
list on every rescan, §12.5 `on_rescan` unchanged). Requests are issued on demand
as tiles become visible (bounded `GRID_PREFETCH_ROWS` look-ahead), on scrolling —
   and, rev 1.13/R41, while a scroll animation is in flight the demand covers the
   animation's TARGET window (re-aimed immediately on every retarget — decode
   starts around the destination before the scroll reaches it, the owner's C3)
(the pixel offset — the wheel, §5.14) and on tile-size
changes (`z`/`Shift+Z`); the cache is the SESSION tile cache (the rev-1.13
addendum — it persists across grid leave/re-enter, all tile sizes kept,
LRU-capped at `GRID_CACHE_BUDGET` 64 MiB, D25).
**Decode priority (the manual-testing finding):** a tile decode runs at FIFO
priority — a display decode requested by the grid (`Enter`'s open, the leave's
pin request) uses the decoder's **priority lane** (§12.4) so the user's chosen
image does not wait behind the tile backlog. The backlog itself is **bounded**
(`GRID_DECODE_BACKLOG`, §12.3) and **ordered nearest the selection's row
first**, topped up as results arrive and on scrolling — a huge viewport never
enqueues a hundred decodes at once, a leave abandons at most a backlog's worth
of small decodes, and a re-entry starts decoding around the selection
immediately (the rev-1.12 manual-testing finding: re-entry used to stare at a
black screen behind a stale, whole-viewport backlog).

`r` (R24, §4.4): re-runs `fit_window` on the *snapshot's* dimensions and
`window.resize` when the result is defined — no `fitted` bookkeeping, no rescan;
no-op in `off` mode, in `--fullscreen`, and with no snapshot on display.

### 12.6 Watcher

- **inotify mode:** `Gio.File.new_for_path(dir).monitor(Gio.FileMonitorFlags.NONE, None)`;
  connect `"changed"` (all event types funnel into the same dirty flag). Plus a 1 s
  recheck timer (below). Dirty → `GLib.timeout_add(200, do_rescan)` if none pending.
- **Poll mode:** `GLib.timeout_add(poll_ms, do_rescan)`; no monitor, no recheck.
- **Recheck timer (inotify mode, R14):** every second: stat the path; if missing →
  mark gone and rescan once (clears the display to the waiting state); if a directory →
  recreate the monitor (watch is per-instance; a deleted+recreated directory kills the
  old one, even under a reused inode number) and rescan when a gap was observed, the
  inode number changed, or every 5th tick (safety net). One or two syscalls per second.
- **Fallback:** monitor creation raising `GLib.Error` → stderr warning → poll mode at
  `--poll` value or 1.0 s (the recheck timer then disarms itself).

### 12.7 UI layout

```
Adw.ApplicationWindow  (icon: com.lemonade.riview if installed, else image-x-generic,
                        title "riview")
└── Gtk.Box (vertical)
    ├── Adw.HeaderBar            (hidden in --fullscreen, R16)
    │   └── Adw.WindowTitle
    │         title    = basename of displayed file   (or "riview")
    │         subtitle = "{w}×{h}  ·  {YYYY-MM-DD HH:MM:SS}" (decoded size · file mtime, local)
    │                    + " · cycle {N}s" while in cycle mode (R28; hidden in --fullscreen, R16)
    │                    or "no file" in the idle state (R22)
    └── Gtk.Overlay          (left double-click → toggle full screen, R19)
        ├── Gtk.Picture        (hexpand/vexpand, content_fit=CONTAIN, can_shrink=True;
        ├── Gtk.Label          (feedback overlay, R30: bottom center — halign
                                CENTER, valign END + bottom margin = 10% of the
                                window height, kept on resize; 2.5 em
                                pale-yellow text, #ffffb5, on a semi-transparent
                                gray shade, rgba(70,70,70,.65) + padding +
                                rounded corners; `riview-feedback` CSS class;
                                hidden by default; `cycle on: {N}s` /
                                `pause` / `newest live image` / `cycle: {N}s`;
                                1 s one-shot hide, §5.8)
        ├── Gtk.Label / box    (keyboard help, R32: centered — halign/valign
                                CENTER, normal font size (≈1×, not 2.5×), same
                                #ffffb5-on-gray family, `riview-help` CSS class;
                                hidden by default; §5.9)
        ├── Gtk.Label          (prompt info, R33: bottom-center column — halign
                                CENTER, valign END + bottom margin = 22 % of
                                the canvas height (re-computed at show time,
                                on full-screen toggle, on display change, and
                                at an r re-fit — 1.8.2, and live on a
                                windowed resize — 1.8.3); word-wrapped at
                                80 % of the rendered image width (capped at
                                80 % of the canvas, floored at 50 % — 1.8.2),
                                elided beyond 50 %
                                of the canvas height (`…` on the last visible
                                line); 1.5 em pale-yellow text, #ffffb5, on
                                the rgba(70,70,70,.65) shade, `riview-info`
                                CSS class; hidden by default; no timer —
                                stays until `i` again, text updated on every
                                display change, §5.10)
        ├── Gtk.Picture         (preview PiP, R38: top-right corner — halign
                                END, valign START, 24 px margins; widget
                                sized to 20 % of the canvas in both axes
                                (the preview aspect-fit inside, its scale
                                capped at 2× native — upscaling allowed to
                                the cap), re-applied live by the 50 ms
                                size poll during window resizes;
                                content_fit=CONTAIN;
                                `riview-pip` CSS class — a 2 px dark outline
                                separates it from the image; hidden by
                                default; driven by the PiP display slot,
                                §12.5/§5.13; `v` toggles it)
        ├── Gtk.Fixed           (the grid view's windowed content, R39:
                                child of the same overlay; hidden by
                                default; `t`/`--grid` show it over the
                                picture and a leave hides it; ONLY the
                                visible rows' tiles exist as widgets, at
                                explicit positions — cell pitch = tile +
                                GRID_GAP_PX with the centring padding
                                folded in, §5.14; the riview-grid CSS
                                class — the opaque black background, R17;
                                tiles render the §12.5 grid-slot textures)
        └── Gtk.Box (center)
            └── Gtk.Label      (waiting/idle state, wrapped, max 60 chars, class
                                riview-waiting; never shown in --fullscreen:
                                "Waiting for images…" /
                                IDLE_TEXT (R22) /
                                IMAGE_GONE_TEXT (R23) /
                                "Could not load … — see stderr")
```

- Window class: `Adw.ApplicationWindow` (not plain `Gtk.Window`) for COSMIC/GNOME-standard
  chrome; libadwaita 1.5 styling is inherited from the desktop theme automatically.
- No actions in the header bar in v1 (close button only).
- **Black canvas (R17):** a `Gtk.CssProvider` at `STYLE_PROVIDER_PRIORITY_USER` (added
  once, display-wide, during window construction) sets `window { background-color:
  #000000; }` — the `Gtk.Picture` letterbox is transparent, so black shows around the
  image; the waiting label carries the CSS class `riview-waiting` (`color: #ffffff`)
  so it stays legible under light themes.
- **Full screen (R16):** the header bar is hidden at construction and the waiting label
  is never shown, so the window contains only the black canvas and the image —
  except the canvas overlays (R30 feedback, R32 help, R33 prompt info —
  below).
- **Feedback overlay (R30, §5.8):** a `Gtk.Label` in the same `Gtk.Overlay`
  (bottom center: `halign=CENTER`, `valign=END`; the bottom margin = 10% of
  the **canvas** height is computed at **show time** from the canvas
  container's (`Gtk.Overlay`) current allocated height (`get_height`) — no
  resize signal is tracked:
  GTK4 has no window size-changed signal and a 1 s transient does not need
  live tracking; the two window signals tried first do not exist on this
  box's build — `window-handle-size-changed` needs a newer libadwaita,
  `size-allocate` is a GTK3 signal GTK4 removed), CSS
  class `riview-feedback` (added to the existing
  `STYLE_PROVIDER_PRIORITY_USER` provider — R17 bullet): `color: #ffffb5`
  (slightly yellowish), `font-size: 2.5em` (≈ 2.5× the normal size),
  `background-color: rgba(70, 70, 70, 0.65)` (the semi-transparent gray shade
  behind/around the text, with `padding: 10px 18px` and
  `border-radius: 8px`, that tones down the image brightness where the
  message shows), hidden by default.  The key handler shows it (text per §5.8)
  only when a feedback keypress is
  effective (windowed **or** full-screen mode), and arms/restarts a 1 s
  one-shot `GLib.timeout_add` hide (no-argument callback, §13.2); a further
  feedback keypress replaces the text and restarts the timer; `_set_fullscreen`
  hides it immediately; it is never shown at startup. Purely cosmetic — it
  touches no cycle, selection, decode, or sizing state.
- **Keyboard help (R32, §5.9):** a `Gtk.Label` (or a `Gtk.Box` of lines) in the
  same `Gtk.Overlay`, centered (`halign=CENTER`, `valign=CENTER`), normal font
  size (≈1× — not 2.5×), the same `#ffffb5`-on-`rgba(70,70,70,0.65)` family under
  the `riview-help` CSS class (added to the same USER-priority provider, R17
  bullet); hidden by default; the text is the normative §5.9 list. The key
  handler shows it on `h`/`?` (hiding an active R30 feedback first — the two
  never coexist); any subsequent keypress hides it *before* normal dispatch
  (bound keys then execute as usual; their R30 feedback may show after the
  dismissal). Purely cosmetic — it touches no cycle, selection, decode, or
  sizing state; cycle slides continue underneath.
- **Prompt info overlay (R33, §5.10):** a `Gtk.Label` in the same
  `Gtk.Overlay`, bottom-center column (`halign=CENTER`, `valign=END`), the
  same `#ffffb5`-on-`rgba(70,70,70,0.65)` family under the `riview-info` CSS
  class (same USER-priority provider, R17 bullet) at `font-size: 1.5em`;
  hidden by default. `show_info()` (from `i`) first dismisses the help (the
  R32 dismiss-then-dispatch path — the two never coexist), runs
  `extract_prompt` (§12.11) on the **currently displayed file** (the
  snapshot's path; `no information` when no image is displayed — waiting /
  idle / image-gone — or when the file carries no prompt), sets the text,
  positions the label (bottom margin 22 % of the canvas height; wrap width
  `min(0.8·canvas_w, max(0.8·image_w, 0.5·canvas_w))` — 1.8.2 patch: the
  column hugs the rendered on-canvas image width (the current R24 layout's
  letterbox extent), capped at 80 % of the canvas, floored at 50 % of the
  canvas; the pre-patch rule is the `image_w ≥ canvas_w` special case;
  a line budget derived from the font's line
  height elides content beyond 50 % of the canvas height, the last visible
  line ending in `…` — both margins re-computed at show time from the canvas
  container's allocated size, as R30's 10 % margin; **1.8.3: a windowed
  resize reflows live** — `_info_poll()` (the GLib timeout contract:
  zero arguments, a `True` return keeps the source — §13.2) is a **50 ms**
  `GLib.timeout_add` source installed by `show_info()` and removed by
  `hide_info()` / shutdown via `GLib.source_remove` (zero cost when
  hidden): each poll compares the canvas's allocated size against the
  last applied size and, on change, re-runs the layout half of
  `info_update()` — wrap / elision / margin — from the cached **full**
  (unelided) extracted text, no extraction; a resize always forces a
  redraw, so the reflow follows the drag within one poll period (~50 ms
  — imperceptible). The frame-clock tick (`_info_tick(frameclock)`) was
  the original 1.8.3 mechanism, but this PyGObject invokes tick
  callbacks with a non-standard argument count — a TypeError on the
  first frame (the §13.2 convention family) — hence the timeout), and
  shows it. **Update on display change:** the display-swap
  path (the `_on_load_ok` handler that installs a new snapshot, §12.5) calls
  `info_update()` whenever the overlay is visible: re-run the extraction on
  the new snapshot's file and **re-apply the text and the wrap width** (the
  rendered image width can change between slides — 1.8.2); visibility kept — a
  bounded (8 MiB) synchronous file read on the main thread, at most a few
  milliseconds for expected file sizes. `h`/`?` hide an active info overlay
  before showing the help (no restore); `i` with the help displayed is
  handled by the R32 dismiss-then-dispatch path. `_set_fullscreen` **keeps**
  the overlay and re-runs the positioning (new canvas dimensions) when
  visible; an `r` re-fit re-runs it while visible (1.8.2 — a re-fit can change
  the rendered image width). `do_shutdown` hides it (removing the poll,
  1.8.3). No timer of its own (unlike R30's one-shot
  hide). Purely cosmetic — it touches no cycle, selection, decode, or sizing
  state; cycle slides continue underneath, updating the text.
- **Preview PiP overlay (R38, §5.13):** a `Gtk.Picture` (inside a thin
  wrapper `Gtk.Box` — Gtk.Picture draws no CSS border, so the outline
  lives there) in the same `Gtk.Overlay`
  (`halign=END`, `valign=START` — the top-right corner, 24 logical px margins
  [P2]); the paintable is a **plain `Gdk.Texture` decoded at exactly the
  DISPLAY size** per the live rule — the preview aspect-fit into a box of
  **20 % of the canvas in both axes**, the scale capped at **2× the native
  size** (upscaling allowed to the cap) — the same proven paintable path as
  the main picture, and an explicit `set_size_request(dw, dh)` at result
  time guarantees the overlay's allocation at the thumbnail size even where
  the natural-size chain fails;
  `content-fit=CONTAIN`;
  CSS class `riview-pip`
  on the shared USER-priority provider — a 2 px `rgba(0,0,0,.55)` outline
  separates the thumbnail from the image underneath (cosmetic, tweakable).
  Hidden by default; shown/updated/hidden by the PiP display slot (§12.5).
  **Implementation note (post-first-render fix):** the original design
  decoded at display × scale factor × 2 behind a custom `Gdk.Paintable`
  wrapper reporting the display size as its intrinsic size — the wrapper
  dispatched correctly headless but produced **no visible overlay on
  screen**, so the PiP was moved onto the proven plain-texture path at the
  cost of 1× logical sharpness for the thumbnail.
  While shown, a **50 ms size poll** (the R33 1.8.3 pattern; installed on
  show, removed on hide/shutdown) re-applies the widget size live — a
  window drag-resize or a main-image change re-sizes the PiP with no
  re-decode (the texture scales; the next preview reload re-decodes at the
  new size), and a full-screen toggle additionally re-decodes at the new
  box. It sits **below** the R30/R32/R33 text overlays in the overlay
  stack; no key selects, moves, or resizes it — `v` toggles its visibility
  (§12.9); purely a second display slot — it touches no selection, cycle,
  or sizing state.
- **Thumbnail grid view (R39/R40, §5.14):** a **windowed `Gtk.Fixed`** (the
  `riview-grid` CSS class — an **opaque black background**, R17: the grid
  fully covers the canvas, the picture underneath is not visible through it —
  the rev-1.12 manual-testing fix), added as a child of the **same
  `Gtk.Overlay`**; hidden by default. ONLY the visible rows' tiles exist as
  widgets (a reconcile re-uses/moves/replaces them as the window slides) —
  the container's minimum is therefore bounded by the window and always fits
  the canvas. (The original `Gtk.ScrolledWindow` + `Gtk.FlowBox` design was
  abandoned on probe measurements: GTK 4.14 propagates a container's full
  content size as its minimum through every wrapper — ScrolledWindow,
  Viewport, Fixed alike — so the scrollable overflowed the canvas with the
  bottom rows unreachable, and every FlowBoxChild carried ~3 px/side of
  theme padding that inflated the cell beyond the tile size; there are no
  scrollbars and the layout derives from the canvas allocation only.) `t` (the key handler) shows it over the picture and
  hides it on leave; the PiP (R38) and the prompt info overlay (R33) are
  hidden at entry and restored **unchanged** on leave ([P6] amended); the
  help shows the **grid key list** (§5.14) while the grid is up. Tiles are
  `Gtk.Picture`s carrying **plain `Gdk.Texture`s decoded at the tile size**
  (the §12.5 grid slot — the same proven paintable path as the main picture
  and the PiP; the custom-`Gdk.Paintable` lesson does not apply twice),
  aspect-fit inside homogeneous cells of tile size + 8 px gap
  (`GRID_TILE_SIZES`/`GRID_GAP_PX`, §12.3); a failed decode renders the
  **placeholder tile** (the standard gray box), and a tile whose decode has
  not arrived yet (rev 1.13/R41) shows the **dark-grey pending placeholder**
  (`GRID_PENDING_COLOR` on the tile widget until its texture swaps in — the
  "an image will appear here" affordance; the gaps stay black). The
  **selection indication**
  is a **4 px `#ffffb5` outline on the selected cell** (widened from 2 px,
  rev 1.12.1) — explicit CSS on the
  `riview-grid` provider (a toggled selected-state class on the selected
  tile widget), NOT the theme's selection/focus ring (it varies across
  desktops, and the grid never holds real GTK focus — keys are handled at
  the window level, §12.9). Re-layout
  (`grid_geometry` + `grid_tiles`) on window resize, on full-screen toggle,
  and on `z`/`Shift+Z` (§5.14) — the layout viewport is the canvas allocation
  (the one stable measure), so only complete tiles fit per ROW, and the
  horizontal leftover space is folded into the tile positions equally on
  both sides (the tiles centred; vertically only when the grid fits without
  scrolling, §5.14); the scroll is a PIXEL offset (rev 1.12.1 — the
  row-snapped model retired with the vertical complete-rows rule): children
  are positioned at their cell position minus the offset, the offset
  clamps to the OUTLINE-AWARE band `[−GRID_OUTLINE_PX, content height −
  viewport height + GRID_OUTLINE_PX]` — the offset's PERMANENT legal
  range (the owner's follow-up: no corrective scroll when the selection
  leaves the end row; the sliver of black persists until the selection's
  visibility window, the wheel, or entry moves the view; the wheel
  clamps to the same band — wheeling past an end already in the band
  never nudges the view the wrong way), and the realized window
  covers every row intersecting the viewport (partial edge rows included —
  their tiles decode like any visible row's). A partial bottom row pokes
  past the canvas, and the Fixed's own minimum tracks its children's
  extent (the rev-1.12 probe-measured behaviour) — the Fixed is therefore
  **clipped to the canvas** (`set_clip_overlay`, rev 1.12.1): as an
  overlay child it may over-allocate without disturbing the main child's
  layout, the paint stops at the canvas edge (the canvas edge cuts the
  partial row — the intended look), and the canvas allocation stays
  authoritative for the layout. The wheel (an
  `EventControllerScroll` on the Fixed) accumulates
  `delta_y × GRID_WHEEL_FRACTION × viewport height` into the offset — the
  owner's rev-1.12.1 decision: a notch scrolls **25 % of the viewport
  height** (viewport-relative — a tile-relative step crawls on small
  thumbnails; the fraction is one tunable constant, tuned by feel) — with
  no snap-back; the keyboard selection-keeping
  rule computes the minimal offset shift that fully reveals the selection's
  cell (§5.14); a geometry change re-ensures the selection's window (an
  offset decided for the old geometry may leave it outside the new one — the
  probe-measured rev-1.12 finding), while a plain rescan with a stable
  geometry never re-scrolls (the wheel view is preserved, §5.14) — and a
  TILE-SIZE change centres the zoom anchor instead (the rev-1.13
  addendum, §5.14: the pointer's tile at the burst's first notch, else
  the selection). **Animation (rev 1.13/R41):** a discrete wheel notch and every
  selection-movement ensure no longer apply their result directly — they set
  a scroll TARGET and an ease-out animation (the pure
  `grid_anim_offset`/`ease_out_cubic`, §12.3) moves the offset toward it
  over `GRID_SCROLL_MS` — *implementation note (rev 1.13): this binding's
  `add_tick_callback` raises a TypeError on the first frame (the rev-1.8.3
  finding, §13.2), so the frames are driven by the proven 16 ms GLib
  timeout (`PUMP_MS`, the zero-argument no-argument-return-True
  convention) — visually equivalent at ~60 Hz; a new target
  (further notches, a keyboard ensure, the right-click tile retarget)
  replaces the target mid-flight and the easing restarts from the CURRENT
  offset toward the new target (durations do not stack); the animator owns
  the offset only while in flight — the entry centring and the tile-size
  re-ensure apply instantly (they cancel any in-flight animation). The
  tile-decode demand is computed from the TARGET window while in flight
  (§12.5). Touchpad continuous deltas bypass the animator (applied directly).
  Purely a
  view — it touches no selection, cycle, sizing, or display state.
- **Ctrl+wheel zoom (R43, rev 1.13):** a Ctrl-modified scroll on the grid's
  wheel controller steps `grid_zoom_step(tile, direction)` and re-runs the
  ordinary layout path (re-derive geometry, re-ensure the selection
  instantly, re-decode the visible tiles at the new size).
- **Window fit (R24):** the window is sized through two paths. **Early fit**
  (at construction, §5.6): if a candidate is already settled, the size is the
  `fit_window` result for that file's `probe_dimensions` header size (header
  height = the 47 px fallback, unallocated) and is applied as
  `set_default_size` *before presentation* — the only reliable client-side
  window sizing on this binding. **Fit pass / `r`** (post-map): the portable
  `_resize_window` helper (§13.2) — `resize(w, h)` where the binding exposes
  it (GTK < 4.14); pre-presentation `set_default_size(w, h)`; post-map, a
  `set_size_request(w, h)` minimum *grows* the window to the target and a
  short timer releases the clamp (`set_size_request(-1, -1)`) once the window
  reports the size (or after 2 s), so it stays freely user-resizable; a target
  at or below the current size is left alone (compositor-mediated on Wayland).
  The monitor box comes from **the monitor the window is currently on** —
  `display.get_monitor_at_surface(window)` — with fallback to
  `get_primary_monitor()` (where the binding exposes it) and then
  `get_monitors()[0]`; the pre-image default (construction, window not placed
  yet) uses the same fallback chain directly. The monitor's pixel size comes
  from `get_geometry()` (logical px — the GTK3-era `get_width()/get_height()`
  were never in the GTK 4 gir, §13.2). The scale factor is the window's own
  (`get_scale_factor()` — the current monitor's in mixed-DPI), and `header_h`
  from `header.get_height()` (GTK ≥ 4.10; `get_allocated_height` is deprecated
  and this binding warns about it — §13.2), fallback 47 px when not yet
  allocated. The post-map resize and the paintable swap happen in the same
  main-thread step (§12.5), so the window size and the image land together.
- **Idle state (R22):** with mode `none` the window creates no watcher, decoder, or pump;
  the label shows `IDLE_TEXT` (wrapped) and the subtitle reads `no file`.

### 12.8 COSMIC integration notes

- `cosmic-comp` provides a Wayland session; GTK 4 clients run on its Wayland backend or, via
  XWayland, on X11 (this workspace's X session is `:1`). GTK 4 handles backend selection
  itself; no `GDK_BACKEND` pinning is needed, and riview sets none.
- No portals, no autostart. **Desktop entry (rev 0.8, R20/D12):** `--install-desktop`
  generates the per-user `com.lemonade.riview.desktop` + icon (§4.7); until then the app
  appears to COSMIC as a standard GTK client with the `image-x-generic` icon (and is
  launched from the terminal).

### 12.9 Keyboard shortcuts & signal handling (R18, R23, R24, R25, R26, R27, R28, R39/R40)

- **Keys:** a `Gtk.EventControllerKey` on the window handles `key-pressed`: `q` →
  `window.close()` (last-window close quits the `Gio.Application`, exit 0); `f` → toggle
  per the window's own `fullscreen_mode` flag (the only code that changes it —
  deterministic, no compositor round-trip); `Esc` → un-fullscreen, only when currently
  full-screened. A key is acted on only when `state` carries no modifier beyond
  `SHIFT_MASK`/`LOCK_MASK` (the binding exposes no `IS_*` masks, §13.2), so `Ctrl+q` etc.
  are not consumed. The handler returns `True` to consume the event.
- **Movement keys (R23/R25/R26, §5.5):** `Left`/`Right`/`Home`/`End`/`p` are
  handled in the same handler, same modifier rules (bare key or Shift only;
  windowed and full-screen alike). Each is **two-phase** (rev 1.5): *attempt*,
  then `pinned_path = the displayed path` (the pin phase — a no-change attempt
  therefore still pins, freezing the live display). `Left`/`Right` (`_nav`):
  the navigation list is the current scan's settled candidates in `order_cands`
  order; the anchor is `nav_anchor(ordered, cur, snapshot)` — the displayed
  path's own entry when it is a settled candidate, else `(cur, the snapshot's
  mtime_ns)` (virtual position for image-gone / rewrite-in-flight); `nav_target`
  yields the first candidate strictly on the requested side of the anchor
  (`(mtime, path)` tuple order), or `None` → the display is unchanged. A
  resolved target that differs from the display issues an ordinary decode
  request (dual-buffered; fast successive keypresses supersede via the
  generation counter, §12.5). `Home`/`End` (`_jump`): same scan; the target is
  the list's first / last entry (absolute — no anchor), `None` when the list is
  empty. `p` (`_pause`): no attempt; pins the displayed path. `n`: `pinned_path
  = None` (live mode) + an immediate rescan (cheap, §6.2) — the newest settled
  candidate displays per R1. All movement keys and `p` have no observable effect
  in the idle state (R22); in the waiting state there is nothing to pin. A file
  target (R21, rev 1.7.4) starts with `pinned_path` = the target file (manual
  mode) and an immediate first load — this full key table applies from there.

  **Keyboard help (R32, rev 1.7 amendment 4):** `h`/`?` call `show_help()` (which
  first hides any active R30 feedback — the two never coexist). While the help is
  visible (`help_visible`), the key handler first sets `help_visible = False` and
  then dispatches the key through the normal path: bound keys execute as usual
  (their R30 feedback may then show — e.g. `n` → `newest live image`); `h`/`?`
  dispatch to nothing (dismiss-only, no re-show); unbound keys are ignored. The
  help is purely cosmetic (R28 clock, R3 selection, R7 decode, R24 sizing
  untouched — cycle slides continue underneath; a later press acts on the current
  slide). Nothing shown at startup; `--print` unaffected.

  **Prompt information (R33, rev 1.8):** `i` toggles the overlay via
  `show_info()` / `hide_info()`. `show_info()` runs `extract_prompt` (§12.11)
  on the **currently displayed file** (the snapshot's path; `no information`
  when no image is displayed — waiting, idle, image-gone — or when none is
  found), sets the label text, and shows it; with the help displayed, the
  R32 dismiss-then-dispatch path closes the help first (the two never
  coexist). The display-swap path (§12.5) re-runs the extraction on the new
  file whenever the overlay is visible and updates the text in place
  (update-on-swap, §5.10). `h`/`?` hide an active info overlay before
  showing the help (no restore — no state is remembered). A full-screen
  toggle keeps the overlay and re-runs its positioning from the new canvas
  dimensions. `do_shutdown` hides it. `i` shows no R30 feedback.

  **Prompt copy (R34, rev 1.8 amendment 5):** `Ctrl+C` is the key handler's
  single exception to the bare-keys modifier gate (Ctrl — plus Shift — +
  `c`, matched before the gate): it calls `copy_prompt()`, which runs
  `extract_prompt` (§12.11) on the **currently displayed file** (the
  snapshot's path); when a prompt is found it writes it to the standard
  system clipboard — the C ABI call
  `gdk_clipboard_set_text(gdk_display_get_clipboard(display), text, -1)`
  (NUL-terminated UTF-8, multi-line prompts included), resolved from
  `libgtk-4.so.1` with standard-library **ctypes** only — this system's
  PyGObject typelib (GDK 4.14, reduced introspection) exposes the
  `Gdk.Clipboard` object but **no text-clipboard helpers** (`Gtk.Clipboard`
  is GTK 3; the GTK 4 text helpers — `Gtk.Text.copy_content`, `Gdk.Text` —
  are absent from the typelib and the library's exports here) — and shows
  the R30 overlay `prompt copied`; when there is no displayed image or no
  prompt it does nothing (no clipboard write, no overlay). With the help
  displayed, the R32 dismiss-then-dispatch path runs first (the help is
  dismissed, then the copy — and its `prompt copied` overlay — proceeds).
  The R33 info overlay is left in place. Purely cosmetic beyond the
  clipboard write.

  **Delete to trash & undo (R36/R37, rev 1.10):** `Delete` and `Ctrl+Z` join the key
  handler under the same modifier discipline (`Delete` bare/Shift; `Ctrl+Z` — Ctrl,
  plus Shift — + `z`, matched before the gate like `Ctrl+C`). `Delete`: preconditions — a
  snapshot on display **and its file present at the snapshot's path** (else a silent
  no-op — this covers waiting / idle / image-gone and a live hold on an externally
  deleted file, §5.11); the move runs **inline on the main thread** (a same-directory
  rename — microseconds, no worker needed): `os.makedirs(TRASH_DIRNAME, exist_ok=True)`,
  the destination via `trash_dest` (§12.3, pure — case 8q), `os.rename`. On success the
  undo slot (`last_deleted` — the trashed path + the original path) is set, the R30
  overlay `deleted - Ctrl+Z to undo` shows, and an **immediate rescan** drives the
  display per mode: live — `pinned_path` stays `None`, the newest settled candidate
  displays (R1); manual — the pin moves to `delete_target(ordered, deleted_entry)`
  (§12.3: newer neighbour, else newest; `None` → `pinned_path = None` + the waiting
  state); cycle — `cycle_mode` stays `True`, the same target loads, and
  `next_advance_mono = now_mono + cycle_s` (**clock restart**, spec owner). On failure
  (any `OSError`): one stderr line, the R30 overlay `delete failed`, and
  `pinned_path = the displayed path` (manual pin — including from live/cycle). With the
  help displayed, the R32 dismiss-then-dispatch path runs first (bound key). `Ctrl+Z`:
  with an empty `last_deleted` slot — a silent no-op; else attempt the rename back
  (destination: the original name in the target directory, collision-checked with the
  same `trash_dest` rule): success → `pinned_path = the restored path` (manual — exits
  cycle mode), an immediate decode request that **bypasses the settle gate** (the
  file-target precedent, R21/§12.5), overlay `undo - image restored`, slot cleared; the
  trashed file gone or the rename failed → overlay `undo failed`, slot cleared, one
  stderr line, display and mode unchanged.

  While in **cycle mode** (R27), every one of these keys **except `Delete`/`Ctrl+Z`**
  (R36/R37 — `Delete` keeps cycling on success; `Ctrl+Z` exits via its manual pin)
  first stops the cycle (`cycle_mode = False`, `next_advance_mono = None`,
  indicator cleared) and then applies the semantics above against the
  currently displayed slide (a settled candidate — the anchor is its own
  entry).
- **Preview toggle (R38, rev 1.11 experiment):** `v` — preview mode only
  (a no-op with `--no-preview`): `pip_enabled` flips and the visibility
  follows the state-change-only feedback rule. **ON:** the rescan runs
  SYNCHRONOUSLY (cheap) so the outcome is known — the cached frame
  re-shows (`_pip_ensure_visible`, no re-decode), a settled preview
  decodes (imminent, `_pip_pending`), or nothing-to-show → the R30
  overlay `preview on`. **OFF:** `_pip_disable` hides the overlay but
  PRESERVES the decoded frame and slot state (the poll stops, an
  in-flight decode is superseded via a gen bump, no requests while
  disabled) and shows the overlay `preview off` only when nothing was
  shown (nothing visibly hidden otherwise — the visible change is the
  feedback). A display key: cycle mode keeps running; the help is
  dismissed first (the bound-key rule, R32); `_pip_reposition` is gated
  on enabled. `_pip_pending`/`_pip_visible` mirror "a decode is in
  flight"/"the overlay is shown" for the feedback decision.
- **Cycle keys (R27/R28, §5.7):** `c` — idle state: no-op; already cycling:
  no-op; else (live, manual, or the waiting state — armed) →
  `pinned_path = None`, `cycle_mode = True`,
  `interval_start_mono = next_advance_mono = now_mono + cycle_s` (first
  advance after a full interval), start the `CYCLE_CHECK_MS` (250 ms)
  deadline-check timeout, show the `· cycle {N}s` indicator.
  `space` (R31): dispatch in the same handler — while cycling, the `p`
  path (`_cycle_stop` + `_pause`); otherwise the `c` path (`_cycle_start`);
  the overlay shows the dispatched action's text (R30).
  **Startup (`--cycle`, R29):** the flag sets `cycle_mode = True`,
  `start_oldest = True`, `pinned_path = None` at process start (before any
  display); the first tick selects the **oldest** settled candidate
  (`ordered[-1]`, §12.5), clears `start_oldest`, and from there on the cycle
  runs as above (first advance a full interval after the first display). For a
  **file target** (R21, rev 1.7.4) the first slide is the **target file**
  instead of the oldest — it is already displayed (immediate load, pinned) at
  process start, so the first tick simply selects it.
  `cycle_s` is `--cycle-time`, else `--cycle`'s value, else the 9 s default
  (validated in §4.2 — when both give a time, `--cycle-time` takes
  precedence, rev 1.7.3). `Up`/`Down` —
  `on_cycle_adjust(±1)` (§12.5): `cycle_s` clamped to the 1 s floor, and
  while cycling the **current** interval is rescaled — the deadline becomes
  `now + (cycle_s − elapsed)` (elapsed preserved; a new time below the
  elapsed time pulls the advance forward to the next tick); update the
  indicator; work outside cycle mode as well (stored value only — no
  deadline exists). `f`/`Esc`/`r`/canvas double-click — no effect on cycle
  mode. The deadline check (§12.5 `on_cycle_tick`) runs on the main thread
  via `GLib.timeout_add(CYCLE_CHECK_MS, …)` (no-argument callback, §13.2)
  and is disarmed on cycle exit and on window close. `--cycle-time` feeds
  the initial `cycle_s` (validated ≥ 1 in `validate()`, exit 2 otherwise).
- **Feedback overlay (R30, §5.8):** after a feedback keypress (`c`/`p`/`n`/
  `Up`/`Down`/`space` — the latter showing the text of its dispatched action,
  R31) has been processed, when the keypress was **effective** (the named
  change happened — §5.8 mirrors the no-op rules), the handler — in windowed
  and full-screen modes alike — sets the overlay label's text (`cycle on:
  {N}s` / `pause` / `newest live image` / `cycle: {N}s`), shows it, and
  arms/restarts the 1 s one-shot hide timeout (main thread, no-argument
  callback, §13.2). No-op keypresses leave the label untouched (both modes —
  rev 1.7.1); `_set_fullscreen` (the `f`/`Esc`/double-click path) hides it
  immediately. The overlay touches none of `cycle_mode`, `cycle_s`, or the
  deadline (cosmetic, R28).
- **Fit key (R24, §5.6):** `r`/`R` (same bare-key/Shift rules as R18) → `_refit()`:
  when a snapshot is on display, `fit_mode != "off"`, and the window is not
  full-screened, compute `fit_window(...)` from the snapshot's dimensions and
  `window.resize(...)` when defined; otherwise a no-op. `r` does not touch
  `pinned_path` or `fitted` and issues no rescan.
- **Full-screen toggle:** `gtk_window_fullscreen()` / `unfullscreen()` plus
  `header.set_visible(not on)`, so the windowed-mode chrome (R10 header) returns when
  leaving full screen.
- **Canvas double-click (R19):** a `Gtk.GestureClick` (button 1) attached to the overlay
  (picture + letterbox + waiting label; the header bar is outside it) fires `pressed` per
  click; two presses within `DOUBLE_CLICK_S` (0.4 s) take the same
  `_set_fullscreen(not …)` path as `f`. Detected manually because this binding lacks
  `Gtk.GestureMultiPress` and `Gtk.EventControllerPointer` (§13.2); the press window is a
  constant (GDK's own double-click time is environment-dependent). The picture widget
  allocates the letterbox as transparent space inside itself, so image and black area both
  hit the same gesture.
- **Ctrl+C / SIGTERM:** `GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, cb)` installs
  C-level handlers (replacing Python's `KeyboardInterrupt` path) that call
  `Gio.Application.quit()` → clean shutdown, exit 0 (§11 case 22). The callback returns
  `False` (one-shot). **Closure calling convention (latent-defect fix, found while
  verifying case 43):** this GLib/PyGObject invokes the `unix_signal_add` closure with
  **no arguments** (user_data None — the C-doc "passed the signal number" convention
  does not hold here), so the signature is `_on_signal(self, signum=None)` — both
  conventions accepted. With a required `signum`, the first terminal `Ctrl+C` printed a
  `TypeError` and the one-shot source was consumed, so only the second press (Python's
  default SIGINT path) exited.

**Thumbnail grid (R39/R40, §5.14, D24):** a `grid_active` boolean gates a
**pre-dispatch branch** of the key handler (the `help_visible` pre-step
pattern) — while the grid shows, the grid key set is dispatched and the
single-image keys are no-ops (no R30 feedback in grid view, R30):

- `Esc` → `grid_leave()` — display the **pinned image** (the snapshot is
  kept, no re-decode) and hide the grid; `Esc` additionally peels the
  full-screen layer per the R18 stack-walk rule (the last-entered layer
  first — the entry order is tracked by the `t` handler and the
  `--grid`/`f` startup paths). Rev 1.13: `Esc` is the REVERT leave (D27).
- `t` → `grid_open()` — the same path as `Enter` (rev 1.13: the ACCEPT
  leave — the selected image displays, the pin moves; the keypress shows no
  overlay, like all grid keys).
- `Right`/`Left`/`Up`/`Down`/`Home`/`End` → `grid_move` (§12.3 — no wrap;
  `Up`/`Down` keep the column and are no-ops when the adjacent row has no
  tile in it, rev 1.12.1), re-layout the grid, move the selection
  outline, and scroll the minimum that fully
  reveals the selection (§5.14).
- `PgUp`/`PgDn` (also the KP variants) → `grid_move("pageup"/"pagedown")`
  (rev 1.13 addendum — one row less than the full view, column-keeping,
  clipped; the same animated ensure), then the ordinary selection path.
- `Enter` → `grid_open()` — an ordinary decode request for the selected
  image (§12.5); on success the image displays (dual buffer), the pin moves
  to it (**manual mode**), and the grid hides. A repeated `Enter` on the
  same target is a **no-op** while its decode is in flight — re-requesting
  would supersede the running decode and restart it, extending the wait
  with every impatient keypress (the rev-1.12 manual-testing finding: the
  image never appeared while `Enter` was pressed repeatedly); a movement
  supersedes the pending open as before.
- `z`/`Shift+Z` → the tile size moves one step along `GRID_TILE_SIZES`
  (ascending/descending, wrapping), the grid re-lays out, visible tiles
  re-decode at the new size (§12.5). **Ctrl+wheel (R43, rev 1.13):** the
  grid's wheel controller checks the Ctrl modifier state — with Ctrl held the
  delta's sign steps `grid_zoom_step` (clamped, no wrap) and the ordinary
  re-layout path runs (instant re-ensure); without Ctrl the scroll animates
  as usual.
- `f` → the ordinary full-screen toggle (the grid re-lays out); `h`/`?` →
  the help with the **grid key list** (§5.14); `q` → quit.
- every other §4.4 key — `n`/`c`/`space`/`p`/`i`/`v`/`r`/`Delete`/`Ctrl+Z`/
  `Ctrl+C` — is a **no-op** in grid view (R39; the §4.4 note; `Ctrl+C` has
  nothing to copy — the pinned image is not displayed, R34).
- a canvas **press** while the grid shows dispatches the **grid click**
  (§5.14): the tile under the press (`grid_index_at`, §12.3 — the pure
  geometry inverse of the layout, using the pixel scroll offset) is
  selected and opened — the pin moves to it and the grid leaves at once (the
  instant-`Enter` semantics; the decode rides the leave rescan's pinned
  branch); the press **resets the R19 double-click detector**, so the fast
  second press of a double-click — which lands in single-image view, the grid
  already left — cannot toggle full screen (§4.5); a press off any tile is
  ignored, and so is a press on a version that already failed to decode (R15).
  The **wheel** scrolls the ScrolledWindow freely (no suppression —
  the rev-1.12 owner amendment); the offset change drives the
  on-demand decode of the tiles scrolled into view (§12.5). The `--grid`
  startup applies the same entry semantics from the first rescan (the PiP
  hidden from the start, P6).

The grid content is re-derived from the navigation list on every rescan
(`on_rescan` unchanged, §12.5 — `grid_reanchor` keeps the selection with
its image); `t` **pins the displayed image** before showing the grid (the
R23/R26 pin phase; from cycle mode it first stops the cycle — the R27
pattern) — the REVERT target of the `Esc` leave (rev 1.13/D27).

**Right-click menu (R42, §5.15, rev 1.13):** a `Gtk.GestureClick` for
button 3 on the canvas overlay (the same widget family as the R19
double-click gesture; the header bar is outside it) opens the menu — in
grid view the press point first runs `grid_index_at` (§12.3): on a tile the
selection changes (the ordinary selection-change path — `grid_move`-like
re-layout, outline, animated ensure) before the menu opens; off any tile
the menu opens with the selection untouched. The menu is a
`Gtk.PopoverMenu` (or a manually populated `Gtk.Popover` — whichever this
binding exposes cleanly, §13.2) populated at open time from the pure
`menu_items_main`/`menu_items_grid` lists (§12.3 — the visibility rules
unit-tested headlessly); each item's activation calls the SAME handler the
corresponding key dispatches (`_set_fullscreen`, the `n`/`p`/`c`/`Delete`/
`Ctrl+Z`/`i`/`v`/`t` handlers, `grid_open`, `grid_leave`, quit) — one
behavior, two entry points, R30 feedback included. Esc/click-elsewhere
dismisses via the popover's own grab; the app's key handler never sees the
menu's Esc.

**Startup hint (R44, rev 1.13):** after the window maps (the §7.1 startup
order), unless `--no-startup-hint`, the R30 overlay machinery shows `HINT_TEXT`
once for the 1 s (the same label/timeout path — an early keypress's R30
overlay replaces it, last wins); purely cosmetic.

**Grid header (R10, rev 1.13):** the selection-change path (the cursor
keys, the right-click retarget, `grid_reanchor`) and the tile-decode-arrival
path update the header while the grid shows: the title is the selected
tile's basename, the subtitle is `W×H · mtime · «dir»` from the tile
cache's recorded pre-scale dimensions (the `W×H` omitted until the
selected tile's decode reported them; no tiles → `no images · «dir»`); on
grid leave the ordinary displayed-image header path takes over again. The
**directory ladder** (the owner's rule, rev 1.13): the candidate forms come
from the pure `grid_dir_forms(path, home)` (§12.3 — the full path; the
`~/`-abbreviated form when the path lies under `$HOME`, expanduser
semantics; `.../` + the base name), and `grid_header_subtitle(forms, dims, ts, fit)`
(§12.3 — the pure ladder walk, `fit(s)` the injected width test,
unit-testable headlessly) walks the matrix: the data suffixes richest →
poorest form the outer walk, the directory forms best → worst the inner
one — the first `(data level, form)` combination that fits wins, so a
dropped timestamp or a dropped dimension can buy back a better path form
(the owner's refinement). The fit is measured — the subtitle string's natural width via
a Pango layout on the title widget's own font context
(`create_pango_layout`, ellipsize off) against the title widget's allocated
width (probe-verified: stable and content-independent at a given window
size — 315 px at a 900 px window whether the natural subtitle measures
362 px or 273 px), with an 8 px margin. *Implementation findings (rev
1.13, probed on the real window):* the header's center Bin allocates the
`Adw.WindowTitle` only its MINIMUM (~170 px at any window width,
content-independent — the title stays centred and stable), which would
force nearly every path to degrade — so `_grid_header_update` sets an
explicit **width request of half the header bar** (floored at 240 px)
before the ladder walks, making the allocation (and the budget) real;
the width comes from `get_width()` (`get_allocated_width` is deprecated
on this binding and warns, §13.2). The internal labels END-ellipsize
and that is not configurable (probed), so an overflowing form would lose
its informative tail — the app-side ladder is what keeps it. The ladder is
re-evaluated on grid entry, on window resize, and on every header update
(cheap — a few Pango measurements); the directory part is constant while
the grid shows, so the choice is stable per window size (no flapping).
Before the first allocation is known (the very first frame) the first form
is assumed and the next update corrects. **Startup (`--grid`, R40/D26):** `grid_active = True` and the
startup image pinned at process start; the image is decoded **before the
window maps** (the ordinary §7.1 box), the ordinary `fit_window` result on
its probed dimensions (§12.3) is applied as the **pre-map default size**
(the early-fit path — the same `set_default_size`-before-presentation
mechanism as the R24 early fit; `fitted = True`), and the grid lays out for
that canvas with the selection on the pinned image's tile (the uniform
entry rule, §5.14). Empty directory (or a failed startup decode): no pre-load, the D11
default size, the grid armed and unpinned (the waiting message — the
fourth R16 exception); the ordinary R24 fit pass fires on the first
displayed load as usual. `--grid --cycle` is rejected in §4.2 (exit 2).

### 12.10 Target resolution, launch context, desktop install (rev 0.8; §4.6–§4.7, R20–R22)

```
resolve_target(raw, gui_ctx):
    if raw is not None:
        p = abspath(uri_to_path(raw))            # %U arrives as file:// URIs
        if not exists(p): raise NoTargetError    # exit 3
        if isdir(p):            return ("dir",  p)
        if image_file(p, DEFAULT_EXTS): return ("file", p)     # R21; default set only
        raise UsageError                           # exit 2
    if gui_ctx: return ("none", None)             # R22 idle state
    return ("dir", abspath("."))                   # terminal fallback (D2 rev 1)

is_gui_context(): DESKTOP_STARTUP_ID set  OR  /dev/tty not openable
```

- **Mode propagation:** `main` stores `args.mode` and `args.target_abs`; the window
  interprets them:
  - `dir` — as before (watcher on the target directory, exts from `--extensions`).
  - `file` (R21, rev 1.7.4) — watcher on the *containing* directory; the candidate
    set is the directory's full candidate list **plus the target file** (its own
    extension bypasses `--extensions`, §5.1); the view **starts in manual mode**:
    `pinned_path` = the target file, with an **immediate** first load (no settle
    wait — not through the settle-gated pin branch of `on_rescan`). The existing
    R14 recheck machinery is reused as-is: deletion of the file (or of its
    directory) lands in the image-gone state (pin persists, R23); recreation
    (after it settles) restores the display.
  - `none` (R22) — no watcher, no decoder, no pump; label = `IDLE_TEXT` (wrapped, max
    60 chars), subtitle `no file`.
- **Preview PiP (R38, rev 1.11):** in preview mode the rescan partitions the
  candidates (`partition_previews`, §12.3) and drives the second display slot
  (§12.5); the file target is exempt from the partition's preview side (a
  preview-named target file stays main-displayable, P8) and is dropped from the
  PiP list.
- **File-target settle (rev 1.7.4):** the first display is immediate (above);
  subsequent in-place updates of the pinned file are settle-gated as usual
  (R4/R6 — the file must be static for the window before it reloads).
- **`--print` (R12):** `dir` → `newest_for_report(scan_candidates(...))` (absolute path or
  `none`); `file` → the file's absolute path. Point-in-time; no settle; no GTK.
- **Desktop install (R20):** `_desktop_paths()` resolves
  `XDG_DATA_HOME/applications/com.lemonade.riview.desktop` and
  `XDG_DATA_HOME/icons/hicolor/scalable/apps/com.lemonade.riview.svg` (default
  `XDG_DATA_HOME` = `~/.local/share`, `os.path.expanduser`); install `makedirs(exist_ok=True)`
  + writes the `DESKTOP_ENTRY` template (`Exec=os.path.realpath(__file__) + " %U"`,
  `Icon=com.lemonade.riview`, `MimeType=inode/directory;image/png;image/jpeg;image/webp;
  image/gif;image/tiff;image/bmp;`, `Terminal=false`, `Categories=Utility;Viewer;Graphics;`)
  + `ICON_SVG`; both idempotent overwrites. Uninstall removes both (`FileNotFoundError`
  tolerated; a note on stderr when nothing was removed); exit 0 either way.
- **Window icon (R20):** `set_icon_name("com.lemonade.riview")` when the icon file exists
  at the installed path, else `image-x-generic`.

### 12.11 Prompt extraction (R33, rev 1.8)

```
extract_prompt(path, bound=8 MiB) -> str | None:
    data = read(path, first `bound` bytes)         # OSError -> None
    if PNG (magic \x89PNG):
        walk the chunks after the 8-byte signature
        (4-byte BE length + 4cc + body + CRC); payload layouts (rev-1.11:
        the iTXt layout is per the PNG spec — the pre-1.11 parser read
        the translated keyword as the chunk key and missed the new
        stable-diffusion.cpp files entirely):
            tEXt: key \0 value
            zTXt: key \0 compression-method byte + zlib stream
            iTXt: key \0 compression-flag (1 B) + compression-method (1 B)
                  + language tag \0 + translated keyword \0 + text
                  (zlib-decompress the text when flag = 1, method = 0)
        dgl_value = None
        for each text chunk, in file order:
            if key in {parameters, prompt, Prompt, Comment}:
                return split_parameters(decode-utf8-replace(value))
                                               # first match wins (unchanged)
            if key == "dgl" and dgl_value is None:
                dgl_value = value              # remember the first dgl chunk
        return dgl_prompt(dgl_value)           # the fallback source; None
                                               # when there was no dgl chunk
    if JPEG (\xff\xd8):    payload = the APP1 "Exif\0\0" segment
    if WebP (RIFF/WEBP):   payload = the "EXIF" chunk
        return tiff_usercomment(payload)            # tag 0x9286, CIPA ASCII
                                                    # or Unicode, padding
                                                    # stripped; None if absent
    return None                                     # unknown format

split_parameters(value) -> str:
    # stable-diffusion.cpp / SD.Next convention: the prompt first, then
    # metadata line(s) beginning with one of the keys below
    for i, line in enumerate(value.split("\n")):
        if line.strip() starts with one of
           ("Steps:", "CFG scale:", "Sampler:", "Seed:", "Size:"):
            return value[:i].rstrip()
    return value.rstrip("\n")

dgl_prompt(value) -> str | None:
    # the `dgl` generation-script chunk (new stable-diffusion.cpp): the
    # `var { … }` block's prompt assignment — the first line whose
    # stripped form starts with `prompt = "`; the value is the text
    # between the first and the last `"` of that line (`\"` and `\\`
    # unescaped, trailing whitespace rstrip'd; a line with fewer than
    # two `"` → not found). `negative_prompt = "…"` does not match (it
    # starts with `negative_`); the `fn` bodies reference `prompt`
    # without `= "`. No matching line → None.

extract_info(path) -> str | None:          # rev 1.13 (the owner's secret
    # bonus: the EXTENDED information for Shift+i / Ctrl+Shift+C) — the
    # same walk as extract_prompt, UNCUT:
    #   the winning source-key chunk's WHOLE value (the A1111 text is
    #   the prompt followed by the generator's parameter lines —
    #   split_parameters cuts them for the plain prompt; the extended
    #   view is the text as the generator wrote it),
    #   else dgl_info(dgl_value),
    #   else the EXIF UserComment as-is (the two views coincide when
    #   the format carries nothing beyond the prompt).

dgl_info(value) -> str | None:             # rev 1.13: the `dgl` var
    # block's ASSIGNMENT lines — everything between the `var {` line
    # and its closing `}`, one stripped `name = value` line per line;
    # comment lines (`#`) and the `fn` bodies are EXCLUDED (the owner's
    # ruling: no `fn` block). The assignments include `negative_prompt`
    # and every sampler parameter — the lossless script's parameter
    # surface. No assignments (or no var block) → None.
```

**Source precedence (rev-1.11):** the source-key chunks keep the unchanged
first-match-wins rule in file order; the `dgl` chunk is the **fallback** —
consulted only when no chunk with a source key exists. Rationale: the
A1111-style `parameters` path is the battle-tested, interoperable one (the
`split_parameters` split at the metadata line is what A1111-family tools
expect), while the `dgl` script format is young (`# version: 0.0.0`) — it
is the safety net for a future sd-cpp that drops `parameters`. In today's
new-format files both chunks are present and carry the same prompt;
`parameters` answers.

The source set in §5.10 remains the **change point** as other generators
are used (e.g. ComfyUI's JSON `prompt` chunk, A1111 variants) — the
`split_parameters` split keys, the chunk/key set, and the `dgl` rule are
the knobs. **Rev 1.14:** the chunk WALKER `_png_text_chunks` gained a
correctness fix — the degenerate-iTXt branch's `continue` skipped the
offset advance and looped forever on any malformed iTXt chunk (no
flag/method bytes after the key); extraction runs in main-thread idle
callbacks, so the hang would have frozen the GUI (the fix found by the
rev-1.14 matrix tests; regression-tested via `extract_prompt` too —
§12.12).

### 12.12 Matrix navigation (R45–R51, rev 1.14)

- **Data.** Two structures: (1) the **per-version extraction cache** — a dict
  `(path, mtime_ns, size) -> (prompt, model) | None` (`None` = metadata-less, cached,
  so a foreign file is never re-read); (2) the **matrix** — two axis lists (prompts,
  models; first-appearance order) and `cells: {(prompt, model): [path, …]}` (mtime
  order), rebuilt from the cache. The displayed image's cell and within-cell index are
  looked up from its path.
- **Extraction.** `extract_cell(path)` reads the first `MATRIX_READ_BOUND` bytes and
  walks the PNG chunk list with the EXISTING `_png_text_chunks` machinery (§12.11);
  the winning source-key chunk (the §5.10 first-match order) yields the prompt via the
  existing `split_parameters` cut and the model via a `Model:\s*([^,\r\n]+)` search
  over the parameter line; without a source-key chunk the `dgl` var block yields
  `prompt = "…"` and the basename of `model_path = "…"`. A JPEG/WebP `UserComment`
  carries a prompt but no model → not a member. Unreadable/truncated heads yield
  `None` **silently** — foreign files are a normal case, not an error (no stderr
  noise; contrast the info overlay's decode-failure line, R15).
- **The idle primer.** One GLib idle source drives the extraction slices — the plain
  `GLib.idle_add(self._matrix_slice)` form (whose default priority IS
  `PRIORITY_DEFAULT_IDLE`, below paint/input; the two-arg (priority, function) form
  raises on this PyGObject — the §13.2 convention family), armed when a directory
  context opens and re-armed whenever the
  candidate set changes; each invocation extracts up to `MATRIX_IDLE_SLICE` uncached
  versions, then yields. Completion rebuilds the matrix from the cache, dismisses the
  indexing line, and fires a queued jump if one is pending. A rescan enqueues only
  uncached/changed versions — the steady-state live tick enqueues nothing.
  **`RIVIEW_MATRIX_DELAY`** (the owner's testing aid, rev 1.15): an artificial
  per-file extraction delay in MILLISECONDS — the driver switches to a timeout that
  paces ONE file per tick (the UI stays responsive; a sleep in the idle callback
  would freeze the main thread), so the indexing line and the queued-jump contract
  are observable on a fast machine. 0/unset = the normal idle-paced pass; the parse
  is lenient (garbage = 0).
- **Rebuild policy.** Axes/cells are recomputed from the cache when (a) the pass
  completes and (b) a rescan changed the member set while ready — a full rebuild is
  O(N) dict work with zero I/O; incremental surgery would be faster in theory and
  more bug surface in practice; simplicity wins.
- **Movement & feedback.** `matrix_step` (pure, unit-tested) resolves the move — the
  three axes (`model`/`prompt`/`batch`; `b`/`B` is the `batch` axis, clamped within
  the cell); the GUI layer loads the target through the ordinary dual-buffer path
  (§12.5), shows the coordinate overlay for axis moves and nothing for batch steps;
  axis-end no-ops are silent, a non-member answers
  `no other models/prompts`. The queue is one piece of state: `(axis, step)` or
  nothing — set by matrix keys (including `b`/`B`) while indexing (raising the
  persistent
  `please wait, indexing in progress` overlay in the R30 slot), cleared by any other
  keypress/pointer interaction (cancel-then-perform — only the overlay is removed, the
  line stays), applied at completion against the then-current snapshot.
- **The indexing line.** A dedicated persistent label in the bottom-RIGHT corner (own
  spot — the PiP is top-right; transient R30 overlays never share it), text per R49,
  updated at most every `MATRIX_INDICATE_MS` from the primer's counters; visible while
  a pass runs; gone only at completion — queue state lives in the separate
  `please wait` overlay, never in the line.
- **Determinism hooks for the headless tests.** The idle loop is driven by calling
  the slice function directly (no GLib loop needed); the queue/complete transitions
  are pure state changes; the line's text is a pure function of
  `(extracted, total, queued)`.
- **Interaction with existing machinery.** Matrix keys reuse the R27 cycle-exit-first
  pattern; grid view swallows them before dispatch; `--print` never builds a matrix;
  the idle state has no directory; image-gone has no cell (no-ops); a deletion prunes
  the file version through the rescan (§6.2); the extraction shares §12.11's parsers —
  one code path, two read bounds.

### 12.13 Grid view — the lattice (R52–R59, rev 1.15)

- **Geometry.** The lattice derives from the READY matrix (`MatrixState`, §12.12):
  columns = models, rows = prompts (transposed by `x` — a boolean flip of the axis
  mapping, session-persistent beside the tile size); column *k*'s x = k × (tile +
  gap), row *j*'s y likewise — NO centring (the thumbnail view's horizontal padding
  rule does not apply); the content bounds = (columns × pitch, rows × pitch) and the
  two-axis pixel offset clamps to them. A live rescan re-derives the lattice from the
  matrix; the axes append, so no existing cell moves. The empty cell is a box drawn
  with `GRID_EMPTY_COLOR` and a dashed `GRID_EMPTY_OUTLINE` (explicit CSS, the
  `riview-grid` family); the still-loading placeholder keeps `GRID_PENDING_COLOR`.
- **Cells & the shown-state map.** Each cell renders ONE image — the cell's SHOWN
  version: the per-cell session map `{(prompt, model): version | FOLLOW}` (FOLLOW =
  the newest member; the map persists across leave/re-enter within the session and
  is RESET per the re-entry rule at entry: entry cell pinned to the entry image
  when a member, everything else → FOLLOW). `b`/`B` write the pinned version;
  `n` clears the selected cell's entry (→ FOLLOW); `Shift+N` clears all. The badge
  is a small circular overlay label with the member count (≥ 2 only), `GRID_BADGE_COLOR`.
- **Decode demand.** One decode per VISIBLE cell (the shown version only — a stack's
  hidden images decode when shown, i.e. when cycled into the top or opened); the
  thumbnail view's on-demand machinery, backlog bound and session tile cache are
  reused unchanged (a matrix-grid tile at the same size IS the same cache entry).
- **Navigation.** Pure helpers: `lattice_move(geom, sel, axis, step)` (cell-by-cell,
  clamped), `lattice_skip_member(geom, sel, axis, step)` (the Shift+cursor rule),
  `lattice_row_ends(geom, sel)` and the corners — all transposable via the geom's
  axis mapping; the scroll follows the thumbnail view's minimal-un-clip rule. The
  header sources from the selection (R10 pattern; an empty selected cell shows the
  coordinate line as the title).
- **The `i` overlay.** The R33 overlay machinery measured against the lattice
  label's own 1.6 em styling: word-wrap at ~60 % canvas width (narrowing to its
  content via `set_max_width_chars`), elision beyond ~40 % height; content = the
  coordinate line + the model name + the row's prompt text; hidden on entry,
  restored per P6; re-applied on every refresh while visible (the update-on-swap
  pattern).
- **Determinism hooks.** The lattice geometry, the shown-state map transitions and
  the navigation helpers are pure and unit-driven; the queued entry reuses the R50
  queue state (the same cancel-then-perform hook covers it).
- **The grid slideshow (R60/R61, rev 1.16).** The visual cycle positions live in
  a map `{cell: index}` DISJOINT from the shown-state — the render picks the cycle
  image when the map holds the cell AND the slideshow is on AND the cell is not
  selected... rather: the map is keyed per cell with the LAST-TOUCH time; the sweep
  (one shared `CYCLE_CHECK_MS` timer, the §5.7 precedent) advances due cells
  to the next mtime-list entry (wrapping) and re-rolls the interval at
  uniform(`MIN_S`, `MAX_S`) — the rev-1.16.1 TWO-PHASE timing: a cell with ≥ 2
  images is always ARMED while the slideshow is on; at arm time (grid entry, a
  touch on the cell, or `c` turning the switch on) the due time rolls ONCE —
  touch + `GRACE_S` + uniform(`MIN_S`, `MAX_S`) (the first visible change after
  a touch lands 10–15 s out); the SUBSEQUENT changes run at the previous change
  + uniform(MIN, MAX) (5–10 s apart). The armed entry stores NO index — the tile
  keeps rendering its state image (the live follow-newest renewal preserved);
  the index resolves from the state image at the moment of firing. A touch
  (arrival, `b`/`B`, `i`, right-click, `n`) clears the cell's cycle entry (the
  state image shows) and re-arms with a fresh roll; the session-persisted master
  switch (`_lattice_slideshow`) gates the sweep entirely. The render consults
  the cycle map; the shown-state and `Enter` are untouched (the purity). New
  images join the rotation at the end (the mtime list's order). The decode
  demand covers the displayed image and the rotation's next (the one-image
  lookahead — the rev-1.16 grey-flash fix).
- **The arrangement (R64, rev 1.17).** The lattice mapping generalizes: the
  arrangement is one scalar (the stack dimension ∈ {image index, model,
  prompt}) beside the transpose boolean; `lattice_axes`/`lattice_pos`/
  `lattice_cell_at` derive from it, and a cell's member list is derived per
  arrangement (stack = image: the `(prompt, model)` list as today; stack =
  model: the k-th image of each model's list for P, in axis order, skipping
  nothing — a missing k-th image is simply not a member; stack = prompt
  symmetrically) — the layout extents take the max list length. The
  selection becomes the `(prompt, model, k)` triple (entry/leave and the
  arrangement switch map through it; an empty-cell selection keeps the
  visual position). A switch resets the touch map, the
  cycle map and re-centres the selection (the `x` path); the shown-
  state map REMAPS (every pin follows its image's triple; the
  selected cell's pin applied last) and an engaged hold CARRIES (the
  held coordinate re-anchored from the anchor image's triple).
- **The hold (R65, rev 1.17).** One session-transient scalar beside the
  arrangement: the held AXIS INDEX (`None` = not held). The render picks,
  per cell, the held coordinate's member or the empty slot while held — a
  layer BETWEEN the shown-state and the slideshow (the sweep is gated off
  while held; `c`/`space` clears the index and restarts the sweep).
  `Enter`/`g`/the click open the RENDERED image (the held one while held —
  the R61 amendment). `b`/`B` while held: release + the ordinary step from
  the SHOWN path (landing pinned) — the step anchors on what is displayed,
  not on the underlying state. `Shift+N`/`n` clear the index (and do their
  R55 work); grid teardown clears it, and `d` CARRIES an engaged hold
  (the held coordinate re-anchors from the selected cell's shown
  image's triple — the plane rotation). Arrivals re-render naturally
  (the plane fills in when a member lands at the held coordinate); the
  badge and the decode demand are unchanged (the demand covers what is
  displayed, held or not).
- **The toast (R66, rev 1.17, amended).** One label in the overlay
  stack (the `riview-feedback` family, top-center, valign START, the
  margin set at show time — the R30 pattern mirrored) + one 3 s
  one-shot timer (`GRID_TOAST_MS`); `_lattice_toast_pos` is the ONE
  toast — the coordinate line via the shared `_lattice_coord_parts`
  builder with the `i` overlay and the header's empty-cell line (the
  organization order lives in exactly one place); the stack part on a
  HOLE is the CARRIED selection stack position (`_lattice_sel_k`, the
  last-shown coordinate, tracked in the refresh — the R47 precedent);
  fired after
  `d`/`x`, on entry, on selection changes/`b`/`B`/`s`/`S`; skipped
  with an empty matrix.
- **Sticky axis coordinates (R54 amendment, rev 1.17).** `MatrixState` keeps
  the two axis lists EXTEND-ONLY across rebuilds (a rebuild merges newly
  appeared values at the end; emptied coordinates stay, their cells simply
  absent-keyed = empty). The prune (axes recomputed from the surviving
  members) runs at grid (re-)entry — and implicitly at a new directory
  context. The held index, the triple and the coordinate overlay all read
  positions from these lists, so a mid-session deletion can never reshuffle
  anything the user is looking at.

## 13. Environment (verified on this machine, 2026-02)

### 13.1 Facts

| Item | Value |
|------|-------|
| OS | Pop!_OS 24.04 LTS (`PRETTY_NAME="Pop!_OS 24.04 LTS"`) |
| Desktop | COSMIC (`cosmic-comp`, `cosmic-panel`, … running); X session at `DISPLAY=:1` |
| Python | 3.12.3 |
| PyGObject | 3.48.2 (`python3-gi`, `python3-gi-cairo`) |
| GTK | 4.14.5 (`gir1.2-gtk-4.0`, `libgtk-4-1`) |
| libadwaita | 1.5.0 (`gir1.2-adw-1`, `libadwaita-1-0`) |
| GLib | 2.80.0 |
| GdkPixbuf | 2.42.10; loaders present: png, jpeg, webp, gif, tiff, bmp, avif, ico, pnm, qtif, svg (rsvg), tga, xbm, xpm, ani, icns |
| librsvg | 2.58.0 (SVG loader backend) |
| Name collision | none — no `riview` binary in `$PATH`, no dpkg package named `riview` |

### 13.2 API quirks verified during planning

- **`Gtk.FlowBox` and `Gtk.ScrolledWindow` exist in the installed typelib**
  (verified for the rev-1.12 grid view, R39 — and then NOT used: the
  probe measurements found the minimum propagation and the FlowBoxChild
  theme padding, §12.7): `Gtk.FlowBox` (with
  `max_children_per_line`, `min_children_per_line`, homogeneous cell sizing),
  `Gtk.FlowBoxChild`, and `Gtk.ScrolledWindow` (`set_policy`) are all
  available — the grid view uses the plain widget path, no custom painting
  (the R38 lesson: prove the mechanism, don't improvise).
- `Gio.File` monitor API is `monitor()` / `monitor_directory()` (there is no
  `create_monitor` in the Python binding).
- The content-fit enum is `Gtk.ContentFit` (not `Gtk.Picture.ContentFit`);
  `Gtk.Picture.set_content_fit` exists.
- **`Gtk.Picture.set_pixbuf` and `set_keep_aspect_ratio` are deprecated** (GTK ≥ 4.10;
  PyGObject emits `DeprecationWarning` at the call site). Use `set_paintable` instead:
  `GdkPixbuf.Pixbuf` itself is **not** a `Gdk.Paintable` (verified), so wrap it with
  `Gdk.Texture.new_for_pixbuf(pixbuf)` — `Gdk.Texture` implements `Gdk.Paintable`
  (verified; works headless too).
- `GLib.spawn_threaded`, `GLib.spawn_main_context`, `MainContext.invoke`,
  `Gio.Application.idle_add` are **not** exposed by PyGObject 3.48.2 → D8's
  `threading` + `queue` + pump bridge.
- `GdkPixbuf.Pixbuf.new_from_file_at_scale`, `Gio.FileMonitorFlags`,
  `Adw.Application(ApplicationWindow, HeaderBar, WindowTitle)`,
  `Gtk.Widget.get_scale_factor`, `Gtk.Window.fullscreen` all verified present.
- **`GInotifyFileMonitor` exposes no `"cancelled"` signal** (verified: connecting to it
  raises `TypeError: unknown signal name`) — directory-removal recovery therefore uses the
  periodic recheck timer instead (§12.6).
- inotify watches are per directory instance; a deleted+recreated directory can carry a
  *reused* inode number, so inode-number comparison alone cannot detect the recreation —
  the recheck timer re-creates the monitor unconditionally (§12.6).
- PyGObject 3.48.2 exposes **no** `Gtk.Window.is_fullscreened()` / `get_fullscreened()`
  (the `fullscreened` *property* exists) and **no** `Gdk.ModifierType.IS_*` masks —
  full-screen state is tracked in a window flag, and shortcut modifier checks use the
  plain masks (§12.9).
- The installed `Gtk` typelib is **missing `Gtk.GestureMultiPress` and
  `Gtk.EventControllerPointer`** (verified by symbol scan) even though both exist in GTK 4 —
  double-click is therefore detected manually via `Gtk.GestureClick` + a 0.4 s press
  window (§12.9). `Gtk.GestureDrop` is also missing — drag-and-drop is a non-goal (§10).
- **GObject subclassing inside `_gui_classes()` (rev 1.11):** a GType
  registers its `__gtype_name__` once per process — `_gui_classes()` runs
  more than once (every GUI-dependent test class calls it), so an
  explicit name raises `could not create new GType` on the second call;
  omit the name and PyGObject auto-generates unique ones (`…-v2`, `-v3`,
  …). Implementing the `Gdk.Paintable` interface (vfunc dispatch of
  `do_get_intrinsic_width`/`do_snapshot`) works headless — but the
  wrapper built on it rendered nothing on screen (§12.7, rev 1.11) and
  was retired.
- **This PyGObject's calling conventions deviate from the C docs in both
  directions (1.8.1 / 1.8.3):** `unix_signal_add` closures are invoked
  with **zero arguments** (not the C-doc signal number — §12.9), and
  `add_tick_callback` (frame-clock) callbacks are invoked with a
  **non-standard argument count** — `TypeError: takes 2 positional
  arguments but 3 were given` for a `(self, frameclock)` signature
  (found while verifying 1.8.3). The zero-argument `GLib.timeout_add`
  convention is consistent throughout this program by contrast (cycle
  tick, R30 timer, deferred reposition, recheck) — periodic observation
  uses that, not the frame clock (§12.7).
- **Launch-context probe (R22):** `os.open("/dev/tty")` succeeds iff the process has a
  controlling terminal (verified headless and in terminals). `DESKTOP_STARTUP_ID` is the
  startup-notification launch-id set per launch by conforming launchers (GNOME/COSMIC shell
  integrations); its presence is sufficient for GUI context but its absence is *not* proof
  of a terminal.
- `Gdk.Display.get_monitor_at_surface(window)` (installed typelib 4.14.5) returns the
  monitor a window is currently on — the R24 fit budget/cap and `r` are measured on
  it. **Caveat:** this system's PyGObject binding (3.48.2) does **not** expose
  `Gdk.Display.get_primary_monitor()` / `get_monitor(n)` (deprecated in GTK 4.14,
  hidden by PyGObject), and the GTK 4 gir has no `Gdk.Monitor.get_width()` /
  `get_height()` at all (GTK3-era API) — so `riview` ≤ 1.1.0's `_init_size()`
  silently degraded to the 1280×960 fallback on every GTK 4 machine. Monitor
  pixel size therefore comes from `get_geometry()` (the monitor's rectangle in
  the display's coordinate space, logical px). Window resizing (§12.7):
  `resize()` where exposed (GTK < 4.14), else `set_default_size()` **before
  presentation only** — verified no-op on a mapped window on this binding /
  Wayland-COSMIC — else, post-map and grow-only, a `set_size_request()`
  minimum released on the next settle (shrink is compositor-mediated on
  Wayland; GTK 4.14 deprecated `gtk_window_resize()` for exactly this reason).
  Also deprecated in this GTK: `Gtk.Widget.get_allocated_height()` (use
  `get_height()`, 4.10) — PyGObject emits a `DeprecationWarning` for it, so
  the header height is read via `get_height()` first. Portable chains (§12.7):
  monitor `get_monitor_at_surface` → `get_primary_monitor` (if present) →
  `get_monitors()[0]`; monitor size `get_geometry` → `get_width` / `get_height`
  (if present); header height `get_height` → `get_allocated_height` (only when
  `get_height` is absent — calling the deprecated method even to probe a zero
  allocation emits a `DeprecationWarning`).
- **PyGObject GLib timeout contract:** `GLib.timeout_add(interval, fn)` invokes
  `fn()` with **no arguments** — the C `g_source_func(source, user_data)`
  signature does not apply to Python callbacks. A mismatched signature raises
  `TypeError` on every tick, and the post-map fit's clamp release (§12.7) then
  never runs — the `set_size_request` minimum stays in place and the window is
  **permanently unshrinkable by hand** (observed on COSMIC, GTK 4.14.5). The
  release is regression-tested with a real `GLib.MainLoop` spin (§11 case 8h).
- **Post-map grow requires a verified current size (`RESIZE_TOL`, 8 px).**
  The current window size is queried via `get_width()` / `get_height()`
  (GTK ≥ 4.10), falling back to `get_allocated_width` / `get_allocated_height`
  (only when `get_width` is absent — on the installed binding the allocated
  pair is deprecated and warns), then `gtk_window_get_size()` — **observed
  reporting 0×0 on a mapped window** (Wayland/COSMIC, GTK 4.14.5 /
  PyGObject 3.48.2), so it is a last resort only. The post-map fit grow is
  issued only when the current size is verified smaller than the target by
  more than the tolerance on at least one axis; when the size is
  unverifiable (0×0) the grow is skipped. Reason: on COSMIC a min-size
  change — **including the later clamp release** — can make the compositor
  re-apply the window's **remembered size**. Observed: the fit pass saw a
  0×0 current size and issued a blind `set_size_request(1455, 1502)` even
  though the window was already 1455×1502 (early fit); the window snapped
  to a smaller non-ratio size exactly when the release
  (`set_size_request(-1, -1)`) ran. With the verified-size rule the fit
  pass is a no-op in the common case (early fit already sized the window),
  so no min-size change ever happens.
- **`RIVIEW_DEBUG=1`:** traces the fit/resize decisions to stderr (early fit,
  fit pass, `r`, each `_resize_window` branch, clamp release) and logs every
  window size change with a timestamp (`SIZE t+…s: old -> new`, 100 ms poll)
  — the diagnostic for compositor-side resize interference: with the
  verified-size rule the fit pass is a no-op in the common case, so any
  logged size change after presentation is not caused by riview's resize
  code. Silent by default.
- **COSMIC window-size clamping (upstream bug, D15):** the COSMIC
  compositor reconfigures mapped windows larger than a certain size — there
  are upstream bug reports, and the behavior is **not** related to the
  window's position on screen (observed on Pop!_OS 24.04 / COSMIC: a
  1455×1502 `ratio`-fit window was reconfigured to 1455×1230 within ~200 ms
  of mapping, and every grow past the limit was clamped back; a 512×559
  `exact`-fit window was unaffected). riview cannot prevent the reconfigure
  from the client side; the workaround (D15) caps the `ratio` fit box at
  1600×1200 logical px so the fitted window stays below the clamping
  threshold. The `SIZE` watch (§13.2, `RIVIEW_DEBUG=1`) and the late check
  after a reached grow log any reconfigure, so a future COSMIC fix can be
  detected and the cap raised or deleted.

### 13.3 Runtime requirements

- GUI mode: a graphical session (COSMIC, or any X11/Wayland session with GTK 4 available).
- `--print` mode (formerly `--newest`, rev 0.8) and the desktop flags
  (`--install-desktop`/`--uninstall-desktop`): no display needed. `--print` must not call
  `Gtk.init` at all, and must not even import the `Gtk`/`GdkPixbuf` typelibs (lazy import,
  §12.3) — verified on this
  machine that merely importing `Gtk` (without `Gtk.init`) still prints
  `Authorization required, but no authorization protocol specified` to stderr in a session
  without X authority, which would pollute `--print`'s one-line stdout contract. Importing
  `GdkPixbuf` without a display is clean.
- The implementation must not require network access, root, or any package not listed in §13.1.

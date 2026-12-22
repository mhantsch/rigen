# rigen — Rapid Image GENeration — Software Specification

**Status:** rev 1.7 implemented (software `rigen` 1.7.0)
**Workspace:** `/home/max/src/sdcpp-setup-lemonade/`
**Target backend:** local [Lemonade](https://lemonade-server.ai) service (`lemond`)

## Revision history

**Version agreement (from rev 1.0):** the spec and the software share a version scale —
spec rev 1.0 ↔ `rigen` 1.0.0, and from here on 1.1 ↔ 1.1.0, 2.0 ↔ 2.0.0. Every behavior
change bumps both together; the major numbers always agree. Prose-only document edits
do not force a rev bump — they append to the current rev's history entry.

| Rev | Change |
|-----|--------|
| 0.1 | Initial draft. |
| 0.2 | Added `--start S` — resume an interrupted stdin run from prompt index S: new requirement R12, CLI argument (§4.1), validation rules (§4.2), behaviour in §4.4, index semantics with skipped prompts (§5.2), exit-code note (§8), examples (§9), non-goals (§10), verification case 12 (§11). |
| 0.3 | Documented the `--verbose` flag (present in the implementation but previously undocumented): §4.1, §11. |
| 0.4 | Progress lines now carry an integer percentage — `[x/y (z%)]` — in addition to the image counters: R9, §11. |
| 0.5 | Progress lines also carry a remaining-time estimate — `[x/y (z%) HH:MM:SS remaining]` — once at least one image has been generated; omitted before that: R9, §11. |
| 1.0 | **First release.** Spec ratified at 1.0 with software version `rigen` 1.0.0; the version-agreement policy above adopted. No behaviour changes in this rev. |
| 1.1 | Seed policy (R13): the request body now **always** carries a `seed`. `--seed N` (N ≥ 0) is sent as `N`; `--seed` omitted ⇒ `rigen` generates a random non‑negative seed; `--seed N` (N < 0) is sent verbatim so the backend's own randomiser applies. Fixes the sd‑cpp/lemond no‑seed case, where the backend's fixed default seed produced byte‑identical images across runs: R13, §4.1, §6.2, §11 (case 16). Software at `rigen` 1.1.0. |
| 1.2 | Graceful Ctrl+C handling (R14): the first interrupt during generation waits for the in‑flight request to complete and saves its images, then exits (code **130**); a second interrupt aborts immediately (code **130**, in‑flight response discarded). New §4.5, exit‑code row in §8 (130 was previously undocumented), §11 cases 17–18. Software at `rigen` 1.2.0. |
| 1.3 | Exact‑size output (R15): new `--exact` flag (requires `--size WxH`) — each returned image is **center‑cropped** to exactly WxH when the backend returned something larger; when the backend returned an image too small on either edge, a warning is printed and the image is saved as‑is. A cropped re‑encode carries the source's non‑pixel chunks (e.g. the sd‑cpp `parameters` text) through verbatim. The request body is unchanged: `size` is sent exactly as the user specified it. New §5.4, §4.1/§4.2 `--exact`, §6.2 note, §9 example, §11 cases 19–20. Software at `rigen` 1.3.0. |
| 1.4 | Direct mode (R16–R18): new opt-in `--direct-sd` stop-gap — `rigen` starts the already-installed `sd-server` (the stable-diffusion.cpp server from lemond's backend cache) itself, resolves models read-only from lemond's model records (`GET /api/v1/models` — covering lemonade-supplied models such as `SD-Turbo`, `SDXL-Base-1.0`, `SD-1.5` as well as user-installed ones), and generates via the sd-cpp SDAPI (`POST /sdapi/v1/txt2img`) with A1111-style progress polling, so per-image sampling progress (R17) and, with `--preview`, a live preview file in `--out` (R18) work on today's installed software. Default lemond mode is unchanged. New §4.6, §6 retitle + §6.6–6.10, §4.1/§4.2 options, §7.3 note, §8 note, §9 examples, §10, §11 cases 21–27. `--list` now enumerates via the same models API (`GET {base-url}/api/v1/models?show_all=false`, §7.2) instead of parsing the `lemonade list` CLI table — `--lemonade-cmd` is removed (the CLI itself queries that API over HTTP). Preview writes are throttled to riview's settle window (§6.10). Software at `rigen` 1.4.0 — **implemented**. **Patch 1.4.1:** preview writes are also **skipped when the frame is identical to the last written one** — no-op rewrites made `preview-1`/`preview-2` often identical and reset riview's settle clock needlessly (§6.10). Software at `rigen` 1.4.1. |
| 1.5 | The preview double buffer (introduced provisionally in rev 1.4 as a compatibility measure for riview builds without the live-mode hold) is **removed**: `--preview` writes a **single** `<out>/<first-image-name>.preview.jpg` again (R18, §6.10). Smooth display now relies on riview rev 1.9's live-mode hold (R35 there), which keeps the last decoded frame on canvas while each rewrite settles and across the end-of-run boundary. §6.10 rewritten; the end-of-run boundary caveat is gone (the hold covers it) and the "custom `--stable-ms`" note is re-derived for the 80 % settle window (threshold now 3.75 s). New: the direct-mode sampling line carries a **per-request ETA suffix** (`M:SS left`, `H:MM:SS` at or over an hour) — a linear extrapolation of the polled progress, re-derived at step advances with the countdown re-timed to glide continuously to the forecast next value (no jumps; brief upward ticks when the system slows) (§6.10, R17, D19, §11 case 28). Software at `rigen` 1.5.0. |
| 1.6 | **Interrupts keep the live view (R14, §4.5, §6.10):** the first Ctrl+C during a direct-mode request no longer silences the run. The progress poller is spawned in its **own session** (like the `sd-server` instance), so the terminal's group-wide SIGINT kills neither helper: after the `interrupt requested` message, the sampling-progress lines, the ETA suffix (R17/D19) and the `--preview` writes (R18) continue at their usual cadence until the in‑flight request settles; the graceful stop then proceeds exactly as before — poller stopped, final images saved, preview removed, `stopping after interrupt` line, exit 130, no further requests. The second Ctrl+C abort is unchanged: the cleanup stops the poller and the server immediately (the response is discarded). Before this rev the poller died on the first Ctrl+C (design §12.5 called its output best-effort), leaving the remainder of the generation silent and the preview frozen — unacceptable once the riview preview workflow (riview rev 1.11's PiP) made the live preview the point of `--preview`. **Multi-component sd-cpp models (R16, §6.7/§6.8 — added within this rev after live verification):** lemond's model records distinguish single-file checkpoints (a plain `checkpoint` — 7 models, e.g. SD-1.5) from role-mapped `checkpoints` records (`main` plus `text_encoder`/`t5xxl`/`vae` — 6 models, e.g. Z-Image-Turbo, whose bare diffusion file is useless alone). rigen now resolves every role like the singular checkpoint (absolute path or HF-cache spec) and starts sd-server the way lemond itself does — `--diffusion-model <main>` plus `text_encoder` → `--llm`, `t5xxl` → `--t5xxl`, `vae` → `--vae` — instead of the always-`-m` launch that made these models fail at startup (332 × `Conditioner model tensor … not in model metadata`, exit 1); plain records keep `-m`, and a `checkpoints` mapping with only `main` counts as single-file. No architecture flags are needed (sd-server detects the model family from the weights). Unknown roles or unresolvable component files fail that model in pre-flight (exit-4 semantics). Mapping and spawn verified live: `POST /v1/load` for Z-Image-Turbo and SD-1.5 with `/proc/<pid>/cmdline` captured, plus a standalone boot of the exact arg set. §4.5, R14, R16, §6.7, §6.8, §6.10, §7.3, §10, §11 cases 26 and 29; design D15/D16 amended, D20/D21 added. Software at `rigen` 1.6.0 — **implemented**. |
| 1.7 | **Per-model backend selection in direct mode (R16, §6.7/§6.8):** lemond can run an sd-cpp model on a per-model backend — its effective `sd-cpp_backend` recipe option (e.g. `vulkan` for the Z-Image BF16/FP8 models while the global default stays `rocm`). Direct mode previously always used the global `config.json` flavor and probed only the `build/bin` install layout, so it neither honored that choice nor could it find the flat-layout `vulkan`/`cpu` binaries at all. rigen now reads each resolved model's effective recipe options (`GET {base-url}/v1/models/<id>/options`, read-only — the same layered resolution lemond applies for a load, minus the request layer) and probes the model's flavor family first (`rocm` → `rocm`, `rocm-stable`; `vulkan`; `cpu`); unknown values (`auto`, `cuda`, `metal`, `system`, …) and an absent key or endpoint (HTTP 404 — older lemond) fall back to the global preference order. Both install layouts are probed per flavor: `…/sd-cpp/<flavor>/build/bin/sd-server` and the flat `…/sd-cpp/<flavor>/sd-server`. A model whose probe order finds no binary fails **that model** in pre-flight (exit-4 semantics — previously a global exit 5); the models-metadata query, transport-level options-query failures and a missing explicit `--sd-server` path remain fatal (exit 5). The chosen flavor and binary are reported on stderr per model. Only the flavor is consumed from the model record (`sdcpp_args`/`sd-cpp_device` are not read). The launch argv ends with `--sd-args` tokens: default empty for `rocm`/`cpu`, `--diffusion-fa --vae-tiling` for `vulkan` — replicating lemond's Vulkan launch policy by default (measured: fa timing-neutral; vae-tiling ≤ 5 % time for −20 % GTT peak at 1536², design §12.8); an explicit `--sd-args` (even empty) replaces the flavor default (§6.8). Test hooks: `RIGEN_LEMONADE_BIN_DIR` points the install-path constant at a fixture tree (§11 cases 30–33, D22); the global fallback flavor comes from the mock's system-info document, so no lemonade state is read from the filesystem. Also new: `--recipe` defaults to `sd-cpp` (the special value `all` disables the filter), matching direct-mode eligibility (§7.2, D24). §4.1, §4.2, §4.6, §6.6–6.8, §7.2, §7.3, §8, §10, §11 cases 6 and 30–33; design D16/D22/D23/D24, §12.1/§12.2/§12.3/§12.7/§12.8 amended. Software at `rigen` 1.7.0 — **implemented**. |

---

## 1. Purpose

`rigen` is a small, scriptable command‑line tool that generates raster images through the
local Lemonade image‑generation backend (`lemond`). It takes **one or more prompts** (a single
`--prompt`, or several newline‑separated prompts from stdin), **one or more model names**, and
**a count**, then produces `count` images for **each** requested model **and prompt**.

Its design goals, in order:

1. **Reliable** — correct integration with the Lemonade backend; clear, actionable failures.
2. **Scriptable** — every parameter is passed on the command line; output is predictable and
   machine‑readable.
3. **Simple** — a single dependency‑free program; no GUI, no config files.

`rigen` never loads a model itself. It is a thin, robust client over the Lemonade HTTP API.

Exception: in the opt-in **direct mode** (`--direct-sd`, §6.6) `rigen` additionally starts
and stops the already-installed `sd-server` process itself and talks to it directly, to
obtain per-image progress and previews that the current lemond image API does not expose.
Even there, model files are lemond's and the launch recipe is lemond's; `rigen` introduces
no configuration of its own.

A stdin-driven batch run can be long and may be interrupted at any point (program stopped,
machine rebooted, ...). Such a run can be **resumed**: `--start S` skips the first S prompts
of the list and processes the rest, with filenames identical to those of an uninterrupted run
(§4.4).

---

## 2. Glossary

| Term | Definition |
|------|------------|
| `lemond` | The Lemonade local inference HTTP service (systemd unit `lemond`). |
| **model** | A registered image‑generation model, referenced by its **display name** (e.g. `SD-1.5`, `AmazingRender‑XL‑v14`, `Qwen-Image-2.1-Turbo`). Display names come from `lemonade list`. |
| **count** | The number of images generated **per model**. |
| **backend** | The HTTP endpoint that performs generation (the running `lemond`). |
| **start index** (`--start`) | 0-based index of the first prompt to process; prompts with a lower index are read but ignored (§4.4). |
| **direct mode** | The opt-in `--direct-sd` mode (§6.6): `rigen` runs its own `sd-server` instance for the duration of the run instead of calling `lemond`. |
| `sd-server` | The stable-diffusion.cpp HTTP server binary that `lemond` manages under `/var/cache/lemonade/bin/sd-cpp/…`; in direct mode `rigen` starts it with the same flags and runtime environment lemond uses (§6.8). |
| **preview file** | In direct mode with `--preview`: `<out>/<first-image-name>.preview.jpg`, overwritten in place while the request is in flight and removed when the request settles (§6.10). |

---

## 3. Functional requirements

| ID | Requirement |
|----|-------------|
| R1 | Given a prompt, a list of ≥1 models, and a count *N*, generate *N* images with **each** model. |
| R2 | Deliver images to the backend over HTTP using the Lemonade image‑generation API. |
| R3 | Decode each base64 image returned by the backend and write a PNG file to the output directory. |
| R4 | Default output directory is the current working directory; `--out` overrides it. |
| R5 | Filenames are deterministic and safe (no shell‑injection, no path traversal) so scripts can reference them. |
| R6 | A single request may request *N* images as a batch (one HTTP call per model). |
| R7 | `--list` enumerates the available image models and exits. |
| R8 | `--dry-run` prints the planned requests and exits without contacting the backend. |
| R9 | Progress is reported to stderr, each line prefixed `[x/y (z%) HH:MM:SS remaining]` — x = current image, y = images in this run, z = integer percent (floored) — with the remaining-time estimate shown once at least one image has been generated and omitted before that; an optional machine‑readable JSON stream goes to stdout (`--json`). |
| R10 | Errors are reported with distinct exit codes and concise messages. |
| R11 | If the backend is unreachable, the program fails fast with a clear message and a non‑zero exit code. |
| R12 | An interrupted run can be resumed: `--start S` (S ≥ 0, default 0) ignores prompts with index < S and processes the rest; all indices keep their full-list positions so filenames are unchanged (§4.4, §5.2). |
| R13 | Seed policy: `--seed N` (N ≥ 0) is sent to the backend as `N`; `--seed` omitted ⇒ `rigen` generates a random non‑negative seed; `--seed N` (N < 0) is sent verbatim, letting the backend's own randomiser apply. The `seed` key is therefore **always present** in the request body (§6.2). |
| R14 | Interrupt handling (Ctrl+C): in generation mode, the first Ctrl+C requests a graceful stop — the in‑flight request is allowed to complete and all its images are saved, no further requests are started, and the run exits with code 130; in direct mode the sampling-progress reporting and the preview file keep updating until the request settles — the interrupt silences neither (§6.10). A second Ctrl+C aborts immediately with code 130, discarding the in‑flight response (in direct mode the cleanup also stops the poller and the server). (§4.5) |
| R15 | Exact‑size output: `--exact` (requires `--size WxH`) center‑crops each returned image to exactly WxH when the backend returned a larger, croppable image; when the backend returned an image too small on either edge, or in an uncroppable PNG flavor, a warning is printed and the image is saved as‑is. The request body is **not** modified — `size` is sent exactly as the user specified it (§5.4). |
| R16 | Direct mode (`--direct-sd`): instead of calling `lemond`, `rigen` starts the installed `sd-server` binary for each requested model, sends generation requests via the sd-cpp SDAPI, and stops the server at the end of the run (§6.6–6.9). Models are resolved read-only from lemond's model records (`GET {base-url}/api/v1/models`), covering both lemonade-supplied models (e.g. `SD-Turbo`, `SDXL-Base-1.0`, `SD-1.5`) and user-installed ones; models that are missing, not of recipe `sd-cpp`, not downloaded, or whose checkpoint(s) cannot be resolved count as that model failing (§7.3). Multi-component sd-cpp records (a `checkpoints` role mapping — e.g. `Z-Image-Turbo`) are supported: every role is resolved like the singular checkpoint and maps to its own sd-server launch flag (§6.8). Each model runs on the sd-server **flavor lemond selected for it** — the model's effective `sd-cpp_backend` recipe option, read via lemond's options API (§6.7/§6.8, rev 1.7) — falling back to the global preference when the value names no installed flavor. The launch argv ends with `--sd-args` tokens (default per resolved flavor, mirroring lemond's launch policy; §6.8). Exit codes are unchanged (§8). |
| R17 | In direct mode, while a generation request is in flight, sampling progress is reported on stderr as `sampling <step>/<steps> (<pct>%)` under the usual `[x/y (z%)]` prefix, derived from polling the A1111 progress endpoint of the running `sd-server` (§6.10); once the estimate is meaningful, the line carries an ETA suffix `M:SS left` (`H:MM:SS` at or over an hour) covering the remainder of the in-flight request — re-derived when the sampling step advances, with the countdown re-timed to glide continuously between steps (§6.10, D19). Suppressed by `--quiet` like all progress. |
| R18 | `--preview` (direct mode only): while a request is in flight, the latest sampling preview frames are written to **one preview file**, `<out>/<first-image-name>.preview.jpg`, at most once per 3 s (first frame immediately, and only when the frame differs from the last written one) — riview (rev 1.9 or newer) displays it once it has been quiet for its settle window (80 % of `--stable-ms`), and riview's live-mode hold keeps the last frame on canvas while each rewrite settles, so the display never regresses to older stable files or blanks; the file is removed when the request settles — after the final image is written, and also on failure/abort (§6.10). |

### 3.1 Non‑functional

- **No third‑party dependencies** — standard library only (see §9).
- **Language:** Python 3.10+ (stdlib: `argparse`, `urllib.request`, `base64`, `json`, `pathlib`, `shutil`, `subprocess`, `signal`).
- **Sequential** execution by default (models generated one after another) to keep peak GPU
  memory predictable. Concurrency is explicitly out of scope for v1.
- Deterministic and portable; no reliance on locale or terminal width.

---

## 4. Command‑line interface

All parameters are passed on the command line. `rigen` uses `argparse` (long options with a
single‑letter alias where natural).

### 4.1 Arguments

| Option | Type | Default | Description |
|--------|------|---------|-------------|
| `--prompt`, `-p` | string | see §4.3 | Text prompt. Optional when stdin mode is active (§4.3). (Prompt files are read via stdin, e.g. `cat prompt.txt \| rigen …`.) |
| `--start` | int | `0` | 0-based index of the first prompt to process; prompts with a lower index are ignored (§4.4). Applies to both `--prompt` and stdin mode; ignored by `--list`. |
| `--model`, `-m` | string (repeatable) | **(required, ≥1)** | Image-model display name(s). May be given multiple times. |
| `--fmt` | string | `{model}_{prompt}_{batch_idx}.{ext}` | Output filename pattern. Placeholders (see §5.2), incl. the reset‑scope indices `{model_idx}`, `{prompt_idx}`, `{batch_idx}`, `{image_idx}`; `{timestamp}` may take an optional `strftime` format (`{timestamp:%Y%m%d}`). If the pattern contains no `{ext}` and `--ext` is not empty, `.{ext}` is appended automatically. |
| `--count`, `-n` | int | `1` | Number of images generated **per model**. Must be ≥1. |
| `--out`, `-o` | path/dir | current dir (`.`) | Output directory. Created if it does not exist. |
| `--size`, `-s` | string | model default | Image size as `WIDTHxHEIGHT` (e.g. `1024x1024`). Omit to let the backend use the model's native size. Sent to the backend exactly as given, even with `--exact` (§5.4). |
| `--exact` | flag | off | After generation, center‑crop each returned image to exactly `--size WxH` if the backend returned something larger; if either edge is smaller, print a warning and save the image as‑is. The request itself is unchanged. Requires `--size` (§5.4). |
| `--steps` | int | model default | Sampling steps. |
| `--cfg` | float | model default | Classifier‑free guidance scale (aka `cfg_scale`). |
| `--seed` | int | random (generated by `rigen`) | RNG seed. **N ≥ 0**: sent as `N` — reproducible output. **Omitted**: `rigen` generates a random non‑negative seed, so repeated runs vary. **N < 0**: sent verbatim; the backend's own randomiser applies (lemond: a fresh random seed per request). |
| `--ext` | string | `png` | Output image extension (used only for the file suffix; the bytes are whatever the backend returns). An explicit empty value (`--ext ''`) disables the suffix. |
| `--base-url` | url | `http://127.0.0.1:13305` | Base URL of the running `lemond`. |
| `--timeout` | float seconds | `0` (no limit) | Per‑request HTTP timeout in seconds. `0` disables the timeout (used because CPU generation can take minutes). |
| `--direct-sd` | flag | off | Direct mode (§6.6): bypass `lemond` for image generation — start the installed `sd-server` and use the sd-cpp SDAPI with progress polling. Each model runs on the backend flavor lemond selected for it (§6.8). Ignored by `--list`. |
| `--preview` | flag | off | Direct mode only (R18): write a live preview file into `--out` while a request is in flight. Requires `--direct-sd` (§4.2). |
| `--sd-server` | path | auto-discovered | Override the `sd-server` binary used in direct mode (default: discovered per model from lemond's backend cache and the model's flavor, §6.8). The override applies to **all** models and disables the per-model flavor resolution. Mainly for testing. |
| `--sd-args` | string | per flavor (§6.8) | Extra sd-server CLI flags (direct mode), shell-style split and appended **after** the checkpoint flags. Default per resolved flavor: empty for `rocm`/`cpu`; `--diffusion-fa --vae-tiling` for `vulkan` (mirroring lemond's own Vulkan launch policy, §6.8). An explicit value — including `''` — replaces the flavor default entirely, for all models. Requires `--direct-sd` (§4.2). Values beginning with `-` must use the attached form `--sd-args='--diffusion-fa'` (argparse consumes an unattached option-like token as an option). |
| `--list` | flag | off | List available (downloaded) image models via the models API (`GET {base-url}/api/v1/models?show_all=false`, §7.2), then exit. |
| `--recipe` | string | `sd-cpp` | With `--list`, restrict to a single recipe (e.g. `sd-cpp`, `thenoise`, `llamacpp`); the special value `all` disables the filter (rev 1.7). |
| `--json` | flag | off | Emit a machine‑readable JSON stream to **stdout**: one record per image plus a final summary record. Progress goes to stderr only. |
| `--quiet` | flag | off | Suppress the human progress report on stderr. The `--verbose` prompt text is **not** suppressed; errors are never suppressed. |
| `--verbose` | flag | off | In addition to the progress report, print the full text of the current prompt to stderr before each model's request (wrapped; by default only the prompt index is shown). Unlike the progress report, the prompt text is **not** suppressed by `--quiet` — so `--quiet --verbose` shows only the prompts. |
| `--dry-run` | flag | off | Print the planned requests (one per model) and exit without calling the backend. |
| `--version` | flag | off | Print version and exit. |
| `--help` | flag | off | Usage help. |

### 4.2 Constraints & validation (before any HTTP call)

- `--count` must be an integer ≥ 1.
- `--size`, if given, must match `^\d+\d+$` (width×height); both dimensions must be positive.
- `--exact` requires `--size` (usage error, exit **2**).
- `--fmt`, if given, must use only recognized placeholders (see §5.2); the optional `{timestamp:…}`
  format must be a valid `strftime` format.
- At least one `--model` is required.
- `--seed` must be an integer (may be negative).
- `--model` names are treated **literally** as model ids; they are sanitized only for use in
  **filenames** (see R5 / §5.3), never interpreted as paths.
- `--start` must be an integer ≥ 0 (a negative value is a usage error, exit **2**).
  `--start` ≥ (number of prompts) is **not** a usage error but a no-work condition (exit
  **3**), determined after the prompts are read (§4.4).
- `--preview`, `--sd-server` and `--sd-args` require `--direct-sd` (usage error, exit **2**).
- `--base-url` in direct mode is used only for the read-only metadata queries (model
  records, per-model options and the system-info backend report — §6.7);
  generation traffic never touches it (the `sd-server` URL is local and auto-assigned, §6.8).

Validation failures abort before any network activity and exit with code **2**.

### 4.3 stdin mode

When `--prompt` is **not** given, prompts are read from **stdin** instead of the command line:

1. If `--prompt` is present, it is used and stdin is ignored.
2. If `--prompt` is absent **and stdin is not a TTY** (piped or redirected), stdin mode is active.
3. If `--prompt` is absent **and stdin is a TTY**, the program aborts with exit code **2**:
   `No --prompt supplied and stdin is interactive; pipe prompts via stdin or pass --prompt.`
   This rule (2) avoids a silent, infinite wait for input the user never sees.

Behavior of stdin mode:

- Prompts are separated by **newlines**. Each line is decoded as UTF‑8, a trailing `\r` (CRLF) is
  stripped, and leading/trailing whitespace is trimmed.
- **Blank lines** are treated as separators and skipped — they never generate empty‑prompt errors
  and a trailing newline at EOF does not produce a phantom prompt.
- **Each line is one prompt.** A line beginning with `@` is just a literal prompt
  character, not a file reference (file-based prompts use stdin, e.g. `cat prompt.txt | rigen …`).
- For **each** prompt the program generates `count × (#models)` images (one request per model),
  then reads the next prompt. The run ends at **EOF**. To make `--fmt` indices such as `{image_idx}` correct, stdin
  is fully read up front and the prompts are then processed in order, starting at index 0
  unless `--start` (§4.4) skips leading prompts.
- `--model` remains required. If stdin mode is active but no `--model` was given, that is a usage
  error (exit **2**).

### 4.4 Resuming an interrupted run (`--start`)

A long stdin-driven run can be interrupted at any point (program stopped, machine rebooted,
...). To continue, invoke `rigen` again with the **same prompt list** and the same options,
plus `--start S`, where S is the 0-based index of the first prompt that still needs images.

- S counts **prompts** (non-blank lines after the §4.3 processing), not raw input lines, and
  is 0-based, consistent with `{prompt_idx}`. Example: if the run stopped after prompt 39
  completed, resume with `--start 40`.
- Prompts with index < S are **ignored**: no request is sent and no file is written for them
  (stdin is still read in full up front, per §4.3).
- All indices refer to the **full input list**, not the resumed sub-run (§5.2 note): the first
  processed prompt has `{prompt}`/`{prompt_idx}` = S, and the first image of the resumed run
  has `{image_idx}` = S × (#models) × `count` — the skipped prompts reserve their slots. This
  is what makes the filenames of a resumed run identical to those of an uninterrupted run, so
  files produced by the interrupted part are never overwritten.
- `--start 0` (the default) changes nothing; behaviour is exactly as without the option.
- `--start` applies to both prompt sources. With a single `--prompt`, `--start 0` is a no-op
  and `--start ≥ 1` means no work (exit **3**). `--list` ignores `--start`.
- `--start < 0` is a usage error (exit **2**, before any network activity). `--start` ≥
  (number of prompts) is a no-work error (exit **3**), checked after the prompts are read —
  the same path as empty stdin.
- `--dry-run` honours `--start`: it lists only the requests that would actually be sent
  (prompts S … end of list).
- Per-prompt behaviour is unchanged: each processed prompt still issues one request per model
  with `n = --count` (R6, §5.1).
- `rigen` keeps **no state across runs**: it does not record which prompts completed. Choosing
  S is the responsibility of the operator or a wrapper script — e.g. from the stderr progress,
  or from the `--json` records (resume at one more than the `prompt_idx` of the last fully
  completed prompt; per-image records carry the global indices).

### 4.5 Interrupt handling (Ctrl+C)

Applies in generation mode, from the connectivity check through the last request.

- **First Ctrl+C — graceful stop.** The in‑flight request is *not* cancelled: `rigen`
  waits for the backend response, decodes and saves **all** images of that request (a
  request may carry several images with `-n N`), then exits with code **130** without
  starting any further request. In direct mode, the wait keeps the run's live
  output: sampling-progress lines with the ETA suffix (R17) and `--preview` writes (R18)
  continue at their usual cadence until the request settles — the poller is shielded
  from the terminal signal like the server (§6.10). If no request is in flight, it
  exits before the next one
  starts. Message on stderr (never suppressed by `--quiet`):
  `rigen: interrupt requested - exiting after current generation (Ctrl+C again to abort immediately)`.
- **Second Ctrl+C — immediate abort.** `rigen` exits at once with code **130**; any
  in‑flight response is discarded and no further files are written (in direct mode the abort cleanup stops the poller
  and the `sd-server` instance, §6.10). Message:
  `rigen: aborting immediately, discarding current generation`.
- The graceful path ends with a status line in place of the usual `done:` line:
  `rigen: stopping after interrupt: {succeeded} of {total} planned images written to {out_dir}`.
- With `--json`, the graceful path still emits the per‑image records plus the final summary
  record with `"exit_code": 130`; the immediate‑abort path emits no summary (as with
  interrupts today).
- Ctrl+C before generation starts (argument handling, prompt collection, `--list`,
  `--dry-run`) keeps the current behaviour: immediate exit **130**, message
  `rigen: interrupted`.

Both interrupt paths use exit code **130**, whether or not all prior images succeeded.

### 4.6 Direct mode (`--direct-sd`) — overview

`--direct-sd` is an opt-in stop-gap that bypasses `lemond` for image generation, so that
per-image sampling progress (R17) and live previews (R18) are available on today's
installed software — the current lemond image API carries no progress information
(§6.6 background). The full contract is §6.6–6.10; the essentials:

- `lemond`'s **generation API is not used**; the models API is queried for read-only metadata
  (§6.7), each resolved model's effective recipe options for its backend flavor (§6.8), and
  the system-info backend report for the global fallback flavor (§6.8); lemond's installed
  files (backend binaries, ROCm runtime, model files) are used read-only from disk. No
  lemonade state is read from the filesystem.
- Models are resolved from lemond's model records — lemonade-supplied and user-installed
  alike — not from any rigen configuration (§6.7).
- Execution is **model-major** (§6.6): all prompts of the run window are generated while
  one model's server instance is up, then the next model's instance starts. Filenames
  and all indices are unaffected (they are positional, §5.2).
- `--start`, stdin mode, `--json`, `--exact`, the seed policy (R13) and the interrupt
  rules (§4.5) behave exactly as in lemond mode, with the direct-mode refinements of
  §6.10.
- `--list` uses the same models API as the pre-flight (§7.2), so its names match what
  `--direct-sd` resolves by construction.
- `--dry-run` in direct mode performs the read-only model-metadata and per-model options
  queries (§6.7) — it must, to resolve checkpoints, defaults and each model's backend
  flavor — but starts no server and sends no generation request.

## 5. Output

### 5.1 Delivery

For each model in order, `rigen` sends **one** batched request with `n = --count`, receives the
images, decodes each, and writes the files in order. Generation across models is sequential.

### 5.2 Filename

The output filename is built from the `--fmt` pattern (default `{model}_{prompt}_{batch_idx}.{ext}`).
Placeholders are substituted, the result is sanitized (see §5.3), and the image is written to
`--out`/`<filename>`.

| Placeholder | Value |
|-------------|-------|
| `{model}` | Sanitized display name (see §5.3). |
| `{prompt}` | 0‑based ordinal of the current prompt in the run (distinct from `{prompt_idx}` — see below). |
| `{model_idx}` | Position of the current model **within the current prompt**. Resets per prompt — 0, 1, …, (#models−1). |
| `{prompt_idx}` | Position of the current prompt **within the current model**. Resets per model — 0, 1, …, (#prompts−1). |
| `{batch_idx}` | Position of the image **within its batch** (the current prompt+model pair). Resets per batch — 0, 1, …, count−1. |
| `{image_idx}` | Position of the image **within the whole run**. Never resets — 0, 1, 2, 3, … (global counter). |
| `{timestamp}` | Prompt timestamp. An optional `strftime` format may follow, as
  `{timestamp:%Y%m%d}`; the default when no format is given is `%Y%m%dT%H%M%SZ`. |
| `{ext}` | Value of `--ext` (default `png`). |

Notes:

- `batch_idx` or `image_idx` (or another varying field such as `{timestamp}`) should be present, otherwise repeated
  generations with the same prompt/model would collide.
- With `--start S` (§4.4) the indices keep counting from the start of the **full** input list:
  `{prompt}`/`{prompt_idx}` take the values S, S+1, ..., (#prompts−1) and the `{image_idx}`
  sequence starts at S × (#models) × count — the skipped prompts reserve their slots. A
  resumed run therefore writes exactly the filenames an uninterrupted run would have.
- `{timestamp:FORMAT}` uses Python `strftime` directives — the same core directives as the unix
  `date` command (`%Y`, `%m`, `%d`, `%H`, `%M`, `%S`, …).
- Only the placeholders above are recognized; any other `{...}` is a validation error (exit **2**).
- The assembled filename is sanitized (§5.3) and must not contain `/`; such a pattern is rejected.
- The four reset‑scope indices (`{model_idx}`, `{prompt_idx}`, `{batch_idx}`, `{image_idx}`) differ only in *when* they reset (see the table). Numeric indices accept an optional zero‑pad/width format as `{...:fmt}` (e.g. `{image_idx:04d}` → `0007`, `{batch_idx:02d}` → `00`).

Example — `--fmt '{timestamp:%Y%m%d}-{model}-{batch_idx}'`, model `AmazingRender‑XL‑v14`, `--count 3`:

```
20260115-AmazingRender-XL-v14-0.png  20260115-AmazingRender-XL-v14-1.png  20260115-AmazingRender-XL-v14-2.png
```

### 5.3 Filename sanitization

The substituted `{model}` and `{prompt}` values are made filesystem‑safe by replacing any character
outside `[A-Za-z0-9._-]` with `_`, except for em-dash, en-dash, non-breaking-dash (and similar
dash-looking characters) which will be replaced with regular dash `-`.
This prevents injection/path‑traversal while keeping the name recognizable.
(`AmazingRender‑XL‑v14` → `AmazingRender-XL-v14`; an em‑dash becomes `-` and any `/` become `_`.)
The final assembled filename must not contain `/`; such a pattern is a validation error (exit **2**).

### 5.4 Exact size (`--exact`)

Backends such as sd‑cpp snap the requested size to their own alignment (e.g. up to a multiple
of 64: 1366×768 → 1408×768). `--exact` (requires `--size WxH`) makes the **output file**
exactly WxH:

- The request body is unchanged: `size` is sent to the backend exactly as the user specified
  it (§6.2).
- After each image is received, `rigen` reads the actual dimensions from the returned PNG:
  - both edges ≥ (W,H) and the PNG is croppable → the image is **center‑cropped** to
    (W,H): (Aw−W)//2 columns are dropped from the left, the remainder from the right,
    likewise for rows (1408→1366 drops 21+21). The progress line reports it:
    `wrote name.png (1366x768, cropped from 1408x768)`.
  - exactly (W,H) → the file is written as‑is and the normal progress line is shown.
  - either edge < requested, **or** the PNG cannot be decoded for cropping (unsupported
    flavor — only 8‑bit grayscale/gray+alpha/RGB/RGBA, non‑interlaced, is croppable) →
    a warning on stderr (never suppressed by `--quiet`):
    `[model] prompt P image B: WARNING: <reason> — saved as‑is`, where `<reason>` is
    `backend returned AwxH, smaller than exact WxH` or
    `unsupported PNG for --exact (<detail>)`. The image is saved unchanged and **does
    not count as a failure** (exit code unaffected).
- `--exact` never upscales.
- A cropped re‑encode carries every chunk of the source PNG other than `IHDR`, `IDAT`
  and `IEND` (`tEXt`, `zTXt`, `iTXt`, `pHYs`, …) through **verbatim**, in original
  relative order, between the new `IHDR` and `IDAT`. This preserves generation metadata
  — in particular sd‑cpp's `parameters` text chunk (prompt, seed, settings), which is
  what downstream viewers such as `riview`'s `i` info display read. The pass‑through and
  saved‑as‑is paths are unaffected (the file is written byte‑for‑byte).
- `--json`: per‑image records carry `"cropped": true` when an image was cropped, else
  `false` (including the too‑small and uncroppable saved‑as‑is cases).
- `--dry-run`: output unchanged except the header carries `, exact WxH`.

---

## 6. Backend contract (HTTP APIs)

In the default (lemond) mode, `rigen` talks to the running `lemond` over HTTP — the only
integration point there. Direct mode (`--direct-sd`) instead talks to `sd-server`
(§6.6–6.10).

### 6.1 Endpoint

```
POST {base-url}/api/v1/images/generations
Content-Type: application/json
```

### 6.2 Request body (JSON)

```json
{
  "model": "SD-Turbo",
  "prompt": "A serene mountain landscape at sunset",
  "size": "1024x1024",
  "n": 3,
  "response_format": "b64_json",
  "steps": 25,
  "cfg_scale": 6.5,
  "seed": 12345
}
```

| Field | Required | Notes |
|-------|----------|-------|
| `model` | yes | Model display id (see §2 / §7). |
| `prompt` | yes | Plain string; must be non‑empty. If empty the backend returns an error. |
| `size` | no | `WIDTHxHEIGHT`. Omit to use the model's native size. Separate `width`/`height` fields are **dropped** by the backend — use `size` only. Sent exactly as the user specified it, even with `--exact` (§5.4). |
| `n` | no | Number of images to generate in this batch (set to `--count`; default `1`). |
| `response_format` | no | Must be `"b64_json"` (the only supported value). |
| `steps` | no | Falls back to the model's configured steps. |
| `cfg_scale` | no | Falls back to the model's configured cfg. |
| `seed` | yes (always present) | Integer per R13: `--seed N` (N ≥ 0) ⇒ `N`; `--seed` omitted ⇒ random non‑negative (generated by `rigen`); `--seed N` (N < 0) ⇒ `N` verbatim, backend randomiser applies. |

### 6.3 Success response (HTTP 200)

OpenAI‑compatible shape:

```json
{
  "object": "list",
  "data": [
    { "index": 0, "b64_json": "<base64-encoded PNG>", "generation_info": { ... } },
    { "index": 1, "b64_json": "<base64-encoded PNG>", "generation_info": { ... } }
  ]
}
```

`rigen` decodes each `b64_json` and writes the file named in §5.2. The optional `generation_info`
object is reported (and, in `--json` mode, included in the per‑image record) but is **not**
required to write the file.

### 6.4 Error response (HTTP 5xx / non‑200)

```json
{ "error": { "message": "…", "type": "…", "code": "…" } }
```

`rigen` surfaces `error.message` as the failure reason, marks that model failed, and continues
with the remaining models (see §7.3), unless the **connection itself** is unreachable (§7.1).

### 6.5 Prerequisite & connectivity

- `lemond` must be running. At startup `rigen` performs a lightweight connectivity check against
  `{base-url}/v1/models`; if it cannot reach the service it exits **5** with a message telling the
  user to start `lemond` and/or check `--base-url`.

### 6.6 Direct mode backend contract (`--direct-sd`)

**Background.** The lemond image API (§6.1–6.4) is a single blocking request/response
carrying **no progress information**. The `sd-server` binary lemond manages does expose
progress: the A1111-compatibility endpoint `GET /sdapi/v1/progress` tracks a generation
submitted through the **SDAPI** route (`POST /sdapi/v1/txt2img`), while lemond drives the
OpenAI-compatible route, which never populates that state (verified on the installed
build). Direct mode therefore starts `sd-server` itself and submits via the SDAPI. This
is a deliberate **stop-gap**: when lemond gains native progress reporting, lemond mode
regains parity and direct mode remains as an escape hatch.

**Lifecycle (per run).**
1. **Pre-flight**: resolve every requested model from lemond's model records (§6.7 — a
   read-only `GET /api/v1/models` metadata query), read each resolved model's effective
   recipe options for its backend flavor (§6.7 — one read-only `GET /v1/models/<id>/options`
   query per model), and read the global fallback flavor once from the system-info backend
   report (§6.7 — `GET /api/v1/system-info`); the generation path itself never touches
   lemond. The `sd-server`
   binary and runtime environment are discovered **per model** from the model's flavor
   (§6.8). A model that cannot be resolved — or whose flavor probe finds no installed
   binary — is reported as failed for that model (§7.3), but before any server is started.
   If a metadata query fails at the transport level, or an explicit `--sd-server`
   path is missing, exit **5** (fatal).
2. **Per model, in the order given:** start a dedicated `sd-server` instance with that
   model's checkpoint (§6.8), wait until its HTTP port answers (up to 600 s — the first
   model load can be slow), then run **all prompts** of the run window (§5.1) against
   it, one SDAPI request per prompt with `batch_size = count` (R6).
3. After a model's last request its instance is stopped (`SIGTERM`, then reaped); the
   next model gets a fresh instance. When the run ends, no server or poller process
   remains.

**Ordering note.** This **model-major** order differs from lemond mode (prompt-major
there): images complete in a different sequence, but filenames and all indices are
positional (§5.2) and unaffected. `--start` behaves identically (§4.4).

### 6.7 Model resolution (lemond model records, read-only)

Direct mode resolves models from lemond's model records: a read-only query
`GET {base-url}/api/v1/models` (the same base URL as lemond mode), whose entries provide
`id`, `recipe`, `checkpoint`, `checkpoints`, `components`, `downloaded`, and `recipe_options`
(generation defaults). Lookup: exact display name first, then with a leading `user.`
stripped. Only `recipe: "sd-cpp"` entries are eligible.

- **User-installed models** carry `checkpoint` as an absolute file path — used verbatim
  as the server's model file.
- **Lemonade-supplied models** (builtins such as `SD-Turbo`, `SDXL-Base-1.0`, `SD-1.5`)
  carry `checkpoint` as a HuggingFace spec `org/repo:file`. `rigen` locates the
  downloaded file in the HuggingFace cache, mirroring lemond's own lookup: cache
  directory `models--<org>--<repo>` (the `/` replaced by `--`), active snapshot taken
  from the recorded `refs/main` revision (`snapshots/<rev>/<file>`), falling back to the
  newest snapshot containing the file. The cache root is discovered by trying, in
  order: `$HF_HUB_CACHE`, `$HF_HOME/hub`, the platform default `~/.cache/huggingface/hub`,
  and lemond's service cache `/var/cache/huggingface/hub` — the first root containing
  the model's cache directory wins.
- **Multi-component records** (`checkpoints`, a role mapping — e.g. `Z-Image-Turbo` with
  `main` = the standalone diffusion model, `text_encoder` = a Qwen3-4B text encoder, `vae` =
  the VAE; rev 1.6): every role's value is resolved exactly like a singular `checkpoint`
  (absolute path verbatim, else the `org/repo:file` HuggingFace-cache lookup above). The
  singular `checkpoint`, when also present, mirrors `checkpoints.main`. Known roles:
  `main`, `text_encoder`, `t5xxl`, `vae`; an unknown role fails that model with a clear
  message. The roles map to the sd-server launch flags (§6.8).
- `downloaded: false`, or a builtin checkpoint file not found in the cache, fails the
  model with a clear message (e.g. `run lemonade pull <name> first`).
- Entries with a non-empty `components` list (collection recipes, e.g. omni) are **not
  supported** in direct mode and fail for that model with a clear message. (Multi-component
  sd-cpp models via `checkpoints` roles are supported, see above.)
- **Per-model recipe options (rev 1.7):** for every resolved sd-cpp model, `rigen`
  additionally queries `GET {base-url}/v1/models/<id>/options` (the id URL-path-quoted;
  read-only — "reads a model's recipe options, separated by layer, without loading it")
  and takes the **effective** `sd-cpp_backend` value — the same layered resolution lemond
  applies for a load (request options → the model's saved `recipe_options.json` entry →
  registry defaults → the global `config.json` backend → the builtin default), minus the
  request layer. This is the flavor lemond itself would launch; direct mode mirrors it
  (§6.8). An HTTP 404 (endpoint absent on older lemond) or a missing/empty key yields no
  information and the global fallback applies; a transport-level failure is fatal
  (exit **5**, §6.6). Only `sd-cpp_backend` is consumed — `sdcpp_args` and `sd-cpp_device`
  are deliberately not replicated (§6.8).
- **Global fallback flavor (rev 1.7):** the global preference comes from
  `GET {base-url}/api/v1/system-info` — `recipes.sd-cpp.default_backend`, whose documented
  semantics are install-aware: "the one set in `config.json`, else the first in preference
  order that this system's devices can run, favoring an installed one"; absent when none
  applies. `rigen` queries it **once per run** (not per model) and it forms the tail of
  every model's probe order (§6.8); an HTTP 404 or an absent value degrades to the static
  order `rocm-stable`, `vulkan`, `cpu`. A transport-level failure is fatal (exit **5**) —
  in practice indistinguishable from the models API being down, since it is the same
  service. `rigen` reads **no lemonade state from the filesystem**: the former direct
  read of `/var/lib/lemonade/config.json` (rev ≤ 1.6) is gone.
- If the models API, the options endpoint or the system-info report is unreachable
  (lemond not running, bad `--base-url`), pre-flight fails with exit **5** — direct mode
  needs lemond only for this metadata, never for generation.
- The response is parsed defensively: a malformed entry fails that model; unknown
  fields are ignored. No rigen-side model configuration exists.

### 6.8 Server start & environment

Binary discovery is **per model** (rev 1.7): each model gets its own flavor probe order —
the model's effective `sd-cpp_backend` option (§6.7) first when it names a flavor family
(`rocm` probes `rocm` then `rocm-stable`; `vulkan` probes `vulkan`; `cpu` probes `cpu`),
followed by the global fallback flavor from lemond's system-info report
(`recipes.sd-cpp.default_backend`, §6.7 — install-aware; `rocm` → `rocm-stable`), then the
static order `rocm-stable`, `vulkan`, `cpu` — deduplicated. Unknown
option values (`auto`, `cuda`, `metal`, `system`, …) and an absent value fall straight
through to the global fallback. For each flavor in that order both install layouts are
probed: `…/bin/sd-cpp/<flavor>/build/bin/sd-server` (the ROCm build layout) and the flat
`…/bin/sd-cpp/<flavor>/sd-server` with the shared libraries alongside (the Vulkan/CPU
build layout on this install). The first existing binary wins; the chosen flavor and
binary path are reported on stderr (`[<model>] backend <flavor>: <path>` — progress,
suppressed by `--quiet`), noting the fallback when the option named a flavor that lost
the probe. `--sd-server PATH` overrides the binary for **all** models and disables the
per-model flavor resolution (the flavor is inferred from the path, as before); a missing
override path is fatal (exit **5**). If no probed path exists for a model, that model
fails in pre-flight (exit-4 semantics, §7.3) with every tried path listed. The launch argv
ends with the **`--sd-args` tokens**
(rev 1.7): shell-style split (`shlex`) and appended verbatim after the checkpoint flags.
The default is per **resolved** flavor — `vulkan` → `--diffusion-fa --vae-tiling`
(mirroring lemond's own Vulkan launch policy: measured timing-neutral `--diffusion-fa`,
and `--vae-tiling` at ≤ 5 % time cost for a −20 % GTT peak at 1536×1536 — design §12.8);
`rocm`/`cpu` → none. An explicit `--sd-args` value, including the empty string, replaces
the flavor default entirely, for all models — lemond's flavor-specific launch workarounds
are therefore replicated **by default on vulkan** (and overridable).
Direct mode does **not** read lemond's other backend options: `sdcpp_args` (per-model
persisted args) and `sd-cpp_device` (GPU selection) are ignored — per-model extra flags
are a `--sd-args` concern, not a model-record one.

The environment replicates what lemond sets at launch: for ROCm flavors, `LD_LIBRARY_PATH`
is the concatenation of every directory listed in the
`…/bin/therock-wheels/*/runtime_paths.txt` files plus the binary's own directory;
`vulkan`/`cpu` flavors need no extra environment. Launch flags: `--listen-port <port>` plus
the record's checkpoint shape (rev 1.6): a plain single-file checkpoint record starts with
`-m <file>`; a `checkpoints` role record starts with `--diffusion-model <main>` followed by
one flag per component role — `text_encoder` → `--llm`, `t5xxl` → `--t5xxl`, `vae` → `--vae`
(canonical role order) — mirroring how lemond itself spawns sd-server (verified live via
`/proc/<pid>/cmdline`: Z-Image-Turbo = `--diffusion-model … --llm … --vae …`, SD-1.5 =
`-m …`). No architecture flags are needed: sd-server detects the model family from the
weights. A `checkpoints` mapping containing only `main` behaves like the single-file form.
The port is a free loopback port obtained by binding port 0 and closing the socket (an
acceptably small race is accepted). The server binds loopback
only. Readiness: poll `GET /` until any HTTP response arrives (600 s cap; the child
process's liveness is checked while waiting). Startup failure — binary missing, process
exits immediately, readiness timeout — is **fatal** (exit **5**; the backend is, in
effect, unreachable).

**Host access (invoking user).** In lemond mode the service performs all GPU work and
`rigen` needs no special access. Direct mode executes `sd-server` **as the invoking
user**, who therefore needs:

- membership in the `render` group — access to the GPU device nodes
  (`/dev/dri/renderD128`, `/dev/kfd`). Required; note `/dev/kfd` (the ROCm compute node)
  is plain `root:render` with no desktop-session ACL fallback, so group membership is
  the reliable grant. Without it, HIP initialization fails and sd-server may fall back
  to CPU inference (a silent ~6× slowdown);
- read access to lemond's backend cache (the binary and the TheRock ROCm runtime under
  `…/bin/sd-cpp/…` and `…/therock-wheels/…`) and to the model files (HF cache, local
  model store) — world-readable on standard installs, so no extra group is needed;
- **no filesystem access to lemonade state**: all metadata comes over HTTP — the models,
  per-model options and system-info APIs (§6.7); the former `config.json` read (rev ≤ 1.6)
  is gone, so the `lemonade` group is no longer needed for direct mode at all.

### 6.9 SDAPI request & response mapping

`POST http://127.0.0.1:<port>/sdapi/v1/txt2img` (`--timeout` applies as in lemond mode):

| SDAPI field | Value |
|-------------|-------|
| `prompt` | as §6.2 (must be non-empty) |
| `batch_size` | `--count` (R6: one request per prompt+model) |
| `steps` | `--steps`, else the model record's `recipe_options.steps`, else the server default |
| `cfg_scale` | `--cfg`, else `recipe_options.cfg_scale`, else the server default |
| `width` / `height` | from `--size WxH`, else `recipe_options.width`/`height`, else the server default |
| `seed` | R13 exactly: `--seed N` (N ≥ 0) ⇒ `N`; omitted ⇒ random ≥ 0 generated by `rigen`; N < 0 ⇒ `N` verbatim (SDAPI treats negative seeds as random — the same semantics as lemond's) |

Success (HTTP 200): `{"images": ["<base64 PNG>", …], "parameters": {…}}` — `images[i]`
takes the role of lemond's `data[i].b64_json` (§6.3), so decoding, `--exact` (§5.4),
filenames (§5.2) and the NDJSON records (§9.2) are identical; `generation_info` is the
`parameters` echo when present, else `null`. Errors follow §6.4/§7.3 (a failed request
fails that model's batch; remaining models continue). There is no `response_format` in
the SDAPI; no other OpenAI fields are sent.

### 6.10 Progress polling, preview, interrupts & cleanup

While a request is in flight, a **poller subprocess** — never a thread (§3.1) —
re-executes `rigen` with a private, undocumented flag and polls
`GET /sdapi/v1/progress?skip_current_image=true` about every 0.5 s, printing on stderr

```
rigen: [x/y (z%) HH:MM:SS remaining] <model>: sampling <step>/<steps> (<pct>%) [M:SS left]
```

where the bracketed prefix is the usual R9 label supplied by the parent (ETA per the
§9.1 rules) and the trailing ETA suffix (R17, D19) appears once estimable and is
suppressed again at 100 %. With `--count` > 1 the SDAPI request runs several batch
images server-side (`job_no`/`job_count`): the sampling percentage is per job, while
the ETA suffix covers the **whole in-flight request** — all its batch images — keeping
it consistent with the R9 prefix estimate. The suffix is a **linear extrapolation of
the polled progress**: `ETA = elapsed × (1 − frac) / frac` with
`frac = (job_no + progress) / job_count`, anchored at the request's submission (so the
pre-sampling conditioning time is honestly included). Because the server's progress is
**step-quantized**, that formula is re-evaluated only **when the sampling step
advances** — the unit counter `job_no × sampling_steps + step` changes; a batch job
switch counts too (the flip time is estimated as the midpoint of the polls that bracket
it). Recomputing per poll instead makes the countdown *rise* between steps (`elapsed`
grows while `frac` is frozen — observed live): a sawtooth; and snapping to the
re-derived base at each step would make it jump. The countdown is therefore
**re-timed, never teleported**: at each step event the poller forecasts the next flip
— the interval is an exponential average of the observed inter-step intervals, seeded
from the average rate — and the value the new base's line will have at that forecast
flip (`base − interval`), then interpolates linearly from the currently displayed
value to that forecast over the interval. The countdown therefore ticks faster than
1 s per second while running high and slower — briefly even **upward**, exposing that
the system became slower — while running low, and reverts to 1 s/s after the forecast
flip until the actual next event re-forecasts from the then-displayed value; the
displayed value is thus continuous across step events. It appears once ≥ 2 s have
elapsed and ≥ 5 % of the request is done (before that the extrapolation is dominated
by startup noise and would visibly plummet on a TTY) and disappears from 100 % on
(the post-sampling decode tail); the displayed value is clamped at zero. The server's
own `eta_relative` field is ignored — it is always 0 on the installed build. When
stderr is a TTY the line is updated **in place** (carriage return) and only when its
rendered text actually changes; on a redirected stderr a
new line is emitted only when the integer percentage crosses a multiple of 10 or the
pass (`job_no`) changes — logs stay readable without one line per step. These lines
are progress: `--quiet` suppresses them; `--json` stdout is unaffected.

With `--preview` (R18), the poller polls without `skip_current_image`, decodes the latest
`current_image` (JPEG bytes) and writes it to **one preview file**,
`<out>/<first-image-name>.preview.jpg` (the batch's first rendered filename with its final
suffix replaced by `.preview.jpg`; a suffix-less name gains the suffix). Writes are
**throttled to at most one per 3.0 s** (first frame immediate) **and skipped when the frame
is identical to the last written one** (introduced as patch 1.4.1): a no-op rewrite would
reset riview's settle clock, delaying the display of genuinely-new frames. Two properties of
riview matter here, both learned from live observation: (1) riview only displays a file once
it has been quiet for its settle window — 80 % of `--stable-ms` (default 1.6 s) — so the
every-poll cadence (0.5 s) would never be displayed (previews appeared only when the poller
was paused with Ctrl+S, which blocks its stderr and with it the polling — the diagnostic
that identified the settle requirement); (2) rewriting the preview file removes it from
riview's candidate set until the rewrite settles — riview's live-mode hold (R35 in
RIVIEW-SW-SPECIFICATION, riview rev 1.9) keeps the last decoded frame on canvas through that
window, so the display never regresses to older stable files and never blanks, across
rewrites and across the end-of-run boundary alike. Atomic temp+`os.replace` means riview
never sees torn bytes; a custom `riview --stable-ms` above 3.75 s delays preview display
further (the 3.0 s write cadence only guarantees settle-ability while the settle window —
80 % of `--stable-ms` — stays ≤ 3.0 s). When the request settles, the parent stops the
poller **before** writing the final image files and then removes the preview file; it is
likewise removed on a failed request and on both interrupt paths (best-effort unlink), so
no stale preview can outlive its request. Preview writes are silent — filesystem only, no
NDJSON events — and happen regardless of `--quiet`.

**Interrupts (§4.5 refinement).** Both helper processes are started in their **own session**
(`start_new_session`): the `sd-server` instance and — since rev 1.6 — the **poller**, so a
terminal Ctrl+C (SIGINT to the whole foreground process group) kills neither: the server must
survive for the R14 graceful path to let the in‑flight request complete, and the poller must
survive so that wait keeps its live output (before rev 1.6 the poller ran in rigen's process
group and died on the first Ctrl+C with its default handler — its output was then treated as
best-effort — leaving the remainder of the generation without progress lines, ETA suffix or
preview updates, the preview frozen at its last frame). rigen remains the single source of
truth for both paths. First Ctrl+C = graceful: the interrupt message is printed and the
poller **keeps polling** — sampling lines with the ETA suffix (R17/D19) and preview writes
(R18) at their usual cadence — until the in‑flight SDAPI request completes (PEP 475); then
the settle sequence runs unchanged (poller stopped before the final files are written, images
saved, preview removed, `stopping after interrupt` line, exit 130) and no further request is
started. Second Ctrl+C = immediate abort: rigen's cleanup stops the server (`SIGTERM`, so the
in‑flight generation dies with it — the installed build has no SDAPI interrupt endpoint) and
the poller (the `finally` cleanup's `stop_poller`), the response is discarded, the preview
removed, exit 130. The messages, the `--json` behaviour and the stopping line are exactly as
in §4.5. (A terminal hangup mid-run is wired to the same cleanup; a parent killed outright
leaves the poller to its orphan guard — the `os.getppid` check — which exits it by itself.)

---

## 7. Model selection & enumeration

### 7.1 Selecting a model

A model is selected by its **display name** as shown by `lemonade list`
(e.g. `SD-1.5`, `SD-Turbo`, `AmazingRender‑XL‑v14`, `Qwen-Image-2.1-Turbo`).
The id is passed verbatim as the `model` field in the request.

### 7.2 Enumerating models (`--list`)

`rigen --list` queries the models API — `GET {base-url}/api/v1/models?show_all=false`, the
same endpoint direct mode uses for model resolution (§6.7) — and lists each returned
model's display name (`id`) and recipe. The service's `show_all=false` returns exactly the
downloaded models, matching the `lemonade list` **Local** section that earlier revisions
parsed (that table was itself a client-side rendering of this API — the CLI binary is an
HTTP client to the running service, so no offline capability is lost). Optional
`--recipe <name>` filters on the record's `recipe` field; the default is **`sd-cpp`**
(rev 1.7) — the same eligibility rule direct mode applies (§6.7), so a bare `--list`
shows exactly the models `--direct-sd` can run; the special value `all` disables the
filter and lists every recipe.

- Text mode: one line per model — `<display-name>  (<recipe>)`.
- `--list --json`: `{"models": [{"name": "…", "recipe": "…"}, …]}`.
- The service being unreachable fails `--list` with exit **5** (same as generation mode).
- Note: the OpenAI-compat route `GET {base-url}/v1/models` is a *different* endpoint and
  returns only the LLM (llama-cpp) models — model discovery uses `/api/v1/models`.
`rigen` should prefer explicit `--model` selection in scripts (more robust) and use
`--list` for human discovery.

### 7.3 Partial failure semantics

- If the **connection** cannot be established → exit **5** immediately (no images produced).
- If a **single model's request** fails (backend error / invalid model / decode error) → that
  model is reported as failed, the remaining models are attempted, and the process exits **4**
  if **any** model failed but at least one succeeded; exit **0** only if all requested images
  succeeded. If **all** models fail, exit **4**.
- In direct mode, a model that cannot be resolved (missing from lemond's model records,
  not recipe `sd-cpp`, not downloaded, a checkpoint component that cannot be resolved
  (unknown role or unresolvable file), or **no installed `sd-server` binary for the
  model's flavor probe order** (§6.8, rev 1.7)) counts as **that
  model failing** — detected in pre-flight, before any server is started (§6.6/§6.7). A
  failure of the metadata/options transport, or a missing explicit `--sd-server` path,
  is fatal (exit **5**, §6.6/§6.8).

---

## 8. Exit codes

| Code | Meaning |
|------|---------|
| `0` | All requested images generated successfully. |
| `1` | Any other unexpected internal error. |
| `2` | Usage / argument validation error (e.g. missing `--prompt`, `--count < 1`, bad `--size`). |
| `3` | No work planned (e.g. no valid models after filtering, empty stdin, `--start` ≥ number of prompts) — typically overlaps with R2 validation. |
| `4` | Backend responded with an error for one or more models (partial or total failure). |
| `5` | Backend unreachable / connectivity error. |
| `130` | Interrupted by Ctrl+C — graceful stop after the current generation, or immediate abort on a second Ctrl+C (§4.5). |

Usage/help (`--help`, `--version`) exit `0`.

Direct mode reuses these codes — no new ones (§6.6): **5** additionally covers `sd-server`
startup failures (readiness timeout — §6.8), transport-level pre-flight failures (the
models/options queries, §6.7) and a missing explicit `--sd-server` path; **4** covers
unresolvable models (§6.7) — including a model whose flavor probe finds no installed
binary (§6.8) — and per-request SDAPI errors (§6.9).

---

## 9. Examples

```bash
# Generate 1 image with one model in the current directory.
rigen --prompt "A cyberpunk city at night, rain, neon" --model SD-1.5

# 3 images each with two models, into ./out, fixed size/seed.
rigen -p "A fox reading a book by candlelight" \
      -m "AmazingRender‑XL‑v14" -m "SDXL-Base-1.0" \
      --count 3 --out ./out --size 1024x1024 --seed 42

# Stdin mode: one prompt per line, 2 images each, into ./out.
printf 'A\nB\nC\n' | rigen -m SD-1.5 --count 2 --out ./out

# Resume an interrupted run: skip the first 2 of 4 prompts, process prompts 2 and 3.
# Filenames keep their full-list position (default pattern): SD-1.5_2_0.png, SD-1.5_3_0.png.
printf 'A\nB\nC\nD\n' | rigen -m SD-1.5 --out ./out --start 2

# Same, as a preview: lists only the requests for prompts 2 and 3, no backend, no files.
printf 'A\nB\nC\nD\n' | rigen -m SD-1.5 --start 2 --dry-run

# Stdin + timestamped filenames, one group per model.
rigen --fmt '{timestamp:%Y%m%d}-{model}-{batch_idx}' -m SD-1.5 -m "AmazingRender‑XL‑v14" < prompts.txt

# Count placeholders across a whole run.
rigen --fmt '{image_idx:03d}-{model}-{batch_idx}' -m SD-1.5 --count 3 < prompts.txt > run.json

# See what image models exist.
rigen --list
rigen --list --recipe sd-cpp --json

# Preview the requests without touching the backend.
rigen -p "hello world" -m SD-1.5 --count 2 --dry-run

# Exact-size output: the backend may round the size up (1366x768 → 1408x768);
# --exact center-crops the result to exactly 1366x768.
rigen -p "a 16:9 scene" -m SD-1.5 --size 1366x768 --exact -o shots

# Direct mode: per-image sampling progress + live preview file; lemond is not contacted.
rigen --direct-sd --preview -p "A fox reading a book" -m "Intrepid‑XL‑v8" -o shots

# Same, stdin batch, JSON records on stdout (records are identical to lemond mode).
printf 'A\nB\n' | rigen --direct-sd -m "MYXL‑v30‑Amazing" --count 2 --out out --json
```

---

## 10. Non‑goals (for v1)

- No image‑to‑image, in‑painting, edits, variations, or upscaling (different route).
- No concurrency/batching across models (keep VRAM predictable; easy to add later).
- No model pulling/management — a model must already be present (run `lemonade pull …` first).
- No GUI, no persistent state/config files.
- No `--end` / run-length limit — a resumed run always processes to the end of the input list.
- No automatic resume/checkpointing — `rigen` does not record progress across runs; the
  starting index is supplied by the user or a wrapper script (§4.4).
- No streaming or partial output (each model completes before the next begins).
- Direct mode (`--direct-sd`) is an explicitly temporary stop-gap tied to the current
  lemond/sd-cpp builds: it is not a general second backend, does not manage model downloads
  or collection recipes (`components`), and is expected to be retired (or demoted to an
  escape hatch) once lemond exposes progress natively. It introduces no configuration
  files of its own; since rev 1.7 it mirrors lemond's per-model `sd-cpp_backend` choice,
  read-only (§6.8).

---

## 11. Verification plan (for the implementation phase)

1. **Happy path:** one model, count 2 → 2 correctly‑decoded PNGs in `--out`.
2. **Multi‑model:** two models, count 1 each → 2 files, correct names.
3. **Batch vs correctness:** `--count N` → exactly `N` files per model, no duplicates/gaps.
4. **Error handling:** request an unknown `--model`; expect a partial/total failure path with
   exit code 4 and a message.
5. **Connectivity:** stop `lemond` (or point `--base-url` at a dead port); expect exit 5.
6. **`--list`:** against the mock's metadata catalog, a bare `--list` shows the **sd-cpp**
    models only (rev 1.7 default; `SD-1.5`, `AmazingRender‑XL‑v14`, …); `--recipe all`
    lists every recipe; `--recipe sd-cpp` filters; `--list --json` shape holds; an
    unreachable service fails with exit 5. (`--list` names come from the same source
    `--direct-sd` resolves, so they match by construction.)
7. **`--dry-run`:** prints requests; no files written; no backend hit.
8. **`--json`:** stdout is valid JSON; each per‑image record includes the file path and status.
9. **Filename safety:** model name with an em‑dash or slash produces a clean, in‑directory file.
10. **Stdin mode:** three newline‑separated prompts yield three groups of images; blank lines and
    a trailing newline produce no extra work; interactive‑terminal use without `--prompt` exits 2.
11. **Filename pattern:** a custom `--fmt` with the reset‑scope indices `{model_idx}` (resets per prompt), `{prompt_idx}` (resets per model), `{batch_idx}` (per batch), and `{image_idx}` (the whole run, never resets); substitution is verified, an unknown `{...}` is rejected (exit **2**), and numeric indices honour `{...:0Nd}` zero‑padding.
12. **`--start` (resume):** 4 stdin prompts, `--start 2`, one model, `--count 1` → exactly
    2 files, named as an uninterrupted run would name prompts 2 and 3 (default pattern:
    `SD-1.5_2_0.png`, `SD-1.5_3_0.png`), exit 0. `--start 4` (= #prompts) and `--start 5`
    (> #prompts) → exit 3, no files. `--start -1` → exit 2. `--prompt` + `--start 1` → exit
    3; `--prompt` + `--start 0` → normal single-prompt run. `--start 2` + `--dry-run` → only
    the requests for prompts 2 and 3 are listed. `--start 2` + `--json` → records carry the
    global positions (`prompt_idx` 2, 3 and `image_idx` 2, 3 with one model, `--count 1`).
13. **`--verbose`:** stderr contains the full prompt text (wrapped, ` > ` prefix) before
    each model's request; without the flag, only the prompt index. `--quiet --verbose`
    hides the progress lines but still shows the prompt text (intentional, see the
    `--quiet`/`--verbose` rows in §4.1).
14. **Progress percentage:** every progress line begins with `[x/y (z%)]` — x the
    current image, y the images in this run, z the integer percent (floored; the final
    progress line reads 100%).
15. **ETA:** once at least one image has been generated, each progress line carries
    `HH:MM:SS remaining` after the percent (average wall time per image × images left,
    rounded to the nearest second); the lines before the first generated image carry no
    ETA.
16. **Seed policy (R13):** the request body always contains `seed` (mock request log):
    `--seed 7` ⇒ `7`; `--seed -1` ⇒ `-1` verbatim; `--seed` omitted ⇒ integer ≥ 0, and
    different across two consecutive runs.
17. **Graceful interrupt (R14):** with a delayed mock response, SIGINT mid-request → the
    request's file(s) are written, no further requests hit the mock (request log), exit
    130; stderr shows the first message and the stopping line, not the abort message.
    SIGINT between requests (none in flight) → the next request never starts, exit 130.
18. **Immediate abort (R14):** two SIGINTs mid-request (delayed mock) → exit 130 well
    before the response would arrive, no file for the in-flight request, stderr shows the
    abort message, no `--json` summary.
19. **Exact size (R15):** with the mock's `SIZE 8x6` control (returns an 8×6 PNG with
    deterministic per-pixel colors regardless of the requested size), `--size 6x4 --exact`
    → the output file is exactly 6×4 and its pixels equal the mock's center 6×4 rectangle;
    the request log still shows `"size": "6x4"` (sent verbatim); the progress line mentions
    the crop; the cropped file carries the source's `parameters` `tEXt` chunk verbatim;
    `--json` carries `"cropped": true`. `--size 8x6 --exact` (matching) →
    byte-identical pass-through, `"cropped": false`. Too small: `--size 12x12 --exact` with
    `SIZE 8x6` → exit 0, file is 8×6 saved as-is, stderr shows the “smaller than exact”
    warning, no failure. Uncroppable: `SIZE 8x6 PALETTE` (palette PNG) → exit 0, file
    unchanged (still a palette PNG), stderr shows the “unsupported PNG” warning, no
    failure.
20. **Exact-size validation (R15):** `--exact` without `--size` → exit 2, before any
    network activity.
21. **Direct mode happy path (R16):** with a fake `sd-server` (SDAPI + progress
    endpoints; control flags like the lemond mock's), `--direct-sd` → the request log
    shows one `POST /sdapi/v1/txt2img` per (prompt, model) with `batch_size = count` and
    `steps`/`cfg_scale`/`width`/`height`/`seed` per the §6.9 mapping (explicit option
    wins, then the model record's `recipe_options`, then server default); images decode correctly;
    filenames and NDJSON records are identical to lemond mode for the same inputs.
22. **Model resolution (§6.7):** entries resolve by exact name and with a leading
    `user.` stripped; for a **builtin** model the fake metadata carries an `org/repo:file`
    checkpoint that is located in a fixture HuggingFace cache (`HF_HOME` pointed at a
    temp tree with `models--o--r/refs/main` + `snapshots/<rev>/<file>`, plus a refs-less
    snapshot-fallback fixture and a second cache root to exercise the root-candidate
    order); a non-`sd-cpp` recipe, a missing checkpoint file, a `downloaded: false`
    entry and a non-empty `components` entry each fail that model pre-flight (exit 4
    with other models succeeding, message names the model and reason); an unreachable
    models API fails pre-flight with exit 5.
23. **Server lifecycle (§6.8):** the resolved launch is `--listen-port <port> -m
    <checkpoint>` with the ROCm `LD_LIBRARY_PATH` from the `runtime_paths.txt` dirs plus
    the binary dir; the server is started once per model and SIGTERMed after that
    model's prompts; with two models the second gets a fresh instance; after the run no
    server/poller process remains (process-table check). Missing binary ⇒ exit 5 before
    any request; a server that never answers ⇒ exit 5 (readiness timeout, or earlier if
    the child exits).
24. **Sampling progress (R17):** with the fake server's `DELAY`ed generation and `STEPS
    N` ramp, stderr shows `sampling k/N (p%)` under the `[x/y (z%)]` prefix; on a pipe,
    lines appear only at 10 %-point crossings or pass changes; `--quiet` hides them;
    `--json` stdout is byte-identical with and without the progress lines.
25. **Preview (R18):** with `--preview`, during the request `<first-image>.preview.jpg`
    exists in `--out` and is overwritten in place (content tracks the fake server's
    preview frames); after the images are written the preview file is gone; it is also
    removed on a failed request and on both interrupt paths. `--preview` without
    `--direct-sd` → exit 2.
26. **Direct-mode interrupts (§6.10):** SIGINT mid-request (delayed mock, `PREVIEW 1`) →
    graceful: after the interrupt message the progress endpoint keeps being polled and the
    preview file keeps being rewritten until the response arrives; then the in‑flight files
    are written, the preview removed, the server stopped and reaped, exit 130, no orphan
    processes. Second SIGINT → immediate abort: no files for the in‑flight request, polling
    stops at once, preview removed, exit 130, server and poller killed and reaped.
27. **Model-major ordering (§6.6):** two models × two prompts (stdin): all of model 1's
    requests precede model 2's in the request log, while filenames keep their positional
    values (`{prompt_idx}` resets per model, `{image_idx}` global, §5.2) and `--start`
    semantics are unchanged.
28. **Per-request ETA (§6.10, D19):** with a linear, **step-quantized** fake ramp
    (DELAY 9000), the sampling line has no ETA suffix during the warm-up (the 10 %
    line), carries `M:SS left` from 30 % on tracking the true remaining time (± 2.5 s),
    and the suffix is gone at 100 %; between step advances the countdown only decays
    (never rises — the sawtooth regression is caught); with `--count 2` (DELAY 8000,
    two sequential fake jobs) the suffix stays continuous across the job switch — it
    covers the whole request, never restarting per job — and approaches 0 at the end;
    with a fake mid-run slowdown (DELAY 20000, STEPS 10, last steps 3× slower), the
    countdown **glides** — no displayed value jumps by more than 2 s between consecutive
    updates, and it ticks upward for a while after the slowdown becomes observable.

29. **Multi-component direct mode (§6.7/§6.8):** the mock catalog serves a Z-Image-style
    record (`checkpoints: {main, text_encoder, vae}`, absolute component paths, its own
    `recipe_options`): the fake sd-server's START line carries `--diffusion-model <main>
    --llm <te> --vae <vae>` (and no `-m`), the request body uses the record's options, and
    the images are written. A `checkpoints` mapping with only `main` starts with `-m`. An
    unknown role or an unresolvable component file fails that model in pre-flight (exit 4
    semantics, clear message naming the role).

30. **Per-model backend flavor (§6.7/§6.8, rev 1.7):** with the mock serving a per-model
    options document and a system-info document (global fallback flavor via
    `recipes.sd-cpp.default_backend`), and a fixture install tree (a flat `vulkan/sd-server`
    and a `rocm-stable/build/bin/sd-server`, both the fake server; the install path pointed
    at the fixture via the `RIGEN_LEMONADE_BIN_DIR` hook, D22): a model whose effective
    `sd-cpp_backend` is `vulkan` starts the flat vulkan binary; a model with no options
    entry starts the global (rocm-stable) one; the stderr lines name the flavor and binary
    per model; the lifecycle log's START lines carry the winning binary paths; both models
    produce their images. A model whose option is `cuda` (no such flavor installed) falls
    back to the global flavor with a stderr note. An explicit `--sd-server` overrides
    **all** models and the options/system-info endpoints are not consulted.
31. **Flavor probe failures (§6.8/§7.3):** with a fixture install tree holding no binary
    for a model's probe order, that model fails in pre-flight (exit 4 with the other
    models still generated; the message lists the tried paths). An options endpoint
    answering 404 (or a record without the key) is not an error — the global fallback
    applies; a system-info 404 or an absent `default_backend` likewise degrades to the
    static flavor order. A transport-level metadata failure (connection refused) is fatal
    exit 5, as is a missing explicit `--sd-server` path.
32. **Dry-run per-model flavor (§6.8):** `--dry-run --direct-sd` prints each model's
    `## sd-server:` line with **its own** resolved binary path (the vulkan binary for the
    overridden model, the rocm-stable one for the rest) and starts no server, touches no
    generation API.
33. **`--sd-args` (§6.8):** the flavor default — the vulkan model's fake-server START argv
    carries `--diffusion-fa --vae-tiling` appended **after** the checkpoint flags, the
    rocm-stable one carries none; an explicit `--sd-args "--foo --bar"` replaces the
    default on both flavors; `--sd-args ''` disables even the vulkan default; the stderr
    backend line shows the effective extra flags; `--dry-run` reflects them;
    `--sd-args` without `--direct-sd` → exit 2.
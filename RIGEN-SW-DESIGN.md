# rigen — Software Design (v1)

**Status:** rev 1.7 implemented (software `rigen` 1.7.0)
**Spec:** `RIGEN-SW-SPECIFICATION.md` (RIGEN-SW-SPEC, rev 1.7)
**Rev:** 1.7 (direct mode resolves each model's `sd-server` flavor from lemond's per-model recipe options — the effective `sd-cpp_backend` of `GET /v1/models/<id>/options` — probing the model's flavor family first and both install layouts (`build/bin` and flat), falling back to the global system-info flavor; per-model probe failure is exit-4 semantics; new `--sd-args` with per-flavor defaults replicating lemond's Vulkan launch policy (D23); test hooks D22; D16 amended, §12.1/§12.2/§12.3/§12.8 amended; tracks spec rev 1.7 §4.1/§4.2/§4.6/§6.6–6.8/§7.3/§8/R16; version-agreement policy per the spec's revision-history note)
**Companion:** single-file implementation `./rigen` (Python 3.10+, stdlib only), tests in `tests/`

---

## 1. Scope & confirmed decisions

`rigen` is a thin, robust HTTP client over a running `lemond` (Lemonade) service. It never
loads models, keeps no state, and has no dependencies beyond the Python standard library.
The opt-in direct mode (`--direct-sd`, §12) is the one exception: there `rigen` starts and
stops the already-installed `sd-server` itself — still stateless, still stdlib-only, with
models and the launch recipe taken read-only from lemond's install.

Decisions confirmed with the spec owner (deltas vs. the draft spec, all applied):

| # | Decision | Rationale |
|---|----------|-----------|
| D1 | No `@file` syntax for `--prompt`; prompt files are used via stdin (`cat f \| rigen …`). | Simpler; stdin mode already covers it. |
| D2 | Unicode dashes in model display names map to ASCII `-` in filenames; every other character outside `[A-Za-z0-9._-]` maps to `_`. | Both spec examples show `AmazingRender‑XL‑v14 → AmazingRender-XL-v14` (bytes verified: U+2011 in name, ASCII `-` in expected file). |
| D3 | `{timestamp}` is captured **once at run start** (UTC) and shared by all files of that run. | One run → one consistent, predictable file set. |
| D4 | `--size` validated as `^(\d+)x(\d+)$`, both dimensions ≥ 1. (Spec's `^\d+\d+$` was a typo missing the `x`.) | §4.1 defines size as `WIDTHxHEIGHT`. |
| D5 | `--json` emits an **NDJSON** stream: one compact JSON object per line (per-image records, then a final summary record). | "One record per image plus a final summary record" = a line stream; each line is individually valid JSON. |
| D6 | A `--fmt` pattern that lacks `{ext}` gets `.{ext}` appended automatically, unless the user passes an explicit `--ext ''`. | Common `--fmt` use cases then always produce suffixed files; `''` is the opt-out. |
| D7 | Default `--base-url` is `http://127.0.0.1:13305`. | The local `lemond` listens on 13305 (spec draft said 8001). |
| D8 | `--start` is **0-based** and all indices keep **full-list positions**: the run window is `prompts[start:]`, but `prompt_idx`/`{prompt}` continue from S and the `image_idx` sequence starts at `S × #models × count` (skipped prompts reserve their slots). | Filenames of a resumed run are identical to an uninterrupted run's — no collisions, no clobbering of already-written files — and the next resume index reads straight off the `--json` records (last fully completed `prompt_idx` + 1) with no off-by-one translation. |
| D9 | No persistent resume state: `--start` is always supplied explicitly by the user or a wrapper script; the NDJSON summary record gains a `start` field so scripts can log the run window. | Keeps the "no state/config files" goal (spec §3.1/§10); the JSON stream is already the natural, auditable progress source. |
| D10 | `--quiet --verbose` still prints the prompt text: `say_wrapped` deliberately does **not** check `quiet`, so `--quiet` hides the progress lines while `--verbose` prompts remain visible. | Intended use: keep the console free of progress chatter, but still see which prompt is being generated. |
| D11 | `--exact` is purely **post-generation**: `size` is sent to the backend exactly as the user typed it (no `ceil64` padding in `rigen`); if the returned image is larger on both edges it is center-cropped to the requested size, if it is too small on either edge - or in an uncroppable PNG flavor - the image is saved as-is with a warning (not a failure). | Keeps `rigen` backend-agnostic (each backend's alignment policy applies to the request; the crop guarantees the *file* size), and a size-clamping backend degrades gracefully instead of failing the run. The crop's re-encode preserves the source's non-pixel chunks (e.g. sd-cpp's `parameters` `tEXt`) verbatim, so prompt/metadata views such as `riview`'s `i` keep working on cropped files. |
| D12 | `--direct-sd` submits via the **SDAPI** (`POST /sdapi/v1/txt2img`) and polls `GET /sdapi/v1/progress` from a **subprocess poller** (re-exec of rigen with a private flag), never a thread. | The A1111 progress state is fed only by SDAPI-family requests — verified live on the installed build (lemond's OpenAI route never populates it; the build's async-jobs API carries no progress). The long blocking POST stays on the main thread, so R14/PEP 475 semantics are untouched; the subprocess keeps the "threadless" invariant literally true and gives crash isolation (a wedged poller cannot hang rigen's exit). |
| D13 | In direct mode execution is **model-major** (start server → all prompts → stop server, per model), unlike lemond mode's prompt-major loop. | `sd-server` loads its checkpoint at startup (`-m`); restarting per prompt would pay a full model load per prompt. Filenames/indices are positional and unaffected (spec §5.2). |
| D14 | `--preview` writes **one preview file** per in-flight request — `<first-image-name>.preview.jpg` — **overwritten in place at most once per 3.0 s** (first frame immediate; temp file + `os.replace`), **skipped when the frame is identical to the last written one**, **removed when the request settles** (after the final image is written, and on failure/abort). | riview (rev 1.9) requirements make a single in-place file workable: its live-mode hold (R35 there) keeps the last decoded frame on canvas while each rewrite settles (settle window = 80 % of `--stable-ms`) and across the end-of-run boundary, so the display never regresses to older stable files or blanks; the 3.0 s cadence guarantees settle-ability while the settle window stays ≤ 3.0 s (`--stable-ms` ≤ 3.75 s). The dedup (patch 1.4.1) avoids no-op rewrites that would reset riview's settle clock. **History:** rev 1.4 used a two-buffer scheme as a compatibility measure for riview builds without the hold — a single overwritten file was then (a) never displayed and (b) absent from the candidate set during every settle window, making the display jump back to older stable files (both observed); removed in rev 1.5 once riview 1.9 was the deployment baseline. |
| D15 | Direct mode resolves models read-only from **lemond's model records**: one `GET {base-url}/api/v1/models` metadata query covering lemonade-supplied models (builtin HF specs) and user-installed models (absolute paths) alike; builtin specs are located in the HuggingFace cache by mirroring lemond's own lookup (`models--<org>--<repo>`, `refs/main` snapshot, cache-root candidates `$HF_HUB_CACHE`/`$HF_HOME/hub`/platform default/lemond's service cache). No rigen-side model config exists. Parsing is defensive; an unresolvable model ⇒ that model fails pre-flight (exit-4 semantics); role-mapped `checkpoints` records (multi-component sd-cpp models) resolve per role (D21, rev 1.6). | User decision (no separate configuration). The models API is the one source that already knows both builtin and user models with their defaults — replicating lemond's builtin catalog in rigen would drift. lemond must be running for this metadata query (it normally is, as a service); generation still bypasses it entirely. |
| D16 | The sd-server binary and its environment are **discovered from lemond's install**, replicating lemond's own launch recipe — with the flavor chosen **per model** (rev 1.7): each resolved model's effective `sd-cpp_backend` recipe option (read via `GET /v1/models/<id>/options`) names the flavor family probed first (`rocm` → `rocm`, `rocm-stable`; `vulkan`; `cpu`); unknown values (`auto`, `cuda`, `metal`, `system`, …) and an absent key or endpoint (HTTP 404) fall back to the global fallback flavor from lemond's system-info report (`GET /api/v1/system-info` → `recipes.sd-cpp.default_backend`, fetched once per run; install-aware per its documented semantics; absent/404 → the static `rocm-stable`/`vulkan`/`cpu` order). Per flavor, both install layouts are probed: `…/sd-cpp/<flavor>/build/bin/sd-server` and the flat `…/sd-cpp/<flavor>/sd-server`. `LD_LIBRARY_PATH` = dirs of `…/therock-wheels/*/runtime_paths.txt` + the binary dir (ROCm flavors only). Flags `--listen-port <port>` plus the checkpoint role mapping (D21: `-m` for a single-file checkpoint, `--diffusion-model`/`--llm`/`--t5xxl`/`--vae` per role for `checkpoints` records). `--sd-server PATH` overrides the binary for **all** models and skips the metadata queries (testing/escape hatch). A model with no binary in its probe order fails **that model** in pre-flight (exit-4 semantics); stderr reports the choice per model (`[<model>] backend <flavor>: <path>`, with a fallback note when the option's flavor lost the probe). `sdcpp_args`/`sd-cpp_device` are not read from the model record; the flavor-specific launch workarounds are replicated via the `--sd-args` flavor default (D23). | Verified live (2026-12-20/21): `GET /v1/models/<id>/options` returns `effective.sd-cpp_backend = "rocm"` (inherited from the global config; a separate `saved` layer is empty of backend keys); after `POST /v1/models/<id>/options {"sd-cpp_backend": "vulkan"}`, lemond's own load spawned the **flat** `/var/cache/lemonade/bin/sd-cpp/vulkan/sd-server` (journal: `Starting server on port 8001 (backend: vulkan)`, plus lemond's Vulkan workarounds `--vae-tiling --diffusion-fa`) — the flat layout is exactly why the old `build/bin`-only probe could never have found the vulkan binary; `rocm-stable` installs under `build/bin`. The global fallback flavor is likewise available over HTTP: `/api/v1/system-info` reports `recipes.sd-cpp.default_backend = "rocm"`, reflecting `config.json`'s `sdcpp.backend` (cross-check: `llamacpp` → `vulkan`) — so rigen reads no lemonade state from the filesystem at all (the former `config.json` read is gone; the `lemonade` group is no longer needed). Motivation measured: the same 10-model suite ran ~2.1–2.4× faster on ROCm for the Krea-2 FP8 family but ~1.8–2.2× faster on Vulkan for the Z-Image BF16/FP8 family (Q8_0 GGUF ≈ backend-neutral) — `/home/pi/lemonade-work/model-comparison.md`. With the ROCm env the installed binary comes up on the 890M (gfx1150) at ~1.6 s/step vs ~10 s/step CPU fallback; user models carry absolute `checkpoint` paths (builtins get the HF-spec resolution of D15), so no path translation is needed. |
| D17 | Direct mode reuses the existing exit codes (no new ones): infrastructure failures to start the server ⇒ **5** (fatal), unresolvable models and SDAPI errors ⇒ **4** semantics, everything else as in lemond mode. | Keeps the exit-code contract (spec §8) stable for scripts. |
| D18 | `--list` enumerates via the models API (`GET {base-url}/api/v1/models?show_all=false`) instead of the `lemonade list` CLI; `--lemonade-cmd` is removed. | The CLI's `list` command is itself an HTTP client to that endpoint (`LemonadeClient::get_models` → `/api/v1/models?show_all=`), and its text table is just `std::setw` rendering of the API JSON — the display-width padding that forced rigen's fragile whitespace parser disappears with the indirection. One enumeration source for `--list` and direct-mode pre-flight, so names match by construction; `show_all=false` keeps the old Local-section semantics (downloaded only). |
| D19 | The direct-mode sampling line carries a **per-request ETA suffix** (`M:SS left`; `H:MM:SS` at or over an hour) computed by the poller as a **linear extrapolation of the polled progress**: `ETA = elapsed × (1 − frac) / frac` with `frac = (job_no + progress) / job_count`, anchored at the request's submission. The formula is re-evaluated **only when the sampling step advances** (unit counter `job_no × steps + step` changes — a batch job switch counts; flip time = midpoint of the bracketing polls). The displayed countdown is **re-timed, never teleported**: at each step event the poller forecasts the next flip (interval = exponential average of observed inter-step intervals, seeded from the average rate) and the new base's line value there (`base − interval`), then interpolates linearly from the currently displayed value to that forecast over the interval — ticking faster than 1 s/s while running high, slower (briefly **upward**, user-approved) while running low — and reverts to 1 s/s after the forecast flip; the displayed value is continuous across events and clamped at zero. Shown once ≥ 2 s have elapsed and ≥ 5 % of the request is done, suppressed from 100 % on (the post-sampling decode tail); the TTY line is rewritten only when its rendered text changes. | User request ("... sampling x/y (zz%) 3:21 left", then "adjust the clock speed to arrive at the most likely left time at the next poll"). The SDAPI ramp is verified linear in step cost, so the extrapolation is exact for uniform steps and self-correcting otherwise; anchoring at submission honestly includes the pre-sampling conditioning time (anchoring at the first nonzero poll would bias the rate high). The server's progress is **step-quantized** — recomputing per poll makes the countdown *rise* between steps (`elapsed` grows while `frac` is frozen; observed live): a sawtooth; and jumping to the re-derived base at each event would make it discontinuous. Interpolating from the displayed value to the forecast at the next flip removes both defects; with uniform steps the forecast is exact and the display simply ticks at 1 s/s. The upward glide is deliberate (user decision): a mid-generation slowdown must show as a slowly rising remaining time, not a frozen or snapping value. The 2 s / 5 % gate keeps the early estimate from being dominated by startup noise (it would otherwise visibly plummet on a TTY over the first seconds); the decode tail after 100 % has no progress signal to extrapolate. The suffix covers all batch images of the in-flight request (`frac` spans `job_count` jobs), staying consistent with the R9 prefix estimate; the line's own percentage stays per job. The server's `eta_relative` is ignored — always 0 on the installed build (verified live). |
| D20 | The progress poller is spawned in its **own session** (`start_new_session=True`), like the `sd-server` instance: a terminal Ctrl+C (SIGINT to the whole foreground process group) kills neither helper. | With the poller in rigen's process group, the first Ctrl+C killed it instantly (Python's default SIGINT disposition), silencing the sampling lines and the ETA suffix and freezing the preview file for the remainder of the in‑flight request — §12.5 used to call that output best-effort, which stopped being acceptable once the riview preview workflow (riview rev 1.11's PiP) made the live preview the point of `--preview`. The poller needs no SIGINT semantics of its own: its lifetime is parent-managed — `stop_poller` (SIGTERM→kill) at settle and in the abort cleanup's `finally`, plus the orphan guard (`os.getppid` change) for a parent killed outright. `start_new_session` beats installing `SIG_IGN` in the child: setsid happens before exec (no interpreter-startup race window), and the terminal's group signal simply cannot reach the child. |
| D21 | A `checkpoints` role record starts sd-server **the way lemond itself does**: `-m <file>` when the record is a plain single-file checkpoint (a `checkpoint` string, or a `checkpoints` mapping containing only `main`); otherwise `--diffusion-model <main>` plus one flag per component role — `text_encoder` → `--llm`, `t5xxl` → `--t5xxl`, `vae` → `--vae` (canonical role order); no architecture flags (sd-server detects the model family from the weights). Unknown roles or unresolvable component files fail that model in pre-flight (exit-4 semantics). | Both record shapes are real: 7 sd-cpp models carry a plain `checkpoint` (a full checkpoint with embedded text encoder + VAE), 6 carry `checkpoints` roles (Z-Image-Turbo, Flux-2-Klein-4B/9B-GGUF, Qwen-Image-GGUF/2512-GGUF, Wan2.1-T2V-1.3B) whose `main` file is a **standalone diffusion model** — starting it with `-m` fails at startup (332 × `Conditioner model tensor … not in model metadata`, exit 1; reproduced). Verified live: `POST /v1/load` for Z-Image-Turbo and SD-1.5 with `/proc/<pid>/cmdline` captured — Z-Image-Turbo = `--listen-port … --diffusion-model … --llm … --vae …`, SD-1.5 = `--listen-port … -m …`; the exact arg set boots standalone to "listening" with nothing else; lemond's binary strings contain exactly `--diffusion-model`/`--llm`/`--t5xxl`/`--vae`. `t5xxl` → `--t5xxl` is inferred from the role name (Wan2.1 is not downloaded — unverified live). The GGUF split variants receive the same mapping — untested on the installed build. The role names come from lemond's own model-record schema (stable). |
| D22 | The lemond install-path constant (`LEMONADE_BIN_DIR`) is overridable via the environment (`RIGEN_LEMONADE_BIN_DIR`) purely as a **test hook** (rev 1.7); the global fallback flavor comes from the mock's `/api/v1/system-info` document, so no config fixture is needed. | The suite runs `rigen` as a subprocess, so module constants cannot be monkeypatched — and the per-model flavor tests need a fixture backend cache (a flat `vulkan/sd-server` plus a `rocm-stable/build/bin/sd-server`, both the fake server). The default is the production path; nothing outside the tests reads or writes the variable (no production config surface — spec §10). Mirrors the existing test-only env knobs consumed by the fakes (`RIGEN_FAKE_SD_LOG`, `RIGEN_FAKE_SD_CONTROL`). |
| D23 | `--sd-args` (direct mode, rev 1.7): extra sd-server CLI flags, `shlex`-split and appended **last** in the launch argv, after the checkpoint role flags. Default **per resolved flavor**: empty for `rocm`/`cpu`, `--diffusion-fa --vae-tiling` for `vulkan` — replicating lemond's Vulkan launch policy by default; an explicit value (including `''`) replaces the default entirely, for all models; requires `--direct-sd`. Values beginning with `-` need the attached `--sd-args=VALUE` form (argparse constraint, documented in `--help`). | User decision (2026-12-21) on the §12.8 measurements: `--diffusion-fa` is timing-neutral and `--vae-tiling` costs ≤ 5 % time for −20 % GTT peak at 1536² — so defaulting the pair on vulkan makes direct-mode runs match lemond-driven ones at negligible cost, while the flag keeps full override control (`''` disables). Splitting with `shlex` (stdlib) keeps multi-token/quoted values usable; keying the default on the **resolved** flavor means a model that falls back from `cuda` to rocm gets the rocm (empty) default; appending last keeps the checkpoint role flags (D21) canonical. |
| D24 | `--recipe` (with `--list`) defaults to **`sd-cpp`**; the special value `all` disables the filter; still a usage error without `--list` (rev 1.7). | Direct mode's eligibility is exactly `recipe: "sd-cpp"` (§6.7), so a bare `--list` then shows precisely the models `--direct-sd` can run — the enumeration matches the capability. `all` preserves the pre-1.7 full listing; no real recipe is named `all`. |

---

## 2. Deliverables

```
sdcpp-setup-lemonade/
├── rigen                  # the image-generation client (single file, executable)
├── vary                   # prompt-spec expander: {a|b|c} → one prompt per combination
├── README.md              # usage summary, examples, exit codes
├── RIGEN-SW-SPECIFICATION.md
├── VARY-SW-SPEC-AND-DESIGN.md   # vary: the alternation-expander spec (rev 1.1
│                                #   adds stacked groups + escapes — implemented as `vary` 1.1.0)
├── RIGEN-SW-DESIGN.md     # this document
└── tests/
    ├── mock_lemond.py     # fake lemond HTTP server (tests + manual smoke tests; also
    │                      #   serves the /api/v1/models metadata catalog)
    ├── fake_sd_server.py  # fake sd-server (SDAPI + progress) for direct-mode tests (§12)
    ├── test_rigen.py      # unittest suite mirroring spec §11
    └── test_vary.py       # vary suite mirroring VARY-SW-SPEC-AND-DESIGN.md §9
```

---

## 3. Program structure

Single file, top to bottom:

1. **Constants** — `VERSION = "1.0.0"`, exit codes (`OK=0, USAGE=2, NO_WORK=3,
   BACKEND_ERR=4, UNREACHABLE=5, INTERNAL=1`), defaults (base URL, fmt pattern, ext).
2. **`UsageError(Exception)`** — raised for every exit-2 condition; caught once in `main`.
3. **CLI layer** — `build_parser()`, `parse_and_validate(args)`.
4. **Prompt collection** — `collect_prompts(args, stdin_isatty)` (D1 semantics, §5 here);
   `apply_start(prompts, start)` slices the run window and carries the `--start` offset
   (exit 3 if `start ≥ len(prompts)`, §5.1).
5. **Model enumeration** — `cmd_list(args)` via `fetch_model_records` (the models API; the
   same records direct-mode pre-flight consumes, §12.2).
6. **Filename layer** — `parse_fmt(pattern)`, `sanitize_component(s)`,
   `make_renderer(segs)`, `render_filename(render, ctx)`.
7. **HTTP layer** — `check_connectivity(base, timeout)`, `post_generation(base, body, timeout)`,
   exception types `BackendUnreachable`, `BackendError`.
8. **Execution** — `progress_label(done, total, eta)`, `format_hms(seconds)`, `run_generation(...)` (orchestration, §9), `cmd_dry_run(...)`.
9. **Direct mode** — `resolve_direct_models(...)`, `fetch_model_backend(...)`,
   `_configured_backend(...)`, `flavor_probe_order(...)` / `_server_binary_paths(...)` /
   `_resolve_flavor(...)` (per-model flavor resolution, §12.2), `discover_sd_server(...)`,
   `build_sd_env(...)`, `start_sd_server(...)` / `stop_sd_server(...)`,
   `spawn_progress_poller(...)`, `settle_request(...)` (preview cleanup), and the private
   poller entry `poll_sdapi_progress(...)` reached via the hidden `--_sd-poll` flag (§12).
10. **`main()`** — dispatch (`--version`/`--help` handled by argparse; then `--list`,
   validation, `--dry-run`, generation — with the poller-mode early dispatch of §12.4),
   top-level exception → exit-code mapping.

---

## 4. CLI & validation

### 4.1 argparse setup

| Option | dest/type | default |
|--------|-----------|---------|
| `-p, --prompt` | str | `None` |
| `--start` | int | `0` |
| `-m, --model` | str, `append` → list | `[]` (required in gen/dry-run modes) |
| `--fmt` | str | `{model}_{prompt}_{batch_idx}.{ext}` |
| `-n, --count` | int | `1` |
| `-o, --out` | path | `.` |
| `-s, --size` | str | `None` |
| `--steps` | int | `None` |
| `--cfg` | float | `None` |
| `--seed` | int (negative allowed) | `None` |
| `--ext` | str | `png` (empty allowed ⇒ disables the suffix) |
| `--base-url` | str | `http://127.0.0.1:13305` |
| `--timeout` | float | `0.0` (0 ⇒ no timeout) |
| `--list` | flag | off |
| `--recipe` | str | `sd-cpp` (D24; `all` disables the filter) |
| `--json` | flag | off |
| `--quiet` | flag | off |
| `--verbose` | flag | off |
| `--dry-run` | flag | off |
| `--direct-sd` | flag | off |
| `--preview` | flag | off (requires `--direct-sd`) |
| `--sd-server` | path | `None` (auto-discovered, §12.3) |
| `--version` | flag (argparse `version` action, prints `rigen 1.0.0`) | — |
| `--help` | flag (argparse) | — |

`--model` is **not** argparse-`required`: `--list`, `--version`, `--help` must work without it.
Requirement is enforced in validation for generation/dry-run modes (exit 2).

### 4.2 Validation order (before any network activity)

1. `--count` ≥ 1.
2. `--size` (if given) matches `^(\d+)x(\d+)$` and both dimensions ≥ 1 (D4).
3. `--steps` (if given) ≥ 1; `--cfg` (if given) finite.
4. `--ext` non-empty and matches `[A-Za-z0-9._-]+` (it becomes part of filenames).
5. `--fmt` placeholders & format specs (see §6.1).
6. `--timeout` ≥ 0; `--base-url` non-empty, trailing `/` stripped.
7. `--recipe` only allowed together with `--list` (else usage error).
8. In generation/dry-run mode: ≥ 1 `--model`.
9. `--start` is an integer ≥ 0 (argparse enforces the int type; a negative value → exit 2).
10. Prompt availability (see §5): missing prompt on a TTY stdin, or an empty `--prompt`
    value after trimming → exit 2.
11. `--start` ≥ (number of collected prompts) → exit 3 (no work), checked after prompt
    collection (§5.1).
12. `--preview`/`--sd-server` require `--direct-sd` (else exit 2); `--base-url` is ignored in
    direct mode (§12).

### 4.3 Exit codes

| Code | Trigger |
|------|---------|
| 0 | all images written (also `--help`/`--version`/`--list`/`--dry-run`) |
| 1 | anything unexpected (uncaught exception, `lemonade list` failing, unwritable out dir) |
| 2 | any validation failure above (argparse itself also exits 2 on bad flags/types) |
| 3 | no work planned: stdin mode with zero non-blank prompts, or `--start` ≥ number of prompts |
| 4 | ≥ 1 model request failed (partial or total); other models were still attempted |
| 5 | backend unreachable (startup connectivity check **or** a connection-level failure during a run — aborts immediately, per spec §7.3) |
| 130 | SIGINT during generation — graceful stop (in-flight request finishes, then exit) or immediate abort on the second Ctrl+C (R14, §9.3); also pre-generation Ctrl+C (the `main()` handler, `rigen: interrupted`) |

Error messages always go to **stderr** and are concise and actionable; `--quiet` suppresses
progress only, never errors.

Direct mode reuses these codes (D17): **5** additionally means the `sd-server` infrastructure
could not be set up or lemond's model records are unreachable (§12.2/§12.3); **4**
additionally covers models that could not be resolved (§12.2).

---

## 5. Prompt collection

- `--prompt` given → exactly one prompt = its value (trimmed); stdin is **never read**.
  Trimmed value empty → exit 2 (`--prompt must not be empty`).
- No `--prompt`, stdin is a TTY → exit 2 with the spec's exact message:
  `No --prompt supplied and stdin is interactive; pipe prompts via stdin or pass --prompt.`
- No `--prompt`, stdin not a TTY → read **all** of stdin up front (per spec §4.3),
  decode UTF-8 (invalid UTF-8 → exit 2), split on `\n`, strip a trailing `\r` and surrounding
  whitespace per line, **skip blank lines**. Zero resulting prompts → exit 3 (`no prompts
  read from stdin`).

Prompts keep their original order; that order defines `prompt_idx` (0-based).

### 5.1 Applying `--start`

After the full list is collected (order preserved, blank lines skipped):

- `--start < 0` → exit 2 (caught in validation, §4.2).
- `start ≥ len(prompts)` → exit 3, the same `NoWorkError` path as empty stdin, before any
  network activity: `no prompts at or after index {start} ({n} prompt(s) read)`.
- The **run window** is `prompts[start:]`; the offset `start` is passed to execution
  (`run_generation`) and to the dry run (`cmd_dry_run`).
- All indices keep full-list positions (D8): in the loop, `prompt_idx`/`{prompt}` =
  `start + local_idx` and the global image counter starts at `start × #models × count`.
  Skipped prompts produce no requests, no records, no progress lines — but they reserve
  their index slots, so filenames are identical to an uninterrupted run (spec §4.4/§5.2).

---

## 6. Filenames

### 6.1 `--fmt` parsing & validation

First the *effective* pattern is computed (D6): if `--ext` is non-empty and the
pattern contains no `{ext}`, `.{ext}` is appended. Validation and rendering use
the effective pattern. The pattern is then scanned with `\{([^{}]*)\}`. Rules:

- Every brace group is a placeholder `name` or `name:spec`.
- Recognized names: `model`, `prompt`, `model_idx`, `prompt_idx`, `batch_idx`,
  `image_idx`, `timestamp`, `ext`. Anything else → exit 2.
- Unbalanced `{` or `}` (a brace not part of a valid group) → exit 2.
- `timestamp:spec` — `spec` is a `strftime` format; validated by formatting a sample
  UTC datetime (ValueError → exit 2) and by requiring the formatted sample to contain no
  `/` (e.g. `{timestamp:%Y/%m/%d}` is rejected, exit 2).
- Numeric indices (`prompt`, `model_idx`, `prompt_idx`, `batch_idx`, `image_idx`) accept an
  optional spec matching `\d*d` (e.g. `04d`) — validated via `format(0, spec)`.
- Literal text (outside braces) must not contain `/` → exit 2 (covers the "final filename
  must not contain `/`" rule up front; sanitized values can never introduce one).

Parsing yields a list of segments: `("lit", text)` / `("ph", name, spec)`.

### 6.2 Placeholder values

| Placeholder | Value |
|-------------|-------|
| `{model}` | `sanitize_component(display_name)` (D2) |
| `{prompt}` | 0-based ordinal of the prompt in the run (a *number*, not the text) |
| `{model_idx}` | model position within the current prompt (resets per prompt) |
| `{prompt_idx}` | prompt position within the current model (resets per model) |
| `{batch_idx}` | image position within its batch (0 … count−1) |
| `{image_idx}` | global position in the whole run (never resets) |
| `{timestamp}` | run-start UTC time: default `%Y%m%dT%H%M%SZ`, or the given `strftime` (D3) |
| `{ext}` | `--ext` value |

Numeric placeholders render as `format(value, spec)` (default `"d"`).

With `--start S` the ctx values already carry full-list positions (D8: `prompt`/
`prompt_idx` from S, `image_idx` from `S × #models × count`) — the renderer is unchanged.

### 6.3 Sanitization (D2)

`sanitize_component(s)`: for each character —

- ASCII letter/digit/`_`/`.`/`-` → kept;
- Unicode dash set `U+2010, U+2011, U+2012, U+2013, U+2014, U+2015, U+2212` → ASCII `-`;
- anything else → `_`.

Applied to the `{model}` and `{prompt}` substituted values (per spec §5.3; the prompt
value is numeric so this is a no-op in practice). The model name is passed to the backend
**verbatim** — sanitization is filename-only.

### 6.4 Final checks

The assembled filename must be non-empty and not `.`/`..`; it must contain no `/`
(guaranteed by 6.1/6.3, re-checked defensively). Path is `out_dir / filename`.

---

## 7. Backend integration

### 7.1 Connectivity check

In generation mode (not `--list`, not `--dry-run`), before the first request:
`GET {base}/v1/models`.

- Any HTTP response (even 4xx/5xx) ⇒ service reachable; response body ignored.
- Connection-level failure (`URLError`/`OSError`) ⇒ exit 5:
  `cannot reach Lemonade backend at {base} — is lemond running? Check --base-url.`
- Uses the same `--timeout` (0 ⇒ no timeout).

### 7.2 Generation request

`POST {base}/api/v1/images/generations`, `Content-Type: application/json`.

Body keys, in this order (only non-`None` optional keys are included):

```json
{"model": …, "prompt": …, "size": …?, "n": count, "response_format": "b64_json",
 "steps": …?, "cfg_scale": …?, "seed": …}
```

`seed` is **always present** (spec R13): `--seed N` (N ≥ 0) ⇒ `N` verbatim; omitted ⇒
`secrets.randbelow(2**31)` (stdlib, crypto‑grade), a fresh value per request; N < 0 ⇒ `N`
verbatim (backend randomiser). One request per (prompt, model) pair with `n = --count`
(spec R6).

### 7.3 Response handling

- **200 + `data` list**: process entries in order. Each entry: `b64_json` (required —
  missing/undecodable ⇒ that image is failed, others continue), optional `index`,
  optional `generation_info` (surfaced in progress off, included in JSON records).
  If the backend returns **fewer than n** images, exactly the returned count is written
  (global `image_idx` advances only for processed images); this is noted in the summary
  (`succeeded` reflects actual files).
- **Non-200**: parse `error.message` (fall back to raw body / status text) → the whole
  batch for that (prompt, model) pair fails; remaining models continue (spec §7.3).
- **Connection-level failure mid-run** (e.g. lemond dies between batches): exit 5
  immediately (spec §7.3 treats "connection cannot be established" as fatal).

### 7.4 File writing

`base64.b64decode` → bytes written atomically-enough via `open(path, "wb")` (v1: plain
write, no temp+rename — single process, no concurrent writers per spec §3.1). The out dir
is created (`mkdir -p` semantics) before any write. Write failure ⇒ that image failed
(OSError), run continues, exit 4 overall. With `--exact`, the (possibly cropped) bytes are
what get written (§7.5).

### 7.5 Exact‑size crop (`--exact`, R15)

Runs only when `--exact` is set (validated to require `--size`, §4.2). After each image's
bytes are decoded (before writing):

- Parse the PNG header: `width`/`height` at bytes 16–23 of `IHDR`; also grab the bit depth
  (byte 24) and color type (byte 25), and the interlace method (byte 28) from `IHDR`.
- **Crop decision** (per spec §5.4):
  - `Aw == W and Ah == H` → write as‑is (`cropped: false`);
  - `Aw ≥ W and Ah ≥ H` → center crop: `x0 = (Aw−W)//2`, `y0 = (Ah−H)//2`, keep
    `[x0, x0+W) × [y0, y0+H)` (`cropped: true`); progress line gains
    `(WxH, cropped from AwxH)`;
  - else — either edge < requested, **or** the PNG is uncroppable (unsupported flavor
    per the decode rules below) → **warning** on stderr via the error channel (never
    `--quiet`‑suppressed):
    `[model] prompt P image B: WARNING: <reason> — saved as‑is`, where `<reason>` is
    `backend returned AwxH, smaller than exact WxH` or
    `unsupported PNG for --exact (<detail>)`; write as‑is, `cropped: false`, **not**
    a failure. Croppability is only checked when a crop is actually needed, so an
    uncroppable PNG that is already exactly WxH still passes through untouched.
- **Decode for cropping** — stdlib only (`struct` + `zlib` + `binascii`), 8‑bit, non‑
  interlaced, color types 0/2/4/6:
  1. verify `\x89PNG\r\n\x1a\n` signature and walk chunks; anything else (16‑bit, palette,
     interlaced, truncated) is **uncroppable** → warning path above (save as‑is), never a
     failure. The walk also collects every chunk other than `IHDR`/`IDAT`/`IEND` verbatim
     (raw bytes + CRC) so the re‑encode can re‑emit them (step 3);
  2. `zlib.decompress` `IDAT` (concatenated if multiple), then unfilter scanlines
     (None/Sub/Up/Average/Paeth; bpp = bytes per complete pixel: 1/2/3/4 for the color
     types above);
  3. keep the center rows/columns, re‑encode: `IHDR` (dimensions replaced; bit depth,
     color type and interlace method unchanged), then the collected non‑`IHDR`/`IDAT`/
     `IEND` chunks **verbatim** (raw bytes + CRC, original relative order), then a single
     new `IDAT` (scanlines filter type 0, zlib level 6), then `IEND`. Carried chunks stay
     valid because bit depth and color type are unchanged and none of them encodes
     dimensions; this is what keeps sd‑cpp's `parameters` `tEXt` chunk (prompt, seed,
     settings) readable by `riview`'s `i` info view after a crop. Only pixels and
     dimensions change.
- Cost: ~1–3 s per image at 1408×768 in pure Python (unfiltering is the hot part);
  scales with pixel count. Accepted in v1 (the backend already spent seconds–minutes on
  the same image).
- `--json`: the per‑image record carries `"cropped": true|false` (see §9.2).
- `--dry-run` (§10): request blocks unchanged (`size` verbatim); the header line gains
  `, exact WxH`.

---

## 8. Model enumeration (`--list`)

- Queries `GET {base-url}/api/v1/models?show_all=false` via `fetch_model_records` — the
  same models API the direct-mode pre-flight uses (§12.2), so `--list` names are by
  construction the names `--direct-sd` resolves. `show_all=false` returns exactly the
  downloaded models (the old `lemonade list` Local section was this API's data rendered
  by the CLI with `std::setw` — the display-width padding that made text parsing fragile
  disappears with the indirection).
- Per record: `name` = `id`, `recipe` = the record's `recipe` field (`-` when absent).
  `--recipe` filters on an exact match; default `sd-cpp` (D24, rev 1.7 — a bare `--list`
  shows exactly the models `--direct-sd` can run), `--recipe all` disables the filter.
  No matches ⇒ empty list (text: no lines;
  JSON: `{"models": []}`), exit 0.
- Unreachable service ⇒ exit **5** (same as generation mode). The `--lemonade-cmd` option
  is removed — the CLI binary itself was only an HTTP client to this same endpoint.
- Text output, one line per model: `<display-name>  (<recipe>)` (two spaces, per spec).
- `--list --json` output (single JSON object on stdout):
  `{"models": [{"name": "…", "recipe": "…"}, …]}`.

---

## 9. Execution orchestration

```
prompts = collect_prompts(...)             # full list, in order
if start >= len(prompts): exit 3           # NoWorkError, §5.1
timestamp = now(UTC)                       # once, D3
planned = (len(prompts) - start) * len(models) * count
succeeded = failed = 0
global_idx = start * len(models) * count   # skipped prompts reserve slots (D8)
for prompt_idx, prompt in enumerate(prompts):
    if prompt_idx < start: continue        # ignored: no request/record/progress
    for model_idx, model in enumerate(models):
        try: data = post_generation(model, prompt, n=count, …)
        except BackendUnreachable: log; exit 5            # fatal, spec §7.3
        except BackendError as e:
            failed += count                               # whole batch lost
            record(status=error, batch_idx=null, image_idx=null, error=e)
            continue
        for batch_idx, entry in enumerate(data):
            name = render_filename(model_idx, prompt_idx, batch_idx, global_idx)
            try: write file; succeeded += 1; status ok
            except (decode/write) as e: failed += 1; status error
            global_idx += 1
exit = OK if failed == 0 else BACKEND_ERR
```

- Outer loop = prompt, inner loop = model ⇒ spec §5.1 ("one request per model", models in
  the order given) and §4.3 ("for each prompt … one request per model") coincide.
- `model_idx`/`prompt_idx` are the 0-based list positions; because the inner/outer loops
  always restart at 0, their "resets" are structural.
- Total images in a run = `#prompts × #models × count`; `image_idx` runs 0 … total−1.
  With `--start S`, `planned` counts only the remaining images and `image_idx` starts at
  `S × #models × count` (D8).

### 9.1 Stderr progress (suppressed by `--quiet` except the `--verbose` prompt text, D10; errors always printed)

```
rigen: [1/12 (8%)] SD-1.5 prompt 0/1: requesting 2 image(s)
rigen: [1/12 (8%) 00:00:44 remaining] wrote SD-1.5_0_0.png
rigen: [2/12 (16%) 00:00:42 remaining] wrote SD-1.5_0_1.png
rigen: [3/12 (25%) 00:00:42 remaining] AmazingRender-XL-v14 prompt 0/1: requesting 2 image(s)
…
rigen: done: 12/12 images written to /abs/out          # exit 0
# on partial failure:
rigen: [SD-1.5] prompt 0: FAILED: unknown model 'SD-1.5'
rigen: done: 10/12 images written to /abs/out (2 failed)   # exit 4
```

Prefix `[k/total (p%)]` counts images written so far + current image (best-effort
ordering); `p = 100 * k // total` — integer percent, floored, so the last progress line
reads exactly `100%`.

ETA: with `c` images accounted for since run start (written or failed) and elapsed wall
time `e`, the estimate is `(e / c) × (total − c)` — average wall time per image times
the images left, rounded to the nearest second, formatted `HH:MM:SS` (hours unbounded).
Wall time includes request, decode, and write, not only backend generation. The ETA is
omitted until `c ≥ 1`; on a `wrote` line the just-written image counts as accounted for.
With `--start S`, `total` is the remaining image count and the prompt counter is shown in
full-list coordinates (e.g. `prompt 2/3` when resuming at 2 of 4 prompts).

`--verbose`: before each model's request, the current prompt text is additionally printed
via `Progress.say_wrapped` — wrapped at 120 columns (word boundary preferred, hard break
otherwise), every physical line prefixed ` > `. Deliberately **not** suppressed by
`--quiet` (D10): `--quiet --verbose` hides the progress lines while the prompts remain
visible. Errors are never suppressed.

### 9.2 Stdout JSON stream (`--json`, D5) — NDJSON

Per image (planned-image granularity; `batch_idx`/`image_idx` null on whole-batch failure):

```json
{"type":"image","model":"SD-1.5","model_idx":0,"prompt":"…","prompt_idx":0,"batch_idx":0,"image_idx":0,"file":"/abs/out/SD-1.5_0_0.png","status":"ok","error":null,"generation_info":{"seed":42},"cropped":false}
```

`file` is the absolute path; `generation_info` is `null` when absent; `cropped` is
`true` only when `--exact` actually cropped the image (§7.5) — `false` when the flag is
off or no crop was needed (incl. the too‑small saved‑as‑is case). Final summary:

```json
{"type":"summary","planned":12,"succeeded":12,"failed":0,"start":0,"out_dir":"/abs/out","exit_code":0}
```

`start` is the applied `--start` value (0 when not given); with `--start S`, `planned`
counts only the run window. The next resume index is derived from the per-image records
(one more than the `prompt_idx` of the last fully completed prompt), not from
`planned`/`succeeded`.

`--json` changes only stdout; progress remains on stderr (see `--quiet`).

### 9.3 Interrupt handling (Ctrl+C, R14)

Messages (spec §4.5):

- First Ctrl+C → `rigen: interrupt requested - exiting after current generation (Ctrl+C again to abort immediately)`
- Second Ctrl+C → `rigen: aborting immediately, discarding current generation`
- Graceful stop line (in place of `done:`): `rigen: stopping after interrupt: {succeeded} of {total} planned images written to {out_dir}`

Mechanism (in `main()`, wrapping the connectivity check + `run_generation`):

- `signal.signal(SIGINT, handler)` is installed around the generation phase
  (connectivity check → end of the request loop); the previous handler is restored in a
  `finally`. Pre-generation phases keep the default handling (`main()`'s
  `except KeyboardInterrupt` → `rigen: interrupted`, 130).
- The handler is a closure over a small mutable state (`{"count": 0, "stop": False}`):
  - first call: print M1 directly to stderr — unconditionally, not via `Progress`, so
    `--quiet` never suppresses it — and set `stop = True`;
  - second (or later) call: print M2 to stderr, then `sys.exit(130)` — raising
    `SystemExit` in the main thread, even if it is blocked in a socket read.
- The in-flight HTTP read survives by **PEP 475**: after a non-raising signal handler
  returns, the interrupted blocking `recv` is retried, so the response is read to
  completion — no partial JSON, no torn connection. This is exactly why the handler sets
  a flag instead of raising `KeyboardInterrupt`, which would abort the read mid-response
  (the pre-1.2 behaviour).
- The request loop checks `stop` before each (prompt, model) request; when set, both
  loops exit. After the loop, if `stop`: exit code is **130** (regardless of
  `failed`), the stop line is printed via `Progress` (honours `--quiet`, like `done:`),
  and the `--json` summary is emitted as usual with `"exit_code": 130`.
- Immediate abort: `SystemExit` is not caught by the `except Exception` blocks; no
  summary line is emitted; the exit code is 130; the `finally` restores the SIGINT
  handler.
- Ctrl+C mid-write of the current batch: the handler sets the flag, the remaining writes
  finish (fast, non-socket), the stop applies before the next request — the request is
  the unit of "current generation" (§4.5).

---

## 10. Dry run (`--dry-run`)

After validation & prompt collection, before any network activity, print to stdout:

```
# dry-run: 2 request(s), 4 image(s) planned (base http://127.0.0.1:13305)
## POST http://127.0.0.1:13305/api/v1/images/generations
{
  "model": "SD-1.5",
  "prompt": "A fox …",
  "size": "1024x1024",
  "n": 2,
  "response_format": "b64_json",
  "seed": 42
}
…
```

One block per (prompt, model) request in execution order, skipping prompts with index <
`--start` (spec §4.4). No files, no sockets, exit 0. With `--start S > 0` the header
carries the run window instead of a bare base URL:

```
# dry-run: 2 request(s), 4 image(s) planned (base http://127.0.0.1:13305, start 2 of 6 prompts)
```

(`--json` does not alter dry-run output in v1.)

---

## 11. Testing strategy (mirrors spec §11)

`tests/mock_lemond.py` — stdlib `http.server` fake backend on a test-chosen port:

- `GET /v1/models` → 200 (reachable).
- `POST /api/v1/images/generations` → validates the body:
  - unknown `model` → 400 `{"error":{"message":"unknown model: …",…}}`
  - empty `prompt` → 400
  - otherwise → 200 with `n` entries, each `b64_json` = a real 1×1 PNG whose pixel is a
    deterministic function of (model, prompt, index) — so tests can assert *distinct*
    decoded content; `generation_info` echoes the request.
  - env knobs: `RIGEN_MOCK_SHORT=1` (return 1 image even if n>1), `RIGEN_MOCK_FAIL=1`
    (500 every request).
  - appends each request body (one JSON line) to a log file so tests can assert request
    counts and that dry-run made none.
  - control flag: `DELAY <ms>` — the next generations request sleeps that many ms before
    responding (interrupt tests, spec §11 cases 17–18).
  - control flag: `SIZE WxH` — the generations response is a real W×H PNG with
    deterministic per‑pixel colors (exact‑size tests, spec §11 cases 19–20). The RGB
    variant also carries a `tEXt` chunk (key `parameters`, value `mock WxH`, e.g.
    `mock 8x6`) so tests can assert the chunk survives cropping verbatim.
  - control flag: `PALETTE` — with `SIZE`, the PNG is encoded with color type 3 (palette)
    instead of RGB, to exercise the uncroppable‑flavor path.
  - direct-mode support: `GET /api/v1/models` serves a configurable metadata catalog
    (builtin entries with `org/repo:file` checkpoints, user entries with absolute paths,
    `downloaded`/`components` flags) so direct-mode pre-flight (§12.2) and `--list` (§8)
    can be exercised against the same source.

`tests/fake_sd_server.py` — stdlib `http.server` fake sd-server for direct-mode tests (§12): accepts (and logs) `--listen-port P -m PATH`; `GET /` → 200; `POST /sdapi/v1/txt2img` validates the body (steps/cfg/size/seed echoed into `parameters`); control flags: `DELAY <ms>` sleeps before responding, `STEPS N` sets the progress-ramp length, `PREVIEW 1` serves a tiny deterministic JPEG as `current_image` while delayed, `FAIL 1` → 500; during a delay `GET /sdapi/v1/progress` reports a live `k/N` ramp derived from elapsed time; the response carries one `images[]` entry per `batch_size` (1×1 PNGs, distinct per (model, prompt, index) like the lemond mock). Its request log gains `START <model>`/`STOP <model>` lifecycle lines so tests can assert model-major ordering and per-model server restarts.

`tests/test_rigen.py` — `unittest`, invokes `./rigen` as a subprocess against the mock:

1. happy path: 1 model, count 2 → 2 valid PNGs (signature + size), exit 0
2. multi-model: 2 models, count 1 → 2 files, correct default names
3. batch: count 3 → exactly 3 files/model, distinct pixel content (no dupes/gaps)
4. unknown model (alone and mixed) → exit 4, stderr message, partial success kept
5. dead `--base-url` port → exit 5, message
6. `--list` via fake lemonade (default: sd-cpp models only; `--recipe all` lists every
   recipe; `--recipe` filter, `--json` shape)
7. `--dry-run` → stdout contains request, no files, mock log empty, exit 0
8. `--json` → every stdout line valid JSON; image records have `file`+`status`; summary last
9. filename safety: U+2011 model → `AmazingRender-XL-v14_…png`; `bad/name` model → `bad_name_…`
10. stdin: 3 prompts w/ blanks + trailing newline → exact file count; empty stdin → exit 3;
    TTY stdin (via `pty`) without `--prompt` → exit 2
11. `--fmt` indices: 2 prompts × 2 models × 2 count with all four reset scopes → exact
    expected filenames; unknown `{foo}` → exit 2; `{image_idx:04d}` padding;
    literal `/` in fmt → exit 2
12. validation: `--count 0`, `--size 1024x0`/`1024`, missing `--model`, empty `--prompt` → exit 2
13. `--start`: 4 stdin prompts, `--start 2`, 1 model, `--count 1` → exactly 2 files with
    full-list names (`SD-1.5_2_0.png`, `SD-1.5_3_0.png`), exit 0, and the mock request log
    holds only prompts 2 and 3. `--start 4` / `--start 5` → exit 3, no files. `--start -1`
    → exit 2. `--prompt` + `--start 1` → exit 3; `--prompt` + `--start 0` → normal run.
    `--start 2 --dry-run` → header shows the run window, only 2 request blocks, no files,
    mock log empty. `--start 2 --json` → `prompt_idx`/`image_idx` are 2, 3 and the summary
    carries `"start": 2`.
14. `--verbose`: stderr contains the wrapped prompt text (` > ` prefix) before each
    request; absent without the flag; `--quiet --verbose` → progress lines hidden,
    prompt text still printed (D10).
15. Progress percent: a 3-image run's stderr shows `[1/3 (33%)]` on the first requesting
    and wrote lines up to `[3/3 (100%)]` on the last; with `--start 2` of 4 prompts the
    percent is over the remaining window (`[1/2 (50%)]` to `[2/2 (100%)]`).
16. ETA: on a 3-image run the first line carries no `remaining` token; every later line
    does (`HH:MM:SS`, tiny values under the mock); with `--start` the ETA is over the
    remaining window.
17. Seed policy (R13): the mock request log always shows `seed` — `--seed 7` ⇒ 7;
    `--seed -1` ⇒ -1 verbatim (both existing cases, unchanged); `--seed` omitted ⇒
    integer ≥ 0, different across two runs (new case).
18. Interrupt handling (R14, §9.3): with the mock's `DELAY 3000` control, SIGINT ~400 ms
    after the request starts → (a) single SIGINT: exit 130 only after the response, the
    in-flight file is written, the mock log holds exactly that one request, stderr shows
    M1 and the stopping line but not M2; (b) a second SIGINT ~300 ms later: exit 130
    well before the 3 s delay elapses, no file, stderr shows M2, no `--json` summary.
    SIGINT between requests (no `DELAY`, none in flight) → the next request never starts,
    exit 130.
19. Exact size (R15, §7.5): with the mock's `SIZE 8x6` control, `--size 6x4 --exact` →
    file is exactly 6×4 with the mock's center 6×4 pixels (decoded and compared); request
    log shows `"size": "6x4"` verbatim; progress line mentions the crop; the cropped file
    carries the mock's `parameters` `tEXt` chunk verbatim; `--json` record has
    `"cropped": true`. Matching size (`--size 8x6 --exact`, `SIZE 8x6`) → byte‑
    identical pass‑through, `"cropped": false`. Too small (`--size 12x12 --exact`,
    `SIZE 8x6`) → exit 0, 8×6 file as‑is, “smaller than exact” warning on stderr, no
    failure. `--exact` without `--size` → exit 2 before any network activity.
    Uncroppable flavor: `SIZE 8x6 PALETTE` with `--size 6x4 --exact` → exit 0, file
    byte‑identical to the palette PNG (color type 3 preserved), stderr shows the
    “unsupported PNG” warning, no failure.

Direct-mode cases (spec §11 cases 21–27): happy path and request mapping (§12.4);
model resolution (§12.2, against a mock `/api/v1/models` metadata payload served by
`mock_lemond.py` — builtin entries with `org/repo:file` checkpoints resolved in an
`HF_HOME` fixture cache, user entries with absolute paths, plus non-`sd-cpp` / not-
downloaded / unknown-role / unresolvable-component / unreachable-API failure cases); server lifecycle
(`--listen-port` + role-mapped argv, `LD_LIBRARY_PATH` contents, one instance per model with
`START`/`STOP` lifecycle lines, SIGTERM reaped, no orphans; missing binary ⇒ exit 5);
sampling progress cadence (TTY vs pipe, `--quiet`, `--json` unchanged); preview
overwrite-in-place and removal on settle/failure/abort; `--preview` without
`--direct-sd` ⇒ exit 2; interrupt paths (graceful/abort, no orphan processes); model-
major ordering with unchanged filenames/indices; dry-run in direct mode shows the
resolved `sd-server` command line and SDAPI request bodies without starting anything.

**The GPU-busy gate (the owner's request, 2026‑12‑24):** while GPU-side work is
live, the suite's runs are meaningless — and its subprocess load perturbs the live
work in return (the incident: the suite ran during a live generation, failed one
test, and gave no hint why). At suite start a one-shot scan detects foreign GPU-side
tasks — any `rigen` generation process (none of the suite's own exist yet at gate
time, and the pattern cannot match the runner: "test_rigen" has no `/` or space
before "rigen"), any `_sd-poll` progress poller, and — via `rocm-smi --showpids` —
any GPU compute process OTHER than the resident `sd-server` backend (a generation
in flight runs *inside* sd‑server and is invisible there, hence the process
patterns). When anything is found, both test classes are `unittest.skipIf`-gated:
147 tests report as skipped with the reason (`GPU busy: rigen pid N`), a stderr
banner names every offending task (kind, pid, truncated command line) and states
"NOT RUN — no verdict", and the whole run completes in well under a second —
zero perturbation of the live work.

**The Vulkan finding (the owner's live experiment, same day):** with the sd-server
generation running, the owner loaded Gemma‑4‑12B (GGUF) in the VULKAN llamacpp
build beside it — the `llama-server` process appeared NOWHERE in the KFD table
(a vulkan compute process never registers there), while holding the GPU. The scan
therefore also matches the non-sd-cpp backend server binaries BY NAME —
`llama-server` and `thenoise` (the actual binaries under `/var/cache/lemonade/bin/…`),
word-boundary anchored (`(^|[ /])…( |$)`) so the runner can never self-match and
path fragments cannot match. `sd-server` stays deliberately unmatched by name:
the resident HIP backend would false-gate every run (the KFD exemption covers it,
and a rigen-driven vulkan-flavored sd-server is caught by the `rigen` pattern).
The gate's own tests (`TestGpuGate`: pattern safety (including the sd-server
non-match), the KFD-table parse with the backend exemption, the memory-threshold
logic, the sysfs scan shape, a live decoy generation detected and released) are
NEVER gated — they must run exactly when everything else cannot.

**The MEMORY signal (the owner's rule, same day):** busy when MORE than
`GPU_MEM_BUSY_PCT` = 20 % of the card's available memory is in use — read from
`/sys/class/drm/cardN/device/mem_info_{vram,gtt}_{used,total}`, summed vram + gtt
per card. The sum is deliberate: on THIS box (a gfx1150 Strix Halo iGPU) the
dedicated VRAM carve is only 512 MiB and its own accounting reads ~102 % used
while idle, while the models live in GTT (the live measurement with the
sd-server model + the Gemma llama-server read 36.2/48.5 GiB = 75 %); on a dGPU
the models sit in VRAM. The sum covers both topologies with one rule, and 20 %
of the 48.5-GiB pool is ~9.7 GiB — desktop-only states sit at a few percent,
any loaded model crosses the line. The reading is attribution-free (it cannot
say WHICH process) but the name patterns and the KFD table already provide the
who; the memory signal catches anything the names miss. Retune only if the idle
baseline creeps toward the line: `cat /sys/class/drm/card*/device/mem_info_
{vram,gtt}_used` when the GPU is free. A generation started mid-run is not
re-checked (advisory gate; check before long runs).

Backend-flavor cases (spec §11 cases 30–32, rev 1.7): the mock gains
`GET /v1/models/<id>/options` serving a per-model options document (absent entries ⇒
404) and a `/api/v1/system-info` document for the global fallback flavor; a fixture
install tree (flat `vulkan/sd-server` + `rocm-stable/build/bin/sd-server`,
both the fake server) is wired in via the D22 env hook
(`RIGEN_LEMONADE_BIN_DIR`). Assertions cover: the per-model
binary choice (the fake server's START argv carries the winning binary path — flat vulkan
for an overridden model, `rocm-stable/build/bin` for the rest), the stderr flavor lines
(including the fallback note for an uninstalled flavor such as `cuda`), the exit-4
pre-flight failure when no probe candidate exists (message lists the tried paths, other
models still generated), 404 tolerance (global fallback, no error), and the dry-run
per-model `## sd-server:` lines. An explicit `--sd-server` keeps precedence and skips the
metadata queries (existing tests keep passing unchanged). `--sd-args` (spec case 33): the
vulkan default pair appears in the fake server's START argv (after the checkpoint flags),
the rocm one gets none; an explicit value replaces the flavor default on both; `''`
disables the vulkan default; the stderr line shows the effective extra flags; dry-run
reflects them; without `--direct-sd` → exit 2.

Plus a live smoke test (manual): `./rigen --list` and one real 1-image generation against
the running local `lemond` into a scratch dir — plus, once implemented, one real
`--direct-sd --preview` generation against the installed `sd-server` (verified manually
during the design phase: ROCm device detected, ~1.6 s/step, progress ramp and preview
file observed).

---

## 12. Direct mode (`--direct-sd`, spec §6.6–6.10)

Goal: per-image sampling progress (R17) and live preview files (R18) on the **installed**
lemond software, without waiting for upstream. The lemond HTTP path stays the default and
is untouched; direct mode is opt-in and self-contained (no new config, no threads).

### 12.1 Verified facts this design rests on

All verified live against the installed `sd-server` (`master-957-90e86d1`, AMD 890M /
gfx1150, 2026-12-03):

- `GET /sdapi/v1/progress` reports a clean `0→1` ramp (`state.sampling_step/steps`,
  `state.job_no/job_count`) for a **synchronously submitted SDAPI** request — and reports
  zeros when the generation was submitted via the OpenAI route (what lemond drives). The
  build's async-jobs API carries no progress at all (`progress: null`), and there is no
  `/sdapi/v1/interrupt`. ⇒ SDAPI submit + progress polling is the only working
  combination on the current binary.
- The submit is blocking, so the poller must be a separate execution context. A
  **subprocess** poller (re-exec of rigen with a private flag) keeps rigen threadless
  (D12): the main thread still owns the long POST, so R14's PEP 475 interrupt behaviour
  is unchanged.
- The binary runs standalone once `LD_LIBRARY_PATH` contains the TheRock runtime dirs
  (`runtime_paths.txt`) plus its own directory: `ggml_cuda_init: found 1 ROCm devices …
  gfx1150`, ~1.6 s/step vs ~10 s/step CPU fallback without the env.
- lemond's models API (`GET /api/v1/models`) returns full records for **both** builtin
  sd-cpp models (`checkpoint` = HuggingFace spec `org/repo:file`, e.g.
  `stabilityai/sd-turbo:sd_turbo.safetensors`) and user-installed ones (`checkpoint` =
  absolute path), each with `recipe_options` (steps/cfg/size) and a `downloaded` flag —
  exactly the inputs direct mode needs. lemond's own HF-cache lookup
  (`models--<org>--<repo>`, active snapshot from `refs/main`) is small and documented
  (`hf_cache_util.h`), so mirroring it is low-risk.

Verified live for rev 1.7 (2026-12-20/21, lemond on this install):

- lemond exposes **per-model recipe options**: `GET /v1/models/<id>/options` (read-only)
  returns `{defaults, effective, saved, model_name, recipe, resolved_ctx_size}`; the
  `effective` layer carries `sd-cpp_backend` — the layered resolution lemond applies for
  a load (request options → the model's saved `recipe_options.json` entry → registry
  defaults → global `config.json` → builtin default), minus the request layer. `POST`/
  `DELETE` on the same path manage the saved layer (rigen never writes). Verified:
  `<id>` shows `effective.sd-cpp_backend = "rocm"` before the override
  (inherited from the global config) and `vulkan` in `effective` and `saved` after
  `POST {"sd-cpp_backend": "vulkan"}`.
- The per-model backend changes **lemond's own launch**: with the override saved,
  `POST /v1/load` for Z-Image-ZOMG-1.5 spawned `/var/cache/lemonade/bin/sd-cpp/vulkan/sd-server`
  — the **flat** layout, shared libraries alongside — with the journal line
  `Starting server on port 8001 (backend: vulkan)` and lemond's own Vulkan workarounds
  (`--vae-tiling --diffusion-fa`). The model was unloaded again after the check. A ROCm
  load the day before logged no workaround line — the pair is Vulkan-specific, lemond-
  internal policy, and the ROCm sd.cpp build (master-1117) does not even list these flags
  in that form; rigen therefore does not replicate them (§12.8, open measurement point).
- Install layouts differ per flavor on this install: `rocm-stable` lives under
  `build/bin/`; `vulkan` and `cpu` are flat (`…/sd-cpp/<flavor>/sd-server`). The old
  single-layout probe could not have found the vulkan binary at all. `/api/v1/system-info`
  reports `selectable_backend: true` for `sd-cpp` with backends
  `cpu/cuda/metal/rocm/vulkan` (installed here: `rocm-stable`, `vulkan`, `cpu`).
- Motivation (measured): the identical 10-model suite on both backends shows a strong
  model-family × backend interaction — Krea-2 (Qwen-Image) FP8 ≈ 2.1–2.4× faster on ROCm;
  Z-Image BF16/FP8 ≈ 1.8–2.2× faster on Vulkan; Q8_0 GGUF ≈ backend-neutral
  (`/home/pi/lemonade-work/model-comparison.md`). A direct mode pinned to the global
  flavor would therefore run several models on the wrong backend.
- The **global fallback flavor is available over HTTP**: `/api/v1/system-info` reports
  `recipes.sd-cpp.default_backend = "rocm"` — matching `config.json`'s `sdcpp.backend`
  (cross-check: `llamacpp` → `vulkan`). Its documented semantics are install-aware ("the
  one set in `config.json`, else the first in preference order that this system's devices
  can run, favoring an installed one"), so rigen needs no filesystem read of lemonade
  state at all; an absent field ⇒ the static probe order.

### 12.2 Pre-flight (model records + per-model flavor/binary/env discovery)

1. Model records (D15): `GET {base-url}/api/v1/models` — one of two read-only lemond
   contacts in direct mode. Resolve each requested model (exact id, then with
   a leading `user.` stripped); require `recipe == "sd-cpp"`, `downloaded`, and an empty
   `components` list. A record's checkpoints are either a plain `checkpoint` (absolute
   path for user models — used verbatim; or an HF spec `org/repo:file` for builtins —
   resolved below) or a role-mapped `checkpoints` dict (`main`, `text_encoder`, `t5xxl`,
   `vae` — every role's value resolved exactly like a plain checkpoint; unknown roles
   fail the model; D21). Unresolvable models are reported as failed for that model
   (exit-4 semantics) before anything starts; an unreachable models API is fatal (exit 5).
2. Builtin HF-spec resolution (mirroring lemond's `hf_cache`): split the spec at the
   last `:` into repo id and filename; cache dir `models--<org>--<repo>`; active
   snapshot from `<dir>/refs/main` (`snapshots/<rev>/<file>`), falling back to the
   newest snapshot containing the file. Cache-root candidates — the first containing
   the model dir wins: `$HF_HUB_CACHE`, `$HF_HOME/hub`, `~/.cache/huggingface/hub`,
   `/var/cache/huggingface/hub` (lemond's service cache on this install). No hit ⇒ that
   model fails with a "not found in the HuggingFace cache" message. (If lemond is
   configured with a custom models dir, the operator can point `HF_HUB_CACHE` at it.)
3. Per-model backend option (D16, rev 1.7): for every resolved model,
   `fetch_model_backend(base_url, model, timeout)` queries
   `GET {base-url}/v1/models/<id>/options` (id URL-path-quoted) and returns the
   **effective** `sd-cpp_backend` value; HTTP 404 or a missing/empty key returns `None`
   (older lemond / no override — the global preference applies, silently); any other
   non-200 or connection-level failure raises `BackendUnreachable` (fatal, exit 5) —
   same infrastructure semantics as the models-metadata query. With an explicit
   `--sd-server`, the options query is skipped entirely (the override wins for all
   models).
4. Binary discovery (D16, per model): `flavor_probe_order(backend, default_backend)` builds
   the deduplicated probe order — the model's flavor family first (per the
   `FLAVOR_ALIASES` map: `rocm` → `rocm`, `rocm-stable`; `vulkan` → `vulkan`;
   `cpu` → `cpu`; anything else/`None` contributes nothing), then the global fallback
   flavor (`fetch_default_backend(base_url, timeout)` — one `GET /api/v1/system-info` per
   pre-flight, reading `recipes.sd-cpp.default_backend`; HTTP 404 or a missing value ⇒
   `None`; transport-level failure ⇒ fatal, exit 5), then the static order
   `rocm-stable`/`vulkan`/`cpu`. `_resolve_flavor` probes **both install layouts** per flavor —
   `…/sd-cpp/<flavor>/build/bin/sd-server` and the flat `…/sd-cpp/<flavor>/sd-server` —
   and returns the first existing `(path, flavor)`. No hit for a model ⇒ that model
   fails in pre-flight (exit-4 semantics) with every tried path in the message;
   `discover_sd_server(explicit)` keeps the global-order behavior for the `--sd-server`
   override and for any non-per-model caller. The launch argv ends with the `--sd-args`
   tokens (D23): `shlex.split(args.sd_args)` when the option is given (even empty), else
   `shlex.split(FLAVOR_DEFAULT_ARGS.get(flavor, ""))` — empty for `rocm`/`cpu`,
   `--diffusion-fa --vae-tiling` for `vulkan`.
5. Environment (D16): per resolved flavor — for ROCm flavors, prepend every existing
   directory from `…/bin/therock-wheels/*/runtime_paths.txt` (glob — arch/version-agnostic)
   plus the binary's directory to `LD_LIBRARY_PATH`; nothing extra for `vulkan`/`cpu`.
   The env is cached per flavor for the run (identical binaries share one env dict).
6. Port: bind `127.0.0.1:0`, read the assigned port, close the socket (small race
   accepted).

### 12.3 Server lifecycle (model-major, D13)

Per model, in `--model` order, with the model's resolved binary, environment and extra
args (D16/D23, rev 1.7): `Popen([sd_server, "--listen-port", str(port), *argv_tail,
*extra_args],
env=…, start_new_session=True)` where `argv_tail` is the checkpoint role mapping (D21):
`["-m", file]` for a single-file checkpoint, else `["--diffusion-model", main]` plus one
flag per component role (`text_encoder` → `--llm`, `t5xxl` → `--t5xxl`, `vae` → `--vae`,
canonical role order). The server is deliberately **shielded** from the terminal's process
group so a Ctrl+C cannot kill it out from under the R14 graceful path (§12.5); rigen stops
it explicitly on every exit path. Readiness: poll `GET /` until any HTTP status, 600 s cap,
checking child liveness; failure ⇒ exit 5 (SIGTERM best-effort). After the model's last
prompt: `SIGTERM` → `wait(timeout)` → `SIGKILL` fallback → reap.
No idle handling: the instance lives exactly as long as its model's prompts (sequential
execution, spec §3.1, makes this safe). `run_generation`'s existing `finally` sweeps up
a still-running instance on error paths.

### 12.4 Request, poller, preview, settle

- Request body per spec §6.9 (`urllib` POST; `--timeout` applies, 0 ⇒ no limit).
- Poller: `Popen([sys.executable, os.path.abspath(argv[0]), "--_sd-poll", str(port),
  preview_or_dash, label], start_new_session=True)` (D20). `label` is the current `[x/y (z%) …]` prefix string,
  recomputed by the parent per request — the poller stays stateless. The hidden flag is
  recognized by the parser but suppressed from `--help`; in poller mode `main()`
  dispatches straight to `poll_sdapi_progress()` and never runs the normal flow.
- Poll loop: every 0.5 s, `GET /sdapi/v1/progress` (`skip_current_image=true` unless
  `--preview`); line format per spec §6.10 — on a TTY, `\r` in-place update; on a pipe,
  only when the integer percentage crosses a multiple of 10 or `job_no` changes. The
  line carries an ETA suffix (`M:SS left`, `H:MM:SS` at or over an hour) once ≥ 2 s
  have elapsed and ≥ 5 % of the request is done — linear extrapolation
  `elapsed × (1 − frac)/frac` with `frac = (job_no + progress)/job_count`, anchored at
  poller start. The server's progress is step-quantized, so the formula is re-evaluated
  only when the unit counter `job_no × steps + step` advances (flip = midpoint of the
  bracketing polls). The countdown is then re-timed, never jumped: forecast the next
  flip (exponential average of observed inter-step intervals, seeded from the average
  rate) and the base's line value there (`base − interval`), and glide linearly from
  the displayed value to that forecast over the interval — faster than 1 s/s when
  running high, slower or briefly upward when the system slows; 1 s/s after the
  forecast flip; clamped at 0; suppressed at 100 % (decode tail); `eta_relative`
  ignored (always 0 on the installed build; D19). On a TTY the line is rewritten only
  when its rendered text changes.
  Preview: decode `current_image` (base64 → JPEG bytes) → write to the
  **preview file** `<out>/<first>.preview.jpg` (temp file + `os.replace`, the one place
  direct mode writes via replace), **throttled to ≥ 3.0 s between writes**
  (`PREVIEW_WRITE_INTERVAL_S`; first frame immediate), identical frames skipped:
  riview displays a file only after its settle window (80 % of `--stable-ms`, default
  1.6 s) of quiet, and its live-mode hold (riview rev 1.9, R35 there) keeps the last
  frame on canvas while each rewrite settles — the single in-place file is the steady
  state (rev 1.4's two-buffer scheme was a compatibility measure for pre-1.9 riview;
  removed in rev 1.5; D14). Exit
  conditions: parent kill (the normal case, right after the response arrives), the
  parent disappearing entirely (`os.getppid` change — an orphaned poller therefore
  exits by itself and never writes anything but the preview file), or ≥ 30 consecutive
  connection failures (server gone).
- Settle: response arrives → stop poller (`terminate`/`kill` + reap) → decode/write the
  image files (§7.4 unchanged; SDAPI `images[i]` ≡ lemond `data[i].b64_json`) →
  `generation_info` = the SDAPI `parameters` echo (or `null`) → unlink the preview file
  (`missing_ok`). Every failure path unlinks it too (best effort).

### 12.5 Signals & interrupts

Both helper processes run in their **own session** (`start_new_session=True`, D20): the
`sd-server` (so the terminal signal cannot kill it out from under the graceful path) and,
since rev 1.6, the poller (so the graceful wait keeps its live output — before this rev the
poller sat in rigen's process group and died on the first Ctrl+C with its default handler,
silencing progress/ETA and freezing the preview for the remainder of the request). rigen's
R14 handler still governs the outcome: graceful ⇒ the interrupt message is printed and the
poller **keeps running** — sampling lines, ETA suffix and preview writes at the usual
cadence — until the in‑flight POST finishes (PEP 475), then settle (§12.4: poller stopped
before the final files are written, preview unlinked), stop line + `--json` summary, exit
130, no further requests; immediate abort (second Ctrl+C, `SystemExit`) ⇒ the `finally`
cleanup stops the server (`SIGTERM`, so the in‑flight generation dies with it) **and the
poller** (`stop_poller`), the preview is removed, exit 130. Because the installed build
lacks an interrupt endpoint, an aborted generation is lost — acceptable for a CLI stop-gap,
and in keeping with lemond mode's "discard the in‑flight response" rule (there the backend
wastes the work; here it is actually stopped). A terminal hangup (SIGHUP) is wired to the
same cleanup (exit code 130, no message); a parent killed outright leaves the poller to its
orphan guard (the `os.getppid` check), which exits it by itself.

### 12.6 Forward compatibility (not implemented in v1)

When lemond ships a newer sd-server pin, the same `--direct-sd` mode can probe
`GET /sdcpp/v1/capabilities` at startup and, if the jobs API advertises the progress
object (upstream #2303), switch to threadless `POST /sdcpp/v1/img_gen` +
`GET /sdcpp/v1/jobs/{id}` polling — gaining interruptible cancellation (#2190) without a
poller. When lemond itself gains progress passthrough (upstream issue #3121), lemond
mode regains parity and direct mode remains as the escape hatch. v1 implements neither
switch; the design merely avoids painting us into a corner.

### 12.7 Host access requirements (invoking user)

Direct mode runs `sd-server` as the invoking user — unlike lemond mode, where the
service does the GPU work and the client needs no special access. Verified on this
machine (`pi` ∈ `render` + `lemonade`):

- **`render` group: required.** The GPU device nodes are `root:render 0660`
  (`/dev/dri/renderD128`, `/dev/kfd`); `/dev/kfd` — the ROCm compute node — has no
  desktop-session (uaccess) ACL fallback, so group membership is the reliable grant.
  Without it, HIP init fails and sd-server may fall back to CPU inference silently
  (~10 s/step vs ~1.6 s/step observed).
- **Backend cache + model files: world-readable on standard installs**
  (`/var/cache/lemonade/bin` tree, `/var/cache/huggingface/hub`,
  `/var/cache/local-models`) — no extra group needed for binary, ROCm runtime, or
  checkpoint access.
- **No lemonade-state filesystem access (rev 1.7).** All metadata comes over HTTP —
  models, per-model options, system-info (`recipes.sd-cpp.default_backend`); the former
  `config.json` read (rev ≤ 1.6) is gone, so the `lemonade` group is no longer needed for
  direct mode at all.
- The models/options/system-info APIs are plain localhost HTTP — no filesystem access involved.

### 12.8 Open point: lemond's flavor-specific launch workarounds (not replicated)

When lemond launches the **vulkan** sd-server flavor it appends its own workaround pair,
`--vae-tiling --diffusion-fa` (journal: `Applying Vulkan SD workaround: …`; the ROCm
flavor gets no such line). Per the sd-server `--help`: `--vae-tiling` = VAE encode/decode
in spatial tiles (256×256 default) to reduce memory usage; `--diffusion-fa` = flash
attention for the diffusion model only (`--flash-attn off,diffusion=on`). Direct mode
deliberately does **not** replicate them: they are lemond-internal policy that may change
per version, and the installed builds differ (the ROCm sd.cpp build, master-1117, does
not list these flags in that form), so hardcoding per-flavor flags is brittle. The Vulkan
direct path was verified working without them (all 10 benchmark models generated).

**Open measurements** (GPU idle required; harness prepared at
`/home/pi/lemonade-work/vulkan-workaround-test/`):

1. **`--vae-tiling` memory effect** — peak RSS (`/proc/<pid>/status` VmHWM) and GTT/VRAM
   usage sampled during generation, with and without the flag, at 1024×1024 and a larger
   size (e.g. 1536×1536) where the VAE spike matters most.
2. **`--diffusion-fa` timing effect** — per-request wall time with and without the flag
   (fixed prompt/seed/steps), same models.

**Measured (2026-12-21, harness run; full table in
`/home/pi/lemonade-work/model-comparison.md`):** Z-Image-ZOMG-1.5 (BF16) and
LexiVision-Z-v1-FP8, 1024×1024, 9 steps, n=2; ZOMG additionally at 1536×1536 (n=1).
- `--diffusion-fa`: **timing-neutral** (ZOMG 250.5 s vs 251.0 s baseline — ±0 %;
  LexiVision within its ±5 % run noise) and GTT-peak-neutral. No reason to avoid it,
  none to expect speedups.
- `--vae-tiling`: GTT peak −1.9 GiB at 1024² (27.2 → 25.3, ZOMG; ≈0 on LexiVision) and
  **−6.5 GiB (−20 %) at 1536²** (32.7 → 26.3), for +4.8 % (1024²) / +1.5 % (1536²)
  wall time — the VAE stage is a tiny fraction of the total, so the tiling overhead is
  small while the memory saving scales with resolution.
- Net: lemond's pair is cheap (fa free, tiling ≤ 5 %) and buys resolution-scaled memory
  headroom.

**Decision (user, 2026-12-21): replicate by default via `--sd-args` (D23) — the open point
is closed.** The vulkan flavor default carries the pair (`--diffusion-fa --vae-tiling`);
rocm/cpu default to none; an explicit `--sd-args` overrides (empty disables). Direct-mode
vulkan runs therefore match lemond-driven runs by default, and the flag allows changing
the workarounds from the command line. Residual note: the defaults mirror lemond's
current policy; if lemond changes its workarounds, the rigen default may need to follow
(the code comment and this section track that).

## 13. Out of scope (v1)

Per spec §10: no img2img/inpaint, no cross-model concurrency, no model management, no
GUI/config, no streaming. A `--end` stop index and automatic resume (progress file) are
likewise out of scope — `--start` is always explicit (D9). Temp-file+rename atomicity and
a cross-model `--concurrency` flag are natural v2 follow-ups.

Direct mode additionally defers (§12.6): the jobs-API transport upgrade for newer
sd-server builds, running-job cancellation, collection recipes (non-empty `components`), and model switching
via `/sdapi/v1/options`. Also deferred (rev 1.7): lemond's `sd-cpp_device` (GPU
selection) — direct mode runs on the default device; per-model extra flags are handled
by `--sd-args` (D23) rather than the model record; lemond mode needs no change at all,
since the per-model backend and its launch policy apply transparently there. The §12.8
workaround question is closed by D23.

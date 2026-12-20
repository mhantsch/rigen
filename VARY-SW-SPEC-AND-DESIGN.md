# vary — Prompt-Spec Alternation Expander — Software Specification & Design

## Revision history

**Version agreement:** the spec and the software share a version scale —
spec rev 1.0 ↔ `vary` 1.0.0, and from here on 1.1 ↔ 1.1.0, 2.0 ↔ 2.0.0.
Every behaviour change bumps both together; the major numbers always agree.
Prose-only document edits do not force a rev bump — they append to the
current rev's history entry.

| Rev | Change |
|-----|--------|
| 0.1 | Initial draft — written **retroactively** (the tool shipped in rigen 1.0's deliverables with no dedicated spec; behaviour documented here is `vary` 1.0.0's, verified against the code). Spec ratified at 1.0. |
| 1.1 | **Stacked (nested) alternation groups + escape character — implemented as `vary` 1.1.0:** (a) a group's options may themselves contain groups; parsing is depth-aware and recursive; expansion is a depth-first, left-to-right walk (R8). Flat specs keep `vary` 1.0.0's output and order exactly — **unless the spec contains a backslash** (R5 amended; universal escaping changes those). (b) `\` **always escapes the next character** (R9): the pair contributes that one character as literal, non-structural text — the four A4 cases (`\{`, `\}`, `\|`, `\\`) plus every other; a literal backslash now requires `\\` (a documented behaviour change; owner-confirmed: no old prompts carry backslashes). (c) an unmatched `{` **and a stray `}`** each emit one warning line on stderr per occurrence — `vary: unmatched '{' at position N` (1-based), several errors → several lines — while the expansion still proceeds permissively (R6); the exit code is unaffected. Owner answers: A1/A2/A5/A6 confirmed as drafted; A4 amended into the escape feature; A3 amended into the stderr warning; B1 confirmed (a stray `}` warns too); B2 amended to the position-only format, several lines; B3 amended to universal escaping. Software at `vary` 1.1.0. |

## 1. Purpose

`vary` expands **alternation groups** in a prompt spec into multiple concrete
prompts: a spec such as `a {tall|short} man` yields `a tall man` and
`a short man`. Multiple groups produce their cartesian product; `-r` picks one
option per group at random instead. The tool exists to feed batch generation
into `rigen`:

```
vary "{red|blue} {car|truck}" | rigen -m SD-1.5 -n 1 --out ./out
```

`vary` is a standalone stdlib-only script in the repository root, separate
from `rigen` (which never expands braces in prompts — `rigen`'s `{...}`
placeholders are filename-template patterns only, rigen spec §6).

## 2. Glossary

| Term | Meaning |
|------|---------|
| **spec** | One prompt template: the arguments (joined with spaces) or one stdin line. |
| **group** | A `{a|b|c}` alternation: braces enclosing ≥ 1 options separated by `|`. |
| **option** | One `|`-separated choice inside a group, stripped of surrounding whitespace. May itself contain nested groups (rev 1.1). |
| **nested group** | A group appearing inside another group's option. |
| **leaf group** | A group with no nested groups of its own. |
| **branch** | One option of a group, with the whole subtree it contains. |
| **expansion** | One concrete prompt produced by choosing one branch per group. |

## 3. Functional requirements

- **R1 — Expansion (all revs):** each spec expands to **≥ 1** prompt. With no
  groups the output is the spec itself (trimmed? — no: verbatim, see R7).
  With groups, every combination of one branch per group is produced
  (cartesian product).
- **R2 — Group syntax (all revs):** a group is `{` … `}` whose content splits
  on top-level `|` into one or more options; each option is `strip()`ed.
  Empty options are legal (`{red||blue}` → three branches, one empty). An
  empty group `{}` is one empty option. `|` and `}`/`{` inside a nested group
  belong to that nested group, never to the parent (R8).
- **R3 — Cartesian order (all revs):** the FIRST (leftmost) group varies
  slowest, the LAST fastest (`itertools.product` semantics). Rev 1.1 general-
  ises: depth-first, left-to-right — a group's branches are emitted in
  option order, each branch fully expanded (its own nested groups
  enumerating all their combinations) before the next branch begins. For a
  flat spec this reduces exactly to rev 1.0.0's order (R5 invariant).
- **R4 — Random mode (`-r`, all revs):** `-r` produces one prompt per spec by
  picking one branch per group uniformly at random (stdlib `random.choice`;
  no seeding contract — repeated runs vary). `-n N` produces N **independent**
  draws. Rev 1.1: an outer draw first picks one branch; only the nested
  groups **inside the chosen branch** are consulted (each gets its own pick).
  Branches not chosen contribute nothing — a branch without nested groups
  never draws from any other branch's groups.
- **R5 — Flat regression invariant (amended in rev 1.1):** for any spec without nested groups **and without a backslash**, rev 1.1's output (order and content) is byte-identical to rev 1.0.0's. (Universal escaping, R9, changes backslash-carrying flat specs — `\t` used to stay two characters and is now the letter `t`; a documented behaviour change, D2.)
- **R6 — Literal preservation & unmatched-brace warnings (all revs; the warnings from 1.1):** malformed input degrades **permissively to literal text, never to an error**: an unmatched `{` (no matching unescaped `}` ahead at any depth — rev 1.1 counts depth) keeps the `{` and the rest of the spec as literal text; a stray `}` with no open group is literal text. **From rev 1.1, each such occurrence also emits one warning line on stderr** — an unmatched `{` and a stray `}` alike (owner-confirmed, B1) — in the form `vary: unmatched '{' at position N` / `vary: unmatched '}' at position N` (owner-pinned format, B2; N is the 1-based character position within the spec); **several errors emit several lines** (one per occurrence, in scan order); stdout stays prompts-only and the exit code is unaffected (§8). Malformed braces are never fatal.
- **R7 — Whitespace (all revs):** options are stripped; the literal text
  around groups is preserved verbatim. In stdin mode, lines are stripped and
  blank lines skipped.
- **R8 — Stacked groups (rev 1.1):** a group's option may contain further
  groups to any depth. Parsing is depth-aware: a group spans from its `{` to
  its **matching** `}` (nesting counted); the content splits on `|` **at the
  group's own level only**. Each option is recursively a spec fragment.
  Expansion: choosing a branch substitutes the branch's **rendered subtree**
  — its literals and its nested groups' chosen branches — into the parent
  text; nested groups of branches that are not chosen do not exist for that
  expansion. Worked example (§9 case V11):

  ```
  vary "a {red|blue|yellow} coloured {box with {rounded|sharp|flattened} corners|ball|pyramid with a {square|rectangular|hexagonal} base}"
  ```

  expands to **21 prompts** — for each colour, 7: the three `box … corners`
  variants (one per inner colour of corners), then `ball` (no inner groups),
  then the three `pyramid … base` variants. The full expansion is listed in
  §6.
- **R9 — Escape character (rev 1.1, the owner's A4 + B3):** a backslash **always escapes the next character** — the pair contributes that one character as literal text ("literally copy it to the output", the owner's wording) and it is **not structural**: an escaped `{` does not open a group, an escaped `}` neither closes one nor reads as a stray (it triggers no warning), an escaped `|` does not separate options at any depth. The four named cases hold — `\{` → `{`, `\}` → `}`, `\|` → `|`, `\\` → `\` — and so does every other: `\a` → `a`, `\t` → the letter `t` (**not** a tab). **A literal backslash in the output therefore requires `\\`** — a behaviour change from 1.0.0, where backslashes were verbatim (R5 amended). A `\` with **no next character** (the very end of the spec) has nothing to escape and is copied literally. Escapes work uniformly at the top level and inside every option and nesting level; they compose with trimming — an option's raw text is stripped first, escape pairs resolve at render time (`{ a\|b }` → the option renders `a|b`). Trap case: `{a\}` does **not** end the group (the `}` is escaped) — the group is unmatched, so the spec degrades to literal text with a warning (R6).

## 4. Command-line interface

| Argument | Meaning |
|----------|---------|
| (positional `spec`) | The prompt spec; multiple arguments are joined with single spaces. If omitted, specs are read from stdin (one per line). |
| `-r`, `--random` | One random branch per group instead of the full cartesian product. |
| `-n`, `--count N` | With `-r` only: N random prompts per spec (default 1; must be ≥ 1). `-n` without `-r` is a usage error (exit 2). |
| `--version` | Print `vary <version>` and exit 0. |

No other options. Stdin mode requires that stdin is not a TTY (otherwise
usage + exit 2). Stdin must be valid UTF-8 (exit 2 otherwise).

## 5. Behaviour details

### 5.1 Parsing (rev 1.1; the depth-aware, escape-aware replacement for `_template`)

```
parse(s):
    parts = []
    i = 0; lit = ""
    while i < len(s):
        c = s[i]
        if c == '\\':
            if i+1 < len(s):                # R9: ALWAYS escape the next char
                lit += s[i+1]; i += 2; continue
            lit += c; i += 1; continue      # trailing backslash: literal
        if c == '{':
            # depth-aware scan for the MATCHING UNESCAPED '}': walk j
            # forward, counting unescaped '{' / '}' (a backslash skips its
            # next character as an escaped literal, R9); depth never returning
            # to 0 => unmatched: lit += s[i:]; warn(...); break   (R6)
            content = s[i+1 : j-1]
            options = split content on UNESCAPED '|' at depth 0 only,
                      strip each option (escapes intact, R9)
            parts += literal(lit), group([parse(o) for o in options])
            lit = ""; i = j
        else:
            lit += c; i += 1                    # a stray '}' is literal AND
                                                #   warns (R6, B1)
    parts += literal(lit)
    return parts
```

`warn(spec, position, kind)` writes one single-line warning to stderr —
`vary: unmatched '{' at position N` / `vary: unmatched '}' at position N`
(owner-pinned format, B2; N 1-based) — once per occurrence, in scan order,
at parse time (never per output prompt).

### 5.2 Expansion (rev 1.1)

Walk the part list left to right. At a group the composition is
**prefix-major**: for each accumulated result **in order**, iterate the
group's branches in option order, each branch fully expanded (its own
nested groups walked recursively) and appended before the next
accumulated result. For a flat spec this reduces exactly to
`itertools.product` (the first group varies slowest — R5); for nested
specs §6's 21-line example is the normative order (each colour's seven
branch expansions are consecutive). Equivalently: the product of all
groups where each factor is the branch's subtree expansion set, nested
sets multiplying within their branch only.

### 5.3 Random (rev 1.1)

One traversal per draw: at each group pick one branch (uniform), then
continue into that branch only. `-n N` repeats the traversal N times,
independently.

### 5.4 stdin mode

One spec per line; no brace may span lines (a line is a complete spec — an
unclosed `{` on a line is that line's literal tail, R6).

## 6. Examples

`vary "a {tall|short|slender} man"` → 3 prompts (1.0 behaviour).

`vary -r -n 3 "pick {one|two|three} of a {car|house}"` → 3 random prompts.

The R8 example — the owner's motivating spec — expands to exactly:

```
a red coloured box with rounded corners
a red coloured box with sharp corners
a red coloured box with flattened corners
a red coloured ball
a red coloured pyramid with a square base
a red coloured pyramid with a rectangular base
a red coloured pyramid with a hexagonal base
a blue coloured box with rounded corners
a blue coloured box with sharp corners
a blue coloured box with flattened corners
a blue coloured ball
a blue coloured pyramid with a square base
a blue coloured pyramid with a rectangular base
a blue coloured pyramid with a hexagonal base
a yellow coloured box with rounded corners
a yellow coloured box with sharp corners
a yellow coloured box with flattened corners
a yellow coloured ball
a yellow coloured pyramid with a square base
a yellow coloured pyramid with a rectangular base
a yellow coloured pyramid with a hexagonal base
```

(21 prompts: 3 colours × (3 + 1 + 3) — the `ball` branch carries no nested
groups. Under 1.0.0 the same spec produced 27 malformed prompts.)

Escapes (rev 1.1, R9):

```
vary "a \{literal\} brace, a \\ backslash, a bar \| here {x|y}"
    -> a {literal} brace, a \ backslash, a bar | here x
       a {literal} brace, a \ backslash, a bar | here y
```

(the `{x|y}` after the escaped bar still alternates — escapes are
per-character, not a quoting mode). **Universal (B3):** the backslash escapes
ANY next character — `\y` would give `y`; a literal backslash needs `\\`.

Unmatched braces (rev 1.1, R6) — permissive expansion plus one stderr warning
line per occurrence, stdout unchanged, exit 0:

```
vary "oops {a|b"
    -> stdout: oops {a|b
       stderr: vary: unmatched '{' at position 6
```

## 7. Non-goals

- No named/reusable groups, no per-branch weights or probabilities, no
  `@file` spec inclusion, no output numbering or metadata.
- **No escape semantics beyond the literal copy (R9):** `\X` always
  produces the character X itself — `\n` produces the letter `n`, not a
  newline; there is no line continuation, no unicode escape, no
  escape-triggered special behaviour of any kind.
- **No cap** on the number of expansions: a deeply stacked spec can generate
  very many prompts; that is the caller's arithmetic, not the tool's
  business.
- No seeding of `-r` (documented: runs vary).

## 8. Exit codes

| Code | Meaning |
|------|---------|
| 0 | All specs expanded and printed. |
| 2 | Usage/validation error (`-n < 1`; `-n` without `-r`; no spec and a TTY stdin; invalid UTF-8 on stdin). |
| 3 | No specs read from stdin. |

Malformed nesting never yields an error (R6); the rev-1.1 unmatched-brace
warning goes to stderr and leaves the exit code alone.

## 9. Verification matrix

Mirrored by `tests/test_vary.py` (a standalone suite — vary is a
standalone tool, so its tests never run against, or flake on, the rigen
suite's backend/process cases). Implemented with rev 1.1; the suite
currently had no vary tests before this rev — a gap this rev closes.

| Case | Verifies |
|------|----------|
| V1 | Flat basics: `{a|b}` alone and with literals; trailing/leading literals. |
| V2 | Cartesian order: two flat groups — first varies slowest (R3). |
| V3 | Stripping: options trimmed; literal text verbatim. |
| V4 | Empty option `{red||blue}` → 3 branches incl. the empty; `{}` → one empty branch. |
| V5 | Unmatched `{` → literal rest; stray `}` literal; `}}` literal. Rev 1.1: one stderr warning line per occurrence — unmatched `{` AND stray `}` (exit 0, stdout unchanged). |
| V6 | `-r` one branch per group; `-n N` N draws; `-n` without `-r` → exit 2; `-n 0` → exit 2. |
| V7 | No groups → the spec verbatim; blank stdin lines skipped; multi-arg joining. |
| V8 | stdin mode: one spec per line; UTF-8 invalid → exit 2; TTY → exit 2. |
| V9 | `--version`. |
| V10 | **R5 regression invariant:** a battery of flat specs produces byte-identical output to the 1.0.0 algorithm (the tests embed 1.0.0's expected outputs). |
| V11 | The R8 worked example → exactly the 21 prompts of §6, in the listed order. |
| V12 | Nesting shapes: `{{a|b}|c}` (an option that is itself a group); two sibling nested groups in one option; nested groups in two different branches of one group; three-level stacking. |
| V13 | Nested groups with an empty option at some level; a nested group in the FIRST option vs the LAST (order). |
| V14 | Random with nesting: the drawn branch's inner groups each get a pick; a branch without inner groups draws none (assert by stubbing `random.choice` to a fixed index). |
| V15 | Malformed nests degrade literally: `{a|{b|c}` (outer unclosed), `{a|b}}`, `{a|}b|c}` mixtures — permissive output, exit 0. |
| V16 | Multi-arg spec containing braces joins with single spaces before parsing. |
| V17 | Escapes (universal, R9): `\{`, `\}`, `\|`, `\\` yield the literal characters, backslash removed; so do `\a` → `a` and `\t` → the letter `t` (not a tab). |
| V18 | Escapes are not structural: `\{…\}` neither opens/closes a group nor warns; `\|` does not split options at any depth; `{x\|y|z}` has options `x|y` and `z`; the trap case `{a\}` — the escaped `}` does not close the group → unmatched, literal + warning. |
| V19 | Strict-backslash consequences (B3, universal rule): `\t` renders as `t` (a documented behaviour change vs 1.0.0 — R5 amended); a trailing lone `\` (nothing to escape) is copied literally; `\\{a|b}` = a literal `\` followed by the group; a flat spec **without** backslashes stays byte-identical to 1.0.0 (the amended R5 battery). |
| V20 | Escapes at depth: inside options and nested groups; `{ a\|b }` strips the raw option then renders `a|b` (strip-before-unescape); `{a\\|b}` — the `\\` is a literal `\`, then `|` separates (options `a\` and `b`). |
| V21 | Warning mechanics (B1/B2 as amended): `vary: unmatched '{' at position N` — N 1-based — for an unmatched `{`, the analogous `'}'` line for a stray `}` (B1 = yes); several errors → several lines, in scan order; exactly once per occurrence per spec (never per output prompt), stdout stays prompts-only, exit 0; also in stdin mode (per line). |

## 10. Design decisions

| ID | Decision | Rationale / owner input |
|----|----------|--------------------------|
| D1 | **Permissive degradation, never an error** for malformed braces (R6) — 1.0.0's rule, kept — **plus a stderr warning per occurrence from rev 1.1** (an unmatched `{` AND a stray `}`, the owner's A3 + B1; silent literal degradation was not acceptable; the expansion still proceeds). | The tool's contract is "unmatched braces are kept literally"; nesting must not turn typos into failures mid-pipeline — but the user must be able to see that their spec did not do what they probably meant. |
| D2 | **Escape character (the owner's A4, universal per B3):** `\` **always escapes the next character** — the pair contributes that one character as literal, non-structural text (R9); the four named cases `\{`, `\}`, `\|`, `\\` are instances of the universal rule, as is `\t` → `t`. A literal backslash requires `\\`; a trailing lone `\` (nothing to escape) is copied literally. | The owner: "`\` will always escape the next character (= literally copy it to the output)" — the implementer's lenient proposal (only four escapable characters) was **overridden**. Consequence accepted **and owner-confirmed**: backslash-carrying 1.0.0 specs change meaning (R5 amended; V19 covers) — the owner: "None of the old prompts ever had backslashes, so we are good with that change." |
| D3 | **Subtree semantics:** a nested group exists only inside its chosen branch (R8). Both cartesian and random follow. — **owner-confirmed (A1).** | The only reading under which `ball` contributes 1 prompt, not 3 — matches the owner's intent ("stacked prompt variations"). |
| D4 | **Depth-first, left-to-right expansion order** (R3); flat specs keep the 1.0.0 order byte-for-byte (R5). | Determinism + a hard regression guard. |
| D5 | Random: one pick per group **on the chosen path** (R4). — **owner-confirmed (A2).** | Follows from D3 — unchosen branches have no groups to pick from. |
| D6 | The spec document is created retroactively at rev 1.1 drafting time; rev 1.0 rows document the shipped 1.0.0 behaviour; R5 pins it. — **owner-confirmed (A5).** | The tool had README + docstring only; the rigen design §2 tree gains the pointer. |
| D7 | Version agreement: rev 1.1 ↔ `vary` 1.1.0, implemented together. | The rigen-spec version policy, adopted. |
| D8 | No cap on expansions (§7). — **owner-confirmed (A6).** | 1.0.0 stance; cartesian blow-up is caller arithmetic. |
| D9 | **Warning convention (R6; B1/B2 as amended):** stderr, one single line **per occurrence** (several errors → several lines, in scan order) at parse time (never per output prompt); format **owner-pinned**: `vary: unmatched '{' at position N` / `vary: unmatched '}' at position N`, N the **1-based** character position within the spec — no spec quoting (the position disambiguates, and the spec is already in front of the user); stdout stays prompts-only; the exit code is unaffected. A stray `}` warns the same way (**B1 = yes**, owner-confirmed). | The owner: "A stray `}` should warn too. Warning line: `vary: unmatched '{' at position 12` (replace the character and the position with the actual data). If there are several errors, emit the warning line multiple times." The 1-based position is the implementer's definition (flagged to the owner in the review reply). |

**All open points resolved (A1–A6, B1–B3):** the owner confirmed the subtree
semantics, the random-on-path rule, the standalone document, and the no-cap
stance; a stray `}` warns (B1); the warning format is the position-only line,
several errors → several lines (B2); escaping is **universal** — `\` always
escapes the next character (B3). Two implementer defaults remain, both flagged
in the review reply and vetoable before implementation: (1) the warning
position is **1-based**; (2) a trailing lone `\` at the very end of a spec
(nothing to escape) is copied literally.

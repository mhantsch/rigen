#!/usr/bin/env python3
"""vary test suite — mirrors VARY-SW-SPEC-AND-DESIGN.md §9 (V1–V21).

Run:  python3 tests/test_vary.py [-v]

Kept separate from tests/test_rigen.py: vary is a standalone tool with no
coupling to rigen, so vary work never runs (or flakes on) the rigen
suite's backend/process tests.
"""

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VARY = ROOT / "vary"


class VaryTestCase(unittest.TestCase):
    """vary — mirrors VARY-SW-SPEC-AND-DESIGN.md §9 (cases V1–V21).

    rev 1.1: stacked (nested) groups, the universal backslash escape,
    and unmatched-brace warnings. CLI cases run the real tool via
    subprocess; parser-level cases import the module in-process."""

    def run_vary(self, *args, stdin=None, expect_exit=0):
        p = subprocess.run([sys.executable, str(VARY), *args],
                           input=stdin, capture_output=True, text=True,
                           timeout=60)
        if expect_exit is not None:
            self.assertEqual(p.returncode, expect_exit,
                             f"exit={p.returncode}\nstdout: {p.stdout}"
                             f"\nstderr: {p.stderr}")
        return p

    def outs(self, p):
        return p.stdout.splitlines()

    def mod(self):
        """Load vary in-process (unit-level access to the parser)."""
        import contextlib, importlib.machinery, importlib.util, io, types
        loader = importlib.machinery.SourceFileLoader("vary_mod_test", str(VARY))
        spec = importlib.util.spec_from_loader("vary_mod_test", loader)
        m = importlib.util.module_from_spec(spec)
        loader.exec_module(m)
        return m, contextlib, io, types

    # ---- flat behaviour (rev 1.0, unchanged) ----------------------------

    def test_v1_flat_basics(self):
        self.assertEqual(self.outs(self.run_vary("a {b|c} d")), ["a b d", "a c d"])
        self.assertEqual(self.outs(self.run_vary("{x|y}")), ["x", "y"])
        self.assertEqual(self.outs(self.run_vary("pre {a|b} post {1|2}")),
                         ["pre a post 1", "pre a post 2",
                          "pre b post 1", "pre b post 2"])

    def test_v2_cartesian_order(self):
        # the FIRST group varies slowest (R3, itertools.product semantics)
        self.assertEqual(self.outs(self.run_vary("{a|b}{1|2}")),
                         ["a1", "a2", "b1", "b2"])

    def test_v3_stripping(self):
        self.assertEqual(self.outs(self.run_vary("{ a | b }")), ["a", "b"])
        # literal text preserved verbatim (no re-trim around groups)
        self.assertEqual(self.outs(self.run_vary("x  {a|b}  y")),
                         ["x  a  y", "x  b  y"])

    def test_v4_empty_options(self):
        self.assertEqual(self.outs(self.run_vary("a{red||blue}b")),
                         ["aredb", "ab", "ablueb"])
        self.assertEqual(self.outs(self.run_vary("a{}b")), ["ab"])

    def test_v5_unmatched_literals_and_warnings(self):
        p = self.run_vary("oops {a|b")            # o=1 o=2 p=3 s=4 sp=5 {=6
        self.assertEqual(self.outs(p), ["oops {a|b"])
        self.assertEqual(p.stderr, "vary: unmatched '{' at position 6\n")
        p = self.run_vary("a} b")                 # a=1 }=2
        self.assertEqual(self.outs(p), ["a} b"])
        self.assertEqual(p.stderr, "vary: unmatched '}' at position 2\n")
        p = self.run_vary("}}")                   # several errors → several lines
        self.assertEqual(self.outs(p), ["}}"])
        self.assertEqual(p.stderr,
                         "vary: unmatched '}' at position 1\n"
                         "vary: unmatched '}' at position 2\n")

    def test_v6_random_cli(self):
        p = self.run_vary("-r", "-n", "5", "pick {one|two|three} of a {car|house}")
        outs = self.outs(p)
        self.assertEqual(len(outs), 5)
        universe = {f"pick {o} of a {c}"
                    for o in ("one", "two", "three") for c in ("car", "house")}
        for o in outs:
            self.assertIn(o, universe)
        self.assertEqual(self.run_vary("-n", "2", "x{a|b}", expect_exit=2).returncode, 2)
        self.assertEqual(self.run_vary("-r", "-n", "0", "x", expect_exit=2).returncode, 2)

    def test_v7_no_groups_verbatim(self):
        p = self.run_vary("just a prompt, no groups")
        self.assertEqual(self.outs(p), ["just a prompt, no groups"])
        self.assertEqual(p.stderr, "")

    def test_v8_stdin_mode(self):
        p = self.run_vary(stdin="a {x|y}\n\n   \nb\n")
        self.assertEqual(self.outs(p), ["a x", "a y", "b"])
        # invalid UTF-8 → exit 2
        p = subprocess.run([sys.executable, str(VARY)], input=b"\xff\xfe",
                           capture_output=True, timeout=60)
        self.assertEqual(p.returncode, 2)

    def test_v8b_tty_without_spec(self):
        m, _, _, types = self.mod()
        real = sys.stdin
        sys.stdin = types.SimpleNamespace(isatty=lambda: True)
        try:
            self.assertEqual(m.main([]), 2)
        finally:
            sys.stdin = real

    def test_v9_version(self):
        self.assertIn("vary 1.1.0", self.run_vary("--version").stdout)

    def test_v10_flat_byte_identity_with_1_0_0(self):
        # the 1.0.0 algorithm, embedded verbatim as the reference (R5;
        # specs without backslashes must produce byte-identical output)
        import itertools

        def old_template(spec):
            template, groups, pos = [], [], 0
            while True:
                s = spec.find("{", pos)
                if s == -1:
                    break
                e = spec.find("}", s + 1)
                if e == -1:
                    break
                options = [opt.strip() for opt in spec[s + 1:e].split("|")]
                template.append(("lit", spec[pos:s]))
                template.append(("ph", options))
                groups.append(options)
                pos = e + 1
            template.append(("lit", spec[pos:]))
            return template, groups

        def old_vary(spec):
            template, groups = old_template(spec)
            if not groups:
                return [spec]
            def render(choices):
                it = iter(choices)
                return "".join(next(it) if k == "ph" else t for k, t in template)
            return [render(combo) for combo in itertools.product(*groups)]

        m, contextlib, io, _ = self.mod()
        battery = [
            "a {tall|short|slender} man",
            "{red|blue} {car|truck|bus}",
            "x {} y", "a{red||blue}b",
            "oops {a|b", "a} b", "}}", "{a|b}}", "{a|}b|c}",
            "pre {a|b} mid {c|d} post {e|f}",
            "no groups at all",
            "{one}", "{a|b}{c|d}{e|f}",
        ]
        with contextlib.redirect_stderr(io.StringIO()):   # silence the R6 warnings
            for spec in battery:
                self.assertEqual(m.vary_spec(spec), old_vary(spec), f"spec: {spec!r}")

    # ---- rev 1.1: stacked groups ----------------------------------------

    def test_v11_owner_example_21_prompts(self):
        spec = ("a {red|blue|yellow} coloured {box with {rounded|sharp|flattened} "
                "corners|ball|pyramid with a {square|rectangular|hexagonal} base}")
        expected = []
        for colour in ("red", "blue", "yellow"):
            expected += [f"a {colour} coloured box with {c} corners"
                         for c in ("rounded", "sharp", "flattened")]
            expected.append(f"a {colour} coloured ball")
            expected += [f"a {colour} coloured pyramid with a {b} base"
                         for b in ("square", "rectangular", "hexagonal")]
        p = self.run_vary(spec)
        self.assertEqual(len(self.outs(p)), 21)
        self.assertEqual(self.outs(p), expected)

    def test_v12_nesting_shapes(self):
        m, _, _, _ = self.mod()
        self.assertEqual(m.vary_spec("{{a|b}|c}"), ["a", "b", "c"])
        self.assertEqual(m.vary_spec("{x{a|b}y{c|d}z}"),
                         ["xaycz", "xaydz", "xbycz", "xbydz"])
        self.assertEqual(m.vary_spec("{p{a|b}q|r}"), ["paq", "pbq", "r"])
        self.assertEqual(m.vary_spec("{a{b{c|d}|e}|f}"), ["abc", "abd", "ae", "f"])

    def test_v13_nested_empty_and_order(self):
        m, _, _, _ = self.mod()
        self.assertEqual(m.vary_spec("{x{a|}|y}"), ["xa", "x", "y"])
        self.assertEqual(m.vary_spec("{r|s{a|b}}"), ["r", "sa", "sb"])

    def test_v14_random_nesting_picks_on_the_chosen_path(self):
        m, _, _, types = self.mod()
        real = m.random
        calls = []

        def first(seq):
            calls.append(1)
            return seq[0]

        m.random = types.SimpleNamespace(choice=first)
        try:
            self.assertEqual(m.vary_random("{p{a|b}q|r}", 1), ["paq"])
            self.assertEqual(sum(calls), 2)      # outer + the chosen branch's inner
            calls.clear()

            def last(seq):
                calls.append(1)
                return seq[-1]

            m.random = types.SimpleNamespace(choice=last)
            # -n 2 draws: each picks the branch without inner groups → one pick per draw
            self.assertEqual(m.vary_random("{p{a|b}q|r}", 2), ["r", "r"])
            self.assertEqual(sum(calls), 2)
        finally:
            m.random = real

    def test_v15_malformed_nests_degrade(self):
        m, contextlib, io, _ = self.mod()
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(m.vary_spec("{a|{b|c}"), ["{a|{b|c}"])
            self.assertEqual(m.vary_spec("{a|b}}"), ["a}", "b}"])
            self.assertEqual(m.vary_spec("{a|}b|c}"), ["ab|c}", "b|c}"])
        self.assertEqual(err.getvalue(),
                         "vary: unmatched '{' at position 1\n"
                         "vary: unmatched '}' at position 6\n"
                         "vary: unmatched '}' at position 8\n")

    def test_v16_multiarg_join(self):
        self.assertEqual(self.outs(self.run_vary("a", "{x|y}", "b")),
                         ["a x b", "a y b"])

    # ---- rev 1.1: escapes (R9) ------------------------------------------

    def test_v17_escape_basics(self):
        p = self.run_vary("a \\{literal\\} brace")
        self.assertEqual(self.outs(p), ["a {literal} brace"])
        p = self.run_vary("x \\\\ y")
        self.assertEqual(self.outs(p), ["x \\ y"])
        p = self.run_vary("\\a \\t")          # universal: \a → a, \t → letter t
        self.assertEqual(self.outs(p), ["a t"])
        self.assertEqual(p.stderr, "")

    def test_v18_escapes_not_structural(self):
        p = self.run_vary("\\{a|b\\}")        # escaped braces: no group at all
        self.assertEqual(self.outs(p), ["{a|b}"])
        self.assertEqual(p.stderr, "")
        p = self.run_vary("{x\\|y|z}")         # \| does not split options
        self.assertEqual(self.outs(p), ["x|y", "z"])

    def test_v19_strict_backslash_consequences(self):
        p = self.run_vary("\\t")              # the letter t, NOT a tab (R5 amended)
        self.assertEqual(self.outs(p), ["t"])
        p = self.run_vary("trail\\")          # trailing lone backslash: literal
        self.assertEqual(self.outs(p), ["trail\\"])
        p = self.run_vary("\\\\{a|b}")        # literal \ then the group
        self.assertEqual(self.outs(p), ["\\a", "\\b"])

    def test_v20_escapes_at_depth(self):
        p = self.run_vary("{ a\\|b }")        # strip the raw option, then resolve
        self.assertEqual(self.outs(p), ["a|b"])
        p = self.run_vary("{a\\\\|b}")        # \\ is a literal \, then | separates
        self.assertEqual(self.outs(p), ["a\\", "b"])
        p = self.run_vary("{\\{x\\}|y}")      # a fully-escaped option
        self.assertEqual(self.outs(p), ["{x}", "y"])

    def test_v21_warning_mechanics(self):
        # once per occurrence, never per output prompt:
        p = self.run_vary("{a|b} {c")         # {a|b}=1..5, sp=6, {=7
        self.assertEqual(self.outs(p), ["a {c", "b {c"])
        self.assertEqual(p.stderr, "vary: unmatched '{' at position 7\n")
        # several errors → several lines, in scan order:
        p = self.run_vary("x}y{z|{w")
        self.assertEqual(self.outs(p), ["x}y{z|{w"])
        self.assertEqual(p.stderr,
                         "vary: unmatched '}' at position 2\n"
                         "vary: unmatched '{' at position 4\n")
        # -r -n: parsed once, warned once:
        p = self.run_vary("-r", "-n", "2", "{a|b} {c")
        self.assertEqual(len(self.outs(p)), 2)
        self.assertEqual(p.stderr, "vary: unmatched '{' at position 7\n")
        # stdin mode: one warning per offending line:
        p = self.run_vary(stdin="bad {a\nfine {x|y}\nworst }}\n")
        self.assertEqual(self.outs(p),
                         ["bad {a", "fine x", "fine y", "worst }}"])
        self.assertEqual(p.stderr,
                         "vary: unmatched '{' at position 5\n"
                         "vary: unmatched '}' at position 7\n"
                         "vary: unmatched '}' at position 8\n")



if __name__ == "__main__":
    unittest.main(verbosity=2)

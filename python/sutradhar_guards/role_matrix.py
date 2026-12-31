#!/usr/bin/env python3
# Copyright 2026 Varun Mundra. Licensed under the Apache License, Version 2.0.
# Part of Sutradhar: https://github.com/sutradharhq/sutradhar
"""Guard: every declared role signs in and uses the product in a test (3.2).

*Scar: shared test sign-ins existed for only some declared roles. Others could
not open their own landing screen, and no test knew.*

The list of roles in the policy is the test matrix. For each role this guard
wants two things in the tests directory: a way to sign in as the role, and a
test that uses it. A role with either one missing fails the build.

    python role_matrix.py --roles-file roles.txt --tests tests/
    python role_matrix.py --role viewer --role admin --tests tests/
    python role_matrix.py --selfcheck

`roles.txt` holds one role per line, `#` for comments. Print it from the
policy the product enforces; a list kept by hand goes stale without a sound.

Two conventions count, and the report says which one covered each role.

**By name (Python).** A function `sign_in_as_<role>`, and a `test*` function
that takes it, calls it, or names it in `usefixtures`, directly or through a
pytest fixture that does. A test under a plain `skip` mark does not count.

    @pytest.fixture
    def sign_in_as_viewer(client): ...

    def test_viewer_lands_on_the_overview(sign_in_as_viewer): ...

**By marker comment (any language, and tests that loop over roles).** Roles
are comma separated. Characters outside a-z, 0-9 and _ are written as `_`.

    // role-signin: viewer, admin
    // role-test: viewer, admin

A marker is a person's word, not proof: this guard reads it and cannot check
it. Prefer the name. What neither shows is that the test asserts anything.
For that, assert that the role landed on its own screen, and let
`verify_guard.py` or `mutation_recheck.py` show the test can fail.

Known gaps go in a shrink-only allowlist (`--allowlist`, a `ratchet.py`
baseline; keep the two files in the same directory). A gap that is closed has
to leave the list.

Exit 0 every role is covered or on the allowlist, 1 a new gap or a stale
allowlist entry, 2 the check could not run: no roles, no test files, or a
Python test file that does not parse.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

SUFFIXES = frozenset({".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
                      ".go", ".rb", ".java", ".kt", ".cs", ".rs", ".php",
                      ".feature"})
SKIP_DIRS = frozenset({"node_modules", "__pycache__", ".git", ".venv", "venv"})

NO_SIGN_IN = "no-sign-in"
NO_TEST = "no-test"

_MARKER = re.compile(r"\brole-(signin|test):[ \t]*(\w+(?:[ \t]*,[ \t]*\w+)*)")


class MatrixError(Exception):
    """The check could not run. Never a verdict on any role."""


def _ratchet():
    """`ratchet`, as a package sibling or as a file in this directory."""
    try:
        from . import ratchet
    except ImportError:
        try:
            import ratchet
        except ImportError as exc:
            raise MatrixError("ratchet.py is not beside this file ({}). Copy "
                              "both into one directory.".format(exc)) from None
    return ratchet


def slug(role: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", role.strip().lower()).strip("_")


def parse_roles(text: str) -> list:
    return [line.strip() for line in text.splitlines()
            if line.strip() and not line.strip().startswith("#")]


# ── reading the tests ───────────────────────────────────────────────────────

class _Function:
    """One function: the names it uses, and what its decorators say."""

    def __init__(self, node) -> None:
        self.name = node.name
        self.uses: set = {a.arg for a in ast.walk(node.args)
                          if isinstance(a, ast.arg)}
        self.skipped = self.fixture = False
        for part in ast.walk(node):
            if isinstance(part, ast.Name):
                self.uses.add(part.id)
            elif isinstance(part, ast.Attribute):
                self.uses.add(part.attr)
        for dec in node.decorator_list:
            call = dec.func if isinstance(dec, ast.Call) else dec
            last = getattr(call, "attr", getattr(call, "id", ""))
            self.skipped = self.skipped or last == "skip"
            self.fixture = self.fixture or last == "fixture"
            if last == "usefixtures" and isinstance(dec, ast.Call):
                self.uses |= {a.value for a in dec.args
                              if isinstance(a, ast.Constant)}


def _functions(source: str) -> list:
    return [_Function(n) for n in ast.walk(ast.parse(source))
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


def _reached(functions: list) -> set:
    """Every name a live test uses, following pytest fixtures."""
    fixtures: dict = {}
    for f in functions:
        if f.fixture:
            fixtures.setdefault(f.name, set()).update(f.uses)
    todo = [name for f in functions
            if f.name.startswith("test") and not f.skipped for name in f.uses]
    seen: set = set()
    while todo:
        name = todo.pop()
        if name not in seen:
            seen.add(name)
            todo.extend(fixtures.get(name, ()))
    return seen


def read_tests(root: Path) -> tuple:
    """`(defined names, names live tests reach, marker roles by kind)`."""
    # This file is copied in beside the tests, and the examples in its own
    # text would otherwise count as coverage for the roles they name.
    me = Path(__file__).resolve()
    files = [p for p in sorted(root.rglob("*"))
             if p.suffix in SUFFIXES and p.is_file() and p.resolve() != me
             and not SKIP_DIRS & set(p.relative_to(root).parts)]
    if not files:
        raise MatrixError("no test files under {}, so nothing was checked"
                          .format(root))
    functions: list = []
    marked: dict = {"signin": set(), "test": set()}
    for path in files:
        try:
            text = path.read_text(encoding="utf-8-sig")
            if path.suffix == ".py":
                functions += _functions(text)
        except (OSError, SyntaxError, ValueError) as exc:
            raise MatrixError("{} could not be read, so the roles it covers "
                              "are unknown: {}".format(path, exc)) from None
        for kind, roles in _MARKER.findall(text):
            marked[kind] |= {slug(r) for r in roles.split(",")}
    return {f.name for f in functions}, _reached(functions), marked


def matrix(roles: list, root: Path) -> list:
    """`(role, sign-in evidence, test evidence)`, evidence being "name",
    "marker" or "" for none."""
    slugs = [slug(r) for r in roles]
    if not roles or not all(slugs):
        raise MatrixError("no usable role was declared, so nothing was checked")
    if len(set(slugs)) != len(slugs):
        raise MatrixError("two declared roles have the same spelling once "
                          "written as a name: {}".format(", ".join(sorted(slugs))))
    defined, reached, marked = read_tests(root)
    rows = []
    for role, s in zip(roles, slugs):
        name = "sign_in_as_" + s
        rows.append((
            role,
            "name" if name in defined else "marker" if s in marked["signin"] else "",
            "name" if name in defined and name in reached
            else "marker" if s in marked["test"] else ""))
    return rows


def gaps(rows: list) -> list:
    """Allowlist keys for everything missing."""
    out = []
    for role, sign_in, test in rows:
        out += ["{}::{}".format(slug(role), NO_SIGN_IN)] if not sign_in else []
        out += ["{}::{}".format(slug(role), NO_TEST)] if not test else []
    return out


# ── selfcheck ───────────────────────────────────────────────────────────────

_COVERED = ("import pytest\n\n\n@pytest.fixture\ndef sign_in_as_viewer():\n"
            "    return 1\n\n\n@pytest.fixture\ndef page(sign_in_as_viewer):\n"
            "    return 2\n\n\ndef test_viewer_lands(page):\n    assert page\n")


def selfcheck() -> bool:
    """Through the CLI, a known-good and a known-bad for each answer (6.7)."""
    import contextlib
    import io
    import tempfile

    problems: list = []
    skipped = _COVERED.replace("def test_", "@pytest.mark.skip\ndef test_")
    unused = _COVERED.replace("(page):\n    assert page", "():\n    pass")
    for label, name, body, allowed, want in (
            ("a covered role", "test_a.py", _COVERED, [], 0),
            ("a sign-in no test uses", "test_a.py", unused, [], 1),
            ("a role whose only test is skipped", "test_a.py", skipped, [], 1),
            ("a role with nothing", "test_a.py", "def test_x():\n    pass\n", [], 1),
            ("a covered role by marker", "a.cy.ts",
             "// role-signin: viewer\n// role-test: viewer, admin\n", [], 0),
            ("a known gap", "test_a.py", unused, ["viewer::no-test"], 0),
            ("a gap closed and still listed", "test_a.py", _COVERED,
             ["viewer::no-test"], 1),
            ("a file that does not parse", "test_a.py", "def oops(:\n", [], 2),
            ("no test files", "notes.md", "viewer\n", [], 2)):
        with tempfile.TemporaryDirectory() as td:
            tests, allow = Path(td) / "tests", Path(td) / "allow.json"
            tests.mkdir()
            (tests / name).write_text(body, encoding="utf-8")
            allow.write_text(json.dumps(allowed), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                rc = main(["--role", "viewer", "--tests", str(tests),
                           "--allowlist", str(allow)])
        if rc != want:
            problems.append("{}: expected exit {}, got {}: {}".format(
                label, want, rc, out.getvalue().strip()))
    for p in problems:
        print("[role-matrix] SELFCHECK FAILED: " + p)
    if not problems:
        print("[role-matrix] selfcheck ok: a role with no sign-in, no test, or "
              "only a skipped test was caught, a covered one passed by name and "
              "by marker, the allowlist only shrinks, and an unreadable test "
              "file was not counted as a pass")
    return not problems


# ── CLI ─────────────────────────────────────────────────────────────────────

def main(argv: list | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or "--selfcheck" in argv:
        return 0 if selfcheck() else 1
    ap = argparse.ArgumentParser(
        prog="role_matrix.py", allow_abbrev=False, description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--roles-file", type=Path)
    ap.add_argument("--role", action="append", default=[], metavar="NAME")
    ap.add_argument("--tests", required=True, type=Path)
    ap.add_argument("--allowlist", type=Path,
                    default=Path("role_matrix_allowlist.json"))
    ap.add_argument("--update-baseline", action="store_true")
    args = ap.parse_args(argv)

    try:
        ratchet = _ratchet()
        roles = list(args.role)
        if args.roles_file:
            roles += parse_roles(args.roles_file.read_text(encoding="utf-8"))
        rows = matrix(roles, args.tests)
        found = gaps(rows)
        gate = ratchet.Ratchet(args.allowlist, "role-matrix")
        for role, sign_in, test in rows:
            print("[role-matrix] {}: sign-in {}, test {}".format(
                role, sign_in or "MISSING", test or "MISSING"))
        if args.update_baseline:
            gate.assert_only_shrinks(found, update=True)
            print("[role-matrix] recorded {} gap(s) in {}. Review each one."
                  .format(len(found), args.allowlist))
            return 0
        # An unreadable allowlist is this guard failing, not a role.
        if args.allowlist.exists() and not isinstance(
                json.loads(args.allowlist.read_text(encoding="utf-8")), list):
            raise MatrixError("{} is not a JSON list".format(args.allowlist))
        try:
            gate.assert_only_shrinks(found, update=False)
        except ratchet.RatchetError as exc:
            print(str(exc).replace("RATCHET_UPDATE=1", "--update-baseline"),
                  file=sys.stderr)
            return 1
    except (MatrixError, OSError, ValueError) as exc:
        print("[role-matrix] could not run: {}".format(exc), file=sys.stderr)
        return 2
    by_marker = sum("marker" in row[1:] for row in rows)
    print("[role-matrix] OK - {} role(s), {} known gap(s), {} covered only by a "
          "marker comment".format(len(rows), len(found), by_marker))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

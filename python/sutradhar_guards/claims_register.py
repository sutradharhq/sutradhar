#!/usr/bin/env python3
# Copyright 2026 Varun Mundra. Licensed under the Apache License, Version 2.0.
# Part of Sutradhar: https://github.com/sutradharhq/sutradhar
"""Guard: a claim made to customers names the test that would fail if it were
untrue, or says it is unverified (7.2, 6.6).

*Scar: published claims described controls that no code performs.
Published copy drifts the way status documents do, and nothing compared them with the running system.*

The register is JSON, because the sentence has to match exactly and a table
cell cannot hold a pipe or a line break:

    {"version": 1, "claims": [
      {"id": "C-1",
       "sentence": "Deleted records are removed from every store.",
       "published": ["site/security.md"],
       "test": "tests/test_erasure.py::test_every_store_is_empty"},
      {"id": "C-2",
       "sentence": "Sessions end when an account is locked.",
       "published": ["site/security.md"],
       "status": "unverified"}
    ]}

Each claim carries `test` or `"status": "unverified"`, never both.

    python claims_register.py --register claims.json
    python claims_register.py --register claims.json --scan site/ docs/legal/
    python claims_register.py --register claims.json --fail-unverified
    python claims_register.py --selfcheck

It fails when:

  * a registered test does not exist, or is under a plain `skip` mark. For a
    Python file the id is `path::test_name` or `path::Class::test_name`. For
    any other file it is `path::text`, and the text must be in the file;
  * the sentence is no longer in a file it is published in. Line breaks and
    runs of spaces are ignored, nothing else is, so an edit to the published
    copy has to come back through the register;
  * with `--scan`, a published file holds a sentence marked as a claim that is
    not registered for that file. The mark is a comment pair, which renders as
    nothing in markdown and HTML:

        <!-- claim -->Deleted records are removed from every store.<!-- /claim -->

Unverified claims are listed and counted on every run. `--fail-unverified`
makes them fail the build; use it where the copy is published.

Exit 0 every claim holds together, 1 a finding, 2 the check could not run.

**What a pass means.** The named test exists and the words match. This does
not run the test and does not judge whether it tests the claim: run the suite,
and use `mutation_recheck.py` to show the test can fail. An unmarked claim
nobody registered is invisible here.

**This is not `claim_check.py`.** That one checks numbers in text a model just
generated against values computed for that response, at run time. This one
checks sentences people wrote and published against tests, in CI.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

UNVERIFIED = "unverified"
SCAN_SUFFIXES = frozenset({".md", ".mdx", ".html", ".htm", ".txt", ".rst"})

_OPEN, _CLOSE = "<!-- claim -->", "<!-- /claim -->"
_MARKED = re.compile(re.escape(_OPEN) + r"(.*?)" + re.escape(_CLOSE), re.DOTALL)


class RegisterError(Exception):
    """The check could not run. Never a verdict on any claim."""


@dataclass(frozen=True)
class Claim:
    id: str
    sentence: str
    published: tuple
    test: str  # "" when the claim is unverified


def squash(text: str) -> str:
    """Line breaks and runs of spaces become one space."""
    return " ".join(text.split())


def parse_register(text: str, source: str = "<register>") -> list:
    """Every claim, or a RegisterError. A row that cannot be read is refused:
    a skipped row is a claim nobody checks."""
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise RegisterError("{}: not JSON: {}".format(source, exc)) from None
    if not isinstance(data, dict) or data.get("version") != 1 \
            or not isinstance(data.get("claims"), list):
        raise RegisterError('{}: expected {{"version": 1, "claims": [...]}}'
                            .format(source))
    claims: list = []
    for n, raw in enumerate(data["claims"], 1):
        where = "{}: claim {}".format(source, n)
        base = {"id", "sentence", "published"}
        if not isinstance(raw, dict) or set(raw) not in (base | {"test"},
                                                         base | {"status"}):
            raise RegisterError("{}: needs id, sentence, published, and either "
                                "test or status".format(where))
        if raw.get("status", UNVERIFIED) != UNVERIFIED:
            raise RegisterError('{}: the only status is "{}"; a claim that is '
                                "backed names its test".format(where, UNVERIFIED))
        texts = [raw["id"], raw["sentence"], raw.get("test", UNVERIFIED)]
        pages = raw["published"]
        if not isinstance(pages, list) or not pages or not all(
                isinstance(v, str) and v.strip() for v in texts + pages):
            raise RegisterError("{}: every field is non-empty text, and "
                                "published is a non-empty list".format(where))
        if raw["id"] in {c.id for c in claims}:
            raise RegisterError("{}: id {!r} is used twice".format(where, raw["id"]))
        claims.append(Claim(raw["id"], squash(raw["sentence"]), tuple(pages),
                            raw.get("test", "")))
    if not claims:
        raise RegisterError("{}: no claims, so nothing was checked".format(source))
    return claims


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise RegisterError("cannot read {}: {}".format(path, exc)) from None


def _skipped(node) -> bool:
    for dec in node.decorator_list:
        call = dec.func if isinstance(dec, ast.Call) else dec
        if getattr(call, "attr", getattr(call, "id", "")) == "skip":
            return True
    return False


def why_not_backed(root: Path, test_id: str) -> str:
    """Why this test id cannot back a claim, or "" when it can."""
    path, _, rest = test_id.partition("::")
    if not rest.strip():
        return "{!r} names no test; write path::test_name".format(test_id)
    if not (root / path).is_file():
        return "the test file {} does not exist".format(path)
    text = _read(root / path)
    if not path.endswith(".py"):
        return "" if rest in text else "{!r} is not in {}".format(rest, path)
    try:
        nodes = ast.parse(text).body
    except (SyntaxError, ValueError) as exc:
        raise RegisterError("{} does not parse, so whether {} exists is unknown: "
                            "{}".format(path, rest, exc)) from None
    parts = rest.split("[", 1)[0].split("::")
    for depth, part in enumerate(parts, 1):
        kinds = (ast.ClassDef,) if depth < len(parts) else (
            ast.FunctionDef, ast.AsyncFunctionDef)
        # The last definition of a name is the one Python keeps.
        node = next((n for n in reversed(nodes)
                     if isinstance(n, kinds) and n.name == part), None)
        if node is None:
            return "{} has no test {}".format(path, "::".join(parts))
        if _skipped(node):
            return "{} is skipped, so it cannot fail".format(test_id)
        nodes = node.body
    if not parts[-1].startswith("test"):
        return "{} is not a test function".format(test_id)
    return ""


def audit(root: Path, claims: list) -> list:
    """Every registered claim against its test and its published copies."""
    problems: list = []
    for c in claims:
        if c.test:
            why = why_not_backed(root, c.test)
            problems += ["{}: {}".format(c.id, why)] if why else []
        for page in c.published:
            if not (root / page).is_file():
                problems.append("{}: published in {}, which does not exist"
                                .format(c.id, page))
            elif c.sentence not in squash(_read(root / page)):
                problems.append("{}: the sentence is no longer in {} as "
                                "registered".format(c.id, page))
    return problems


def scan(root: Path, claims: list, paths: list) -> tuple:
    """`(problems, marked sentences seen, files read)` over publish paths."""
    files: list = []
    for given in paths:
        path = root / given
        if not path.exists():
            raise RegisterError("--scan {}: does not exist".format(given))
        files += [path] if path.is_file() else [
            p for p in sorted(path.rglob("*"))
            if p.suffix in SCAN_SUFFIXES and p.is_file()]
    if not files:
        raise RegisterError("--scan found no published file to read")
    known = {(c.sentence, (root / p).resolve()) for c in claims for p in c.published}
    problems, marked = [], 0
    for path in files:
        text = _read(path)
        found = _MARKED.findall(text)
        marked += len(found)
        if not text.count(_OPEN) == text.count(_CLOSE) == len(found):
            problems.append("{}: a claim mark is not closed".format(path))
        for raw in found:
            if (squash(raw), path.resolve()) not in known:
                problems.append("{}: marked as a claim and not registered for "
                                "this file: {!r}".format(path, squash(raw)))
    return problems, marked, len(files)


# ── selfcheck ───────────────────────────────────────────────────────────────

def selfcheck() -> bool:
    """Through the CLI, a known-good and a known-bad for each answer (6.7)."""
    import contextlib
    import io
    import tempfile

    good = {"id": "C-1", "sentence": "Every delete is searched for.",
            "published": ["page.md"], "test": "test_a.py::test_delete"}
    open_claim = dict(good, status=UNVERIFIED)
    del open_claim["test"]
    page = "We say: {}Every delete\nis searched for.{}\n".format(_OPEN, _CLOSE)
    extra = page + "{}Nothing is ever lost.{}\n".format(_OPEN, _CLOSE)
    problems: list = []
    for label, claim, copy, flags, want in (
            ("a backed claim", good, page, ["--scan", "."], 0),
            ("a test that does not exist", dict(good, test="test_a.py::test_gone"),
             page, [], 1),
            ("a skipped test", dict(good, test="test_a.py::test_off"), page, [], 1),
            ("an edited page", good, page.replace("Every", "Each"), [], 1),
            ("an unregistered claim", good, extra, ["--scan", "."], 1),
            ("an unverified claim", open_claim, page, [], 0),
            ("an unverified claim at publish", open_claim, page,
             ["--fail-unverified"], 1),
            ("a claim with neither", dict(open_claim, status="fine"), page, [], 2)):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "page.md").write_text(copy, encoding="utf-8")
            (root / "test_a.py").write_text(
                "import pytest\n\n\ndef test_delete():\n    assert True\n\n\n"
                "@pytest.mark.skip\ndef test_off():\n    assert True\n",
                encoding="utf-8")
            (root / "claims.json").write_text(
                json.dumps({"version": 1, "claims": [claim]}), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                rc = main(["--register", str(root / "claims.json"),
                           "--root", str(root)] + flags)
        if rc != want:
            problems.append("{}: expected exit {}, got {}: {}".format(
                label, want, rc, out.getvalue().strip()))
    for p in problems:
        print("[claims-register] SELFCHECK FAILED: " + p)
    if not problems:
        print("[claims-register] selfcheck ok: a missing test, a skipped test, "
              "an edited page and an unregistered claim were caught, a backed "
              "claim passed, and an unverified one was listed and failed only "
              "when asked")
    return not problems


# ── CLI ─────────────────────────────────────────────────────────────────────

def main(argv: list | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or "--selfcheck" in argv:
        return 0 if selfcheck() else 1
    ap = argparse.ArgumentParser(
        prog="claims_register.py", allow_abbrev=False, description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--register", required=True, type=Path)
    ap.add_argument("--root", type=Path, default=Path("."),
                    help="what the paths in the register are relative to")
    ap.add_argument("--scan", nargs="+", default=[], metavar="PATH")
    ap.add_argument("--fail-unverified", action="store_true")
    args = ap.parse_args(argv)

    try:
        claims = parse_register(_read(args.register), str(args.register))
        problems = audit(args.root, claims)
        if args.scan:
            more, marked, files = scan(args.root, claims, args.scan)
            problems += more
            print("[claims-register] scanned {} published file(s), {} marked "
                  "claim(s)".format(files, marked))
    except RegisterError as exc:
        print("[claims-register] could not run: {}".format(exc), file=sys.stderr)
        return 2

    unverified = [c for c in claims if not c.test]
    for c in unverified:
        print("[claims-register] unverified: {}: {}".format(c.id, c.sentence))
    for p in problems:
        print("[claims-register] FAIL {}".format(p), file=sys.stderr)
    print("[claims-register] {} claim(s): {} name a test, {} unverified, {} "
          "finding(s)".format(len(claims), len(claims) - len(unverified),
                              len(unverified), len(problems)))
    if unverified and args.fail_unverified:
        print("[claims-register] FAIL an unverified claim cannot be published "
              "as fact (--fail-unverified)", file=sys.stderr)
        return 1
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())

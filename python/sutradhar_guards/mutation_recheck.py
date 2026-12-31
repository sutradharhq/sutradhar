#!/usr/bin/env python3
# Copyright 2026 Varun Mundra. Licensed under the Apache License, Version 2.0.
# Part of Sutradhar: https://github.com/sutradharhq/sutradhar
"""Guard: a guard's proof is stored as data and run again (2.2).

`verify_guard` proves a guard once, on the commit that shipped it. The proof
then ages. The guard is edited, the code around it moves, and nobody runs the
experiment again.

*Scar: a product with a large green suite had deliberate breaks
planted in it, and many left their guard green. Several guards passed with the
check they guard deleted. Each had been mutation-verified once, on the day of
its fix, on the line of that fix.*

So the mutation is written down. Each entry in the registry names a file, the
exact text to find in it, what to put there instead, and the command that must
then go red:

    {"version": 1, "entries": [
      {"id": "cap-on-read",
       "target": "app/reads.py",
       "find": "if n > LIMIT:",
       "replace": "if False:",
       "guard": ["tests/test_reads.py"],
       "command": "python -m pytest tests/test_reads.py -q"}
    ]}

For each entry the tool copies the files git knows about (tracked, plus
untracked and not ignored, as they are on disk) into a throwaway directory,
runs the command there, applies the mutation, and runs it again. Your tree is
never written to. Every entry gets a fresh copy, because a mutant that leaves
a broken file behind would turn the next entry red for free.

    python mutation_recheck.py --registry mutations.json
    python mutation_recheck.py --registry mutations.json --sample 5
    python mutation_recheck.py --registry mutations.json --changed-since main
    python mutation_recheck.py --selfcheck

One answer per entry:

    RED            the guard went red on its stored mutation. Good. `(weak)`
                   means it went red by failing to load, not by asserting.
    STAYED_GREEN   the guard passed with its check broken. Decoration.
    STALE          the text to find is gone from the target. The proof no
                   longer applies to the code; write a new one.
    AMBIGUOUS      the text appears more than once, so which line would be
                   mutated is a guess. Refused; give more context.
    COULD_NOT_RUN  no verdict: the command was red before the mutation, timed
                   out, was killed, or was refused.

Exit 0 every selected entry is RED, 1 any STAYED_GREEN / STALE / AMBIGUOUS,
2 nothing failed but something could not run. 2 is never a pass.

`--changed-since REF` selects an entry when its target, one of its `guard`
paths, or the entry itself changed since REF. Selecting nothing exits 0 and
says nothing was checked. `--sample N` prints its seed so a run can be
repeated with `--seed`.

This reuses `verify_guard.py` for the parts that must not have two answers:
which commands are allowed (one program with arguments, no shell), the
environment a guard runs in, and how the strength of a red is graded. Keep the
two files in the same directory. `verify_guard` reverts a fix to prove a new
guard; this replays a stored mutation to prove an old one.

Limits: the copy is not a git repository, so a guard that calls git will be
red before the mutation and reported COULD_NOT_RUN. Ignored files such as
installed dependencies are not copied; name them with `--link node_modules`.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import shlex
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

RED = "RED"
STAYED_GREEN = "STAYED_GREEN"
STALE = "STALE"
AMBIGUOUS = "AMBIGUOUS"
COULD_NOT_RUN = "COULD_NOT_RUN"

FAILING = (STAYED_GREEN, STALE, AMBIGUOUS)

_FIELDS = ("id", "target", "find", "replace", "guard", "command")


class RecheckError(Exception):
    """The check could not run. Never a verdict on any guard."""


@dataclass(frozen=True)
class Entry:
    id: str
    target: str
    find: str
    replace: str
    guard: tuple
    command: str


@dataclass(frozen=True)
class Outcome:
    entry: Entry
    status: str
    reason: str
    weak: bool = False


def _verifier():
    """`verify_guard`, as a package sibling or as a file in this directory."""
    try:
        from . import verify_guard
    except ImportError:
        try:
            import verify_guard
        except ImportError as exc:
            raise RecheckError(
                "verify_guard.py is not beside this file ({}). Copy both into "
                "one directory.".format(exc)) from None
    return verify_guard


# ── the registry ────────────────────────────────────────────────────────────

def parse_registry(text: str, source: str = "<registry>") -> list:
    """Every entry, or a RecheckError. An entry that cannot be read is
    refused, not skipped: a skipped entry is a guard nobody rechecks."""
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise RecheckError("{}: not JSON: {}".format(source, exc)) from None
    if not isinstance(data, dict) or data.get("version") != 1 \
            or not isinstance(data.get("entries"), list):
        raise RecheckError('{}: expected {{"version": 1, "entries": [...]}}'
                           .format(source))
    entries: list = []
    seen: set = set()
    for n, raw in enumerate(data["entries"], 1):
        where = "{}: entry {}".format(source, n)
        if not isinstance(raw, dict) or set(raw) != set(_FIELDS):
            raise RecheckError("{}: needs exactly the fields {}".format(
                where, ", ".join(_FIELDS)))
        guard = [raw["guard"]] if isinstance(raw["guard"], str) else raw["guard"]
        texts = [raw[f] for f in _FIELDS if f != "guard"]
        if not isinstance(guard, list) or not guard \
                or not all(isinstance(v, str) for v in texts + guard):
            raise RecheckError(
                "{}: every field is a string, and `guard` is a path or a "
                "non-empty list of paths".format(where))
        if not all(v.strip() for v in [raw["id"], raw["target"], raw["find"],
                                       raw["command"]] + guard):
            raise RecheckError("{}: only `replace` may be empty".format(where))
        if raw["find"] == raw["replace"]:
            raise RecheckError("{}: `find` and `replace` are the same, so the "
                               "mutation changes nothing".format(where))
        if raw["id"] in seen:
            raise RecheckError("{}: id {!r} is used twice".format(where, raw["id"]))
        seen.add(raw["id"])
        entries.append(Entry(raw["id"], raw["target"], raw["find"],
                             raw["replace"], tuple(guard), raw["command"]))
    if not entries:
        raise RecheckError("{}: no entries, so nothing was checked".format(source))
    return entries


# ── git and the throwaway copy ──────────────────────────────────────────────

def _git(repo: Path, *args: str) -> str:
    try:
        proc = subprocess.run(["git", "-C", str(repo), *args],
                              capture_output=True, env=_verifier().git_env())
    except OSError as exc:
        raise RecheckError("could not start git: {}".format(exc)) from None
    if proc.returncode != 0:
        raise RecheckError("git {} failed ({}): {}".format(
            args[0], proc.returncode,
            proc.stderr.decode("utf-8", "replace").strip()))
    return proc.stdout.decode("utf-8", "surrogateescape")


def copy_tree(repo: Path, dest: Path, links=()) -> None:
    """The files git knows about, as they are on disk now, into `dest`."""
    listed = _git(repo, "ls-files", "-z", "--cached", "--others",
                  "--exclude-standard")
    for rel in sorted(set(listed.split("\0")) - {""}):
        src = repo / rel
        if not src.is_symlink() and not src.is_file():
            continue  # deleted on disk, or a submodule directory
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, out, follow_symlinks=False)
    for link in links:
        src = (repo / link).resolve()
        if not src.exists():
            raise RecheckError("--link {}: not in {}".format(link, repo))
        out = dest / link
        if not out.exists():
            out.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(src, out)


def _inside(root: Path, rel: str) -> Path:
    """`rel` under `root`, refusing any path that resolves out of the copy.
    A linked directory points back at the real tree, and writing through it
    would mutate in place."""
    base = root.resolve()
    path = (base / rel).resolve()
    if base not in path.parents:
        raise RecheckError("target {!r} resolves outside the throwaway copy"
                           .format(rel))
    return path


def occurrences(haystack: bytes, needle: bytes) -> int:
    """How many positions `needle` starts at, overlapping ones included."""
    count, at = 0, haystack.find(needle)
    while at != -1:
        count += 1
        at = haystack.find(needle, at + 1)
    return count


# ── one entry ───────────────────────────────────────────────────────────────

def recheck(repo: Path, entry: Entry, timeout: int = 600, links=()) -> Outcome:
    """Run one stored mutation in a fresh copy of `repo`."""
    vg = _verifier()

    def says(status: str, reason: str, weak: bool = False) -> Outcome:
        return Outcome(entry, status, reason, weak)

    with tempfile.TemporaryDirectory(prefix="mutation-recheck-") as td:
        root = Path(td).resolve() / "copy"
        root.mkdir()
        try:
            copy_tree(repo, root, links)
            target = _inside(root, entry.target)
            if not target.is_file():
                return says(STALE, "the target file {} is gone".format(entry.target))
            before = target.read_bytes()
            find = entry.find.encode("utf-8")
            count = occurrences(before, find)
            if count == 0:
                return says(STALE, "the text to find is no longer in {}"
                            .format(entry.target))
            if count > 1:
                return says(AMBIGUOUS, "the text to find is in {} at {} places"
                            .format(entry.target, count))

            base = vg.run_guard(root, entry.command, timeout)
            if base.exit_code != 0:
                last = (base.output.strip().splitlines() or ["no output"])[-1]
                return says(COULD_NOT_RUN, "the guard was not green before the "
                            "mutation ({}): {}".format(
                                _exit_word(base.exit_code), last[:200]))

            # The guard ran in this copy, so its own writes are here. The
            # target is written from the bytes read before that run.
            target.write_bytes(
                before.replace(find, entry.replace.encode("utf-8"), 1))
            run = vg.run_guard(root, entry.command, timeout)
        except (vg.GuardNotRun, RecheckError, OSError) as exc:
            return says(COULD_NOT_RUN, "{}: {}".format(type(exc).__name__, exc))

    if run.exit_code is None or run.exit_code < 0:
        # Killed or timed out is a run that was cut off, not a red (6.3).
        return says(COULD_NOT_RUN, "the mutated run did not finish ({})"
                    .format(_exit_word(run.exit_code)))
    if run.exit_code == 0:
        return says(STAYED_GREEN, "the guard passed with the mutation in place")
    weak, why = vg.grade_red(run.output)
    return says(RED, why, weak)


def _exit_word(code) -> str:
    if code is None:
        return "timed out"
    return "killed by signal {}".format(-code) if code < 0 \
        else "exit {}".format(code)


# ── selection ───────────────────────────────────────────────────────────────

def changed_entries(repo: Path, entries: list, registry: Path, ref: str) -> list:
    """Entries whose target, guard or stored mutation changed since `ref`."""
    if ref.startswith("-"):
        raise RecheckError("--changed-since {!r} is not a git ref".format(ref))
    _git(repo, "rev-parse", "--verify", "--quiet", ref + "^{commit}")
    top = Path(_git(repo, "rev-parse", "--show-toplevel").rstrip("\n")).resolve()
    prefix = repo.resolve().relative_to(top).as_posix()
    prefix = "" if prefix == "." else prefix + "/"
    names = _git(repo, "diff", "--name-only", "--no-renames", "-z", ref)
    fresh = _git(repo, "ls-files", "-z", "--others", "--exclude-standard",
                 "--full-name")
    changed = set((names + fresh).split("\0")) - {""}

    def touched(path: str) -> bool:
        full = prefix + os.path.normpath(path).replace(os.sep, "/")
        return full in changed or any(c.startswith(full + "/") for c in changed)

    old: dict = {}
    try:
        rel = registry.resolve().relative_to(top).as_posix()
    except ValueError:
        raise RecheckError("the registry is outside the repository, so what "
                           "changed in it since {} is unknown".format(ref)) from None
    if _git(repo, "ls-tree", "--full-tree", "--name-only", ref, "--", rel).strip():
        old = {e.id: e for e in parse_registry(
            _git(repo, "show", "{}:{}".format(ref, rel)),
            "{} at {}".format(rel, ref))}
    return [e for e in entries
            if old.get(e.id) != e or touched(e.target)
            or any(touched(g) for g in e.guard)]


def report(outcomes: list) -> int:
    for o in outcomes:
        word = o.status + (" (weak)" if o.weak else "")
        print("[mutation-recheck] {:<14} {}: {}".format(word, o.entry.id, o.reason))
    counts = {s: sum(o.status == s for o in outcomes)
              for s in (RED,) + FAILING + (COULD_NOT_RUN,)}
    print("[mutation-recheck] {} entries: {}".format(
        len(outcomes), ", ".join("{} {}".format(n, s) for s, n in counts.items())))
    if any(counts[s] for s in FAILING):
        print("[mutation-recheck] FAIL - a guard whose stored mutation does not "
              "turn it red is not known to guard anything.")
        return 1
    if counts[COULD_NOT_RUN]:
        print("[mutation-recheck] INCONCLUSIVE - not a pass (2.9).")
        return 2
    print("[mutation-recheck] OK - every selected guard went red.")
    return 0


# ── selfcheck ───────────────────────────────────────────────────────────────

_TARGET = "LIMIT = 10\n\n\ndef allowed(n):\n    return n <= LIMIT\n"
_REAL = "import app\nassert app.allowed(10)\nassert not app.allowed(11)\n"
_DECOR = "import app\nassert app.allowed(10)\n"


def _fixture(root: Path) -> dict:
    """A small repository with a real guard and a decorative one."""
    (root / "app.py").write_text(_TARGET, encoding="utf-8")
    (root / "real.py").write_text(_REAL, encoding="utf-8")
    (root / "decor.py").write_text(_DECOR, encoding="utf-8")
    env = _verifier().git_env()
    subprocess.run(["git", "init", "-q", str(root)], check=True, env=env,
                   capture_output=True)
    py = shlex.quote(sys.executable)
    base = {"target": "app.py", "find": "return n <= LIMIT",
            "replace": "return True", "guard": ["real.py"],
            "command": py + " real.py"}
    return {
        "real": dict(base, id="real"),
        "decor": dict(base, id="decor", guard=["decor.py"],
                      command=py + " decor.py"),
        "stale": dict(base, id="stale", find="return n < CEILING"),
        "ambiguous": dict(base, id="ambiguous", find="LIMIT"),
        "broken": dict(base, id="broken", command=py + " absent.py"),
    }


def selfcheck() -> bool:
    """Through the CLI, a known-good and a known-bad for each answer (6.7)."""
    import contextlib
    import io

    problems: list = []
    with tempfile.TemporaryDirectory() as td:
        root = Path(td).resolve()
        try:
            fixture = _fixture(root)
        except (RecheckError, OSError, subprocess.CalledProcessError) as exc:
            print("[mutation-recheck] SELFCHECK FAILED: the fixture could not "
                  "be built, so nothing was shown: {}".format(exc))
            return False
        registry = root / "mutations.json"
        for name, want_rc, want_word in (
                ("real", 0, RED), ("decor", 1, STAYED_GREEN),
                ("stale", 1, STALE), ("ambiguous", 1, AMBIGUOUS),
                ("broken", 2, COULD_NOT_RUN)):
            registry.write_text(json.dumps(
                {"version": 1, "entries": [fixture[name]]}), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                rc = main(["--registry", str(registry), "--repo", str(root)])
            said = out.getvalue()
            if rc != want_rc or "] {:<14} {}:".format(want_word, name) not in said:
                problems.append("{}: expected {} and exit {}, got exit {}: {}"
                                .format(name, want_word, want_rc, rc, said.strip()))
        if (root / "app.py").read_text(encoding="utf-8") != _TARGET:
            problems.append("the source tree was mutated in place")
    for p in problems:
        print("[mutation-recheck] SELFCHECK FAILED: " + p)
    if not problems:
        print("[mutation-recheck] selfcheck ok: a real guard went red, a "
              "decorative one was caught, a stale and an ambiguous mutation "
              "were refused by name, a guard already red was not counted, and "
              "the source tree was not touched")
    return not problems


# ── CLI ─────────────────────────────────────────────────────────────────────

def main(argv: list | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or "--selfcheck" in argv:
        return 0 if selfcheck() else 1
    ap = argparse.ArgumentParser(
        prog="mutation_recheck.py", allow_abbrev=False, description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--registry", required=True, type=Path)
    ap.add_argument("--repo", type=Path, default=Path("."))
    pick = ap.add_mutually_exclusive_group()
    pick.add_argument("--sample", type=int, metavar="N")
    pick.add_argument("--changed-since", metavar="REF")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--link", action="append", default=[], metavar="PATH")
    args = ap.parse_args(argv)

    try:
        try:
            text = args.registry.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise RecheckError("cannot read the registry: {}".format(exc)) from None
        entries = parse_registry(text, str(args.registry))
        chosen = entries
        if args.sample is not None:
            if args.sample < 1:
                raise RecheckError("--sample needs at least 1")
            seed = args.seed if args.seed is not None else random.randrange(10**6)
            chosen = random.Random(seed).sample(
                entries, min(args.sample, len(entries)))
            print("[mutation-recheck] sample of {} from {}, --seed {}".format(
                len(chosen), len(entries), seed))
        elif args.changed_since is not None:
            chosen = changed_entries(args.repo, entries, args.registry,
                                     args.changed_since)
            print("[mutation-recheck] {} of {} entries changed since {}".format(
                len(chosen), len(entries), args.changed_since))
            if not chosen:
                print("[mutation-recheck] nothing selected, so nothing was "
                      "checked. Not a finding, and not a pass either.")
                return 0
        outcomes = [recheck(args.repo, e, args.timeout, args.link) for e in chosen]
    except RecheckError as exc:
        print("[mutation-recheck] could not run: {}".format(exc), file=sys.stderr)
        return 2
    return report(outcomes)


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
# Copyright 2026 Varun Mundra. Licensed under the Apache License, Version 2.0.
# Part of Sutradhar: https://github.com/sutradharhq/sutradhar
"""Guard: every read is called as every identity, with two owners' data (2.1).

*Scar, twice over: a separation guard walked every route that took an owner
argument and skipped every route that took none, and the routes with no
argument were the ones that leaked. And several of the worst defects
in the same product had a test nearby whose fixture held one owner's data.
With one owner in the fixture, no isolation defect can show.*

Two halves.

**The sweep (library).** Plant a unique marker in each owner's data, then:

    from sutradhar_guards.two_owner_sweep import Identity, sweep

    result = sweep(
        operations=["GET /records", "GET /export"],
        identities=[Identity("ann", owner="a", role="viewer"),
                    Identity("bob", owner="b", role="viewer"),
                    Identity("sam", owner="a", role="support", sees=("b",))],
        markers={"a": "mark-a-7f3k2q", "b": "mark-b-9x1m5t"},
        fetch=call_the_real_route,     # (operation, identity) -> response
    )
    result.assert_isolated()

It calls every operation as every identity itself, so a pair cannot be missed
by the test's author. Three verdicts:

    LEAKED          a response held another owner's marker, and the identity's
                    declared scope (`sees`) does not allow that owner.
    COULD_NOT_TELL  no leak seen, but the sweep did not test the boundary:
                    fewer than two owners, an operation where an owner never
                    saw their own marker (the detector is blind there), an
                    operation skipped without a reason, or a call that failed.
    ISOLATED        neither.

`assert_isolated()` raises on both of the first two. `fetch` returns whatever
the caller would receive, a refusal included. Returning None means the call
was not made, which counts as a skip nobody explained. Record a deliberate
skip in `skips={operation: reason}`, and an operation that returns no owned
data in `markerless={operation: reason}`. A markerless operation is still
called and still searched.

`sweep_destructive` is the same idea for a delete or an undo: act as one owner
and require every other owner's marker to still be there. *Scar: an undo
removed rows by a content fingerprint and took other owners' rows with it.*
Plant the SAME content for both owners, with the marker in a field the action
does not key on, or that defect cannot show.

**The route table (CLI).** The class is defined by what a route does, never by
the presence of the argument the fix added. Given the table, every read route
that takes no owner parameter is a finding unless a shrink-only allowlist
holds it:

    python two_owner_sweep.py --routes routes.txt \\
        --allowlist two_owner_allowlist.json --owner-param owner_id
    python two_owner_sweep.py --selfcheck

One route per line: method, path, then the parameters its handler takes. A
`{name}` or `:name` in the path is a parameter too. Print the table from the
running app, not by hand. `#` starts a comment line.

    GET  /records            owner_id limit
    GET  /export
    POST /search             owner_id query  [read]

GET, HEAD and QUERY are reads. Mark any other route that returns data `[read]`.
A route that takes the owner from the session belongs on the allowlist, and in
the sweep, which is what proves it.

Exit 0 no new finding, 1 a new or a stale allowlist entry, 2 the check could
not run. The allowlist is a `ratchet.py` baseline; keep the two files in the
same directory.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Mapping

ISOLATED = "ISOLATED"
LEAKED = "LEAKED"
COULD_NOT_TELL = "COULD_NOT_TELL"

EXIT = {ISOLATED: 0, LEAKED: 1, COULD_NOT_TELL: 2}

DEFAULT_OWNER_PARAMS = ("owner", "owner_id", "tenant", "tenant_id")
READ_METHODS = frozenset({"GET", "HEAD", "QUERY"})

#: Plain characters only: a marker that JSON, HTML or a URL would escape can
#: be present in a response and not be found in it.
_MARKER = re.compile(r"[A-Za-z0-9_-]{8,}")


class SweepError(Exception):
    """The check could not run. Never a verdict on any route."""


def _ratchet():
    """`ratchet`, as a package sibling or as a file in this directory."""
    try:
        from . import ratchet
    except ImportError:
        try:
            import ratchet
        except ImportError as exc:
            raise SweepError("ratchet.py is not beside this file ({}). Copy "
                             "both into one directory.".format(exc)) from None
    return ratchet


# ── the sweep ───────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Identity:
    """Who is calling. `sees` names the OTHER owners its scope allows."""
    name: str
    owner: str
    role: str
    sees: tuple = ()

    def may_see(self, owner: str) -> bool:
        return owner == self.owner or owner in self.sees


@dataclass
class SweepResult:
    leaks: list = field(default_factory=list)
    untested: list = field(default_factory=list)
    calls: int = 0

    @property
    def verdict(self) -> str:
        if self.leaks:
            return LEAKED
        return COULD_NOT_TELL if self.untested else ISOLATED

    @property
    def exit_code(self) -> int:
        return EXIT[self.verdict]

    def summary(self) -> str:
        lines = ["[two-owner-sweep] {}: {} call(s), {} leak(s), {} reason(s) "
                 "the boundary was not tested".format(
                     self.verdict, self.calls, len(self.leaks), len(self.untested))]
        lines += ["  leak: " + p for p in self.leaks]
        lines += ["  not tested: " + p for p in self.untested]
        return "\n".join(lines)

    def assert_isolated(self) -> None:
        if self.verdict != ISOLATED:
            raise AssertionError(self.summary())


def _text(response) -> str:
    """What a reader of the response could find in it, case ignored."""
    if isinstance(response, (bytes, bytearray)):
        response = bytes(response).decode("utf-8", "replace")
    if not isinstance(response, str):
        response = json.dumps(response, default=str, ensure_ascii=False)
    return response.casefold()


def _fixture_problems(operations, identities, markers) -> list:
    """Why this fixture could not show a leak even if there were one."""
    out: list = []
    owners = {i.owner for i in identities}
    if len(owners) < 2:
        out.append("the fixture has {} owner(s); a boundary needs two".format(
            len(owners)))
    if not operations:
        out.append("no operations were given")
    if len(set(operations)) != len(operations):
        out.append("an operation is listed twice")
    if len({i.name for i in identities}) != len(identities):
        out.append("two identities share a name")
    for owner in sorted(owners - set(markers)):
        out.append("owner {!r} has no marker planted".format(owner))
    for owner in sorted(set(markers) - owners):
        out.append("owner {!r} has a marker and no identity to see it".format(owner))
    folded = {o: str(m).casefold() for o, m in markers.items()}
    for owner, mark in sorted(folded.items()):
        if not _MARKER.fullmatch(mark):
            out.append("the marker for {!r} must be 8 or more of A-Z a-z 0-9 "
                       "_ -, or an encoded response can hide it".format(owner))
        for other, theirs in folded.items():
            if other != owner and mark in theirs:
                out.append("the marker for {!r} is contained in the marker for "
                           "{!r}".format(owner, other))
    for owner in sorted(owners & set(markers)):
        if len(owners) > 1 and all(i.may_see(owner) for i in identities):
            out.append("every identity is allowed to see owner {!r}, so no "
                       "call could leak it".format(owner))
    return out


def _call_all(operations, identities, markers, fetch) -> tuple:
    """`({(operation, identity name): owners seen}, problems, calls)`."""
    folded = {o: m.casefold() for o, m in markers.items()}
    seen: dict = {}
    problems: list = []
    calls = 0
    for op in operations:
        for who in identities:
            calls += 1
            try:
                response = fetch(op, who)
                body = None if response is None else _text(response)
            except Exception as exc:  # the caller's code: any type can arrive
                problems.append("{} as {}: the call failed: {}: {}".format(
                    op, who.name, type(exc).__name__, exc))
            else:
                if body is None:
                    problems.append("{} as {}: skipped with no recorded reason"
                                    .format(op, who.name))
                else:
                    seen[(op, who.name)] = {
                        o for o, m in folded.items() if m in body}
    return seen, problems, calls


def _reasons(name: str, given: Mapping, operations) -> list:
    out = ["{} {!r} has no reason".format(name, op)
           for op, why in given.items() if not str(why or "").strip()]
    return out + ["{} {!r} is not one of the operations".format(name, op)
                  for op in given if op not in operations]


def sweep(operations: Iterable, identities: Iterable, markers: Mapping,
          fetch: Callable, skips: Mapping | None = None,
          markerless: Mapping | None = None) -> SweepResult:
    """Call every operation as every identity and look for foreign markers."""
    operations, identities = list(operations), list(identities)
    skips, markerless = dict(skips or {}), dict(markerless or {})
    result = SweepResult(untested=_fixture_problems(operations, identities, markers))
    if result.untested:
        return result
    result.untested += _reasons("skip", skips, operations)
    result.untested += _reasons("markerless", markerless, operations)

    called = [op for op in operations if op not in skips]
    if not called:
        result.untested.append("every operation is skipped")
    seen, problems, result.calls = _call_all(called, identities, markers, fetch)
    result.untested += problems
    for op in called:
        for who in identities:
            for owner in sorted(seen.get((op, who.name), ())):
                if not who.may_see(owner):
                    result.leaks.append(
                        "{} as {} (owner {}, role {}) returned owner {}'s marker"
                        .format(op, who.name, who.owner, who.role, owner))
        for owner in sorted(markers):
            if op not in markerless and not any(
                    owner in seen.get((op, i.name), ())
                    for i in identities if i.owner == owner):
                result.untested.append(
                    "{}: owner {} never saw their own marker, so a leak of it "
                    "here would not be seen either".format(op, owner))
    return result


def sweep_destructive(operations: Iterable, identities: Iterable,
                      markers: Mapping, fetch: Callable, actor: Identity,
                      act: Callable) -> SweepResult:
    """Run `act(actor)`, then require every other owner's data to survive.

    `operations` are the reads used to look. The action must also remove
    something of the actor's own, or it was not shown to do anything.
    """
    operations, identities = list(operations), list(identities)
    result = SweepResult(untested=_fixture_problems(operations, identities, markers))
    if actor not in identities:
        result.untested.append("the actor is not one of the identities")
    if result.untested:
        return result

    before, problems, calls = _call_all(operations, identities, markers, fetch)
    result.untested += problems
    result.calls = calls
    for owner in sorted(markers):
        if not any(owner in before.get((op, i.name), ()) for op in operations
                   for i in identities if i.owner == owner):
            result.untested.append("owner {} never saw their own marker before "
                                   "the action".format(owner))
    if result.untested:
        return result  # nothing destructive runs on a fixture that is blind

    try:
        act(actor)
    except Exception as exc:  # the caller's code: any type can arrive
        result.untested.append("the action failed: {}: {}".format(
            type(exc).__name__, exc))
    after, problems, calls = _call_all(operations, identities, markers, fetch)
    result.untested += problems
    result.calls += calls
    acted = False
    for op in operations:
        for who in identities:
            if (op, who.name) not in after or who.owner not in before[(op, who.name)]:
                continue
            gone = who.owner not in after[(op, who.name)]
            if who.owner == actor.owner:
                acted = acted or gone
            elif gone:
                result.leaks.append(
                    "the action as {} (owner {}) removed owner {}'s data: {} as "
                    "{} no longer returns it".format(
                        actor.name, actor.owner, who.owner, op, who.name))
    if not acted:
        result.untested.append("the actor's own data did not change, so the "
                               "action was not shown to do anything")
    return result


# ── the route table ─────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Route:
    method: str
    path: str
    params: frozenset
    read: bool

    @property
    def key(self) -> str:
        return "{} {}".format(self.method, self.path)


_PATH_PARAM = re.compile(r"\{(\w+)[^}]*\}|:(\w+)")


def parse_routes(text: str, source: str = "<routes>") -> list:
    """Every route, or a SweepError. A line that cannot be read is refused."""
    routes: dict = {}
    for n, raw in enumerate(text.splitlines(), 1):
        words = raw.split()
        if not words or words[0].startswith("#"):
            continue
        where = "{}:{}".format(source, n)
        if len(words) < 2 or not re.fullmatch(r"[A-Za-z]+", words[0]) \
                or not words[1].startswith("/"):
            raise SweepError("{}: {!r} is not `METHOD /path param ...`"
                             .format(where, raw.strip()))
        method, path, rest = words[0].upper(), words[1], words[2:]
        read = method in READ_METHODS or "[read]" in rest
        params = [w for w in rest if w != "[read]"]
        bad = [p for p in params if not re.fullmatch(r"\w+", p)]
        if bad:
            raise SweepError("{}: {!r} is not a parameter name".format(where, bad[0]))
        params += [a or b for a, b in _PATH_PARAM.findall(path)]
        route = Route(method, path, frozenset(params), read)
        if route.key in routes:
            raise SweepError("{}: {} is listed twice".format(where, route.key))
        routes[route.key] = route
    if not any(r.read for r in routes.values()):
        raise SweepError("{}: no read route in the table, so nothing was "
                         "checked".format(source))
    return list(routes.values())


def unscoped_reads(routes: Iterable, owner_params=DEFAULT_OWNER_PARAMS) -> list:
    """Read routes that take none of `owner_params`, as `Route` objects."""
    names = set(owner_params)
    return [r for r in routes if r.read and not (r.params & names)]


# ── selfcheck ───────────────────────────────────────────────────────────────

def selfcheck() -> bool:
    """A leaking app and a sound one, a blind fixture, and both route tables."""
    import contextlib
    import io
    import tempfile

    problems: list = []
    ann = Identity("ann", "a", "viewer")
    bob = Identity("bob", "b", "viewer")
    marks = {"a": "mark-a-7f3k2q", "b": "mark-b-9x1m5t"}

    def expect(label: str, got: SweepResult, want: str) -> None:
        if got.verdict != want:
            problems.append("{}: expected {}, got {}".format(
                label, want, got.summary()))

    def sound(op, who):
        return {"rows": [marks[who.owner]]}

    def leaky(op, who):
        return {"rows": sorted(marks.values())}

    expect("a sound app", sweep(["GET /r"], [ann, bob], marks, sound), ISOLATED)
    expect("a leaking app", sweep(["GET /r"], [ann, bob], marks, leaky), LEAKED)
    expect("one owner", sweep(["GET /r"], [ann], {"a": marks["a"]}, sound),
           COULD_NOT_TELL)
    expect("a blind fetch", sweep(["GET /r"], [ann, bob], marks,
                                  lambda op, who: "[]"), COULD_NOT_TELL)
    expect("a silent skip", sweep(["GET /r"], [ann, bob], marks,
                                  lambda op, who: None), COULD_NOT_TELL)

    for label, own_only, want in (("an undo that takes everyone's rows", False,
                                   LEAKED), ("a scoped undo", True, ISOLATED)):
        rows = dict(marks)

        def undo(who, rows=rows, own_only=own_only):
            for owner in [who.owner] if own_only else list(rows):
                del rows[owner]

        expect(label, sweep_destructive(
            ["GET /r"], [ann, bob], marks,
            lambda op, who, rows=rows: rows.get(who.owner, ""), ann, undo), want)

    with tempfile.TemporaryDirectory() as td:
        table, allow = Path(td) / "routes.txt", Path(td) / "allow.json"
        for label, body, allowed, want in (
                ("a scoped read", "GET /r owner_id\n", [], 0),
                ("a read with no owner", "GET /r limit\n", [], 1),
                ("an allowed one", "GET /r limit\n", ["GET /r"], 0),
                ("a stale allowance", "GET /r owner_id\n", ["GET /r"], 1),
                ("a table with no read", "POST /r\n", [], 2)):
            table.write_text(body, encoding="utf-8")
            allow.write_text(json.dumps(allowed), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                rc = main(["--routes", str(table), "--allowlist", str(allow)])
            if rc != want:
                problems.append("{}: expected exit {}, got {}: {}".format(
                    label, want, rc, out.getvalue().strip()))

    for p in problems:
        print("[two-owner-sweep] SELFCHECK FAILED: " + p)
    if not problems:
        print("[two-owner-sweep] selfcheck ok: a leak and an undo that crossed "
              "owners were caught, a one-owner fixture, a blind fetch and a "
              "silent skip were not counted as a pass, and a read route with "
              "no owner parameter was flagged")
    return not problems


# ── CLI ─────────────────────────────────────────────────────────────────────

def main(argv: list | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or "--selfcheck" in argv:
        return 0 if selfcheck() else 1
    ap = argparse.ArgumentParser(
        prog="two_owner_sweep.py", allow_abbrev=False, description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--routes", required=True, type=Path)
    ap.add_argument("--allowlist", type=Path,
                    default=Path("two_owner_allowlist.json"))
    ap.add_argument("--owner-param", action="append", metavar="NAME")
    ap.add_argument("--update-baseline", action="store_true")
    args = ap.parse_args(argv)

    names = args.owner_param or list(DEFAULT_OWNER_PARAMS)
    try:
        ratchet = _ratchet()
        routes = parse_routes(args.routes.read_text(encoding="utf-8"),
                              str(args.routes))
        found = [ratchet.Violation(r.key, "a read that takes none of: "
                                   + ", ".join(names))
                 for r in unscoped_reads(routes, names)]
        gate = ratchet.Ratchet(args.allowlist, "two-owner-sweep")
        reads = sum(r.read for r in routes)
        if args.update_baseline:
            gate.assert_only_shrinks(found, update=True)
            print("[two-owner-sweep] recorded {} of {} read route(s) in {}. "
                  "Review each one.".format(len(found), reads, args.allowlist))
            return 0
        # An unreadable allowlist is this guard failing, not a route.
        if args.allowlist.exists() and not isinstance(
                json.loads(args.allowlist.read_text(encoding="utf-8")), list):
            raise SweepError("{} is not a JSON list".format(args.allowlist))
        try:
            gate.assert_only_shrinks(found, update=False)
        except ratchet.RatchetError as exc:
            print(str(exc).replace("RATCHET_UPDATE=1", "--update-baseline"),
                  file=sys.stderr)
            return 1
    except (SweepError, OSError, ValueError) as exc:
        print("[two-owner-sweep] could not run: {}".format(exc), file=sys.stderr)
        return 2
    print("[two-owner-sweep] OK - {} read route(s): {} take an owner, {} on the "
          "allowlist".format(reads, reads - len(found), len(found)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

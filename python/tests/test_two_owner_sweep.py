# Copyright 2026 Varun Mundra. Licensed under the Apache License, Version 2.0.
# Part of Sutradhar: https://github.com/sutradharhq/sutradhar
"""Tests for the two-owner sweep: the leak it exists for, every way a fixture
can fail to test the boundary, the destructive half, and the route table."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sutradhar_guards import two_owner_sweep as tos  # noqa: E402
from sutradhar_guards.two_owner_sweep import (  # noqa: E402
    COULD_NOT_TELL, ISOLATED, LEAKED, Identity, sweep, sweep_destructive)

ANN = Identity("ann", "a", "viewer")
ADA = Identity("ada", "a", "admin")
BOB = Identity("bob", "b", "viewer")
MARKS = {"a": "mark-a-7f3k2q", "b": "mark-b-9x1m5t"}


def own(op, who):
    return {"rows": [MARKS[who.owner]]}


def test_a_sound_app_is_isolated_and_every_pair_was_called():
    r = sweep(["GET /x", "GET /y"], [ANN, ADA, BOB], MARKS, own)
    assert (r.verdict, r.calls, r.exit_code) == (ISOLATED, 6, 0)
    r.assert_isolated()


@pytest.mark.parametrize("wrap", [
    lambda t: t, lambda t: t.encode(), lambda t: {"deep": [{"v": t}]}, str.upper])
def test_a_leak_to_one_role_on_one_operation_is_found(wrap):
    def fetch(op, who):
        both = op == "GET /y" and who.role == "admin"
        return wrap(" ".join(MARKS.values()) if both else MARKS[who.owner])

    r = sweep(["GET /x", "GET /y"], [ANN, ADA, BOB], MARKS, fetch)
    assert r.verdict == LEAKED and r.exit_code == 1
    assert len(r.leaks) == 1 and "GET /y as ada" in r.leaks[0]
    with pytest.raises(AssertionError, match="owner b's marker"):
        r.assert_isolated()


def test_declared_scope_allows_only_the_owner_it_names():
    marks = dict(MARKS, c="mark-c-4h8w2z")
    cat = Identity("cat", "c", "viewer")
    sam = Identity("sam", "a", "support", sees=("b",))

    def fetch(op, who):
        return " ".join(marks.values()) if who is sam else marks[who.owner]

    r = sweep(["GET /x"], [ANN, BOB, cat, sam], marks, fetch)
    assert len(r.leaks) == 1 and "owner c's marker" in r.leaks[0]


@pytest.mark.parametrize("people,marks,why", [
    ([ANN, ADA], {"a": MARKS["a"]}, "1 owner"),
    ([ANN, BOB], {"a": MARKS["a"]}, "no marker planted"),
    ([ANN, BOB], {"a": "short", "b": MARKS["b"]}, "8 or more"),
    ([ANN, BOB], {"a": "mark/a/\"quoted\"", "b": MARKS["b"]}, "8 or more"),
    ([ANN, BOB], {"a": "mark-aaaa", "b": "mark-aaaa-b"}, "contained in"),
    ([ANN, Identity("bob", "b", "x", sees=("a",))], MARKS, "every identity"),
    ([ANN, ANN, BOB], MARKS, "share a name"),
])
def test_a_fixture_that_cannot_show_a_leak_is_not_a_pass(people, marks, why):
    r = sweep(["GET /x"], people, marks, lambda op, who: "")
    assert r.verdict == COULD_NOT_TELL and r.exit_code == 2 and r.calls == 0
    assert why in r.summary()
    with pytest.raises(AssertionError):
        r.assert_isolated()


def test_blindness_is_judged_per_operation():
    """One working read must not vouch for a second that returns nothing."""
    r = sweep(["GET /x", "GET /empty"], [ANN, BOB], MARKS,
              lambda op, who: "[]" if op == "GET /empty" else own(op, who))
    assert r.verdict == COULD_NOT_TELL
    assert all("GET /empty" in p for p in r.untested) and len(r.untested) == 2


def test_skips_and_markerless_operations_need_a_reason():
    ops = ["GET /x", "GET /health"]

    def fetch(op, who):
        return "up" if op == "GET /health" else own(op, who)

    def verdict(**kw):
        return sweep(ops, [ANN, BOB], MARKS, fetch, **kw).verdict

    assert verdict(markerless={"GET /health": "returns no records"}) == ISOLATED
    assert verdict(skips={"GET /health": "returns no records"}) == ISOLATED
    assert verdict(skips={"GET /health": " "}) == COULD_NOT_TELL
    assert verdict(skips={"GET /health": "ok", "GET /old": "gone"}) == COULD_NOT_TELL
    assert verdict(skips={op: "later" for op in ops}) == COULD_NOT_TELL


def test_a_markerless_operation_is_still_searched():
    r = sweep(["GET /x", "GET /health"], [ANN, BOB], MARKS,
              lambda op, who: own(op, who) if op == "GET /x" else MARKS["a"],
              markerless={"GET /health": "returns no records"})
    assert r.verdict == LEAKED


def test_an_uncalled_and_a_failed_call_are_not_a_pass():
    def quiet(op, who):
        return None if op == "GET /y" and who is BOB else own(op, who)

    def broken(op, who):
        if op == "GET /y":
            raise ConnectionError("refused")
        return own(op, who)

    for fetch, why in ((quiet, "no recorded reason"), (broken, "ConnectionError")):
        r = sweep(["GET /x", "GET /y"], [ANN, BOB], MARKS, fetch)
        assert r.verdict == COULD_NOT_TELL and why in r.summary()


# ── the destructive half ────────────────────────────────────────────────────

def destructive(remove):
    """Two owners hold the same content, so only the owner tells them apart."""
    rows = [("a", "same", MARKS["a"]), ("b", "same", MARKS["b"])]

    def fetch(op, who):
        return [r for r in rows if r[0] == who.owner]

    def act(who):
        rows[:] = [r for r in rows if not remove(r, who)]

    return sweep_destructive(["GET /x"], [ANN, BOB], MARKS, fetch, ANN, act)


def test_an_undo_keyed_on_shared_content_is_caught():
    r = destructive(lambda row, who: row[1] == "same")
    assert r.verdict == LEAKED and "removed owner b's data" in r.leaks[0]


def test_an_undo_scoped_by_owner_passes():
    assert destructive(lambda row, who: row[0] == who.owner).verdict == ISOLATED


def test_an_undo_that_does_nothing_proves_nothing():
    assert destructive(lambda row, who: False).verdict == COULD_NOT_TELL


def test_nothing_destructive_runs_on_a_blind_fixture():
    ran = []
    r = sweep_destructive(["GET /x"], [ANN, BOB], MARKS, lambda op, who: "",
                          ANN, ran.append)
    assert r.verdict == COULD_NOT_TELL and ran == []


# ── the route table ─────────────────────────────────────────────────────────

TABLE = """\
# printed from the app
GET  /records              owner_id limit
GET  /export
GET  /owners/{owner_id}/x
GET  /t/:owner_id
POST /search               query [read]
POST /records              body
"""


def cli(tmp_path, table, allowed=None, *args):
    (tmp_path / "routes.txt").write_text(table)
    allow = tmp_path / "allow.json"
    if allowed is not None:
        allow.write_text(json.dumps(allowed))
    return tos.main(["--routes", str(tmp_path / "routes.txt"),
                     "--allowlist", str(allow), *args])


def test_the_class_is_what_a_route_does_not_the_argument_it_takes():
    keys = [r.key for r in tos.unscoped_reads(tos.parse_routes(TABLE))]
    assert keys == ["GET /export", "POST /search"]


def test_the_allowlist_only_shrinks(tmp_path, capsys):
    both = ["GET /export", "POST /search"]
    assert cli(tmp_path, TABLE) == 1
    assert cli(tmp_path, TABLE, both[:1]) == 1
    assert "POST /search" in capsys.readouterr().err
    assert cli(tmp_path, TABLE, both) == 0
    assert cli(tmp_path, TABLE, both + ["GET /gone"]) == 1
    assert cli(tmp_path, TABLE, [], "--update-baseline") == 0
    assert json.loads((tmp_path / "allow.json").read_text()) == both


def test_the_owner_parameter_name_is_the_callers(tmp_path):
    assert cli(tmp_path, "GET /r account\n", []) == 1
    assert cli(tmp_path, "GET /r account\n", [], "--owner-param", "account") == 0


@pytest.mark.parametrize("table", [
    "", "POST /r owner_id\n", "GET\n", "/r GET\n", "GET /r own-er\n",
    "GET /r\nGET /r\n"])
def test_a_table_that_cannot_be_read_could_not_run(tmp_path, table):
    assert cli(tmp_path, table, []) == 2


@pytest.mark.parametrize("body", ["{", "{}"])
def test_an_unreadable_allowlist_could_not_run(tmp_path, body):
    (tmp_path / "allow.json").write_text(body)
    assert cli(tmp_path, TABLE) == 2


def test_a_missing_table_could_not_run(tmp_path):
    assert tos.main(["--routes", str(tmp_path / "nope.txt")]) == 2

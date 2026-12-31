# Copyright 2026 Varun Mundra. Licensed under the Apache License, Version 2.0.
# Part of Sutradhar: https://github.com/sutradharhq/sutradhar
"""Tests for the deletion sweep: a copy left behind, one brought back, a store
nobody mapped, a false receipt, and every way the search can prove nothing."""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sutradhar_guards import deletion_sweep as ds  # noqa: E402
from sutradhar_guards.deletion_sweep import Store, sweep_deletion  # noqa: E402

GUARD = Path(ds.__file__)


class Product:
    """Three stores. Each test breaks one thing."""

    def __init__(self):
        self.data = {"primary": set(), "cache": set(), "index": set()}
        self.receipt = True
        self.keeps = ()
        self.written = []

    def plant(self, marker):
        for rows in self.data.values():
            rows.add(marker)

    def delete(self, marker):
        for name, rows in self.data.items():
            if name not in self.keeps:
                rows.discard(marker)
        return self.receipt

    def write(self):
        self.written.append(1)

    def stores(self, **over):
        return [over.get(n) or Store(n, lambda m, rows=rows: m in rows)
                for n, rows in self.data.items()]

    def sweep(self, stores=None, **over):
        args = dict(stores=stores or self.stores(), declared=list(self.data),
                    plant=self.plant, delete=self.delete, write=self.write)
        return sweep_deletion(**dict(args, **over))


def test_a_sound_delete_is_clean_everywhere_and_the_write_ran_once():
    p = Product()
    r = p.sweep()
    assert r.verdict == ds.DELETED and r.exit_code == 0 and p.written == [1]
    assert {s for s, _ in r.stores.values()} == {ds.CLEAN}
    r.assert_deleted()


def test_a_copy_left_behind_with_a_success_receipt_is_a_false_receipt():
    p = Product()
    p.keeps = ("cache", "index")
    r = p.sweep()
    assert r.verdict == ds.NOT_DELETED and r.exit_code == 1
    assert r.stores["primary"][0] == ds.CLEAN
    assert r.stores["cache"][0] == r.stores["index"][0] == ds.HELD_AFTER_DELETE
    with pytest.raises(AssertionError, match="FALSE RECEIPT.*2 store.*cache, index"):
        r.assert_deleted()


def test_a_delete_that_admits_failure_is_not_a_false_receipt():
    p = Product()
    p.keeps, p.receipt = ("cache",), False
    r = p.sweep()
    assert r.verdict == ds.NOT_DELETED and not r.false_receipt


def test_a_record_that_returns_with_the_next_write_is_caught():
    p = Product()
    markers = []

    def plant(marker):
        markers.append(marker)
        p.plant(marker)

    r = p.sweep(plant=plant, write=lambda: p.data["index"].update(markers))
    assert r.verdict == ds.NOT_DELETED
    assert r.stores["index"][0] == ds.RETURNED_AFTER_WRITE
    assert r.stores["cache"][0] == ds.CLEAN


def test_a_store_the_code_declares_and_the_map_lacks_fails():
    p = Product()
    r = p.sweep(declared=["primary", "cache", "index", "archive"])
    assert r.verdict == ds.NOT_DELETED and r.stores["archive"][0] == ds.UNMAPPED


@pytest.mark.parametrize("answer", [False, True])
def test_a_search_that_always_says_the_same_thing_is_blind(answer):
    p = Product()
    r = p.sweep(p.stores(cache=Store("cache", lambda m: answer)))
    assert r.verdict == ds.COULD_NOT_TELL and r.exit_code == 2
    assert r.stores["cache"][0] == ds.BLIND
    with pytest.raises(AssertionError):
        r.assert_deleted()


@pytest.mark.parametrize("after", [0, 1, 2, 3])
def test_a_store_that_goes_down_at_any_point_is_never_gone(after):
    p = Product()
    calls = []

    def search(marker):
        calls.append(1)
        if len(calls) > after:
            raise ConnectionError("down")
        return marker in p.data["cache"]

    r = p.sweep(p.stores(cache=Store("cache", search)))
    assert r.verdict == ds.COULD_NOT_TELL
    assert r.stores["cache"][0] == ds.COULD_NOT_SEARCH


def test_a_store_expected_to_hold_nothing_is_named_and_still_searched():
    p = Product()
    log = Store("log", lambda m: False, not_planted="ids only")
    r = p.sweep(p.stores() + [log], declared=[*p.data, "log"])
    assert r.verdict == ds.DELETED and r.stores["log"] == (ds.NOT_PLANTED, "ids only")
    held = Store("cache", lambda m: m in p.data["cache"], not_planted="never cached")
    r = p.sweep(p.stores(cache=held))
    assert r.verdict == ds.COULD_NOT_TELL and "and does" in r.summary()


@pytest.mark.parametrize("step", ["plant", "delete", "write"])
def test_a_step_that_fails_is_not_a_pass(step):
    def boom(*_):
        raise RuntimeError("no")

    p = Product()
    r = p.sweep(**{step: boom})
    assert r.verdict != ds.DELETED and "the {} step failed".format(step) in r.summary()
    if step == "plant":
        assert p.written == []


def test_a_run_that_could_not_show_a_deletion_does_not_start():
    p = Product()
    planted = []
    for bad in (dict(declared=[]), dict(stores=p.stores() * 2),
                dict(stores=[Store("x", lambda m: False, not_planted="why")],
                     declared=["x"])):
        r = p.sweep(plant=planted.append, **bad)
        assert r.verdict == ds.COULD_NOT_TELL and r.problems
    assert planted == []


HARNESS = """\
from deletion_sweep import Store
ROWS = set()
STORES = [Store("primary", lambda m: m in ROWS)]
DECLARED_STORES = {declared}
plant = ROWS.add
def delete(marker):
    {delete}
    return True
def write():
    pass
"""


@pytest.mark.parametrize("declared,delete,rc,word", [
    (["primary"], "ROWS.discard(marker)", 0, "DELETED"),
    (["primary"], "pass", 1, "FALSE RECEIPT"),
    (["primary", "cache"], "ROWS.discard(marker)", 1, "UNMAPPED"),
    ([], "ROWS.discard(marker)", 2, "COULD_NOT_TELL"),
])
def test_the_command_runs_a_harness_file(tmp_path, declared, delete, rc, word):
    path = tmp_path / "harness.py"
    path.write_text(HARNESS.format(declared=declared, delete=delete))
    proc = subprocess.run([sys.executable, str(GUARD), "--harness", str(path)],
                          capture_output=True, text=True, timeout=60)
    assert proc.returncode == rc, proc.stdout + proc.stderr
    assert word in proc.stdout


@pytest.mark.parametrize("body", ["", "raise RuntimeError('x')\n", "def (:\n"])
def test_a_harness_that_does_not_load_could_not_run(tmp_path, body):
    path = tmp_path / "harness.py"
    path.write_text(body)
    assert ds.main(["--harness", str(path)]) == 2
    assert ds.main(["--harness", str(tmp_path / "absent.py")]) == 2

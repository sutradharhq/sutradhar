# Copyright 2026 Varun Mundra. Licensed under the Apache License, Version 2.0.
# Part of Sutradhar: https://github.com/sutradharhq/sutradhar
"""Putting old bugs back must be able to report each answer (2.2, 2.9, 6.4).

The selfcheck drives the whole command over a planted history: a bug the
suite notices, one only a new check notices, one a baseline swallows and one
nothing notices. These tests cover the arithmetic under it, and make the path
from "a verdict went vacuous" to "the selfcheck goes red" itself a test.
"""
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sutradhar_guards import past_bugs as pb  # noqa: E402
from sutradhar_guards import verify_guard as vg  # noqa: E402

CHECK = {"name": "suite", "kind": "existing", "cmd": "x"}


def ran(code, output=""):
    return pb.vg.Run(exit_code=code, output=output)


def test_selfcheck_is_clean():
    assert pb.selfcheck() == []


@pytest.mark.parametrize("name,blind", [
    ("settle", lambda outcomes: pb.COVERED),
    ("judge", lambda *a, **k: pb.SILENT),
    ("findings", lambda output, tree: pb.Counter()),
    ("digest", lambda path, checks: "same"),
])
def test_selfcheck_goes_red_when_a_part_is_blinded(monkeypatch, name, blind):
    monkeypatch.setattr(pb, name, blind)
    assert pb.selfcheck()


@pytest.mark.parametrize("good,bad,want", [
    (ran(0), ran(1, "FAILED tests/test_other.py::test_x"), pb.RED),
    (ran(0), ran(1, "FAILED tests/test_own.py::test_x"), pb.RED_OWN),
    (ran(0), ran(1, "FAILED tests/test_own.py::test_x\n"
                    "FAILED tests/test_other.py::test_y"), pb.RED),
    (ran(0), ran(0), pb.SILENT),
    (ran(1), ran(1), pb.NOT_GREEN),
    (ran(0), ran(2), pb.COULD_NOT_RUN),
    (ran(None), ran(1), pb.COULD_NOT_RUN),
])
def test_one_check_on_one_bug(good, bad, want):
    assert pb.judge(CHECK, good, bad, ["app/tests/test_own.py"]) == want


@pytest.mark.parametrize("outcomes,want", [
    ([("existing", pb.RED), ("new", pb.RED)], pb.COVERED),
    ([("existing", pb.RED_OWN), ("new", pb.RED)], pb.OWN_TEST),
    ([("existing", pb.SILENT), ("new", pb.RED)], pb.CREDITED),
    # An existing check that never answered has not missed the bug.
    ([("existing", pb.COULD_NOT_RUN), ("new", pb.RED)], pb.UNSETTLED),
    ([("existing", pb.NOT_GREEN), ("new", pb.RED)], pb.UNSETTLED),
    ([("existing", pb.BANKED), ("new", pb.SILENT)], pb.BANKED),
    ([("existing", pb.SILENT), ("new", pb.COULD_NOT_RUN)], pb.UNSETTLED),
    ([("existing", pb.SILENT)], pb.MISSED),
])
def test_what_the_checks_add_up_to(outcomes, want):
    assert pb.settle(outcomes) == want


def test_a_finding_that_only_moved_is_the_same_finding(tmp_path):
    a = pb.findings(f"{tmp_path}/a.py:10: swallowed\n1 finding", tmp_path)
    b = pb.findings(f"{tmp_path}/a.py:42: swallowed\n1 finding", tmp_path)
    assert not b - a
    two = pb.findings("a.py:42: swallowed\na.py:50: swallowed", tmp_path)
    assert two - a, "a second finding of the same kind must still count"


@pytest.fixture
def history(tmp_path):
    return pb._fixture(tmp_path)


def commit(repo, subject, **files):
    for name, text in files.items():
        (repo / name).write_text(text)
    for args in (["add", "."], ["commit", "-q", "--allow-empty", "-m", subject]):
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c",
                        "user.email=t@sutradhar.invalid", "-c",
                        "commit.gpgsign=false", *args],
                       check=True, env=vg.git_env())


def sample(repo, out, *extra):
    return pb.main(["sample", "--repo", str(repo), "--out", str(out), *extra])


def test_the_sample_counts_what_it_left_out(history, tmp_path):
    repo, _ = history
    commit(repo, "fix: a test", **{"tests/test_more.py": "x = 1\n"})
    assert sample(repo, tmp_path / "l.json", "--holdout", "1") == 0
    data = pb.read_json(tmp_path / "l.json")
    assert data["population"] == {"matched": 5, "eligible": 4, "skipped": {
        "changes no production code": 1}}
    assert [r["set"] for r in data["rows"]] == ["holdout"] + ["study"] * 3


def test_the_newest_fixes_are_the_ones_held_out(history, tmp_path):
    repo, _ = history
    sample(repo, tmp_path / "l.json", "--holdout", "2", "--size", "1", "--seed", "3")
    held = [r["sha"] for r in pb.read_json(tmp_path / "l.json")["rows"]
            if r["set"] == "holdout"]
    newest = vg._git(repo, "log", "--format=%H", "-2").split()
    assert held == newest


def test_a_second_draw_over_the_same_ledger_is_refused(history, tmp_path):
    repo, _ = history
    assert sample(repo, tmp_path / "l.json") == 0
    assert sample(repo, tmp_path / "l.json", "--seed", "2") == 2


def test_a_bug_the_tree_moved_past_stays_in_the_denominator(history, tmp_path, capsys):
    repo, here = history
    commit(repo, "rewrite", **{"a.py": "entirely = 'different'\n"})
    ledger = str(tmp_path / "l.json")
    sample(repo, ledger, "--holdout", "0")
    pb.main(["replay", "--repo", str(repo), "--ledger", ledger,
             "--checks", str(here / "checks.json")])
    verdicts = {r["subject"]: r["result"]["verdict"] for r in pb.read_json(ledger)["rows"]}
    assert verdicts["fix: a"] == pb.NO_REPLAY
    capsys.readouterr()
    pb.main(["report", "--repo", str(repo), "--ledger", ledger])
    out = capsys.readouterr().out
    assert "study: 4 bugs" in out and "1 could not be put back" in out


def test_replaying_leaves_the_repository_as_it_was(history, tmp_path):
    repo, here = history
    ledger = str(tmp_path / "l.json")
    sample(repo, ledger, "--holdout", "0")
    before = vg._git(repo, "rev-parse", "HEAD"), vg._git(repo, "status", "--porcelain")
    pb.main(["replay", "--repo", str(repo), "--ledger", ledger,
             "--checks", str(here / "checks.json")])
    after = vg._git(repo, "rev-parse", "HEAD"), vg._git(repo, "status", "--porcelain")
    assert before == after
    assert len(vg._git(repo, "worktree", "list").splitlines()) == 1


def test_a_new_check_must_name_its_files(tmp_path):
    path = tmp_path / "checks.json"
    pb.write_json(path, {"checks": [{"name": "n", "kind": "new", "cmd": "true"}]})
    with pytest.raises(pb.CannotTell, match="names its own"):
        pb.load_checks(path)


@pytest.mark.parametrize("argv", [
    [], ["replay"], ["sample", "--out"], ["sample", "--out", "x", "--size", "many"],
    ["replay", "--ledger", "l", "--checks", "c", "--set", "all"],
    ["report", "--ledger", "/nonexistent/ledger.json"],
])
def test_bad_usage_is_not_a_verdict(argv):
    assert pb.main(argv) == 2

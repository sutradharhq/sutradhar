# Copyright 2026 Varun Mundra. Licensed under the Apache License, Version 2.0.
# Part of Sutradhar: https://github.com/sutradharhq/sutradhar
"""Tests for the stored-mutation recheck (2.2): one per answer, through the
CLI, plus the selection modes and the promise that the source is not touched.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sutradhar_guards import mutation_recheck as mr  # noqa: E402
from sutradhar_guards.verify_guard import git_env  # noqa: E402

PY = '"{}"'.format(sys.executable)
APP = "LIMIT = 10\n\n\ndef allowed(n):\n    return n <= LIMIT\n"


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t",
                    "-c", "user.email=t@example.com", *args],
                   check=True, capture_output=True, env=git_env())


def entry(**over) -> dict:
    return dict({"id": "cap", "target": "app.py", "find": "n <= LIMIT",
                 "replace": "True", "guard": ["guard.py"],
                 "command": PY + " guard.py"}, **over)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    (tmp_path / "app.py").write_text(APP)
    (tmp_path / "other.py").write_text("X = 1\n")
    (tmp_path / "guard.py").write_text("import app\nassert not app.allowed(11)\n")
    (tmp_path / "weak.py").write_text("import app\nassert app.allowed(1)\n")
    (tmp_path / "other_guard.py").write_text("import other\nassert other.X == 1\n")
    git(tmp_path, "init", "-q")
    return tmp_path


def run(repo: Path, *entries: dict, args=()) -> int:
    reg = repo / "mutations.json"
    reg.write_text(json.dumps({"version": 1, "entries": list(entries)}))
    return mr.main(["--registry", str(reg), "--repo", str(repo), *args])


OTHER = entry(id="other", target="other.py", find="X = 1", replace="X = 2",
              guard=["other_guard.py"], command=PY + " other_guard.py")


@pytest.mark.parametrize("over,rc,word", [
    ({}, 0, mr.RED),
    ({"guard": "weak.py", "command": PY + " weak.py"}, 1, mr.STAYED_GREEN),
    ({"find": "n < CEILING"}, 1, mr.STALE),
    ({"target": "gone.py"}, 1, mr.STALE),
    ({"find": "LIMIT"}, 1, mr.AMBIGUOUS),
    ({"command": PY + " absent.py"}, 2, mr.COULD_NOT_RUN),
    ({"command": "no-such-program-here"}, 2, mr.COULD_NOT_RUN),
    ({"command": PY + " guard.py | cat"}, 2, mr.COULD_NOT_RUN),
])
def test_each_answer_has_its_own_word_and_exit_code(repo, capsys, over, rc, word):
    assert run(repo, entry(**over)) == rc
    assert "] {:<14} cap:".format(word) in capsys.readouterr().out
    assert (repo / "app.py").read_text() == APP, "mutated in place"


def test_a_guard_that_was_already_red_says_what_it_printed(repo, capsys):
    (repo / "guard.py").write_text("raise SystemExit('no module named x')\n")
    assert run(repo, entry()) == 2
    assert "(exit 1): no module named x" in capsys.readouterr().out


def test_a_failure_outranks_a_could_not_run(repo):
    assert run(repo, entry(find="absent text"),
               entry(id="b", command=PY + " absent.py")) == 1


def test_a_red_by_import_crash_is_marked_weak(repo, capsys):
    assert run(repo, entry(find="def allowed", replace="import nope_x\ndef allowed")) == 0
    assert "RED (weak)" in capsys.readouterr().out


def test_a_mutant_that_was_killed_is_not_a_red(repo, capsys):
    """A run cut off by a signal says nothing about the guard (6.3)."""
    kill = "(__import__('os').kill(__import__('os').getpid(), 9))"
    assert run(repo, entry(replace=kill)) == 2
    assert "killed by signal 9" in capsys.readouterr().out


def test_a_timeout_is_not_a_red(repo, capsys):
    slow = "__import__('time').sleep(60)"
    assert run(repo, entry(replace=slow), args=["--timeout", "3"]) == 2
    assert "timed out" in capsys.readouterr().out


def test_one_mutant_cannot_poison_the_next_entry(repo, capsys):
    """Each entry gets a fresh copy: the first mutant here breaks a file the
    second entry's decorative guard reads, which would turn it red for free."""
    spoil = "open('weak.py', 'w').write('raise SystemExit(1)')"
    assert run(repo, entry(replace=spoil),
               entry(id="b", guard="weak.py", command=PY + " weak.py")) == 1
    assert "STAYED_GREEN   b:" in capsys.readouterr().out


def test_uncommitted_edits_are_what_is_checked(repo, capsys):
    git(repo, "add", "app.py", "guard.py")
    git(repo, "commit", "-qm", "x")
    (repo / "app.py").write_text(APP.replace("n <= LIMIT", "n < LIMIT + 1"))
    assert run(repo, entry()) == 1
    assert "STALE" in capsys.readouterr().out


def test_a_target_outside_the_copy_is_refused(repo, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside") / "real.py"
    outside.write_text(APP)
    (repo / "linked.py").symlink_to(outside)
    assert run(repo, entry(target="linked.py")) == 2
    assert run(repo, entry(target="../app.py")) == 2
    assert outside.read_text() == APP


def test_changed_since_picks_target_guard_and_entry(repo, capsys):
    reg = repo / "mutations.json"

    def selected() -> set:
        entries = mr.parse_registry(reg.read_text())
        return {e.id for e in mr.changed_entries(repo, entries, reg, "HEAD")}

    def write(*entries) -> None:
        reg.write_text(json.dumps({"version": 1, "entries": list(entries)}))

    write(entry(), OTHER)
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "x")
    assert selected() == set()
    assert mr.main(["--registry", str(reg), "--repo", str(repo),
                    "--changed-since", "HEAD"]) == 0
    said = capsys.readouterr().out
    assert "nothing was checked" in said and "OK" not in said

    (repo / "app.py").write_text(APP + "# moved\n")
    assert selected() == {"cap"}
    git(repo, "checkout", "app.py")
    (repo / "other_guard.py").write_text("import other\n")
    assert selected() == {"other"}
    git(repo, "checkout", "other_guard.py")
    write(entry(replace="n <= 99"), OTHER, dict(OTHER, id="new"))
    assert selected() == {"cap", "new"}


def test_an_unknown_ref_could_not_run(repo):
    assert run(repo, entry(), args=["--changed-since", "no-such-ref"]) == 2
    assert run(repo, entry(), args=["--changed-since=--output=x"]) == 2


def test_a_sample_is_repeatable_and_says_its_seed(repo, capsys):
    assert run(repo, entry(), OTHER, args=["--sample", "1", "--seed", "7"]) == 0
    first = capsys.readouterr().out
    assert run(repo, entry(), OTHER, args=["--sample", "1", "--seed", "7"]) == 0
    assert capsys.readouterr().out == first
    assert "1 from 2, --seed 7" in first and "1 entries: 1 RED" in first
    assert run(repo, entry(), args=["--sample", "0"]) == 2


@pytest.mark.parametrize("bad", [
    "[]", "{", '{"version": 1, "entries": []}', '{"version": 2, "entries": [1]}',
    json.dumps({"version": 1, "entries": [entry(), entry()]}),
    json.dumps({"version": 1, "entries": [entry(replace="n <= LIMIT")]}),
    json.dumps({"version": 1, "entries": [entry(find="")]}),
    json.dumps({"version": 1, "entries": [entry(guard=[])]}),
    json.dumps({"version": 1, "entries": [entry(note="typo")]}),
])
def test_a_registry_that_cannot_be_read_is_refused(repo, bad):
    reg = repo / "mutations.json"
    reg.write_text(bad)
    assert mr.main(["--registry", str(reg), "--repo", str(repo)]) == 2


def test_overlapping_matches_are_counted():
    assert mr.occurrences(b"aaa", b"aa") == 2


def test_this_repos_registry_parses_and_ci_replays_it():
    """The replay itself is a CI step, since it runs whole test files. Here:
    the registry is readable, no entry is stale, and the step has not gone."""
    root = Path(__file__).resolve().parents[2]
    entries = mr.parse_registry((root / "python" / "mutations.json").read_text())
    assert len(entries) >= 6
    for e in entries:
        text = (root / e.target).read_bytes()
        assert mr.occurrences(text, e.find.encode()) == 1, e.id
    ci = (root / ".github" / "workflows" / "selftest.yml").read_text()
    assert "mutation_recheck.py --registry python/mutations.json" in ci

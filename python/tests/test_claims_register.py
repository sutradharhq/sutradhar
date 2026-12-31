# Copyright 2026 Varun Mundra. Licensed under the Apache License, Version 2.0.
# Part of Sutradhar: https://github.com/sutradharhq/sutradhar
"""Tests for the claims register: a missing test, a drifted sentence, a marked
claim nobody registered, and the unverified count."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sutradhar_guards import claims_register as cr  # noqa: E402

SENTENCE = "Every delete is searched for."
TESTS = """\
import pytest

def test_delete():
    assert True

def helper():
    pass

@pytest.mark.skip(reason="later")
def test_off():
    assert True

class TestErasure:
    def test_all(self):
        assert True
"""


def claim(**over) -> dict:
    out = dict({"id": "C-1", "sentence": SENTENCE, "published": ["page.md"],
                "test": "test_a.py::test_delete"}, **over)
    return {k: v for k, v in out.items() if v is not None}


@pytest.fixture
def root(tmp_path: Path) -> Path:
    (tmp_path / "page.md").write_text("Intro. " + SENTENCE + " More.\n")
    (tmp_path / "test_a.py").write_text(TESTS)
    (tmp_path / "erase.cy.ts").write_text("it('erases every copy', () => {})\n")
    return tmp_path


def run(root: Path, *claims, args=()) -> int:
    (root / "claims.json").write_text(json.dumps({"version": 1, "claims": list(claims)}))
    return cr.main(["--register", str(root / "claims.json"), "--root", str(root), *args])


@pytest.mark.parametrize("test_id,rc", [
    ("test_a.py::test_delete", 0),
    ("test_a.py::test_delete[case-1]", 0),
    ("test_a.py::TestErasure::test_all", 0),
    ("erase.cy.ts::erases every copy", 0),
    ("test_a.py::test_gone", 1),
    ("test_a.py::TestErasure::test_gone", 1),
    ("test_a.py::TestErasure", 1),
    ("test_a.py::helper", 1),
    ("test_a.py::test_off", 1),
    ("test_a.py", 1),
    ("absent.py::test_delete", 1),
    ("erase.cy.ts::erases nothing", 1),
])
def test_the_named_test_must_exist_and_be_able_to_run(root, test_id, rc):
    assert run(root, claim(test=test_id)) == rc


def test_an_edited_page_is_drift_and_a_rewrapped_one_is_not(root, capsys):
    page = root / "page.md"
    page.write_text("Every delete\n  is searched for.\n")
    assert run(root, claim()) == 0
    page.write_text("Every delete is usually searched for.\n")
    assert run(root, claim()) == 1
    assert "no longer in page.md" in capsys.readouterr().err
    page.unlink()
    assert run(root, claim()) == 1


def test_every_published_copy_is_checked(root):
    (root / "two.md").write_text("Nothing here.\n")
    assert run(root, claim(published=["page.md", "two.md"])) == 1


def test_unverified_is_listed_counted_and_fails_only_when_asked(root, capsys):
    row = claim(test=None, status="unverified")
    assert run(root, claim(id="C-2"), row) == 0
    said = capsys.readouterr().out
    assert "unverified: C-1: " + SENTENCE in said
    assert "2 claim(s): 1 name a test, 1 unverified, 0 finding(s)" in said
    assert run(root, row, args=["--fail-unverified"]) == 1


def test_a_marked_sentence_must_be_registered_for_that_file(root, capsys):
    site = root / "site"
    site.mkdir()
    page = site / "a.html"
    page.write_text("<p><!-- claim -->Every delete\nis searched for.<!-- /claim --></p>")
    scan = ["--scan", "site"]
    assert run(root, claim(), args=scan) == 1, "registered for another file only"
    both = claim(published=["page.md", "site/a.html"])
    assert run(root, both, args=scan) == 0
    assert "1 marked claim(s)" in capsys.readouterr().out
    page.write_text(page.read_text() + "<!-- claim -->Nothing is lost.<!-- /claim -->")
    assert run(root, both, args=scan) == 1
    assert "Nothing is lost." in capsys.readouterr().err


def test_an_unclosed_mark_is_a_finding(root):
    (root / "page.md").write_text(SENTENCE + " <!-- claim -->Open ended.\n")
    assert run(root, claim(), args=["--scan", "page.md"]) == 1


def test_a_scan_that_reads_nothing_could_not_run(root):
    (root / "empty").mkdir()
    assert run(root, claim(), args=["--scan", "empty"]) == 2
    assert run(root, claim(), args=["--scan", "absent"]) == 2


@pytest.mark.parametrize("rows", [
    [], ["x"], [claim(), claim()], [claim(status="unverified")],
    [claim(test=None)], [claim(test=None, status="verified")],
    [claim(published=[])], [claim(sentence=" ")], [claim(note="typo")],
])
def test_a_register_that_cannot_be_read_is_refused(root, rows):
    assert run(root, *rows) == 2


def test_a_test_file_that_does_not_parse_could_not_run(root):
    (root / "test_a.py").write_text("def oops(:\n")
    assert run(root, claim()) == 2

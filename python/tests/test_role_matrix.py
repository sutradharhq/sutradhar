# Copyright 2026 Varun Mundra. Licensed under the Apache License, Version 2.0.
# Part of Sutradhar: https://github.com/sutradharhq/sutradhar
"""Tests for the role matrix: which evidence counts, which does not, and the
allowlist and refusals through the CLI."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sutradhar_guards import role_matrix as rm  # noqa: E402

SIGN_IN = "import pytest\n\n@pytest.fixture\ndef sign_in_as_viewer():\n    return 1\n\n"


def rows(tmp_path: Path, *roles, **files) -> list:
    for name, body in files.items():
        (tmp_path / name.replace("__", ".")).write_text(body)
    return rm.matrix(list(roles), tmp_path)


@pytest.mark.parametrize("test,evidence", [
    ("def test_a(sign_in_as_viewer):\n    pass\n", "name"),
    ("def test_a():\n    sign_in_as_viewer()\n", "name"),
    ("def test_a():\n    helpers.sign_in_as_viewer()\n", "name"),
    ("async def test_a(sign_in_as_viewer):\n    pass\n", "name"),
    ("@pytest.mark.usefixtures('sign_in_as_viewer')\ndef test_a():\n    pass\n", "name"),
    ("class TestX:\n    def test_a(self, sign_in_as_viewer):\n        pass\n", "name"),
    ("@pytest.fixture\ndef page(sign_in_as_viewer):\n    return 1\n\n"
     "def test_a(page):\n    pass\n", "name"),
    # Split so the skip ratchet does not read this fixture text as a real skip.
    ("@mark.skipif" "(OLD, reason='x')\ndef test_a(sign_in_as_viewer):\n    pass\n",
     "name"),
    ("@mark.skip(reason='x')\ndef test_a(sign_in_as_viewer):\n    pass\n", ""),
    ("def helper(sign_in_as_viewer):\n    pass\n", ""),
    ("def test_a(sign_in_as_viewer_admin):\n    pass\n", ""),
    ("def test_a():\n    'sign_in_as_viewer'\n", ""),
    ("# role-test: viewer\n", "marker"),
])
def test_what_counts_as_using_the_product_as_a_role(tmp_path, test, evidence):
    assert rows(tmp_path, "viewer", test_a__py=SIGN_IN + test) == [
        ("viewer", "name", evidence)]


def test_a_test_naming_a_sign_in_nobody_defined_is_not_covered(tmp_path):
    got = rows(tmp_path, "viewer",
               test_a__py="def test_a(sign_in_as_viewer):\n    pass\n")
    assert rm.gaps(got) == ["viewer::no-sign-in", "viewer::no-test"]


def test_markers_work_in_any_language_and_name_several_roles(tmp_path):
    got = rows(tmp_path, "Viewer", "read-only admin", "auditor",
               a__ts="// role-signin: viewer, read_only_admin\n"
                     "/* role-test: viewer */\n")
    assert got == [("Viewer", "marker", "marker"),
                   ("read-only admin", "marker", ""), ("auditor", "", "")]
    assert rm.gaps(got) == ["read_only_admin::no-test", "auditor::no-sign-in",
                            "auditor::no-test"]


def cli(tmp_path, *args, roles="# policy\nviewer\nadmin\n") -> int:
    (tmp_path / "roles.txt").write_text(roles)
    tests = tmp_path / "tests"
    if not tests.exists():
        tests.mkdir()
        (tests / "test_a.py").write_text(
            SIGN_IN + "def test_a(sign_in_as_viewer):\n    pass\n")
    return rm.main(["--roles-file", str(tmp_path / "roles.txt"),
                    "--tests", str(tests),
                    "--allowlist", str(tmp_path / "allow.json"), *args])


def test_a_role_with_no_test_is_red_until_listed_and_the_list_shrinks(tmp_path, capsys):
    assert cli(tmp_path) == 1
    assert "admin::no-sign-in" in capsys.readouterr().err
    assert cli(tmp_path, "--update-baseline") == 0
    assert json.loads((tmp_path / "allow.json").read_text()) == [
        "admin::no-sign-in", "admin::no-test"]
    assert cli(tmp_path) == 0
    assert cli(tmp_path, roles="viewer\n") == 1, "a stale entry must be removed"


def test_a_new_role_in_the_policy_is_a_red_build(tmp_path):
    assert cli(tmp_path, roles="viewer\n") == 0
    assert cli(tmp_path, roles="viewer\nauditor\n") == 1


@pytest.mark.parametrize("roles", ["", "# none\n", "--\n", "Admin\nadmin\n"])
def test_an_unusable_role_list_could_not_run(tmp_path, roles):
    assert cli(tmp_path, roles=roles) == 2


def test_an_unreadable_test_file_or_allowlist_could_not_run(tmp_path, capsys):
    assert cli(tmp_path, roles="viewer\n") == 0
    (tmp_path / "allow.json").write_text("{}")
    assert cli(tmp_path, roles="viewer\n") == 2
    (tmp_path / "allow.json").unlink()
    (tmp_path / "tests" / "test_b.py").write_text("def oops(:\n")
    assert cli(tmp_path, roles="viewer\n") == 2
    assert "test_b.py" in capsys.readouterr().err


def test_dependencies_are_not_read_as_tests(tmp_path):
    vendored = tmp_path / "node_modules"
    vendored.mkdir()
    (vendored / "a.js").write_text("// role-signin: viewer\n// role-test: viewer\n")
    with pytest.raises(rm.MatrixError, match="no test files"):
        rm.matrix(["viewer"], tmp_path)


def test_the_guards_own_examples_are_not_coverage(tmp_path):
    """bootstrap.sh copies this guard into tests/, and its docstring shows
    markers for `viewer` and `admin`. Read as a test file, it would cover them."""
    home = tmp_path / "tests" / "sutradhar"
    home.mkdir(parents=True)
    for name in ("role_matrix.py", "ratchet.py"):
        shutil.copy(Path(rm.__file__).with_name(name), home / name)
    (tmp_path / "tests" / "test_a.py").write_text("def test_a():\n    pass\n")
    proc = subprocess.run(
        [sys.executable, str(home / "role_matrix.py"), "--role", "viewer",
         "--tests", str(tmp_path / "tests"), "--allowlist", str(tmp_path / "a.json")],
        capture_output=True, text=True, timeout=60)
    assert proc.returncode == 1, proc.stdout + proc.stderr
    assert "sign-in MISSING, test MISSING" in proc.stdout

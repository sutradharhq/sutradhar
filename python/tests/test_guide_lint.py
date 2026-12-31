# Copyright 2026 Varun Mundra. Licensed under the Apache License, Version 2.0.
# Part of Sutradhar: https://github.com/sutradharhq/sutradhar
"""Tests for the agent-guide guard.

A practice, not a scar (8.1): no recorded incident paid for this guard. The
tests go through the CLI an adopter runs, in the copy-in form (the file run
by path with the package not importable), because that is the seam the
pre-commit hook and every vendored copy use (2.3).

The refusals matter as much as the catches. A guard that failed a guide over
a glob, a URL, a tree diagram or a generated file would be switched off in a
week, and a guide check that is switched off is the stale guide again.
"""
import subprocess
import sys
from pathlib import Path

from sutradhar_guards import guide_lint

GUARD = Path(__file__).resolve().parents[1] / "sutradhar_guards" / "guide_lint.py"
REPO_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = REPO_ROOT / "docs" / "templates" / "agent-guide.md"


def _run(*args, cwd=None):
    proc = subprocess.run([sys.executable, "-I", str(GUARD), *map(str, args)],
                          capture_output=True, text=True, cwd=cwd, timeout=120)
    return proc.returncode, proc.stdout + proc.stderr


def _repo(tmp_path: Path, guide: str, name: str = "CLAUDE.md") -> Path:
    """A small repository with one of each thing a guide may name."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "check.py").write_text("print('ok')\n")
    (tmp_path / "scripts" / "deploy.sh").write_text("echo deploy\n")
    (tmp_path / "src" / "app").mkdir(parents=True)
    (tmp_path / "src" / "app" / "__init__.py").write_text("")
    (tmp_path / "src" / "app" / "models.py").write_text("")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "decisions.md").write_text("# decisions\n")
    (tmp_path / "Makefile").write_text("test:\n\tpytest\nlint:\n\truff .\n")
    (tmp_path / "package.json").write_text('{"scripts": {"build": "x"}}\n')
    (tmp_path / ".gitignore").write_text("out/\n")
    (tmp_path / name).write_text(guide)
    return tmp_path


GOOD = """# Agent guide

## Layout
- `src/app/` is the package; models are in `app/models.py`.
- Decisions: [docs/decisions.md](docs/decisions.md).
- Generated reports land in `out/report.json`.

## Run and test
```bash
make test
python3 scripts/check.py
npm run build
python -m app
python -m pytest -q
```

Globs and words are not paths: `src/**/*.py`, `and/or`, `v1.2.3`,
`<your-module>/x.py`, [the site](https://example.com), `/etc/hosts`.

If your change makes a line here wrong, fix that line in the same commit.
"""


def test_a_good_guide_passes_and_says_how_much_it_checked(tmp_path):
    repo = _repo(tmp_path, GOOD)
    rc, out = _run(repo / "CLAUDE.md")
    assert rc == 0, out
    assert "OK - 1 guide(s)" in out
    assert "unchecked" in out and "reference(s) checked" in out


def test_a_directory_is_read_for_its_guides(tmp_path):
    repo = _repo(tmp_path, GOOD)
    (repo / "AGENTS.md").write_text("See `scripts/gone.py`.\n")
    rc, out = _run(repo)
    assert rc == 1, out
    assert "AGENTS.md:1" in out and "scripts/gone.py" in out


def test_each_kind_of_stale_reference_fails_on_its_own(tmp_path):
    cases = {
        "See `scripts/old.py`.\n": "scripts/old.py",
        "See [the plan](docs/plan.md).\n": "docs/plan.md",
        "Edit `settings.toml`.\n": "settings.toml",
        "```bash\npython3 scripts/missing.py\n```\n": "scripts/missing.py",
        "```bash\n./scripts/release.sh\n```\n": "scripts/release.sh",
        "```bash\nmake e2e\n```\n": "make target `e2e`",
        "Run `npm run lint` first.\n": "package script `lint`",
        "```bash\npython -m app.gone\n```\n": "app.gone",
        "```bash\ncd backend && make test\n```\n": "directory `backend`",
    }
    for i, (guide, needle) in enumerate(cases.items()):
        repo = _repo(tmp_path / f"r{i}", GOOD + guide)
        rc, out = _run(repo / "CLAUDE.md")
        assert rc == 1, f"{needle!r} was not caught:\n{out}"
        assert needle in out, out


def test_the_line_cap_defaults_to_200_and_is_configurable(tmp_path):
    repo = _repo(tmp_path, "line\n" * 201)
    rc, out = _run(repo / "CLAUDE.md")
    assert rc == 1 and "over the cap of 200" in out, out
    (repo / "CLAUDE.md").write_text("line\n" * 200)
    assert _run(repo / "CLAUDE.md")[0] == 0
    rc, out = _run(repo / "CLAUDE.md", "--max-lines", "150")
    assert rc == 1 and "over the cap of 150" in out, out


def test_unchecked_is_reported_and_strict_makes_it_could_not_run(tmp_path):
    repo = _repo(tmp_path, "Logs go to `/var/log/app.log`.\n")
    rc, out = _run(repo / "CLAUDE.md")
    assert rc == 0, out
    assert "UNCHECKED" in out and "1 unchecked" in out, out
    rc, out = _run(repo / "CLAUDE.md", "--strict")
    assert rc == 2, out
    assert "not a pass" in out


def test_a_tree_diagram_is_not_read_as_commands(tmp_path):
    guide = "```\nsrc/\n  app/        the package\n  legacy/     gone, a diagram\n```\n"
    rc, out = _run(_repo(tmp_path, guide) / "CLAUDE.md")
    assert rc == 0, out


def test_a_nested_guide_runs_its_commands_from_its_own_directory(tmp_path):
    repo = _repo(tmp_path, GOOD)
    (repo / "web").mkdir()
    (repo / "web" / "package.json").write_text('{"scripts": {"dev": "vite"}}\n')
    (repo / "web" / "AGENTS.md").write_text("```bash\nnpm run dev\n```\n")
    rc, out = _run(repo / "web" / "AGENTS.md")
    assert rc == 0, out
    (repo / "web" / "AGENTS.md").write_text("```bash\nnpm run storybook\n```\n")
    rc, out = _run(repo / "web" / "AGENTS.md")
    assert rc == 1 and "storybook" in out, out


def test_a_gitignored_file_is_unchecked_not_failed(tmp_path):
    repo = _repo(tmp_path, "The store is `out/store.db`.\n")
    rc, out = _run(repo / "CLAUDE.md")
    assert rc == 0, out
    assert "git ignores it" in out, out


def test_an_unreadable_package_json_is_unchecked_and_never_not_there(tmp_path):
    """2.7 and 2.9: a failed read and a read that found nothing are different
    answers. Each half alone would pass a guard that always gave that answer."""
    repo = _repo(tmp_path, "Run `npm run lint` first.\n")
    pkg = repo / "package.json"
    for body in ("{not json", "[]", '{"scripts": 5}'):
        pkg.write_text(body)
        rc, out = _run(repo / "CLAUDE.md")
        assert rc == 0, out
        assert "UNCHECKED" in out and "`lint` was not checked" in out, out
        assert "0 of 1 reference(s) checked, 1 unchecked" in out, out
        assert _run(repo / "CLAUDE.md", "--strict")[0] == 2
    for body in ("{}", '{"scripts": {}}'):          # read, and it is not there
        pkg.write_text(body)
        rc, out = _run(repo / "CLAUDE.md")
        assert rc == 1 and "package script `lint` is not in" in out, out
    # Nothing to check at all is a third thing: no reference, no unchecked.
    (repo / "CLAUDE.md").write_text("Run `npm install` first.\n")
    rc, out = _run(repo / "CLAUDE.md", "--strict")
    assert rc == 0 and "0 of 0 reference(s) checked, 0 unchecked" in out, out


def test_a_search_that_skipped_an_unreadable_file_does_not_say_nowhere(tmp_path):
    repo = _repo(tmp_path, "Run `npm run dev` first.\n")
    (repo / "web").mkdir()
    web = repo / "web" / "package.json"
    web.write_text("{not json")
    rc, out = _run(repo / "CLAUDE.md")
    assert rc == 0 and "UNCHECKED" in out and "web/package.json" in out, out
    web.write_text('{"scripts": {"dev": "x"}}')
    rc, out = _run(repo / "CLAUDE.md", "--strict")
    assert rc == 0 and "1 of 1 reference(s) checked" in out, out
    web.write_text('{"scripts": {}}')
    assert _run(repo / "CLAUDE.md")[0] == 1


def test_a_make_target_in_a_tree_too_large_to_search_is_unchecked(tmp_path):
    repo = _repo(tmp_path, "")
    (repo / "Makefile").unlink()
    text = "```bash\nmake e2e\n```\n"
    tree = guide_lint.Tree(repo)
    assert guide_lint.lint_text(text, repo / "CLAUDE.md", tree).failures
    tree = guide_lint.Tree(repo)
    tree._walk_capped = True                        # as _walk leaves it past WALK_CAP
    res = guide_lint.lint_text(text, repo / "CLAUDE.md", tree)
    assert not res.failures and res.checked == 0, res.failures
    assert any("no other was looked for" in m for _, m in res.unchecked)


def test_a_guide_that_is_not_utf8_could_not_be_judged(tmp_path):
    repo = _repo(tmp_path, GOOD)
    (repo / "CLAUDE.md").write_bytes(b"caf\xe9 `scripts/check.py`\n")
    rc, out = _run(repo / "CLAUDE.md")
    assert rc == 2, out
    assert "NOT JUDGED" in out


def test_a_finding_is_never_lowered_by_an_unjudged_guide(tmp_path):
    repo = _repo(tmp_path, "See `scripts/gone.py`.\n")
    (repo / "AGENTS.md").write_bytes(b"\xff\xfe broken\n")
    rc, out = _run(repo / "CLAUDE.md", repo / "AGENTS.md")
    assert rc == 1, out


def test_a_directory_without_a_guide_is_refused(tmp_path):
    rc, out = _run(tmp_path)
    assert rc == 2, out
    assert "nothing there was checked" in out


def test_bad_arguments_are_refused_not_ignored(tmp_path):
    repo = _repo(tmp_path, GOOD)
    assert _run(repo / "CLAUDE.md", "--no-such-flag")[0] == 2
    assert _run(repo / "CLAUDE.md", "--max-lines", "0")[0] == 2
    assert _run(repo / "CLAUDE.md", "--max-lines", "ten")[0] == 2
    assert _run(repo / "CLAUDE.md", "--max-lines")[0] == 2


def test_the_shipped_template_passes_and_keeps_its_promises():
    """The template is what adopters copy. It must pass the guard here, stay
    under the cap with room to fill it in, and carry the same-commit line."""
    text = TEMPLATE.read_text(encoding="utf-8")
    assert "If your change makes a line here wrong, fix that line in the same commit." in text
    assert len(text.splitlines()) <= 80
    rc, out = _run(TEMPLATE, "--repo-root", REPO_ROOT)
    assert rc == 0, out


def test_rule_13_is_extended_not_duplicated():
    text = (REPO_ROOT / "agent" / "AGENTS.md").read_text(encoding="utf-8")
    assert text.count("same commit") >= 1
    assert "guide_lint" in text
    assert text.count("13. **") == 1

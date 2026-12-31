#!/usr/bin/env python3
# Copyright 2026 Varun Mundra. Licensed under the Apache License, Version 2.0.
# Part of Sutradhar: https://github.com/sutradharhq/sutradhar
"""Guard: an agent guide (CLAUDE.md, AGENTS.md) must name only things that
exist, and stay short enough to be read.

A guide for coding agents is read at the start of every session and trusted
without checking. When it names a file that has moved, or a test command
whose script was deleted, every agent that reads it starts from a false map,
and nothing fails: the guide is prose, so no build touches it. The fix this
repository settles on is that the agent making a change fixes any line of the
guide that the change makes wrong, in the same commit, and this guard is the
mechanical half of that promise. Rule 13 in `agent/AGENTS.md` is the other
half.

*Practice, not scar (doctrine 8.1).* No recorded incident paid for this
guard. It strengthens the mechanism of 7.2 (trust the tree, not the doc) and
founds no rule.

What it checks
--------------
  (a) **Paths.** Every repository path the guide names in backticks or as a
      markdown link target must exist. A link resolves from the guide's own
      directory, as markdown does; a backticked path from the repository
      root, then from the guide's directory; a bare file name (`conftest.py`)
      anywhere in the tree.
  (b) **Commands.** In a shell code block, or an inline code span that
      starts with a runner, every command that points at something in the
      repository must find it: the script after `python`, `bash`, `sh` or
      `node`; a `./script` run directly; a local `python -m` module; a `make`
      target; an `npm run`, `pnpm run`, `yarn run` or `bun run` script, and
      `npm test` / `npm start`. A `cd dir &&` before the command is followed.
  (c) **Length.** The file is at most `--max-lines` lines (default 200). A
      guide nobody reads to the end is a guide whose last half is unchecked
      by its readers too.

What it deliberately does not flag, because a guard that cries wolf is muted:

  * **skipped** (not a reference to one file): URLs, anchors, globs
    (`*`, `?`, `[`), placeholders (`<name>`, `{x}`, `$VAR`, `...`, `NNN`,
    `path/to`), command-line flags, and slashed words whose first segment is
    not in the tree and that carry no file extension (`and/or`, `0/1/2`).
  * **unchecked** (a reference whose truth it cannot settle): a path outside
    the repository (absolute, `~`, or `..` past the root), a `python -m`
    module that is not in this tree (usually an installed one, like
    `pytest`), a `make` target missing from a Makefile that uses `include` or
    pattern rules, a script when a `package.json` that might define it
    cannot be read, and any name that has to be searched for when the tree
    is too large to search.

Both are counted and printed; neither is a pass. The summary reports how many
references were checked out of how many were found, so the third state is a
rate you can read (2.9). `--strict` turns any unchecked reference into
exit 2.

Usage:
    python guide_lint.py .                  # CLAUDE.md and AGENTS.md at the root
    python guide_lint.py CLAUDE.md docs/AGENTS.md
    python guide_lint.py . --max-lines 150 --strict
    python guide_lint.py --selfcheck

Exit 0 every reference resolved and the file is within its cap, 1 a finding,
2 the check could not run (no guide found, an unreadable or non-UTF-8 guide,
an unknown flag, a bad `--max-lines`; with `--strict`, any unchecked
reference). A finding is never lowered to 2: it holds whatever else could not
be judged.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import sys
import tempfile
from pathlib import Path

TAG = "[guide-lint]"
DEFAULT_MAX_LINES = 200
GUIDE_NAMES = ("CLAUDE.md", "AGENTS.md")

#: Extensions that make a token a file reference. An allowlist, so a version
#: string (`v0.6.1`) or a domain (`example.com`) is never read as a path.
_EXT = {
    "py", "pyi", "md", "rst", "txt", "json", "jsonl", "toml", "yml", "yaml",
    "ini", "cfg", "conf", "sh", "bash", "zsh", "ps1", "js", "mjs", "cjs",
    "ts", "tsx", "jsx", "css", "scss", "html", "sql", "go", "rs", "rb", "java",
    "kt", "swift", "c", "h", "cc", "cpp", "hpp", "cs", "php", "lock", "env",
    "csv", "xml", "proto", "graphql", "tf", "mk", "dockerfile", "ipynb",
    "db", "sqlite", "sqlite3", "log", "png", "jpg", "jpeg", "gif", "svg",
    "webp", "pdf", "mp4", "mp3", "wav", "zip", "gz", "tgz", "parquet", "pkl",
    "onnx", "pt", "safetensors", "wasm", "vue", "svelte", "astro", "dart",
    "lua", "r", "jl", "scala", "ex", "exs", "erl", "hs", "ml", "nix",
}
#: Extensionless names that are still file references.
_KNOWN_FILES = {
    "Makefile", "GNUmakefile", "makefile", "Dockerfile", "Justfile",
    "justfile", "Procfile", "Gemfile", "Rakefile", "LICENSE", "NOTICE",
    "CODEOWNERS", ".gitignore", ".gitattributes", ".dockerignore",
    ".editorconfig", ".env.example",
}
#: A bare file name is searched for in the tree; past this many entries the
#: search stops and the name is reported unchecked, never guessed (2.6).
WALK_CAP = 50_000
_WALK_SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__",
              ".mypy_cache", ".pytest_cache", "dist", "build", ".tox"}

_FENCE = re.compile(r"^\s*(`{3,}|~{3,})\s*([\w+-]*)")
_INLINE = re.compile(r"(`+)(.+?)\1")
_LINK = re.compile(r"!?\[[^\]\n]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
_SHELL_LANGS = {"", "bash", "sh", "shell", "zsh", "console", "shell-session",
                "terminal"}
_PLACEHOLDER = re.compile(
    r"[<>{}$]|\.\.\.|…|(?i:path/to)|(?<![A-Za-z])(?:N{2,}|X{2,}|Y{4}|MM|DD)"
    r"(?![A-Za-z])")
_GLOB = re.compile(r"[*?\[\]]")
_LINE_SUFFIX = re.compile(r"(?::\d+(?:[-:]\d+)?|#L\d+(?:-L?\d+)?)$")
_RUNNERS = {"python", "python3", "py", "bash", "sh", "zsh", "node", "make",
            "npm", "pnpm", "yarn", "bun", "cd", "pushd"}
_PY_RX = re.compile(r"^(?:python(?:\d+(?:\.\d+)?)?|py)$")
_PY_FLAGS_WITH_ARG = {"-X", "-W", "-Q"}
_SCRIPT_EXT = {"sh", "bash", "zsh", "py", "js", "mjs", "cjs", "ts", "rb", "pl"}
_NPM_LIFECYCLE = {"test", "start", "stop", "restart", "t", "tst"}

#: What asking a file for a name can answer. The third is not the second: a
#: file nobody could read has not said the name is missing (2.9).
DEFINED = "DEFINED"
NOT_DEFINED = "NOT_DEFINED"
COULD_NOT_CHECK = "COULD_NOT_CHECK"


class Result:
    """What one guide produced: findings, and the two kinds of not-checked."""

    def __init__(self) -> None:
        self.failures: list = []      # (line, message)
        self.unchecked: list = []     # (line, message)
        self.skipped = 0
        self.checked = 0


# ── the tree ────────────────────────────────────────────────────────────────

class Tree:
    """The repository the guide describes. Answers 'does this exist' and
    'where is a file of this name', with the bare-name search bounded."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self._names: "set | None" = None
        self._rels: "set | None" = None
        self._walk_capped = False
        self._ignored: dict = {}

    def inside(self, p: Path) -> bool:
        try:
            p.resolve().relative_to(self.root)
            return True
        except ValueError:
            return False

    def _walk(self) -> None:
        if self._rels is not None or self._walk_capped:
            return
        names: set = set()
        rels: set = set()
        seen = 0
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in dirnames if d not in _WALK_SKIP]
            seen += len(dirnames) + len(filenames)
            if seen > WALK_CAP:
                self._walk_capped = True
                return
            base = Path(dirpath).relative_to(self.root).as_posix()
            base = "" if base == "." else base + "/"
            for n in dirnames + filenames:
                names.add(n)
                rels.add(base + n)
        self._names, self._rels = names, rels

    def names(self) -> "set | None":
        """Every file and directory name in the tree, or None past WALK_CAP."""
        self._walk()
        return self._names

    def under_some_directory(self, tok: str) -> "bool | None":
        """True when some path in the tree ENDS with TOK (`domains/x.py` for
        `src/pkg/domains/x.py`): a guide may name paths from inside a
        package. None when the tree was too large to search."""
        self._walk()
        if self._rels is None:
            return None
        want = tok.strip("/").lstrip("./")
        return any(r == want or r.endswith("/" + want) for r in self._rels)

    def files_named(self, name: str) -> "list | None":
        """Every file in the tree called NAME, or None past WALK_CAP."""
        self._walk()
        if self._rels is None:
            return None
        return [self.root / r for r in sorted(self._rels)
                if r.rsplit("/", 1)[-1] == name and (self.root / r).is_file()]

    def ignored(self, tok: str) -> bool:
        """True when git says TOK is ignored: a generated or local file a
        guide may rightly name though a fresh checkout does not hold it.
        False when git is not there to ask."""
        if tok not in self._ignored:
            import subprocess
            try:
                rc = subprocess.run(
                    ["git", "-c", "core.hooksPath=/dev/null", "-C", str(self.root),
                     "check-ignore", "-q", "--no-index", tok.rstrip("/")],
                    capture_output=True, timeout=10).returncode
                self._ignored[tok] = rc == 0
            except (OSError, subprocess.SubprocessError):
                self._ignored[tok] = False
        return self._ignored[tok]


# ── extraction ──────────────────────────────────────────────────────────────

def _blocks(text: str):
    """Yield ('prose', lineno, line) and ('code', lineno, line, lang)."""
    fence = None
    lang = ""
    for i, line in enumerate(text.splitlines(), 1):
        m = _FENCE.match(line)
        if fence is None and m:
            fence, lang = m.group(1), m.group(2).lower()
            continue
        if fence is not None:
            if line.strip().startswith(fence[0] * len(fence)) and \
                    line.strip().strip(fence[0]) == "":
                fence = None
                continue
            yield ("code", i, line, lang)
        else:
            yield ("prose", i, line, "")


def _is_path_like(tok: str, tree: Tree, guide_dir: Path) -> bool:
    if "/" not in tok:
        name = tok
        ext = name.rsplit(".", 1)[-1].lower() if "." in name.lstrip(".") else ""
        return name in _KNOWN_FILES or (ext in _EXT and len(name) > len(ext) + 1)
    if tok.endswith("/"):
        first = tok.lstrip("./").split("/", 1)[0]
        return bool(first) and ((tree.root / first).exists()
                                or (guide_dir / first).exists()
                                or "." not in first)
    last = tok.rstrip("/").rsplit("/", 1)[-1]
    if "." in last and last.rsplit(".", 1)[-1].lower() in _EXT:
        return True
    if last in _KNOWN_FILES:
        return True
    first = tok.lstrip("./").split("/", 1)[0]
    return bool(first) and ((tree.root / first).exists()
                            or (guide_dir / first).exists())


def _classify(tok: str) -> "str | None":
    """'skip' for a token that names no single file, None to keep going."""
    if "://" in tok or tok.startswith(("mailto:", "www.", "#")):
        return "skip"
    if tok.startswith("-"):
        return "skip"
    if _GLOB.search(tok) or _PLACEHOLDER.search(tok):
        return "skip"
    return None


def _outside(tok: str) -> bool:
    return tok.startswith(("/", "~")) or bool(re.match(r"^[A-Za-z]:[\\/]", tok))


# ── (a) paths ───────────────────────────────────────────────────────────────

#: Words on a guide's line that say the file it names may rightly be absent:
#: generated, local, or named as history. Such a miss is reported unchecked
#: with the reason, never failed and never passed.
_MAY_BE_ABSENT = re.compile(
    r"(?i)git-?ignored|\bignored\b|generated|machine-local|local[- ]only|"
    r"not committed|(?:do not|don't|never) commit|was a stale|\bremoved\b|"
    r"\bdeleted\b|vanished|no longer|created by|written by|\bwrites\b|"
    r"\boutput\b|\bcreates\b")


def _check_path(tok: str, lineno: int, res: Result, tree: Tree,
                guide_dir: Path, link: bool, line: str = "") -> None:
    tok = _LINE_SUFFIX.sub("", tok.strip().strip("'\""))
    if link:
        tok = tok.split("#", 1)[0].split("?", 1)[0]
        if not tok:
            res.skipped += 1
            return
    if not tok or _classify(tok) == "skip":
        res.skipped += 1
        return
    if _outside(tok):
        if link or "/" in tok.strip("/~"):
            res.unchecked.append((lineno, f"`{tok}` is outside the repository, "
                                  f"or is not a file path at all"))
        return
    if not link and not _is_path_like(tok, tree, guide_dir):
        return                                   # a word, not a reference
    bases = [guide_dir] if link else [tree.root, guide_dir]
    candidates = [b / tok for b in bases]
    if not any(tree.inside(c) for c in candidates):
        res.unchecked.append((lineno, f"`{tok}` resolves outside the repository"))
        return
    if tok.split("/", 1)[0] == tree.root.name and "/" in tok.rstrip("/"):
        candidates.append(tree.root.parent / tok)       # `repo/x` from outside
    elif tok.rstrip("/") == tree.root.name:
        res.checked += 1
        return
    res.checked += 1
    if any(c.exists() for c in candidates if tree.inside(c)):
        return
    if not link:
        hit = tree.under_some_directory(tok)
        if hit is None:
            res.checked -= 1
            res.unchecked.append((lineno, f"`{tok}`: the tree has more than "
                                  f"{WALK_CAP} entries, so it was not searched "
                                  f"for below the root"))
            return
        if hit:
            return
        if "/" not in tok and tok.startswith(".") and tok.count(".") > 1:
            names = tree.names() or set()
            if any(n.endswith(tok) for n in names):     # `its .report.json`
                return
    if tree.ignored(tok):
        res.checked -= 1
        res.unchecked.append((lineno, f"`{tok}` is not in the tree and git "
                              f"ignores it: a generated or local file"))
        return
    said = _MAY_BE_ABSENT.search(line)
    if said:
        res.checked -= 1
        res.unchecked.append((lineno, f"`{tok}` is not in the tree, and its line "
                              f"says {said.group(0)!r}: it may rightly be absent"))
        return
    where = "from the guide's directory" if link else "in the repository"
    res.failures.append((lineno, f"names `{tok}`, which does not exist {where}"))


# ── (b) commands ────────────────────────────────────────────────────────────

def _segments(cmd: str):
    """Split one shell line on && || ; | into word lists. None if unparsable."""
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=";&|<>")
        lex.whitespace_split = True
        lex.commenters = "#"
        words = list(lex)
    except ValueError:
        return None
    segs, cur = [], []
    for w in words:
        if w and set(w) <= set(";&|<>"):
            if cur:
                segs.append(cur)
            cur = []
            if set(w) <= set("<>"):
                cur = ["__redirect__"]
        else:
            cur.append(w)
    if cur:
        segs.append(cur)
    return [s for s in segs if s and s[0] != "__redirect__"]


def _make_targets(makefile: Path) -> "tuple[set, bool]":
    """(targets, uses includes or pattern rules or computed targets)."""
    text = makefile.read_text(encoding="utf-8", errors="replace")
    targets: set = set()
    dynamic = False
    for line in text.splitlines():
        if re.match(r"^\s*-?include\s", line) or re.match(r"^\s*sinclude\s", line):
            dynamic = True
        m = re.match(r"^([^\s#\t][^:=#]*?)\s*::?(?!=)", line)
        if m:
            for t in m.group(1).split():
                if "%" in t or "$(" in t or "${" in t:
                    dynamic = True
                else:
                    targets.add(t)
    return targets, dynamic


def _ref(tok: str, cwd: Path, lineno: int, res: Result, tree: Tree,
         what: str, want_dir: bool = False) -> "Path | None":
    """Check one path a command depends on. Returns it when it resolved."""
    if _classify(tok) == "skip":
        res.skipped += 1
        return None
    if _outside(tok):
        res.unchecked.append((lineno, f"{what} `{tok}` is outside the repository"))
        return None
    p = cwd / tok
    if not tree.inside(p):
        res.unchecked.append((lineno, f"{what} `{tok}` resolves outside the "
                              f"repository"))
        return None
    res.checked += 1
    if (p.is_dir() if want_dir else p.exists()):
        return p
    res.failures.append((lineno, f"{what} `{tok}` does not exist "
                         f"(from {_show(cwd, tree)})"))
    return None


def _in(p: Path, name: str, tree: Tree) -> str:
    """`name` at a directory, worded for a message."""
    where = _show(p, tree)
    return f"{name} at the repository root" if where == "the repository root" \
        else f"{where}{name}"


def _show(p: Path, tree: Tree) -> str:
    try:
        rel = p.resolve().relative_to(tree.root).as_posix()
        return "the repository root" if rel == "." else rel + "/"
    except ValueError:
        return str(p)


def _check_command(cmd: str, lineno: int, res: Result, tree: Tree,
                   start: "Path | None" = None) -> None:
    """A guide's commands run from its own directory by convention, or from
    the root: a command that resolves from either is not stale."""
    starts = [tree.root]
    if start is not None:
        starts = list(dict.fromkeys([Path(s).resolve() for s in
                                     (start if isinstance(start, list) else [start])]
                                    + [tree.root]))
    best = None
    for s in starts:
        trial = Result()
        _check_command_from(cmd, lineno, trial, tree, s)
        if best is None or len(trial.failures) < len(best.failures):
            best = trial
        if not trial.failures:
            break
    res.failures += best.failures
    res.unchecked += best.unchecked
    res.checked += best.checked
    res.skipped += best.skipped


def _check_command_from(cmd: str, lineno: int, res: Result, tree: Tree,
                        start: Path) -> None:
    segs = _segments(cmd)
    if segs is None:
        res.unchecked.append((lineno, f"could not parse `{cmd.strip()}` as a "
                              f"shell command"))
        return
    cwd: "Path | None" = start
    for words in segs:
        while words and (re.match(r"^[A-Za-z_]\w*=", words[0])
                         or words[0] in ("sudo", "time", "env", "exec", "command")):
            words = words[1:]
        if not words:
            continue
        head = words[0]
        if cwd is None:                       # an earlier cd we could not follow
            if head in _RUNNERS or head.startswith("./"):
                res.unchecked.append((lineno, f"`{' '.join(words)}` runs after a "
                                      f"directory change that could not be "
                                      f"followed"))
            continue
        if head in ("cd", "pushd"):
            if len(words) < 2:
                cwd = tree.root
                continue
            got = _ref(words[1], cwd, lineno, res, tree, "directory", want_dir=True)
            cwd = got
            continue
        if head.startswith(("./", "../")) or (
                "/" in head and not head.endswith("/") and not _outside(head)
                and _classify(head) is None
                and head.rsplit(".", 1)[-1].lower() in _SCRIPT_EXT):
            _ref(head, cwd, lineno, res, tree, "script")
        elif _PY_RX.match(head):
            _check_python(words[1:], cwd, lineno, res, tree)
        elif head in ("bash", "sh", "zsh", "node"):
            script = next((w for w in words[1:] if not w.startswith("-")), None)
            if script and _is_scriptish(script):
                _ref(script, cwd, lineno, res, tree, "script")
        elif head == "make":
            _check_make(words[1:], cwd, lineno, res, tree)
        elif head in ("npm", "pnpm", "yarn", "bun"):
            _check_package_script(head, words[1:], cwd, lineno, res, tree)


def _is_scriptish(tok: str) -> bool:
    return "/" in tok or (("." in tok) and tok.rsplit(".", 1)[-1].lower() in _EXT)


def _check_python(args: list, cwd: Path, lineno: int, res: Result,
                  tree: Tree) -> None:
    i = 0
    while i < len(args):
        a = args[i]
        if a == "-m" and i + 1 < len(args):
            _check_module(args[i + 1], cwd, lineno, res, tree)
            return
        if a.startswith("-m") and len(a) > 2:
            _check_module(a[2:], cwd, lineno, res, tree)
            return
        if a == "-c" or a == "-":
            return
        if a in _PY_FLAGS_WITH_ARG:
            i += 2
            continue
        if a.startswith("-"):
            i += 1
            continue
        _ref(a, cwd, lineno, res, tree, "script")
        return


def _check_module(mod: str, cwd: Path, lineno: int, res: Result,
                  tree: Tree) -> None:
    if _classify(mod) == "skip" or not re.match(r"^[\w.]+$", mod):
        res.skipped += 1
        return
    parts = mod.split(".")
    bases = [cwd, tree.root, tree.root / "src", tree.root / "python"]
    homes = [b for b in bases if (b / parts[0]).is_dir() or (b / f"{parts[0]}.py").is_file()]
    if not homes:
        res.unchecked.append((lineno, f"module `{mod}` is not in this "
                              f"repository (an installed one?)"))
        return
    res.checked += 1
    for b in homes:
        p = b.joinpath(*parts)
        if p.with_suffix(".py").is_file() or (p / "__init__.py").is_file() \
                or (p / "__main__.py").is_file():
            return
    res.failures.append((lineno, f"module `{mod}` does not exist: `{parts[0]}` "
                         f"is in this repository, `{mod}` is not"))


def _check_make(args: list, cwd: Path, lineno: int, res: Result,
                tree: Tree) -> None:
    mdir, mfile, targets = cwd, None, []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "-C" and i + 1 < len(args):
            got = _ref(args[i + 1], cwd, lineno, res, tree, "directory",
                       want_dir=True)
            if got is None:
                return
            mdir = got
            i += 2
            continue
        if a == "-f" and i + 1 < len(args):
            mfile = args[i + 1]
            i += 2
            continue
        if a.startswith("-") or "=" in a:
            i += 1
            continue
        targets.append(a)
        i += 1
    if mfile:
        makefile = _ref(mfile, mdir, lineno, res, tree, "makefile")
        if makefile is None:
            return
    else:
        found = [mdir / n for n in ("GNUmakefile", "makefile", "Makefile")
                 if (mdir / n).is_file()]
        elsewhere = tree.files_named("Makefile") if not found and targets else []
        if elsewhere is None:
            res.unchecked.append((lineno, f"`make {' '.join(targets)}` was not "
                                  f"checked: there is no Makefile in "
                                  f"{_show(mdir, tree)}, and the tree has more "
                                  f"than {WALK_CAP} entries, so no other was "
                                  f"looked for"))
            return
        res.checked += 1
        if not found and targets:
            for mk in elsewhere:
                have, _ = _make_targets(mk)
                if all(t in have for t in targets):
                    return
        if not found:
            res.failures.append((lineno, f"`make {' '.join(targets)}`".rstrip() +
                                 f" but there is no Makefile in {_show(mdir, tree)}"))
            return
        makefile = found[0]
    if not targets:
        return
    have, dynamic = _make_targets(makefile)
    for t in targets:
        if _classify(t) == "skip":
            res.skipped += 1
            continue
        if t in have:
            res.checked += 1
        elif dynamic:
            res.unchecked.append((lineno, f"make target `{t}` is not written "
                                  f"out in {makefile.name}, which uses include "
                                  f"or pattern rules"))
        else:
            res.checked += 1
            res.failures.append((lineno, f"make target `{t}` is not in "
                                 f"{_in(makefile.parent, makefile.name, tree)}"))


def _script_in(pkg: Path, name: str) -> "tuple[str, str]":
    """(outcome, reason) for script NAME in one package.json. A file that
    could not be read is COULD_NOT_CHECK, never NOT_DEFINED: "it is not
    there" is a claim only a file that was read can support (2.7, 2.9)."""
    try:
        scripts = json.loads(pkg.read_text(encoding="utf-8")).get("scripts") or {}
        return (DEFINED if name in scripts else NOT_DEFINED), ""
    except (ValueError, AttributeError, TypeError, OSError) as e:
        return COULD_NOT_CHECK, type(e).__name__


def _script_elsewhere(name: str, tree: Tree) -> "tuple[str, str]":
    """(outcome, reason) for script NAME in any package.json in the tree. A
    guide often says `npm run build` under a heading that names the
    directory. One unreadable file makes a miss COULD_NOT_CHECK."""
    found = tree.files_named("package.json")
    if found is None:
        return COULD_NOT_CHECK, f"the tree has more than {WALK_CAP} entries"
    unread = ""
    for pkg in found:
        outcome, why = _script_in(pkg, name)
        if outcome == DEFINED:
            return DEFINED, ""
        if outcome == COULD_NOT_CHECK:
            unread = unread or (f"{_in(pkg.parent, 'package.json', tree)} could "
                                f"not be read ({why})")
    return (COULD_NOT_CHECK, unread) if unread else (NOT_DEFINED, "")


def _check_package_script(tool: str, args: list, cwd: Path, lineno: int,
                          res: Result, tree: Tree) -> None:
    pdir = cwd
    rest: list = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("--prefix", "-C", "--cwd", "--dir") and i + 1 < len(args):
            got = _ref(args[i + 1], cwd, lineno, res, tree, "directory",
                       want_dir=True)
            if got is None:
                return
            pdir = got
            i += 2
            continue
        if a.startswith("--prefix=") or a.startswith("--cwd="):
            got = _ref(a.split("=", 1)[1], cwd, lineno, res, tree, "directory",
                       want_dir=True)
            if got is None:
                return
            pdir = got
            i += 1
            continue
        if a.startswith("-"):
            i += 1
            continue
        rest.append(a)
        i += 1
    if not rest:
        return
    if rest[0] in ("run", "run-script") and len(rest) > 1:
        name = rest[1]
    elif tool == "npm" and rest[0] in _NPM_LIFECYCLE:
        name = {"t": "test", "tst": "test"}.get(rest[0], rest[0])
    else:
        return                                  # an install, a builtin: not ours
    if tool == "bun" and _is_scriptish(name):
        _ref(name, pdir, lineno, res, tree, "script")
        return
    if _classify(name) == "skip":
        res.skipped += 1
        return
    pkg = pdir / "package.json"
    here = pkg.is_file()
    outcome, why = _script_in(pkg, name) if here else (NOT_DEFINED, "")
    if outcome == COULD_NOT_CHECK:
        why = f"{_in(pdir, 'package.json', tree)} could not be read ({why})"
    elif outcome == NOT_DEFINED:
        outcome, why = _script_elsewhere(name, tree)
    if outcome == COULD_NOT_CHECK:
        res.unchecked.append((lineno, f"package script `{name}` was not checked: "
                              f"{why}"))
        return
    res.checked += 1
    if outcome == DEFINED:
        return
    if here:
        res.failures.append((lineno, f"package script `{name}` is not in "
                             f"{_in(pdir, 'package.json', tree)}, nor in any "
                             f"other package.json in the repository"))
    else:
        res.failures.append((lineno, f"`{tool} {' '.join(rest[:2])}` but there "
                             f"is no package.json in {_show(pdir, tree)}"))


# ── one guide ───────────────────────────────────────────────────────────────

def lint_text(text: str, guide: Path, tree: Tree,
              max_lines: int = DEFAULT_MAX_LINES) -> Result:
    """Every finding for one guide's TEXT, judged against TREE."""
    res = Result()
    guide_dir = guide.resolve().parent
    pending = ""
    pending_line = 0
    block_cwd: "Path | None" = None       # a `cd dir` line holds for its block
    in_block = False
    for kind, lineno, line, lang in _blocks(text):
        if kind != "code":
            in_block, block_cwd = False, None
        elif not in_block:
            in_block, block_cwd = True, None
        if kind == "code":
            if lang not in _SHELL_LANGS:
                continue
            body = line.strip()
            if lang in ("console", "shell-session", "terminal"):
                if not body.startswith("$ "):
                    continue
            if body.startswith("$ "):
                body = body[2:]
            if not body or body.startswith("#"):
                continue
            if body.endswith("\\"):
                pending += body[:-1] + " "
                pending_line = pending_line or lineno
                continue
            if pending:
                body, lineno, pending, pending_line = pending + body, pending_line, "", 0
            starts = [block_cwd, guide_dir] if block_cwd else [guide_dir]
            cd = re.match(r"^(?:cd|pushd)\s+(\S+)\s*$", body)
            if cd and _classify(cd.group(1)) is None and not _outside(cd.group(1)):
                for s in starts:
                    if (s / cd.group(1)).is_dir() and tree.inside(s / cd.group(1)):
                        block_cwd = (s / cd.group(1)).resolve()
                        break
            _check_command(body, lineno, res, tree, starts)
            continue
        for m in _LINK.finditer(line):
            _check_path(m.group(1), lineno, res, tree, guide_dir, link=True, line=line)
        for m in _INLINE.finditer(line):
            span = m.group(2).strip()
            first = span.split()[0] if span.split() else ""
            if " " in span:
                if first in _RUNNERS or _PY_RX.match(first) or first.startswith("./"):
                    _check_command(span, lineno, res, tree, guide_dir)
                continue
            _check_path(span, lineno, res, tree, guide_dir, link=False, line=line)
    n = len(text.splitlines())
    if n > max_lines:
        res.failures.append((n, f"is {n} lines, over the cap of {max_lines}: a "
                             f"guide is a map, not a history"))
    return res


def find_root(start: Path) -> "tuple[Path, str]":
    """The directory holding `.git` above START, and how it was decided."""
    start = start.resolve()
    for p in [start] + list(start.parents):
        if (p / ".git").exists():
            return p, f"the directory holding .git ({p})"
    return start, f"the guide's own directory ({start}), no .git above it"


# ── selfcheck ───────────────────────────────────────────────────────────────

def selfcheck() -> bool:
    """Known-bad cases that must each fail for their own reason, and
    known-good ones that must pass, because an exit code is not a witness
    (6.7) and a guard that cries wolf is muted."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "scripts").mkdir()
        (root / "scripts" / "run.py").write_text("print(1)\n")
        (root / "scripts" / "go.sh").write_text("echo go\n")
        (root / "docs").mkdir()
        (root / "docs" / "decisions.md").write_text("x\n")
        (root / "pkg" / "tool").mkdir(parents=True)
        (root / "pkg" / "__init__.py").write_text("")
        (root / "pkg" / "tool" / "__init__.py").write_text("")
        (root / "deep" / "nest").mkdir(parents=True)
        (root / "deep" / "nest" / "conftest.py").write_text("")
        (root / "Makefile").write_text("test lint:\n\tpytest\n")
        (root / "package.json").write_text('{"scripts": {"build": "x", "test": "y"}}')
        guide = root / "CLAUDE.md"

        def run(text: str, cap: int = DEFAULT_MAX_LINES,
                where: Path = guide) -> Result:
            # A fresh Tree each time: it remembers its walk, and cases below
            # add files. One shared tree judged them against a stale listing.
            return lint_text(text, where, Tree(root), cap)

        good = (
            "Layout: `scripts/run.py`, `docs/`, [decisions](docs/decisions.md), "
            "`conftest.py`, `Makefile`.\n"
            "Not paths: `and/or`, `0/1/2`, `v0.6.1`, `--strict`, `src/*.py`, "
            "`<dir>/x.py`, `round-NNN.md`, [site](https://example.com), "
            "[top](#layout), `/etc/hosts`.\n"
            "```bash\n"
            "python3 scripts/run.py --flag\n"
            "bash scripts/go.sh\n"
            "make test lint\n"
            "npm run build && npm test\n"
            "python -m pkg.tool\n"
            "python -m pytest -q\n"
            "cd scripts && python3 run.py\n"
            "```\n"
            "```console\n$ ./scripts/go.sh\n5 passed\n```\n"
            "```\nscripts/       one line per tool\n  gone/        a tree diagram, not a command\n```\n"
            "Inside a package: `tool/__init__.py`.\n"
            "```python\nopen('not/real.py')\n```\n"
        )
        r = run(good)
        if r.failures:
            print(f"{TAG} SELFCHECK FAILED - a good guide was flagged: {r.failures}")
            return False
        if r.checked < 14:
            print(f"{TAG} SELFCHECK FAILED - the good guide checked only "
                  f"{r.checked} reference(s); the extractor is not looking")
            return False
        unchecked = " ".join(m for _, m in r.unchecked)
        if "/etc/hosts" not in unchecked or "pytest" not in unchecked:
            print(f"{TAG} SELFCHECK FAILED - an absolute path and an installed "
                  f"module must be unchecked, not passed: {r.unchecked}")
            return False
        # A guide in a subdirectory runs its commands from there.
        (root / "web").mkdir()
        (root / "web" / "package.json").write_text('{"scripts": {"dev": "x"}}')
        (root / "web" / "serve.py").write_text("print(1)\n")
        serve = "```bash\npython3 serve.py\n```\n"
        nested = run(serve, where=root / "web" / "AGENTS.md")
        if nested.failures or nested.checked != 1 or not run(serve).failures:
            print(f"{TAG} SELFCHECK FAILED - a nested guide's command was not "
                  f"run from its own directory, or a root guide's was: "
                  f"{nested.failures}")
            return False
        # A package script defined below the root counts for a root guide.
        if run("```bash\nnpm run dev\n```\n").failures:
            print(f"{TAG} SELFCHECK FAILED - a script another package.json "
                  f"defines was flagged")
            return False
        # A `cd` on its own line holds for the rest of its block, and a line
        # that says a file is generated reports it unchecked, not failed.
        held = run("```bash\ncd web\n\npython3 serve.py\n```\n"
                   "The run writes `report.json` here.\n")
        if held.failures or not any("report.json" in m for _, m in held.unchecked):
            print(f"{TAG} SELFCHECK FAILED - a block's `cd` was not held, or a "
                  f"generated file was failed: {held.failures} {held.unchecked}")
            return False

        # A package.json that cannot be read has not said a script is missing.
        (root / "broken").mkdir()
        (root / "broken" / "package.json").write_text("{not json")
        r = run("```bash\ncd broken && npm run dev-only\n```\n")
        if r.failures or not any("dev-only" in m for _, m in r.unchecked):
            print(f"{TAG} SELFCHECK FAILED - an unreadable package.json was not "
                  f"reported unchecked: {r.failures} {r.unchecked}")
            return False
        (root / "broken" / "package.json").unlink()

        bad = {
            "a backticked path": ("See `scripts/gone.py`.\n", "scripts/gone.py"),
            "a link": ("See [old](docs/old.md).\n", "docs/old.md"),
            "a bare file name": ("Edit `settings.toml`.\n", "settings.toml"),
            "a python script": ("```bash\npython3 scripts/missing.py\n```\n",
                                "scripts/missing.py"),
            "a shell script": ("```sh\n./scripts/deploy.sh\n```\n", "deploy.sh"),
            "a make target": ("```bash\nmake e2e\n```\n", "e2e"),
            "an npm script": ("Run `npm run lint`.\n", "lint"),
            "a local module": ("```bash\npython -m pkg.gone\n```\n", "pkg.gone"),
            "a cd target": ("```bash\ncd backend && make test\n```\n", "backend"),
        }
        for what, (text, needle) in bad.items():
            r = run(text)
            if not any(needle in m for _, m in r.failures):
                print(f"{TAG} SELFCHECK FAILED - {what} that does not exist was "
                      f"not flagged: {r.failures}")
                return False
        # The leniencies must not swallow a real miss.
        r = run("```bash\nnpm run gone\n```\nSee `gone/__init__.py`.\n")
        if len(r.failures) != 2:
            print(f"{TAG} SELFCHECK FAILED - a script no package.json defines, "
                  f"or a path matching no suffix, passed: {r.failures}")
            return False
        r = run("line\n" * 11, cap=10)
        if not any("over the cap of 10" in m for _, m in r.failures):
            print(f"{TAG} SELFCHECK FAILED - 11 lines passed a cap of 10")
            return False
        if run("line\n" * 10, cap=10).failures:
            print(f"{TAG} SELFCHECK FAILED - 10 lines failed a cap of 10")
            return False
    print(f"{TAG} selfcheck ok: a good guide passed with {14}+ references "
          f"checked (a tree diagram and a package-relative path not flagged), "
          f"an absolute path and an installed module reported unchecked, a "
          f"nested guide's command run from its own directory and a root "
          f"guide's not, an unreadable package.json reported unchecked, "
          f"{len(bad)} kinds of stale reference each caught (path, "
          f"link, bare name, python and shell script, make target, npm script, "
          f"local module, cd target), 11 lines over a cap of 10 caught and 10 "
          f"passed")
    return True


# ── CLI ─────────────────────────────────────────────────────────────────────

_KNOWN_FLAGS = {"--selfcheck", "--repo-root", "--max-lines", "--strict",
                "--help", "-h"}

_HELP = (
    "usage: guide_lint.py PATH [PATH ...] [--repo-root DIR] [--max-lines N] "
    "[--strict] [--selfcheck]\n\n"
    "PATH is a guide file, or a directory whose CLAUDE.md and AGENTS.md are "
    "checked.\n"
)


def _guides(paths: list) -> "tuple[list, list]":
    files, empty = [], []
    for p in paths:
        if p.is_dir():
            found = [p / n for n in GUIDE_NAMES if (p / n).is_file()]
            if found:
                files.extend(found)
            else:
                empty.append(p)
        else:
            files.append(p)
    return files, empty


def main(argv: "list | None" = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or "--selfcheck" in argv:
        return 0 if selfcheck() else 1
    if "-h" in argv or "--help" in argv:
        print(_HELP)
        print(__doc__)
        return 0

    explicit_root = None
    max_lines = DEFAULT_MAX_LINES
    strict = False
    positional: list = []
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--repo-root", "--max-lines"):
            if i + 1 >= len(argv):
                print(f"{TAG} {a} needs a value; nothing was checked", file=sys.stderr)
                return 2
            if a == "--repo-root":
                explicit_root = Path(argv[i + 1])
            else:
                try:
                    max_lines = int(argv[i + 1])
                except ValueError:
                    max_lines = 0
                if max_lines < 1:
                    print(f"{TAG} --max-lines must be a whole number of at "
                          f"least 1, got {argv[i + 1]!r}; nothing was checked",
                          file=sys.stderr)
                    return 2
            i += 2
        elif a == "--strict":
            strict = True
            i += 1
        elif a.startswith("-"):
            # Refused, never ignored: a dropped flag makes exit 0 a statement
            # about the import and nothing else (R17-2).
            print(f"{TAG} unknown flag: {a}", file=sys.stderr)
            return 2
        else:
            positional.append(Path(a))
            i += 1

    if not positional:
        print(f"{TAG} name a guide file or a directory; nothing was checked",
              file=sys.stderr)
        return 2
    if not selfcheck():
        return 1

    files, empty = _guides(positional)
    for d in empty:
        print(f"{TAG} no {' or '.join(GUIDE_NAMES)} in {d} - nothing there was "
              f"checked. This is not a pass (2.9).", file=sys.stderr)
    found = unjudged = False
    total_checked = total_unchecked = total_skipped = 0
    judged = 0
    for g in files:
        if not g.is_file():
            print(f"{TAG} NOT JUDGED {g}: no such file", file=sys.stderr)
            unjudged = True
            continue
        try:
            text = g.read_bytes().decode("utf-8-sig")
        except (OSError, UnicodeDecodeError) as e:
            print(f"{TAG} NOT JUDGED {g}: could not be read as UTF-8 "
                  f"({type(e).__name__})", file=sys.stderr)
            unjudged = True
            continue
        if explicit_root is not None:
            root, how = explicit_root.resolve(), "--repo-root"
        else:
            root, how = find_root(g.parent)
        res = lint_text(text, g, Tree(root), max_lines)
        judged += 1
        print(f"{TAG} {g}: repository root {root} (from {how})")
        for ln, msg in res.failures:
            print(f"FAIL {g}:{ln}: {msg}", file=sys.stderr)
        for ln, msg in res.unchecked:
            print(f"UNCHECKED {g}:{ln}: {msg}")
        found = found or bool(res.failures)
        total_checked += res.checked
        total_unchecked += len(res.unchecked)
        total_skipped += res.skipped
    if empty and not files:
        return 2
    seen = total_checked + total_unchecked
    rate = (f"{total_checked} of {seen} reference(s) checked, "
            f"{total_unchecked} unchecked, {total_skipped} skipped as not a "
            f"single file (URL, glob, placeholder, anchor)")
    if found:
        print(f"{TAG} FAILED - {rate}. Fix the line in the same commit as the "
              f"change that made it wrong.", file=sys.stderr)
        return 1
    if unjudged or empty or (strict and total_unchecked):
        why = "--strict and unchecked references" if strict and total_unchecked \
            and not (unjudged or empty) else "a guide could not be judged"
        print(f"{TAG} COULD NOT JUDGE ({why}) - {rate}. This is not a pass (2.9).",
              file=sys.stderr)
        return 2
    print(f"{TAG} OK - {judged} guide(s) within {max_lines} lines; {rate}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

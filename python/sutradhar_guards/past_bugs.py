#!/usr/bin/env python3
"""past_bugs - put old bugs back and see which checks notice.

`verify_guard` asks one question of one commit: does the test written for
this fix go red when the fix is taken away? This asks the same question of a
SAMPLE of a repository's fix history, and of the checks the repository runs
today: if this old bug came back, would anything go red?

The exercise is easy to fool yourself with, so the traps are closed here
rather than left to the person running it:

  - **The sample is drawn by rule and re-derived every time.** `sample`
    records the ref, the subject pattern, the seed and the population;
    `report` draws it again and refuses a ledger whose rows differ, so an
    awkward bug cannot quietly leave the denominator.
  - **The most recent bugs are held out before anybody reads them.** Their
    rows carry a hash and a date, no subject. They can be scored once, and
    only after `freeze` has recorded a digest of the checks. A check written
    after seeing which bugs were missed proves nothing about the next bug.
  - **A new check gets credit only for a bug the existing checks miss,** and
    only when it is green with the fix and red with the bug.
  - **A finding banked in a baseline is not a catch.** A check that stays
    green because the bug sits among old, accepted findings is reported as
    BANKED. Give the check an `unbanked_cmd` and this can be told apart from
    a check that saw nothing.
  - **Going red only in the fix's own test is said separately.** That test
    stops this bug, not its siblings.
  - **"No sensible check" is an answer,** with a reason. A missed bug with
    neither a check nor a reason leaves the report at exit 1.
  - **Bugs still live are printed first.** They are the useful result.

    python past_bugs.py sample --repo . --out ledger.json \\
        --size 20 --holdout 10 --seed 7
    python past_bugs.py replay --repo . --ledger ledger.json --checks checks.json
    python past_bugs.py freeze --ledger ledger.json --checks checks.json
    python past_bugs.py replay --repo . --ledger ledger.json --checks checks.json \\
        --set holdout
    python past_bugs.py report --repo . --ledger ledger.json

`checks.json`:

    {"checks": [
      {"name": "suite", "kind": "existing", "cmd": "python3 -m pytest -q -rfE"},
      {"name": "swallow", "kind": "existing",
       "cmd": "python3 {here}/swallow_lint.py {tree}/app --baseline {here}/b.json",
       "unbanked_cmd": "python3 {here}/swallow_lint.py {tree}/app"},
      {"name": "no-naive-dates", "kind": "new",
       "cmd": "python3 {here}/no_naive_dates.py {tree}/app",
       "files": ["no_naive_dates.py"]}
    ]}

`{tree}` is the throwaway checkout and is also the working directory;
`{here}` is the folder holding checks.json. **Keep a new check outside the
repository's history, under `{here}`**: a checker that is reverted together
with the fix cannot go red. Commands follow `verify_guard`'s rule: one
program with arguments, no shell. A check that exits with one of its
`could_not_run` codes (default `[2]`) or times out has not answered.

**Where the bug is put back.** `--at head` (the default) undoes the fix's
production half on top of today's tree, which is the question that matters:
would today's checks notice? When the code has moved on and the undo does
not apply, the bug is COULD_NOT_REPLAY and stays in the denominator.
`--at fix` replays at the fix commit instead; it applies more often and says
less, because it runs new checks against an old tree.

Exit codes:

    0  the command did its job; for `report`, every sampled bug is settled
    1  `report` only: a bug is still live, or a missed bug has no decision
    2  could not tell: bad usage, an unreplayed or unsettled row, a ledger
       that does not match its own selection rule, a held-out set asked for
       before the checks were frozen or after it was spent

Honest limits: the subject pattern finds commits that SAY they are fixes, so
bugs fixed quietly are not in the population. The undo is per file and takes
unrelated edits in the same files with it. And a rate over past bugs is about
past bugs; only the held-out number says anything about the next one.
"""
# Copyright 2026 Varun Mundra. Licensed under the Apache License, Version 2.0.
# Part of Sutradhar: https://github.com/sutradharhq/sutradhar
from __future__ import annotations

import hashlib
import json
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_guard as vg  # noqa: E402

DEFAULT_SUBJECT = r"\b(fix(e[sd])?|bug|regression|hotfix)\b"

# What one check said about one bug.
RED = "RED"                      # green with the fix, red with the bug
RED_OWN = "RED_OWN_TEST"         # ... but only in the test the fix shipped
SILENT = "SILENT"                # green both ways
BANKED = "BANKED"                # green both ways, and the finding is there
NOT_GREEN = "NOT_GREEN"          # red with the fix too: no evidence either way
COULD_NOT_RUN = "COULD_NOT_RUN"

# What that adds up to for the bug.
COVERED = "COVERED"              # an existing check notices
OWN_TEST = "OWN_TEST_ONLY"       # only the fix's own test notices
CREDITED = "NEWLY_CAUGHT"        # existing checks miss it, a new one does not
MISSED = "MISSED"
NO_REPLAY = "COULD_NOT_REPLAY"
UNSETTLED = "UNSETTLED"          # a check did not answer, so nothing is claimed

NO_CHECK = "no-sensible-check"


class CannotTell(Exception):
    """Reaches the CLI as exit 2, never as a verdict."""


# ── choosing the bugs ───────────────────────────────────────────────────────

def draw(repo: Path, rule: dict) -> tuple[list[dict], dict]:
    """(rows, counts) for a selection rule. Pure in the rule and the history,
    so `report` can call it again and compare."""
    try:
        pattern = re.compile(rule["subject"], re.IGNORECASE)
    except re.error as exc:
        raise CannotTell(f"--subject does not compile: {exc}")
    args = ["log", "--format=%H%x1f%P%x1f%cs%x1f%s", rule["head"]]
    if rule.get("since"):
        args.insert(1, f"--since={rule['since']}")
    matched, skipped, eligible = 0, Counter(), []
    for line in vg._git(repo, *args).splitlines():
        sha, parents, date, subject = line.split("\x1f", 3)
        if not pattern.search(subject):
            continue
        matched += 1
        if len(parents.split()) != 1:
            skipped["merge or root commit"] += 1
            continue
        code, _guard, _inert = vg.classify(vg.changed_files(repo, sha))
        if not code:
            skipped["changes no production code"] += 1
            continue
        eligible.append({"sha": sha, "date": date, "subject": subject})
    held = eligible[:rule["holdout"]]          # git log is newest first
    rest = eligible[rule["holdout"]:]
    picked = random.Random(rule["seed"]).sample(rest, min(rule["size"], len(rest)))
    picked.sort(key=lambda r: (r["date"], r["sha"]), reverse=True)
    rows = [{"sha": r["sha"], "date": r["date"], "set": "holdout",
             "subject": None} for r in held]
    rows += [dict(r, set="study") for r in picked]
    counts = {"matched": matched, "eligible": len(eligible),
              "skipped": dict(sorted(skipped.items()))}
    return rows, counts


def cmd_sample(opts: dict) -> int:
    repo, out = Path(opts["repo"]), Path(opts["out"])
    if out.exists():
        raise CannotTell(f"{out} exists. A second draw over the same ledger is "
                         f"choosing the sample; delete it on purpose or name another.")
    rule = {
        "head": vg._git(repo, "rev-parse", "--verify", f"{opts['ref']}^{{commit}}").strip(),
        "subject": opts["subject"], "since": opts["since"], "seed": opts["seed"],
        "size": opts["size"], "holdout": opts["holdout"],
    }
    rows, counts = draw(repo, rule)
    if not rows:
        raise CannotTell(f"no commit up to {rule['head'][:8]} matches "
                         f"{rule['subject']!r} and changes production code")
    for row in rows:
        row.update({"bug": "", "decision": "", "reason": ""})
    write_json(out, {"schema": 1, "selection": rule, "population": counts,
                     "frozen": None, "holdout_spent": False, "live": [], "rows": rows})
    print(rule_sentence(rule, counts))
    print(f"wrote {out}: {sum(r['set'] == 'study' for r in rows)} to study, "
          f"{sum(r['set'] == 'holdout' for r in rows)} held out unread")
    return 0


def rule_sentence(rule: dict, counts: dict) -> str:
    skipped = ", ".join(f"{n} {why}" for why, n in counts["skipped"].items()) or "none"
    since = f" since {rule['since']}" if rule.get("since") else ""
    return (f"population: {counts['matched']} commits up to {rule['head'][:8]}{since} "
            f"whose subject matches {rule['subject']!r}; {counts['eligible']} eligible "
            f"(left out: {skipped}). The newest {rule['holdout']} are held out; "
            f"{rule['size']} of the rest drawn with seed {rule['seed']}.")


# ── the checks ──────────────────────────────────────────────────────────────

def load_checks(path: Path) -> list[dict]:
    checks = read_json(path).get("checks")
    if not isinstance(checks, list) or not checks:
        raise CannotTell(f"{path} lists no checks")
    seen = set()
    for c in checks:
        if not isinstance(c, dict) or not c.get("name") or not c.get("cmd"):
            raise CannotTell(f"{path}: every check needs a name and a cmd: {c!r}")
        if c.get("kind") not in ("existing", "new"):
            raise CannotTell(f"{path}: {c['name']}: kind must be existing or new")
        if c["name"] in seen:
            raise CannotTell(f"{path}: two checks are named {c['name']!r}")
        seen.add(c["name"])
        if c["kind"] == "new" and not c.get("files"):
            raise CannotTell(f"{path}: {c['name']}: a new check names its own "
                             f"`files`, or freezing it would freeze nothing")
    return checks


def digest(path: Path, checks: list[dict]) -> str:
    """Over checks.json and every file a check names."""
    h = hashlib.sha256(path.read_bytes())
    for name in sorted({f for c in checks for f in c.get("files", [])}):
        target = path.parent / name
        if not target.is_file():
            raise CannotTell(f"a check names {name!r}, which is not beside {path}")
        h.update(name.encode() + b"\0" + target.read_bytes())
    return h.hexdigest()


def cmd_freeze(opts: dict) -> int:
    path = Path(opts["checks"])
    ledger = read_ledger(opts["ledger"])
    if ledger["holdout_spent"]:
        raise CannotTell("the held-out bugs have been scored. Freezing changed "
                         "checks now would score them on bugs already seen; draw "
                         "a new sample later instead.")
    ledger["frozen"] = digest(path, load_checks(path))
    write_json(Path(opts["ledger"]), ledger)
    print(f"checks frozen at {ledger['frozen'][:12]}")
    return 0


# ── putting a bug back ──────────────────────────────────────────────────────

class Trees:
    """One throwaway worktree, moved from bug to bug."""

    def __init__(self, repo: Path):
        self.repo = repo
        self.scratch = Path(tempfile.mkdtemp(prefix="sutradhar-past-bugs-")).resolve()
        self.path = self.scratch / "wt"

    def __enter__(self) -> "Trees":
        vg._git(self.repo, "worktree", "add", "--detach", "--quiet",
                str(self.path), "HEAD")
        return self

    def __exit__(self, *_exc) -> None:
        vg._git(self.repo, "worktree", "remove", "--force", str(self.path), check=False)
        shutil.rmtree(self.scratch, ignore_errors=True)

    def fixed(self, rev: str) -> None:
        vg._git(self.path, "reset", "--hard", "--quiet", rev)
        # Not -x: ignored files are the caches a suite may need.
        vg._git(self.path, "clean", "-fdq")

    def with_bug(self, sha: str, at: str) -> str:
        """Put the bug back. '' on success, else why it could not be done."""
        parent = vg.parents_of(self.repo, sha)[0]
        code, _g, _i = vg.classify(vg.changed_files(self.repo, sha))
        if at == "fix":
            for path in code:
                if vg.exists_at(self.repo, parent, path):
                    vg._git(self.path, "checkout", parent, "--", path)
                else:
                    (self.path / path).unlink()
            return ""
        patch = subprocess.run(
            ["git", "-C", str(self.repo), "diff", "--binary", "--full-index",
             parent, sha, "--", *code], capture_output=True, env=vg.git_env())
        undo = subprocess.run(
            ["git", "-C", str(self.path), "apply", "-R", "--3way", "-"],
            input=patch.stdout, capture_output=True, env=vg.git_env())
        if patch.returncode or undo.returncode:
            return "the fix no longer undoes cleanly on today's tree"
        if not vg._git(self.path, "status", "--porcelain").strip():
            return "undoing the fix changes nothing in today's tree"
        return ""


# ── what a check said ───────────────────────────────────────────────────────

def findings(output: str, tree: Path) -> Counter:
    """Output lines with the checkout path and every number removed, so a
    finding that only moved down the file is the same finding."""
    text = output.replace(str(tree), "")
    return Counter(re.sub(r"\d+", "N", ln).strip()
                   for ln in text.splitlines() if ln.strip())


def run(check: dict, key: str, tree: Path, here: Path, timeout: int) -> vg.Run:
    cmd = check[key].replace("{tree}", shlex.quote(str(tree)))
    cmd = cmd.replace("{here}", shlex.quote(str(here)))
    return vg.run_guard(tree, cmd, timeout)


def answered(check: dict, result: vg.Run) -> bool:
    return (result.exit_code is not None
            and result.exit_code not in check.get("could_not_run", [2]))


def judge(check: dict, good: vg.Run, bad: vg.Run, own_tests: list[str]) -> str:
    """One check on one bug, before baselines are considered."""
    if not answered(check, good) or not answered(check, bad):
        return COULD_NOT_RUN
    if good.exit_code != 0:
        return NOT_GREEN
    if bad.exit_code == 0:
        return SILENT
    red, _passed = vg.tests_in_output(bad.output)
    if red and all(in_files(t, own_tests) for t in red):
        return RED_OWN
    return RED


def in_files(test_id: str, files: list[str]) -> bool:
    """Is this reported test in one of `files`? pytest prints the path from
    where it was started, unittest a dotted module, so match on the tail."""
    if "::" in test_id:
        path = test_id.split("::", 1)[0]
        return any(f == path or f.endswith("/" + path) for f in files)
    modules = {Path(f).stem for f in files if f.endswith(".py")}
    return bool(modules & set(test_id.split(".")))


def settle(outcomes: list[tuple[str, str]]) -> str:
    """[(kind, outcome)] -> the bug's verdict."""
    old = [o for kind, o in outcomes if kind == "existing"]
    new = [o for kind, o in outcomes if kind == "new"]
    if RED in old:
        return COVERED
    if RED_OWN in old:
        return OWN_TEST
    if COULD_NOT_RUN in old or NOT_GREEN in old:
        return UNSETTLED          # "existing checks miss it" is not known
    if RED in new or RED_OWN in new:
        return CREDITED
    if BANKED in old + new:
        return BANKED
    if COULD_NOT_RUN in new or NOT_GREEN in new:
        return UNSETTLED
    return MISSED


def cmd_replay(opts: dict) -> int:
    repo = Path(vg._git(Path(opts["repo"]), "rev-parse", "--show-toplevel").strip())
    path = Path(opts["checks"]).resolve()
    ledger, checks = read_ledger(opts["ledger"]), load_checks(path)
    which, at, timeout = opts["set"], opts["at"], opts["timeout"]
    if which == "holdout":
        if ledger["frozen"] is None:
            raise CannotTell("the held-out bugs are scored once, against checks "
                             "that can no longer change: run `freeze` first")
        if ledger["frozen"] != digest(path, checks):
            raise CannotTell("the checks changed after they were frozen")
        if ledger["holdout_spent"]:
            raise CannotTell("the held-out bugs have already been scored")
        # Written before the first run: a crash half way has still shown them.
        ledger["holdout_spent"] = True
        write_json(Path(opts["ledger"]), ledger)

    rows = [r for r in ledger["rows"] if r["set"] == which
            and (not opts["only"] or r["sha"].startswith(tuple(opts["only"])))]
    if not rows:
        raise CannotTell(f"no {which} row to replay")
    tip = vg._git(repo, "rev-parse", "--verify", f"{opts['ref']}^{{commit}}").strip()
    green: dict = {}
    # existing first: once one notices the bug, nothing new can earn credit
    ordered = sorted(checks, key=lambda c: c["kind"] != "existing")
    with Trees(repo) as tree:
        for row in rows:
            base = tip if at == "head" else row["sha"]
            own = vg.classify(vg.changed_files(repo, row["sha"]))[1]

            def both(check: dict, key: str) -> tuple[vg.Run, vg.Run] | None:
                if (check["name"], key, base) not in green:
                    tree.fixed(base)
                    green[check["name"], key, base] = run(
                        check, key, tree.path, path.parent, timeout)
                tree.fixed(base)
                why = tree.with_bug(row["sha"], at)
                if why:
                    row["result"] = {"at": at, "verdict": NO_REPLAY, "why": why}
                    return None
                return (green[check["name"], key, base],
                        run(check, key, tree.path, path.parent, timeout))

            row["result"] = None
            said, outcomes = {}, []
            for check in ordered:
                pair = both(check, "cmd")
                if pair is None:
                    break             # row["result"] already says why
                verdict = judge(check, *pair, own_tests=own)
                if verdict == SILENT and check.get("unbanked_cmd"):
                    pair = both(check, "unbanked_cmd")
                    if None in (pair[0].exit_code, pair[1].exit_code):
                        verdict = COULD_NOT_RUN
                    elif findings(pair[1].output, tree.path) - findings(
                            pair[0].output, tree.path) and pair[1].exit_code != 0:
                        verdict = BANKED
                said[check["name"]] = verdict
                outcomes.append((check["kind"], verdict))
                if check["kind"] == "existing" and verdict == RED:
                    break
            if row["result"] is None:
                row["result"] = {"at": at, "base": base,
                                 "verdict": settle(outcomes), "checks": said}
            write_json(Path(opts["ledger"]), ledger)
            print(f"{row['sha'][:9]} {row['date']} {row['result']['verdict']:<17}"
                  f" {row['result'].get('why') or said}", flush=True)
    return 0


# ── the report ──────────────────────────────────────────────────────────────

def summarise(rows: list[dict]) -> Counter:
    return Counter(r["result"]["verdict"] if r.get("result") else "NOT_REPLAYED"
                   for r in rows)


def cmd_report(opts: dict) -> int:
    ledger = read_ledger(opts["ledger"])
    rule = ledger["selection"]
    rows, counts = draw(Path(opts["repo"]), rule)
    if ([(r["sha"], r["set"]) for r in rows]
            != [(r["sha"], r["set"]) for r in ledger["rows"]]
            or counts != ledger["population"]):
        raise CannotTell("the ledger's rows are not the ones its own selection "
                         "rule draws. A row was added, dropped or moved, so no "
                         "rate over them means anything.")
    code = 0
    live = [b for b in ledger["live"] if not b.get("fixed_by")]
    print(f"STILL LIVE: {len(live)}")
    for bug in live:
        print(f"  - {bug['what']} ({bug['where']})")
        code = 1
    print("\n" + rule_sentence(rule, counts))
    for name in ("study", "holdout"):
        part = [r for r in ledger["rows"] if r["set"] == name]
        if not part:
            continue
        tally = summarise(part)
        n = len(part)
        caught = tally[COVERED] + tally[OWN_TEST]
        open_ = n - caught - tally[NO_REPLAY] - tally[UNSETTLED] - tally["NOT_REPLAYED"]
        print(f"\n{name}: {n} bugs")
        print(f"  {caught} already noticed by existing checks "
              f"({tally[OWN_TEST]} of them only by the fix's own test)")
        print(f"  {open_} missed by existing checks; new checks catch "
              f"{tally[CREDITED]} of those {open_}")
        for verdict, words in ((BANKED, "flagged but banked in a baseline, so still green"),
                               (NO_REPLAY, "could not be put back"),
                               (UNSETTLED, "unsettled: a check did not answer"),
                               ("NOT_REPLAYED", "not replayed yet")):
            if tally[verdict]:
                print(f"  {tally[verdict]} {words}")
        print(f"  shown to be prevented today: {caught + tally[CREDITED]} of {n}")
        for row in part:
            verdict = row["result"]["verdict"] if row.get("result") else "NOT_REPLAYED"
            if verdict in (MISSED, BANKED):
                settled = (row["decision"] == NO_CHECK and row["reason"].strip())
                print(f"    {row['sha'][:9]} {verdict}: "
                      + (f"{NO_CHECK}: {row['reason']}" if settled else "NO DECISION"))
                # A held-out miss is the measurement, not an unfinished job.
                if not settled and name == "study":
                    code = max(code, 1)
            elif verdict in ("NOT_REPLAYED", UNSETTLED):
                if name == "study" or ledger["holdout_spent"]:
                    code = 2
        if name == "holdout" and not ledger["holdout_spent"]:
            print("  not scored: freeze the checks, then replay --set holdout")
            code = 2
    return code


# ── files and arguments ─────────────────────────────────────────────────────

def read_json(path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise CannotTell(f"cannot read {path}: {type(exc).__name__}: {exc}")
    if not isinstance(data, dict):
        raise CannotTell(f"{path} is not a JSON object")
    return data


def read_ledger(path) -> dict:
    data = read_json(path)
    missing = {"selection", "population", "frozen", "holdout_spent",
               "live", "rows"} - set(data)
    if missing:
        raise CannotTell(f"{path} is not a past-bugs ledger: no {sorted(missing)}")
    return data


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


COMMANDS = {
    # name: (function, required, {option: default})
    "sample": (cmd_sample, ("out",),
               {"repo": ".", "ref": "HEAD", "out": None, "subject": DEFAULT_SUBJECT,
                "since": "", "seed": 1, "size": 20, "holdout": 10}),
    "freeze": (cmd_freeze, ("ledger", "checks"), {"ledger": None, "checks": None}),
    "replay": (cmd_replay, ("ledger", "checks"),
               {"repo": ".", "ref": "HEAD", "ledger": None, "checks": None,
                "set": "study", "at": "head", "timeout": 600, "only": []}),
    "report": (cmd_report, ("ledger",), {"repo": ".", "ledger": None}),
}
CHOICES = {"set": ("study", "holdout"), "at": ("head", "fix")}


def parse(argv: list[str]) -> tuple:
    if not argv or argv[0] not in COMMANDS:
        raise CannotTell(f"first argument must be one of {', '.join(COMMANDS)}")
    func, required, defaults = COMMANDS[argv[0]]
    opts = {k: (list(v) if isinstance(v, list) else v) for k, v in defaults.items()}
    rest = argv[1:]
    while rest:
        name = rest[0][2:] if rest[0].startswith("--") else None
        if name not in opts or len(rest) < 2:
            raise CannotTell(f"{argv[0]}: cannot read {' '.join(rest[:2])!r}")
        value, rest = rest[1], rest[2:]
        if isinstance(opts[name], list):
            opts[name].append(value)
            continue
        if isinstance(defaults[name], int):
            if not value.isdigit():
                raise CannotTell(f"--{name} {value!r} is not a whole number")
            value = int(value)
        if name in CHOICES and value not in CHOICES[name]:
            raise CannotTell(f"--{name} is one of {', '.join(CHOICES[name])}")
        opts[name] = value
    for name in required:
        if opts[name] is None:
            raise CannotTell(f"{argv[0]} needs --{name}")
    return func, opts


# ── selfcheck ───────────────────────────────────────────────────────────────

def _fixture(root: Path) -> tuple[Path, Path]:
    """A repository with four fixed bugs, and checks beside it.

    a.py: the suite notices. b.py: only a new check notices. c.py: the
    existing lint sees it and its baseline swallows it. d.py: nothing does.
    """
    repo, here = root / "repo", root / "checks"
    (repo / "tests").mkdir(parents=True)
    here.mkdir()

    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(repo), "-c", "user.name=selfcheck",
                        "-c", "user.email=selfcheck@sutradhar.invalid",
                        "-c", "commit.gpgsign=false", *args],
                       check=True, capture_output=True, env=vg.git_env())

    git("init", "-q")
    for name in "abcd":
        (repo / f"{name}.py").write_text(f"{name} = 'BUG'\n")
    (repo / "tests" / "suite.py").write_text(
        "import sys\nsys.exit('BUG' in open('a.py').read())\n")
    git("add", "."), git("commit", "-q", "-m", "start")
    for name in "abcd":
        (repo / f"{name}.py").write_text(f"{name} = 'ok'\n")
        git("add", "."), git("commit", "-q", "-m", f"fix: {name}")

    (here / "lint.py").write_text(
        "import sys\nname, tree = sys.argv[1:3]\n"
        "hit = 'BUG' in open(f'{tree}/{name}.py').read()\n"
        "print(f'{name}.py:1: finding' if hit else 'clean')\n"
        "sys.exit(hit and '--banked' not in sys.argv)\n")
    py = shlex.quote(sys.executable)
    write_json(here / "checks.json", {"checks": [
        {"name": "suite", "kind": "existing", "cmd": f"{py} tests/suite.py"},
        {"name": "banked-lint", "kind": "existing",
         "cmd": f"{py} {{here}}/lint.py c {{tree}} --banked",
         "unbanked_cmd": f"{py} {{here}}/lint.py c {{tree}}"},
        {"name": "new-lint", "kind": "new",
         "cmd": f"{py} {{here}}/lint.py b {{tree}}", "files": ["lint.py"]},
    ]})
    return repo, here


def selfcheck() -> list[str]:
    """Problems found; empty means the tool can tell the cases apart. The
    must-fail cases are the undecided miss, the edited ledger, and a held-out
    set asked for too early or twice."""
    import contextlib
    import io
    root = Path(tempfile.mkdtemp(prefix="sutradhar-past-bugs-selfcheck-")).resolve()
    problems: list[str] = []

    def cli(*argv: str) -> int:
        with contextlib.redirect_stdout(io.StringIO()):
            return main(list(argv))

    def expect(what: str, got, want) -> None:
        if got != want:
            problems.append(f"{what}: wanted {want!r}, got {got!r}")

    try:
        repo, here = _fixture(root)
        ledger, checks = str(root / "l.json"), str(here / "checks.json")
        where = ("--repo", str(repo), "--ledger", ledger)
        use = (*where, "--checks", checks)
        expect("sample", cli("sample", "--repo", str(repo), "--out", ledger,
                             "--size", "9", "--holdout", "0"), 0)
        expect("replay", cli("replay", *use), 0)
        data = read_json(ledger)
        got = {r["subject"]: r["result"]["verdict"] for r in data["rows"]}
        expect("verdicts", got, {"fix: a": COVERED, "fix: b": CREDITED,
                                 "fix: c": BANKED, "fix: d": MISSED})
        expect("MUST FAIL: a missed bug with no decision", cli("report", *where), 1)
        for row in data["rows"]:
            if row["result"]["verdict"] in (MISSED, BANKED):
                row.update(decision=NO_CHECK, reason="selfcheck")
        write_json(Path(ledger), data)
        expect("report once every miss is decided", cli("report", *where), 0)
        data["live"] = [{"what": "x", "where": "a.py:1"}]
        write_json(Path(ledger), data)
        expect("MUST FAIL: a bug still live", cli("report", *where), 1)
        data["rows"].pop()
        write_json(Path(ledger), data)
        expect("MUST FAIL: a row dropped from the ledger", cli("report", *where), 2)

        ledger = str(root / "h.json")
        where = ("--repo", str(repo), "--ledger", ledger)
        use = (*where, "--checks", checks)
        cli("sample", "--repo", str(repo), "--out", ledger, "--size", "1", "--holdout", "3")
        expect("held-out subjects are withheld",
               [r["subject"] for r in read_json(ledger)["rows"] if r["set"] == "holdout"],
               [None] * 3)
        held = ("replay", *use, "--set", "holdout")
        expect("MUST FAIL: held-out before freeze", cli(*held), 2)
        cli("freeze", "--ledger", ledger, "--checks", checks)
        lint = here / "lint.py"
        original = lint.read_text()
        lint.write_text(original + "# tuned\n")
        expect("MUST FAIL: a check edited after freeze", cli(*held), 2)
        lint.write_text(original)
        expect("held-out once", cli(*held), 0)
        expect("MUST FAIL: held-out twice", cli(*held), 2)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return problems


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if "--help" in argv or "-h" in argv:
        print(__doc__)
        return 0
    if argv == ["--selfcheck"]:
        problems = selfcheck()
        for p in problems:
            print(f"[past-bugs] SELFCHECK FAILED: {p}", file=sys.stderr)
        print(f"[past-bugs] selfcheck {'FAILED' if problems else 'ok'}")
        return 1 if problems else 0
    try:
        func, opts = parse(argv)
        return func(opts)
    except (CannotTell, vg.GuardNotRun, vg.GitError) as exc:
        print(f"[past-bugs] cannot tell: {exc}", file=sys.stdout)
        return 2


if __name__ == "__main__":
    sys.exit(main())

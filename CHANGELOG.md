# Changelog

Versioning: semver on the toolkit's file contracts (CLI flags, library
APIs, baseline file formats, probe HTTP endpoints). Docs and doctrine
evolve freely within a minor version. Tags mark releases; copy-in users
upgrade by diffing against the tag they took, and `bash bootstrap.sh --check
<repo>`, run from a newer checkout, says which tag that was.

## Unreleased

**Five guards for a green suite over a broken product** (backflow B-109 to
B-124, owed; doctrine 2.1, 2.2, 2.4, 3.2, 7.2).

- `mutation_recheck.py` replays each guard's stored mutation in a throwaway
  copy and demands red again: every entry, a sample, or those whose guard,
  target or mutation changed since a ref. Text that is gone is `STALE` and text
  found twice is `AMBIGUOUS`; both fail. It imports the command runner and the
  red grading from `verify_guard.py`. CI replays this repository's own
  registry, `python/mutations.json`.
- `two_owner_sweep.py` calls every operation as every identity and fails on
  another owner's marker. One owner, a blind detector or an unexplained skip is
  `COULD_NOT_TELL`. `sweep_destructive` does the same for an undo. The CLI
  flags read routes that take no owner parameter.
- `role_matrix.py` fails when a declared role has no sign-in or no test.
- `claims_register.py` ties each published claim to a test that exists, or
  lists it as unverified, and fails when the published sentence is edited.
- `deletion_sweep.py` verifies a delete by searching every store, before and
  after the next write, and names a false receipt.
- `mutation_recheck.py`, `two_owner_sweep.py` and `role_matrix.py` each import
  one other guard. `bootstrap.sh` places each pair in one directory, and a copy
  without its partner exits 2 and names the missing file.
- New playbook: `docs/green-suite.md`.

**New: `past_bugs.py` puts old bugs back and counts which checks notice**
(backflow B-100, with B-95 for where a new check must live; doctrine 2.1, 2.2,
2.9). `verify_guard` asks one fix whether its own test is real; this asks a
sample of the fix history whether the checks that run today would notice.

- `sample` draws fix commits by a recorded rule and holds the newest out with
  no subject shown. `replay` puts each bug back in a throwaway worktree.
  `freeze` pins the checks, after which the held-out set can be scored once.
  `report` draws the sample again and refuses a ledger whose rows differ.
- A new check is credited only for a bug the existing checks miss. A finding
  banked in a baseline, a red in the fix's own test only, a bug that no longer
  undoes and a check that did not answer are each their own word, and all of
  them stay in the denominator.
- `corpus/improvement-round.md` gains phase 0c: read the last past-bugs
  report, or run one when none is newer than 90 days, before picking a target.
- Copied by `bootstrap.sh`; its selfcheck runs in both CI lists and in the
  `ci/guards.yml` template. The replay is not a CI step: it runs the whole
  suite once per bug.

**`guide_lint.py` keeps an agent guide true** (practice, not scar: doctrine
7.2's mechanism, no rule founded).

- A guide for coding agents (`CLAUDE.md`, `AGENTS.md`) is read and trusted at
  the start of every session, and nothing fails when it goes stale. The guard
  fails when a path it names in backticks or a link does not exist, when a
  command points at a script, local `python -m` module, `make` target or
  package script that does not exist, or when the file passes its line cap
  (200 by default, `--max-lines`). Globs, URLs, anchors, placeholders and
  tree diagrams are skipped; paths outside the repository, installed modules,
  gitignored files and lines that say a file is generated are reported
  UNCHECKED with the reason and counted, never passed. `--strict` makes any
  unchecked reference exit 2.
- Asking a `package.json` or a Makefile for a name has three answers:
  `DEFINED`, `NOT_DEFINED` and `COULD_NOT_CHECK`. A file that cannot be read is
  the third, and so is a search that skipped one, so the guard never says "in
  no other package.json" about a file it did not read (2.7, 2.9).
- Rule 13 in `agent/AGENTS.md` now names the guide: the agent whose change
  makes a line wrong fixes it in the same commit. A short template ships at
  `docs/templates/agent-guide.md`; `bootstrap.sh` copies the guard; the
  `sutradhar-guide` pre-commit hook runs it on every commit, because the
  commit that makes a guide stale is the one that moves a file, not the one
  that edits the guide. Its selfcheck runs in both CI lists, on the bootstrap
  copy, and in the `ci/guards.yml` template; its stored mutation is in
  `python/mutations.json`.

**The verifier no longer writes to the repository of the hook that runs it**
(doctrine 2.2, 2.3; an adopter's pre-push hook, 2026-10-26).

- `verify_guard --selfcheck`, run by a test suite from a pre-push hook in a
  linked worktree, inherited the hook's `GIT_DIR`. `git -C <scratch>` does not
  override it, so the fixture's `git init` set `core.bare = true` on the real
  repository and its three commits landed on the branch being pushed, and the
  selfcheck exited 0. Every subprocess `verify_guard` starts (git on the source
  repo, the throwaway worktree and the fixture, and the guard command) now runs
  with `git_env()`: this environment minus the variables `git rev-parse
  --local-env-vars` lists. The corpus's verify adapter builds its fixture the
  same way.
- Guards: the selfcheck under `GIT_DIR` alone and under `GIT_DIR` +
  `GIT_WORK_TREE` + `GIT_INDEX_FILE`, a real pre-push hook from a linked
  worktree, an AST ratchet that every spawn in the verifier takes
  `git_env()`, and a check that the list covers git's own. Reverting the fix
  turns all of them red.

**A pull request can no longer bank the defect it adds** (backflow B-64,
doctrine 2.1; after Perplexity SPACE's architecture check, Apache-2.0).

- `swallow_lint` and `conflated_degrade_lint` take `--base-baseline FILE`,
  the base branch's copy of the baseline. An entry the current baseline adds,
  or a count it raises, against that copy is a finding (exit 1). Lowered and
  removed entries are silent. A base copy that is not a baseline is exit 2,
  never an empty floor. `--base-baseline` with `--update-baseline` is
  refused. Each selfcheck carries the pair.
- The Action compares both baselines with the base branch's copies on every
  pull request (new input `baseline-vs-base`, default `check`). It reads the
  copy with `git cat-file` from the event's base commit, fetching it at depth
  1 when the checkout lacks it. A base branch with no baseline counts as an
  empty floor. A base commit it cannot get is a named could-not-run row. On
  other events the step summary says nothing was compared. git is the only
  program the driver starts besides an isolated python, and the R24-22
  isolation ratchet now admits exactly `_python()` and `_git()`.
- **Migration: the pull request that first adds a baseline goes red**,
  because every entry in it is new against the base. Merge that one with
  `baseline-vs-base: off`, or land the baseline before turning the Action on.
  A tag pinned at v0.6.1 is unchanged.

**A skipped test cannot read as green on CI** (backflow B-66, doctrine 2.9;
after SPACE's fail-closed test dependencies).

- `test_examples.py` skipped the whole demo when bash or the examples tree
  was missing, and the suite read green. With `CI` set it now fails
  collection and says why. Off CI it still skips, naming the reason.
- `python/tests/test_skips_fail_closed_on_ci.py` is the class ratchet: any
  test module that can skip must also read `CI` and fail there.

**`detectors` finds helpers whose only caller is a test** (round 25,
R25-1, doctrine 8.2).

- `find_test_only_helpers(package_root)` flags a module-level `_name`
  function that a test file references and no production file does. A test
  is not a caller. Public names, decorated functions, names in `__all__`
  and helpers nothing references are left alone. A production file that
  does not parse makes it refuse, with its own violation, instead of
  flagging. Corpus case `helper-with-test-and-no-caller`; declared count 57.

**Every file a guard parses is read as `utf-8-sig`, and a class ratchet
keeps it that way** (round 25, R25-2, R25-3, doctrine 2.9).

- R24-27 fixed three lints and missed two siblings. `detectors` read
  source as `utf-8`, so a BOM-prefixed file that Python imports was
  reported `does not parse`. `framework_only` reported a BOM-prefixed
  guard as `could not parse`. Both now read `utf-8-sig`. `detectors` also
  drops a leading U+FEFF from source a caller decoded as `utf-8`, and
  catches the parse failures the lints name as not judged (a NUL byte is a
  `ValueError` on 3.9), so it reports instead of crashing.
- `python/tests/test_parse_encoding_ratchet.py` walks every guard module
  by AST. It follows each argument of `ast.parse`, across helper functions
  and modules, back to where the text was read, and fails on any encoding
  but `utf-8-sig`. It names all three R24-27 sites in the pre-fix tree.
- **Migration: `find_order_by_without_limit` returns one
  `<path>::does not parse` violation for source that does not parse,
  where it returned `[]`.** A ratchet over such a file goes red with that
  key. Fix the file, or bank the key; it is position-free.
  `find_unresolved_relative_imports` and `find_test_only_helpers` keep
  their keys, and their messages now say why the file was not judged.

**CI sweeps every guard over every clean twin** (round 25, R25-4,
doctrine 6.10).

- `corpus.py --sweep-all` runs `--sweep` for every guard in the registry:
  2 if any guard measured nothing, else 1 if any flagged a clean twin,
  else 0. The selftest job runs it. Per-case scoring never shows a guard
  another case's clean twin, and that blind spot is how R25-2 got through
  a release. About 35 s on an M2 laptop for 15 guards over 57 cases.

## v0.6.1 - 2026-10-03

**The Action's description fits the GitHub Marketplace.**

- The Marketplace refuses an `action.yml` description of 125 characters or
  more, and v0.6.0's was 206, so v0.6.0 could not be listed. The description
  is now 122 characters and names the same four default checks. Nothing a
  guard does changed; v0.6.0 stays tagged exactly as it was.
- `test_the_marketplace_description_fits_its_limit` fails if the
  description reaches 125 again: the limit is GitHub's, so nothing here
  encoded it, and four review passes read past it.

## v0.6.0 - 2026-10-02

**Adoptable in one line: a GitHub Action and pre-commit hooks**
(distribution; usable from v0.6.0).

- `action.yml`: `uses: sutradharhq/sutradhar@v0.6.0`. A composite action
  that runs `action/run_guards.py` from its own checkout on the runner's
  `python3` - no Docker, no npm, no install step. Default guards are the
  four that need no configuration: `swallow`, `interpolation`,
  `conflated-degrade` over `paths`, and `ci-step` over `workflows`.
  `budget` and `rounds` are opt-in by name; `framework_only` and
  `framework_shape` are refused by name, since in an adopter's tree they
  can only pass (R20-4). Baselines and the allowlist are inputs, and one
  that is named must exist.
- Every input reaches the step through `env:`; no `run:` body holds a
  `${{ }}` expression (2.8 in YAML), and every guard is started as an
  argument list, never through a shell. A path input carrying a shell
  metacharacter or a leading `-` is refused with exit 2 before anything
  runs: `--update-baseline` as a path would have rewritten the adopter's
  floor.
- Exit 2 is never a silent pass (2.9). `on-cannot-run` defaults to `fail`,
  because a green job over a guard that read nothing is the R21-2 lie one
  level up; `skip` makes each one a named skip (the guard's own sentence,
  a warning annotation, a step-summary row), and a run where every guard
  was skipped fails anyway. A guard that raises, or that exits anything but
  0/1/2, is reported as crashed - the instrument's failure, not a finding
  (6.8, 6.11); see R24-1 below for how that is decided. Guard output is fenced with
  `::stop-commands::`, so a line of the adopter's source quoted in a
  finding cannot speak to the runner.
- `.pre-commit-hooks.yaml`: `sutradhar-swallow`, `sutradhar-interpolation`,
  `sutradhar-conflated-degrade`, `sutradhar-ci-step`. `language: script`,
  because a `python` hook makes pre-commit pip-install the repository and
  that needs the dependency manifest this framework refuses to ship. The
  four guard files are now committed executable (mode 100755) for that
  reason. `conflated-degrade` scans the whole tree rather than the staged
  files: its ratchet reads a banked entry it did not see as fixed and
  exits 1.
- Proof, in pairs: the selftest `action` job runs the action from this
  checkout over `examples/broken-app` (must fail) and a clean twin under
  `python/tests/fixtures/action-clean` (must pass), a tree with no Python
  under `fail` (must fail) and `skip` (must pass), and an injection-shaped
  path (must be refused, and its command must not have run).
  `python/tests/test_distribution.py` pins the rest offline.

**The pull request under test cannot write the Action's verdict, its
summary, or code the Action runs** (round 24, R24-1, R24-22, doctrine 6.8).

- A guard was called crashed whenever the traceback header appeared in its
  output, and that output quotes the pull request - an f-string expression,
  a filename. A file named after the header turned a finding into "crashed
  - the guard failed, not your code", and the step summary carried a live
  image and link. The verdict is now the exit code alone: `classify()` no
  longer takes the output. Each guard runs under a launcher
  `action/run_guards.py` owns, which turns an exception escaping the guard
  into exit 70, a code no guard returns.
- Every interpreter the Action starts is isolated (`-I`): the driver itself
  in `action.yml`, and each guard through the one constructor that builds
  an argv in `run_guards.py`. The first launcher used `python3 -c`, which
  puts the cwd - the pull request's checkout - first on `sys.path`, so a
  `traceback.py` at the pull request's root ran in the adopter's job
  (R24-22, introduced by the R24-1 fix and caught before the tag). A class
  test walks every interpreter the driver spells and starts and refuses one
  without `-I`.
- A guard file that cannot be read is crashed, not "could not run": it
  exited 2 before, and `on-cannot-run: skip` passed it.
- Adopter-derived text in the step summary is escaped inert (`md_inert`):
  `&`, `<`, `>` as character references, every other ASCII punctuation
  character backslash-escaped, line breaks flattened. No tag, link, image,
  emphasis, autolink or table break survives in CommonMark or GFM; GitHub's
  own mention and issue linking after render is not covered (R24-25).

**A file the source lints cannot parse is named, never counted as clean**
(round 24, R24-27 to R24-29, doctrine 2.9).

- A UTF-8 byte-order mark at the top of a file made `swallow_lint`,
  `interpolation_lint` and `conflated_degrade_lint` read it as clean: read
  as `utf-8`, the mark reached the parser, the parse failed, and the
  wrapper returned the empty list a clean file returns. So did a NUL byte,
  and syntax newer than the running Python (a `match` on 3.9). This
  predates v0.6.0. Source is now read as `utf-8-sig`; a file that still
  cannot be read or parsed is printed under `NOT JUDGED` with the reason.
- Exit: 1 on any finding (unjudged files still printed), else 2 if any
  file was not judged, else 0. A finding outranks an unjudged file, so an
  unparsable neighbour cannot lower it to a skippable 2. `--update-baseline`
  over a walk with an unjudged file is refused.
- Library: `check_source` and `find_conflated_degrades` raise `NotJudged`
  on source that does not parse, instead of returning `[]`.
- **Migration: a tree holding a file that does not parse under the
  guard's Python used to exit 0 and now exits 2, naming the file.** This
  can turn a CI step red, and that step was not checking that file. Fix
  the file, take it out of `paths`, or run the guard under a Python that
  parses it.
- Legal trees no longer crash or hang the instrument (R24-28): a directory
  named like `fixtures.py` is a directory, and a symlink loop, a dangling
  link, or a FIFO named `.py` is listed as not judged. Symlinked directories are still not
  descended, and are now said (R24-29).
- New corpus case `swallow-behind-a-byte-order-mark`, whose fences carry
  the mark; the declared count moves to 56, and 2.9 leaves
  `corpus/uncovered.json` (14 rules covered, 24 banked).

**A symlink in the pull request cannot turn a finding into a skip**
(round 24, R24-23, doctrine 2.9).

- A file symlink to a conflated file gave `conflated_degrade_lint` the same
  key twice, an exit 2 instrument error, and under `on-cannot-run: skip` an
  Action run that passed. `swallow_lint`, `interpolation_lint` and
  `conflated_degrade_lint` now read a file reached twice - through a link
  and its target, or overlapping paths - once. A symlinked file whose
  target is outside every scanned directory is skipped and counted on a
  printed line, not followed. Interpolation findings reached through a
  link are no longer reported twice. Same paths, same verdicts otherwise.

**"Deleting a corpus case fails the run" is now true** (round 24, R24-2,
doctrine 3.7).

- It was claimed in `corpus/README.md` and by a test name, and a deleted case
  printed "51 of 51" and exited 0 - R22-1 one level down. `corpus/case_count.json`
  declares the total; a full run exits 1 unless exactly that many cases load,
  naming the shortfall or the excess. Symmetric and never rewritten by a
  tool, the dialect of `uncovered.json`. A malformed declaration exits 2.
- `--require-case-count` makes a missing declaration exit 2; the CI corpus
  step passes it. The test is renamed
  `test_deleting_a_case_file_fails_against_the_declared_count` and asserts
  the failure, with the pair. `corpus.py`'s selfcheck carries both pairs.

**The framework passes its own Action** (round 24, R24-3 to R24-6, R24-8;
doctrine 6.1, 2.7).

- Run with its defaults on this repository, the Action was red on swallow
  and conflated-degrade. Each finding was read. `mcp_server._json_verdict`
  conflated "printed no JSON" with "printed JSON that would not parse" and
  now returns the reason with the None (R24-3). The selfcheck wrappers that
  print `SELFCHECK FAILED` and return False (R24-8), `handle_line`'s
  notification branch (R24-5) and `detectors._module_exports` (R24-6) are
  explicit degradations, banked with reasons in `.github/sutradhar/` - no
  lint rule changed for any adopter.
- New step in the selftest `action` job: `uses: ./` over `action plugin
  python` with those baselines, which must pass. `examples/` is broken on
  purpose and not scanned. `test_distribution.py` reads that step's inputs
  from the workflow and runs them offline as a pair.

**The pipe check reads a case pattern and a `[[ ]]` test as shell, not as
pipes** (round 24, R24-7, doctrine 6.3).

- `case "$X" in a|b) ...;;` and `[[ "$REF" =~ ^(main|release/.*)$ ]]` were
  flagged as pipes that swallow an exit code. A `|` inside `[[ ... ]]` and
  a case pattern list's alternation bars are no longer read as pipes; the
  case state crosses the lines of a step. `|&`, a pipe after pipefail is
  switched off, a pipe in a case clause's command, and a pipe after `]]`
  are all still flagged. Pairs in the tests and the selfcheck; new corpus
  case `ci-pipe-case-pattern-and-regex` (the declared count moves to 55).

**`CITATION.cff`** carries v0.6.0's release date, 2026-10-02; it had
v0.5.2's.

**`ci_step_lint.py` refuses a pipe that swallows an exit code** (round 23,
R22-3 closed, doctrine 6.3).

- A `run:` step that pipes a command into another (`pytest | tail -5`)
  with no `set -o pipefail` before it now exits 1. GitHub runs a step with
  no `shell:` key as `bash -e {0}`, which has no pipefail, so the step
  reports the last command's status and a failed build reads as success.
  Accepted: pipefail set earlier in the step, or an effective shell (step,
  job defaults, workflow defaults, in any key order) of plain `bash`, which
  GitHub runs with `-o pipefail`. Not read as pipes: `||`, a `|` inside
  quotes, `${{ }}` or a comment, an `echo`/`printf` upstream, and any step
  whose shell is not a command shell. The embedded selfcheck carries the
  new pair: a piped build must be flagged and the same pipe under pipefail
  must not.
- Only POSIX shells (bash, sh, zsh) are read for pipes (R23-10). pwsh,
  powershell and cmd were read too, and a step with no `shell:` on a
  windows runner was read as bash, so an ordinary pwsh pipeline was
  flagged with a `set -o pipefail` remedy that breaks pwsh. A job whose
  `runs-on` names windows is now read as pwsh by default and skipped. New
  corpus case `ci-pipe-windows-default-shell` pins the pair: the linux job
  is caught, and the windows job is a clean twin every sweep runs.
- `corpus.py --sweep` counts what it measured (R23-3). Every sweep prints
  measured-silent, not-applicable, flagged and invalid counts, and `--json`
  carries them; a sweep that measured zero twins exits 2 instead of 0.
  Not-applicable twins (exit 2 or 3 from a guard that has nothing to read
  there) stay a real answer, not a failure. The selfcheck carries the pair.
- The corpus case `ci-pipe-swallows-exit-code` is flipped from open to
  caught with its twins unchanged, and 6.3 leaves `corpus/uncovered.json`:
  13 rules covered, 25 banked.

**The defect corpus scores what the guards claim** (round 22, R22-1, R22-2).

- New `python/sutradhar_guards/corpus.py`: 53 defective/clean twin manifests
  in `corpus/cases/`, scored through the real guard invocations - 50 of 50
  caught-cases CAUGHT, 3 open, 0 invalid, with the denominator taken from
  the manifest set on disk. Four verdicts, not three: a guard that flags the
  clean twin is a FALSE_POSITIVE, a finding of its own kind, never folded
  into "could not measure". A manifest names a guard, never a command; a
  fixed registry owns all 15 invocation shapes.
- A per-rule coverage floor: of 49 doctrine rules, 12 covered, 11 excluded
  with a reason each (drills, restores, anything needing a running system
  or a human), 26 uncovered and banked in `corpus/uncovered.json`. A rule
  that is uncovered with no sentence fails, and so does a banked rule that
  gained a case. The banked list is the improvement loop's work queue.
- The demo declares its total (R22-1). `run-the-guards.sh` used to count
  the blocks that ran, so deleting one printed "6 of 6" and exited 0. It now
  refuses a run whose count differs from `EXPECTED=7`.
- New `corpus/improvement-round.md`: the Monday round reads the stop
  rule first, refuses to start while a previous round's branch is
  unreviewed, authors the case before the guard, and accepts only on the
  four-command gate's `0 / 0 / 0 / 0`. Selection composed, not built;
  merges stay human. It runs in this repository only for now.
- **`corpus.py` and the skill do not ship to adopters yet** (R22-8). A
  scorer with no cases can only ever refuse, so neither joins the bootstrap
  copy set or the plugin until the skill can teach an adopter to write
  cases; they join together.

**The front page shows without-then-with, in plain words.**

- The README's demo section now runs the contrast explicitly: the app's own
  suite green (`5 passed, 1 skipped`), then the harness (`7 of 7 planted
  defects caught`), then the seven defects described without any doctrine
  vocabulary. `examples/README.md` gains a plain-words table above the
  walkthrough. Both quoted outputs were run and witnessed before being
  written down; that change left the demo script itself untouched.

**The plugin's two skills work in an installed plugin** (round 21, R21-17).

- `robustness-loop` and `ops-drill` told Claude to read
  `${CLAUDE_PLUGIN_ROOT}/../agent/skills/<name>.md`. An installed plugin is
  copied without `agent/`, so every marketplace user who invoked either
  skill was told the file was missing. Round 16 had recorded that as a
  deliberate exception to R16-1; this revokes it. `plugin/sync_guards.py`
  now copies each canonical skill body beside its wrapper, byte-identical,
  and the wrappers read that copy. The canonical files are untouched.
- The ratchet that refuses `${CLAUDE_PLUGIN_ROOT}/..` now covers `SKILL.md`
  as well as JSON, and a new test copies `plugin/` alone, as an install
  does, and requires every path a wrapper names to exist in the copy.

**Three lints no longer say OK when they read nothing** (round 21, R21-2).

- `swallow_lint`, `interpolation_lint` and `conflated_degrade_lint`
  printed `OK (0 files ...)` and exited 0 when the paths they were given
  held no Python file - including the `src/` the first two assume when
  given no path. They now exit 2, the code every guard here already uses
  for "the check could not run", with a line naming each path and why it
  held nothing. `--update-baseline` refuses the same way and writes no file.
- **This can turn a CI step red, and that step was checking nothing.** If
  your `guards.yml` points one of these at a directory with no `.py` file -
  most often the template's `src/` in a repository that keeps its code
  elsewhere - change the path to your source, or delete the three steps if
  the repository has no Python.
- The plugin's pre-commit gate reports a guard's exit 2 as skipped, in the
  guard's own words: never RED, and no longer the hook's own failure. The
  MCP server's error for an exit 2 now leads with the guard's sentence
  rather than "the guard crashed".

**`verify_guard` no longer certifies a unittest import crash as an
assertion** (R21-3).

- unittest prints `FAILED (errors=1)` when a test module cannot import and
  `FAILED (failures=1)` when an assertion fails. The grader matched the
  word `FAILED`, so a revert that deleted a symbol the test imports came
  back `VERIFIED` - "failed by assertion, it discriminates on behaviour" -
  while the same crash under pytest came back `VERIFIED (weak)`. unittest
  is now graded by its own counts: errors and no failures is weak. The
  verdict and exit code are unchanged; the strength and its sentence are
  what move. Pytest grading is unchanged.

**A copied tree can say which release it took and what fell behind**
(R21-6).

- `bootstrap.sh` now writes `.sutradhar-bootstrap` into the target: the
  release, and a sha256 of every file it placed. Commit it. The copied
  files themselves are unchanged - no version header, byte-identical to
  their source.
- `bash bootstrap.sh --check <repo>`, run from any checkout, reports each
  recorded file as current, stale (unchanged since you took it and behind
  this checkout), modified locally, or missing, with the release each came
  from and a `diff` command for every stale one. It exits 1 only when
  something is stale: your edits and deletions are reported, never failed.
  It is offline - the checkout you run it from is the comparison.
- A tree bootstrapped before this has no record. `--check` reports it as
  not tracked, exits 0, and prints the command that starts one:
  `bash bootstrap.sh --track <repo>`. Files identical to that checkout are
  recorded as its release, others as found with release unknown.
- A target that is not a directory now exits 2, like every other argument
  bootstrap refuses, rather than 1.

**`verify_guard` refuses an argument it cannot read** (R21-14).

- An unrecognised argument used to be skipped, so a typo such as
  `--gaurd-paths` ran a different verification from the one asked for and
  still returned a verdict. A flag with no value, or a `--timeout` that is
  not a number, raised a traceback, and its exit 1 is DECORATION's code.
  All three are now INCONCLUSIVE, exit 2, with the argument named. Correctly
  spelled command lines are unaffected.

**`verify_guard --expect <test-id>` names the test that must go red**
(R21-7).

- Any red used to be enough, so a revert that broke a neighbouring test
  while the test written for the fix kept passing came back VERIFIED. With
  `--expect` (repeatable), VERIFIED needs every named test among the
  failures the runner reports: pytest's `FAILED path::test`, unittest's
  `FAIL:` and `ERROR:` lines. A red elsewhere is DECORATION when the named
  test is seen passing (run the guard with `-v`) and INCONCLUSIVE when it is
  not seen at all; both say what went red. Output that names no test is
  INCONCLUSIVE, never VERIFIED. `--json` gains `expected_tests` and
  `red_tests`.
- Without the flag nothing changes. Not yet exposed through the MCP server's
  `verify_guard` tool.

## v0.5.2 - 2026-09-13

**SECURITY: v0.5.1's fix never reached an installed plugin, and the MCP
server let a model reach further than it said** (round 21: R21-1, and
R21-9 to R21-13 and R21-16, which an outside review found before this tag;
record: `docs/rounds/round-021.md`, which lands after the tag).

- `plugin/.claude-plugin/plugin.json` declared `"version": "0.3.0"` from
  the day the plugin was added, and nobody bumped it. Claude Code uses that
  string as the key that decides whether an update exists, so
  `/plugin update` compared 0.3.0 with 0.3.0 and kept the installed copy.
  Anyone who installed the plugin before v0.5.1 was still running v0.5.0's
  `Stop` hook - the one that could run a stranger's command. The manifest
  now declares no version, so Claude Code resolves it from the commit and
  every push is an update it can see.
- **If you installed the plugin, run `/plugin marketplace update sutradhar`
  and then `/plugin update sutradhar@sutradhar`.** Auto-update is off by
  default for third-party marketplaces, so nothing arrives on its own.
- `__version__` and the MCP server's `serverInfo.version` also still said
  0.3.0. Both now name this release, and a test fails when either
  disagrees with the newest release heading in this file, or when a plugin
  manifest or marketplace entry declares a version again.
- **The MCP server's loopback check read a different host from the one a
  URL names** (R21-9). It took the host of a `metrics` URL with a pattern
  of its own that stopped at the first `:`, so
  `http://localhost:1@169.254.169.254/` read as `localhost` and was
  allowed. RFC 3986 reads that host as 169.254.169.254. Witnessed on
  Python 3.9.6, 3.12 and 3.13: with no proxy, Python's fetcher never
  reached that host - it rejected `1@169.254.169.254` as a port, and for a
  spelling with a port after the host it tried to resolve the whole
  authority as a name and failed; with an HTTP proxy configured, the URL
  reached the proxy intact, and which host gets contacted is then the
  proxy's reading. The host is now read by the standard parser,
  user-info is refused, and the URL `obsgate` receives is rebuilt from the
  checked parts. A test walks a grid of spellings and demands that every
  URL the check accepts lands on loopback by the standard parser and by the
  fetcher's own. Present since v0.5.1, which introduced the check.
- `CITATION.cff` said 0.4.0 and the browser probe's MCP server said 0.2.0;
  both now say 0.5.2, and the version test reads them. It also refuses any
  `## ` heading it cannot read as a release, where the first draft would
  have skipped a newer release spelled `## 0.6.0` or `## [0.6.0]` and
  passed (R21-10). The README and CITATION no longer say every rule was
  paid for by a defect: most were, and the rest are labelled practice.
- **The loopback check governed the first request only** (R21-11).
  `obsgate` fetched with `urlopen`, which follows redirects, so an allowed
  loopback server answering 302 sent the fetch to whatever its Location
  named - another port, a name, the metadata address - with a connection
  attempted each time. `obsgate check` and `snapshot` take a new
  `--redirects follow|refuse`; `refuse` reports the Location as
  INCONCLUSIVE and fetches nothing more. The MCP server passes `refuse` for
  every URL a model chose unless `SUTRADHAR_MCP_ANY_URL=1`. The CLI's
  default still follows, because a person named the URL. Cost: a metrics
  endpoint that redirects has to be named by its final URL through the MCP
  server, and the message says which one.
- **Path arguments other than `repo` and `metrics` were not confined**
  (R21-12). `obsgate_snapshot` wrote its `out` wherever it pointed, and
  `floor`, `before`, `after`, `design_dir`, `tests_dir`, `rounds_dir`,
  `doctrine`, `paths`, `baseline`, `allowlist`, `guards` and `link` went
  to the guard unchecked, while the plugin README said the server reads
  only paths in the repository and writes nothing. Every path argument is
  now resolved against the directory the guard runs in, symlinks followed,
  and refused outside the repository unless `SUTRADHAR_MCP_ANY_REPO=1`. A
  test fails on any tool argument that is neither a confined path nor on a
  reasoned list of non-paths, so a new one cannot arrive unconfined. The
  README's table now says what the server does write.
- **Three descriptions of the `Stop` hook described a gate that no longer
  exists** (R21-13): the plugin README and the design note still said a
  trailer runs when the author email matches, and the hook's own docstring
  said it runs nothing by default. All three now say what ships: a trailer
  runs only when HEAD is on no remote and its author email matches yours,
  the second check a speed bump, and `SUTRADHAR_RUN_TRAILERS=1` skips both.
- **A tool argument could be read as the guard's own option** (R21-16).
  The guards read their flags by membership, and nothing stopped a value
  from being one. Through the MCP server, `paths` of
  `["--update-baseline", "src"]` made `swallow_lint` rewrite its baseline -
  the agent under the ratchet raising its own floor - and `commit="--help"`
  made `verify_guard` print its usage, exit 0, and come back VERIFIED.
  Confinement could not see it: `--update-baseline` resolves inside the
  repository. Every string argument that begins with `-` is now refused (a
  path that really does can be written `./-name`), and `verify_guard`'s
  verdict is reported only when the JSON it was asked for agrees with its
  exit code. A test hands every string and list argument of every tool a
  flag and requires each to be refused before anything runs.
- **Known, not fixed in this release** (R21-17): the plugin's two skills
  read their procedure from `agent/skills/` in a Sutradhar checkout. An
  installed copy does not carry that directory, so the skill says the file
  is missing rather than improvise. The plugin README now says so, and the
  fix follows this release.
- This file gained the v0.5.0 and v0.5.1 headings it should have had at
  each tag, and v0.5.1's entry is corrected below.

## v0.5.1 - 2026-09-08

**SECURITY, and a correction to v0.5.0's claims** (round 20, R20-5 to
R20-8; found by an independent review after the tag).

> Corrected 2026-09-13. Until v0.5.2 this entry sat under Unreleased and
> described an intermediate fix that never shipped - a `Stop` hook that ran
> no trailer at all, and an MCP server that refused every URL. The v0.5.1
> release notes described what shipped; this entry now does too.

- **The `Stop` hook runs a `Guard-cmd:` trailer only when HEAD is not yet
  on any remote** - your own unpushed work, which is what it exists to
  check - and the author email still matches yours, kept only as a speed
  bump. The round-16 gate that ran it when HEAD's author email matched
  yours was decoration: an author email is self-asserted and public, so a
  hostile commit sets it to yours and checking out the branch was enough.
  Anything that arrived by a fetch, a pull or a checkout is reported with
  the command for you to run. `SUTRADHAR_RUN_TRAILERS=1` runs trailers
  regardless.
- **`SECURITY.md` was wrong about the network.** `obsgate` opens a URL you
  pass it and always has; the document said no guard did. It now names the
  one that does. Through the MCP server, where the argument comes from a
  model, `metrics` reads loopback with no configuration and refuses any
  other host unless `SUTRADHAR_MCP_ANY_URL=1`; a path is confined as `repo`
  is.
- `verify_guard`'s parser is described for what it is: it stops a command
  from accidentally becoming a pipeline, and accepts `bash -c '...'`,
  because it is not a sandbox and does not claim to be one.
- `bootstrap.sh`'s next steps no longer end a sentence mid-air.

## v0.5.0 - 2026-09-08

**Round 20 - the backflow register decided** (record:
[docs/rounds/round-020.md](docs/rounds/round-020.md)). Nine overdue items,
eight adopted and one rejected; `rounds.py --backflow` exits 0 again.

- **New guard: `ownership_lint.py`** (B-16, doctrine 7.3) - refuses a staged
  path another agent's manifest claims, naming the owner; unowned paths are
  allowed and counted; a missing manifest exits 0 and says nothing was
  checked. Manifest format is `<owner>: <glob> ...`, one owner per line, and
  a row it cannot read is refused rather than skipped. Exit 0 clean, 1 a
  foreign path, 2 could not run. Wired into `bootstrap.sh`
  (`scripts/ownership_lint.py`), both CI selfcheck lists, the plugin bundle
  (now ten guard programs) and the pre-commit hook. Deliberately NOT a CI
  step: the index is empty in CI, so it could never fail there.
- **POTENTIALLY NEWLY FLAGGING: `interpolation_lint.py` now reads
  `%`-formatting and `str.format()`**, not only f-strings (B-20, doctrine
  2.8). `"SELECT ... n = '%s'" % name` and `"... = '{}'".format(name)` are
  flagged on the same terms an f-string always was. **A codebase that has
  been green under this guard can go red on the first run after taking
  this** - those holes are real and its baseline has never seen them.
  Unchanged: `--safe-suffix` names, `--allowlist`, `--safe-call`,
  `--strict`, the quoted-position default, and every existing f-string
  verdict. `%` or `.format()` on a string carrying no query keyword is not
  flagged, and a format string held in a module constant is still not seen
  (stated as a limitation, with a test pinning it).
- **`DOCTRINE.md`: four rules gained text, none added, none renumbered.**
  2.2 - mutate the line that RUNS (B-21, practice). 2.6 - a cap must count
  the unit that GROWS (B-25). 2.8 - one clause naming the two new spellings
  (B-20, practice). 6.6 - a claim about a running system is verified against
  the running system, public copy included (B-26), and the existing
  rows-per-run scar now names its second independent instance (B-24, adopted
  as convergence evidence rather than as new text).
- **`agent/skills/ops-drill.md` gained two sections** (B-22, B-23, doctrine
  6.1): a dependency-order boot procedure that asserts what an operator sees
  at each layer rather than what the code returns, and the cold-start half
  for lockfiles - one claim, tested only by installing on a second machine.
  Runtime-agnostic; no guard, because a working drill is application-specific.
- **`ci/guards.yml`** carries a comment where an `ownership_lint` step would
  go, saying why it is not one.
- **`docs/design/agent-loop-hooks.md`** guard table now lists all five guards
  the pre-commit gate plans; it had missed `framework_shape` since round 19
  (R20-3).

**New guard: `framework_shape.py`** (round 19, R19-1; record:
[docs/rounds/round-019.md](docs/rounds/round-019.md)). The axis
`framework_only` cannot see - a framework that has started speaking one
adopter's business while importing stdlib only and declaring no dependency.

- Flags a numeric literal immediately followed by a **domain unit** (65 units
  across 8 industries: energy, oil and gas, agriculture, healthcare, freight,
  retail, real estate, currency) and any **currency symbol**, anywhere in the
  framework surface - the guards, their tests, `examples/`, `js/`, `plugin/`,
  `README.md`, `DOCTRINE.md`, `SECURITY.md` and `docs/`. An explicit
  `_ENGINEERING_UNITS` allowlist (84 units the framework measures itself in)
  is never flagged, and the selfcheck asserts the two lists are disjoint.
- `docs/rounds/` and `CHANGELOG.md` are **exempt**: a record must be free to
  name the term it removed.
- **Baseline format**: a JSON object of `path::matched-text` -> reason. **An
  entry with no reason is refused (exit 2), not skipped.** There is
  deliberately **no `--update-baseline`** - banking is done by hand, because
  the reason is the decision.
- `--diff <ref>` runs the same check over ADDED lines only; this is the mode
  the pre-commit hook uses (`--diff HEAD`), and it is skipped by name when the
  repo has no `framework_shape_baseline.json`.
- `--against <corpus>` is a maintainer's **report, never a gate and never in
  CI**: it ranks the terms central in a corpus tree that are also present in
  the surface. It exists because check 1 cannot see an ordinary business noun.
- Exit 0 clean, 1 a finding or a stale banked entry, 2 the check could not
  run. Wired into this repo's CI (selfcheck on 3.12 and 3.9 plus a real run),
  `bootstrap.sh` (`scripts/framework_shape.py`), the plugin bundle (now nine
  guard programs) and the pre-commit hook. Commented, with its
  "only if what you ship is a framework" condition, in `ci/guards.yml`.
- `DOCTRINE.md`'s "What this repository is" preamble gains one sentence naming
  what the gate holds. No rule was added or renumbered.

**The framework stopped speaking the product's domain** (round 18, R18-5).
`claim_check.py`, its tests, the budget guard's docstring and the worked
example carried an adopter thread's subject matter - a regulator-facing
document, kilowatt-hours beside rupees, "Losses improved to 84.5%", a
meter-billing example, and rule 1.1's scar still reading "200,000 meters"
where the doctrine had genericized it to "entities". All of it is now
neutral. Every mechanism is unchanged: lakh, crore and rupee parsing stay,
and so do the SPARQL keywords. Adopters pinning `claim_check` fixtures or
the example's identifiers will see renames.


**BREAKING: a ratchet key may no longer contain a line number** (round 18,
R18-1; record: [docs/rounds/round-018.md](docs/rounds/round-018.md)).

- `detectors.find_unresolved_relative_imports`, `find_order_by_without_limit`,
  `dead_route_lint.find_dead_routes` and `find_unfailable_assertions` now
  return `Violation(key, message)` instead of `file:line: ...` strings (or,
  for `find_order_by_without_limit`, line numbers). The key is the file plus
  the normalised matched text - `a.cy.ts::.to.not.eq(500)`, `src/a.py::from
  .util import helper` - with `#2`, `#3` in source order for a repeat of the
  same text in one file; the line number is in the message. A ratchet banks
  `.key` and prints `.message`, and plain strings still work, so an adopter's
  own detectors are unaffected.
- **Every baseline recorded from those four detectors must be migrated.**
  Use `Ratchet("...json").migrate_keys({old_key: new_key})`, which rewrites
  one to one and raises rather than write if any banked entry has no new key,
  if any mapping key was never banked, or if two entries collapse into one.
  **Do not use `--update-baseline` / `RATCHET_UPDATE=1`**: it cannot tell a
  renamed entry from a new violation and banks both.
- `find_order_by_without_limit` takes a second argument, `path`, so the key
  can name the file it came from. It defaults to `<src>`.
- **`Ratchet.migrate_keys(mapping)` is new.** It rewrites a baseline one to
  one and raises rather than write on anything it cannot place. Its refusals
  are the point: it never banks an entry that was not already banked.
- Both playbooks stopped teaching the defect: `docs/backend.md`'s worked
  ratchet no longer composes `f"{f}:{hit}"`, and a test refuses that string in
  any shipped document.

**Two guards ported from an adopter thread** (round 18, R18-2 and R18-3).

- **`conflated_degrade_lint.py` is new** - the quiet half of honest
  degradation. `swallow_lint` catches an `except` that logs nothing; this
  catches a handler that DOES log and returns the same falsy value some
  legitimate "there is nothing here" path in the same function returns, so the
  caller cannot tell an outage from an empty result. Ratchet with
  `--update-baseline`, keys `path::qualified_name`, and output that says the
  fix is to make the two distinguishable and not to raise.
- **`ci_step_lint.py` is new** - doctrine 6.7 applied to CI wiring. For every
  `run:` step it resolves the `*.py` paths named against that step's effective
  working directory and requires the file to exist. A step that exits 2 on
  file-not-found has said nothing about your code and has taken every later
  step in the job with it. Stdlib only, no YAML parser; absolute paths are
  skipped and counted out loud.
- Both are copied by `bootstrap.sh` into `scripts/`, run in both CI selfcheck
  lists, and wired into `ci/guards.yml`. This repository's own workflow is now
  gated by `ci_step_lint` on every push.
- **DOCTRINE.md 2.7 gains a sentence** naming the quiet half and
  `conflated_degrade_lint.py`, with its scar. No rule was added or renumbered.
- **The backflow register gains B-22, B-23 and B-24**, all `owed`. The gate is
  red on B-13, B-16, B-20 and B-21, deliberately: round 18 did not build their
  mechanisms and re-deferring four deadlines to go green is the behaviour
  R15-4 was filed to stop.

**Fifteen backflow items decided, five rules appended** (round 17; record:
[docs/rounds/round-017.md](docs/rounds/round-017.md)).

- **DOCTRINE.md gains 6.7-6.11**, carried from the maintainer's standing
  doctrine with their scars; ids appended, none renumbered. Rules 2.3, 2.5,
  3.6, 4.6, 5.1, 6.4, 6.6, 7.3 and 7.4 each gain a sentence from a register
  item.
- **Four sentences carried in from the maintainer's standing doctrine** so the
  two files are the same text: the witness cross-reference in 5.1, the
  incident-pays-its-way-in line in 6.6, dead-code-with-an-alibi in 8.2, and
  per-tenant caps in 4.4. The standing file is now generated from this one.
- **The backflow gate is green again** by decision: thirteen items adopted, two
  (B-13, B-16) decided as adopt and re-deferred to round 18 as mechanisms to
  build. Nothing rejected.

**Two doors closed, and a plugin that survives being installed** (round 16;
record: [docs/rounds/round-016.md](docs/rounds/round-016.md)).

- **The pre-commit gate's fast path no longer imports `pathlib`, `subprocess`
  or `re` before it knows the command is a commit.** CI on Linux measured it
  at 3.2x a bare interpreter start against the declared 3.0x; it is 1.47x now
  on the machine that measured 1.88x before. The ratio test takes the
  minimum over its rounds rather than the mean, and a deterministic test
  fails if any of the three modules is loaded on a non-commit command (R16-8).
- **BREAKING: a `--guard-cmd` is no longer a shell command.** `verify_guard`
  spawns it as one program with arguments - optionally prefixed by
  `cd <dir> &&`, whose directory must resolve inside the worktree - and
  refuses a pipe, a redirection, `;`, a stray `&&`, a backtick, `$(` or a
  bare `$`. A refusal exits **2 (INCONCLUSIVE)**, never 0, because no guard
  ran. `--setup-cmd` follows the same rule. The `cd python && python -m
  pytest tests/x.py -q` form every `Guard-cmd:` trailer uses still works;
  anything more complex belongs in a script you name. A program that cannot
  be started is now INCONCLUSIVE rather than the shell's exit 127 read as a
  guard going red.
- **The `Stop` hook will not run a `Guard-cmd:` trailer somebody else
  wrote.** It compares HEAD's author email with `git config user.email` and,
  when they differ or the repository has no identity, names the author, says
  why it did not run the trailer, and prints the command to run by hand.
  Checking out a pull request used to be enough to let its author choose a
  command that ran on your machine when your turn ended.
- **The MCP `verify_guard` tool's description opens with the warning** that
  it runs your command as the current user, that it is a test runner and not
  a linter, and that it should not be allowlisted. Every tool's `repo`
  argument is now confined to the git toplevel of the server's own working
  directory (the directory itself when that is not a repository); out of
  bounds is a caller error, and `SUTRADHAR_MCP_ANY_REPO=1` lifts it.
- **The plugin is self-contained, and installs in two commands.**
  `/plugin marketplace add sutradharhq/sutradhar` then
  `/plugin install sutradhar@sutradhar`. It ships the eight guard programs
  it runs under `plugin/guards/`, because an installed plugin is copied
  without the files around it - the old
  `${CLAUDE_PLUGIN_ROOT}/../python/sutradhar_guards` worked only from a
  checkout. The copies are pinned byte-for-byte to `python/sutradhar_guards/`
  by a test, and `python3 plugin/sync_guards.py` refreshes them.
  `claude --plugin-dir ./plugin` still works from a checkout.
- **`SUTRADHAR_GUARD_DIR` -> `<plugin root>/guards` -> instrument failure**
  is the hooks' guard-directory order, and the failure names both paths.
- **MCP output cap 65,536 -> 8,192 bytes per stream**, and truncation stops
  being a dead end: the full output of a truncated call is written to
  `<tempdir>/sutradhar-mcp/<tool>-<timestamp>.txt`, the notice names it, and
  `structuredContent.output_spill_path` carries it.
- **The `tools/list` payload is 20,718 -> 7,270 bytes** (~5,200 tokens saved
  per session, spent whether or not a tool is called), under a declared
  ceiling of 8,192 enforced over the real transport. The cut is repetition:
  the shared `repo`/`timeout_s` argument descriptions and the result-object
  field list now appear once in the server's `instructions` instead of nine
  times. `structuredContent` is unchanged apart from the new
  `output_spill_path`; its declared `outputSchema` now names only the three
  fields that are always present.
- **The plugin is exercised in an installed layout**, not only in a
  checkout: `plugin/` is copied somewhere with nothing around it and the
  pre-commit gate is driven there, asserting the deny. That is the layout
  the R16-1 bug lived in, and the one nothing had ever tested.
- **Known red:** `rounds.py docs/rounds/ --backflow docs/backflow.md` exits
  1. Thirteen register items came due at round 16 and round 16 decided none
  of them; the gate says so rather than being quieted. See
  [docs/backflow.md](docs/backflow.md).

**The harness inside the agent's loop** (round 15; design note:
[docs/design/agent-loop-hooks.md](docs/design/agent-loop-hooks.md)).

- **`plugin/`** (new): a Claude Code plugin that makes the guards
  non-optional for a session instead of merely available. It bundles two new
  hooks, and **references** rather than copies the existing MCP server and
  the two skills in `agent/skills/` - one server, one version, and a copy
  would be a second answer that wins silently the first time the two
  disagree. Load it with `claude --plugin-dir ./plugin` from a checkout; it
  is per-session on purpose and writes to nobody's `settings.json`.
- **Pre-commit gate** (`PreToolUse`): on a Bash `git commit`, runs the fast
  guards - `interpolation_lint` over the staged Python, `swallow_lint`
  against a baseline when one exists, `rounds --check` when `docs/rounds/`
  exists - and denies the commit with the guard's own output when one is
  red. A guard that is inapplicable is **named as skipped**, never folded
  into a green verdict, and the gate **says which tree it read**: the guards
  see the working tree, `git commit` takes the index, and the message lists
  the staged paths where the two differ (backflow B-15).
- **Verify-before-done** (`Stop`): if HEAD carries a `Guard-cmd:` trailer -
  the convention `ci/guards.yml` already reads - it asks `verify_guard`
  whether that guard is real. DECORATION blocks the turn from ending;
  INCONCLUSIVE is reported **as inconclusive and never as a pass**; a commit
  moving production and test files with no trailer gets a reminder, not a
  block. Silent otherwise, and it reports a given HEAD at most once per
  session.
- **A hook that crashes never blocks.** Any failure of the hook itself - a
  missing guard, a spawn error, a timeout, an exit code outside the guard's
  documented partition, a bug in the hook - is reported as an *instrument*
  failure naming the hook, and the action proceeds. Hook usage errors exit
  1, not 2, because 2 is the harness's block signal and a typo in our own
  configuration must not deny your tool call. A source ratchet over the AST
  of every hook script refuses `SystemExit(2)` and `shell=True`.
- **Budget** `precommit-gate` (new): 10 gated commits within 2,500 ms and
  16 MB, enforced by
  `test_precommit_gate_holds_its_declared_envelope`. Measured baseline
  155-172 ms per gated commit; the fast path costs 1.93-2.09x a bare
  interpreter start against a declared ceiling of 3.0x. R14-2 is a correct
  guard that was switched off the same afternoon because its signal cost
  more than it paid, and a gate on every commit has that failure with a
  shorter fuse.
- 35 new tests, all driving the hooks as real subprocesses over real
  repositories (370 -> 405).

**Two defects reported by the threads that use this, and the mechanism that
should have carried them here sooner** (round 14; register:
[docs/backflow.md](docs/backflow.md)).

- **`expectEffect` was blind to form state.** It compared the URL,
  `body.innerText`, and configured storage keys - and `innerText` reports
  neither an input's value nor a button's `disabled` attribute. Typing into a
  field and watching a submit button enable moved nothing it could see: a
  false red on a working control, and the expensive inverse, a silent pass
  over a form that did nothing. New exported `readFormState` covers value,
  checked, disabled, the `aria-*` equivalents, multi-select selections, and
  contenteditable text. Snapshot and comparison are driven off one
  `EFFECT_DIMENSIONS` list, so a dimension captured but never compared is no
  longer representable. **Breaking for anyone who monkey-patched the internal
  snapshot shape**; the public signature is unchanged.
- **`js/cypress/uiGuards.selftest.mjs`** (new): compiles the real shipped
  source with esbuild and runs it against a DOM stub. The load-bearing case is
  two documents with identical body text and different form state. It exits 2,
  not 0, when it cannot run.
- **`swallow_lint.py` no longer walks vendor trees.** The only exclusion was
  `__pycache__`, so a project-root scan descended into `.venv` and buried the
  real finding under third-party ones. The walk now skips vendor directories,
  **reports how many files it skipped** and how to override
  (`--include-vendor`), and still scans an explicitly named path regardless.
  `build`, `dist` and `env` are deliberately not excluded - they are real
  package names, and a too-greedy exclusion is the same defect inverted.
  **Adopters should re-run `--update-baseline`**: a baseline recorded over a
  vendor tree will now show those files as improved.
- **Doctrine 2.9** (new): *a check that could not run has not passed.* The only
  rule here that four independent build threads each invented separately
  before it reached this file.
- **`rounds.py --backflow <register>`** (new): gates a backflow register.
  An item past its `by-round` and still `owed` or `deferred` fails until
  somebody adopts it, rejects it with a reason, or re-defers it with a reason.
  `practice` evidence (a documented intention) may strengthen an existing
  scarred rule's mechanism but may not found a new rule - 8.1, enforced.
  Closes R7-1, high and deferred since round 7.
- **`rounds.py --designs <notes>`** (new): 8.1 for *mechanisms*, not just
  rules. Every note under `docs/design/` must carry a `sutradhar_scar:` in its
  frontmatter naming the finding id(s) that paid for it - each one resolved
  against the round records, any status - or the literal `distribution` plus a
  `sutradhar_scar_argument:` sentence admitting it entered on reach rather than
  an incident. A missing key, an id no record contains, a bare `distribution`,
  and a note the parser cannot read all fail; a notes directory that is absent
  or empty exits 2, because nothing was checked. Every note here already cited
  a scar in its prose *by habit* and one cited nothing at all - which is the
  difference this closes. `TEMPLATE.md` is skipped by name, as the budget gate
  skips it. **Adopters must add the field**: the gate refuses a note without
  it rather than passing over it.

**The guards become tools an agent calls MID-task** (round 13; design note:
[docs/design/mcp-server.md](docs/design/mcp-server.md)). Every guard here
runs in CI, which is to say after the agent has stopped. `mcp_server.py` is
a second placement, not a replacement: a stdlib-only MCP stdio server
exposing nine guards as tools, so an agent can ask `verify_guard` whether
the guard it just wrote actually goes red *while it is still writing it*.

    claude mcp add sutradhar -- python3 /path/to/sutradhar_guards/mcp_server.py

- **Nine tools**, each shelling out to the **real guard CLI** via
  `subprocess` rather than importing it (doctrine 2.3 - an in-process
  adapter can pass while the command a human types fails):
  `verify_guard`, `budget_check`, `obsgate_check`, `obsgate_snapshot`,
  `obsgate_effects`, `rounds_check`, `swallow_lint`, `interpolation_lint`,
  `framework_only`. Each carries a JSON input and output schema and a
  description written for an agent to route on.
- **A red guard is a RESULT, not an error.** The distinction the whole
  design turns on. A guard that RAN returns `isError: false` with its
  verdict in `structuredContent`, green or red, because a red guard is the
  tool working; per the spec `isError: true` means "retry with adjusted
  parameters", and `DECORATION` is not fixed by adjusting parameters. Only
  a guard that could **not run** - missing file, spawn failure, timeout,
  unreadable exit code, bad arguments - is a JSON-RPC error, attributed to
  the `instrument` so it can never be mistaken for a finding about your
  code. Exit codes are partitioned **per tool**, because `verify_guard`'s
  exit 2 is the verdict INCONCLUSIVE while every other guard's exit 2 is a
  usage error.
- **Bounded output.** A tool result goes straight into a model's context
  window, so an uncapped one is the 2.6 unbounded-read class with a more
  expensive consumer. Capped at 65,536 bytes per stream, and truncation is
  **stated** in both the text and the structured content - a partial
  finding list read as a complete one is worse than no list.
- **Dual-era, verified against the specification rather than recalled.**
  The current protocol revision (`2026-07-28`) has **no handshake**:
  version and capabilities ride in every request's `_meta`, and
  `server/discover` replaces `initialize`. The `initialize` handshake is
  legacy (`2025-11-25` and earlier). This server serves both, which the
  spec permits explicitly, and refuses an unknown version with the
  spec-defined `-32022` naming what it does support.
- **`--selfcheck` spawns itself** over real stdio, handshakes in both eras,
  lists every tool, and calls a real guard twice - green and red - to
  confirm the red one comes back as a result. `SUTRADHAR_MCP_GUARD_DIR`
  (for adopters who copied the guards elsewhere) doubles as its falsifier:
  pointed at an empty directory, the selfcheck must go red.

Nine mutations were run against the result. One **survived the first run**:
the test guarding the per-tool exit-code partition read the declaration in
the tool table and never exercised the code that consults it, so collapsing
the partition - which turns every usage error into a pass - left the suite
green. Fixed with two tests that drive the runtime seam, after which no
mutant survived. 44 tests added; the CI path, every guard CLI, every flag
and every exit code are unchanged, and copy-in remains the primary
contract.

**obsgate answers the other half of 6.6** (round 12; design note:
[docs/design/obsgate-depth.md](docs/design/obsgate-depth.md)). The gate could
say whether a surface EXISTS. It could not say whether a change was
witnessed there, which is the half of doctrine 6.6 that decides when a task
is done. Three additions, all depth on the one tool - the existing
invocation (`obsgate --metrics X --floor Y`) and its exit codes are
unchanged, and subcommands extend rather than replace it:

- **`obsgate snapshot --metrics X --out snap.json`** - a deterministic
  digest of a metrics surface: per family, its `# TYPE`, series count,
  sorted label keys, order-independent value sum, and a sha256 over the
  sorted series, plus a whole-surface digest. Two snapshots of an unchanged
  surface are identical apart from `captured_at`. Label values are retained
  only up to a cap, past which the snapshot records that it **stopped
  looking** - a snapshot storing every distinct value would rebuild, inside
  its own file, the cardinality bomb the floor check exists to catch.
- **`obsgate effects --before a.json --after b.json --floor f.json`** -
  doctrine 6.6 as an exit code. The floor manifest gains an optional
  `effects` section with four kinds: `increased` (with counter-RESET
  detection, because a counter that fell restarted rather than declined),
  `appeared` (a family, or a specific label value), `no_vanished_series` (a
  vanished metric is how a deleted instrument reads as zero traffic), and
  `stable_labels` (cardinality-shape drift). Each miss names its
  **direction**; each unanswerable question says so rather than passing. A
  manifest with no `effects` section **refuses and exits 2** - a vacuous 0
  would be a tool certifying an unstated change.
- **`--samples N --interval-ms M`** - byte-identical payloads across every
  scrape, on a surface declaring counters that must move, is **FROZEN**
  (exit 4), a verdict distinct from UNWITNESSED because every metric is
  present and the fix is not "add metrics". A surface with no must-move
  counter is never accused.

Every failure message now names **which of three parties failed**:
`instrument:` (obsgate itself - bad flag, parser raised, its own cap hit),
`endpoint:` (unreachable, empty, non-metrics, frozen, vanished), or `floor:`
(the declaration is not met). A parser crash is caught narrowly, printed
with its exception type, and explicitly disclaimed as evidence about the
endpoint. An HTML error page is now diagnosed as a non-metrics payload
rather than lumped in with an empty 200. Twelve mutations were run against
the new detectors - blinding frozen detection, counter-reset naming,
vanished-family detection, `appeared`'s before-state, label-key drift, the
no-effects refusal, the digest's sort, two party attributions, the label cap,
the non-metrics diagnosis, and the declared latency envelope - and every one
turned the selfcheck or the suite red. 49 tests added.

**Probe bridge hardening - BREAKING for anyone scripting the endpoints**
(round 10; design note: [docs/design/probe-auth.md](docs/design/probe-auth.md)).
An external adversarial review demonstrated that any webpage open in the
developer's browser could fully compromise the loopback bridge:
`access-control-allow-origin: *` made every response readable, preflight-less
POSTs reached handlers, `/probe/poll` let a hostile page impersonate the
probe outright, and `/probe/result` let it answer agent queries with
arbitrary payload shapes - a fabrication hole in exactly the channel whose
contract is "never a fabricated value". Four independent layers now hold it:

- **Shared token required on every endpoint** (`x-sutradhar-probe-token`),
  timing-safe compared, generated at startup and printed if not supplied
  (`--token` / `SUTRADHAR_PROBE_TOKEN` also work). Every curl example,
  the MCP adapter, and the installer carry it. *This changes every probe
  HTTP contract* - hence the breaking marker per the versioning policy.
- **No CORS headers are sent at all** - no legitimate client is a browser;
  cross-origin reads die, and the custom header kills the simple-request
  bypass. A class ratchet (`test_probe_source_guards.py`) fails the build
  if any CORS permission ever reappears in `js/`.
- **Host check**: non-loopback Host headers (DNS rebinding) are a 403.
- **Payload validation**: malformed polls/results are 400s; result
  waiters receive only validated fields, so nothing else can shape what
  the agent reads. Request bodies are capped (413 above 5 MB).
- Installer parses bridge URLs with `new URL()` - the old regex accepted
  `http://127.0.0.1@evil.example`, shipping page state off-machine - and
  refuses to install without the token.

Also fixed en passant, found by writing the failure-path tests: a query
that timed out stayed in the delivery queue forever, to be answered into
the void by the next page that polled. All refusal paths are first-class
selftest cases (25 total), and all three guards were mutation-verified:
disabling the token gate, reintroducing the CORS header, and reverting
the URL parsing each turn a suite red.

**First adoption report, and its fixes** ([#1](https://github.com/sutradharhq/sutradhar/issues/1)).
A repository that is not this one ran the full bootstrap and the gates, and
the kit itself produced the first red:

- `budget.py` no longer reports the shipped `docs/design/TEMPLATE.md` as a
  declared-but-unenforced budget, so a fresh bootstrap's first gate run is
  green instead of a false red. A placeholder id in any *other* note is now
  **refused** rather than skipped - a half-filled copy has numbers no test can
  find, which is the decoration the gate exists to catch. Both directions
  mutation-verified.
- `bootstrap.sh --layers python,frontend,probe,ci,agent,docs` (default: all).
  A backend-only repo no longer receives a cypress suite it will never run and
  a CI job that fails on a missing JS lockfile. An unknown layer is refused,
  never ignored. This is the deferred v0.3 roadmap item, unblocked by field
  evidence rather than guessed demand.
- The python layer now creates `docs/rounds/`, so the CI template's
  `rounds --check` has a directory to read on an adopter's first push.

## v0.4.0 - 2026-08-18

**Public release.** Sutradhar is now open source. Added the community surface a
copy-in framework needs: `CONTRIBUTING.md`, `SECURITY.md` (the zero-dependency,
nothing-to-install supply-chain posture stated as a feature), issue templates -
including an *adoption report*, because field evidence from a codebase that is
not ours is the framework's binding constraint (doctrine 8.4) - a PR template
that is the doctrine's own checklist, and
[docs/design/scope-framework-only.md](docs/design/scope-framework-only.md)
stating the framework/product line the gate already enforces. Rounds 6-8 (the
outside-evidence cross-read, the multi-thread survey, and the deletion pass)
land in this release; contributing repositories are referred to anonymously.

**Framework, not a product - and now a gate says so.** The DOCTRINE preamble
and README state the commitment plainly: Sutradhar is a copy-in framework with
no runtime and nothing to install, not a product-harness. Because a promise in
prose is one this framework tells you not to trust, it is enforced.

- New tool `framework_only.py`: fails the build if any shipped guard in
  `sutradhar_guards/` imports outside the standard library, or if a dependency
  manifest (`requirements.txt`, `pyproject.toml`, `package.json`, a lockfile)
  appears anywhere in the framework surface but `examples/`. Top-level imports
  only - a lazy `import` inside a function is the deferred-integration escape
  hatch (envgate carries pytest exactly this way), and the gate found that
  distinction by flagging envgate on its first run against the real tree.
- Wired into the repo's own `selftest.yml` (its selfcheck, the real check
  against this tree, and the 3.9 lane) - the framework holds itself to the
  line it draws. Selfcheck mutation-verified three ways; stdlib-only, so the
  gate passes its own check.

**Doctrine 6.6: observability is a provenance gate.** The "Observability
floor" prose in docs/operations.md is now a numbered rule, and it is
mechanised. The line it draws, in the maintainer's words: every task
becomes verifiable - a change to a running system is done when its effect
is witnessable at a runtime surface, and a claim no surface witnessed does
not leave the building. Promoted on two recorded incidents (rounds 3 and
4), which is the 8.1 bar; see docs/rounds/round-005.md.

- New tool `obsgate.py`: takes a declared floor (JSON manifest) and a
  metrics payload (Prometheus text, file or endpoint) and answers
  WITNESSED / UNWITNESSED / INCONCLUSIVE. An empty payload FAILS - "no
  data" and "all zero" must never read the same (2.4) - and an unreachable
  endpoint is INCONCLUSIVE, never a pass. Cardinality caps mechanise the
  route-template-never-raw-path line. Stdlib-only, copy-in, exit codes
  0/1/2/3.
- Selfcheck mutation-verified five ways; the first run survived a blinded
  empty-payload branch by refusing for the wrong reason, so the selfcheck
  now asserts the diagnosis, not just the verdict.
- Wired into CI (both Python versions), bootstrap.sh, and the reachability
  ratchet covered it automatically on the day it landed - which was the
  point of building that ratchet as a class invariant.


**Every tool's `--selfcheck` is now reachable, and its exit code means
something.** Five of ten modules (`ratchet`, `envgate`, `claim_check`,
`golden`, `detectors`) had no `__main__` block at all: `python -m
sutradhar_guards.envgate --selfcheck` ignored the flag, imported the module
and exited 0. A weekly review read those zeros as passing checks. Found by
the review routine's first run; see docs/rounds/round-004.md.

- Those five modules gain a CLI and a real `selfcheck()`, each exercising the
  behaviour the module would be worthless without - `golden` refuses an
  unreasoned re-baseline, `ratchet` refuses an unbanked improvement,
  `envgate` refuses an audit over an empty corpus, `detectors` demands its
  planted known-bad inputs are found.
- **Unknown flags now exit 2** in `budget`, `rounds`, `swallow_lint` and
  `interpolation_lint`. They previously skipped anything starting with `--`,
  so a typo such as `--selfchek` ran the default scan and exited 0. The first
  thing this caught was a malformed command in the reviewer's own health
  script.
- **Every selfcheck reports on success.** Seven of eight passed silently; a
  check that prints nothing cannot be distinguished from one that never ran.
- `__init__` resolves exports lazily (PEP 562). Eager submodule imports made
  `python -m` emit a `RuntimeWarning` on every CLI run of six tools. The
  public API is unchanged and `budget` still resolves to the submodule.
- New class ratchet `python/tests/test_selfcheck_reachability.py` walks every
  module in the package and asserts, for each: `--selfcheck` exits 0 and
  names itself, an unknown flag exits non-zero, and no `RuntimeWarning` is
  emitted. Shown red before the fixes (25 failed), green after (31 passed),
  and mutation-verified by deleting `golden`'s `__main__`.

**An assertion that cannot fail is not a test** (doctrine 3.7). The v0.3
theme was moving rules from memory to mechanism; this is one more rule that
had no mechanism, and it was found the hard way on a suite already running
under these guards.

The incident: 44 assertions of the form `expect(res.status).to.not.eq(500)`
across 10 specs. That passes on 404, so a test aimed at a route the API no
longer serves is green forever. Checked against the app's real route table,
**28 references resolved to nothing** - a retired API prefix, three analytics
endpoints, an audit surface that had moved, two that had changed HTTP verb.
Months of green while asserting nothing about the product. Nothing in the
framework covered it: the frontend rules reached reachability and EFFECT for
the UI, but no rule reached the API layer and none asked whether an assertion
could fail at all.

Added:
- **`dead_route_lint.py`** - two detectors because they catch different
  halves. `find_unfailable_assertions` (excluding one bad outcome tolerates
  every other) and `find_dead_routes` (the URL under test is absent from the
  API's own route table). Route-source agnostic: OpenAPI paths, a Rails
  dump, an Express walk. Ships with the two false-positive exclusions the
  field run proved necessary - trailing-slash near-misses that frameworks
  redirect, and `drill_url`-style keys carrying SPA routes rather than API
  paths, which otherwise send you "fixing" correct code.
- **Doctrine 3.7**, generalised past tests: when a check is cheap to satisfy
  and expensive to verify, prove it can fail before trusting that it passed.
- `docs/frontend.md` section with the wiring snippet.
- 8 tests including both field-found false positives.
- Merged in round 17, 35 commits behind main. Two ratchets written after the
  branch refused it on the way in: the selfcheck now names what it exercised
  instead of passing silently, and an unknown flag exits 2 instead of being
  ignored (R17-2).

## v0.3.0 - 2026-08-08

The theme: move rules out of memory and into mechanism. v0.2 made the
guards guard themselves; v0.3 makes the doctrine guard itself. Every rule
that lives only in prose is a rule that gets dropped under deadline
pressure.

Four of seven planned items shipped. The release closes there deliberately,
on doctrine 8.3: the marginal value of another tool fell below the value of
one outside reader, and everything here has been validated against a single
codebase by a single reviewer. See docs/rounds/round-002.md for the stop
decision, including where the flight recorder disagrees and why that is not
a contradiction.

Added:
- **`verify_guard.py`**: doctrine 2.2 as a command. Checks the fix commit
  out into a throwaway worktree, confirms the guard is green there, reverts
  only the production half (tests and prose kept), and requires the guard
  to go red. Tri-state exit code - 0 `VERIFIED`, 1 `DECORATION`, 2
  `INCONCLUSIVE` - so "I could not tell" is never reported as a pass.
  Stack-agnostic: the guard command is yours (`pytest`, `go test`, `npm
  test`). Grades a red as weak when the guard failed to LOAD rather than
  to assert; warns when `--guard-cmd` contains a pipe that would swallow
  `$?` (doctrine 6.3); refuses merge commits and commits with no
  executable change. Wired into `bootstrap.sh`, `ci/guards.yml`, and this
  repo's own CI.

- **`budget.py`**: doctrine 1.1 as a gate. Cardinalities and envelopes live
  in the design note's frontmatter; the test reads its N from there
  (`with budget("fleet-sweep") as b: ... b.n ...`) so nobody hand-picks a
  comfortable size, and the CLI fails the build on any declared number no
  test enforces. The gate is deliberately NOT "did you write a note" -
  that measures paperwork - but "is every number you wrote down binding".
  Stdlib-only strict frontmatter parser that refuses what it would have to
  guess at; `tracemalloc` for the memory envelope with its limits stated
  (Python heap, not RSS); `ci_slack` declared in the file so widening a
  ceiling stays visible in the diff. The repo now carries its own budget
  (`docs/design/lint-scan.md`) enforced in its own CI.

- **`rounds.py`** (the flight recorder): makes doctrine 8.1 and 8.3
  computable instead of felt. Reads the round records the robustness-loop
  skill already asks for - prose plus one machine-readable findings table -
  and answers three questions nothing could answer before: the stop rule
  (CONTINUE / REST / INSUFFICIENT, using the loop's own exit criterion of
  two consecutive zero-HIGH rounds), the residual register (derived from
  open deferrals rather than maintained by hand), and rule attribution
  (which doctrine rules can cite a save). It **refuses** to name deletion
  candidates on fewer than five rounds - 8.1 asks for months of silence,
  not a quiet week - and labels findings RECORDED versus floors MEASURED so
  a logbook is never presented as telemetry (doctrine 5.1). `--check` is
  the gate half: a mistyped rule id silently loses an attribution, so CI
  fails on one. The skill now ships the format it had always asked for.

- **`examples/`**: a worked repo with seven planted defects and a green
  test suite, plus `run-the-guards.sh` - ten seconds, no install, and the
  guards surface every one of them. The pedagogy is the passing suite: the
  defects live in a codebase whose own tests are green, which is the state
  most codebases are in. The example is itself under guard (the runner
  exits nonzero on any missed defect, and CI runs it), because a
  walkthrough that has quietly stopped demonstrating fails in front of
  exactly the person you least want it to. Frontend guards and drills are
  deliberately excluded and the README says why, rather than turning a
  ten-second demo into a five-minute install.

Fixed (found by this release's own tests - recorded per doctrine 8.1):
- the flight recorder's round-heading regex lacked `re.MULTILINE`, so
  `.search()` over a whole document never matched and NO round record was
  ever parsed. Its own selfcheck caught it on the first run.
- the budget gate's parser strictness had no selfcheck behind it: mutation
  testing showed that blinding the parser's refusal branch passed every
  other planted case, so a malformed design note would have been read as
  "no budget declared" - an unenforced number reporting as compliant. The
  selfcheck grew four malformed-note cases.
- `__init__` re-exported the `budget` context manager from the `budget`
  module, so `sutradhar_guards.budget` meant the function or the submodule
  depending on import order. test_budget.py passed alone and five of its
  tests failed in the full suite. Fixed by not re-exporting it, and guarded
  by a CLASS ratchet that walks every submodule
  (`test_no_export_shadows_a_submodule`) rather than pinning the instance.
- the budget selfcheck CRASHED rather than returning False when blinded,
  so the CLI answered with a traceback instead of a verdict. A selfcheck
  that dies is a selfcheck that failed, and now says so (doctrine 2.4).
- verify-guard's first selfcheck run reported `DECORATION` for a docs-only
  commit: prose was classified as production code, so reverting a README
  and finding the guard still green read as a dead guard. A false
  accusation is the worst failure mode for this tool - a net that cries
  wolf gets muted. Fixed with a third file class (inert prose/media, with
  `requirements*.txt` explicitly carved out as real code), and a commit
  whose whole non-test half is inert now returns `INCONCLUSIVE`.
- the guard-collision warning fired on bare substrings, so `golden.py`
  was reported as possibly-the-guard for a command naming
  `test_claim_check_golden.py`. Now matched on a token boundary.

## v0.2.0 - 2026-08-03

The runtime probe, the numeric-truth toolkit, and the repo held to its own
doctrine (this release closes an external review's four findings:
versioning, provenance, CI, selfcheck wiring).

Added:
- **Runtime probe** (`js/probe/`): inner-loop verification for running
  apps - browser probe (plain ESM, zero deps) + local bridge
  (`node:http`, binds 127.0.0.1, curl-able by any agent) + MCP stdio
  adapter + `selftest.mjs` driving the real `ProbeCore` against the real
  bridge, failure paths as first-class cases. The selftest caught a
  contract bug (`connected: null` vs `false`) on its first run.
- **`claim_check.py`**: ground every number in generated text against
  witnessed values; unit-gated matching, empty-witness-set flags
  everything, currency/lakh/crore shorthand.
- **`golden.py`**: golden-dataset gate with in-file declared tolerance and
  a re-baseline that REQUIRES a reason (`GOLDEN_REASON`), recorded in the
  file so the diff carries the why.
- **`detectors.py`**: ready-made ratchet detectors - relative-import
  integrity (module and name level) and unbounded ORDER BY.
- **Selfcheck wiring tests** (`test_detectors_and_wiring.py`): blind each
  lint's detector and assert the CLI exits nonzero - the path from
  "detector went vacuous" to "CI goes red" is itself under test.
- **CI on this repo** (`.github/workflows/selftest.yml`): pytest, lint
  selfchecks, probe selftest, TS syntax. The guards guard themselves.
- `docs/ai-llm.md` playbook; `docs/templates/design-note.md` (the
  prevention discipline as a fillable template).
- Provenance statement in the README for the repo's own claims.

- **`rounds.py`** (the flight recorder): makes doctrine 8.1 and 8.3
  computable instead of felt. Reads the round records the robustness-loop
  skill already asks for - prose plus one machine-readable findings table -
  and answers three questions nothing could answer before: the stop rule
  (CONTINUE / REST / INSUFFICIENT, using the loop's own exit criterion of
  two consecutive zero-HIGH rounds), the residual register (derived from
  open deferrals rather than maintained by hand), and rule attribution
  (which doctrine rules can cite a save). It **refuses** to name deletion
  candidates on fewer than five rounds - 8.1 asks for months of silence,
  not a quiet week - and labels findings RECORDED versus floors MEASURED so
  a logbook is never presented as telemetry (doctrine 5.1). `--check` is
  the gate half: a mistyped rule id silently loses an attribution, so CI
  fails on one. The skill now ships the format it had always asked for.

- **`examples/`**: a worked repo with seven planted defects and a green
  test suite, plus `run-the-guards.sh` - ten seconds, no install, and the
  guards surface every one of them. The pedagogy is the passing suite: the
  defects live in a codebase whose own tests are green, which is the state
  most codebases are in. The example is itself under guard (the runner
  exits nonzero on any missed defect, and CI runs it), because a
  walkthrough that has quietly stopped demonstrating fails in front of
  exactly the person you least want it to. Frontend guards and drills are
  deliberately excluded and the README says why, rather than turning a
  ten-second demo into a five-minute install.

Fixed (found by this release's own tests - recorded per doctrine 8.1):
- the flight recorder's round-heading regex lacked `re.MULTILINE`, so
  `.search()` over a whole document never matched and NO round record was
  ever parsed. Its own selfcheck caught it on the first run.
- probe bridge reported `connected: null` instead of `false` before any
  probe ever connected;
- claim-check number regex split "2026" into "202" + "6" (grouping
  alternative too greedy) and let a stopword defeat the bare-year filter;
- ORDER BY detector double-counted f-strings (JoinedStr and its child
  constants both visited).

## v0.1.0 - 2026-08-03

Initial release: DOCTRINE.md (8 sections, every rule with its scar), five
playbooks, Python guard toolkit (swallow lint, interpolation lint, Ratchet
library, envgate), Cypress behavioral guards (`expectEffect`,
`overprintsIn`, route sweep), CI template, agent operating rules, the
robustness-loop and ops-drill skills, `bootstrap.sh`.

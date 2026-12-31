# Operating rules for coding agents

Drop-in rules for any AI coding agent working on this codebase. Append to
your `CLAUDE.md` / `AGENTS.md` / rules file, or reference it from there.
Every rule below was earned by a real defect; the full stories are in
[DOCTRINE.md](../DOCTRINE.md).

## Before building anything

1. **State cardinalities and budgets first.** Name the N this must survive
   (rows, users, requests/s) and the latency/memory envelope, as numbers, in
   the design note's frontmatter - not in the PR description, where nothing
   can read them. If you cannot name N, find out before writing code.

   ```
   ---
   sutradhar_budget: fleet-sweep
   n: 200000
   p95_ms: 800
   memory_mb: 512
   ---
   ```

   Then make it binding, reading the N from the note rather than picking a
   comfortable one:

   ```python
   with budget("fleet-sweep") as b:
       sweep(synth_meters(b.n))
   ```

   `python scripts/budget.py docs/design/ --tests tests/` fails on any
   number you declared and no test enforces. Do not weaken a budget in the
   test; change it in the note, where review can see it.
2. **Write the failure story.** For each dependency touched: what does the
   user see when it is down, slow, or partial? "Same as success" means the
   design is not done.
3. **Orient before starting.** Read the owning plan or tracker AND
   spot-check its claims against the tree. Parallel sessions finish things;
   a two-minute grep beats a day of duplicate work. Trust the tree, not the
   doc.

## While building

4. **Verify against runtime state, not appearance.** Backend: exercise the
   real seam (route, transport, public function) and read the actual
   response, the actual DB rows. Frontend: assert on network responses,
   store values, and console via runtime observation; never eyeball a
   screenshot to conclude "works".
5. **Exit-code discipline.** Never pipe a build or test through anything
   that swallows `$?`. Capture exit codes explicitly. An exit-137 run with a
   green-looking tail is a killed run, not a passing one; compare the test
   count against the expected total every time.
6. **Honest degradation.** Failures state themselves. No silent fallbacks,
   no fabricated values, no empty result that reads as "genuinely nothing
   here" when the truth is "the read failed". Never return "ok" wrapping an
   error.
7. **No unbounded reads.** Any query or sweep over a collection that grows
   with usage gets a cap and an honest too-large refusal.
8. **Witness the effect at a runtime surface.** A change to a running system
   is done when its effect is visible on a surface that outlives your
   session - a metric, a log line, a queryable row - not when the deploy
   command exited 0. Before anything runs unattended the floor is four
   surfaces: requests (by route template, never raw path - cardinality),
   jobs (fired, succeeded, failed), ingest chokepoints, and dependency
   up/down gauges. A surface that cannot report must say so: an endpoint
   answering with an empty 200 has turned "no data" into "all zero", and
   every number read from it afterward is fabricated with extra steps.
   `obsgate.py` checks a declared floor and answers WITNESSED /
   UNWITNESSED / FROZEN / INCONCLUSIVE - and a source it could not read is
   INCONCLUSIVE, never a pass. For the other half of the rule - was your
   change actually witnessed - snapshot the surface before and after and
   run `obsgate.py effects`, which answers per declared effect and refuses
   rather than passing when the data cannot say.

## Before committing

9. **Every fix ships with a guard in the same commit.** Prefer extending an
   existing class ratchet over adding a point test. New test files are the
   exception, not the rule.
10. **Mutation-verify the guard.** Revert the fix: the test must go red.
    If you cannot make the guard fail, the guard is decoration - fix the
    guard, not the report. Do not do this by hand and do not claim it
    without running it:

    ```bash
    python scripts/verify_guard.py --guard-cmd "<the command that runs your guard>"
    ```

    Exit 0 = the guard is real. Exit 1 = it passed without the fix and is
    decoration. Exit 2 = inconclusive, which is never a pass. Paste the
    verdict into the PR; "I verified it" is not evidence.
    That proves the guard today. Store the mutation in `mutations.json` too,
    and `python scripts/mutation_recheck.py --registry mutations.json
    --changed-since main` runs it again whenever the guard or its target
    changes. Two more habits belong here. A test of a boundary between owners
    or roles needs at least two of them in the fixture. A delete is verified
    by searching for what was deleted, not by its receipt.
11. **Test through the route, not just the helper.** A helper-level test
    structurally cannot see an import error in the handler that calls it.
12. **Stage only named files. Never `git add -A`.** Check
    `git status --porcelain` after staging, before committing, every time.
    Never touch other sessions' work-in-progress.
13. **Update the docs the same commit.** A stale status doc misleads every
    future session, including your own next one. That includes the agent
    guide (CLAUDE.md or AGENTS.md): if your change makes a line in it wrong,
    fix that line in the same commit. The guide guard, guide_lint, checks
    that every path and command the guide names still exists.

## When investigating

14. **Verify a finding refutes the null before filing it.** Prove the test
    itself is valid first. A false finding costs more trust than no
    finding.
15. **Prove pre-existing vs regression before touching a failure.** Run the
    same test at the baseline commit (a worktree makes this cheap). Date
    root causes with `git log -S`.
16. **Check the premise against the code before implementing.** Backlog
    one-liners are wrong in both directions; read the actual call path
    first.
17. **Record what you ruled out** where the next session will look.

## Multi-agent hygiene

18. **One worktree per agent.** Explicit staging is not sufficient
    protection on a shared tree; a parallel session's `git add <file>` can
    capture your unstaged edits.
19. **Serialize runs that share a backend.** Concurrent test runs against
    one service poison each other's verdicts.
20. **Bounded waits only.** No endless polling. If a wait loop's producer
    dies, the loop spins forever.

## Honesty in output

21. **Report outcomes faithfully.** Tests failed: say so, with the output.
    A step was skipped: say that. Never present a truncated run as
    complete.
22. **An exit code is not a witness.** It is a claim about a process, not
    about a check. It becomes evidence only in pairs: a known-good input
    exits 0 AND a known-bad input exits non-zero. Before reporting a check
    green, confirm the check exists and can fail - `--selfcheck` on a tool
    with no argument parser exits 0 because importing a module succeeds,
    and reads exactly like a pass. When your instrument and a human's
    observation disagree, the instrument is on trial first.
23. **Every number you publish carries its provenance** - measured,
    estimated (with assumptions), or illustrative. In the artifact, not in
    your head. A number read off a surface that was not witnessed is not
    measured, whatever its decimal places suggest.
